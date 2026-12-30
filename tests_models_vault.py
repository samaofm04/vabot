# -*- coding: utf-8 -*-
"""Vault › Models (models_vault.py) : la table unique de Tenues et Scripts,
par le vrai create_app().

    python tests_models_vault.py

Tout s'écrit dans un dossier temporaire : la table, les photos, le marché.
"""
import io
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

import marche
import models_vault as mv
import scripts_site as sc
import tenues_drive as td
import tenues_envoi as envoi
import tenues_site as ts

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom + ("" if cond else f"  → {detail}"))


tmp = Path(tempfile.mkdtemp())
mv.FICHIER, mv.PHOTOS = tmp / "models_vault.json", tmp / "models_vault"
marche.FICHIER = tmp / "identity_market.json"
marche._CACHE.update(sig=None, data={})
td.REGISTRE, ts.CACHE = tmp / "registre.json", tmp / "vues"
sc.DOSSIER = tmp / "scripts_site"
TRI = td.BOT_DIR / "data" / "tenues_drive.json"
tri_avant = TRI.read_bytes() if TRI.exists() else None

# ---- 1. sans fichier : exactement les listes en dur du 30/12/2026 ----------
print("SANS FICHIER : LA LISTE D'AVANT")
cles = [m["cle"] for m in sc.models([])]
check("Scripts : mêmes comptes, même ordre qu'avant",
      cles == ["emma", "alicia", "lola", "lola-of", "amelia", "amelia-of", "julia", "julia-of", "lexie-of", "lia-of"], cles)
check("Scripts : Lexie et Lia US, hors OnlyChat ; les autres FR",
      all((m["marche"], m["onlychat"]) == (("us", False) if m["cle"] in ("lexie-of", "lia-of") else ("fr", True)) for m in sc.models([])))
check("Tenues : mêmes boutons qu'avant (Paloma = Lexie)",
      ts.models_montrees() == ["alicia", "amelia", "emma", "julia", "paloma", "lia", "lola", "sarah"]
      and ts.prenom("paloma") == "Lexie", ts.models_montrees())
check("Envoi Tenues → MyPuls : les cinq comptes MYM d'avant, jamais OnlyFans",
      envoi.comptes() == {"alicia": 2896, "amelia": 769, "emma": 1733, "julia": 679, "lola": 1116}, envoi.comptes())
check("rien n'est écrit tant qu'on n'enregistre pas", not mv.FICHIER.exists())

# ---- 2. le formulaire, sans le site -----------------------------------------
print("AJOUTER UNE MODEL")
MYPULS = {4729: {"nom": "𝓁𝑒𝓍𝒾𝑒", "plateforme": "OF"}, 3992: {"nom": "Lia ᢉ𐭩", "plateforme": "OF"},
          1733: {"nom": "Emmabrn", "plateforme": "MYM"}, 5001: {"nom": "Luna ✨", "plateforme": "OF"},
          5002: {"nom": "Lunamym", "plateforme": "MYM"}}
for i, c in [(679, "Julia_dv"), (769, "Amelia_xoxo"), (1116, "Lolatacrush"), (2896, "Alicia_valen"), (3106, "Amelia"),
             (3109, "Julia"), (3673, "Lola ღ")]:
    MYPULS[i] = {"nom": c, "plateforme": "OF" if i > 3000 else "MYM"}


def refus(champs):
    try:
        mv.enregistrer(champs, MYPULS)
    except mv.Refus as e:
        return str(e)
    return ""


check("sans nom : refusé", "nom" in refus({"nom": " ", "marche": "us", "onlyfans": "5001"}))
check("sans marché : refusé", "marché" in refus({"nom": "Luna", "onlyfans": "5001"}))
check("sans aucun compte : refusé", "au moins un compte" in refus({"nom": "Luna", "marche": "us"}))
check("un id MYM donné pour OnlyFans : refusé", "pas un compte OnlyFans" in refus({"nom": "Luna", "marche": "us", "onlyfans": "5002"}))
check("un id inconnu de MyPuls : refusé", "n'existe pas" in refus({"nom": "Luna", "marche": "us", "onlyfans": "9999"}))
check("le compte d'une autre : refusé", "Lexie" in refus({"nom": "Luna", "marche": "us", "onlyfans": "4729"}))
check("un nom déjà pris : refusé", "existe déjà" in refus({"nom": "LEXIE", "marche": "us", "onlyfans": "5001"}))
check("rien d'écrit après ces refus", not mv.FICHIER.exists())

