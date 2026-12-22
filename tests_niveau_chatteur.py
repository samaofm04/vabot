# -*- coding: utf-8 -*-
"""Niveau de chatting <-> role Discord. Discord est faux : aucun appel reseau.
    python tests_niveau_chatteur.py
"""
import sys
import niveau_chatteur as nc

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


ROLES = [{"id": "3", "name": "🥉・CHATTER DÉBUTANT"}, {"id": "2", "name": "🥈・CHATTER INTERMÉDIAIRE"},
         {"id": "1", "name": "🥇・CHATTER AVANCÉ"}, {"id": "9", "name": "🎓・CHATTER FORMÉ"},
         {"id": "8", "name": "🤝・ANCIEN CHATTER"}, {"id": "7", "name": "CHATTER OF"}]
verifier("les trois roles reconnus, pas FORMÉ ni ANCIEN",
         nc.roles_niveau(ROLES) == {"debutant": "3", "intermediaire": "2", "avance": "1"})
verifier("lecture du role", nc.niveau_de(["7", "2"], ROLES) == "intermediaire")
verifier("aucun role : vide", nc.niveau_de(["7", "9"], ROLES) == "")
verifier("deux roles : le plus haut", nc.niveau_de(["3", "1"], ROLES) == "avance")

MEMBRE = {"roles": ["7", "9", "3"]}
APPELS, REFUS = [], set()


def http(m, c, **kw):
    APPELS.append((m, c.rsplit("/", 1)[-1]))
    if m in REFUS:
        return 403, {}
    r = c.rsplit("/", 1)[-1]
    if m == "PUT":
        MEMBRE["roles"].append(r)
    if m == "DELETE":
        MEMBRE["roles"].remove(r)
    return (200, {"roles": list(MEMBRE["roles"])}) if m == "GET" else (204, {})


r = nc.poser(http, "g", "u", "avance", ROLES)
verifier("monter de niveau : nouveau pose, ancien retire", r["ok"] and set(MEMBRE["roles"]) == {"7", "9", "1"})
verifier("pose AVANT de retirer", [a[0] for a in APPELS] == ["GET", "PUT", "DELETE"])
APPELS.clear()
verifier("meme niveau : rien a faire", nc.poser(http, "g", "u", "avance", ROLES)["ok"] and [a[0] for a in APPELS] == ["GET"])
REFUS.add("PUT")
r = nc.poser(http, "g", "u", "debutant", ROLES)
verifier("Discord refuse : dit, et l ancien niveau reste", not r["ok"] and "Siri" in r["erreur"] and "1" in MEMBRE["roles"])
REFUS.clear()
r = nc.poser(http, "g", "u", "", ROLES)
verifier("aucun niveau : retire, le reste intact", r["ok"] and set(MEMBRE["roles"]) == {"7", "9"})
verifier("niveau inconnu refuse", not nc.poser(http, "g", "u", "dieu", ROLES)["ok"])
verifier("role absent du serveur : dit", "n'existe pas" in nc.poser(http, "g", "u", "avance", ROLES[:2])["erreur"])

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
