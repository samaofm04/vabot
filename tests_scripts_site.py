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
import re
import shutil
import subprocess
import sys
import tempfile
import threading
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
        # `contentUrl` d'une vidéo MYM : un flux dont les morceaux sont refusés ; `streamUrl` : celui qui se lit
        return {"id": ident, "type": "video" if duree else "photo", "mymMediaId": f"0d5f{rang:04d}-aaaa-4bbb-8ccc-{rang:012d}", "description": None,
                "contentUrl": f"https://media.exemple/HLS/{ident}.m3u8?Policy=x" if duree else f"https://media.exemple/{ident}.webp?Expires=1",
                "streamUrl": f"https://flux.exemple/media/stream/jeton/{ident}.m3u8" if duree else None,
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

    def f_get_script(self, a):
        # Comme le vrai (relevé le 31/12/2026) : ni « premier », ni l'ordre, ni le dossier ; seule la ligne de list_scripts les donne.
        return {"script": {k: v for k, v in self.scripts[a["scriptId"]].items() if k not in ("firstScriptToUse", "sendOrder", "folderId")}}
    def f_list_script_folders(self, a): return {"folders": self.dossiers}
    def f_create_script(self, a): return {"script": self.pose(a)}
    def f_update_script(self, a): return self.pose(a, self.scripts[a["scriptId"]])
    def f_set_script_active(self, a): self.scripts[a["scriptId"]]["isActive"] = a["isActive"]; return {"ok": True}
    def f_set_first_script(self, a): self.scripts[a["scriptId"]]["firstScriptToUse"] = a["firstScriptToUse"]; return {}
    def f_set_script_folder_active(self, a):        # « every script of a folder at once » : aussi ceux que le site ne montre pas
        for s in self.scripts.values():
            if s.get("folderId") == a["folderId"]:
                s["isActive"] = a["isActive"]
        return {}
    def f_move_script_to_folder(self, a): self.scripts[a["scriptId"]]["folderId"] = a["folderId"]; return {}
    def f_create_script_folder(self, a): self.dossiers.append({"id": self.neuf("fo"), "name": a["name"], "order": len(self.dossiers), "isActive": True}); return {}
    def f_list_folders(self, a): return copy.deepcopy(self.dossiers_medias)       # une liste nue, comme le vrai
    def f_list_media(self, a): return {"data": self.medias[a["folderId"]], "totalCount": len(self.medias[a["folderId"]])}
    def f_get_media_batch(self, a):
        # annonce « 100 max » ; le vrai refuse dès 21 sur OnlyFans, et 63 passent sur MYM (mesuré le 31/12/2026). Rend une liste nue.
        if len(a["mediaIds"]) > (63 if a.get("platform") == "mym" else 20) or self.sans_lot:
            raise ValueError()
        return [x for l in self.medias.values() for x in l if x["id"] in a["mediaIds"]]
    def f_update_media(self, a):
        self.descriptions[a["mediaId"]] = a["description"]
        for x in [x for l in self.medias.values() for x in l if x["id"] == a["mediaId"]]:
            x["description"] = a["description"]
        return {}
    def f_list_vault_lists(self, a): return {"collections": [{"id": "900", "name": "SCRIPT BED VERT", "synced": False}]}
    def f_sync_media(self, a): return {}
    def f_generate_script_description(self, a): return {"description": "Texte de l'IA"}
    def f_duplicate_script(self, a): return {"script": self.pose({**a, "steps": []})}


F = Faux()
oc._poster = F
# les descriptions se relisent en fond dès qu'on ouvre la page : pas pendant les autres essais, qui comptent les appels
vraies_desc, sc.lire_descriptions = sc.lire_descriptions, lambda *a, **k: None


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
        x = MP_PANNE.pop(0)[1]
        return x if isinstance(x, dict) else {"erreur": x}
    if outil == "list_media_collections":
        return {"collections": [{"id": "900", "name": "SCRIPT BED VERT ", "photos": 3, "videos": 1, "total": 4}, {"id": "901", "name": "8/26", "photos": 40, "videos": 0, "total": 40},
                                {"id": "902", "name": "1. 🌛 LIT/MARON", "photos": 2, "videos": 2, "total": 4}, {"id": "903", "name": "FEED", "photos": 1, "videos": 0, "total": 1}]
                + [{"id": k, "name": nom, "photos": sum(1 for x in l if not x[1]), "videos": sum(1 for x in l if x[1]), "total": len(l),
                    "latest_media_at": max((depot(*x)["posted_at"] for x in l), default=None)} for k, (nom, l) in MP_DOSSIERS.items()]}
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
# ce que l'onglet Vault ne montre pas ne se remplace pas : OnlyChat garde le texte qu'il a déjà
_fiche, _descs, _medias = sc.lire("emma"), dict(F.descriptions), copy.deepcopy(F.medias["dA"])      # remis à la fin de ces essais
sc._ecrire("emma", {**sc.lire("emma"), "paires": {**sc.lire("emma")["paires"], "77000002": "oc2"}})
F.medias["dA"][2]["description"] = "écrit chez OnlyChat"; sc._CACHE.clear()
c.get("/scripts/medias?m=emma&src=oc&dossier=dA")
ok("vault : le texte d'OnlyChat, pas montré, reste là-bas", post("decrire", m="emma", src="mym", id="77000002", texte="petit mot")[1] == {"ok": True, "onlychat": False, "autre": True} and "oc2" not in F.descriptions)
ok("… et le texte tapé est gardé ici", next(m for m in c.get("/scripts/medias?m=emma&src=mym&dossier=900").get_json()["medias"] if m["id"] == "77000002")["description"] == "petit mot")
ok("vault : champ vidé, celui d'OnlyChat reste aussi", post("decrire", m="emma", src="mym", id="77000002", texte="")[1].get("autre") and "oc2" not in F.descriptions)
ok("dans l'onglet OnlyChat, où il se lit, il se change", post("decrire", m="emma", src="oc", id="oc2", texte="nouveau")[1]["onlychat"] and F.descriptions["oc2"] == "nouveau")
ok("vault : un texte déjà sur OnlyChat ne se remplace pas d'ici, même posé par le site", post("decrire", m="emma", src="mym", id="77000001", texte="robe verte claire")[1].get("autre") and F.descriptions["oc1"] == "robe verte")
ok("… mais dans son onglet oui, sans effacer le texte du Vault gardé ici seulement", post("decrire", m="emma", src="oc", id="oc1", texte="robe verte, debout")[1]["onlychat"] and F.descriptions["oc1"] == "robe verte, debout" and sc.lire("emma")["descriptions"]["mym:77000001"] == "robe verte claire")
# … même écrit là-bas après la dernière lecture du site : relu à l'instant d'écrire
_d = sc.lire("emma"); _d["paires"]["77000003"] = "oc3"; sc._ecrire("emma", _d); sc._CACHE.clear()
_la = next(x for x in F.medias["dA"] if x["id"] == "oc3"); _la.pop("description", None)
dit = lambda src, dossier, i: next(m for m in c.get(f"/scripts/medias?m=emma&src={src}&dossier={dossier}").get_json()["medias"] if m["id"] == i)["description"]
ok("départ : rien sur OnlyChat pour ce média", dit("oc", "dA", "oc3") == "")
_la["description"] = "retravaillé chez OnlyChat"
ok("vault : un texte écrit là-bas, jamais lu par le site, reste là-bas", post("decrire", m="emma", src="mym", id="77000003", texte="robe bleue")[1].get("autre") and _la["description"] == "retravaillé chez OnlyChat")
ok("… et l'onglet OnlyChat montre ce qui y est vraiment, sans attendre les dix minutes", dit("oc", "dA", "oc3") == "retravaillé chez OnlyChat")
# un texte tapé dans l'onglet OnlyChat pendant une panne n'est écrit nulle part ailleurs : une retouche du Vault ne l'efface pas
F2, oc._poster, dors, oc.time.sleep = oc._poster, lambda k, co: (_ for _ in ()).throw(TimeoutError()), oc.time.sleep, lambda s: None
s_, r = post("decrire", m="emma", src="oc", id="oc1", texte="long texte tapé pendant la panne")
s2, r2 = post("decrire", m="emma", src="mym", id="77000001", texte="robe rouge")
oc._poster, oc.time.sleep = F2, dors
ok("OnlyChat muet : dit, et le texte tapé pour lui reste dans son onglet", s_ == 400 and "ne répond pas" in r["erreur"] and dit("oc", "dA", "oc1") == "long texte tapé pendant la panne")
ok("vault, OnlyChat muet : rien ne part, le texte tapé reste ici", s2 == 400 and "ne répond pas" in r2["erreur"] and "peut-être" not in r2["erreur"] and F.descriptions["oc1"] == "robe verte, debout" and sc.lire("emma")["descriptions"]["mym:77000001"] == "robe rouge")
ok("… OnlyChat revenu, une retouche du Vault n'efface pas le texte tapé pendant la panne", post("decrire", m="emma", src="mym", id="77000001", texte="robe noire")[1].get("autre") and dit("oc", "dA", "oc1") == "long texte tapé pendant la panne" and F.descriptions["oc1"] == "robe verte, debout")
ok("… et il repart de son onglet", post("decrire", m="emma", src="oc", id="oc1", texte="long texte tapé pendant la panne")[1]["onlychat"] and F.descriptions["oc1"] == "long texte tapé pendant la panne")
# le premier envoi se perd : le même texte, renvoyé, passe
_la.pop("description", None); _d = sc.lire("emma"); [_d["descriptions"].pop(k, None) for k in ("mym:77000003", "oc:oc3")]; sc._ecrire("emma", _d); sc._CACHE.clear()
F.panne = ("update_media", "avant"); dors, oc.time.sleep = oc.time.sleep, lambda s: None
s_, r = post("decrire", m="emma", src="mym", id="77000003", texte="assise au bord du lit"); F.panne, oc.time.sleep = None, dors
ok("vault : envoi perdu, dit", s_ == 400 and not _la.get("description"))
ok("… le même texte renvoyé arrive", post("decrire", m="emma", src="mym", id="77000003", texte="assise au bord du lit")[1]["onlychat"] and _la["description"] == "assise au bord du lit")
sc._ecrire("emma", _fiche); F.descriptions.clear(); F.descriptions.update(_descs); F.medias["dA"] = _medias; sc._CACHE.clear()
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

# --- voir en grand, et lire les vidéos (31/12/2026 : « est-ce que je peux les visualiser directement depuis mon site ? »)
def grand_(src, i, m="emma"):
    MP_APPELS.clear(); F.appels.clear()
    r = c.get(f"/scripts/grand?m={m}&src={src}&id={i}")
    return r.status_code, r.get_json(), [x[0] for x in MP_APPELS if x[0] == "get_media"], [x[0] for x in F.appels if x[0] == "get_media_batch"]


_fiche2 = copy.deepcopy(sc.lire("emma")); _d = copy.deepcopy(_fiche2)
_d["paires"].update({"77000003": "oc3", "9104": "ob_parti"}); [_d["paires"].pop(k, None) for k in ("9102", "77000001")]
_d["medias"].update({"mym:77000003": {"type": "video", "duree": "00:27"}, "mym:9102": {"type": "video", "duree": "00:12"}, "mym:9104": {"type": "video", "duree": "00:40"}, "mym:77000001": {"type": "photo"}})
sc._ecrire("emma", _d)
s_, r, mp_, oc_ = grand_("oc", "oc3")
ok("vidéo d'OnlyChat : le flux qui se lit, jamais celui dont les morceaux sont refusés",
   s_ == 200 and r["genre"] == "video" and r["video"] == "https://flux.exemple/media/stream/jeton/oc3.m3u8" and r["url"] == "https://img.exemple/x.jpg" and not mp_)
ok("photo d'OnlyChat : l'image entière, même sans jumelle du vault", (lambda x: (x[0], x[1]["url"], x[1]["video"], x[2]) == (200, "https://media.exemple/oc1.webp?Expires=1", "", []))(grand_("oc", "oc1")))
s_, r, mp_, oc_ = grand_("mym", "77000003")
ok("vidéo du vault MYM : celle de sa jumelle d'OnlyChat (MyPuls n'en donne que l'image)", s_ == 200 and r["video"].endswith("/oc3.m3u8") and oc_ and not mp_)
ok("photo du vault MYM : comme avant, sans déranger OnlyChat", (lambda x: (x[1]["url"], x[1]["video"], x[3]) == ("https://img.exemple/grand.jpg", "", []))(grand_("mym", "77000001")))


def faux_video(outil, a):
    r = faux_mypuls(outil, a)
    if outil == "get_media":
        r["media"].update(type="video", url="https://img.exemple/image-de-la-video.webp")
    return r


_mp, sc._MYPULS = sc._MYPULS, faux_video
s_, r, mp_, oc_ = grand_("mym", "9102")
ok("vidéo sans jumelle (dossier pas importé) : son image, et la page de MyPuls où elle se lit",
   s_ == 200 and r["genre"] == "video" and not r["video"] and r["url"].endswith("image-de-la-video.webp") and re.fullmatch(r"https://mypuls\.app/c/\w+/stream/9102\.m3u8", r["page"]) and not oc_)
ok("… jamais l'image donnée comme une vidéo", ".webp" not in r["video"])
s_, r, mp_, oc_ = grand_("mym", "9104")
ok("jumelle effacée sur OnlyChat : la page de MyPuls, pas une panne", s_ == 200 and not r["video"] and r["page"].endswith("/9104.m3u8") and oc_)
_cp, sc._COMPTES = sc._COMPTES, lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}, 5001: {"nom": "Mia", "plateforme": "OnlyFans"}}
s_, r, mp_, oc_ = grand_("mym", "4242", "mia-of")
ok("model US : l'image, sans page inventée, et OnlyChat n'est pas appelé", s_ == 200 and r["genre"] == "video" and r["url"] and not r["video"] and not r["page"] and not oc_)
sc._COMPTES = lambda: {9999: {"nom": "Emmabrn", "plateforme": "MYM"}}
ok("compte rebranché sous un autre numéro : pas de bouton vers la page de l'ancien", (lambda x: x[0] == 200 and x[1]["url"] and not x[1]["page"])(grand_("mym", "9102")))
sc._COMPTES = _cp
# OnlyChat ne la donne pas (panne, ou fiche sans flux) : elle se lit encore sur MyPuls
F2, oc._poster, dors, oc.time.sleep = oc._poster, lambda k, co: (_ for _ in ()).throw(TimeoutError()), oc.time.sleep, lambda s: None
s_, r, mp_, oc_ = grand_("mym", "77000003"); oc._poster, oc.time.sleep = F2, dors
ok("vidéo reliée, OnlyChat muet : l'image, la page de MyPuls et la raison", s_ == 200 and not r["video"] and r["url"] and r["page"].endswith("/77000003.m3u8") and "ne répond pas" in r["souci"])
_ent, oc.entier = oc.entier, lambda f: {"url": "https://img.exemple/x.jpg", "video": ""}
s_, r, mp_, oc_ = grand_("mym", "77000003"); oc.entier = _ent
ok("… ou sa fiche là-bas sans flux : la page de MyPuls aussi", s_ == 200 and not r["video"] and r["page"].endswith("/77000003.m3u8") and not r["souci"])


def faux_son(outil, a):
    r = faux_mypuls(outil, a)
    if outil == "get_media":
        r["media"].update(type="audio", url="https://cdn.exemple/son.mp3")
    return r


sc._MYPULS = faux_son
ok("un son du vault : son fichier dans le lecteur, pas dans une image", (lambda x: (x[1]["genre"], x[1]["video"], x[1]["url"], x[1]["page"]) == ("audio", "https://cdn.exemple/son.mp3", "", ""))(grand_("mym", "9107")))
sc._MYPULS = _mp
ok("média effacé sur OnlyChat : dit", (lambda x: x[0] == 400 and "plus sur OnlyChat" in x[1]["erreur"])(grand_("oc", "oc_parti")))
ok("numéro bizarre ou vault inconnu : refusé, rien n'est demandé", all(x[0] == 400 and not x[2] and not x[3] for x in (grand_("oc", "..%2f1"), grand_("zz", "1"), grand_("mym", ""))))
F2, oc._poster, dors, oc.time.sleep = oc._poster, lambda k, co: (_ for _ in ()).throw(TimeoutError()), oc.time.sleep, lambda s: None
s_, r, mp_, oc_ = grand_("oc", "oc3"); oc._poster, oc.time.sleep = F2, dors
ok("OnlyChat muet : la raison, pas un lecteur vide", s_ == 400 and "ne répond pas" in r["erreur"])
ok("OnlyFans : le fichier MP4 (pas de flux là-bas) ; une adresse qui n'est pas https ne sort jamais",
   oc.entier({"type": "video", "contentUrl": "https://s3.exemple/v.mp4?X=1", "imageUrl": "https://s3.exemple/i.jpg", "url": "https://cdn.exemple/refuse.mp4"}) == {"url": "https://s3.exemple/i.jpg", "video": "https://s3.exemple/v.mp4?X=1"}
   and oc.entier({"type": "video", "contentUrl": "http://s3.exemple/v.mp4", "streamUrl": "javascript:alert(1)"}) == {"url": "", "video": ""})
sc._ecrire("emma", _fiche2); oc._PASSAGES.clear()             # ces demandes ne comptent pas dans la minute de la suite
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
    F.scripts.clear(), F.dossiers.clear(), MP_SCRIPTS.clear(), MP_APPELS.clear(), F.appels.clear(), sc._SYNCHRO.clear(), sc._CACHE.clear(), sc._JUMELLES.clear()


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
# un dossier effacé puis réimporté là-bas : ses photos ont de nouveaux numéros, les anciens ne donnent plus rien
_dos = next(k_ for k_, l_ in F.medias.items() if any(y["id"] == "ob3" for y in l_)); _garde = F.medias[_dos]
F.medias[_dos] = [y for y in _garde if y["id"] != "ob3"]; F.appels.clear()
r_ = [post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=e_)[1] for e_ in (True, False)]
ok("photo effacée d'OnlyChat : l'envoi est refusé, avec son étape, à l'essai comme pour de vrai, et rien ne part",
   all(y.get("manquent") == 1 and not y["importer"] and y["pourquoi"][0].startswith("étape 2 : ces médias n'existent plus sur OnlyChat") for y in r_) and not ecrits())
F.medias[_dos] = _garde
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
ok("… et les deux versions sont proposées (avant : « pas pareil que MyPuls », sans rien pour voir la sienne)",
   bool(x) and x["mp"]["etat"] == "conflit" and ("tout autre chose", "un") in [(z["avant"], z["apres"]) for z in x.get("choix_mp") or []])
d = relire()
f_ = sc.lire("emma")["scripts"].get(nuit["cle"]) or {}
ok("… et la lecture suivante n'y change rien (ni doublon de ligne, ni script en plus, ni étape perdue)",
   f_.get("orphelins") == ["TRANSITION DE MYPULS"] and f_.get("debut") == ["BLEU DU SITE", "DEBUT DE MYPULS"] and [e["message"] for e in f_.get("etapes") or []] == ["tout autre chose"]
   and len([s for s in d["scripts"] if "38. NUIT" in s["nom"]]) == 1 and seul(d, cle=nuit["cle"])["mp"]["etat"] == "conflit"
   and "choix_mp" in seul(d, cle=nuit["cle"]) and not ecrits())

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
    # (marque à part : un script créé par un envoi la prend, la liste d'OnlyChat ne montre que ceux-là)
    s = seul({"scripts": [{**s, "nom": sc.sans_marque(s["nom"])} for s in sc.lire("emma")["scripts"].values()]}, nom=nom)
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
s_ = next(s for s in d_["scripts"].values() if sc.sans_marque(s["nom"]) == "71. RETARD")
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
ok("… la panne est comptée à part, et allonge l'attente du prochain essai", v_.get("pannes") == 1
   and not sc._a_retenter({**v_, "le": time.time() - 200}, {"u2": "9331"}) and sc._a_retenter({**v_, "le": time.time() - 300}, {"u2": "9331"}))
ok("MyPuls qui refuse à chaque nouvel essai : on n'insiste pas sans fin",
   not sc._a_retenter({"restent": ["x"], "essais": 1, "pannes": 7, "le": 0}, {"x": "1"}) and sc._a_retenter({"restent": ["x"], "essais": 1, "pannes": 6, "le": 0}, {"x": "1"}))
MP_PANNE[:] = []
d_ = sc.lire("emma")
d_["remplis"]["env4"]["le"] -= 300
sc._ecrire("emma", d_)
sc.remplir(m_)                          # MyPuls répond de nouveau ; le fichier manque toujours
v2_ = sc.lire("emma")["remplis"]["env4"]
ok("… et la panne reste comptée après un essai où MyPuls a répondu", v2_.get("essais") == 2 and v2_.get("pannes") == 1 and v2_.get("restent") == ["u2"])
# un numéro en double et un retardataire dans la même étape du Drive
MP_DOSSIERS["934"] = ("74. DOUBLE RETARD", [("9340", "", 0), ("9341", "", 1)])
ARR[:] = [{"id": "env5", "dossier": {"id": "934", "nom": "74. DOUBLE RETARD"}, "suite": {"etapes": [["d1", "d2"], ["d3", "d4"]]},
           "numeros": {"d1": "9340", "d2": "9341", "d3": "9340", "d4": "9343"}}]
sc._CACHE.clear()
sc.remplir(m_)
sc._CHERCHE["env5"] -= 600
r1 = sc.remplir(m_)
MP_DOSSIERS["934"][1].append(("9343", "", 3))
d_ = sc.lire("emma")
d_["remplis"]["env5"]["le"] -= 300
sc._ecrire("emma", d_)
r2 = sc.remplir(m_)
ok("un numéro en double et un retardataire dans la même étape : le retardataire ne suit pas le numéro faux dans l'étape d'un autre",
   r1.get("restent") == ["d3", "d4"] and r2.get("restent") == ["d3"] and r2.get("doubles") == 1 and medias_de("74. DOUBLE RETARD") == [["9340", "9341"], ["9343"]])
# un second envoi du Drive dans le même dossier, après l'envoi du script sur OnlyChat (ses médias y portent le numéro d'OnlyChat)
MP_DOSSIERS["935"] = ("75. DEUX ENVOIS", [("9350", "", 0), ("9351", "", 1)])
ARR[:] = [{"id": "env6", "dossier": {"id": "935", "nom": "75. DEUX ENVOIS"}, "suite": {"etapes": [["e1", "e2"]]}, "numeros": {"e1": "9350", "e2": "9351"}}]
sc._CACHE.clear()
sc.remplir(m_)
d_ = sc.lire("emma")
s_ = next(s for s in d_["scripts"].values() if sc.sans_marque(s["nom"]) == "75. DEUX ENVOIS")
d_["paires"].update({"9350": "oc_u0", "9351": "oc_u1"})
s_["etapes"][0]["medias"] = [{"src": "oc", "id": "oc_u0"}, {"src": "oc", "id": "oc_u1"}]       # comme au retour d'un envoi sur OnlyChat
sc._ecrire("emma", d_)
MP_DOSSIERS["935"][1].append(("9352", "", 2))
ARR.append({"id": "env7", "dossier": {"id": "935", "nom": "75. DEUX ENVOIS"}, "suite": {"etapes": [["e1", "e2", "e3"]]},
            "numeros": {"e1": "9350", "e2": "9351", "e3": "9352"}})
sc._CACHE.clear()
r = sc.remplir(m_)
ok("second envoi du Drive dans le même dossier après l'envoi du script sur OnlyChat : ce qui y est déjà (sous son numéro OnlyChat) n'est pas remis",
   r.get("places") == 1 and medias_de("75. DEUX ENVOIS") == [["oc_u0", "oc_u1"], ["9352"]])
# le premier fichier d'une étape arrive en retard : il reprend sa place du Drive
MP_DOSSIERS["936"] = ("76. ORDRE", [("9361", "", 1), ("9362", "", 2)])
ARR[:] = [{"id": "env8", "dossier": {"id": "936", "nom": "76. ORDRE"}, "suite": {"etapes": [["o1", "o2", "o3"]]}, "numeros": {"o1": "9360", "o2": "9361", "o3": "9362"}}]
sc._CACHE.clear()
sc.remplir(m_)
sc._CHERCHE["env8"] -= 600
sc.remplir(m_)
MP_DOSSIERS["936"][1].insert(0, ("9360", "", 0))
d_ = sc.lire("emma")
d_["remplis"]["env8"]["le"] -= 300
sc._ecrire("emma", d_)
r = sc.remplir(m_)
ok("le premier fichier d'une étape arrive en retard : il reprend sa place du Drive, pas la fin de l'étape",
   r.get("places") == 3 and r.get("restent") == [] and medias_de("76. ORDRE") == [["9360", "9361", "9362"]])
# le retardataire d'une étape dont les médias sont déjà partis sur OnlyChat (revenus sous le numéro de leur fiche)
MP_DOSSIERS["939"] = ("79. RETARD ENVOYE", [("9391", "", 1)])
ARR[:] = [{"id": "env12", "dossier": {"id": "939", "nom": "79. RETARD ENVOYE"}, "suite": {"etapes": [["t1", "t2"]]}, "numeros": {"t1": "9390", "t2": "9391"}}]
sc._CACHE.clear()
sc.remplir(m_)
sc._CHERCHE["env12"] -= 600
sc.remplir(m_)
d_ = sc.lire("emma")
s_ = next(s for s in d_["scripts"].values() if sc.sans_marque(s["nom"]) == "79. RETARD ENVOYE")
d_["paires"]["9391"] = "oc_tard1"
s_["etapes"][0]["medias"] = [{"src": "oc", "id": "oc_tard1"}]          # comme au retour d'un envoi sur OnlyChat
d_["remplis"]["env12"]["le"] -= 300
sc._ecrire("emma", d_)
MP_DOSSIERS["939"][1].insert(0, ("9390", "", 0))
r = sc.remplir(m_)
ok("retardataire d'une étape déjà partie sur OnlyChat : rangé avec elle et à sa place du Drive (elle est reconnue par sa paire), pas dans une étape à part",
   r.get("restent") == [] and medias_de("79. RETARD ENVOYE") == [["9390", "oc_tard1"]])
# MyPuls refuse le dossier d'un envoi dès le premier essai : les envois suivants ne restent pas bloqués derrière lui
MP_DOSSIERS["937"] = ("77. REFUSE", [("9370", "", 0)])
MP_DOSSIERS["938"] = ("78. SUIVANT", [("9380", "", 0)])
ARR[:] = [{"id": "env10", "dossier": {"id": "937", "nom": "77. REFUSE"}, "suite": {"etapes": [["v1"]]}, "numeros": {"v1": "9370"}},
          {"id": "env11", "dossier": {"id": "938", "nom": "78. SUIVANT"}, "suite": {"etapes": [["w1"]]}, "numeros": {"w1": "9380"}}]
sc._CACHE.clear()
MP_PANNE[:] = [("list_media", "dossier introuvable https://cdn.exemple.invalid/v/9370.jpg?signature=abc123")]
MP_APPELS.clear()
try:
    sc.remplir(m_)
    dit_ = ""
except sc.Refus as ex:
    dit_ = str(ex)
r = sc.remplir(m_)                          # le passage d'après (la page redemande toutes les 6 s)
ok("MyPuls refuse le dossier d'un envoi au premier essai : dit, pas redemandé tout de suite, et l'envoi suivant est rangé quand même",
   "dossier introuvable" in dit_ and r.get("places") == 1 and medias_de("78. SUIVANT") == [["9380"]] and medias_de("77. REFUSE") is None
   and len([1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == "937"]) == 1 and not MP_PANNE)
ARR[:] = ARR[:1]
r = sc.remplir(m_)
ok("… tant qu'il attend, la carte dit pourquoi (pas « MYM le range… », qui ferait redemander la page toutes les 2 s)",
   "dossier introuvable" in r.get("refus", "") and "attend" not in r)
ok("… sans l'adresse signée que portait le message de MyPuls, et en finissant sa phrase",
   "signature" not in r.get("refus", "") and "exemple.invalid" not in r.get("refus", "") and r.get("refus", "").endswith("<adresse>."))


def plus_tard(s):
    q = sc._REFUSE["env10"]
    sc._REFUSE["env10"] = (q[0] - s, q[1], q[2])


plus_tard(150)                              # deux minutes passées : nouvel essai, refusé encore
MP_PANNE[:] = [("list_media", "dossier introuvable")]
try:
    sc.remplir(m_)
    dit_ = ""
except sc.Refus as ex:
    dit_ = str(ex)
plus_tard(150)                              # deux minutes après ce second refus : pas encore
MP_APPELS.clear()
r = sc.remplir(m_)
ok("… un second refus allonge l'attente (2 min, 4, 8… une heure au plus)",
   "dossier introuvable" in dit_ and sc._REFUSE["env10"][1] == 2 and "refus" in r and not [1 for n, a in MP_APPELS if n == "list_media"] and not MP_PANNE)
plus_tard(600)
sc.remplir(m_)
ok("… et il est rangé dès que MyPuls le montre", medias_de("77. REFUSE") == [["9370"]] and "env10" not in sc._REFUSE)
# la file envoie au vault d'un autre compte de la même model (sa fiche MYM) : cette fiche-ci ne range rien et ne note rien
ARR[:] = [{"id": "env9", "dossier": {"id": "930", "nom": "70. DRIVE"}, "suite": {"etapes": [["k1"]]}, "numeros": {"k1": "9303"}}]
sc.sd.te.comptes = lambda: {sc._dk(m_): 424242}
MP_APPELS.clear()
r = sc.remplir(m_)
ok("un envoi parti vers l'autre compte de la model n'est ni rangé ni noté ici", r == {} and not lu("930") and "env9" not in sc.lire("emma").get("remplis", {}))


# quel script un envoi crée ou remplit (31/12/2026 : la liste du marché d'OnlyChat ne montre que les titres marqués)
def envoi_vers(n, dos, nom, medias):
    MP_DOSSIERS[dos] = (nom, [(x, "", k) for k, x in enumerate(medias)])
    ARR[:] = [{"id": n, "dossier": {"id": dos, "nom": nom}, "suite": {"etapes": [list("abcdefgh"[:len(medias)])]}, "numeros": dict(zip("abcdefgh", medias))}]
    sc.remplir(m_)
    return {s["nom"]: [[x["id"] for x in e["medias"]] for e in s["etapes"]] for s in sc.lire("emma")["scripts"].values()}


a_zero()
sc.sd.te.comptes = lambda: {sc._dk(m_): sc._compte_mypuls(m_)}
l = envoi_vers("env20", "940", "80. BAIN", ["9400", "9401"])
ok("script créé par un envoi du Drive : le nom du dossier, tel quel", l == {"80. BAIN": [["9400", "9401"]]})
sc.ajouter("emma", "81. SALON · ONLYCHAT")
l = envoi_vers("env22", "941", "81. SALON", ["9410"])
ok("« Nouveau script » encore vide, au nom du dossier : c'est lui qui se remplit", l.get("81. SALON · ONLYCHAT") == [["9410"]] and "81. SALON" not in l)
l = envoi_vers("env23", "941", "81. SALON", ["9410", "9411"])
ok("… et le 2e envoi le retrouve, sans jumeau", l.get("81. SALON · ONLYCHAT") == [["9410"], ["9411"]] and "81. SALON" not in l)
d_ = sc.lire("emma")
for nom_, plus_ in (("82. LIT · ONLYCHAT", {"etapes": [sc._etape(medias=["9429"])]}), ("83. NUIT · ONLYCHAT", {"mp": {"id": "999", "titre": "83. NUIT · ONLYCHAT", "maj": "", "actif": True}})):
    s_ = {**sc._vide(nom_), **plus_}
    d_["scripts"][s_["cle"]] = s_
sc._ecrire("emma", d_)
l = envoi_vers("env24", "942", "82. LIT", ["9420"])
ok("déjà rempli : pas touché", l.get("82. LIT · ONLYCHAT") == [["9429"]] and l.get("82. LIT") == [["9420"]])
l = envoi_vers("env25", "943", "83. NUIT", ["9430"])
ok("copie de MyPuls encore sans médias : pas touchée, elle les attend de là-bas", l.get("83. NUIT · ONLYCHAT") == [] and l.get("83. NUIT") == [["9430"]])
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
h_ = seul(d, nom="77. JUMEAUX")                          # le reflet, relié au script d'OnlyChat
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    relire()                                            # rien de neuf à dire
    F.appels.clear()
    s_, r = post("agir", m="emma", action="premier", cle=h_["cle"], val=True)      # un bouton de la liste : relecture légère
    leger_ = "get_script" not in [n for n, _ in F.appels]
    d = relire()
ok("… dit une seule fois : ni la lecture suivante, ni un bouton de la liste (relecture légère) ne le font redire",
   s_ == 200 and leger_ and "même nom avec la marque" not in journal_.getvalue() and sc._SYNCHRO["emma"]["bilan"]["ambigus"] == 1
   and [s["oc_id"] for s in d["scripts"] if s["marque"]] == ["", ""])
# un script relié et un script marqué du même nom que le site ne sait pas réunir : ils restent deux, et c'est dit
a_zero()
F.pose({"name": "92. DEUX", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
reflet = seul(relire(), nom="92. DEUX")
reflet["debut"] = ["BLEU"]
post("enregistrer", m="emma", cle=reflet["cle"], script=reflet)
post("ajouter", m="emma", nom="92. DEUX · ONLYCHAT")     # fait à la main sur le site : pas une copie de MyPuls
sc._DEJA_DIT.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    d = relire()
    relire()
ok("un script relié et un script marqué du même nom, que le site ne sait pas réunir : ils restent deux, et le journal le dit (une fois)",
   len([s for s in d["scripts"] if "92. DEUX" in s["nom"]]) == 2 and journal_.getvalue().count("le site ne les réunit pas") == 1 and "92. DEUX" in journal_.getvalue())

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

# ============ relecture à l'envers de ces correctifs (31/12, fin de matinée) ============
# --- lien avec OnlyChat : la réunion d'un script relié et de sa copie de MyPuls
# pas le même contenu : rien n'est écrasé, et le choix est proposé
a_zero()
F.pose({"name": "37. MIDI", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
midi = seul(relire(), nom="37. MIDI")
midi["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=midi["cle"], script=midi)
MP_SCRIPTS[16708] = {"name": "37. MIDI · ONLYCHAT", "steps": [pas_mp(17, "version mypuls", 7, "77000001")]}
x = seul(relire(), nom="37. MIDI · ONLYCHAT")
ok("reflet retouché, copie de MyPuls au contenu différent : un seul script, rien n'est écrasé, les deux versions sont proposées",
   bool(x) and x["cle"] == midi["cle"] and x["etapes"][0]["message"] == "version onlychat" and x["debut"] == ["BLEU DU REFLET"] and x["mp"]["etat"] == "conflit"
   and ("version onlychat", "version mypuls") in [(z["avant"], z["apres"]) for z in x.get("choix_mp") or []])
x = seul(relire(), cle=midi["cle"])
ok("… et le choix tient après une relecture entière de MyPuls qui n'a pas bougé", bool(x) and x["mp"]["etat"] == "conflit" and "choix_mp" in x)
post("agir", m="emma", action="garder_mp", cle=midi["cle"], val="mypuls")
x = seul(etat(), cle=midi["cle"])
ok("… prendre MyPuls : son texte et son prix arrivent, le message bleu et le lien OnlyChat restent",
   x["etapes"][0]["message"] == "version mypuls" and x["etapes"][0]["prix"] == 7 and x["debut"] == ["BLEU DU REFLET"] and x["oc_id"] == midi["oc_id"]
   and x["mp"]["etat"] == "pareil" and x["etat"] == "a_envoyer")
# des médias qu'on ne sait pas comparer (jamais appariés, comme sur OnlyFans) : pas comparable n'est pas différent
a_zero()
F.pose({"name": "39. NUIT", "steps": [{"message": "bonsoir", "price": 0, "mediaIds": ["ox1"]}, {"message": "regarde", "price": 900, "mediaIds": ["ox2"]}]})
nuit = seul(relire(), nom="39. NUIT")
nuit["etapes"][0]["avant"] = "attends"
post("enregistrer", m="emma", cle=nuit["cle"], script=nuit)
MP_SCRIPTS[16713] = {"name": "39. NUIT · ONLYCHAT", "steps": [pas_mp(21, "bonsoir", 0, "88000001"), pas_mp(22, "TRANSITION BLEUE"), pas_mp(23, "regarde", 9, "88000002")]}
x = seul(relire(), nom="39. NUIT · ONLYCHAT")
ok("médias pas appariés : mêmes messages, mêmes prix, autant de médias — la transition de MyPuls va à son étape, pas dans « à replacer », et aucun choix n'est posé",
   bool(x) and x["cle"] == nuit["cle"] and x["etapes"][0]["avant"] == "attends" and x["etapes"][0]["entre"] == ["TRANSITION BLEUE"] and not x["orphelins"]
   and [e["mp_id"] for e in x["etapes"]] == ["21", "23"] and "choix_mp" not in x)
# né de « Tout importer », travaillé ici, puis dupliqué sur MyPuls avec ONLYCHAT : ce qui a été retiré ou réécrit ici ne revient pas à sa place
a_zero()
d = sc.lire("emma")
imp = {**sc._vide("38. SOIR"), "mypuls": "16711", "debut": ["intro de MyPuls"], "fin": ["fin de MyPuls"],
       "etapes": [sc._etape("bonsoir", 0, ["77000001"], ["transition de MyPuls"]), sc._etape("regarde", 9, ["77000002"])]}
d["scripts"][imp["cle"]], d["importes"] = imp, ["mypuls:16711"]
sc._ecrire("emma", d)
MP_SCRIPTS[16711] = {"name": "38. SOIR", "steps": [pas_mp(1, "intro de MyPuls"), pas_mp(2, "bonsoir", 0, "77000001"), pas_mp(3, "transition de MyPuls"),
                                                  pas_mp(4, "regarde", 9, "77000002"), pas_mp(5, "fin de MyPuls")]}
x = seul(etat(), cle=imp["cle"])
x["debut"], x["etapes"][0]["entre"] = [], ["transition réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
MP_SCRIPTS[16712] = {"name": "38. SOIR · ONLYCHAT", "steps": [pas_mp(11, "intro de MyPuls"), pas_mp(12, "bonsoir", 0, "77000001"), pas_mp(13, "transition de MyPuls"),
                                                             pas_mp(14, "regarde", 9, "77000002"), pas_mp(15, "fin de MyPuls")]}
x = seul(relire(), cle=imp["cle"])
ok("né de « Tout importer », travaillé ici, puis dupliqué là-bas avec ONLYCHAT : réuni ; ce qui a été retiré ou réécrit ici ne revient pas à sa place, et attend à part",
   s_ == 200 and bool(r.get("envoye")) and bool(x) and x["nom"] == "38. SOIR · ONLYCHAT" and x["mp"]["id"] == "16712" and x["debut"] == []
   and x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["fin"] == ["fin de MyPuls"] and [e["mp_id"] for e in x["etapes"]] == ["12", "14"]
   and x["orphelins"] == ["transition de MyPuls", "intro de MyPuls"])
MP_SCRIPTS[16712]["steps"][3]["price"] = 12
x = seul(relire(), cle=imp["cle"])
ok("… ni quand MyPuls change ensuite un prix (et rien ne s'ajoute deux fois)",
   x["etapes"][1]["prix"] == 12 and x["debut"] == [] and x["etapes"][0]["entre"] == ["transition réécrite ici"]
   and x["orphelins"] == ["transition de MyPuls", "intro de MyPuls"])
MP_SCRIPTS[16712]["steps"].insert(2, pas_mp(16, "nouvelle", 0, "77000003"))      # une étape glissée là-bas juste avant la transition : elle la prend
x = seul(relire(), cle=imp["cle"])
ok("… et une originale qui attend à part ne se remet pas en place toute seule quand MyPuls glisse une étape avant elle (elle revenait à côté de sa version réécrite)",
   [e["message"] for e in x["etapes"]] == ["bonsoir", "nouvelle", "regarde"] and [e["entre"] for e in x["etapes"]] == [["transition réécrite ici"], [], []]
   and x["orphelins"] == ["transition de MyPuls", "intro de MyPuls"] and x["debut"] == [] and x["fin"] == ["fin de MyPuls"])
# effacé puis refait sur OnlyChat, et le reflet du script refait a été retouché avant la lecture suivante
a_zero()
MP_SCRIPTS[16740] = {"name": "79. REFAIT ENCORE · ONLYCHAT", "steps": [pas_mp(95, "un", 0, "77000000")]}
o = F.pose({"name": "79. REFAIT ENCORE", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="79. REFAIT ENCORE · ONLYCHAT")
del F.scripts[o["id"]]
o2 = F.pose({"name": "79. REFAIT ENCORE", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})     # effacé et refait là-bas
reflet = seul(relire(), nom="79. REFAIT ENCORE")
reflet["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=reflet["cle"], script=reflet)          # retouché avant la lecture suivante
F.appels.clear()
d = relire()
y = seul(d, nom="79. REFAIT ENCORE · ONLYCHAT")
ok("script refait là-bas dont le reflet a été retouché : la copie ne reste pas « Effacé sur OnlyChat », un seul script, relié au nouveau, avec le travail du reflet",
   bool(x) and x["oc_id"] == o["id"] and bool(y) and y["oc_id"] == o2["id"] and y["etat"] == "pareil" and y["debut"] == ["BLEU DU REFLET"] and y["mp"]["id"] == "16740"
   and len([s for s in d["scripts"] if "79. REFAIT ENCORE" in s["nom"]]) == 1 and not ecrits())

# --- suivi de MyPuls : une ligne bleue de MyPuls que le site n'a jamais reçue ne passe pas pour « connue »
a_zero()
trav2 = {**sc._vide("37. W"), "mypuls": "16709", "etapes": [sc._etape("un", 0, ["77000000"]), sc._etape("deux", 9, ["77000001"])], "v": 2, "touche": 1}
trav2["etapes"][0]["avant"] = "travail du site"
d = sc.lire("emma")
d["scripts"][trav2["cle"]], d["importes"] = trav2, ["mypuls:16709"]
sc._ecrire("emma", d)
MP_SCRIPTS[16709] = {"name": "37. W · ONLYCHAT", "steps": [pas_mp(17, "un", 0, "77000000"), pas_mp(18, "TRANSITION DE MYPULS"), pas_mp(19, "deux", 9, "77000001"), pas_mp(20, "FIN DE MYPULS")]}
x = seul(relire(), cle=trav2["cle"])
ok("import retouché ici, relié à MyPuls : les lignes bleues de MyPuls qu'il n'a pas attendent à part (aucune ne se perd), son travail reste",
   bool(x) and x["nom"] == "37. W · ONLYCHAT" and x["orphelins"] == ["TRANSITION DE MYPULS", "FIN DE MYPULS"] and x["etapes"][0]["entre"] == [] and x["fin"] == []
   and x["etapes"][0]["avant"] == "travail du site" and [e["mp_id"] for e in x["etapes"]] == ["17", "19"] and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16709]["steps"][2]["price"] = 12
x = seul(relire(), cle=trav2["cle"])
ok("… et y sont encore, une seule fois, quand MyPuls change autre chose",
   x["etapes"][1]["prix"] == 12 and x["orphelins"] == ["TRANSITION DE MYPULS", "FIN DE MYPULS"] and x["etapes"][0]["entre"] == [] and x["fin"] == [])
MP_SCRIPTS[16727] = {"name": "78. DEUX FOIS · ONLYCHAT", "steps": [pas_mp(72, "un", 0, "77000000"), pas_mp(73, "deux", 9, "77000001")]}
x = seul(relire(), nom="78. DEUX FOIS · ONLYCHAT")
x["etapes"][1]["message"] = "deux, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16727]["steps"] = [pas_mp(72, "un", 0, "77000000"), pas_mp(74, "TRANSITION NEUVE DE MYPULS"), pas_mp(73, "deux, version mypuls", 9, "77000001")]
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site quand MyPuls a aussi une transition neuve : elle arrive quand même, à son étape",
   x["etapes"][1]["message"] == "deux, version du site" and x["etapes"][0]["entre"] == ["TRANSITION NEUVE DE MYPULS"] and x["mp"]["etat"] == "different")
MP_SCRIPTS[16727]["steps"][2]["price"] = 15
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("… et prendre MyPuls au choix suivant ne la perd pas, ni ne la double",
   x["etapes"][1]["message"] == "deux, version mypuls" and x["etapes"][1]["prix"] == 15 and x["etapes"][0]["entre"] == ["TRANSITION NEUVE DE MYPULS"]
   and not x["orphelins"] and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16730] = {"name": "80. POSEE · ONLYCHAT", "steps": [pas_mp(81, "un", 0, "77000000"), pas_mp(82, "TRANSITION D'ORIGINE"), pas_mp(83, "deux", 9, "77000001")]}
x = seul(relire(), nom="80. POSEE · ONLYCHAT")
x["orphelins"], x["etapes"] = ["TRANSITION D'ORIGINE"], x["etapes"][1:]      # étape effacée ici : la page met sa ligne bleue à part
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16730]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
avant_ = (x["mp"]["etat"], x["orphelins"], len(x["etapes"]))
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("étape effacée ici (sa ligne bleue mise à part), puis MyPuls repris : l'étape revient avec sa ligne, qui n'attend plus à part en double",
   avant_ == ("conflit", ["TRANSITION D'ORIGINE"], 1) and [e["message"] for e in x["etapes"]] == ["un", "deux"]
   and x["etapes"][0]["entre"] == ["TRANSITION D'ORIGINE"] and x["orphelins"] == [] and x["etapes"][1]["prix"] == 12)
MP_SCRIPTS[16726] = {"name": "76. REFAITE PAREILLE · ONLYCHAT", "steps": [pas_mp(64, "un", 0, "77000000"), pas_mp(65, "transition de MyPuls"), pas_mp(66, "deux", 9, "77000001")]}
x = seul(relire(), nom="76. REFAITE PAREILLE · ONLYCHAT")
x["etapes"][0]["entre"] = ["transition réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16726]["steps"][0] = pas_mp(67, "un", 0, "77000000")          # effacée puis refaite à l'identique là-bas : un autre numéro
x = seul(relire(), cle=x["cle"])
ok("une ligne bleue réécrite ici ne revient pas non plus quand son étape a été refaite à l'identique sur MyPuls sous un autre numéro",
   x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["etapes"][0]["mp_id"] == "67" and x["mp"]["etat"] == "pareil")
# la model n'a plus de compte relié sur MyPuls : ses copies ne restent pas « suivies » pour toujours
MP_SCRIPTS[16728] = {"name": "79. SANS COMPTE · ONLYCHAT", "steps": [pas_mp(75, "x", 0, "77000000")]}
MP_SCRIPTS[16729] = {"name": "79 BIS. COMPTE REVENU · ONLYCHAT", "steps": [pas_mp(76, "y", 0, "77000001")]}
d = relire()
x, y = seul(d, nom="79. SANS COMPTE · ONLYCHAT"), seul(d, nom="79 BIS. COMPTE REVENU · ONLYCHAT")
_c0, sc._COMPTES = sc._COMPTES, (lambda: {})            # le compte d'Emma manque dans la liste des comptes de MyPuls
lu_mp0_ = sc.lire("emma").get("lu_mp")
sc._DEJA_DIT.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    x1 = seul(relire(), cle=x["cle"])
    d_ = sc.lire("emma")
    d_["sans_compte"] -= sc.SANS_COMPTE_S + 5           # … et il manque encore une heure après
    sc._ecrire("emma", d_)
    x2 = seul(relire(), cle=x["cle"])
ok("le compte MyPuls de la model manque à une lecture (la liste peut être incomplète) : rien ne change encore",
   x1["mp"]["etat"] == "pareil" and x1["mp"]["suivi"] is True)
ok("… il manque toujours une heure après : la copie n'est plus dite suivie, le journal le dit, et la corbeille passe",
   x2["mp"]["etat"] == "absent" and x2["mp"]["suivi"] is False and "plus de compte relié sur MyPuls" in journal_.getvalue()
   and post("agir", m="emma", action="corbeille", cle=x["cle"])[0] == 200)
ok("… et MyPuls n'est pas dit « relu » pour autant (il ne l'a pas été)", bool(lu_mp0_) and sc.lire("emma").get("lu_mp") == lu_mp0_)
sc._COMPTES = _c0
del MP_SCRIPTS[16728]
y = seul(relire(), cle=y["cle"])
ok("le compte revenu : l'autre copie est de nouveau suivie, sa corbeille refusée",
   y["mp"]["etat"] == "pareil" and y["mp"]["suivi"] is True and "sans_compte" not in sc.lire("emma")
   and post("agir", m="emma", action="corbeille", cle=y["cle"])[0] == 400)
# hors du marché d'OnlyChat, MyPuls n'est plus relu : rien ne ramènerait une copie retirée
d_ = sc.lire("mia-of")
hors_ = {**sc._vide("93. HORS · ONLYCHAT"), "etapes": [sc._etape("x", 0, ["77000000"])]}
hors_["mp"] = {"id": "16799", "titre": "93. HORS · ONLYCHAT", "actif": False, "base": sc._vu(hors_)}
d_["scripts"][hors_["cle"]] = hors_
sc._ecrire("mia-of", d_)
vu_ = next(s for s in sc.etat("mia-of", False)["scripts"] if s["cle"] == hors_["cle"])
s_, r = post("agir", m="mia-of", action="corbeille", cle=hors_["cle"])
ok("hors du marché d'OnlyChat (MyPuls n'y est plus relu) : la copie n'est pas dite suivie, et sa corbeille passe",
   vu_["mp"]["suivi"] is False and s_ == 200 and hors_["cle"] not in sc.lire("mia-of")["scripts"])

# --- envoi
# après un envoi, le script garde son dossier, son rang et « premier » : get_script ne les rend pas
a_zero()
F.dossiers.append({"id": "fo9", "name": "Rangés", "order": 0, "isActive": True})
o = F.pose({"name": "90. RANGE", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
o.update(firstScriptToUse=True, sendOrder=3, folderId="fo9")
x = seul(relire(), nom="90. RANGE")
ok("(le dossier, le rang et « premier » viennent de la liste d'OnlyChat)", bool(x) and (x["premier"], x["dossier"], x["ordre"]) == (True, "fo9", 3))
x["etapes"][0]["prix"] = 9
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
y = sc.lire("emma")["scripts"][x["cle"]]
ok("après un envoi, le script garde son dossier, son rang et « premier » (get_script ne les rend pas)",
   s_ == 200 and bool(r.get("envoye")) and (y["premier"], y["dossier"], y["ordre"]) == (True, "fo9", 3) and F.scripts[o["id"]]["steps"][0]["price"] == 900
   and seul(etat(), cle=x["cle"])["etat"] == "pareil")
# un envoi qui passe PENDANT une relecture (par le vrai chemin, pas en appelant recevoir à la main)
a_zero()
o = F.pose({"name": "74. PENDANT", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="74. PENDANT")
x["etapes"][0]["prix"] = 9
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
_gs, pendant_ = F.f_get_script, []


def get_puis_envoi(a):
    r_ = copy.deepcopy(_gs(a))            # ce que la relecture lit : la version d'avant l'envoi
    if not pendant_:
        pendant_.append(1)
        pendant_.append(sc.envoyer("emma", x["cle"], x["v"], False))
    return r_


F.f_get_script = get_puis_envoi
d = relire()
del F.f_get_script
y = seul(d, cle=x["cle"])
ok("un envoi qui passe pendant une relecture : l'ancienne version ne revient pas sur le site",
   len(pendant_) == 2 and bool(pendant_[1].get("envoye")) and y["etapes"][0]["prix"] == 9 and y["etat"] == "pareil" and F.scripts[o["id"]]["steps"][0]["price"] == 900)
s_, r = post("ajouter", m="emma", nom="75. NEUF PENDANT")
y = seul(etat(), cle=r["cle"])
y["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "oc", "id": "oc1"}], "apres": []}]
post("enregistrer", m="emma", cle=y["cle"], script=y)
y = seul(etat(), cle=y["cle"])
_ls, pendant2_ = F.f_list_scripts, []


def liste_puis_creation(a):
    r_ = copy.deepcopy(_ls(a))            # la liste lue avant la création
    if not pendant2_:
        pendant2_.append(1)
        pendant2_.append(sc.envoyer("emma", y["cle"], y["v"], False))
    return r_


F.f_list_scripts = liste_puis_creation
d = relire()
del F.f_list_scripts
y = seul(d, cle=y["cle"])
ok("… et un script créé pendant la relecture n'est pas dit « effacé sur OnlyChat »",
   len(pendant2_) == 2 and bool(pendant2_[1].get("envoye")) and y["etat"] == "pareil" and bool(y["oc_id"]) and len(F.scripts) == 2)
# un essai (« ce qui part ») qui croise l'envoi du même script
a_zero()
o = F.pose({"name": "79. CROISE", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="79. CROISE")
x["etapes"][0]["prix"] = 9
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
_gs, croise_ = F.f_get_script, []


def envoi_puis_get(a):
    if not croise_:                       # l'essai a déjà lu la fiche : l'envoi de l'autre onglet passe avant sa réponse
        croise_.append(1)
        croise_.append(sc.envoyer("emma", x["cle"], x["v"], False))
    return _gs(a)


F.f_get_script = envoi_puis_get
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=True)
del F.f_get_script
y = seul(etat(), cle=x["cle"])
ok("un essai qui croise l'envoi du même script ne pose pas « deux versions » sans rien à choisir",
   len(croise_) == 2 and bool(croise_[1].get("envoye")) and s_ == 400 and "recharge" in r["erreur"] and y["etat"] == "pareil" and "choix" not in y
   and F.scripts[o["id"]]["steps"][0]["price"] == 900)

# --- paires
# la copie reliée sans avoir pu être comparée : son dossier est réessayé, et l'écran dit lequel et pourquoi
a_zero()
m_ = sc.model("emma")
MP_DOSSIERS["949"] = ("2. SALON BLEU", [("9490", "", 0), ("9491", "", 1)])
F.medias["dT"] = [F.fiche("oc_t0", 0, 2, jour="2026-12-22"), F.fiche("oc_t1", 1, 2)]          # importé en deux fois
F.dossiers_medias.append({"id": "dT", "name": "2. SALON BLEU", "mediaCount": 2, "fromMym": True})
MP_SCRIPTS[16790] = {"name": "SALON · ONLYCHAT", "steps": [pas_mp(90, "coucou", 0, "9490", "9491")]}
F.pose({"name": "SALON", "steps": [{"message": "coucou", "price": 0, "mediaIds": ["oc_t0", "oc_t1"]}]})
sc._CACHE.clear()
x = seul(relire(), nom="SALON · ONLYCHAT")
ok("copie reliée sans ses paires : deux versions, et l'écran dit quel dossier et pourquoi",
   bool(x) and x["etat"] == "conflit" and any("2. SALON BLEU" in q and "plusieurs fois" in q for q in x.get("pourquoi") or []))
F.medias["dT"] = [F.fiche(f"oc_t{i}", i, 2) for i in range(2)]                                # réimporté d'un coup là-bas
vieillir("949", 600)
sc._CACHE.clear()
F.appels.clear()
x = seul(relire(), nom="SALON · ONLYCHAT")
ok("… dossier réimporté d'un coup : réessayé au tour suivant, la copie devient « pareil » sans clic ni écriture",
   bool(x) and x["etat"] == "pareil" and "pourquoi" not in x and sc.lire("emma")["paires"].get("9490") == "oc_t0" and not ecrits())
# un dossier déjà apparié, effacé puis réimporté en entier sur OnlyChat (ce que demandent les refus « réimporte-le »)
a_zero()
MP_DOSSIERS["950"] = ("88. REFAIT", [("9500", "", 0), ("9501", "", 1), ("9502", "", 2), ("9503", "", 3)])
F.medias["dU"] = [F.fiche(f"oc_u{i}", i, 4) for i in range(4)]
F.dossiers_medias.append({"id": "dU", "name": "88. REFAIT", "mediaCount": 4, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9500"], ["88. REFAIT"])
MP_DOSSIERS["950"][1].append(("9504", "", 0, "2026-12-23"))
F.medias["dU"] = [F.fiche(f"oc_v{i}", i, 5, jour="2026-12-25") for i in range(5)]        # tout effacé puis réimporté d'un coup là-bas
next(f for f in F.dossiers_medias if f["id"] == "dU")["mediaCount"] = 5
sc._CACHE.clear()
journal_ = io.StringIO()
with contextlib.redirect_stdout(journal_):
    r = sc._apparier(m_, ["9504"], ["88. REFAIT"])
p_ = sc.lire("emma")["paires"]
ok("dossier apparié, effacé puis réimporté en entier sur OnlyChat : ses paires sont refaites, pas gardées mortes ni refusées sans fin, et le journal le dit",
   r == [] and [p_.get(f"950{i}") for i in range(5)] == [f"oc_v{i}" for i in range(5)] and "réimporté en entier sur OnlyChat, 5 paire(s) refaites" in journal_.getvalue())
MP_DOSSIERS["954"] = ("89. REFAIT EN DEUX", [("9540", "", 0), ("9541", "", 1)])
F.medias["dY"] = [F.fiche(f"oc_e{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dY", "name": "89. REFAIT EN DEUX", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9540"], ["89. REFAIT EN DEUX"])
MP_DOSSIERS["954"][1].append(("9542", "", 0, "2026-12-23"))
F.medias["dY"] = [F.fiche("oc_g0", 0, 3, jour="2026-12-27"), F.fiche("oc_g1", 1, 3, jour="2026-12-25"), F.fiche("oc_g2", 2, 3, jour="2026-12-25")]   # réimporté, mais en deux fois
next(f for f in F.dossiers_medias if f["id"] == "dY")["mediaCount"] = 3
sc._CACHE.clear()
r = sc._apparier(m_, ["9542"], ["89. REFAIT EN DEUX"])
p_ = sc.lire("emma")["paires"]
ok("… réimporté en plusieurs fois : rien n'est refait, les anciennes paires restent, et le refus dit les deux",
   (p_.get("9540"), p_.get("9541")) == ("oc_e0", "oc_e1") and "9542" not in p_ and len(r) == 1 and "plus leur jumeau" in r[0] and "plusieurs fois" in r[0])
# … puis il est réimporté d'un coup, comme ce refus le demande : le passage refusé n'a fait aucune paire,
# le dossier reste pourtant celui qui a fait les siennes
F.medias["dY"] = [F.fiche(f"oc_x{i}", i, 3, jour="2026-12-28") for i in range(3)]
vieillir("954", 600)
sc._CACHE.clear()
r = sc._apparier(m_, ["9542"], ["89. REFAIT EN DEUX"])
p_ = sc.lire("emma")["paires"]
ok("… puis réimporté d'un coup : refusé entre-temps, le dossier est toujours le sien, ses paires sont refaites",
   r == [] and [p_.get(f"954{i}") for i in range(3)] == [f"oc_x{i}" for i in range(3)])
# … et une fiche venue d'un autre dossier (déplacée là-bas), déjà reliée, ne redevient pas libre dans le dossier refait
MP_DOSSIERS["957"] = ("92. VOISIN", [("9570", "", 0), ("9571", "", 1)])
F.medias["dN"] = [F.fiche(f"oc_n{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dN", "name": "92. VOISIN", "mediaCount": 2, "fromMym": True})
MP_DOSSIERS["958"] = ("93. REFAIT AVEC UNE VOISINE", [("9580", "", 0), ("9581", "", 1)])
F.medias["dO"] = [F.fiche(f"oc_o{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dO", "name": "93. REFAIT AVEC UNE VOISINE", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9570"], ["92. VOISIN"])
sc._apparier(m_, ["9580"], ["93. REFAIT AVEC UNE VOISINE"])
p0_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["958"][1].append(("9582", "", 2))
# là-bas : le dossier est effacé puis réimporté (deux fiches neuves), et la fiche oc_n1 du dossier voisin y a été glissée
F.medias["dO"] = [F.fiche("oc_p0", 0, 9), F.fiche("oc_p1", 1, 9), F.medias["dN"][1]]
F.medias["dN"] = F.medias["dN"][:1]
next(f for f in F.dossiers_medias if f["id"] == "dO")["mediaCount"] = 3
next(f for f in F.dossiers_medias if f["id"] == "dN")["mediaCount"] = 1
sc._CACHE.clear()
r = sc._apparier(m_, ["9582"], ["93. REFAIT AVEC UNE VOISINE"])
p_ = sc.lire("emma")["paires"]
ok("dossier refait où une fiche d'un autre dossier a été glissée : elle reste à son média, aucun autre ne la prend, et rien n'est refait à moitié",
   (p0_.get("9570"), p0_.get("9571"), p0_.get("9580"), p0_.get("9581")) == ("oc_n0", "oc_n1", "oc_o0", "oc_o1")
   and p_.get("9571") == "oc_n1" and "9582" not in p_ and (p_.get("9580"), p_.get("9581")) == ("oc_o0", "oc_o1")
   and any("93. REFAIT AVEC UNE VOISINE" in q and "leur jumeau dans ce dossier" in q and "plus le dossier d'avant" in q for q in r))
# un média rangé dans deux dossiers du vault : le jumeau trouvé par l'autre dossier n'est pas oublié
MP_DOSSIERS["956"] = ("91. PARTAGE", [("9500", "", 0)])
F.medias["dQ"] = [F.fiche("oc_q0", 0, 1, jour="2026-12-26")]
F.dossiers_medias.append({"id": "dQ", "name": "91. PARTAGE", "mediaCount": 1, "fromMym": True})
sc._CACHE.clear()
r = sc._apparier(m_, ["9999"], ["91. PARTAGE"])
ok("un média rangé dans deux dossiers du vault : le jumeau trouvé par l'autre dossier n'est pas oublié, et ce dossier-ci dit pourquoi il n'est pas apparié",
   sc.lire("emma")["paires"].get("9500") == "oc_v0" and len(r) == 1 and "91. PARTAGE" in r[0] and "leur jumeau dans ce dossier" in r[0])
# un réessai ne lit le dossier d'OnlyChat qu'une fois
MP_DOSSIERS["951"] = ("89. RELU", [("9510", "", 0), ("9511", "", 1), ("9512", "", 2)])
F.medias["dV"] = [F.fiche(f"oc_w{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dV", "name": "89. RELU", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
r0_ = sc._apparier(m_, ["9510"], ["89. RELU"])          # refusé : 3 dans le vault, 2 sur OnlyChat
F.medias["dV"] = [F.fiche(f"oc_y{i}", i, 3, jour="2026-12-22") for i in range(3)]       # réimporté là-bas ; la liste des dossiers (gardée 10 min) dit encore 2
vieillir("951", 600)
F.appels.clear()
r = sc._apparier(m_, ["9510"], ["89. RELU"])
ok("un réessai ne lit le dossier d'OnlyChat qu'une fois, même si son nombre a changé là-bas",
   len(r0_) == 1 and "3 dans le vault, 2 sur OnlyChat" in r0_[0] and r == [] and sc.lire("emma")["paires"].get("9510") == "oc_y0"
   and len([1 for n, a in F.appels if n == "list_media" and a.get("folderId") == "dV"]) == 1)
# à l'envoi, des médias dont aucun dossier ne rend compte : une raison est dite quand même
s_, r = post("ajouter", m="emma", nom="90. NULLE PART · ONLYCHAT")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "mym", "id": "9990"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.appels.clear()
r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=False)[1]
ok("média dont aucun dossier importé ne rend compte : compté, avec une raison, rien n'est parti",
   r.get("manquent") == 1 and len(r.get("pourquoi") or []) == 1 and "aucun dossier" in r["pourquoi"][0] and r.get("importer") is False and not ecrits())
# un refus noté sans les numéros de son dossier (avant le 31/12), dossier d'un autre nom que le script : relu une fois, puis dit
MP_DOSSIERS["953"] = ("3. LIT GRIS", [("9530", "", 0), ("9531", "", 1)])
F.medias["dX"] = [F.fiche("oc_z0", 0, 2, jour="2026-12-22"), F.fiche("oc_z1", 1, 2)]
F.dossiers_medias.append({"id": "dX", "name": "3. LIT GRIS", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9530"], ["LIT"])
d_ = sc.lire("emma")
d_["apparies"]["953"].pop("ids")
sc._ecrire("emma", d_)
r = sc._apparier(m_, ["9530"], ["LIT"])
ok("refus noté sans ses numéros : relu une fois, et dit", len(r) == 1 and "3. LIT GRIS" in r[0] and sc.lire("emma")["apparies"]["953"].get("ids") == ["9530", "9531"])
MP_APPELS.clear()
sc._apparier(m_, ["9530"], ["LIT"])
ok("… une fois seulement : ensuite il attend, comme tout refus", not [1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == "953"])
# le dossier du même nom n'a pas été importé du vault (déposé à la main sur OnlyChat) : dit aussi, même rangé sous un autre nom que le script
MP_DOSSIERS["955"] = ("4. CANAPE", [("9550", "", 0)])
F.medias["dZ"] = [F.fiche("oc_c0", 0, 1)]
F.dossiers_medias.append({"id": "dZ", "name": "4. CANAPE", "mediaCount": 1, "fromMym": False})
sc._CACHE.clear()
r = sc._apparier(m_, ["9550"], ["CANAPE ROUGE"])
ok("dossier du même nom déposé à la main sur OnlyChat, rangé sous un autre nom que le script : sa raison est dite, rien n'est apparié",
   len(r) == 1 and "4. CANAPE" in r[0] and "ne vient pas du vault MYM" in r[0] and "9550" not in sc.lire("emma")["paires"])

# --- cinquième relecture : la réunion d'un script relié et de sa copie de MyPuls
# la copie reliée avait suivi OnlyChat (deux étapes ajoutées là-bas) ; le script y est effacé puis refait comme sur MyPuls, et son reflet retouché
a_zero()
MP_SCRIPTS[16760] = {"name": "83. SUIVI · ONLYCHAT", "steps": [pas_mp(601, "un", 0, "77000000"), pas_mp(602, "TRANSITION DE MYPULS"), pas_mp(603, "deux", 9, "77000001")]}
o = F.pose({"name": "83. SUIVI", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}, {"message": "deux", "price": 900, "mediaIds": ["oc1"]}]})
x = seul(relire(), nom="83. SUIVI · ONLYCHAT")
F.pose({"name": "83. SUIVI", "steps": [{"message": "intro", "price": 0, "mediaIds": ["oc2"]}, {"message": "intro 2", "price": 0, "mediaIds": ["oc2"]},
                                         {"id": o["steps"][0]["id"], "message": "un", "price": 0, "mediaIds": ["oc0"]},
                                         {"id": o["steps"][1]["id"], "message": "deux", "price": 900, "mediaIds": ["oc1"]}]}, o)      # deux étapes ajoutées en tête là-bas
suivi = seul(relire(), nom="83. SUIVI · ONLYCHAT")
del F.scripts[o["id"]]
o2 = F.pose({"name": "83. SUIVI", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}, {"message": "deux", "price": 900, "mediaIds": ["oc1"]}]})     # effacé et refait là-bas, comme sur MyPuls
reflet = seul(relire(), nom="83. SUIVI")
reflet["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=reflet["cle"], script=reflet)
y = seul(relire(), nom="83. SUIVI · ONLYCHAT")
ok("copie qui avait suivi OnlyChat, script refait là-bas, reflet retouché : chaque étape prend le numéro et la transition de SON étape de MyPuls, rien de bleu ne se perd",
   bool(x) and x["oc_id"] == o["id"] and bool(suivi) and [e["message"] for e in suivi["etapes"]] == ["intro", "intro 2", "un", "deux"]
   and bool(y) and y["oc_id"] == o2["id"] and y["debut"] == ["BLEU DU REFLET"] and [e["mp_id"] for e in y["etapes"]] == ["601", "603"]
   and y["etapes"][0]["entre"] == ["TRANSITION DE MYPULS"] and y["etapes"][1]["entre"] == [] and y["orphelins"] == [])
# né de « Tout importer » : ses étapes portent les numéros du script d'origine. Réuni à une copie ONLYCHAT au prix changé, puis MyPuls repris
a_zero()
d = sc.lire("emma")
imp = {**sc._vide("84. SOIR"), "mypuls": "16761", "debut": ["intro de MyPuls"], "fin": ["fin de MyPuls"],
       "etapes": [{**sc._etape("bonsoir", 0, ["77000001"], ["transition de MyPuls"]), "mp_id": "612"}, {**sc._etape("regarde", 9, ["77000002"]), "mp_id": "614"}]}
d["scripts"][imp["cle"]], d["importes"] = imp, ["mypuls:16761"]
sc._ecrire("emma", d)
MP_SCRIPTS[16761] = {"name": "84. SOIR", "steps": [pas_mp(611, "intro de MyPuls"), pas_mp(612, "bonsoir", 0, "77000001"), pas_mp(613, "transition de MyPuls"),
                                                  pas_mp(614, "regarde", 9, "77000002"), pas_mp(615, "fin de MyPuls")]}
x = seul(etat(), cle=imp["cle"])
x["debut"], x["etapes"][0]["entre"] = [], ["transition réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
MP_SCRIPTS[16762] = {"name": "84. SOIR · ONLYCHAT", "steps": [pas_mp(621, "intro de MyPuls"), pas_mp(622, "bonsoir", 0, "77000001"), pas_mp(623, "transition de MyPuls"),
                                                             pas_mp(624, "regarde", 12, "77000002"), pas_mp(625, "fin de MyPuls")]}      # dupliqué là-bas, un prix changé
x = seul(relire(), cle=imp["cle"])
avant_ = bool(x) and (x["mp"]["etat"], x["etapes"][0]["entre"], x["orphelins"])
post("agir", m="emma", action="garder_mp", cle=imp["cle"], val="mypuls")
x = seul(etat(), cle=imp["cle"])
ok("né de « Tout importer » (étapes aux numéros de l'ancien script), réuni à une copie au prix changé, puis MyPuls repris : la transition réécrite ici ne revient pas à côté de sa version réécrite",
   s_ == 200 and bool(r.get("envoye")) and avant_ == ("conflit", ["transition réécrite ici"], ["transition de MyPuls", "intro de MyPuls"])
   and x["etapes"][1]["prix"] == 12 and x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["debut"] == []
   and x["orphelins"] == ["transition de MyPuls", "intro de MyPuls"] and x["mp"]["etat"] == "pareil")
# un seul média sans jumeau connu ne rend pas tout le script « pas comparable »
a_zero()
F.pose({"name": "41. MIXTE", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc1"]}, {"message": "deux", "price": 900, "mediaIds": ["ox9"]}]})
mixte = seul(relire(), nom="41. MIXTE")
mixte["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=mixte["cle"], script=mixte)
MP_SCRIPTS[16763] = {"name": "41. MIXTE · ONLYCHAT", "steps": [pas_mp(631, "un", 0, "77000002"), pas_mp(632, "TRANSITION BLEUE"), pas_mp(633, "deux", 9, "88000001")]}
x = seul(relire(), nom="41. MIXTE · ONLYCHAT")
ok("un média sans jumeau dans une étape, un média connu et DIFFÉRENT dans une autre : ce ne sont pas « les mêmes étapes », le choix est proposé et la transition attend à part",
   bool(x) and x["cle"] == mixte["cle"] and x["debut"] == ["BLEU DU REFLET"] and x["mp"]["etat"] == "conflit" and sc.lire("emma")["paires"].get("77000002") == "oc2"
   and any(z["ou"] == 1 and z["quoi"] == "medias" for z in x.get("choix_mp") or []) and x["orphelins"] == ["TRANSITION BLEUE"])
# né de « Tout importer », une ligne de MyPuls rangée ici dans « Négociation » : la réunion ne la redonne pas « à replacer »
a_zero()
d = sc.lire("emma")
imp = {**sc._vide("85. NEGO"), "mypuls": "16764", "etapes": [sc._etape("bonsoir", 0, ["77000001"], ["allez, fais-toi plaisir"]), sc._etape("regarde", 9, ["77000002"])]}
d["scripts"][imp["cle"]], d["importes"] = imp, ["mypuls:16764"]
sc._ecrire("emma", d)
MP_SCRIPTS[16764] = {"name": "85. NEGO", "steps": [pas_mp(641, "bonsoir", 0, "77000001"), pas_mp(642, "allez, fais-toi plaisir"), pas_mp(643, "regarde", 9, "77000002")]}
x = seul(etat(), cle=imp["cle"])
x["etapes"][0]["entre"], x["etapes"][1]["nego"] = [], ["allez, fais-toi plaisir"]      # la ligne de MyPuls, déplacée dans la négociation de l'étape payante
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
MP_SCRIPTS[16765] = {"name": "85. NEGO · ONLYCHAT", "steps": [pas_mp(651, "bonsoir", 0, "77000001"), pas_mp(652, "allez, fais-toi plaisir"), pas_mp(653, "regarde", 9, "77000002")]}
x = seul(relire(), cle=imp["cle"])
ok("né de « Tout importer », une ligne de MyPuls rangée ici dans « Négociation » : réuni, elle n'est pas redonnée « à replacer » alors que le script la porte déjà",
   s_ == 200 and bool(r.get("envoye")) and bool(x) and x["nom"] == "85. NEGO · ONLYCHAT" and x["etapes"][1]["nego"] == ["allez, fais-toi plaisir"] and x["orphelins"] == [])


# la copie porte une ligne de négociation écrite ici (écrire du bleu n'est pas « avoir touché ») : réunie, la ligne ne part pas à la corbeille avec la copie
def reunis_(prix_la):
    sm = sc._vide("86. NEGO COPIE · ONLYCHAT")
    sm["etapes"] = [{**sc._etape("bonsoir", 0, ["77000001"]), "mp_id": "701"}, {**sc._etape("regarde", prix_la, ["77000002"]), "mp_id": "702"}]
    c_ = copy.deepcopy(sm)
    c_["mp"] = {"id": "16770", "titre": sm["nom"], "base": sc._vu(sm)}
    c_["etapes"][1]["nego"] = ["allez, pour toi"]
    s_ = {**sc._vide("86. NEGO COPIE"), "oc_id": "scX", "touche": 1, "debut": ["BLEU ICI"],
          "etapes": [sc._etape("bonsoir", 0, ["77000001"]), sc._etape("regarde", 9, ["77000002"])]}
    d_ = sc.lire("emma")
    d_["scripts"] = {s_["cle"]: s_, c_["cle"]: c_}
    sc._reunir(d_, s_, c_)
    return d_, s_


a_zero()
d_, s_ = reunis_(9)
ok("la copie portait une ligne de négociation : mêmes étapes, elle suit son étape (pas la corbeille avec la copie)",
   list(d_["scripts"]) == [s_["cle"]] and [e["mp_id"] for e in s_["etapes"]] == ["701", "702"] and s_["etapes"][1]["nego"] == ["allez, pour toi"]
   and s_["etapes"][0]["nego"] == [] and s_["orphelins"] == [] and s_["debut"] == ["BLEU ICI"] and not s_["mp"].get("conflit"))
d_, s_ = reunis_(12)
ok("… étapes différentes : elle attend dans « Messages à replacer », et le choix est proposé",
   s_["etapes"][1]["nego"] == [] and s_["orphelins"] == ["allez, pour toi"] and bool(s_["mp"].get("conflit")))



# la réunion compte les lignes bleues exemplaire par exemplaire, comme le suivi de MyPuls : de vrais scripts portent deux fois le même message
def reunis2_(bleu_c, bleu_s, prix_la=9, ne=False):
    """`bleu_c` : les lignes bleues de la copie de MyPuls, par place ; `bleu_s` : celles du script relié."""
    sm = sc._vide("87. DEUX FOIS · ONLYCHAT")
    sm["etapes"] = [{**sc._etape("bonsoir", 0, ["77000001"], list(bleu_c.get("entre", []))), "mp_id": "711"}, {**sc._etape("regarde", prix_la, ["77000002"]), "mp_id": "712"}]
    sm["debut"], sm["fin"] = list(bleu_c.get("debut", [])), list(bleu_c.get("fin", []))
    c_ = copy.deepcopy(sm)
    c_["mp"], c_["orphelins"] = {"id": "16870", "titre": sm["nom"], "base": sc._vu(sm)}, list(bleu_c.get("orphelins", []))
    s_ = {**sc._vide("87. DEUX FOIS"), "oc_id": "scY", "touche": 1, **({"mypuls": "16799"} if ne else {}),
          "debut": list(bleu_s.get("debut", [])), "fin": list(bleu_s.get("fin", [])), "orphelins": list(bleu_s.get("orphelins", [])),
          "etapes": [sc._etape("bonsoir", 0, ["77000001"], list(bleu_s.get("entre", []))), sc._etape("regarde", 9, ["77000002"])]}
    d_ = sc.lire("emma")
    d_["scripts"] = {s_["cle"]: s_, c_["cle"]: c_}
    sc._reunir(d_, s_, c_)
    return s_


a_zero()
s_ = reunis2_({"entre": ["tu es là ?", "tu es là ?"]}, {"entre": ["tu es là ?"]})
ok("réunion : la copie porte deux fois le même message à une étape, le script relié une : les deux y sont (jugé par le texte, le second se perdait)",
   s_["etapes"][0]["entre"] == ["tu es là ?", "tu es là ?"] and s_["orphelins"] == [] and not s_["mp"].get("conflit"))
s_ = reunis2_({"debut": ["coucou", "coucou"], "fin": ["bisous", "bisous"]}, {"debut": ["coucou"]})
ok("… pareil au début et à la fin", s_["debut"] == ["coucou", "coucou"] and s_["fin"] == ["bisous", "bisous"] and s_["orphelins"] == [])
s_ = reunis2_({"entre": ["tu es là ?", "tu es là ?"]}, {}, prix_la=12)
ok("… étapes différentes : les deux exemplaires attendent à part (pas un seul)",
   s_["etapes"][0]["entre"] == [] and s_["orphelins"] == ["tu es là ?", "tu es là ?"] and bool(s_["mp"].get("conflit")))
s_ = reunis2_({"entre": ["tu es là ?", "tu es là ?"]}, {"fin": ["tu es là ?"]}, prix_la=12)
ok("… et quand le script en porte déjà un ailleurs : un seul attend à part", s_["fin"] == ["tu es là ?"] and s_["orphelins"] == ["tu es là ?"])
s_ = reunis2_({"entre": ["tu es là ?", "tu es là ?"]}, {"entre": ["tu es là ?"]}, ne=True)
ok("… script né de MyPuls : rien ne se remet en place tout seul, l'exemplaire qu'il n'a pas attend à part (il n'est pas perdu)",
   s_["etapes"][0]["entre"] == ["tu es là ?"] and s_["orphelins"] == ["tu es là ?"])
s_ = reunis2_({"entre": ["tu es là ?"], "orphelins": ["à replacer"]}, {"orphelins": ["tu es là ?"]}, prix_la=12)
ok("… une ligne qui attendait déjà à part ici n'y est pas mise deux fois, et ce qui attendait dans la copie suit",
   s_["orphelins"] == ["tu es là ?", "à replacer"])
# la copie reliée jamais comparée : l'écran dit aussi ce que l'appariement sait sans le noter comme un refus dans la fiche
a_zero()
MP_DOSSIERS["968"] = ("94. MEME SECONDE", [("9680", "", 7), ("9681", "", 7)])          # deux photos déposées à la même seconde
F.medias["dMS"] = [F.fiche(f"oc_ms{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dMS", "name": "94. MEME SECONDE", "mediaCount": 2, "fromMym": True})
MP_SCRIPTS[16767] = {"name": "94. MEME SECONDE · ONLYCHAT", "steps": [pas_mp(661, "coucou", 0, "9680", "9681")]}
F.pose({"name": "94. MEME SECONDE", "steps": [{"message": "coucou", "price": 0, "mediaIds": ["oc_ms0", "oc_ms1"]}]})
sc._CACHE.clear()
x = seul(relire(), nom="94. MEME SECONDE · ONLYCHAT")
ok("copie reliée dont les photos ont été déposées à la même seconde : deux versions, et l'écran dit pourquoi elles n'ont pas pu être comparées",
   bool(x) and x["etat"] == "conflit" and any("94. MEME SECONDE" in q and "même seconde" in q for q in x.get("pourquoi") or []))
a_zero()
MP_DOSSIERS["967"] = ("95. PAS IMPORTE", [("9670", "", 0), ("9671", "", 1)])            # aucun dossier de ce nom sur OnlyChat
MP_SCRIPTS[16766] = {"name": "95. PAS IMPORTE · ONLYCHAT", "steps": [pas_mp(671, "coucou", 0, "9670", "9671")]}
F.pose({"name": "95. PAS IMPORTE", "steps": [{"message": "coucou", "price": 0, "mediaIds": ["oc0", "oc1"]}]})
sc._CACHE.clear()
x = seul(relire(), nom="95. PAS IMPORTE · ONLYCHAT")
ok("… et quand son dossier n'est pas encore importé sur OnlyChat",
   bool(x) and x["etat"] == "conflit" and any("95. PAS IMPORTE" in q and "pas encore importé" in q for q in x.get("pourquoi") or []))
m_ = sc.model("emma")
sc._CACHE.clear()
MP_PANNE.append(("list_media_collections", "MyPuls ne répond pas https://cdn.exemple.invalid/liste?signature=abc123"))
sc._lire_onlychat(m_)
del MP_PANNE[:]
x = seul(etat(), nom="95. PAS IMPORTE · ONLYCHAT")
ok("… ou que MyPuls ne répond pas au moment de comparer (dit sans l'adresse de son message)",
   bool(x) and x["etat"] == "conflit" and any("MyPuls ne répond pas" in q for q in x.get("pourquoi") or []) and not any("signature" in q for q in x.get("pourquoi") or []))
sc._CACHE.clear()

# --- cinquième relecture : un dossier « refait » seulement quand c'est bien le même, réimporté
# un dossier du vault renommé au nom d'un AUTRE dossier d'OnlyChat (ici deux noms échangés) : ce n'est pas un réimport
a_zero()
m_ = sc.model("emma")
MP_DOSSIERS["960"] = ("93. BAIN", [("9600", "", 0), ("9601", "", 1)])
MP_DOSSIERS["961"] = ("94. SALON", [("9610", "", 0), ("9611", "", 1)])
F.medias["d60"] = [F.fiche(f"x60_{i}", i, 2) for i in range(2)]
F.medias["d61"] = [F.fiche(f"x61_{i}", i, 2) for i in range(2)]
F.dossiers_medias += [{"id": "d60", "name": "93. BAIN", "mediaCount": 2, "fromMym": True},
                      {"id": "d61", "name": "94. SALON", "mediaCount": 2, "fromMym": True}]
sc._CACHE.clear()
sc._apparier(m_, ["9600", "9610"], ["93. BAIN", "94. SALON"])
avant_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["960"], MP_DOSSIERS["961"] = ("94. SALON", MP_DOSSIERS["960"][1]), ("93. BAIN", MP_DOSSIERS["961"][1])   # noms échangés dans le vault, rien n'a bougé sur OnlyChat
sc._CACHE.clear()
r = sc._apparier(m_, ["9999"], ["94. SALON", "93. BAIN"])       # un média sans jumeau : les dossiers sont regardés de nouveau
p_ = sc.lire("emma")["paires"]
ok("dossier du vault renommé au nom d'un autre dossier d'OnlyChat : pas pris pour un réimport, les paires justes restent, et c'est dit",
   avant_ == {"9600": "x60_0", "9601": "x60_1", "9610": "x61_0", "9611": "x61_1"} and {k: p_.get(k) for k in avant_} == avant_
   and len([q for q in r if "leur jumeau dans ce dossier" in q and "plus le dossier d'avant" in q]) == 2)
# … même quand le dossier d'en face n'a encore aucune fiche reliée (un dossier n'est apparié que lorsqu'un script en a besoin)
a_zero()
MP_DOSSIERS["964"] = ("97. CHAMBRE", [("9640", "", 0), ("9641", "", 1)])
MP_DOSSIERS["965"] = ("98. CUISINE", [("9650", "", 0), ("9651", "", 1)])
F.medias["d64"] = [F.fiche(f"x64_{i}", i, 2) for i in range(2)]
F.medias["d65"] = [F.fiche(f"x65_{i}", i, 2) for i in range(2)]
F.dossiers_medias += [{"id": "d64", "name": "97. CHAMBRE", "mediaCount": 2, "fromMym": True},
                      {"id": "d65", "name": "98. CUISINE", "mediaCount": 2, "fromMym": True}]
sc._CACHE.clear()
sc._apparier(m_, ["9640"], ["97. CHAMBRE"])                    # seul « 97. CHAMBRE » est apparié ; « 98. CUISINE » ne l'a jamais été
avant_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["964"], MP_DOSSIERS["965"] = ("98. CUISINE", MP_DOSSIERS["964"][1]), ("97. ANCIENNE CUISINE", MP_DOSSIERS["965"][1])   # renommés dans le vault
sc._CACHE.clear()
r = sc._apparier(m_, ["9999"], ["98. CUISINE"])
p_ = sc.lire("emma")["paires"]
ok("… et quand les fiches d'en face ne sont reliées à rien : l'ancien dossier vit toujours là-bas, ce n'est pas un réimport, aucune paire fausse",
   avant_ == {"9640": "x64_0", "9641": "x64_1"} and {k: v for k, v in p_.items() if k.startswith("964")} == avant_
   and not [v for v in p_.values() if v.startswith("x65_")] and len([q for q in r if "98. CUISINE" in q and "plus le dossier d'avant" in q]) == 1)
# … ni au réessai du dossier, deux minutes après : le relevé du passage refusé notait le dossier d'en face, qui passait au tour suivant
# pour « celui d'avant » — et les paires justes étaient refaites avec ses fiches (les photos d'un autre dossier dans le script)
for _ in range(2):
    vieillir("964", 7200)
    sc._CACHE.clear()
    r = sc._apparier(m_, ["9999"], ["98. CUISINE"])
p_ = sc.lire("emma")["paires"]
ok("… ni au réessai, deux minutes après le refus : ses paires ne sont pas refaites avec les fiches de l'autre dossier, et c'est toujours dit",
   {k: v for k, v in p_.items() if k.startswith("964")} == avant_ and not [v for v in p_.values() if v.startswith("x65_")]
   and len([q for q in r if "98. CUISINE" in q and "plus le dossier d'avant" in q]) == 1)
MP_DOSSIERS["964"], MP_DOSSIERS["965"] = ("97. CHAMBRE", MP_DOSSIERS["964"][1]), ("98. CUISINE", MP_DOSSIERS["965"][1])          # les noms remis dans le vault
sc._CACHE.clear()
r = sc._apparier(m_, ["9999"], ["97. CHAMBRE", "98. CUISINE"])
p_ = sc.lire("emma")["paires"]
ok("… et les noms remis dans le vault, chaque dossier a ses paires à lui, sans refus",
   {k: v for k, v in p_.items() if k.startswith(("964", "965"))} == {"9640": "x64_0", "9641": "x64_1", "9650": "x65_0", "9651": "x65_1"}
   and not [q for q in r if "97. CHAMBRE" in q or "98. CUISINE" in q])
# le vrai réimport sous un AUTRE numéro : le dossier d'OnlyChat est effacé, un neuf du même nom le remplace
a_zero()
MP_DOSSIERS["966"] = ("99. TERRASSE", [("9660", "", 0), ("9661", "", 1)])
F.medias["d66"] = [F.fiche(f"x66_{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "d66", "name": "99. TERRASSE", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9660"], ["99. TERRASSE"])
avant_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["966"][1].append(("9662", "", 2))
F.dossiers_medias[:] = [f for f in F.dossiers_medias if f["id"] != "d66"]
F.medias["d66b"] = [F.fiche(f"y66_{i}", i, 3, jour="2026-12-25") for i in range(3)]     # effacé là-bas, réimporté d'un coup dans un dossier neuf
F.dossiers_medias.append({"id": "d66b", "name": "99. TERRASSE", "mediaCount": 3, "fromMym": True})
sc._CACHE.clear()
r = sc._apparier(m_, ["9662"], ["99. TERRASSE"])
p_ = sc.lire("emma")["paires"]
ok("dossier effacé sur OnlyChat et réimporté dans un dossier neuf (autre numéro) : ses paires sont refaites",
   avant_ == {"9660": "x66_0", "9661": "x66_1"} and r == [] and [p_.get(f"966{i}") for i in range(3)] == [f"y66_{i}" for i in range(3)])
# un média rangé dans deux dossiers du vault : relié par l'un, déposé à la même seconde qu'un voisin dans l'autre
a_zero()
MP_DOSSIERS["975"] = ("175. SALON", [("9750", "", 0), ("9751", "", 7)])
MP_DOSSIERS["976"] = ("176. LIT", [("9751", "", 7), ("9752", "", 7), ("9753", "", 9)])       # 9751 est aussi ici, à la même seconde que 9752
F.medias["d75"] = [F.fiche(f"x75_{i}", i, 2) for i in range(2)]
F.medias["d76"] = [F.fiche(f"x76_{i}", i, 3) for i in range(3)]
F.dossiers_medias += [{"id": "d75", "name": "175. SALON", "mediaCount": 2, "fromMym": True}, {"id": "d76", "name": "176. LIT", "mediaCount": 3, "fromMym": True}]
sc._CACHE.clear()
sc._apparier(m_, ["9753"], ["176. LIT"])                        # ce dossier relie 9753 ; 9751 et 9752 y restent sans jumeau (même seconde)
sc._apparier(m_, ["9751"], ["175. SALON"])                      # l'autre dossier relie 9750 et 9751
avant_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["976"][1].append(("9754", "", 0, "2026-12-23"))     # un média de plus, des deux côtés (OnlyChat liste la fiche neuve en tête) : rien n'a été déplacé
F.medias["d76"] = [F.fiche("x76_3", 0, 1, jour="2026-12-24")] + F.medias["d76"]
next(f for f in F.dossiers_medias if f["id"] == "d76")["mediaCount"] = 4
sc._CACHE.clear()
r = sc._apparier(m_, ["9754"], ["176. LIT"])
p_ = sc.lire("emma")["paires"]
ok("un média sans jumeau ici (même seconde) que l'AUTRE dossier a relié : ce dossier-ci n'est pas refusé pour « une fiche déplacée », son nouveau média est apparié",
   avant_ == {"9753": "x76_2", "9750": "x75_0", "9751": "x75_1"} and r == [] and p_.get("9754") == "x76_3" and {k: p_.get(k) for k in avant_} == avant_)
MP_DOSSIERS["976"][1].append(("9755", "", 1, "2026-12-23"))
F.medias["d76"] = [F.fiche(f"y76_{i}", i, 5, jour="2026-12-25") for i in range(5)]       # ce dossier-ci effacé puis réimporté d'un coup là-bas ; l'autre n'a pas bougé
next(f for f in F.dossiers_medias if f["id"] == "d76")["mediaCount"] = 5
sc._CACHE.clear()
r = sc._apparier(m_, ["9755"], ["176. LIT"])
p_ = sc.lire("emma")["paires"]
ok("… et ce dossier réimporté en entier : ses paires à lui sont refaites, le jumeau trouvé par l'autre dossier (toujours vivant) n'est pas jeté",
   r == [] and [p_.get(f"975{i}") for i in range(6)] == ["x75_0", "x75_1", None, "y76_2", "y76_3", "y76_4"])
# un média de l'autre dossier rangé ici APRÈS l'appariement, puis ce dossier réimporté : sa paire, faite par l'autre et vivante, ne change pas de fiche
a_zero()
MP_DOSSIERS["977"] = ("177. BUREAU", [("9770", "", 0), ("9771", "", 1)])
MP_DOSSIERS["978"] = ("178. COULOIR", [("9780", "", 3), ("9781", "", 4)])
F.medias["d77"] = [F.fiche(f"x77_{i}", i, 2) for i in range(2)]
F.medias["d78"] = [F.fiche(f"x78_{i}", i, 2) for i in range(2)]
F.dossiers_medias += [{"id": "d77", "name": "177. BUREAU", "mediaCount": 2, "fromMym": True}, {"id": "d78", "name": "178. COULOIR", "mediaCount": 2, "fromMym": True}]
sc._CACHE.clear()
sc._apparier(m_, ["9770"], ["177. BUREAU"])
sc._apparier(m_, ["9780"], ["178. COULOIR"])
avant_ = dict(sc.lire("emma")["paires"])
MP_DOSSIERS["977"][1].append(("9772", "", 2))
MP_DOSSIERS["977"][1].append(("9780", "", 3))                   # 9780, du couloir, rangé aussi dans le bureau
F.medias["d77"] = [F.fiche(f"y77_{i}", i, 4, jour="2026-12-25") for i in range(4)]       # le bureau réimporté en entier
next(f for f in F.dossiers_medias if f["id"] == "d77")["mediaCount"] = 4
sc._CACHE.clear()
r = sc._apparier(m_, ["9772"], ["177. BUREAU"])
p_ = sc.lire("emma")["paires"]
ok("un média d'un autre dossier rangé ici aussi, puis ce dossier réimporté en entier : ce média garde la fiche que l'autre dossier lui a trouvée, les siens sont refaits",
   avant_ == {"9770": "x77_0", "9771": "x77_1", "9780": "x78_0", "9781": "x78_1"} and r == []
   and (p_.get("9770"), p_.get("9771"), p_.get("9780"), p_.get("9781"), p_.get("9772")) == ("y77_0", "y77_1", "x78_0", "x78_1", "y77_2"))
MP_DOSSIERS["977"][1].append(("9785", "", 0, "2026-12-27"))     # et la suite marche : un média de plus des deux côtés
F.medias["d77"] = [F.fiche("y77_4", 0, 1, jour="2026-12-28")] + F.medias["d77"]
next(f for f in F.dossiers_medias if f["id"] == "d77")["mediaCount"] = 5
sc._CACHE.clear()
r = sc._apparier(m_, ["9785"], ["177. BUREAU"])
p_ = sc.lire("emma")["paires"]
ok("… et le média ajouté ensuite des deux côtés trouve sa fiche", r == [] and p_.get("9785") == "y77_4" and p_.get("9780") == "x78_0")
# un relevé où « par_ici » n'était encore qu'un oui ou non (la liste est venue après) : lu sans planter, comme un relevé d'avant ce champ
a_zero()
MP_DOSSIERS["979"] = ("179. GRENIER", [("9790", "", 0), ("9791", "", 1)])
F.medias["d79"] = [F.fiche(f"x79_{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "d79", "name": "179. GRENIER", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9790"], ["179. GRENIER"])
d_ = sc.lire("emma")
d_["apparies"]["979"]["par_ici"] = True
sc._ecrire("emma", d_)
MP_DOSSIERS["979"][1].append(("9792", "", 0, "2026-12-23"))
F.medias["d79"] = [F.fiche(f"y79_{i}", i, 3, jour="2026-12-25") for i in range(3)]       # réimporté d'un coup là-bas
next(f for f in F.dossiers_medias if f["id"] == "d79")["mediaCount"] = 3
sc._CACHE.clear()
r = sc._apparier(m_, ["9792"], ["179. GRENIER"])
d_ = sc.lire("emma")
ok("un relevé où « par_ici » vaut oui (forme d'avant la liste) : pas de plantage, le dossier réimporté est refait, et la liste prend la place",
   r == [] and [d_["paires"].get(f"979{i}") for i in range(3)] == [f"y79_{i}" for i in range(3)] and sorted(d_["apparies"]["979"]["par_ici"]) == ["9790", "9791", "9792"])
# un relevé d'avant « par_ici » qui portait déjà un refus, puis le dossier réimporté en entier sur OnlyChat
a_zero()
MP_DOSSIERS["962"] = ("95. ANCIEN", [("9620", "", 0), ("9621", "", 1)])
F.medias["d62"] = [F.fiche(f"x62_{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "d62", "name": "95. ANCIEN", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9620"], ["95. ANCIEN"])
MP_DOSSIERS["962"][1].append(("9622", "", 0, "2026-12-23"))
sc._CACHE.clear()
r0_ = sc._apparier(m_, ["9622"], ["95. ANCIEN"])            # refusé : un média de plus dans le vault
d_ = sc.lire("emma")
d_["apparies"]["962"].pop("par_ici")                        # tel que l'écrivait le code d'avant : des paires, un refus, pas de « par_ici »
sc._ecrire("emma", d_)
F.medias["d62"] = [F.fiche(f"y62_{i}", i, 3, jour="2026-12-25") for i in range(3)]      # tout effacé puis réimporté d'un coup là-bas
next(f for f in F.dossiers_medias if f["id"] == "d62")["mediaCount"] = 3
sc._CACHE.clear()
r = sc._apparier(m_, ["9622"], ["95. ANCIEN"])
p_ = sc.lire("emma")["paires"]
ok("relevé d'avant « par_ici » déjà refusé, dossier réimporté en entier : ses paires sont refaites aussi, pas refusées sans fin",
   len(r0_) == 1 and "95. ANCIEN" in r0_[0] and "leur jumeau dans ce dossier" not in r0_[0] and r == []
   and [p_.get(f"962{i}") for i in range(3)] == [f"y62_{i}" for i in range(3)])
# … mais pas le relevé d'avant dont le refus disait déjà que ses jumeaux ne sont pas ici (un média rangé dans deux dossiers)
d_ = sc.lire("emma")
d_["apparies"]["962"].pop("par_ici")
d_["apparies"]["962"]["refus"] = "1 média(s) déjà reliés n'ont pas (ou plus) leur jumeau dans ce dossier sur OnlyChat : l'ordre n'y est pas sûr."
sc._ecrire("emma", d_)
F.medias["d62"] = [F.fiche(f"z62_{i}", i, 3, jour="2026-12-27") for i in range(3)]
sc._CACHE.clear()
vieillir("962", 4000)
r = sc._apparier(m_, ["9999", "9620"], ["95. ANCIEN"])
p_ = sc.lire("emma")["paires"]
ok("… un relevé d'avant qui disait déjà « pas leur jumeau ici » n'est pas refait d'office : ses paires restent, et c'est dit",
   [p_.get(f"962{i}") for i in range(3)] == [f"y62_{i}" for i in range(3)] and any("leur jumeau dans ce dossier" in q for q in r))
# un dossier sans aucune paire (deux photos déposées à la même seconde), réimporté en entier avec une photo de plus
a_zero()
MP_DOSSIERS["963"] = ("96. ENSEMBLE", [("9630", "", 5), ("9631", "", 5)])
F.medias["d63"] = [F.fiche(f"x63_{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "d63", "name": "96. ENSEMBLE", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9630"], ["96. ENSEMBLE"])
v_ = sc.lire("emma")["apparies"]["963"]
MP_DOSSIERS["963"][1].append(("9632", "", 0, "2026-12-23"))
F.medias["d63"] = [F.fiche(f"y63_{i}", i, 3, jour="2026-12-25") for i in range(3)]      # tout effacé puis réimporté d'un coup là-bas
next(f for f in F.dossiers_medias if f["id"] == "d63")["mediaCount"] = 3
sc._CACHE.clear()
r = sc._apparier(m_, ["9632"], ["96. ENSEMBLE"])
p_, w_ = sc.lire("emma")["paires"], sc.lire("emma")["apparies"]["963"]
ok("dossier sans aucune paire (photos déposées à la même seconde) réimporté en entier : le nouveau média est apparié, pas refusé sans fin",
   v_["flous_oc"] == ["x63_0", "x63_1"] and not v_["faits"] and r == [] and p_.get("9632") == "y63_2" and not w_["refus"]
   and w_["flous"] == ["9630", "9631"] and w_["flous_oc"] == ["y63_0", "y63_1"])

# tant qu'une fiche connue du dossier y est encore, ce n'est pas un réimport complet : rien n'est refait
a_zero()
MP_DOSSIERS["969"] = ("100. LOT", [("9690", "", 0), ("9691", "", 1), ("9692", "", 5), ("9693", "", 5)])     # deux photos, puis deux déposées à la même seconde
F.medias["d69"] = [F.fiche(f"x69_{i}", i, 4) for i in range(4)]
F.dossiers_medias.append({"id": "d69", "name": "100. LOT", "mediaCount": 4, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9690"], ["100. LOT"])
avant_, v_ = dict(sc.lire("emma")["paires"]), sc.lire("emma")["apparies"]["969"]
MP_DOSSIERS["969"][1].append(("9694", "", 6))
# là-bas : les deux jumeaux connus ont disparu, mais une des deux fiches « à la même seconde » est toujours là, au milieu de fiches neuves
F.medias["d69"] = [F.fiche("y69_0", 0, 5, jour="2026-12-25"), F.fiche("y69_1", 1, 5, jour="2026-12-25"), F.fiche("x69_2", 2, 5, jour="2026-12-25"),
                   F.fiche("y69_3", 3, 5, jour="2026-12-25"), F.fiche("y69_4", 4, 5, jour="2026-12-25")]
next(f for f in F.dossiers_medias if f["id"] == "d69")["mediaCount"] = 5
sc._CACHE.clear()
r = sc._apparier(m_, ["9694"], ["100. LOT"])
p_ = sc.lire("emma")["paires"]
ok("une fiche connue du dossier y est encore (les autres ont disparu) : pas un réimport complet, rien n'est refait, les paires restent, et c'est dit",
   avant_ == {"9690": "x69_0", "9691": "x69_1"} and v_["flous_oc"] == ["x69_2", "x69_3"] and {k: v for k, v in p_.items() if k.startswith("969")} == avant_
   and len(r) == 1 and "leur jumeau dans ce dossier" in r[0])

# --- cinquième relecture, zone « suivi de MyPuls » : une ligne bleue que MyPuls change de place n'est ni doublée, ni perdue, ni ramenée à côté de sa version réécrite
a_zero()
MP_SCRIPTS[16801] = {"name": "101. DOUBLE · ONLYCHAT", "steps": [pas_mp(84, "zero", 0, "77000002"), pas_mp(85, "un", 0, "77000000"), pas_mp(86, "TRANSITION"), pas_mp(87, "deux", 9, "77000001")]}
x = seul(relire(), nom="101. DOUBLE · ONLYCHAT")
del MP_SCRIPTS[16801]["steps"][1]                               # l'étape « un » effacée là-bas : sa transition passe sous « zero »
x = seul(relire(), cle=x["cle"])
ok("une étape effacée sur MyPuls : sa ligne bleue suit là où MyPuls la met, une seule fois (pas aussi dans « Messages à replacer »)",
   [e["entre"] for e in x["etapes"]] == [["TRANSITION"], []] and x["orphelins"] == [] and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16802] = {"name": "102. PREMIERE · ONLYCHAT", "steps": [pas_mp(88, "un", 0, "77000000"), pas_mp(89, "TRANSITION"), pas_mp(90, "deux", 9, "77000001")]}
x = seul(relire(), nom="102. PREMIERE · ONLYCHAT")
del MP_SCRIPTS[16802]["steps"][0]                               # la première étape effacée là-bas : sa transition passe au début
x = seul(relire(), cle=x["cle"])
ok("… la première étape effacée : sa ligne passe au début, une seule fois", x["debut"] == ["TRANSITION"] and x["orphelins"] == [] and len(x["etapes"]) == 1)
MP_SCRIPTS[16803] = {"name": "103. CORRIGEE · ONLYCHAT", "steps": [pas_mp(91, "un", 0, "77000000"), pas_mp(92, "TRANSITION"), pas_mp(93, "deux", 9, "77000001")]}
x = seul(relire(), nom="103. CORRIGEE · ONLYCHAT")
MP_SCRIPTS[16803]["steps"][0] = pas_mp(94, "un, corrigé", 0, "77000000")       # refaite là-bas sous un autre numéro, texte corrigé
x = seul(relire(), cle=x["cle"])
ok("… ni quand l'étape est refaite là-bas avec un texte corrigé : la ligne est dans l'étape refaite, pas aussi à part",
   [e["message"] for e in x["etapes"]] == ["un, corrigé", "deux"] and x["etapes"][0]["entre"] == ["TRANSITION"] and x["orphelins"] == [])
MP_SCRIPTS[16804] = {"name": "104. DEPLACEE · ONLYCHAT", "steps": [pas_mp(140, "un", 0, "77000000"), pas_mp(141, "T1"), pas_mp(142, "deux", 9, "77000001"), pas_mp(143, "T2")]}
x = seul(relire(), nom="104. DEPLACEE · ONLYCHAT")
x["etapes"][0]["entre"] = ["T1 réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16804]["steps"][2]                               # l'étape « deux » effacée là-bas : T1 et T2 se retrouvent à la fin
x = seul(relire(), cle=x["cle"])
ok("une étape effacée sur MyPuls : la ligne bleue réécrite ici ne revient pas (à la fin) à côté de sa version réécrite",
   [e["message"] for e in x["etapes"]] == ["un"] and x["etapes"][0]["entre"] == ["T1 réécrite ici"] and x["fin"] == ["T2"] and x["orphelins"] == [])
MP_SCRIPTS[16805] = {"name": "105. AJOUTEE · ONLYCHAT", "steps": [pas_mp(150, "un", 0, "77000000"), pas_mp(151, "à bientôt")]}
x = seul(relire(), nom="105. AJOUTEE · ONLYCHAT")
x["fin"] = ["à très vite"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16805]["steps"].append(pas_mp(152, "deux", 9, "77000001"))            # une étape ajoutée à la fin là-bas : « à bientôt » y devient une transition
x = seul(relire(), cle=x["cle"])
ok("… ni quand une étape est ajoutée après elle là-bas",
   [e["entre"] for e in x["etapes"]] == [[], []] and x["fin"] == ["à très vite"] and x["orphelins"] == [])
MP_SCRIPTS[16806] = {"name": "106. SUIT · ONLYCHAT", "steps": [pas_mp(160, "un", 0, "77000000"), pas_mp(161, "à bientôt")]}
x = seul(relire(), nom="106. SUIT · ONLYCHAT")
MP_SCRIPTS[16806]["steps"].append(pas_mp(162, "deux", 9, "77000001"))
x = seul(relire(), cle=x["cle"])
ok("(une ligne pas retouchée ici, elle, change de place avec MyPuls : ni perdue, ni en double)",
   [e["entre"] for e in x["etapes"]] == [["à bientôt"], []] and x["fin"] == [] and x["orphelins"] == [])
MP_SCRIPTS[16807] = {"name": "107. PAREIL · ONLYCHAT", "steps": [pas_mp(74, "un", 0, "77000000"), pas_mp(75, "transition de MyPuls"), pas_mp(76, "deux", 9, "77000001")]}
x = seul(relire(), nom="107. PAREIL · ONLYCHAT")
x["etapes"][0]["entre"] = ["transition réécrite ici"]
x["etapes"][1]["prix"] = 12
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16807]["steps"][0] = pas_mp(77, "un", 0, "77000000")                  # refaite à l'identique là-bas…
MP_SCRIPTS[16807]["steps"][2]["price"] = 12                                      # … et le même prix posé des deux côtés
x = seul(relire(), cle=x["cle"])
ok("… ni quand l'étape refaite à l'identique arrive avec la même retouche des deux côtés",
   x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16818] = {"name": "118. INSEREE · ONLYCHAT", "steps": [pas_mp(210, "un", 0, "77000000"), pas_mp(211, "T1"), pas_mp(212, "deux", 9, "77000001")]}
x = seul(relire(), nom="118. INSEREE · ONLYCHAT")
x["etapes"][0]["entre"] = ["T1 réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16818]["steps"].insert(1, pas_mp(213, "nouvelle", 5, "77000002"))    # une étape glissée là-bas entre « un » et sa transition
x = seul(relire(), cle=x["cle"])
ok("… ni avec la copie d'une étape glissée là-bas juste avant elle",
   [e["message"] for e in x["etapes"]] == ["un", "nouvelle", "deux"] and [e["entre"] for e in x["etapes"]] == [["T1 réécrite ici"], [], []] and x["orphelins"] == [])
MP_SCRIPTS[16812] = {"name": "112. DEUX FOIS LE MEME · ONLYCHAT", "steps": [pas_mp(120, "un", 0, "77000000"), pas_mp(121, "tu es là ?"), pas_mp(122, "deux", 9, "77000001"),
                                                                             pas_mp(123, "trois", 12, "77000002")]}
x = seul(relire(), nom="112. DEUX FOIS LE MEME · ONLYCHAT")
MP_SCRIPTS[16812]["steps"].insert(3, pas_mp(124, "tu es là ?"))                 # le même texte posé une deuxième fois, après « deux »
x = seul(relire(), cle=x["cle"])
ok("le même texte posé une deuxième fois sur MyPuls arrive aussi : c'est une ligne de plus, pas la même déplacée",
   [e["entre"] for e in x["etapes"]] == [["tu es là ?"], ["tu es là ?"], []] and x["orphelins"] == [])
MP_SCRIPTS[16814] = {"name": "114. RANGEE ICI · ONLYCHAT", "steps": [pas_mp(170, "un", 0, "77000000"), pas_mp(171, "deux", 9, "77000001"), pas_mp(172, "trois", 12, "77000002"),
                                                                      pas_mp(173, "à bientôt")]}
x = seul(relire(), nom="114. RANGEE ICI · ONLYCHAT")
x["fin"], x["etapes"][0]["entre"] = [], ["à bientôt"]                            # rangée ici ailleurs : après « un »
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16814]["steps"].append(pas_mp(174, "quatre", 20, "77000003"))        # là-bas elle devient la transition d'après « trois »
x = seul(relire(), cle=x["cle"])
ok("une ligne que le site a rangée ailleurs reste où il l'a mise quand MyPuls la change de place : pas de deuxième exemplaire",
   [e["entre"] for e in x["etapes"]] == [["à bientôt"], [], [], []] and x["fin"] == [] and x["orphelins"] == [])
# des lignes qui attendaient à part (import retouché ici, relié à MyPuls) : MyPuls en change une de place, elle attend toujours —
# « à replacer ou à retirer », c'est au propriétaire de le dire (retirée ou réécrite ici exprès, elle revenait à côté de sa version réécrite)
trav3 = {**sc._vide("115. W"), "mypuls": "16815", "etapes": [sc._etape("un", 0, ["77000000"]), sc._etape("deux", 9, ["77000001"])], "v": 2, "touche": 1}
trav3["etapes"][0]["avant"] = "travail du site"
d = sc.lire("emma")
d["scripts"][trav3["cle"]], d["importes"] = trav3, sorted(set(d.get("importes") or []) | {"mypuls:16815"})
sc._ecrire("emma", d)
MP_SCRIPTS[16815] = {"name": "115. W · ONLYCHAT", "steps": [pas_mp(17, "un", 0, "77000000"), pas_mp(18, "TRANSITION DE MYPULS"), pas_mp(19, "deux", 9, "77000001"), pas_mp(20, "FIN DE MYPULS")]}
x = seul(relire(), cle=trav3["cle"])
avant_ = list(x["orphelins"])
MP_SCRIPTS[16815]["steps"].append(pas_mp(21, "trois", 5, "77000002"))          # une étape de plus à la fin : « FIN DE MYPULS » y devient une transition
x = seul(relire(), cle=trav3["cle"])
ok("des lignes qui attendaient à part y restent, une seule fois, quand MyPuls en change une de place : ni remise en place toute seule, ni en double",
   avant_ == ["TRANSITION DE MYPULS", "FIN DE MYPULS"] and x["orphelins"] == ["TRANSITION DE MYPULS", "FIN DE MYPULS"] and [e["message"] for e in x["etapes"]] == ["un", "deux", "trois"]
   and [e["entre"] for e in x["etapes"]] == [[], [], []] and x["fin"] == [] and x["etapes"][0]["avant"] == "travail du site")

# « Garder celle de YouLab » : une ligne déjà connue que MyPuls a seulement changée de place, ou dont l'étape a changé de numéro, n'est pas « neuve »
MP_SCRIPTS[16808] = {"name": "108. FIN · ONLYCHAT", "steps": [pas_mp(95, "un", 0, "77000000"), pas_mp(96, "à bientôt")]}
x = seul(relire(), nom="108. FIN · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16808]["steps"].append(pas_mp(97, "deux", 9, "77000001"))            # une étape ajoutée à la fin là-bas : « à bientôt » y devient une transition
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site quand MyPuls a changé de place une ligne déjà connue : elle n'est pas doublée (à la fin et dans l'étape)",
   x["fin"] == ["à bientôt"] and x["etapes"][0]["entre"] == [] and x["orphelins"] == [] and x["mp"]["etat"] == "different")
MP_SCRIPTS[16809] = {"name": "109. REFAITE · ONLYCHAT", "steps": [pas_mp(64, "un", 0, "77000000"), pas_mp(65, "transition de MyPuls"), pas_mp(66, "deux", 9, "77000001")]}
x = seul(relire(), nom="109. REFAITE · ONLYCHAT")
x["etapes"][0]["entre"] = ["transition réécrite ici"]
x["etapes"][1]["message"] = "deux, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16809]["steps"][0] = pas_mp(67, "un", 0, "77000000")                  # effacée puis refaite à l'identique là-bas : un autre numéro
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site quand une étape a été refaite à l'identique là-bas : sa ligne bleue, réécrite ici, ne revient pas dans « Messages à replacer »",
   x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["orphelins"] == [])
MP_SCRIPTS[16809]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("… ni dans son étape quand MyPuls est pris au choix suivant",
   x["etapes"][0]["entre"] == ["transition réécrite ici"] and x["orphelins"] == [] and x["etapes"][1]["prix"] == 12 and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16813] = {"name": "113. ENCORE LE MEME · ONLYCHAT", "steps": [pas_mp(130, "un", 0, "77000000"), pas_mp(131, "tu es là ?"), pas_mp(132, "deux", 9, "77000001"),
                                                                          pas_mp(133, "trois", 12, "77000002")]}
x = seul(relire(), nom="113. ENCORE LE MEME · ONLYCHAT")
x["etapes"][2]["message"] = "trois, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16813]["steps"].insert(3, pas_mp(134, "tu es là ?"))                 # le même texte posé une deuxième fois, après « deux »
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : le même texte posé une deuxième fois sur MyPuls arrive quand même, à son étape",
   [e["entre"] for e in x["etapes"]] == [["tu es là ?"], ["tu es là ?"], []] and x["etapes"][2]["message"] == "trois, version du site" and x["orphelins"] == [])
MP_SCRIPTS[16819] = {"name": "119. FIN GARDEE · ONLYCHAT", "steps": [pas_mp(200, "un", 0, "77000000"), pas_mp(201, "T"), pas_mp(202, "deux", 9, "77000001")]}
x = seul(relire(), nom="119. FIN GARDEE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16819]["steps"][2]                               # l'étape « deux » effacée là-bas : la transition s'y retrouve à la fin
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site quand la transition est passée à la fin là-bas : elle n'est pas doublée (dans l'étape et à la fin)",
   len(x["etapes"]) == 2 and x["etapes"][0]["entre"] == ["T"] and x["fin"] == [] and x["orphelins"] == [])

# le titre : retiré puis remis sur MyPuls, une copie retouchée ici revient à l'écran elle aussi
MP_SCRIPTS[16810] = {"name": "110. MARQUE · ONLYCHAT", "steps": [pas_mp(180, "un", 0, "77000000")]}
x = seul(relire(), nom="110. MARQUE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16810]["name"] = "110. MARQUE"
x = seul(relire(), cle=x["cle"])
avant_ = (x["nom"], x["marque"])
MP_SCRIPTS[16810]["name"] = "110. MARQUE · ONLYCHAT"
x = seul(relire(), cle=x["cle"])
ok("ONLYCHAT remis dans le titre sur MyPuls : la copie retouchée ici reprend son titre et revient à l'écran, sans choix à faire (seul le titre a changé là-bas)",
   avant_ == ("110. MARQUE", False) and x["nom"] == "110. MARQUE · ONLYCHAT" and x["marque"] is True and x["mp"]["etat"] == "different"
   and "choix_mp" not in x and x["etapes"][0]["message"] == "un, version du site")
MP_SCRIPTS[16810]["name"] = "110. MARQUE"
relire()
MP_SCRIPTS[16810]["name"] = "110. MARQUE · ONLYCHAT"
MP_SCRIPTS[16810]["steps"][0]["price"] = 5                                        # cette fois une étape a changé aussi là-bas
x = seul(relire(), cle=x["cle"])
ok("… si une étape a changé là-bas en même temps, le choix ne porte que sur elle : le titre est déjà celui de MyPuls",
   x["nom"] == "110. MARQUE · ONLYCHAT" and x["mp"]["etat"] == "conflit" and [(z["ou"], z["quoi"]) for z in x["choix_mp"]] == [(1, "message"), (1, "prix")])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(relire(), cle=x["cle"])
ok("… et garder le site ne le sort pas de l'écran", x["nom"] == "110. MARQUE · ONLYCHAT" and x["marque"] is True and x["mp"]["etat"] == "different")
MP_SCRIPTS[16820] = {"name": "120. RENOMME · ONLYCHAT", "steps": [pas_mp(220, "un", 0, "77000000")]}
x = seul(relire(), nom="120. RENOMME · ONLYCHAT")
x["nom"], x["etapes"][0]["message"] = "120. MON NOM · ONLYCHAT", "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16820]["name"] = "120. LEUR NOM · ONLYCHAT"
x = seul(relire(), cle=x["cle"])
ok("renommé ici ET là-bas : le nom donné ici n'est pas remplacé sans rien demander, il fait partie du choix",
   x["nom"] == "120. MON NOM · ONLYCHAT" and x["mp"]["etat"] == "conflit" and (0, "nom") in [(z["ou"], z["quoi"]) for z in x["choix_mp"]])
MP_SCRIPTS[16821] = {"name": "121. TITRE · ONLYCHAT", "steps": [pas_mp(230, "un", 0, "77000000")]}
x = seul(relire(), nom="121. TITRE · ONLYCHAT")
n0_ = len(sc.lire("emma")["corbeille"])
MP_SCRIPTS[16821]["name"] = "121. TITRE NEUF · ONLYCHAT"
x = seul(relire(), cle=x["cle"])
cb_ = sc.lire("emma")["corbeille"]
ok("(une copie pas retouchée dont seul le titre change là-bas suit comme avant : sa version d'avant reste à la corbeille du site)",
   x["nom"] == "121. TITRE NEUF · ONLYCHAT" and x["mp"]["etat"] == "pareil" and len(cb_) == n0_ + 1 and cb_[0]["script"]["nom"] == "121. TITRE · ONLYCHAT"
   and cb_[0]["motif"] == "avant de suivre MyPuls")

# un choix posé à la réunion ne reste pas affiché quand le script a été aligné à la main sur MyPuls
a_zero()
F.pose({"name": "111. ALIGNE", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
al = seul(relire(), nom="111. ALIGNE")
al["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=al["cle"], script=al)
MP_SCRIPTS[16811] = {"name": "111. ALIGNE · ONLYCHAT", "steps": [pas_mp(180, "version mypuls", 7, "77000001")]}
x = seul(relire(), nom="111. ALIGNE · ONLYCHAT")
avant_ = (x["cle"] == al["cle"], x["mp"]["etat"], bool(x.get("choix_mp")))
x["etapes"][0].update(message="version mypuls", prix=7, medias=[{"src": "mym", "id": "77000001"}])     # aligné à la main, sans passer par la fenêtre du choix
post("enregistrer", m="emma", cle=x["cle"], script=x)
y = seul(etat(), cle=al["cle"])
ok("un choix posé à la réunion, puis le script aligné à la main sur MyPuls : plus de choix dès l'enregistrement (pas dix minutes de bandeau sans une différence)",
   avant_ == (True, "conflit", True) and y["mp"]["etat"] == "pareil" and "choix_mp" not in y)
x = seul(relire(), cle=al["cle"])
ok("… ni après la relecture de MyPuls : plus de « Changé ici et sur MyPuls » sans aucune différence, et le message bleu reste",
   x["mp"]["etat"] == "pareil" and "choix_mp" not in x and x["debut"] == ["BLEU DU REFLET"])
a_zero()
F.pose({"name": "144. A MOITIE", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
al = seul(relire(), nom="144. A MOITIE")
al["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=al["cle"], script=al)
MP_SCRIPTS[16853] = {"name": "144. A MOITIE · ONLYCHAT", "steps": [pas_mp(773, "version mypuls", 7, "77000001")]}
x = seul(relire(), nom="144. A MOITIE · ONLYCHAT")
x["etapes"][0].update(message="version mypuls", prix=8, medias=[{"src": "mym", "id": "77000001"}])     # aligné à moitié : le prix diffère encore
post("enregistrer", m="emma", cle=x["cle"], script=x)
y = seul(etat(), cle=al["cle"])
x = seul(relire(), cle=al["cle"])
ok("… mais aligné à moitié (le prix diffère encore), le choix reste, avec sa seule différence",
   y["mp"]["etat"] == "conflit" and x["mp"]["etat"] == "conflit" and [(z["ou"], z["quoi"]) for z in x.get("choix_mp") or []] == [(1, "prix")])

# aligné à la main sur la version de MyPuls, puis le travail continue avant la lecture entière suivante (dix minutes au plus)
a_zero()
MP_SCRIPTS[16880] = {"name": "170. ENCORE · ONLYCHAT", "steps": [pas_mp(881, "un", 0, "77000000"), pas_mp(882, "deux", 9, "77000001")]}
x = seul(relire(), nom="170. ENCORE · ONLYCHAT")
x["etapes"][0].update(message="un, version du site", entre=["BLEU D'ICI"])
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16880]["steps"] = [pas_mp(883, "un", 5, "77000000"), pas_mp(884, "BLEU DE MYPULS"), pas_mp(882, "deux", 9, "77000001")]    # refaite là-bas, une ligne bleue en plus
x = seul(relire(), cle=x["cle"])
avant_ = (x["mp"]["etat"], [(z["ou"], z["quoi"]) for z in x.get("choix_mp") or []])
x["etapes"][0].update(message="un", prix=5)                                     # aligné à la main : le choix tombe
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
milieu_ = (x["mp"]["etat"], "choix_mp" in x)
x["etapes"][1]["message"] = "deux, retouché ensuite"                            # … et il continue son travail
post("enregistrer", m="emma", cle=x["cle"], script=x)
v_, n0_ = seul(etat(), cle=x["cle"])["v"], len(sc.lire("emma")["corbeille"])
y = seul(relire(), cle=x["cle"])
z = seul(relire(), cle=x["cle"])
ok("aligné à la main puis retravaillé avant la relecture de MyPuls : le choix ne revient pas (MyPuls n'a pas bougé depuis), le travail reste, "
   "la ligne bleue neuve de MyPuls arrive dans l'étape refaite là-bas",
   avant_ == ("conflit", [(1, "message"), (1, "prix")]) and milieu_ == ("different", False) and y["mp"]["etat"] == "different" and "choix_mp" not in y
   and [e["message"] for e in y["etapes"]] == ["un", "deux, retouché ensuite"] and y["etapes"][0]["entre"] == ["BLEU D'ICI", "BLEU DE MYPULS"] and y["orphelins"] == []
   and y["v"] == v_ + 1 and len(sc.lire("emma")["corbeille"]) == n0_ + 1 and z["v"] == y["v"] and z["mp"]["etat"] == "different")
MP_SCRIPTS[16880]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
ok("… et quand MyPuls change vraiment ensuite, le choix se pose, avec les vraies différences",
   x["mp"]["etat"] == "conflit" and [(z["ou"], z["quoi"]) for z in x.get("choix_mp") or []] == [(2, "message"), (2, "prix")])
MP_SCRIPTS[16881] = {"name": "171. ET ENCORE · ONLYCHAT", "steps": [pas_mp(885, "un", 0, "77000000"), pas_mp(886, "deux", 9, "77000001")]}
x = seul(relire(), nom="171. ET ENCORE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16881]["steps"][0] = pas_mp(887, "un", 5, "77000000")                # l'étape refaite là-bas sous un autre numéro
x = seul(relire(), cle=x["cle"])
avant_ = x["mp"]["etat"]
x["etapes"][0].update(message="un", prix=5, entre=["BLEU D'ICI"])
post("enregistrer", m="emma", cle=x["cle"], script=x)                           # aligné, et rien de plus
MP_SCRIPTS[16881]["steps"][0] = pas_mp(887, "un, corrigé", 6, "77000000")       # MyPuls change encore avant la lecture entière
MP_SCRIPTS[16881]["steps"].append(pas_mp(888, "BLEU DE LA FIN"))
x = seul(relire(), cle=x["cle"])
ok("aligné à la main sans rien de plus, et MyPuls change encore avant la relecture : le site suit, sans nouveau choix, avec les lignes bleues des deux côtés",
   avant_ == "conflit" and x["mp"]["etat"] == "pareil" and "choix_mp" not in x and x["etapes"][0]["message"] == "un, corrigé" and x["etapes"][0]["prix"] == 6
   and x["etapes"][0]["entre"] == ["BLEU D'ICI"] and x["fin"] == ["BLEU DE LA FIN"] and x["orphelins"] == [])
MP_SCRIPTS[16882] = {"name": "172. TITRE · ONLYCHAT", "steps": [pas_mp(889, "un", 0, "77000000"), pas_mp(890, "deux", 9, "77000001")]}
x = seul(relire(), nom="172. TITRE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16882]["steps"][0]["price"] = 5
x = seul(relire(), cle=x["cle"])
x["etapes"][0].update(message="un", prix=5)
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
x["etapes"][1]["message"] = "deux, retouché ensuite"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16882]["name"] = "172. NOUVEAU TITRE · ONLYCHAT"
x = seul(relire(), cle=x["cle"])
ok("… et si seul le titre a changé là-bas entre-temps : il suit, toujours sans choix",
   x["nom"] == "172. NOUVEAU TITRE · ONLYCHAT" and x["mp"]["etat"] == "different" and "choix_mp" not in x and x["etapes"][1]["message"] == "deux, retouché ensuite")
# le choix posé à la réunion : une étape changée puis remise là-bas ne l'efface pas
a_zero()
F.pose({"name": "173. ALLER RETOUR", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
al = seul(relire(), nom="173. ALLER RETOUR")
al["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=al["cle"], script=al)
MP_SCRIPTS[16883] = {"name": "173. ALLER RETOUR · ONLYCHAT", "steps": [pas_mp(891, "version mypuls", 7, "77000001")]}
x = seul(relire(), cle=al["cle"])
avant_ = (bool(x), ((x or {}).get("mp") or {}).get("etat"), bool((x or {}).get("choix_mp")))
MP_SCRIPTS[16883]["steps"][0]["price"] = 9                                      # le prix change là-bas…
milieu_ = [(z["ou"], z["quoi"], z["avant"], z["apres"]) for z in seul(relire(), cle=al["cle"]).get("choix_mp") or []]
MP_SCRIPTS[16883]["steps"][0]["price"] = 7                                      # … puis revient
x = seul(relire(), cle=al["cle"])
ok("choix posé à la réunion, une étape changée puis remise sur MyPuls : le choix reste (personne n'a choisi), sur la version revenue",
   avant_ == (True, "conflit", True) and (1, "prix", 0, 9) in milieu_ and bool(x) and x["mp"]["etat"] == "conflit"
   and (1, "prix", 0, 7) in [(z["ou"], z["quoi"], z["avant"], z["apres"]) for z in x.get("choix_mp") or []]
   and x["etapes"][0]["message"] == "version onlychat" and x["debut"] == ["BLEU DU REFLET"])
MP_SCRIPTS[16883]["steps"][0]["price"] = 9
relire()
MP_SCRIPTS[16883]["steps"][0]["price"] = 7
x = seul(relire(), cle=al["cle"])
milieu_ = x["mp"]["etat"]
post("agir", m="emma", action="garder_mp", cle=al["cle"], val="site")
x = seul(relire(), cle=al["cle"])
ok("… un deuxième aller-retour non plus ; et une fois tranché, il ne revient pas", milieu_ == "conflit" and x["mp"]["etat"] == "different" and "choix_mp" not in x)
# aligné à la main, un script venu d'OnlyChat prend aussi les numéros d'étape de MyPuls : la suite les suit
a_zero()
F.pose({"name": "174. NUMEROS", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
al = seul(relire(), nom="174. NUMEROS")
al["etapes"][0]["entre"] = ["BLEU D'ICI"]
post("enregistrer", m="emma", cle=al["cle"], script=al)
MP_SCRIPTS[16884] = {"name": "174. NUMEROS · ONLYCHAT", "steps": [pas_mp(892, "version mypuls", 7, "77000001")]}
x = seul(relire(), cle=al["cle"])
avant_ = x["mp"]["etat"]
x["etapes"][0].update(message="version mypuls", prix=7, medias=[{"src": "mym", "id": "77000001"}])
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(relire(), cle=al["cle"])
milieu_ = x["mp"]["etat"]
x["etapes"][0]["message"] = "retravaillée ici"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16884]["steps"][0]["text"] = "version mypuls, corrigée"
x = seul(relire(), cle=al["cle"])
post("agir", m="emma", action="garder_mp", cle=al["cle"], val="mypuls")
y = seul(etat(), cle=al["cle"])
ok("un script venu d'OnlyChat aligné à la main sur MyPuls : ses étapes prennent les numéros de MyPuls, et plus tard « Prendre celle de MyPuls » garde ses lignes bleues dans leur étape",
   avant_ == "conflit" and milieu_ == "pareil" and x["mp"]["etat"] == "conflit" and y["etapes"][0]["message"] == "version mypuls, corrigée"
   and y["etapes"][0]["entre"] == ["BLEU D'ICI"] and y["orphelins"] == [] and y["mp"]["etat"] == "pareil")

# --- cinquième relecture, zone « envoi » : la réponse d'update_script perdue, puis un nouvel « Envoyer »
a_zero()
o = F.pose({"name": "116. PERDUE", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="116. PERDUE")
x["etapes"].append({"cle": "", "message": "deux", "avant": "", "prix": 9, "promo": False, "prix_promo": 0, "medias": [{"src": "mym", "id": "77000001"}], "rythme": "normal",
                    "suite": False, "attendre": True, "nego": ["BLEU NEGO"], "entre": ["BLEU ENTRE"], "apres": []})
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
F.panne = ("update_script", "apres")                            # l'écriture passe là-bas, la réponse se perd
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
y = seul(etat(), cle=x["cle"])
avant_ = (s_, len(F.scripts[o["id"]]["steps"]), y["etat"], y["v"] == x["v"], y["etapes"][1]["id"])
F.appels.clear()
s2_, r2 = post("envoyer", m="emma", cle=x["cle"], v=y["v"], essai=True)
z = seul(etat(), cle=x["cle"])
ok("réponse d'update_script perdue : au nouvel « Envoyer », pas de « deux versions » sans rien à choisir — la fiche prend acte de ce qu'OnlyChat porte déjà, "
   "les messages bleus de l'étape neuve restent dans leur étape",
   avant_ == (400, 2, "a_envoyer", True, "") and s2_ == 200 and r2.get("changes") == [] and r2.get("nouveau") is False and "conflit" not in r2
   and z["etat"] == "pareil" and "choix" not in z and z["etapes"][1]["nego"] == ["BLEU NEGO"] and z["etapes"][1]["entre"] == ["BLEU ENTRE"] and z["orphelins"] == []
   and bool(z["etapes"][1]["id"]) and z["etapes"][1]["medias"] == [{"src": "oc", "id": "oc1"}] and z["v"] == y["v"] + 1 and not ecrits())
# une fiche qui porte déjà ce faux choix (posé avant ce correctif) : « Garder celle d'OnlyChat » ne sort pas les messages bleus de leur étape
a_zero()
o = F.pose({"name": "116 BIS. FAUX CHOIX", "steps": [{"message": "un", "price": 0, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="116 BIS. FAUX CHOIX")
x["etapes"].append({"cle": "", "message": "deux", "avant": "", "prix": 9, "promo": False, "prix_promo": 0, "medias": [{"src": "oc", "id": "oc1"}], "rythme": "normal",
                    "suite": False, "attendre": True, "nego": ["BLEU NEGO"], "entre": ["BLEU ENTRE"], "apres": []})
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.pose({"name": "116 BIS. FAUX CHOIX", "steps": [{"id": o["steps"][0]["id"], "message": "un", "price": 0, "mediaIds": ["oc0"]}, {"message": "deux", "price": 900, "mediaIds": ["oc1"]}]}, o)
d = sc.lire("emma")
d["scripts"][x["cle"]]["conflit"] = sc.oc.script(copy.deepcopy(F.f_get_script({"scriptId": o["id"]})["script"]), "mym")
sc._ecrire("emma", d)
y = seul(etat(), cle=x["cle"])
s_, r = post("agir", m="emma", action="garder", cle=x["cle"], val="onlychat")
z = seul(etat(), cle=x["cle"])
ok("un choix sans différence déjà posé : « Garder celle d'OnlyChat » laisse les messages bleus de l'étape neuve dans leur étape",
   y["etat"] == "conflit" and s_ == 200 and z["etat"] == "pareil" and z["etapes"][1]["nego"] == ["BLEU NEGO"] and z["etapes"][1]["entre"] == ["BLEU ENTRE"]
   and z["orphelins"] == [] and bool(z["etapes"][1]["id"]))
# un essai (« ce qui part ») pendant l'envoi du même script encore en route
a_zero()
o = F.pose({"name": "117. EN ROUTE", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="117. EN ROUTE")
x["etapes"][0]["prix"] = 9
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
_gs, route_ = F.f_get_script, []


def get_pendant_l_envoi(a):
    route_.append(1)
    if len(route_) == 2:                  # la relecture de fin de l'envoi : update_script est passé, la fiche n'est pas encore écrite
        try:
            route_.append(("rendu", sc.envoyer("emma", x["cle"], x["v"], True)))
        except sc.Refus as ex:
            route_.append(("refus", str(ex)))
    return _gs(a)


F.f_get_script = get_pendant_l_envoi
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
del F.f_get_script
y = seul(etat(), cle=x["cle"])
essai_ = [z for z in route_ if isinstance(z, tuple)]
ok("un essai pendant l'envoi du même script encore en route : refusé (« déjà en cours »), ni « deux versions » ni fiche écrite à la place de l'envoi",
   s_ == 200 and bool(r.get("envoye")) and len(essai_) == 1 and essai_[0][0] == "refus" and "déjà en cours" in essai_[0][1] and y["etat"] == "pareil" and "choix" not in y
   and y["v"] == x["v"] + 1 and F.scripts[o["id"]]["steps"][0]["price"] == 900 and not sc._ENVOIS)
# une retouche enregistrée ici pendant que l'envoi est en route : ce qui revient d'OnlyChat ne l'écrase pas
a_zero()
o = F.pose({"name": "125. RETOUCHE EN ROUTE", "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]})
x = seul(relire(), nom="125. RETOUCHE EN ROUTE")
x["etapes"][0]["message"] = "un, envoyé"
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
_gs, route_ = F.f_get_script, []


def get_et_retouche(a):
    route_.append(1)
    if len(route_) == 2:                  # la relecture de fin de l'envoi : la personne enregistre une retouche à ce moment-là
        z = copy.deepcopy(x)
        z["etapes"][0]["message"] = "un, retouché pendant l'envoi"
        try:
            sc.enregistrer("emma", x["cle"], z)
            route_.append("enregistré")
        except sc.Refus as ex:
            route_.append(str(ex))
    return _gs(a)


F.f_get_script = get_et_retouche
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
del F.f_get_script
y = seul(etat(), cle=x["cle"])
ok("une retouche enregistrée pendant l'envoi : elle reste (ce qui revient d'OnlyChat ne l'écrase pas), et le script est de nouveau « à envoyer »",
   s_ == 200 and bool(r.get("envoye")) and route_[-1] == "enregistré" and y["etapes"][0]["message"] == "un, retouché pendant l'envoi"
   and y["etat"] == "a_envoyer" and F.scripts[o["id"]]["steps"][0]["message"] == "un, envoyé" and not sc._ENVOIS)
# le bouton « Importer le dossier » : pas quand le dossier du script est déjà trouvé sur OnlyChat et que le média sans jumeau vient d'ailleurs
a_zero()
s_, r = post("ajouter", m="emma", vault="900")
x = seul(etat(), cle=r["cle"])
x["etapes"] = [{"message": "a", "prix": 0, "medias": [{"src": "mym", "id": "77000000"}, {"src": "mym", "id": "9990"}], "apres": []}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
F.appels.clear()
r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=True)[1]
ok("média d'un autre dossier, celui du script déjà trouvé sur OnlyChat : la raison est dite, sans le bouton « Importer le dossier » (il redemandait le dossier déjà importé)",
   r.get("manquent") == 1 and r.get("dossier") == "900" and "aucun dossier" in (r.get("pourquoi") or [""])[0] and r.get("importer") is False
   and "900" in sc.lire("emma")["apparies"] and sc.lire("emma")["paires"].get("77000000") == "oc0" and not ecrits())
d = sc.lire("emma")
d["scripts"][x["cle"]]["vault"] = "555"                         # un dossier tout neuf, que la liste du vault (gardée 10 min) ne montre pas encore
d["scripts"][x["cle"]]["etapes"][0]["medias"] = [{"src": "mym", "id": "9990"}]
sc._ecrire("emma", d)
r = post("envoyer", m="emma", cle=x["cle"], v=seul(etat(), cle=x["cle"])["v"], essai=True)[1]
ok("… le bouton reste offert pour un dossier que le site n'a jamais vu sur OnlyChat",
   r.get("manquent") == 1 and r.get("dossier") == "555" and r.get("importer") is True and not ecrits())

# --- cinquième relecture, la critique des tests : ce qu'aucun test ne tenait encore
a_zero()
# un relevé d'avant « par_ici », paires faites et PAS de refus (tous les relevés en ligne au moment du déploiement)
MP_DOSSIERS["970"] = ("101. ANCIEN RELEVE", [("9700", "", 0), ("9701", "", 1)])
F.medias["d70"] = [F.fiche(f"oc_a70_{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "d70", "name": "101. ANCIEN RELEVE", "mediaCount": 2, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9700"], ["101. ANCIEN RELEVE"])
d_ = sc.lire("emma")
d_["apparies"]["970"].pop("par_ici")                    # comme noté avant le 31/12/2026
sc._ecrire("emma", d_)
MP_DOSSIERS["970"][1].append(("9702", "", 0, "2026-12-23"))
F.medias["d70"] = [F.fiche(f"oc_b70_{i}", i, 3, jour="2026-12-25") for i in range(3)]      # tout effacé puis réimporté d'un coup là-bas
next(f for f in F.dossiers_medias if f["id"] == "d70")["mediaCount"] = 3
sc._CACHE.clear()
r = sc._apparier(m_, ["9702"], ["101. ANCIEN RELEVE"])
p_ = sc.lire("emma")["paires"]
ok("relevé d'avant « par_ici » (paires faites, pas de refus) : le dossier réimporté en entier est refait quand même",
   r == [] and [p_.get(f"970{i}") for i in range(3)] == [f"oc_b70_{i}" for i in range(3)])
# réimporté en entier alors que deux photos y étaient restées sans jumeau (déposées à la même seconde)
MP_DOSSIERS["971"] = ("102. REFAIT FLOUS", [("9710", "", 0), ("9711", "", 7), ("9712", "", 7), ("9713", "00:09", 9)])
F.medias["d71"] = [F.fiche(f"oc_aa{i}", i, 4, 9 if i == 3 else None) for i in range(4)]
F.dossiers_medias.append({"id": "d71", "name": "102. REFAIT FLOUS", "mediaCount": 4, "fromMym": True})
sc._CACHE.clear()
sc._apparier(m_, ["9710"], ["102. REFAIT FLOUS"])
v0_ = dict(sc.lire("emma")["apparies"]["971"])
MP_DOSSIERS["971"][1].append(("9714", "", 0, "2026-12-23"))
F.medias["d71"] = [F.fiche(f"oc_bb{i}", i, 5, 9 if i == 3 else None, jour="2026-12-25") for i in range(5)]     # tout effacé puis réimporté d'un coup
next(f for f in F.dossiers_medias if f["id"] == "d71")["mediaCount"] = 5
sc._CACHE.clear()
r = sc._apparier(m_, ["9714"], ["102. REFAIT FLOUS"])
p_, v_ = sc.lire("emma")["paires"], sc.lire("emma")["apparies"]["971"]
ok("réimporté en entier alors que deux photos y étaient restées sans jumeau : refait quand même, et les sans-jumeau repartent des nouvelles fiches",
   v0_["flous"] == ["9711", "9712"] and v0_["flous_oc"] == ["oc_aa1", "oc_aa2"]
   and r == [] and [p_.get(f"971{i}") for i in range(5)] == ["oc_bb0", None, None, "oc_bb3", "oc_bb4"]
   and v_["flous"] == ["9711", "9712"] and v_["flous_oc"] == ["oc_bb1", "oc_bb2"] and not v_["refus"])
# un dossier du vault vide, refusé : noté avec ses numéros (aucun), pas relu chez MyPuls à chaque passage
MP_DOSSIERS["972"] = ("103. VIDE", [])
F.medias["d72"] = [F.fiche("oc_vide0", 0, 1)]
F.dossiers_medias.append({"id": "d72", "name": "103. VIDE", "mediaCount": 1, "fromMym": True})
sc._CACHE.clear()
r = sc._apparier(m_, ["9720"], ["103. VIDE"])
MP_APPELS.clear()
sc._apparier(m_, ["9720"], ["103. VIDE"])
ok("dossier du vault vide, refusé : noté avec ses numéros (aucun), il n'est pas relu à chaque passage",
   len(r) == 1 and "0 dans le vault, 1 sur OnlyChat" in r[0] and sc.lire("emma")["apparies"]["972"].get("ids") == []
   and not [1 for n, a in MP_APPELS if n == "list_media" and a.get("collection_id") == "972"])
# « Garder celle de YouLab » : la ligne neuve d'une étape qui n'existe plus ici, et celle du début
a_zero()
MP_SCRIPTS[16830] = {"name": "122. EFFACEE ICI · ONLYCHAT", "steps": [pas_mp(700, "un", 0, "77000000"), pas_mp(701, "deux", 9, "77000001")]}
x = seul(relire(), nom="122. EFFACEE ICI · ONLYCHAT")
x["etapes"] = x["etapes"][1:]                                   # la première étape effacée ici
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16830]["steps"] = [pas_mp(702, "INTRO NEUVE"), pas_mp(700, "un", 0, "77000000"), pas_mp(703, "TRANSITION NEUVE"), pas_mp(701, "deux", 9, "77000001")]
x = seul(relire(), cle=x["cle"])
avant_ = x["mp"]["etat"]
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : la ligne neuve d'une étape effacée ici attend à part, celle du début arrive au début (aucune ne se perd)",
   avant_ == "conflit" and [e["message"] for e in x["etapes"]] == ["deux"] and x["debut"] == ["INTRO NEUVE"] and x["orphelins"] == ["TRANSITION NEUVE"])
# MyPuls revient à la version connue : le choix posé pour sa version d'un moment s'efface
MP_SCRIPTS[16831] = {"name": "123. ALLER RETOUR · ONLYCHAT", "steps": [pas_mp(704, "un", 0, "77000000")]}
x = seul(relire(), nom="123. ALLER RETOUR · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16831]["steps"] = [pas_mp(704, "un, version mypuls", 0, "77000000")]
x = seul(relire(), cle=x["cle"])
avant_ = x["mp"]["etat"]
MP_SCRIPTS[16831]["steps"] = [pas_mp(704, "un", 0, "77000000")]            # remis comme avant sur MyPuls
x = seul(relire(), cle=x["cle"])
ok("MyPuls revenu à la version connue : le choix posé pour sa version d'un moment s'efface, le travail d'ici reste",
   avant_ == "conflit" and x["mp"]["etat"] == "different" and not x.get("choix_mp") and x["etapes"][0]["message"] == "un, version du site")

# une étape refaite à l'identique là-bas sous un autre numéro, et sa ligne bleue corrigée là-bas du même coup
MP_SCRIPTS[16832] = {"name": "124. REFAITE ET CORRIGEE · ONLYCHAT", "steps": [pas_mp(710, "un", 0, "77000000"), pas_mp(711, "transition de MyPuls"), pas_mp(712, "deux", 9, "77000001")]}
x = seul(relire(), nom="124. REFAITE ET CORRIGEE · ONLYCHAT")
avant_ = x["etapes"][0]["entre"]
MP_SCRIPTS[16832]["steps"][:2] = [pas_mp(713, "un", 0, "77000000"), pas_mp(714, "transition corrigée là-bas")]
x = seul(relire(), cle=x["cle"])
ok("une étape refaite à l'identique sur MyPuls sous un autre numéro, sa ligne bleue corrigée là-bas du même coup : l'ancienne part, la nouvelle arrive (pas les deux côte à côte)",
   avant_ == ["transition de MyPuls"] and x["etapes"][0]["entre"] == ["transition corrigée là-bas"] and x["etapes"][0]["mp_id"] == "713"
   and x["orphelins"] == [] and x["mp"]["etat"] == "pareil")
# la copie reliée jamais comparée, troisième raison : deux dossiers du vault portent le nom de son dossier
a_zero()
MP_DOSSIERS["973"] = ("104. DOUBLON", [("9730", "", 0), ("9731", "", 1)])
MP_DOSSIERS["974"] = ("104. DOUBLON", [("9740", "", 0)])
F.medias["dDB"] = [F.fiche(f"oc_db{i}", i, 2) for i in range(2)]
F.dossiers_medias.append({"id": "dDB", "name": "104. DOUBLON", "mediaCount": 2, "fromMym": True})
MP_SCRIPTS[16833] = {"name": "104. DOUBLON · ONLYCHAT", "steps": [pas_mp(715, "coucou", 0, "9730", "9731")]}
F.pose({"name": "104. DOUBLON", "steps": [{"message": "coucou", "price": 0, "mediaIds": ["oc_db0", "oc_db1"]}]})
sc._CACHE.clear()
x = seul(relire(), nom="104. DOUBLON · ONLYCHAT")
ok("copie reliée jamais comparée, deux dossiers du vault du même nom : dit aussi, une seule fois",
   bool(x) and x["etat"] == "conflit" and [q for q in x.get("pourquoi") or [] if "104. DOUBLON" in q and "plusieurs dossiers" in q] == ["« 104. DOUBLON » : plusieurs dossiers portent ce nom, le site ne choisit pas"])

# --- les lignes bleues comptées exemplaire par exemplaire (de vrais scripts portent deux fois le même message au même endroit),
# --- l'étape qui revient avec ses lignes, le message qui attend à part
a_zero()
MP_SCRIPTS[16834] = {"name": "125. DEUX PAREILS · ONLYCHAT", "steps": [pas_mp(716, "un", 0, "77000000"), pas_mp(717, "tu es là ?"), pas_mp(718, "tu es là ?"),
                                                                        pas_mp(719, "deux", 9, "77000001")]}
x = seul(relire(), nom="125. DEUX PAREILS · ONLYCHAT")
avant_ = list(x["etapes"][0]["entre"])
x["etapes"][0]["entre"] = ["tu es là ? (réécrit ici)", "tu es là ?"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16834]["steps"].insert(1, pas_mp(720, "nouvelle", 5, "77000002"))    # une étape glissée là-bas entre « un » et ses deux lignes
x = seul(relire(), cle=x["cle"])
ok("le même message deux fois au même endroit, l'un réécrit ici, les deux changés de place là-bas : l'autre suit, pas de troisième ligne",
   avant_ == ["tu es là ?", "tu es là ?"] and [e["message"] for e in x["etapes"]] == ["un", "nouvelle", "deux"]
   and [e["entre"] for e in x["etapes"]] == [["tu es là ? (réécrit ici)"], ["tu es là ?"], []] and x["orphelins"] == [])
MP_SCRIPTS[16835] = {"name": "126. UN DE PLUS · ONLYCHAT", "steps": [pas_mp(721, "un", 0, "77000000"), pas_mp(722, "tu es là ?"), pas_mp(723, "deux", 9, "77000001")]}
x = seul(relire(), nom="126. UN DE PLUS · ONLYCHAT")
MP_SCRIPTS[16835]["steps"].insert(2, pas_mp(724, "tu es là ?"))                 # le même message une deuxième fois, au même endroit
x = seul(relire(), cle=x["cle"])
ok("le même message ajouté une deuxième fois au même endroit sur MyPuls arrive : une ligne de plus",
   x["etapes"][0]["entre"] == ["tu es là ?", "tu es là ?"] and x["orphelins"] == [])
del MP_SCRIPTS[16835]["steps"][2]                                               # … puis l'un des deux retiré là-bas
x = seul(relire(), cle=x["cle"])
ok("… et l'un des deux retiré là-bas part d'ici aussi : un seul, pas les deux", x["etapes"][0]["entre"] == ["tu es là ?"] and x["orphelins"] == [])
MP_SCRIPTS[16836] = {"name": "127. FIN PAREILLE · ONLYCHAT", "steps": [pas_mp(725, "un", 0, "77000000"), pas_mp(726, "à tout de suite"), pas_mp(727, "deux", 9, "77000001"),
                                                                        pas_mp(728, "à tout de suite")]}
x = seul(relire(), nom="127. FIN PAREILLE · ONLYCHAT")
avant_ = (x["etapes"][0]["entre"], x["fin"])
x["fin"] = ["à tout de suite (réécrit ici)"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16836]["steps"][2]                                               # l'étape « deux » effacée là-bas : les deux lignes s'y retrouvent à la fin
x = seul(relire(), cle=x["cle"])
ok("le même message après une étape et à la fin, celui de la fin réécrit ici, l'étape effacée là-bas : l'autre exemplaire descend à la fin, il ne se perd pas",
   avant_ == (["à tout de suite"], ["à tout de suite"]) and [e["message"] for e in x["etapes"]] == ["un"] and x["etapes"][0]["entre"] == []
   and x["fin"] == ["à tout de suite (réécrit ici)", "à tout de suite"] and x["orphelins"] == [])
MP_SCRIPTS[16841] = {"name": "132. REDITE ICI · ONLYCHAT", "steps": [pas_mp(743, "un", 0, "77000000"), pas_mp(744, "tu en veux encore ?"), pas_mp(745, "deux", 9, "77000001"),
                                                                      pas_mp(746, "trois", 5, "77000002")]}
x = seul(relire(), nom="132. REDITE ICI · ONLYCHAT")
x["etapes"][0]["entre"] = ["tu en veux encore ? (ici)"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16841]["steps"].insert(3, pas_mp(747, "tu en veux encore ?"))        # la même phrase, posée une fois de plus là-bas, après « deux »
x = seul(relire(), cle=x["cle"])
ok("une phrase réécrite ici, que MyPuls pose une fois de plus ailleurs : l'exemplaire neuf arrive, la réécrite reste",
   [e["entre"] for e in x["etapes"]] == [["tu en veux encore ? (ici)"], ["tu en veux encore ?"], []] and x["orphelins"] == [])
# l'étape effacée ici, puis MyPuls repris : elle revient avec ses lignes (l'éditeur retire une étape AVEC ses lignes bleues)
MP_SCRIPTS[16837] = {"name": "128. OTEE ICI · ONLYCHAT", "steps": [pas_mp(729, "un", 0, "77000000"), pas_mp(730, "SA TRANSITION"), pas_mp(731, "deux", 9, "77000001")]}
x = seul(relire(), nom="128. OTEE ICI · ONLYCHAT")
x["etapes"] = x["etapes"][1:]                                                   # comme le fait l'éditeur : la ligne bleue part avec l'étape
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16837]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
avant_ = (x["mp"]["etat"], len(x["etapes"]), x["orphelins"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("une étape effacée ici avec sa ligne bleue, puis MyPuls repris : elle revient avec sa ligne, pas nue",
   avant_ == ("conflit", 1, []) and [e["message"] for e in x["etapes"]] == ["un", "deux"] and [e["entre"] for e in x["etapes"]] == [["SA TRANSITION"], []]
   and x["orphelins"] == [] and x["etapes"][1]["prix"] == 12 and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16838] = {"name": "129. RANGEE PUIS OTEE · ONLYCHAT", "steps": [pas_mp(732, "un", 0, "77000000"), pas_mp(733, "SA TRANSITION"), pas_mp(734, "deux", 9, "77000001")]}
x = seul(relire(), nom="129. RANGEE PUIS OTEE · ONLYCHAT")
x["debut"], x["etapes"] = ["SA TRANSITION"], x["etapes"][1:]                    # la ligne rangée au début ici, puis l'étape effacée
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16838]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("… mais la ligne que le site avait rangée ailleurs avant d'effacer l'étape reste où il l'a mise : pas de deuxième exemplaire",
   [e["message"] for e in x["etapes"]] == ["un", "deux"] and x["debut"] == ["SA TRANSITION"] and [e["entre"] for e in x["etapes"]] == [[], []] and x["orphelins"] == [])
MP_SCRIPTS[16839] = {"name": "130. REVENUE ET NEUVE · ONLYCHAT", "steps": [pas_mp(735, "un", 0, "77000000"), pas_mp(736, "tu es là ?"), pas_mp(737, "deux", 9, "77000001"),
                                                                            pas_mp(738, "trois", 12, "77000002")]}
x = seul(relire(), nom="130. REVENUE ET NEUVE · ONLYCHAT")
x["debut"], x["etapes"] = ["tu es là ?"], x["etapes"][1:]                       # sa ligne rangée au début, puis l'étape « un » effacée ici
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16839]["steps"].insert(3, pas_mp(739, "tu es là ?"))                 # le même message posé une fois de plus là-bas, après « deux »
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("l'étape qui revient ne prend pas l'exemplaire neuf posé ailleurs là-bas : celui-là arrive à sa place, celui du site reste où il était",
   [e["message"] for e in x["etapes"]] == ["un", "deux", "trois"] and x["debut"] == ["tu es là ?"] and [e["entre"] for e in x["etapes"]] == [[], ["tu es là ?"], []]
   and x["orphelins"] == [])
# ce qui attend à part
MP_SCRIPTS[16840] = {"name": "131. ATTEND · ONLYCHAT", "steps": [pas_mp(740, "un", 0, "77000000"), pas_mp(741, "tu es là ?"), pas_mp(742, "deux", 9, "77000001")]}
x = seul(relire(), nom="131. ATTEND · ONLYCHAT")
x["orphelins"] = ["tu es là ?"]                                                 # le même message attend aussi à part
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16840]["steps"][2]["price"] = 12
x = seul(relire(), cle=x["cle"])
ok("un message qui attend à part ne part pas sans un mot parce que le même texte est posé ailleurs dans le script",
   x["etapes"][1]["prix"] == 12 and x["etapes"][0]["entre"] == ["tu es là ?"] and x["orphelins"] == ["tu es là ?"])
MP_SCRIPTS[16842] = {"name": "133. SANS LA CLE · ONLYCHAT", "steps": [pas_mp(748, "un", 0, "77000000"), pas_mp(749, "T"), pas_mp(750, "deux", 9, "77000001")]}
x = seul(relire(), nom="133. SANS LA CLE · ONLYCHAT")
d = sc.lire("emma")
del d["scripts"][x["cle"]]["orphelins"]                                         # une vieille fiche n'a pas la clé
sc._ecrire("emma", d)
MP_SCRIPTS[16842]["steps"][0] = pas_mp(751, "un", 0, "77000000")                 # refaite à l'identique là-bas : rien de visible ne change ici
nb_ = len(sc.lire("emma")["corbeille"])
y = seul(relire(), cle=x["cle"])
ok("vieille fiche sans « orphelins », étape refaite à l'identique là-bas : ni corbeille ni version en plus pour rien",
   "orphelins" not in d["scripts"][x["cle"]] and y["etapes"][0]["mp_id"] == "751" and len(sc.lire("emma")["corbeille"]) == nb_ and y["v"] == x["v"]
   and y["mp"]["etat"] == "pareil")
# « Garder celle de YouLab », compté aussi
MP_SCRIPTS[16843] = {"name": "134. GARDER LE MEME · ONLYCHAT", "steps": [pas_mp(752, "un", 0, "77000000"), pas_mp(753, "tu es là ?"), pas_mp(754, "deux", 9, "77000001")]}
x = seul(relire(), nom="134. GARDER LE MEME · ONLYCHAT")
x["etapes"][1]["message"] = "deux, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16843]["steps"].insert(2, pas_mp(755, "tu es là ?"))                 # le même message une deuxième fois, au même endroit
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : le même message ajouté une deuxième fois au même endroit sur MyPuls arrive quand même, une seule fois",
   x["etapes"][0]["entre"] == ["tu es là ?", "tu es là ?"] and x["etapes"][1]["message"] == "deux, version du site" and x["orphelins"] == [])
MP_SCRIPTS[16844] = {"name": "135. DEUX SANS PLACE · ONLYCHAT", "steps": [pas_mp(756, "un", 0, "77000000"), pas_mp(757, "deux", 9, "77000001")]}
x = seul(relire(), nom="135. DEUX SANS PLACE · ONLYCHAT")
x["etapes"] = x["etapes"][1:]                                                   # la première étape effacée ici
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16844]["steps"] = [pas_mp(756, "un", 0, "77000000"), pas_mp(758, "tu es là ?"), pas_mp(759, "tu es là ?"), pas_mp(757, "deux", 9, "77000001")]
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : deux lignes neuves pareilles, à une étape effacée ici, attendent à part toutes les deux",
   [e["message"] for e in x["etapes"]] == ["deux"] and x["orphelins"] == ["tu es là ?", "tu es là ?"])
MP_SCRIPTS[16860] = {"name": "151. NEUVE SANS PLACE · ONLYCHAT", "steps": [pas_mp(801, "un", 0, "77000000"), pas_mp(802, "deux", 9, "77000001"), pas_mp(803, "tu es là ?")]}
x = seul(relire(), nom="151. NEUVE SANS PLACE · ONLYCHAT")
avant_ = x["fin"]
x["etapes"] = x["etapes"][1:]                                                   # la première étape effacée ici ; le site garde « tu es là ? » à la fin
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16860]["steps"].insert(1, pas_mp(804, "tu es là ?"))                 # le même message posé une fois de plus là-bas, après l'étape effacée ici
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : une ligne neuve à une étape effacée ici attend à part, même si le site porte déjà le même message ailleurs (elle n'est pas écartée en silence)",
   avant_ == ["tu es là ?"] and [e["message"] for e in x["etapes"]] == ["deux"] and x["fin"] == ["tu es là ?"] and x["orphelins"] == ["tu es là ?"])
trav5 = {**sc._vide("152. W3"), "mypuls": "16861", "etapes": [sc._etape("un", 0, ["77000000"]), sc._etape("deux", 9, ["77000001"])], "orphelins": ["tu es là ?"], "v": 2, "touche": 1}
d = sc.lire("emma")
d["scripts"][trav5["cle"]], d["importes"] = trav5, sorted(set(d.get("importes") or []) | {"mypuls:16861"})
sc._ecrire("emma", d)
MP_SCRIPTS[16861] = {"name": "152. W3 · ONLYCHAT", "steps": [pas_mp(805, "un", 0, "77000000"), pas_mp(806, "tu es là ?"), pas_mp(807, "deux", 9, "77000001")]}
x = seul(relire(), cle=trav5["cle"])
ok("import retouché ici où le message attend déjà à part, relié à MyPuls qui le porte une fois : il n'attend pas une deuxième fois",
   bool(x) and x["nom"] == "152. W3 · ONLYCHAT" and x["etapes"][0]["entre"] == [] and x["orphelins"] == ["tu es là ?"])
trav4 = {**sc._vide("136. W2"), "mypuls": "16845", "etapes": [sc._etape("un", 0, ["77000000"], ["tu es là ?"]), sc._etape("deux", 9, ["77000001"])], "v": 2, "touche": 1}
d = sc.lire("emma")
d["scripts"][trav4["cle"]], d["importes"] = trav4, sorted(set(d.get("importes") or []) | {"mypuls:16845"})
sc._ecrire("emma", d)
MP_SCRIPTS[16845] = {"name": "136. W2 · ONLYCHAT", "steps": [pas_mp(760, "un", 0, "77000000"), pas_mp(761, "tu es là ?"), pas_mp(762, "tu es là ?"), pas_mp(763, "deux", 9, "77000001")]}
x = seul(relire(), cle=trav4["cle"])
ok("import retouché ici, relié à MyPuls qui porte le même message deux fois quand le site l'a une : un exemplaire attend à part (ni zéro, ni deux)",
   bool(x) and x["nom"] == "136. W2 · ONLYCHAT" and x["etapes"][0]["entre"] == ["tu es là ?"] and x["orphelins"] == ["tu es là ?"])

# les comptes : un exemplaire neuf, ôté ou revenu ne sert qu'une fois
MP_SCRIPTS[16854] = {"name": "145. DEJA ECRITE ICI · ONLYCHAT", "steps": [pas_mp(774, "un", 0, "77000000"), pas_mp(775, "deux", 9, "77000001")]}
x = seul(relire(), nom="145. DEJA ECRITE ICI · ONLYCHAT")
x["etapes"][0]["entre"] = ["tu es là ?"]                                        # écrite ici d'abord
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16854]["steps"].insert(1, pas_mp(776, "tu es là ?"))                 # puis la même, au même endroit, sur MyPuls
x = seul(relire(), cle=x["cle"])
ok("une ligne écrite ici d'abord, puis la même au même endroit sur MyPuls : c'est celle-là, pas une deuxième",
   x["etapes"][0]["entre"] == ["tu es là ?"] and x["orphelins"] == [] and x["mp"]["etat"] == "pareil")
MP_SCRIPTS[16855] = {"name": "146. CREDIT · ONLYCHAT", "steps": [pas_mp(777, "un", 0, "77000000"), pas_mp(778, "deux", 9, "77000001"), pas_mp(779, "à tout de suite")]}
x = seul(relire(), nom="146. CREDIT · ONLYCHAT")
avant_ = x["fin"]
x["etapes"][0]["entre"], x["fin"] = ["à tout de suite"], ["à tout de suite (réécrit ici)"]     # la même phrase écrite ici après « un » ; celle de la fin réécrite
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16855]["steps"] = [pas_mp(777, "un", 0, "77000000"), pas_mp(780, "à tout de suite"), pas_mp(778, "deux", 9, "77000001"), pas_mp(779, "à tout de suite"),
                              pas_mp(781, "trois", 12, "77000002")]              # là-bas : la même après « un » (neuve), et une étape ajoutée après celle de la fin
x = seul(relire(), cle=x["cle"])
ok("l'exemplaire neuf de MyPuls que le site avait déjà écrit au même endroit ne sert pas à ramener ailleurs une ligne réécrite ici",
   avant_ == ["à tout de suite"] and [e["message"] for e in x["etapes"]] == ["un", "deux", "trois"]
   and [e["entre"] for e in x["etapes"]] == [["à tout de suite"], [], []] and x["fin"] == ["à tout de suite (réécrit ici)"] and x["orphelins"] == [])
MP_SCRIPTS[16856] = {"name": "147. UN SEUL NEUF · ONLYCHAT", "steps": [pas_mp(782, "un", 0, "77000000"), pas_mp(783, "tu es là ?"), pas_mp(784, "deux", 9, "77000001"),
                                                                        pas_mp(785, "trois", 12, "77000002")]}
x = seul(relire(), nom="147. UN SEUL NEUF · ONLYCHAT")
x["etapes"][0]["entre"] = ["tu es là ? (réécrit ici)"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16856]["steps"] = [pas_mp(782, "un", 0, "77000000"), pas_mp(784, "deux", 9, "77000001"), pas_mp(783, "tu es là ?"), pas_mp(785, "trois", 12, "77000002"),
                              pas_mp(786, "tu es là ?")]                         # là-bas : la ligne changée de place (après « deux ») ET la même une fois de plus, à la fin
x = seul(relire(), cle=x["cle"])
ok("une ligne réécrite ici, que MyPuls change de place et pose une fois de plus : un seul exemplaire arrive (le neuf), pas deux",
   x["etapes"][0]["entre"] == ["tu es là ? (réécrit ici)"] and x["etapes"][1]["entre"] + x["etapes"][2]["entre"] + x["fin"] == ["tu es là ?"] and x["orphelins"] == [])
MP_SCRIPTS[16857] = {"name": "148. CHEZ LA VOISINE · ONLYCHAT", "steps": [pas_mp(787, "un", 0, "77000000"), pas_mp(788, "SA TRANSITION"), pas_mp(789, "deux", 9, "77000001"),
                                                                           pas_mp(790, "trois", 12, "77000002")]}
x = seul(relire(), nom="148. CHEZ LA VOISINE · ONLYCHAT")
x["etapes"][1]["entre"] = ["SA TRANSITION"]                                     # la ligne rangée ici sous « deux »…
x["etapes"] = x["etapes"][1:]                                                   # … puis l'étape « un » effacée
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16857]["steps"][2]                                               # là-bas, c'est « deux » qui est effacée
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("l'étape qui revient reprend sa ligne quand l'étape d'ici qui la portait disparaît dans la même lecture (elle n'attend pas à part pendant que l'étape revient nue)",
   [e["message"] for e in x["etapes"]] == ["un", "trois"] and [e["entre"] for e in x["etapes"]] == [["SA TRANSITION"], []] and x["orphelins"] == [])
MP_SCRIPTS[16858] = {"name": "149. DEUX RETOURS · ONLYCHAT", "steps": [pas_mp(791, "un", 0, "77000000"), pas_mp(792, "tu es là ?"), pas_mp(793, "deux", 9, "77000001"),
                                                                        pas_mp(794, "tu es là ?"), pas_mp(795, "trois", 12, "77000002")]}
x = seul(relire(), nom="149. DEUX RETOURS · ONLYCHAT")
x["debut"], x["etapes"] = ["tu es là ?"], x["etapes"][2:]                       # l'une des deux rangée au début ici, puis « un » et « deux » effacées
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16858]["steps"][4]["price"] = 15
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("deux étapes qui reviennent avec le même message, dont le site a gardé un exemplaire ailleurs : un seul revient, le compte est celui de MyPuls",
   [e["message"] for e in x["etapes"]] == ["un", "deux", "trois"] and x["debut"] == ["tu es là ?"] and [e["entre"] for e in x["etapes"]] == [["tu es là ?"], [], []]
   and x["orphelins"] == [])
MP_SCRIPTS[16859] = {"name": "150. CREDIT GARDE · ONLYCHAT", "steps": [pas_mp(796, "un", 0, "77000000"), pas_mp(797, "deux", 9, "77000001"), pas_mp(798, "à tout de suite")]}
x = seul(relire(), nom="150. CREDIT GARDE · ONLYCHAT")
x["etapes"][0]["entre"], x["fin"], x["etapes"][1]["message"] = ["à tout de suite"], ["à tout de suite (réécrit ici)"], "deux, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16859]["steps"] = [pas_mp(796, "un", 0, "77000000"), pas_mp(799, "à tout de suite"), pas_mp(797, "deux", 9, "77000001"), pas_mp(798, "à tout de suite"),
                              pas_mp(800, "trois", 12, "77000002")]
x = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")
x = seul(etat(), cle=x["cle"])
ok("garder le site : pareil, l'exemplaire neuf déjà écrit ici au même endroit ne ramène pas ailleurs la ligne réécrite",
   [e["message"] for e in x["etapes"]] == ["un", "deux, version du site"] and [e["entre"] for e in x["etapes"]] == [["à tout de suite"], []]
   and x["fin"] == ["à tout de suite (réécrit ici)"] and x["orphelins"] == [])

# une étape effacée là-bas AVEC sa ligne : la ligne de MyPuls part avec elle, ce que le site y avait écrit attend à part
MP_SCRIPTS[16863] = {"name": "154. AVEC SON ETAPE · ONLYCHAT", "steps": [pas_mp(809, "un", 0, "77000000"), pas_mp(810, "deux", 9, "77000001"), pas_mp(811, "SA TRANSITION"),
                                                                          pas_mp(812, "trois", 12, "77000002")]}
x = seul(relire(), nom="154. AVEC SON ETAPE · ONLYCHAT")
n0_ = len(sc.lire("emma")["corbeille"])
MP_SCRIPTS[16863]["steps"] = [pas_mp(809, "un", 0, "77000000"), pas_mp(812, "trois", 12, "77000002")]          # « deux » effacée là-bas AVEC sa transition
y = seul(relire(), cle=x["cle"])
cb_ = sc.lire("emma")["corbeille"]
ok("une étape effacée sur MyPuls AVEC sa ligne bleue, copie jamais retouchée : la ligne part aussi (pas dans « Messages à replacer »), la version d'avant est à la corbeille",
   x["etapes"][1]["entre"] == ["SA TRANSITION"] and [e["message"] for e in y["etapes"]] == ["un", "trois"] and [e["entre"] for e in y["etapes"]] == [[], []]
   and y["debut"] == [] and y["fin"] == [] and y["orphelins"] == [] and y["mp"]["etat"] == "pareil"
   and len(cb_) == n0_ + 1 and cb_[0]["script"]["etapes"][1]["entre"] == ["SA TRANSITION"])
MP_SCRIPTS[16864] = {"name": "155. REECRITE LA-BAS · ONLYCHAT", "steps": [pas_mp(813, "un", 0, "77000000"), pas_mp(814, "deux", 9, "77000001"), pas_mp(815, "ANCIENNE"),
                                                                           pas_mp(816, "trois", 12, "77000002")]}
x = seul(relire(), nom="155. REECRITE LA-BAS · ONLYCHAT")
MP_SCRIPTS[16864]["steps"] = [pas_mp(813, "un", 0, "77000000"), pas_mp(817, "NOUVELLE"), pas_mp(816, "trois", 12, "77000002")]   # « deux » effacée, sa transition réécrite : elle passe sous « un »
y = seul(relire(), cle=x["cle"])
ok("… et réécrite là-bas dans la même lecture : la nouvelle arrive sous l'étape d'avant, l'ancienne ne reste pas à part à côté d'elle",
   [e["message"] for e in y["etapes"]] == ["un", "trois"] and [e["entre"] for e in y["etapes"]] == [["NOUVELLE"], []] and y["orphelins"] == [])
MP_SCRIPTS[16865] = {"name": "156. LE TRAVAIL D'ICI · ONLYCHAT", "steps": [pas_mp(818, "un", 0, "77000000"), pas_mp(819, "deux", 9, "77000001"), pas_mp(820, "SA TRANSITION"),
                                                                            pas_mp(821, "trois", 12, "77000002")]}
x = seul(relire(), nom="156. LE TRAVAIL D'ICI · ONLYCHAT")
x["etapes"][1]["entre"], x["etapes"][1]["nego"] = ["SA TRANSITION", "ECRITE ICI"], ["NEGO D'ICI"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16865]["steps"] = [pas_mp(818, "un", 0, "77000000"), pas_mp(821, "trois", 12, "77000002")]
y = seul(relire(), cle=x["cle"])
ok("… mais ce que le site avait écrit de lui-même à cette étape (une ligne, une négociation) attend à part : seule la ligne de MyPuls part avec elle",
   [e["message"] for e in y["etapes"]] == ["un", "trois"] and [e["entre"] for e in y["etapes"]] == [[], []] and y["orphelins"] == ["NEGO D'ICI", "ECRITE ICI"])
MP_SCRIPTS[16866] = {"name": "157. REECRITE ICI · ONLYCHAT", "steps": [pas_mp(822, "un", 0, "77000000"), pas_mp(823, "deux", 9, "77000001"), pas_mp(824, "SA TRANSITION"),
                                                                        pas_mp(825, "trois", 12, "77000002")]}
x = seul(relire(), nom="157. REECRITE ICI · ONLYCHAT")
x["etapes"][1]["entre"] = ["SA TRANSITION, réécrite ici"]
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16866]["steps"] = [pas_mp(822, "un", 0, "77000000"), pas_mp(825, "trois", 12, "77000002")]
y = seul(relire(), cle=x["cle"])
ok("… et la ligne réécrite ici attend à part quand son étape est effacée là-bas avec l'originale (le travail d'ici ne se perd pas)",
   [e["entre"] for e in y["etapes"]] == [[], []] and y["orphelins"] == ["SA TRANSITION, réécrite ici"])
MP_SCRIPTS[16867] = {"name": "158. DEUX A L'ETAPE · ONLYCHAT", "steps": [pas_mp(826, "un", 0, "77000000"), pas_mp(827, "deux", 9, "77000001"), pas_mp(828, "tu es là ?"),
                                                                          pas_mp(829, "tu es là ?"), pas_mp(830, "trois", 12, "77000002")]}
x = seul(relire(), nom="158. DEUX A L'ETAPE · ONLYCHAT")
MP_SCRIPTS[16867]["steps"] = [pas_mp(826, "un", 0, "77000000"), pas_mp(828, "tu es là ?"), pas_mp(830, "trois", 12, "77000002")]   # « deux » effacée, un seul des deux messages gardé
y = seul(relire(), cle=x["cle"])
ok("deux fois le même message à une étape effacée là-bas, un seul gardé sur MyPuls : un seul suit sous l'étape d'avant, l'autre part",
   x["etapes"][1]["entre"] == ["tu es là ?", "tu es là ?"] and [e["entre"] for e in y["etapes"]] == [["tu es là ?"], []] and y["orphelins"] == [])
MP_SCRIPTS[16868] = {"name": "159. ECRITE EN PLUS ICI · ONLYCHAT", "steps": [pas_mp(831, "un", 0, "77000000"), pas_mp(832, "deux", 9, "77000001"), pas_mp(833, "tu es là ?"),
                                                                              pas_mp(834, "trois", 12, "77000002")]}
x = seul(relire(), nom="159. ECRITE EN PLUS ICI · ONLYCHAT")
x["etapes"][1]["entre"] = ["tu es là ?", "tu es là ?"]                           # le même message écrit une fois de plus ici
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16868]["steps"] = [pas_mp(831, "un", 0, "77000000"), pas_mp(834, "trois", 12, "77000002")]
y = seul(relire(), cle=x["cle"])
ok("le même message écrit une fois de plus ici, à une étape effacée là-bas avec le sien : celui de MyPuls part, celui d'ici attend à part",
   [e["entre"] for e in y["etapes"]] == [[], []] and y["orphelins"] == ["tu es là ?"])
MP_SCRIPTS[16869] = {"name": "160. RANGEE SOUS L'ETAPE · ONLYCHAT", "steps": [pas_mp(835, "un", 0, "77000000"), pas_mp(836, "SA TRANSITION"), pas_mp(837, "deux", 9, "77000001"),
                                                                               pas_mp(838, "trois", 12, "77000002")]}
x = seul(relire(), nom="160. RANGEE SOUS L'ETAPE · ONLYCHAT")
x["etapes"][0]["entre"], x["etapes"][1]["entre"] = [], ["SA TRANSITION"]         # rangée ici sous « deux »
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16869]["steps"][2]                                               # « deux » effacée là-bas (la ligne y est toujours après « un »)
y = seul(relire(), cle=x["cle"])
ok("une ligne que le site avait rangée sous une étape, effacée là-bas : elle attend à part (ce n'est pas une ligne que MyPuls tenait à cette étape, elle ne part pas avec elle)",
   [e["message"] for e in y["etapes"]] == ["un", "trois"] and [e["entre"] for e in y["etapes"]] == [[], []] and y["orphelins"] == ["SA TRANSITION"])

# « Prendre celle de MyPuls » après avoir retiré ici une étape (l'éditeur la retire AVEC ses lignes) : ses lignes reviennent, là où MyPuls les tient maintenant
def reprise_(num, nom, la_, ici_, la2_):
    """La copie arrive, le site la retouche, MyPuls bouge : le choix se pose, il prend celle de MyPuls. Rend (le choix était posé ?, le script après)."""
    MP_SCRIPTS[num] = {"name": f"{nom} · ONLYCHAT", "steps": la_}
    z = seul(relire(), nom=f"{nom} · ONLYCHAT")
    ici_(z)
    post("enregistrer", m="emma", cle=z["cle"], script=z)
    MP_SCRIPTS[num]["steps"] = la2_
    pose = seul(relire(), cle=z["cle"])["mp"]["etat"]
    post("agir", m="emma", action="garder_mp", cle=z["cle"], val="mypuls")
    return pose == "conflit", seul(etat(), cle=z["cle"])


def lignes_(z):
    return z["debut"], {e["message"]: e["entre"] for e in z["etapes"]}, z["fin"], z["orphelins"]


def sans_(i):
    return lambda z: z["etapes"].pop(i)


c_, y = reprise_(16871, "161. DEVENUE LA DERNIERE", [pas_mp(841, "un", 0, "77000000"), pas_mp(842, "deux", 9, "77000001"), pas_mp(843, "SA TRANSITION"), pas_mp(844, "trois", 12, "77000002")],
                 sans_(1), [pas_mp(841, "un", 0, "77000000"), pas_mp(842, "deux", 9, "77000001"), pas_mp(843, "SA TRANSITION")])
ok("étape retirée ici, devenue la dernière sur MyPuls : en prenant MyPuls, sa ligne revient avec elle, à la fin (elle n'arrivait nulle part, et n'arrivait plus jamais)",
   c_ and lignes_(y) == ([], {"un": [], "deux": []}, ["SA TRANSITION"], []) and y["mp"]["etat"] == "pareil")
c_, y = reprise_(16872, "162. REFAITE", [pas_mp(845, "un", 0, "77000000"), pas_mp(846, "SA TRANSITION"), pas_mp(847, "deux", 9, "77000001")],
                 sans_(0), [pas_mp(848, "un", 0, "77000000"), pas_mp(846, "SA TRANSITION"), pas_mp(847, "deux", 9, "77000001")])
ok("… refaite là-bas sous un autre numéro : elle revient avec sa ligne",
   c_ and lignes_(y) == ([], {"un": ["SA TRANSITION"], "deux": []}, [], []) and y["mp"]["etat"] == "pareil")
c_, y = reprise_(16873, "163. PASSEE AILLEURS", [pas_mp(849, "un", 0, "77000000"), pas_mp(850, "deux", 9, "77000001"), pas_mp(851, "SA TRANSITION"), pas_mp(852, "trois", 12, "77000002")],
                 sans_(1), [pas_mp(849, "un", 0, "77000000"), pas_mp(851, "SA TRANSITION"), pas_mp(850, "deux", 9, "77000001"), pas_mp(852, "trois", 13, "77000002")])
ok("… et si MyPuls a passé la ligne sous une autre étape entre-temps, elle revient là, une seule fois",
   c_ and lignes_(y) == ([], {"un": ["SA TRANSITION"], "deux": [], "trois": []}, [], []))
c_, y = reprise_(16874, "164. LA PREMIERE", [pas_mp(853, "un", 0, "77000000"), pas_mp(854, "SA TRANSITION"), pas_mp(855, "deux", 9, "77000001"), pas_mp(856, "trois", 12, "77000002")],
                 sans_(0), [pas_mp(854, "SA TRANSITION"), pas_mp(855, "deux", 10, "77000001"), pas_mp(856, "trois", 12, "77000002")])
ok("… effacée là-bas aussi, sa ligne laissée en tête du script : elle revient au début",
   c_ and lignes_(y) == (["SA TRANSITION"], {"deux": [], "trois": []}, [], []))
c_, y = reprise_(16875, "165. MEME MESSAGE", [pas_mp(857, "un", 0, "77000000"), pas_mp(858, "tu es là ?"), pas_mp(859, "deux", 9, "77000001"), pas_mp(860, "trois", 12, "77000002"),
                                              pas_mp(861, "tu es là ?"), pas_mp(862, "quatre", 15, "77000003")],
                 sans_(0), [pas_mp(857, "un", 0, "77000000"), pas_mp(858, "tu es là ?"), pas_mp(859, "deux", 9, "77000001"), pas_mp(861, "tu es là ?"), pas_mp(862, "quatre", 15, "77000003")])
ok("… et le même message laissé sous une étape effacée là-bas : chacune des deux places a le sien",
   c_ and lignes_(y) == ([], {"un": ["tu es là ?"], "deux": ["tu es là ?"], "quatre": []}, [], []))


def rangee_(z):
    z["debut"] = ["SA TRANSITION"]
    z["etapes"].pop(1)


c_, y = reprise_(16876, "166. RANGEE AVANT", [pas_mp(863, "un", 0, "77000000"), pas_mp(864, "deux", 9, "77000001"), pas_mp(865, "SA TRANSITION"), pas_mp(866, "trois", 12, "77000002")],
                 rangee_, [pas_mp(863, "un", 0, "77000000"), pas_mp(864, "deux", 9, "77000001"), pas_mp(865, "SA TRANSITION")])
ok("… mais la ligne que le site avait rangée ailleurs avant de retirer l'étape reste où il l'a mise, sans double",
   c_ and lignes_(y) == (["SA TRANSITION"], {"un": [], "deux": []}, [], []))


def a_part_(z):
    z["orphelins"] = ["SA TRANSITION"]
    z["etapes"].pop(1)


c_, y = reprise_(16877, "167. A PART", [pas_mp(867, "un", 0, "77000000"), pas_mp(868, "deux", 9, "77000001"), pas_mp(869, "SA TRANSITION"), pas_mp(870, "trois", 12, "77000002")],
                 a_part_, [pas_mp(867, "un", 0, "77000000"), pas_mp(868, "deux", 9, "77000001"), pas_mp(869, "SA TRANSITION")])
ok("… et celle qui attendait à part quitte l'attente pour la place que MyPuls lui donne", c_ and lignes_(y) == ([], {"un": [], "deux": []}, ["SA TRANSITION"], []))


def reecrite_(z):
    z["etapes"].pop(0)
    z["etapes"][0]["entre"] = ["tu es là ?, réécrit ici"]


c_, y = reprise_(16878, "168. L'AUTRE EST REECRITE", [pas_mp(871, "un", 0, "77000000"), pas_mp(872, "tu es là ?"), pas_mp(873, "deux", 9, "77000001"), pas_mp(874, "tu es là ?"),
                                                      pas_mp(875, "trois", 12, "77000002"), pas_mp(876, "quatre", 15, "77000003")],
                 reecrite_, [pas_mp(871, "un", 0, "77000000"), pas_mp(872, "tu es là ?"), pas_mp(873, "deux", 9, "77000001"), pas_mp(875, "trois", 12, "77000002"), pas_mp(874, "tu es là ?"),
                             pas_mp(876, "quatre", 15, "77000003")])
ok("… l'étape revenue reprend SA ligne, pas en plus celle d'une autre étape, réécrite ici et changée de place là-bas : elle ne revient pas à côté de sa version réécrite",
   c_ and lignes_(y) == ([], {"un": ["tu es là ?"], "deux": ["tu es là ?, réécrit ici"], "trois": [], "quatre": []}, [], []))
# la même étape retirée des deux côtés : pas de choix, le site suit tout seul, et ce qu'il a réécrit ne se double pas
MP_SCRIPTS[16879] = {"name": "169. SANS CLIC · ONLYCHAT", "steps": [pas_mp(877, "un", 0, "77000000"), pas_mp(878, "deux", 9, "77000001"), pas_mp(879, "SA TRANSITION"),
                                                                      pas_mp(880, "trois", 12, "77000002")]}
x = seul(relire(), nom="169. SANS CLIC · ONLYCHAT")
x["etapes"][0]["entre"] = ["SA TRANSITION, réécrite ici"]
x["etapes"].pop(1)
post("enregistrer", m="emma", cle=x["cle"], script=x)
del MP_SCRIPTS[16879]["steps"][1]                                                # « deux » effacée là-bas aussi ; sa ligne y passe sous « un »
y = seul(relire(), cle=x["cle"])
ok("la même étape retirée ici et sur MyPuls : le site suit sans choix, et la ligne réécrite ici n'est pas doublée par l'ancienne",
   y["mp"]["etat"] == "pareil" and "choix_mp" not in y and lignes_(y) == ([], {"un": ["SA TRANSITION, réécrite ici"], "trois": []}, [], []))

# --- le titre : tant que le nom n'a pas été changé ici, il suit celui de MyPuls, sans choix à faire
a_zero()
MP_SCRIPTS[16846] = {"name": "137. TRAVAILLEE · ONLYCHAT", "steps": [pas_mp(764, "un", 0, "77000000"), pas_mp(765, "deux", 9, "77000001")]}
x = seul(relire(), nom="137. TRAVAILLEE · ONLYCHAT")
x["etapes"][0]["avant"] = "attends"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16846]["name"] = "137. TRAVAILLEE"
relire()
MP_SCRIPTS[16846]["name"] = "137. TRAVAILLEE · ONLYCHAT"
MP_SCRIPTS[16846]["steps"][0] = pas_mp(766, "un, corrigé", 0, "77000000")        # l'étape travaillée ici, refaite là-bas pendant que le titre n'avait pas la marque
x = seul(relire(), cle=x["cle"])
ok("ONLYCHAT remis dans le titre, et une étape travaillée ici refaite là-bas entre-temps : le choix est posé ET la copie est à l'écran sous son titre",
   bool(x) and x["nom"] == "137. TRAVAILLEE · ONLYCHAT" and x["marque"] is True and x["mp"]["etat"] == "conflit" and x["etapes"][0]["avant"] == "attends"
   and [(z["ou"], z["quoi"]) for z in x.get("choix_mp") or []] == [(1, "message")])
MP_SCRIPTS[16847] = {"name": "138. INTACTE · ONLYCHAT", "steps": [pas_mp(767, "un", 0, "77000000")]}
x = seul(relire(), nom="138. INTACTE · ONLYCHAT")
MP_SCRIPTS[16847]["name"] = "138. INTACTE"
y = seul(relire(), cle=x["cle"])
MP_SCRIPTS[16847]["name"] = "138. INTACTE · ONLYCHAT"
z = seul(relire(), cle=x["cle"])
w = seul(relire(), cle=x["cle"])
ok("copie intacte, ONLYCHAT retiré puis remis dans le titre : elle revient, pareille, et sa version ne monte plus aux lectures suivantes",
   y["nom"] == "138. INTACTE" and y["marque"] is False and z["nom"] == "138. INTACTE · ONLYCHAT" and z["marque"] is True
   and z["mp"]["etat"] == "pareil" and "choix_mp" not in z and w["v"] == z["v"])
MP_SCRIPTS[16862] = {"name": "153. LES DEUX · ONLYCHAT", "steps": [pas_mp(808, "un", 0, "77000000")]}
x = seul(relire(), nom="153. LES DEUX · ONLYCHAT")
n0_ = len(sc.lire("emma")["corbeille"])
MP_SCRIPTS[16862]["name"] = "153. RENOMMEE ET CHANGEE · ONLYCHAT"               # copie intacte : renommée ET une étape changée là-bas, dans la même lecture
MP_SCRIPTS[16862]["steps"][0]["price"] = 5
y = seul(relire(), cle=x["cle"])
cb_ = sc.lire("emma")["corbeille"]
ok("copie intacte, renommée et changée sur MyPuls dans la même lecture : elle suit, et UNE version d'avant va à la corbeille (l'ancien titre, l'ancien prix), pas deux",
   y["nom"] == "153. RENOMMEE ET CHANGEE · ONLYCHAT" and y["etapes"][0]["prix"] == 5 and y["mp"]["etat"] == "pareil" and y["v"] == x["v"] + 1
   and len(cb_) == n0_ + 1 and cb_[0]["script"]["nom"] == "153. LES DEUX · ONLYCHAT" and cb_[0]["script"]["etapes"][0]["prix"] == 0)
MP_SCRIPTS[16850] = {"name": "141. RETOUCHEE · ONLYCHAT", "steps": [pas_mp(770, "un", 0, "77000000")]}
x = seul(relire(), nom="141. RETOUCHEE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
n0_ = len(sc.lire("emma")["corbeille"])
MP_SCRIPTS[16850]["name"] = "141. RENOMMEE LA-BAS · ONLYCHAT"                   # seulement renommé là-bas
x = seul(relire(), cle=x["cle"])
cb_ = sc.lire("emma")["corbeille"]
ok("copie retouchée ici, seulement renommée sur MyPuls : le nom suit sans choix à faire, le travail d'ici reste, la version d'avant est à la corbeille",
   x["nom"] == "141. RENOMMEE LA-BAS · ONLYCHAT" and x["mp"]["etat"] == "different" and "choix_mp" not in x and x["etapes"][0]["message"] == "un, version du site"
   and len(cb_) == n0_ + 1 and cb_[0]["script"]["nom"] == "141. RETOUCHEE · ONLYCHAT" and cb_[0]["motif"] == "avant de suivre MyPuls")
MP_SCRIPTS[16850]["name"] = "141. ENCORE RENOMMEE · ONLYCHAT"
MP_SCRIPTS[16850]["steps"][0]["price"] = 5                                      # renommé encore, et cette fois une étape a changé aussi là-bas
x = seul(relire(), cle=x["cle"])
ok("… et si une étape a changé là-bas en même temps, le choix ne porte que sur elle : le titre est déjà celui de MyPuls",
   x["nom"] == "141. ENCORE RENOMMEE · ONLYCHAT" and x["mp"]["etat"] == "conflit" and [(z["ou"], z["quoi"]) for z in x["choix_mp"]] == [(1, "message"), (1, "prix")])
# un choix en attente pendant que le titre perd puis reprend la marque
MP_SCRIPTS[16851] = {"name": "142. TRANCHEE · ONLYCHAT", "steps": [pas_mp(771, "un", 0, "77000000")]}
x = seul(relire(), nom="142. TRANCHEE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16851]["steps"][0]["price"] = 5                                      # un choix à faire…
x = seul(relire(), cle=x["cle"])
avant_ = x["mp"]["etat"]
MP_SCRIPTS[16851]["name"] = "142. TRANCHEE"                                     # … la marque retirée là-bas avant qu'il soit fait
y = seul(relire(), cle=x["cle"])
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="site")            # tranché pendant que le titre n'a pas la marque
MP_SCRIPTS[16851]["name"] = "142. TRANCHEE · ONLYCHAT"                          # la marque revient
x = seul(relire(), cle=x["cle"])
ok("choix tranché pendant que le titre n'avait pas ONLYCHAT, puis la marque revient : la copie revient à l'écran sous son titre",
   avant_ == "conflit" and y["nom"] == "142. TRANCHEE" and y["marque"] is False and x["nom"] == "142. TRANCHEE · ONLYCHAT" and x["marque"] is True
   and x["etapes"][0]["message"] == "un, version du site" and x["mp"]["etat"] == "different" and "choix_mp" not in x)
MP_SCRIPTS[16852] = {"name": "143. PRISE · ONLYCHAT", "steps": [pas_mp(772, "un", 0, "77000000")]}
x = seul(relire(), nom="143. PRISE · ONLYCHAT")
x["etapes"][0]["message"] = "un, version du site"
post("enregistrer", m="emma", cle=x["cle"], script=x)
MP_SCRIPTS[16852]["steps"][0]["price"] = 5
relire()
MP_SCRIPTS[16852]["name"] = "143. PRISE"
relire()
post("agir", m="emma", action="garder_mp", cle=x["cle"], val="mypuls")
x = seul(etat(), cle=x["cle"])
ok("… et « Prendre celle de MyPuls » pendant ce temps ne rend pas au script son ancien titre : il prend celui de MyPuls, sans la marque",
   x["nom"] == "143. PRISE" and x["marque"] is False and x["etapes"][0]["prix"] == 5 and x["mp"]["etat"] == "pareil")
# le choix posé à la réunion : un renommage là-bas ne l'efface pas, et il ne porte pas sur le titre
a_zero()
F.pose({"name": "139. MIDI", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
midi = seul(relire(), nom="139. MIDI")
midi["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=midi["cle"], script=midi)
MP_SCRIPTS[16848] = {"name": "139. MIDI · ONLYCHAT", "steps": [pas_mp(768, "version mypuls", 7, "77000001")]}
x = seul(relire(), cle=midi["cle"])
avant_ = (bool(x), (x or {}).get("nom"), ((x or {}).get("mp") or {}).get("etat"), bool((x or {}).get("choix_mp")))
MP_SCRIPTS[16848]["name"] = "139. MIDI BIS · ONLYCHAT"                          # un simple renommage là-bas
x = seul(relire(), cle=midi["cle"])
ok("choix posé à la réunion, titre seulement renommé sur MyPuls : le nom suit, le choix reste, et il ne porte pas sur le titre",
   avant_ == (True, "139. MIDI · ONLYCHAT", "conflit", True) and bool(x) and x["nom"] == "139. MIDI BIS · ONLYCHAT" and x["mp"]["etat"] == "conflit"
   and bool(x.get("choix_mp")) and (0, "nom") not in [(z["ou"], z["quoi"]) for z in x["choix_mp"]] and x["debut"] == ["BLEU DU REFLET"])
a_zero()
F.pose({"name": "140. SOIR", "steps": [{"message": "version onlychat", "price": 0, "mediaIds": ["oc1"]}]})
soir = seul(relire(), nom="140. SOIR")
soir["debut"] = ["BLEU DU REFLET"]
post("enregistrer", m="emma", cle=soir["cle"], script=soir)
MP_SCRIPTS[16849] = {"name": "140. SOIR · ONLYCHAT", "steps": [pas_mp(769, "version mypuls", 7, "77000001")]}
relire()
MP_SCRIPTS[16849]["name"] = "140. SOIR"                                         # la marque retirée là-bas, le choix encore en attente…
y = seul(relire(), cle=soir["cle"])
MP_SCRIPTS[16849]["name"] = "140. SOIR (ONLYCHAT)"                              # … puis remise, écrite autrement
x = seul(relire(), cle=soir["cle"])
ok("… marque retirée puis remise pendant que le choix attend : le script revient à l'écran, le choix reste et ne porte pas sur le titre",
   bool(y) and y["marque"] is False and bool(x) and x["nom"] == "140. SOIR (ONLYCHAT)" and x["marque"] is True and x["mp"]["etat"] == "conflit"
   and bool(x.get("choix_mp")) and (0, "nom") not in [(z["ou"], z["quoi"]) for z in x["choix_mp"]])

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
sc._SYNCHRO["emma"]["fait"] -= sc.FRAIS_S + 5              # la dernière lecture entière a plus de deux minutes
lu0_ = sc.lire("emma")["lu"]
next(s for s in F.scripts.values() if s["name"] == "82. LISTE")["steps"][0]["message"] = "retouché là-bas aussi"
post("agir", m="emma", action="premier", cle=x["cle"], val=False)
ok("une relecture légère ne se compte pas comme une lecture : ni « Relu à l'instant », ni report de la relecture entière",
   sc.lire("emma")["lu"] == lu0_ and time.time() - sc._SYNCHRO["emma"]["fait"] > sc.FRAIS_S)
ok("… l'écran redessiné après le clic relit donc en entier, à son échéance",
   seul(etat(), nom="82. LISTE")["etapes"][0]["message"] == "retouché là-bas aussi")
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
# … douze requêtes ensemble (une page qui s'ouvre en demande plusieurs) : une seule retente le réseau
sc._CACHE["createurs"] = (time.time() - sc.VAULT_S - 5, l1_)
n_[0], barriere_, recus_, libere_ = 0, threading.Barrier(12), [], threading.Event()


def muet_lent(k, co):
    n_[0] += 1
    dors_(.05)                          # le temps que les onze autres passent le contrôle d'âge
    raise TimeoutError()


def muet_tenu(k, co):
    n_[0] += 1
    libere_.wait(10)                    # OnlyChat reste pendu tant que le test ne le libère pas
    raise TimeoutError()


def une_requete():
    barriere_.wait()
    try:
        recus_.append(sc._createurs())
    except oc.Erreur as ex:
        recus_.append(str(ex))


oc._poster, oc.time.sleep = muet_tenu, (lambda s: None)
fils_ = [threading.Thread(target=une_requete) for _ in range(12)]
[f.start() for f in fils_]
t_ = time.time()
while len(recus_) < 11 and time.time() - t_ < 5:
    dors_(.01)                          # (time.sleep est neutralisé ici : le vrai sommeil)
avant_ = len(recus_)                    # ont répondu pendant que le douzième attend encore OnlyChat
libere_.set()
[f.join() for f in fils_]
oc._poster = muet_lent                  # le test « sans liste gardée » garde son délai
ok("OnlyChat en panne, douze requêtes ensemble : une seule retente le réseau, les autres ont la liste gardée sans attendre",
   avant_ == 11 and n_[0] == essais_ and len(recus_) == 12 and all(q == l1_ for q in recus_))
# … et sans aucune liste gardée (ni en mémoire ni sur le disque) : une seule essaie, les autres reçoivent la même erreur
garde_ = sc.DOSSIER / "createurs.json"
garde_.unlink(missing_ok=True)
sc._CACHE.pop("createurs", None)
sc._CACHE.pop("createurs_panne", None)
n_[0], barriere_, recus_ = 0, threading.Barrier(12), []
fils_ = [threading.Thread(target=une_requete) for _ in range(12)]
[f.start() for f in fils_]
[f.join() for f in fils_]
oc._poster, oc.time.sleep = F2_, dors_
ok("… sans liste gardée du tout : une seule essaie le réseau, les onze autres reçoivent la même erreur sans réessayer",
   n_[0] == essais_ and len(recus_) == 12 and all(isinstance(q, str) and q for q in recus_) and len(set(recus_)) == 1)
p_ = sc._CACHE["createurs_panne"]
try:
    sc._createurs()
    encore_ = ""
except oc.Erreur as ex:
    encore_ = str(ex)
sc._CACHE["createurs_panne"] = (p_[0] - 61, *p_[1:])          # la minute est passée
try:
    revenu_ = sc._createurs()
except oc.Erreur:
    revenu_ = None
ok("… dans la minute, la même erreur sans retenter ; la minute passée, dès qu'OnlyChat répond, la liste revient (et se garde sur le disque), l'échec retenu est oublié",
   encore_ == p_[1] and revenu_ == l1_ and garde_.exists() and "createurs_panne" not in sc._CACHE)
sc._CACHE.pop("createurs", None)
sc._CACHE.pop("createurs_panne", None)           # (si le test d'au-dessus échoue, la suite continue sans cet échec retenu)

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

# --- l'interrupteur quand OnlyChat répond mal : ce qu'il montre est ce que l'IA donne vraiment aux fans
a_zero()
F.dossiers.append({"id": "fo7", "name": "Nuit", "order": 0})       # sans « isActive » : aucun compte n'a de dossier, on ne sait pas si OnlyChat le dit
o1, o2, o3 = [F.pose({"name": n_, "steps": [{"message": "un", "price": 500, "mediaIds": ["oc0"]}]}) for n_ in ("180. ALLUME", "181. ETEINT", "182. AILLEURS")]
for o in (o1, o2):
    o["folderId"] = "fo7"
o3["isActive"] = True
d = relire()
ok("un dossier dont OnlyChat ne dit pas l'état, tous ses scripts éteints : montré éteint (il s'affichait allumé)",
   d["dossiers"] == [{"id": "fo7", "nom": "Nuit", "ordre": 0, "actif": False}])
x, y, z = (seul(d, nom=n_) for n_ in ("180. ALLUME", "181. ETEINT", "182. AILLEURS"))
F.panne = ("set_script_active", "apres")                        # le clic passe là-bas, la réponse se perd
s_, r = post("agir", m="emma", action="actif", cle=x["cle"], val=True)
d = etat()
ok("allumer, la réponse d'OnlyChat se perd : l'écran apprend que le clic est peut-être passé, et l'interrupteur relu montre allumé",
   s_ == 200 and r.get("perdu") is True and not r.get("pas_relu") and o1["isActive"] is True and seul(d, cle=x["cle"])["actif"] is True)
ok("… et le dossier, dont OnlyChat ne dit pas l'état, montre allumé dès qu'un de ses scripts l'est", d["dossiers"][0]["actif"] is True)
F.panne = ("set_script_active", "avant")                        # cette fois il n'est jamais arrivé
s_, r = post("agir", m="emma", action="actif", cle=x["cle"], val=False)
ok("éteindre, sans réponse et sans effet : même avertissement, l'interrupteur montre toujours allumé (pas éteint pour rien)",
   s_ == 200 and r.get("perdu") is True and o1["isActive"] is True and seul(etat(), cle=x["cle"])["actif"] is True)
F2, dors = oc._poster, oc.time.sleep
oc.time.sleep = lambda s: None
oc._poster = lambda k, co: F2(k, co) if co["params"]["name"].startswith("set_") else (_ for _ in ()).throw(TimeoutError())
s_, r = post("agir", m="emma", action="actif", cle=y["cle"], val=True)
ok("allumé chez OnlyChat, la relecture d'après échoue : c'est dit, et l'interrupteur montre allumé (il restait éteint alors que l'IA s'en servait)",
   s_ == 200 and r.get("pas_relu") is True and not r.get("perdu") and o2["isActive"] is True and seul(etat(), cle=y["cle"])["actif"] is True)
s_, r = post("agir", m="emma", action="dossier_actif", cle="fo7", val=False)
d = etat()
ok("tout un dossier éteint, la relecture d'après échoue : lui et ses scripts montrent éteint, un script d'ailleurs ne bouge pas",
   s_ == 200 and r.get("pas_relu") is True and d["dossiers"][0]["actif"] is False
   and [seul(d, cle=k["cle"])["actif"] for k in (x, y, z)] == [False, False, True])
oc._poster, oc.time.sleep = F2, dors
ok("(l'interrupteur d'un dossier part une seule fois, avec le dossier et rien d'autre)",
   [a for n_, a in F.appels if n_ == "set_script_folder_active"] == [{"creatorId": "cr1", "platform": "mym", "folderId": "fo7", "isActive": False}])
# un refus d'OnlyChat (il dit pourquoi) n'est pas une réponse perdue ; et s'il répète la clé, elle ne passe pas à l'écran
F.f_set_script_active = lambda a: (_ for _ in ()).throw(KeyError("la clé " + CLE + " laisse moins de 2 scripts allumés,"))
s_, r = post("agir", m="emma", action="actif", cle=z["cle"], val=False)
del F.f_set_script_active
ok("OnlyChat refuse d'éteindre : son explication est montrée, l'interrupteur n'a pas bougé, et la clé qu'elle répétait est masquée",
   s_ == 400 and "moins de 2 scripts" in r["erreur"] and CLE not in json.dumps(r) and "oc_live_***" in r["erreur"] and seul(etat(), cle=z["cle"])["actif"] is True)
# --- un envoi n'allume ni n'éteint jamais rien : aucun n'a porté isActive, de toute la suite
envois_ = [ks for n, ks in F.tous if n in ("create_script", "update_script")]
ok("aucun envoi de la suite n'a porté isActive (seul l'interrupteur, sur un clic, allume ou éteint)",
   len(envois_) >= 5 and not [1 for ks in envois_ if "isActive" in ks] and "isActive" not in oc.pour_envoi(sc.lire("emma")["scripts"][x["cle"]], "mym")
   and {n for n, ks in F.tous if "isActive" in ks} <= {"set_script_active", "set_script_folder_active"})

# --- relecture du 31/12/2026 : ce que l'écran disait de faux
absents_ = lambda: {k: bool((s.get("mp") or {}).get("absent")) for k, s in sc.lire("emma")["scripts"].items()}
avant_ = absents_()
MP_PANNE.append(("list_scripts", {"message": "Server Error"}))
d = relire()
ok("MyPuls répond sans liste de scripts : c'est dit, aucune copie n'est crue effacée là-bas",
   "liste de ses scripts" in d["synchro"]["erreur"] and absents_() == avant_ and not all(avant_.values()))
ok("… et la lecture suivante repart", not relire()["synchro"]["erreur"])
garde_ = sc.DOSSIER / "createurs.json"
garde_.write_text("[]", encoding="utf-8")
sc._CACHE.pop("createurs", None)
dors, oc.time.sleep = oc.time.sleep, lambda s: None
F2_, oc._poster = oc._poster, lambda k, co: (_ for _ in ()).throw(TimeoutError())
try:
    dit_ = sc._createurs()
except oc.Erreur as ex:
    dit_ = str(ex)
ok("OnlyChat en panne, liste gardée vide : la panne est dite, pas « cette model n'est pas dans l'organisation »", "ne répond pas" in str(dit_))
dits_ = []
for outil_ in ("update_media", "list_scripts", "generate_script_description"):
    try:
        oc.appeler(outil_, {"creatorId": "cr1", "platform": "mym"}, CLE)
    except oc.Erreur as ex:
        dits_.append((ex.code, "peut-être passé" in str(ex)))
ok("une écriture sans réponse dit qu'elle est peut-être passée ; une lecture, ou un texte demandé à l'IA, non", dits_ == [(0, True), (0, False), (0, False)])
oc._poster, oc.time.sleep = F2_, dors
sc._CACHE.pop("createurs", None)
sc._CACHE.pop("createurs_panne", None)
relire()
y_ = sc._SYNCHRO["emma"]
fait_, y_["en_cours"] = y_["fait"], True
lue_ = lambda: c.get("/scripts/etat?m=emma").get_json()["synchro"]["premiere"]
vus_ = [lue_()]
y_["fait"] = 0
vus_.append(lue_())
QUI["admin"] = False
vus_.append(lue_())
QUI["admin"], y_["en_cours"] = True, False
y_["fait"] = fait_
ok("« pas encore sur OnlyChat » attend la fin de la toute première lecture", vus_ == [False, True, False])
z = seul(relire(), cle=z["cle"])
val_ = not z["actif"]
w_, sc.safe_json.write = sc.safe_json.write, lambda f, d, **k: False
s_, r = post("agir", m="emma", action="actif", cle=z["cle"], val=val_)
sc.safe_json.write = w_
ok("OnlyChat a pris le clic, le site ne peut pas l'écrire : « fait, pas relu », jamais « rien n'est enregistré »",
   s_ == 200 and r.get("pas_relu") and "erreur" not in r and seul(relire(), cle=z["cle"])["actif"] is val_)
post("agir", m="emma", action="actif", cle=z["cle"], val=not val_)

# une panne déjà notée, sans liste gardée : redite tout de suite, sans attendre le fil qui retente (16 fils pour tout le site)
gardes_, dit_ = {k: sc._CACHE.pop(k, None) for k in ("createurs", "createurs_panne")}, []
sc._CACHE["createurs_panne"] = (0, "OnlyChat ne répond pas (essai).", 0)
def panne_():
    try:
        sc._createurs()
    except oc.Erreur as ex_:
        dit_.append(str(ex_))
sc._RELIT_CREATEURS.acquire()
fil_ = threading.Thread(target=panne_, daemon=True)
fil_.start()
fil_.join(2)
vite_ = list(dit_)
sc._RELIT_CREATEURS.release()
fil_.join(5)
sc._CACHE.pop("createurs_panne", None)
sc._CACHE.update({k: v for k, v in gardes_.items() if v is not None})
ok("panne déjà notée, sans liste : redite sans attendre celui qui retente", vite_ == ["OnlyChat ne répond pas (essai)."])

# --- la fenêtre « deux versions » dessine la raison envoyée par le serveur (sans elle, l'écran ne dit pas pourquoi)
js_ = Path(sc.__file__).with_name("scripts_app.js").read_text(encoding="utf-8")
ok("la fenêtre du choix dessine « pourquoi » (échappé par h), avant la liste des écarts, dans les deux langues",
   "E.pourquoi.map(h)" in js_.split("function choix()")[1].split("lignesDiff(E.choix")[0] and js_.count("choixPourquoi:") == 2)

ok("liste vide : « ajoute ONLYCHAT au titre » attend une lecture finie et sans panne ; la recherche compte les scripts rangés derrière « Les voir »",
   "D.synchro.en_cours ? T.relit : D.synchro.erreur || !D.lu ? T.rien : T.rienMarque" in js_ and js_.count("T.rienMarque") == 1
   and "[data-trouves]" in js_.split("function filtrer()")[1][:700] and js_.count("trouves: '") == 2 and js_.count("litCourt: '") == 2)

# --- le choix des médias s'ouvre sur le vault OnlyChat, au dossier du script (31/12/2026 : il s'ouvrait sur celui de
# MYM, et une photo déjà dans le script, reprise de l'autre vault, s'ajoutait une deuxième fois)
choix_ = js_.split("function choisir(chemin)")[1].split("/* --- le script en cours */")[0]
onglets_ = js_.split("function sources(o)")[1].split("\n  }")[0]
ok("le choix et la bibliothèque s'ouvrent où dabord() le dit, l'onglet OnlyChat passe le premier, les deux vaults sont nommés dans les deux langues",
   "src: dabord()" in choix_ and "suit(ouvreVault(o, refais));" in choix_ and "B.src = dabord()" in js_ and "ouvreVault(B, " in js_
   and 0 < onglets_.find('data-src="oc"') < onglets_.find('data-src="mym"') and "sourceOC: 'Vault OnlyChat'" in js_ and "sourceOC: 'OnlyChat vault'" in js_
   and all(js_.count(x) == 2 for x in ("pasDansOC: '", "pasAutant: '", ", change: '", "pasDeDossier: '", "choisirDossier: '", "verifie: '")))
ok("le numéro du dossier MYM ne part plus à OnlyChat comme si c'était le sien (models OnlyFans)",
   "dossier: E.vault" not in choix_ and choix_.count("o.src === 'mym' ? dansVault(E) : ''") == 2)


def fonctions_(*noms):
    """Les fonctions de l'écran, telles quelles : une seule ligne, ou jusqu'à son « } » au même retrait."""
    l, sorties = js_.split("\n"), []
    for nom in noms:
        i = next((k for k, x in enumerate(l) if x.startswith(f"  function {nom}(")), None)
        if i is None:                    # renommée ou retirée : le contrôle qui s'en sert échoue, les suivants tournent
            continue
        sorties.append(l[i] if l[i].endswith("}") else "\n".join(l[i:l.index("  }", i) + 1]))
    return "\n".join(sorties)


if shutil.which("node"):
    prog_ = "var SEULS = true, B = {}, V, D;\n" + fonctions_("plat", "horsOC", "surMp", "norme", "nu", "marque", "entierN", "parmi", "sien", "dansVault", "dunAutre", "chezOC", "duScript", "dabord", "trie", "aProposer") + """
var M = [['mym', 1, 1], ['mym', 0, 1], ['onlyfans', 1, 1], ['onlyfans', 0, 0]].map(function (x, i) { return { cle: 'm' + i, plateforme: x[0], relie: !!x[1], onlychat: !!x[2] }; });
function ou(i, cle) { D = { model: 'm' + i, models: M, cle: cle, scripts: [] }; return dabord(); }
var r = { ou: [ou(0, true), ou(0, false), ou(1, true), ou(2, true), ou(3, true)] };
var neuf = { id: 'n2', n: 3, nom: '2. 🌛 LIT BLEU 💙 NOUVEAU ✅' }, vieux = { id: 'v2', n: 3, nom: '2. 🌛 LIT BLEU 💙 ANCIEN' }, dix = { id: 'x', n: 3, nom: '10. AUTRE' }, simple = { id: 's2', n: 3, nom: '2. LIT BLEU' };
var s2 = { nom: '2. 🌛 LIT BLEU 💙 · ONLYCHAT', vault: '100', marque: true }, id = function (c) { return c ? c.id : ''; };
D = { model: 'm0', models: M, cle: true, scripts: [s2] };
V = { dossiers: [{ id: '100', nom: neuf.nom }] };
r.ici = [id(chezOC(s2, [dix, vieux, neuf])), id(chezOC(s2, [dix, vieux])), id(chezOC(s2, [simple, neuf])), id(chezOC(s2, [dix, simple]))];
V = null; r.sans = [id(chezOC(s2, [neuf, simple])), id(chezOC({ nom: '', vault: '' }, [{ id: 'vide', n: 3, nom: '💙' }]))];
V = { dossiers: [{ id: '100', nom: neuf.nom }] }; B = { src: 'oc', dossiers: [dix, vieux, neuf] }; r.biblio = aProposer(B).map(id);
// le dossier renommé sur MYM après son import : son numéro là-bas (`oc`) le retrouve, tant qu'il existe et n'est pas vide
V = { dossiers: [{ id: '100', nom: '2. LIT BLEU OK', oc: 'n2' }] };
r.renomme = [id(chezOC(s2, [dix, simple, neuf])), id(chezOC(s2, [dix, simple])), id(chezOC(s2, [simple, { id: 'n2', n: 0, nom: neuf.nom }])), aProposer(B).map(id).join()];
V = { dossiers: [{ id: '7', nom: '💙' }, { id: '8', nom: '2. LIT BLEU' }] }; r.emoji = [dansVault({ nom: '🌛 · ONLYCHAT', vault: '' }), dansVault({ nom: '2. LIT BLEU · ONLYCHAT', vault: '' })];
// les dossiers des autres : `le(script, vault MYM, vault OnlyChat)` rend celui qui s'ouvre
function le(s, mym, l) { D.scripts = [s]; V = { dossiers: mym }; return id(chezOC(s, l)); }
function f(i, nom, oc) { return { id: i, nom: nom, n: 3, oc: oc || '' }; }
function sc(nom, vault) { return { nom: nom + ' · ONLYCHAT', vault: vault || '', marque: true }; }
var bleu = f('c101', '2. LIT BLEU'), gris = f('c100', '3. BAIN 🛁'), noir = f('c101', '3. BAIN 🖤'), bains = [f('100', '3. BAIN 🛁'), f('101', '3. BAIN 🖤')];
r.croise = [le(sc('2. LIT BLEU 2026', '100'), [f('101', '2. LIT BLEU ANCIEN', 'c101'), f('100', '2. LIT BLEU')], [bleu]),          // l'ancien, renommé sur MYM, garde son nom là-bas
  le(sc('2. LIT BLEU', '101'), [f('101', '2. LIT BLEU ANCIEN'), f('100', '2. LIT BLEU')], [f('c100', '2. LIT BLEU')]),                // le nom du script est celui du dossier d'un autre
  le(sc('2. LIT BLEU'), [f('101', '2. LIT BLEU ANCIEN', 'c101')], [bleu])];                                                             // sans dossier à lui : celui d'un autre non plus
r.emojis = [le(sc('3. BAIN 🛁', '100'), bains, [noir]), le(sc('3. BAIN 🛁', '100'), bains, [noir, gris]), le(sc('3. BAIN 🖤', '101'), bains, [gris, noir]), le(sc('3. BAIN 🖤'), bains, [gris, noir]),
  le(sc('3. BAIN', '7'), [f('7', '3. BAIN')], [noir, gris]), le(sc('3. BAIN 🛁', '100'), [bains[0], f('102', '3. BAIN 🛁')], [gris])];
r.inconnu = [le(sc('3. BAIN'), [f('7', '9. AUTRE')], [noir]), le(sc('3. BAIN'), bains, [noir])];
r.liens = [le(sc('1. BAIN', '100'), [f('100', '2. LIT', 'c100'), f('101', '1. BAIN', 'c101')], [f('c100', '1. BAIN'), f('c101', '2. LIT')]),  // deux noms échangés sur MYM
  le(sc('2. LIT BLEU', '100'), [f('100', '2. LIT BLEU', 'c100')], [f('c100', '2. LIT BLEU ANCIEN'), f('n100', '2. LIT BLEU')]),       // réimporté sous son nom, l'ancien import renommé
  le(sc('2. LIT BLEU', '100'), [f('100', '2. LIT BLEU', 'c100')], [f('n100', '2. LIT BLEU'), f('c100', '2. LIT BLEU')])];              // deux fois le même nom : celui de ses photos
// la bibliothèque : jamais le dossier d'un script qui n'est pas dans la liste
D.scripts = [sc('2. LIT BLEU', '101'), { nom: '2. LIT BLEU 2026', vault: '100', marque: false }];
V = { dossiers: [f('101', '2. LIT BLEU ANCIEN', 'c101'), f('100', '2. LIT BLEU', 'c100')] };
r.autrui = [['oc', [f('c101', 'X'), f('c100', '2. LIT BLEU')]], ['mym', V.dossiers]].map(function (x) { B = { src: x[0], dossiers: x[1] }; return aProposer(B).map(id).join(); });
// le dossier ouvert reste dans le menu, même hors de la liste
D.scripts = [s2]; V = { dossiers: [{ id: '100', nom: neuf.nom }] }; B = { src: 'oc', dossiers: [dix, neuf], dossier: 'x' }; r.menu = aProposer(B).map(id).join();
console.log(JSON.stringify(r));"""
    r_ = subprocess.run(["node", "-e", prog_], capture_output=True, text=True)
    vu_ = json.loads(r_.stdout) if r_.returncode == 0 else {"erreur": r_.stderr[-300:]}
    ok("où s'ouvre le choix : OnlyChat pour une model reliée, le vault MYM sans clé, sans lien, et sur le marché US", vu_.get("ou") == ["oc", "mym", "mym", "oc", "mym"])
    ok("le dossier du script chez OnlyChat : celui qui porte le nom de son dossier MYM ; jamais « ANCIEN », ni celui qui n'a que le nom du script (l'ancienne version, importée avant)",
       vu_.get("ici") == ["n2", "", "n2", ""])
    ok("… le nom du script ne sert que si le site ne sait rien de son dossier MYM ; et pas s'il y en a deux de ce nom, à l'emoji près",
       vu_.get("sans") == ["s2", ""] and vu_.get("inconnu") == ["c101", ""])
    ok("la bibliothèque d'OnlyChat montre le dossier importé sous son nom du vault MYM", vu_.get("biblio") == ["n2"])
    ok("dossier renommé sur MYM après son import : retrouvé chez OnlyChat par son numéro, dans le choix et dans la bibliothèque",
       vu_.get("renomme") == ["n2", "", "", "n2"])
    ok("un nom fait seulement d'emojis n'ouvre pas le dossier d'un autre", vu_.get("emoji") == ["", "8"])
    ok("noms croisés : jamais le dossier d'OnlyChat d'un autre dossier du vault MYM, ni par le lien de ses photos ni par son nom", vu_.get("croise") == ["", "", ""])
    ok("deux dossiers à l'emoji près : chacun le sien, et aucun quand le site ne peut pas choisir", vu_.get("emojis") == ["", "c100", "c101", "c101", "", ""])
    ok("noms échangés, dossier réimporté, deux fois le même nom là-bas : le bon", vu_.get("liens") == ["c100", "n100", "c100"])
    ok("la bibliothèque ne montre pas le dossier d'un script hors de la liste, dans aucun des deux vaults", vu_.get("autrui") == ["c101", "101"])
    ok("… et le dossier ouvert reste dans son menu : sans lui, il portait le nom d'un autre", vu_.get("menu") == "x,n2")
    r_ = subprocess.run(["node", "-e", fonctions_("meme") + """
var oc = { src: 'oc', id: 'a', jumeau: '1' }, mym = { src: 'mym', id: '1', jumeau: 'a' };
console.log(JSON.stringify([meme(oc, { src: 'mym', id: '1' }), meme({ src: 'oc', id: 'a' }, mym), meme(oc, { src: 'oc', id: 'a' }), meme(oc, { src: 'mym', id: '2' }), meme({ src: 'oc', id: '1' }, { src: 'mym', id: '1' }), meme({ src: 'oc', id: 'b' }, oc)]));"""],
                        capture_output=True, text=True)
    ok("la même photo se reconnaît dans les deux vaults par son jumeau, jamais par un numéro pareil", r_.stdout.strip() == "[true,true,true,false,false,false]")
    # L'écran tel qu'il s'ouvre, avec un faux serveur qui répond quand on veut
    prog_ = "var SEULS = true, B, V, Vp, D, vue, T = { pasDansOC: 'PAS DANS OC', pasDeDossier: 'PAS DE DOSSIER', toutVault: 'TOUT', choisirDossier: 'CHOISIR', verifie: 'VERIFIE', pasAutant: '{a} ICI, {b} SUR MYM', change: 'CHANGE SUR MYM' };\n" + fonctions_(
        "dit", "plat", "horsOC", "surMp", "norme", "nu", "marque", "entierN", "parmi", "sien", "dansVault", "dunAutre", "chezOC", "duScript", "dabord", "trie", "aProposer", "q", "h", "options", "vaultPour", "dossiersOC", "charger", "ouvreVault",
        "ouvrirBiblio", "redis", "chercherVault") + """
function dessiner() {}
var M = [{ cle: 'emma', plateforme: 'mym', relie: true, onlychat: true }, { cle: 'of', plateforme: 'onlyfans', relie: true, onlychat: true }], appels;
var MYM = [{ id: '1', nom: '2. LIT NOUVEAU' }, { id: '2', nom: '9. BIKINI NOUVEAU' }], OC = [{ id: 'x', n: 5, nom: '10. LED ANCIEN' }, { id: 'n9', n: 4, nom: '9. BIKINI NOUVEAU' }];
var s2 = { nom: '2. LIT · ONLYCHAT', vault: '1', marque: true }, s9 = { nom: '9. BIKINI · ONLYCHAT', vault: '2', marque: true }, main = { nom: '30. MAIN · ONLYCHAT', vault: '', marque: true };
// `x` : ce que rendent les listes (une erreur en texte), et leur retard en ms
function api(u) {
  appels.push(u);
  var r = u.indexOf('vault?') === 0 ? [X.mym, X.tardMym] : u.indexOf('dossiers-onlychat?') === 0 ? [u.indexOf('frais=1') > 0 && X.frais || X.oc, X.tardOC] : [null, 0];
  return new Promise(function (oui, non) { setTimeout(function () {
    if (typeof r[0] === 'string') { non(new Error(r[0])); return; }
    var p = {}; u.split('?')[1].split('&').forEach(function (z) { p[z.split('=')[0]] = z.split('=')[1]; });
    oui(r[0] ? { dossiers: r[0] } : { suite: '', mym: p.src === 'oc' ? X.vuMym || null : undefined, medias: p.dossier === X.mort ? [] : [{ src: p.src, id: p.dossier + '-1' }] });
  }, r[1] || 0); });
}
var X;
function debut(x, scripts, model) { X = Object.assign({ mym: MYM, oc: OC }, x); appels = []; vue = 'edition'; B = { l: [], suite: '', sans: false }; D = { model: model || 'emma', models: M, cle: true, admin: true, medias: {}, scripts: scripts || [s2, s9, main] }; chercherVault(); }
// ce qu'on voit : l'onglet, le dossier ouvert, ses photos, la ligne, l'erreur, et le choix marqué dans le menu
function vu(o) { return [o.src, o.dossier, o.l.map(function (m) { return m.src + ':' + m.id; }).join(), o.note, o.erreur, (options(o).match(/<option value="[^"]*"( selected)?>[^<]*/g) || []).filter(function (y, i, l) { return y.indexOf(' selected') > 0 || (i === 0 && !o.dossier); }).map(function (y) { return y.replace(/.*>/, ''); }).join()].join('|'); }
function ouvre(s, x, model) { debut(x, [s2, s9, main], model); var o = { src: dabord(), l: [], suite: '', dossiers: null, pour: s, note: '' }; o.dossier = o.src === 'mym' ? dansVault(s) : ''; return ouvreVault(o, function () {}).then(function () { return o; }); }
(async function () {
  var r = {};
  r.la = vu(await ouvre(s9));
  r.lent = vu(await ouvre(s9, { tardMym: 60 }));
  r.absent = vu(await ouvre(s2));
  r.importe = vu(await ouvre(s2, { frais: OC.concat([{ id: 'n2', n: 3, nom: '2. LIT NOUVEAU' }]) }));
  r.vide = vu(await ouvre(s2, { oc: OC.concat([{ id: 'n2', n: 0, nom: '2. LIT NOUVEAU' }]) }));
  r.mort = [vu(await ouvre(s9, { mort: 'n9' })), vu(await ouvre({ nom: '10. LED ANCIEN · ONLYCHAT', vault: '', marque: true }, { mort: 'x' }))];
  r.nombre = []; for (var k = 0; k < 4; k++) { r.nombre.push(vu(await ouvre(s9, { vuMym: { ici: 4, n: [6, 4, 0, 4][k], change: k === 3 } }))); }
  var o = await ouvre(s2); o.src = 'oc'; o.dossiers = null; o.dossier = ''; await charger(o); r.onglet = vu(o);
  r.main = vu(await ouvre(main));
  r.panne = vu(await ouvre(s2, { oc: 'OC EN PANNE' }));
  r.mainPanne = vu(await ouvre(main, { oc: 'OC EN PANNE' }));
  r.mypulsPanne = vu(await ouvre(s9, { mym: 'MYPULS EN PANNE' }));
  r.muet = vu(await ouvre({ nom: '9. BIKINI NOUVEAU · ONLYCHAT', vault: '1', marque: true }, { mym: 'MYPULS EN PANNE' }));
  r.neuve = [vu(await ouvre(main, { oc: [] })), vu(await ouvre(s2, { oc: [] }))];
  // la liste des dossiers MYM lue à l'ouverture de la page est d'avant le dossier du script, ou MyPuls l'avait refusée
  async function tard(s, avant, model) { debut(avant, [s2, s9, main], model); await Vp; X.mym = MYM; var o = { src: dabord(), l: [], suite: '', dossiers: null, pour: s, note: '' }; o.dossier = o.src === 'mym' ? dansVault(s) : ''; await ouvreVault(o, function () {}); return vu(o); }
  M.push({ cle: 'us', plateforme: 'onlyfans', relie: false, onlychat: false });
  r.depasse = [await tard(s2, { mym: [MYM[1]] }), await tard(s2, { mym: [MYM[1]] }, 'us'), await tard(s9, { mym: 'MYPULS EN PANNE' })];
  r.efface = vu(await ouvre({ nom: '77. PARTI · ONLYCHAT', vault: '404', marque: true }));
  r.of = vu(await ouvre({ nom: '9. BIKINI NOUVEAU · ONLYCHAT', vault: '777', marque: true }, {}, 'of'));
  r.ofSans = vu(await ouvre({ nom: '8. AUTRE · ONLYCHAT', vault: '777', marque: true }, {}, 'of'));
  // un onglet touché pendant l'attente : la réponse en retard ne reprend pas la main
  debut({ tardOC: 40 }); o = { src: 'oc', l: [], suite: '', dossiers: null, dossier: '', pour: s2, note: '' }; var p = ouvreVault(o, function () {}); o.src = 'mym'; o.dossier = '2'; await charger(o); await p; r.touche = vu(o);
  // la bibliothèque : le nom du menu est toujours celui des photos, même si MyPuls répond le dernier
  async function biblio(x, scripts) { debut(x, scripts); vue = 'medias'; ouvrirBiblio(); await new Promise(function (f) { setTimeout(f, 200); }); return vu(B); }
  r.biblio = [await biblio({}, [s2, s9]), await biblio({ tardMym: 60 }, [s2, s9]), await biblio({ oc: 'OC EN PANNE' }, [s2, s9]), await biblio({ oc: [] }, [s2, s9]), await biblio({ mym: 'MYPULS EN PANNE' }, [s2, s9]), await biblio({}, [])];
  console.log(JSON.stringify(r));
})().catch(function (e) { console.error(e.stack); process.exit(1); });"""
    r_ = subprocess.run(["node", "-e", prog_], capture_output=True, text=True)
    vu_ = json.loads(r_.stdout) if r_.returncode == 0 else {"erreur": r_.stderr[-600:]}
    if "erreur" in vu_:
        print("   ", vu_)
    ok("le choix s'ouvre dans le vault OnlyChat au dossier du script, aussi quand MyPuls répond le dernier",
       vu_.get("la") == vu_.get("lent") == "oc|n9|oc:n9-1|||9. BIKINI NOUVEAU (4)")
    ok("… pas encore importé là-bas, ou encore vide : celui du vault MYM, et la ligne le dit",
       vu_.get("absent") == vu_.get("vide") == "mym|1|mym:1-1|PAS DANS OC||2. LIT NOUVEAU")
    ok("… refait là-bas sous un autre numéro, la liste gardée ouvrait un dossier vide : celui du vault MYM aussi ; sans dossier MYM, il reste ouvert",
       vu_.get("mort") == ["mym|2|mym:2-1|PAS DANS OC||9. BIKINI NOUVEAU", "oc|x||||10. LED ANCIEN (5)"])
    ok("pas le même nombre de médias des deux côtés : une ligne le dit",
       [x.split("|")[3] for x in vu_.get("nombre") or []][:3] == ["4 ICI, 6 SUR MYM", "", "4 ICI, 0 SUR MYM"] and all(x.startswith("oc|n9|") for x in vu_["nombre"]))
    ok("… le même nombre, mais changé sur MYM depuis l'import (une photo remplacée) : la ligne le dit aussi", [x.split("|")[3] for x in vu_.get("nombre") or []][3:] == ["CHANGE SUR MYM"])
    ok("… importé depuis que la liste a été gardée : elle est relue avant de dire le contraire", vu_.get("importe") == "oc|n2|oc:n2-1|||2. LIT NOUVEAU (3)")
    ok("jamais les photos d'un autre script : sans dossier à son nom, aucun n'est ouvert, le menu et la ligne demandent d'en choisir un",
       vu_.get("onglet") == vu_.get("main") == vu_.get("efface") == vu_.get("ofSans") == "oc|||PAS DE DOSSIER||CHOISIR")
    ok("OnlyChat en panne : le vault MYM et la raison, avec ou sans dossier ; MyPuls en panne : OnlyChat, et la raison",
       vu_.get("panne") == "mym|1|mym:1-1|OC EN PANNE||2. LIT NOUVEAU" and vu_.get("mainPanne") == "mym||mym:-1|OC EN PANNE||TOUT" and vu_.get("mypulsPanne") == "oc|||MyPuls||CHOISIR".replace("MyPuls", "MYPULS EN PANNE"))
    ok("… MyPuls en panne et un dossier au nom du script : il s'ouvre, avec une ligne qui demande de le vérifier", vu_.get("muet") == "oc|n9|oc:n9-1|VERIFIE||9. BIKINI NOUVEAU (4)")
    ok("vault OnlyChat encore tout vide : celui de MYM s'ouvre, au dossier du script ou en entier",
       vu_.get("neuve") == ["mym||mym:-1|||TOUT", "mym|1|mym:1-1|PAS DANS OC||2. LIT NOUVEAU"])
    ok("dossier créé depuis l'ouverture de la page (envoi du Drive), ou MyPuls en panne à ce moment-là : la liste est relue",
       vu_.get("depasse") == ["mym|1|mym:1-1|PAS DANS OC||2. LIT NOUVEAU", "mym|1|mym:1-1|||2. LIT NOUVEAU", "oc|n9|oc:n9-1|||9. BIKINI NOUVEAU (4)"])
    ok("OnlyFans : le dossier du même nom ; un onglet touché pendant l'attente garde la main",
       vu_.get("of") == "oc|n9|oc:n9-1|||9. BIKINI NOUVEAU (4)" and vu_.get("touche") == "mym|2|mym:2-1|||9. BIKINI NOUVEAU")
    b_ = vu_.get("biblio") or [""] * 6
    ok("la bibliothèque s'ouvre sur le dossier d'un script de la liste, et son menu porte le nom des photos montrées, MyPuls lent ou en panne",
       b_[0] == b_[1] == "oc|n9|oc:n9-1|||9. BIKINI NOUVEAU (4)" and b_[4] == "oc|x|oc:x-1|||10. LED ANCIEN (5)" and b_[5] == "oc|||||CHOISIR")
    ok("… OnlyChat en panne ou son vault vide : celui de MYM", b_[2] == "mym|1|mym:1-1|OC EN PANNE||2. LIT NOUVEAU" and b_[3] == "mym|1|mym:1-1|||2. LIT NOUVEAU")
    # l'envoi réel refusé : la page revenait à la fiche sans un mot
    r_ = subprocess.run(["node", "-e", "var T = { ceQuiPart: 'CE QUI PART', manquent: '{n} MANQUENT', envoye: 'PARTI', fermer: 'F', importer: 'I' }, D = { model: 'emma' }, E = { cle: 's', v: 1 }, dits = [], bouton = {}, tours = 0;\n"
                         + fonctions_("dit", "envoyer", "manque") + """
function versMp() { return false; }
function garder() { return Promise.resolve(); } function seul(f) { return Promise.resolve().then(f); } function etat() { tours++; return Promise.resolve(); } function lignesDiff() { return ''; }
function mot(t) { dits.push(t); } function faux(e) { dits.push(e.message); } function demander(t, x, b) { dits.push([x, b].join('|')); return new Promise(function () {}); }
function fenetre() { return { close: function () {}, querySelector: function () { return bouton; } }; }
var api = function (u, c) { return Promise.resolve(c.essai ? { changes: [{}] } : R); }, R = { manquent: 2, pourquoi: ['« LIT » : 5 dans le vault, 4 sur OnlyChat', 'autre'], dossier: '9', importer: false };
envoyer().then(function () { bouton.onclick(); return new Promise(function (f) { setTimeout(f, 20); }); }).then(function () { R = { envoye: true }; bouton.onclick(); return new Promise(function (f) { setTimeout(f, 20); }); }).then(function () { console.log(JSON.stringify([dits, tours])); });"""],
                        capture_output=True, text=True)
    ok("envoi refusé après « Ce qui part » : le nombre et chaque raison se voient, et la fiche se relit",
       r_.stdout.strip() and json.loads(r_.stdout) == [["2 MANQUENT « LIT » : 5 dans le vault, 4 sur OnlyChat · autre|F", "PARTI"], 2])
    # --- la copie MyPuls (31/12/2026) : ce que l'écran en dit, et ce qui part quand on clique
    base_ = """var T = {}, D = { model: 'm0', models: [{ cle: 'm0', plateforme: 'mym', onlychat: true }, { cle: 'm1', plateforme: 'onlyfans', onlychat: false }], mypuls: { ici: true, creer: false }, scripts: [] };
'po_pareil po_a_porter po_en_cours po_refus po_conflit po_absent po_sans_copie po_allume po_brouillon mp_pareil choixMpTitre choixMpTexte voirChoix mpJamais mpActif annuler envoye envoyePartout memeChose memeChoseMp mpDeja mpParti mpReessayer mpVoir mpEnvoyer mpAllume mpEteint mypuls'.split(' ').forEach(function (k) { T[k] = k; });
function s(porte, plus) { return Object.assign({ cle: 's', v: 7, nom: 'A', marque: true, oc_id: 'o', etat: 'pareil', mp: { id: '1', actif: false }, porte: Object.assign({ etat: 'pareil', raison: '', attend: false }, porte) }, plus); }
""" + fonctions_("h", "dit", "plat", "horsOC", "pastilleMp", "versMp", "allumeMp", "mpPart", "mpEnRoute", "attenteMp", "envoyer", "porter", "manque")
    r_ = subprocess.run(["node", "-e", base_ + """
function lu(x) { return x.replace(/<button[^>]*>/g, '[').replace(/<.button>/g, ']').replace(/<[^>]*>/g, '').trim(); }
var r = { past: [s({}), s({ etat: 'a_porter' }), s({ etat: 'a_porter', attend: true }), s({ etat: 'sans_copie' }, { mp: null }), s({ etat: 'refus', raison: 'dit "non"' })].map(pastilleMp).map(lu), titre: / title="dit &quot;non&quot;"/.test(pastilleMp(s({ etat: 'refus', raison: 'dit "non"' }))) };
r.vers = [versMp(s({})), versMp(s({}, { mp: null })), versMp(s({}, { marque: false })), versMp(s({}, { prive: true }))];
D.mypuls.creer = true; r.creer = [versMp(s({}, { mp: null })), lu(pastilleMp(s({ etat: 'sans_copie' }, { mp: null })))];
r.bande = [s({ etat: 'refus', raison: 'Étape 2 : <b>' }), s({ etat: 'allume', raison: 'rien ne part' }), s({ etat: 'a_porter', raison: 'changé' }), s({ etat: 'a_porter' }, { etat: 'a_envoyer' }), s({ etat: 'a_porter', attend: true }), s({}), s({ etat: 'conflit' }), s({ etat: 'refus' }, { oc_id: '' })].map(attenteMp).map(lu);
r.neuves = [s({ etat: 'brouillon', raison: 'x' }), s({ etat: 'brouillon' }, { etat: 'a_envoyer' }), s({ etat: 'brouillon', attend: true }), s({ etat: 'refus', raison: 'x', confirmer: true }), s({ etat: 'conflit' }, { choix_mp: [1] })].map(attenteMp).map(lu);
r.brouillon = pastilleMp(s({ etat: 'brouillon' }));
r.route = [[s({})], [s({}), s({ etat: 'en_cours' })], [s({ etat: 'sans_copie', attend: true })], [s({ etat: 'a_porter' })]].map(function (l) { D.scripts = l; return mpEnRoute(); });
D.mypuls.ici = false; r.ailleurs = [versMp(s({})), attenteMp(s({ etat: 'refus' }))]; D.mypuls.ici = true;
D.model = 'm1'; r.us = [versMp(s({})), lu(pastilleMp(s({}, { mp: { id: '1', etat: 'pareil' } })))];
console.log(JSON.stringify(r));"""], capture_output=True, text=True)
    vu_ = json.loads(r_.stdout or "{}")
    ok("copie MyPuls : chaque état a sa pastille ; dans la file, elle part ; pas de copie et rien qui la crée, rien n'est dit",
       vu_.get("past") == ["po_pareil", "po_a_porter", "po_en_cours", "", "po_refus"] and vu_.get("titre") is True and vu_.get("creer") == [True, "po_sans_copie"])
    ok("… elle suit un script relié ou à créer, jamais un script sans la marque, gardé ici, d'une model hors d'OnlyChat, ni depuis un poste",
       vu_.get("vers") == [True, False, False, False] and vu_.get("ailleurs") == [False, ""] and vu_.get("us") == [False, "mp_pareil"])
    ok("… l'éditeur propose de l'envoyer seulement quand elle attend la personne",
       vu_.get("bande") == ["po_refus Étape 2 : &lt;b&gt; [mpReessayer]", "po_allume  [mpVoir]", "mypuls changé [mpEnvoyer]", "", "", "", "", ""] and vu_.get("route") == [False, True, True, False])
    ok("… gardé ici sans être envoyé : dit, sans rouge, avec le bouton pour l'envoyer ; une étape jamais eue : « Voir et envoyer », pas « Réessayer » ; un choix à faire : son bouton",
       vu_.get("neuves") == ["po_brouillon  [mpEnvoyer]", "", "", "po_refus x [mpVoir]", "choixMpTitre choixMpTexte [voirChoix]"] and 'class="es brouillon"' in vu_.get("brouillon", "")
       and re.search(r"\.sco \.es\.brouillon[^{}]*\{color:var\(--j\)", Path(sc.__file__).with_name("scripts_app.css").read_text(encoding="utf-8")))
    r_ = subprocess.run(["node", "-e", base_ + """
var E, dits, parts, fen, X, choisi;
function garder() { return Promise.resolve(); } function seul(f) { return Promise.resolve().then(f); } function etat() { E = X.apres || E; return Promise.resolve(); } function lignesDiff(l) { return l.length; }
function mot(t, mal) { dits.push((mal ? '!' : '') + t); } function faux(e) { dits.push('!' + e.message); } function choixMp() { choisi++; }
function fenetre(x) { fen.push(/mpEnvoyer/.test(x) ? 'mp' : 'oc'); var b = {}; fenetre.b = b; fenetre.x = x; var f = fenetre.f = { close: function () { if (f.onclose) { f.onclose(); } }, querySelector: function () { return b; } }; return f; }
function api(u, c) { return Promise.resolve(c.essai ? { changes: X.oc || [] } : { envoye: true }); }
function agir(a, k, v) { if (v.essai) { return Promise.resolve({ porte: X.essai || E.porte, changes: X.mp || [], v: 7, confirmer: X.confirmer }); } parts.push(v); return X.rate ? Promise.reject(new Error(X.rate)) : Promise.resolve({ porte: X.rendu || { etat: 'a_porter', attend: true } }); }
function attends() { return new Promise(function (f) { setTimeout(f, 15); }); }
async function joue(x, clics) {
  X = x; E = x.avant; dits = []; parts = []; fen = []; choisi = 0;
  await envoyer(); await attends();
  for (var i = 0; i < clics; i++) { fenetre.b.onclick(); await attends(); }
  return [fen.join(), dits.join(), JSON.stringify(parts), choisi];
}
(async function () {
  var route = { etat: 'a_porter', attend: true }, on = { mp: { id: '1', actif: true } }, r = {};
  r.eteint = await joue({ avant: s({}), oc: [1], apres: s(route) }, 1);
  r.refuse = await joue({ avant: s({}), oc: [1], apres: s({ etat: 'refus', raison: 'x' }) }, 1);
  r.seulOC = await joue({ avant: s({ etat: 'sans_copie' }, { mp: null }), oc: [1] }, 1);
  r.allume0 = await joue({ avant: s({}, on), oc: [1], apres: s({ etat: 'allume' }, on), mp: [1] }, 1);
  r.allumeEnRoute = await joue({ avant: s({}, on), oc: [1], apres: s({ etat: 'en_cours' }, on), mp: [1] }, 1);       // (le site regarde encore là-bas)
  r.allume1 = await joue({ avant: s({}, on), oc: [1], apres: s({ etat: 'allume' }, on), mp: [1] }, 2);
  r.vieux = await joue({ avant: s({}, on), oc: [1], apres: s({ etat: 'allume' }, on), mp: [1], rate: 'recharge' }, 2);
  r.bleues = await joue({ avant: s({}), essai: { etat: 'a_porter' }, mp: [1] }, 0);
  r.bleuesRefus = await joue({ avant: s({}), essai: { etat: 'a_porter' }, mp: [1], rendu: { etat: 'refus', raison: 'x' } }, 0);
  r.rien = await joue({ avant: s({}) }, 0);
  r.rienSeulOC = await joue({ avant: s({ etat: 'sans_copie' }, { mp: null }) }, 0);
  r.conflit = await joue({ avant: s({ etat: 'conflit' }, { choix_mp: [1] }) }, 0);
  r.efface = await joue({ avant: s({ etat: 'absent' }) }, 0);
  var jamais = { etat: 'refus', raison: 'x', confirmer: true };
  r.jamais0 = await joue({ avant: s(jamais), essai: jamais, confirmer: true, mp: [1] }, 0);
  r.jamaisDit = /mpJamais/.test(fenetre.x) && !/mpActif/.test(fenetre.x);
  r.jamais1 = await joue({ avant: s(jamais), essai: jamais, confirmer: true, mp: [1] }, 1);
  r.jamaisApres = await joue({ avant: s({}), oc: [1], apres: s(jamais), essai: jamais, confirmer: true, mp: [1] }, 2);
  r.annule = await joue({ avant: s({}, on), oc: [1], apres: s({ etat: 'allume' }, on), mp: [1] }, 1);
  fenetre.f.close(); await attends(); r.annule.push(JSON.stringify(parts));
  r.allumePareil = await joue({ avant: s({ etat: 'refus' }, on), mp: [] }, 0);
  console.log(JSON.stringify(r));
})();"""], capture_output=True, text=True)
    vu_ = json.loads(r_.stdout or "{}")
    ok("enregistrer et envoyer partout : OnlyChat d'abord, la copie MyPuls ensuite sans autre question ; refusée, l'écran ne dit pas qu'elle part",
       vu_.get("eteint") == ["oc", "envoye,envoyePartout", "[]", 0] and vu_.get("refuse") == ["oc", "envoye", "[]", 0] and vu_.get("seulOC") == ["oc", "envoye", "[]", 0])
    ok("… allumé sur MyPuls : ce qui y change est montré, et rien n'y part avant le deuxième clic, qui ne vaut que pour cette version",
       vu_.get("allume0") == vu_.get("allumeEnRoute") == ["oc,mp", "envoye", "[]", 0] and vu_.get("allume1") == ["oc,mp", "envoye,mpParti", '[{"confirme":true,"v":7}]', 0] and vu_.get("vieux") == ["oc,mp", "envoye,!recharge", '[{"confirme":true,"v":7}]', 0])
    ok("… une étape que le site n'a jamais eue : la même fenêtre s'ouvre, le dit, et l'envoi confirme la version montrée (« Réessayer » recevait le même refus sans fin)",
       vu_.get("jamais0") == ["mp", "", "[]", 0] and vu_.get("jamaisDit") is True and vu_.get("jamais1") == ["mp", "memeChoseMp", '[{"confirme":true,"v":7}]', 0]
       and vu_.get("jamaisApres") == ["oc,mp", "envoye,mpParti", '[{"confirme":true,"v":7}]', 0])
    ok("… fermée sans envoyer : la version montrée est oubliée", vu_.get("annule") == ["oc,mp", "envoye", "[]", 0, '[{"annule":true,"v":7}]'])
    ok("… rien de neuf pour OnlyChat, mais une ligne bleue de plus : elle part sur MyPuls, ou l'écran dit que non",
       vu_.get("bleues") == ["", "memeChoseMp", '[{"v":7}]', 0] and vu_.get("bleuesRefus") == ["", "!po_refus", '[{"v":7}]', 0]
       and vu_.get("rien") == ["", "memeChose", "[]", 0] and vu_.get("rienSeulOC") == ["", "memeChose", "[]", 0])
    ok("… deux versions, ou effacé là-bas : rien ne part, l'écran le dit et ouvre le choix",
       vu_.get("conflit") == ["", "!po_conflit", "[]", 1] and vu_.get("efface") == ["", "!po_absent", "[]", 0] and vu_.get("allumePareil") == ["", "memeChoseMp", '[{"v":7}]', 0])
    ok("les textes de la copie MyPuls existent dans les deux langues",
       all(js_.count(f"{k_}: '") == 2 for k_ in "po_pareil po_a_porter po_en_cours po_refus po_conflit po_absent po_sans_copie po_allume po_brouillon mpJamais mpCreer mpCreerAide mpCreerOui mpCrees mpMaj mpIncomplet mpVa mpCreerNon mpCreerNonTexte envoyerPartout garderIci envoyePartout memeChoseMp mpDeja mpParti mpCeQuiPart mpActif mpEnvoyer mpReessayer mpVoir ordre bleueAjout bleueRetrait bleueChange bleuePlace memesMedias autreMedia autresMedias mediasFlous dontNeufs apresPlus apresMoins apresOrdre".split()))
    # les vrais textes, dans les deux langues : la fenêtre des différences, et celle de l'interrupteur
    i_, k_ = js_.index("  var FR_T = {"), js_.index("  var T = EN ? EN_T : FR_T;")
    creer_ = js_[js_.index("'mp-creer': function () {") + len("'mp-creer': "):js_.index("\n    prive: function () {")].rstrip().rstrip(",")
    prog_ = js_[i_:k_] + "var T, r = [];\n" + fonctions_("h", "dit", "sous", "court", "lignesDiff", "numero", "enOrdre") + """
var sens = 1, EN = false, vu;
function lu(x) { return x.replace(/<del>/g, '-').replace(/<ins>/g, '+').replace(/<.(b|p|del|ins|div)>/g, '|').replace(/<[^>]*>/g, ''); }
function seul() {} function agir() {}
function demander(titre, texte) { vu = texte; return Promise.resolve(); }
var long = Array(60).join('mot '), l = [
  { ou: 1, quoi: 'bleue', avant: 'tu aimes ?', apres: 'encore ?' }, { ou: 0, quoi: 'bleue', avant: '', apres: 'hé' }, { ou: 2, quoi: 'bleue', avant: 'parti', apres: '' },
  { ou: 2, quoi: 'bleue_place', avant: 1, apres: 2, texte: 'bouge' }, { ou: 0, quoi: 'ordre', avant: '', apres: '' }, { ou: 1, quoi: 'medias', avant: 1, apres: 1, neufs: 1 },
  { ou: 1, quoi: 'medias', avant: 2, apres: 2, neufs: 0 }, { ou: 1, quoi: 'medias', avant: 3, apres: 2, neufs: 1 }, { ou: 1, quoi: 'medias', avant: 1, apres: 2, neufs: 1 }, { ou: 1, quoi: 'message', avant: long + 'fin', apres: long + 'autre' }];
var P = function (nom, porte, mp) { return { nom: nom, marque: true, oc_id: 'o', etat: 'pareil', mp: mp, porte: porte }; };
var D = { mypuls: { creer: false }, scripts: [P('1. NEUF', { etat: 'sans_copie' }, null), P('2. DEJA', { etat: 'a_porter' }, { id: 1 }), P('3. BROUILLON', { etat: 'brouillon', brouillon: true }, { id: 2 }), P('4. BROUILLON NEUF', { etat: 'sans_copie', brouillon: true }, null)] };
[FR_T, EN_T].forEach(function (x) { T = x; (""" + creer_ + """)(); r.push([l.map(function (y) { return lu(lignesDiff([y])); }), vu]); });
l = sc_; r.push([FR_T, EN_T].map(function (x) { T = x; return l.map(function (y) { return lu(lignesDiff([y])); }); }));
console.log(JSON.stringify(r));"""
    # un après-média par ligne : ajouté, retiré, réécrit, retouché (délai, photo), changé de place
    ap_ = lambda *l: {**sc._vide("x"), "etapes": [{**sc._etape("m", 5), "apres": [{"id": "", "texte": t_, "delai": n_, "medias": [{"src": "oc", "id": k_} for k_ in m_]} for t_, n_, m_ in l]}]}
    sc_ = (sc.differences(ap_(("un", 10, ""), ("parti d'ici", 20, "a"), ("trois", 30, "b")), ap_(("un", 15, ""), ("trois", 30, "c"), ("quatre", 40, ""), ("cinq", 50, "")))
           + sc.differences(ap_(("un", 10, ""), ("deux", 20, "")), ap_(("deux", 20, ""), ("un", 10, ""))) + sc.differences(ap_(("un", 10, "")), ap_(("tout autre chose", 10, ""))))
    prog_ = prog_.replace("sc_;", json.dumps(sc_) + ";")
    r_ = subprocess.run(["node", "-e", prog_], capture_output=True, text=True)
    fr_, en_, ap_ = json.loads(r_.stdout or "[[[],\"\"],[[],\"\"],[[],[]]]")
    if r_.returncode:
        print(r_.stderr[-900:])
    ok("la fenêtre dit le texte des lignes bleues avec leur étape, celle qui change de place, l'ordre, et une photo remplacée ne se lit pas « 1 → 1 »", fr_[0][:9] == [
        "Après l’étape 1 · message changé|-tu aimes ?|+encore ?|||", "Avant de commencer · message ajouté|+hé|||", "Après l’étape 2 · message retiré|-parti|||",
        "message déplacé|bouge|-Après l’étape 1|+Après l’étape 2|||", "L’ordre des messages change|||", "Étape 1 · Médias|-1 média|+1 média : 1 remplacé par un autre|||",
        "Étape 1 · Médias|-2 médias|+2 médias : les mêmes, dans un autre ordre|||", "Étape 1 · Médias|-3 médias|+2 médias, dont 1 en plus ou à la place|||", "Étape 1 · Médias|-1 média|+2 médias|||"])
    ok("… chaque message d'après en entier, avec son délai et ses médias : jamais un simple compte", ap_[0] == [
        "Étape 1 · Message d’après retiré|-parti d&#39;ici · après 20 s · 1 média|||", "Étape 1 · Message d’après|-un · après 10 s|+un · après 15 s|||",
        "Étape 1 · Message d’après|-trois · après 30 s · 1 média|+trois · après 30 s · 1 média (1 média : 1 remplacé par un autre)|||",
        "Étape 1 · Message d’après ajouté|+quatre · après 40 s|||", "Étape 1 · Message d’après ajouté|+cinq · après 50 s|||", "Étape 1 · L’ordre des messages d’après change|||",
        "Étape 1 · Message d’après|-un · après 10 s|+tout autre chose · après 10 s|||"] and len(ap_[1]) == 7 and not any(x_ in " ".join(ap_[1]) for x_ in ("undefined", "après", "média")))
    ok("… un long texte est coupé autour de ce qui change", len(fr_[0]) == 10 and len(fr_[0][9]) < 420 and "fin|" in fr_[0][9] and "autre|" in fr_[0][9] and fr_[0][9].count("…") == 2)
    ok("… et en anglais aussi", len(en_[0]) == 10 and not any(x_ in " ".join(en_[0]) for x_ in ("undefined", "étape", "Étape", "médias")))
    ok("la copie automatique : la phrase est vraie (un message retiré ici l'est aussi là-bas), ce qui est créé et ce qui est mis à jour sont séparés, sans les brouillons",
       "Rien n’y est effacé" not in fr_[1] and "retiré ici l’est aussi là-bas" in fr_[1] and "Créés tout de suite, éteints (1) : 1. NEUF." in fr_[1].split("\n") and "Mis à jour tout de suite (1) : 2. DEJA." in fr_[1].split("\n")
       and "BROUILLON" not in fr_[1] and "Nothing is deleted" not in en_[1] and "Updated right away (1): 2. DEJA." in en_[1].split("\n"))
    # l'éditeur ouvert pendant la copie : un choix qui apparaît alors donne son bouton
    r_ = subprocess.run(["node", "-e", base_ + fonctions_("suivreMp", "choixMp") + """
var vue = 'edition', touche = true, z = { mp: {}, mpa: {} }, fait = [], clic;
var root = { querySelector: function (x) { return x === '[data-mp]' ? z.mp : z.mpa; } }, neuf = s({ etat: 'conflit' }, { choix_mp: [1] });
var E = s({ etat: 'en_cours' });
function q() { return ''; } function interMp() { return ''; } function trouver() { return D.scripts[0]; } function lignesDiff() { return ''; } function etat() { return Promise.resolve(); }
function api() { return Promise.resolve({ model: 'm0', scripts: [neuf], mypuls: D.mypuls }); } function seul(f) { return Promise.resolve().then(f); }
function garder() { fait.push('garder'); return Promise.resolve(); } function agir(a, k, v) { fait.push(a + ':' + v); return Promise.resolve({}); }
function fenetre() { return { close: function () {}, addEventListener: function (n, f) { clic = f; } }; }
suivreMp().then(function () { choixMp(); clic({ target: { closest: function () { return { dataset: { g: 'site' } }; } } }); return new Promise(function (f) { setTimeout(f, 15); }); })
  .then(function () { console.log(JSON.stringify([/data-a="choix-mp"/.test(z.mpa.innerHTML), !!E.choix_mp, fait])); });"""], capture_output=True, text=True)
    ok("un choix apparu pendant la copie, l'éditeur ouvert : son bouton est là sans recharger ; ce qui était tapé s'enregistre avant de trancher",
       r_.stdout.strip() and json.loads(r_.stdout) == [True, True, ["garder", "garder_mp:site"]])
ok("le choix compare par jumeau partout (tuile, clic, ajout) ; ▶ ouvre la vidéo de l'onglet montré, dans les deux vaults",
   choix_.count("meme(") == 5 and "pris.push(x)" in choix_ and "y.src === x.src" not in choix_ and "grand(b.dataset.s, b.dataset.vl," in choix_ and "src === 'mym'" not in js_.split("function grand(src, id, vu)")[1].split("\n  }")[0])

# --- les deux vaults, côté serveur : des lectures seulement (l'envoi n'est pas touché ici)
QUI.update(auth=True, admin=True, onglets=None)
a_zero()
MP_PANNE.clear()


def ouvre_(src, dos):
    with contextlib.redirect_stdout(io.StringIO()) as dit_:
        r_ = c.get(f"/scripts/medias?m=emma&src={src}&dossier={dos}")
    ouvre_.dit = dit_.getvalue()
    return r_.status_code, {x["id"]: x.get("jumeau") for x in r_.get_json().get("medias") or []}


def pose_(p="ov", dos="d196", n=6, nom="196. 🌛 LIT VERT", mym=True):
    """Le dossier « 196 » d'OnlyChat, fait de fiches neuves."""
    F.dossiers_medias[:] = [x for x in F.dossiers_medias if x["id"] not in ("d196", "d199")] + [{"id": dos, "name": nom, "mediaCount": n, "fromMym": mym}]
    F.medias[dos] = [F.fiche(f"{p}{i}", i, n, {2: 12, 4: 40}.get(i)) for i in range(n)]
    sc._CACHE.clear()


def oublie_():
    sc._ecrire("emma", {**sc.lire("emma"), "paires": {}, "apparies": {}})
    sc._CACHE.clear(), sc._JUMELLES.clear()


def fiche_():
    """Ce que l'envoi lira : les paires gardées et le relevé des dossiers."""
    d_ = sc.lire("emma")
    return d_["paires"], d_["apparies"]


def script_(medias, nom="196. 🌛 LIT VERT · ONLYCHAT", vault="9600"):
    """Un script d'une étape, avec ces médias (« oc:ov0 », « mym:96001 »)."""
    sid_ = sc.ajouter("emma", nom, vault)["cle"]
    post("enregistrer", m="emma", cle=sid_, script={**sc.lire("emma")["scripts"][sid_], "etapes": [{**sc._etape("texte", 9), "medias": [dict(zip(("src", "id"), x.split(":"))) for x in medias]}]})
    return sid_


def part_(sid_):
    """« Envoyer », comme la page : l'essai, puis pour de vrai. Rend le refus, ou les photos arrivées là-bas."""
    v_ = sc.lire("emma")["scripts"][sid_]["v"]
    r_ = [post("envoyer", m="emma", cle=sid_, v=v_, essai=e_)[1] for e_ in (True, False)][1]
    if not r_.get("envoye"):
        return r_.get("pourquoi") or r_.get("erreur")
    return F.scripts[sc.lire("emma")["scripts"][sid_]["oc_id"]]["steps"][0]["mediaOrder"]


def sans_lien_():
    """Ouvre le dossier : les photos sont là, sans jumelle, et la fiche n'a rien noté."""
    sc._JUMELLES.clear()
    r_ = ouvre_("oc", "d196")
    return r_[0] == 200 and len(r_[1]) == len(F.medias["d196"]) and set(r_[1].values()) == {None} and fiche_() == ({}, {})


MP_DOSSIERS["9600"] = ("196. 🌛 LIT VERT", [(f"9600{i}", {2: "00:12", 4: "00:40"}.get(i, ""), i) for i in range(6)])
pose_()
deux_, rien_ = {f"ov{i}": f"9600{i}" for i in range(6)}, {f"ov{i}": None for i in range(6)}
ok("un dossier d'OnlyChat s'ouvre : chaque photo dit le numéro de la même dans le vault MYM, et la fiche ne bouge pas", ouvre_("oc", "d196") == (200, deux_) and fiche_() == ({}, {}))
MP_APPELS.clear()
ok("… la fois d'après ne redemande rien à MyPuls", ouvre_("oc", "d196") == (200, deux_) and not MP_APPELS)
ok("… et le vault MYM dit celui d'OnlyChat", ouvre_("mym", "9600") == (200, {v: k for k, v in deux_.items()}))
DECRITS.clear()
QUOTA[0] = 99
sid_ = sc.ajouter("emma", "196. 🌛 LIT VERT · ONLYCHAT", "9600")["cle"]
s_ = sc.lire("emma")["scripts"][sid_]
post("enregistrer", m="emma", cle=sid_, script={**s_, "etapes": [{**sc._etape("texte", 9), "medias": [{"src": "oc", "id": "ov0"}, {"src": "oc", "id": "ov3"}]}]})
r_ = post("agir", m="emma", action="decrire", cle=sid_)
ok("… « Écrire avec l'IA » voit donc les photos choisies dans le vault OnlyChat", r_[0] == 200 and r_[1]["sans"] == 0 and DECRITS == {"96000", "96003"})
a_zero()
# ouvrir le choix ne doit rien changer à ce que l'envoi enverra : les paires écrites en l'ouvrant faisaient partir les anciennes photos (relecture du 31/12/2026)
sid_ = script_(["mym:96001", "mym:96002"])
ouvre_("oc", "d196"), pose_("ow")
ok("choix ouvert, dossier refait là-bas, premier envoi : les photos d'aujourd'hui partent", part_(sid_) == ["ow1", "ow2"])
avant_ = fiche_()
pose_("ox")
neufs_ = {f"ox{i}": f"9600{i}" for i in range(6)}
ok("dossier relié par cet envoi, puis refait : l'ouvrir retrouve chaque photo dans les deux vaults, et la fiche ne bouge pas",
   ouvre_("oc", "d196") == (200, neufs_) and ouvre_("mym", "9600") == (200, {v: k for k, v in neufs_.items()}) and fiche_() == avant_ and set(avant_[0].values()) == {f"ow{i}" for i in range(6)})
a_zero()
sid_ = script_(["oc:ov1", "mym:96002"])
ouvre_("oc", "d196"), pose_("ow")
F.appels.clear()
ok("photo choisie dans le vault OnlyChat, dossier refait ensuite : l'envoi est refusé et dit l'étape, rien ne part",
   part_(sid_)[0].startswith("étape 1 : ces médias n'existent plus sur OnlyChat") and "onglet « Vault OnlyChat »" in part_(sid_)[0] and not ecrits())
a_zero()
pose_()
sid_ = script_(["oc:ov1", "mym:96002"])
F.sans_lot = True
r_ = part_(sid_)
F.sans_lot = False
ok("OnlyChat refuse la vérification des médias : une phrase en français, rien ne part, et l'envoi d'après passe",
   r_ == "OnlyChat n'a pas voulu dire si les médias de ce script existent encore. Rien n'est parti : réessaie dans une minute." and part_(sid_) == ["ov1", "ov2"])
a_zero()
# une vidéo encore sans durée à l'ouverture (juste après l'import) : l'envoi de la minute d'après n'a pas à payer ce refus
pose_()
F.medias["d196"][2] = {**F.medias["d196"][2], "duration": None}
sid_ = script_(["mym:96001"])
r_ = ouvre_("oc", "d196")
pose_()
ok("ouvert trop tôt après l'import : sans jumelles, et l'envoi d'après passe", set(r_[1].values()) == {None} and part_(sid_) == ["ov1"])
a_zero()
# la même photo rangée dans deux dossiers du vault, importés tous les deux
MP_DOSSIERS["9602"] = ("198. DOUCHE VERTE", [("96001", "", 1), ("96020", "", 2), ("96022", "", 3)])
F.dossiers_medias.append({"id": "d198", "name": "198. DOUCHE VERTE", "mediaCount": 3, "fromMym": True})
F.medias["d198"] = [F.fiche(f"ou{i}", i, 3) for i in range(3)]
sc._CACHE.clear()
sid_ = script_(["mym:96020"], "198. DOUCHE VERTE · ONLYCHAT", "9602")
ouvre_("oc", "d196")
ok("ouvrir le choix d'un dossier ne bloque pas l'envoi d'un autre qui partage une photo", part_(sid_) == ["ou1"])
MP_DOSSIERS.pop("9602"), F.medias.pop("d198")
F.dossiers_medias[:] = [x for x in F.dossiers_medias if x["id"] != "d198"]
a_zero()
oublie_()
pose_()
d_ = sc.lire("emma")
d_["apparies"]["9600"] = refus_ = {"oc": "d196", "nom": "196", "vu": [6, 6], "refus": "importé en plusieurs fois", "essais": 1, "le": time.time() - 9999, "par_ici": [], "ids": ["96000"], "chez": "d196", "faits": 0}
sc._ecrire("emma", d_)
ok("dossier déjà refusé à l'envoi : l'ouvrir n'est pas un essai de plus, son relevé ne bouge pas", ouvre_("oc", "d196") == (200, deux_) and fiche_() == ({}, {"9600": refus_}))
oublie_()
d_ = sc.lire("emma")
d_["apparies"]["777"] = {"oc": "d196", "chez": "d196", "vu": [6, 6], "refus": "", "par_ici": ["7770"], "faits": 1}
sc._ecrire("emma", d_)
ok("dossier d'OnlyChat déjà relié à un autre du vault (renommé depuis) : ses photos ne sont pas prises pour celles du nouveau", ouvre_("oc", "d196") == (200, rien_) and "9600" not in fiche_()[1])
oublie_()
pose_(n=5)
ok("pas le même nombre des deux côtés (import pas fini) : rien n'est noté", sans_lien_())
pose_()
MP_DOSSIERS["9601"] = ("196. 🌙 LIT VERT", [("96010", "", 1)])
ok("deux dossiers de ce nom dans le vault MYM : rien n'est noté", sans_lien_())
MP_DOSSIERS.pop("9601")
pose_()
F.dossiers_medias.append({"id": "d199", "name": "196. LIT VERT", "mediaCount": 1, "fromMym": True})
ok("… ou chez OnlyChat : pareil", sans_lien_())
pose_(mym=False)
ok("dossier d'OnlyChat qui ne vient pas du vault MYM : pareil", sans_lien_())
pose_()
MP_PANNE[:] = [("list_media", "MyPuls ne répond pas")]
sc._JUMELLES.clear()
ok("MyPuls en panne : le dossier s'ouvre quand même, sans jumeaux, et le journal le dit",
   ouvre_("oc", "d196") == (200, rien_) and "196. 🌛 LIT VERT" in ouvre_.dit and "MyPuls ne répond pas" in ouvre_.dit and not sc.lire("emma")["apparies"])
MP_PANNE.clear()
garde_, sc._apparier_dossier, sc.JUMELER_S = (sc._apparier_dossier, getattr(sc, "JUMELER_S", 4.0)), (lambda *a, **k: (lents_.append(1), time.sleep(.8))), .1
lents_, t_ = [], time.time()
r_ = [ouvre_("oc", "d196"), ouvre_("oc", "d196")]
ok("MyPuls lent : la fenêtre ne l'attend pas, et rouvrir n'en lance pas un deuxième", r_ == [(200, rien_)] * 2 and time.time() - t_ < .7 and lents_ == [1])
time.sleep(.9)
sc._apparier_dossier, sc.JUMELER_S = garde_
ok("… l'attente est de 4 secondes au plus", sc.JUMELER_S == 4.0)


# Autant de photos des deux côtés, mais pas les mêmes : le choix montrait l'ancienne version sans un mot, et elle partait
def mym_de_(dos="d196"):
    with contextlib.redirect_stdout(io.StringIO()) as dit_:
        r_ = c.get(f"/scripts/medias?m=emma&src=oc&dossier={dos}").get_json()
    mym_de_.dit = dit_.getvalue()
    return r_["mym"], len(r_["medias"])


a_zero()
oublie_()
pose_()
intact_, meme_ = MP_DOSSIERS["9600"], {"ici": 6, "n": 6, "change": False}
remplacee_ = (intact_[0], intact_[1][1:] + [("96099", "", 9, "2026-12-31")])
r_ = [mym_de_()]
MP_DOSSIERS["9600"] = remplacee_
sc._CACHE.clear()
r_.append(mym_de_())
ok("une photo remplacée sur MYM après l'import, autant des deux côtés : la page l'apprend ; rien de changé, elle n'en dit rien",
   r_ == [(meme_, 6), ({**meme_, "change": True}, 6)] and fiche_() == ({}, {}))
# tout est relié depuis un premier envoi, et le dossier renommé sur MYM : retrouvé par son lien
d_ = sc.lire("emma")
d_["paires"], d_["apparies"] = {v: k for k, v in deux_.items()}, {"9600": {"oc": "d196", "chez": "d196", "nom": "196", "vu": [6, 6], "refus": "", "par_ici": list(deux_.values()), "faits": 6}}
sc._ecrire("emma", d_)
MP_DOSSIERS["9600"] = ("196. LIT VERT NOUVEAU", remplacee_[1])
sc._CACHE.clear()
MP_APPELS.clear()
r_ = mym_de_()
ok("… pareil quand tout était déjà relié et le dossier renommé, sans relire ses photos chez MyPuls",
   r_ == ({**meme_, "change": True}, 6) and [n for n, _ in MP_APPELS] == ["list_media_collections"])
MP_DOSSIERS["9600"] = (intact_[0], intact_[1] + [("96099", "", 9, "2026-12-31")])
sc._CACHE.clear()
ok("… une photo ajoutée : les deux nombres", mym_de_()[0] == {"ici": 6, "n": 7, "change": False})
oublie_()
MP_DOSSIERS["9601"] = ("196. 🌙 LIT VERT", [("96010", "", 1)])
ok("… deux dossiers de ce nom sur MYM : rien n'en est dit", mym_de_()[0] is None)
MP_DOSSIERS.pop("9601")
MP_DOSSIERS["9600"] = remplacee_
sc._CACHE.clear(), sc.vault(sc.model("emma"))
sc._CACHE["vault-emma"] = (time.time() - 9999, sc._CACHE["vault-emma"][1])
MP_PANNE[:] = [("list_media_collections", "MyPuls ne répond pas")] * 3
r_ = mym_de_()
MP_PANNE.clear()
ok("… MyPuls en panne : la liste d'avant sert, le dossier s'ouvre et le journal le dit", r_ == ({**meme_, "change": True}, 6) and "pas relus" in mym_de_.dit)
garde_, lents_, t_ = (sc._MYPULS, sc.JUMELER_S), [], time.time()
sc._MYPULS, sc.JUMELER_S = (lambda o, a: (lents_.append(o), time.sleep(.8), {"collections": []})[2]), .1
sc._CACHE.pop("vault-emma"), sc._JUMELLES.clear()
r_ = [mym_de_(), mym_de_()]
ok("… MyPuls lent : l'ouverture ne l'attend pas, et rouvrir ne le redemande pas", r_ == [(None, 6)] * 2 and time.time() - t_ < .75 and lents_.count("list_media_collections") <= 2)
time.sleep(.9)
sc._MYPULS, sc.JUMELER_S = garde_
MP_DOSSIERS["9600"] = intact_
oublie_()
pose_()


def oc_de_(**vu_):
    d_ = sc.lire("emma")
    d_["apparies"] = {"9600": vu_} if vu_ else {}
    sc._ecrire("emma", d_)
    return {x["id"]: x["oc"] for x in c.get("/scripts/vault?m=emma").get_json()["dossiers"]}["9600"]


ok("chaque dossier du vault MYM dit le sien chez OnlyChat, seulement quand ses photos y sont reliées",
   [oc_de_(), oc_de_(oc="d196", chez="d196", faits=0, refus="6 dans le vault, 5 sur OnlyChat", par_ici=[]), oc_de_(oc="d9", chez="d196", faits=2, refus="renommé", par_ici=["96000"]),
    oc_de_(oc="d196", faits=6, refus=""), oc_de_(oc="d196", faits=2, refus="un autre dossier")] == ["", "", "d196", "d196", ""])
oublie_()
# la liste des dossiers d'OnlyChat en panne : celui qu'on ouvre se montre quand même
F.f_list_folders = lambda a: (_ for _ in ()).throw(ValueError("en panne"))
sc._CACHE.clear(), sc._JUMELLES.clear()
r_ = ouvre_("oc", "d196")
del F.f_list_folders
ok("la liste des dossiers d'OnlyChat en panne : les photos de celui-ci se montrent quand même", r_ == (200, rien_))
# ouvert pendant son import : la liste de ses photos est gardée dix minutes
pose_()
l_, F.medias["d196"] = F.medias["d196"], []
r_ = [ouvre_("oc", "d196")]
F.medias["d196"] = l_
r_.append(ouvre_("oc", "d196"))
q_ = sc._CACHE["ocm-emma-d196"]
sc._CACHE["ocm-emma-d196"] = (q_[0] - 30, q_[1])
ok("dossier ouvert pendant son import : ses photos sont relues dès que la liste gardée a plus de 20 secondes", r_ == [(200, {}), (200, {})] and set(ouvre_("oc", "d196")[1]) == set(rien_))


def dossiers_(suite=""):
    return [x["id"] for x in c.get("/scripts/dossiers-onlychat?m=emma" + suite).get_json()["dossiers"]]


sc._CACHE.clear()
avant_ = dossiers_()
F.dossiers_medias.append({"id": "d197", "name": "77. NEUF", "mediaCount": 1, "fromMym": True})
F.medias["d197"] = [F.fiche("on0", 0, 1)]
juste_ = dossiers_("&frais=1")                 # la liste vient d'être lue : pas redemandée à chaque clic
q_, l_ = sc._CACHE["ocd-emma"]
sc._CACHE["ocd-emma"] = (q_ - 30, l_)
ok("un dossier importé chez OnlyChat à l'instant : la liste gardée ne le voit pas, « frais » la relit si elle a plus de 20 secondes",
   "d197" not in avant_ + juste_ + dossiers_() and "d197" in dossiers_("&frais=1"))
F.dossiers_medias.append({"id": "d198", "name": "78. NEUF", "mediaCount": 1, "fromMym": True})
F.medias["d198"] = [F.fiche("om0", 0, 1)]
avant_ = dossiers_()
relire()
ok("… et le bouton « relire » aussi", "d198" not in avant_ and "d198" in dossiers_())
sc._CACHE["ocm-emma-d196"] = sc._CACHE["ocm-lola-x"] = (time.time(), [])
post("importer", m="emma", dossier="900")
ok("… et l'import demandé depuis le site, sans toucher aux listes d'une autre model", "ocd-emma" not in sc._CACHE and "ocm-emma-d196" not in sc._CACHE and "ocm-lola-x" in sc._CACHE)
F.dossiers_medias[:] = [x for x in F.dossiers_medias if x["id"] not in ("d197", "d198", "d199", "d196")]
for k_ in ("d197", "d198", "d196"):
    F.medias.pop(k_, None)
MP_DOSSIERS.pop("9600")
sc._CACHE.clear()
a_zero()
oc._PASSAGES.clear()             # ces lectures ne comptent pas dans la minute de la suite

# --- photos déposées à la même seconde : leur ordre ne prouve rien, leur image si (31/12/2026 : 7 photos du DÉCEMBRE d'Emma)
def photo_(n, carre=False):
    """La photo numéro `n` : entière chez OnlyChat ; chez MyPuls un carré de 150 points pris au milieu, plus compressé."""
    import random
    from PIL import ImageOps
    al_ = random.Random(n)
    im_ = Image.new("L", (6, 8))
    im_.putdata([al_.randrange(256) for _ in range(48)])
    im_ = im_.resize((720, 960), Image.BICUBIC).convert("RGB")
    s_ = io.BytesIO()
    (ImageOps.fit(im_, (150, 150)) if carre else im_).save(s_, "JPEG", quality=55 if carre else 88)
    return s_.getvalue()


a_zero()
gardes_, vues_, m_ = (sc._connaitre, sc._telecharger), [], sc.model("emma")
IMAGE_ = {"mym:9801": 1, "mym:9802": 2, "mym:9803": 3, "mym:9804": 4, "oc:os0": 9, "oc:os1": 3, "oc:os2": 1, "oc:os3": 4, "oc:os4": 2, "mym:9800": 9}
sc._connaitre = lambda m, src, i, frais=False: {"vignette": f"https://img.exemple/{src}:{i}"}
sc._telecharger = lambda u: (vues_.append(u), photo_(IMAGE_[u.split("/")[-1]], "/mym:" in u))[1]
va_, vb_, vc_ = (sc._empreinte(m_, *x.split(":")) for x in ("mym:9801", "oc:os2", "oc:os4"))
ecart_ = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a)     # noqa: E731
ok("la même photo, entière d'un côté, en petit carré de l'autre : reconnue de loin ; une autre, non",
   ecart_(va_, vb_) < sc.MEME_IMAGE / 2 and ecart_(va_, vc_) > sc.MEME_IMAGE * 2)
MP_DOSSIERS["980"] = ("80. MEME INSTANT", [("9800", "", 0)] + [(f"980{i}", "", 7) for i in range(1, 5)])
F.medias["dS"] = [F.fiche(f"os{i}", i, 5) for i in range(5)]
F.dossiers_medias.append({"id": "dS", "name": "80. MEME INSTANT", "mediaCount": 5, "fromMym": True})


def instant_(voulus=("9801", "9802", "9803", "9804")):
    vues_.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        r_ = sc._apparier(m_, list(voulus), ["80. MEME INSTANT"])
    d_ = sc.lire("emma")
    return {k: v for k, v in d_["paires"].items() if k.startswith("980")}, d_["apparies"]["980"], r_, len(vues_)


bon_, vrai_ = {"9800": "os0", "9801": "os2", "9802": "os4", "9803": "os1", "9804": "os3"}, sc._telecharger
sc._telecharger = lambda u: (_ for _ in ()).throw(OSError("panne"))
p_, v_, r_, _ = instant_()
ok("… vignettes en panne : elles restent à part, c'est dit, rien n'est relié au hasard", p_ == {"9800": "os0"} and "4 média(s)" in r_[0] and "compares" not in v_)


def attendre_(s_=3700):
    """Le dernier essai de vignettes, vieilli."""
    d_ = sc.lire("emma")
    for v_ in d_["apparies"].values():
        if v_.get("rates"):
            v_["rates"]["le"] -= s_
    sc._ecrire("emma", d_)


rates_ = []
sc._telecharger = lambda u: (rates_.append(u), (_ for _ in ()).throw(OSError("panne")))
instant_()
n_ = len(rates_)
attendre_(130)
instant_()
ok("… un serveur d'images muet : pas redemandé aussitôt ; après deux minutes, quatre vignettes seulement (deux essais chacune), pas les huit",
   n_ == 0 and len(rates_) == 8 and sc.lire("emma")["apparies"]["980"]["rates"]["n"] == 2)
attendre_(130)
instant_()
ok("… et le délai double à chaque essai raté", len(rates_) == 8)
attendre_()
sc._telecharger = lambda u: (_ for _ in ()).throw(OSError("panne")) if u.endswith("mym:9803") else vrai_(u)
p_, v_, r_, _ = instant_()
ok("une seule vignette en panne : elle ne bloque que sa photo, les trois autres se relient",
   p_ == {k: v for k, v in bon_.items() if k != "9803"} and (v_["flous"], v_["flous_oc"]) == (["9803"], ["os1"]) and "1 média(s)" in r_[0])
a_zero()
sc._telecharger = lambda u: (_ for _ in ()).throw(OSError("panne")) if u.endswith(("mym:9803", "oc:os2")) else vrai_(u)
ok("… en panne des deux côtés : la vraie jumelle peut être celle qui manque, rien n'est relié", instant_()[0] == {"9800": "os0"})
a_zero()
sc._telecharger = vrai_
p_, v_, r_, n_ = instant_()
ok("quatre photos de la même seconde, rangées autrement chez OnlyChat : chacune retrouve la sienne par son image, sans relire les dossiers",
   (p_, r_, v_["flous"], v_["flous_oc"], v_["faits"], n_) == (bon_, [], [], [], 5, 8) and set(v_["par_ici"]) == set(bon_))
MP_DOSSIERS["980"][1].append(("9805", "", 60))
F.medias["dS"].insert(0, F.fiche("os5", 0, 9, jour="2026-12-25"))
F.dossiers_medias[-1]["mediaCount"] = 6
sc._CACHE.clear()
ok("… et le dossier continue de grandir : la suivante se relie à sa place, les autres ne bougent pas", instant_(["9805"])[0] == {**bon_, "9805": "os5"})
# deux photos presque pareilles : aucune des deux n'est choisie, la troisième l'est ; et on ne retélécharge pas à chaque envoi
a_zero()
MP_DOSSIERS["980"][1].pop(), F.medias["dS"].pop(0)
F.dossiers_medias[-1]["mediaCount"] = 5
IMAGE_.update({"mym:9802": 1, "oc:os4": 1})
p_, v_, r_, n_ = instant_()
q_ = instant_()
ok("deux photos trop pareilles : laissées à part et dites, les autres se relient ; pas recomparées à chaque envoi",
   p_ == {k: v for k, v in bon_.items() if k not in ("9801", "9802")} and v_["flous"] == ["9801", "9802"] and "2 média(s)" in r_[0] and (n_, q_[3], q_[0]) == (8, 0, p_))
with contextlib.redirect_stdout(io.StringIO()):
    sc._apparier_dossier(m_, next(x for x in sc.vault(m_) if x["id"] == "980"), next(x for x in sc.dossiers_medias(m_) if x["id"] == "dS"), frais=True)
ok("… ni quand le dossier est relu sans que rien y ait bougé (la copie MyPuls le relit à chaque essai)", instant_()[3] == 0 and sc.lire("emma")["apparies"]["980"].get("compares") == [["9801", "9802"], ["os2", "os4"]])
# une vidéo dont l'image est celle d'une photo d'en face : jamais reliée à elle
a_zero()
IMAGE_.update({"mym:9802": 2, "oc:os4": 2})
sc._telecharger = lambda u: (_ for _ in ()).throw(OSError("panne"))
instant_()                      # les fiches sont là, rien n'est encore comparé
attendre_()
sc._telecharger = vrai_
d_ = sc.lire("emma")
d_["medias"]["oc:os2"]["type"] = "video"
sc._ecrire("emma", d_)
ok("… une vidéo d'en face avec la même image : ce n'est pas la même chose, la photo reste à part", "9801" not in instant_()[0] and instant_()[0].get("9802") == "os4")
sc._connaitre, sc._telecharger = gardes_
MP_DOSSIERS.pop("980"), F.medias.pop("dS"), F.dossiers_medias.pop()
sc._CACHE.clear()
a_zero()
oc._PASSAGES.clear()

# --- lire une vidéo à l'écran : la vraie fonction grand(), avec un faux document
_JOUE = r"""
const fs = require('fs'), js = fs.readFileSync(process.argv[2], 'utf8');
const bout = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) { throw new Error('introuvable : ' + a); } return js.slice(i, j); };
class El { constructor(t) { this.tag = t; this.kids = []; this.classList = { remove() {} }; this.style = {}; this.on = {}; }
  appendChild(e) { this.kids.push(e); e.dans = this; return e; } replaceChildren(...l) { this.kids = l; } remove() { this.dans.kids = this.dans.kids.filter(x => x !== this); }
  addEventListener(n, f) { (this.on[n] = this.on[n] || []).push(f); } pause() { this.enPause = true; } canPlayType() { return El.hls; } insertAdjacentHTML(a, h) { const e = new El('small'); this.appendChild(e); }
  querySelector(s) { return this.trouve[s] || null; } }
const document = { createElement: t => new El(t) }, screen = { availHeight: 900 }, ouvertes = [], mots = [];
const window = { open: (...a) => { ouvertes.push(a); return null; } };
const T = new Proxy({}, { get: (o, k) => k }), h = String, q = o => JSON.stringify(o), mot = t => mots.push(t), garderDesc = () => Promise.resolve();
let D, clair, vue = 'edition', rep, fen, appels;
const dessiner = () => {}, vign = m => 'VIGN', api = c => { appels.push(c); return rep instanceof Error ? Promise.reject(rep) : Promise.resolve(rep); };
function fenetre(html) { const g = new El('gm'), v = new El('v'); g.appendChild(v); g.querySelector = s => s === '.v' ? g.kids.find(k => k === v) || null : g.kids.find(k => k.tag === s) || null;
  fen = new El('dialog'); fen.html = html; fen.open = true; fen.g = g; fen.trouve = { '.gm': g, '.gm .v': v, '[data-ok]': new El('button'), textarea: { value: '' } }; return fen; }
eval(bout('  function adresse(m)', '  function vign(') + bout('  function anime(x)', '  function choisir(') + ';globalThis.grand = grand;');
const fini = () => new Promise(r => setTimeout(r, 0)), voit = () => fen.g.kids.map(k => k.tag + (k.textContent ? ':' + k.textContent : k.src ? ':' + k.src : ''));
async function scene(o) { D = { model: 'emma', admin: o.admin !== false, medias: o.medias || {} }; clair = o.clair !== false; rep = o.rep; El.hls = o.hls === undefined ? 'maybe' : o.hls; appels = []; ouvertes.length = 0; mots.length = 0; grand('oc', 'x', o.vu); if (o.touche) { fen.g.onclick(); } o.avant = voit(); if (o.ferme) { fen.open = false; } await fini(); return o; }
(async () => { const V = { type: 'video' }, R = { genre: 'video', url: 'https://i', video: 'https://f/x.m3u8', page: '' }, out = {}; let o, n;
  o = await scene({ medias: { 'oc:x': V }, rep: R }); n = fen.g.kids[0]; out.video = [o.avant, voit(), n.controls, n.poster]; fen.on.close.forEach(f => f()); out.pause = n.enPause;
  n.onerror(); out.panne = voit(); El.hls = ''; n.onerror(); out.navigateur = voit();
  await scene({ medias: { 'oc:x': V }, rep: new Error('OnlyChat ne répond pas.') }); out.erreur = voit();
  await scene({ medias: { 'oc:x': V }, rep: { genre: 'video', url: 'https://i', video: '', page: 'https://mypuls.app/c/k/stream/1.m3u8' } }); out.page = voit(); fen.g.kids[2].onclick(); out.ouverte = [ouvertes.length, ouvertes[0][0], mots.slice()];
  await scene({ medias: { 'oc:x': V }, rep: { genre: 'video', url: '', video: '', page: '' } }); out.sans = voit();
  await scene({ medias: { 'oc:x': V }, rep: { genre: 'video', url: '', video: '', page: 'https://mypuls.app/c/k/stream/1.m3u8', souci: 'OnlyChat ne répond pas.' } }); out.souci = voit();
  await scene({ medias: { 'oc:x': { type: 'photo' } }, rep: { genre: 'photo', url: 'https://i', video: '', page: '' } }); out.photo = voit();
  await scene({ medias: { 'oc:x': { type: 'audio' } }, rep: { genre: 'audio', url: '', video: 'https://f/s.mp3', page: '' } }); out.son = voit();
  o = await scene({ medias: { 'oc:x': V }, rep: R, clair: false }); out.flou = [voit(), appels.length]; await scene({ medias: { 'oc:x': V }, rep: R, clair: false, touche: true }); out.touche = voit();
  await scene({ medias: { 'oc:x': V }, rep: R, admin: false }); out.chatteur = [voit(), appels.length];
  await scene({ medias: { 'oc:x': V }, rep: R, ferme: true }); out.fermee = voit();
  await scene({ rep: R, vu: { type: 'video', duree: '9' } }); out.choix = [voit(), D.medias['oc:x'].type];
  console.log(JSON.stringify(out)); })().catch(e => { console.log(JSON.stringify({ casse: String(e) })); });
"""
if shutil.which("node"):
    _f = TMP / "grand.js"; _f.write_text(_JOUE, encoding="utf-8")
    _r = subprocess.run(["node", str(_f), str(Path(sc.__file__).with_name("scripts_app.js"))], capture_output=True, text=True)
    g_ = json.loads(_r.stdout or "{}")
    ok("écran, vidéo : « la vidéo arrive », puis un lecteur avec ses boutons et l'image d'attente ; fermer la fenêtre l'arrête",
       g_.get("video") == [["v", "p:vidArrive"], ["video:https://f/x.m3u8"], True, "/scripts/vignette/emma/oc/x"] and g_.get("pause") is True)
    ok("… elle ne se lit pas : la raison dessous (panne, ou navigateur qui ne connaît pas ce format)",
       g_.get("panne") == ["video:https://f/x.m3u8", "p:vidPanne"] and g_.get("navigateur") == ["video:https://f/x.m3u8", "p:vidNav"])
    ok("… OnlyChat en panne : son image reste, avec la raison", g_.get("erreur") == ["v", "p:OnlyChat ne répond pas."])
    ok("… pas chez OnlyChat : son image, la phrase, et le bouton vers MyPuls (fenêtre bloquée : dit)",
       g_.get("page") == ["img:https://i", "p:vidMyPuls", "button:lireMyPuls"] and g_.get("ouverte") == [1, "https://mypuls.app/c/k/stream/1.m3u8", ["vidBloquee"]])
    ok("… nulle part : le site le dit, sans lecteur vide", g_.get("sans") == ["v", "p:vidSans"])
    ok("… OnlyChat ne la donne pas : sa raison, puis le bouton vers MyPuls", g_.get("souci") == ["v", "p:OnlyChat ne répond pas. vidMyPuls", "button:lireMyPuls"])
    ok("écran, photo et son : comme il faut, sans phrase", g_.get("photo") == ["img:https://i"] and g_.get("son") == ["audio:https://f/s.mp3"])
    ok("image floutée : rien n'est demandé avant de la toucher", g_.get("flou") == [["v", "small"], 0] and g_.get("touche") == ["video:https://f/x.m3u8"])
    ok("chatteur : l'image seule, aucune demande refusée", g_.get("chatteur") == [["v"], 0])
    ok("fenêtre fermée avant la réponse : aucun lecteur ne se crée", g_.get("fermee") == ["v", "p:vidArrive"])
    ok("ouverte depuis le choix : la vidéo se lit, et reste une vidéo quand on enregistre sa description", g_.get("choix") == [["video:https://f/x.m3u8"], "video"])
ok("choix des médias : ▶ sur les vidéos, à côté du bouton qui la prend (jamais dedans)", "(anime(x) ? '<button class=\"vl\" data-vl=" in js_ and js_.count("lireVideo: '") == 2 and js_.count("vidNav: '") == 2)

# --- un message se voit même quand une fenêtre est ouverte (elle couvre toute la page), et reste quand elle se ferme
_MOT = r"""
const fs = require('fs'), js = fs.readFileSync(process.argv[2], 'utf8');
const bout = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) { throw new Error('introuvable : ' + a); } return js.slice(i, j); };
class El { constructor(t) { this.tag = t; this.kids = []; this.on = {}; this.parentNode = null; }
  appendChild(e) { if (e.parentNode) { e.remove(); } this.kids.push(e); e.parentNode = this; return e; } remove() { this.parentNode.kids = this.parentNode.kids.filter(x => x !== this); this.parentNode = null; }
  setAttribute() {} addEventListener(n, f) { (this.on[n] = this.on[n] || []).push(f); } showModal() { this.open = true; } close() { this.open = false; this.on.close.forEach(f => f()); }
  tous() { return this.kids.flatMap(k => [k, ...k.tous()]); } querySelector(s) { return this.tous().find(k => '.' + String(k.className || '').split(' ')[0] === s) || null; }
  querySelectorAll() { return this.tous().filter(k => k.tag === 'dialog' && k.open); } }
const document = { createElement: t => new El(t) }, root = new El('racine'), clearTimeout = () => {}, setTimeout = () => 0; let motT;
eval(bout('  function devant()', '  function faux(') + bout('  function fenetre(', '  function demander(') + ';globalThis.mot = mot; globalThis.fenetre = fenetre;');
const ou = () => { const m = root.querySelector('.sco-mot'); return [m.parentNode === root ? 'page' : m.parentNode.nom, m.textContent, root.tous().filter(k => String(k.className).startsWith('sco-mot')).length]; }, out = [];
mot('a'); out.push(ou()); const f1 = fenetre(''); f1.nom = 'choix'; mot('b'); out.push(ou()); const f2 = fenetre(''); f2.nom = 'video'; mot('c'); out.push(ou());
f2.close(); out.push(ou()); f1.close(); out.push(ou()); console.log(JSON.stringify(out));
"""
if shutil.which("node"):
    _f = TMP / "mot.js"; _f.write_text(_MOT, encoding="utf-8")
    _r = subprocess.run(["node", str(_f), str(Path(sc.__file__).with_name("scripts_app.js"))], capture_output=True, text=True)
    ok("un message : devant la fenêtre ouverte, et toujours là quand elle se ferme",
       json.loads(_r.stdout or "[]") == [["page", "a", 1], ["choix", "b", 1], ["video", "c", 1], ["choix", "c", 1], ["page", "c", 1]])

# --- la recherche par nom ne vide plus la liste sans un mot (31/12/2026 : Chrome y écrivait son identifiant, « je ne vois aucun script »)
_FILTRE = r"""
const fs = require('fs'), js = fs.readFileSync(process.argv[2], 'utf8'), T = { rienTrouve: 'rien avec {t}', trouves: '{n}' };
const bout = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) { throw new Error('introuvable : ' + a); } return js.slice(i, j); };
let filtre = '', caches = false, lignes; const D = { scripts: [] }, dit0 = { hidden: true, firstChild: { textContent: '' } };
const root = { querySelectorAll: s => s === '[data-n]' ? lignes : [], querySelector: s => s === '[data-rien]' ? dit0 : null };
eval(bout('  function norme(t)', '\n') + bout('  function dit(s, o)', '\n') + bout('  function filtrer()', '  /* glisser') + ';globalThis.filtrer = filtrer; globalThis.norme = norme;');
const vois = (f, noms) => { filtre = f; lignes = noms.map(n => ({ hidden: false, dataset: { n: norme(n) } })); filtrer(); return [lignes.filter(l => !l.hidden).length, dit0.hidden ? '' : dit0.firstChild.textContent]; };
const N = ['2. LIT BLEU', '3. BAIN']; console.log(JSON.stringify([vois('', N), vois('bleu', N), vois(' Jean.dupont ', N), vois('jean', []), vois('  ', N)]));
"""
if shutil.which("node"):
    _f = TMP / "filtre.js"; _f.write_text(_FILTRE, encoding="utf-8")
    _r = subprocess.run(["node", str(_f), str(Path(sc.__file__).with_name("scripts_app.js"))], capture_output=True, text=True)
    ok("recherche par nom : rien ne correspond, la page le dit et propose d'effacer ; sinon elle se tait",
       json.loads(_r.stdout or "[]") == [[2, ""], [1, ""], [0, "rien avec Jean.dupont"], [0, ""], [2, ""]]
       and "'tout-revoir': function () { filtre = ''; dessiner(); }" in js_ and 'data-rien hidden><span></span><button class="lien" data-a="tout-revoir">' in js_
       and js_.count("rienTrouve: '") == 2 and js_.count("toutRevoir: '") == 2)

# --- la colonne « Descriptions » : combien de médias d'un script sont décrits chez OnlyChat (01/01/2027 : « un petit truc
#     qui me dit […] comme ça je peux comprendre directement »). Le compte vient d'OnlyChat, pas de la fiche du site, en retard.
print("descriptions")
a_zero()
sc._DESC_LUES.clear()


def compte_(sid_, m="emma"):
    return next(s for s in c.get(f"/scripts/etat?m={m}").get_json()["scripts"] if s["cle"] == sid_)["decrits"]


def lues_():
    """Les médias demandés à OnlyChat, lot par lot, puis plus rien en route."""
    for _ in range(400):
        if not sc._DESC_FILS:
            break
        time.sleep(.01)
    r_ = [a["mediaIds"] for n, a in F.appels if n == "get_media_batch"]
    F.appels.clear()
    return r_


pose_(n=46)
sid_d = script_([f"oc:ov{i}" for i in range(45)] + ["mym:9100"], nom="196. 🌛 LIT VERT · ONLYCHAT")
d_ = sc.lire("emma")
d_["scripts"][sid_d]["etapes"][0]["medias"].append({"src": "oc", "id": "ov0"})           # deux fois le même : compté une fois
d_["scripts"][sid_d]["etapes"][0]["apres"] = [{"texte": "après", "delai": 7, "medias": [{"src": "oc", "id": "ov45"}]}]
d_["paires"].update({"9100": "ov1"})                                                         # le même média, pris dans l'autre vault
sc._ecrire("emma", d_)
ok("médias comptés une fois, message d'après compris, un média du vault compté par son jumeau", compte_(sid_d) == [0, 46])
sc._ecrire("emma", {**sc.lire("emma"), "paires": {}})
ok("… sans jumeau connu là-bas : il compte, pas décrit", compte_(sid_d) == [0, 47])
sc._ecrire("emma", {**sc.lire("emma"), "paires": {"9100": "ov1"}})
sc.lire_descriptions = vraies_desc
for x in F.medias["d196"][:5]:
    x["description"] = "A photo."
F.medias["d196"][5]["description"] = "   "
F.appels.clear()
attend_ = threading.Event()


def lent_desc_(cle, corps):
    if corps["params"]["name"] == "get_media_batch":
        attend_.wait(5)
    return F(cle, corps)


oc._poster = lent_desc_
r_ = c.get("/scripts/etat?m=emma").get_json()
ok("première ouverture : rien n'est affirmé avant d'avoir lu OnlyChat, et l'écran sait que ça vient", r_["descs"] == {"lu": False, "en_cours": True})
attend_.set()
oc._poster = F
l_ = lues_()
r_ = c.get("/scripts/etat?m=emma").get_json()
ok("lu par lots de 50 au plus, le script montré d'abord, chacun une fois ; un texte vide n'est pas une description",
   l_ and max(map(len, l_)) <= 50 and {f"ov{i}" for i in range(46)} <= set(l_[0]) and len({i for x in l_ for i in x}) == sum(map(len, l_)) and compte_(sid_d) == [5, 46] and r_["descs"]["lu"] is True)
ok("la minute d'après : rien n'est redemandé", lues_() == [] and not c.get("/scripts/etat?m=emma").get_json()["descs"]["en_cours"] and lues_() == [])
for x in F.medias["d196"]:
    x["description"] = "A photo."
for i_ in sc._DESC_LUES["emma"]:
    sc._DESC_LUES["emma"][i_] -= sc.SANS_DESC_S + 1
c.get("/scripts/etat?m=emma")
l_ = [i for x in lues_() for i in x]
ok("cinq minutes après : seulement celles qui manquaient, et la coche peut venir", not {f"ov{i}" for i in range(5)} & set(l_) and {f"ov{i}" for i in range(5, 46)} <= set(l_) and compte_(sid_d) == [46, 46])
F.medias["d196"][0]["description"] = None
for i_ in sc._DESC_LUES["emma"]:
    sc._DESC_LUES["emma"][i_] = time.time()
post("agir", m="emma", action="synchroniser")
l_ = [i for x in lues_() for i in x]
etat()
ok("⟳ : tout est relu, une description effacée là-bas aussi", "ov0" in l_ and "ov45" in l_ and compte_(sid_d) == [45, 46])
lues_()
r_ = post("decrire", m="emma", src="oc", id="ov0", texte="A mirror selfie.")[1]
ok("écrite d'ici : la réponse porte déjà le nouveau compte, et la page aussi", r_["onlychat"] is True and r_["decrits"][sid_d] == [46, 46] and compte_(sid_d) == [46, 46] and lues_() == [])
r_ = post("decrire", m="emma", src="mym", id="9100", texte="")[1]
r_ = post("decrire", m="emma", src="oc", id="ov1", texte="")[1]
ok("… vidée d'ici : elle ne compte plus", r_["decrits"][sid_d] == [45, 46] and compte_(sid_d) == [45, 46])


# « Choisir les médias » montre une liste gardée dix minutes : elle ne remplace pas ce qui a été lu ou écrit depuis (relecture du 01/01/2027)
for x in F.medias["d196"]:
    x["description"] = None
sc.lire_descriptions("emma", tout=True)
lues_()
sc._CACHE.clear()
r_ = c.get("/scripts/medias?m=emma&src=oc&dossier=d196").get_json()
avant_ = (len(r_["medias"]), sum(1 for x in r_["medias"] if x["description"]), compte_(sid_d))
time.sleep(.01)
post("decrire", m="emma", src="oc", id="ov3", texte="A mirror selfie.")
r_ = c.get("/scripts/medias?m=emma&src=oc&dossier=d196").get_json()
ok("décrire puis rouvrir le dossier : le compte ne revient pas en arrière, et l'éditeur reçoit le nouveau texte",
   avant_[0] == 46 and avant_[2] == [0, 46] and compte_(sid_d) == [1, 46] and next(x["description"] for x in r_["medias"] if x["id"] == "ov3") == "A mirror selfie.")
for x in F.medias["d196"]:
    x["description"] = "A photo."
F.appels.clear()
sc.lire_descriptions("emma", tout=True)
lues_()
r_ = c.get("/scripts/medias?m=emma&src=oc&dossier=d196").get_json()
n_ = [n for n, a in F.appels if n == "list_media"]
ok("… décrits là-bas par l'IA, relus, puis le dossier rouvert (liste gardée, pas redemandée) : 46 sur 46, et chaque texte est là",
   compte_(sid_d) == [46, 46] and n_ == [] and {x["description"] for x in r_["medias"] if x["id"] not in sc.lire("emma")["descriptions"] and "oc:" + x["id"] not in sc.lire("emma")["descriptions"]} == {"A photo."})
F.medias["d196"][7]["description"] = None
sc._CACHE.clear()
c.get("/scripts/medias?m=emma&src=oc&dossier=d196")
ok("… et une liste relue après est la plus fraîche : le texte effacé là-bas ne compte plus", compte_(sid_d) == [45, 46])
F.medias["d196"][7]["description"] = "A photo."
lues_()


def sans_type_(cle, corps):
    # OnlyChat ne répond que le numéro et la description
    if corps["params"]["name"] == "get_media_batch":
        return 200, "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": [{"id": i, "description": "Bare."} for i in corps["params"]["arguments"]["mediaIds"]]}}) + "\n\n"
    return F(cle, corps)


d_ = sc.lire("emma")
d_["medias"]["oc:ov2"] = {"type": "video", "duree": 27, "vignette": "https://img.exemple/v.jpg", "description": "A photo."}
sc._ecrire("emma", d_)
oc._poster = sans_type_
sc.lire_descriptions("emma", tout=True)
lues_()
oc._poster = F
ok("une réponse sans le type : la vidéo reste une vidéo, avec sa durée et sa vignette",
   sc.lire("emma")["medias"]["oc:ov2"] == {"type": "video", "duree": 27, "vignette": "https://img.exemple/v.jpg", "description": "Bare."})

# ⟳ pendant une lecture ; et plus un fil de libre
attend_.clear()
oc._poster = lent_desc_
for i_ in sc._DESC_LUES["emma"]:
    sc._DESC_LUES["emma"][i_] = 0 if i_ == "ov0" else time.time()
d_ = sc.lire("emma")
d_["medias"]["oc:ov0"].pop("description", None)
sc._ecrire("emma", d_)
F.appels.clear()
sc.lire_descriptions("emma")
sc.lire_descriptions("emma", tout=True)
sc.lire_descriptions("emma")
attend_.set()
l_ = lues_()
oc._poster = F
ok("⟳ pendant une lecture : elle finit, puis tout est relu, une seule fois", l_[0] == ["ov0"] and [i for x in l_ for i in x].count("ov0") == 2 and [i for x in l_ for i in x].count("ov45") == 1)
vrai_fil_ = sc.threading.Thread


class SansFil_:
    def __init__(self, *a, **k):
        pass

    def start(self):
        raise RuntimeError("can't start new thread")


sc.threading.Thread = SansFil_
try:
    with contextlib.redirect_stdout(io.StringIO()) as dit_:
        sc.lire_descriptions("emma", tout=True)
finally:
    sc.threading.Thread = vrai_fil_
ok("plus un fil de libre : la model ne reste pas « en cours », et c'est au journal", not sc._DESC_FILS and "emma" in sc._DESC_PANNE and "descriptions pas relues" in dit_.getvalue())
sc._DESC_PANNE.clear()
for x in F.medias["d196"]:
    x["description"] = "A photo."
F.medias["d196"][1]["description"] = None
sc.lire_descriptions("emma", tout=True)
lues_()


def pendant_(cle, corps):
    # quelqu'un écrit la description de ov1 pendant qu'OnlyChat répond avec l'ancienne
    r_ = F(cle, corps)
    if corps["params"]["name"] == "get_media_batch" and "ov1" in corps["params"]["arguments"]["mediaIds"] and not pendant_.fait:
        pendant_.fait = True
        sc.decrire("emma", "oc", "ov1", "Written meanwhile.")
    return r_


pendant_.fait, oc._poster = False, pendant_
time.sleep(.01)
sc.lire_descriptions("emma", tout=True)
lues_()
oc._poster = F
sc._DESC_PANNE.clear()
ok("écrite pendant une lecture : la réponse d'avant ne l'efface pas", pendant_.fait and compte_(sid_d) == [46, 46])
lues_()
for i_ in sc._DESC_LUES["emma"]:
    sc._DESC_LUES["emma"][i_] = 0


def muet_desc_(cle, corps):
    if corps["params"]["name"] == "get_media_batch":
        raise TimeoutError()
    return F(cle, corps)


oc._poster = muet_desc_
with contextlib.redirect_stdout(io.StringIO()) as dit_:
    sc.lire_descriptions("emma")
    lues_()
oc._poster = F
F.appels.clear()
r_ = c.get("/scripts/etat?m=emma").get_json()
ok("… pas redemandé toutes les cinq secondes : la page repasse au rythme d'une minute, et ⟳ ou cinq minutes le relancent", r_["descs"] == {"lu": True, "en_cours": False} and lues_() == [])
ok("OnlyChat ne répond pas : le compte d'avant reste, la page ne montre pas d'erreur, et c'est au journal",
   next(s for s in r_["scripts"] if s["cle"] == sid_d)["decrits"] == [46, 46] and not r_["synchro"]["erreur"] and "descriptions pas encore toutes relues" in dit_.getvalue())
sc._DESC_PANNE["emma"] -= sc.SANS_DESC_S + 1
c.get("/scripts/etat?m=emma")
ok("… et cinq minutes après, tout reprend", "ov0" in [i for x in lues_() for i in x] and sc._DESC_LUES["emma"]["ov0"] > 0)

# un lot refusé ne cache pas les autres ; OnlyFans : jamais plus de 20 par lot ; la moitié de la minute reste aux clics
d_ = sc.lire("oc-cr2")
k_ = sc.ajouter("oc-cr2", "7. GRIS · ONLYCHAT", "")["cle"]
F.medias["gris"] = [{**F.fiche(f"gr{i}", i, 65), "description": "A photo."} for i in range(65)]
d_ = sc.lire("oc-cr2")
d_["scripts"][k_]["etapes"] = [{**sc._etape("un", 0), "medias": [{"src": "oc", "id": f"gr{i}"} for i in range(65)]}]
sc._ecrire("oc-cr2", d_)


def refuse_un_(cle, corps):
    if corps["params"]["name"] == "get_media_batch" and "gr25" in corps["params"]["arguments"]["mediaIds"]:
        return 200, "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "Invalid request parameters"}}) + "\n\n"
    return F(cle, corps)


oc._poster = refuse_un_
F.appels.clear()
with contextlib.redirect_stdout(io.StringIO()):
    sc.lire_descriptions("oc-cr2")
    l_ = lues_()
oc._poster = F
r_ = compte_(k_, "oc-cr2")
ok("OnlyFans : par lots de 20 ; un lot refusé ne cache pas les autres, et c'est retenu comme une panne", [len(x) for x in l_] == [20, 20, 5] and r_ == [45, 65] and "oc-cr2" in sc._DESC_PANNE)
sc._DESC_PANNE.clear()
lues_()
q_, vraie_pause, oc.LECTURES_MIN = oc._PASSAGES["lit", oc._cle_de("cr1")], sc._pause, 90
avant_, dodos_ = list(q_), []
q_.clear()
q_.extend([time.time()] * 60)
sc._pause = lambda s: (dodos_.append(s), q_.clear() if len(dodos_) == 3 else None)
sc.lire_descriptions("emma", tout=True)
l_ = lues_()
sc._pause, oc.LECTURES_MIN = vraie_pause, 10 ** 6
q_.extend(avant_)
ok("la minute est déjà bien prise (60 lectures sur 90) : le fond attend, puis lit", dodos_ == [1, 1, 1] and l_)
sc._ecrire("emma", {**sc.lire("emma"), "lu_desc": 0})
QUI.update(admin=False)
ok("un chatteur qui ouvre la page ne fait rien lire", c.get("/scripts/etat?m=emma").get_json()["descs"]["en_cours"] is False and lues_() == [])
QUI.update(admin=True)
r_ = c.get("/scripts/etat?m=mia-of").get_json()
ok("une model qui n'est pas chez OnlyChat : aucune lecture", r_["model"] == "mia-of" and r_["descs"] == {"lu": False, "en_cours": False} and lues_() == [])
sc.lire_descriptions = lambda *a, **k: None

if shutil.which("node"):
    r_ = subprocess.run(["node", "-e", fonctions_("decrits", "dit", "h") + """
      var T = { descs: 'D', descsTout: 'tout', descsN: '{n} sur {t}', descs1: '1 sur {t}', descs0: 'rien sur {t}', descsLit: 'lit', descsPas: 'pas', descsVide: 'vide' }, D = { descs: { lu: true } };
      function v(l, lu) { if (lu === null) { delete D.descs; } else { D.descs = { lu: lu !== false }; } var x = /dsc([^"]*)" title="([^"]*)".*>([^<]*)<[/]span>/.exec(decrits({ decrits: l })); return [x[1], x[2], x[3]]; }
      console.log(JSON.stringify([v([46, 46]), v([5, 46]), v([1, 46]), v([0, 18]), v([0, 0]), v(null), v([5, 46], false), v([5, 46], null)]));"""], capture_output=True, text=True)
    ok("écran : ✓ vert, 5/46 orange, 0/18 gris, … tant qu'OnlyChat n'est pas lu, — sans média ou pas sur OnlyChat, et la phrase au survol",
       json.loads(r_.stdout or "[]") == [[" ok", "tout", "✓"], [" en", "5 sur 46", "5/46"], [" en", "1 sur 46", "1/46"], [" nul", "rien sur 18", "0/18"], ["", "vide", "—"], ["", "pas", "—"], ["", "lit", "…"], ["", "lit", "…"]])       # (sans « descs » : l'ancien serveur qui sert déjà le nouvel écran, le temps d'un redémarrage)
    # --- les médias déjà placés sont grisés dans « Choisir les médias » (01/01/2027 : « comme ça je ne mets pas les doublons »)
    r_ = subprocess.run(["node", "-e", fonctions_("dejaPlaces", "dejaOu", "enOrdre", "numero") + """
      var sens = 1, us = false; function horsOC() { return us; } function m(s, i) { return { src: s, id: i }; }
      function e(l, a) { return { medias: l, apres: (a || []).map(function (x) { return { medias: x }; }) }; }
      var E = { cle: 'moi', etapes: [e([m('oc', '1')]), e([m('mym', '900'), m('oc', '1')], [[m('oc', '3')]]), { medias: [m('oc', '7')] }] };
      var D = { scripts: [{ cle: 'moi', nom: '2. A', marque: true, etapes: [e([m('oc', '99')])] }, { cle: 'b', nom: '14. B', marque: true, etapes: [e([m('oc', '1'), m('oc', '5')])] },
        { cle: 'c', nom: '9. C', marque: true, etapes: [e([m('oc', '5'), m('mym', '906')])] }, { cle: 'd', nom: '3. ancien', marque: false, etapes: [e([m('oc', '8')])] }, { cle: 'f', nom: 'Bikini Script ete', marque: true, etapes: [e([m('oc', '5')])] }] };
      function v(x) { var y = dejaOu(dejaPlaces(), x); return y && [y.e, y.s]; }
      var o = [v(m('oc', '1')), v({ src: 'oc', id: '2', jumeau: '900' }), v({ src: 'mym', id: '903', jumeau: '3' }), v(m('oc', '7')), v(m('oc', '5')), v({ src: 'oc', id: '6', jumeau: '906' }), v(m('oc', '8')), v(m('oc', '99')), v(m('mym', '1'))];
      us = true; o.push(v(m('oc', '8'))); console.log(JSON.stringify(o));"""], capture_output=True, text=True)
    ok("déjà placé : les étapes du script ouvert (telles qu'à l'écran, pas encore enregistrées), puis les autres scripts par numéro, par jumeau aussi",
       json.loads(r_.stdout or "[]") == [[[1, 2], [14]], [[2], []], [[2], []], [[3], []], [[], [9, 14, "« Bikini Script  »"]], [[], [9]], None, None, None, [[], [3]]])
choix_ = js_.split("  function choisir(chemin)")[1].split("\n  }\n")[0]
ok("… relevé à l'ouverture de la fenêtre ; celui de cette étape ne se reprend pas, les autres si, et la vidéo se lit toujours",
   "places = dejaPlaces(), ici = lire(chemin)" in choix_ and "(la ? ' disabled' : '')" in choix_ and choix_.index("disabled") < choix_.index('class="vl"') and "pris.push(x)" in choix_)
css_ = Path(sc.__file__).with_name("scripts_app.css").read_text(encoding="utf-8")
ok("… le gris n'enlève pas le flou des photos (posé sur le cadre, jamais sur l'image)", ".ckv.pl .v{filter:grayscale" in css_ and not re.search(r"\.pl2?[^{,]* img[^{]*\{[^}]*filter", css_))
ok("les textes de la colonne et du gris existent dans les deux langues",
   all(js_.count(f"{k_}: '") == 2 for k_ in "descs descsAide descsTout descsN descs1 descs0 descsLit descsPas descsVide dejaEtape dejaScript dejaLa dejaIci".split()))

# --- quatre cases par étape pour les chatteurs : après le média, négociation, chauffe, transition (ses demandes du 01/01/2027)
a_zero()
F.appels.clear()
s_, r = post("ajouter", m="emma", nom="130. CASES · ONLYCHAT")
x = seul(etat(), cle=r["cle"])
ETAPE_ = {"avant": "", "promo": False, "prix_promo": 0, "rythme": "normal", "suite": False, "attendre": True, "apres": []}
x["etapes"] = [{**ETAPE_, "cle": "", "message": "un", "prix": 9, "medias": [{"src": "mym", "id": "77000001"}], "nego": ["SECRET N"],
                "entre": ["SECRET C1", "SECRET C2", "SECRET T1", "SECRET C1"], "chauffe": ["SECRET C1", "SECRET C2", "PAS DANS ENTRE", "SECRET C2"]},
               {**ETAPE_, "cle": "", "message": "deux", "prix": 20, "medias": [{"src": "mym", "id": "77000002"}], "nego": [], "entre": ["SECRET T2"]}]
post("enregistrer", m="emma", cle=x["cle"], script=x)
x = seul(etat(), cle=x["cle"])
ok("la case « Chauffe » redit des lignes de `entre`, qui les garde toutes : une ligne qui n'y est pas, ou une fois de trop, n'y entre pas",
   x["etapes"][0]["entre"] == ["SECRET C1", "SECRET C2", "SECRET T1", "SECRET C1"] and x["etapes"][0]["chauffe"] == ["SECRET C1", "SECRET C2"])
ok("une étape sans chauffe s'écrit comme avant (les fiches déjà là ne changent pas de forme)", "chauffe" not in x["etapes"][1])
post("enregistrer", m="emma", cle=x["cle"], script={**x, "etapes": [{**x["etapes"][0], "entre": ["  C1 ", "C2\n", "\n ", "T1"], "chauffe": ["  C1 ", "C2\n", ""], "nego": [" N "]}], "debut": ["D "]})
y = seul(etat(), cle=x["cle"])
ok("une espace ou un retour à la ligne au bord d'une ligne n'est pas gardé : MyPuls l'enlève, et la ligne n'était plus reconnue",
   [y["etapes"][0][k_] for k_ in ("entre", "chauffe", "nego")] == [["C1", "C2", "T1"], ["C1", "C2"], ["N"]] and y["debut"] == ["D"])
d_ = sc.lire("emma")
d_["scripts"][x["cle"]]["etapes"] = [{**x["etapes"][0], "entre": ["mise devant sur MyPuls", "C1", "C2", "T1"], "chauffe": ["C1", "C2", "partie"]}, {**x["etapes"][1], "chauffe": ["partie"]}]
sc._ecrire("emma", d_)
y = seul(etat(), cle=x["cle"])
ok("à chaque écriture, la case est le début de ses lignes : l'ordre ne bouge pas, et une case vide ne reste pas",
   y["etapes"][0]["entre"] == ["mise devant sur MyPuls", "C1", "C2", "T1"] and y["etapes"][0]["chauffe"] == ["mise devant sur MyPuls", "C1", "C2"] and "chauffe" not in y["etapes"][1])
post("enregistrer", m="emma", cle=x["cle"], script={**x, "v": y["v"]})
x = seul(etat(), cle=x["cle"])
s_, r = post("envoyer", m="emma", cle=x["cle"], v=x["v"], essai=False)
ok("la chauffe ne part pas chez OnlyChat, comme les autres messages des chatteurs", s_ == 200 and bool(r.get("envoye")) and "SECRET" not in json.dumps([a for _, a in F.appels]))
x = seul(etat(), cle=x["cle"])
o = F.scripts[x["oc_id"]]
o["steps"].insert(0, {**copy.deepcopy(o["steps"][1]), "id": "stCH", "message": "neuve", "order": -1})
o["updatedAt"] = "2027-01-01T11:00:00Z"
x = seul(relire(), cle=x["cle"])
ok("une étape ajoutée chez OnlyChat : la chauffe suit la sienne", [e["message"] for e in x["etapes"]] == ["neuve", "un", "deux"] and [e.get("chauffe") for e in x["etapes"]] == [None, ["SECRET C1", "SECRET C2"], None])
post("enregistrer", m="emma", cle=x["cle"], script={**x, "etapes": [x["etapes"][0], x["etapes"][2]]})
d_ = sc.lire("emma")["corbeille"][0]["script"]["etapes"]
ok("l'étape retirée : sa version d'avant, chauffe comprise, est à la corbeille", d_[1].get("chauffe") == ["SECRET C1", "SECRET C2"])


# deux fiches du même script réunies (la copie de MyPuls portait une chauffe) : la case suit, sans ligne en double
def reunis3_():
    sm = sc._vide("131. CASES COPIE · ONLYCHAT")
    sm["etapes"] = [{**sc._etape("bonsoir", 9, ["77000001"], ["chaud", "suite"]), "mp_id": "731"}, {**sc._etape("regarde", 20, ["77000002"]), "mp_id": "732"}]
    c_ = copy.deepcopy(sm)
    c_["mp"] = {"id": "16790", "titre": sm["nom"], "base": sc._vu(sm)}
    c_["etapes"][0]["chauffe"] = ["chaud"]
    s_ = {**sc._vide("131. CASES COPIE"), "oc_id": "scZ", "touche": 1, "etapes": [sc._etape("bonsoir", 9, ["77000001"]), sc._etape("regarde", 20, ["77000002"])]}
    d_ = sc.lire("emma")
    d_["scripts"] = {s_["cle"]: s_, c_["cle"]: c_}
    sc._reunir(d_, s_, c_)
    return s_


a_zero()
s_ = reunis3_()
ok("deux fiches réunies : la chauffe de la copie reste une chauffe", s_["etapes"][0]["entre"] == ["chaud", "suite"] and s_["etapes"][0].get("chauffe") == ["chaud"] and "chauffe" not in s_["etapes"][1])
if shutil.which("node"):
    i_, k_ = js_.index("  var FR_T = {"), js_.index("  var T = EN ? EN_T : FR_T;")
    r_ = subprocess.run(["node", "-e", js_[i_:k_] + "var T, r = [];\n" + fonctions_("h", "dit", "plat", "horsOC", "versMp", "bleu", "cadre", "entre", "lignes", "lecture", "cases", "propre") + """
function ic() { return ''; } function vign() { return ''; } function sous(x) { return x + ' €'; }
function a(t, n) { return { id: 'p' + n, texte: t, delai: n, medias: [] }; }
function e(m, nego, entre, chauffe) { return { message: m, avant: '', prix: 9, promo: false, prix_promo: 0, medias: [], apres: [a(m + ' AM1', 11), a(m + ' AM2', 22)], nego: nego, entre: entre, chauffe: chauffe }; }
function neuf(mypuls) { D = { mypuls: mypuls, model: 'm', models: [{ cle: 'm', plateforme: 'mym', relie: true, onlychat: true }] };
  E = { cle: 'k', nom: 'N', marque: true, debut: ['PRE'], fin: ['FIN'], etapes: [e('UN', ['NEG'], ['C1', 'C2', 'T1', 'C1'], ['C1', 'C2']), e('DEUX', ['NEG2'], ['RESTE'], undefined)] }; E.etapes.forEach(cases); }
var D, E, clair = true;
function lu(x) { return x.replace(/placeholder="[^"]*"/g, '').replace(/aria-label="[^"]*"/g, '').replace(/title="[^"]*"/g, '').replace(/<[^>]*>/g, '|').replace(/[|]+/g, '|'); }
[FR_T, EN_T].forEach(function (x) { T = x; neuf({ ici: true, creer: true });
  r.push([E.etapes[0].chauffe, E.etapes[0].entre, E.etapes[1].chauffe, propre().etapes[0].entre, propre().etapes[0].chauffe, lu(entre(E.etapes[0], 0, 2)), lu(entre(E.etapes[1], 1, 2)), lu(bleu('P', 'debut', E.debut, T.prechauffeVide)), lu(bleu('O', 'orphelins', ['x'])), lu(lecture())]);
  neuf({ ici: true, creer: false }); r[r.length - 1].push(lu(entre(E.etapes[0], 0, 2)));
  neuf({ ici: true, creer: true }); E.mp = { id: '1' }; E.porte = { etat: 'absent' }; r[r.length - 1][10] += lu(entre(E.etapes[0], 0, 2));
  neuf({ ici: true, creer: true }); E.etapes[1].entre = []; r[r.length - 1].push(lu(entre(E.etapes[1], 1, 2)));
  E.etapes[0].apres = []; E.etapes[1].apres = []; E.etapes[0].prix = 0; E.etapes[0].nego = []; E.etapes[1].prix = '0'; E.etapes[1].nego = []; var l = [lu(entre(E.etapes[0], 0, 2)), entre(E.etapes[1], 1, 2)];
  E.etapes[1].prix = '9,5'; l.push(lu(entre(E.etapes[1], 1, 2))); E.etapes[1].prix = ''; E.etapes[1].nego = ['GARDEE']; l.push(lu(entre(E.etapes[1], 1, 2)));
  E.etapes[1].prix = 0; E.etapes[1].nego = []; E.etapes[1].apres = [a('SEUL', 5)]; l.push(lu(entre(E.etapes[1], 1, 2))); l.push(lu(lecture())); l.push(entre(E.etapes[1], 1, 2)); r[r.length - 1].push(l); });
console.log(JSON.stringify(r));"""], capture_output=True, text=True)
    if r_.returncode:
        print(r_.stderr[-900:])
    fr_, en_ = json.loads(r_.stdout or "[[],[]]") or [[], []]
    fr_, en_ = (fr_ or [""] * 12 + [[""] * 7]), (en_ or [""] * 12 + [[""] * 7])

    def ordre_(texte, *mots):
        places = [texte.find(m) for m in mots]
        return -1 not in places and places == sorted(places)
    ok("l'écran range chaque ligne dans sa case, et rend une seule liste à l'enregistrement : la chauffe d'abord, puis la transition",
       fr_[:5] == [["C1", "C2"], ["T1", "C1"], [], ["C1", "C2", "T1", "C1"], ["C1", "C2"]])
    ok("quatre cases, dans l'ordre où le chatteur s'en sert, et chacune dit de quelle étape elle parle",
       ordre_(fr_[5], "Entre l’étape 1 et l’étape 2", "Après le média", "Juste après l’envoi, pour le faire réagir. Les mêmes que sur OnlyChat.", "UN AM1", "UN AM2", "Négociation", "S’il hésite sur l’étape 1", "NEG", "Chauffe", "avant l’étape 2", "C1", "C2", "Transition", "Pour amener l’étape 2", "T1")
       and ordre_(en_[5], "Between step 1 and step 2", "After the media", "Right after it is sent, to get him to react. The same ones as on OnlyChat.", "UN AM1", "UN AM2", "Negotiation", "hesitates on step 1", "NEG", "Warm-up", "before step 2", "C1", "Transition", "lead into step 2", "T1"))
    ok("après la dernière étape : l'après-média et la négociation seuls ; des lignes y restent (l'étape d'après retirée), elles se voient",
       ordre_(fr_[6], "Après l’étape 2", "Après le média", "DEUX AM1", "Négociation", "NEG2", "Chauffe", "Transition", "RESTE") and "étape 3" not in fr_[6] + fr_[9]
       and ordre_(fr_[11], "Après l’étape 2", "Après le média", "DEUX AM1", "Négociation", "NEG2") and "Chauffe" not in fr_[11] and "Transition" not in fr_[11])
    ok("étape gratuite : rien à négocier, la case n'est pas là (ni le cadre vide après la dernière) ; un prix tapé la ramène, et des lignes déjà écrites se voient toujours",
       "Négociation" not in fr_[12][0] and ordre_(fr_[12][0], "aussi sur MyPuls", "Après le média", "Chauffe", "Transition")
       and fr_[12][1] == "" and ordre_(fr_[12][4], "Après l’étape 2", "Après le média", "SEUL") and "Négociation" not in fr_[12][4] and ordre_(fr_[12][2], "Après l’étape 2", "Négociation") and ordre_(fr_[12][3], "Négociation", "GARDEE"))
    ok("copié sur MyPuls, l'écran ne dit plus « seulement sur YouLab » (sauf des messages à replacer), et plus d'exception pour la négociation",
       all("aussi sur MyPuls|" in fr_[k_] and "sauf" not in fr_[k_] for k_ in (5, 6, 7, 11)) and "seulement sur YouLab" in fr_[8]
       and fr_[10].count("seulement sur YouLab") == 2 and "aussi sur MyPuls" not in fr_[10])
    ok("le chatteur lit tout dans l'ordre : préchauffe, étape 1, ses après-médias (le délai dessous), sa négociation, la chauffe, la transition, étape 2, la fin",
       ordre_(fr_[9], "Préchauffe", "PRE", "Étape 1", "UN", "Après le média", "UN AM1", "après 11 s", "UN AM2", "après 22 s", "Négociation", "NEG", "Chauffe", "C1", "C2", "Transition", "T1", "Étape 2", "DEUX", "DEUX AM1", "NEG2", "Après le script", "FIN")
       and "undefined" not in " ".join(fr_[5:12] + en_[5:12] + fr_[12] + en_[12]) and "{" not in " ".join(fr_[5:12] + en_[5:12] + fr_[12] + en_[12]))
    ok("… une étape sans après-média n'en montre pas le titre", fr_[12][5].count("Après le média") == 1 and en_[12][5].count("After the media") == 1 and "OnlyChat" not in fr_[12][5])
    ok("la case « Après le média » écrit dans les mêmes champs que la carte de l'étape", 'data-p="etapes.1.apres.0.texte"' in fr_[12][6] and 'data-c="etapes.1.apres"' in fr_[12][6] and "[object" not in fr_[12][6])

    # le miroir entre les deux champs, ajouter et retirer : avec les vrais gestes de l'écran
    def bout_(debut, fin):
        k_ = js_.index(debut)
        return js_[k_:js_.index(fin, k_)]
    r_ = subprocess.run(["node", "-e", "var T = {}, G = {}, touche, filtre, dessine = 0, E = { etapes: [{ prix: 9, nego: ['n'], apres: [{ id: 'p1', texte: 'un', delai: 11, medias: [{ id: '9' }] }] }] };\n"
                         + fonctions_("lire", "poser", "change", "nouvelApres") + """
function dessiner() { dessine++; } function entre() { dessine++; return ''; }
var carte = { dataset: { p: 'etapes.0.apres.0.texte' }, value: 'un', matches: non }, bleue = { dataset: { p: 'etapes.0.apres.0.texte' }, value: 'un', matches: non }, autre = { dataset: { p: 'etapes.0.nego.0' }, value: 'n', matches: non }, champs = [carte, bleue, autre], vise = [], ecoute;
function non() { return false; }
var root = { querySelector: function (q) { vise.push(q); return { focus: function () {}, textContent: '' }; }, addEventListener: function (x, f) { ecoute = f; },
  querySelectorAll: function (q) { return champs.filter(function (c) { return q === '[data-p="' + c.dataset.p + '"]'; }); } };
""" + bout_("  root.addEventListener('input'", "  root.addEventListener('change'") + "var A = {\n" + bout_("    apres: function (b)", "    choisir: function (b)") + """};
var r = [];
bleue.value = 'tapé en bleu'; ecoute({ target: bleue }); r.push([E.etapes[0].apres[0].texte, carte.value, autre.value, dessine, touche]);
carte.value = 'tapé dans la carte'; ecoute({ target: carte }); r.push([E.etapes[0].apres[0].texte, bleue.value, E.etapes[0].apres[0].delai, dessine]);
A.bleu({ dataset: { c: 'etapes.0.apres' } }); r.push([E.etapes[0].apres[1], vise[vise.length - 1]]);
A.bleu({ dataset: { c: 'etapes.0.nego' } }); r.push([E.etapes[0].nego, vise[vise.length - 1]]);
A.ote({ dataset: { c: 'etapes.0.apres', i: '0' } }); r.push(E.etapes[0].apres.length);
A.apres({ dataset: { i: '0' } }); r.push(E.etapes[0].apres[1]);
console.log(JSON.stringify(r));"""], capture_output=True, text=True)
    if r_.returncode:
        print(r_.stderr[-900:])
    m_ = json.loads(r_.stdout or "null") or [[None] * 5] * 6
    ok("taper un après-média dans sa case ou dans la carte de l'étape : l'autre champ suit, sans redessiner la page (le curseur reste), et rien d'autre ne bouge",
       m_[0] == ["tapé en bleu", "tapé en bleu", "n", 0, True] and m_[1] == ["tapé dans la carte", "tapé dans la carte", 11, 0])
    # la page redessinée pendant qu'il écrit : le curseur revient dans le champ où il était, pas dans son jumeau
    r_ = subprocess.run(["node", "-e", fonctions_("dessiner") + """
var D = {}, vue = 'edition', clair, window = { scrollY: 0, scrollTo: function () {} }, document = {}, r = [];
function plat() { return {}; } function montrees() { return []; } function edition() { return ''; }
function champ(nom, bleu) { return { nom: nom, getAttribute: function () { return 'etapes.0.apres.0.texte'; }, closest: function (q) { return q === '.ent' && bleu ? {} : null; }, focus: function () { r.push(nom); } }; }
var carte = champ('carte', false), bleue = champ('bleue', true), corps = { querySelector: function (q) { return q.indexOf('.ent ') === 0 ? bleue : carte; } };
var root = { querySelectorAll: function () { return []; }, contains: function () { return true; }, querySelector: function () { return corps; } };
[carte, bleue].forEach(function (x) { document.activeElement = x; dessiner(); });
console.log(JSON.stringify(r));"""], capture_output=True, text=True)
    ok("la page redessinée : le curseur revient dans la case bleue s'il y était, dans la carte sinon", json.loads(r_.stdout or "0") == ["carte", "bleue"])
    neuf_ = {"id": "", "texte": "", "delai": 30, "medias": []}
    ok("… ajouté depuis la case : un vrai message d'après (même délai que le bouton de la carte), le curseur dans la case ; retiré aussi",
       m_[2] == [neuf_, '.ent [data-p="etapes.0.apres.1.texte"]'] and m_[3] == [["n", ""], '.ent [data-p="etapes.0.nego.1"]'] and m_[4] == 1 and m_[5] == neuf_)
ok("les colonnes des cases : sur la largeur du cadre, jamais trois et une", ".egs{grid-template-columns:repeat(2,minmax(0,1fr))}" in css_ and "grid-auto-flow:column" in css_ and "container-type:inline-size" in css_)
ok("le petit guide de la page parle des quatre cases", all(f"[T.{k_}, T." in js_ for k_ in ("apresMedia", "nego", "chauffe", "passage")))
ok("les textes des quatre cases existent dans les deux langues",
   all(len(re.findall(rf"\b{k_}: '", js_)) == 2 for k_ in "prechauffe prechauffeVide chauffe chauffeVide passage passageVide nego negoVide negoIci chauffeIci passageIci bleuPour bleuMp apresMedia apresMediaIci apresMediaOc".split()) and "bleuMpSauf" not in js_)

# --- le JavaScript de l'écran se lit (une apostrophe mal fermée casse toute la page, en silence)
if shutil.which("node"):
    r_ = subprocess.run(["node", "--check", str(Path(sc.__file__).with_name("scripts_app.js"))], capture_output=True, text=True)
    ok("scripts_app.js passe node --check", r_.returncode == 0)
else:
    print("  (node absent ici : scripts_app.js n'est pas vérifié par cette suite)")

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
