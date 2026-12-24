# -*- coding: utf-8 -*-
"""Verifications de post_rapport, sans reseau ni vraies donnees.

python tests_post_rapport.py
"""
import datetime as dt
import shutil
import tempfile
from pathlib import Path

import post_planning as pp
import post_rapport as pr

ECHECS = []
T = Path(tempfile.mkdtemp())
pr.FICHIER = T / "r.json"


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


H = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def il_y_a(h):
    return (H - dt.timedelta(hours=h)).isoformat()


def pub(post, media, h, vis="public", statut="published", apres=("delete", None), erreur=None):
    return {"platform_post_id": post, "at": il_y_a(h), "visibility": vis, "status": statut, "media": {"media_id": media, "type": "photo"},
            "after_publication": {"action": apres[0], "status": apres[1]}, "error": erreur}


PUBS = [pub("a", 201, 50), pub("b", 202, 40), pub("c", 203, 30, "private"), pub("d", 204, 100, apres=("delete", "OK:Delete")),
        pub("e", 205, 20, apres=("make_private", None)), pub("f", 206, 25), pub("g", 207, 0), pub("h", 201, 10),
        pub(None, 208, 5, statut="error", erreur="Refused by MYM: the limit of 5 public posts a day was reached (posts"),
        pub(None, 208, 5, statut="cancelled")]
FEED = [{"post_id": p, "visibility": v} for p, v in (("a", "private"), ("b", "public"), ("c", "private"), ("e", "private"), ("h", "private"))]
lu, outils, panne = [il_y_a(0.1)], [], []


def mcp(outil, a):
    outils.append(outil)
    if panne:
        return {"erreur": "HTTP 500"}
    if outil == "get_publication_calendar":
        return {"publications": PUBS}
    if outil == "list_feed_posts":
        k = int(a.get("cursor") or 0)
        return {"posts": FEED[k:k + 3], "next_cursor": str(k + 3) if k + 3 < len(FEED) else None, "inventory": {"read_at": lu[0]}}
    if outil == "get_media":
        return {"erreur": "404"} if a["media_id"] == "206" else {"media": {"type": "video" if a["media_id"] == "201" else "photo", "thumb_url": "u" + a["media_id"]}}
    raise AssertionError(outil)


MES = {"201": [9, 90], "202": [5, 40], "300": [5, 20], "301": [5, 5], "302": [2, 500], "303": [5, 19]}
pp.base = lambda m, x: {"rotation": ["201", "202", "300"], "repos": [], "mesures": MES, "campagne": {"active": True}}
r = pr.rapport("lola", mcp)
B = {x["id"]: x for x in r["limites"]}
ok(set(B) == {"201", "206"}, f"public devenu prive, ou disparu sans MyPuls : rien d'autre ({sorted(B)})")
ok(B["201"]["n"] == 2 and not B["201"]["x"] and B["201"]["la"] and r["limites"][0]["id"] == "201", "le meme media bloque deux fois est en tete")
ok(B["206"]["x"] and not B["206"]["la"] and r["medias"]["206"] == [False, ""], "supprime, et sans image : la ligne reste")
ok(r["medias"]["201"] == [True, "u201"], "image et video")
ok(r["bons"] == ["202"] and r["faibles"] == ["301"], f"un media bloque n'est pas « ce qui marche », 2 posts ne suffisent pas ({r['bons']} {r['faibles']})")
ok(r["refus"] == [("limite de 5 posts publics par jour atteinte", 1)] and r["posts"] == 8, "posts refuses comptes, les annules non")
n = len(outils)
pr.rapport("lola", mcp)
ok(len(outils) == n, "lu une fois, garde 20 minutes")

# un post est supprime apres quelques jours : la limitation reste connue, sans compter double
pp._cache.clear()
FEED[:] = [{"post_id": "h", "visibility": "private"}, {"post_id": "b", "visibility": "public"}, {"post_id": "e", "visibility": "private"}]
PUBS[:] = [pub("b", 202, 40), pub("h", 201, 12), pub("e", 205, 20, apres=("make_private", None))]
r = pr.rapport("lola", mcp)
ok({x["id"]: x["n"] for x in r["limites"]} == {"201": 2, "206": 1}, "ce qui a ete vu reste, sans doublon")
pp._cache.clear()
lu[0] = None
ok(pr.bloques([pub("z", 1, 50)], [{"post_id": "b", "visibility": "public"}], None, True) == []
   and pr.bloques([pub("z", 1, 50)], [], il_y_a(0), True) == [] and pr.bloques([pub("z", 1, 50)], [{"post_id": "b"}], il_y_a(0), False) == [],
   "feed jamais lu, vide ou incomplet : rien n'est dit supprime")
