# -*- coding: utf-8 -*-
"""suivi-of / suivi-mym : quatre tableaux par jour (suivi_shifts).

    python tests_suivi_shifts.py

Aucun appel a Discord : l'API est simulee et l'etat vit dans un dossier temporaire.
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import connexions_shifts as cs
import pointage_discord as pt
import safe_json
import suivi_shifts as sv

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
pt.FICHIER_ETAT, pt.DOSSIER_JOURNAL = tmp / "etat.json", tmp / "pointage"
sv.ETAT, cs.ETAT = tmp / "suivi.json", tmp / "cnx.json"
APPELS, PERDUS = [], set()


def api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    if methode == "PATCH" and chemin.rsplit("/", 1)[1] in PERDUS:
        return 404, {}
    return 200, {"id": chemin.rsplit("/", 1)[1] if methode == "PATCH" else str(1000 + len(APPELS))}


pt._api = api
safe_json.write(str(pt.FICHIER_ETAT), {"salons": {"suivi_OF": "1", "suivi_MYM": "2"}, "messages": {"tableau_OF": "77"}, "presences": {}})
Z = pt._zone()
J = "2026-12-28"
T = datetime(2026, 12, 28, 1, 0, tzinfo=Z)
PLANNING = {("OF", "14-20"): [{"nom": "Yelian", "did": "7"}, {"nom": "Lamar", "did": "8"}, {"nom": "Lamar", "did": "8"},
                              {"nom": "Mazid", "did": "9"}, {"nom": "Ivane", "did": "10"}, {"nom": "Sanscompte", "did": ""}]}
LUS = []


def lire(marche, jour, shift):
    LUS.append((marche, jour, shift))
    return PLANNING.get((marche, shift), [])


def pointer(action, uid, nom, h, m=0, roles=("CHATTER OF", "14h-20h")):
    quand = T.replace(hour=h, minute=m)
    r = pt.pointer("OF", action, uid, nom, list(roles), maintenant=quand)
    assert r["ok"], r
    sv.au_clic(r["evt"], maintenant=quand)
    return r


def texte(shift="14-20", quand=None):
    sv._equipes.clear()
    sv.un_tour(lire, maintenant=quand)
    f = sv.etat()["shifts"][f"{J}|OF|{shift}"]
    return next(j for m, c, j in reversed(APPELS) if j and "embeds" in j and (c.endswith(f["id"]) or m == "POST"
                and j["embeds"][0]["title"].startswith("OF · 14h")))["embeds"][0]


sv.un_tour(lire, maintenant=T)
verifier("1h du matin : rien encore pour aujourd'hui", not sv.etat()["shifts"])
verifier("l'ancien « En direct » est retire", ("DELETE", "/channels/1/messages/77", None) in APPELS and "tableau_OF" not in pt.etat()["messages"])
APPELS.clear()
sv.un_tour(lire, maintenant=T.replace(minute=20))
posts = [(c, j) for m, c, j in APPELS if m == "POST"]
verifier("1h20 : quatre tableaux par marche", [c for c, _ in posts] == ["/channels/1/messages"] * 4 + ["/channels/2/messages"] * 4)
verifier("dans l'ordre des shifts", [j["embeds"][0]["title"][:12] for _, j in posts[:4]] == ["OF · 02h-08h", "OF · 08h-14h", "OF · 14h-20h", "OF · 20h-02h"])
verifier("le jour en titre, une seule fois", [bool(j.get("content")) for _, j in posts[:4]] == [True, False, False, False]
         and posts[0][1]["content"] == "## Lundi 28 décembre")
verifier("aucune mention qui sonne", all(j["allowed_mentions"] == {"parse": []} for _, j in posts))
n = len(APPELS)
sv.un_tour(lire, maintenant=T.replace(minute=21))
verifier("rien n'a change : aucun appel", len(APPELS) == n)

e = texte(quand=T.replace(hour=10))
verifier("avant le shift : attendus, personne absent", e["description"].count("⚪") == 4 and "absent" not in e["description"])
verifier("deux models, une seule ligne", e["description"].count("Lamar") == 1)
verifier("sans Discord : jamais absent", "❔ **Sanscompte**" in e["description"])

r = pointer("arrivee", "7", "✅ Yelian", 13, 45)
verifier("en avance : dit au chatteur", "15 min en avance" in r["texte"])
e = texte(quand=T.replace(hour=13, minute=46))
verifier("en avance : trace", "🟢 **Yelian** · <@7>\n-# arrivé à 13h45 · 15 min en avance" in e["description"])
pointer("arrivee", "8", "Lamar", 14, 20)
pointer("arrivee", "99", "Remplacant", 14, 2)
e = texte(quand=T.replace(hour=14, minute=30))
verifier("en retard", "14h20 · ⏰ **20 min de retard**" in e["description"])
verifier("absents pour l'instant, en tete", e["description"].startswith("🔴 **Ivane**") and e["description"].count("absent pour l’instant") == 2)
verifier("pas prevu au planning : montre quand meme", "🟢 <@99>\n-# pas prévu au planning · arrivé à 14h02" in e["description"])
verifier("le compte", e["footer"]["text"] == "en cours · 2/5 pointé(s) · 2 absent(s)")

safe_json.write(str(cs.ETAT), {"shifts": {f"{J}|OF|14-20": {"vus": {"500": {"de": T.replace(hour=14, minute=5).timestamp()}},
                                                         "equipe": [{"did": "9", "uid": "500"}, {"did": "10", "uid": "501"}]}}})
e = texte(quand=T.replace(hour=14, minute=31))
verifier("vu sur MyPuls : pas absent", "🟡 **Mazid** · <@9>\n-# pas pointé, mais vu sur MyPuls dès 14h05" in e["description"]
         and e["description"].count("absent pour l’instant") == 1)

pointer("pause", "7", "Yelian", 15)
verifier("en pause", "en pause depuis 15h00" in texte(quand=T.replace(hour=15, minute=1))["description"])
pointer("reprise", "7", "Yelian", 15, 20)
pointer("depart", "7", "Yelian", 19, 0)
e = texte(quand=T.replace(hour=19, minute=1))
verifier("parti avant la fin", "pause 20 min · parti à 19h00, 4h55 de travail · ⚠️ 1h00 avant la fin" in e["description"])

PLANNING[("OF", "14-20")] = []
verifier("planning vide d'un coup : les attendus restent", "Ivane" in texte(quand=T.replace(hour=19, minute=10))["description"])
LUS.clear()
e = texte(quand=T.replace(hour=20, minute=30))
verifier("shift fini : absent, sans « pour l'instant »", "-# absent\n" in e["description"] + "\n" and "pour l’instant" not in e["description"])
verifier("shift fini : le planning n'est plus relu", ("OF", J, "14-20") not in LUS and ("OF", J, "20-2") in LUS)
e = texte(quand=T.replace(hour=22, minute=5))
verifier("depart oublie", "départ pas pointé" in e["description"])
verifier("2 h apres : clos", sv.etat()["shifts"][f"{J}|OF|14-20"].get("clos"))

PERDUS.add(sv.etat()["shifts"][f"{J}|OF|20-2"]["id"])
n = len(APPELS)
sv.un_tour(lire, maintenant=T.replace(hour=23) + timedelta(days=0))
sv.un_tour(lire, maintenant=T + timedelta(days=1))
verifier("minuit : le 20h-2h de la veille vit encore", not sv.etat()["shifts"][f"{J}|OF|20-2"].get("clos"))
PLANNING[("OF", "20-2")] = [{"nom": "Diary", "did": "30"}]
sv._equipes.clear()
sv.un_tour(lire, maintenant=T + timedelta(days=1, minutes=5))
verifier("message supprime a la main : repose", any(m == "POST" for m, _, _ in APPELS[n:]))


def casse(*a):
    raise RuntimeError("planning illisible")


sv._equipes.clear()
b = sv.un_tour(casse, maintenant=T + timedelta(days=1, minutes=10))
verifier("planning illisible : une erreur dite, pas d'arret", "erreur" in b.values())
gros = sv.composer("OF", J, "14-20", {"attendus": [{"nom": "N" * 40 + str(i), "did": str(10**18 + i)} for i in range(80)]}, [], {}, T)
verifier("beaucoup de monde : reste sous la limite et le dit", len(gros["embeds"][0]["description"]) < 4096 and "autre(s)" in gros["embeds"][0]["description"])
apres = sv.composer("OF", J, "2-8", {"attendus": [{"nom": "A", "did": "1"}], "cree": T.replace(hour=19).timestamp()}, [], {}, T.replace(hour=19))
verifier("tableau pose apres coup : personne n'est accuse", "🔴" not in apres["embeds"][0]["description"] and "pas pointé" in apres["embeds"][0]["description"])

# Ronel, samedi 26/12/2026 : son jour de repos, le suivi le donnait « absent ».
_f = {"attendus": sv.attendus_de([{"nom": "Ronel", "did": "21", "repos": True}, {"nom": "Eudes", "did": "22"}]), "cree": 0}
_nuit = datetime(2026, 12, 26, 22, 0, tzinfo=Z)
_e = sv.composer("MYM", "2026-12-26", "20-2", _f, [], {}, _nuit)["embeds"][0]
verifier("jour de repos : dit, jamais absent, pas compte", "💤 **Ronel** · <@21>\n-# jour de repos" in _e["description"] and "🔴 **Eudes**" in _e["description"] and _e["footer"]["text"] == "en cours · 0/1 pointé(s) · 1 absent(s)")
_e = sv.composer("MYM", "2026-12-26", "20-2", _f, [{"uid": "21", "nom": "Ronel", "action": "arrivee", "ts": _nuit.timestamp()}], {}, _nuit)["embeds"][0]
verifier("il vient quand meme : son arrivee se voit", "🟢 **Ronel**" in _e["description"] and "repos" not in _e["description"])
import chatting
_sam = lambda off, v=None: chatting.en_repos({"off": off, **({"presence_by_week": {"2026-12-21": {"sam": v}}} if v else {})}, "2026-12-21", "sam")
verifier("repos : son jour, et la case remplie a la main l'emporte", _sam("Samedi") and not _sam("Vendredi") and not _sam("FULLTIME") and not _sam("") and not _sam("Samedi", "Retard"))

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
