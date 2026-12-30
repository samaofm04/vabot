# -*- coding: utf-8 -*-
"""Tests de tenues_fusion.py, sans réseau : un registre fabriqué, un faux
Drive en mémoire, une fausse IA. Aucune vraie photo."""
import copy
import json
import re
import sys
import tempfile
from pathlib import Path

import safe_json
import tenues_drive as td
import tenues_fusion as tf

OK = KO = 0


def check(quoi, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    print(("  ✅ " if vrai else "  ❌ ") + quoi)


class Rep:
    def __init__(self, code=200, d=None, content=b""):
        self.status_code, self._d, self.content, self.text = code, d or {}, content, ""

    def json(self):
        return self._d


class FauxDrive:
    def __init__(self):
        self.f, self.n, self.patchs = {}, 0, []

    def neuf(self, nom, parent, dossier=False):
        self.n += 1
        i = f"d{self.n}"
        self.f[i] = {"id": i, "name": nom, "parents": [parent], "trashed": False,
                     "mimeType": td.DOSSIER if dossier else "image/jpeg", "createdTime": "2026-12-01T10:00:00.000Z"}
        return i

    def get(self, url, params=None, timeout=0):
        if url == td.API:
            ps = re.findall(r"'([^']+)' in parents", params["q"])
            return Rep(d={"files": [dict(x) for x in self.f.values() if x["parents"][0] in ps and not x["trashed"]]})
        x = self.f.get(url.rsplit("/", 1)[1])
        return Rep(d=dict(x)) if x else Rep(404)

    def post(self, url, params=None, json=None, timeout=0):
        return Rep(d={"id": self.neuf(json["name"], json["parents"][0], True)})

    def patch(self, url, params=None, json=None, timeout=0):
        x = self.f.get(url.rsplit("/", 1)[1])
        if not x:
            return Rep(404)
        self.patchs.append(dict(json))
        x.update(json)
        return Rep(d={"id": x["id"]})


T0 = 1797000000


def registre(photos, tenues):
    """photos : (id, tenue, cat, secondes après T0[, proches]). Les copies
    portent le nom que le tri leur aurait donné."""
    reg = {"sources": {}, "tenues": {t: {"couleur": c, "nom": n} for t, (c, n) in tenues.items()}}
    for k, p in enumerate(photos):
        i, t, cat, sec = p[:4]
        reg["sources"][i] = {"cat": cat, "recu": "2026-12-13", "quand": [T0 + sec, k], "md5": f"m-{i}",
                             "tenue": t, "nom": f"{t} - {cat} {td._suivant(reg, [], t, cat):02d}.jpg",
                             "copie": f"c-{i}", "proches": list(p[4]) if len(p) > 4 else []}
    return reg


def ia(table, vus=None):
    """comparer() : table[(a, b)] = oui|non|incertain, « non » par défaut."""
    def comparer(a, b, pa, pb, ailleurs=()):
        if vus is not None:
            vus.append((a, b))
        return {"meme": table.get((a, b), "non"), "raison": "test"}
    return comparer


BLANCS = {"Blanc 4": ("blanc", "maillot une pièce"), "Blanc 5": ("blanc", "bikini à nœud"),
          "Blanc 6": ("blanc", "haut à épaules dénudées"), "Noir 11": ("noir", "haut satiné")}
LEXIE = [("p1", "Blanc 4", "Push", 0), ("p2", "Blanc 5", "Push", 2), ("p3", "Blanc 4", "Push", 3),
         ("f1", "Blanc 4", "Feed", 4), ("f2", "Autre", "Feed", 5), ("f3", "Blanc 4", "Feed", 6),
         ("f4", "Blanc 5", "Feed", 7, ["p1"]),
         ("s1", "Blanc 6", "Stories", 10), ("s2", "Autre", "Stories", 11), ("s3", "Blanc 6", "Stories", 12),
         ("d1", "Noir 11", "Día a día", 13), ("d2", "Autre", "Día a día", 14), ("d3", "Blanc 6", "Día a día", 15)]

print("1) Les règles")
reg = registre(LEXIE, BLANCS)
avant = copy.deepcopy(reg)
vus = []
p = tf.prevoir(reg, ia({("Blanc 4", "Blanc 5"): "oui", ("Blanc 4", "Blanc 6"): "oui"}, vus))
check("prévoir n'écrit rien", reg == avant)
check("Lexie : Blanc 5 et Blanc 6 vont dans Blanc 4",
      [(f["de"], f["vers"]) for f in p["fusions"]] == [("Blanc 5", "Blanc 4"), ("Blanc 6", "Blanc 4")])
check("jamais deux couleurs comparées", all("Noir 11" not in x for x in vus))
check("une tenue déjà réunie n'est pas recomparée", vus == [("Blanc 4", "Blanc 5"), ("Blanc 4", "Blanc 6")])
check("les photos alternées et presque pareilles sont notées",
      p["fusions"][0]["melange"] and p["fusions"][0]["proches"] == 1)
dest = {i: x["vers"] for i, x in p["photos"].items()}
check("« Autre » entre deux photos de la même tenue : il la rejoint (et suit la fusion)",
      dest.get("f2") == "Blanc 4" and dest.get("s2") == "Blanc 4")
check("« Autre » entre deux tenues différentes : il reste", "d2" not in dest)
check("Noir 11 ne bouge pas", not any(x["de"] == "Noir 11" for x in p["photos"].values()))
check("toutes les photos de Blanc 5 et Blanc 6 changent",
      sorted(i for i, x in p["photos"].items() if x["de"] != "Autre") == ["d3", "f4", "p2", "s1", "s3"])

p = tf.prevoir(reg, ia({("Blanc 4", "Blanc 5"): "incertain"}))
check("l'IA hésite ou dit non : rien ne fusionne", p["fusions"] == []
      and sorted(p["photos"]) == ["f2", "s2"])

reg2 = registre(LEXIE[:3] + [("x1", "Blanc 7", "Push", 3 * 3600)],
                {**BLANCS, "Blanc 7": ("blanc", "robe")})
vus = []
tf.prevoir(reg2, ia({}, vus))
check("plus de 30 min d'écart : deux livraisons, pas comparées", ("Blanc 4", "Blanc 7") not in vus)
reg3 = registre([("a1", "Blanc 4", "Push", 0), ("b1", "Blanc 6", "Push", 60),
                 ("a2", "Blanc 4", "Push", 7200), ("b2", "Blanc 6", "Push", 7260)], BLANCS)
vus = []
tf.prevoir(reg3, ia({}, vus))
check("deux tenues nées avant la livraison : jamais recomparées", vus == [("Blanc 4", "Blanc 6")])
reg4 = registre([("a1", "Blanc 4", "Push", 0), ("b1", "Bikini plage", "Push", 1)],
                {**BLANCS, "Bikini plage": ("", "")})
vus = []
tf.prevoir(reg4, ia({}, vus))
check("une tenue dont il a choisi le nom n'est jamais touchée", vus == [])
reg5 = registre([("a1", "Blanc 4", "Feed", 0), ("z1", "Autre", "Feed", 1), ("z2", "Autre", "Feed", 2),
                 ("z3", "Autre", "Feed", 3), ("a2", "Blanc 4", "Feed", 4),
                 ("a3", "Blanc 4", "Push", 5), ("z4", "Autre", "Feed", 6), ("a4", "Blanc 4", "Push", 7)], BLANCS)
check("trois « Autre » d'affilée ou un « Autre » sans voisin du même dossier : laissés",
      tf.prevoir(reg5, ia({}))["photos"] == {})
reg6 = registre([("a1", "Blanc 4", "Feed", 0), ("z1", "Autre", "Feed", 1), ("a2", "Blanc 4", "Feed", 4000)], BLANCS)
check("« Autre » dont la tenue voisine est dans une autre livraison : laissé", tf.prevoir(reg6, ia({}))["photos"] == {})
reg7 = registre([("a1", "Blanc 4", "Feed", 0), ("z1", "Sans tenue", "Feed", 1), ("a2", "Blanc 4", "Feed", 2)], BLANCS)
check("« Sans tenue » n'est pas une hésitation : laissé", tf.prevoir(reg7, ia({}))["photos"] == {})
reg8 = registre(LEXIE[:3] + [("y1", "Blanc 5", "Push", 4000)], BLANCS)
p = tf.prevoir(reg8, ia({("Blanc 4", "Blanc 5"): "oui"}), depuis=T0 + 3000)
check("`depuis` : seule la livraison récente est relue", p["photos"] == {} and p["fusions"] == [])

montrees = []
c = tf.comparateur(None, "", appel=lambda contenu, k: {"meme": "non", "raison": ""}, compter=False)
td._miniature, td._infos, vrais = (lambda sess, f, cote: f["id"].encode()), (lambda sess, i: {"id": i}), (td._miniature, td._infos)
td._image, vraie_image = (lambda b: montrees.append(b.decode()) or {}), td._image
c("Noir 6", "Noir 10", ["a1", "a2", "a3", "a4"], ["b1"], ["v1", "v2", "v3"])
check("tenue née plus tôt : l'IA voit aussi ses photos d'avant", montrees == ["a1", "a3", "v1", "v2", "b1"])
td._miniature, td._infos = vrais
td._image = vraie_image

print("2) Appliquer")
D = FauxDrive()
reg = registre(LEXIE, BLANCS)
for s in reg["sources"].values():
    D.f[s["copie"]] = {"id": s["copie"], "name": s["nom"], "parents": ["x"], "trashed": False}
D.f["c-s3"]["name"] = "ma préférée.jpg"           # renommée par lui
del D.f["c-d3"]                                     # copie partie du Drive
p = tf.prevoir(reg, ia({("Blanc 4", "Blanc 5"): "oui", ("Blanc 4", "Blanc 6"): "oui"}))
ecrit = []
bil = tf.appliquer(D, reg, p, [], lambda: ecrit.append(1))
src = reg["sources"]
check("bilan des fichiers", bil == {"renommées": 5, "renommée par lui, laissée": 1, "copie absente du Drive": 1})
check("les numéros suivent par dossier, dans l'ordre de livraison",
      [src[i]["nom"] for i in ("p2", "f2", "f4", "s1", "s2")]
      == ["Blanc 4 - Push 03.jpg", "Blanc 4 - Feed 03.jpg", "Blanc 4 - Feed 04.jpg",
          "Blanc 4 - Stories 01.jpg", "Blanc 4 - Stories 02.jpg"])
check("le Drive porte les mêmes noms que le registre",
      all(D.f[s["copie"]]["name"] == s["nom"] for i, s in src.items() if s["copie"] in D.f and i != "s3"))
check("rien n'est jeté : des renommages seulement", all(set(x) == {"name"} for x in D.patchs) and len(D.patchs) == 5)
check("sa copie renommée n'est pas touchée, et plus jamais reprise",
      D.f["c-s3"]["name"] == "ma préférée.jpg" and src["s3"]["tenue"] == "Blanc 6" and src["s3"].get("garde")
      and "s3" not in tf.prevoir(reg, ia({}))["photos"])
check("copie absente : le registre suit quand même", src["d3"]["tenue"] == "Blanc 4")
check("l'ancien nom est gardé", src["p2"]["avant"] == ["Blanc 5 - Push 01.jpg"])
check("la tenue absorbée garde sa fiche, marquée", reg["tenues"]["Blanc 5"]["dans"] == "Blanc 4"
      and reg["tenues"]["Blanc 6"]["dans"] == "Blanc 4")
check("journal : model, tenues, nombre de fichiers",
      [(j["de"], j["vers"], j["photos"]) for j in reg["fusions"]] == [("Blanc 5", "Blanc 4", 2), ("Blanc 6", "Blanc 4", 3)])
check("une écriture du registre après chaque fichier", len(ecrit) >= 7)
check("rejoué : plus rien à faire", tf.prevoir(reg, ia({}))["photos"] == {})
reg_b = registre(LEXIE, BLANCS)
p = tf.prevoir(reg_b, ia({("Blanc 4", "Blanc 5"): "oui"}))
reg_b["sources"]["p2"]["tenue"] = "Blanc 9"
check("une photo qui a bougé depuis le plan est laissée",
      tf.appliquer(D, reg_b, p, [], lambda: None).get("changée depuis") == 1 and reg_b["sources"]["p2"]["tenue"] == "Blanc 9")

print("3) Le tri après une fusion")
check("une tenue absorbée n'est plus proposée à l'IA", td.tenue_finale(reg, "Blanc 5") == "Blanc 4")
td._miniature = lambda sess, f, cote: b"jpeg"
td._infos = lambda sess, i: {"id": i}
_c, ordre = td._contenu(None, reg, b"photo")
check("ni Blanc 5 ni Blanc 6 parmi les tenues montrées", "Blanc 5" not in ordre and "Blanc 6" not in ordre and "Blanc 4" in ordre)
check("la même photo relivrée prend la tenue qui reste",
      td.tenue_de(None, {"sources": {"q": {"md5": "zz", "tenue": "Blanc 5"}}, "tenues": reg["tenues"]},
                  {"md5Checksum": "zz"}, "", None) == "Blanc 4")

print("4) Le plan validé, puis la suite toute seule")
tmp = Path(tempfile.mkdtemp())
td.CONFIG, td.REGISTRE, td.COMPTEUR = tmp / "c.json", tmp / "r.json", tmp / "n.json"
tf.PLAN, tf.FAIT = tmp / "plan.json", tmp / "fait.json"
D = FauxDrive()
racine = D.neuf("TENUES", "", True)
maison = D.neuf("Paloma", racine, True)
dossiers = {c: D.neuf(c, maison, True) for c in dict.fromkeys(td.CATEGORIES.values())}
reg = registre(LEXIE, BLANCS)
for i, s in reg["sources"].items():
    D.f[s["copie"]] = {"id": s["copie"], "name": s["nom"], "parents": [dossiers[s["cat"]]], "trashed": False,
                       "mimeType": "image/jpeg", "appProperties": {td.MARQUE: i}}
td._ecrire_registre({"paloma": reg})
safe_json.write(td.CONFIG, {"dossier": racine, "models": ["paloma"]})
comp = tf.comparateur(D, "", appel=lambda c, k: {"meme": "oui", "raison": "même maillot"}, compter=False)
plan = {"cree": T0 + 100, "ok": False, "models": {"paloma": {**tf.prevoir(reg, comp), "comparaisons": comp.decisions}}}
safe_json.write(tf.PLAN, plan)
check("le résumé dit noms et nombres", "Blanc 5 (2) → Blanc 4" in tf.resume(plan) and "Blanc 6 (3) → Blanc 4" in tf.resume(plan))
check("plan pas validé : rien", tf.plan_valide(D) is None and td._lire_registre()["paloma"] == reg)
check("sans plan validé, la suite ne tourne pas", tf.revoir(D, "paloma", "") == {})
plan["ok"] = True
safe_json.write(tf.PLAN, plan)
fait = tf.plan_valide(D)
r = td._lire_registre()["paloma"]
check("plan validé : appliqué une fois", fait["models"]["paloma"]["fichiers"] == {"renommées": 7}
      and not tf.PLAN.exists() and list(tmp.glob("plan.fait-*.json")) and safe_json.load(tf.FAIT)["models"])
check("les réponses de l'IA sont gardées au registre", r["comparaisons"]["Blanc 4|Blanc 5"]["meme"] == "oui")
check("la suite part de la date du plan, pour les models du plan seulement",
      safe_json.load(td.CONFIG)["fusion_depuis"] == T0 + 100 and safe_json.load(td.CONFIG)["fusion_models"] == ["paloma"])
td._ecrire_registre({"paloma": td._lire_registre()["paloma"], "emma": registre(LEXIE, BLANCS)})
check("une model sans plan validé : pas de suite automatique", tf.revoir(D, "emma", "") == {})
# une nouvelle livraison, coupée en deux par le tri
r["tenues"]["Blanc 8"] = {"couleur": "blanc", "nom": "robe"}
r["tenues"]["Blanc 9"] = {"couleur": "blanc", "nom": "robe de dos"}
for k, (i, t) in enumerate([("n1", "Blanc 8"), ("n2", "Blanc 9"), ("n3", "Blanc 8")]):
    nom = f"{t} - Feed {td._suivant(r, [], t, 'Feed'):02d}.jpg"
    r["sources"][i] = {"cat": "Feed", "recu": "2026-12-31", "quand": [T0 + 90000 + k, k], "tenue": t, "nom": nom, "copie": f"c-{i}"}
    D.f[f"c-{i}"] = {"id": f"c-{i}", "name": nom, "parents": [dossiers["Feed"]], "trashed": False,
                     "mimeType": "image/jpeg", "appProperties": {td.MARQUE: i}}
td._ecrire_registre({"paloma": r})
questions = []
tf.APPEL = lambda c, k: questions.append(1) or {"meme": "oui", "raison": "même robe"}
check("nouvelle livraison : recollée toute seule", tf.revoir(D, "paloma", "") == {"renommées": 1}
      and td._lire_registre()["paloma"]["sources"]["n2"]["nom"] == "Blanc 8 - Feed 03.jpg")
check("une seule question à l'IA, rien sur le passé déjà validé", len(questions) == 1)
tf.revoir(D, "paloma", "")
check("au tour suivant : la question n'est pas reposée", len(questions) == 1)

print("5) Déplacer à la main, depuis l'écran")
tf.DEPLACEMENTS = tmp / "deplacements.json"
r = td._lire_registre()
avant_main = {i: s["nom"] for i, s in r["paloma"]["sources"].items()}
d1 = tf.demander_deplacement("paloma", ["d1"], "Blanc 4", "admin")      # Noir 11 -> Blanc 4
d2 = tf.demander_deplacement("paloma", ["d2", "f1"], "+", "admin")      # vers une tenue neuve
try:
    tf.demander_deplacement("paloma", ["zzz"], "Blanc 4")
    check("photo inconnue refusée", False)
except ValueError:
    check("photo inconnue refusée", True)
try:
    tf.demander_deplacement("paloma", ["p1"], "Blanc 5")
    check("vers une tenue absorbée : refusé", False)
except ValueError:
    check("vers une tenue absorbée : refusé", True)
check("rien ne bouge avant le tour du tri", tf.resultat(d1) is None and td._lire_registre() == r)
tf.deplacements(D)
r = td._lire_registre()["paloma"]
src = r["sources"]
check("déplacée : nom à la suite dans sa nouvelle tenue, Drive renommé",
      src["d1"]["nom"] == "Blanc 4 - Día a día 02.jpg" and D.f["c-d1"]["name"] == "Blanc 4 - Día a día 02.jpg")
check("« nouvelle tenue » : un nom libre de la couleur d'origine",
      src["d2"]["tenue"] == src["f1"]["tenue"] == "Blanc 1" and r["tenues"]["Blanc 1"]["couleur"] == "blanc")
check("le site lit ce qui a été fait", tf.resultat(d1)["renommées"] == 1 and tf.resultat(d2)["vers"] == "Blanc 1"
      and safe_json.load(tf.DEPLACEMENTS)["file"] == [])
check("journal des déplacements", [x["vers"] for x in r["deplacements"]] == ["Blanc 4", "Blanc 1"])
check("rien de jeté", all(set(x) == {"name"} for x in D.patchs))
check("la fusion automatique ne reprend jamais une photo déplacée à la main",
      all(i not in tf.prevoir(r, ia({("Blanc 4", "Blanc 1"): "oui"}))["photos"] for i in ("d1", "d2", "f1")))
check("tenues proposées à l'écran : sans les absorbées",
      "Blanc 5" not in tf.cibles(r) and "Blanc 1" in tf.cibles(r) and tf.cibles(r)[-2:] == ["Autre", "Sans tenue"])

print("6) L'envoi vers le vault")
import tenues_envoi
ph = tenues_envoi._photos("paloma")
check("l'envoi suit chaque photo par son id, avec le nouveau nom",
      ph["p2"] == "Blanc 4 - Push 03.jpg" and set(ph) == set(td._lire_registre()["paloma"]["sources"]))

print("7) Relire une livraison par vêtement")
check("accord : un passage qui réunit deux groupes les garde ensemble",
      sorted(sorted(g["photos"]) for g in tf.accord(
          [{"groupes": [{"haut": "a", "photos": [1, 2]}, {"haut": "b", "photos": [3, 4]}], "incertaines": [5]},
           {"groupes": [{"haut": "a", "photos": [1, 2, 3, 4]}, {"haut": "c", "photos": [5]}], "incertaines": []}], 5))
      == [[0, 1, 2, 3]])
check("accord : une photo incertaine ou oubliée dans un passage reste hors groupe",
      tf.accord([{"groupes": [{"haut": "a", "photos": [1, 2]}], "incertaines": []},
                 {"groupes": [{"haut": "a", "photos": [1]}], "incertaines": [2]}], 3) == [{"photos": [0], "haut": "a"}])
r = td._lire_registre()
reg = r["paloma"]
T1 = T0 + 200000
# Lexie 13/12 en petit : Rose 4 = monokini, Rose 5 (haut smocké) absorbée à tort dans Rose 4
reg["tenues"].update({"Rose 4": {"couleur": "rose", "nom": "monokini"},
                      "Rose 5": {"couleur": "rose", "nom": "haut smocké", "dans": "Rose 4"},
                      "Rose 7": {"couleur": "rose", "nom": "top"}})
LIV = [("m1", "Rose 4", "Feed", "mono", None), ("m2", "Rose 4", "Feed", "mono", None), ("a2", "Autre", "Feed", None, None),
       ("m3", "Rose 4", "Feed", "mono", None), ("m4", "Rose 4", "Push", "mono", None),
       ("s1", "Rose 4", "Stories", "smock", "Rose 5 - Stories 01.jpg"), ("s2", "Rose 4", "Stories", "smock", "Rose 5 - Stories 02.jpg"),
       ("s3", "Rose 4", "Stories", "smock", "Rose 5 - Stories 03.jpg"), ("s4", "Rose 4", "Stories", None, "Rose 5 - Stories 04.jpg"),
       ("a1", "Autre", "Stories", "smock", None), ("x1", "Autre", "Día a día", "strass", None),
       ("x2", "Autre", "Día a día", "strass", None), ("k1", "Rose 7", "Feed", "top", None), ("k2", "Rose 7", "Feed", "top2", None),
       ("k3", "Rose 7", "Feed", "top2", None), ("h1", "Rose 4", "Push", "mono", None)]
for k, (i, tn, cat, _g, av) in enumerate(LIV):
    nom = f"{tn} - {cat} {td._suivant(reg, [], tn, cat):02d}.jpg"
    reg["sources"][i] = {"cat": cat, "recu": "2026-12-31", "quand": [T1 + 60 * k, k], "tenue": tn, "nom": nom, "copie": f"c-{i}"}
    if av:
        reg["sources"][i]["avant"] = [av]
    D.f[f"c-{i}"] = {"id": f"c-{i}", "name": nom, "parents": [dossiers[cat]], "trashed": False,
                     "mimeType": "image/jpeg", "appProperties": {td.MARQUE: i}}
reg["sources"]["h1"]["main"] = True           # déplacée par lui : jamais reprise
HAUTS = {"mono": "Monokini rose dos nu", "smock": "Haut rose smocké", "strass": "Haut noir à strass",
         "top": "top rose", "top2": "top rose noué"}


def fausse_ia(ordre, passages):
    """Deux passages : groupes donnés par LIV (None = incertaine)."""
    def appel(contenu, cle):
        groupes = {}
        g = passages[len(questions) % len(passages)]
        questions.append(1)
        for n, i in enumerate(ordre, 1):
            x = g.get(i, dict((a, b) for a, _t, _c, b, _v in LIV).get(i))
            if x:
                groupes.setdefault(x, []).append(n)
        inc = [n for n, i in enumerate(ordre, 1) if not g.get(i, dict((a, b) for a, _t, _c, b, _v in LIV).get(i))]
        return {"groupes": [{"haut": HAUTS.get(x, x), "photos": l} for x, l in groupes.items()], "incertaines": inc}
    return appel


ordre = [x[0] for x in LIV]
questions = []
tf.APPEL = fausse_ia(ordre, [{}, {"s1": "mono", "s2": "mono", "s3": "mono"}])
prevu = tf.par_vetement(D, "", copy.deepcopy(reg), T1 - 1, compter=False)
check("deux passages qui ne séparent pas pareil : rien n'est coupé", prevu["separees"] == []
      and len(questions) == 2)
questions = []
tf.APPEL = fausse_ia(ordre, [{}])
prevu = tf.par_vetement(D, "", copy.deepcopy(reg), T1 - 1, compter=False)
ph = prevu["photos"]
check("le haut smocké sort de Rose 4 : c'est Rose 5 qui revient", prevu["reprises"] == ["Rose 5"]
      and all(ph[i]["vers"] == "Rose 5" for i in ("s1", "s2", "s3")) and prevu["separees"] == [["Rose 4", "Rose 5"]])
check("ses anciens noms lui sont rendus", ph["s1"].get("ancien") == "Rose 5 - Stories 01.jpg")
check("une photo incertaine suit les autres de son dossier", ph["s4"]["vers"] == "Rose 5")
check("un « Autre » mis dans un groupe rejoint sa tenue", ph["a1"]["vers"] == "Rose 5")
check("un « Autre » incertain entre deux photos d'une tenue la rejoint", ph["a2"]["vers"] == "Rose 4")
check("des « Autre » seuls dans un groupe : une tenue neuve de leur couleur",
      ph["x1"]["vers"] == ph["x2"]["vers"] == "Noir 1" and prevu["nouvelles"]["Noir 1"]["couleur"] == "noir")
check("moins de COUPE_MIN photos d'un autre haut : la tenue n'est pas coupée",
      not any(i in ph for i in ("k1", "k2", "k3")))
check("le monokini reste où il est, et une photo déplacée à la main ne bouge pas",
      not any(i in ph for i in ("m1", "m2", "m3", "m4", "h1")))
check("aucune fusion ici", prevu["fusions"] == [])
# la suite toute seule, après le tri
cfg = safe_json.load(td.CONFIG)
safe_json.write(td.CONFIG, {**cfg, "fusion_models": []})
check("model sans plan validé : pas de relecture", tf.suite_vetements(D, "paloma", "") == {})
safe_json.write(td.CONFIG, {**cfg, "fusion_models": ["paloma"], "fusion_depuis": T1 - 1})
td._ecrire_registre(r)
questions = []
bil = tf.suite_vetements(D, "paloma", "")
r2 = td._lire_registre()["paloma"]
s2 = r2["sources"]
check("relue toute seule, Drive renommé", bil.get("renommées") == 8 and D.f["c-s1"]["name"] == "Rose 5 - Stories 01.jpg"
      and s2["s1"]["nom"] == "Rose 5 - Stories 01.jpg" and s2["s4"]["nom"] == "Rose 5 - Stories 04.jpg")
check("le haut smocké ne prend pas un numéro rendu", s2["a1"]["nom"] == "Rose 5 - Stories 05.jpg")
check("Rose 5 revient dans la liste ; Noir 1 est créée", not r2["tenues"]["Rose 5"].get("dans")
      and r2["tenues"]["Noir 1"]["nom"] == "Haut noir à strass" and "Rose 5" in tf.cibles(r2))
check("deux appels, et la livraison est notée relue", len(questions) == 2 and len(r2["verifiees"]) >= 1)
check("rien de jeté", all(set(x) == {"name"} for x in D.patchs))
check("la fusion ne recolle jamais ce qui a été séparé",
      "s1" not in tf.prevoir(r2, ia({("Rose 4", "Rose 5"): "oui"}))["photos"]
      and not tf.prevoir(r2, ia({("Rose 4", "Rose 5"): "oui"}))["fusions"])
tf.suite_vetements(D, "paloma", "")
check("au tour suivant : la livraison n'est pas relue", len(questions) == 2)
plan = {"models": {"paloma": {**prevu, "comparaisons": {}}}}
check("le résumé dit la coupe et les « Autre »", "Rose 4 coupée : 4 photos → Rose 5 (revient)" in tf.resume(plan)
      and "Autre → Noir 1 : 2" in tf.resume(plan))
tf.APPEL = None

print("8) Changer l'ordre dans une tenue (glisser)")
D8 = FauxDrive()
B8 = {"Beige 1": ("beige", "haut à sequins"), "Noir 6": ("noir", "robe")}
reg8 = registre([(f"b{k}", "Beige 1", "Stories", k) for k in range(1, 8)], B8)
# la 06 est partie dans Noir 6 : son numéro est libéré, jamais redonné
reg8["sources"]["b6"].update(tenue="Noir 6", nom="Noir 6 - Stories 01.jpg")
for x in reg8["sources"].values():
    D8.f[x["copie"]] = {"id": x["copie"], "name": x["nom"], "parents": ["x"], "trashed": False}
noms8 = [x["name"] for x in D8.f.values()]
s8 = reg8["sources"]
nom8 = lambda i: s8[i]["nom"].split(" - ")[1]
check("un échange de numéros n'est pas pris pour un nom déjà pris",
      tf.noms_dans_l_ordre(reg8, ["b1", "b2", "b3", "b4", "b5", "b7"], noms8) == {})
# il passe la cinquième au niveau de la quatrième
voulu = ["b1", "b2", "b3", "b5", "b4", "b7"]
ecrit8 = []
bil8 = tf._ordonner(D8, reg8, voulu, noms8, lambda: ecrit8.append(1))
check("les numéros suivent son ordre, ceux de la tenue seulement (pas le 06 libéré)",
      [nom8(i) for i in voulu] == ["Stories 01.jpg", "Stories 02.jpg", "Stories 03.jpg", "Stories 04.jpg", "Stories 05.jpg", "Stories 07.jpg"]
      and s8["b5"]["nom"] == "Beige 1 - Stories 04.jpg" and s8["b4"]["nom"] == "Beige 1 - Stories 05.jpg")
check("seules les deux photos échangées sont renommées, dans le Drive aussi",
      bil8 == {"renommées": 2} and D8.f["c-b5"]["name"] == "Beige 1 - Stories 04.jpg" and D8.f["c-b4"]["name"] == "Beige 1 - Stories 05.jpg"
      and all(set(x) == {"name"} for x in D8.patchs) and len(D8.patchs) == 2)
check("sa place est gardée (rang), pour l'écran et les envois", [s8[i]["rang"] for i in voulu] == list(range(6)))
check("rien d'autre ne bouge", s8["b6"]["nom"] == "Noir 6 - Stories 01.jpg" and "rang" not in s8["b6"]
      and all(s8[i]["tenue"] == "Beige 1" for i in voulu) and "avant" not in s8["b5"])
# il a renommé une copie lui-même : elle garde son nom, les autres s'échangent les leurs
D8.f["c-b2"]["name"] = "la meilleure.jpg"
bil8 = tf._ordonner(D8, reg8, ["b7", "b1", "b2", "b3", "b5", "b4"], [x["name"] for x in D8.f.values()], lambda: None)
check("une copie qu'il a renommée n'est jamais touchée",
      s8["b2"].get("garde") and D8.f["c-b2"]["name"] == "la meilleure.jpg" and s8["b2"]["nom"] == "Beige 1 - Stories 02.jpg"
      and bil8.get("renommée par lui, laissée") == 1)
check("les autres prennent les numéros restants, dans son ordre",
      [nom8(i) for i in ("b7", "b1", "b3", "b5", "b4")] == ["Stories 01.jpg", "Stories 03.jpg", "Stories 04.jpg", "Stories 05.jpg", "Stories 07.jpg"])
check("le Drive porte les noms du registre",
      all(D8.f[x["copie"]]["name"] == x["nom"] for i, x in s8.items() if i != "b2"))
check("aucun nom en double", len({x["nom"] for x in s8.values()}) == len(s8))
# partie dans une autre tenue : sa place d'avant ne la suit pas
tf.appliquer(D8, reg8, {"fusions": [], "photos": {"b4": {"de": "Beige 1", "nom": s8["b4"]["nom"], "vers": "Noir 6"}}},
             [x["name"] for x in D8.f.values()], lambda: None)
check("déplacée vers une autre tenue : sa place est oubliée", s8["b4"]["tenue"] == "Noir 6" and "rang" not in s8["b4"])
# l'écran : l'ordre choisi d'abord, sans paquets de presque pareilles ; une nouvelle à la suite
import tenues_site as ts8
l8 = [{"id": i, "serie": 0, "moment": (k, 0), "nom": i, "proches": ["b9"] if i == "b1" else [], "rang": r}
      for k, (i, r) in enumerate([("b1", 3), ("b2", 0), ("b3", 1), ("b5", 2), ("b9", None)])]
check("l'écran suit son ordre, une photo arrivée après se met à la suite",
      [p["id"] for p in ts8.ordonner(l8)] == ["b2", "b3", "b5", "b1", "b9"])
# par la file, comme depuis le site
tout8 = td._lire_registre()
tout8["zoe"] = copy.deepcopy(reg8)
td._ecrire_registre(tout8)
for mauvais, pourquoi in ((["b1"], "une seule photo"), (["b1", "b4"], "deux tenues"), (["b1", "zz"], "photo inconnue")):
    try:
        tf.demander_ordre("zoe", mauvais)
        check(f"refusé : {pourquoi}", False)
    except ValueError:
        check(f"refusé : {pourquoi}", True)
_dd = td.dossiers_de

def _dossiers8(sess, dossier, m, reg, vus=None):
    if vus is not None:
        vus.update({x["id"]: x["name"] for x in D8.f.values()})
    return {}, [x["name"] for x in D8.f.values()]


td.dossiers_de = _dossiers8
lus8, _get8 = [], D8.get
D8.get = lambda url, params=None, timeout=0: (lus8.append(url), _get8(url, params, timeout))[1]
dem8 = tf.demander_ordre("zoe", ["b1", "b7", "b3", "b5", "b2"], "admin")
tf.deplacements(D8)
td.dossiers_de, D8.get = _dd, _get8
check("par la file : aucune copie relue une à une (la liste des dossiers suffit)", lus8 == [])
z = td._lire_registre()["zoe"]["sources"]
f8 = tf.resultat(dem8)
check("par la file : fait, dit au site, journalisé",
      f8["ok"] and f8.get("ordre") and f8["renommées"] == 2 and td._lire_registre()["zoe"]["deplacements"][-1]["ordre"] == "Beige 1"
      and [z[i]["rang"] for i in ("b1", "b7", "b3", "b5", "b2")] == [0, 1, 2, 3, 4])
check("par la file : les numéros suivent",
      [z[i]["nom"].split(" - ")[1] for i in ("b1", "b7", "b3", "b5")] == ["Stories 01.jpg", "Stories 03.jpg", "Stories 04.jpg", "Stories 05.jpg"]
      and all(D8.f[z[i]["copie"]]["name"] == z[i]["nom"] for i in ("b1", "b7", "b3", "b5")))
del tout8["zoe"]
td._ecrire_registre({k: v for k, v in td._lire_registre().items() if k != "zoe"})

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