e = mv.enregistrer({"nom": "Luna", "marche": "us", "onlyfans": "5001"}, MYPULS)
check("Luna enregistrée : clé luna, compte OnlyFans 5001 au pseudo MyPuls",
      e == {"cle": "luna", "nom": "Luna", "livraisons": "luna", "masquee": False,
            "comptes": [{"plateforme": "onlyfans", "pseudo": "Luna ✨", "mypuls": 5001}]}, e)
d = json.loads(mv.FICHIER.read_text())
check("le fichier garde toute la liste, plus Luna à la fin",
      [x["cle"] for x in d["models"]] == ["emma", "alicia", "lola", "amelia", "julia", "lexie", "lia", "sarah", "luna"])
check("le marché est écrit dans la table de la Bibliothèque (marche.py)",
      marche.de("luna") == "us" and json.loads(marche.FICHIER.read_text()).get("luna") == "us")
luna = next((m for m in sc.models([]) if m["cle"] == "luna-of"), None)
check("Scripts : Luna y est, US, jamais OnlyChat, son id MyPuls", luna and luna["marche"] == "us" and not luna["onlychat"]
      and luna["mypuls"] == 5001, luna)
sc._COMPTES = lambda: MYPULS
check("Scripts : son compte MyPuls est l'id choisi", sc._mypuls_id(luna) == 5001)
check("Scripts : une créatrice OnlyChat « Luna » ne s'y relie pas (US)",
      sc.models([{"id": "ocL", "nom": "Luna", "plateforme": "onlyfans"}])[-1]["cle"] == "oc-ocL"
      and next(m for m in sc.models([{"id": "ocL", "nom": "Luna", "plateforme": "onlyfans"}]) if m["cle"] == "luna-of")["oc"] == "")
check("Tenues : un bouton Luna, sous 🇺🇸", "luna" in ts.models_montrees() and ts.marche_de("luna") == "us")
check("Envoi MyPuls : pas Luna (OnlyFans seulement)", "luna" not in envoi.comptes())
check("le tri automatique de ses photos n'est PAS allumé (tenues_drive.json intact)",
      (TRI.read_bytes() if TRI.exists() else None) == tri_avant)

print("MODIFIER, MASQUER")
e = mv.enregistrer({"cle": "luna", "nom": "Luna B", "marche": "fr", "onlyfans": "5001", "mym": "5002", "livraisons": "lunab"}, MYPULS)
check("modifier : la clé ne change pas, les deux comptes, MYM d'abord",
      e["cle"] == "luna" and e["nom"] == "Luna B" and [c["plateforme"] for c in e["comptes"]] == ["mym", "onlyfans"]
      and e["livraisons"] == "lunab", e)
check("modifier : le marché suit", marche.de("luna") == "fr")
check("Scripts : deux comptes, luna et luna-of, FR", [m["cle"] for m in sc.models([]) if m["nom"] == "Luna B"] == ["luna", "luna-of"])
check("Envoi MyPuls : son compte MYM, sous son nom de livraisons", envoi.comptes().get("lunab") == 5002)
mv.masquer("luna", True)
check("masquée : ni Scripts, ni Tenues, ni envoi", not [m for m in sc.models([]) if m["nom"] == "Luna B"]
      and "lunab" not in ts.models_montrees() and "lunab" not in envoi.comptes())
check("masquée : sa créatrice OnlyChat ne revient pas sous son nom OnlyChat",
      not [m for m in sc.models([{"id": "ocM", "nom": "Lunamym", "plateforme": "mym"}]) if m["oc"] == "ocM"])
safe_json = __import__("safe_json")
safe_json.write(td.REGISTRE, {"lunab": {"sources": {}}})
check("masquée : même avec des photos rangées, pas de bouton Tenues", "lunab" not in ts.models_montrees())
check("un nom pris par une masquée : refusé, en le disant", "masquée" in refus({"nom": "luna b", "marche": "fr", "onlyfans": "5001"}))
mv.masquer("luna", False)
check("de nouveau visible", "lunab" in ts.models_montrees())
mv.retirer("luna")
check("retirée de la table", mv.une("luna") is None and [x["cle"] for x in mv.toutes()][-1] == "sarah")

# ---- 3. la photo -------------------------------------------------------------
print("LA PHOTO")
b = io.BytesIO()
Image.new("RGB", (1200, 800), "blue").save(b, "PNG")
mv.poser_photo("lexie", b.getvalue())
check("posée en carré 900 px JPEG", Image.open(mv.photo("lexie")).size == (900, 900))
check("Scripts la prend (lexie-of)", sc.photo("lexie-of") == mv.photo("lexie"))
check("Tenues la prend (paloma)", ts.tete("paloma").startswith("/vault/models/photo/lexie?v="))
try:
    mv.poser_photo("lexie", b"pas une photo")
    check("un fichier illisible : refusé", False)
