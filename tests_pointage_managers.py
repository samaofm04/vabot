# -*- coding: utf-8 -*-
"""Verifications de pointage_managers, sans Discord.

python tests_pointage_managers.py
"""
import tempfile
from pathlib import Path

import pointage_discord as pt
import pointage_managers as pm
import verif_discord as vd

ECHECS = []


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


tmp = Path(tempfile.mkdtemp())
pm.ETAT, pm.JOURNAL = tmp / "e.json", tmp / "j"
APPELS, CREES, REFUS = [], [{"id": "50", "type": 4, "name": pm.CATEGORIE}], [False]
ROLES = {"1": "BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "9": "CHATTER OF"}


def api(methode, chemin, **kw):
    c = kw.get("json")
    APPELS.append((methode, chemin, c))
    if chemin.endswith("/users/@me"):
        return 200, {"id": "777"}
    if chemin.endswith("/channels"):
        if methode == "GET":
            return 200, list(CREES)
        CREES.append(dict(c, id=str(1000 + len(CREES))))
        return 201, CREES[-1]
    if REFUS[0]:
        return 500, None
    return 200, {"id": str(5000 + len(APPELS))}


pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
vd._EN_FOND = lambda f: f()
T0 = 1_798_100_000.0
HEURE = [T0]


class _H:
    def timestamp(self):
        return HEURE[0]


pt._maintenant = lambda m=None: _H()


def minute(m, saut=False):
    """Avance minute par minute, comme le site ; saut=True : site arrete."""
    dernier = int((pm.etat().get("tour", T0 - 60) - T0) // 60)
    evts = []
    APPELS.clear()
    for k in ([m] if saut else range(dernier + 1, m + 1)):
        HEURE[0] = T0 + k * 60
        evts += pm.un_tour(HEURE[0])
    return evts


def rappels():
    return [c for me, ch, c in APPELS if me == "POST" and "toujours là" in str((c or {}).get("content"))]


def clic(action, roles=("3",), salon=None):
    APPELS.clear()
    return pm.traiter({"type": 3, "data": {"custom_id": "ptm:" + action}, "channel_id": salon or pm.etat()["salons"]["pointage"],
                       "member": {"roles": list(roles), "user": {"id": "88", "username": "ghost"}}})["data"]["content"]


moi = lambda: pm.etat()["presences"]["88"]

minute(0)
ok([c["name"] for c in CREES[1:]] == list(pm.SALONS.values()) and all(c["parent_id"] == "50" for c in CREES[1:]),
   "deux salons, dans la categorie du pointage")
voit = lambda c: {d["id"] for d in c["permission_overwrites"] if int(d["allow"])}
ok(voit(CREES[1]) == {"1", "3", "4", "5", "777"} and voit(CREES[2]) == {"1", "777"}, "le suivi : les BOSS seulement")
minute(1)
ok(not APPELS or all(m != "POST" for m, _, _ in APPELS), "personne en poste : rien n'est poste")
ok("pour les managers" in clic("arrivee", ["9"]) and not pm.etat()["presences"], "un chatteur : refuse")
ok("Bouton inconnu" in clic("arrivee", salon="1"), "bouton pose ailleurs : refuse")
ok("Arrivée" in clic("la"), "« Je suis la » avant l'arrivee : renvoye vers Arrivee")

ok("Arrivée notée" in clic("arrivee"), "arrivee")
ok("déjà en poste" in clic("arrivee"), "deuxieme arrivee : refusee")
minute(10)
ok(not rappels(), "9 minutes : pas de rappel")
minute(11)
ok(rappels() and rappels()[0]["allowed_mentions"] == {"users": ["88"]}, "10 minutes : mentionne, lui seul")
minute(12)
ok(not rappels(), "la minute suivante : pas un deuxieme rappel")
clic("la")
ok(moi()["repondus"] == 1 and not moi().get("rappel_msg") and any(m == "DELETE" for m, _, _ in APPELS),
   "il clique : repondu, le rappel est retire")
minute(22)
ok(rappels(), "10 minutes apres ce clic : rappel suivant")
ok([e["action"] for e in minute(27)] == ["silence"], "5 minutes de plus sans clic : ne repond pas")
ok(minute(28) == [], "dit une seule fois")
minute(32)
ok(rappels() and any(m == "DELETE" for m, _, _ in APPELS), "nouveau rappel, l'ancien retire")
HEURE[0] = T0 + 33 * 60
clic("la")
ok(moi()["silences_s"] == 21 * 60 and moi()["repondus"] == 1, "de retour : le silence compte, pas comme un rappel repondu")
clic("pause")
ok("en pause" in clic("la"), "« Je suis la » en pause : renvoye vers Reprise")
minute(62)
ok(not rappels(), "en pause : aucun rappel")
HEURE[0] = T0 + 63 * 60
ok("30 min" in clic("reprise"), "reprise : 30 min de pause")
HEURE[0] = T0 + 71 * 60
t = clic("depart")
ok("19 min de travail" in t and "30 min de pause" in t and "21 min sans réponse" in t, "depart : travail sans pause ni silence")

minute(73)
clic("arrivee")
minute(132)
ok(moi()["statut"] == "en_poste", "59 minutes de silence : toujours en poste")
e = minute(133)
ok([x["action"] for x in e] == ["abandon"] and moi()["travail_s"] == 0 and moi()["statut"] == "parti",
   "une heure de silence : clos a son dernier clic")
minute(134)
ok(not rappels(), "clos : plus de rappel")

clic("arrivee")
e = minute(174, saut=True)
ok(not e and rappels(), "le site etait arrete 40 min : rappele, pas accuse")
clic("la")
minute(183)
REFUS[0] = True
minute(200)
REFUS[0] = False
ok(not moi().get("silence"), "Discord refuse les rappels : son silence ne lui est pas compte")
ok(pm.traiter({"type": 3, "data": {"custom_id": "ptg:arrivee:OF"}}) is None, "bouton d'un autre module : laisse")

print("\n%d echec(s)" % len(ECHECS))
raise SystemExit(1 if ECHECS else 0)
