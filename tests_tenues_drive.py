# -*- coding: utf-8 -*-
"""Tests de tenues_drive.py, sans réseau : un faux Drive en mémoire, une fausse IA."""
import io
import re
import sqlite3
import sys
import tempfile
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
        self.f, self.n, self.suppr, self.copies = {}, 0, [], 0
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
        x = self.f.get(url.rsplit("/", 1)[1])
        if not x:
            return Rep(404)
        if "fields" in (params or {}):
            return Rep(d={k: v for k, v in x.items() if k != "octets"})
        return Rep(content=x["octets"])

    def post(self, url, params=None, json=None, timeout=0):
        if url.endswith("/copy"):
            src = self.f[url.split("/")[-2]]
            self.copies += 1
            return Rep(d={"id": self._neuf(**{**{k: v for k, v in src.items() if k not in ("id", "createdTime", "trashed")},
                                              "name": json["name"], "parents": json["parents"],
                                              "appProperties": json["appProperties"]})})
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
# l'ordre de l'écran a ses propres tests (tests_tenues_proches.py)
td.completer, vrai_completer = lambda m: None, td.completer
td.REGISTRE, td.LIVRAISONS = tmp / "r.json", tmp / "l.sqlite3"
base = sqlite3.connect(td.LIVRAISONS)
base.execute("create table drive_queue (model, category, stamp, message, status, drive_id)")
D = FauxDrive()
depot = D.dossier("2026-12", "ailleurs")
appels, STAMP = [], [1791489588]


def livrer(cat, md5=None, model="emma", status="done", **k):
    i = D.photo(f"tg-{D.n}.jpg", depot, md5, **k)
    STAMP[0] += 60
    base.execute("insert into drive_queue values (?,?,?,?,?,?)", (model, cat, STAMP[0], 1, status, i))
    base.commit()
    return i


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


def vus():
    return sorted(D.chemin(i) for i, x in D.f.items() if not x["trashed"] and x["mimeType"] != td.DOSSIER
                  and D.chemin(i).startswith("Emma/"))


print("1) Rangement")
livrer("feed")
check("sans configuration : rien ne tourne", td.tour("k", interdit, D) == {} and D.copies == 0)
safe_json.write(td.CONFIG, {"dossier": D.racine, "models": ["emma"]})
livrer("push"), livrer("historias"), livrer("lifestyle"), livrer("push")
livrer("reels"), livrer("customs"), livrer("feed", status="pending"), livrer("feed", model="lola")
avant = {i: dict(x) for i, x in D.f.items() if x["parents"] == [depot]}
bil = td.tour("k", ia((0, "blanc", "débardeur"), (1, "blanc", "débardeur"), (0, "noir", "body"),
                      (1, "blanc", "x"), (0, "blanc", "robe")), D)
check("quatre dossiers, photos directement dedans, même nom de tenue partout",
      vus() == ["Emma/Día a día/Blanc 1 - Día a día 01.jpg", "Emma/Feed/Blanc 1 - Feed 01.jpg",
                "Emma/Push/Blanc 1 - Push 01.jpg", "Emma/Push/Blanc 2 - Push 01.jpg",
                "Emma/Stories/Noir 1 - Stories 01.jpg"])
check("jamais les reels ni les autres sujets, ni ce qui n'est pas arrivé, ni une autre model",
      bil == {"rangee": 5} and D.copies == 5 and not any(x["name"] == "Lola" for x in D.f.values()))
check("les originaux n'ont pas bougé", all(D.f[i] == x for i, x in avant.items()))
check("date de réception gardée", all(re.match(r"2026-10-0\d$", s["recu"])
                                      for s in safe_json.load(td.REGISTRE)["emma"]["sources"].values()))
check("une photo par appel, avec les tenues connues en images",
      len(appels) == 5 and [sum(x["type"] == "image" for x in a) for a in appels] == [1, 2, 3, 4, 5])
liste = D.get
D.get = lambda *a, **k: interdit()
check("rien de neuf : pas un appel au Drive", td.tour("k", interdit, D) == {})
D.get = liste

print("2) Ce qu'il fait à la main")
f1 = next(i for i in D.f if D.f[i]["name"] == "Blanc 1 - Feed 01.jpg")
D.f[f1]["trashed"] = True
n1 = next(i for i in D.f if D.f[i]["name"] == "Noir 1 - Stories 01.jpg")
D.f[n1]["name"] = "Dentelle - Stories 01.jpg"
livrer("feed"), livrer("historias")
td.tour("k", ia((1, "blanc", "x"), (3, "noir", "x")), D)
check("copie sortie du dossier : elle ne revient pas, son numéro n'est pas repris",
      "Emma/Feed/Blanc 1 - Feed 02.jpg" in vus() and "Emma/Feed/Blanc 1 - Feed 01.jpg" not in vus())
check("tenue renommée à la main : la suite prend son nom",
      "Emma/Stories/Dentelle - Stories 02.jpg" in vus() and "Emma/Stories/Dentelle - Stories 01.jpg" in vus())

print("3) Cas particuliers")
m = "a" * 32
livrer("feed", m), livrer("feed", m), livrer("push", m)
bil = td.tour("k", ia((0, "rouge", "robe")), D)
check("même photo : une seule fois par dossier, même tenue en feed et en push, un seul appel",
      bil == {"rangee": 2, "en double": 1}
      and [x for x in vus() if "Rouge" in x] == ["Emma/Feed/Rouge 1 - Feed 01.jpg", "Emma/Push/Rouge 1 - Push 01.jpg"])
