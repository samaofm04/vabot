# -*- coding: utf-8 -*-
"""Alertes « fan sans réponse ». MyPuls et Discord sont faux, et l'etat est
ecrit dans un dossier temporaire.
    python tests_alertes_fans.py
"""
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import alertes_fans as af

af.FICHIER_ETAT = Path(tempfile.mkdtemp()) / "alertes_fans.json"
OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


# qui a pris quel fan
pris = {}
ev = [{"at": "2026-12-22T10:00:00+01:00", "action": "fan_assigned", "creator_id": 1733, "fan_id": "mym:11", "user_id": 7, "user": "Tsiry", "details": {"change": "claim"}},
      {"at": "2026-12-22T10:05:00+01:00", "action": "fan_assigned", "creator_id": 1733, "fan_id": "mym:12", "user_id": 7, "user": "Tsiry", "details": {"change": "claim"}},
      {"at": "2026-12-22T10:06:00+01:00", "action": "fan_assigned", "creator_id": 1733, "fan_id": "mym:12", "user_id": 7, "user": "Tsiry", "details": {"change": "release"}}]
af.appliquer_prises(list(reversed(ev)), pris)
af.appliquer_prises(ev, pris)
verifier("pris / libere, dans n'importe quel ordre et deux fois", pris[(1733, "11")]["uid"] == "7" and pris[(1733, "12")]["uid"] == "")
af.appliquer_prises([{"at": "2026-12-22T11:00:00+01:00", "action": "fans_unassigned", "creator_id": 1733, "user_id": 8, "details": {"scope": "self"}}], pris)
verifier("« tout liberer » d'un autre ne touche pas les siens", pris[(1733, "11")]["uid"] == "7")

verifier("lien MYM", af.lien(1733, "mym", "11") == "https://mypuls.app/c/HC1Up5EGd2hn/chat#11")
verifier("lien OF", af.lien(3673, "onlyfans", "5") == "https://mypuls.app/c/NtAA1iDshq4Y/of/chat#5")
verifier("models du planning", af.travaille("Emma+Lola", "Emmabrn", "MYM") and af.travaille("Chloé", "Talittlechloe", "MYM")
         and not af.travaille("Sarah", "Emmabrn", "MYM"))
verifier("ligne sans model : toutes, sauf Lia", af.travaille("", "Lola ღ", "OF") and not af.travaille("", "Lia ᢉ𐭩", "OF"))

T0 = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
COMPTE = [{"id": 1733, "pseudo": "Emmabrn", "platform": "mym"}]
EQUIPE = {"MYM": [{"nom": "Tsiry", "modele": "Emma", "did": "100", "uid": "7"}, {"nom": "Moyle", "modele": "", "did": "200", "uid": "9"},
                  {"nom": "Autre", "modele": "Sarah", "did": "300", "uid": "10"}]}
APPELS, FANS, NUM = [], [], [0]


def api(m, c, json=None):
    APPELS.append((m, c, json))
    if m == "POST":
        NUM[0] += 1
        return 200, {"id": str(NUM[0])}
    return (204 if m == "DELETE" else 200), {}


