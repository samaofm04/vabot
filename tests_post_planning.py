# -*- coding: utf-8 -*-
"""Verifications de post_planning, sans reseau ni vraies donnees.

python tests_post_planning.py
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from flask import Flask

import post_planning as pp
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
pp.FICHIER, rs.FICHIER, pp.NUDITE = T / "p.json", T / "r.json", T / "n.json"


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


outils, panne = [], []
COLS = [(1, "MyPuls Auto", 3), (2, "Hey you! ", 4), (3, "SCRIPT ROSE", 60), (4, "SEXTAPE", 2), (5, "FEED", 5), (6, "unly_stories", 0)]


def slot(t, v="public"):
    return {"time": t, "visibility": v, "active": True, "weekday": 0}


def mcp(outil, a):
    outils.append(outil)
    if panne:
        return {"erreur": "HTTP 500"}
    if outil == "list_media_collections":
        return {"collections": [{"id": str(i), "name": n, "photos": k, "videos": 0} for i, n, k in COLS]}
    if outil == "list_publication_campaigns":
        return {"campaigns": [{"id": 9, "active": True, "slots": [slot("06:00", "private")]}, {"id": 7, "active": False, "slots": []},
                              {"id": 8, "active": True, "slots": [slot("20:00"), slot("15:00", "private")]}]}
    if outil == "get_publication_campaign":
        ok(a["campaign_id"] == 8, "la campagne de tous les jours, pas les essais a un seul horaire")
        return {"id": 8, "active": True, "slots": [slot("20:00"), slot("15:00", "private")], "recycling": True, "max_public_posts_per_day": 3,
                "settings": {"randomize_minutes": 7, "smart_repost": {"enabled": True, "max_percent": 30, "min_interval_days": 7}},
                "after_publication": {"delete_per_day": 20, "delete_after_minutes": 6000, "delete_copies": True},
                "caption_list": [{"text": "un "}, {"text": "un"}, {"text": "deux"}],
                "rotation": {"items": [{"media_id": 200 + i, "type": "photo", "retired": i == 0} for i in range(3)]}}
    if outil == "get_posting_time_advice":
        return {"suggested_hours": list(range(10, 10 + a["slots"])), "sales_by_hour": [{"hour": 21, "share_percent": 9.5}]}
    if outil == "list_media":
        c = int(a["collection_id"])
        n, d = next(k for i, _, k in COLS if i == c), int(a.get("cursor") or 0)
        return {"media": [{"id": str(c * 100 + i), "type": "photo", "thumb_url": f"https://x/{i}.jpg"} for i in range(d, min(n, d + 50))],
                "next_cursor": str(d + 50) if d + 50 < n else None}
    raise AssertionError(outil)


app = Flask(__name__)
PROPRIO = [True]
rs.register(app, {"is_auth": lambda: True, "is_admin": lambda: True, "cle": lambda: "x", "comptes_mym": lambda: [], "mypuls": mcp,
                  "is_proprio": lambda: PROPRIO[0]})
c = app.test_client()


def api(quoi, corps=None, m="lola"):
    return c.post(f"/post-planning/api/{m}/{quoi}", json=corps or {}).get_json()


# --- la page
q = c.get("/post-planning")
t = q.get_data(as_text=True)
ok(not re.search(r"/\*(CFG|CSS|BASE)", t) and '"lola"' in t and q.headers["X-Frame-Options"] == "SAMEORIGIN", "gabarit rempli, ouvert dans le site seulement")
js = T / "p.js"
js.write_text(re.search(r"<script>(.*)</script>", t, re.S).group(1), encoding="utf-8")
if shutil.which("node"):
    ok(subprocess.run(["node", "--check", str(js)], capture_output=True).returncode == 0, "script valide")
PROPRIO[0] = False
ok(c.get("/post-planning").status_code == 302 and c.post("/post-planning/api/lola/lire", json={}).status_code == 403, "un autre admin n'entre pas")
PROPRIO[0] = True

# --- lire MyPuls
panne.append(1)
ok("MyPuls ne répond pas" in api("lire")["erreur"], "panne MyPuls dite clairement")
panne.clear()
d = api("lire")
ok(d["heures"] == [["20:00", False], ["15:00", True]] and d["textes"] == ["un", "deux"], "ses heures et ses textes, sans doublon")
ok(d["r"]["supprap"] == 100 and "pubmax" not in d["r"] and d["r"]["smart"] is True and set(d["r"]) == set(pp.REGLAGES), "tous ses reglages")
ok(d["source"] == ["2"] and d["repos"] == ["200"], "le dossier de sa boucle est retrouve a ses photos, meme sans « feed » dans le nom")
ok([x["g"] for x in d["dossiers"]] == ["copies", "autres", "scripts", "sextape", "feed", "stories"], "dossiers ranges")
ok(d["ventes"][21] == 9.5 and [len(x) for x in d["prop"]] == list(range(1, 11)), "heures proposees, de 1 a 10 posts par jour")
n = len(outils)
api("lire")
ok(len(outils) == n, "MyPuls : lu une fois, garde 20 minutes")
ok(len(api("dossier", {"id": "3"})["medias"]) == 60, "un dossier est lu en entier, page par page")
ok("ne peut pas" in api("dossier", {"id": "4"})["erreur"] and "ne peut pas" in api("dossier", {"id": "77"})["erreur"], "sextapes et dossiers inconnus refuses")
for nom, g in (("robe + talom Moyle", "custom"), ("8/26", "feed"), ("PEE", "sextape"), ("Push bro", "push"), ("story post ATTENTION", "stories"),
               ("Script 7 Satisfyer", "scripts"), ("MYPULSE", "feed"), ("MyPuls SFS", "copies")):
    ok(pp.groupe(nom) == g, f"{nom} : {g}")

# --- garder
bon = {"dossiers": ["2"], "heures": d["heures"], "textes": ["a"], "mode": "miennes", "r": d["r"], "boucle": [["201", 0], ["202", 1]], "exclus": ["203", "203"]}
ok(api("garder", bon) == {"ok": True} and api("lire")["garde"]["boucle"] == [["201", 0], ["202", 1]], "sa boucle est gardee")
ok(api("lire")["garde"]["exclus"] == ["203"], "les photos retirees aussi")
ok(api("lire")["garde"]["remis"] == [] and api("garder", {**bon, "remis": ["205", "205"]})["ok"]
   and api("lire")["garde"]["remis"] == ["205"], "ce qu'il remet malgre MYM est retenu")
ok("maximum de MYM" in api("garder", {**bon, "heures": [[f"1{i}:00", False] for i in range(6)]})["erreur"], "6 posts publics refuses")
h10 = [[f"{10 + i}:00", i > 4] for i in range(10)]
ok(api("garder", {**bon, "heures": h10})["ok"] and api("lire")["garde"]["heures"] == h10
   and "entre 1 et 10" in api("garder", {**bon, "heures": h10 + [["09:00", True]]})["erreur"], "5 publics et 5 prives, pas plus")
api("garder", bon)
ok("illisible" in api("garder", {**bon, "r": {**d["r"], "hasard": 99}})["erreur"] and "heures valides" in api("garder", {**bon, "heures": [["25:00", False]]})["erreur"]
   and "illisible" in api("garder", {"x": 1})["erreur"], "demandes fausses refusees")
ok(api("lire")["garde"]["r"]["hasard"] == 7 and api("lire", m="emma")["garde"] is None, "un refus n'abime rien, chaque model a sa boucle")
# --- reperer la nudite : signaler, jamais desactiver
pp._vignette = lambda u: None if u.endswith("/3.jpg") else u.encode()
lots = []


def avis(image, cle):
    lots.append(image)
    return image.endswith((b"/1.jpg", b"/2.jpg"))


pp._trop_nu = avis
r = api("nudite", {"id": "2", "medias": ["200", "201", "202", "203", "999"]})
ok(r["nu"] == ["201", "202"] and r["pas_vus"] == ["203"], "reperees, et la photo illisible est comptee")
ok(api("lire")["garde"]["exclus"] == ["203"] and set(api("lire")["nu"]) == {"201", "202"}, "rien n'est desactive a sa place")
n = len(lots)
api("nudite", {"id": "2", "medias": ["200", "201"]})
ok(len(lots) == n, "une photo deja vue n'est pas repayee")
ok("ne peut pas" in api("nudite", {"id": "4", "medias": ["400"]})["erreur"], "dossiers bloques refuses")


def casse(image, cle):
    raise RuntimeError("503")


pp._trop_nu = casse
ok("pas répondu" in api("nudite", {"id": "5", "medias": ["500"]})["erreur"], "panne dite clairement")

# --- des textes neufs, d'apres Posts du feed
rs.recevoir_mym([{"texte": "mon abo est gratuit ce soir viens vite", "likes": 80, "compte": "x"}, {"texte": "coucou toi", "likes": 31, "compte": "y"}])
rs.trier([rs.charger()["feed"]["attente"][0]["id"]], True)
d = api("lire")
ok((d["exemples"], d["a_trier"]) == (3, 1), "exemples gardes et posts a trier comptes")
vu = {}
rs._appeler = lambda cle, s_, m: (vu.update(m=m), ("\n".join(f"{i}|texte neuf {i}" for i in range(1, 13)), ""))[1]
r = api("textes", {"heures": ["13:00", "01:00"], "evite": ["un"], "gratuit": True})
ok(len(r["textes"]) == 12 and "mon abo est gratuit ce soir" in vu["m"] and "coucou toi" not in vu["m"], "ecrits d'apres ce qu'il a garde, pas ce qui attend son tri")
ok("01:00, la nuit" in vu["m"] and "à 0 € en ce moment" in vu["m"] and "- un" in vu["m"], "les heures, l'offre et les textes deja la sont dans la demande")
api("textes", {"heures": ["13:00"]})
ok("PAS gratuit" in vu["m"] and "illisible" in api("textes", {"heures": ["x"]})["erreur"], "aucune offre inventee")
api("garder", {"effacer": True})
ok(api("lire")["garde"] is None, "effacer")
ok(all(re.match(r"(get|list)_", o) for o in outils), "aucune ecriture dans MyPuls, du debut a la fin")

shutil.rmtree(T)
ok(len({m.get("page") for m in pp.MODELES.values()}) == len(pp.MODELES), "chaque compte a sa propre adresse MyPuls pour lire ses videos")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(1 if ECHECS else 0)
