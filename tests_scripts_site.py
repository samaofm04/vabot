# -*- coding: utf-8 -*-
"""tests_scripts_site.py — l'onglet Scripts contre un faux OnlyChat et un faux
MyPuls. Rien ne sort sur le réseau, rien n'est écrit dans le vrai data/.

    python tests_scripts_site.py
"""
import copy
import io
import json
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
        self.medias = {"dA": [{"id": f"oc{i}", "type": "video" if i == 3 else "photo", "mymMediaId": str(77000000 + i), "description": None,
                               "thumbnailUrl": "https://img.exemple/x.jpg", "duration": 27} for i in range(4)]}
        self.descriptions, self.par, self.mortes = {}, [], set()
        self.chez = {CLE: ["cr1", "cr2"], CLE2: ["of1", "of2", "cr2", "of9"]}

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
        s.update(name=args.get("name", s.get("name")), description=args.get("description", ""), steps=etapes, updatedAt=f"2026-12-27T10:00:{self.neuf('')}Z",
                 strictCooldownAfterFullBuy=args.get("strictCooldownAfterFullBuy", False), scriptTimeoutHours=args.get("scriptTimeoutHours", 1.5))
        if "hiddenBelowFirstTier" in args:
            s["hiddenBelowFirstTier"] = args["hiddenBelowFirstTier"]
        self.scripts[s["id"]] = s
        return s

    def __call__(self, cle, corps):
        nom, a = corps["params"]["name"], corps["params"]["arguments"]
        self.appels.append((nom, copy.deepcopy(a)))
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
        return 200, "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": 1, "result": r}, ensure_ascii=False) + "\n\n"

    def f_list_creators(self, a):
        tous = {"cr1": ("Emmabrn", "mym"), "cr2": ("Autre", "onlyfans"), "of1": ("Lola ღ", "onlyfans"), "of2": ("Kiara", "onlyfans"),
                "of9": ("𝓂𝒾𝒶", "onlyfans")}
        return {"data": [{"id": i, "name": tous[i][0], "platform": tous[i][1]} for i in self.chez[self.cle]]}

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
    def f_list_folders(self, a): return {"data": [{"id": "dA", "name": "SCRIPT BED VERT", "mediaCount": 4}]}
    def f_list_media(self, a): return {"data": self.medias[a["folderId"]]}
    def f_get_media_batch(self, a): return {"data": [x for l in self.medias.values() for x in l if x["id"] in a["mediaIds"]]}
    def f_update_media(self, a): self.descriptions[a["mediaId"]] = a["description"]; return {}
    def f_list_vault_lists(self, a): return {"collections": [{"id": "900", "name": "SCRIPT BED VERT", "synced": False}]}
    def f_sync_media(self, a): return {}
    def f_generate_script_description(self, a): return {"description": "Texte de l'IA"}


F = Faux()
oc._poster = F


QUOTA, DECRITS = [99], set()


def faux_mypuls(outil, a):
    if outil == "list_media_collections":
        return {"collections": [{"id": "900", "name": "SCRIPT BED VERT ", "photos": 3, "videos": 1}, {"id": "901", "name": "8/26", "photos": 40, "videos": 0},
                                {"id": "902", "name": "1. 🌛 LIT/MARON", "photos": 2, "videos": 2}, {"id": "903", "name": "FEED", "photos": 1, "videos": 0}]}
    if outil == "list_media":
        return {"media": [{"id": str(77000000 + i), "type": "photo", "duration": "", "thumb_url": "https://img.exemple/y.jpg", "meta": {"description": None}} for i in range(4)], "next_cursor": None}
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
ok("dossiers de script reconnus", [x["script"] for x in v] == [True, False, True, False])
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
r = c.get("/scripts/vignette/emma/mym/77000003")
ok("grande photo refusée : la petite, sans rester pour toujours", r.status_code == 200 and vus[-1].endswith("y.jpg") and not (sc.VUES / "emma-mym-77000003.jpg").exists())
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
F.f_list_creators = lambda a: {"data": _vrai(a)["data"]} if F.cle == CLE else {"data": [{"id": "of1", "name": "Lola", "platform": "onlyfans"}, {"id": "of3", "name": "LOLA", "platform": "onlyfans"}]}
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
d["medias"]["oc:ocX"] = {"type": "photo", "mym": ["88000301"]}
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

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
