# -*- coding: utf-8 -*-
"""Vérifications de playground_web, sans réseau et sans vraies données.

python tests_playground.py
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from flask import Flask

import playground_web as pg

T = Path(tempfile.mkdtemp(prefix="pg-"))
pg.DATA = T
rate = [0, 0]


def ok(c, quoi):
    rate[0 if c else 1] += 1
    print(("  OK  " if c else "ÉCHEC ") + quoi)


demandes, panne, rep = [], [], [{"type": "text", "content": "coucou", "moteur": "pc"}]


def faux(quoi, corps=None, delai=20):
    if panne:
        raise RuntimeError(panne[0])
    if quoi == "infos":
        return {"nom": "Lola", "regles": "REGLES", "photos": {}}
    demandes.append(corps)
    pendant and pendant.pop()()
    return rep[0]


pendant = []
vrai, pg._cerveau = pg._cerveau, faux
PROPRIO = [True]
app = Flask(__name__)
pg.register(app, {"is_auth": lambda: True, "is_proprio": lambda: PROPRIO[0]})
c = app.test_client()


def api(q, **j):
    return c.post("/playground/api/" + q, json=j).get_json()


t = c.get("/playground").get_data(as_text=True)
js = T / "p.js"
js.write_text(re.search(r"<script>(.*)</script>", t, re.S).group(1), encoding="utf-8")
if shutil.which("node"):
    ok(subprocess.run(["node", "--check", str(js)], capture_output=True).returncode == 0, "script valide")
PROPRIO[0] = False
ok(c.get("/playground").status_code == 302 and c.post("/playground/api/lire", json={}).status_code == 403, "un autre admin n'entre pas")
PROPRIO[0] = True

d = api("lire")
ok(d["convs"] == [{"n": 1, "M": []}] and d["infos"]["regles"] == "REGLES", "page vide au départ, avec les règles du vrai Bamboula")
d = api("envoyer", n=1, x="salut")
M = d["convs"][0]["M"]
ok([m["q"] for m in M] == ["moi", "elle"] and M[1]["par"] == "pc" and d["en_cours"] == [], "il écrit, elle répond")
r = demandes[-1]["reglages"]
ok(r == {"consignes": [], "photosOff": [], "regles": ""}, "sans réglage, le vrai Bamboula tel quel")
ok(api("neuf")["n"] == 2 and api("neuf")["n"] == 2, "nouvelle conversation, sans en empiler de vides")

rep[0] = {"type": "text", "content": "autre", "moteur": "kimi"}
d = api("rejouer", n=1, i=1, note="plus taquine")
M = next(k for k in d["convs"] if k["n"] == 1)["M"]
ok(M[1]["x"] == "autre" and M[1]["r"] == 1 and demandes[-1]["refus"] == {"reponse": "coucou", "note": "plus taquine"}, "commentaire puis réponse refaite")
ok(d["retenir"] == ["plus taquine"] and demandes[-1]["reglages"]["consignes"] == ["plus taquine"], "le commentaire est retenu")
api("envoyer", n=2, x="yo")
ok("plus taquine" in demandes[-1]["reglages"]["consignes"], "et il sert dans les autres conversations")

rep[0] = {"type": "image", "content": "https://x/a.jpg", "moteur": ""}
api("envoyer", n=1, x="une photo ?")
rep[0] = {"type": "text", "content": "hihi"}
api("envoyer", n=1, x="t'es belle")
ok([m["content"] for m in demandes[-1]["messages"]] == ["salut", "autre", "une photo ?", "t'es belle"], "la photo n'est pas donnée au cerveau, comme sur ChatNow")
d = api("revenir", n=1, i=3)
ok(d["texte"] == "une photo ?" and len(next(k for k in d["convs"] if k["n"] == 1)["M"]) == 2, "retour en arrière : la suite est retirée, son texte revient")

panne.append("Bamboula ne répond pas")
ok(api("envoyer", n=1, x="allo")["erreur"] == "Bamboula ne répond pas" and api("lire")["panne"], "panne dite clairement, la page s'ouvre quand même")
panne.clear()
ok(next(k for k in api("lire")["convs"] if k["n"] == 1)["M"][-1]["x"] == "allo", "son message n'est pas perdu")
ok(next(k for k in api("reessayer", n=1)["convs"] if k["n"] == 1)["M"][-1]["x"] == "hihi", "réessayer répond au même message")
ok(not api("reessayer", n=1)["ok"], "pas deux réponses au même message")

d = api("regler", actif=True, regles="mes règles", retenir=[" a ", ""], choix={"longueur": "Très courte", "invite": "Au 8e message", "photos": "Jamais", "ton": "pirate"}, photos_off=["corps/a.jpg"])
api("envoyer", n=2, x="et toi")
r = demandes[-1]["reglages"]
ok(r["inviteAt"] == 8 and r["photos"] == "jamais" and r["regles"] == "mes règles" and r["photosOff"] == ["corps/a.jpg"] and "a" in r["consignes"] and any("8 mots" in x for x in r["consignes"]), "ses réglages arrivent au cerveau")
ok(d["choix"]["ton"] == "Comme d'habitude", "un choix inconnu est refusé")
api("regler", actif=False, regles="mes règles", retenir=["a"], choix={})
api("envoyer", n=2, x="re")
ok(demandes[-1]["reglages"] == {} and api("lire")["regles"] == "mes règles", "désactivé : le vrai Bamboula, sans perdre ses réglages")


def pendant_ce_temps():
    ok(not api("envoyer", n=2, x="vite")["ok"] and not api("revenir", n=2, i=0)["ok"], "rien ne bouge pendant qu'elle écrit")


pendant.append(pendant_ce_temps)
api("envoyer", n=2, x="long")

(T / "playground.json").write_text("{casse", encoding="utf-8")
for f in T.glob("playground.json.*"):
    f.unlink()
r = c.post("/playground/api/envoyer", json={"n": 1, "x": "x"})
ok(r.status_code == 502 and (T / "playground.json").read_text(encoding="utf-8") == "{casse", "fichier abîmé : on s'arrête au lieu de l'écraser")
k = pg._cle()
ok(len(k) == 64 and pg._cle() == k and (T / "playground.cle").stat().st_mode & 0o77 == 0, "clé créée une fois, lisible par le site seul")
pg.CERVEAU = "http://127.0.0.1:9"
try:
    vrai("infos")
except RuntimeError as e:
    ok(str(e) == "Bamboula ne répond pas", "cerveau éteint : dit en clair")
print(f"\n{rate[0]} OK, {rate[1]} échec(s)")
shutil.rmtree(T, ignore_errors=True)
sys.exit(bool(rate[1]))
