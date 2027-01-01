# -*- coding: utf-8 -*-
"""tests_scripts_mypuls.py — l'écriture des scripts chez MyPuls (scripts_mypuls),
contre un faux MyPuls et un faux OnlyChat. Aucun réseau, le vrai data/ jamais
touché (dossier temporaire), l'horloge est fausse : rien n'attend.

    python tests_scripts_mypuls.py            # les règles, puis 2 000 suites au hasard
    python tests_scripts_mypuls.py 500-1000   # … celles-là seulement (plusieurs à la fois, chacune dans son processus)
    python tests_scripts_mypuls.py 300        # … 300 suites
    python tests_scripts_mypuls.py 1 7341     # la suite numéro 7341, seule
"""
import collections
import contextlib
import copy
import io
import json
import random
import re
import subprocess
import sys
import tempfile
import threading
import time as vrai_temps
from pathlib import Path

import onlychat_mcp as oc
import scripts_mypuls as smp
import scripts_site as ss

OK = KO = 0


def ok(nom, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    if not vrai:
        print("  [ECHEC]", nom)


# ------------------------------------------------- l'horloge, et les coupures ----

class Horloge:
    """`time` pour les deux modules : attendre fait avancer l'heure."""
    t = 1_800_000_000.0

    def time(self):
        self.t += .001
        return self.t

    def sleep(self, s):
        self.t += s

    strftime, gmtime = staticmethod(vrai_temps.strftime), staticmethod(vrai_temps.gmtime)


H = Horloge()
ss.time = smp.time = H
ss._pause = H.sleep


class Coupure(BaseException):
    """Le site s'arrête net. BaseException : aucun `except` du code ne la rattrape."""


class Fil:
    """Où couper : au n-ième passage (appel à MyPuls, écriture de fichier)."""
    reste = None

    def __call__(self):
        if self.reste is not None:
            self.reste -= 1
            if self.reste < 0:
                raise Coupure()


FIL = Fil()
TMP = Path(tempfile.mkdtemp())
ss.DOSSIER, ss.VUES, oc.FICHIER_CLE = TMP, TMP / "vues", TMP / "cle.json"
_lire_disque, _ecrire_disque = ss.lire, ss._ecrire


def _ecrire_coupe(cle, d):
    FIL()                                   # coupé juste avant l'écriture du fichier…
    _ecrire_disque(cle, d)
    FIL()                                   # … ou juste après


ss._ecrire = _ecrire_coupe

# ------------------------------------------------------------- le faux MyPuls ----


class FauxMyPuls:
    """Les outils de scripts, avec les défauts du vrai : créé allumé et vide,
    limites, débit, réponses perdues (l'écriture faite ou pas), et quelqu'un
    d'autre qui y travaille (`autre`, appelé entre deux écritures du site)."""

    def __init__(self):
        self.n, self.scripts, self.appels, self.pannes, self.autre = 100, {}, [], [], None
        self.fautes, self.confirmes = [], set()
        self.dossiers, self.compte = {}, 0

    def num(self):
        self.n += 1
        return self.n

    def pose(self, nom, etapes, active=False):
        i = self.num()
        self.scripts[i] = {"id": i, "name": nom, "active": active, "updated_at": "2026-12-31T04:00:00+01:00", "steps": [self.etape(*e) for e in etapes]}
        return i

    def etape(self, texte, prix=0, medias=(), titre="t"):
        return {"id": self.num(), "title": titre, "text": texte, "price": prix, "media_ids": [int(m) for m in medias]}

    def flat(self, i):
        return [(e["text"], e["price"], [str(m) for m in e["media_ids"]]) for e in self.scripts[i]["steps"]]

    ECRIT = ("create_script", "update_script", "add_script_step", "update_script_step", "delete_script_step", "reorder_script_steps")

    def ecritures(self):
        return [(o, a) for o, a in self.appels if o in self.ECRIT]

    def __call__(self, outil, a):
        a = json.loads(json.dumps(a))
        self.appels.append((outil, a))
        FIL()
        quoi = None
        if self.pannes:
            quoi = self.pannes[0](outil, a) if callable(self.pannes[0]) else self.pannes[0]
            if quoi is not None and not (callable(self.pannes[0]) and getattr(self.pannes[0], "reste", False)):
                self.pannes.pop(0)
        if quoi == "debit":
            return {"erreur": "Rate limit reached"}
        if quoi == "perdue-avant":
            return {"erreur": "MyPuls ne répond pas (ReadTimeout)"}
        if isinstance(quoi, dict):
            return quoi
        if outil in self.ECRIT:
            self.surveiller(outil, a)
        try:
            r = getattr(self, "f_" + outil)(a)
        except KeyError:
            return {"erreur": "Script not found"}
        except ValueError as e:
            return {"erreur": str(e)}
        FIL()                               # coupé après : fait là-bas, jamais su ici
        if outil in self.ECRIT and self.autre:
            self.autre(self, a.get("script_id"))
        return {"erreur": "MyPuls ne répond pas (ReadTimeout)"} if quoi == "perdue-apres" else json.loads(json.dumps(r))

    def surveiller(self, outil, a):
        """Ce que le site n'a JAMAIS le droit de faire, vu à chaque écriture."""
        f = self.fautes.append
        if outil == "create_script":
            if "active" in a:
                f("create_script avec active")
            if any(x["name"] == a["name"] for x in self.scripts.values()):
                f("un deuxième script du même nom : " + a["name"])
            return
        x = self.scripts.get(a["script_id"])
        if not x:
            return
        if not ss.marque(x["name"]):
            f("écrit dans un script sans la marque")
        if outil == "update_script" and "active" in a:
            if a["active"] is not False:
                f("active:true envoyé")
            return
        if x["active"] and x["id"] not in self.confirmes:
            f(f"{outil} dans un script allumé, sans confirmation")
        # ce qui est écrasé ou retiré est connu du site (fiche ou corbeille)
        if outil in ("update_script_step", "delete_script_step"):
            e = next((e for e in x["steps"] if e["id"] == a["step_id"]), None)
            if e and json.dumps(e["text"], ensure_ascii=False) not in json.dumps(ss.lire("emma"), ensure_ascii=False):
                f(f"{outil} : « {e['text']} » écrasé sans avoir été vu")

    def f_list_scripts(self, a):
        return {"scripts": [{"id": i, "name": x["name"], "active": x["active"], "updated_at": x["updated_at"], "steps": len(x["steps"]),
                             "paid_steps": sum(1 for e in x["steps"] if e["price"]), "paid_steps_total_price": sum(e["price"] for e in x["steps"])}
                            for i, x in self.scripts.items()]}

    def f_get_script(self, a):
        x = self.scripts[a["script_id"]]
        return {"script": {k: v for k, v in x.items() if k != "steps"}, "steps": copy.deepcopy(x["steps"])}

    def f_create_script(self, a):
        if len(a["name"]) > 160 or not a["name"]:
            raise ValueError("The name field must not be greater than 160 characters.")
        i = self.pose(a["name"], [], True)
        return {"script": {"id": i}}

    def f_update_script(self, a):
        x = self.scripts[a["script_id"]]
        if len(a.get("name", "")) > 160:
            raise ValueError("The name field must not be greater than 160 characters.")
        x.update({k: a[k] for k in ("name", "active") if k in a})
        return {"ok": True}

    def controler(self, e):
        if not e["text"].strip() or not str(e["title"]).strip():
            raise ValueError("The text and title fields are required.")
        if type(e["price"]) is not int:
            raise ValueError("The price field must be an integer.")
        if len(e["media_ids"]) > 50:
            raise ValueError("The media ids field must not have more than 50 items.")
        if len(e["text"]) > (500 if e["media_ids"] else 1500):
            raise ValueError("The text is too long.")

    def f_add_script_step(self, a):
        x = self.scripts[a["script_id"]]
        e = {"id": self.num(), "title": a["title"], "text": a["text"], "price": a["price"], "media_ids": [int(m) for m in a["media_ids"]]}
        self.controler(e)
        if not 1 <= a["position"] <= len(x["steps"]) + 1:
            raise ValueError("The position is invalid.")
        x["steps"].insert(a["position"] - 1, e)
        return {"ok": True}                 # (sans numéro : le code ne compte pas dessus)

    def f_update_script_step(self, a):
        e = next((e for e in self.scripts[a["script_id"]]["steps"] if e["id"] == a["step_id"]), None)
        if e is None:
            raise ValueError("Step not found")
        n = {**e, **{k: a[k] for k in ("title", "text", "price") if k in a}, **({"media_ids": [int(m) for m in a["media_ids"]]} if "media_ids" in a else {})}
        self.controler(n)
        e.update(n)
        return {"ok": True}

    def f_delete_script_step(self, a):
        x = self.scripts[a["script_id"]]
        if not any(e["id"] == a["step_id"] for e in x["steps"]):
            raise ValueError("Step not found")
        x["steps"] = [e for e in x["steps"] if e["id"] != a["step_id"]]
        return {"ok": True}

    def f_reorder_script_steps(self, a):
        x = self.scripts[a["script_id"]]
        if sorted(a["step_ids"]) != sorted(e["id"] for e in x["steps"]):
            raise ValueError("All the steps must be listed once.")
        x["steps"].sort(key=lambda e: a["step_ids"].index(e["id"]))
        return {"ok": True}

    # le vault : numéro du dossier -> (nom, [numéros, du plus ancien au plus récent])
    def f_list_media_collections(self, a):
        return {"collections": [{"id": k, "name": n, "photos": len(l), "videos": 0, "total": len(l)} for k, (n, l) in self.dossiers.items()]}

    def f_list_media(self, a):
        return {"media": [{"id": int(i), "type": "photo", "thumb_url": "", "posted_at": f"2026-12-19T21:00:{k:02d}+01:00"}
                          for k, i in reversed(list(enumerate(self.dossiers[a["collection_id"]][1])))], "next_cursor": None}


# ------------------------------------------------------------- le faux OnlyChat ----

class FauxOnlyChat:
    def __init__(self):
        self.n, self.scripts, self.panne, self.dossiers, self.clic, self.fautes = 0, {}, False, {}, False, []

    def pose(self, a, vieux=None):
        etapes = []
        for i, e in enumerate(a["steps"]):
            self.n += 1
            etapes.append({**e, "id": e.get("id") or f"st{self.n}", "order": i, "mediaFiles": [{"id": x} for x in e["mediaIds"]], "mediaOrder": e["mediaIds"],
                           "postMessages": [{**p, "id": p.get("id") or f"pm{self.n}.{j}", "mediaFiles": [{"id": x} for x in p["mediaIds"]], "mediaOrder": p["mediaIds"]}
                                            for j, p in enumerate(e.get("postMessages") or [])]})
        self.n += 1
        s = vieux or {"id": f"sc{self.n}", "isActive": False, "createdAt": "2026-12-08T10:00:00.000Z"}
        s.update(name=a["name"], description=a["description"], steps=etapes, strictCooldownAfterFullBuy=a["strictCooldownAfterFullBuy"], scriptTimeoutHours=a["scriptTimeoutHours"])
        self.scripts[s["id"]] = s
        return s

    def __call__(self, outil, a, *_, **__):
        if self.panne:
            raise oc.Erreur("OnlyChat refuse.", 400)
        s = self.scripts.get(a.get("scriptId"))
        if outil in ("create_script", "update_script") and not self.clic:
            self.fautes.append("écrit chez OnlyChat sans un clic")
        r = {"list_scripts": lambda: {"data": [{k: v for k, v in x.items() if k != "steps"} for x in self.scripts.values()], "total": len(self.scripts)},
             "get_script": lambda: {"script": s}, "list_script_folders": lambda: {"folders": []},
             "create_script": lambda: {"script": self.pose(a)}, "update_script": lambda: {"script": self.pose(a, s)},
             "get_media_batch": lambda: [{"id": i, "type": "photo"} for i in a["mediaIds"]],
             "list_folders": lambda: [{"id": k, "name": n, "mediaCount": len(l), "fromMym": True} for k, (n, l) in self.dossiers.items()],
             # de la fiche la plus récente à la plus ancienne : l'ordre du dépôt
             "list_media": lambda: {"data": [{"id": i, "type": "photo", "createdAt": f"2026-12-20T10:00:00.{900 - k:03d}Z"}
                                             for k, i in enumerate(self.dossiers[a["folderId"]][1])], "totalCount": len(self.dossiers[a["folderId"]][1])}}[outil]()
        return copy.deepcopy(r)


MODEL = {"cle": "emma", "nom": "Emma", "compte": "Emmabrn", "mypuls": 1733, "plateforme": "mym", "oc": "cr1", "onlychat": True, "marche": "fr", "livraisons": "emma"}
ss.model = lambda cle: dict(MODEL)
oc.cles = lambda: [{"cle": "x"}]
ss._COMPTES = lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}}
smp._lancer = lambda f, nom: f()            # le fil tourne sur place : rien au hasard
M = F = None


def redemarre():
    """Le site vient de redémarrer : tout ce qui était en mémoire est perdu."""
    for x in (smp._FILS, smp._ENCORE, smp._EN_COURS, smp._ECRIT, ss._ENVOIS, ss._CACHE, ss._SYNCHRO, ss._EN_LIEN, ss._JUMELLES, ss._DEJA_DIT, ss._POURQUOI):
        x.clear()
    FIL.reste = None


def zero(creer=False, paires=None):
    global M, F
    for f in TMP.glob("*.json*"):
        f.unlink()
    M, F = FauxMyPuls(), FauxOnlyChat()
    ss._MYPULS, oc.appeler = M, F
    redemarre()
    smp.ACTIF = True
    d = ss.lire("emma")
    d["paires"] = paires if paires is not None else {str(n): f"oc{n}" for n in range(1, 40)}
    ss._ecrire("emma", d)
    if creer:
        smp.reglage("emma", True)


def muet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as s:
        r = f(*a, **k)
    muet.dit = s.getvalue()
    return r


def fiche(nom, etapes, debut=(), fin=(), src="mym"):
    """Un script écrit sur le site : etapes = [(message, prix, médias, lignes bleues)]."""
    s = ss.ajouter("emma", nom)
    with ss._VERROU:
        d = ss.lire("emma")
        x = d["scripts"][s["cle"]]
        for e in etapes:
            y = ss._etape(e[0], e[1], e[2], e[3] if len(e) > 3 else ())
            y["medias"] = [{"src": src, "id": i if src == "mym" else "oc" + i} for i in e[2]]
            x["etapes"].append(y)
        x["debut"], x["fin"] = list(debut), list(fin)
        ss._ecrire("emma", d)
    return s["cle"]


def le(sid):
    return ss.lire("emma")["scripts"][sid]


def edite(sid, faire):
    """Comme l'éditeur : la fiche entière, modifiée, puis « Enregistrer »."""
    s = copy.deepcopy(le(sid))
    faire(s)
    return ss.enregistrer("emma", sid, s)


def envoie(sid):
    F.clic = True
    try:
        return muet(ss.envoyer, "emma", sid, le(sid)["v"], False)
    except (ss.Refus, oc.Erreur) as e:
        return {"refuse": str(e)}
    finally:
        F.clic = False


def relit(entier=True):
    """Une relecture entière (MyPuls puis OnlyChat), et ce qui la suit."""
    def faire():
        ss.synchroniser("emma", attendre=True, force=True, entier=entier)
    muet(faire)


def etat(sid):
    d = ss.lire("emma")
    return smp.etat("emma", d["scripts"][sid], {b: a for a, b in d["paires"].items()}, smp.reglage("emma")["creer"])


def porte(sid, **val):
    return muet(ss.agir, "emma", "porter", sid, val)


def attendu(sid):
    """La suite des messages que MyPuls doit porter, écrite ici sans le moteur."""
    s, inv, out = le(sid), {b: a for a, b in ss.lire("emma")["paires"].items()}, []
    for t in s["debut"]:
        out.append((t.strip(), 0, []))
    for e in s["etapes"]:
        p = float(e["prix"])
        out.append((e["message"].strip(), 0 if p <= 0 else max(1, int(p + .5)), [x["id"] if x["src"] == "mym" else inv[x["id"]] for x in e["medias"]]))
        out += [(t.strip(), 0, []) for t in [p["texte"] for p in e["apres"]] + e["nego"] + e["entre"] if t.strip()]
    return out + [(t.strip(), 0, []) for t in s["fin"]]


def fixe(sid):
    """La fiche, sans ce que chaque relecture note (l'heure, l'état de la copie)."""
    return json.dumps({k: v for k, v in le(sid).items() if k not in ("mp", "porte")})


def copie(sid):
    return int(le(sid)["mp"]["id"])


def lie(nom="50. NUIT · ONLYCHAT", etapes=None, **k):
    """Un script déjà là-bas, déjà relu ici, et déjà sur OnlyChat."""
    smp.reglage("emma", True)       # ces essais exercent les écritures sur une copie liée
    i = M.pose(nom, etapes or [("salut toi", 0, []), ("un", 0, ["1"]), ("tu aimes ?", 0, []), ("deux", 10, ["2", "3"]), ("bisous", 0, [])], **k)
    relit()
    sid = next(s["cle"] for s in ss.lire("emma")["scripts"].values() if (s.get("mp") or {}).get("id") == str(i))
    envoie(sid)
    M.appels.clear()
    return i, sid


TROIS = [("un", 0, ["1"], ["tu aimes ?"]), ("deux", 9.86, ["2", "3"], ["et ça ?", "alors ?"]), ("trois", 15, ["4"])]

# =============================================================== les règles ====

# --- créer (règle 11), tout porter (4), relire donne la fiche (4), le prix (7)
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS, ["coucou"], ["merci", "à demain"])
r = envoie(sid)
i = copie(sid)
ok("envoyé à OnlyChat : la copie MyPuls est créée, tout y est, dans l'ordre, éteinte",
   r.get("envoye") and M.flat(i) == attendu(sid) and M.scripts[i]["active"] is False and len(M.scripts) == 1 and etat(sid)["etat"] == "pareil" and not M.fautes)
ok("les titres : « Étape N » pour une étape, sa case puis le début du texte pour une ligne bleue",
   [e["title"] for e in M.scripts[i]["steps"]] == ["Préchauffe · coucou", "Étape 1", "Transition · tu aimes ?", "Étape 2", "Transition · et ça ?", "Transition · alors ?", "Étape 3",
                                                    "Après le script · merci", "Après le script · à demain"])
ecr = M.ecritures()
ok("créé, éteint, relu éteint et vide AVANT la première étape", [o for o, _ in ecr][:3] == ["create_script", "update_script", "add_script_step"]
   and ecr[1][1]["active"] is False and "get_script" in [o for o, _ in M.appels][[o for o, _ in M.appels].index("update_script"):][:2] and ecr[0][1]["sequence"] is True)
ok("9,86 part à 10, et le site le tient pour pareil", M.flat(i)[3][1] == 10 and le(sid)["etapes"][1]["prix"] == 9.86
   and ss.etat_mp(le(sid), {v: k for k, v in ss.lire("emma")["paires"].items()}) == "pareil")
avant = copy.deepcopy({k: v for k, v in le(sid).items() if k not in ("mp", "porte")})
M.appels.clear()
relit(); relit()
ok("relu : la fiche ne bouge pas, une seule fiche, plus rien n'est écrit",
   {k: v for k, v in le(sid).items() if k not in ("mp", "porte")} == avant and len(ss.lire("emma")["scripts"]) == 1 and not M.ecritures())
ok("« Tout importer » ne le reprendra pas comme un script de plus", f"mypuls:{i}" in ss.lire("emma")["importes"])
ok("prix : au plus proche, jamais gratuit pour une étape payante", [smp.prix(x) for x in (0, .3, 1.4, 9.5, 9.86, 10, "8.5")] == [0, 1, 1, 10, 10, 10, 9])

# --- modifier (5, 6) : le minimum part, un seul appel par étape, le titre reste
zero()
i, sid = lie()
ids = [e["id"] for e in M.scripts[i]["steps"]]


def change(s):
    s["etapes"][1].update(message="deux, réécrit", prix=12.3)
    s["etapes"][0]["entre"] = ["tu aimes ça ?"]


edite(sid, change)
ok("changé ici : pas encore envoyé, et c'est dit", etat(sid)["etat"] == "brouillon" and "pas encore envoyé" in etat(sid)["raison"])
envoie(sid)
ecr = M.ecritures()
ok("une étape changée : un seul appel, seulement ses champs changés, jamais son titre ni `active`",
   [a for o, a in ecr if o == "update_script_step"] == [{"creator_id": 1733, "script_id": i, "step_id": ids[3], "text": "deux, réécrit", "price": 12}]
   and not any("active" in a for _, a in ecr))
ok("une ligne bleue réécrite : la neuve est ajoutée avant que l'ancienne parte", [o for o, _ in ecr] == ["update_script_step", "add_script_step", "delete_script_step"])
ok("… et tout est pareil, les autres étapes gardent leur numéro", M.flat(i) == attendu(sid) and [e["id"] for e in M.scripts[i]["steps"]][:2] == ids[:2])
c = [x for x in ss.lire("emma")["corbeille"] if x["script"].get("brut")]
ok("la version de MyPuls d'avant est entière dans la corbeille, une fois", len(c) == 1 and [e["text"] for e in c[0]["script"]["brut"]["steps"]] == ["salut toi", "un", "tu aimes ?", "deux", "bisous"])


def bouge(s):
    s["etapes"].reverse()
    s["etapes"].append({**ss._etape("trois", 0, ["9"]), "cle": ""})


edite(sid, bouge)
M.appels.clear()
envoie(sid)
ok("étapes déplacées et ajoutée : ajout, puis l'ordre d'un seul coup, rien de retiré",
   M.flat(i) == attendu(sid) and [o for o, _ in M.ecritures()].count("reorder_script_steps") == 1 and "delete_script_step" not in [o for o, _ in M.ecritures()])
M.appels.clear()
edite(sid, lambda s: s["etapes"][-1].update(message="trois bis"))
envoie(sid)
ok("l'étape qu'on vient d'ajouter garde son numéro : changée ensuite, pas refaite", [o for o, _ in M.ecritures()] == ["update_script_step"])
edite(sid, lambda s: s["etapes"].pop(1))
envoie(sid)
ok("étape retirée ici : retirée là-bas", M.flat(i) == attendu(sid) and len(le(sid)["etapes"]) == 2 and etat(sid)["etat"] == "pareil")
ok("jamais de script entier supprimé", not any(o == "delete_script" for o, _ in M.appels))

# --- la case « Chauffe » (01/01/2027) : nommée là-bas dans le titre, sans rien changer à la copie
zero(creer=True)
sid = fiche("51. CASES · ONLYCHAT", [("un", 9, ["1"], ["c1", "c2", "t1", "c1"]), ("deux", 20, ["2"])])
edite(sid, lambda s: s["etapes"][0].update(chauffe=["c1", "c2"], nego=["SI TU HÉSITES"]))
envoie(sid)
i = copie(sid)
ok("chaque ligne dit sa case là-bas, dans l'ordre, la négociation d'abord",
   [e["title"] for e in M.scripts[i]["steps"]] == ["Étape 1", "Négociation · SI TU HÉSITES", "Chauffe · c1", "Chauffe · c2", "Transition · t1", "Transition · c1", "Étape 2"]
   and M.flat(i) == attendu(sid))