except mv.Refus:
    check("un fichier illisible : refusé", True)

# ---- 4. le site --------------------------------------------------------------
print("LE SITE")
import web_upload as w

w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}, "va1": {"role": "va", "password": "x"}}
w._load_role_definitions = lambda: {"va": {"permissions": {"tenues": {"enabled": True}, "scripts": {"enabled": True}}}}
app = w.create_app()
import acces_mypuls
acces_mypuls._cache.update(comptes=MYPULS, comptes_t=9e18)


def client(nom, role):
    c = app.test_client()
    with c.session_transaction() as se:
        se["auth"], se["username"], se["role"] = True, nom, role
    return c


adm, va = client("admin", "admin"), client("va1", "va")
page = adm.get("/").get_data(as_text=True)
check("menu Vault : « Models » pour un admin", 'id="tab-vaultmodels"' in page)
check("menu Vault : pas de « Models » pour un rôle restreint", 'id="tab-vaultmodels"' not in va.get("/").get_data(as_text=True))
frag = adm.get("/?lazy=vaultmodels", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
check("l'onglet se charge seul (lazy), avec son script", 'id="mvt-root"' in frag and "/vault/models/app.js" in frag)
check("onglet refusé à un rôle restreint", va.get("/?lazy=vaultmodels", headers={"X-Tab-Ajax": "1"}).status_code == 403)
j = adm.get("/vault/models/etat").get_json()
check("état : les models et la liste MyPuls, avec qui a quel compte",
      j["ok"] and len(j["models"]) == 8 and any(c["id"] == 4729 and c["pris"] == "Lexie" for c in j["comptes"])
      and any(c["id"] == 5001 and c["plateforme"] == "onlyfans" and not c["pris"] for c in j["comptes"]), j.get("erreur"))
check("état : refusé à un rôle restreint", va.get("/vault/models/etat").status_code == 403)
r = va.post("/vault/models/enregistrer", data={"nom": "Pirate", "marche": "fr", "onlyfans": "5001"})
check("enregistrer : refusé à un rôle restreint (garde du site)", r.status_code == 403 and mv.une("pirate") is None)
r = va.post("/vault/models/masquer", data={"cle": "emma", "masquee": "1"})
check("masquer : refusé à un rôle restreint", r.status_code == 403 and not mv.une("emma")["masquee"])
b = io.BytesIO()
Image.new("RGB", (500, 500), "green").save(b, "JPEG")
r = adm.post("/vault/models/enregistrer", data={"nom": "Essai", "marche": "us", "onlyfans": "5001",
                                                "photo": (io.BytesIO(b.getvalue()), "p.jpg")},
             content_type="multipart/form-data", headers={"Accept": "application/json"})
j = r.get_json()
check("admin : la model d'essai ajoutée, photo comprise", j and j["ok"] and j["model"] == "essai" and mv.photo("essai"), j)
check("admin : sa photo se sert aux autres rôles (Tenues, Scripts)", va.get("/vault/models/photo/essai").status_code == 200)
check("Scripts (/scripts/etat) la montre sous 🇺🇸",
      any(m["cle"] == "essai-of" and m["marche"] == "us" for m in adm.get("/scripts/etat").get_json()["models"]))
adm.set_cookie("va_market", "us")
ht = adm.get("/?lazy=tenues", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
check("Tenues la montre sous 🇺🇸", 'for="tns-m-essai" data-marche="us">' in ht)
r = adm.post("/vault/models/masquer", data={"cle": "essai", "masquee": "1"}, headers={"Accept": "application/json"})
ht = adm.get("/?lazy=tenues", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
check("admin : masquée, elle quitte Tenues et Scripts", r.get_json()["ok"] and "tns-m-essai" not in ht
      and not any(m["cle"] == "essai-of" for m in adm.get("/scripts/etat").get_json()["models"]))
check("le tri automatique n'a toujours pas bougé", (TRI.read_bytes() if TRI.exists() else None) == tri_avant)
check("le JS servi", adm.get("/vault/models/app.js").status_code == 200 and va.get("/vault/models/app.js").status_code == 403)

print(f"\n{OK} OK, {KO} échec(s)")
sys.exit(1 if KO else 0)
