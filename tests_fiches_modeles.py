# -*- coding: utf-8 -*-
"""Fiches des models. Discord et MYM sont faux, rien dans data/.
    python tests_fiches_modeles.py
"""
import base64
import io
import json as js
import sys
import tempfile
import threading
from pathlib import Path

from PIL import Image

import fiches_modeles as fm
import pointage_discord as pt

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


T = Path(tempfile.mkdtemp())
fm.ETAT, fm.PHOTOS = T / "f.json", T / "photos"
ROLES = {"1": "BOSS", "2": "MINI BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF", "12": "CHETTER MYM"}
APPELS, CODE, MEDIA, PANNE = [], {}, {"v": "a"}, [False]


def api(m, c, json=None, data=None, files=None):
    APPELS.append((m, c, json or js.loads((data or {}).get("payload_json", "{}")), files))
    return (200, {"id": "777"}) if m == "GET" else (CODE.get(m, 200), {"id": str(100 + len(APPELS))})


def page(cle, hote="media.prod-v2.mym.fans"):
    b = base64.b64encode(js.dumps({"key": cle}).encode()).decode()
    return f'<meta property="og:image" content="https://{hote}/medias/v2/{b}?Policy=x&amp;S=y"/>'


def telecharger(url):
    if PANNE[0]:
        raise OSError("coupé")
    if url.startswith("https://mym.fans/"):
        return page(f"medias/{url[17:]}/{MEDIA['v']}.jpg").encode()
    b = io.BytesIO()
    Image.new("RGB", (400, 700), (200, 80, 90)).save(b, "PNG")
    return b.getvalue()


class Direct:                                           # le fil de fond, tout de suite
    def __init__(self, target, args=(), daemon=None): self.f = lambda: target(*args)
    def start(self): self.f()


pt._api, pt.guilde, pt.roles, fm._telecharger = api, lambda: "42", lambda force=False: ROLES, telecharger
verifier("la cle de la photo se lit dans l'adresse", fm.lire_photo(page("m/x.jpg")) == ("m/x.jpg", fm.lire_photo(page("m/x.jpg"))[1]) and "&S=y" in fm.lire_photo(page("m/x.jpg"))[1])
verifier("une adresse hors de MYM est refusee", fm.lire_photo(page("x", "mym.fans.exemple.com")) is None and fm.lire_photo("<html>") is None)

r = fm.un_tour()
crees = [j for m, c, j, f in APPELS if c.endswith("/channels")]
verifier("un dossier, un salon par model", [j["name"] for j in crees] == [fm.CATEGORIE] + [f"📋・fiche-{n}" for n in ("emma", "alicia", "lola", "amelia", "julia")]
         and len({j.get("parent_id") for j in crees[1:]}) == 1)
verifier("lus par l'equipe, personne n'ecrit", all({o["id"] for o in j["permission_overwrites"][2:]} == set(ROLES)
         and all(int(o["deny"]) & pt.SEND for o in j["permission_overwrites"][2:]) and j["permission_overwrites"][0]["deny"] == str(pt.VIEW) for j in crees))
msgs = [(j, f) for m, c, j, f in APPELS if m == "POST" and c.endswith("/messages")]
verifier("cinq fiches : photo, texte d'attente, bouton", len(msgs) == 5 and all(f and j["embeds"][0]["image"]["url"] == "attachment://" + f["files[0]"][0]
         and j["embeds"][0]["description"] == fm.VIDE and j["components"][0]["components"][0]["custom_id"].startswith("fmd:modifier:") for j, f in msgs))
verifier("photo carree", Image.open(fm.PHOTOS / "emma.jpg").size == (900, 900))
APPELS.clear(); fm._VU.clear()
verifier("deuxieme passage : rien", set(fm.un_tour().values()) == {"inchangé"} and not APPELS)
MEDIA["v"] = "b"; fm.un_tour()
verifier("pas avant une heure", not APPELS)
fm._VU.clear(); fm.un_tour()
verifier("nouvelle photo : les messages changent sur place", len(APPELS) == 5 and {a[0] for a in APPELS} == {"PATCH"})
APPELS.clear(); fm._VU.clear(); PANNE[0] = True; fm.un_tour(); PANNE[0] = False
verifier("MYM coupe : la photo reste", not APPELS and (fm.PHOTOS / "emma.jpg").exists())


def clic(type_, cid, roles=("5",), **data):
    return fm.traiter({"type": type_, "data": {"custom_id": cid, **data}, "member": {"user": {"id": "9"}, "roles": list(roles), "permissions": "0"}})


def envoi(texte, nom="Emma", roles=("5",)):
    APPELS.clear()
    return clic(5, f"fmd:envoi:{nom}", roles, components=[{"type": 18, "component": {"custom_id": "texte", "value": texte}}])


vrai, threading.Thread = threading.Thread, Direct
verifier("chatteurs refuses, au bouton et a l'envoi", all("Réservé" in clic(3, "fmd:modifier:Emma", (x,))["data"]["content"]
         and "Réservé" in envoi("x", roles=(x,))["data"]["content"] for x in ("11", "12")) and not fm.etat()["fiches"]["Emma"].get("texte"))
verifier("boss, managers et mini-boss : oui", all(clic(3, "fmd:modifier:Emma", (x,))["type"] == 9 for x in ("1", "2", "3", "4", "5")))
verifier("un autre module : None", clic(3, "cst:nouveau") is None)
verifier("fiche vide : pas de texte d'attente dans la case", "value" not in clic(3, "fmd:modifier:Emma")["data"]["components"][0]["component"])
r = envoi("19 ans\nParis")
verifier("le texte part sur la fiche, avec sa photo", "✅" in r["data"]["content"] and len(APPELS) == 1 and APPELS[0][0] == "PATCH"
         and APPELS[0][2]["embeds"][0]["description"] == "19 ans\nParis" and APPELS[0][3])
verifier("le bouton rouvre le texte actuel", clic(3, "fmd:modifier:Emma")["data"]["components"][0]["component"]["value"] == "19 ans\nParis")
verifier("les autres fiches ne bougent pas", not fm.etat()["fiches"]["Lola"].get("texte"))
verifier("meme texte : rien", "Rien" in envoi("19 ans\nParis")["data"]["content"] and not APPELS)
envoi("")
verifier("videe par erreur : l'ancien texte est garde", fm.etat()["fiches"]["Emma"]["historique"][-1]["avant"] == "19 ans\nParis" and APPELS[0][2]["embeds"][0]["description"] == fm.VIDE)
verifier("formulaire illisible : rien n'est efface", "illisible" in clic(5, "fmd:envoi:Emma", components=[])["data"]["content"])
CODE["PATCH"] = 500; envoi("nouveau"); CODE.clear(); APPELS.clear()
verifier("Discord en panne : le passage suivant refait", fm.un_tour()["Emma"] == "posé")
CODE["PATCH"] = 404; envoi("encore"); CODE.clear()
verifier("message supprime : repose", [a[0] for a in APPELS] == ["PATCH", "POST"])
envoi("x" * 4000)
verifier("texte le plus long : entier", len(APPELS[0][2]["embeds"][0]["description"]) == 4000)
threading.Thread = vrai

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
