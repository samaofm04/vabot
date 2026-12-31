# -*- coding: utf-8 -*-
"""tests_scripts_site.py — l'onglet Scripts contre un faux OnlyChat et un faux
MyPuls. Rien ne sort sur le réseau, rien n'est écrit dans le vrai data/.

    python tests_scripts_site.py
"""
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import flask
from PIL import Image

import onlychat_mcp as oc
import scripts_site as sc

OK = KO = 0


def ok(nom, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    if not vrai:
        print("  [ECHEC]", nom)


TMP = Path(tempfile.mkdtemp())
sc.DOSSIER, sc.VUES, oc.FICHIER_CLE = TMP, TMP / "vues", TMP / "cle.json"
# la table des créatrices (le « + ») : jamais celle du vrai data/. Deux
# créatrices US ajoutées comme par le « + » : Mia et Nina, OnlyFans seul.
import marche
import models_vault as mv
import safe_json
mv.FICHIER, mv.PHOTOS = TMP / "models_vault.json", TMP / "models_vault"
safe_json.write(mv.FICHIER, {"models": mv.BASE + [
    {"cle": "mia", "nom": "Mia", "comptes": [{"plateforme": "onlyfans", "pseudo": "Mia", "mypuls": 5001}]},
    {"cle": "nina", "nom": "Nina", "comptes": [{"plateforme": "onlyfans", "pseudo": "Nina", "mypuls": 5002}]}]})
_mk = safe_json.load(marche.FICHIER, {}) or {}
marche.FICHIER = TMP / "identity_market.json"
safe_json.write(marche.FICHIER, {**_mk, "mia": "us", "nina": "us"})
marche._CACHE.update(sig=None, data={})
CLE, CLE2 = "oc_live_" + "a" * 24, "oc_live_" + "b" * 24


class Faux:
    """OnlyChat en mémoire : les outils utilisés, avec ses propres ids."""

    def __init__(self):
        self.n, self.appels, self.scripts, self.dossiers, self.panne = 0, [], {}, [], None
        self.tous = []                  # (outil, champs envoyés) de toute la suite : `appels` est vidé en route
        # Comme le vrai (lu le 31/12/2026) : `mymMediaId` est un UUID de MYM,
        # jamais le numéro de MyPuls ; une photo n'a pas de durée ; la liste va
        # de la fiche la plus récente à la plus ancienne, toutes créées d'un coup.
        self.medias = {"dA": [self.fiche(f"oc{i}", i, 4, 27 if i == 3 else None) for i in range(4)],
                       "dB": [self.fiche(f"ob{i}", i, 6, {2: 12, 4: 40}.get(i)) for i in range(6)]}
        self.dossiers_medias = [{"id": "dA", "name": "SCRIPT BED VERT", "mediaCount": 4, "fromMym": True},
                                {"id": "dB", "name": "30. 🌛 NUIT", "mediaCount": 6, "fromMym": True}]
        self.descriptions, self.par, self.mortes, self.sans_lot = {}, [], set(), False
        self.chez = {CLE: ["cr1", "cr2", "tg1"], CLE2: ["of1", "of2", "cr2", "of9"]}

    @staticmethod
    def fiche(ident, rang, total, duree=None, jour="2026-12-20"):
        return {"id": ident, "type": "video" if duree else "photo", "mymMediaId": f"0d5f{rang:04d}-aaaa-4bbb-8ccc-{rang:012d}", "description": None,
                "imageUrl": "https://img.exemple/x.jpg", "duration": duree, "createdAt": f"{jour}T10:00:00.{100 + (total - rang) * 3:03d}Z", "mymStatus": "Ready"}

    def neuf(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def pose(self, args, vieux=None):
        etapes = []
        for i, e in enumerate(args["steps"]):
            etapes.append({"id": e.get("id") or self.neuf("st"), "message": e["message"].strip(), "price": e["price"], "hasDiscount": e.get("hasDiscount", False),
                           "discountedPrice": e.get("discountedPrice", 0), "order": e.get("order", i), "preMediaText": e.get("preMediaText") or None,
                           "approxMessagesToNextStep": e.get("approxMessagesToNextStep", "normal"), "autoAdvanceAfterPaid": e.get("autoAdvanceAfterPaid", False),
                           "waitBeforeVideo": e.get("waitBeforeVideo", True), "mediaFiles": [{"id": x} for x in reversed(e["mediaIds"])], "mediaOrder": e["mediaIds"],
                           "postMessages": [{"id": p.get("id") or self.neuf("pm"), "order": j, "text": p["text"], "delaySeconds": p["delaySeconds"],
                                             "mediaFiles": [{"id": x} for x in p["mediaIds"]], "mediaOrder": p["mediaIds"]} for j, p in enumerate(e.get("postMessages") or [])]})
        s = vieux or {"id": self.neuf("sc"), "isActive": False, "firstScriptToUse": False, "sendOrder": None, "folderId": args.get("folderId"),
                      "scriptGroupId": self.neuf("gr"), "createdAt": "2026-12-08T10:00:00.000Z", "hiddenBelowFirstTier": False}
        # pas d'updatedAt : le vrai OnlyChat n'en rend pas
        s.update(name=args.get("name", s.get("name")), description=args.get("description", ""), steps=etapes,
                 strictCooldownAfterFullBuy=args.get("strictCooldownAfterFullBuy", False), scriptTimeoutHours=args.get("scriptTimeoutHours", 1.5))
        if "hiddenBelowFirstTier" in args:
            s["hiddenBelowFirstTier"] = args["hiddenBelowFirstTier"]
        if "isActive" in args:          # un envoi qui le porterait allumerait (ou éteindrait) le script : voir le contrôle de fin
            s["isActive"] = bool(args["isActive"])
        self.scripts[s["id"]] = s
        return s

    def __call__(self, cle, corps):
        nom, a = corps["params"]["name"], corps["params"]["arguments"]
        self.appels.append((nom, copy.deepcopy(a)))
        self.tous.append((nom, sorted(a)))
        self.par.append((cle[-1], nom, a.get("creatorId")))
        if self.panne and self.panne[0] == nom:
            p, self.panne = self.panne[1], None
            if p == "apres":              # l'écriture passe, la réponse se perd
                getattr(self, "f_" + nom)(a)
            raise TimeoutError()
        if cle not in self.chez or cle in self.mortes or a.get("creatorId", self.chez[cle][0]) not in self.chez[cle]:
            r = {"content": [{"type": "text", "text": "Error 401 (unauthorized): Invalid or revoked API key."}], "isError": True}
        else:
            try:
                self.cle = cle
                r = {"content": [{"type": "text", "text": json.dumps(getattr(self, "f_" + nom)(a), ensure_ascii=False)}]}
            except KeyError as e:
                r = {"content": [{"type": "text", "text": f"Error 404 (not_found): {e} introuvable"}], "isError": True}
            except ValueError:            # une demande hors des limites : refusée avant d'être lue
                return 200, "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "Invalid request parameters"}}) + "\n\n"
        return 200, "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "result": r}, ensure_ascii=False) + "\n\n"

    def f_list_creators(self, a):
        # rangées par plateforme, sans champ `platform` : la forme du vrai depuis fin décembre 2026
        tous = {"cr1": ("Emmabrn", "mym"), "cr2": ("Autre", "onlyfans"), "of1": ("Lola ღ", "onlyfans"), "of2": ("Kiara", "onlyfans"),
                "of9": ("𝓂𝒾𝒶", "onlyfans"), "tg1": ("Jessie", "telegram")}
        out = {}
        for pf in ("mym", "onlyfans", "telegram"):
            l = [{"id": i, "name": tous[i][0], "aiEnabled": False} for i in self.chez[self.cle] if tous[i][1] == pf]
            out[pf] = {"data": l, "totalCount": len(l)}
        return out

    def f_list_scripts(self, a):
        l = [{k: v for k, v in s.items() if k != "steps"} for s in self.scripts.values()]
        return {"data": l[a["pageIndex"] * a["pageSize"]:][:a["pageSize"]], "total": len(l)}

    def f_get_script(self, a): return {"script": self.scripts[a["scriptId"]]}
    def f_list_script_folders(self, a): return {"folders": self.dossiers}
    def f_create_script(self, a): return {"script": self.pose(a)}
    def f_update_script(self, a): return self.pose(a, self.scripts[a["scriptId"]])
    def f_set_script_active(self, a): self.scripts[a["scriptId"]]["isActive"] = a["isActive"]; return {"ok": True}
    def f_set_first_script(self, a): self.scripts[a["scriptId"]]["firstScriptToUse"] = a["firstScriptToUse"]; return {}
    def f_move_script_to_folder(self, a): self.scripts[a["scriptId"]]["folderId"] = a["folderId"]; return {}
    def f_create_script_folder(self, a): self.dossiers.append({"id": self.neuf("fo"), "name": a["name"], "order": len(self.dossiers), "isActive": True}); return {}
    def f_list_folders(self, a): return copy.deepcopy(self.dossiers_medias)       # une liste nue, comme le vrai
    def f_list_media(self, a): return {"data": self.medias[a["folderId"]], "totalCount": len(self.medias[a["folderId"]])}
    def f_get_media_batch(self, a):
        # annonce « 100 max » ; le vrai refuse dès 21 sur OnlyFans (mesuré le 31/12/2026). Rend une liste nue.
        if len(a["mediaIds"]) > 20 or self.sans_lot:
            raise ValueError()
        return [x for l in self.medias.values() for x in l if x["id"] in a["mediaIds"]]
    def f_update_media(self, a): self.descriptions[a["mediaId"]] = a["description"]; return {}
    def f_list_vault_lists(self, a): return {"collections": [{"id": "900", "name": "SCRIPT BED VERT", "synced": False}]}
    def f_sync_media(self, a): return {}
    def f_generate_script_description(self, a): return {"description": "Texte de l'IA"}
    def f_duplicate_script(self, a): return {"script": self.pose({**a, "steps": []})}


F = Faux()
oc._poster = F


QUOTA, DECRITS = [99], set()


#: Les scripts de MyPuls : id -> {"name", "active", "updated_at", "description", "steps": [{"id", "text", "price", "media_ids"}]}
MP_SCRIPTS, MP_APPELS, MP_PANNE = {}, [], []
#: Les dossiers du vault en plus de « SCRIPT BED VERT » : id -> (nom, [(numéro, durée ou "", seconde du dépôt)]), du plus ancien au plus récent
MP_DOSSIERS = {"910": ("30. 🌛 NUIT", [("9100", "", 0), ("9101", "", 1), ("9102", "00:12", 2), ("9103", "", 3), ("9104", "00:40", 4), ("9105", "", 5)])}


def depot(i, duree, seconde, jour="2026-12-19"):
    return {"id": i, "type": "video" if duree else "photo", "duration": duree, "thumb_url": "https://img.exemple/y.jpg", "meta": {"description": None},
            "posted_at": f"{jour}T21:{seconde // 60:02d}:{seconde % 60:02d}+01:00"}


def faux_mypuls(outil, a):
    MP_APPELS.append((outil, dict(a)))
    if MP_PANNE and MP_PANNE[0][0] == outil:
        return {"erreur": MP_PANNE.pop(0)[1]}
    if outil == "list_media_collections":
        return {"collections": [{"id": "900", "name": "SCRIPT BED VERT ", "photos": 3, "videos": 1, "total": 4}, {"id": "901", "name": "8/26", "photos": 40, "videos": 0, "total": 40},
                                {"id": "902", "name": "1. 🌛 LIT/MARON", "photos": 2, "videos": 2, "total": 4}, {"id": "903", "name": "FEED", "photos": 1, "videos": 0, "total": 1}]
                + [{"id": k, "name": nom, "photos": sum(1 for x in l if not x[1]), "videos": sum(1 for x in l if x[1]), "total": len(l)} for k, (nom, l) in MP_DOSSIERS.items()]}
    if outil == "list_media":
        if a.get("collection_id") in MP_DOSSIERS:
            return {"media": [depot(*x) for x in reversed(MP_DOSSIERS[a["collection_id"]][1])], "next_cursor": None}
        # du plus récent au plus ancien, comme le vrai ; le dernier déposé est une vidéo
        return {"media": [depot(str(77000000 + i), "00:27" if i == 3 else "", i) for i in reversed(range(4))], "next_cursor": None}
    if outil == "list_scripts":
        return {"creator_id": a["creator_id"], "currency": "EUR", "scripts": [
            {"id": i, "name": x["name"], "active": x.get("active", False), "updated_at": x.get("updated_at", "2026-12-31T04:12:15+01:00"),
             "description": x.get("description", ""), "steps": len(x["steps"]), "paid_steps": sum(1 for e in x["steps"] if e["price"]),
             "paid_steps_total_price": sum(e["price"] for e in x["steps"])} for i, x in MP_SCRIPTS.items()]}
    if outil == "get_script":
        x = MP_SCRIPTS[a["script_id"]]
        return {"creator_id": a["creator_id"], "currency": "EUR", "script": {"id": a["script_id"], "name": x["name"], "description": x.get("description", "")},
                "steps": [{**e, "position": k, "title": f"1.{k}"} for k, e in enumerate(copy.deepcopy(x["steps"]))]}
    if outil == "generate_media_descriptions":
        if QUOTA[0] <= 0:
            return {"erreur": "quota du jour atteint"}
        QUOTA[0] -= 1
        DECRITS.update(a["media_ids"][:10])
        return {"done": len(a["media_ids"])}
    if outil == "get_media":
        return {"media": {"id": a["media_id"], "type": "photo", "thumb_url": "https://img.exemple/y.jpg", "url": "https://img.exemple/grand.jpg",
                          "meta": {"description": "vu " + a["media_id"]} if a["media_id"] in DECRITS else {}}}
    return {"erreur": "outil inconnu"}


b = io.BytesIO()
Image.new("RGB", (900, 1200), (90, 90, 95)).save(b, "JPEG")
sc._telecharger = lambda url: b.getvalue() if url.startswith("https://") else (_ for _ in ()).throw(sc.Refus("adresse"))

QUI = {"auth": True, "admin": True, "onglets": None}
app = flask.Flask(__name__)
sc.register(app, {"is_auth": lambda: QUI["auth"], "is_admin": lambda: QUI["admin"], "onglets": lambda: QUI["onglets"], "utilisateur": lambda: "admin",
                  "mypuls": faux_mypuls, "dire": lambda bon, m: flask.jsonify({"ok": bon, "dit": m}), "comptes": lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}}})
c = app.test_client()


def post(chemin, **corps):
    r = c.post("/scripts/" + chemin, json=corps)
    return r.status_code, r.get_json()


def etat(m="emma"):
    # la relecture part en fond : on attend qu'elle soit finie
    c.get("/scripts/etat?m=" + m)
    for _ in range(200):
        d = c.get("/scripts/etat?m=" + m).get_json()
        if not d["synchro"]["en_cours"]:
            return d
        time.sleep(.01)
    raise SystemExit("la relecture ne finit pas")


def relire():
    post("agir", m="emma", action="synchroniser")
    return etat()


def le(nom, d=None):
    return next(s for s in (d or etat())["scripts"] if s["nom"] == nom)


