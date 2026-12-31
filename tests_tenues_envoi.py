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
import tenues_site as _ts0
_ts0.DESACTIVEES = D / "desactivees.json"          # jamais le vrai data/
import models_vault as mv
mv.FICHIER, mv.PHOTOS = D / "models_vault.json", D / "models_vault"
SRC = {f"id{n}": {"cat": "Feed", "tenue": "Blanc 1", "nom": f"Blanc 1 - Feed {n:02d}.jpg"} for n in range(1, 5)}
td.REGISTRE.write_text(json.dumps({"emma": {"sources": SRC}, "lola": {"sources": {"idL": dict(SRC["id1"])}}}))


class FauxMyPuls:
    def __init__(self):
        self.d, self.recu, self.rate = [{"id": 7, "nom": "FEED", "n": 2}], [], set()
        self.retires, self.illisible = set(), False
        self.lent, self.jamais, self.journal, self.perdue = {}, set(), [], set()

    def dossiers(self, compte):
        return self.d

    def creer(self, compte, nom):
        self.d.append({"id": 7 + len(self.d), "nom": nom, "n": 0})
        return self.d[-1]["id"]

    def envoyer(self, compte, dossier, nom, octets):
        if nom in self.rate:
            self.rate.discard(nom)
            raise envoi.Refus("coupure")
        if nom in self.perdue:                     # arrivée, mais la réponse s'est perdue
            self.perdue.discard(nom)
            self.recu.append((compte, str(dossier), nom))
            raise envoi.Incertain("réponse perdue")
        self.recu.append((compte, str(dossier), nom))
        self.journal.append("part " + nom)
        return f"m{len(self.recu)}"

    def contenu(self, compte, dossier):
        if self.illisible:
            raise envoi.Refus("panne")
        return [{"id": n} for n, r in enumerate(self.recu, 1) if r[1] == str(dossier) and n not in self.retires]

    def repere(self, compte, dossier):
        return len(self.recu)

    def visible(self, compte, dossier, media):
        if media.startswith("|"):
            self.numero = int(media[1:]) + 1
            return len(self.recu) > int(media[1:])
        nom = self.recu[int(media[1:]) - 1][2]
        self.lent[nom] = self.lent.get(nom, 0) - 1
        if nom in self.jamais or self.lent[nom] > 0:
            return False
        self.journal.append("vu " + nom)
        self.numero = int(media[1:])
        return True


envoi.DOUTE_S, envoi.DOUTE_DEFAUT_S = {}, 0.05
envoi.REGARD_S, envoi.VISIBLE_DEFAUT_S, envoi.VISIBLE_S = 0.01, 0.05, {"mp4": 5}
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
check("l'envoi ne se propose que pour les models branchées", '"envoi": ["alicia", "amelia", "emma", "julia", "lola"]' in h)
check("uniquement les comptes MYM, jamais un OnlyFans", not set(envoi.comptes().values()) & set(__import__("revenus_segments").COMPTES_OF)
      and envoi.comptes() == {"alicia": 2896, "amelia": 769, "emma": 1733, "julia": 679, "lola": 1116})
check("un « ☑ Tout » par tenue (Feed et Personnalisé d'Emma et de Lola)", h.count('class="tns-t"') == 4)
check("les autres rôles : ni rond ni envoi", "sel-cb" not in ts.rendu_html("fr") and '"envoi": []' in ts.rendu_html("fr"))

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
# en file (31/12/2026) : un envoi lancé pendant un autre attend son tour
n = len(mp.recu)
r1 = envoyer(nouveau="FILE A", photos=["id2"])
fa = str(r1.json["dossier"]["id"])
r2 = envoyer(dossier=fa, photos=["id2", "id3"])
r3 = envoyer(dossier="7", photos=["id4"])
d = c.get("/tenues/mypuls/etat?model=emma").json
check("pendant un envoi, le suivant est accepté et attend en file",
      [r2.status_code, r3.status_code] == [200, 200] and d["envoi"]["etat"] == "en_cours" and [x["dossier"] for x in d["file"]] == ["FILE A", "FEED"])
c.post("/tenues/mypuls/agir", json={"model": "emma", "envoi": d["file"][1]["id"], "action": "arreter"})
passe()
check("la file part dans l'ordre, sans renvoyer ce que l'envoi d'avant a mis dans le dossier, ni ce qui a été retiré de la file",
      [x[1:] for x in mp.recu[n:]] == [(fa, SRC["id2"]["nom"]), (fa, SRC["id3"]["nom"])])
