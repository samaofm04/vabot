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
import acces_mypuls as acces

tmp = Path(tempfile.mkdtemp())
ma.ETAT = tmp / "etat.json"
ma.CONNUS = tmp / "connus.json"
acces.FICHIER = tmp / "acces.json"

EQUIPE = {
    10: {"name": "Gedonos", "admin": False, "api": False, "accounts": {
        3106: ["MESSAGING", "MESSAGING_MONEY"], 3992: ["MESSAGING"]}},
    11: {"name": "Enzo", "admin": True, "api": False, "accounts": {3106: ["TEAM_ACCESS"]}},
    12: {"name": "Carma", "admin": False, "api": False, "accounts": {769: ["MESSAGING"], 3106: ["MESSAGING"]}},
    14: {"name": "Neuf", "admin": False, "api": False, "accounts": {}},
}
APPELS = []
DIRECT = {"ok": True, "membres": []}


def faux_mcp(nom, args):
    APPELS.append((nom, args))
    if nom == "set_team_member_access":
        EQUIPE[args["user_id"]]["accounts"][args["creator_ids"][0]] = list(args["permissions"])
        return {"saved": True}
    return {}


acces.mcp = faux_mcp
acces.equipe = lambda force=False: EQUIPE
ma.lire_direct = lambda frais=False: DIRECT

DIRECT["membres"] = [
    membre(10, "Gedonos", dev("pc", "1.1.1.1", os_="Windows"), dev("tel", "2.2.2.2")),
    membre(11, "Enzo", dev("a", "1.1.1.1"), dev("b", "9.9.9.9")),
    membre(12, "Carma", dev("c", "1.1.1.1"), dev("d", "8.8.8.8")),
    membre(13, "Ismael", dev("e", "3.3.3.3"), dev("f", "3.3.3.3")),
]
msgs = ma.tour(990.0)
ok({m["genre"] for m in msgs} == {"signale"} and not APPELS, "eteint par defaut : deux endroits signales, personne de coupe")
e = ma.charger(); e.update(couper=True, signales={}); ma.sauver(e)
msgs = ma.tour(1000.0)
genres = {m["nom"]: m["genre"] for m in msgs}
ok(genres.get("Gedonos") == "coupe", "Gedonos a deux endroits : coupe")
ok(genres.get("Enzo") == "signale", "admin : signale seulement")
ok(genres.get("Carma") == "signale", "acces Amelia_xoxo MYM : signale seulement")
ok("Ismael" not in genres, "meme IP : aucun message")
ok(EQUIPE[10]["accounts"][3106] == acces.PERMS_COUPE, "Amelia OF : chat retire")
ok(EQUIPE[10]["accounts"][3992] == ["MESSAGING"], "Lia : jamais touchee")
ok(EQUIPE[12]["accounts"][3106] == ["MESSAGING"], "Carma (acces Amelia MYM) : rien touche")

APPELS.clear()
msgs = ma.tour(1060.0)
ok(not msgs and not APPELS, "minute suivante : ni message ni appel (deja coupe, deja signale)")

coupe_id = next(iter(ma.charger()["coupes"]))
r = ma.reactiver(coupe_id, "test")
ok(r["ok"] and EQUIPE[10]["accounts"][3106] == ["MESSAGING", "MESSAGING_MONEY"],
   "reactiver rend les droits d'avant")
ok(ma.reactiver(coupe_id, "test").get("deja"), "deuxieme clic : rien de plus")

msgs = ma.tour(1120.0)
ok(not [m for m in msgs if m.get("nom") == "Gedonos"], "memes appareils apres reactivation : toleres")

DIRECT["membres"][0] = membre(10, "Gedonos", dev("pc", "1.1.1.1", os_="Windows"), dev("autre", "7.7.7.7"))
msgs = ma.tour(1180.0)
ok([m["genre"] for m in msgs if m.get("nom") == "Gedonos"] == ["coupe"], "nouvel appareil ailleurs : recoupe")

ok(not [m for m in ma.tour(1000.0 + ma.RAPPEL_SIGNALEMENT_S + 1) if m.get("nom") == "Enzo"] == [],
   "signalement rappele apres le delai")

DIRECT.clear(); DIRECT.update({"ok": False, "erreur": "cookie mort"})
ok([m["genre"] for m in ma.tour(5000.0)] == ["aveugle"], "page illisible : prevenu")
ok(ma.tour(5060.0) == [], "page toujours illisible : prevenu une seule fois")
DIRECT.clear(); DIRECT.update({"ok": True, "membres": []})
ok([m["genre"] for m in ma.tour(5120.0)] == ["revu"], "page relue : prevenu")