# --- sans clé : le site marche déjà avec le vault
d = etat()
ok("sans clé : MYM et OnlyFans séparés", [m["cle"] for m in d["models"]] == ["emma", "alicia", "lola", "lola-of", "amelia", "amelia-of", "julia", "julia-of", "mia-of", "nina-of"])
ok("Mia : OnlyFans seul, sans fiche MYM", [(m["nom"], m["plateforme"]) for m in d["models"] if m["cle"] == "mia-of"] == [("Mia", "onlyfans")])
# les pseudos tels que MyPuls les rendait le 30/12/2026 (acces_mypuls.comptes)
_avant = sc._COMPTES
sc._COMPTES = lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}, 3673: {"nom": "Lola ღ", "plateforme": "OF"},
                       5002: {"nom": "Nina ᢉ𐭩", "plateforme": "OF"}, 5001: {"nom": "𝓂𝒾𝒶", "plateforme": "OF"}}
ok("Mia reliée au compte MyPuls « 𝓂𝒾𝒶 » (5001), Nina au sien (5002), Lola OF au sien",
   sc._mypuls_id(sc.model("mia-of")) == 5001 and sc._mypuls_id(sc.model("nina-of")) == 5002 and sc._mypuls_id(sc.model("lola-of")) == 3673)
# le marché US n'est pas branché sur OnlyChat : tout vient de MyPuls
v_us = c.get("/scripts/vault?m=mia-of").get_json()
s_, r = post("ajouter", m="mia-of", nom="Essai US")
d_us = etat("mia-of")
ok("Mia : ses dossiers du vault MyPuls, et un script du site dit « seulement sur YouLab », pas « à envoyer sur OnlyChat »",
   [x["nom"] for x in v_us.get("dossiers") or []][:1] == ["SCRIPT BED VERT"] and s_ == 200
   and [x["etat"] for x in d_us["scripts"]] == ["prive"] and next(m for m in d_us["models"] if m["cle"] == "mia-of")["onlychat"] is False)
sc._COMPTES = _avant
ok("chaque model porte son marché : Mia et Nina US, le reste FR (MYM et OnlyFans)",
   {m["cle"]: m["marche"] for m in d["models"]} == {**{k: "fr" for k in ("emma", "alicia", "lola", "lola-of", "amelia", "amelia-of", "julia", "julia-of")},
                                                    "mia-of": "us", "nina-of": "us"})
# set_cookie, pas un en-tête Cookie : celui-là remplaçait aussi la session
c.set_cookie("va_market", "us")
eu, eu_emma = c.get("/scripts/etat").get_json(), c.get("/scripts/etat?m=emma").get_json()
c.set_cookie("va_market", "fr")
ef = c.get("/scripts/etat").get_json()
c.delete_cookie("va_market")
ok("drapeau US sans model demandée : la page s'ouvre sur Mia ; FR : sur Emma ; une model demandée reste la sienne",
   eu.get("model") == "mia-of" and ef.get("model") == "emma" and eu_emma.get("model") == "emma")
ok("pas de clé, pas d'appel", d["cle"] is False and not F.appels)
v = c.get("/scripts/vault?m=emma").get_json()["dossiers"]
ok("dossiers de script reconnus", [x["script"] for x in v] == [True, False, True, False, True])
s_, r = post("ajouter", m="emma", vault="900")
ok("ajout depuis le vault", s_ == 200 and le("SCRIPT BED VERT")["etat"] == "site")
ok("le même dossier deux fois : refusé", post("ajouter", m="emma", vault="900")[0] == 400)
ok("dossier inconnu : refusé", post("ajouter", m="emma", vault="zz")[0] == 400)
ok("model inconnue : refusée", post("ajouter", m="../x", nom="a")[0] == 400)
sid = r["cle"]
s = le("SCRIPT BED VERT")
s["etapes"] = [
    {"cle": "", "message": "coucou", "avant": "", "prix": 0, "promo": False, "prix_promo": 0, "medias": [], "rythme": "few", "suite": False, "attendre": True, "nego": ["SECRET NEGO", "SECRET PRIX"], "entre": ["SECRET ENTRE"], "apres": []},
    {"cle": "", "message": "la suite", "avant": "attends", "prix": "9,86", "promo": True, "prix_promo": 5, "medias": [{"src": "mym", "id": "77000003"}, {"src": "mym", "id": "77000001"}], "rythme": "zzz", "suite": True, "attendre": True, "entre": [],
     "apres": [{"texte": "alors", "delai": 15, "medias": []}]}]
s["debut"], s["fin"] = ["SECRET DEBUT"], ["SECRET FIN", "  "]
s_, r = post("enregistrer", m="emma", cle=sid, script=s)
x = le("SCRIPT BED VERT")
ok("enregistré ici", s_ == 200 and len(x["etapes"]) == 2 and x["etapes"][1]["prix"] == 9.86 and x["etapes"][1]["rythme"] == "normal")
ok("lignes vides retirées", x["fin"] == ["SECRET FIN"])
ok("ancienne version : refusée", post("enregistrer", m="emma", cle=sid, script=s)[0] == 400)
ok("envoi sans clé : refusé", post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)[0] == 400)

# --- la clé
def regle(quoi, **f):
    return c.post("/settings/onlychat/" + quoi, data=f).get_json()


ok("clé mal copiée", not regle("ajouter", cle="bonjour")["ok"] and not oc.cles())
ok("clé refusée, pas gardée", not regle("ajouter", cle="oc_live_" + "z" * 20)["ok"] and not oc.cles())
r = regle("ajouter", cle=" " + CLE + " ", nom="Dorian")
ok("clé gardée", r["ok"] and "Emmabrn" in r["dit"] and [k["cle"] for k in oc.cles()] == [CLE])
ok("la même clé deux fois : une ligne", regle("ajouter", cle=CLE)["ok"] and [k["nom"] for k in oc.cles()] == ["Dorian"])
ok("fichier de clé fermé", oct(oc.FICHIER_CLE.stat().st_mode)[-3:] == "600")
d = etat()
ok("la clé ne sort jamais", CLE not in json.dumps(d) and CLE not in sc.panneau_html() and "…aaaa" in sc.panneau_html())
ok("Emma reliée, l'autre model ajoutée", d["models"][0]["relie"] and d["models"][-1]["nom"] == "Autre" and not d["models"][1]["relie"])
ok("créatrices rangées par plateforme : lues, chacune avec la sienne",
   [(x["nom"], x["plateforme"]) for x in oc.cles()[0]["models"]] == [("Emmabrn", "mym"), ("Autre", "onlyfans")])
ok("Telegram laissé de côté (prix dans une autre unité), sans rien montrer", "Jessie" not in json.dumps(d["models"]) and "telegram" not in json.dumps(oc.cles()[0]["models"]))

# --- créer sur OnlyChat
F.appels.clear()
s_, r = post("envoyer", m="emma", cle=sid, v=x["v"], essai=True)
ok("essai : dit ce qui part, n'écrit rien", r["nouveau"] and len(r["changes"]) == 3 and not [n for n, _ in F.appels if not n.startswith(("get_", "list_"))])
s_, r = post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)
envoi = next(a for n, a in F.appels if n == "create_script")
ok("créé, sans écart", s_ == 200 and r["envoye"] and r["ecarts"] == [])
ok("prix en centimes", [e["price"] for e in envoi["steps"]] == [0, 986] and envoi["steps"][1]["discountedPrice"] == 500)
ok("médias du vault traduits, dans l'ordre", envoi["steps"][1]["mediaIds"] == ["oc3", "oc1"])
ok("les messages des chatteurs ne partent pas", "SECRET" not in json.dumps([a for _, a in F.appels]))
x = le("SCRIPT BED VERT")
ok("pareil des deux côtés", x["etat"] == "pareil" and x["oc_id"])
ok("les messages des chatteurs restent", x["debut"] == ["SECRET DEBUT"] and x["etapes"][0]["entre"] == ["SECRET ENTRE"])
ok("négociation et transition séparées", x["etapes"][0]["nego"] == ["SECRET NEGO", "SECRET PRIX"] and x["etapes"][1]["nego"] == [])
F.appels.clear()
ok("rien à envoyer : rien d'écrit", post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)[1].get("rien") and not [1 for n, _ in F.appels if n == "update_script"])

# --- OnlyChat change : le site suit, les messages bleus restent avec leur étape
o = F.scripts[x["oc_id"]]
o["steps"][0]["message"], o["updatedAt"] = "coucou toi", "2026-12-27T11:00:00Z"
o["steps"].insert(0, {**copy.deepcopy(o["steps"][1]), "id": "stZ", "message": "neuve", "order": -1})
x = le("SCRIPT BED VERT", relire())
ok("le site suit OnlyChat", x["etat"] == "pareil" and [e["message"] for e in x["etapes"]] == ["neuve", "coucou toi", "la suite"])
ok("les messages bleus suivent leur étape", [(e["nego"], e["entre"]) for e in x["etapes"]] == [([], []), (["SECRET NEGO", "SECRET PRIX"], ["SECRET ENTRE"]), ([], [])])

ok("les médias des scripts sont reconnus", etat()["medias"].get("oc:oc3") == {"type": "video", "duree": 27, "description": ""})
# --- seulement des messages bleus changés : rien à envoyer
x["etapes"][2]["entre"] = ["autre"]
post("enregistrer", m="emma", cle=sid, script=x)
x = le("SCRIPT BED VERT")
ok("bleu seul : rien à envoyer", x["etat"] == "pareil" and x["etapes"][2]["entre"] == ["autre"])

# --- le site change, puis envoie
x["etapes"][0]["message"] = "neuve bis"
x["heures"] = 3
x["depensiers"] = True
post("enregistrer", m="emma", cle=sid, script=x)
x = le("SCRIPT BED VERT", relire())
ok("à envoyer, et la relecture ne l'écrase pas", x["etat"] == "a_envoyer" and x["etapes"][0]["message"] == "neuve bis")
ids = [e["id"] for e in F.scripts[x["oc_id"]]["steps"]]
s_, r = post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)
o = F.scripts[x["oc_id"]]
ok("mis à jour sur place", o["steps"][0]["message"] == "neuve bis" and [e["id"] for e in o["steps"]] == ids and o["scriptTimeoutHours"] == 3 and o["hiddenBelowFirstTier"])
ok("un seul script là-bas", len(F.scripts) == 1)

# --- les deux changent : conflit, rien n'est écrasé
x = le("SCRIPT BED VERT")
x["etapes"][0]["message"] = "version site"
post("enregistrer", m="emma", cle=sid, script=x)
o["steps"][0]["message"], o["updatedAt"] = "version onlychat", "2026-12-27T12:00:00Z"
x = le("SCRIPT BED VERT")
ok("envoi arrêté par le conflit", post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)[1].get("conflit") and o["steps"][0]["message"] == "version onlychat")
x = le("SCRIPT BED VERT", relire())
ok("conflit montré", x["etat"] == "conflit" and [(z["avant"], z["apres"]) for z in x["choix"]] == [("version site", "version onlychat")])
post("agir", m="emma", action="garder", cle=sid, val="site")
x = le("SCRIPT BED VERT")
ok("garder le site : reste à envoyer", x["etat"] == "a_envoyer" and x["etapes"][0]["message"] == "version site")
post("envoyer", m="emma", cle=sid, v=x["v"], essai=False)
ok("envoyé après le choix", o["steps"][0]["message"] == "version site")
x = le("SCRIPT BED VERT")
x["etapes"][0]["message"] = "encore site"
post("enregistrer", m="emma", cle=sid, script=x)
o["steps"][0]["message"], o["updatedAt"] = "encore onlychat", "2026-12-27T13:00:00Z"
relire()
post("agir", m="emma", action="garder", cle=sid, val="onlychat")
x = le("SCRIPT BED VERT")
ok("garder OnlyChat", x["etat"] == "pareil" and x["etapes"][0]["message"] == "encore onlychat")
ok("la version remplacée est à la corbeille", any(z["script"]["etapes"] and z["script"]["etapes"][0]["message"] == "encore site" for z in sc.lire("emma")["corbeille"]))

# --- étape effacée là-bas : ses messages bleus ne se perdent pas
x["etapes"][1]["nego"], x["etapes"][1]["entre"] = ["NEGO A SAUVER"], ["A SAUVER"]
post("enregistrer", m="emma", cle=sid, script=x)
del o["steps"][1]
o["updatedAt"] = "2026-12-27T14:00:00Z"
x = le("SCRIPT BED VERT", relire())
ok("messages d'une étape effacée gardés", x["orphelins"] == ["NEGO A SAUVER", "A SAUVER"] and len(x["etapes"]) == 2)