n = len(mp.recu)
check("photo inconnue, aucune photo, dossier disparu : refusés",
      [envoyer(dossier="7", photos=p).status_code for p in (["idL"], [])] + [envoyer(dossier="99", photos=["id2"]).status_code] == [400] * 3)
check("une autre model que celles branchées : refusée", c.get("/tenues/mypuls/dossiers?model=sarah").status_code == 400)
passe()
check("rien n'est parti pour ces refus", len(mp.recu) == n)

def _vieillir():
    # relire() laisse tranquille ce qui vient d'être envoyé pendant sa lecture
    d = json.loads(envoi.FICHIER.read_text())
    for v in d["envoyes"]["emma"]["8"].values():
        v["quand"] = 1
    envoi.FICHIER.write_text(json.dumps(d))


def _la():
    return sorted(json.loads(envoi.FICHIER.read_text())["envoyes"]["emma"]["8"])


_vieillir()
avant = _la()
envoi.relire("emma", "8", mp)
check("dossier inchangé : tout reste « déjà là »", _la() == avant and len(avant) >= 3)
mp.illisible = True
mp.retires = set(range(1, 99))
envoi.relire("emma", "8", mp)
check("dossier illisible : rien n'est oublié", _la() == avant)
mp.illisible = False
# les envois d'avant ce correctif : pas de numéro, seulement « clé|repère »
VRAI = envoi.FICHIER.read_text()


def _vieux(ids, page=48):
    d = json.loads(VRAI)
    d["envoyes"]["emma"]["8"] = {k: {"media": f"c|{n}", "quand": 1} for k, n in (("a", 0), ("b", 10), ("c", 20))}
    envoi.FICHIER.write_text(json.dumps(d))
    faux, envoi.PAGE = FauxMyPuls(), page
    faux.contenu = lambda c, d: [{"id": n} for n in ids]
    envoi.relire("emma", "8", faux)
    envoi.PAGE = 48
    return "".join(_la())


check("sans numéro : chacune reconnue entre son repère et le suivant",
      [_vieux(x) for x in ([10, 20, 30], [10, 30], [20], [])] == ["abc", "ac", "b", ""])
check("lecture pleine : les plus anciennes, peut-être plus loin, restent « déjà là »", _vieux([30, 40], page=2) == "abc")
# OnlyFans : pas de numéro, et MyPuls peut montrer le dossier vide par retard
# (52 photos du FEED de Lexie oubliées le 30/12/2026)
d0 = json.loads(VRAI)
d0["envoyes"]["emma"]["8"] = {k: {"media": f"c|{n}", "quand": 1} for k, n in (("a", 0), ("b", 10), ("c", 20))}
envoi.FICHIER.write_text(json.dumps(d0))
faux = FauxMyPuls()
faux.contenu = lambda c, d: []
faux._est_of = lambda c: True
envoi.relire("emma", "8", faux)
check("OnlyFans, dossier vu vide : rien n'est oublié", "".join(_la()) == "abc")
envoi.FICHIER.write_text(VRAI)
mp.retires = {json.loads(VRAI)["envoyes"]["emma"]["8"]["id1"]["numero"]}
envoi.relire("emma", "8", mp)
check("une seule retirée dans MyPuls : elle seule repart", len(_la()) == len(avant) - 1)
mp.retires = set(range(1, 99))
n = len(mp.recu)
envoyer(dossier="8", photos=["id1", "id4"])
passe()
check("dossier vidé dans MyPuls : les photos repartent", [x[2] for x in mp.recu[n:]] == [SRC["id1"]["nom"], SRC["id4"]["nom"]])
mp.retires = set()
vus, lent = [], mp.envoyer


def _suivi(compte, dossier, nom, octets):
    for mp.avance in (0, 40):
        vus.append(next(p for p in envoi.etat("emma")["envoi"]["photos"] if p["etat"] == "envoi")["pct"])
    return lent(compte, dossier, nom, octets)


mp.envoyer = _suivi
envoyer(nouveau="POURCENT", photos=["id1"])
passe()
mp.envoyer, n = lent, len(mp.recu)
check("l'écran lit le pourcentage du fichier en route, jamais écrit dans la file", vus == [0, 40] and '"pct"' not in envoi.FICHIER.read_text())

