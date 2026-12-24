# -*- coding: utf-8 -*-
"""Verifications de relances_photos (push photo) : faux MyPuls, fausse IA.

python tests_relances_photos.py
"""
import json
import re
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask

import post_planning as pp
import relances_mypuls as rm
import relances_photos as rp
import relances_semaine as sem
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
rs.FICHIER, sem.FICHIER, rp.FICHIER = T / "r.json", T / "s.json", T / "ph.json"


class faux:                     # le meme faux MyPuls que tests_relances_mypuls
    exec(Path(__file__).with_name("tests_relances_mypuls.py").read_text(encoding="utf-8").split("F = Faux()")[0]
         .split("GROUPES = ")[1].join(["GROUPES = ", ""]), globals())


faux.Rep, faux.Faux, faux.page = Rep, Faux, page        # noqa: F821
rm.PAUSE_S = rm.PAUSE_429_S = 0


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


TENUES = ["pyjama rose", "robe noire", "jogging gris", "pull blanc", "body bordeaux", "short rouge", "t-shirt noir", "nuisette grise"]
REGARDEES = []


def regarder(image, cle):
    i = int(image)
    REGARDEES.append(i)
    return {"tenue": TENUES[i % 8], "lieu": "au lit" if i % 2 else "", "moments": ["matin", "nuit"] if i % 2 else ["midi", "aprem", "soir"],
            "nu": i in (103, 104), "autre": i == 105, "ecrit": i == 106, "objet": i == 107}


PHOTOS = {str(i): str(i) for i in range(100, 160)}
rp._regarder, pp._vignette = regarder, lambda u: str(u).encode()
sem.photos = lambda m, mcp: {"photos": [list(x) for x in PHOTOS.items()], "dossier": "push"}
DEMANDES = []


def ia(cle, systeme, message):
    DEMANDES.append((systeme, message))
    n = [(i, "encore debout" if nuit else d) for i, nuit, d in re.findall(r"^(\d+)\. .* — (il est toujours debout ; )?la photo : (.+)$", message, re.M)]
    return "\n".join(f"{i}|{d.split(',')[0]} numero {len(DEMANDES)}{i} 🙈 ça me va ?" for i, d in n), ""


rs._appeler = ia
F = faux.Faux()
MEDIAS = [1]


def groupe():
    p = faux.page().replace('templates: [', "templates: [" + "".join(
        f'{{\n id: {900 + n},\n title: "x",\n mediaCount: {MEDIAS[0] if "media[]" in e else 0},\n campaigns: 0 }},' for n, e in enumerate(F.envois("create"), 1)))
    return faux.Rep(200, p)


_get = F.get
F.get = lambda url, **k: (_get(url, **k), faux.Rep(200, {"media": {}, "uses": {}}) if url.endswith("media-usage") else groupe())[1]
app = Flask(__name__)
rs.register(app, {"is_auth": lambda: True, "is_admin": lambda: True, "cle": lambda: "x", "comptes_mym": lambda: [],
                  "mypuls": lambda o, a: {}, "is_proprio": lambda: True, "session_mypuls": (lambda: F, lambda s: None)})
c = app.test_client()
AUJ = datetime.now(sem.PARIS).date()
J = [(AUJ + timedelta(days=i)).isoformat() for i in range(30)]


def api(quoi, corps=None, m="lola-mym"):
    r = c.post(f"/push-planning/api/{m}/{quoi}", json=corps or {}).get_json()
    while quoi == "push" and r.get("en_cours"):
        r = c.post(f"/push-planning/api/{m}/suite", json={}).get_json()
    return r


print("── generer ──")
sem._modifier("lola-mym", lambda s: {"genere": 1, "lignes": [
    {"id": "e1", "jour": J[1], "k": "matin", "h": 482, "t": "coucou toi", "avis": ""},
    {"id": "e2", "jour": J[1], "k": "soir", "h": 1300, "t": "deja parti", "avis": "", "ok": True, "mp": {"etat": "programme", "mid": 5}}]}, libre=True)
