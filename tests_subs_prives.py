# -*- coding: utf-8 -*-
"""Le salon prive des subs de tous (subs_prives).

    python tests_subs_prives.py

Rien ne sort : MyPuls, Discord et le fichier d'etat sont remplaces."""
import datetime as dt
import json
import tempfile
from pathlib import Path

import podium_discord as pod
import subs_prives as sp
import tickets_discord as tk
import verif_discord

sp.PAUSE_S = 0
sp.ETAT_FICHIER = Path(tempfile.mkdtemp()) / "subs_prives.json"
OK = KO = 0


def verifier(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ok    " if cond else "  ECHEC ") + nom + ("" if cond else f"  -> {detail}"))


APPELS, PANNE, LECTURES = [], {}, []
JOUR_MP = {}
ROLES = [{"id": "10", "name": "BOSS"}, {"id": "11", "name": "🛡️ Manager"}, {"id": "12", "name": "🤝 Helper"},
         {"id": "13", "name": "✅ Vérifié"}]


def faux_api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    for bout, code in PANNE.items():
        if bout == (methode + " " + chemin)[:len(bout)]:
            return code, {}
    if chemin.endswith("/roles"):
        return 200, ROLES
    if chemin == "/users/@me":
        return 200, {"id": "77"}
    if methode == "POST" and chemin.endswith("/channels"):
        return 201, {"id": "500", **kw["json"]}
    if methode == "POST":
        return 200, {"id": str(600 + len(APPELS))}
    return 200, {}


def faux_mypuls(du, au, forcer=False):
    LECTURES.append((du, au))
    return ({t: dict(x) for t, x in JOUR_MP.items()}, "") if JOUR_MP else (None, "HTTP 500")


verif_discord.api = faux_api
pod._lire_mypuls = faux_mypuls
tk._epingler_sans_avis = lambda s, m: APPELS.append(("EPINGLE", s, m))
PARIS = pod._maintenant().tzinfo
T0 = dt.datetime(2026, 12, 22, 12, 40, tzinfo=PARIS)
SALONS = {"1": {"id": "1", "name": "🔒 STAFF", "type": 4}}


def va(n, *ts, autres=(), quand=0.0):
    return {"numero": n, "pseudo": f"nom_{n}", "trackings": list(ts), "autres": list(autres), "quand": quand}


R = {"vas": [va(101, "liasxcret/c1"), va(102, "liasxcret/c2", "emy.brw/c9"), va(103, autres=["liasxcret/c3"])]}
MP = {}


def mp(t, total, nom="Instagram VA"):
    MP[t] = {"subs_total": total, "subs": 0, "nom": nom}


mp("liasxcret/c1", 40), mp("liasxcret/c2", 7), mp("emy.brw/c9", 5), mp("liasxcret/c3", 3)
mp("liasxcret/c4", 9, "Instagram VA 228 @partie"), mp("liasxcret/c5", 900, "Twitter VA 12 @autre")
JOUR_MP.update({t: dict(x, subs=n) for (t, x), n in zip(MP.items(), (4, 0, 0, 1, 0, 50))})


FANS = {}


def aller(quand=T0):
    APPELS.clear()
    b = sp.passage(MP, R, SALONS, quand, fans=FANS or None)
    return b, [a for a in APPELS if a[0] == "POST" and a[1].endswith("/messages")]


print("— la creation")
ROLES.append({"id": "14", "name": "Manager"})
try:
    aller()
    leve = False
except RuntimeError:
    leve = True
verifier("deux roles Manager : ambigu, rien n'est cree", leve and not any(a[0] == "POST" for a in APPELS))
ROLES.pop()
b, postes = aller()
creation = next(a[2] for a in APPELS if a[1].endswith("/channels") and a[0] == "POST")
droits = {o["id"]: (int(o["allow"]), int(o["deny"])) for o in creation["permission_overwrites"]}
verifier("cache a tous, lu du BOSS et du Manager, en lecture seule ; ni Helper ni VA",
         set(droits) == {"1488331963575177247", "10", "11", "77"} and droits["10"] == droits["11"] == (66560, 2048) and droits["1488331963575177247"] == (0, 1024)
         and droits["10"][0] & 1024 and not droits["10"][0] & 2048, droits)
verifier("range dans STAFF", creation["parent_id"] == "1")
verifier("premier passage : le tableau seul, pas les anciens subs", len(postes) == 1 and "📊" in postes[0][2]["embeds"][0]["title"], postes)
t = postes[0][2]["embeds"][0]
verifier("subs du jour d'avant l'installation compris, Twitter exclu", t["title"] == "📊 22/12 · 5 subs · 1 VA" and b["total"] == 5, t)
verifier("sans VA affiche a part", "⚠️ Sans VA : **1**" in t["description"], t)
verifier("epingle", ("EPINGLE", "500", sp._etat()["tableau"]) in APPELS)
SALONS["500"] = {"id": "500", "name": sp.NOM_SALON, "type": 0}

print("— les nouveaux subs")
b, postes = aller()
verifier("rien de neuf : tableau modifie sur place, aucun message", not postes and any(a[0] == "PATCH" for a in APPELS))
verifier("salon cree une seule fois", not any(a[1].endswith("/channels") for a in APPELS))
mp("liasxcret/c1", 42), mp("emy.brw/c9", 6), mp("liasxcret/c4", 10, "Instagram VA 228 @partie"), mp("liasxcret/c5", 950, "Twitter VA 12")
b, postes = aller()
verifier("un message par sub, dans l'ordre, avec le total du jour", [p[2]["content"] for p in postes] == [
    "💸 +1 · VA 101 · nom\\_101 · Lia · 5 aujourd’hui", "💸 +1 · VA 101 · nom\\_101 · Lia · 6 aujourd’hui",
    "💸 +1 · VA 102 · nom\\_102 · Emy · 1 aujourd’hui",
    "⚠️ +1 · sans VA · Instagram VA 228 \\@partie · Lia · 1 aujourd’hui"], [p[2]["content"] for p in postes])
verifier("pas de ping", all(p[2]["allowed_mentions"] == {"parse": []} and p[2]["flags"] == 4096 for p in postes))
patch = next(a[2] for a in APPELS if a[0] == "PATCH")["embeds"][0]
verifier("tableau du plus grand au plus petit", patch["title"] == "📊 22/12 · 9 subs · 2 VA"
         and patch["description"].startswith("**6** · VA 101 · nom\\_101\n**1** · VA 102"), patch)
verifier("une seule lecture MyPuls en plus de la journee", LECTURES == [("2026-12-22", "2026-12-22")], LECTURES)
mp("liasxcret/c1", 41)
aller()
mp("liasxcret/c1", 42)
verifier("compteur qui baisse puis remonte : rien", not aller()[1])

print("— beaucoup d'un coup")
sp.PAR_PASSAGE = 10
mp("liasxcret/c1", 67)
b, postes = aller()
verifier("etales : 10 envoyes, 15 gardes sur le disque", len(postes) == 10 and b["attente"] == 15
         and len(json.loads(sp.ETAT_FICHIER.read_text())["file"]) == 15, b)
PANNE["POST /channels"] = 429
verifier("limite Discord : la file reste entiere", aller()[0]["attente"] == 15)
PANNE.clear()
b, suite = aller()
b, fin = aller()
suivis = [p[2]["content"].rsplit("· ", 1)[1].split(" ")[0] for p in postes + suite + fin]
verifier("aucun sub oublie, aucun dit deux fois", suivis == [str(n) for n in range(7, 32)] and b["attente"] == 0, suivis)
vrai = verif_discord.api


def coupe(methode, chemin, **kw):
    if methode == "POST":
        faux_api(methode, chemin, **kw)
        raise KeyboardInterrupt                 # le processus meurt juste apres l'envoi
    return faux_api(methode, chemin, **kw)


mp("liasxcret/c1", 69)
verif_discord.api = coupe
try:
    aller()
except KeyboardInterrupt:
    pass
premier = [a[2]["content"] for a in APPELS if a[0] == "POST"]
verif_discord.api = vrai
b, postes = aller()
verifier("redemarrage au milieu : pas de doublon, la suite part", len(premier) == len(postes) == 1
         and "32 auj" in premier[0] and "33 auj" in postes[0][2]["content"], (premier, postes))
d = sp._etat()
d["file"] = [{"nom": "VA 101 · x", "model": "Lia", "orphelin": False, "date": "2026-12-21", "n": 4}]
sp._ecrire(d)
verifier("reste d'hier : dit a sa date", aller()[1][0][2]["content"].endswith("· 4 le 21/12"))
mp("liasxcret/c1", 42)
sp.PAR_PASSAGE = 100

print("— l'arobase du fan")
FANS["liasxcret/c1"] = {"n0": 0, "l": [["1", "deja_dit", 1.0, 1.0]]}
aller()
FANS["liasxcret/c1"]["l"] += [["2", "u5551", 2.0, 2.0], ["3", "jo_e", 3.0, 3.0]]
mp("liasxcret/c1", 72)
b, postes = aller()
verifier("chaque sub avec son fan, celui d'avant l'installation ignore",
         [p[2]["content"].split(" · ")[3:5] for p in postes] == [["@u5551", "Lia"], ["@jo\\_e", "Lia"], ["Lia", "36 aujourd’hui"]],
         [p[2]["content"] for p in postes])

print("— les pannes")
PANNE["POST /channels"] = 429
mp("liasxcret/c2", 8)
aller()
PANNE.clear()
b, postes = aller()
verifier("limite Discord : repris au passage suivant", len(postes) == 1 and b["dits"] == 1, b)
PANNE["PATCH"] = 500
verifier("tableau en panne : pas de second tableau", not aller()[1])
PANNE["PATCH"] = 404
verifier("tableau supprime : repose et epingle", len(aller()[1]) == 1 and any(a[0] == "EPINGLE" for a in APPELS))
PANNE.clear()

print("— le lendemain")
demain = T0 + dt.timedelta(days=1)
garde = dict(JOUR_MP)
JOUR_MP.clear()
mp("liasxcret/c1", 73)
b, postes = aller(demain)
verifier("subs du jour illisibles : rien n'est perdu", b == {} and not postes)
JOUR_MP.update({t: dict(x, subs=1 if t == "liasxcret/c1" else 0) for t, x in MP.items()})
b, postes = aller(demain)
verifier("le tableau repart de zero, le sub en attente est dit", b["neufs"] == 1 and b["total"] == 1, b)
R["vas"].append(va(104, "liasxcret/c8", quand=demain.timestamp()))
mp("liasxcret/c8", 1, "Instagram VA 104 @nom_104")
b, postes = aller(demain)
verifier("lien cree dans la journee : son premier sub compte", b["neufs"] == 1 and b["total"] == 2, b)
verifier("aucun VA entre deux fiches : pas compte deux fois",
         len([g for g in sp.groupes(MP, R) if "liasxcret/c8" in g["trackings"]]) == 1)
gros = [{"nom": f"VA {i} · {'x' * 30}", "jour": 1, "orphelin": False} for i in range(300)]
e = sp.tableau(gros, "2026-12-23", "01 h 00")["embeds"][0]
import re
montres = e["description"].count("**1** ·")
verifier("trop de VA : le reste est compte", len(e["description"]) <= 4096
         and int(re.search(r"et (\d+) autres VA", e["description"])[1]) + montres == 300 and "300 subs" in e["title"])
del SALONS["500"]
verifier("salon supprime a la main : pas refait", aller(demain)[0] == {} and not APPELS)

print(f"\n{OK} OK / {KO} ECHEC(S)")
raise SystemExit(1 if KO else 0)
