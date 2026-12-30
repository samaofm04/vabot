# -*- coding: utf-8 -*-
"""Pointage Discord des chatteurs : clics, suivi, installation des salons.

Discord est remplace par un faux : aucun appel reseau, rien dans data/.
    python tests_pointage_discord.py
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pointage_discord as pd
import verif_discord

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
pd.FICHIER_ETAT = tmp / "etat.json"
pd.DOSSIER_JOURNAL = tmp / "pointage"
pd.FICHIER_ROLES = tmp / "roles.json"
APPELS = []
SALONS = {"n": 100}


def faux_api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    if methode == "GET" and chemin.endswith("/roles"):
        return 200, [{"id": "11", "name": "CHATTER OF"}, {"id": "12", "name": "CHETTER MYM"},
                     {"id": "21", "name": "MANAGER OF"}, {"id": "22", "name": "MANAGER MYM"},
                     {"id": "31", "name": "20h-02h"}, {"id": "32", "name": "14h-20h"}]
    if methode == "GET" and chemin == "/users/@me":
        return 200, {"id": "555"}
    if methode == "GET" and chemin.endswith("/channels"):
        return 200, [{"id": i} for i in SALONS.get("crees", [])]
    if methode == "POST":
        SALONS["n"] += 1
        if chemin.endswith("/channels"):
            SALONS.setdefault("crees", []).append(str(SALONS["n"]))
        return 201, {"id": str(SALONS["n"])}
    return 204, {}


pd._api = faux_api
pd.guilde = lambda: "999"
pd._CACHE.update(perms=0)
verif_discord._EN_FOND = lambda f: f()
verif_discord.bot_du_serveur = lambda gid=None: {"id": "555"}

import suivi_shifts
SUIVIS = []
suivi_shifts.au_clic = SUIVIS.append

Z = pd._zone()
SOIR = datetime(2026, 12, 21, 20, 0, tzinfo=Z)

# installation
r = pd.installer()
verifier("sans « Gérer les salons » : refuse et le dit", not r["ok"] and "Gérer les salons" in r["manque"])
pd._CACHE.update(perms=pd.ADMIN)
r = pd.installer()
e = pd.etat()
verifier("installation : 3 salons + categorie", r["ok"] and all(e["salons"].get(k) for k in
         ("categorie", "pointage", "suivi_OF", "suivi_MYM")))
verifier("installation : les boutons sont poses", bool(e["messages"].get("pointage")))
crees = [j for m, c, j in APPELS if m == "POST" and c.endswith("/channels")]
of = next(j for j in crees if j["name"] == "🕐・début-fin-de-shift")
verifier("un seul salon de pointage", len(crees) == 4 and not any("pointage-" in j["name"] for j in crees))
verifier("début-fin : cache a @everyone", any(o["id"] == "999" and int(o["deny"]) & pd.VIEW for o in of["permission_overwrites"]))
verifier("début-fin : vu des deux equipes et de leurs managers, sans ecrire",
         {o["id"] for o in of["permission_overwrites"] if int(o["allow"]) & pd.VIEW and int(o["deny"]) & pd.SEND}
         == {"11", "12", "21", "22"})
verifier("le bot s'ajoute par son identifiant Discord", any(o["id"] == "555" and o["type"] == 1 for o in of["permission_overwrites"]))
bts = next(j for m, c, j in APPELS if m == "POST" and j.get("components"))["components"][0]["components"]
verifier("quatre boutons, marche lu dans le role", [b["custom_id"] for b in bts]
         == [f"ptg:{a}:AUTO" for a in ("arrivee", "pause", "reprise", "depart")])
suivi = next(j for j in crees if j["name"] == "📡・suivi-of")
verifier("suivi-of : chatteurs exclus, managers OF admis",
         not any(o["id"] == "11" for o in suivi["permission_overwrites"]) and any(o["id"] == "21" for o in suivi["permission_overwrites"]))
n = len(APPELS)
pd.installer()
verifier("installation rejouee : rien de recree", not any(m == "POST" and c.endswith("/channels") for m, c, _ in APPELS[n:]))
pd._api = lambda m, c, **k: (500, None) if m == "GET" and c.endswith("/channels") else faux_api(m, c, **k)
n = len(APPELS)
r = pd.installer()
verifier("liste des salons illisible : rien de recree", not r["ok"] and not any(m == "POST" for m, _, _ in APPELS[n:]))
pd._api = faux_api


def clic(action, marche, uid="7", roles=("11", "31"), perms="0", flags=0):
    return pd.traiter({"type": 3, "message": {"flags": flags}, "data": {"custom_id": f"ptg:{action}:{marche}"},
                       "member": {"user": {"id": uid, "username": "yelian"}, "nick": "Yelian",
                                  "roles": list(roles), "permissions": perms}})


# pointer (pur)
r = pd.pointer("OF", "arrivee", "7", "Yelian", ["CHATTER OF", "20h-02h"], maintenant=SOIR - timedelta(minutes=10))
verifier("19h50 avec le role 20h-02h : shift 20-2, a l'heure", r["ok"] and r["evt"]["shift"] == "20-2" and r["evt"]["retard_min"] == 0)
r = pd.pointer("OF", "arrivee", "7", "Yelian", ["CHATTER OF", "20h-02h"], maintenant=SOIR)
verifier("double arrivee refusee", not r["ok"] and "déjà pointé" in r["texte"])
r = pd.pointer("OF", "reprise", "7", "Yelian", [], maintenant=SOIR + timedelta(hours=1))
verifier("reprise sans pause refusee", not r["ok"])
r = pd.pointer("OF", "pause", "7", "Yelian", [], maintenant=SOIR + timedelta(hours=2))
verifier("pause", r["ok"])
r = pd.pointer("OF", "reprise", "7", "Yelian", [], maintenant=SOIR + timedelta(hours=2, minutes=15))
verifier("reprise : duree de la pause", r["ok"] and r["evt"]["pause_s"] == 900 and "15 min" in r["texte"])
r = pd.pointer("OF", "depart", "7", "Yelian", [], maintenant=SOIR + timedelta(hours=5, minutes=30))
verifier("depart : travail net des pauses, parti en avance signale",
         r["ok"] and r["evt"]["travail_s"] == 5 * 3600 + 25 * 60 and r["evt"]["avance_min"] == 30)
r = pd.pointer("OF", "arrivee", "8", "Lamar", ["CHATTER OF", "20h-02h"], maintenant=SOIR + timedelta(minutes=126))
verifier("arrivee en retard : 126 min", r["evt"]["retard_min"] == 126 and "126 min de retard" in r["texte"])
verifier("18h30 avec le role 20h-02h : son shift, en avance, pas 14h-20h en retard",
         pd.shift_de(SOIR - timedelta(minutes=90), ["20-2"]) == ("2026-12-21", "20-2"))
verifier("16h avec le role 20h-02h : remplacement sur 14h-20h",
         pd.shift_de(SOIR - timedelta(hours=4), ["20-2"]) == ("2026-12-21", "14-20"))
verifier("journal du jour : evenements gardes", len(pd.journal("2026-12-21")) == 5)
r = pd.pointer("OF", "arrivee", "8", "Lamar", ["CHATTER OF", "20h-02h"], maintenant=SOIR + timedelta(days=1, minutes=3))
verifier("depart oublie : clos tout seul, nouvelle arrivee acceptee", r["ok"] and r["evt"]["jour"] == "2026-12-22")
# traiter (le clic Discord)
n = len(APPELS)
r = clic("arrivee", "MYM", uid="9", roles=("11",))
verifier("un chatteur OF ne pointe pas sur MYM", "MYM" in r["data"]["content"] and r["data"]["flags"] == 64)
verifier("refus : rien dans le suivi", len(APPELS) == n)
r = clic("arrivee", "MYM", uid="10", roles=("12", "32"))
verifier("clic MYM : reponse privee", r["type"] == 4 and r["data"]["flags"] == 64 and "Arrivée notée" in r["data"]["content"])
verifier("clic MYM : le tableau de son shift suit", SUIVIS and SUIVIS[-1]["uid"] == "10" and SUIVIS[-1]["marche"] == "MYM")
r = clic("arrivee", "OF", uid="11", roles=(), perms=str(pd.ADMIN))
verifier("un admin peut pointer (essais)", "Arrivée notée" in r["data"]["content"])
# les boutons communs : le marche vient du role
def dans(marche, uid):
    return (pd.etat()["presences"][marche].get(uid) or {}).get("statut")


clic("arrivee", "AUTO", uid="20", roles=("11",))
clic("arrivee", "AUTO", uid="21", roles=("12",))
verifier("AUTO : chacun dans son marche", dans("OF", "20") == "en_poste" and dans("MYM", "20") is None
         and dans("MYM", "21") == "en_poste" and dans("OF", "21") is None)
verifier("la confirmation dit l'equipe", "Pointage OF" in clic("pause", "AUTO", uid="20", roles=("11",))["data"]["content"]
         and "Pointage MYM" in clic("pause", "AUTO", uid="21", roles=("12",))["data"]["content"])
n = len(APPELS)
r = clic("arrivee", "AUTO", uid="22", roles=("31",))
verifier("AUTO : sans role de chatteur, refuse sans rien publier", "rôle" in r["data"]["content"] and len(APPELS) == n)
r = clic("arrivee", "AUTO", uid="23", roles=("11", "12"))
verifier("AUTO : les deux roles, on demande", [b["custom_id"] for b in r["data"]["components"][0]["components"]]
         == ["ptg:arrivee:OF", "ptg:arrivee:MYM"] and r["data"]["flags"] == 64 and dans("OF", "23") is None)
r = clic("arrivee", "MYM", uid="23", roles=("11", "12"), flags=64)
verifier("le choix se remplace par la confirmation", r["type"] == 7 and r["data"]["components"] == [] and dans("MYM", "23") == "en_poste")
for a, attendu in (("pause", "pause"), ("reprise", "en_poste"), ("depart", "parti")):
    r = clic(a, "AUTO", uid="23", roles=("11", "12"))
    verifier(f"AUTO : {a} la ou il est pointe, sans redemander", "components" not in r["data"] and dans("MYM", "23") == attendu)
r = clic("depart", "AUTO", uid="23", roles=("11", "12"))
verifier("AUTO : depart sans etre pointe", "pas pointé" in r["data"]["content"])
verifier("pas le sien : None", pd.traiter({"type": 3, "data": {"custom_id": "cpt:x"}}) is None)

# ── un clic ne depend plus de la vitesse de Discord (« n'a pas répondu à temps », 30/12/2026)
import threading
import time


def en_vrai_fond(f):
    t = threading.Thread(target=f, daemon=True)
    FILS.append(t)
    t.start()


def finir():
    while FILS:
        FILS.pop().join(10)


FILS, LECTURES, CONFIRMES = [], [], []
verif_discord._EN_FOND = en_vrai_fond
verif_discord.app_de_reponse = lambda p=None, gid=None: "42"


def discord_lent(m, c, **k):
    if m == "GET" and c.endswith("/roles"):
        LECTURES.append(c)
        time.sleep(1.5)
    return faux_api(m, c, **k)


pd._api = discord_lent
verif_discord.api = lambda m, c, **k: (CONFIRMES.append((m, c, k["json"])) or (200, {}))
pd._CACHE["roles_ts"] = 0.0
t0 = time.time()
for u in range(40, 46):
    r = clic("arrivee", "AUTO", uid=str(u), roles=("11",))
    verifier(f"roles perimes, Discord lent : {u} est confirme tout de suite", r["type"] == 4 and "Arrivée notée" in r["data"]["content"])
verifier("six clics sans attendre Discord", time.time() - t0 < 1.0)
finir()
verifier("les roles relus une seule fois, en fond", len(LECTURES) == 1 and time.time() - pd._CACHE["roles_ts"] < 10)
pd._CACHE.update(roles=None, roles_ts=0.0)
r = clic("depart", "AUTO", uid="40", roles=("11",))
verifier("apres un redemarrage : les roles viennent du disque", r["type"] == 4 and "Départ noté" in r["data"]["content"])
finir()
pd.FICHIER_ROLES.unlink()
pd._CACHE.update(roles=None, roles_ts=0.0)
t0 = time.time()
r = clic("arrivee", "AUTO", uid="40", roles=("11",))
verifier("rien en memoire et Discord lent : accuse de reception avant 3 s", r == {"type": 5, "data": {"flags": 64}} and time.time() - t0 < 1.4)
finir()
verifier("... puis la confirmation, et l'arrivee est notee", len(CONFIRMES) == 1 and CONFIRMES[0][0] == "PATCH"
         and "Arrivée notée" in CONFIRMES[0][2]["content"] and dans("OF", "40") == "en_poste")
pd.FICHIER_ROLES.unlink()
pd._CACHE.update(roles=None, roles_ts=0.0)
r = clic("arrivee", "MYM", uid="50", roles=("12",), flags=64)
finir()
verifier("choix de l'equipe, Discord lent : le message est remplace, ses boutons retires",
         r == {"type": 6} and CONFIRMES[-1][2]["components"] == [] and "Pointage MYM" in CONFIRMES[-1][2]["content"])
pd._api = faux_api
pd._CACHE["roles"] = {"12": "CHETTER MYM"}
pd._CACHE["roles_ts"] = time.time()
r = clic("arrivee", "AUTO", uid="51", roles=("11",))
verifier("un role cree depuis la derniere lecture est relu", "Arrivée notée" in r["data"]["content"])
finir()

# ── ce qui compte pour la paye : aucun shift ne se perd (30/12/2026)
J = datetime(2026, 12, 23, tzinfo=Z)
h = lambda heure, minute=0: J.replace(hour=heure, minute=minute)
R = ["CHATTER OF", "08h-14h"]
p = lambda a, q, uid: pd.pointer("OF", a, uid, "Double", R, maintenant=q)
p("arrivee", h(7, 58), "60"), p("depart", h(13, 52), "60")
r = p("arrivee", h(13, 55), "60")
verifier("double shift, revenu 5 min avant : le second shift, pas le premier en retard",
         r["ok"] and r["evt"]["shift"] == "14-20" and r["evt"]["retard_min"] == 0)
r = p("depart", h(20, 1), "60")
verifier("... et ses heures sont comptees", r["ok"] and r["evt"]["shift"] == "14-20" and r["evt"]["travail_s"] == 6 * 3600 + 360)
p("arrivee", h(8), "61"), p("depart", h(10), "61")
r = p("arrivee", h(10, 30), "61")
verifier("parti par erreur en plein shift : il revient sur le meme", r["ok"] and r["evt"]["shift"] == "8-14")
p("arrivee", h(7, 58), "62")
verifier("double clic avant la fin : toujours refuse", not p("arrivee", h(13, 55), "62")["ok"])
r = p("arrivee", h(14, 1), "62")
verifier("double shift sans depart : le second shift est note, l'oubli est dit",
         r["ok"] and r["evt"]["shift"] == "14-20" and "8h–14h n’a pas été pointé" in r["texte"])
verifier("... et l'arrivee en double reste refusee", not p("arrivee", h(14, 2), "62")["ok"])
p("arrivee", h(7, 58), "63")
r = p("depart", h(14, 10), "63")
verifier("depart juste apres la fin : sur son shift", r["ok"] and r["evt"]["shift"] == "8-14")
import safe_json
vrai = safe_json.write
for rate in ("etat.json", "2026-12-23.json"):
    n = len(pd.journal("2026-12-23"))
    safe_json.write = lambda chemin, *a, **k: False if str(chemin).endswith(rate) else vrai(chemin, *a, **k)
    r = p("arrivee", h(8, 3), "64")
    verifier(f"{rate} pas ecrit : dit PAS enregistre, jamais « notée »",
             not r["ok"] and "pas** été enregistré" in r["texte"] and len(pd.journal("2026-12-23")) == n)
safe_json.write = vrai
verifier("... et il peut recliquer", p("arrivee", h(8, 4), "64")["ok"])

RELUES = []
verif_discord._relire_cles_clics = lambda: RELUES.append(1)
pd.installer_si_possible()
verifier("toutes les 5 min : les cles des clics restent pretes", RELUES == [1])

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