# --- la planche : le meme chemin ------------------------------------------
acces.remettre(10, [3106], "planche")
ma.apres_remise(10, "planche")
ok(not ma.coupe_active(ma.charger(), 10), "remis par la planche : la coupure auto est close")
r = acces.couper(10, [3106, 3992], "planche", "clic")
ok(r["faits"] == [3106] and [i["creator_id"] for i in r["ignores"]] == [3992],
   "planche : Amelia OF coupee, Lia ignoree avec sa raison")
ok(acces.sauvegarde(10) == {3106: ["MESSAGING", "MESSAGING_MONEY"]}, "droits d'avant gardes")
ok(acces.couper(10, [3106], "planche", "clic")["faits"] == [], "deja coupe : aucun appel de plus")
r = acces.remettre(10, [3106], "planche")
ok(r["faits"] == [3106] and EQUIPE[10]["accounts"][3106] == ["MESSAGING", "MESSAGING_MONEY"] and not acces.sauvegarde(10),
   "remis tel qu'avant, sauvegarde videe")
r = acces.remettre(14, [3109], "planche")
ok(EQUIPE[14]["accounts"][3109] == acces.PERMS_CHAT, "compte jamais ouvert : chat standard")
ok(acces.couper(11, [3106], "planche", "clic")["ignores"], "admin : jamais touche")
ok(acces.journal(1)[0]["action"] == "remettre", "journal tenu")

# --- les appareils deja vus -------------------------------------------------
ma.CONNUS = tmp / "connus2.json"
A = lambda ip="1.1.1.1": dev("pc", ip, os_="Windows")
v = ma.suivre([membre(20, "Zed", A())], 100.0)
ok(not v["connexions"] and not v["nouveaux"], "premier releve : appris en silence")
v = ma.suivre([membre(20, "Zed", A())], 160.0)
ok(not v["connexions"], "toujours la : pas une connexion")
v = ma.suivre([membre(20, "Zed", A())], 160.0 + ma.ABSENCE_S)
ok([c["nom"] for c in v["connexions"]] == ["Zed"], "revient apres une absence : connexion")
v = ma.suivre([membre(20, "Zed", A())], 9000.0 + ma.ABSENCE_S, reprise=True)
ok(not v["connexions"], "la page etait illisible : pas une rafale de fausses connexions")
v = ma.suivre([membre(20, "Zed", A(), dev("tel", "5.5.5.5"))], 9060.0 + ma.ABSENCE_S)
ok(v["nouveaux"][20]["inedits"][0]["cle"] == "tel" and v["nouveaux"][20]["avant"][0]["appareil"] == "Chrome sur Windows",
   "appareil jamais vu : nouveau, avec ses appareils d'avant")
ok(not v["nouveaux"][20]["inedits"][0]["semblable"], "un telephone n'est pas « comme d'habitude »")
v = ma.suivre([membre(20, "Zed", A(), dev("tel", "5.5.5.5"))], 9120.0 + ma.ABSENCE_S)
ok(not v["nouveaux"], "le meme a la minute suivante : dit une seule fois")
v = ma.suivre([membre(20, "Zed", dev("pc2", "1.1.1.1", os_="Windows"))], 9180.0 + ma.ABSENCE_S)
ok(v["nouveaux"][20]["inedits"][0]["semblable"], "autre cle, meme navigateur et operateur : dit, avec la nuance")
z = A(); z.update(countryName="Suisse")
v = ma.suivre([membre(20, "Zed", z)], 9240.0 + ma.ABSENCE_S)
ok(v["nouveaux"][20]["inedits"][0]["motif"] == "pays", "appareil connu dans un autre pays : dit")
v = ma.suivre([membre(21, "Neuf", A())], 9300.0 + ma.ABSENCE_S)
ok(v["connexions"][0]["premier"] and not v["nouveaux"], "membre jamais vu : connexion, premier releve")
ok(not ma.suivre([membre(1, "moi", A(), role="owner")], 9360.0)["connexions"], "le proprietaire n'est pas annonce")

# --- le salon de la direction -----------------------------------------------
import connexions_discord as cnx
import pointage_discord as pt
import verif_discord as vd