relit(); relit()
ok("relu : les cases restent, rien n'est écrit de plus", le(sid)["etapes"][0]["chauffe"] == ["c1", "c2"] and le(sid)["etapes"][0]["nego"] == ["SI TU HÉSITES"] and etat(sid)["etat"] == "pareil")
M.appels.clear()
edite(sid, lambda s: s["etapes"][0].update(chauffe=["c1", "c2", "t1"]))
ok("une ligne qui change seulement de case : gardée, et rien à envoyer", le(sid)["etapes"][0]["chauffe"] == ["c1", "c2", "t1"] and etat(sid)["etat"] == "pareil" and not le(sid).get("brouillon") and not M.ecritures())
next(e for e in M.scripts[i]["steps"] if e["text"] == "c2")["text"] = "c2 réécrite là-bas"
relit()
ok("une ligne de chauffe réécrite sur MyPuls : suivie, à sa place et dans sa case (elle passait en dernier, et la copie remettait ce mauvais ordre là-bas)",
   le(sid)["etapes"][0]["entre"] == ["c1", "c2 réécrite là-bas", "t1", "c1"] and le(sid)["etapes"][0]["chauffe"] == ["c1", "c2 réécrite là-bas", "t1"]
   and etat(sid)["etat"] == "pareil" and not M.ecritures())
L_ = M.scripts[i]["steps"]
L_.insert(2, L_.pop(4))                                         # « t1 » passée devant les chauffes là-bas, à la main
relit()
ok("… l'ordre changé là-bas est suivi aussi, et chaque ligne garde sa case",
   le(sid)["etapes"][0]["entre"] == ["t1", "c1", "c2 réécrite là-bas", "c1"] and le(sid)["etapes"][0]["chauffe"] == ["t1", "c1", "c2 réécrite là-bas"] and not M.ecritures())
edite(sid, lambda s: s["etapes"][0].update(entre=["c1", "à moi", "t1"], chauffe=["c1"]))
envoie(sid)
M.appels.clear()
next(e for e in M.scripts[i]["steps"] if e["text"] == "t1")["text"] = "t1 bis"
relit()
ok("… sans chauffe réécrite : la transition corrigée là-bas reste une transition",
   le(sid)["etapes"][0]["entre"] == ["c1", "à moi", "t1 bis"] and le(sid)["etapes"][0]["chauffe"] == ["c1"] and not M.ecritures())


def cases_de(sid, n=0):
    e = le(sid)["etapes"][n]
    k = len(e.get("chauffe") or [])
    return (e["entre"][:k], e["entre"][k:]) if e["entre"][:k] == (e.get("chauffe") or []) else ("la chauffe n'est pas le début", e)


def bleues(i, n, *textes):
    """Les lignes sous la n-ième étape, telles que l'équipe les refait à la main là-bas."""
    l, deb = M.scripts[i]["steps"], [k for k, e in enumerate(M.scripts[i]["steps"]) if e["media_ids"]][n]
    fin = next((k for k in range(deb + 1, len(l)) if l[k]["media_ids"]), len(l))
    la = {e["text"]: e for e in l[deb + 1:fin]}
    l[deb + 1:fin] = [la.get(t) or M.etape(t) for t in textes]


def suivi(avant, chaud, *apres):
    """Étape 1 avec ces lignes, envoyée ; refaites là-bas ; relues ici deux fois."""
    edite(sid, lambda s: s["etapes"][0].update(entre=list(avant), chauffe=list(avant[:chaud]), nego=[]))
    envoie(sid)
    bleues(i, 0, *apres)
    M.appels.clear()
    relit(); relit()
    return cases_de(sid)


ok("une ligne ajoutée là-bas en premier, ou au milieu de la chauffe : dans la chauffe, sans changer l'ordre de MyPuls (enregistrer la fiche le changeait)",
   suivi(["c1", "c2", "t1"], 2, "neuve", "c1", "c2", "t1") == (["neuve", "c1", "c2"], ["t1"]) and not M.ecritures()
   and suivi(["c1", "c2", "t1"], 2, "c1", "neuve", "c2", "t1") == (["c1", "neuve", "c2"], ["t1"]) and not M.ecritures())
ok("… entre les deux cases, ou en dernier : dans la transition",
   suivi(["c1", "c2", "t1"], 2, "c1", "c2", "neuve", "t1") == (["c1", "c2"], ["neuve", "t1"]) and suivi(["c1", "t1"], 1, "c1", "t1", "neuve") == (["c1"], ["t1", "neuve"]))
ok("une chauffe retirée là-bas et une ligne ajoutée à la fin, d'un coup : la transition reste une transition",
   suivi(["c1", "t1"], 1, "t1", "t2") == ([], ["t1", "t2"]) and "chauffe" not in le(sid)["etapes"][0])
ok("une chauffe descendue sous deux transitions : c'est elle qui change de case, pas les autres", suivi(["c1", "c2", "t1", "t2"], 2, "c1", "t1", "t2", "c2") == (["c1"], ["t1", "t2", "c2"]))
ok("une chauffe réécrite et une ligne ajoutée à côté, d'un coup : la réécrite garde sa case",
   suivi(["tu m'imaginais comment ?", "c2", "allez regarde"], 2, "tu m'imaginais comment, toi ?", "neuve", "c2", "allez regarde") == (["tu m'imaginais comment, toi ?", "neuve", "c2"], ["allez regarde"]))
ok("… et la transition retirée en même temps que la chauffe est réécrite : pareil",
   suivi(["c1", "tu m'imaginais comment ?", "allez regarde"], 2, "c1", "tu m'imaginais comment, toi ?") == (["c1", "tu m'imaginais comment, toi ?"], []))
# une espace ou un retour à la ligne au bord : la ligne se reconnaît quand même (l'ancienne restait, et repartait à côté de la neuve)
r_ = suivi(["tu aimes ? ", "c2\n", "t1"], 2, "tu aimes ça ?", "c2", "t1")
ok("une espace au bord d'une ligne : corrigée là-bas, elle est suivie, rien ne repart", r_ == (["tu aimes ça ?", "c2"], ["t1"]) and not M.ecritures() and not le(sid)["orphelins"])
r_ = suivi(["tu aimes ? ", "c2\n", "t1"], 2, "c2", "t1")
ok("… retirée là-bas, elle n'y est pas remise", r_ == (["c2"], ["t1"]) and not M.ecritures())
r_ = suivi(["tu aimes ? ", "c2\n", "t1"], 2, "c2", "tu aimes ?", "t1")
ok("… déplacée là-bas, l'ordre de MyPuls reste", r_ == (["c2", "tu aimes ?"], ["t1"]) and not M.ecritures())
# l'étape refaite là-bas sous un autre numéro, son message corrigé : ses lignes gardent leur case
suivi(["c1", "t1"], 1, "c1", "t1")
L_ = M.scripts[i]["steps"]
L_[0] = M.etape("un corrigé", 9, ["1"])
relit(); relit()
ok("étape refaite là-bas : la chauffe y reste une chauffe", le(sid)["etapes"][0]["message"] == "un corrigé" and cases_de(sid) == (["c1"], ["t1"]) and etat(sid)["etat"] == "pareil")
L_.insert(1, M.etape("neuve", 0, ["7"]))                        # une étape glissée juste après : les lignes sont maintenant sous elle
relit(); relit()
ok("… et sous une étape glissée là-bas juste avant elles aussi", [cases_de(sid, n) for n in (0, 1)] == [([], []), (["c1"], ["t1"])] and etat(sid)["etat"] == "pareil")


def cases_au_hasard(n):
    """Un seul geste là-bas entre deux lectures (réécrire, ajouter, retirer) : toutes les autres lignes gardent leur case, l'ordre est celui de MyPuls."""
    for g in range(n):
        r = random.Random(g)
        avant = [f"ligne {k} {r.random()}" for k in range(r.randint(1, 8))]
        chaud, la, k, geste = r.randint(0, len(avant)), list(avant), r.randrange(len(avant)), r.randrange(3)
        if geste == 0:
            la[k] = f"réécrite {r.random()}"
        elif geste == 1:
            la.insert(r.randint(0, len(la)), f"ajoutée {r.random()}")
        else:
            del la[k]
        out = ss._chauffe_suit(avant[:chaud], avant, la)
        bouge = [x for x in avant if x in la and (x in avant[:chaud]) != (x in out)]
        if out != la[:len(out)] or bouge or (geste == 0 and (la[k] in out) != (k < chaud)) or ss._chauffe(out, la) != out:
            return g, avant, chaud, la, out
    return None


ok("de 3 000 retouches au hasard sur MyPuls : aucune autre ligne ne change de case, et l'ordre est le sien", cases_au_hasard(3000) is None)
# la version envoyée, gardée sous un brouillon, porte ses cases aussi : une ligne ajoutée alors dit la bonne
ok("la version mise de côté pour l'envoi garde les cases", smp.extrait(le(sid))["etapes"][1]["chauffe"] == le(sid)["etapes"][1]["chauffe"] == ["c1"])
# un long script (5 chauffes après chacune de ses 13 premières étapes) : la 13e refaite là-bas garde les siennes aussi
zero(creer=True)
sid = fiche("56. LONG · ONLYCHAT", [(f"message {n}", 9, [str(n)], [f"chaud {n} {k}" for k in range(5)] + [f"suite {n}"]) for n in range(1, 14)] + [("fini", 9, ["14"])])
edite(sid, lambda s: [e.update(chauffe=e["entre"][:5]) for e in s["etapes"]])
envoie(sid)
L_ = M.scripts[copie(sid)]["steps"]
L_[next(k for k, e in enumerate(L_) if e["text"] == "message 13")] = M.etape("message 13 corrigé", 9, ["13"])
relit(); relit()
ok("étape refaite là-bas dans un long script : ses chauffes sont reconnues aussi (les 65, pas les 60 premières)",
   le(sid)["etapes"][12]["message"] == "message 13 corrigé" and cases_de(sid, 12) == ([f"chaud 13 {k}" for k in range(5)], ["suite 13"]))
zero()
i, sid = lie()

# --- une ligne écrite après la dernière étape : pour MyPuls, c'est « la fin »
edite(sid, lambda s: (s["etapes"][-1].update(entre=["dernière"]), s.update(fin=["fin"])))
envoie(sid)
M.scripts[i]["steps"] = [e for e in M.scripts[i]["steps"] if e["text"] != "dernière"]
relit()
envoie(sid)
ok("… retirée là-bas, elle part d'ici et ne revient pas", "dernière" not in [x[0] for x in M.flat(i)] and M.flat(i) == attendu(sid) and M.flat(i)[-1][0] == "fin")

# --- lignes bleues en double, et « à replacer »
zero()
i, sid = lie(etapes=[("ok", 0, []), ("un", 0, ["1"]), ("ok", 0, []), ("deux", 5, ["2"]), ("ok", 0, [])])
ids = [e["id"] for e in M.scripts[i]["steps"]]
edite(sid, lambda s: s["etapes"][0].update(entre=[]))
envoie(sid)
ok("la même ligne bleue trois fois, retirée à une place : c'est celle de cette place qui part, sans rien déplacer",
   [e["id"] for e in M.scripts[i]["steps"]] == [ids[0], ids[1], ids[3], ids[4]] and "reorder_script_steps" not in [o for o, _ in M.ecritures()])
d = ss.lire("emma")
d["scripts"][sid].update(orphelins=["ok"], fin=[])
d["scripts"][sid]["v"] += 1
ss._ecrire("emma", d)
M.appels.clear()
porte(sid)
ok("une ligne rangée dans « à replacer » reste telle quelle là-bas", not M.ecritures() and etat(sid)["etat"] == "pareil" and M.flat(i)[-1][0] == "ok")

# --- ne part pas : description, remise, rythme, message d'avant
zero()
i, sid = lie()
edite(sid, lambda s: (s.update(description="pour l'IA"), s["etapes"][1].update(avant="attends", promo=True, prix_promo=5, rythme="few")))
envoie(sid)
ok("description, remise, rythme, message d'avant : rien n'est écrit chez MyPuls", not M.ecritures() and etat(sid)["etat"] == "pareil")

# --- (1) seulement un script relié ET marqué, le nom relu juste avant
zero()
i, sid = lie()
voisin = M.pose("50. NUIT", [("à eux", 7, ["1"])])
avant = copy.deepcopy(M.scripts[voisin])
edite(sid, lambda s: s["etapes"][0].update(message="un bis"))
M.scripts[i]["name"] = "50. NUIT (plus à nous)"
porte(sid)
ok("le titre a perdu la marque là-bas depuis la lecture : rien n'est écrit", not M.ecritures() and M.flat(i)[1][0] == "un" and etat(sid)["etat"] != "pareil")
d = ss.lire("emma")
d["scripts"][sid]["mp"]["base"]["nom"] = M.scripts[i]["name"]
d["scripts"][sid]["porte"].pop("genre", None)
ss._ecrire("emma", d)
porte(sid)
ok("… même quand le site connaît déjà ce titre sans marque : refusé, et dit", not M.ecritures() and etat(sid)["etat"] == "refus" and "ONLYCHAT" in etat(sid)["raison"])
ok("un script au nom proche, sans la marque : jamais touché", M.scripts[voisin] == avant and not M.fautes)
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="un bis"))
d = ss.lire("emma")
d["scripts"][sid]["prive"] = True
ss._ecrire("emma", d)
porte(sid)
d["scripts"][sid].update(prive=False, nom="50. NUIT")
ss._ecrire("emma", d)
porte(sid)
smp.reglage("emma", True)
relit()
ok("gardé sur le site, ou sans ONLYCHAT dans son titre ici : ne part jamais", not M.ecritures())
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="x" * 501))
porte(sid)                                      # refusé : la demande attend que la cause disparaisse
d = ss.lire("emma")
d["scripts"][sid].update(prive=True, v=99)
d["scripts"][sid]["etapes"][0]["message"] = "court"
ss._ecrire("emma", d)
relit()
ok("… même quand la demande attendait déjà", not M.ecritures() and M.flat(i)[1][0] == "un")

# --- (3) changé là-bas depuis la dernière version connue
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="écrit ici"))
M.scripts[i]["steps"][3]["text"] = "deux, écrit là-bas"      # (ni la date ni les totaux de la liste n'en bougent)
envoie(sid)
ok("les deux ont changé : rien n'est écrit", not M.ecritures() and M.flat(i)[1][0] == "un" and etat(sid)["etat"] == "a_porter" and "changé sur MyPuls" in etat(sid)["raison"])
relit(entier=False)
ok("… et la relecture propose les deux versions, sans attendre dix minutes", etat(sid)["etat"] == "conflit" and not M.ecritures())
muet(ss.agir, "emma", "garder_mp", sid, "site")
muet(smp.passage, "emma")
ok("« garder celle du site » : elle part", M.flat(i) == attendu(sid) and M.flat(i)[1][0] == "écrit ici" and etat(sid)["etat"] == "pareil")
M.scripts[i]["steps"][3]["price"] = 21
M.appels.clear()
relit()
ok("changé là-bas seulement : le site suit, n'écrit rien", le(sid)["etapes"][1]["prix"] == 21 and not M.ecritures())
edite(sid, lambda s: s["etapes"][1].update(prix=9.86))
envoie(sid)
M.scripts[i]["steps"][3]["text"] = "deux, retouché là-bas"
relit()
ok("le site suit un texte changé là-bas et garde ses centimes", (le(sid)["etapes"][1]["message"], le(sid)["etapes"][1]["prix"]) == ("deux, retouché là-bas", 9.86) and M.flat(i)[3][1] == 10)

# --- (9) les refus, avant d'écrire quoi que ce soit
for nom, faire, mot in (
        ("sans média", lambda s: s["etapes"][0].update(medias=[]), "Étape 1 : sans média."),
        ("payante sans média", lambda s: s["etapes"][1].update(medias=[]), "Étape 2 : payante, mais sans média."),
        ("sans message", lambda s: s["etapes"][1].update(message=" "), "Étape 2 : sans message."),
        ("trop long avec un média", lambda s: s["etapes"][0].update(message="x" * 501), "Étape 1 : 501 caractères, MyPuls en prend 500"),
        ("ligne bleue trop longue", lambda s: s["etapes"][0].update(entre=["x" * 1501]), "après l’étape 1 : 1501 caractères, MyPuls en prend 1500"),
        ("trop de médias", lambda s: s["etapes"][0].update(medias=[{"src": "mym", "id": str(k)} for k in range(100, 151)]), "Étape 1 : 51 médias"),
        ("nom trop long", lambda s: s.update(nom="50. " + "N" * 160 + " · ONLYCHAT"), "caractères, MyPuls en prend 160")):
    zero()
    i, sid = lie()
    edite(sid, lambda s: (faire(s), s["fin"].append("neuf")))
    porte(sid)
    e = etat(sid)
    ok(f"refus « {nom} » : dit avec son étape, rien n'est écrit", e["etat"] == "refus" and mot in e["raison"] and not M.ecritures())
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="x" * 501))
porte(sid)
edite(sid, lambda s: s["etapes"][0].update(message="court"))
relit()
ok("la cause du refus a disparu, la version corrigée est gardée ici seulement : elle attend d'être envoyée", M.flat(i)[1][0] == "un" and etat(sid)["etat"] == "brouillon")
porte(sid)
ok("… envoyée, elle part", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")
edite(sid, lambda s: s["fin"].append("neuf"))
M.scripts[i]["steps"][0]["branch_id"] = 4
M.appels.clear()
porte(sid)
ok("un script à branches : refusé, dit", not M.ecritures() and etat(sid)["etat"] == "refus" and "branches" in etat(sid)["raison"])
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
M.pannes = [lambda o, a: {"erreur": "The text is invalid. https://x.y/z?sig=1"} if o == "add_script_step" else None]
porte(sid)
e = etat(sid)
ok("un refus de MyPuls en route : dit en clair, sans adresse", e["etat"] == "refus" and "The text is invalid" in e["raison"] and "sig=1" not in e["raison"] and "« Après le script · neuf »" in e["raison"])
n = len(M.appels)
relit()
ok("… et pas redemandé à chaque relecture", not [1 for o, _ in M.appels[n:] if o == "add_script_step"])
H.sleep(700)
relit()
ok("… mais plus tard, si", M.flat(i) == attendu(sid))

# --- (10) OnlyChat refuse : rien ne part nulle part ; MyPuls refuse : OnlyChat l'a quand même
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="écrit ici"))
F.panne = True
r = envoie(sid)
ok("OnlyChat refuse : rien n'est écrit chez MyPuls non plus", "refuse" in r and not M.ecritures() and etat(sid)["etat"] == "brouillon")
F.panne = False
edite(sid, lambda s: s["etapes"][0].update(message="x" * 600))
r = envoie(sid)
ok("MyPuls refuse : OnlyChat l'a pris quand même", r.get("envoye") and etat(sid)["etat"] == "refus" and [x["steps"][0]["message"] for x in F.scripts.values()] == ["x" * 600])

# --- (11) la création : éteinte par défaut, réponse perdue, plusieurs, déjà rempli
zero()
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
envoie(sid)
ok("réglage éteint (par défaut) : rien n'est créé, et c'est dit", not M.scripts and etat(sid)["etat"] == "sans_copie" and smp.reglage("emma")["creer"] is False)
r = muet(ss.agir, "emma", "reglage_mypuls", "", True)
ok("le réglage allumé : le script prêt et déjà envoyé part de lui-même", r["mypuls"]["creer"] is True and M.flat(copie(sid)) == attendu(sid))
autre = fiche("51. PAS ENVOYE · ONLYCHAT", TROIS)
relit()
ok("… pas celui qui n'a jamais été envoyé à OnlyChat", len(M.scripts) == 1 and etat(autre)["etat"] == "sans_copie")
smp.reglage("emma", True)
(TMP / "_mypuls.json").write_text("{cassé")
ok("le fichier du réglage abîmé : la création est coupée, pas rallumée par la copie de secours", smp.reglage("emma")["creer"] is False)
for quand in ("perdue-avant", "perdue-apres"):
    zero(creer=True)
    sid = fiche("50. NUIT · ONLYCHAT", TROIS)
    M.pannes = [lambda o, a: quand if o == "create_script" else None]
    envoie(sid)
    for _ in range(4):
        relit()
    ok(f"réponse de création perdue ({quand}) : un seul script, rempli, éteint", len(M.scripts) == 1 and M.flat(copie(sid)) == attendu(sid)
       and not any(x["active"] for x in M.scripts.values()) and not M.fautes and len(ss.lire("emma")["scripts"]) == 1)
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
_reessais, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [lambda o, a: "perdue-avant" if o == "create_script" else None]
envoie(sid)
relit()
ok("réponse perdue, rien dans la liste : pas recréé tout de suite", not M.scripts and etat(sid)["etat"] == "en_cours" and "réponse perdue" in etat(sid)["raison"])
H.sleep(200)
relit()
ok("… recréé après le délai et une nouvelle liste", len(M.scripts) == 1 and M.flat(copie(sid)) == attendu(sid))
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.pannes = [lambda o, a: "perdue-apres" if o == "create_script" else None]
envoie(sid)
M.pose("50. NUIT · ONLYCHAT", [])
H.sleep(200)
relit()
ok("plusieurs scripts vides de ce nom : le site ne choisit pas, et le dit", etat(sid)["etat"] == "refus" and "2 scripts" in etat(sid)["raison"]
   and not [1 for x in M.scripts.values() if x["steps"]] and not (le(sid).get("mp")) and len(ss.lire("emma")["scripts"]) == 1)
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.pannes = [lambda o, a: "perdue-avant" if o == "create_script" else None]
envoie(sid)
j = M.pose("50. NUIT · ONLYCHAT", [("à quelqu'un d'autre", 3, ["7"])])
relit(); relit()
ok("un script de ce nom, mais rempli : ce n'est pas celui qu'on a créé, rien n'y est écrit ; il est relié, les deux versions attendent",
   M.flat(j) == [("à quelqu'un d'autre", 3, ["7"])] and etat(sid)["etat"] == "conflit" and len(ss.lire("emma")["scripts"]) == 1)
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.pannes = [lambda o, a: "perdue-avant" if o == "create_script" else None]
envoie(sid)
j = M.pose("50. NUIT · ONLYCHAT", [("à quelqu'un d'autre", 3, ["7"])], True)
relit(); relit()
ok("… et s'il est allumé, il le reste : il n'est pas à nous", M.scripts[j]["active"] and not [1 for o, _ in M.ecritures() if o != "create_script"])
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.autre = lambda faux, k: [x.update(name="à moi") for x in faux.scripts.values()]
envoie(sid)
ok("créé, puis renommé par quelqu'un avant d'être éteint : plus rien n'y est écrit, et c'est dit", [o for o, _ in M.ecritures()] == ["create_script"]
   and not M.fautes and etat(sid)["etat"] == "refus" and "Éteins-le là-bas" in etat(sid)["raison"])
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.pannes = [f := lambda o, a: {"erreur": "refusé"} if o == "update_script" and "active" in a else None]
f.reste = True
envoie(sid)
ok("impossible de l'éteindre : aucune étape n'est ajoutée, et c'est dit", list(M.scripts.values())[0]["steps"] == [] and etat(sid)["etat"] == "en_cours" and "éteint" in etat(sid)["raison"])
M.pannes = []
relit()
ok("… éteint puis rempli plus tard", M.flat(copie(sid)) == attendu(sid) and not list(M.scripts.values())[0]["active"] and not M.fautes)
smp.REESSAIS = _reessais
zero(creer=True)
j = M.pose("50. NUIT", [("un", 0, ["1"])])
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
d = ss.lire("emma")
d["scripts"][sid]["mypuls"] = str(j)            # venu de « Tout importer », puis marqué ici seulement
ss._ecrire("emma", d)
envoie(sid)
relit()
ok("l'original est là-bas sans la marque : pas touché, pas de deuxième copie, et c'est dit", len(M.scripts) == 1 and not M.ecritures() and etat(sid)["etat"] == "refus")
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
M.pannes = [f := lambda o, a: {"steps": M.scripts[i]["steps"], "script": {"name": M.scripts[i]["name"]}} if o == "get_script" else None]
f.reste = True
porte(sid)
ok("MyPuls ne dit pas si le script est allumé : rien n'est écrit", not M.ecritures() and etat(sid)["etat"] == "a_porter" and "interrupteur" in etat(sid)["raison"])
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS + [("quatre", 0, [])])
envoie(sid)
ok("pas prêt : pas même créé vide", not M.scripts and etat(sid)["etat"] == "refus" and "Étape 4" in etat(sid)["raison"])