# --- réponse perdue pendant la création : un seul script, relié par son nom
post("ajouter", m="emma", nom="Perdu")
x = le("Perdu")
x["etapes"] = [{"message": "seul", "prix": 0, "medias": [], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.panne = ("create_script", "apres")
ok("la panne est dite", post("envoyer", m="emma", cle=x["cle"], v=le("Perdu")["v"], essai=False)[0] == 400)
d = relire()
ok("relié par son nom, pas doublé", [s["etat"] for s in d["scripts"] if s["nom"] == "Perdu"] == ["pareil"] and len(F.scripts) == 2)

# --- contrôles avant l'envoi
x = le("Perdu")
x["etapes"][0].update(prix=3, promo=True, prix_promo=4)
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.appels.clear()
r = post("envoyer", m="emma", cle=x["cle"], v=le("Perdu")["v"], essai=False)[1]
ok("prix sous 5 €, promo trop haute, sans média : dit avant", len(r["souci"]) == 3 and not F.appels)

# --- média pas encore sur OnlyChat
x = le("Perdu")
x["etapes"][0].update(prix=0, promo=False, medias=[{"src": "mym", "id": "88888888"}])
post("enregistrer", m="emma", cle=x["cle"], script=x)
ok("média absent d'OnlyChat : compté", post("envoyer", m="emma", cle=x["cle"], v=le("Perdu")["v"], essai=False)[1]["manquent"] == 1)
ok("importer le dossier", post("importer", m="emma", dossier="900")[0] == 200 and F.appels[-1] == ("sync_media", {"creatorId": "cr1", "platform": "mym", "collectionIds": ["900"]}))

# --- interrupteur, premier, dossiers
post("agir", m="emma", action="actif", cle=sid, val=True)
post("agir", m="emma", action="dossier_creer", val="Noel")
fo = F.dossiers[0]["id"]
post("agir", m="emma", action="dossier", cle=sid, val=fo)
d = etat()
x = le("SCRIPT BED VERT", d)
ok("allumé et rangé", x["actif"] and x["dossier"] == fo and d["dossiers"][0]["nom"] == "Noel")
ok("description par l'IA rendue, pas enregistrée", post("agir", m="emma", action="decrire", cle=sid)[1]["description"] == "Texte de l'IA" and le("SCRIPT BED VERT")["description"] == "")
ok("corbeille refusée pour un script d'OnlyChat", post("agir", m="emma", action="corbeille", cle=sid)[0] == 400)
ok("action inconnue : refusée", post("agir", m="emma", action="effacer_tout", cle=sid)[0] == 400)

# --- gardé seulement sur YouLab : jamais envoyé, jamais relié
r = post("agir", m="emma", action="copier", cle=sid)[1]
post("agir", m="emma", action="prive", cle=r["cle"], val=True)
x = le("SCRIPT BED VERT (copie)", relire())
ok("copie privée", x["etat"] == "prive" and not x["oc_id"] and not any(e["id"] for e in x["etapes"]))
ok("un script privé ne part pas", post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)[0] == 400)
ok("corbeille", post("agir", m="emma", action="corbeille", cle=x["cle"])[0] == 200 and not [1 for s in etat()["scripts"] if s["cle"] == x["cle"]])

# --- effacé là-bas : marqué, pas effacé ici
del F.scripts[o["id"]]
x = le("SCRIPT BED VERT", relire())
ok("effacé sur OnlyChat : gardé ici, dit", x["etat"] == "absent" and x["etapes"])
# --- panne de lecture : rien ne bouge
F.panne = ("list_script_folders", "avant")
oc.time.sleep, dors = (lambda s: None), oc.time.sleep
avant = sc.lire("emma")["scripts"]
F2, oc._poster = oc._poster, lambda k, co: (_ for _ in ()).throw(TimeoutError())
d = relire()
ok("OnlyChat muet : dit, rien n'est changé", "ne répond pas" in d["synchro"]["erreur"] and sc.lire("emma")["scripts"] == avant)
oc._poster, oc.time.sleep, F.panne = F2, dors, None

# --- médias
r = c.get("/scripts/medias?m=emma&src=mym&dossier=900").get_json()
ok("médias du vault", len(r["medias"]) == 4 and "vignette" not in r["medias"][0])
r = c.get("/scripts/medias?m=emma&src=oc&dossier=dA").get_json()
ok("médias d'OnlyChat", [m["type"] for m in r["medias"]] == ["photo", "photo", "photo", "video"])
r = post("decrire", m="emma", src="mym", id="77000001", texte=" robe verte ")
ok("description, posée sur OnlyChat aussi", r[1]["onlychat"] and F.descriptions == {"oc1": "robe verte"})
ok("description relue des deux côtés", next(m for m in c.get("/scripts/medias?m=emma&src=oc&dossier=dA").get_json()["medias"] if m["id"] == "oc1")["description"] == "robe verte")
r = c.get("/scripts/vignette/emma/mym/77000001")
ok("vignette réduite", r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (480, 640) and "private" in r.headers["Cache-Control"])
_t, vus = sc._telecharger, []
sc._telecharger = lambda u: (vus.append(u), _t(u))[1]
c.get("/scripts/vignette/emma/mym/77000002")
ok("la grande photo, pas la miniature de 150 px", vus == ["https://img.exemple/grand.jpg"])
sc._telecharger = lambda u: (vus.append(u), _t("" if "grand" in u else u))[1]
r = c.get("/scripts/vignette/emma/mym/77000000")
ok("grande photo refusée : la petite, sans rester pour toujours", r.status_code == 200 and vus[-1].endswith("y.jpg") and not (sc.VUES / "emma-mym-77000000.jpg").exists())
sc._telecharger = _t
ok("vignette : numéro bizarre refusé", c.get("/scripts/vignette/emma/mym/..%2f..%2fcle").status_code == 404 and c.get("/scripts/vignette/emma/zz/1").status_code == 404)

# --- droits
ok("autre site : refusé", c.post("/scripts/agir", json={"m": "emma", "action": "synchroniser"}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403)
QUI.update(admin=False, onglets={"scripts"})
d = c.get("/scripts/etat?m=emma").get_json()
ok("chatteur avec l'onglet : lit les messages bleus", d["ok"] and not d["admin"] and any(s["debut"] for s in d["scripts"]))
ok("chatteur : ne touche pas aux clés", not regle("ajouter", cle=CLE2)["ok"] and len(oc.cles()) == 1)
ok("chatteur : n'écrit rien", all(post(x, m="emma")[0] == 403 for x in ("ajouter", "enregistrer", "envoyer", "agir", "decrire", "importer")))
ok("chatteur : pas le vault", c.get("/scripts/vault?m=emma").status_code == 403 and c.get("/scripts/grand?m=emma&src=mym&id=1").status_code == 403)
QUI["onglets"] = {"home"}
ok("sans l'onglet : rien", c.get("/scripts/etat?m=emma").status_code == 403 and c.get("/scripts/vignette/emma/mym/77000001").status_code == 404)
QUI["auth"] = False
ok("sans session : rien", c.get("/scripts/etat").status_code == 401 and c.get("/scripts/app.js").status_code == 401)

ok("la page se rend dans les deux langues", all('id="sco-root"' in sc.rendu_html(l) for l in ("fr", "en")))
js = (sc.BOT_DIR / "scripts_app.js").read_text(encoding="utf-8")
cles = [set(__import__("re").findall(r"(?:^|[ {])(\w+): '", js.split(f"var {k} = {{")[1].split("\n  };")[0])) for k in ("FR_T", "EN_T")]
ok("mêmes textes en français et en anglais", cles[0] == cles[1] and len(cles[0]) > 120)


# --- plusieurs clés, une par compte OnlyChat
QUI.update(auth=True, admin=True, onglets=None)
regle("ajouter", cle=CLE2, nom="<b>Nel</b>")
ms = {m["cle"]: m for m in etat()["models"]}
ok("Lola : MYM et OnlyFans à part", ms["lola-of"]["relie"] and ms["lola-of"]["plateforme"] == "onlyfans" and not ms["lola"]["relie"] and not ms["amelia-of"]["relie"])
ok("les autres models, chacune une fois", sorted(m["nom"] for k, m in ms.items() if k.startswith("oc-")) == ["Autre", "Kiara", "𝓂𝒾𝒶"])
ok("Mia, marché US : jamais reliée à la « 𝓂𝒾𝒶 » d'OnlyChat, qui reste à part, sous le drapeau FR",
   not ms["mia-of"]["relie"] and ms["mia-of"]["onlychat"] is False and ms["oc-of9"]["marche"] == "fr" and ms["lola-of"]["onlychat"] is True)
r = c.get("/scripts/dossiers-onlychat?m=mia-of")
ok("Mia : la route d'OnlyChat refuse et dit pourquoi", r.status_code == 400 and "MyPuls" in r.get_json()["erreur"])
F.par.clear()
sc.synchroniser("lola-of", attendre=True, force=True)
sc.synchroniser("emma", attendre=True, force=True)
sc.synchroniser("mia-of", attendre=True, force=True)          # US : aucun appel
ok("chaque model lue avec sa clé", {(k, x) for k, n, x in F.par if x} == {("b", "of1"), ("a", "cr1")})
ok("prix en dollars chez OnlyFans", oc.facteur(ms["lola-of"]["plateforme"]) == 1)
ok("nom du compte échappé", "<b>Nel" not in sc.panneau_html() and "Kiara OF" in sc.panneau_html())
F.mortes.add(CLE2)
sc._CACHE.clear()
ms = {m["cle"]: m for m in etat()["models"]}
ok("une clé morte n'enlève rien aux autres", ms["emma"]["relie"] and ms["lola-of"]["relie"] and "refuse la clé" in sc.panneau_html())
ok("model partagée : la clé qui marche", oc._cle_de("cr2") == CLE)
F.mortes.clear()
F.chez[CLE2] = ["of1", "of2", "of3"]
_vrai = F.f_list_creators
# l'ancienne forme, à plat avec `platform`, reste lue
F.f_list_creators = lambda a: _vrai(a) if F.cle == CLE else {"data": [{"id": "of1", "name": "Lola", "platform": "onlyfans"}, {"id": "of3", "name": "LOLA", "platform": "onlyfans"}]}
sc._CACHE.clear()
ms = {m["cle"]: m for m in etat()["models"]}
ok("deux Lola sur OnlyFans : aucune choisie d'office", not ms["lola-of"]["relie"] and {"oc-of1", "oc-of3"} <= set(ms))
regle("retirer", id=next(k["id"] for k in oc.cles() if k["cle"] == CLE2))
ok("clé retirée, l'autre reste", [k["cle"] for k in oc.cles()] == [CLE] and "oc-of1" not in {m["cle"] for m in etat()["models"]})


# --- la description d'un script, d'après ses médias
QUI_AV = dict(QUI)
QUI.update({x: True for x in QUI if isinstance(QUI[x], bool)})
def neuf(nom, etapes):
    s = sc._vide(nom)
    s["etapes"] = [{"cle": str(n), "id": "", "message": m, "avant": "", "prix": 0, "promo": False, "prix_promo": 0, "medias": [{"src": "mym", "id": i} for i in l],
                    "rythme": "normal", "suite": False, "attendre": True, "nego": [], "entre": [], "apres": []} for n, (m, l) in enumerate(etapes)]
    d = sc.lire("emma"); d["scripts"][s["cle"]] = s; sc._ecrire("emma", d)
    return s["cle"]
k = neuf("RACONTE", [("", [str(88000000 + i) for i in range(12)]), ("bonjour", ["88000099"])])
r1, r2, F_n = sc.raconter("emma", k), None, len(F.appels)
ok("MyPuls décrit 10 médias, puis on rappelle", r1 == {"reste": 3, "faits": 10})
r2 = sc.raconter("emma", k)
envoye = [a for n, a in F.appels if n == "generate_script_description"][-1]
ok("puis l'IA d'OnlyChat écrit avec ce qu'on voit", r2["description"] == "Texte de l'IA" and r2["sans"] == 0 and "vu 88000003" in envoye["steps"][0]["caption"] and envoye["steps"][1]["caption"].startswith("bonjour [vu 88000099"))
ok("rien d'enregistré sans son clic", sc.lire("emma")["scripts"][k]["description"] == "")
k = neuf("VENU D ONLYCHAT", [("", ["88000300"])])
d = sc.lire("emma")
d["scripts"][k]["etapes"][0]["medias"] = [{"src": "oc", "id": "ocX"}]
d["medias"]["oc:ocX"] = {"type": "photo"}
d["paires"]["88000301"] = "ocX"
sc._ecrire("emma", d)
r = sc.raconter("emma", k)
ok("média d'OnlyChat : décrit par son jumeau du vault", r["sans"] == 0 and "88000301" in DECRITS)
QUOTA[0] = 0
k = neuf("SANS QUOTA", [("salut", ["88000200"])])
r = sc.raconter("emma", k)
ok("quota atteint : dit, et écrit quand même", r["sans"] == 1 and "quota" in r["raison"] and r["description"])
k = neuf("VIDE", [("", ["88000201"])])
try:
    sc.raconter("emma", k); r = ""
except sc.Refus as e:
    r = str(e)
ok("rien à raconter : dit pourquoi", "quota" in r)
_c0, sc.oc.cles = sc.oc.cles, lambda: []
r = sc.raconter("emma", neuf("SANS CLE", [("", ["88000001", "88000002"]), ("coucou", [])]))
sc.oc.cles = _c0
ok("sans clé OnlyChat : le résumé de MyPuls", r["par"] == "mypuls" and r["description"] == "Étape 1 : vu 88000001 / vu 88000002\nÉtape 2 : coucou")

# --- tout importer : les scripts de MyPuls, puis les dossiers du vault
DOS = {"d1": ("SCRIPT DOUCHE", ["5", "4", "3", "2", "1"]), "d2": ("SCRIPT NEUF", [str(1000 + i) for i in range(70, 0, -1)]), "d3": ("SCRIPT VIDE", []), "d4": ("FEED", ["9"])}
def pas(texte="", prix=0, *ids):
    return {"text": texte, "price": prix, "media_ids": list(ids)}
MPS = {1: ("Douche MyPuls", [pas("salut"), pas("photo", 0, "1"), pas("tu aimes ?"), pas("alors ?"), pas("video", 15, "2", "3"), pas("merci")]),
       2: ("Négo 1", [pas("non"), pas("si")]), 3: ("Négo 1", [pas("non"), pas("si")]), 4: ("Relance", [])}
def mp_tout(o, a):
    if o == "list_scripts":
        return {"scripts": [{"id": i, "name": x[0], "description": ""} for i, x in MPS.items()]}
    if o == "get_script":
        return {"steps": MPS[a["script_id"]][1]}
    if o == "list_media_collections":
        return {"collections": [{"id": i, "name": x[0], "photos": len(x[1]), "videos": 0} for i, x in DOS.items()]}
    if o == "list_media":
        l, k = DOS[a["collection_id"]][1], int(a.get("cursor") or 0)
        return {"media": [{"id": i, "type": "photo", "thumb_url": "https://x/y"} for i in l[k:k + 50]], "next_cursor": str(k + 50) if k + 50 < len(l) else None}
    return faux_mypuls(o, a)
_m0, sc._MYPULS = sc._MYPULS, mp_tout
sc._ecrire("emma", {**sc.lire("emma"), "scripts": {}, "importes": []})
n_oc = len(F.appels)
r = post("importer-tout", m="emma")[1]
s = {x["nom"]: x for x in sc.lire("emma")["scripts"].values()}
x = s["Douche MyPuls"]
ok("tout importé, compté", {k: r[k] for k in ("scripts", "messages", "dossiers", "vides", "doubles", "deja")} == {"scripts": 1, "messages": 1, "dossiers": 1, "vides": 2, "doubles": 1, "deja": 0})
ok("étapes, prix, et les textes seuls en transition", [(e["message"], e["prix"], [y["id"] for y in e["medias"]], e["entre"]) for e in x["etapes"]] == [("photo", 0, ["1"], ["tu aimes ?", "alors ?"]), ("video", 15, ["2", "3"], [])]
   and x["debut"] == ["salut"] and x["fin"] == ["merci"])
ok("relié à son dossier par ses médias, malgré l'autre nom", x["vault"] == "d1" and "SCRIPT DOUCHE" not in s)
ok("dossier sans script : rempli, du premier envoyé au dernier, par 60", [len(e["medias"]) for e in s["SCRIPT NEUF"]["etapes"]] == [60, 10] and s["SCRIPT NEUF"]["etapes"][0]["medias"][0]["id"] == "1001")
ok("liste de messages : jamais envoyée", s["Négo 1"]["prive"] and s["Négo 1"]["debut"] == ["non", "si"])
ok("rien n'est parti sur OnlyChat", not [1 for n, _ in F.appels[n_oc:] if not n.startswith(("get_", "list_"))])
DOS["d3"] = ("SCRIPT VIDE", ["77"])
r = post("importer-tout", m="emma")[1]
ok("relancé : seulement ce qui manque", (r["scripts"], r["messages"], r["dossiers"], r["deja"]) == (0, 0, 1, 4) and len(sc.lire("emma")["scripts"]) == 4)
QUI["admin"] = False
ok("import : réservé aux admins", post("importer-tout", m="emma")[0] in (401, 403))
sc._MYPULS = _m0
QUI.clear(); QUI.update(QUI_AV)



# =====================================================================
# 31/12/2026 — les scripts de MyPuls au titre ONLYCHAT : copiés sur le site
# tout seuls, reliés au script d'OnlyChat du même nom, médias appariés par
# leur place dans le dossier.

# Le frein de débit du connecteur (90 lectures par minute) n'est pas ce qu'on
# essaie ici : sans `updatedAt` (le vrai OnlyChat n'en rend pas), chaque
# relecture relit chaque script, et la suite attendrait la minute suivante.
oc.LECTURES_MIN = oc.ECRITURES_MIN = 10 ** 6

# --- la marque dans un titre
ok("la marque se reconnaît, avec ou sans espace, en majuscules ou pas",
   all(sc.marque(x) for x in ("19. LIT · ONLYCHAT", "onlychat 19", "19 (Only Chat)", "19 only  chat")) and not any(sc.marque(x) for x in ("19. LIT", "Only", "chat seul", "", None)))
ok("sans la marque : le nom nu, jamais un nom vide",
   [sc.sans_marque(x) for x in ("19. LIT 🤍 · ONLYCHAT", "ONLYCHAT - 19. LIT", "19. LIT (OnlyChat)", "19 [only chat] LIT", "ONLYCHAT")] == ["19. LIT 🤍", "19. LIT", "19. LIT", "19 LIT", "ONLYCHAT"])
ok("renommé sur OnlyChat : le site prend le nouveau nom et garde sa marque ; seule la marque diffère : le nom du site reste",
   sc._nom_site("19. LIT · ONLYCHAT", "19. LIT") == "19. LIT · ONLYCHAT" and sc._nom_site("19. LIT · ONLYCHAT", "19. BED") == "19. BED · ONLYCHAT"
   and sc._nom_site("ONLYCHAT 19", "20") == "20 · ONLYCHAT" and sc._nom_site("19. LIT", "19. BED") == "19. BED")

# --- apparier par la place, sans réseau
def md(i, duree=None, quand=0):
    return {"id": i, "genre": "video" if duree else "photo", "duree": duree, "quand": quand}


A = [md("a1", quand=1), md("a2", quand=2), md("a3", 12, 3), md("a4", quand=4)]
B = [md("b1"), md("b2"), md("b3", 13), md("b4")]
ok("par la place : même type, vidéo à 1 s près", sc._rangs(A, B) == ({"a1": "b1", "a2": "b2", "a3": "b3", "a4": "b4"}, [], ""))
r = sc._rangs(A, B[:3])
ok("un média de plus d'un côté : rien n'est apparié, et c'est dit", r[0] == {} and r[2] == "4 dans le vault, 3 sur OnlyChat")
r = sc._rangs(A, [B[0], B[1], md("b3", 20), B[3]])
ok("une vidéo d'une autre durée à la même place : refusé", r[0] == {} and "place 3" in r[2])
ok("une photo en face d'une vidéo : refusé", sc._rangs(A, [B[0], B[1], md("b3"), B[3]])[0] == {})
ok("une vidéo sans durée connue ne passe pas pour la bonne", sc._rangs([md("a1", 12, 1)], [{"id": "b1", "genre": "video", "duree": None, "quand": 0}])[0] == {})
# déposés à la même seconde : OnlyChat les range dans un ordre à lui (vu sur 6 vidéos de Lola)
A2 = [md("a1", quand=1), md("a2", 8, 5), md("a3", 30, 5), md("a4", quand=9), md("a5", quand=9), md("a6", quand=12)]
B2 = [md("b1"), md("b3", 30), md("b2", 8), md("b4"), md("b5"), md("b6")]
ok("même seconde : les vidéos se reconnaissent à leur durée, deux photos restent sans jumeau",
   sc._rangs(A2, B2) == ({"a1": "b1", "a2": "b2", "a3": "b3", "a6": "b6"}, ["a4", "a5"], ""))
ok("même seconde, deux vidéos de la même durée : sans jumeau", sc._rangs([md("a1", 8, 5), md("a2", 8, 5)], [md("b1", 8), md("b2", 8)]) == ({}, ["a1", "a2"], ""))
ok("même seconde, une photo et une vidéo : chacune la sienne", sc._rangs([md("a1", quand=5), md("a2", 8, 5)], [md("b2", 8), md("b1")]) == ({"a1": "b1", "a2": "b2"}, [], ""))
ok("même seconde, pas les mêmes types en face : refusé", sc._rangs([md("a1", quand=5), md("a2", quand=5)], [md("b1"), md("b2", 8)])[0] == {})
ok("durées lues : 107, « 01:47 », « 1:01:47 », rien", [sc._secondes(x) for x in (107, "01:47", "1:01:47", "", None, "x")] == [107, 107, 3707, None, None, None])


# --- MyPuls -> site : la copie, puis le lien avec OnlyChat
def a_zero():
    sc._ecrire("emma", {**sc.lire("emma"), "scripts": {}, "importes": [], "paires": {}, "apparies": {}, "corbeille": []})
    F.scripts.clear(), F.dossiers.clear(), MP_SCRIPTS.clear(), MP_APPELS.clear(), F.appels.clear(), sc._SYNCHRO.clear(), sc._CACHE.clear()


def pas_mp(i, texte, prix=0, *ids):
    return {"id": i, "text": texte, "price": prix, "media_ids": list(ids)}


def ecrits():
    return [n for n, _ in F.appels if not n.startswith(("get_", "list_"))]


def seul(d, **filtre):
    l = [s for s in d["scripts"] if all(s.get(k) == v for k, v in filtre.items())]
    return l[0] if len(l) == 1 else None


COPIE = "30. 🌛 NUIT · ONLYCHAT"
a_zero()
MP_SCRIPTS[16700] = {"name": COPIE, "description": "Copie de « 30 » faite pour être retravaillée.", "steps": [
    pas_mp(1, "coucou toi", 0, "9100", "9101"), pas_mp(2, "regarde", 18, "9102", "9103"), pas_mp(3, "la suite", 27, "9104", "9105")]}
MP_SCRIPTS[16701] = {"name": "30. 🌛 NUIT", "active": True, "steps": [pas_mp(4, "original", 0, "9100")]}
F.pose({"name": "30. 🌛 NUIT", "description": "Ce que lit l'IA", "steps": [
    {"message": "coucou toi", "price": 0, "mediaIds": ["ob0", "ob1"], "postMessages": [{"text": "tu aimes ?", "delaySeconds": 20, "mediaIds": []}]},
    {"message": "regarde", "price": 1800, "mediaIds": ["ob2", "ob3"], "preMediaText": "attends"},
    {"message": "la suite", "price": 2700, "mediaIds": ["ob4", "ob5"]}]})
F.pose({"name": "31. ☀️ JOUR", "steps": [{"message": "bonjour", "price": 0, "mediaIds": ["oc0"]}]})
post("ajouter", m="emma", vault="910")           # l'ancien dossier du vault, du même nom que le script, sans la marque
sc._DEJA_DIT.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    d = relire()
x = seul(d, nom=COPIE)
ok("un script de MyPuls au titre ONLYCHAT arrive sur le site tout seul, avec ses étapes",
   x and x["marque"] and x["mp"]["id"] == "16700" and [(e["message"], e["prix"]) for e in x["etapes"]] == [("coucou toi", 0), ("regarde", 18), ("la suite", 27)])
ok("l'original, sans la marque, n'est pas copié ; il est compté, et le journal le dit",
   not [s for s in d["scripts"] if s.get("mypuls") == "16701"] and sc._SYNCHRO["emma"]["mypuls"]["autres"] == 1
   and "emma : 1 script(s) de MyPuls sans ONLYCHAT dans le titre ne sont pas suivis (dont 1 absents du site)" in journal_.getvalue())
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    relire()
ok("… une fois, pas à chaque relecture", "sans ONLYCHAT dans le titre" not in journal_.getvalue())
ok("relié au script d'OnlyChat du même nom, marque à part : comme sur OnlyChat, comme sur MyPuls", x["etat"] == "pareil" and x["oc_id"] and x["mp"]["etat"] == "pareil")
ok("ce qui ne vit que sur OnlyChat est repris : description, message d'avant, messages d'après",
   x["description"] == "Ce que lit l'IA" and x["etapes"][1]["avant"] == "attends" and [q["texte"] for q in x["etapes"][0]["apres"]] == ["tu aimes ?"])
ok("la note d'équipe de MyPuls ne devient pas la description", "Copie de" not in json.dumps(d["scripts"], ensure_ascii=False))
ok("ses médias sont ceux d'OnlyChat, trouvés par leur place dans le dossier",
   [y["id"] for y in x["etapes"][1]["medias"]] == ["ob2", "ob3"] and sc.lire("emma")["paires"] == {f"910{i}": f"ob{i}" for i in range(6)})
h = seul(d, nom="30. 🌛 NUIT")
ok("l'homonyme sans la marque ne prend pas le lien", h and h["etat"] == "site" and not h["oc_id"] and not h["marque"])
ok("le script d'OnlyChat sans copie sur MyPuls est là aussi, sans la marque", seul(d, nom="31. ☀️ JOUR")["etat"] == "pareil" and not seul(d, nom="31. ☀️ JOUR")["marque"])
ok("rien n'est écrit ni sur OnlyChat ni sur MyPuls", not ecrits() and {n for n, _ in MP_APPELS} <= {"list_scripts", "get_script", "list_media_collections", "list_media"})
ms = {m["cle"]: m for m in d["models"]}
ok("la barre des models compte ce que l'écran montre : les titres ONLYCHAT (marché US : tout)", ms["emma"]["n"] == 1 and ms["mia-of"]["n"] == 1)
ok("l'interrupteur de MyPuls se lit, éteint comme celui d'OnlyChat", x["mp"]["actif"] is False and x["actif"] is False)
MP_SCRIPTS[16700]["active"] = True
x = seul(relire(), nom=COPIE)
ok("allumé sur MyPuls : montré, sans rien allumer sur OnlyChat", x["mp"]["actif"] is True and x["actif"] is False and not ecrits())

# --- retouché ici : part sur OnlyChat sans la marque
x["etapes"][0]["message"] = "coucou toi, version site"
x["etapes"][1]["nego"] = ["NEGO BLEUE"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), nom=COPIE)
ok("retouché ici : à envoyer vers OnlyChat, et plus pareil que MyPuls", x["etat"] == "a_envoyer" and x["mp"]["etat"] == "different")
F.appels.clear()
r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)[1]
maj = next(a for n, a in F.appels if n == "update_script")
x = seul(etat(), nom=COPIE)
ok("envoyé : là-bas le nom ne porte pas la marque, ici il la garde", r.get("envoye") and maj["name"] == "30. 🌛 NUIT" and x and x["etat"] == "pareil")
s_, r = post("enregistrer", m="emma", cle=x["cle"], script={**x, "nom": "30. 🌛 NUIT"})
ok("l'éditeur refuse d'enlever la marque : le script sortirait de l'écran", s_ == 400 and "ONLYCHAT" in r["erreur"] and seul(etat(), nom=COPIE)["v"] == x["v"])
o = next(s for s in F.scripts.values() if s["name"] == "30. 🌛 NUIT")
o["name"] = "30. 🌛 NUIT BLEUE"
x = seul(relire(), cle=x["cle"])
ok("renommé sur OnlyChat : le site suit et garde la marque", x["nom"] == "30. 🌛 NUIT BLEUE · ONLYCHAT" and x["etat"] == "pareil")
o["name"] = "30. 🌛 NUIT"
x = seul(relire(), cle=x["cle"])
ok("remis à son nom : le site retrouve le titre de MyPuls", x["nom"] == COPIE and x["etat"] == "pareil")