r = api("push", {"jour": J[1], "jours": 7})
L = [x for x in r["semaine"]["lignes"] if x.get("dp")]
E = [x for x in r["semaine"]["lignes"] if not x.get("dp")]
ok(len(L) == 28 and all(x["ph"] and x["t"] for x in L), "7 jours, 4 push photo par jour, tous avec photo et texte")
ok([x["t"] for x in E] == ["coucou toi", "deja parti"] and E[1]["mp"]["mid"] == 5, "les messages ecrits ne bougent pas, meme programmes")
ok(not {x["ph"] for x in L} & {"103", "104", "105", "106", "107"}, "jamais seules : nudite, autre personne, texte sur l'image, menottes")
ok(len({x["ph"] for x in L}) == 28, "28 photos differentes")
ok(all(x["t"].startswith(rp._lues()[x["ph"]]["tenue"]) for x in L if x["k"] != "nuit"), "chaque texte est ecrit d'apres SA photo")
ok(sum(x["k"] == "nuit" for x in L) == 7 and all(x["t"].startswith("encore debout") and x["ph"] for x in L if x["k"] == "nuit"), "a 1 h : une photo, mais le texte parle de l'heure")
bon = sum(x["k"] in rp._lues()[x["ph"]]["moments"] for x in L)
ok(bon >= 24, f"la photo va avec le moment ({bon} sur 28)")
suite = [rp._lues()[x["ph"]]["tenue"] for x in L]
ok(sum(a == b for a, b in zip(suite, suite[1:])) <= 2, "rarement la meme tenue deux fois de suite")
T0 = sorted(sem.moment(x) for x in r["semaine"]["lignes"])
ok(all((b - a).total_seconds() >= 20 * 60 for a, b in zip(T0, T0[1:])), "jamais colle a un autre message")
ok(any("rien que la photo ne montre pas" in s for s, _ in DEMANDES) and "mardi soir en bleu" in DEMANDES[0][1], "sa recette et ses exemples sont donnes a Claude")
n = len(REGARDEES)
api("push", {"jour": J[8], "jours": 1})
ok(len(REGARDEES) == n == 60, "une photo n'est regardee qu'une fois")
ok("erreur" in api("push", {"jour": J[0], "jours": 1}) and "erreur" in api("push", {"jour": J[1], "jours": 15}), "ni aujourd'hui, ni 15 jours d'un coup")
ok("erreur" in api("push", {"jour": J[1], "jours": 1}, "lola-of"), "pas sur OnlyFans")
ok("erreur" in api("pushs", {"n": 8}) and api("pushs", {"n": 7})["ok"] and rp.nombre("lola-mym") == 7, "1 a 7 par jour")
api("pushs", {"n": 4})

print("── changer ──")
x = L[0]
r = api("photo", {"id": x["id"], "ph": "auto"})
y = next(y for y in r["semaine"]["lignes"] if y["id"] == x["id"])
ok(y["ph"] != x["ph"] and y["t"].startswith(rp._lues()[y["ph"]]["tenue"]), "autre photo : le texte suit")
rs._appeler = lambda *a: ("", "Claude est saturé.")
r = api("photo", {"id": x["id"], "ph": "101" if y["ph"] != "101" else "109"})
y = next(y for y in r["semaine"]["lignes"] if y["id"] == x["id"])
ok(y["avis"] == sem.AUTRE_PHOTO and "note" in r, "Claude en panne : le vieux texte est signale, pas envoye")
rs._appeler = ia
r = api("photo", {"id": x["id"], "ph": ""})
y = next(y for y in r["semaine"]["lignes"] if y["id"] == x["id"])
ok("ph" not in y and y["avis"] == sem.SANS_PHOTO, "photo retiree : texte a revoir")
r = api("photo", {"id": "e1", "ph": "110"})
y = next(y for y in r["semaine"]["lignes"] if y["id"] == "e1")
ok(y["t"] == "coucou toi" and y["ph"] == "110" and not y["avis"], "photo ajoutee a un message ecrit : son texte reste")
r = api("refaire", {"id": "e1"})
ok(next(y for y in r["semaine"]["lignes"] if y["id"] == "e1")["t"].startswith(rp._lues()["110"]["tenue"]), "« Autre texte » ecrit pour la photo")

print("── programmer ──")


def lancer(ids):
    vus = {m["id"]: m["vu"] for m in api("ouvrir")["messages"]}
    r = api("programmer", {"limiter": [], "exclure": [], "vus": {i: vus[i] for i in ids}})
    while r.get("en_cours"):
        time.sleep(.01)
        r = api("avancer")
    return r


