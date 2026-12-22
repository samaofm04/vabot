# -*- coding: utf-8 -*-
"""tests_tenues_envoi.py : cocher des photos dans « Tenues » et les envoyer dans
un dossier MyPuls. MyPuls est joué ici, rien n'est lu ni écrit ailleurs."""
import json
import re
import sys
import tempfile
from pathlib import Path

from flask import Flask

import tenues_drive as td
import tenues_envoi as envoi
import tenues_site as ts

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


D = Path(tempfile.mkdtemp())
td.REGISTRE, envoi.FICHIER = D / "registre.json", D / "envois.json"
SRC = {f"id{n}": {"cat": "Feed", "tenue": "Blanc 1", "nom": f"Blanc 1 - Feed {n:02d}.jpg"} for n in range(1, 5)}
td.REGISTRE.write_text(json.dumps({"emma": {"sources": SRC}, "lola": {"sources": {"idL": dict(SRC["id1"])}}}))


class FauxMyPuls:
    def __init__(self):
        self.d, self.recu, self.rate = [{"id": 7, "nom": "FEED", "n": 2}], [], set()

    def dossiers(self, compte):
        return self.d

    def creer(self, compte, nom):
        self.d.append({"id": 8, "nom": nom, "n": 0})
        return 8

    def envoyer(self, compte, dossier, nom, octets):
        if nom in self.rate:
            self.rate.discard(nom)
            raise envoi.Refus("coupure")
        self.recu.append((compte, str(dossier), nom))
        return f"m{len(self.recu)}"


mp, role = FauxMyPuls(), {"auth": True, "admin": True}
app = Flask("essai")
ts.register(app, {"is_auth": lambda: role["auth"], "is_admin": lambda: role["admin"], "onglets": lambda: None, "mypuls": mp})
c = app.test_client()


def passe():
    for _ in range(20):
        if not envoi.une(mp, lambda i: b"x"):
            break


def envoyer(**k):
    return c.post("/tenues/mypuls/envoyer", json=dict({"model": "emma"}, **k))


h = ts.rendu_html("fr", True)
ronds = re.findall(r'<label class="sel-circle-wrap"><input type="checkbox" class="sel-cb"[^>]*data-id="(\w+)"', h)
check("le rond de la Bibliothèque sur chaque photo d'Emma, dans l'ordre affiché", ronds[:4] == ["id1", "id2", "id3", "id4"])
check("pas de rond sur une model sans dossier MyPuls branché", 'data-model="lola"' not in h)
check("un « ☑ Tout » par tenue (Feed et Personnalisé), aucun pour les models", h.count('class="tns-t"') == 2)
check("les autres rôles : ni rond ni script", "sel-cb" not in ts.rendu_html("fr") and "<script" not in ts.rendu_html("fr"))

role["admin"] = False
check("rôle restreint : ni lecture des dossiers, ni envoi",
      [c.get("/tenues/mypuls/dossiers?model=emma").status_code, envoyer(dossier="7", photos=["id1"]).status_code] == [403, 403])
role["auth"] = False
check("sans session : refusé", envoyer(dossier="7", photos=["id1"]).status_code == 401)
role.update(auth=True, admin=True)

r = envoyer(nouveau="TEST", photos=["id2", "id1", "id3"])
check("un dossier neuf porte le nom tapé", r.status_code == 200 and r.json["dossier"]["nom"] == "TEST")
mp.rate = {SRC["id1"]["nom"]}
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
check("une photo ratée arrête tout, avec la raison", e["etat"] == "arrete" and "coupure" in e["raison"] and len(mp.recu) == 1)
check("un second envoi attend la fin du premier", envoyer(dossier="7", photos=["id4"]).status_code == 400)
c.post("/tenues/mypuls/agir", json={"model": "emma", "envoi": e["id"], "action": "reprendre"})
passe()
check("après « Réessayer », l'ordre demandé est tenu, une photo à la fois",
      [n for _, _, n in mp.recu] == [SRC[i]["nom"] for i in ("id2", "id1", "id3")])
check("sur le compte d'Emma, dans ce dossier", {(a, b) for a, b, _ in mp.recu} == {(1733, "8")})

envoyer(dossier="8", photos=["id1", "id4"])
passe()
check("une photo déjà dans le dossier ne repart pas", [n for _, _, n in mp.recu[3:]] == [SRC["id4"]["nom"]])
envoyer(dossier="7", photos=["id1"])
passe()
check("… mais peut aller dans un autre", mp.recu[-1][1:] == ("7", SRC["id1"]["nom"]))
n = len(mp.recu)
check("photo inconnue, aucune photo, dossier disparu : refusés",
      [envoyer(dossier="7", photos=p).status_code for p in (["idL"], [])] + [envoyer(dossier="99", photos=["id2"]).status_code] == [400] * 3)
check("une autre model que celles branchées : refusée", c.get("/tenues/mypuls/dossiers?model=lola").status_code == 400)
passe()
check("rien n'est parti pour ces refus", len(mp.recu) == n)

d = json.loads(envoi.FICHIER.read_text())
d["envois"][-1].update(etat="en_cours", photos=[{"id": "id2", "nom": SRC["id2"]["nom"], "etat": "envoi"}])
envoi.FICHIER.write_text(json.dumps(d))
envoi.au_demarrage()
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
check("site coupé pendant une photo : il demande, il ne renvoie pas seul", e["etat"] == "arrete" and len(mp.recu) == n)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