# --- (12) le lien par le nom
zero()
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
envoie(sid)
j = M.pose("50. NUIT · ONLYCHAT", [("un", 0, ["1"]), ("tu aimes ?", 0, []), ("deux", 10, ["2", "3"]), ("et ça ?", 0, []), ("alors ?", 0, []), ("trois", 15, ["4"]), ("ajouté là-bas", 0, [])])
for _ in range(3):
    relit()
x = ss.lire("emma")["scripts"]
ok("le même script des deux côtés, sans lien : relié, pas de deuxième fiche ; la ligne bleue de là-bas arrive à sa place",
   len(x) == 1 and le(sid)["mp"]["id"] == str(j) and le(sid)["fin"] == ["ajouté là-bas"] and le(sid)["etapes"][1]["entre"] == ["et ça ?", "alors ?"]
   and etat(sid)["etat"] == "pareil" and not M.ecritures())
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
j = M.pose("50. NUIT · ONLYCHAT", [("autre texte", 0, ["1"])])
envoie(sid)
ok("déjà là-bas avec la marque : pas de deuxième copie", len(M.scripts) == 1 and not M.ecritures())
relit()
ok("… relié, deux contenus : le choix est proposé, rien n'est écrasé", len(ss.lire("emma")["scripts"]) == 1 and etat(sid)["etat"] == "conflit" and M.flat(j)[0][0] == "autre texte" and le(sid)["etapes"][0]["message"] == "un")
zero()
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
for t in ("un", "deux"):
    M.pose("50. NUIT · ONLYCHAT", [(t, 0, ["1"])])
relit()
ok("deux scripts de ce nom là-bas : pas de lien au hasard", not le(sid).get("mp"))

# --- (15) allumé : rien sans confirmer
zero()
i, sid = lie()
M.scripts[i]["active"] = True
edite(sid, lambda s: s["etapes"][0].update(message="écrit ici"))
envoie(sid)
relit()
ok("allumé là-bas : rien ne part, et c'est dit", not M.ecritures() and etat(sid)["etat"] == "allume")
r = porte(sid, essai=True)
ok("la fenêtre des différences : MyPuls avant, le site après", r["changes"] == [{"ou": 1, "quoi": "message", "avant": "un", "apres": "écrit ici"}] and not M.ecritures())
M.confirmes.add(i)
porte(sid, confirme=True, v=r["v"])
ok("confirmé : porté, et il reste allumé (son interrupteur n'est jamais touché)", M.flat(i) == attendu(sid) and M.scripts[i]["active"] is True and not any("active" in a for _, a in M.ecritures()))
edite(sid, lambda s: s["etapes"][0].update(message="encore"))
envoie(sid)
ok("la confirmation ne vaut que pour cette fois", M.flat(i)[1][0] == "écrit ici" and etat(sid)["etat"] == "allume")
M.appels.clear()
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = ["perdue-avant"]                     # confirmé, MyPuls muet ; puis la fiche change
porte(sid, confirme=True, v=le(sid)["v"])
edite(sid, lambda s: s["etapes"][0].update(message="jamais montré"))
relit(); relit()
smp.REESSAIS = _r
ok("… et que pour la version qu'il a vue : c'est elle qui finit de partir, pas celle gardée ici ensuite", M.flat(i)[1][0] == "encore" and etat(sid)["etat"] == "brouillon")

# --- (8) les médias choisis chez OnlyChat
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(medias=[{"src": "oc", "id": "oc5"}, {"src": "mym", "id": "6"}]))
porte(sid)
ok("un média d'OnlyChat part avec son numéro MyPuls", M.flat(i)[1][2] == ["5", "6"] and etat(sid)["etat"] == "pareil")
zero(paires={})
M.dossiers = {"900": ("50. NUIT", ["70", "71", "72"]), "901": ("AUTRE", ["80"])}
F.dossiers = {"dA": ("50. NUIT", ["x70", "x71", "x72"]), "dB": ("AUTRE", ["x80", "x81"])}
i, sid = lie(etapes=[("un", 0, ["70"])])
edite(sid, lambda s: s["etapes"][0].update(medias=[{"src": "oc", "id": "x72"}]))
d = ss.lire("emma")
d.update(paires={}, apparies={})                # (l'envoi de lie() les avait déjà trouvées)
ss._ecrire("emma", d)
porte(sid)
ok("sans paire connue : retrouvé par sa place dans le dossier du même nom", M.flat(i)[0][2] == ["72"] and etat(sid)["etat"] == "pareil")
M.appels.clear()
edite(sid, lambda s: s["etapes"].append({**ss._etape("deux", 0), "cle": "", "medias": [{"src": "oc", "id": "x80"}]}))
porte(sid)
ok("pas le même nombre des deux côtés : refusé en disant l'étape, rien n'est écrit", not M.ecritures() and etat(sid)["etat"] == "refus" and "Étape 2 : média choisi chez OnlyChat" in etat(sid)["raison"])
M.dossiers["901"], M.dossiers["902"] = ("AUTRE", ["80", "81"]), ("AUTRE", ["90", "91"])
edite(sid, lambda s: s.update(fin=["x"]))
porte(sid)
ok("deux dossiers de ce nom : le site ne choisit pas", not M.ecritures() and "Étape 2" in etat(sid)["raison"])
# (31/12/2026 : 7 photos du DÉCEMBRE d'Emma, choisies chez OnlyChat ; 5 étapes ne partaient pas)
zero(paires={})
M.dossiers, F.dossiers = {"900": ("50. NUIT", ["70", "71", "72"])}, {"dA": ("50. NUIT", ["x70", "x72", "x71"])}
_liste, _image = M.f_list_media, ss._empreinte
M.f_list_media = lambda a: {**_liste(a), "media": [{**x, "posted_at": "2026-12-19T21:00:01+01:00"} if x["id"] > 70 else x for x in _liste(a)["media"]]}
ss._empreinte = lambda m, src, k: [float(k[-1])] * 4
i, sid = lie(etapes=[("un", 0, ["70"])])
edite(sid, lambda s: s["etapes"][0].update(medias=[{"src": "oc", "id": "x72"}, {"src": "oc", "id": "x71"}]))
porte(sid)
ok("des photos déposées à la même seconde, rangées autrement chez OnlyChat : leur image dit laquelle est laquelle", M.flat(i)[0][2] == ["72", "71"] and etat(sid)["etat"] == "pareil")
ss._empreinte = _image

# --- une étape que le site n'a jamais eue ne part pas sans confirmer
zero(creer=True)
i = M.pose("50. NUIT · ONLYCHAT", [("un", 0, ["1"]), ("ajoutée là-bas", 20, ["8"])])
s0 = {**ss._vide("50. NUIT"), "mypuls": str(i), "v": 3, "touche": 1, "etapes": [ss._etape("un, travaillé ici", 0, ["1"])]}
d = ss.lire("emma")
d["scripts"][s0["cle"]] = s0
ss._ecrire("emma", d)
relit()
edite(s0["cle"], lambda s: s["fin"].append("neuf"))
M.appels.clear()
porte(s0["cle"])
ok("une étape de MyPuls jamais venue ici : pas retirée, et c'est dit", ("ajoutée là-bas", 20, ["8"]) in M.flat(i) and etat(s0["cle"])["etat"] == "refus" and "jamais eue" in etat(s0["cle"])["raison"] and not M.ecritures())
porte(s0["cle"], confirme=True, v=le(s0["cle"])["v"])
ok("… confirmé : retirée", M.flat(i) == attendu(s0["cle"]))

# --- (13) une coupure n'importe où, puis un redémarrage : rien en double, rien en moins
def coupe_partout(prepare, titre, lus=1):
    n = rates = 0
    while True:
        sid = prepare()
        FIL.reste = n
        try:
            muet(ss.envoyer, "emma", sid, le(sid)["v"], False)
            FIL.reste = None
            break
        except Coupure:
            pass
        except (ss.Refus, oc.Erreur):
            pass
        redemarre()
        smp.ACTIF = False
        muet(smp.demarrer)
        for _ in range(4):
            relit()
        if not envoie(sid).get("envoye"):
            envoie(sid)
        relit()
        m = [x for x in M.scripts.values() if ss.marque(x["name"])]
        bon = len(m) == 1 and M.flat(m[0]["id"]) == attendu(sid) and not m[0]["active"] and not M.fautes and etat(sid)["etat"] == "pareil" and len(ss.lire("emma")["scripts"]) == 1
        if not bon:
            rates += 1
            print("   coupure", n, etat(sid), M.fautes, [M.flat(x["id"]) for x in m])
        n += 1
    ok(f"{titre} : coupé à chacun des {n} instants, le travail se finit sans rien doubler ni perdre", n > 20 and not rates)


def neuf_():
    zero(creer=True)
    return fiche("50. NUIT · ONLYCHAT", TROIS[:2], ["coucou"], ["merci"])


def modif_():
    zero()
    sid = lie()[1]
    edite(sid, lambda s: (s["etapes"].reverse(), s["etapes"].insert(1, {**ss._etape("un", 0, ["9"], ["tu aimes ?"]), "cle": ""}), s["fin"].append("bisous"), s["debut"].clear()))
    return sid


coupe_partout(neuf_, "création")
coupe_partout(modif_, "modification")
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
M.pannes = ["debit"] * 11
t = H.t
_r, smp.REESSAIS = smp.REESSAIS, 0
porte(sid)
smp.REESSAIS = _r
ok("débit limité : attendu en fond, plusieurs minutes, puis porté", M.flat(i) == attendu(sid) and H.t - t > 200)
for quand in ("perdue-avant", "perdue-apres"):
    zero()
    i, sid = lie()
    edite(sid, lambda s: s["fin"].append("bisous"))
    M.pannes = [lambda o, a: quand if o == "add_script_step" else None]
    porte(sid)
    ok(f"réponse d'un ajout perdue ({quand}) : la ligne y est une fois, pas deux ni zéro", [x[0] for x in M.flat(i)].count("bisous") == 2 and M.flat(i) == attendu(sid))
zero()
i, sid = lie()
edite(sid, lambda s: (s["etapes"][0].update(message="écrit ici"), s["fin"].append("neuf")))


def un_autre(faux, k):
    faux.autre = None
    faux.scripts[k]["steps"][3]["price"] = 33


M.autre = un_autre
porte(sid)
ok("quelqu'un change un prix entre deux écritures : le site s'arrête là, et le dit", M.flat(i)[3][1] == 33 and len(M.ecritures()) == 1 and etat(sid)["etat"] != "pareil" and "quelqu'un" in etat(sid)["raison"])
relit()
ok("… puis propose les deux versions ; son prix est toujours là", etat(sid)["etat"] == "conflit" and M.flat(i)[3][1] == 33)
zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))


def coupe_le_texte(faux, k):
    faux.scripts[k]["steps"][-1]["text"] = "neu"


M.autre = coupe_le_texte
porte(sid)
for _ in range(5):
    relit()
ok("MyPuls garde autre chose que demandé : dit, et pas renvoyé sans fin", len(M.ecritures()) == 1 and le(sid)["porte"]["genre"] == "arret")
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
M.pannes = [f := lambda o, a: {"ok": True} if o == "add_script_step" else None]
f.reste = True
porte(sid)
ok("MyPuls dit oui et ne fait rien : trois essais, puis dit", len(M.ecritures()) == 3 and etat(sid)["etat"] == "refus" and "rien n’a changé" in etat(sid)["raison"])
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [f := lambda o, a: "perdue-avant" if o == "get_script" and M.ecritures() else None]
f.reste = True
porte(sid)
M.pannes, vivant = [], M.scripts.pop(i)
ok("écriture en route, MyPuls muet : en cours, avec la raison", etat(sid)["etat"] == "en_cours" and "ne répond pas" in etat(sid)["raison"])
M.pose("autre", [])
relit()
ok("… et le script effacé là-bas entre-temps : dit effacé, pas « en cours » pour toujours, et jamais recréé", etat(sid)["etat"] == "absent" and len(M.scripts) == 1)
smp.REESSAIS = _r

# --- (14) la relecture ne défait pas une écriture en cours ou plus récente qu'elle
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="écrit ici"))
t0 = H.time()
tous = M.f_list_scripts({})["scripts"]
vieux = M.f_get_script({"script_id": i})
porte(sid)
muet(ss._ranger_mypuls, "emma", tous, [(tous[0], vieux)], depuis=t0)
ok("une lecture commencée avant l'écriture ne la défait pas", le(sid)["etapes"][0]["message"] == "écrit ici" and etat(sid)["etat"] == "pareil")
vu = []


def pendant(faux, k):
    faux.autre = None
    with contextlib.redirect_stdout(io.StringIO()):
        ss._lire_mypuls(dict(MODEL), True)      # la relecture périodique tombe au milieu
    vu.append(etat(sid)["etat"])
    edite(sid, lambda s: s["fin"].append("ajouté pendant l'écriture"))


edite(sid, lambda s: (s["etapes"][0].update(message="deuxième"), s["fin"].append("neuf")))
M.autre = pendant
porte(sid)
ok("une relecture au milieu de l'écriture ne touche pas ce script ; la version envoyée finit de partir, pas celle gardée ici pendant ce temps",
   vu == ["en_cours"] and [x[0] for x in M.flat(i)] == ["salut toi", "deuxième", "tu aimes ?", "deux", "bisous", "neuf"] and etat(sid)["etat"] == "brouillon")
edite(sid, lambda s: s["etapes"][0].update(message="troisième"))
M.autre = lambda faux, k: (setattr(faux, "autre", None), edite(sid, lambda s: s["fin"].append("envoyé pendant l'écriture")), porte(sid))
porte(sid)
ok("… envoyée pendant l'écriture, elle fait un tour de plus", M.flat(i) == attendu(sid) and M.flat(i)[-1][0] == "envoyé pendant l'écriture" and etat(sid)["etat"] == "pareil")
zero(creer=True)
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
M.autre = lambda faux, k: (setattr(faux, "autre", None), muet(ss._lire_mypuls, dict(MODEL), True))
envoie(sid)
ok("… ni au milieu d'une création : pas de deuxième fiche", len(ss.lire("emma")["scripts"]) == 1 and M.flat(copie(sid)) == attendu(sid) and len(M.scripts) == 1)

# --- le reste : la copie d'une fiche, l'écran, une copie du projet
r = muet(ss.agir, "emma", "copier", sid)
ok("la copie d'une fiche ne suit ni le script de MyPuls ni sa demande", not {"mp", "mypuls", "porte"} & set(le(r["cle"])))
ok("copie MyPuls effacée là-bas : dite, pas refaite toute seule", (M.scripts.clear(), M.pose("x", []), relit(), relit(), envoie(sid))[0] is None and etat(sid)["etat"] == "absent" and len(M.scripts) == 1)
zero()
i, sid = lie()
smp.reglage("emma", False)
smp.ACTIF = False
edite(sid, lambda s: s["fin"].append("neuf"))
envoie(sid)
relit()
ok("hors du serveur (une copie du projet) : rien n'est écrit chez MyPuls, rien n'est mis en file", not M.ecritures() and "demande" not in (le(sid).get("porte") or {}))
d = ss.lire("emma")
d["scripts"][sid].setdefault("porte", {})["demande"] = 1        # un data/ recopié du serveur, demande comprise
ss._ecrire("emma", d)
relit()
ok("… même si le data/ recopié portait une demande", not M.ecritures())
smp.ACTIF = True
ss.models, ss._createurs, ss.photo, ss.remplir, _m = (lambda cs=None: [dict(MODEL)]), (lambda f=False: []), (lambda c: None), (lambda m: {}), ss.models
e = muet(ss.etat, "emma", True)
ok("l'écran reçoit l'état de chaque copie et le réglage de la model", {"etat", "raison", "le"} <= set(e["scripts"][0]["porte"]) and e["mypuls"] == {"creer": False, "ici": True})
ss.models = _m

# --- `attend` : son tour vient tout seul, l'écran ne propose pas de l'envoyer
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="écrit ici"))
vus_ = [etat(sid)["attend"]]
_sur_place, smp._lancer = smp._lancer, lambda f, nom: None       # (le fil n'a pas encore commencé)
porte(sid)
vus_.append(etat(sid)["attend"])
smp._lancer = _sur_place
redemarre()
relit()
vus_.append((etat(sid)["attend"], etat(sid)["etat"]))
ok("changé ici : personne ne l'attend ; demandé : son tour vient ; porté : plus rien", vus_ == [False, True, (False, "pareil")])
zero()
sid = fiche("50. NUIT · ONLYCHAT", TROIS)
envoie(sid)
vus_ = [etat(sid)["attend"]]
smp._lancer = lambda f, nom: None
smp.reglage("emma", True)
vus_.append(etat(sid)["attend"])
smp.ACTIF = False
vus_.append(etat(sid)["attend"])
smp.ACTIF = True
d = ss.lire("emma")
d["scripts"][sid].setdefault("porte", {})["genre"] = "arret"
ss._ecrire("emma", d)
vus_.append(etat(sid)["attend"])
smp._lancer = _sur_place
ok("… sans rien demander quand la copie est allumée pour la model, sauf sur une copie du projet ou après un arrêt", vus_ == [False, True, False, False])

# --- en fond : la page répond pendant que MyPuls est lent
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
passe, _l, smp._lancer = threading.Event(), smp._lancer, lambda f, nom: threading.Thread(target=f, daemon=True, name=nom).start()
M.pannes = [f := lambda o, a: passe.wait(20) and None]
f.reste = True
avec_ = envoie(sid)
ok("la page répond sans attendre MyPuls", avec_.get("envoye") and not M.ecritures() and etat(sid)["etat"] == "en_cours")
edite(sid, lambda s: s["fin"].append("neuf 2"))
envoie(sid)                                     # une deuxième demande pendant la première : le même fil
fils = [x for x in threading.enumerate() if x.name == "scripts-mypuls-emma"]
passe.set()
for x in fils:
    x.join(20)