# --- MyPuls change : touché des deux côtés, rien n'est écrasé
MP_SCRIPTS[16700]["steps"][1]["text"] = "regarde bien"
x = seul(relire(), cle=x["cle"])
ok("retouché ici et sur MyPuls : deux versions, rien n'est écrasé",
   x["mp"]["etat"] == "conflit" and [e["message"] for e in x["etapes"]] == ["coucou toi, version site", "regarde", "la suite"]
   and [(z["ou"], z["quoi"], z["avant"], z["apres"]) for z in x["choix_mp"]] == [(1, "message", "coucou toi, version site", "coucou toi"), (2, "message", "regarde", "regarde bien")])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("prendre MyPuls : ses textes arrivent, ce qui ne vit que sur OnlyChat et les messages bleus restent",
   [e["message"] for e in x["etapes"]] == ["coucou toi", "regarde bien", "la suite"] and x["etapes"][1]["avant"] == "attends"
   and x["etapes"][1]["nego"] == ["NEGO BLEUE"] and len(x["etapes"][0]["apres"]) == 1 and x["mp"]["etat"] == "pareil" and x["etat"] == "a_envoyer")
ok("la version remplacée est à la corbeille", any(z["motif"] == "choix entre le site et MyPuls" for z in sc.lire("emma")["corbeille"]))
# --- MyPuls change seul : le site suit
MP_SCRIPTS[16700]["steps"][1]["price"] = 20
MP_SCRIPTS[16700]["steps"].insert(2, pas_mp(7, "tu en veux encore ?"))
v0 = x["v"]
x = seul(relire(), cle=x["cle"])
ok("MyPuls change seul : le site suit (prix), le texte seul devient une transition bleue",
   x["etapes"][1]["prix"] == 20 and x["etapes"][1]["entre"] == ["tu en veux encore ?"] and x["etapes"][1]["nego"] == ["NEGO BLEUE"] and x["v"] == v0 + 1 and x["mp"]["etat"] == "pareil")
# une étape retouchée sur MyPuls ne change ni la date ni la ligne du script : seule une relecture entière la voit
MP_SCRIPTS[16700]["steps"][0]["text"] = "coucou, retouché là-bas"
MP_APPELS.clear()
sc.synchroniser("emma", attendre=True, force=True)
ok("ligne inchangée, relu il y a peu : le script n'est pas relu en entier", not [1 for n, _ in MP_APPELS if n == "get_script"] and seul(etat(), cle=x["cle"])["etapes"][0]["message"] == "coucou toi")
_s0, sc.MP_ENTIER_S = sc.MP_ENTIER_S, 0
sc.synchroniser("emma", attendre=True, force=True)
sc.MP_ENTIER_S = _s0
ok("passé le délai (ou à l'ouverture de l'onglet, ou sur ⟳) : relu, l'étape retouchée arrive", seul(etat(), cle=x["cle"])["etapes"][0]["message"] == "coucou, retouché là-bas")
x = seul(etat(), cle=x["cle"])
post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
ok("puis envoyé : OnlyChat a la version de MyPuls", [e["message"] for e in o["steps"]] == ["coucou, retouché là-bas", "regarde bien", "la suite"] and o["steps"][1]["price"] == 2000 and seul(etat(), cle=x["cle"])["etat"] == "pareil")

# --- MyPuls en panne : OnlyChat n'est pas lu ce tour-là ; « Rate limit » : on reprend
F.appels.clear()
MP_PANNE.append(("list_scripts", "HTTP 502"))
d = relire()
ok("MyPuls en panne : dit, et OnlyChat n'est pas lu ce tour-là", "MyPuls" in d["synchro"]["erreur"] and not F.appels)
pauses, sc._pause = [], (lambda s: pauses.append(s))
MP_PANNE.append(("list_scripts", "Rate limit reached, retry later"))
d = relire()
sc._pause = time.sleep
ok("« Rate limit » : on attend et on reprend, sans erreur", pauses == [4] and not d["synchro"]["erreur"])

# --- le script d'OnlyChat était arrivé avant sa copie : son reflet cède le lien
jour = seul(etat(), nom="31. ☀️ JOUR")
MP_SCRIPTS[16702] = {"name": "31. ☀️ JOUR (ONLYCHAT)", "steps": [pas_mp(11, "bonjour", 0, "77000000")]}
d = relire()
x = seul(d, nom="31. ☀️ JOUR (ONLYCHAT)")
ok("la copie arrive après : le reflet sans marque, jamais retouché, lui laisse le lien",
   x and x["oc_id"] == jour["oc_id"] and x["etat"] == "pareil" and not seul(d, nom="31. ☀️ JOUR")
   and any(z["motif"].startswith("remplacé par sa copie") for z in sc.lire("emma")["corbeille"]) and not ecrits())
# un reflet retouché ici ne cède pas son travail : il prend le titre et le suivi de sa copie, un seul script reste
F.pose({"name": "32. SOIR", "steps": [{"message": "bonsoir", "price": 0, "mediaIds": ["oc1"]}]})
soir = seul(relire(), nom="32. SOIR")
soir["debut"] = ["MESSAGE BLEU DU REFLET"]
post("enregistrer", m="emma", cle=soir["cle"], script=soir)
MP_SCRIPTS[16703] = {"name": "32. SOIR · ONLYCHAT", "steps": [pas_mp(12, "bonsoir", 0, "77000001")]}
d = relire()
x = seul(d, nom="32. SOIR · ONLYCHAT")
ok("un reflet retouché ici garde son lien et son travail, et prend le titre ONLYCHAT de sa copie : un seul script, à l'écran",
   x and x["cle"] == soir["cle"] and x["oc_id"] == soir["oc_id"] and x["etat"] == "pareil" and x["debut"] == ["MESSAGE BLEU DU REFLET"]
   and x["mp"]["id"] == "16703" and x["mp"]["etat"] == "pareil" and x["etapes"][0]["mp_id"] == "12" and len([s for s in d["scripts"] if "32. SOIR" in s["nom"]]) == 1
   and [z["motif"] for z in sc.lire("emma")["corbeille"][:2]] == ["avant de prendre le titre ONLYCHAT de MyPuls", "réunie au script déjà relié à OnlyChat"] and not ecrits())
