# -*- coding: utf-8 -*-
"""Pointage automatique par MyPuls : present / retard / absent / non verifiable.

MyPuls est remplace par un faux : aucun appel reseau, aucune ecriture dans data/.
    python tests_presence_mypuls.py
"""
import sys
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

import presence_mypuls as pm

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


Z = pm._zone()
DEBUT = datetime(2026, 12, 21, 20, 0, tzinfo=Z)
# messages[uid] = [instants]
MESSAGES = {
    "1": [DEBUT + timedelta(minutes=2)],                         # a l'heure
    "2": [DEBUT - timedelta(days=1), DEBUT + timedelta(minutes=126)],  # en retard
    "3": [DEBUT - timedelta(days=2)],                            # habitue, rien ce soir
    # "4" : jamais sur MyPuls (compte Infloww)
}
ECHEC = {"on": False}


def _api_get(chemin, prm):
    if ECHEC["on"]:
        return {"ok": False, "error": "panne"}
    a = datetime.fromisoformat(prm["start"]).replace(tzinfo=Z)
    b = datetime.fromisoformat(prm["end"]).replace(tzinfo=Z)
    if chemin == "team/messages/stats":
        return {"ok": True, "data": {"data": [
            {"user_id": int(u), "total_messages": sum(1 for t in ts if a <= t <= b)} for u, ts in MESSAGES.items()]}}
    if chemin == "team/messages":
        u = str(prm["chatter"])
        return {"ok": True, "data": {"pagination": {"total_pages": 1}, "data": [
            {"sender_user_id": int(u), "sent_at": t.isoformat()} for t in MESSAGES.get(u, []) if a <= t <= b]}}
    return {"ok": False, "error": "inconnu"}


faux = types.ModuleType("mypuls")
faux.api_get = _api_get
faux._load_chatters = lambda: {"lamar": {"discord": "lamar_dc"}, "ivane@x.fr": {"discord": "vano"}}
faux.api_team_money = lambda a, b: {"ok": True, "ventes": [
    {"attributed_user": "Yelian", "attributed_user_id": 1}, {"attributed_user": "LaMAR", "attributed_user_id": 2},
    {"attributed_user": "Sigma", "attributed_user_id": 3}, {"attributed_user": "Indéterminé (Créatrice)", "attributed_user_id": 99}]}
faux.api_users = lambda: {"ok": True, "membres": [{"email": "ivane@x.fr", "user_id": 4}]}
sys.modules["mypuls"] = faux
pm.FICHIER_IDS = Path(tempfile.mkdtemp()) / "ids.json"

LIGNES = [{"nom": "Yelian", "discord": ""}, {"nom": "Lamar", "discord": "@lamar_dc"},
          {"nom": "SIGMA", "discord": ""}, {"nom": "Ivane", "discord": "vano"}, {"nom": "Inconnu", "discord": ""}]

v = pm.verdicts("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(minutes=5))
verifier("avant 10 min : aucun verdict", v == {})

v = pm.verdicts("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(minutes=30))
verifier("a ecrit dans les 10 min : present", v["Yelian"]["etat"] == "present" and v["Yelian"]["final"])
verifier("rien apres 10 min : retard provisoire", v["SIGMA"]["etat"] == "retard" and not v["SIGMA"]["final"])
verifier("relie par son Discord", "Lamar" in v and v["Lamar"]["etat"] == "retard")
verifier("Infloww : non verifiable, pas absent", v["Ivane"]["etat"] == "" and "non vérifiable" in v["Ivane"]["motif"])
verifier("inconnu : non verifiable", v["Inconnu"]["etat"] == "" and "non vérifiable" in v["Inconnu"]["motif"])

v = pm.verdicts("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(hours=3, minutes=5))
verifier("1er message tardif : retard final, heure donnee",
         v["Lamar"]["etat"] == "retard" and v["Lamar"]["final"] and "22h06" in v["Lamar"]["motif"])
verifier("rien a la moitie : absent", v["SIGMA"]["etat"] == "absent" and v["SIGMA"]["final"])
verifier("Infloww jamais absent", v["Ivane"]["etat"] == "")
verifier("le libelle Indetermine n est pas un chatteur",
         not any("indetermine" in k for k in pm.ids_par_nom()["ids"]))

v = pm.verdicts("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(hours=4),
                deja={"Yelian": {"final": True}})
verifier("un verdict final n est pas relu", "Yelian" not in v)

# le dernier message du shift
MESSAGES["1"] += [DEBUT + timedelta(hours=5, minutes=42), DEBUT + timedelta(hours=7)]   # 01h42, puis hors shift
pm._CACHE_COMPTES.clear()
d = pm.derniers("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(hours=8), pause_s=0)
verifier("dernier message : l heure, celui d apres le shift ignore", d["Yelian"] == {"heure": "01h42", "total": 2})
verifier("dernier message : relie par son Discord", d["Lamar"]["heure"] == "22h06")
verifier("dernier message : rien pour qui n a pas ecrit", set(d) == {"Yelian", "Lamar"})
d = pm.derniers("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(hours=8), deja={"Yelian": 2}, pause_s=0)
verifier("dernier message : pas relu sans nouveau message", set(d) == {"Lamar"})
verifier("dernier message : rien avant le shift",
         pm.derniers("2026-12-21", "20-2", LIGNES, maintenant=DEBUT - timedelta(hours=1), pause_s=0) == {})

pm._CACHE_COMPTES.clear()
ECHEC["on"] = True
try:
    pm.verdicts("2026-12-21", "20-2", LIGNES, maintenant=DEBUT + timedelta(hours=4))
    verifier("MyPuls en panne : leve au lieu d accuser", False)
except RuntimeError:
    verifier("MyPuls en panne : leve au lieu d accuser", True)

# --- le « blaze presque pareil » (27/12/2026) : pseudo d'equipe MyPuls,
# Discord relie par son identifiant, un mot du nom
ECHEC["on"] = False
faux.api_users = lambda: {"ok": True, "membres": [
    {"email": "ivane@x.fr", "user_id": 4},
    {"email": "f@x.fr", "user_id": 5, "creators": [{"pseudo": "Fréjus"}, {"pseudo": "Fréjus"}]},
    {"email": "m@x.fr", "user_id": 6, "creators": [{"pseudo": "Mickael"}]},
    {"email": "d1@x.fr", "user_id": 7, "creators": [{"pseudo": "Double"}]},
    {"email": "d2@x.fr", "user_id": 8, "creators": [{"pseudo": "Double"}]}]}
pm.FICHIER_IDS = Path(tempfile.mkdtemp()) / "ids.json"
t = pm.ids_par_nom()
ch = {"b@x.fr": {"discord": "1551685501927424071"}}
I = dict(t["ids"], **{"bx.fr": 9, "bxfr": 9})
verifier("pseudo d equipe : Frejus = Fréjus", pm._uid_de("Frejus", "frejusdjideme", {}, t["ids"], t["pseudos"]) == 5)
verifier("un mot du nom : Itokiana Mickael -> Mickael",
         pm._uid_de("Itokiana Mickael", "itokianamickael", {}, t["ids"], t["pseudos"]) == 6)
verifier("pseudo porte par deux membres : personne", pm._uid_de("Double", "", {}, t["ids"], t["pseudos"]) is None)
verifier("Discord relie par son identifiant", pm._uid_de("Angelio", "ba_doo", ch, I, t["pseudos"], "1551685501927424071") == 9)
verifier("sans identifiant, pas de lien devine", pm._uid_de("Angelio", "ba_doo", ch, I, t["pseudos"]) is None)

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
