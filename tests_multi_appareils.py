# -*- coding: utf-8 -*-
"""Verifications de multi_appareils, sans reseau ni MyPuls.

python tests_multi_appareils.py
"""
import tempfile
from pathlib import Path

import multi_appareils as ma

ECHECS = []


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


def dev(key, ip, city="Cotonou", os_="Android", creator="Amelia"):
    return {"key": key, "ip": ip, "city": city, "countryName": "Benin", "browser": "Chrome",
            "os": os_, "type": "mobile", "holder": "SBIN - SBIN", "tabs": [{"creator": creator}]}


def membre(uid, nom, *devs, role="team"):
    return {"userId": uid, "name": nom, "role": role, "devices": list(devs)}


# --- le jugement -----------------------------------------------------------
ok(ma.juger(membre(1, "a", dev("k1", "1.2.3.4"))) is None, "un seul appareil : rien")
ok(ma.juger(membre(1, "a", dev("k1", "1.2.3.4"), dev("k2", "1.2.3.4"))) == "meme_endroit",
   "deux appareils, meme IP : meme endroit")
ok(ma.juger(membre(1, "a", dev("k1", "1.2.3.4"), dev("k2", "1.2.3.5"))) == "ailleurs",
   "meme ville, meme operateur, IP differente : ailleurs (la ville ne prouve rien)")
ok(ma.juger(membre(1, "a", dev("k1", "2a01:e0a:1:2:aaaa::1"), dev("k2", "2a01:e0a:1:2:bbbb::9"))) == "meme_endroit",
   "IPv6 du meme /64 : meme endroit")
ok(ma.juger(membre(1, "a", dev("k1", "2a01:e0a:1:2::1"), dev("k2", "2a01:e0a:1:3::1"))) == "ailleurs",
   "IPv6 de deux /64 : ailleurs")
ok(ma.juger(membre(1, "a", dev("k1", "1.2.3.4"), dev("k2", ""))) == "ip_manquante",
   "une IP manque : signale, pas coupe")
ok(ma.juger(membre(1, "moi", dev("k1", "1.2.3.4"), dev("k2", "5.6.7.8"), role="owner")) is None,
   "le proprietaire n'est jamais juge")
ok(ma.masquer("41.85.12.200") == "41.85.12.x", "IP masquee")

# --- un tour complet, MyPuls simule ---------------------------------------
tmp = Path(tempfile.mkdtemp())
ma.ETAT = tmp / "etat.json"

EQUIPE = {
    10: {"name": "Gedonos", "admin": False, "accounts": [
        {"creator_id": 3106, "permissions": ["MESSAGING", "MESSAGING_MONEY"]},
        {"creator_id": 3992, "permissions": ["MESSAGING"]}]},
    11: {"name": "Enzo", "admin": True, "accounts": [{"creator_id": 3106, "permissions": ["TEAM_ACCESS"]}]},
    12: {"name": "Carma", "admin": False, "accounts": [{"creator_id": 769, "permissions": ["MESSAGING"]}]},
}
APPELS = []
DIRECT = {"ok": True, "membres": []}


def faux_mcp(nom, args):
    APPELS.append((nom, args))
    if nom == "set_team_member_access":
        uid, cid = args["user_id"], args["creator_ids"][0]
        for a in EQUIPE[uid]["accounts"]:
            if a["creator_id"] == cid:
                a["permissions"] = list(args["permissions"])
        return {"saved": True}
    return {}


ma.mcp = faux_mcp
ma.equipe = lambda force=False: EQUIPE
ma.lire_direct = lambda: DIRECT

DIRECT["membres"] = [
    membre(10, "Gedonos", dev("pc", "1.1.1.1", os_="Windows"), dev("tel", "2.2.2.2")),
    membre(11, "Enzo", dev("a", "1.1.1.1"), dev("b", "9.9.9.9")),
    membre(12, "Carma", dev("c", "1.1.1.1"), dev("d", "8.8.8.8")),
    membre(13, "Ismael", dev("e", "3.3.3.3"), dev("f", "3.3.3.3")),
]
msgs = ma.tour(1000.0)
genres = {m["nom"]: m["genre"] for m in msgs}
ok(genres.get("Gedonos") == "coupe", "Gedonos a deux endroits : coupe")
ok(genres.get("Enzo") == "signale", "admin : signale seulement")
ok(genres.get("Carma") == "signale", "acces Amelia_xoxo MYM : signale seulement")
ok("Ismael" not in genres, "meme IP : aucun message")
ok(EQUIPE[10]["accounts"][0]["permissions"] == ma.PERMS_COUPE, "Amelia OF : chat retire")
ok(EQUIPE[10]["accounts"][1]["permissions"] == ["MESSAGING"], "Lia : jamais touchee")

APPELS.clear()
msgs = ma.tour(1060.0)
ok(not msgs and not APPELS, "minute suivante : ni message ni appel (deja coupe, deja signale)")

coupe_id = next(iter(ma.charger()["coupes"]))
r = ma.reactiver(coupe_id, "test")
ok(r["ok"] and EQUIPE[10]["accounts"][0]["permissions"] == ["MESSAGING", "MESSAGING_MONEY"],
   "reactiver rend les droits d'avant")
ok(ma.reactiver(coupe_id, "test").get("deja"), "deuxieme clic : rien de plus")

msgs = ma.tour(1120.0)
ok(not [m for m in msgs if m["nom"] == "Gedonos"], "memes appareils apres reactivation : toleres")

DIRECT["membres"][0] = membre(10, "Gedonos", dev("pc", "1.1.1.1", os_="Windows"), dev("autre", "7.7.7.7"))
msgs = ma.tour(1180.0)
ok([m["genre"] for m in msgs if m["nom"] == "Gedonos"] == ["coupe"], "nouvel appareil ailleurs : recoupe")

ok(not [m for m in ma.tour(1000.0 + ma.RAPPEL_SIGNALEMENT_S + 1) if m["nom"] == "Enzo"] == [],
   "signalement rappele apres le delai")

DIRECT.clear(); DIRECT.update({"ok": False, "erreur": "cookie mort"})
ok([m["genre"] for m in ma.tour(5000.0)] == ["aveugle"], "page illisible : prevenu")
ok(ma.tour(5060.0) == [], "page toujours illisible : prevenu une seule fois")
DIRECT.clear(); DIRECT.update({"ok": True, "membres": []})
ok([m["genre"] for m in ma.tour(5120.0)] == ["revu"], "page relue : prevenu")

print("\n%d echec(s)" % len(ECHECS))
raise SystemExit(1 if ECHECS else 0)