ok("un seul fil par model, et la deuxième demande n'est pas perdue", len(fils) == 1 and M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil" and not smp._FILS)
smp._lancer = _l

# =============================================================== la relecture du moteur (31/12/2026) ====
NUIT = "50. NUIT · ONLYCHAT"

# --- la fiche effacée du site pendant la création : MyPuls garderait un script ALLUMÉ, sans un mot
for quand in (None, "perdue-apres"):
    zero(creer=True)
    sid, dit_ = fiche(NUIT, TROIS), []
    M.pannes = [lambda o, a: quand if o == "create_script" else None]

    def efface(faux, k):
        try:
            ss._agir_ici("emma", "corbeille", sid, None)
        except ss.Refus as e:
            dit_.append(str(e))
    M.autre = lambda faux, k: (setattr(faux, "autre", None), efface(faux, k))
    porte(sid)                                  # (pas sur OnlyChat : rien d'autre ne retient la fiche)
    ok(f"en pleine création, la corbeille refuse et le dit ({quand or 'réponse reçue'}) ; le script finit rempli et éteint", len(dit_) == 1 and "en train de créer" in dit_[0]
       and [x["active"] for x in M.scripts.values()] == [False] and M.flat(copie(sid)) == attendu(sid))
for perdue in (False, True):
    zero(creer=True)
    sid = fiche(NUIT, TROIS)

    def disparait(faux, k):
        faux.autre = None
        d = ss.lire("emma")
        del d["scripts"][sid]
        ss._ecrire("emma", d)
    M.autre = disparait
    M.pannes = [lambda o, a: "perdue-avant" if perdue and o == "update_script" else None]
    envoie(sid)
    ok(f"la fiche disparue quand même : le script tout juste créé est éteint, et c'est dit{' (malgré une réponse perdue)' if perdue else ''}",
       [(x["active"], x["steps"]) for x in M.scripts.values()] == [(False, [])] and "a disparu du site" in muet.dit and "ALLUMÉ" not in muet.dit and not M.fautes)
zero(creer=True)
sid = fiche(NUIT, TROIS)
M.autre = lambda faux, k: (disparait(faux, k), faux.scripts[max(faux.scripts)]["steps"].append(faux.etape("à eux")))
envoie(sid)
ok("… pas si quelqu'un l'a déjà rempli : il est à lui, et le journal dit qu'il est allumé", [x["active"] for x in M.scripts.values()] == [True] and "ALLUMÉ" in muet.dit)


# --- le lien par le nom ne mélange pas les lignes bleues de MyPuls
def melange(etapes, la, nego=(), ou=0, **k):
    """La fiche déjà envoyée à OnlyChat, puis le même script vu chez MyPuls, création allumée, aucun clic."""
    zero()
    sid = fiche(NUIT, etapes, **k)
    d = ss.lire("emma")
    d["scripts"][sid]["etapes"][ou]["nego"] = list(nego)
    ss._ecrire("emma", d)
    envoie(sid)
    i = M.pose(NUIT, la)
    smp.reglage("emma", True)
    M.appels.clear()
    for _ in range(3):
        relit()
    return i, sid


i, sid = melange([("un", 10, ["1"], ["b"]), ("deux", 10, ["2"])], [("un", 10, ["1"]), ("a", 0, []), ("b", 0, []), ("deux", 10, ["2"])])
ok("relié par le nom, MyPuls a une ligne de plus AVANT une commune : elle vient à sa place, MyPuls n'est pas réécrit",
   le(sid)["etapes"][0]["entre"] == ["a", "b"] and not M.ecritures() and etat(sid)["etat"] == "pareil" and len(ss.lire("emma")["scripts"]) == 1)
i, sid = melange([("un", 10, ["1"], ["transition"]), ("deux", 10, ["2"])], [("un", 10, ["1"]), ("nego 1", 0, []), ("transition", 0, []), ("deux", 10, ["2"])], ["nego 1", "nego d'ici"])
ok("… une négociation que MyPuls porte en ligne bleue : ni en double ici, ni retirée là-bas, et toujours une négociation ; celle qu'il n'a pas y est ajoutée à sa place",
   (le(sid)["etapes"][0]["nego"], le(sid)["etapes"][0]["entre"]) == (["nego 1", "nego d'ici"], ["transition"]) and [o for o, _ in M.ecritures()] == ["add_script_step"]
   and M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")
i, sid = melange([("un", 10, ["1"]), ("deux", 10, ["2"])], [("ici", 0, []), ("là", 0, []), ("un", 10, ["1"]), ("deux", 10, ["2"]), ("nego 2", 0, []), ("fin", 0, [])], ["nego 2"], 1, debut=["là"], fin=["fin"])
ok("… pareil au début et à la fin (la négociation de la dernière étape)", (le(sid)["debut"], le(sid)["fin"], le(sid)["etapes"][1]["nego"]) == (["ici", "là"], ["fin"], ["nego 2"]) and not M.ecritures())
i, sid = melange([("un", 10, ["1"], ["a", "b", "c"]), ("deux", 10, ["2"])], [("un", 10, ["1"]), ("b", 0, []), ("deux", 10, ["2"])])
ok("… ce que le site a en plus garde sa place autour des lignes de MyPuls, et part sans rien déplacer là-bas",
   [x[0] for x in M.flat(i)] == ["un", "a", "b", "c", "deux"] and [o for o, _ in M.ecritures()] == ["add_script_step"] * 2 and etat(sid)["etat"] == "pareil")
i, sid = melange([("un", 10, ["1"], ["x", "b", "y"]), ("deux", 10, ["2"])], [("un", 10, ["1"]), ("a", 0, []), ("b", 0, []), ("deux", 10, ["2"])])
ok("… même quand chacun a des lignes que l'autre n'a pas", [x[0] for x in M.flat(i)] == ["un", "x", "a", "b", "y", "deux"] and "reorder_script_steps" not in [o for o, _ in M.ecritures()] and etat(sid)["etat"] == "pareil")


def melanges(n):
    for g in range(n):
        r = random.Random(g)
        la, ici, nego = ([r.choice("abcd") for _ in range(r.randint(0, 5))] for _ in range(3))
        e = {"entre": list(ici), "nego": list(nego)}
        ss._meler(e, "entre", la, e)
        suite, c = iter(e["entre"]), {x: (la.count(x), ici.count(x), nego.count(x)) for x in "abcd"}
        if not all(x in suite for x in la) or any(e["entre"].count(x) != max(a, b) or e["nego"].count(x) != z - min(z, max(0, a - b)) for x, (a, b, z) in c.items()):
            return g
        if all(x in it for it in [iter(ici)] for x in la) and e["entre"] != ici:
            return g
    return None


ok("de 3 000 mélanges au hasard : MyPuls garde son ordre, rien en double, rien de perdu, et rien ne bouge ici quand les deux ordres s'accordent", melanges(3000) is None)

# --- des médias d'OnlyChat sans numéro connu : « pas comparable » n'est pas « différent »
for plateforme in ("onlyfans", "mym"):
    for la, voulu_ in (([("un", 0, ["1"]), ("deux", 10, ["2", "3"]), ("b", 0, [])], False), ([("un", 0, ["1"]), ("deux", 10, ["2"]), ("b", 0, [])], True),
                       ([("un", 0, ["1"]), ("deux", 12, ["2", "3"]), ("b", 0, [])], True)):
        zero(paires={})
        MODEL["plateforme"] = plateforme
        sid = fiche(NUIT, [("un", 0, ["1"]), ("deux", 10, ["2", "3"], ["b"])], src="oc")
        envoie(sid)
        M.pose(NUIT, la)
        relit(); relit()
        ok(f"{plateforme}, médias sans numéro MyPuls, {'un vrai écart' if voulu_ else 'les mêmes scripts'} : {'le choix est proposé' if voulu_ else 'relié sans choix à faire'}",
           len(ss.lire("emma")["scripts"]) == 1 and bool(le(sid)["mp"].get("conflit")) is voulu_ and ss.etat_de(le(sid)) == "pareil")
    # (dernier cas : différent. Le même : l'écran dit pourquoi il ne peut pas aller plus loin, pas « changé ici »)
zero(paires={})
sid = fiche(NUIT, [("un", 0, ["1"])], src="oc")
envoie(sid)
M.pose(NUIT, [("un", 0, ["1"])])
relit()
ok("… et l'état dit que le numéro n'est pas connu, pas « changé ici »", "Étape 1 : média choisi chez OnlyChat" in etat(sid)["raison"])
MODEL["plateforme"] = "mym"


# --- deux fiches déjà en double (la version d'avant) : réunies, si la copie n'a jamais été touchée
def doubles(la, touche=False):
    zero()
    sid = fiche(NUIT, [("un", 10, ["1"], ["b", "c"]), ("deux", 5, ["2"], ["fin"])])
    envoie(sid)
    i = M.pose(NUIT, la)
    d = ss.lire("emma")
    c = ss._de_mypuls({"id": i, "name": NUIT}, M.f_get_script({"script_id": i}))
    c["mp"] = {"id": str(i), "titre": NUIT, "maj": "", "actif": False, "base": ss._vu(c), "ligne": "", "lu": 0}
    if touche:
        c["touche"] = 1
    d["scripts"][c["cle"]] = c
    ss._ecrire("emma", d)
    smp.reglage("emma", True)
    relit()
    return i, sid, ss.lire("emma")


PAREIL = [("un", 10, ["1"]), ("a", 0, []), ("b", 0, []), ("c", 0, []), ("deux", 5, ["2"]), ("fin", 0, [])]
i, sid, d = doubles(PAREIL)
ok("deux fiches en double, la copie de MyPuls jamais touchée : une seule reste, reliée, lignes bleues dans l'ordre de là-bas ; l'autre est à la corbeille",
   list(d["scripts"]) == [sid] and le(sid)["mp"]["id"] == str(i) and le(sid)["etapes"][0]["entre"] == ["a", "b", "c"] and le(sid)["fin"] == ["fin"] and not M.ecritures()
   and etat(sid)["etat"] == "pareil" and any("réunie" in x["motif"] for x in d["corbeille"]))
i, sid, d = doubles([("autre", 10, ["1"])])
ok("… deux contenus : une seule fiche, le choix est proposé, rien n'est écrit là-bas", list(d["scripts"]) == [sid] and etat(sid)["etat"] == "conflit" and not M.ecritures())
i, sid, d = doubles(PAREIL, True)
ok("… la copie a été travaillée aussi : les deux restent, et le refus dit quoi faire", len(d["scripts"]) == 2 and etat(sid)["etat"] == "refus" and "suit déjà une autre fiche" in etat(sid)["raison"] and not M.ecritures())

# --- le débit limité longtemps sur les seules écritures : ce n'est pas un refus
zero()
i, sid = lie()
edite(sid, lambda s: s["fin"].append("neuf"))
t = H.t
M.pannes = [f := lambda o, a: "debit" if o in M.ECRIT and H.t - t < 600 else None]
f.reste = True
porte(sid)
ok("débit limité dix minutes : le fil attend et finit seul, sans page ouverte", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")
edite(sid, lambda s: s["fin"].append("neuf 2"))
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [f := lambda o, a: "debit" if o in M.ECRIT else None]
f.reste = True
porte(sid)
ok("… tant qu'il dure : en cours, dit en français, pas un refus", etat(sid)["etat"] == "en_cours" and "limite le nombre" in etat(sid)["raison"])
M.pannes = []
relit()
ok("… et porté une fois, à la relecture suivante", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")

# --- le délai avant de recréer compte depuis le dernier essai, pas depuis l'intention
zero(creer=True)
sid, n = fiche(NUIT, TROIS), []
M.pannes = [f := lambda o, a: (n.append(1) or ("debit" if len(n) < 12 else "perdue-avant")) if o == "create_script" else None]
f.reste = True
envoie(sid)                                     # onze « débit », plus de quatre minutes, puis la réponse perdue
M.pannes = []
relit()
ok("création longtemps refusée par le débit puis réponse perdue : pas recréé tout de suite", len(n) == 12 and not M.scripts and etat(sid)["etat"] == "en_cours")
H.sleep(200)
relit()
ok("… recréé après le délai", len(M.scripts) == 1 and M.flat(copie(sid)) == attendu(sid))
smp.REESSAIS = _r

# --- sans compte MyPuls : un refus dit, pas un fil qui tourne à vide ; hors d'OnlyChat : dit pour ce que c'est
zero(creer=True)
sid, t, _c = fiche(NUIT, TROIS), H.t, ss._COMPTES
ss._COMPTES = lambda: {}
envoie(sid)
ok("aucun compte MyPuls : dit tout de suite, sans réessayer un quart d'heure", H.t - t < 60 and etat(sid)["etat"] == "refus" and "pas de compte" in etat(sid)["raison"])
ss._COMPTES = _c
relit(); H.sleep(700); relit()
ok("… et porté quand le compte est relié", M.flat(copie(sid)) == attendu(sid))
zero(creer=True)
sid = fiche(NUIT, TROIS)
MODEL.update(onlychat=False)
r = porte(sid, essai=True)
MODEL.update(onlychat=True)
ok("model hors d'OnlyChat : l'état ne promet pas « après l'envoi à OnlyChat »", r["porte"]["etat"] == "sans_copie" and "MyPuls y est la source" in r["porte"]["raison"])

# --- confirmer : seulement la version montrée
zero()
i, sid = lie()
M.scripts[i]["active"] = True
edite(sid, lambda s: s["etapes"][0].update(message="montré"))
envoie(sid)
relit()
vue = porte(sid, essai=True)["v"]
edite(sid, lambda s: s["etapes"][0].update(message="jamais montré"))
M.confirmes.add(i)
try:
    porte(sid, confirme=True, v=vue)
    refuse = False
except ss.Refus as e:
    refuse = "changé" in str(e)
ok("la fiche retouchée entre la fenêtre et le clic : refusé, rien n'est écrit", refuse and not M.ecritures() and etat(sid)["etat"] == "brouillon")
porte(sid, confirme=True, v=porte(sid, essai=True)["v"])
ok("… la version montrée, elle, part", M.flat(i) == attendu(sid))

# --- un fil qui finit ne retire pas de la file le fil qui vient de prendre sa place
class _Verrou:
    """Un autre fil démarre juste quand celui-ci rend le verrou, sa model sortie de la file."""
    pris = False

    def __enter__(self):
        return _v.__enter__()

    def __exit__(self, *a):
        _v.__exit__(*a)
        if not self.pris and "emma" not in smp._FILS:
            self.pris = True
            smp._FILS.add("emma")


_v, smp._FILS = ss._VERROU, {"emma"}
ss._VERROU = _Verrou()
muet(smp._tourner, "emma")
ok("deux fils ne peuvent pas écrire à la fois pour une model", ss._VERROU.pris and smp._FILS == {"emma"})
ss._VERROU = _v
_af, smp._a_faire = smp._a_faire, lambda *a: 1 / 0
with contextlib.suppress(ZeroDivisionError):
    muet(smp._tourner, "emma")
smp._a_faire = _af
ok("… et un fil qui tombe rend sa place", not smp._FILS)

# --- « voir » : lecture seule, dans un autre programme
zero()
i, sid = lie()
edite(sid, lambda s: (s["etapes"][0].update(message="écrit ici"), s["fin"].append("neuf")))
fiche("51. LIT · ONLYCHAT", [("x" * 501, 0, ["1"])])
fiche(NUIT, TROIS)                              # le même nom qu'une fiche déjà reliée
_VOIR = """
import json, sys, types, pathlib
appels = []
def mcp(o, a):
    appels.append(o)
    return {"scripts": [{k: v for k, v in x.items() if k != "steps"} for x in LA]} if o == "list_scripts" else {"script": LA[0], "steps": LA[0]["steps"]}
LA = json.loads(sys.argv[2])
sys.modules["acces_mypuls"] = types.SimpleNamespace(mcp=mcp, comptes=lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}})
import safe_json, scripts_site as ss, scripts_mypuls as smp
ss.DOSSIER = pathlib.Path(sys.argv[1])
# (sur le serveur, la liste des models lit ses réglages par load(…, default={}) : « voir » s'arrêtait là)
ss.models = lambda cs=None: safe_json.load("rien.json", default={}) == {} and [{"cle": "emma", "nom": "Emma", "compte": "Emmabrn", "mypuls": 1733, "plateforme": "mym", "oc": "", "onlychat": True}]
smp.main(["voir", "emma"])
print("APPELS", sorted(set(appels)))
"""
photo_ = lambda: {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in TMP.rglob("*") if f.is_file()}
avant = photo_()
r = subprocess.run([sys.executable, "-B", "-c", _VOIR, str(TMP), json.dumps(list(M.scripts.values()))], capture_output=True, text=True, cwd=str(Path(smp.__file__).parent))
ok("voir : ce qui changerait, les refus et les doubles, sans rien écrire", r.returncode == 0 and "DOUBLE : suivi par une autre fiche" in r.stdout and "1 changer, 1 ajouter" in r.stdout and "REFUS Étape 1 : 501 caractères" in r.stdout
   and "APPELS ['get_script', 'list_scripts']" in r.stdout and photo_() == avant)

# --- le calcul seul : de n'importe quelle version à n'importe quelle autre, il finit, et rend la bonne suite
def hasard_calcul(n):
    for g in range(n):
        r = random.Random(g)
        mots, k = ["a", "b", "c", "d"], [0]

        def ligne(cle):
            k[0] += 1
            media = r.random() < .5
            x = {"texte": r.choice(mots), "prix": r.choice([0, 5]) if media else 0, "medias": [r.choice("12")] if media else []}
            return {**x, "id": f"{k[0]}"} if cle is None else {**x, **({"cle": f"c{k[0]}", "mp_id": "", "titre": "É"} if media else {})}
        la = {"nom": "x", "lignes": [ligne(None) for _ in range(r.randint(0, 7))]}
        veut = {"nom": r.choice("xy"), "lignes": [ligne(1) for _ in range(r.randint(0, 7))], "a_part": r.sample(mots, r.randint(0, 1))}
        for w, x in zip([w for w in veut["lignes"] if "cle" in w], r.sample([x for x in la["lignes"] if x["medias"]], len([x for x in la["lignes"] if x["medias"]]))):
            w["mp_id"] = x["id"] if r.random() < .8 else ""
        depart = [x["texte"] for x in la["lignes"] if not x["medias"]]
        for tour in range(40):
            op = smp.suivante(la, veut)
            if not op:
                break
            la = smp.appliquer(la, op)
            for x in la["lignes"]:
                if x["id"] is None:
                    k[0] += 1
                    x["id"] = str(k[0])
                    for w in veut["lignes"]:
                        if op["cle"] and w.get("cle") == op["cle"]:
                            w["mp_id"] = x["id"]
        nu = lambda l: [(x["texte"], x["prix"], x["medias"]) for x in l]
        fin, but = nu(la["lignes"]), nu(veut["lignes"])
        if tour >= 39 or la["nom"] != veut["nom"]:
            return g
        # ce qui est « à replacer » est peut-être encore là, en plus et une fois : le reste est la suite voulue
        if fin != but and not any(fin[:j] + fin[j + 1:] == but and fin[j][0] in veut["a_part"] and fin[j][0] in depart for j in range(len(fin))):
            return g
    return None


ok("de 3 000 versions tirées au hasard à 3 000 autres : la bonne suite, en un nombre fini d'écritures", hasard_calcul(3000) is None)

# =============================================================== la relecture de la copie (31/12/2026) : douze défauts ====
def textes(i):
    return [x[0] for x in M.flat(i)]


# --- 1. « Enregistrer ici seulement » : rien de cette version ne part, copie automatique allumée ou non
zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0]["entre"].append("brouillon"))
for _ in range(3):
    H.sleep(700)
    relit()
e = etat(sid)
ok("copie allumée, une ligne bleue gardée ici seulement (OnlyChat ne la voit pas, « pareil » là-bas) : elle ne part pas, et c'est dit sans rouge",
   not M.ecritures() and ss.etat_de(le(sid)) == "pareil" and e["etat"] == "brouillon" and not e["attend"] and "pas encore envoyé" in e["raison"])
envoie(sid)
ok("… au prochain envoi, tout part", M.flat(i) == attendu(sid) and "brouillon" in textes(i) and etat(sid)["etat"] == "pareil" and "brouillon" not in le(sid))
edite(sid, lambda s: s["etapes"][0].update(message="autre"))
edite(sid, lambda s: s["etapes"][0].update(message="un"))
ok("… retapée comme avant : plus rien à envoyer", etat(sid)["etat"] == "pareil" and "brouillon" not in le(sid))
zero()
i, sid = lie()
edite(sid, lambda s: (s["etapes"][0].update(message="envoyée"), s["fin"].append("neuf")))
M.autre = lambda faux, k: (setattr(faux, "autre", None), edite(sid, lambda s: (s["etapes"].pop(1), s["etapes"][0].update(message="gardée ici"))))
envoie(sid)
ok("gardée ici pendant l'écriture : MyPuls reçoit la version envoyée, entière, puis plus rien", textes(i) == ["salut toi", "envoyée", "tu aimes ?", "deux", "bisous", "neuf"] and etat(sid)["etat"] == "brouillon")
n = len(M.ecritures())
relit(); relit()
ok("… et rien de plus aux relectures suivantes", len(M.ecritures()) == n)
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="envoyée"))
_sur_place, smp._lancer = smp._lancer, lambda f, nom: None       # (dans la file, pas commencée)
envoie(sid)
smp._FILS.clear()
edite(sid, lambda s: s["etapes"][0].update(message="gardée ici"))
e = etat(sid)
smp._lancer = _sur_place
relit()
ok("… pareil quand elle attendait encore dans la file", e["attend"] and M.flat(i)[1][0] == "envoyée" and etat(sid)["etat"] == "brouillon" and not etat(sid)["attend"])
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="x" * 501))
envoie(sid)
edite(sid, lambda s: s["etapes"][0].update(message="corrigé ici"))
H.sleep(700)
relit()
ok("gardée ici après un refus : elle ne part pas toute seule, et le refus de l'autre version n'est plus dit", not M.ecritures() and etat(sid)["etat"] == "brouillon" and "501" not in etat(sid)["raison"])
zero()
i, sid = lie()
M.scripts[i]["active"] = True
edite(sid, lambda s: (s["etapes"][0].update(message="montrée"), s["etapes"][1].update(message="montrée 2")))
M.confirmes.add(i)
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [f := lambda o, a: "debit" if o in M.ECRIT and M.ecritures()[1:] else None]
f.reste = True
porte(sid, confirme=True, v=le(sid)["v"])
M.pannes, a_moitie = [], textes(i)
edite(sid, lambda s: s["etapes"][1].update(message="gardée ici"))
redemarre()
relit()
smp.REESSAIS = _r
ok("confirmée sur un script allumé, coupée au milieu, puis une autre gardée ici : la version confirmée finit, il ne reste pas à moitié écrit",
   a_moitie[1:4] == ["montrée", "tu aimes ?", "deux"] and textes(i)[1:4] == ["montrée", "tu aimes ?", "montrée 2"] and etat(sid)["etat"] == "brouillon")
zero()
i, sid = lie()
smp.reglage("emma", False)
edite(sid, lambda s: s["etapes"][0]["entre"].append("d'avant ce repère"))
d = ss.lire("emma")
for k in ("brouillon", "porte"):
    d["scripts"][sid].pop(k, None)              # une fiche de la version en ligne : ni repère, ni demande
ss._ecrire("emma", d)
smp.ACTIF = False
muet(smp.demarrer)
for _ in range(3):
    relit()
ok("une fiche écrite par la version d'avant : rien ne part au premier passage, et elle ne passe pas pour un brouillon", not M.ecritures() and etat(sid)["etat"] == "a_porter")
zero()
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="envoyée"))
_f, F.appels_, garde_ = oc.appeler, 0, []


def pendant_oc(outil, a=None):
    if outil == "update_script" and not garde_:
        garde_.append(1)
        edite(sid, lambda s: s["etapes"][0].update(message="gardée ici"))
    return _f(outil, a)


oc.appeler = pendant_oc
envoie(sid)
oc.appeler = _f
ok("gardée ici pendant que l'envoi est chez OnlyChat : MyPuls reçoit la même version qu'OnlyChat", bool(garde_) and M.flat(i)[1][0] == "envoyée"
   and [x["steps"][0]["message"] for x in F.scripts.values()] == ["envoyée"] and le(sid)["etapes"][0]["message"] == "gardée ici" and etat(sid)["etat"] == "brouillon")


# --- 2. deux contenus reliés par le nom, puis « Prendre celle de MyPuls »
def deux_contenus(etapes, la, **k):
    zero()
    sid = fiche(NUIT, etapes, **k)
    envoie(sid)
    i = M.pose(NUIT, la)
    relit()
    return i, sid


LA = [("bonjour", 0, []), ("un", 0, ["1"]), ("entre", 0, []), ("deux", 10, ["2"]), ("au revoir", 0, [])]
for etapes_ in ([("autre texte", 0, ["1"])], [("un", 0, ["1"]), ("autre", 5, ["3"])]):
    i, sid = deux_contenus(etapes_, LA)
    avant_ = etat(sid)["etat"]
    muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
    s = le(sid)
    e = etat(sid)
    envoie(sid); relit()
    ok("relié par le nom, puis « Prendre celle de MyPuls » : le début, la fin et les transitions sont à leur place, rien n'attend dans « à replacer », rien ne part de là-bas",
       (avant_, s["debut"], [x["entre"] for x in s["etapes"]], s["fin"], s["orphelins"], e["etat"]) == ("conflit", ["bonjour"], [["entre"], []], ["au revoir"], [], "pareil") and M.flat(i) == LA)
i, sid = deux_contenus([("autre", 0, ["1"], ["à moi", "entre"])], LA, debut=["mien", "bonjour"])
muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
s = le(sid)
ok("… ce que le site avait en plus reste (« à moi », après sa dernière étape) ; une ligne rangée ailleurs ici ne revient pas en double",
   (s["debut"], [x["entre"] for x in s["etapes"]], s["fin"], s["orphelins"]) == (["mien", "bonjour"], [["entre"], []], ["à moi", "au revoir"], []))
i, sid = deux_contenus([("autre", 0, ["1"], ["à moi", "entre"]), ("fin d'ici", 0, ["5"])], LA)
muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
s = le(sid)
ok("… d'une étape que MyPuls n'a pas : ce qui n'est qu'ici attend à part, ce que MyPuls tient est en place, pas les deux",
   (s["debut"], [x["entre"] for x in s["etapes"]], s["fin"], s["orphelins"]) == (["bonjour"], [["entre"], []], ["au revoir"], ["à moi"]))


# --- 3. la fenêtre de confirmation dit ce qui change vraiment
def change_(faire, etapes=None):
    zero()
    i, sid = lie(etapes=etapes)
    edite(sid, faire)
    c = porte(sid, essai=True)["changes"]
    return [(x["quoi"], x["ou"], x["avant"], x["apres"], *([x["texte"]] if "texte" in x else []), *([x["neufs"]] if "neufs" in x else [])) for x in c]


ok("la fenêtre : une ligne bleue changée, ajoutée, retirée, avec son étape et son texte",
   change_(lambda s: s["etapes"][0].update(entre=["autre chose"])) == [("bleue", 1, "tu aimes ?", "autre chose")]
   and change_(lambda s: (s["etapes"][0].update(entre=[]), s["debut"].append("hé"))) == [("bleue", 0, "", "hé"), ("bleue", 1, "tu aimes ?", "")])
ok("… déplacée d'une étape à l'autre, même quand un prix change aussi",
   change_(lambda s: (s["etapes"][1].update(prix=12), s["etapes"][0].update(entre=[]), s["fin"].insert(0, "tu aimes ?"))) == [("prix", 2, 10, 12), ("bleue_place", 2, 1, 2, "tu aimes ?")])
ok("… l'ordre des étapes, même quand autre chose change (« bisous », à la fin, suit maintenant l'autre étape)",
   change_(lambda s: (s["etapes"].reverse(), s["etapes"][0].update(prix=12))) == [("prix", 1, 10, 12), ("bleue_place", 2, 1, 2, "bisous"), ("ordre", 0, "", "")])
ok("… l'ordre de deux lignes bleues d'une même étape", change_(lambda s: s["etapes"][0]["entre"].reverse(), [("un", 0, ["1"]), ("a", 0, []), ("b", 0, []), ("deux", 0, ["2"])]) == [("ordre", 0, "", "")])
ok("… une photo remplacée par une autre, les mêmes dans un autre ordre, une de plus",
   change_(lambda s: s["etapes"][0].update(medias=[{"src": "mym", "id": "9"}])) == [("medias", 1, 1, 1, 1)]
   and change_(lambda s: s["etapes"][1]["medias"].reverse()) == [("medias", 2, 2, 2, 0)]
   and change_(lambda s: s["etapes"][1]["medias"].append({"src": "mym", "id": "9"})) == [("medias", 2, 2, 3, 1)])
ok("… une étape insérée au milieu : elle seule est dite, pas toutes celles qui suivent",
   change_(lambda s: s["etapes"].insert(1, {**ss._etape("neuve", 0, ["9"]), "cle": ""})) == [("ajoutee", 2, "", "neuve")])