MP_SCRIPTS[16703]["steps"][0]["text"] = "bonsoir toi"
x = seul(relire(), cle=x["cle"])
ok("… il suit ensuite MyPuls par ses étapes, sans perdre son message bleu",
   x["etapes"][0]["message"] == "bonsoir toi" and x["debut"] == ["MESSAGE BLEU DU REFLET"] and x["mp"]["etat"] == "pareil" and x["etat"] == "a_envoyer")
F.appels.clear()
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
ok("… et l'envoyer met à jour le script d'OnlyChat, sans en créer un deuxième du même nom",
   s_ == 200 and r.get("envoye") and [n for n in ecrits()] == ["update_script"] and len([1 for s in F.scripts.values() if s["name"] == "32. SOIR"]) == 1
   and next(s for s in F.scripts.values() if s["name"] == "32. SOIR")["steps"][0]["message"] == "bonsoir toi")

# pas les mêmes étapes des deux côtés : les lignes bleues de la copie n'ont pas de place sûre ici, elles attendent sans se perdre
F.pose({"name": "38. NUIT", "steps": [{"message": "tout autre chose", "price": 0, "mediaIds": ["oc1"]}]})
nuit = seul(relire(), nom="38. NUIT")
F.appels.clear()                                        # (l'envoi du contrôle d'avant y est encore)
nuit["debut"] = ["BLEU DU SITE"]
post("enregistrer", m="emma", cle=nuit["cle"], script=nuit)
MP_SCRIPTS[16713] = {"name": "38. NUIT · ONLYCHAT", "steps": [pas_mp(33, "DEBUT DE MYPULS"), pas_mp(34, "un", 0, "77000001"), pas_mp(35, "TRANSITION DE MYPULS"),
                                                           pas_mp(36, "deux", 9, "77000002"), pas_mp(37, "FIN DE MYPULS")]}
d = relire()
x = seul(d, nom="38. NUIT · ONLYCHAT")
f_ = sc.lire("emma")["scripts"].get(nuit["cle"]) or {}
ok("réunis sans avoir les mêmes étapes : le travail d'ici reste, et les lignes bleues de la copie attendent (aucune ne se perd)",
   bool(x) and x["cle"] == nuit["cle"] and x["oc_id"] == nuit["oc_id"] and [e["message"] for e in x["etapes"]] == ["tout autre chose"]
   and f_.get("debut") == ["BLEU DU SITE", "DEBUT DE MYPULS"] and f_.get("fin") == ["FIN DE MYPULS"] and f_.get("orphelins") == ["TRANSITION DE MYPULS"]
   and len([s for s in d["scripts"] if "38. NUIT" in s["nom"]]) == 1 and not ecrits())
d = relire()
f_ = sc.lire("emma")["scripts"].get(nuit["cle"]) or {}
ok("… et la lecture suivante n'y change rien (ni doublon de ligne, ni script en plus, ni étape perdue)",
   f_.get("orphelins") == ["TRANSITION DE MYPULS"] and f_.get("debut") == ["BLEU DU SITE", "DEBUT DE MYPULS"] and [e["message"] for e in f_.get("etapes") or []] == ["tout autre chose"]
   and len([s for s in d["scripts"] if "38. NUIT" in s["nom"]]) == 1 and seul(d, cle=nuit["cle"])["mp"]["etat"] in ("different", "conflit") and not ecrits())