m = next(m for m in api("ouvrir", {"jour": J[2]})["messages"])
ok(m["titre"].startswith("Push photo ") and m["titre"].endswith(" sur 4") and m["ph"] == next(x for x in L if x["id"] == m["id"])["ph"], "la fenetre montre la photo : " + m["titre"])
r = lancer([m["id"]])
d = F.envois("create")[-1]
ok(r["faits"] == 1 and d["media[]"] == m["ph"] and d["price"] == "" and d["content"] == m["texte"], "MyPuls recoit la photo, gratuite, avec son texte")
ok(F.envois()[-1]["schedule_at"] == m["ts"], "a son heure")
ok(sem.charger()["_phs"]["lola-mym"] == {str(sem.semaine("lola-mym")["lignes"][[x["id"] for x in sem.semaine("lola-mym")["lignes"]].index(m["id"])]["mp"]["mid"]): m["ph"]}, "on retient quelle photo est partie")
MEDIAS[0], avant = 0, len(F.envois())
m2 = next(m for m in api("ouvrir", {"jour": J[3]})["messages"])
r = lancer([m2["id"]])
ok(len(F.envois()) == avant and "photo" in r["fin"], "MyPuls perd la photo : rien ne part")
MEDIAS[0] = 1
v = sem._vue(next(x for x in sem.semaine("lola-mym")["lignes"] if x["id"] == m2["id"]))
ok(v != sem._vue({**next(x for x in sem.semaine("lola-mym")["lignes"] if x["id"] == m2["id"]), "ph": "1"}), "photo changee dans un autre onglet : plus la meme vue")
r = api("push", {"jour": J[2], "jours": 1})
ok("déjà programmés" in r.get("erreur", ""), "un jour deja programme ne se refait pas")
n = len([x for x in sem.semaine("lola-mym")["lignes"] if x.get("dp")])
rs._appeler = lambda c, s, m: ("\n".join(f"{i}|message ecrit {i} ?" for i in range(1, 60)), "")
r = c.post("/push-planning/api/lola-mym/generer", json={"lignes": [{"jour": J[2], "k": "midi", "h": 700}]}).get_json()
while r.get("en_cours"):
    r = c.post("/push-planning/api/lola-mym/suite", json={}).get_json()
ok(len([x for x in r["semaine"]["lignes"] if x.get("dp")]) == n and any(x["t"] == "message ecrit 1 ?" for x in r["semaine"]["lignes"]), "generer les messages ecrits garde les push photo")
rs._appeler = ia

print("── apprendre ──")
B = datetime.now(sem.PARIS) - timedelta(days=30)
P = [{"push_id": n, "sent_at": (B + timedelta(hours=6 * n)).isoformat(), "price": 0, "description": "x",
      "by_target": [{"target": "subscribers", "view_rate": 0}, {"target": "subscribers", "view_rate": 9 if n % 10 == 3 else 5}]} for n in range(60)]
usage = {"media": {str(100 + n % 10): [{"use": f"p{n}"}, {"use": f"p{n + 10}"}] for n in range(10)},
         "uses": {f"p{x['push_id']}": {"at": x["sent_at"], "kind": "push"} for x in P}}


class S:
    def get(self, url, **k):
        return faux.Rep(200, usage)


pp._cache.clear()
rendu = []
N = rp.notes("julia-mym", lambda o, a: {"pushes": P if not rendu and not rendu.append(1) else []}, lambda: S(), lambda s: None)
ok(N["103"]["n"] > 1.2 and .9 <= N["101"]["n"] <= 1.05 and N["101"]["le"], f"la photo la plus vue est mieux notee ({N['103']['n']})")
FF = {str(i): {"tenue": f"t{i}", "lieu": "", "moments": ["soir"], "nu": False, "autre": False, "ecrit": False, "objet": False} for i in range(20)}
n = sum(rp.choisir([{"jour": J[5], "k": "soir"}], FF, {"3": {"n": 2.0}}, {})[0] == "3" for _ in range(2000))
ok(200 < n < 600, f"elle sort plus souvent, sans prendre toute la place ({n} sur 2000)")
pp._cache.clear()
ok(rp.notes("julia-mym", lambda o, a: {"erreur": "panne"}, lambda: S(), lambda s: None) is not None, "MyPuls en panne : on choisit quand meme")
ok(rs.ajouter("relances", [{"texte": "gros pull vert ce matin 🙈 j'ose sortir ?", "moment": "photo"}])["ajoutes"] == 1
   and "gros pull vert" not in rs.blocs_exemples(rs.charger()["relances"]["exemples"]), "ses exemples de push photo ne se melangent pas aux relances")
DEMANDES.clear()
api("refaire", {"id": "e1"})
ok("gros pull vert" in DEMANDES[0][1], "ils servent aux push photo")

print(f"\n{len(ECHECS)} echec(s)" + ("" if not ECHECS else " : " + " ; ".join(ECHECS)))
raise SystemExit(bool(ECHECS))
