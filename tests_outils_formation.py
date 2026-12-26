# -*- coding: utf-8 -*-
"""Outils formation et cas pratiques. Discord est faux, rien dans data/.
    python tests_outils_formation.py
"""
import json as js
import sys
import tempfile
from pathlib import Path

import demandes_custom
import fiches_chatteurs
import outils_formation as of
import pointage_discord as pt
import verif_discord as vd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


of.ETAT = Path(tempfile.mkdtemp()) / "o.json"
demandes_custom.etat = lambda: {"salons": {"categorie": "77"}}
APPELS, REPONSES, CODES = [], [], []


def api(m, c, json=None, data=None, files=None):
    APPELS.append((m, c, json or (js.loads(data["payload_json"]) if data else None), files))
    return (200, {"id": "900"}) if m == "GET" else (CODES.pop(0) if CODES else 200, {"id": str(100 + len(APPELS))})


pt._api, pt.guilde = api, lambda: "42"
vd._EN_FOND = lambda f: f()
vd.app_de_reponse = lambda c, *a: "1"
vd.api = lambda m, c, json=None, **k: (REPONSES.append(json["content"]) or 200, {})
fiches_chatteurs._telecharger = lambda p: b"video"

of.un_tour()
crees = [j for m, c, j, f in APPELS if c.endswith("/channels")]
verifier("deux outils dans OUTILS", [j["name"] for j in crees] == ["🎓・outil-formation", "🎯・outil-cas-pratiques"] and all(j["parent_id"] == "77" for j in crees))
verifier("vus de lui seul", all([o["id"] for o in j["permission_overwrites"]] == ["42", "900", of.PROPRIETAIRE] for j in crees))
APPELS.clear(); of.un_tour()
verifier("deuxieme passage : rien", not APPELS)


def clic(type_, cid, uid=of.PROPRIETAIRE, **data):
    return of.traiter({"type": type_, "token": "t", "data": {"custom_id": cid, **data}, "member": {"user": {"id": uid}, "permissions": "8"}})


def envoi(k, video=None, **ch):
    APPELS.clear(); REPONSES.clear()
    comps = [{"component": {"custom_id": a, "value": b}} for a, b in ch.items()] + [{"component": {"custom_id": "video", "values": ["5"] if video else []}}]
    return clic(5, f"ofo:envoi:{k}", components=comps, resolved={"attachments": {"5": video}} if video else {})


verifier("un autre, meme administrateur : refuse", "réservé" in clic(3, "ofo:ajout:cas", "1")["data"]["content"] and "réservé" in clic(5, "ofo:envoi:cas", "1")["data"]["content"])
verifier("un autre module : None", clic(3, "cst:nouveau") is None)
for k in of.TYPES:
    c = clic(3, f"ofo:ajout:{k}")["data"]["components"]
    verifier(f"formulaire {k} : dans les limites de Discord", len(c) <= 5 and all(len(x["label"]) <= 45 and len(x.get("description") or "") <= 100 for x in c))
V = {"filename": "vente.mp4", "size": 5_000_000, "content_type": "video/mp4", "url": "u"}
r = envoi("cas", V, titre="Pourquoi il n’a pas vendu", situation="Le fan demande le prix", conseil="Trop tôt", lien="")
j, f = APPELS[0][2], APPELS[0][3]
verifier("le cas : video et explication, dans cas-pratiques", r["type"] == 5 and of.TYPES["cas"]["vers"] in APPELS[0][1] and f["files[0]"][:2] == ("vente.mp4", b"video")
         and "Le fan demande le prix" in j["embeds"][0]["description"] and "Trop tôt" in j["embeds"][0]["description"] and "✅" in REPONSES[0])
envoi("cas", {**V, "size": 40 * 1048576}, titre="T", situation="S")
verifier("video trop lourde : le texte part, et c'est dit", len(APPELS) == 1 and not APPELS[0][3] and "40 Mo" in REPONSES[0])
CODES[:] = [413]; envoi("cas", V, titre="T", situation="S")
verifier("refusee par Discord pour son poids : pareil", len(APPELS) == 2 and not APPELS[1][3] and "trop lourde" in REPONSES[0])
envoi("formation", titre="Bien démarrer", texte="Dis bonjour", lien="youtu.be/abc")
verifier("la formation avec un lien, dans formations", of.TYPES["formation"]["vers"] in APPELS[0][1] and APPELS[0][2]["content"] == "https://youtu.be/abc" and APPELS[0][2]["embeds"][0]["description"] == "Dis bonjour")
verifier("sans explication : rien ne part", "manque" in envoi("cas", titre="T", situation=" ")["data"]["content"] and not APPELS)
CODES[:] = [500]; envoi("cas", titre="T", situation="Mon long texte")
verifier("Discord en panne : son texte est rendu", "Mon long texte" in REPONSES[0])
envoi("cas", titre="T", situation="x" * 1900, conseil="y" * 1900)
verifier("textes les plus longs : entiers", len(APPELS[0][2]["embeds"][0]["description"]) < 4096)

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
