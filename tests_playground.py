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
ok(d["convs"] == [{"n": 1, "p": 1, "M": []}] and d["infos"]["regles"] == "REGLES", "page vide au départ, avec les règles du vrai Bamboula")
d = api("envoyer", n=1, x="salut")
M = d["convs"][0]["M"]
ok([m["q"] for m in M] == ["moi", "elle"] and M[1]["par"] == "pc" and d["en_cours"] == [], "il écrit, elle répond")
r = demandes[-1]["reglages"]
ok(not r["consignes"] and not r["regles"] and "plateforme" not in r and r["perso"] == {"nom": "", "age": "", "ville": "", "bio": "", "coffre": ""}, "sans réglage, le vrai Bamboula tel quel")
ok(api("neuf")["n"] == 2 and api("neuf")["n"] == 2, "nouvelle conversation, sans en empiler de vides")

rep[0] = {"type": "text", "content": "autre", "moteur": "kimi"}
d = api("rejouer", n=1, i=1, note="plus taquine")
M = next(k for k in d["convs"] if k["n"] == 1)["M"]
ok(M[1]["x"] == "autre" and M[1]["r"] == 1 and demandes[-1]["refus"] == {"reponse": "coucou", "note": "plus taquine"}, "commentaire puis réponse refaite")
ok(d["persos"][0]["retenir"] == ["plus taquine"] and demandes[-1]["reglages"]["retenir"] == ["plus taquine"], "le commentaire est retenu")
api("envoyer", n=2, x="yo")
ok("plus taquine" in demandes[-1]["reglages"]["retenir"], "et il sert dans les autres conversations")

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
ok(r["inviteAt"] == 8 and r["photos"] == "jamais" and r["regles"] == "mes règles" and r["photosOff"] == ["corps/a.jpg"] and r["retenir"] == ["a"] and any("8 mots" in x for x in r["consignes"]), "ses réglages arrivent au cerveau")
ok(d["persos"][0]["choix"]["ton"] == "Comme d'habitude", "un choix inconnu est refusé")
api("regler", actif=False, regles="mes règles", retenir=["a"], choix={})
api("envoyer", n=2, x="re")
ok(demandes[-1]["reglages"] == {} and api("lire")["persos"][0]["regles"] == "mes règles", "désactivé : le vrai Bamboula, sans perdre ses réglages")


def pendant_ce_temps():
    ok(not api("envoyer", n=2, x="vite")["ok"] and not api("revenir", n=2, i=0)["ok"], "rien ne bouge pendant qu'elle écrit")


pendant.append(pendant_ce_temps)
api("envoyer", n=2, x="long")

# --- personnages, plateforme, photos, relance
api("regler", p=1, actif=True, nom="Lola", ajouts={"ton": ["Jalouse"], "plateforme": ["Signal"]}, choix={"ton": "Jalouse"})
d = api("neuf", p=1)
n = d["n"]
d = api("perso", n=n, p=1, nom="Emma")
e = d["persos"][1]
ok(e["nom"] == "Emma" and e["choix"]["ton"] == "Jalouse" and next(k for k in d["convs"] if k["n"] == n)["p"] == 2, "nouveau personnage, avec les réglages du premier")
ok("18" in api("regler", p=2, nom="Emma", age="17")["erreur"] and "prénom" in api("regler", p=2, nom="")["erreur"], "moins de 18 ans ou sans prénom : refusé")
base = dict(p=2, actif=True, nom="Emma", age="24", ville="Lyon", bio="serveuse", ajouts=e["ajouts"], choix=e["choix"])
ok("pseudo Snapchat" in api("regler", **base, plateforme="Snapchat")["erreur"], "autre plateforme sans pseudo : dit clairement")
api("regler", **base, plateforme="Snapchat", pseudos={"Snapchat": "@emma.sn"})

import base64, io
from PIL import Image


def img(fmt="PNG"):
    b = io.BytesIO()
    Image.new("RGB", (2400, 1200), "red").save(b, fmt)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


