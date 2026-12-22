# -*- coding: utf-8 -*-
"""Tests de tenues_drive.py, sans réseau : un faux Drive en mémoire, une fausse IA."""
import io
import re
import sys
import tempfile
import time
from pathlib import Path

import safe_json
import tenues_drive as td

OK = KO = 0


def check(quoi, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    print(("  ✅ " if vrai else "  ❌ ") + quoi)


def jpeg(teinte):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (40, 60), teinte).save(b, "JPEG")
    return b.getvalue()


class Rep:
    def __init__(self, code=200, d=None, content=b""):
        self.status_code, self._d, self.content, self.text = code, d or {}, content, ""

    def json(self):
        return self._d


class FauxDrive:
    """Juste ce que le module utilise : lister, créer, déplacer, lire."""

    def __init__(self):
        self.f, self.n, self.suppr = {}, 0, []
        self.racine = self.dossier("TENUES", "")

    def _neuf(self, **k):
        self.n += 1
        i = f"id{self.n}"
        self.f[i] = {"id": i, "createdTime": f"2026-12-22T10:{self.n // 60:02d}:{self.n % 60:02d}.000Z",
                     "trashed": False, **k}
        return i

    def dossier(self, nom, parent):
        return self._neuf(name=nom, mimeType=td.DOSSIER, parents=[parent])

    def photo(self, nom, parent, md5=None, octets=None, **k):
        return self._neuf(**{"name": nom, "mimeType": "image/jpeg", "parents": [parent], "size": "10",
                             "md5Checksum": md5 or f"m{self.n}", "octets": octets or jpeg("red"), **k})

    def get(self, url, params=None, timeout=0):
        if url == td.API:
            ps = re.findall(r"'([^']+)' in parents", params["q"])
            return Rep(d={"files": [{k: (list(v) if isinstance(v, list) else v) for k, v in x.items() if k != "octets"}
                                    for x in self.f.values() if x["parents"][0] in ps and not x["trashed"]]})
        return Rep(content=self.f[url.rsplit("/", 1)[1]]["octets"])

    def post(self, url, params=None, json=None, timeout=0):
        return Rep(d={"id": self.dossier(json["name"], json["parents"][0])})

    def patch(self, url, params=None, json=None, timeout=0):
        x = self.f.get(url.rsplit("/", 1)[1])
        if not x:
            return Rep(404)
        if "addParents" in (params or {}):
            assert params["removeParents"] == x["parents"][0]
            x["parents"] = [params["addParents"]]
        if json.get("trashed"):
            self.suppr.append(x["name"])
        x.update(json)
        return Rep(d={"id": x["id"]})

    def chemin(self, i):
        out = []
        while i in self.f:
            out.append(self.f[i]["name"])
            i = self.f[i]["parents"][0]
        return "/".join(reversed(out[:-1]))


tmp = Path(tempfile.mkdtemp())
td.CONFIG, td.COMPTEUR = tmp / "c.json", tmp / "n.json"

appels = []


def ia(*reps):
    file = list(reps)

    def f(contenu, cle):
        appels.append(contenu)
        r = file.pop(0)
        if isinstance(r, Exception):
            raise r
        n, coul, nom = r[:3]
        return {"tenue_connue": n, "couleur": coul, "tenue": nom, "doute": r[3] if len(r) > 3 else "aucun"}
    return f


def interdit(*_a):
    raise AssertionError("appel inutile")


D = FauxDrive()
print("1) Rangement")
check("sans configuration : rien ne tourne", td.tour("k", interdit, D) == {})
safe_json.write(td.CONFIG, {"dossier": D.racine})
emma = D.dossier("Emma", D.racine)
feed = D.dossier("Feed", emma)
a, b, c = D.photo("1.jpg", emma), D.photo("2.jpg", emma), D.photo("10.jpg", emma)
d = D.photo("x.jpg", feed)
bil = td.tour("k", ia((0, "blanc", "débardeur col V"), (1, "blanc", "autre"), (0, "noir", "robe longue"),
                      (0, "rouge", "haut", td.DOUTES[0])), D)
check("bilan compté", bil == {"rangee": 3, "a verifier": 1})
check("première photo : couleur / tenue", D.chemin(a) == "Emma/Blanc/Débardeur col V/1.jpg")
check("même tenue reconnue : même dossier", D.chemin(b) == "Emma/Blanc/Débardeur col V/2.jpg")
check("ordre naturel : 10 après 2", D.chemin(c) == "Emma/Noir/Robe longue/10.jpg")
check("doute : À vérifier, avec la raison et le dépôt",
      D.chemin(d) == "Emma/À vérifier/x.jpg" and "peu visibles" in D.f[d]["description"]
      and "Dépôt : Feed" in D.f[d]["description"])
check("une photo par appel, avec les tenues connues en images",
      len(appels) == 4 and sum(x["type"] == "image" for x in appels[0]) == 1
      and sum(x["type"] == "image" for x in appels[2]) == 3)
check("deuxième passage : aucun appel", td.tour("k", interdit, D) == {})

print("2) Corrections à la main")
t_blanc, t_noir = D.f[a]["parents"][0], D.f[c]["parents"][0]
D.f[b]["parents"] = [t_noir]
D.f[t_noir]["name"] = "Ma robe"
check("photo déplacée et tenue renommée : le tri n'y touche pas",
      td.tour("k", interdit, D) == {} and D.chemin(b) == "Emma/Noir/Ma robe/2.jpg")