def fenetre_juste(n):
    """Au hasard : la fenêtre est vide seulement quand rien ne s'écrirait."""
    for g in range(n):
        r = random.Random(g)

        def script():
            s = ss._vide("x")
            s["etapes"] = [ss._etape(r.choice("ab"), r.choice([0, 5]), [r.choice("12")], [r.choice("cd") for _ in range(r.randint(0, 2))]) for _ in range(r.randint(1, 3))]
            s["debut"], s["fin"] = [[r.choice("cd") for _ in range(r.randint(0, 2))] for _ in range(2)]
            return s
        s, b = script(), script()
        for k, e in enumerate(b["etapes"]):
            e["mp_id"] = str(k + 1)
        for e, k in zip(s["etapes"], r.sample(range(1, 4), len(s["etapes"]))):
            e["mp_id"] = str(k) if r.random() < .7 else ""
        if g % 2:
            s["etapes"][-1].update(apres=[{"id": "", "texte": "c", "delai": 30, "medias": []}], nego=["d"] * (g % 3))
        s["mp"] = {"base": ss._vu(b)}
        if bool(smp.changements(s, {})) == smp._porte_tout(s, {}):
            return g
    return None


ok("de 3 000 paires de versions au hasard : la fenêtre est vide seulement quand rien ne s'écrirait", fenetre_juste(3000) is None)

# --- 4. « confirme pour la retirer là-bas » : la fenêtre s'ouvre, et la confirmation suffit
zero(creer=True)
i = M.pose(NUIT, [("un", 0, ["1"]), ("ajoutée là-bas", 20, ["8"])])
s0 = {**ss._vide("50. NUIT"), "mypuls": str(i), "v": 3, "touche": 1, "etapes": [ss._etape("un, travaillé ici", 0, ["1"])]}
d = ss.lire("emma")
d["scripts"][s0["cle"]] = s0
ss._ecrire("emma", d)
relit()
sid = s0["cle"]
M.appels.clear()
r0 = porte(sid, essai=True)
porte(sid)
e, r = etat(sid), porte(sid, essai=True)
ok("une étape que le site n'a jamais eue : l'état dit que confirmer suffit, et la fenêtre la montre", r0.get("confirmer") is True and e["etat"] == "refus" and e.get("confirmer") is True and r.get("confirmer") is True
   and ("retiree", "ajoutée là-bas") in [(x["quoi"], x["avant"]) for x in r["changes"]] and not M.ecritures())