livrer("push"), livrer("push")
td.tour("k", ia((0, "vert", "x", td.DOUTES[1]), (0, "aucune", "rien")), D)
check("tenue pas claire : nom neutre", {"Emma/Push/Autre - Push 01.jpg", "Emma/Push/Sans tenue - Push 01.jpg"} <= set(vus()))
livrer("feed")
td.tour("k", ia((0, "vert", "x")), D)
check("Autre et Sans tenue ne servent pas de modèle",
      not any("Autre" in str(x.get("text")) or "Sans" in str(x.get("text")) for x in appels[-1]))
livrer("lifestyle", mimeType="video/mp4", createdTime="2099-01-01T00:00:00.000Z")
v = list(D.f)[-1]
check("vidéo sans aperçu encore : au prochain passage", td.tour("k", interdit, D) == {"plus tard": 1})
D.f[v]["createdTime"] = "2026-01-01T00:00:00.000Z"
td.tour("k", interdit, D)
check("vidéo sans aperçu : nom neutre, en mp4", "Emma/Día a día/Autre - Día a día 01.mp4" in vus())
z = livrer("feed", mimeType="image/heic", octets=b"")
D.f[z]["createdTime"] = "2026-01-01T00:00:00.000Z"
check("format à convertir : copié et compté, pas ignoré",
      td.tour("k", interdit, D).get("format jpg") == 1)
p = livrer("feed")
D.f[p]["trashed"] = True
check("original absent : compté", td.tour("k", interdit, D) == {"original absent": 1})
base.execute("delete from drive_queue where drive_id = ?", (p,)), base.commit()
reg = safe_json.load(td.REGISTRE)
perdue = livrer("feed")
td.tour("k", ia((1, "blanc", "x")), D)
safe_json.write(td.REGISTRE, reg)
c = D.copies
td.tour("k", interdit, D)
check("coupure entre la copie et l'écriture : pas de deuxième copie", D.copies == c)
td.REGISTRE.write_text("{abime", encoding="utf-8")
for q in tmp.glob("r.json*"):
    q.write_text("{abime", encoding="utf-8")
try:
    td.tour("k", interdit, D)
    check("registre abîmé : rien n'est recopié", False)
except Exception:
    check("registre abîmé : rien n'est recopié", D.copies == c)
safe_json.write(td.REGISTRE, reg)
td.tour("k", interdit, D)

print("4) Pannes")
livrer("feed")
r = [td.tour("k", ia(ValueError("refusée par l'IA")), D) for _ in range(3)]
check("refus : 3 essais puis nom neutre", r == [{"plus tard": 1}] * 2 + [{"rangee": 1}])
q = livrer("push")
c = D.copies
try:
    td.tour("k", ia(td.Panne("crédit IA épuisé")), D)
    check("panne : tout le tri attend", False)
except td.Panne:
    check("panne : tout le tri attend", D.copies == c)
td.signaler("crédit IA épuisé", D)
td.signaler("crédit IA épuisé", D)
al = [x for x in D.f.values() if x["name"].startswith("⚠") and not x["trashed"]]
check("alerte visible dans le Drive, une seule", len(al) == 1 and al[0]["parents"] == [D.racine])
td.signaler("", D)
check("reprise : l'alerte part, rien d'autre n'a jamais été jeté", D.suppr == ["⚠ Tri arrêté : crédit IA épuisé"])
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
# --- ce qu'elle pose elle-même dans ses dossiers Drive de la semaine (Alicia)
import json
td.SEMAINES = Path(tempfile.mkdtemp()) / "semaines.json"
sem = {c: D.dossier(c, D.racine) for c in ("feed", "reels")}
td.SEMAINES.write_text(json.dumps({"weeks": {"s1": {"zoe": {"categories": {c: {"folder_id": i} for c, i in sem.items()}}}}}))
heic = D.photo("IMG_1.HEIC", sem["feed"], mimeType="image/heif", thumbnailLink="")
D.photo("reel.jpg", sem["reels"])
D.photo("notes.pdf", sem["feed"], mimeType="application/pdf")
frais = D.photo("frais.jpg", sem["feed"])
import time
D.f[frais]["createdTime"] = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
D.f[heic]["createdTime"] = "2026-10-08T15:50:41.000Z"
l = td.depots(D, "zoe")
check("dépôt Drive : pris avec sa catégorie et sa date ; ni reel, ni document, ni fichier tout juste arrivé",
      [(x["id"], x["cat"], x["recu"]) for x in l] == [(heic, "Feed", "2026-10-08")])
check("ses dossiers ne sont pas relus à chaque passage", td.depots(D, "zoe") == [])
check("un HEIC est servi et envoyé en .jpg", td.nom_lisible("Bleu 1 - Feed 01.HEIC") == "Bleu 1 - Feed 01.jpg"
      and td.nom_lisible("a.mov") == "a.mov")
noms = [x.rsplit("/", 1)[1] for x in vus()]
check("noms uniques entre les quatre dossiers", len(noms) == len(set(noms)))

import tenues_proches
import tenues_site
reg = td._lire_registre()
m = next(iter(reg))
for x in reg[m]["sources"].values():
    x.pop("quand", None)
td._ecrire_registre(reg)
tenues_proches.completer = lambda src, vignette: 0
vrai_completer(m)
check("les photos rangées avant reprennent leur heure de livraison, une fois",
      all(x.get("quand") for x in td._lire_registre()[m]["sources"].values() if x.get("nom")))
tenues_proches.completer = lambda src, vignette: 1 / 0
vrai_completer(m)
check("une panne de l'ordre n'arrête pas le tri", True)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