cnx.ETAT = tmp / "cnx.json"
DISCORD, CREES = [], []
ROLES = {"1": "BOSS", "2": "MINI BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "9": "CHATTER OF"}


def faux_api(methode, chemin, **kw):
    corps = kw.get("json")
    DISCORD.append((methode, chemin, corps))
    if chemin.endswith("/users/@me"):
        return 200, {"id": "777"}
    if chemin.endswith("/channels") and methode == "GET":
        return 200, list(CREES)
    if chemin.endswith("/channels"):
        CREES.append(dict(corps, id=str(1000 + len(CREES))))
        return 201, CREES[-1]
    if methode == "POST" and "/messages" in chemin:
        return 200, {"id": str(5000 + len(DISCORD))}
    return 200, {"id": chemin.split("/")[-1]}


pt._api = faux_api
pt.guilde = lambda: "42"
pt.roles = lambda force=False: ROLES
vd._EN_FOND = lambda f: f()
ma.noms_comptes = lambda: {3106: "Amelia OF"}

EQUIPE[10]["accounts"][3106] = ["MESSAGING", "MESSAGING_MONEY"]
ged = {"genre": "nouveau", "user_id": 10, "nom": "Gedonos [x](http://y) @everyone",
       "appareils": ma.appareils_lisibles(membre(10, "", A(), dev("tel", "5.5.5.5")))}
ged["inedits"] = [dict(ged["appareils"][1], motif="appareil", semblable=False)]
ged["avant"] = [ged["appareils"][0]]
ok(cnx.publier([{"genre": "connexions", "membres": [ged]}, ged, dict(ged, user_id=12), dict(ged, user_id=11)], {}) == [],
   "tout est publie")
posts = [c for m, ch, c in DISCORD if m == "POST" and "/messages" in ch]
ok(posts[0].get("flags") == cnx.SILENCE and not posts[0].get("components"), "connexion : sans notification ni bouton")
ok(posts[1]["components"][0]["components"][0]["custom_id"] == "cnx:couper:10" and not posts[1].get("flags"),
   "nouvel appareil : notifie, avec le bouton")
ok("](http" not in posts[1]["embeds"][0]["title"], "un nom MyPuls ne fait pas de lien")
ok(not posts[2].get("components") and "Amelia_xoxo" in posts[2]["embeds"][0]["footer"]["text"], "acces Amelia MYM : pas de bouton, raison dite")
ok(not posts[3].get("components"), "admin : pas de bouton")
droits = CREES[1]["permission_overwrites"]
ok(droits[0] == {"id": "42", "type": 0, "allow": "0", "deny": str(pt.VIEW)} and {d["id"] for d in droits} == {"42", "1", "2", "3", "4", "5", "777"},
   "salon ferme a tous sauf la direction")
ok([c["name"] for c in CREES] == [cnx.CATEGORIE, cnx.NOM], "un seul salon commun cree")


def clic(cid, roles, salon=None, mid="600", perms="0"):
    return {"type": 3, "data": {"custom_id": cid}, "channel_id": salon or cnx.salon(), "token": "t", "application_id": "8",
            "member": {"roles": roles, "permissions": perms, "user": {"id": "5", "username": "ghost"}},
            "message": {"id": mid, "embeds": posts[1]["embeds"]}}


APPELS.clear()
ok(cnx.traiter(clic("cnx:couper:10", ["9"]))["type"] == 4 and not APPELS, "un chatteur clique : refuse")
ok(cnx.traiter(clic("cnx:couper:10", ["2"], salon="1"))["type"] == 4 and not APPELS, "bouton pose ailleurs : refuse")
cnx.traiter(clic("cnx:couper:12", ["1"]))
ok(not APPELS, "acces Amelia MYM : la regle est relue au clic")
ok(cnx.traiter(clic("cnx:couper:10", ["2"])) == {"type": 6} and EQUIPE[10]["accounts"][3106] == acces.PERMS_COUPE,
   "un mini boss coupe")
m_, ch_, c_ = DISCORD[-1]
ok(m_ == "PATCH" and "coupés par ghost" in c_["embeds"][0]["description"] and "remettre" in str(c_["components"]),
   "le message dit qui a coupe et propose de remettre")
ok(cnx.traiter(clic("cnx:remettre:10", ["2"]))["type"] == 4 and EQUIPE[10]["accounts"][3106] == acces.PERMS_COUPE,
   "un mini boss ne remet pas")
ok(cnx.traiter(clic("cnx:remettre:10", ["1"])) == {"type": 6}
   and EQUIPE[10]["accounts"][3106] == ["MESSAGING", "MESSAGING_MONEY"], "un boss remet les droits d'avant")
ok(cnx.traiter({"type": 3, "data": {"custom_id": "ptg:arrivee:OF"}}) is None, "bouton d'un autre module : laisse")

# --- un tableau par horaire --------------------------------------------------
import connexions_shifts as cs
from datetime import datetime

cs.ETAT = tmp / "shifts.json"
Z = pt._zone()
PLAN = {("MYM", "2026-12-23", "8-14"): [{"nom": "Gedonos", "discord": "g", "did": "55"}, {"nom": "Lent", "discord": "l"},
                                        {"nom": "Inconnu", "discord": ""}]}
lire = lambda m, j, s: PLAN.get((m, j, s), [])
relier = lambda c: {"Gedonos": "10", "Lent": "15"}.get(c["nom"], "")


def tableau(h, mn, *presents):
    cs._equipes.clear()
    DIRECT.clear(); DIRECT.update({"ok": True, "membres": list(presents)})
    q = datetime(2026, 12, 23, h, mn, tzinfo=Z)
    bilan = cs.un_tour(lire, q, relier)
    return bilan, cs.composer("MYM", "8-14", "2026-12-23", *pt.bornes("2026-12-23", "8-14"), q,
                              [dict(c, uid=relier(c)) for c in lire("MYM", "2026-12-23", "8-14")],
                              cs.safe_json.load(cs.ETAT)["shifts"].get("2026-12-23|MYM|8-14", {"vus": {}}))["embeds"][0]


g = membre(10, "Gedonos", A()); g["since"] = datetime(2026, 12, 23, 6, 0, tzinfo=Z).timestamp()
b, e = tableau(8, 5, g)
ok(len(b) == 8 and set(b.values()) == {"posté"}, "huit tableaux, quatre OF et quatre MYM")
ok("🟢 **Gedonos**" in e["description"] and "depuis 07h15" in e["description"], "connecte, sans remonter avant l'ouverture du shift")
ok("⚪ **Lent**" in e["description"], "8h05 : pas encore connecte, pas encore en retard")
ok("❔ **Inconnu**" in e["description"], "compte pas relie : dit, pas compte absent")
b, e = tableau(8, 6, g)
ok(set(b.values()) == {"inchangé"}, "rien de neuf : aucun appel Discord")
b, e = tableau(9, 0)
ok("🟠 **Gedonos**" in e["description"] and "07h15 à 08h06" in e["description"] and "🔴 **Lent**" in e["description"],
   "9h : l'un est parti, l'autre n'est jamais venu")
DIRECT.clear(); DIRECT.update({"ok": False, "erreur": "cookie mort"})
ok(cs.un_tour(lire, datetime(2026, 12, 23, 9, 5, tzinfo=Z), relier) == {}, "page illisible : tableaux laisses tels quels")
b, e = tableau(15, 0, g)
ok("☑️ **Gedonos**" in e["description"] and "➖ **Lent**" in e["description"] and "08h06" in e["description"],
   "apres le shift : le bilan ; lu en partie seulement, « pas vu » n'accuse personne")
# la regle du site elle-meme (sans `relier`) : memes indices que le pointage
import mypuls as _mp, presence_mypuls as _pm
_vieux = _pm.ids_par_nom, _mp._load_chatters, PLAN[("MYM", "2026-12-23", "8-14")]
_pm.ids_par_nom = lambda force=False: {"ids": {"baadooo": 9}, "pseudos": {"mickael": 6}}
_mp._load_chatters = lambda: {"itokiana mickael": {"discord": "itokianamickael"}, "baadooo": {"discord": "77"}}
PLAN[("MYM", "2026-12-23", "8-14")] = [{"nom": "Itokiana Mickael", "discord": "itokianamickael", "did": "66"},
                                       {"nom": "Angelio", "discord": "ba_doo", "did": "77"}, {"nom": "Inconnu", "discord": ""}]
_e = cs.ETAT; cs.ETAT = tmp / "shifts_regle.json"; cs._equipes.clear()
DIRECT.clear(); DIRECT.update({"ok": True, "membres": [membre(6, "Mickael", A())]})
cs.un_tour(lire, datetime(2026, 12, 23, 9, 0, tzinfo=Z))
_f = cs.safe_json.load(cs.ETAT)["shifts"]["2026-12-23|MYM|8-14"]
ok([c["uid"] for c in _f["equipe"]] == ["6", "9", ""] and "6" in _f["vus"],
   "Itokiana relie par son pseudo d'equipe, Angelio par son identifiant Discord, l'inconnu a personne")
_pm.ids_par_nom, _mp._load_chatters, PLAN[("MYM", "2026-12-23", "8-14")] = _vieux
cs.ETAT = _e; cs._equipes.clear()

_d = cs.safe_json.load(cs.ETAT); _d["shifts"]["2026-12-23|MYM|8-14"]["lu_s"] = 6 * 3600; cs.safe_json.write(cs.ETAT, _d)
b, e = tableau(15, 1)
ok("❌ **Lent**" in e["description"], "shift lu en entier : pas vu")
ok(cs.instance("20-2", datetime(2026, 12, 24, 1, 0, tzinfo=Z))[0] == "2026-12-23", "1h du matin : le 20h-02h de la veille")
ok(cs.instance("2-8", datetime(2026, 12, 24, 1, 20, tzinfo=Z))[0] == "2026-12-24", "1h20 : le 02h-08h qui arrive")

print("\n%d echec(s)" % len(ECHECS))
raise SystemExit(1 if ECHECS else 0)
