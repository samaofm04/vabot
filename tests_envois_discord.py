# -*- coding: utf-8 -*-
"""Push et mass DM jour par jour sur YouLab AGENCY (envois_discord).

    python tests_envois_discord.py

Aucun appel a Discord ni a MyPuls : tout est simule, l'etat vit dans un dossier temporaire.
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import envois_discord as ed
import pointage_discord as pt

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


ed.ETAT = Path(tempfile.mkdtemp()) / "envois.json"
APPELS = []


def api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    if chemin == "/users/@me":
        return 200, {"id": "555"}
    return 200, {"id": chemin.rsplit("/", 1)[1] if methode == "PATCH" else str(1000 + len(APPELS))}


pt._api, pt.guilde = api, lambda: "999"
pt._id_role = lambda n: {"MANAGER OF": "21", "MANAGER MYM": "22", "BOSS": "1", "MANAGEW CHETTEW": "3", "CHATTER OF": "11"}.get(n)
J = datetime(2026, 12, 26, 15, 0, tzinfo=pt._zone())


def e(t, texte, genre="Mass DM", **kw):
    return {"id": kw.pop("id", t + texte), "t": t, "genre": genre, "texte": texte, **kw}


COMPTES = [{"cle": "lola-of", "nom": "Lola", "plat": "OF"}, {"cle": "julia-of", "nom": "Julia", "plat": "OF"},
           {"cle": "emma-mym", "nom": "Emma", "plat": "MYM"}]
LU = {"comptes": COMPTES, "illisible": {},
      "partis": {"lola-of": [e("14:04", "Coucou toi, tu fais quoi", recus=5680, vus=549)], "julia-of": [], "emma-mym": [e("08:00", "Bonjour", "Push")]},
      "prevus": {"lola-of": [e("14:00", "Coucou toi", id="1"), e("18:00", "Regarde @mya", id="2", sfs=True)], "julia-of": [],
                 "emma-mym": [e("20:00", "Bonsoir", "Push", id="push9"), e("21:00", "Relance", id="lot7")]}}
LUS = []


def tour(quand):
    APPELS.clear()
    return ed.un_tour(lambda j: LUS.append(j) or LU, maintenant=quand)


def emb(plat, nom=None):
    j = next(j for m, c, j in APPELS if j and "embeds" in j and c.startswith(f"/channels/{ed.etat()['salons'][plat]}/"))
    return j if nom is None else next(x for x in j["embeds"] if x["title"] == nom)


tour(J)
crees = [j for m, c, j in APPELS if c.endswith("/channels")]
verifier("une categorie, deux salons", [j["name"] for j in crees] == [ed.CATEGORIE, *ed.SALONS.values()])
of = {o["id"]: o for o in crees[1]["permission_overwrites"]}
verifier("envois-of : managers OF et boss, pas les chatteurs ni les managers MYM", {"21", "1", "3"} <= set(of) and not {"11", "22"} & set(of))
verifier("hier jamais suivi : pas invente", LUS == ["2026-12-26"])
verifier("le jour en titre", emb("OF")["content"] == "## Samedi 26 décembre")
L = emb("OF", "Lola")
verifier("prevu et parti a 4 min : un seul, avec ses vues", L["description"].count("Coucou") == 1 and "✅ **14h04** Mass DM · 5\u202f680 reçus, 549 vus" in L["description"])
verifier("a venir", "⏳ **18h00** Mass DM SFS · prévu" in L["description"] and L["footer"]["text"] == "1 envoyé(s) · 1 à venir")
verifier("compte sans rien : dit", emb("OF", "Julia")["description"] == "Rien envoyé, rien de prévu.")
verifier("MYM : push et mass DM ensemble", all(x in emb("MYM", "Emma")["description"] for x in ("✅ **08h00** Push", "⏳ **20h00** Push", "⏳ **21h00** Mass DM")))
tour(J + timedelta(minutes=10))
verifier("rien de neuf : aucun appel", not APPELS)

# l'heure passe : la file ne montre plus rien
LU["prevus"]["lola-of"] = []
tour(J.replace(hour=18, minute=40))
verifier("18h40 : encore en attente du releve", "prévu" in ed.composer("OF", "2026-12-26", ed.etat()["jours"]["2026-12-26|OF"], 1120)["embeds"][0]["description"])
tour(J.replace(hour=19, minute=20))
verifier("19h20 : pas parti", "🔴 **18h00** Mass DM SFS · **pas parti**" in emb("OF", "Lola")["description"] and "1 pas parti(s)" in emb("OF", "Lola")["footer"]["text"])

# retire de la file avant son heure ; une source muette ne retire rien
LU["prevus"]["emma-mym"] = []
LU["illisible"] = {"emma-mym": "lot"}
tour(J.replace(hour=19, minute=30))
verifier("push retire avant l'heure : disparait", "20h00" not in emb("MYM", "Emma")["description"])
verifier("programmes illisibles : ils restent", "21h00" in emb("MYM", "Emma")["description"])
LU["illisible"] = {}
LU["partis"]["lola-of"] = None
b = tour(J.replace(hour=19, minute=40))
verifier("MyPuls ne repond pas : l'envoi connu reste", b["2026-12-26|OF"] == "inchangé")

# le lendemain : le meme message devient le resume
LU["partis"]["lola-of"] = [e("14:04", "Coucou toi, tu fais quoi", recus=5000, vus=500), e("22:00", "Photo @x", sfs=True, recus=5000, vus=700)]
mid = ed.etat()["jours"]["2026-12-26|OF"]["id"]
LUS.clear()
tour(J + timedelta(hours=10))
r = next(j for m, c, j in APPELS if m == "PATCH" and c.endswith(mid))
t = r["embeds"][0]["description"]
verifier("resume a la place du detail", r["embeds"][0]["title"] == "Résumé de la journée · 2 envois" and len(r["embeds"]) == 1)
verifier("resume : chiffres", "✅ **Lola** · 2 Mass DM\n-# dont 1 SFS · 10\u202f000 reçus · 12 % de vus" in t)
verifier("resume : pas partis et rien envoye", "🔴 1 pas parti(s) : 18h00 Mass DM" in t and "⚠️ **Julia** · rien envoyé" in t)
verifier("et le nouveau jour s'ouvre dessous", any(m == "POST" and j.get("content") == "## Dimanche 27 décembre" for m, c, j in APPELS))
tour(J + timedelta(hours=21, minutes=5))
LUS.clear()
tour(J + timedelta(hours=22))
verifier("apres midi : hier est clos, plus relu", LUS == ["2026-12-27"])

LU["comptes"] = []
n = len(ed.etat()["jours"])
tour(J + timedelta(days=2, hours=1))
verifier("aucun compte lu : pas de journee vide", len(ed.etat()["jours"]) == n)
gros = {"comptes": {str(i): {"nom": f"M{i}", "prevus": {}, "partis": [e(f"{h:02d}:{m:02d}", "x" * 120, recus=9999, vus=99) for h in range(24) for m in (0, 30)]} for i in range(6)}}
c = ed.composer("OF", "2026-12-26", gros, 1439)
verifier("grosse journee : sous la limite de Discord", sum(len(x["title"]) + len(x["description"]) + len(x["footer"]["text"]) for x in c["embeds"]) < 6000)
print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