porte(sid, confirme=True, v=r["v"])
ok("… confirmée avec la version montrée : elle part, et plus rien n'est à confirmer", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil" and not porte(sid, essai=True).get("confirmer"))

# --- 5 et 1. la copie automatique qu'on allume ne prend pas un brouillon
zero()
i, sid = lie()
smp.reglage("emma", False)
edite(sid, lambda s: s["fin"].clear())
muet(ss.agir, "emma", "reglage_mypuls", "", True)
relit()
ok("une ligne retirée ici seulement, puis la copie allumée : elle ne part pas de là-bas sans envoi, et l'écran sait que c'est un brouillon",
   textes(i)[-1] == "bisous" and not M.ecritures() and etat(sid).get("brouillon") is True)

# --- 6. MyPuls refuse la création pour de bon
zero(creer=True)
sid = fiche(NUIT, TROIS)
M.pannes = [f := lambda o, a: {"erreur": "Script limit reached for this account."} if o == "create_script" else None]
f.reste = True
envoie(sid)
e = etat(sid)
ok("création refusée pour de bon : un refus, avec la raison de MyPuls, pas « en cours »", e["etat"] == "refus" and "Script limit reached" in e["raison"] and not e["attend"] and (le(sid)["porte"].get("creer") or {}).get("refus"))
t = H.t
while H.t - t < 5 * 3600:
    H.sleep(120)
    relit()
n = sum(o == "create_script" for o, _ in M.appels)
M.pannes = []
porte(sid)
ok("… redemandée de moins en moins souvent, et tout de suite sur « Réessayer »", 2 <= n <= 8 and M.flat(copie(sid)) == attendu(sid))
zero(creer=True)
sid = fiche(NUIT, TROIS)
M.pannes = [lambda o, a: (M.pose(NUIT, [], True), {"erreur": "Unknown error"})[1] if o == "create_script" else None]
envoie(sid)
for _ in range(3):
    relit()
ok("… dite refusée, mais créée quand même : retrouvée, éteinte, remplie, une seule", len(M.scripts) == 1 and M.flat(copie(sid)) == attendu(sid) and not list(M.scripts.values())[0]["active"])

# --- 7. un script tout juste créé que quelqu'un a déjà rempli
zero(creer=True)
sid = fiche(NUIT, TROIS)
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [f := lambda o, a: {"erreur": "MyPuls ne répond pas"} if o == "update_script" else None]
f.reste = True
envoie(sid)
i = copie(sid)
M.pannes = []
M.scripts[i]["steps"].append(M.etape("à eux", 5, ["7"]))
M.appels.clear()
relit(); relit()
smp.REESSAIS = _r
ok("neuf, mais plus vide : le site ne l'éteint pas et n'y écrit rien ; les deux versions sont proposées", M.scripts[i]["active"] and not M.ecritures() and M.flat(i) == [("à eux", 5, ["7"])] and etat(sid)["etat"] == "conflit")


# --- 8. relié sans avoir pu comparer une photo ; son numéro se sait plus tard
def sans_comparer(vrai):
    zero(paires={})
    sid = fiche(NUIT, [("un", 10, ["70"]), ("deux", 0, ["71"])], src="oc")
    envoie(sid)
    i = M.pose(NUIT, [("un", 10, ["70"]), ("deux", 0, ["71"])])
    relit()
    e = etat(sid)["etat"]
    d = ss.lire("emma")
    d["paires"].update({"70": "oc70", "71": "oc71"} if vrai else {"72": "oc70", "71": "oc71"})
    ss._ecrire("emma", d)
    M.appels.clear()
    smp.reglage("emma", True)
    return i, sid, e


for comment in ("un envoi", "une relecture"):
    i, sid, e0 = sans_comparer(False)
    if comment == "un envoi":
        edite(sid, lambda s: s["fin"].append("neuf"))
        porte(sid)
    relit(); relit()
    e = etat(sid)
    ok(f"une photo tenue pour pareille à la liaison ne l'était pas, on l'apprend à {comment} : le choix est proposé, la photo de MyPuls reste",
       e0 == "a_porter" and e["etat"] == "conflit" and not M.ecritures() and M.flat(i)[0][2] == ["70"]
       and [(x["ou"], x["quoi"]) for x in ss._ecarts_mp(le(sid), le(sid)["mp"]["conflit"], {b: a for a, b in ss.lire("emma")["paires"].items()})] == [(1, "medias")])
muet(ss.agir, "emma", "garder_mp", sid, "site")
porte(sid)
ok("… garder celle du site : elle part", M.flat(i) == attendu(sid) and M.flat(i)[0][2] == ["72"] and etat(sid)["etat"] == "pareil")
i, sid, e0 = sans_comparer(True)
edite(sid, lambda s: s["fin"].append("neuf"))
porte(sid)
ok("… c'était bien les mêmes : rien à choisir, l'envoi part", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil" and "a_comparer" not in le(sid)["mp"])

# --- 9. une ligne bleue rangée à deux étapes différentes
i, sid = melange([("un", 0, ["1"]), ("deux", 0, ["2"], ["transition"]), ("trois", 0, ["3"])], [("un", 0, ["1"]), ("transition", 0, []), ("deux", 0, ["2"]), ("trois", 0, ["3"])])
ok("la même ligne bleue, rangée ici après une autre étape : elle va où MyPuls la tient, une seule fois, des deux côtés",
   [e["entre"] for e in le(sid)["etapes"]] == [["transition"], [], []] and textes(i) == ["un", "transition", "deux", "trois"] and not M.ecritures() and etat(sid)["etat"] == "pareil")
i, sid = melange([("un", 0, ["1"]), ("deux", 0, ["2"])], [("début", 0, []), ("un", 0, ["1"]), ("deux", 0, ["2"]), ("fin", 0, [])], debut=["fin"], fin=["début"])
ok("… pareil entre le début et la fin", (le(sid)["debut"], le(sid)["fin"]) == (["début"], ["fin"]) and not M.ecritures())
zero()
sid = fiche(NUIT, [("un", 0, ["1"]), ("deux", 0, ["2"])])
d = ss.lire("emma")
d["scripts"][sid]["orphelins"] = ["transition", "à part"]
ss._ecrire("emma", d)
envoie(sid)
M.pose(NUIT, [("un", 0, ["1"]), ("transition", 0, []), ("deux", 0, ["2"])])
relit()
ok("… et celle qui attendait dans « à replacer », revenue à sa place, n'attend plus", le(sid)["etapes"][0]["entre"] == ["transition"] and le(sid)["orphelins"] == ["à part"])


def places(n):
    """Au hasard : relié au même script, chaque ligne y est autant de fois que là où il y en a le plus."""
    for g in range(n):
        r = random.Random(g)
        la, ici = ([[r.choice("abc") for _ in range(r.choice([0, 1, 1, 2]))] for _ in range(3)] for _ in range(2))
        s = {"debut": ici[0], "e": {"entre": ici[1], "nego": []}, "fin": ici[2], "orphelins": [r.choice("abc")] if r.random() < .4 else []}
        n_ici, n_la, attend = collections.Counter(sum(ici, [])), collections.Counter(sum(la, [])), collections.Counter(s["orphelins"])
        lieux = [(s, "debut", la[0], {}), (s["e"], "entre", la[1], s["e"]), (s, "fin", la[2], {})]
        ss._a_sa_place(s, lieux)
        for ou, k, l, _ in lieux:
            ss._meler(ou, k, l, None)
        fin = collections.Counter(s["debut"] + s["e"]["entre"] + s["fin"])
        if any(fin[x] != max(n_ici[x], n_la[x]) or s["orphelins"].count(x) != max(0, attend[x] - max(0, n_la[x] - n_ici[x])) for x in "abc"):
            return g
    return None


ok("de 3 000 rangements au hasard : jamais une ligne de plus que chez celui qui en a le plus, jamais une de moins", places(3000) is None)

# --- 10. un envoi refusé à l'écran n'écrit rien chez MyPuls
zero()
i, sid = lie()
v = le(sid)["v"]
edite(sid, lambda s: s["etapes"][0].update(message="celle d'une collègue"))
try:
    muet(ss.envoyer, "emma", sid, v, False)
    dit_ = ""
except ss.Refus as e:
    dit_ = str(e)
relit()
ok("« Ce script a changé entre-temps » : rien ne part, ni maintenant ni plus tard", "changé entre-temps" in dit_ and not M.ecritures() and textes(i)[1] == "un")
_v, ss._vivantes = ss._vivantes, lambda m, ids: (_ for _ in ()).throw(ss.Refus("Rien n'est parti : réessaie dans une minute."))
r = envoie(sid)
ss._vivantes = _v
relit()
ok("« Rien n'est parti » : c'est vrai aussi pour MyPuls", "Rien n'est parti" in r.get("refuse", "") and not M.ecritures() and textes(i)[1] == "un")
r = envoie(sid)
ok("… le même envoi, réussi : les deux l'ont", r.get("envoye") and M.flat(i) == attendu(sid))

# --- 11. « Annuler » dans la fenêtre MyPuls
for creer in (False, True):
    zero(creer=creer)
    i, sid = lie()
    M.scripts[i]["active"] = True
    edite(sid, lambda s: s["etapes"][0].update(message="montrée puis annulée"))
    envoie(sid)
    v = porte(sid, essai=True)["v"]
    e0 = etat(sid)["etat"]
    porte(sid, annule=True, v=v)
    smp.reglage("emma", creer)
    M.scripts[i]["active"] = False              # éteint un moment là-bas
    for _ in range(3):
        H.sleep(700)
        relit()
    ok(f"annulée, puis le script éteint là-bas : elle ne part pas toute seule{' (copie automatique allumée)' if creer else ''}", e0 == "allume" and not M.ecritures() and etat(sid)["etat"] == "brouillon")
    smp.reglage("emma", True)
    porte(sid)
    ok("… redemandée, elle part", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")
zero()
i, sid = lie()
M.scripts[i]["active"] = True
edite(sid, lambda s: s["etapes"][0].update(message="première"))
envoie(sid)
v = le(sid)["v"]
edite(sid, lambda s: s["etapes"][0].update(message="deuxième"))
envoie(sid)
porte(sid, annule=True, v=v)
ok("… et n'oublie que la version montrée, pas une autre envoyée depuis", etat(sid)["etat"] == "allume" and le(sid)["porte"].get("demande"))

# --- 12. les photos de la même seconde : pas retéléchargées quand rien n'a bougé
zero(paires={})
M.dossiers, F.dossiers = {"900": ("50. NUIT", ["60", "70", "71", "72"])}, {"dA": ("50. NUIT", ["x60", "x70", "x71", "x72"])}
_liste, _image, vues_ = M.f_list_media, ss._empreinte, []
M.f_list_media = lambda a: {**_liste(a), "media": [{**x, "posted_at": "2026-12-19T21:00:01+01:00"} if x["id"] > 60 else x for x in _liste(a)["media"]]}
ss._empreinte = lambda m, src, k: (vues_.append(k), [0.0 if k[-2:] in ("70", "71") else 9.0] * 4)[1]
i, sid = lie(etapes=[("un", 0, ["60"])])
edite(sid, lambda s: s["etapes"][0].update(medias=[{"src": "oc", "id": "x70"}]))
porte(sid)
n, m_ = len(vues_), len(M.appels)
for _ in range(60):
    H.sleep(120)
    relit(entier=False)
ok("deux photos trop pareilles, deux heures page ouverte : aucune vignette retéléchargée, et les dossiers relus de moins en moins",
   n == 6 and len(vues_) == 6 and etat(sid)["etat"] == "refus" and sum(o == "list_media" for o, _ in M.appels[m_:]) <= 4)
ss._empreinte = _image

# --- 13. les sept scènes de la dernière relecture (01/01/2027)
# a. OnlyChat a pris la version, et le site ne l'a pas su ; ou ne l'a pas prise


def finit_mal(sid, comment):
    """Un envoi dont le site ne connaît pas la fin."""
    vrai, vus = F, []

    def faux(outil, a, *_, **__):
        if comment == "pas passée" and outil == "update_script":
            raise oc.Erreur("OnlyChat ne répond pas", 0)
        vus.append(outil)
        if outil == "get_script" and "update_script" in vus:
            if comment == "coupé":
                raise Coupure()
            raise oc.Erreur("OnlyChat ne répond pas", 0)
        return vrai(outil, a)
    oc.appeler = faux
    try:
        envoie(sid)
    except Coupure:
        redemarre()
    oc.appeler = vrai


for comment in ("réponse perdue", "coupé"):
    zero(creer=True)
    i, sid = lie()
    edite(sid, lambda s: s["etapes"][0].update(message="envoyé partout"))
    finit_mal(sid, comment)
    edite(sid, lambda s: s["fin"].append("brouillon d'après"))
    H.sleep(300)
    relit(); relit()
    ok(f"OnlyChat a pris l'envoi, le site ne l'a pas su ({comment}) : MyPuls reçoit cette version, pas le brouillon d'après",
       textes(i) == ["salut toi", "envoyé partout", "tu aimes ?", "deux", "bisous"] and etat(sid)["etat"] == "brouillon" and "part" not in le(sid))
zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="jamais arrivée"))
finit_mal(sid, "pas passée")
a_ = bool(le(sid).get("part"))
H.sleep(300)
relit(); relit()
ok("… pas prise par OnlyChat : elle est oubliée, rien ne part sur MyPuls", a_ and "part" not in le(sid) and textes(i)[1] == "un" and not M.ecritures())

# b. la version en attente n'a pas les lignes bleues qu'une collègue a écrites là-bas
EUX = [("bonjour à eux", 0, []), ("un", 0, ["1"]), ("transition à eux", 0, []), ("deux", 10, ["2"])]
zero(creer=True)
_r, smp.REESSAIS = smp.REESSAIS, 0
sid = fiche(NUIT, [("un", 0, ["1"]), ("deux", 10, ["2"])])
M.pannes = [f := lambda o, a: {"erreur": "MyPuls ne répond pas"}]
f.reste = True
envoie(sid)
edite(sid, lambda s: s["fin"].append("brouillon"))
M.pannes = []
i = M.pose(NUIT, EUX)
M.appels.clear()
a_ = bool(le(sid)["porte"].get("envoi"))
for _ in range(3):
    relit()
smp.REESSAIS = _r
ok("reliée par son nom avec une version en attente sous un brouillon : les lignes bleues de là-bas y restent",
   a_ and M.flat(i) == EUX and not M.ecritures() and "transition à eux" in le(sid)["etapes"][0]["entre"])
zero(creer=True)
smp.ACTIF = False
i = M.pose(NUIT, EUX)
relit()
sid = fiche("50. NUIT", [("un", 0, ["1"]), ("deux", 10, ["2"])])
envoie(sid)
d = ss.lire("emma")
s = d["scripts"][sid]
s["nom"], s["brouillon"] = NUIT, H.time()
s["porte"] = {"demande": H.time(), "envoi": smp.extrait(s)}
s["fin"] = ["brouillon"]
ss._ecrire("emma", d)
smp.ACTIF = True
for _ in range(3):
    relit()
ok("… pareil quand ce sont deux fiches qui se réunissent", list(ss.lire("emma")["scripts"]) == [sid] and M.flat(i) == EUX and not M.ecritures())

# c. MyPuls dit non à la création, et le script apparaît plus tard
NON = lambda o, a: {"erreur": "Something went wrong."} if o == "create_script" else None
NON.reste = True


def refusee():
    zero(creer=True)
    sid = fiche(NUIT, TROIS)
    M.pannes = [NON]
    envoie(sid)
    M.pannes = []
    M.appels.clear()
    return sid


sid = refusee()
H.sleep(30)
relit()
e = etat(sid)
i = M.pose(NUIT, [], True)
H.sleep(30)
relit()
ok("création refusée, mais faite en retard : le refus reste à l'écran, puis le script vide est repris, éteint et rempli",
   e["etat"] == "refus" and "Something went wrong" in e["raison"] and list(M.scripts) == [i] and not M.scripts[i]["active"] and M.flat(i) == attendu(sid))
sid = refusee()
i = M.pose(NUIT, [("à eux", 5, ["7"])], True)
for _ in range(4):
    H.sleep(100)
    relit()
ok("… déjà rempli par quelqu'un : pas touché", M.scripts[i]["active"] and M.flat(i) == [("à eux", 5, ["7"])] and not M.ecritures() and len(M.scripts) == 1)
sid = refusee()
edite(sid, lambda s: s["fin"].append("brouillon"))
e = etat(sid)
i = M.pose(NUIT, [], True)
relit()
ok("… gardée ici entre-temps : éteint, et rien du refus ni du brouillon n'y est écrit", e["etat"] == "brouillon" and not M.scripts[i]["active"] and M.flat(i) == [])
sid = refusee()
t = H.t
porte(sid)
ok("… « Réessayer » aussitôt : redemandée, mais pas avant d'être sûr qu'elle n'arrive pas", M.flat(copie(sid)) == attendu(sid) and len(M.scripts) == 1 and H.t - t >= smp.DELAI_CREER_S - 5)

# d. création arrêtée après sa première ligne, puis un brouillon
zero(creer=True)
sid = fiche(NUIT, TROIS)
veut_ = attendu(sid)


def allumer(m, k):
    if len(m.scripts[k]["steps"]) == 1 and not m.scripts[k]["active"]:
        m.scripts[k]["active"], m.autre = True, None


M.autre = allumer
envoie(sid)
i = copie(sid)
n = len(M.flat(i))
edite(sid, lambda s: s["fin"].append("brouillon"))
M.scripts[i]["active"] = False
for _ in range(2):
    H.sleep(3700)
    relit()
ok("création arrêtée après sa première ligne, puis un brouillon : la version envoyée finit", n == 1 and M.flat(i) == veut_ and etat(sid)["etat"] == "brouillon"
   and not any("avant d'y écrire" in x["motif"] for x in ss.lire("emma")["corbeille"]))

# e. confirmé, coupé au milieu, puis un champ que MyPuls ne connaît pas
zero()
i, sid = lie()
M.scripts[i]["active"] = True
relit()
edite(sid, lambda s: (s["etapes"][0].update(message="A"), s["etapes"][1].update(message="B")))
envoie(sid)
v, n = porte(sid, essai=True)["v"], []
M.confirmes.add(i)
M.pannes = [f := lambda o, a: (n.append(1) or ("debit" if len(n) > 1 else None)) if o in M.ECRIT else None]
f.reste = True
porte(sid, confirme=True, v=v)
a_ = textes(i)
edite(sid, lambda s: s.update(description="une note"))
M.pannes = []
H.sleep(700)
relit()
ok("allumé, confirmé, coupé au milieu, puis la description seule change : la confirmation tient, l'envoi finit",
   a_[1::2] == ["A", "deux"] and textes(i)[1::2] == ["A", "B"] and etat(sid)["etat"] == "pareil")
zero()
i, sid = lie()
M.scripts[i]["active"] = True
relit()
edite(sid, lambda s: (s["etapes"][0].update(message="A"), s["etapes"][1].update(message="B")))
envoie(sid)
M.confirmes.add(i)
M.autre = lambda m, k: (setattr(m, "autre", None), edite(sid, lambda s: s.update(description="pendant l'écriture")))
porte(sid, confirme=True, v=le(sid)["v"])
ok("… enregistrée pendant l'écriture même : elle finit d'un trait", textes(i)[1::2] == ["A", "B"] and etat(sid)["etat"] == "pareil")
edite(sid, lambda s: s["etapes"][0].update(message="pas montrée"))
envoie(sid)
ok("… un texte changé, lui, demande toujours une nouvelle confirmation", textes(i)[1] == "A" and etat(sid)["etat"] == "allume")

# f. la fiche dit ce que MyPuls porte, et l'envoi d'avant est refusé
zero()
i, sid = lie()
_r, smp.REESSAIS = smp.REESSAIS, 0
M.pannes = [f := lambda o, a: {"erreur": "MyPuls ne répond pas"}]
f.reste = True
edite(sid, lambda s: s["etapes"][0].update(message="x" * 501))
envoie(sid)
edite(sid, lambda s: s["etapes"][0].update(message="un"))
M.pannes = []
a_ = bool(le(sid)["porte"].get("envoi"))
for _ in range(2):
    H.sleep(3700)
    relit()
smp.REESSAIS = _r
ok("retapée comme sur MyPuls, l'envoi d'avant refusé : « pareil », plus « pas encore envoyé »", a_ and etat(sid)["etat"] == "pareil" and not M.ecritures())

# g. deux fiches aux étapes différentes, la même ligne bleue à un bout ici et à l'autre là-bas
zero(creer=True)
smp.ACTIF = False
i = M.pose(NUIT, [("p", 0, []), ("autre", 5, ["5"]), ("j", 0, [])])
relit()
sid = fiche("50. NUIT", [("un", 0, ["1"])], ["j", "k"], ["p"])
envoie(sid)
d = ss.lire("emma")
d["scripts"][sid]["nom"] = NUIT
ss._ecrire("emma", d)
smp.ACTIF = True
relit()
s = le(sid)
a_ = (s["debut"], s["fin"], s["orphelins"])
muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
envoie(sid)
ok("réunies : la ligne n'est pas doublée, et « Prendre celle de MyPuls » ne l'écrit pas deux fois",
   a_ == (["j", "k"], ["p"], []) and sorted(textes(i)) == ["autre", "j", "k", "p"])

# =========================== l'après-média et la négociation chez les chatteurs ====
# Sa demande du 01/01/2027 : les messages d'après média d'OnlyChat, chez les chatteurs aussi. Quatre cases par étape,
# une seule liste là-bas ; `apres` est à part, il part chez OnlyChat.

def am(texte, delai=30, *medias):
    return {"id": "", "texte": texte, "delai": delai, "medias": [{"src": "mym", "id": i} for i in medias]}


QUATRE = [("un", 9, ["1"], ["c1", "t1"]), ("deux", 20, ["2"], ["t2"]), ("trois", 30, ["3"])]


def quatre():
    """Trois étapes, tout rempli, envoyées."""
    global i, sid
    zero(creer=True)
    sid = fiche("60. QUATRE · ONLYCHAT", QUATRE, ["d"], ["f1", "f2"])

    def faire(s):
        for n, e in enumerate(s["etapes"], 1):
            e.update(apres=[am(f"a{n} premier", 10 + n, "9"), am(f"a{n} second", 20 + n)], nego=[f"n{n} un", f"n{n} deux"], chauffe=e["entre"][:1] if n == 1 else [])
    edite(sid, faire)
    envoie(sid)
    i = copie(sid)
    M.appels.clear()


def vues(n):
    """Les quatre cases de la n-ième étape, telles que l'écran les montre."""
    e = le(sid)["etapes"][n]
    k = len(e.get("chauffe") or [])
    return [p["texte"] for p in e["apres"]], e["nego"], e["entre"][:k], e["entre"][k:]


def delais(n):
    return [(p["texte"], p["delai"], len(p["medias"]), bool(p["id"])) for p in le(sid)["etapes"][n]["apres"]]


def la_dit(n):
    return next(e for e in M.scripts[i]["steps"] if e["text"] == n)


def chez_oc():
    return json.dumps(F.scripts, sort_keys=True, ensure_ascii=False)


def calme():
    """Relu deux fois, un redémarrage au milieu : rien n'est écrit, les deux côtés disent pareil."""
    relit()
    redemarre()
    H.sleep(700)
    relit()
    return not M.ecritures() and M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil" and not F.fautes


def garde_tout(faire):
    """Un geste là-bas, puis relu : la forme des quatre cases de chaque étape, et le calme."""
    M.appels.clear()
    avant = chez_oc()
    faire(M.scripts[i]["steps"])
    return calme() and chez_oc() == avant


A1, N1 = ["a1 premier", "a1 second"], ["n1 un", "n1 deux"]
quatre()
ok("tout part sur MyPuls, dans l'ordre où le chatteur s'en sert, chaque ligne dit sa case ; après la dernière étape, avant la fin",
   [e["title"] for e in M.scripts[i]["steps"]] == ["Préchauffe · d", "Étape 1", "Après le média · a1 premier", "Après le média · a1 second", "Négociation · n1 un", "Négociation · n1 deux", "Chauffe · c1", "Transition · t1",
                                                    "Étape 2", "Après le média · a2 premier", "Après le média · a2 second", "Négociation · n2 un", "Négociation · n2 deux", "Transition · t2",
                                                    "Étape 3", "Après le média · a3 premier", "Après le média · a3 second", "Négociation · n3 un", "Négociation · n3 deux", "Après le script · f1", "Après le script · f2"]
   and M.flat(i) == attendu(sid))
f_ = fixe(sid)
ok("relu, et après un redémarrage : la fiche est la même, octet pour octet, et rien n'est écrit", calme() and fixe(sid) == f_)
edite(sid, lambda s: None)
ok("ouverte et enregistrée sans rien changer : le contenu ne bouge pas, rien à envoyer nulle part",
   {**json.loads(fixe(sid)), "v": 0, "touche": 0} == {**json.loads(f_), "v": 0, "touche": 0} and not le(sid).get("brouillon") and ss.etat_de(le(sid)) == "pareil" and calme())

# corrigé, ajouté, retiré, déplacé là-bas
ok("un après-média corrigé là-bas : corrigé ici, avec son délai, son média et son numéro ; rien ne part chez OnlyChat",
   garde_tout(lambda l: la_dit("a1 premier").update(text="a1 corrigé")) and delais(0) == [("a1 corrigé", 11, 1, True), ("a1 second", 21, 0, True)] and vues(0)[1:] == (N1, ["c1"], ["t1"])
   and ss.etat_de(le(sid)) == "a_envoyer")
envoie(sid)
ok("… et il part chez OnlyChat au clic, pas avant", "a1 corrigé" in chez_oc() and "a1 premier" not in chez_oc() and "n1 un" not in chez_oc() and '"t1"' not in chez_oc() and calme())
quatre()
ok("ajouté là-bas en tête, puis au milieu : des après-médias, au délai de l'éditeur, sans média",
   garde_tout(lambda l: l.insert(2, M.etape("neuf en tête"))) and garde_tout(lambda l: l.insert(4, M.etape("neuf au milieu")))
   and delais(0) == [("neuf en tête", 30, 0, False), ("a1 premier", 11, 1, True), ("neuf au milieu", 30, 0, False), ("a1 second", 21, 0, True)] and vues(0)[1:] == (N1, ["c1"], ["t1"]))
quatre()
ok("… à la limite, après le dernier après-média : aux chatteurs seulement, il ne part pas chez OnlyChat",
   garde_tout(lambda l: l.insert(4, M.etape("à la limite"))) and vues(0) == (A1, ["à la limite", *N1], ["c1"], ["t1"]) and ss.etat_de(le(sid)) == "pareil")
quatre()
ok("retiré là-bas : retiré ici, l'autre garde les siens", garde_tout(lambda l: l.pop(2)) and delais(0) == [("a1 second", 21, 0, True)] and vues(0)[1:] == (N1, ["c1"], ["t1"]))
ok("… et retirés tous les deux, la négociation reste une négociation", garde_tout(lambda l: l.pop(2)) and vues(0) == ([], N1, ["c1"], ["t1"]))
quatre()
ok("déplacé là-bas parmi ceux d'une autre étape : un après-média de celle-là, son délai le suit",
   garde_tout(lambda l: l.insert(8, l.pop(2))) and delais(0) == [("a1 second", 21, 0, True)] and delais(1) == [("a1 premier", 11, 1, False), ("a2 premier", 12, 1, True), ("a2 second", 22, 0, True)])
quatre()
ok("une négociation passée là-bas devant les après-médias : elle n'en devient pas un, et l'ordre de MyPuls reste",
   garde_tout(lambda l: l.insert(2, l.pop(4))) and "n1 un" not in vues(0)[0] and sorted(sum(vues(0), [])) == sorted(A1 + N1 + ["c1", "t1"]))
quatre()
ok("… une ligne d'une autre étape, ou de la préchauffe, glissée entre deux après-médias : elle non plus",
   garde_tout(lambda l: l.insert(3, l.pop(13))) and vues(0)[0] == A1[:1] and "t2" in sum(vues(0)[1:], [])
   and garde_tout(lambda l: l.insert(2, l.pop(0))) and "d" not in vues(0)[0] and "d" in sum(vues(0)[1:], []))
quatre()
ok("une négociation corrigée là-bas reste une négociation ; une transition aussi",
   garde_tout(lambda l: la_dit("n1 deux").update(text="tu veux vraiment rater ça ?")) and garde_tout(lambda l: la_dit("t2").update(text="la suite ?"))
   and vues(0) == (A1, ["n1 un", "tu veux vraiment rater ça ?"], ["c1"], ["t1"]) and vues(1)[3] == ["la suite ?"] and ss.etat_de(le(sid)) == "pareil")
quatre()
ok("plusieurs gestes d'un coup : après-média corrigé, négociation retirée, une ligne ajoutée à côté",
   garde_tout(lambda l: (la_dit("a1 second").update(text="a1 second, corrigé"), l.remove(la_dit("n1 un")), l.insert(4, M.etape("tout autre chose"))))
   and delais(0) == [("a1 premier", 11, 1, True), ("a1 second, corrigé", 21, 0, True)] and "tout autre chose" in vues(0)[1] + vues(0)[2])

# l'étape elle-même
quatre()
L_ = M.scripts[i]["steps"]
L_.remove(la_dit("deux"))                                       # effacée là-bas : ses lignes restent sous la première
M.appels.clear()
relit()
ok("étape effacée sur MyPuls, qui portait des après-médias ici : rien n'est suivi sans lui, il choisit", bool(le(sid)["mp"].get("conflit")) and len(le(sid)["etapes"]) == 3)
muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
ok("… la version de MyPuls prise : les lignes de l'étape effacée vont aux chatteurs, aucune ne devient un après-média de celle d'avant, rien n'est perdu",
   vues(0)[0] == A1 and vues(0)[1][:2] == N1 and sorted(sum(vues(0)[1:], [])) == sorted(N1 + ["c1", "t1", "a2 premier", "a2 second", "n2 un", "n2 deux", "t2"]) and not le(sid)["orphelins"] and calme())
quatre()
L_ = M.scripts[i]["steps"]
k_ = L_.index(la_dit("deux"))
L_[k_] = M.etape("deux", 20, ["2"])
ok("étape refaite là-bas à l'identique, sous un autre numéro : ses quatre cases restent les siennes",
   garde_tout(lambda l: None) and delais(1) == [("a2 premier", 12, 1, True), ("a2 second", 22, 0, True)] and vues(1)[1:] == (["n2 un", "n2 deux"], [], ["t2"]) and ss.etat_de(le(sid)) == "pareil")
L_[k_] = M.etape("deux corrigé", 20, ["2"])
relit()
muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
M.appels.clear()
ok("… refaite avec un message corrigé, et prise : ses après-médias restent les siens, délais et médias compris",
   le(sid)["etapes"][1]["message"] == "deux corrigé" and [x[:3] for x in delais(1)] == [("a2 premier", 12, 1), ("a2 second", 22, 0)] and vues(1)[1:] == (["n2 un", "n2 deux"], [], ["t2"]) and calme())

# la dernière étape
quatre()
ok("dernière étape : ses après-médias et sa négociation ne se mélangent pas à « Après le script »",
   garde_tout(lambda l: (la_dit("a3 premier").update(text="a3 corrigé"), l.append(M.etape("f3")))) and vues(2) == (["a3 corrigé", "a3 second"], ["n3 un", "n3 deux"], [], []) and le(sid)["fin"] == ["f1", "f2", "f3"])
ok("… une étape ajoutée là-bas après elle : chaque ligne garde sa case, la fin passe en transition",
   garde_tout(lambda l: l.append(M.etape("quatre", 40, ["4"]))) and vues(2) == (["a3 corrigé", "a3 second"], ["n3 un", "n3 deux"], [], ["f1", "f2", "f3"]) and le(sid)["fin"] == [])
ok("… puis effacée : elles y reviennent", garde_tout(lambda l: l.pop()) and vues(2) == (["a3 corrigé", "a3 second"], ["n3 un", "n3 deux"], [], []) and le(sid)["fin"] == ["f1", "f2", "f3"])
edite(sid, lambda s: s["etapes"][2].update(entre=["reste"]))
envoie(sid)
M.appels.clear()
ok("… des lignes laissées dans sa transition (l'étape d'après retirée) : à leur place là-bas, avant la fin",
   [x[0] for x in M.flat(i)][-6:] == ["n3 un", "n3 deux", "reste", "f1", "f2", "f3"] and calme())

# le même message deux fois
zero(creer=True)
sid = fiche("61. DEUX FOIS · ONLYCHAT", [("un", 9, ["1"], ["ok", "t"]), ("deux", 9, ["2"], ["ok"]), ("trois", 9, ["3"])])
edite(sid, lambda s: [e.update(apres=[am("ok", 50 + n), am("ok", 60 + n)], nego=["ok"]) for n, e in enumerate(s["etapes"])])
envoie(sid)
i = copie(sid)
M.appels.clear()
ok("le même message dans toutes les cases : chaque exemplaire part, une fois", [x[0] for x in M.flat(i)].count("ok") == 11 and calme())
ok("… l'un d'eux corrigé là-bas dans la négociation : c'est elle qui change, pas un après-média",
   garde_tout(lambda l: l[3].update(text="négo corrigée")) and vues(0) == (["ok", "ok"], ["négo corrigée"], [], ["ok", "t"]) and ss.etat_de(le(sid)) == "pareil")
ok("… un après-média retiré là-bas : il en reste un", garde_tout(lambda l: l.pop(1)) and vues(0)[0] == ["ok"] and vues(0)[1:] == (["négo corrigée"], [], ["ok", "t"]))

# un brouillon en cours
quatre()
edite(sid, lambda s: (s["etapes"][0]["entre"].append("à moi"), s["etapes"][0]["nego"].append("négo à moi"), s["etapes"][1]["apres"].append(am("a2 à moi", 77))))
ok("gardé ici seulement : un après-média ou une négociation ajoutés ne partent pas", etat(sid)["etat"] == "brouillon" and not M.ecritures())
la_dit("a1 premier")["text"], la_dit("n1 un")["text"] = "a1 corrigé pendant le brouillon", "n1 corrigée pendant le brouillon"
relit()
ok("… corrigés là-bas pendant ce temps : suivis à leur place, dans leur case, sans toucher au brouillon",
   delais(0)[0] == ("a1 corrigé pendant le brouillon", 11, 1, True) and vues(0)[1] == ["n1 corrigée pendant le brouillon", "n1 deux", "négo à moi"] and vues(0)[3] == ["t1", "à moi"]
   and vues(1)[0] == ["a2 premier", "a2 second", "a2 à moi"] and etat(sid)["etat"] == "brouillon" and not M.ecritures())
envoie(sid)
M.appels.clear()
ok("… envoyé : les deux versions sont là-bas", "a2 à moi" in [x[0] for x in M.flat(i)] and "a2 à moi" in chez_oc() and "négo à moi" not in chez_oc() and calme())
x_ = smp.extrait(le(sid))
ok("la version mise de côté pendant un brouillon porte les quatre cases", smp.voulu(x_, {}) == smp.voulu(le(sid), {}) and x_["etapes"][0]["nego"] and x_["etapes"][0]["apres"][0]["texte"])
edite(sid, lambda s: s["etapes"][0]["apres"][0].update(delai=99))
ok("un délai changé : MyPuls ne le connaît pas, rien à lui envoyer ; OnlyChat, si", etat(sid)["etat"] == "pareil" and not le(sid).get("brouillon") and ss.etat_de(le(sid)) == "a_envoyer")

# blancs au bord, message sans texte, trop long
quatre()
d = ss.lire("emma")
d["scripts"][sid]["etapes"][0]["apres"][0]["texte"] = "a1 premier \n"
d["scripts"][sid]["etapes"][0]["apres"].insert(1, am("", 5, "8"))
ss._ecrire("emma", d)
M.appels.clear()
ok("un blanc au bord d'un après-média, un média sans texte : rien à écrire là-bas", calme())
ok("… une ligne corrigée à côté : le blanc reste (la fiche ne passe pas « à envoyer » pour rien), le média sans texte garde sa place",
   garde_tout(lambda l: la_dit("n1 un").update(text="n1 bis")) and [(p["texte"], p["delai"]) for p in le(sid)["etapes"][0]["apres"]] == [("a1 premier \n", 11), ("", 5), ("a1 second", 21)])
quatre()
ok("un texte trop long pour un après-média, écrit là-bas entre deux : il reste entier, aux chatteurs",
   garde_tout(lambda l: l.insert(3, M.etape("x" * 1200))) and "x" * 1200 in sum(vues(0)[1:], []) and "x" * 1200 not in vues(0)[0])
edite(sid, lambda s: None)
ok("… et l'enregistrement ne le coupe pas", calme())
edite(sid, lambda s: s["etapes"][1]["nego"].__setitem__(0, "y" * 1501))
ok("une négociation trop longue pour MyPuls : dit, avec le bon numéro d'étape", any("après l’étape 2" in x and "1501" in x for x in smp.refus(le(sid), smp.voulu(le(sid), {}))))

# la copie éteinte : rien n'est écrit là-bas
zero()
sid = fiche("62. ETEINT · ONLYCHAT", QUATRE)
edite(sid, lambda s: s["etapes"][0].update(apres=[am("a")], nego=["n"]))
envoie(sid)
relit()
ok("« Copier aussi sur MyPuls » éteint : l'après-média part chez OnlyChat, rien n'est écrit là-bas", '"a"' in chez_oc() and not M.ecritures() and not M.scripts)

# relié par le nom, réuni, repris d'OnlyChat : jamais deux fois la même ligne
zero()
sid = fiche(NUIT, [("un", 10, ["1"], ["t"]), ("deux", 10, ["2"])])
edite(sid, lambda s: (s["etapes"][0].update(apres=[am("a", 44)], nego=["n"]), s["etapes"][1].update(apres=[am("z", 45)])))
envoie(sid)
i = M.pose(NUIT, [("un", 10, ["1"]), ("a", 0, []), ("n", 0, []), ("t", 0, []), ("deux", 10, ["2"]), ("z", 0, []), ("fin", 0, [])])
smp.reglage("emma", True)
M.appels.clear()
ok("relié par le nom à un script qui porte déjà ces messages : chacun dans sa case, une fois, délais gardés, rien d'écrit",
   calme() and vues(0) == (["a"], ["n"], [], ["t"]) and delais(1) == [("z", 45, 0, True)] and le(sid)["fin"] == ["fin"] and ss.etat_de(le(sid)) == "pareil")
zero()
i = M.pose(NUIT, [("un", 10, ["1"]), ("a", 0, []), ("t", 0, []), ("deux", 10, ["2"]), ("z", 0, []), ("fin", 0, [])])
F.pose({"name": "50. NUIT", "description": "", "strictCooldownAfterFullBuy": False, "scriptTimeoutHours": 1.5,
        "steps": [{"message": m, "price": 1000, "mediaIds": [f"oc{k}"], "preMediaText": "", "hasDiscount": False, "discountedPrice": 0, "approxMessagesToNextStep": "normal",
                   "autoAdvanceAfterPaid": False, "waitBeforeVideo": True, "postMessages": [{"order": 0, "text": a, "delaySeconds": 40 + k, "mediaIds": []}]}
                  for k, (m, a) in enumerate((("un", "a"), ("deux", "z")), 1)]})
relit()
sid = next(iter(ss.lire("emma")["scripts"]))
M.appels.clear()
smp.reglage("emma", True)
if le(sid).get("conflit"):
    muet(ss.agir, "emma", "garder", sid, "onlychat")
ok("la copie de MyPuls d'abord, puis le script d'OnlyChat qui dit les mêmes après-médias : pas en double chez les chatteurs",
   len(ss.lire("emma")["scripts"]) == 1 and calme() and vues(0) == (["a"], [], [], ["t"]) and [x[:2] for x in delais(1)] == [("z", 42)] and le(sid)["fin"] == ["fin"])

# --- les défauts de la relecture (01/01/2027)
# 1. un après-média ou une négociation pas encore là-bas : les chauffes que l'équipe y retouche gardent leur place
for quoi_, faire_ in (("ajoutés", lambda e: (e["apres"].append(am("à moi", 77)), e["nego"].insert(1, "négo à moi"))),
                      ("corrigés", lambda e: (e["apres"][1].update(texte="a1 récrit ici"), e["nego"].__setitem__(0, "n1 récrite ici"))),
                      ("retirés", lambda e: (e["apres"].pop(0), e["nego"].pop()))):
    quatre()
    edite(sid, lambda s: s["etapes"][0].update(entre=["c1", "c2", "t1"], chauffe=["c1", "c2"]))
    envoie(sid)
    edite(sid, lambda s: faire_(s["etapes"][0]))
    tete_ = vues(0)[:2]
    M.appels.clear()
    la_dit("c1")["text"] = "c1 corrigée"
    relit()
    ok(f"gardés ici, des après-médias et des négociations {quoi_} ; une chauffe corrigée sur MyPuls reste une chauffe, à sa place", vues(0) == (*tete_, ["c1 corrigée", "c2"], ["t1"]))
    L_ = M.scripts[i]["steps"]
    L_.insert(L_.index(la_dit("c1 corrigée")), L_.pop(L_.index(la_dit("c2"))))
    relit()
    ok("… deux chauffes inversées là-bas : suivies", vues(0) == (*tete_, ["c2", "c1 corrigée"], ["t1"]) and not M.ecritures())
    envoie(sid)
    ok("… et l'envoi ne réécrit pas l'ordre de l'équipe", "reorder_script_steps" not in [o for o, _ in M.ecritures()] and M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")

# 2. la dernière étape retirée ici, puis « Prendre celle de MyPuls »
for de_plus_ in (False, True):
    quatre()
    edite(sid, lambda s: s["etapes"].pop())
    M.scripts[i]["steps"][1]["price"] = 12
    if de_plus_:
        M.scripts[i]["steps"].append(M.etape("quatre", 40, ["4"]))
    relit()
    conflit_ = bool(le(sid)["mp"].get("conflit"))
    muet(ss.agir, "emma", "garder_mp", sid, "mypuls")
    M.appels.clear()
    ok("dernière étape retirée ici, puis la version de MyPuls prise : elle revient avec toutes ses lignes, dans l'ordre" + (", même suivie là-bas d'une étape neuve" if de_plus_ else ""),
       conflit_ and [x[0] for x in M.flat(i)][-7 - de_plus_:][:7] == ["trois", "a3 premier", "a3 second", "n3 un", "n3 deux", "f1", "f2"] and not le(sid)["orphelins"] and calme())

# 3. l'étape 1 descendue sous la 2, dont la négociation est réécrite
zero(creer=True)
sid = fiche("63. GLISSE · ONLYCHAT", [("un", 5, ["1"]), ("deux", 10, ["2"]), ("trois", 15, ["3"])])
edite(sid, lambda s: (s["etapes"][0].update(apres=[am("regarde bien", 40, "9")]), s["etapes"][1].update(nego=["je te le fais à 8"])))
envoie(sid)
i = copie(sid)
L_ = M.scripts[i]["steps"]
L_[:] = [L_[1], L_[2], L_[0], L_[3], L_[4]]
L_[3]["text"] = "ok 7 et c'est tout"
M.appels.clear()
relit()
ok("l'étape 1 descendue là-bas sous une négociation réécrite : celle-ci ne prend pas la place de l'après-média parti dans la préchauffe",
   le(sid)["debut"] == ["regarde bien"] and not any(e["apres"] for e in le(sid)["etapes"]) and "ok 7 et c'est tout" in sum(vues(1)[1:], []) and calme())

# 4. « Garder celle de YouLab » : ce que l'équipe a ajouté vient quand même
for texte_ in ("ok", "hé"):
    zero(creer=True)
    sid = fiche("64. GARDE · ONLYCHAT", [("un", 5, ["1"]), ("deux", 10, ["2"])])
    edite(sid, lambda s: s["etapes"][1].update(apres=[am("ok", 40)], nego=["n"]))
    envoie(sid)
    i = copie(sid)
    edite(sid, lambda s: s["etapes"][0].update(prix=7))
    L_ = M.scripts[i]["steps"]
    L_.insert(3, M.etape(texte_))
    L_.append(M.etape("trois", 3, ["3"]))
    relit()
    conflit_ = bool(le(sid)["mp"].get("conflit"))
    muet(ss.agir, "emma", "garder_mp", sid, "site")
    ok(f"« {texte_} » ajouté là-bas sous le dernier après-média, et une étape après ; la version d'ici gardée : il vient quand même, aux chatteurs",
       conflit_ and [x[0] for x in attendu(sid)].count(texte_) == 1 + (texte_ == "ok") and [x[:2] for x in delais(1)] == [("ok", 40)])

# 5 et 6. corrigée ET changée de place entre deux lectures
def bouge(vieux, neuf, devant):
    """Là-bas : un mot corrigé, et la ligne posée devant celle-là."""
    l, x = M.scripts[i]["steps"], la_dit(vieux)
    x["text"] = neuf
    l.remove(x)
    l.insert(l.index(la_dit(devant)), x)


def parlant():
    """Une étape dont les messages ont la longueur des vrais."""
    global i, sid
    zero(creer=True)
    sid = fiche("65. BOUGE · ONLYCHAT", [("un", 9, ["1"], ["tu veux voir la suite bb ?"]), ("deux", 20, ["2"])], ["tu fais quoi mon coeur ?"])
    edite(sid, lambda s: s["etapes"][0].update(apres=[am("alors tu en penses quoi ?", 20), am("dis moi ce que tu me ferais là", 240, "9")], nego=["allez, je te la laisse à 7 euros"]))
    envoie(sid)
    i = copie(sid)


for vieux_, neuf_ in (("allez, je te la laisse à 7 euros", "allez, je te la laisse à 8 euros"), ("tu veux voir la suite bb ?", "tu veux voir la suite mon coeur ?"), ("tu fais quoi mon coeur ?", "tu fais quoi là mon coeur ?")):
    parlant()
    ok(f"« {vieux_} » corrigée là-bas et montée entre deux après-médias, d'un coup : elle n'en devient pas un",
       garde_tout(lambda l: bouge(vieux_, neuf_, "dis moi ce que tu me ferais là")) and neuf_ not in vues(0)[0] and neuf_ in sum(vues(0)[1:], []))
parlant()
ok("… la négociation corrigée sans bouger, un après-média descendu dessous : pareil",
   garde_tout(lambda l: (la_dit("allez, je te la laisse à 7 euros").update(text="allez, je te la laisse à 8 euros"), bouge("alors tu en penses quoi ?", "alors tu en penses quoi ?", "tu veux voir la suite bb ?")))
   and delais(0) == [("dis moi ce que tu me ferais là", 240, 1, True)] and vues(0)[1] == ["allez, je te la laisse à 8 euros"])
parlant()
ok("un après-média corrigé là-bas et passé devant l'autre, d'un coup : il garde son délai, son média et son numéro",
   garde_tout(lambda l: bouge("dis moi ce que tu me ferais là", "dis moi ce que tu me ferais ici", "alors tu en penses quoi ?")) and delais(0) == [("dis moi ce que tu me ferais ici", 240, 1, True), ("alors tu en penses quoi ?", 20, 0, True)])

# 7. la fenêtre « Ce qui part sur OnlyChat » dit les textes
quatre()
la_dit("a1 second")["text"] = "écrit par l'équipe"
relit()
r = muet(ss.envoyer, "emma", sid, le(sid)["v"], True)
ok("un après-média réécrit par l'équipe : la fenêtre montre le texte d'avant et celui qui part, pas « 2 → 2 »",
   r["changes"] == [{"ou": 1, "quoi": "apres", "avant": {"texte": "a1 second", "delai": 21, "medias": 0}, "apres": {"texte": "écrit par l'équipe", "delai": 21, "medias": 0}}])

# 8. passé aux chatteurs là-bas, puis rendu par « Garder celle d'OnlyChat »
quatre()
L_ = M.scripts[i]["steps"]
L_.insert(5, L_.pop(2))
relit()
parti_ = "a1 premier" in sum(vues(0)[1:], [])
next(iter(F.scripts.values()))["description"] = "retouchée sur OnlyChat"
relit()
conflit_ = bool(le(sid).get("conflit"))
muet(ss.agir, "emma", "garder", sid, "onlychat")
relit()
M.appels.clear()
ok("un après-média que l'équipe a passé aux chatteurs, puis « Garder celle d'OnlyChat » : il redevient un après-média, une seule fois",
   parti_ and conflit_ and delais(0) == [("a1 premier", 11, 1, True), ("a1 second", 21, 0, True)] and [x[0] for x in M.flat(i)].count("a1 premier") == 1 and calme())
zero(creer=True)
sid = fiche("66. EXPRES · ONLYCHAT", [("un", 9, ["1"], ["ok", "t"]), ("deux", 9, ["2"])])
edite(sid, lambda s: s["etapes"][0].update(apres=[am("ok", 50)]))
envoie(sid)
i = copie(sid)
edite(sid, lambda s: s["etapes"][0].update(apres=[]))
next(iter(F.scripts.values()))["description"] = "retouchée sur OnlyChat"
relit()
muet(ss.agir, "emma", "garder", sid, "onlychat")
ok("… le même message écrit exprès dans les deux cases : les deux restent", vues(0) == (["ok"], [], [], ["ok", "t"]))

# 9. ajouté et laissé vide
quatre()
edite(sid, lambda s: (s["etapes"][0]["apres"].append(am("")), s["etapes"][0]["apres"].insert(1, am("", 5, "8")), s["etapes"][0]["nego"].append("")))
ok("un message d'après ajouté et laissé vide s'en va à l'enregistrement, comme dans les autres cases ; un média sans texte reste",
   [p["texte"] for p in le(sid)["etapes"][0]["apres"]] == ["a1 premier", "", "a1 second"] and vues(0)[1] == N1)


class Liste:
    """MyPuls réduit à sa liste de messages, pour essayer l'aller et le retour seuls."""
    def __init__(self, s):
        self.n, self.l = 1000, []
        for w in smp.voulu(s, {})["lignes"]:
            self.l.append(self.etape(w["texte"], w["medias"]))
            if "cle" in w:
                next(e for e in s["etapes"] if e["cle"] == w["cle"])["mp_id"] = self.l[-1]["id"]

    def etape(self, t, medias=()):
        self.n += 1
        return {"id": str(self.n), "text": t, "price": 0, "media_ids": list(medias)}

    def lire(self):
        return ss._de_mypuls({"id": 1, "name": "x"}, {"steps": self.l}) or ss._vide("x")


def quatre_au_hasard(n):
    """Des gestes là-bas, un brouillon ici une fois sur deux : rien de perdu, rien en double, l'ordre de MyPuls, et aucune ligne des chatteurs chez OnlyChat."""
    for g in range(n):
        r = random.Random(g)
        s, k = ss._vide("x"), [0]

        def mot(p):
            k[0] += 1
            return f"{p}{k[0]} " + "".join(r.choice("abcdefgh ") for _ in range(12)).strip()
        for q in range(r.randint(1, 4)):
            e = ss._etape(f"étape {q}", 0, [str(q + 1)], [mot("t") for _ in range(r.randint(0, 3))])
            e.update(nego=[mot("n") for _ in range(r.randint(0, 2))], apres=[am(mot("a"), r.randint(1, 99), *["9"] * r.randint(0, 1)) for _ in range(r.randint(0, 4))],
                     chauffe=e["entre"][:r.randint(0, len(e["entre"]))])
            s["etapes"].append(e)
        s["debut"], s["fin"] = [mot("d")], [mot("f") for _ in range(r.randint(0, 2))]
        smp.fin_unique(s)
        ss._cases({"scripts": {"x": s}})
        la = Liste(s)
        base, tel = ss._vu(la.lire()), copy.deepcopy(s)
        ss._suivre(s, la.lire(), {}, base)
        if s != tel:
            return g, "relu sans changement, la fiche a bougé"
        e = r.choice(s["etapes"])
        moi = r.choice([None, None, "nego", "entre", "apres"])
        if moi:
            e[moi].append(am("moi", 77) if moi == "apres" else "moi")
        for _ in range(r.randint(1, 3)):
            avant, l = copy.deepcopy(s), la.l
            for _ in range(r.choice([1, 1, 3])):
                j, geste = r.randrange(len(l)), r.randrange(7)
                if geste <= 1 and not l[j]["media_ids"]:
                    l[j]["text"] = l[j]["text"][:-3] + " bis" if geste else mot("eux")
                elif geste == 2:
                    l.insert(r.randint(0, len(l)), la.etape(mot("eux")))
                elif geste == 3 and not l[j]["media_ids"] and len(l) > 2:
                    l.pop(j)
                elif geste == 4:
                    l.insert(r.randint(0, len(l) - 1), l.pop(j))
                elif geste == 5 and l[j]["media_ids"] and sum(1 for x in l if x["media_ids"]) > 1:
                    l.pop(j)
                elif geste == 6:
                    l.insert(r.randint(0, len(l)), la.etape(mot("eux"), ["55"]))
            sm = la.lire()
            ss._suivre(s, sm, {}, base)
            ss._cases({"scripts": {"x": s}})
            base = ss._vu(sm)
            ici, eux = [w["texte"] for w in smp.voulu(s, {})["lignes"]] + s["orphelins"], [x["text"] for x in l]
            # (un après-média ou une négociation gardé ici n'empêche pas de suivre l'ordre de MyPuls, à sa place ; une ligne d'une autre case, si)
            tenu = not moi or any("moi" in [p["texte"] for p in e["apres"]] + e["nego"] for e in avant["etapes"])
            if (tenu and [x for x in ici if x != "moi"] != eux) or any(ici.count(x) != 1 for x in eux) or (moi and "moi" not in ici):
                return g, "perdu, en double, ou dans un autre ordre", eux, ici
            vieux = {p["texte"]: p for e in avant["etapes"] for p in e["apres"]}
            dit = {x for e in avant["etapes"] for x in e["nego"] + e["entre"]} | {*avant["debut"], *avant["fin"], *avant["orphelins"]}
            for p in [p for e in s["etapes"] for p in e["apres"]]:
                v = vieux.get(p["texte"])
                if p["texte"] in dit or (v and (v["delai"], v["medias"]) != (p["delai"], p["medias"])):
                    return g, "une ligne des chatteurs est devenue un après-média, ou un délai s'est perdu", p
    return None


r_ = quatre_au_hasard(4000)
ok(f"de 4 000 scripts retouchés au hasard sur MyPuls : rien de perdu ni en double, son ordre, et rien des chatteurs chez OnlyChat ({r_})", r_ is None)
zero()

# --- Avant les douze scripts : redémarrage seul, sans deuxième clic
def reprise_seule(neuf):
    n, rates = 0, []
    while True:
        zero(creer=True)
        if neuf:
            sid = fiche(NUIT, TROIS, ["salut"], ["fin"])
        else:
            i, sid = lie(etapes=[("idem", 1, ["1"]), ("à retirer", 3, ["3"]), ("idem", 2, ["2"])])
            def modifie(s):
                s["nom"] = "51. NUIT · ONLYCHAT"
                a, _, b = s["etapes"]
                a.update(prix=9, medias=[{"src": "mym", "id": x} for x in ("6", "5")])
                s["etapes"] = [b, ss._etape("idem", 2, ["2"], ["idem"]), a]
            edite(sid, modifie)
        veut = attendu(sid)
        # Demande déjà sur disque. FIL encadre chaque écriture du fichier et chaque appel.
        d = ss.lire("emma")
        s = d["scripts"][sid]
        s.pop("brouillon", None)
        s["porte"] = {"demande": H.time()}
        ss._ecrire("emma", d)
        FIL.reste = n
        try:
            muet(smp.passage, "emma")
            FIL.reste = None
            break
        except Coupure:
            redemarre()
        H.sleep(200)
        muet(smp.demarrer)
        if (len(M.scripts) != 1 or not le(sid).get("mp") or M.flat(copie(sid)) != veut
                or etat(sid)["etat"] != "pareil" or M.fautes or M.scripts[copie(sid)]["active"]):
            rates.append(n)
        n += 1
    ok(f"reprise seule après {n} coupures, création={neuf}, échecs {rates}", n > 20 and not rates and M.flat(copie(sid)) == veut)


reprise_seule(True)
reprise_seule(False)

zero(creer=True, paires={str(n): f"oc{n}" for n in range(1, 61)})
sid = fiche(NUIT, [("même", n + 5, [str(n * 4 + j) for j in (4, 2, 1, 3)]) for n in range(15)], ["pré"], ["fin"])
edite(sid, lambda s: s["etapes"][4].update(apres=[am("public", 45)], nego=["secret"], entre=["chaud", "suite"], chauffe=["chaud"]))
envoie(sid)
ok("15 étapes, 60 médias ordonnés et cases bleues", M.flat(copie(sid)) == attendu(sid) and "public" in chez_oc()
   and all('"' + t + '"' not in chez_oc() for t in ("pré", "secret", "chaud", "suite", "fin")))
M.appels.clear()
edite(sid, lambda s: s["etapes"][8]["medias"].append({"src": "oc", "id": "inconnu"}))
porte(sid)
ok("numéro absent à la neuvième étape, rien ne part", not M.ecritures() and "Étape 9" in etat(sid)["raison"])

for action in ("renommé", "déplacé", "effacé", "modifié", "éteinte"):
    zero(creer=True)
    i, sid = lie()
    edite(sid, lambda s: (s["etapes"][0].update(message="ici"), s["fin"].append("nouveau")))
    def intervient(faux, k):
        faux.autre = None
        x = faux.scripts[k]
        if action == "renommé":
            x["name"] = "Autre ONLYCHAT"
        elif action == "déplacé":
            x["steps"].reverse()
        elif action == "effacé":
            faux.scripts.pop(k)
        elif action == "modifié":
            x["steps"][3]["text"] = "ailleurs"
        else:
            smp.reglage("emma", False)
    M.autre = intervient
    porte(sid)
    redemarre()
    muet(smp.demarrer)
    ok(f"{action} pendant la copie, aucune autre écriture", len(M.ecritures()) == 1 and not M.fautes and etat(sid)["etat"] != "pareil")

zero()
i, sid = lie()
smp.reglage("emma", False)
smp.reglage("autre", True)
edite(sid, lambda s: s["etapes"][0].update(message="ici"))
envoie(sid)
porte(sid)
redemarre()
muet(smp.demarrer)
ok("seule une autre model est allumée, même une copie liée ne part pas", not M.ecritures() and not etat(sid)["attend"])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="ici"))
def ralentit(o, a):
    if o == "update_script_step":
        M.scripts[i]["steps"][1]["text"] = "correction manuelle"
        return "debit"
