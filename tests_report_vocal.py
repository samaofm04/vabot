# -*- coding: utf-8 -*-
"""Verifications de report_vocal, sans Discord.

python tests_report_vocal.py
"""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pointage_discord as pt
import report_vocal as rv

ECHECS = []


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


tmp = Path(tempfile.mkdtemp())
rv.ETAT, rv.DOSSIER = tmp / "e.json", tmp / "j"
ROLES = {"1": "BOSS", "4": "MANAGER OF", "9": "CHATTER OF"}
MEMBRES = [{"user": {"id": rv.BOYA[0], "username": "b"}, "roles": ["1"]},
           {"user": {"id": rv.BOYA[1], "username": "b2"}, "roles": ["1"]},
           {"user": {"id": "20", "username": "enzo", "global_name": "Enzo"}, "roles": ["4"]},
           {"user": {"id": "21", "username": "esdras"}, "roles": ["4"]},
           {"user": {"id": "30", "username": "chatteur"}, "roles": ["9"]},
           {"user": {"id": "31", "username": "robot", "bot": True}, "roles": ["4"]}]
VOCAL, POSTS, CREES, PANNE, REFUS = {}, [], [], set(), [False]


def api(methode, chemin, **kw):
    c = kw.get("json")
    if "/voice-states/" in chemin:
        uid = chemin.split("/")[-1]
        if uid in PANNE:
            return 500, {"message": "x"}
        return (200, dict(VOCAL[uid], channel_id="7")) if uid in VOCAL else (404, {"code": 10065})
    if "/members" in chemin:
        return 200, MEMBRES
    if chemin.endswith("/users/@me"):
        return 200, {"id": "777"}
    if chemin.endswith("/channels"):
        if methode == "GET":
            return 200, list(CREES)
        CREES.append(dict(c, id="900"))
        return 201, CREES[-1]
    if REFUS[0]:
        return 500, None
    POSTS.append(c)
    return 200, {"id": "1"}


pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
DEB = datetime(2026, 12, 23, 2, 0, tzinfo=pt._zone())
H = [DEB]


def avancer(minutes, saut=False):
    fin = H[0] + timedelta(minutes=minutes)
    if saut:
        H[0] = fin - timedelta(minutes=1)
    while H[0] < fin:
        H[0] += timedelta(minutes=1)
        rv.un_tour(H[0])


avancer(1)
ok({d["id"] for d in CREES[0]["permission_overwrites"] if int(d["allow"])} == {"1", "777"}, "salon cree d'avance, BOSS seulement")
VOCAL["20"] = {"self_mute": False, "self_stream": True}
avancer(60)
VOCAL["20"] = {"self_mute": True, "self_stream": True}
avancer(30)
VOCAL["20"] = {"self_mute": False, "self_deaf": True, "self_stream": False}
avancer(10)
del VOCAL["20"]
VOCAL[rv.BOYA[1]] = {"self_mute": False}
avancer(5)
del VOCAL[rv.BOYA[1]]
x = rv.charger("2026-12-23")["gens"]
ok((x["20"]["vocal_s"], x["20"]["micro_s"], x["20"]["coupe_s"], x["20"]["ecran_s"]) == (6000, 3600, 2400, 5400),
   "vocal 1h40 : micro allume 1h, coupe 40 min (casque coupe compris), ecran 1h30")
ok(set(x) == {*rv.BOYA, "20", "21"}, "Boya et les managers ; ni chatteur ni robot")
VOCAL["20"] = {"self_mute": False}
avancer(60, saut=True)
ok(rv.charger("2026-12-23")["gens"]["20"]["vocal_s"] == 6000, "site arrete une heure : rien d'invente")
del VOCAL["20"]
PANNE.add("21")
avancer(6)
PANNE.clear()
x = rv.charger("2026-12-23")["gens"]
ok(x["21"]["rate_s"] == 360 and x["21"]["vocal_s"] == 0, "Discord ne repond pas : note non mesure, pas absent")

H[0] = DEB + timedelta(hours=23, minutes=55)
VOCAL["20"] = {"self_mute": False}
avancer(3)
ok(not POSTS, "avant 02h : pas de report")
REFUS[0] = True
try:
    avancer(4)
except RuntimeError as e:
    ok("refusé" in str(e), "report refuse par Discord : dit")
REFUS[0] = False
avancer(3)
ok(len(POSTS) == 1, "retente, puis publie une seule fois")
p = POSTS[0]
ok("mercredi 23 décembre" in p["content"] and p["allowed_mentions"] == {"parse": []}, "date de la journee finie, personne n'est notifie")
ok(p["embeds"][0]["title"].endswith("Boya") and "**5 min**" in p["embeds"][0]["description"]
   and "Pas venu" not in p["embeds"][0]["description"], "Boya a part, sur le compte dont il s'est servi")
d = p["embeds"][1]["description"]
ok("allumé **1h03**" in d and "Partage d’écran **1h30**" in d and "Pas venu en vocal" in d and "6 min non mesurées" in d, "les managers")
ok("mesuré pendant" in p["embeds"][1]["footer"]["text"], "journee lue en partie : dit")
ok(rv.jour_de(datetime(2026, 12, 24, 1, 59, tzinfo=pt._zone())) == "2026-12-23", "01h59 : encore la veille")
avancer(5)
ok(len(POSTS) == 1, "plus rien ensuite")
print(p["content"], "\n", p["embeds"][0]["description"], "\n\n", d, "\n", p["embeds"][1]["footer"]["text"])

print("\n%d echec(s)" % len(ECHECS))
raise SystemExit(1 if ECHECS else 0)