api("photo", p=2, type="visage", img=img())
d = api("photo", p=2, type="invite:Snapchat", img=img("JPEG"))
f = d["persos"][1]["photos"]["visage"][0]
r = c.get("/playground/photo/" + f)
ok(r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (1600, 800), "photo ajoutée, réduite et servie")
PROPRIO[0] = False
ok(c.get("/playground/photo/" + f).status_code == 403, "ses photos ne sont servies qu'à lui")
PROPRIO[0] = True
ok(c.get("/playground/photo/..%2Fplayground.cle").status_code == 404, "pas d'autre fichier par cette adresse")
ok("illisible" in api("photo", p=2, type="corps", img="data:image/png;base64," + base64.b64encode(b"<svg onload=x>").decode())["erreur"] and "type" in api("photo", p=2, type="../x", img=img())["erreur"], "faux fichier et faux type refusés")
rep[0] = {"type": "text", "content": "viens sur Snapchat emma.sn", "photo": "/playground/photo/" + d["persos"][1]["photos"]["invite:Snapchat"][0]}
d = api("envoyer", n=n, x="salut")
r = demandes[-1]["reglages"]
ok(r["perso"] == {"nom": "Emma", "age": "24", "ville": "Lyon", "bio": "serveuse", "coffre": "playground-2"} and r["plateforme"] == {"nom": "Snapchat", "pseudo": "emma.sn"}, "identité et plateforme arrivent au cerveau")
ok("Façon de parler : Jalouse" in r["consignes"] and r["photosPlus"]["visage"] == ["/playground/photo/" + f] and len(r["photosInvite"]) == 1, "ses choix et ses photos aussi")
M = next(k for k in d["convs"] if k["n"] == n)["M"]
ok([m["q"] for m in M] == ["moi", "elle", "photo"], "l'invitation part avec sa photo")
d = api("rejouer", n=n, i=2)
ok([m["q"] for m in next(k for k in d["convs"] if k["n"] == n)["M"]] == ["moi", "elle", "photo"], "rejouer refait le texte et la photo ensemble")
rep[0] = {"type": "text", "content": "alors ton match ?"}
d = api("relancer", n=n)
M = next(k for k in d["convs"] if k["n"] == n)["M"]
ok(M[-1].get("rel") == 1 and demandes[-1]["relance"] is True, "relance")
d = api("rejouer", n=n, i=3, note="plus doux")
ok(len(next(k for k in d["convs"] if k["n"] == n)["M"]) == 4 and demandes[-1]["relance"] is True and d["persos"][1]["retenir"][-1] == "plus doux" and "plus doux" not in d["persos"][0]["retenir"], "relance rejouée, commentaire gardé pour ce personnage seulement")
d = api("corriger", n=n, i=1, x="viens on parle là-bas")
M = next(k for k in d["convs"] if k["n"] == n)["M"]
ok(M[1]["x"] == "viens on parle là-bas" and d["persos"][1]["exemples"] == [["salut", "viens on parle là-bas"]] and not d["persos"][0]["exemples"], "sa bonne réponse remplace et devient un exemple")
ok("Bamboula" in api("corriger", n=n, i=0, x="z")["erreur"], "son propre message ne se corrige pas")
api("regler", **{**base, "choix": {**e["choix"], "emojis": "Peu", "ecriture": "Comme un SMS"}}, pseudos={"Snapchat": "emma.sn"}, plateforme="Snapchat", interdits=["plaid", " plaid ", ""], accroches=["viens"], relances=["reviens"], moment="dans ton lit", exemples=[["cc", "coucou toi"], ["", "x"], "faux"])
api("envoyer", n=n, x="ok")
r = demandes[-1]["reglages"]
ok(r["forme"] == {"emojis": "peu", "sms": True} and r["moment"] == "dans ton lit" and r["interdits"] == ["plaid"] and r["accroches"] == ["viens"] and r["relances"] == ["reviens"] and r["exemples"] == [["cc", "coucou toi"]], "écriture, moment et exemples arrivent au cerveau")
d = api("regler", **{k: v for k, v in base.items()}, pseudos={"Snapchat": "emma.sn"}, plateforme="Snapchat")
ok(d["persos"][1]["interdits"] == ["plaid"] and d["persos"][1]["exemples"] and d["persos"][1]["moment"], "un vieil onglet n'efface pas les nouveaux réglages")
api("choisir", n=n, p=1)
api("envoyer", n=n, x="re")
ok(demandes[-1]["reglages"]["perso"]["nom"] == "Lola", "la conversation change de personnage")

# --- son IA Lab
ok("clé" in api("lab", p=1, url="https://abc.trycloudflare.com/v1")["erreur"] and "https" in api("lab", p=1, url="http://127.0.0.1:8790", cle="ia27-abcdef")["erreur"], "IA Lab : adresse et clé demandées")
r = c.post("/playground/api/lab", json={"p": 1, "url": "https://abc.trycloudflare.com/v1", "cle": "ia27-SECRETE"})
d = r.get_json()
ok(d["persos"][0]["cerveau"] == "lab" and d["lab"]["url"] == "https://abc.trycloudflare.com" and (T / "playground_lab.json").stat().st_mode & 0o777 == 0o600, "IA Lab branchée")
ok("SECRETE" not in r.get_data(as_text=True) + c.post("/playground/api/lire", json={}).get_data(as_text=True) + (T / "playground.json").read_text(), "sa clé ne ressort jamais")
api("envoyer", n=n, x="yo")
ok(demandes[-1]["reglages"]["lab"]["cle"] == "ia27-SECRETE" and demandes[-1]["reglages"]["lab"]["url"] == "https://abc.trycloudflare.com", "les réponses passent par son IA Lab")
ok("clé" in api("lab", p=1, url="https://autre.exemple.com")["erreur"], "la clé gardée ne part pas vers une autre adresse")
api("choisir", n=n, p=2)
api("envoyer", n=n, x="yo")
ok("lab" not in demandes[-1]["reglages"], "l'autre personnage garde le premier cerveau")

(T / "playground.json").write_text('{"actif": true, "regles": "vieux", "retenir": ["x"], "choix": {"ton": "Timide"}, "photos_off": [], "convs": [{"n": 1, "M": [{"q": "moi", "x": "cc", "h": "02:32"}]}]}', encoding="utf-8")
d = api("lire")
ok(d["persos"][0]["regles"] == "vieux" and d["persos"][0]["retenir"] == ["x"] and d["convs"][0]["M"][0]["x"] == "cc", "ses essais d'avant sont repris")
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
