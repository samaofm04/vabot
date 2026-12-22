# -*- coding: utf-8 -*-
"""Alertes « fan sans réponse ». MyPuls et Discord sont faux, et l'etat est
ecrit dans un dossier temporaire.
    python tests_alertes_fans.py
"""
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

# de la categorie commune aux deux : renommee pour MYM, les OF deplaces, une seule fois
d = af.etat(); d.pop("categories"); d["categorie"] = "K"; af._ecrire(d); CREES.clear(); af.installer(C); d = af.etat()
of = d["salons"]["1"]["id"]
verifier("ancienne categorie : MYM, et seuls les OF changent de place",
         [(m, c) for m, c, _j in CREES if m == "PATCH"] == [("PATCH", "/channels/K"), ("PATCH", f"/channels/{of}")]
         and d["categories"]["MYM"] == "K" and "categorie" not in d and not d["a_ranger"])
CREES.clear(); af.installer(C)
verifier("puis plus rien", CREES == [])

# seulement les six models choisies ; le reste est retire sans rien perdre
verifier("six models suivies, avec chacune son lien", len(af.SUIVIES) == 6 and all(i in af.CODES for i in af.SUIVIES))
SALONS = {"s1733": [{"author": {"id": "bot"}}], "s679": [{"author": {"id": "bot"}}], "s1141": [{"author": {"id": "bot"}}, {"author": {"id": "77"}}],
          "vieux1": [], "vieux2": None}
FAITS = []


def faux2(m, c, json=None):
    sid = c.split("/")[2].split("?")[0]
    if c == "/users/@me":
        return 200, {"id": "bot"}
    if m == "GET":
        return (200, SALONS[sid]) if SALONS[sid] is not None else (500, None)
    FAITS.append((m, sid))
    return 200, {}


pt._api = faux2
d = af.etat(); d["anciens_salons"] = {"OF": "vieux1", "MYM": "vieux2"}; d["messages"] = {"679": {"id": "m"}, "1733": {"id": "n"}}
d["salons"] = {k: {"marche": "MYM", "nom": k, "id": "s" + k} for k in ("1733", "679", "1141")}; af._ecrire(d)
af.retirer_en_trop(); d = af.etat()
verifier("models non suivies : salon retire, Emma gardee", FAITS == [("DELETE", "s679"), ("DELETE", "vieux1")] and "679" not in d["salons"] and "1733" in d["salons"] and list(d["messages"]) == ["1733"])
verifier("un mot ecrit par quelqu'un, ou un salon illisible : garde", "1141" in d["salons"] and d["anciens_salons"] == {"MYM": "vieux2"})

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