M.pannes = [ralentit]
porte(sid)
ok("limite de débit puis retouche manuelle, le texte de la collègue reste", textes(i)[1] == "correction manuelle" and not M.fautes)

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="ici"))
M.pannes = [lambda o, a: "perdue-avant" if o == "update_script_step" else None] * 3
porte(sid)
ok("trois pannes de suite, la quatrième écriture réussit sans intervention", M.flat(i) == attendu(sid) and etat(sid)["etat"] == "pareil")

zero(creer=True)
sid = fiche(NUIT, TROIS)
M.pannes = [lambda o, a: "perdue-apres" if o == "create_script" else None]
M.autre = lambda faux, k: (setattr(faux, "autre", None), next(iter(faux.scripts.values())).update(name="Renommé ONLYCHAT"))
envoie(sid)
ok("création renommée avant la réponse perdue, aucun deuxième script", len(M.scripts) == 1 and len(M.ecritures()) == 1 and etat(sid)["raison"])
H.t += 3600
redemarre()
muet(smp.demarrer)
porte(sid, essai=True)
relit()
ok("après le délai, la fiche demande de vérifier le titre et attend un vrai clic",
   etat(sid)["etat"] == "refus" and "Vérifie" in etat(sid)["raison"] and not etat(sid)["attend"] and len(M.ecritures()) == 1)

zero(creer=True)
sid = fiche(NUIT, TROIS)
M.autre = lambda faux, k: (setattr(faux, "autre", None), next(iter(faux.scripts.values())).update(name="Renommé ONLYCHAT"))
envoie(sid)
ok("renommé même avec la marque, le site ne touche plus à l'interrupteur", len(M.ecritures()) == 1 and M.scripts[copie(sid)]["active"])

quatre()
l = M.scripts[i]["steps"]
x = l.pop(4)
x["text"] = "CONFIDENTIEL"
l.insert(3, x)
relit()
envoie(sid)
ok("négociation réécrite et remontée parmi les messages d'après, jamais à OnlyChat", "CONFIDENTIEL" not in chez_oc() and "CONFIDENTIEL" in textes(i))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="premier"))
def croises(faux, k):
    faux.autre = None
    edite(sid, lambda s: s["etapes"][0].update(message="dernier"))
    porte(sid)
    edite(sid, lambda s: s["etapes"][0].update(message="brouillon"))
M.autre = croises
porte(sid)
ok("deux demandes croisées puis brouillon, seule la dernière envoyée reste", textes(i)[1] == "dernier" and etat(sid)["etat"] == "brouillon"
   and "brouillon" not in str(M.ecritures()))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="premier"))
def croise_oc(outil, a):
    if outil == "update_script":
        edite(sid, lambda s: s["etapes"][0].update(message="dernier"))
        porte(sid)
        edite(sid, lambda s: s["etapes"][0].update(message="brouillon"))
    return F(outil, a)
oc.appeler = croise_oc
envoie(sid)
oc.appeler = F
ok("retour tardif d'OnlyChat après un autre envoi et un brouillon, aucun retour en arrière", textes(i)[1] == "dernier" and etat(sid)["etat"] == "brouillon")

zero(creer=True)
i, sid = lie()
M.pose("Autre ONLYCHAT", [])
edite(sid, lambda s: s.update(nom="Autre ONLYCHAT"))
porte(sid)
ok("renommer ne crée pas deux scripts de même nom", not M.ecritures() and etat(sid)["etat"] == "refus")

for manque in ("absent", "double"):
    zero(creer=True)
    i, sid = lie()
    edite(sid, lambda s: s["debut"].clear())
    lignes = M.scripts[i]["steps"]
    if manque == "absent":
        lignes[0].pop("id")
    else:
        lignes[0]["id"] = lignes[1]["id"]
    porte(sid)
    ok(f"numéro de ligne {manque}, aucune suppression", not M.ecritures() and etat(sid)["raison"])

zero(creer=True)
sid = fiche(NUIT, TROIS)
def debit_creation(o, a):
    if o == "create_script":
        M.pose(NUIT, [("à elle", 0, ["1"])])
        return "debit"
M.pannes = [debit_creation]
envoie(sid)
ok("le nom a été pris pendant la pause de débit", len(M.scripts) == 1 and not M.fautes)

zero(creer=True)
i, sid = lie()
M.scripts[i]["active"] = True
edite(sid, lambda s: s["fin"].append("montré"))
v = le(sid)["v"]
relit()
edite(sid, lambda s: s["fin"].append("pas montré"))
# Deux onglets, l'un montre l'ancienne version, l'autre a déjà enregistré la suivante.
try:
    porte(sid, confirme=True)
except ss.Refus:
    pass
ok("aucune confirmation sans numéro de version", not M.ecritures() and le(sid)["v"] > v)

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["fin"].append("attend"))
M.pannes = [lambda o, a: {"erreur": "HTTP 429"} if o == "add_script_step" else None]
porte(sid)
ok("HTTP 429 est temporaire, la ligne finit par arriver", M.flat(i) == attendu(sid))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="attend"))
def coupe_au_debit(o, a):
    if o == "update_script_step":
        smp.reglage("emma", False)
        return "debit"
M.pannes = [coupe_au_debit]
porte(sid)
ok("éteinte pendant la pause de débit, pas de nouvel essai", len(M.ecritures()) == 1 and textes(i)[1] == "un")
smp.reglage("emma", True)
muet(smp.passage, "emma")
ok("rallumée, la demande reprend", M.flat(i) == attendu(sid))

quatre()
l = M.scripts[i]["steps"]
x = l.pop(4)
x.update(text="CONFIDENTIEL", title="t")
l[2] = x
relit()
envoie(sid)
ok("négociation réécrite à la place du premier après-média, même sans titre", "CONFIDENTIEL" not in chez_oc() and "CONFIDENTIEL" in textes(i))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="ici"))
def mauvais_numero(o, a):
    if o == "get_script":
        return {"script": {**M.scripts[i], "id": 999}, "steps": M.scripts[i]["steps"]}
mauvais_numero.reste = True
M.pannes = [mauvais_numero]
porte(sid)
ok("lecture d'un autre numéro de script, aucune écriture", not M.ecritures() and etat(sid)["raison"])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][1].update(promo=True, prix_promo=5))
envoie(sid)
ok("prix réduit reçu par OnlyChat, limite du prix unique MyPuls signalée", next(iter(F.scripts.values()))["steps"][1]["discountedPrice"] == 500
   and "réduit" in etat(sid)["raison"] and M.flat(i)[3][1] == 10)

# Les fonctions de l'écran, sans navigateur, avec les états réellement renvoyés.
smp.reglage("emma", False)
coupee = etat(sid)
smp.reglage("emma", True)
edite(sid, lambda s: s["fin"].append("à suivre"))
M.pannes = [f := lambda o, a: "debit" if o in M.ECRIT else None]
f.reste = True
porte(sid)
js_mp = Path(smp.__file__).with_name("scripts_app.js").read_text()
fonctions_mp = "\n".join(re.search(r"^  function " + nom + r"\([^\n]*?(?:\}$|\n.*?^  \}$)", js_mp, re.M | re.S)[0]
                         for nom in ("versMp", "attenteMp", "pastilleMp"))
def affiche_mp(p, active, pastilles=False):
    programme = js_mp[js_mp.index("  var FR_T"):js_mp.index("  var T = EN")] + fonctions_mp + """
function horsOC() { return false; }
function h(x) { return x; }
var D = {mypuls: {ici: true, creer: %s}}, T = FR_T;
var s = {marque: true, mp: {}, oc_id: "o", porte: %s};
var fr = pastilleMp(s);
T = EN_T;
console.log(JSON.stringify(%s ? [fr, pastilleMp(s)] : [versMp(s), attenteMp(s)]));
""" % (json.dumps(active), json.dumps(p), json.dumps(pastilles))
    return json.loads(subprocess.check_output(["node", "-e", programme], text=True))
ok("écran, copie éteinte même sur une fiche liée", affiche_mp(coupee, False) == [False, ""])
ok("écran, la raison de l'attente se lit dans la fiche", "limite le nombre" in affiche_mp(etat(sid), True)[1])

zero()
i, sid = lie()
smp.reglage("emma", False)
edite(sid, lambda s: s["fin"].append("à suivre"))
envoie(sid)
fr, en = affiche_mp(etat(sid), False, pastilles=True)
ok("fiche liée modifiée, la pastille dit que la copie est éteinte dans les deux langues",
   "Copie vers MyPuls éteinte" in fr and "Copying to MyPuls is off" in en and affiche_mp(etat(sid), False) == [False, ""])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="validé"))
def retour_oc(outil, a):
    if outil == "update_script":
        edite(sid, lambda s: s["etapes"][0].update(message="un"))
    return F(outil, a)
oc.appeler = retour_oc
envoie(sid)
oc.appeler = F
ok("retapé comme MyPuls pendant l'envoi OnlyChat, le brouillon reste ici", textes(i)[1] == "validé" and le(sid)["etapes"][0]["message"] == "un" and etat(sid)["brouillon"])

zero(creer=True)
sid = fiche(NUIT, TROIS)
autre = fiche("51. LIT · ONLYCHAT", TROIS)
def deux_creations(o, a):
    if o == "create_script":
        porte(autre)
        return "perdue-avant"
M.pannes = [deux_creations]
porte(sid)
ok("deux créations croisées dont la première sans réponse, chacune une fois", len(M.scripts) == 2 and M.flat(copie(sid)) == attendu(sid) and M.flat(copie(autre)) == attendu(autre))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s.update(nom="Nouveau ONLYCHAT"))
def renomme_pendant_liste(o, a):
    if o == "list_scripts":
        M.scripts[i]["name"] = "Manuel ONLYCHAT"
        return "debit"
M.pannes = [renomme_pendant_liste]
porte(sid)
ok("nom changé à la main pendant la vérification des doublons", M.scripts[i]["name"] == "Manuel ONLYCHAT" and not M.ecritures())

zero(creer=True)
sid = fiche(NUIT, TROIS)
def pris_pendant_debit(o, a):
    if o == "create_script":
        M.pose(NUIT, [], True)
        return "debit"
