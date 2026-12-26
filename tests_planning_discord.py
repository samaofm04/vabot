# -*- coding: utf-8 -*-
"""Le planning des chatteurs sur Discord. Discord est faux, rien dans data/.
    python tests_planning_discord.py
"""
import copy
import io
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

import chatting
import planning_discord as pl
import pointage_discord as pt

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


T = Path(tempfile.mkdtemp())
pl.ETAT = T / "p.json"
APPELS, CODE = [], {}


def api(m, c, json=None, data=None, files=None):
    APPELS.append((m, c, json or __import__("json").loads(data["payload_json"]), files))
    return CODE.get(m, 200), {"id": str(100 + len(APPELS))}


pt._api = api
S = "2026-12-21"


def ligne(nom, creneau, off="", modele="", ok=True, **pres):
    return {"id": nom, "pseudo": nom, "creneau": creneau, "off": off, "modele": modele, "statut": "Nouveau",
            "roles_etat": "ok" if ok else "perdu", "presence_by_week": {S: {**chatting._empty_presence(), **pres}} if pres else {}}


EDTS = [{"id": "a", "name": "Planning MYM", "rows": [ligne("Odin", "14h-20h", "Mardi", "Julia+Emma", lun="Absent"),
                                                      ligne("Jerry", "02h-08h", "Samedi", jeu="Present+Coupure", sam="Retard"),
                                                      ligne("Parti", "02h-08h", ok=False)]},
        {"id": "b", "name": "Planning OnlyFans", "rows": [ligne("Mazid", "20h-02h", "FULLTIME")]},
        {"id": "c", "name": "Planning Managers", "kind": "manager", "rows": [ligne("Boya", "9h-18h")]}]
chatting.list_edts = lambda: EDTS

l = pl.lignes(EDTS[0], S)
verifier("les lignes du site : sans role = absente, rangees par horaire", [x["nom"] for x in l] == ["Jerry", "Odin"])
verifier("le jour de repos est ecrit dans la case", l[1]["jours"][1] == ["OFF"] and l[1]["jours"][2] == ["Present"])
verifier("une absence, une journee partagee", l[1]["jours"][0] == ["Absent"] and l[0]["jours"][3] == ["Present", "Coupure"])
verifier("un jour de repos travaille : ce qui a ete note gagne", l[0]["jours"][5] == ["Retard"])
verifier("les titres, d'un mois a l'autre", pl.titre(S) == "semaine du 21 au 27 décembre" and pl.titre("2026-12-28") == "semaine du 28 décembre au 3 janvier")

t = datetime(2026, 12, 26, 20, 0)
r = pl.un_tour(t)
verifier("cette semaine et la suivante, OF et MYM, sans les managers", set(r) == {"MYM|2026-12-21", "MYM|2026-12-28", "OF|2026-12-21", "OF|2026-12-28"}
         and set(r.values()) == {"posé"} and len(APPELS) == 4)
verifier("chacun dans son salon, la semaine en cours d'abord", all(("OnlyFans" in a[2]["embeds"][0]["title"]) == (pl.SALONS["OF"] in a[1]) for a in APPELS)
         and "21 au 27" in APPELS[0][2]["embeds"][0]["title"])
verifier("personne n'est notifie", all(a[2]["allowed_mentions"] == {"parse": []} for a in APPELS))
verifier("une vraie image", Image.open(io.BytesIO(APPELS[0][3]["files[0]"][1])).width > 1200)
APPELS.clear(); pl.un_tour(t)
verifier("rien n'a change : rien ne part", not APPELS)
EDTS[1]["rows"][0]["presence_by_week"] = {S: {**chatting._empty_presence(), "ven": "Absent"}}; pl.un_tour(t)
verifier("un changement sur le site : cette image seule, sur place", [(a[0], pl.SALONS["OF"] in a[1]) for a in APPELS] == [("PATCH", True)])
APPELS.clear(); garde = copy.deepcopy(EDTS[1]["rows"]); EDTS[1]["rows"] = []
verifier("planning vide : le dernier reste", "rien touché" in pl.un_tour(t)["OF|2026-12-21"] and not APPELS)
EDTS[1]["rows"] = garde; vieux = pl.etat()["MYM|2026-12-21"]; r = pl.un_tour(datetime(2026, 12, 28, 9, 0))
verifier("lundi : la semaine finie ne bouge plus, une nouvelle arrive", r.get("MYM|2027-01-04") == "posé" and "MYM|2026-12-21" not in r and pl.etat()["MYM|2026-12-21"] == vieux)
CODE["PATCH"] = 403; EDTS[1]["rows"][0]["modele"] = "Lola"
verifier("refus de Discord : dit, et refait ensuite", pl.un_tour(datetime(2026, 12, 28, 9, 0))["OF|2026-12-28"] == "erreur" and not CODE.clear()
         and pl.un_tour(datetime(2026, 12, 28, 9, 0))["OF|2026-12-28"] == "posé")

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