def tour(minutes):
    APPELS.clear()
    t = T0 + timedelta(minutes=minutes)
    lot = [{"fan": f, "nom": n, "at": a.isoformat(), "age": int((t - a).total_seconds() // 60)} for f, n, a in FANS]
    af.passage(api, COMPTE, EQUIPE, t, lire=lambda c, m: sorted([x for x in lot if x["age"] >= 5], key=lambda x: x["age"]), pris=pris)
    return [a[0] for a in APPELS]


d = af.etat(); d["salons"] = {"1733": {"id": "s", "marche": "MYM", "nom": "x"}}; d["mode"] = "en_ligne"; af._ecrire(d)
FANS[:] = [("99", "Chris_93", T0)]
verifier("avant 5 min : rien", tour(4) == [])
verifier("a 5 min : poste", tour(5) == ["POST"])
j = APPELS[0][2]
verifier("fan libre : tous ceux de la model en shift, pas les autres", j["allowed_mentions"]["users"] == ["100", "200"])
verifier("« à prendre », lien, nom sans barre oblique", "à prendre" in j["embeds"][0]["description"] and "chat#99" in j["embeds"][0]["description"] and "[Chris_93](" in j["embeds"][0]["description"])
verifier("nom piege : le lien reste entier", af._dans_lien("a](x)*b_") == "axb_" and af._dans_lien("[]") == "fan")
verifier("entre deux paliers : modifie sans repinger", tour(7) == ["PATCH"])
verifier("a 10 min : reposte puis retire l'ancien", tour(10) == ["POST", "DELETE"] and APPELS[1][1].endswith("/1"))
FANS.append(("11", "Paul", T0 + timedelta(minutes=8)))
tour(13)
verifier("fan pris : lui seul est prevenu", APPELS[0][0] == "POST" and APPELS[0][2]["allowed_mentions"]["users"] == ["100"] and "pris par <@100>" in APPELS[0][2]["embeds"][0]["description"])
EQUIPE["MYM"][0]["uid"] = "77"
tour(15)
verifier("pris par quelqu'un qui n'est plus en shift : a reprendre", "n’est plus en shift" in APPELS[0][2]["embeds"][0]["description"])


def casse(c, m):
    raise RuntimeError("429")


APPELS.clear()
af.passage(api, COMPTE, EQUIPE, T0, lire=casse, pris=pris)
verifier("MyPuls illisible : le message reste", APPELS == [] and "1733" in af.etat()["messages"])
FANS.clear()
verifier("tout le monde a repondu : le message part", tour(16) == ["DELETE"] and not af.etat()["messages"])
d = af.etat(); d["mode"] = "essai"; af._ecrire(d)
FANS[:] = [(str(i), f"Fan{i}", T0) for i in range(25)]
tour(6)
j = APPELS[0][2]
verifier("essai : personne n'est notifie", j["allowed_mentions"] == {"parse": []} and "<@100>" in j["content"])
verifier("au-dela de 20 fans : le reste est compte", "et 5 autres fans" in j["embeds"][0]["description"])

# un salon par model
import pointage_discord as pt
CREES = []


def faux(m, c, json=None):
    CREES.append((m, c, json))
    return 200, {"id": f"c{len(CREES)}"}


pt._api, pt.guilde = faux, lambda: "g"
C = [{"id": 1, "pseudo": "Lola ღ", "platform": "onlyfans"}, {"id": 2, "pseudo": "Lolatacrush", "platform": "mym"},
     {"id": 3, "pseudo": "Talittlechloe", "platform": "mym"}, {"id": 4, "pseudo": "Lolabis", "platform": "mym"}]
d = af.etat(); d["salons"] = {"OF": "vieux1", "MYM": "vieux2"}; d["messages"] = {"1": {"id": "m"}}; af._ecrire(d)
af.installer(C)
noms = [j["name"] for m, c, j in CREES if m == "POST"]
verifier("une categorie par marche, puis un salon par model", noms[:2] == [af.CATEGORIES["MYM"], af.CATEGORIES["OF"]]
         and noms[2:] == ["🚨・lola-mym", "🚨・lolatacrush-mym", "🚨・chloe-mym", "🚨・lola-of"])
cat = af.etat()["categories"]
verifier("chaque salon dans la categorie de son marche",
         [j["parent_id"] == cat["OF" if j["name"].endswith("-of") else "MYM"] for _m, _c, j in CREES if j and j.get("parent_id")] == [True] * 4)
verifier("essai : cache a tout le monde, aucun role n'y a acces",
         all(o["deny"] == str(pt.VIEW) for m, c, j in CREES if j for o in j["permission_overwrites"] if o["id"] == "g")
         and not any(o["type"] == 0 and o["id"] != "g" for m, c, j in CREES if j for o in j["permission_overwrites"]))
verifier("les deux anciens salons sont notes, pas supprimes",
         af.etat()["anciens_salons"] == {"OF": "vieux1", "MYM": "vieux2"} and not any(m == "DELETE" for m, _c, _j in CREES))
CREES.clear(); af.installer(C)
verifier("deuxieme passage : rien de recree", CREES == [])

# de la categorie commune aux deux : renommee pour MYM, les salons deplaces, une seule fois
d = af.etat(); d.pop("categories"); d["categorie"] = "K"; af._ecrire(d); CREES.clear(); af.installer(C); d = af.etat()
verifier("ancienne categorie : MYM, et chaque salon rejoint la sienne",
         [c for m, c, _j in CREES if m == "PATCH"] == ["/channels/K"] + [f"/channels/{x['id']}" for x in d["salons"].values()]
         and d["categories"]["MYM"] == "K" and "categorie" not in d and not d["a_ranger"])
CREES.clear(); af.installer(C)
verifier("puis plus rien", CREES == [])

verifier("six models suivies, avec chacune son lien", len(af.SUIVIES) == 6 and all(i in af.CODES for i in af.SUIVIES))

# retour des deux salons communs (26/12) aux salons par model : les vrais salons
# d'avant sont repris, aucun n'est recree ni supprime
par_model = d["salons"]
af._ecrire({"mode": "essai", "remplaces": par_model, "salons": {"OF": "com1", "MYM": "com2"}, "fiches": {"1": {"id": "f"}},
            "alertes": {"OF": "a"}, "categorie": "K"})
CREES.clear(); af.installer(C); d = af.etat()
verifier("retour a un salon par model : les memes salons", d["salons"] == par_model and d["messages"] == {}
         and d["anciens_salons"] == {"OF": "com1", "MYM": "com2"} and not d["a_ranger"])
verifier("une seule creation (la categorie OF), aucune suppression",
         [j["name"] for m, _c, j in CREES if m == "POST"] == [af.CATEGORIES["OF"]] and not any(m == "DELETE" for m, _c, _j in CREES))
verifier("sortis des archives avec leurs droits, toujours caches",
         all(j["permission_overwrites"] and j["parent_id"] == d["categories"][d["salons"][k]["marche"]]
             for k, x in d["salons"].items() for m, c, j in CREES if c == f"/channels/{x['id']}"))
CREES.clear(); af.installer(C)
verifier("ensuite, plus rien ne bouge", CREES == [])

# ─── l'interrupteur ───
# La copie de secours (.prev) dit « en_ligne », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
F = af.FICHIER_ETAT
SALONS = {"1733": {"id": "s", "marche": "MYM", "nom": "x"}}
COPIE = {"mode": "en_ligne", "salons": SALONS, "messages": {}}


def poser(contenu, copie=COPIE):
    for _ in range(2):
        af.safe_json.write(F, copie)
    F.unlink() if contenu is None else F.write_text(contenu, encoding="utf-8")


def mode_lu():
    m = af.etat().get("mode")
    return m if isinstance(m, str) else repr(m)


CASSES = (("efface", None), ("abime", '{"mode": "en_ligne"'), ("vide", ""), ("liste", '["en_ligne"]'),
          ("mode d'un autre type", '{"mode": ["en_ligne"]}'), ("mot inconnu", '{"mode": "Reel"}'))
for cas, contenu in CASSES:
    poser(contenu)
    verifier(f"reglage {cas}, copie de secours allumee : essai", [mode_lu(), mode_lu()] == ["essai"] * 2)
    verifier(f"... et la lecture ne reecrit rien ({cas})", not F.exists() if contenu is None
             else F.read_text(encoding="utf-8") == contenu)
    if cas in ("efface", "abime", "vide", "liste"):
        verifier(f"... les salons sont repris de la copie, pas recrees ({cas})", af.etat()["salons"] == SALONS)
    if contenu is None or "{" not in contenu:
        FANS[:] = [("99", "Chris", T0)]
        tour(5)
        verifier(f"... un passage entier ne notifie personne ({cas})", [a[0] for a in APPELS] == ["POST"]
                 and APPELS[0][2]["allowed_mentions"] == {"parse": []} and mode_lu() == "essai")
for mot, attendu in (("en_ligne", "en_ligne"), ("reel", "en_ligne"), ("essai", "essai")):
    poser(json.dumps({**COPIE, "mode": mot}), {**COPIE, "mode": "essai" if attendu == "en_ligne" else "en_ligne"})
    verifier(f"fichier sain qui dit {mot} : {attendu}", mode_lu() == attendu)

COUPE = json.dumps({**COPIE, "mode": "essai"})
# Un passage dure le temps de lire MyPuls : couper pendant ce temps-la doit tenir.
for geste in ("effacer", "ecrire essai"):
    poser(json.dumps(COPIE))
    APPELS.clear()

    def lire_puis_couper(c, m):
        F.unlink() if geste == "effacer" else F.write_text(COUPE, encoding="utf-8")
        return [{"fan": "99", "nom": "Chris", "at": T0.isoformat(), "age": 5}]
    af.passage(api, COMPTE, EQUIPE, T0 + timedelta(minutes=5), lire=lire_puis_couper, pris=pris)
    verifier(f"{geste} pendant un passage : coupe, et la fin du passage ne rallume pas",
             APPELS[0][2]["allowed_mentions"] == {"parse": []} and mode_lu() == "essai")

# En ligne, les chatteurs VOIENT les salons : couper par le fichier doit aussi les refermer.
import mypuls
import presence_mypuls
af.lire_prises, presence_mypuls.ids_par_nom, mypuls._load_chatters = lambda: None, lambda: {}, lambda: {}
mypuls.api_creators_cached = lambda: [{"id": 1733, "pseudo": "Emmabrn", "platform": "mym", "active": True}]
pt._id_role = lambda nom: "r" + str(len(nom))
REFUS = [False]
VUS = []


def discord(m, c, json=None):
    VUS.append((m, c, json))
    return (500 if REFUS[0] and m == "PATCH" else 200), {"id": "1"}


pt._api = discord
poser(json.dumps({**COPIE, "mode": "essai"}), {**COPIE, "mode": "essai"})
af.un_tour(lambda m: [])
verifier("en essai depuis toujours : aucun droit touche", not any(m == "PATCH" for m, _c, _j in VUS))
af.ouvrir("en_ligne"); af.ouvrir("en_ligne")
F.unlink(); VUS.clear(); REFUS[0] = True
af.en_attente = lambda c, m: [{"fan": "99", "nom": "Chris", "at": T0.isoformat(), "age": 5}]
af.un_tour(lambda m: EQUIPE["MYM"])
verifier("salon pas referme (Discord refuse) : rien n'y est ecrit", not any(m == "POST" for m, _c, _j in VUS))
REFUS[0] = False; VUS.clear()
af.un_tour(lambda m: EQUIPE["MYM"])
droits = [j["permission_overwrites"] for m, _c, j in VUS if m == "PATCH"]
verifier("efface apres une ouverture : les chatteurs ne voient plus le salon",
         len(droits) == 1 and not any(o["type"] == 0 and o["id"] != "g" for o in droits[0]) and mode_lu() == "essai")
VUS.clear(); af.un_tour(lambda m: EQUIPE["MYM"])
verifier("... referme une seule fois", not any(m == "PATCH" and "permission_overwrites" in (j or {}) for m, _c, j in VUS))

# Un salon supprime a la main, un autre refuse : les suivants se referment quand meme.
TROIS = {n: {"id": n, "marche": "MYM", "nom": n} for n in ("s404", "s500", "sbon")}
poser(None, {**COPIE, "salons": TROIS, "droits": "en_ligne"}); VUS.clear()
CODES = {"/channels/s404": 404, "/channels/s500": 500}
pt._api = lambda m, c, json=None: (VUS.append((m, c, json)), (CODES.get(c, 200) if m == "PATCH" else 200, {"id": "1"}))[1]
ferme = af._refermer()
verifier("un refus n'empeche pas de refermer les salons suivants",
         "/channels/sbon" in [c for m, c, _j in VUS if m == "PATCH"] and ferme is False)
CODES.pop("/channels/s500")
verifier("un salon supprime ne bloque pas les alertes pour toujours", af._refermer() is True and af._refermer() is True)
verifier("... mais ouvrir dit toujours qu'un salon manque", af.ouvrir("en_ligne")["ok"] is False)
pt._api = discord

poser(json.dumps(COPIE)); [af.un_tour(lambda m: EQUIPE["MYM"]) for _ in range(2)]; F.unlink(); VUS.clear()
af.un_tour(lambda m: EQUIPE["MYM"])
verifier("mis en ligne a la main, puis efface : referme aussi",
         any(m == "PATCH" and "permission_overwrites" in (j or {}) for m, _c, j in VUS) and mode_lu() == "essai")

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
