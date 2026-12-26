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
EMMA, LOLA = {"id": 1733, "pseudo": "Emmabrn", "platform": "mym"}, {"id": 1116, "pseudo": "Lolatacrush", "platform": "mym"}
COMPTES = [LOLA, EMMA]                      # MyPuls les donne dans n'importe quel ordre
EQUIPE = {"MYM": [{"nom": "Tsiry", "modele": "Emma", "did": "100", "uid": "7"}, {"nom": "Moyle", "modele": "", "did": "200", "uid": "9"},
                  {"nom": "Autre", "modele": "Sarah", "did": "300", "uid": "10"}]}
APPELS, FANS, NUM, SALON = [], {1733: [], 1116: []}, [0], []      # SALON : les messages, dans l'ordre


def api(m, c, json=None):
    APPELS.append((m, c, json))
    mid = c.split("/")[-1]
    if m == "POST":
        NUM[0] += 1
        SALON.append({"id": str(NUM[0]), **json})
        return 200, {"id": str(NUM[0])}
    x = next((y for y in SALON if y["id"] == mid), None)
    if x is None:
        return 404, {}
    if m == "DELETE":
        SALON.remove(x)
        return 204, {}
    x.update(json)
    return 200, {}


def tour(minutes, lire=None):
    APPELS.clear()
    t = T0 + timedelta(minutes=minutes)

    def lu(cid, _m):
        lot = [{"fan": f, "nom": n, "at": a.isoformat(), "age": int((t - a).total_seconds() // 60)} for f, n, a in FANS[cid]]
        return sorted([x for x in lot if x["age"] >= 5], key=lambda x: x["age"])
    af.passage(api, COMPTES, EQUIPE, t, lire=lire or lu, pris=pris)
    return [a[0] for a in APPELS]


def titres():
    return [x["embeds"][0]["title"] if x.get("embeds") else "ALERTE" for x in SALON]


def fiche(i):
    return SALON[i]["embeds"][0]["description"]


d = af.etat(); d["salons"] = {"MYM": "s"}; d["mode"] = "en_ligne"; af._ecrire(d)
verifier("personne n'attend : une fiche par model, dans l'ordre de SUIVIES, sans alerte",
         tour(0) == ["POST", "POST"] and titres() == ["Emmabrn · à jour", "Lolatacrush · à jour"])
verifier("rien de neuf : aucun appel", tour(1) == [])
FANS[1733] = [("99", "Chris_93", T0)]
verifier("avant 5 min : rien", tour(4) == [])
verifier("a 5 min : la fiche change sur place, l'alerte part dessous", tour(5) == ["PATCH", "POST"]
         and titres() == ["Emmabrn · 1 fan sans réponse", "Lolatacrush · à jour", "ALERTE"])
verifier("fan libre : tous ceux de la model en shift, pas les autres", SALON[2]["allowed_mentions"]["users"] == ["100", "200"])
verifier("l'alerte nomme la model", "Emmabrn" in SALON[2]["content"] and "Lola" not in SALON[2]["content"])
verifier("« à prendre », lien, nom sans barre oblique", "à prendre" in fiche(0) and "chat#99" in fiche(0) and "[Chris_93](" in fiche(0))
verifier("nom piege : le lien reste entier", af._dans_lien("a](x)*b_") == "axb_" and af._dans_lien("[]") == "fan")
verifier("entre deux paliers : modifie sans repinger", tour(7) == ["PATCH"])
verifier("a 10 min : l'alerte seule est repostee, les fiches ne bougent pas", tour(10) == ["PATCH", "POST", "DELETE"]
         and [t.split(" · ")[0] for t in titres()] == ["Emmabrn", "Lolatacrush", "ALERTE"])
FANS[1733].append(("11", "Paul", T0 + timedelta(minutes=8)))
tour(13)
verifier("fan pris : lui seul est prevenu", SALON[2]["allowed_mentions"]["users"] == ["100"] and "pris par <@100>" in fiche(0))
EQUIPE["MYM"][0]["uid"] = "77"
FANS[1116] = [("5", "Luc", T0 + timedelta(minutes=10))]
tour(15)
verifier("pris par quelqu'un qui n'est plus en shift : a reprendre", "n’est plus en shift" in fiche(0))
verifier("deux models a la fois : une seule alerte, une ligne chacune", titres().count("ALERTE") == 1
         and SALON[2]["content"].count("\n") == 1 and "Lolatacrush" in SALON[2]["content"])


def casse(c, m):
    raise RuntimeError("429")


avant = [dict(x) for x in SALON]
verifier("MyPuls illisible : tout reste", tour(16, casse) == [] and SALON == avant)
SALON.pop(0)
tour(17)
verifier("fiche effacee a la main : reposees dans l'ordre", [t.split(" · ")[0] for t in titres() if t != "ALERTE"] == ["Emmabrn", "Lolatacrush"]
         and len(SALON) == 3)
FANS[1733], FANS[1116] = [], []
tour(18)
verifier("tout le monde a repondu : l'alerte part, les fiches restent", titres() == ["Emmabrn · à jour", "Lolatacrush · à jour"]
         and not af.etat()["alertes"])
FANS[1733] = [("8", "Max", T0 + timedelta(minutes=14))]
bon = api
api = lambda m, c, json=None: (500, None) if m == "POST" and "content" in json else bon(m, c, json)
tour(19)
api = bon
tour(20)
verifier("alerte refusee par Discord : retentee au passage suivant", titres().count("ALERTE") == 1)
d = af.etat(); d["mode"] = "essai"; af._ecrire(d)
FANS[1733] = [(str(i), f"Fan{i}", T0 + timedelta(minutes=14)) for i in range(15)]
tour(20)
verifier("essai : personne n'est notifie", SALON[-1]["allowed_mentions"] == {"parse": []} and "<@200>" in SALON[-1]["content"])
verifier("au-dela de 10 fans : le reste est compte", "et 5 autres fans" in fiche(0) and "15 fans" in titres()[0])
EQUIPE["MYM"] = []
tour(21)
verifier("personne en shift : c'est dit, et l'alerte part", titres() == ["Emmabrn · personne en shift", "Lolatacrush · personne en shift"])

# les salons : un OF, un MYM
import pointage_discord as pt
CREES = []


def faux(m, c, json=None):
    CREES.append((m, c, json))
    return 200, {"id": f"c{len(CREES)}"}


pt._api, pt.guilde = faux, lambda: "g"
vieux = {"1733": {"marche": "MYM", "nom": "🚨・emma-mym", "id": "v1"}, "3673": {"marche": "OF", "nom": "🚨・lola-of", "id": "v2"}}
af._ecrire({"mode": "essai", "salons": vieux, "messages": {"1733": {"id": "m"}}, "categories": {"OF": "k"}})
af.installer(); d = af.etat()
verifier("une categorie, puis un salon par marche", [j["name"] for m, c, j in CREES if m == "POST"] == [af.CATEGORIE, "🚨・fans-of", "🚨・fans-mym"]
         and [j.get("parent_id") for m, c, j in CREES if m == "POST"][1:] == [d["categorie"]] * 2)
verifier("essai : cache a tout le monde, aucun role n'y a acces",
         all(o["deny"] == str(pt.VIEW) for m, c, j in CREES if j for o in j["permission_overwrites"] if o["id"] == "g")
         and not any(o["type"] == 0 and o["id"] != "g" for m, c, j in CREES if j for o in j["permission_overwrites"]))
verifier("les anciens salons par model sont notes, pas supprimes", d["remplaces"] == vieux and not d["fiches"]
         and not any(m == "DELETE" for m, _c, _j in CREES))
CREES.clear(); af.installer()
verifier("deuxieme passage : rien de recree", CREES == [])
verifier("six models suivies, avec chacune son lien", len(af.SUIVIES) == 6 and all(i in af.CODES for i in af.SUIVIES))
pt._id_role = {"CHATTER OF": "11", "MANAGER OF": "21", "CHETTER MYM": "12", "MANAGER MYM": "22"}.get
CREES.clear(); r = af.ouvrir("en_ligne")
vus = {c: {o["id"] for o in j["permission_overwrites"] if o["type"] == 0 and o["id"] != "g"} for m, c, j in CREES if m == "PATCH"}
verifier("ouvrir : chaque equipe voit son salon seulement", r["ok"] and vus == {
    f"/channels/{d['salons']['OF']}": {"11", "21"}, f"/channels/{d['salons']['MYM']}": {"12", "22"}})

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