# --- pas le même contenu des deux côtés : relié, mais deux versions à choisir
F.pose({"name": "33. MATIN", "description": "desc OC", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc2"]}]})
MP_SCRIPTS[16704] = {"name": "33. MATIN · ONLYCHAT", "steps": [pas_mp(13, "version mypuls", 0, "77000002")]}
x = seul(relire(), nom="33. MATIN · ONLYCHAT")
ok("contenu différent : relié, deux versions montrées, rien n'est écrasé",
   x["etat"] == "conflit" and x["oc_id"] and x["etapes"][0]["message"] == "version mypuls" and ("version mypuls", "version onlychat") in [(z["avant"], z["apres"]) for z in x["choix"]])
post("agir", m="emma", action="garder", cle=x["cle"], val="onlychat")
x = seul(etat(), nom="33. MATIN · ONLYCHAT")
ok("prendre OnlyChat : comme sur OnlyChat, et plus pareil que MyPuls", x["etat"] == "pareil" and x["etapes"][0]["message"] == "version onlychat" and x["mp"]["etat"] == "different")

# --- envoyée avant la fin de la relecture : la copie ne double pas le script déjà là-bas
a_zero()
MP_SCRIPTS[16705] = {"name": "34. X · ONLYCHAT", "steps": [pas_mp(14, "x", 0, "77000000")]}
sc._lire_mypuls(sc.model("emma"))                       # MyPuls lu, OnlyChat pas encore
F.pose({"name": "34. X", "steps": [{"message": "x", "price": 0, "mediaIds": ["oc0"]}]})
x = seul({"scripts": list(sc.lire("emma")["scripts"].values())}, nom="34. X · ONLYCHAT")
F.appels.clear()
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
ok("envoyée trop tôt : refusé, rien créé, et le script déjà là-bas est relié", s_ == 400 and "create_script" not in [n for n, _ in F.appels]
   and seul(etat(), nom="34. X · ONLYCHAT")["etat"] == "pareil" and len(F.scripts) == 1)

# --- déjà repris par « Tout importer » : le même script, pas un deuxième
a_zero()
d = sc.lire("emma")
vieux = {**sc._vide("35. Y"), "mypuls": "16706", "etapes": [sc._etape("ancien", 0, ["77000000"])]}
travaille = {**sc._vide("36. Z"), "mypuls": "16707", "etapes": [sc._etape("travaillé ici", 0, ["77000001"])], "debut": ["BLEU GARDÉ"], "v": 3, "touche": 1}
d["scripts"].update({vieux["cle"]: vieux, travaille["cle"]: travaille})
sc._ecrire("emma", d)
MP_SCRIPTS[16706] = {"name": "35. Y · ONLYCHAT", "steps": [pas_mp(15, "neuf", 0, "77000000")]}
MP_SCRIPTS[16707] = {"name": "36. Z · ONLYCHAT", "steps": [pas_mp(16, "sur mypuls", 0, "77000001")]}
d = relire()
ok("import jamais retouché : remplacé sur place par la version de MyPuls, sous son titre",
   len(d["scripts"]) == 2 and seul(d, cle=vieux["cle"])["nom"] == "35. Y · ONLYCHAT" and seul(d, cle=vieux["cle"])["etapes"][0]["message"] == "neuf")
x = seul(d, cle=travaille["cle"])
ok("import retouché ici : il garde son travail et prend seulement le titre", x["nom"] == "36. Z · ONLYCHAT" and x["etapes"][0]["message"] == "travaillé ici" and x["debut"] == ["BLEU GARDÉ"] and x["mp"]["etat"] == "different")
ok("« Tout importer » ne reprend pas ces scripts une deuxième fois", {"mypuls:16706", "mypuls:16707"} <= set(sc.lire("emma")["importes"]))
# le titre perd la marque sur MyPuls : le script sort de l'écran, il n'est pas effacé
MP_SCRIPTS[16706]["name"] = "35. Y"
d = relire()
ok("la marque retirée sur MyPuls : le script prend ce titre (il sort de l'écran), rien n'est effacé", seul(d, cle=vieux["cle"])["nom"] == "35. Y" and not seul(d, cle=vieux["cle"])["marque"])
del MP_SCRIPTS[16707]
x = seul(relire(), cle=travaille["cle"])
ok("effacé sur MyPuls : gardé ici, et dit", x["mp"]["etat"] == "absent" and x["etapes"])

# --- un dossier qui ne passe pas les contrôles n'est pas apparié, et le dit
a_zero()
m_ = sc.model("emma")
MP_DOSSIERS["920"] = ("40. TROP", [("9200", "", 0), ("9201", "", 1), ("9202", "", 2)])
MP_DOSSIERS["921"] = ("41. DEUX FOIS", [("9210", "", 0), ("9211", "", 1)])
MP_DOSSIERS["922"] = ("42. AILLEURS", [("9220", "", 0)])
MP_DOSSIERS["923"] = ("43. MEME SECONDE", [("9230", "", 0), ("9231", "", 7), ("9232", "", 7), ("9233", "00:09", 9)])
F.medias.update({"dC": [F.fiche(f"oc_c{i}", i, 2) for i in range(2)],
                 "dD": [F.fiche("oc_d0", 0, 2, jour="2026-12-22"), F.fiche("oc_d1", 1, 2)],
                 "dE": [F.fiche("oc_e0", 0, 1)],
                 "dF": [F.fiche(f"oc_f{i}", i, 4, 9 if i == 3 else None) for i in range(4)]})
F.dossiers_medias += [{"id": "dC", "name": "40. TROP", "mediaCount": 2, "fromMym": True}, {"id": "dD", "name": "41. DEUX FOIS", "mediaCount": 2, "fromMym": True},
                      {"id": "dE", "name": "42. AILLEURS", "mediaCount": 1, "fromMym": False}, {"id": "dF", "name": "43. MEME SECONDE", "mediaCount": 4, "fromMym": True}]
sc._CACHE.clear()
ok("un média de plus dans le vault : pas apparié, et dit", sc._apparier(m_, ["9200"], ["40. TROP"]) == ["« 40. TROP » : 3 dans le vault, 2 sur OnlyChat"] and "9200" not in sc.lire("emma")["paires"])
ok("importé en plusieurs fois sur OnlyChat : pas apparié", "plusieurs fois" in sc._apparier(m_, ["9210"], ["41. DEUX FOIS"])[0] and "9210" not in sc.lire("emma")["paires"])
ok("dossier d'OnlyChat qui ne vient pas du vault MYM : pas apparié", "ne vient pas du vault MYM" in sc._apparier(m_, ["9220"], ["42. AILLEURS"])[0])
r = sc._apparier(m_, ["9230", "9231", "9233"], ["43. MEME SECONDE"])
p_ = sc.lire("emma")["paires"]
ok("deux photos déposées à la même seconde : elles seules restent sans jumeau, et c'est dit",
   (p_.get("9230"), p_.get("9231"), p_.get("9232"), p_.get("9233")) == ("oc_f0", None, None, "oc_f3") and "même seconde" in r[0])
MP_APPELS.clear()
sc._apparier(m_, ["9200", "9231"], ["40. TROP", "43. MEME SECONDE"])
ok("un dossier déjà regardé n'est pas relu tant que son nombre de médias n'a pas bougé", not [1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") in ("920", "923")])
# un média de plus, des deux côtés, dans un dossier déjà apparié : lui seul est apparié
sc._apparier(m_, ["9100"], ["30. 🌛 NUIT"])
MP_DOSSIERS["910"][1].append(("9106", "", 60))
F.medias["dB"].insert(0, F.fiche("ob6", 0, 9, jour="2026-12-25"))
next(f for f in F.dossiers_medias if f["id"] == "dB")["mediaCount"] = 7
sc._CACHE.clear()
sc._apparier(m_, ["9106"], ["30. 🌛 NUIT"])
p_ = sc.lire("emma")["paires"]
ok("média ajouté après coup des deux côtés : apparié, les anciennes paires ne bougent pas", p_.get("9106") == "ob6" and [p_[f"910{i}"] for i in range(6)] == [f"ob{i}" for i in range(6)])
s_, r = post("ajouter", m="emma", nom="40. TROP · ONLYCHAT")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "mym", "id": "9200"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=False)[1]
ok("à l'envoi : le média sans jumeau est compté, avec la raison", r.get("manquent") == 1 and r["pourquoi"] == ["« 40. TROP » : 3 dans le vault, 2 sur OnlyChat"] and not ecrits())

# --- get_media_batch : « 100 max » annoncé, refusé dès 21 sur OnlyFans (mesuré le 31/12/2026).
# Par 100, la relecture d'une créatrice aux scripts fournis finissait toujours en erreur.
a_zero()
F.medias["dG"] = [F.fiche(f"og{i}", i, 45) for i in range(45)]
F.dossiers_medias.append({"id": "dG", "name": "50. GRAND", "mediaCount": 45, "fromMym": True})
F.pose({"name": "50. GRAND", "steps": [{"message": "tout", "price": 0, "mediaIds": [f"og{i}" for i in range(45)]}]})
d = relire()
lots = [len(a["mediaIds"]) for n, a in F.appels if n == "get_media_batch"]
ok("le type des médias d'un script se lit par lots de 20 au plus", lots and max(lots) <= 20 and sum(lots) == 45)
ok("… ils sont tous connus, et la page ne dit pas d'erreur", all(f"oc:og{i}" in sc.lire("emma")["medias"] for i in range(45)) and not d["synchro"]["erreur"])
a_zero()
d_ = sc.lire("emma")
sc._ecrire("emma", {**d_, "medias": {k: v for k, v in d_["medias"].items() if not k.startswith("oc:og")}})
F.pose({"name": "51. PANNE", "steps": [{"message": "x", "price": 0, "mediaIds": ["og0", "og1"]}]})
F.sans_lot = True
d = relire()
ok("OnlyChat refuse de dire le type des médias : le script est rangé quand même, sans erreur à l'écran",
   seul(d, nom="51. PANNE") and seul(d, nom="51. PANNE")["etat"] == "pareil" and not d["synchro"]["erreur"] and "oc:og0" not in sc.lire("emma")["medias"])
F.sans_lot = False
relire()
ok("… et ces médias sont relus au tour suivant", "oc:og0" in sc.lire("emma")["medias"] and "oc:og1" in sc.lire("emma")["medias"])

# --- trouvés à la relecture du 31/12/2026
# la marque ne mange plus les parenthèses voisines (« (copie) » est le nom que fait le bouton Copier)
ok("la marque part sans emporter une parenthèse voisine",
   sc.sans_marque("30. NUIT · ONLYCHAT (copie)") == "30. NUIT (copie)" and sc.sans_marque("19. LIT (rouge) · ONLYCHAT") == "19. LIT (rouge)")
ok("seule entre parenthèses ou crochets, elle part avec eux", sc.sans_marque("19. LIT (OnlyChat)") == "19. LIT" and sc.sans_marque("[ONLYCHAT] 19. LIT") == "19. LIT")
ok("un mot qui continue n'est pas la marque", not sc.marque("7. ONLY CHATTE") and not sc.marque("OnlyChatter") and sc.marque("7. only chat") and sc.marque("19. ONLYCHAT2"))
ok("renommé sur OnlyChat : la marque revient comme elle était, sans parenthèse en trop",
   sc._nom_site("19. LIT (rouge) · ONLYCHAT", "19. LIT (bleu)") == "19. LIT (bleu) · ONLYCHAT" and sc._nom_site("19. LIT (ONLYCHAT)", "20. LIT") == "20. LIT (ONLYCHAT)"
   and sc._nom_site("19. LIT (rouge) · ONLYCHAT", "19. LIT (rouge)") == "19. LIT (rouge) · ONLYCHAT" and sc._nom_site("ONLYCHAT", "21. LIT") == "21. LIT ONLYCHAT")
# un dossier qui garde deux photos sans jumeau peut encore recevoir un média
sc._CACHE.clear()
sc._apparier(m_, ["9230"], ["43. MEME SECONDE"])        # apparié une première fois, à quatre (la fiche a été remise à zéro plus haut)
MP_DOSSIERS["923"][1].append(("9234", "", 60))
F.medias["dF"].insert(0, F.fiche("oc_f4", 0, 5, jour="2026-12-25"))
next(f for f in F.dossiers_medias if f["id"] == "dF")["mediaCount"] = 5
sc._CACHE.clear()
sc._apparier(m_, ["9234"], ["43. MEME SECONDE"])
p_, v_ = sc.lire("emma")["paires"], sc.lire("emma")["apparies"]["923"]
ok("deux photos sans jumeau, puis un média de plus des deux côtés : le nouveau est apparié, sans refus",
   p_.get("9234") == "oc_f4" and p_.get("9231") is None and not v_["refus"] and v_["flous"] == ["9231", "9232"] and v_["flous_oc"] == ["oc_f1", "oc_f2"])
# un refus n'est pas gardé pour toujours : le dossier du script est réessayé
sc._apparier(m_, ["9200"], ["40. TROP"])                # refusé une première fois : 3 dans le vault, 2 sur OnlyChat
d_ = sc.lire("emma")
d_["apparies"]["920"]["le"] -= 600
sc._ecrire("emma", d_)
MP_APPELS.clear()
sc._apparier(m_, ["9200"], ["40. TROP"])
ok("le refus du dossier d'un script est réessayé après quelques minutes", [1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == "920"])
MP_APPELS.clear()
sc._apparier(m_, ["9200"], ["40. TROP"])
ok("… pas à chaque passage", not [1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == "920"])

# un homonyme sans la marque ne part pas en double sur OnlyChat
a_zero()
F.pose({"name": "60. SEUL", "steps": [{"message": "x", "price": 0, "mediaIds": ["oc0"]}]})
relire()
s_, r = post("ajouter", m="emma", nom="60. SEUL")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "autre", "prix": 0, "medias": [{"src": "oc", "id": "oc1"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.appels.clear()
s_, r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=False)
ok("un homonyme sans la marque n'est pas créé en double sur OnlyChat", s_ == 400 and "déjà un script de ce nom" in r["erreur"] and not ecrits() and len(F.scripts) == 1)

# un import déjà envoyé sur OnlyChat, dont le titre MyPuls prend la marque : toujours un seul script
a_zero()
F.pose({"name": "37. W", "steps": [{"message": "travaillé", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="37. W")
d_ = sc.lire("emma")
d_["scripts"][x["cle"]].update(mypuls="16710", touche=1)
sc._ecrire("emma", d_)
MP_SCRIPTS[16710] = {"name": "37. W · ONLYCHAT", "steps": [pas_mp(20, "travaillé", 0, "77000000")]}
l_ = [s for s in relire()["scripts"] if "37. W" in s["nom"]]
ok("un import déjà envoyé dont le titre MyPuls prend la marque : un seul script, toujours relié",
   len(l_) == 1 and l_[0]["marque"] and l_[0]["oc_id"] and l_[0]["mp"]["id"] == "16710" and l_[0]["etat"] == "pareil")

# la copie attend ses paires (MyPuls en panne) : le reflet garde le lien, puis le cède au tour suivant
a_zero()
MP_DOSSIERS["924"] = ("61. TARD", [("9240", "", 0), ("9241", "", 1)])
F.medias["dH"] = [F.fiche(f"oc_h{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dH", "name": "61. TARD", "mediaCount": 2, "fromMym": True})
F.pose({"name": "61. TARD", "steps": [{"message": "m", "price": 0, "mediaIds": ["oc_h0"]}]})
relire()
MP_SCRIPTS[16711] = {"name": "61. TARD · ONLYCHAT", "steps": [pas_mp(21, "m", 0, "9240")]}
m_ = sc.model("emma")
sc._lire_mypuls(m_, True)
sc._CACHE.clear()
MP_PANNE.append(("list_media_collections", "MyPuls ne répond pas"))
n_ = sc._lire_onlychat(m_)
d_ = {"scripts": list(sc.lire("emma")["scripts"].values())}
ok("la copie attend ses paires : le reflet garde le lien ce tour-là, sans conflit",
   n_["attente"] == 1 and seul(d_, nom="61. TARD")["oc_id"] and not seul(d_, nom="61. TARD · ONLYCHAT")["oc_id"] and not seul(d_, nom="61. TARD · ONLYCHAT").get("conflit"))
del MP_PANNE[:]
sc._CACHE.clear()
d = relire()
ok("… au tour suivant la copie prend le lien : comme sur OnlyChat", seul(d, nom="61. TARD · ONLYCHAT")["etat"] == "pareil" and not seul(d, nom="61. TARD"))

# MyPuls refait ses étapes sous d'autres numéros : ce qui n'existe qu'ici reste
a_zero()
MP_SCRIPTS[16712] = {"name": "62. REFAIT · ONLYCHAT", "steps": [pas_mp(30, "un", 0, "77000000"), pas_mp(31, "deux", 9, "77000001"), pas_mp(32, "coucou", 0)]}
x = seul(relire(), nom="62. REFAIT · ONLYCHAT")
x["etapes"][0]["avant"] = "MESSAGE D'AVANT"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16712]["steps"] = [pas_mp(40, "un", 0, "77000000"), pas_mp(41, "deux bis", 9, "77000001"), pas_mp(42, "coucou toi", 0)]
relire()
x = sc.lire("emma")["scripts"][x["cle"]]
ok("MyPuls a refait ses étapes sous d'autres numéros : le message d'avant écrit ici reste",
   x["etapes"][0]["avant"] == "MESSAGE D'AVANT" and x["etapes"][0]["mp_id"] == "40" and x["etapes"][1]["message"] == "deux bis")
ok("un texte seul réécrit sur MyPuls remplace l'ancien, au lieu de s'y ajouter", x["fin"] == ["coucou toi"])

# --- seconde relecture (31/12)
# un média déjà relié, effacé puis réimporté sur OnlyChat pendant qu'un nouveau attend dans le vault : pas de paire fausse
a_zero()
m_ = sc.model("emma")
MP_DOSSIERS["925"] = ("63. REVENU", [("9250", "", 0), ("9251", "", 1), ("9252", "", 2)])
F.medias["dI"] = [F.fiche(f"oc_i{i}", i, 3) for i in range(3)]
F.dossiers_medias.append({"id": "dI", "name": "63. REVENU", "mediaCount": 3, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9250"], ["63. REVENU"])
p_ = sc.lire("emma")["paires"]
avant_ = (p_.get("9250"), p_.get("9251"), p_.get("9252"))
MP_DOSSIERS["925"][1].append(("9253", "", 60))
F.medias["dI"] = [F.fiche("oc_i1x", 0, 5, jour="2026-12-26")] + [y for y in F.medias["dI"] if y["id"] != "oc_i1"]
sc._CACHE.clear()
r = sc._apparier(m_, ["9253"], ["63. REVENU"])
p_ = sc.lire("emma")["paires"]
ok("un média relié, effacé puis réimporté sur OnlyChat : le nouveau du vault n'est pas relié à lui, et c'est dit",
   avant_ == ("oc_i0", "oc_i1", "oc_i2") and "9253" not in p_ and "oc_i1x" not in p_.values() and bool(r) and "leur jumeau dans ce dossier" in r[0])
# … de même quand c'est une photo sans jumeau (déposée à la même seconde qu'une autre) qui a été réimportée
MP_DOSSIERS["926"] = ("64. FLOUS", [("9260", "", 0), ("9261", "", 7), ("9262", "", 7), ("9263", "00:09", 9)])
F.medias["dJ"] = [F.fiche(f"oc_j{i}", i, 4, 9 if i == 3 else None) for i in range(4)]
F.dossiers_medias.append({"id": "dJ", "name": "64. FLOUS", "mediaCount": 4, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9260"], ["64. FLOUS"])
v_ = sc.lire("emma")["apparies"]["926"]
MP_DOSSIERS["926"][1].append(("9264", "", 60))
F.medias["dJ"] = [F.fiche("oc_j1x", 0, 5, jour="2026-12-26")] + [y for y in F.medias["dJ"] if y["id"] != "oc_j1"]
sc._CACHE.clear()
r = sc._apparier(m_, ["9264"], ["64. FLOUS"])
p_ = sc.lire("emma")["paires"]
ok("… de même quand c'est une photo sans jumeau qui a été réimportée",
   v_["flous_oc"] == ["oc_j1", "oc_j2"] and not v_["refus"] and "9264" not in p_ and "oc_j1x" not in p_.values() and bool(r) and "leur jumeau dans ce dossier" in r[0])


# un refus qui dure : les essais s'espacent, le dossier n'est plus relu toutes les 2 minutes
def vieillir(k, s):
    d_ = sc.lire("emma")
    d_["apparies"][k]["le"] -= s
    sc._ecrire("emma", d_)


def relu(k):
    MP_APPELS.clear()
    sc._apparier(m_, ["9253"], ["63. REVENU"])
    return bool([1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == k])


v_ = sc.lire("emma")["apparies"]["925"]
ok("un refus compte ses essais : 2 min, puis 4, 8… jusqu'à une heure",
   v_["essais"] == 1 and sc._attente_refus(v_) == 120 and sc._attente_refus({"essais": 2}) == 240 and sc._attente_refus({"essais": 40}) == 3600 and sc._attente_refus({}) == 120)
vieillir("925", 150)
r1, e1 = relu("925"), sc.lire("emma")["apparies"]["925"]["essais"]
vieillir("925", 150)
r2 = relu("925")
vieillir("925", 150)
r3 = relu("925")
ok("refusé deux fois de suite : l'essai suivant attend 4 minutes, pas 2", r1 and e1 == 2 and not r2 and r3 and sc.lire("emma")["apparies"]["925"]["essais"] == 3)

# OnlyChat a déjà ce nom et la relecture échoue pendant l'envoi : « réessaie », pas « change son nom »
a_zero()
F.pose({"name": "65. PANNE", "steps": [{"message": "x", "price": 0, "mediaIds": ["oc0"]}]})
relire()
s_, r = post("ajouter", m="emma", nom="65. PANNE")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "autre", "prix": 0, "medias": [{"src": "oc", "id": "oc1"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
v_ = seul(etat(), cle=x["cle"])["v"]
F.appels.clear()
# la première lecture (les noms d'OnlyChat) passe, puis OnlyChat ne répond plus : la relecture qui suit échoue
F2, passes, dors = oc._poster, [0], oc.time.sleep


def muet_ensuite(k, co):
    passes[0] += 1
    if passes[0] > 1:
        raise TimeoutError()
    return F2(k, co)


oc._poster, oc.time.sleep = muet_ensuite, (lambda s: None)
s_, r = post("envoyer", m="emma", cle=x["cle"], v=v_, essai=False)
oc._poster, oc.time.sleep = F2, dors
ok("OnlyChat a déjà ce nom et la relecture échoue : « réessaie », pas « change son nom »",
   s_ == 400 and "Réessaie" in r["erreur"] and "change son nom" not in r["erreur"] and not ecrits() and len(F.scripts) == 1)

# --- médias du Drive rangés dans leur script (remplir) : rien n'est sauté sans le dire, et ce qui manquait est retenté
a_zero()
m_ = sc.model("emma")
ARR = []
_arr0, _cpt0 = sc.sd.te.arrives, sc.sd.te.comptes
sc.sd.te.arrives = lambda dk, source: copy.deepcopy(ARR) if (dk, source) == (sc._dk(m_), sc.sd.SOURCE) else []
sc.sd.te.comptes = lambda: {sc._dk(m_): sc._compte_mypuls(m_)}


def medias_de(nom):
    s = seul({"scripts": list(sc.lire("emma")["scripts"].values())}, nom=nom)
    return [[x["id"] for x in e["medias"]] for e in s["etapes"]] if s else None


def lu(k):
    return bool([1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == k])


MP_DOSSIERS["930"] = ("70. DRIVE", [("9300", "", 0), ("9301", "", 1), ("9302", "", 2), ("9303", "", 3)])
ARR[:] = [{"id": "env1", "dossier": {"id": "930", "nom": "70. DRIVE"}, "suite": {"etapes": [["f1", "f2"], ["f3", "f4"]]},
           "numeros": {"f1": "9300", "f2": "9301", "f3": "9300", "f4": "9303"}}]
r = sc.remplir(m_)
ok("deux fichiers avec le même numéro : le second n'est pas placé, et c'est compté",
   r.get("places") == 3 and r.get("doubles") == 1 and r.get("manquent") == 0 and r.get("restent") == ["f3"] and medias_de("70. DRIVE") == [["9300", "9301"], ["9303"]])
# un fichier arrivé sans numéro : compté dans les manquants, et pas retenté tant que la file ne connaît pas son numéro
ARR[:] = [{"id": "env0", "dossier": {"id": "930", "nom": "70. DRIVE"}, "suite": {"etapes": [["h1", "h2"]]}, "numeros": {"h1": "9302", "h2": ""}}]
r = sc.remplir(m_)
d_ = sc.lire("emma")
d_["remplis"]["env0"]["le"] -= 9000
sc._ecrire("emma", d_)
MP_APPELS.clear()
r2 = sc.remplir(m_)
ok("un fichier sans numéro compte dans les manquants, sans nouvel essai inutile",
   r.get("places") == 1 and r.get("manquent") == 1 and r.get("restent") == ["h2"] and r2.get("essais") == 1 and not lu("930") and medias_de("70. DRIVE")[-1] == ["9302"])

# MyPuls montre le dossier en retard : ce qui manquait est retenté, rangé avec son étape, sans remettre ce qui a été retiré depuis
MP_DOSSIERS["931"] = ("71. RETARD", [("9310", "", 0), ("9311", "", 1)])
ARR[:] = [{"id": "env2", "dossier": {"id": "931", "nom": "71. RETARD"}, "suite": {"etapes": [["g1", "g2", "g3"], ["g4"]]},
           "numeros": {"g1": "9310", "g2": "9311", "g3": "9312", "g4": "9313"}}]
sc._CACHE.clear()
r1 = sc.remplir(m_)
sc._CHERCHE["env2"] -= 600
r2 = sc.remplir(m_)
ok("médias pas encore montrés : on attend, puis on range ce qui est là et on note ce qui reste",
   r1 == {"attend": True} and r2.get("places") == 2 and r2.get("manquent") == 2 and r2.get("restent") == ["g3", "g4"] and r2.get("essais") == 1 and medias_de("71. RETARD") == [["9310", "9311"]])
MP_DOSSIERS["931"][1].extend([("9312", "", 2), ("9313", "", 3)])
d_ = sc.lire("emma")
s_ = next(s for s in d_["scripts"].values() if s["nom"] == "71. RETARD")
s_["etapes"][0]["medias"] = [x for x in s_["etapes"][0]["medias"] if x["id"] != "9310"]     # retiré à la main entre-temps
sc._ecrire("emma", d_)
MP_APPELS.clear()
r3 = sc.remplir(m_)
ok("… pas de nouvel essai tout de suite", r3.get("essais") == 1 and not lu("931"))
d_ = sc.lire("emma")
d_["remplis"]["env2"]["le"] -= 300
sc._ecrire("emma", d_)
r4 = sc.remplir(m_)
ok("… quelques minutes après : les retardataires sont rangés, avec leur étape quand elle existe, et ce qui avait été retiré ne revient pas",
   r4.get("places") == 4 and r4.get("manquent") == 0 and r4.get("restent") == [] and r4.get("essais") == 2 and medias_de("71. RETARD") == [["9311", "9312"], ["9313"]])
d_ = sc.lire("emma")
d_["remplis"]["env2"]["le"] -= 9000
sc._ecrire("emma", d_)
MP_APPELS.clear()
sc.remplir(m_)
ok("… plus rien à placer : plus de relecture du dossier", not lu("931"))
ok("un remplissage n'est pas retenté sans fin, ni trop tôt",
   sc._a_retenter({"restent": ["x"], "essais": 7, "le": 0}, {"x": "1"}) and not sc._a_retenter({"restent": ["x"], "essais": 8, "le": 0}, {"x": "1"})
   and not sc._a_retenter({"restent": ["x"], "essais": 3, "le": time.time() - 300}, {"x": "1"}) and sc._a_retenter({"restent": ["x"], "essais": 3, "le": time.time() - 500}, {"x": "1"})
   and not sc._a_retenter({"restent": [], "essais": 1, "le": 0}, {}))
# le script rempli au premier essai a été retiré depuis : les retardataires ne le refont pas, et on n'insiste pas
MP_DOSSIERS["932"] = ("72. RETIRE", [("9320", "", 0)])
ARR[:] = [{"id": "env3", "dossier": {"id": "932", "nom": "72. RETIRE"}, "suite": {"etapes": [["r1", "r2"]]}, "numeros": {"r1": "9320", "r2": "9321"}}]
sc._CACHE.clear()
sc.remplir(m_)
sc._CHERCHE["env3"] -= 600
r1 = sc.remplir(m_)
d_ = sc.lire("emma")
d_["scripts"].pop(r1["cle"])
d_["remplis"]["env3"]["le"] -= 300
sc._ecrire("emma", d_)
MP_DOSSIERS["932"][1].append(("9321", "", 1))
r2 = sc.remplir(m_)
MP_APPELS.clear()
d_ = sc.lire("emma")
d_["remplis"]["env3"]["le"] -= 9000
sc._ecrire("emma", d_)
r3 = sc.remplir(m_)
ok("un script retiré entre deux essais n'est pas refait, et l'essai s'arrête là",
   r1.get("places") == 1 and r1.get("restent") == ["r2"] and medias_de("72. RETIRE") is None and r2.get("cle") == "" and r2.get("manquent") == 1
   and r2.get("essais") == sc.REMPLIR_ESSAIS and {**r3, "le": 0} == {**r2, "le": 0} and not lu("932"))
# MyPuls muet pendant un nouvel essai : l'erreur remonte, l'heure de l'essai avance, le compte d'essais ne bouge pas
MP_DOSSIERS["933"] = ("73. MUET", [("9330", "", 0)])
ARR[:] = [{"id": "env4", "dossier": {"id": "933", "nom": "73. MUET"}, "suite": {"etapes": [["u1", "u2"]]}, "numeros": {"u1": "9330", "u2": "9331"}}]
sc._CACHE.clear()
sc.remplir(m_)
sc._CHERCHE["env4"] -= 600
sc.remplir(m_)
d_ = sc.lire("emma")
d_["remplis"]["env4"]["le"] -= 300
sc._ecrire("emma", d_)
MP_PANNE[:] = [("list_media", "panne d'essai")]
MP_APPELS.clear()
try:
    sc.remplir(m_)
    dit_ = ""
except sc.Refus as ex:
    dit_ = str(ex)
n1 = len([1 for n, a in MP_APPELS if n == "list_media"])
try:
    sc.remplir(m_)                      # juste après : rien n'est relu, on attend le prochain essai
    apres = len([1 for n, a in MP_APPELS if n == "list_media"])
except sc.Refus:
    apres = -1
v_ = sc.lire("emma")["remplis"]["env4"]
ok("MyPuls muet pendant un nouvel essai : dit, pas compté comme un essai, et pas relancé à chaque rafraîchissement",
   "panne d'essai" in dit_ and n1 == 1 and apres == 1 and v_.get("essais") == 1 and time.time() - v_["le"] < 60 and v_.get("restent") == ["u2"] and not MP_PANNE)
MP_PANNE[:] = []
# la file envoie au vault d'un autre compte de la même model (sa fiche MYM) : cette fiche-ci ne range rien et ne note rien
ARR[:] = [{"id": "env9", "dossier": {"id": "930", "nom": "70. DRIVE"}, "suite": {"etapes": [["k1"]]}, "numeros": {"k1": "9303"}}]
sc.sd.te.comptes = lambda: {sc._dk(m_): 424242}
MP_APPELS.clear()
r = sc.remplir(m_)
ok("un envoi parti vers l'autre compte de la model n'est ni rangé ni noté ici", r == {} and not lu("930") and "env9" not in sc.lire("emma").get("remplis", {}))
sc.sd.te.arrives, sc.sd.te.comptes = _arr0, _cpt0

# ============ relecture du 31/12 au matin (paires, suivi de MyPuls, lien avec OnlyChat, pannes) ============
# --- appariement : ce qui ne se contrôle pas n'est pas apparié
a_zero()
m_ = sc.model("emma")
# (le serveur vit à l'heure UTC : sans le déplacer le temps du contrôle, il passerait même avec une date lue à l'heure locale)
_tz = os.environ.get("TZ")
os.environ["TZ"] = "AAA-3"                              # trois heures à l'est de UTC, sans base de fuseaux à lire
time.tzset()
ok("une date sans fuseau se lit en UTC, pas à l'heure du serveur",
   time.localtime(1798000000).tm_gmtoff == 3 * 3600
   and sc._instant("2026-12-20T10:00:00") == sc._instant("2026-12-20T10:00:00Z") == sc._instant("2026-12-20T11:00:00+01:00"))
if _tz is None:
    os.environ.pop("TZ", None)
else:
    os.environ["TZ"] = _tz
time.tzset()
MP_DOSSIERS["940"] = ("80. APRES", [("9400", "", 0), ("9401", "", 1), ("9403", "", 3), ("9404", "", 4), ("9405", "", 5), ("9406", "", 0, "2026-12-21")])
MP_DOSSIERS["941"] = ("81. DESORDRE", [("9410", "", 5), ("9411", "", 1)])
MP_DOSSIERS["942"] = ("82. A L'ENVERS", [("9420", "", 0), ("9421", "", 1)])
MP_DOSSIERS["943"] = ("83. SANS DATE", [("9430", "", 0, "jamais")])
MP_DOSSIERS["944"] = ("84. SANS DATE OC", [("9440", "", 0)])
MP_DOSSIERS["945"] = ("85. DOUBLE", [("9450", "", 0)])
MP_DOSSIERS["946"] = ("85. DOUBLE", [("9460", "", 0)])
F.medias.update({"dK": [F.fiche(f"oc_k{i}", i, 6) for i in range(6)],
                 "dL": [F.fiche(f"oc_l{i}", i, 2) for i in range(2)],
                 "dM": [F.fiche("oc_m1", 1, 2), F.fiche("oc_m0", 0, 2)],
                 "dN": [F.fiche("oc_n0", 0, 1)],
                 "dO": [{**F.fiche("oc_o0", 0, 1), "createdAt": None}],
                 "dP": [F.fiche("oc_p0", 0, 1)]})
F.dossiers_medias += [{"id": k, "name": n, "mediaCount": len(F.medias[k]), "fromMym": True} for k, n in
                      (("dK", "80. APRES"), ("dL", "81. DESORDRE"), ("dM", "82. A L'ENVERS"), ("dN", "83. SANS DATE"), ("dO", "84. SANS DATE OC"), ("dP", "85. DOUBLE"))]
sc._CACHE.clear()
r = sc._apparier(m_, ["9400", "9406"], ["80. APRES"])
ok("une photo retirée du vault, une autre déposée après l'import sur OnlyChat (même nombre) : rien n'est apparié, et c'est dit",
   len(r) == 1 and "après l'import" in r[0] and not [k for k in sc.lire("emma")["paires"] if k.startswith("940")])
ok("dates de dépôt qui ne suivent pas les numéros : pas apparié",
   "ne suivent pas les numéros" in sc._apparier(m_, ["9410"], ["81. DESORDRE"])[0] and "9410" not in sc.lire("emma")["paires"])
ok("liste d'OnlyChat qui n'est plus du plus récent au plus ancien : pas apparié",
   "du plus récent au plus ancien" in sc._apparier(m_, ["9420"], ["82. A L'ENVERS"])[0] and "9420" not in sc.lire("emma")["paires"])
ok("MyPuls sans date de dépôt : pas apparié", "date de dépôt" in sc._apparier(m_, ["9430"], ["83. SANS DATE"])[0] and "9430" not in sc.lire("emma")["paires"])
ok("OnlyChat sans date de création : pas apparié", "date de création" in sc._apparier(m_, ["9440"], ["84. SANS DATE OC"])[0] and "9440" not in sc.lire("emma")["paires"])
ok("deux dossiers du vault du même nom : le site ne choisit pas, et le dit",
   "plusieurs dossiers portent ce nom" in sc._apparier(m_, ["9450"], ["85. DOUBLE"])[0] and "9450" not in sc.lire("emma")["paires"])
# un média apparu au milieu d'un dossier déjà apparié
MP_DOSSIERS["947"] = ("86. MILIEU", [("9470", "", 0), ("9472", "", 2), ("9474", "", 4)])
F.medias["dR"] = [F.fiche(f"oc_r{i}", i, 3) for i in range(3)]
F.dossiers_medias.append({"id": "dR", "name": "86. MILIEU", "mediaCount": 3, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9470"], ["86. MILIEU"])
MP_DOSSIERS["947"][1].insert(1, ("9471", "", 1))            # un numéro entre deux déjà appariés
F.medias["dR"].insert(0, F.fiche("oc_r3", 0, 9, jour="2026-12-25"))
next(f for f in F.dossiers_medias if f["id"] == "dR")["mediaCount"] = 4
sc._CACHE.clear()
r = sc._apparier(m_, ["9471"], ["86. MILIEU"])
p_ = sc.lire("emma")["paires"]
ok("un média apparu au milieu d'un dossier déjà apparié : rien de neuf n'est apparié, les anciennes paires restent, et c'est dit",
   bool(r) and "au milieu" in r[0] and "9471" not in p_ and (p_.get("9470"), p_.get("9472"), p_.get("9474")) == ("oc_r0", "oc_r1", "oc_r2"))
# le dossier qui tient les médias d'un script ne porte pas son nom : son refus est dit, et il est réessayé sur une liste relue
MP_DOSSIERS["948"] = ("1. BAIN ROSE", [("9480", "", 0), ("9481", "", 1)])
F.medias["dS"] = [F.fiche("oc_s0", 0, 2, jour="2026-12-22"), F.fiche("oc_s1", 1, 2)]           # importé en deux fois
F.dossiers_medias.append({"id": "dS", "name": "1. BAIN ROSE", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
r = sc._apparier(m_, ["9480"], ["BAIN"])
ok("le dossier des médias ne porte pas le nom du script : son refus est dit quand même", len(r) == 1 and "1. BAIN ROSE" in r[0] and "plusieurs fois" in r[0])
F.medias["dS"] = [F.fiche(f"oc_s{i}", i, 2) for i in range(2)]                                   # réimporté d'un coup là-bas
r = sc._apparier(m_, ["9480"], ["BAIN"])
ok("… pas réessayé tout de suite", len(r) == 1 and "9480" not in sc.lire("emma")["paires"])
vieillir("948", 600)
r = sc._apparier(m_, ["9480"], ["BAIN"])
ok("… réessayé après l'attente, sur une liste d'OnlyChat relue (pas celle du cache de 10 min)", r == [] and sc.lire("emma")["paires"].get("9480") == "oc_s0")

# --- suivi de MyPuls : le travail fait ici ne part pas sans un choix
a_zero()
MP_SCRIPTS[16720] = {"name": "70. REFAITE · ONLYCHAT", "steps": [pas_mp(50, "un", 0, "77000000"), pas_mp(51, "deux", 9, "77000001")]}
x = seul(relire(), nom="70. REFAITE · ONLYCHAT")
x["etapes"][1].update(avant="attends un peu", apres=[{"texte": "alors ?", "delai": 20, "medias": []}], nego=["NEGO"])
post("enregistrer", m="emma", cle=x["cle"], script=x)
ok("(un message d'avant écrit ici : toujours « comme sur MyPuls », qui ne le connaît pas)", seul(etat(), cle=x["cle"])["mp"]["etat"] == "pareil")
MP_SCRIPTS[16720]["steps"][1] = pas_mp(99, "deux, corrigé", 9, "77000001")        # effacée puis refaite là-bas, texte corrigé
x = seul(relire(), cle=x["cle"])
ok("une étape refaite sur MyPuls sous un autre numéro, texte corrigé : son message d'avant et ses messages d'après ne partent pas sans un choix",
   x["mp"]["etat"] == "conflit" and x["etapes"][1]["avant"] == "attends un peu" and [q["texte"] for q in x["etapes"][1]["apres"]] == ["alors ?"]
   and [(z["ou"], z["quoi"]) for z in x["choix_mp"]] == [(2, "message")])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(relire(), cle=x["cle"])
ok("garder le site : ses étapes restent, la version de MyPuls est connue (plus de choix à refaire), l'ancienne est à la corbeille",
   x["mp"]["etat"] == "different" and "choix_mp" not in x and x["etapes"][1]["message"] == "deux" and x["etapes"][1]["avant"] == "attends un peu"
   and x["etapes"][1]["nego"] == ["NEGO"] and sc.lire("emma")["corbeille"][0]["motif"] == "choix entre le site et MyPuls")
MP_SCRIPTS[16724] = {"name": "74. VIDEE · ONLYCHAT", "steps": [pas_mp(52, "un", 0, "77000000"), pas_mp(53, "deux", 0, "77000001")]}
x = seul(relire(), nom="74. VIDEE · ONLYCHAT")
x["etapes"][1]["avant"] = "regarde"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16724]["steps"][1] = pas_mp(53, "deux")                                 # vidée de ses médias là-bas : un simple texte
x = seul(relire(), cle=x["cle"])
ok("une étape vidée de ses médias sur MyPuls (elle y devient un simple texte) : celle d'ici, travaillée, ne disparaît pas sans un choix",
   x["mp"]["etat"] == "conflit" and len(x["etapes"]) == 2 and x["etapes"][1]["avant"] == "regarde")
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("prendre MyPuls : c'est le choix du propriétaire, l'étape part (elle reste à la corbeille) et son texte devient un message bleu",
   len(x["etapes"]) == 1 and x["fin"] == ["deux"] and x["mp"]["etat"] == "pareil"
   and sc.lire("emma")["corbeille"][0]["script"]["etapes"][1]["avant"] == "regarde")
# une ligne bleue venue de MyPuls, réécrite ici, ne revient pas au premier changement là-bas
MP_SCRIPTS[16721] = {"name": "71. BLEU · ONLYCHAT", "steps": [pas_mp(60, "un", 0, "77000000"), pas_mp(61, "transition de MyPuls"), pas_mp(62, "deux", 9, "77000001")]}
x = seul(relire(), nom="71. BLEU · ONLYCHAT")
ok("(le texte seul de MyPuls arrive en transition bleue)", x["etapes"][0]["entre"] == ["transition de MyPuls"])
x["etapes"][0]["entre"] = ["transition réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16721]["steps"][2]["price"] = 12                                         # autre chose change là-bas
x = seul(relire(), cle=x["cle"])
ok("une ligne bleue réécrite ici ne revient pas à côté de sa version réécrite quand MyPuls change autre chose",
   x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["etapes"][1]["prix"] == 12 and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16721]["steps"].insert(2, pas_mp(63, "nouvelle transition de MyPuls"))
x = seul(relire(), cle=x["cle"])
ok("… une ligne neuve de MyPuls, elle, arrive", x["etapes"][0]["entre"] == ["transition réécrite ici", "nouvelle transition de MyPuls"])
# la corbeille d'une copie que MyPuls suit encore
MP_SCRIPTS[16722] = {"name": "72. SEUL · ONLYCHAT", "steps": [pas_mp(70, "x", 0, "77000000")]}
x = seul(relire(), nom="72. SEUL · ONLYCHAT")
s_, r = post("agir", m="emma", action="corbeille", cle=x["cle"])
ok("corbeille refusée pour une copie que MyPuls suit (elle reviendrait brute deux minutes après), et l'écran le sait d'avance",
   s_ == 400 and "MyPuls" in r["erreur"] and x["mp"]["suivi"] is True and seul(relire(), cle=x["cle"]))
MP_SCRIPTS[16722]["name"] = "72. SEUL"
x = seul(relire(), cle=x["cle"])
ok("la marque retirée sur MyPuls : la corbeille passe, et le script ne revient pas",
   x["nom"] == "72. SEUL" and x["mp"]["suivi"] is False and post("agir", m="emma", action="corbeille", cle=x["cle"])[0] == 200
   and not [1 for s in relire()["scripts"] if "72. SEUL" in s["nom"]])
MP_SCRIPTS[16725] = {"name": "75. PARTI · ONLYCHAT", "steps": [pas_mp(71, "x", 0, "77000000")]}
x = seul(relire(), nom="75. PARTI · ONLYCHAT")
del MP_SCRIPTS[16725]
x = seul(relire(), cle=x["cle"])
ok("effacée sur MyPuls : dit, la corbeille passe, et elle ne revient pas",
   x["mp"]["etat"] == "absent" and x["mp"]["suivi"] is False and post("agir", m="emma", action="corbeille", cle=x["cle"])[0] == 200
   and not [1 for s in relire()["scripts"] if "75. PARTI" in s["nom"]])

# --- lien avec OnlyChat
# effacé puis refait sur OnlyChat sous le même nom : la copie reprend le lien
a_zero()
MP_SCRIPTS[16723] = {"name": "73. REFAIT LA-BAS · ONLYCHAT", "steps": [pas_mp(80, "un", 0, "77000000")]}
o = F.pose({"name": "73. REFAIT LA-BAS", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="73. REFAIT LA-BAS · ONLYCHAT")
del F.scripts[o["id"]]
x1 = seul(relire(), cle=x["cle"])
o2 = F.pose({"name": "73. REFAIT LA-BAS", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
d = relire()
x2 = seul(d, cle=x["cle"])
ok("effacé puis refait sur OnlyChat sous le même nom : la copie reprend le lien, sans reflet caché à côté",
   x["etat"] == "pareil" and x["oc_id"] == o["id"] and x1["etat"] == "absent" and x2["etat"] == "pareil" and x2["oc_id"] == o2["id"]
   and len([s for s in d["scripts"] if "73. REFAIT" in s["nom"]]) == 1)
del F.scripts[o2["id"]]
o3 = F.pose({"name": "73. REFAIT LA-BAS", "steps": [{"message": "un, refait", "price": 0, "mediaIds": ["oc0"]}]})     # effacé ET refait entre deux lectures
d = relire()
ok("vu absent pour la première fois : personne ne change de script sur une seule liste (elle peut être incomplète)",
   seul(d, cle=x["cle"])["etat"] == "absent" and seul(d, nom="73. REFAIT LA-BAS")["oc_id"] == o3["id"])
d = relire()
x3 = seul(d, cle=x["cle"])
ok("… à la lecture suivante la copie reprend le lien ; pas le même contenu : deux versions à choisir, rien n'est écrasé",
   x3["oc_id"] == o3["id"] and x3["etat"] == "conflit" and x3["etapes"][0]["message"] == "un" and not seul(d, nom="73. REFAIT LA-BAS"))
# deux titres ONLYCHAT pour un seul script d'OnlyChat
a_zero()
MP_SCRIPTS[16730] = {"name": "77. JUMEAUX · ONLYCHAT", "steps": [pas_mp(90, "a", 0, "77000000")]}
MP_SCRIPTS[16731] = {"name": "77. JUMEAUX (ONLYCHAT)", "steps": [pas_mp(91, "b", 0, "77000001")]}
F.pose({"name": "77. JUMEAUX", "steps": [{"message": "a", "price": 0, "mediaIds": ["oc0"]}]})
sc._DEJA_DIT.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    d = relire()
ok("deux titres ONLYCHAT pour un seul script d'OnlyChat : aucun n'est relié, et le journal le dit",
   [s["oc_id"] for s in d["scripts"] if s["marque"]] == ["", ""] and sc._SYNCHRO["emma"]["bilan"]["ambigus"] == 1
   and "même nom avec la marque" in journal_.getvalue() and "77. JUMEAUX" in journal_.getvalue())

# --- envoi
# une relecture de fond commencée avant un envoi ne remet pas l'ancienne version
a_zero()
o = F.pose({"name": "74. COURSE", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="74. COURSE")
t0 = time.time()
perime = [oc.script(copy.deepcopy(o), "mym")]             # ce qu'une relecture de fond a lu avant l'envoi
x["etapes"][0]["prix"] = 9
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
sc.recevoir("emma", perime, [], depuis=t0)
x = seul(etat(), cle=x["cle"])
ok("une relecture commencée avant l'envoi ne remet pas l'ancienne version sur le site",
   x["etapes"][0]["prix"] == 9 and x["etat"] == "pareil" and F.scripts[o["id"]]["steps"][0]["price"] == 900)
s_, r = post("ajouter", m="emma", nom="75. NEUF")
y = seul(etat(), cle=r["cle"])
y["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "oc", "id": "oc1"}], "apres": []}]
post("enregistrer", m="emma", cle=y["cle"], script=y)
t0 = time.time()
perime = [oc.script(copy.deepcopy(s), "mym") for s in F.scripts.values()]      # la liste lue avant la création
post("envoyer", m="emma", cle=y["cle"], v=seul(etat(), cle=y["cle"])["v"], essai=False)
sc.recevoir("emma", perime, [], depuis=t0)
y = seul(etat(), cle=y["cle"])
ok("… et ne dit pas « effacé sur OnlyChat » le script tout juste créé", y["etat"] == "pareil" and y["oc_id"] and len(F.scripts) == 2)
sc.recevoir("emma", perime, [], depuis=time.time() + 1)
ok("(une lecture commencée après l'envoi, elle, a le dernier mot)", seul(etat(), cle=y["cle"])["etat"] == "absent")
# la création est passée, mais la relecture qui la suit a échoué : le script est relié, et une lecture commencée avant ne le dit pas effacé
# (« effacé sur OnlyChat » refuse l'envoi et conseille une copie : elle partirait en double)
s_, r = post("ajouter", m="emma", nom="78. COUPE")
z = seul(etat(), cle=r["cle"])
z["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "oc", "id": "oc2"}], "apres": []}]
post("enregistrer", m="emma", cle=z["cle"], script=z)
t0, n_avant = time.time(), len(F.scripts)
perime = [oc.script(copy.deepcopy(s), "mym") for s in F.scripts.values()]      # la liste lue avant la création
v_ = seul(etat(), cle=z["cle"])["v"]
oc.time.sleep, dors0_ = (lambda s: None), oc.time.sleep        # (le connecteur réessaie une lecture muette : sans attendre ici)
F0_ = oc._poster


def sans_relecture(k, co):
    if co["params"]["name"] == "get_script":
        raise TimeoutError()
    return F0_(k, co)


oc._poster = sans_relecture
s_, r = post("envoyer", m="emma", cle=z["cle"], v=v_, essai=False)
oc._poster, oc.time.sleep = F0_, dors0_
sc.recevoir("emma", perime, [], depuis=t0)
z = seul(etat(), cle=z["cle"])
ok("créé là-bas mais pas relu (OnlyChat muet juste après) : une lecture commencée avant ne le dit pas « effacé sur OnlyChat »",
   s_ != 200 and bool(z["oc_id"]) and z["etat"] != "absent" and len(F.scripts) == n_avant + 1)
# deux envois du même script en même temps
a_zero()
s_, r = post("ajouter", m="emma", nom="76. DEUX CLICS · ONLYCHAT")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "oc", "id": "oc0"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
sc._ENVOIS.add(("emma", x["cle"]))                        # un premier envoi est en route
F.appels.clear()
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
s2_, r2 = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=True)
ok("deux envois du même script en même temps : le second est refusé, rien n'est créé ; l'essai, qui n'écrit rien, passe",
   s_ == 400 and "déjà en cours" in r["erreur"] and not ecrits() and s2_ == 200 and r2.get("nouveau") is True)
sc._ENVOIS.discard(("emma", x["cle"]))
F.panne = ("create_script", "avant")
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
ok("un envoi qui échoue libère la place", s_ == 400 and not sc._ENVOIS and not F.scripts)
s_, r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=False)
ok("… et le suivant passe : un seul script créé", s_ == 200 and r.get("envoye") and len(F.scripts) == 1 and not sc._ENVOIS)

# --- après un bouton de la liste, la relecture est légère
a_zero()
for k_ in range(3):
    F.pose({"name": f"8{k_}. LISTE", "steps": [{"message": "m", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="80. LISTE")
F.appels.clear()
s_, r = post("agir", m="emma", action="premier", cle=x["cle"], val=True)
lus_ = [n for n, _ in F.appels]
ok("après un bouton de la liste, les scripts connus ne sont pas relus un par un",
   s_ == 200 and not r.get("pas_relu") and "set_first_script" in lus_ and "get_script" not in lus_ and lus_.count("list_scripts") == 1)
x = seul(etat(), cle=x["cle"])
ok("… et le réglage changé là-bas est arrivé sur le site, sans toucher au reste", x["premier"] is True and x["etat"] == "pareil" and len(x["etapes"]) == 1)
F.appels.clear()
post("agir", m="emma", action="dupliquer", cle=x["cle"])
lus_ = [n for n, _ in F.appels]
ok("… un script neuf (une copie faite là-bas), lui, est lu en entier", lus_.count("get_script") == 1 and len([s for s in etat()["scripts"] if "LISTE" in s["nom"]]) == 4)
# renommé là-bas entre-temps : la relecture légère ne le voit pas, la suivante si
next(s for s in F.scripts.values() if s["name"] == "81. LISTE")["steps"][0]["message"] = "retouché là-bas"
post("agir", m="emma", action="premier", cle=x["cle"], val=False)
ok("(ce qui a changé là-bas dans un script attend la relecture entière : rien n'est perdu)",
   seul(etat(), nom="81. LISTE")["etapes"][0]["message"] == "m" and seul(relire(), nom="81. LISTE")["etapes"][0]["message"] == "retouché là-bas")
oc.time.sleep, dors_ = (lambda s: None), oc.time.sleep
F2_ = oc._poster


def muet_apres(k, co):
    if co["params"]["name"].startswith(("list_", "get_")):
        raise TimeoutError()
    return F2_(k, co)


oc._poster = muet_apres
s_, r = post("agir", m="emma", action="premier", cle=x["cle"], val=True)
oc._poster, oc.time.sleep = F2_, dors_
ok("le clic est parti mais OnlyChat ne se laisse pas relire : l'écran le dit au lieu de montrer l'ancien état comme si de rien n'était",
   s_ == 200 and r.get("pas_relu") is True and F.scripts[x["oc_id"]]["firstScriptToUse"] is True)
relire()

# --- OnlyChat en panne : un seul nouvel essai par minute, pas un par requête
sc._CACHE["createurs"] = (time.time() - sc.VAULT_S - 5, sc._createurs())       # la liste gardée a plus de 10 minutes
oc.time.sleep, n_ = (lambda s: None), [0]


def muet(k, co):
    n_[0] += 1
    raise TimeoutError()


oc._poster = muet
l1_ = sc._createurs()
essais_ = n_[0]
l2_ = sc._createurs()
oc._poster, oc.time.sleep = F2_, dors_
ok("OnlyChat en panne : la liste gardée sert, et les requêtes suivantes ne retentent pas le réseau chacune",
   l1_ == l2_ and l1_ and essais_ > 0 and n_[0] == essais_)
sc._CACHE.pop("createurs", None)

# --- le journal ne porte jamais l'adresse signée d'un média
journal_ = io.StringIO()
_v = sc._telecharger


def _casse(url):
    raise RuntimeError("403 Client Error: Forbidden for url: " + url + "?sig=SECRET")


sc._telecharger = _casse
with contextlib.redirect_stdout(journal_):
    r = c.get("/scripts/vignette/emma/mym/999001")
sc._telecharger = _v
ok("une adresse signée ne part pas dans le journal quand le téléchargement échoue",
   r.status_code == 404 and "grande photo 999001 : RuntimeError" in journal_.getvalue() and "SECRET" not in journal_.getvalue()
   and "https://" not in journal_.getvalue() and "img.exemple" not in journal_.getvalue())
ok("… ni dans une erreur générale : le message reste, sans l'adresse",
   sc._sans_adresse(RuntimeError("Max retries exceeded with url: /v/abc?sig=SECRET (Caused by X)")) == "RuntimeError Max retries exceeded with <adresse> (Caused by X)"
   and "SECRET" not in sc._sans_adresse(ValueError("échec sur https://cdn.exemple/a?sig=SECRET")))

# --- list_creators : les deux formes, Telegram laissé de côté et dit
oc._DIT.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    l_ = oc._createurs_de(CLE)
ok("rangée par plateforme : Telegram est laissé de côté, et le journal dit combien",
   [x["plateforme"] for x in l_] == ["mym", "onlyfans"] and "1 sur telegram" in journal_.getvalue())
_lc = F.f_list_creators
F.f_list_creators = lambda a: {"data": [{"id": "cr1", "name": "Emmabrn", "platform": "mym"}, {"id": "tg1", "name": "Jessie", "platform": "telegram"},
                                        {"id": "cr2", "name": "Autre", "platform": "OnlyFans"}], "totalCount": 3}
l_ = oc._createurs_de(CLE)
F.f_list_creators = _lc
ok("à plat, chaque créatrice avec son `platform` : lue pareil, Telegram laissé de côté", [(x["id"], x["plateforme"]) for x in l_] == [("cr1", "mym"), ("cr2", "onlyfans")])

# --- un envoi n'allume ni n'éteint jamais rien : aucun n'a porté isActive, de toute la suite
envois_ = [ks for n, ks in F.tous if n in ("create_script", "update_script")]
ok("aucun envoi de la suite n'a porté isActive (seul l'interrupteur, sur un clic, allume ou éteint)",
   len(envois_) >= 5 and not [1 for ks in envois_ if "isActive" in ks] and "isActive" not in oc.pour_envoi(sc.lire("emma")["scripts"][x["cle"]], "mym")
   and {n for n, ks in F.tous if "isActive" in ks} <= {"set_script_active", "set_script_folder_active"})

# --- le JavaScript de l'écran se lit (une apostrophe mal fermée casse toute la page, en silence)
if shutil.which("node"):
    r_ = subprocess.run(["node", "--check", str(Path(sc.__file__).with_name("scripts_app.js"))], capture_output=True, text=True)
    ok("scripts_app.js passe node --check", r_.returncode == 0)
else:
    print("  (node absent ici : scripts_app.js n'est pas vérifié par cette suite)")

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