ok(pr.classer({"1": [9, 3], "2": [9, 1]})["peu"] and pr.classer({})["bons"] == [], "trop peu de likes : aucune conclusion")
# les blocages sont releves sans ouvrir l'ecran, et rendus par numero
ok(pr.connus("lola") == {"201": [2, False], "206": [1, True]} and pr.connus("emma") == {}, "les medias bloques, par numero")
PUBS.append(pub("n", 209, 30)); FEED.append({"post_id": "n", "visibility": "private"}); lu[0] = il_y_a(1)
pp._cache.clear()
ok(pr.relever(mcp) >= 1 and pr.connus("lola")["209"] == [1, False] and pr.relever(mcp) == 0, "releve seul, une fois par blocage")
PUBS.pop(); FEED.pop()
panne.append(1)
try:
    pr.rapport("lola", mcp)
    ok(False, "panne dite")
except ValueError as e:
    ok("MyPuls ne répond pas" in str(e), "panne dite clairement")
ok(pr.relever(mcp) == 0 and len(pr.connus("lola")) == 3, "MyPuls en panne : le releve continue, rien n'est perdu")
ok(all(o.startswith(("get_", "list_")) for o in outils), "aucune ecriture dans MyPuls")

# ── le retrait automatique dans MyPuls ──
CAMP = {("feed", 1): dict(active=True, rot=[201, 206] + list(range(300, 310)), prevus=[201]),
        ("story", 2): dict(active=True, rot=[206, 400, 401], prevus=[]),        # trop courte : on n'y touche pas
        ("feed", 3): dict(active=False, rot=[201] + list(range(500, 510)), prevus=[])}
fait, casse = [], []


def mcp2(o, a):
    if a["creator_id"] != pp.MODELES["lola"]["id"]:
        return {"campaigns": [], "publications": []}
    if o in casse:
        return {"erreur": "MyPuls en panne"}
    if o == "list_publication_campaigns":
        return {"campaigns": [{"id": i, "active": c["active"]} for (t, i), c in CAMP.items() if t == a["type"]]}
    c = next((c for (t, i), c in CAMP.items() if i == a.get("campaign_id")), None)
    if o == "get_publication_campaign":
        return {"campaign": {"rotation": {"items": [{"media_id": m} for m in c["rot"]] + [{"media_id": 201, "retired": True}]}}}
    if o == "get_publication_calendar":
        return {"publications": [{"campaign": {"id": i}, "media": {"media_id": m}} for (t, i), c in CAMP.items() if t == a["type"] for m in c["prevus"]]}
    fait.append((o, a["campaign_id"], a.get("active", a.get("remove"))))
    if o == "set_publication_campaign_active":
        c["active"] = a["active"]
        if a["active"]:
            c["prevus"] = c["rot"][:1]
    else:
        c["rot"] = [m for m in c["rot"] if m not in a["remove"]]
    return {"saved": True}


safe_garde = pp.charger
pp.charger = lambda: {"lola": {"remis": ["206"]}}
ok(pr.retirer(mcp2) == 1 and fait == [("set_publication_campaign_active", 1, False), ("update_publication_campaign_media", 1, [201]),
                                      ("set_publication_campaign_active", 1, True)], "retire, et reecrit les posts deja prevus ; ce qu'il a remis reste")
ok(206 in CAMP[("feed", 1)]["rot"] and 201 in CAMP[("feed", 3)]["rot"] and not pr.charger()["_pause"], "campagne en pause intacte, rien ne reste en pause")
ok(pr.retirer(mcp2) == 0 and len(fait) == 3, "deuxieme passage : plus rien a faire")
pp.charger = lambda: {}
ok(pr.retirer(mcp2) == 1 and CAMP[("story", 2)]["rot"] == [206, 400, 401], "une campagne presque vide n'est pas videe")
# coupure au pire moment : la campagne en pause est relancee au tour suivant
CAMP[("feed", 1)].update(rot=[201] + list(range(300, 310)), prevus=[201])
casse.append("update_publication_campaign_media")
vrai = pr._reprendre
pr._reprendre = lambda m: None
pr.retirer(mcp2)
ok(not CAMP[("feed", 1)]["active"] and pr.charger()["_pause"] == {"1": pp.MODELES["lola"]["id"]}, "la pause est notee")
pr._reprendre = vrai
casse.clear()
ok(pr.retirer(mcp2) == 1 and CAMP[("feed", 1)]["active"] and not pr.charger()["_pause"], "relancee au tour suivant, puis nettoyee")
pp.charger = safe_garde

shutil.rmtree(T)
print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(1 if ECHECS else 0)