d = json.loads(envoi.FICHIER.read_text())
d["envois"][-1].update(etat="en_cours", photos=[{"id": "id2", "nom": SRC["id2"]["nom"], "etat": "envoi"}])
envoi.FICHIER.write_text(json.dumps(d))
envoi.au_demarrage()
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
check("site coupé pendant une photo, sans repère : il demande, il ne renvoie pas seul", e["etat"] == "arrete" and len(mp.recu) == n)

# une vidéo lente au milieu : la photo d'après attend qu'elle soit visible
SRC["idV"] = {"cat": "Feed", "tenue": "Blanc 1", "nom": "Blanc 1 - Feed 05.mp4"}
td.REGISTRE.write_text(json.dumps({"emma": {"sources": SRC}}))
c.post("/tenues/mypuls/agir", json={"model": "emma", "envoi": e["id"], "action": "arreter"})
noms = [SRC[i]["nom"] for i in ("id3", "idV", "id2")]
mp.journal, mp.lent = [], {noms[1]: 40}
envoyer(nouveau="ORDRE", photos=["id3", "idV", "id2"])
passe()
check("le suivant ne part qu'une fois le précédent visible, même derrière une vidéo lente",
      mp.journal == [m + n for n in noms for m in ("part ", "vu ")])

mp.d.append({"id": 19, "nom": "LENT", "n": 0})
mp.jamais, mp.journal, n = {noms[0]}, [], len(mp.recu)
envoyer(dossier="19", photos=["id3", "id2"])
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
check("reçue mais jamais montrée : arrêt, elle est nommée, la suivante ne part pas",
      e["etat"] == "arrete" and noms[0] in e["raison"] and len(mp.recu) == n + 1)
mp.jamais = set()
c.post("/tenues/mypuls/agir", json={"model": "emma", "envoi": e["id"], "action": "reprendre"})
passe()
check("« Réessayer » reprend au même endroit, sans la renvoyer", [x[2] for x in mp.recu[n:]] == [noms[0], noms[2]])

d = json.loads(envoi.FICHIER.read_text())
d["envoyes"]["emma"].pop("19")
d["envois"][-1].update(etat="en_cours", photos=[{"id": "id3", "nom": noms[0], "etat": "envoi", "media": f"m{n + 1}"}])
envoi.FICHIER.write_text(json.dumps(d))
n = len(mp.recu)
envoi.au_demarrage()
passe()
check("coupure après réception : il reprend seul, sans double",
      c.get("/tenues/mypuls/etat?model=emma").json["envoi"]["etat"] == "fini" and len(mp.recu) == n)

def coupe(**k):
    d = json.loads(envoi.FICHIER.read_text())
    d["envoyes"]["emma"].pop("7", None)
    d["envois"][-1].update(etat="en_cours", dossier={"id": "7", "nom": "FEED"}, photos=[
        dict({"id": "id3", "nom": noms[0], "etat": "envoi"}, **k), {"id": "id2", "nom": noms[2], "etat": "attente"}])
    envoi.FICHIER.write_text(json.dumps(d))
    n = len(mp.recu)
    envoi.au_demarrage()
    passe()
    return c.get("/tenues/mypuls/etat?model=emma").json["envoi"]["etat"], [x[2] for x in mp.recu[n:]]


check("site coupé, photo arrivée quand même : pas renvoyée, la suite part seule", coupe(repere=len(mp.recu) - 1) == ("fini", [noms[2]]))
check("site coupé, photo pas arrivée : elle repart, puis la suite", coupe(repere=len(mp.recu)) == ("fini", [noms[0], noms[2]]))

mp.d.append({"id": 20, "nom": "DOUTE", "n": 0})
mp.perdue, n = {noms[0]}, len(mp.recu)
envoyer(dossier="20", photos=["id3", "id2"])
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
arret = e["etat"] == "arrete" and noms[0] in e["raison"]
c.post("/tenues/mypuls/agir", json={"model": "emma", "envoi": e["id"], "action": "reprendre"})
passe()
check("réponse perdue à la fin : arrêt, puis « Réessayer » ne fait pas de double",
      arret and [x[2] for x in mp.recu[n:]] == [noms[0], noms[2]])