M.pannes = [pris_pendant_debit]
porte(sid)
ok("un homonyme vide créé par une collègue pendant la pause reste intact", len(M.ecritures()) == 1 and next(iter(M.scripts.values()))["active"])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="reçu"))
M.pannes = [lambda o, a: {"erreur": "HTTP 503"} if o == "get_script" else None, lambda o, a: {"scripts": []} if o == "list_scripts" else None]
porte(sid)
ok("une panne et une liste vide n'effacent pas la demande", textes(i)[1] == "reçu" and etat(sid)["etat"] == "pareil")

quatre()
edite(sid, lambda s: s["etapes"][0]["nego"].append("a1 premier"))
envoie(sid)
l = M.scripts[i]["steps"]
x = l.pop(6)
x["text"] = "très privé"
l.insert(3, x)
relit()
envoie(sid)
ok("négociation initialement identique à un après-média, le numéro les distingue", "très privé" not in chez_oc() and "très privé" in textes(i))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="validé"))
def avant_oc(outil, a):
    if outil == "get_script" and not le(sid).get("part"):
        edite(sid, lambda s: s["etapes"][0].update(message="un"))
    return F(outil, a)
oc.appeler = avant_oc
envoie(sid)
oc.appeler = F
ok("retapé comme MyPuls dès la première lecture OnlyChat, le brouillon reste ici", textes(i)[1] == "validé" and etat(sid)["brouillon"])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(message="validé"))
smp.reglage("emma", False)
porte(sid)
smp.reglage("emma", True)
muet(smp.passage, "emma")
ok("envoyer à la main quand la copie est coupée ne valide pas le brouillon", not M.ecritures() and etat(sid)["brouillon"])

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["fin"].append("validé"))
muet(ss.agir, "emma", "reglage_mypuls", "", False)
muet(ss.agir, "emma", "reglage_mypuls", "", "false")
envoie(sid)
ok("une chaîne de caractères n'allume pas la copie", not M.ecritures() and not smp.reglage("emma")["creer"])

zero(creer=True)
i = M.pose("Autre", [], True)
sid = fiche(NUIT, TROIS)
def ancien_renomme(o, a):
    if o == "create_script":
        M.scripts[i]["name"] = NUIT
        return "perdue-avant"
M.pannes = [ancien_renomme]
porte(sid)
ok("un ancien script renommé pendant la coupure ne doit pas être éteint", M.scripts[i]["active"] and len(M.ecritures()) == 1)

zero(creer=True)
sid = fiche(NUIT, TROIS)
autre = fiche(NUIT, TROIS[:1])
def perdu_en_retard(o, a):
    if o == "create_script":
        porte(autre)
        return "perdue-avant"
def arrive_en_retard(o, a):
    if o == "create_script" or H.t - debut_creation >= 120:
        M.pose(NUIT, [], True)
        return "perdue-apres"
debut_creation = H.t
M.pannes = [perdu_en_retard, arrive_en_retard]
porte(sid)
ok("deux demandes homonymes, un seul appel de création même si la première arrive en retard",
   len([o for o, _ in M.ecritures() if o == "create_script"]) == 1 and len(M.scripts) == 1 and M.flat(copie(sid)) == attendu(sid))

zero(creer=True)
sid = fiche(NUIT, TROIS)
i = M.pose("Ancien ONLYCHAT", [], True)
M.pannes = [lambda o, a: {"script": {"id": i}} if o == "create_script" else None]
porte(sid)
ok("numéro d'un ancien script dans la réponse de création, la fiche ne prend pas ce lien", not le(sid).get("mp") and M.scripts[i]["active"])

zero(creer=True)
i, sid = lie()
d = ss.lire("emma")
d["scripts"][sid]["mp"]["base"].pop("lignes_mp", None)
ss._ecrire("emma", d)
edite(sid, lambda s: s["etapes"][0].update(message="validé"))
envoie(sid)
relit()
ok("fiche d'avant les numéros des lignes bleues, pas de faux conflit", textes(i)[1] == "validé" and etat(sid)["etat"] == "pareil")

zero()
sids = [fiche(f"{n}. ESSAI · ONLYCHAT", TROIS, ["salut"]) for n in range(1, 13)]
for sid in sids:
    envoie(sid)
avant = not M.ecritures()
M.pannes = [lambda o, a: "perdue-avant" if o == "create_script" else None,
            lambda o, a: "perdue-apres" if o == "create_script" else None]
muet(ss.agir, "emma", "reglage_mypuls", "", True)
ok("douze fiches à l'activation, deux réponses perdues", avant and len(M.scripts) == 12 and not M.fautes
   and all(etat(s)["etat"] == "pareil" and M.flat(copie(s)) == attendu(s) and not M.scripts[copie(s)]["active"] for s in sids))

zero(creer=True)
i, sid = lie()
edite(sid, lambda s: s["etapes"][0].update(medias=[{"src": "mym", "id": str(k)} for k in range(1, 61)]))
porte(sid)
ok("60 médias sur une seule étape, refus avant toute écriture", not M.ecritures() and "60 médias" in etat(sid)["raison"])

# 1. La copie éteinte juste après create_script : le script vide, né allumé, ne doit pas rester allumé.
zero(creer=True)
sid = fiche(NUIT, TROIS)
M.autre = lambda faux, k: (setattr(faux, "autre", None), smp.reglage("emma", False))
envoie(sid)
relit()
redemarre()
muet(smp.demarrer)
relit()
x = next(iter(M.scripts.values()))
ok("copie éteinte juste après une création, le script vide ne reste pas allumé là-bas", not x["active"] and not x["steps"])

for changement in ("renommé", "rempli"):
    zero(creer=True)
    sid = fiche(NUIT, TROIS)
    def modifie_et_coupe(faux, k):
        faux.autre = None
        x = next(iter(faux.scripts.values()))
        if changement == "renommé":
            x["name"] = "Autre ONLYCHAT"
        else:
            x["steps"].append(faux.etape("à elle"))
        smp.reglage("emma", False)
    M.autre = modifie_et_coupe
    envoie(sid)
    ok(f"copie éteinte, le script neuf {changement} reste intact et l'écran dit pourquoi",
       M.scripts[copie(sid)]["active"] and len(M.ecritures()) == 1 and changement in affiche_mp(etat(sid), False)[1])

for changement in ("vide", "renommé", "rempli", "numéro incertain"):
    zero(creer=True)
    sid = fiche(NUIT, TROIS)
    _r, smp.REESSAIS = smp.REESSAIS, 0
    M.autre = lambda faux, k: (setattr(faux, "autre", None), smp.reglage("emma", False))
    M.pannes = [lambda o, a: "perdue-apres" if o == "create_script" else None]
    envoie(sid)
    x = next(iter(M.scripts.values()))
    if changement == "renommé":
        x["name"] = "Autre ONLYCHAT"
    elif changement == "rempli":
        x["steps"].append(M.etape("à elle"))
    elif changement == "numéro incertain":
        M.pannes = [lambda o, a: {"script": {**x, "id": 999}, "steps": []} if o == "get_script" else None] * 2
    H.t += 3600
    redemarre()
    muet(smp.demarrer)
    smp.REESSAIS = _r
    if changement == "vide":
        ok("réponse perdue et copie éteinte, seule l'extinction part au redémarrage",
           not x["active"] and not x["steps"] and M.ecritures()[1:] == [("update_script", {"creator_id": 1733, "script_id": x["id"], "active": False})])
    else:
        ok(f"réponse perdue et copie éteinte, script {changement} laissé intact et signalé",
           x["active"] and len(M.ecritures()) == 1 and etat(sid)["etat"] == "refus" and etat(sid)["raison"])

# 2. La création n'est pas passée (réponse perdue) et une collègue crée le sien dans la même minute.
zero(creer=True)
sid = fiche(NUIT, TROIS)
def perdue_et_collegue(o, a):
    if o == "create_script":
        M.pose("Relance du soir", [("salut", 0, [])])
        return "perdue-avant"
M.pannes = [perdue_et_collegue]
envoie(sid)
H.t += 3600
porte(sid)
relit()
ok("création perdue pendant qu'une collègue crée le sien, renvoyer le script le débloque", etat(sid)["etat"] == "pareil")
ok("la relance de la collègue reste intacte", len(M.scripts) == 2 and M.flat(101) == [("salut", 0, [])]
   and all(a.get("script_id") != 101 for o, a in M.ecritures()))

# =============================================================== le hasard ====
# Des suites qui mêlent : écrire sur le site, envoyer, relire, changer là-bas,
# trancher un choix, couper, redémarrer ; pendant ce temps MyPuls limite, perd
# des réponses, et quelqu'un y travaille entre deux écritures du site.

_MEM, FAUX = {}, set()


def devenue_apres(avant, s):
    """À chaque écriture de la fiche : ce qui n'aurait jamais dû devenir un après-média (il partirait chez OnlyChat), ou y a perdu son délai ou son média."""
    dit, d_apres = set(), {p["texte"].strip() for e in (avant or {}).get("etapes") or [] for p in e["apres"]}
    if avant:
        dit = {x.strip() for e in avant["etapes"] for x in e["nego"] + e["entre"]} | {x.strip() for k in ("debut", "fin", "orphelins") for x in avant[k]}
    for p in [p for e in s["etapes"] for p in e["apres"]]:
        x = p["texte"].strip()
        if x in dit - d_apres:
            yield f"« {x} », une ligne des chatteurs, est devenue un après-média"
        if x.startswith("après ") and (p["delai"], len(p["medias"])) != (40 + int(x[6:]), int(x[6:]) % 2):
            yield f"« {x} » a perdu son délai ou son média : {p}"


_reglages_disque = smp._reglages


def _memoire(oui):
    """Les suites au hasard gardent la fiche en mémoire (texte JSON, comme sur le
    disque) : deux mille suites écrivent des dizaines de milliers de fois."""
    _MEM.clear()
    if not oui:
        ss.lire, ss._ecrire, smp._reglages = _lire_disque, _ecrire_coupe, _reglages_disque
        return
    vide = _lire_disque("personne")

    def ecrire(cle, d):
        FIL()
        ss._cases(d)
        for sid, s in d["scripts"].items():
            FAUX.update(devenue_apres(json.loads(_MEM.get(cle) or "{}").get("scripts", {}).get(sid), s))
        _MEM[cle] = json.dumps(d)
        FIL()
    ss.lire = lambda cle: {**copy.deepcopy(vide), **json.loads(_MEM.get(cle) or "{}")}
    ss._ecrire = ecrire
    smp._reglages = lambda: json.loads(_MEM.get("_mypuls") or "{}")


class Suite:
    def __init__(self, graine):
        self.r, self.n, self.eux, self.otes, self.nous = random.Random(graine), 0, {}, set(), set()
        global M, F
        M, F = FauxMyPuls(), FauxOnlyChat()
        ss._MYPULS, oc.appeler = M, F
        redemarre()
        _MEM.clear()
        FAUX.clear()
        self.m = 0
        smp.ACTIF = True
        self.creer = self.r.random() < .8
        _MEM["_mypuls"] = json.dumps({"emma": {"creer": self.creer}})
        _MEM["emma"] = json.dumps({"paires": {str(n): f"oc{n}" for n in range(1, 40)}})
        self.voisin = M.pose("50. NUIT", [("à eux", 7, ["1"])], True)
        self.avant = copy.deepcopy(M.scripts[self.voisin])
        self.a = M.pose("50. NUIT · ONLYCHAT", [("s0", 0, []), ("s1", 0, ["1"]), ("s2", 0, []), ("s3", 10, ["2", "3"]), ("s2", 0, [])])
        relit()
        self.sids = [next(s["cle"] for s in ss.lire("emma")["scripts"].values())]
        self.sids.append(fiche("51. LIT · ONLYCHAT", [("b1", 0, ["4"], ["bleu"]), ("b2", 9.86, ["5"], ["bleu", "fin"])], ["début"]))

    def mot(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def sur_le_site(self):
        r, sid = self.r, self.r.choice(self.sids)
        if sid not in ss.lire("emma")["scripts"]:
            return

        def faire(s):
            for _ in range(r.randint(1, 3)):
                k, e = r.randrange(9), r.choice(s["etapes"]) if s["etapes"] else None
                if k == 0 and e:
                    e["message"] = self.mot("site")
                elif k == 1 and e:
                    e["prix"] = r.choice([0, 5, 9.86, 10, 14.5])
                elif k == 2 and e:
                    e["medias"] = [{"src": r.choice(["mym"]), "id": str(x)} for x in r.sample(range(1, 30), r.randint(1, 3))]
                elif k == 3:
                    s["etapes"].insert(r.randint(0, len(s["etapes"])), {**ss._etape(self.mot("neuve"), 0, [str(r.randint(1, 30))]), "cle": ""})
                elif k == 4 and len(s["etapes"]) > 1:
                    s["etapes"].remove(e)
                elif k == 5:
                    r.shuffle(s["etapes"])
                elif k == 6:
                    (e["entre"] if e and r.random() < .6 else s[r.choice(["debut", "fin"])]).append(r.choice(["bleu", "s2", self.mot("bleue")]))
                elif k == 7:
                    l = r.choice([s["debut"], s["fin"], *(x["entre"] for x in s["etapes"])])
                    if l:
                        l.pop(r.randrange(len(l)))
                elif k == 8 and e and r.random() < .3:
                    e["message"] = r.choice(["", "x" * 501])
            for e in s["etapes"]:               # (sans tirer un nombre de plus : les suites restent celles d'avant)
                e["chauffe"] = e["entre"][:self.n % (len(e["entre"]) + 1)]
                self.m += 1                     # … et des après-médias, des négociations : ajoutés, corrigés, retirés
                quoi, k = self.m % 7, self.m
                if quoi in (0, 3):
                    e["apres"].insert(k % (len(e["apres"]) + 1), {"id": "", "texte": f"après {k}", "delai": 40 + k, "medias": [{"src": "mym", "id": "9"}] * (k % 2)})
                elif quoi in (1, 5):
                    e["nego"].insert(k % (len(e["nego"]) + 1), "bleu" if k % 4 == 0 else f"négo {k}")
                elif quoi == 2 and e["apres"]:
                    e["apres"][k % len(e["apres"])].update(texte=f"après {k}", delai=40 + k, medias=[{"src": "mym", "id": "9"}] * (k % 2))
                elif quoi == 4 and len(e["nego"]) + len(e["apres"]) > 2:
                    (e["nego"] or e["apres"]).pop()
        self.nous |= {t for e in edite(sid, faire)["etapes"] for t in (e["message"], *e["entre"], *e["nego"], *(p["texte"] for p in e["apres"])) if t}

    def la_bas(self, faux=None, i=None):
        """Quelqu'un d'autre, sur MyPuls. Ses textes à lui ne doivent jamais se perdre."""
        r = self.r
        marques = [x for x in M.scripts.values() if x["id"] != self.voisin and (i is None or x["id"] == i)]
        if not marques:
            return
        x = r.choice(marques)
        k, e = r.randrange(8), r.choice(x["steps"]) if x["steps"] else None
        if k <= 1 and e:
            self.otes.add(e["text"])
            e["text"] = self.mot("eux")
            self.eux[e["text"]] = 1
        elif k == 2 and e and e["media_ids"]:
            e["price"] = r.choice([0, 7, 22])
        elif k in (3, 4):
            t = self.mot("eux")
            self.eux[t] = 1
            x["steps"].insert(r.randint(0, len(x["steps"])), M.etape(t, 0, [str(r.randint(1, 30))] if k == 3 else []))
        elif k == 5 and len(x["steps"]) > 1:
            self.otes.add(e["text"])
            x["steps"].remove(e)
        elif k == 6:
            r.shuffle(x["steps"])
        elif k == 7 and r.random() < .3:
            nom = x["name"].replace(" · ONLYCHAT", "") if r.random() < .5 else re.sub(r"( BIS)?( · ONLYCHAT)?$", " BIS · ONLYCHAT", x["name"], count=1)
            # (sauf un script encore vide que le site vient de créer sans en connaître le numéro :
            # rebaptisé à cet instant, plus rien ne dit que c'est le sien, il en crée un autre)
            if x["steps"] or str(x["id"]) in {(s.get("mp") or {}).get("id") for s in ss.lire("emma")["scripts"].values()}:
                x["name"] = nom

    def panne(self, outil, a):
        x = self.r.random()
        return "debit" if x < .03 else "perdue-avant" if x < .05 else "perdue-apres" if x < .08 and outil in M.ECRIT else None

    def geste(self):
        r, x = self.r, self.r.random()
        sid = r.choice(self.sids)
        la = sid in ss.lire("emma")["scripts"]
        if x < .35:
            self.sur_le_site()
        elif x < .65 and la:
            F.panne = r.random() < .15
            envoie(sid)
            F.panne = False
        elif x < .8:
            relit(r.random() < .5)
        elif x < .93:
            self.la_bas()
        elif la and (le(sid).get("mp") or {}).get("conflit"):
            muet(ss.agir, "emma", "garder_mp", sid, r.choice(["site", "mypuls"]))

    def jouer(self):
        r = self.r
        M.pannes = [self.panne]
        self.panne.__func__.reste = True
        M.autre = lambda faux, i: self.la_bas(faux, i) if r.random() < .04 else None
        for _ in range(r.randint(4, 9)):
            if r.random() < .3:
                FIL.reste = r.randint(0, 40)
            try:
                self.geste()
                FIL.reste = None
            except Coupure:
                redemarre()
                if r.random() < .5:
                    with contextlib.suppress(Coupure):
                        muet(smp.passage, "emma")
            if r.random() < .3:
                H.sleep(r.choice([5, 300, 900]))
        return self.finir()

    def finir(self):
        """Le calme revient : plus de panne, plus personne. Rend ce qui ne va pas."""
        M.pannes, M.autre, F.panne = [], None, False
        redemarre()
        for _ in range(4):
            H.sleep(700)
            relit()
        d = ss.lire("emma")
        faux = list(M.fautes)
        if M.scripts[self.voisin] != self.avant:
            faux.append("le voisin sans marque a changé")
        tout, texte = [x for x in M.scripts.values() if x["id"] != self.voisin], json.dumps(d, ensure_ascii=False)
        # (rempli par quelqu'un d'autre avant que le site ait pu l'éteindre : il est à eux, il reste comme ils l'ont laissé)
        if any(x["active"] and ss.marque(x["name"]) and not (x["steps"] and all(e["text"].startswith("eux") for e in x["steps"])) for x in tout):
            faux.append("un script est resté allumé")
        if len(tout) > 2 or len({x["name"] for x in tout}) < len(tout):
            faux.append(f"script en double : {[x['name'] for x in tout]}")
        if len(d["scripts"]) != 2:
            faux.append(f"{len(d['scripts'])} fiches")
        la_bas = {e["text"] for x in tout for e in x["steps"]}
        for t in self.eux:
            if t not in la_bas and t not in self.otes and json.dumps(t, ensure_ascii=False) not in texte:
                faux.append(f"« {t} », écrit là-bas, a disparu")
        faux += [f"« {t[:20]} », écrit ici, a disparu" for t in self.nous if json.dumps(t)[1:-1] not in json.dumps(d)]
        faux += sorted(FAUX) + F.fautes
        faux += [f"la chauffe n'est pas le début de ses lignes : {e}" for s in d["scripts"].values() for e in s["etapes"]
                 if "chauffe" in e and (not e["chauffe"] or e["entre"][:len(e["chauffe"])] != e["chauffe"])]
        self.etats = []
        for sid in self.sids:
            s, e = d["scripts"].get(sid), etat(sid) if sid in d["scripts"] else {"etat": "?"}
            self.etats.append(e["etat"])
            if e["etat"] == "pareil":
                i = copie(sid)
                veut, la = attendu(sid), M.flat(i)
                attente = list(s["orphelins"])
                for x in list(la):
                    if x[0] in attente and la.count(x) > veut.count(x):
                        attente.remove(x[0])
                        la.remove(x)
                if sorted(map(str, la)) != sorted(map(str, veut)) or (la != veut and not s["orphelins"]) or M.scripts[i]["name"] != s["nom"]:
                    faux.append(f"dit pareil, et ne l'est pas : {la} / {veut}")
            elif not e.get("raison"):
                faux.append(f"{e['etat']} sans raison")
            if e["etat"] == "en_cours":
                faux.append("encore « en cours » une fois le calme revenu : " + e["raison"])
            if e["etat"] == "sans_copie" and s.get("mp"):
                faux.append("sans copie alors qu'il en a une")
        return faux or self.au_bout()

    def au_bout(self):
        """Et rien n'est coincé : choix tranchés, tout renvoyé, chaque script
        finit pareil — sauf un refus qui demande de changer la fiche."""
        faux = []
        if not self.creer:
            if M.ecritures():
                faux.append("écriture pour une model éteinte")
            _MEM["_mypuls"] = json.dumps({"emma": {"creer": True}})
        for _ in range(3):
            for sid in self.sids:
                if (le(sid).get("mp") or {}).get("conflit"):
                    muet(ss.agir, "emma", "garder_mp", sid, self.r.choice(["site", "mypuls"]))
                H.sleep(700)
                M.confirmes.update(int(i) for i in [(le(sid).get("mp") or {}).get("id")] if i)    # (rempli et laissé allumé par quelqu'un : confirmé ici)
                porte(sid, confirme=True, v=le(sid)["v"])
            relit()
        for sid in self.sids:
            e = etat(sid)
            if e["etat"] not in ("pareil", "refus"):
                faux.append(f"coincé : {e}")
            if e["etat"] == "pareil" and not le(sid)["orphelins"] and M.flat(copie(sid)) != attendu(sid):
                faux.append("dit pareil au bout, et ne l'est pas")
            BOUT[e["etat"]] = BOUT.get(e["etat"], 0) + 1
            if e["etat"] == "refus":
                RAISONS[re.sub(r"\d+", "N", e["raison"])[:90]] = RAISONS.get(re.sub(r"\d+", "N", e["raison"])[:90], 0) + 1
        # tout est copié : relire, même après un redémarrage, n'écrit plus rien et ne change plus la fiche
        if all(etat(sid)["etat"] == "pareil" for sid in self.sids):
            avant = [fixe(sid) for sid in self.sids]
            M.appels.clear()
            for _ in range(2):
                redemarre()
                H.sleep(700)
                relit()
            if M.ecritures() or [fixe(sid) for sid in self.sids] != avant:
                faux.append(f"relu sans que rien ait changé : {M.ecritures()[:2]}, ou la fiche a bougé")
        return faux + M.fautes + sorted(FAUX) + F.fautes


BOUT, RAISONS = {}, {}
A, N = [int(x) for x in ("0-" + (sys.argv[1] if len(sys.argv) > 1 else "2000")).split("-")[-2:]]
SEULE = int(sys.argv[2]) if len(sys.argv) > 2 else None
debut, mauvais, compte, ecrits, coupes = vrai_temps.time(), [], {}, 0, 0
_memoire(True)
for g in range(A, N) if SEULE is None else [SEULE]:
    s = Suite(g)
    try:
        f = s.jouer()
    except Exception:                                              # noqa: BLE001
        import traceback
        f = [traceback.format_exc()[-900:]]
        s.etats = []
    ecrits += len(M.ecritures())
    for x in s.etats:
        compte[x] = compte.get(x, 0) + 1
    if f:
        mauvais.append(g)
        if len(mauvais) <= 5:
            print(f"   suite {g} :", *f[:4], sep="\n      ")
_memoire(False)
FIL.reste = None
ok(f"{N - A} suites au hasard : rien en double, rien de perdu, rien d'allumé, rien touché hors de la marque, et l'état dit pourquoi ({len(mauvais)} mauvaises : {mauvais[:12]})", not mauvais)
print(f"\n  hasard : {N - A} suites, {ecrits} écritures là-bas, états à la fin {compte}, tout tranché et renvoyé {BOUT}, {vrai_temps.time() - debut:.0f} s")

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