e = D.photo("3.jpg", emma)
td.tour("k", ia((2, "noir", "x")), D)
check("la tenue renommée sert à la suite", D.chemin(e) == "Emma/Noir/Ma robe/3.jpg")
check("la correction sert de référence avant les photos du tri",
      [x["id"] for x in td._references([t for t in td.Arbre(D, emma).tenues if t["id"] == t_noir][0])][:2] == [b, c]
      or [x["id"] for x in td._references([t for t in td.Arbre(D, emma).tenues if t["id"] == t_noir][0])][1] in (b, c))
fav = D.dossier("Favoris", emma)
D.f[a]["parents"] = [fav]
check("dossier fait à la main : laissé tel quel", td.tour("k", interdit, D) == {} and D.chemin(a) == "Emma/Favoris/1.jpg")
m = D.photo("main.jpg", t_noir)
check("photo posée à la main dans une tenue : laissée", td.tour("k", interdit, D) == {})
D.f[a]["parents"] = [emma]
td.tour("k", ia((0, "vert", "pull")), D)
check("remise en vrac : retriée", D.chemin(a) == "Emma/Vert/Pull/1.jpg")

print("3) Cas particuliers")
j = D.photo("copie.jpg", emma, md5=D.f[e]["md5Checksum"])
td.tour("k", interdit, D)
check("même photo livrée deux fois : Doublons, sans appel, et on n'y revient pas",
      D.chemin(j) == "Emma/Doublons/copie.jpg" and td.tour("k", interdit, D) == {})
v = D.photo("clip.mp4", emma, mimeType="video/mp4", createdTime=time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()))
check("vidéo sans aperçu encore : au prochain passage",
      td.tour("k", interdit, D) == {"plus tard": 1} and D.chemin(v) == "Emma/clip.mp4")
D.f[v]["createdTime"] = "2026-01-01T00:00:00.000Z"
td.tour("k", interdit, D)
check("vidéo jamais lisible : À vérifier", D.chemin(v) == "Emma/À vérifier/clip.mp4")
z = D._neuf(name="lot.zip", mimeType="application/zip", parents=[emma])
check("autre fichier : laissé et compté", td.tour("k", interdit, D) == {"pas des photos": 1})
D.f[z]["trashed"] = True
n1, n2 = D.photo("n1.jpg", emma), D.photo("n2.jpg", emma)
td.tour("k", ia((0, "vert", "pull"), (0, "aucune", "rien")), D)
check("deux tenues du même nom : deux dossiers", D.chemin(n1) == "Emma/Vert/Pull 2/n1.jpg")
check("sans vêtement : Sans tenue", D.chemin(n2) == "Emma/Sans tenue/n2.jpg")
lia = D.dossier("Lia", D.racine)
l1 = D.photo("l.jpg", lia)
td.tour("k", ia((0, "noir", "robe")), D)
check("chaque model a ses tenues : aucune d'Emma montrée",
      D.chemin(l1) == "Lia/Noir/Robe/l.jpg" and sum(x["type"] == "image" for x in appels[-1]) == 1)
check("nom trop long coupé entre deux mots",
      td._court("t-shirt noir à manches courtes avec bandes blanches sur les") == "T-shirt noir à manches courtes avec bandes"
      and td._court("a/b") == "A b" and td._court("") == "Tenue")

print("4) Pannes")
p = D.photo("p.jpg", emma)
for i in range(3):
    ici = D.chemin(p)
    td.tour("k", ia(ValueError("refusée par l'IA")), D)
check("refus : 3 essais puis À vérifier avec la raison",
      ici == "Emma/p.jpg" and D.chemin(p) == "Emma/À vérifier/p.jpg" and "refusée" in D.f[p]["description"])
q = D.photo("q.jpg", emma)
try:
    td.tour("k", ia(td.Panne("crédit IA épuisé")), D)
    check("panne : tout le tri attend", False)
except td.Panne:
    check("panne : tout le tri attend, la photo reste", D.chemin(q) == "Emma/q.jpg")
td.signaler("crédit IA épuisé", D)
td.signaler("crédit IA épuisé", D)
al = [x for x in D.f.values() if x["name"].startswith("⚠") and not x["trashed"]]
check("alerte visible dans le Drive, une seule", len(al) == 1 and al[0]["parents"] == [D.racine])
td.signaler("", D)
check("reprise : l'alerte part, et rien d'autre n'a jamais été jeté",
      D.suppr == ["⚠ Tri arrêté : crédit IA épuisé"])
td.APPELS_MAX_JOUR = 0
try:
    td.tour("k", interdit, D)
    check("plafond du jour", False)
except td.Panne as ex:
    check("plafond du jour", "plafond" in str(ex))
td.APPELS_MAX_JOUR = 2000
try:
    td.demander([], "")
    check("sans clé : panne", False)
except td.Panne:
    check("sans clé : panne", True)
D.f[t_noir]["trashed"] = True
vrai = D.patch
D.patch = lambda url, **k: Rep(404) if q in url else vrai(url, **k)
r1 = D.photo("r.jpg", emma)
bil = td.tour("k", ia((0, "rose", "top"), (0, "rose", "top")), D)
check("fichier disparu pendant le tri : on passe au suivant",
      bil == {"erreur Drive": 1, "rangee": 1} and D.chemin(r1).startswith("Emma/Rose/"))

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