# --- désactiver des photos pour l'envoi
role["admin"] = False
check("désactiver : accès complet seulement", c.post("/tenues/desactiver", json={"model": "emma", "photos": ["id2"], "off": True}).status_code == 403)
role["admin"] = True
r = c.post("/tenues/desactiver", json={"model": "emma", "photos": ["id2"], "off": True})
check("désactiver : tout de suite, gardé à part (ni registre ni Drive)", r.status_code == 200 and r.json["off"] == ["id2"]
      and "id2" in json.loads(ts.DESACTIVEES.read_text())["emma"] and "off" not in json.loads(td.REGISTRE.read_text())["emma"]["sources"]["id2"])
check("désactiver : une photo inconnue est refusée avec une phrase",
      c.post("/tenues/desactiver", json={"model": "emma", "photos": ["zz"], "off": True}).json["erreur"])
h = ts.rendu_html("fr", True)
bloc = h[h.index('data-id="id2"') - 200:h.index('data-id="id2"') + 900]
check("désactivée : grise et marquée, à sa place, le bouton la réactive",
      'class="tns-v off"' in bloc and 'class="tns-om">Désactivée' in bloc and 'class="tns-o" aria-pressed="true"' in bloc
      and h.count('class="tns-o"') == h.count('class="sel-cb"'))
check("les autres rôles la voient grise, sans bouton", 'class="tns-v off"' in ts.rendu_html("fr") and 'class="tns-o"' not in ts.rendu_html("fr"))
n = len(mp.recu)
r = envoyer(nouveau="SANS-ID2", photos=["id1", "id2", "id3"])
passe()
e = c.get("/tenues/mypuls/etat?model=emma").json["envoi"]
check("à l'envoi : la désactivée ne part pas, et l'envoi le dit",
      r.status_code == 200 and r.json["desactivees"] == 1 and e.get("desactivees") == 1
      and [x[2] for x in mp.recu[n:]] == [SRC["id1"]["nom"], SRC["id3"]["nom"]] and "id2" not in [p["id"] for p in e["photos"]])
n = len(mp.recu)
r = envoyer(nouveau="RIEN", photos=["id2"])
passe()
check("toutes désactivées : refusé avec une phrase, aucun dossier créé, rien ne part",
      r.status_code == 400 and "désactivées" in r.json["erreur"] and len(mp.recu) == n and not any(x["nom"] == "RIEN" for x in mp.d))
c.post("/tenues/desactiver", json={"model": "emma", "photos": ["id2"], "off": False})
check("réactivée : de nouveau normale", 'class="tns-v off"' not in ts.rendu_html("fr", True) and json.loads(ts.DESACTIVEES.read_text())["emma"] == {})

# l'historique est borné sans toucher à la file (31/12/2026) : la coupe aux 30
# dernières lignes emportait un envoi qui attendait encore son tour
d0 = json.loads(envoi.FICHIER.read_text())
d0["envois"] = []
d0["envoyes"].setdefault("lola", {})["777"] = {"idL": "m0"}       # déjà dans ce dossier : ces envois-là finissent au dépôt
envoi.FICHIER.write_text(json.dumps(d0))
att = envoi.deposer("emma", {"id": "900", "nom": "ATTEND"}, ["id1"], par="t", connues={"id1": "A1.jpg"})
suiv = envoi.deposer("emma", {"id": "901", "nom": "ATTEND 2"}, ["id2"], par="t", connues={"id2": "A2.jpg"})
for _ in range(envoi.GARDES + 5):
    envoi.deposer("lola", {"id": "777", "nom": "PLEIN"}, ["idL"], par="t", connues={"idL": "L.jpg"})
d1 = json.loads(envoi.FICHIER.read_text())["envois"]
check("35 envois finis déposés après eux : l'envoi en cours et l'envoi en file sont toujours là",
      [(x["id"], x["etat"]) for x in d1 if x["model"] == "emma"] == [(att, "en_cours"), (suiv, "file")])
check("l'historique des envois finis, lui, reste borné", sum(x["etat"] == "fini" for x in d1) == envoi.GARDES)
n = len(mp.recu)
passe()
check("… et ils partent ensuite, dans l'ordre", [x[1:] for x in mp.recu[n:]] == [("900", "A1.jpg"), ("901", "A2.jpg")])

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
