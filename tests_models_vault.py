# -*- coding: utf-8 -*-
"""Le « + » d'Outfits et de Scripts (models_vault.py) : la table unique des
créatrices, par le vrai create_app().

    python tests_models_vault.py

Tout s'écrit dans un dossier temporaire : la table, les photos, le marché, la
configuration du tri. Le Drive et MyPuls sont simulés.
"""
import io
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

import marche
import models_vault as mv
import safe_json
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
td.CONFIG = tmp / "tenues_drive.json"
# Le verrou de l'empreinte de Scripts (scripts_cle) : retiré ici, ce test
# regarde le « + », pas le verrou (tests_scripts_cle.py). Jamais le vrai data/.
import scripts_cle as sk
sk.FICHIER = tmp / "scripts_cle.json"
safe_json.write(sk.FICHIER, {"actif": False, "cles": []})
sc.DOSSIER = tmp / "scripts_site"

MYPULS = {1733: {"nom": "Emmabrn", "plateforme": "MYM"}, 2896: {"nom": "Alicia_valen", "plateforme": "MYM"},
          1116: {"nom": "Lolatacrush", "plateforme": "MYM"}, 3673: {"nom": "Lola ღ", "plateforme": "OF"},
          769: {"nom": "Amelia_xoxo", "plateforme": "MYM"}, 3106: {"nom": "Amelia", "plateforme": "OF"},
          679: {"nom": "Julia_dv", "plateforme": "MYM"}, 3109: {"nom": "Julia", "plateforme": "OF"},
          3992: {"nom": "Lia ᢉ𐭩", "plateforme": "OF"}, 5001: {"nom": "Valeria ✨", "plateforme": "OF"},
          5002: {"nom": "Valeriamym", "plateforme": "MYM"}, 6000: {"nom": "Tg", "plateforme": "TELEGRAM"}}
DRIVE = {"parent": "03 — ALL — Contenus classés",
         "dossiers": [{"id": "dAl", "nom": "Alicia content"}, {"id": "dEm", "nom": "Emma content"}, {"id": "dLo", "nom": "Lola content"},
                      {"id": "dVa", "nom": "Valeria content"}, {"id": "dMa", "nom": "Macarena content"}, {"id": "dX", "nom": "content"}]}
mv.LIRE_DRIVE = lambda: DRIVE


def refus(f, *a, **k):
    try:
        f(*a, **k)
    except mv.Refus as e:
        return str(e)
    return ""


# ---- 1. sans fichier : le marché français d'avant, et rien d'US ------------
print("SANS FICHIER : LE MARCHÉ FRANÇAIS D'AVANT")
cles = [m["cle"] for m in sc.models([])]
check("Scripts : les comptes FR d'avant, dans le même ordre, sans aucune model US",
      cles == ["emma", "alicia", "lola", "lola-of", "amelia", "amelia-of", "julia", "julia-of"], cles)
check("Outfits : les mêmes boutons FR qu'avant, rien d'US",
      ts.models_montrees() == ["alicia", "amelia", "emma", "julia", "lola", "sarah"], ts.models_montrees())
check("Envoi MyPuls : les cinq comptes MYM d'avant",
      envoi.comptes() == {"alicia": 2896, "amelia": 769, "emma": 1733, "julia": 679, "lola": 1116}, envoi.comptes())
check("rien n'est écrit tant qu'on n'ajoute pas", not mv.FICHIER.exists())
e = mv.etat(lambda: MYPULS)
check("le « + » propose les créatrices MyPuls pas encore ajoutées, MYM et OnlyFans seulement",
      sorted(c["id"] for c in e["proposees"]) == [3992, 5001, 5002], e["proposees"])
check("un prénom lisible tiré du pseudo MyPuls", {c["id"]: c["prenom"] for c in e["proposees"]}[3992] == "Lia")
check("les dossiers du « 03 », avec qui les a déjà",
      e["drive"]["parent"] == "03 — ALL — Contenus classés"
      and {x["nom"]: x["de"] for x in e["drive"]["dossiers"]}["Emma content"] == "Emma"
      and {x["nom"]: x["de"] for x in e["drive"]["dossiers"]}["Valeria content"] == "")

check("un nom de dossier se lit d'une seule façon, ici et dans l'onglet Drive",
      mv.cle_drive("María José content") == "mariajose" and mv.cle_drive("Lola  Content") == "lola")

# ---- 2. ajouter --------------------------------------------------------------
print("AJOUTER")
A = lambda **c: mv.ajouter(c, MYPULS, DRIVE)
check("sans créatrice : refusé", "créatrice" in refus(A, drive="dVa", nom="Valeria", marche="us"))
check("une créatrice absente de MyPuls : refusée", "pas (ou plus)" in refus(A, mypuls="9999", drive="dVa", nom="V", marche="us"))
check("un compte Telegram : refusé, en le disant", "MYM et OnlyFans" in refus(A, mypuls="6000", drive="dVa", nom="V", marche="us"))
check("sans dossier Drive : refusé", "dossier Drive" in refus(A, mypuls="5001", nom="Valeria", marche="us"))
check("un dossier sans prénom : refusé", "prénom" in refus(A, mypuls="5001", drive="dX", nom="Valeria", marche="us"))
check("sans drapeau : refusé", "drapeau" in refus(A, mypuls="5001", drive="dVa", nom="Valeria"))
check("une créatrice déjà ajoutée : refusée", "déjà ajoutée" in refus(A, mypuls="1733", drive="dVa", nom="X", marche="fr"))
check("le compte OnlyFans de Lola, déjà ajouté : refusé",
      "déjà" in refus(A, mypuls="3673", drive="dLo", nom="", marche="fr"))
check("rien d'écrit après ces refus", not mv.FICHIER.exists())
e = A(mypuls="5001", drive="dVa", nom="Valeria", marche="us")
check("Valeria ajoutée : son OnlyFans, son dossier Drive, ses livraisons « valeria »",
      e["cle"] == "valeria" and e["livraisons"] == "valeria" and e["drive"] == {"id": "dVa", "nom": "Valeria content"}
      and e["comptes"] == [{"plateforme": "onlyfans", "pseudo": "Valeria ✨", "mypuls": 5001}], e)
check("son drapeau est écrit dans la table de la Bibliothèque (marche.py)", marche.de("valeria") == "us")
check("le fichier garde toute la liste FR, plus Valeria",
      [x["cle"] for x in json.loads(mv.FICHIER.read_text())["models"]] == ["emma", "alicia", "lola", "amelia", "julia", "sarah", "valeria"])
va = next((m for m in sc.models([]) if m["cle"] == "valeria-of"), None)
check("Scripts : elle y est, 🇺🇸, jamais OnlyChat, avec l'onglet Drive", va and va["marche"] == "us" and not va["onlychat"] and va["drive"], va)
sc._COMPTES = lambda: MYPULS
check("Scripts : son compte MyPuls est celui choisi", sc._mypuls_id(va) == 5001)
check("Scripts : une créatrice OnlyChat « Valeria » ne s'y relie pas (US)",
      next(m for m in sc.models([{"id": "ocV", "nom": "Valeria", "plateforme": "onlyfans"}]) if m["cle"] == "valeria-of")["oc"] == "")
check("Outfits : un bouton Valeria, sous 🇺🇸", "valeria" in ts.models_montrees() and ts.marche_de("valeria") == "us")
check("Envois (Outfits, Drive de Scripts) : vers son OnlyFans choisi", envoi.comptes().get("valeria") == 5001)
check("Lola OnlyFans : pas d'onglet Drive (ses envois partent sur son MYM)",
      not next(m for m in sc.models([]) if m["cle"] == "lola-of")["drive"] and next(m for m in sc.models([]) if m["cle"] == "lola")["drive"])
check("le tri automatique n'est PAS allumé (aucune configuration écrite)", not td.CONFIG.exists())
e = mv.etat(lambda: MYPULS)
check("elle disparaît de la liste du « + »", 5001 not in [c["id"] for c in e["proposees"]])
e = A(mypuls="5002", drive="dVa", nom="ignoré", marche="us")
check("un compte MYM sur le même dossier Drive : il rejoint Valeria",
      e["cle"] == "valeria" and [c["plateforme"] for c in e["comptes"]] == ["mym", "onlyfans"] and len(mv.toutes()) == 7, e)
check("ses envois partent alors sur son MYM", envoi.comptes().get("valeria") == 5002)
check("un deuxième OnlyFans sur ce dossier : refusé", "déjà un compte" in refus(A, mypuls="3992", drive="dVa", nom="", marche="us"))
check("un nom déjà pris : refusé", "existe déjà" in refus(A, mypuls="3992", drive="dMa", nom="EMMA", marche="us"))

print("LE TRI, LE DRIVE, RETIRER")
check("tri : refusé tant que le tri n'est pas installé sur la machine", "pas installé" in refus(mv.trier, "valeria", True))
safe_json.write(td.CONFIG, {"dossier": "TENUES", "models": ["emma", "amelia", "julia", "alicia", "lola"], "alerte": ""})
mv.trier("valeria", True)
cfg = json.loads(td.CONFIG.read_text())
check("tri allumé : sa clé ajoutée, le reste du fichier intact",
      cfg["models"] == ["emma", "amelia", "julia", "alicia", "lola", "valeria"] and cfg["dossier"] == "TENUES", cfg)
check("allumé, l'écran le dit", next(m for m in mv.etat(lambda: MYPULS)["models"] if m["cle"] == "valeria")["tri"])
check("changer de Drive avec le tri allumé : refusé", "Éteins" in refus(mv.changer_drive, "valeria", "dMa", DRIVE))
check("retirer avec le tri allumé : refusé", "Éteins" in refus(mv.retirer, "valeria"))
mv.trier("valeria", False)
check("tri éteint : retiré du fichier, les autres gardés", json.loads(td.CONFIG.read_text())["models"] == ["emma", "amelia", "julia", "alicia", "lola"])
check("le dossier d'une autre : refusé", "Emma" in refus(mv.changer_drive, "valeria", "dEm", DRIVE))
e = mv.changer_drive("valeria", "dMa", DRIVE)
check("changer de Drive : ses livraisons suivent, sa clé (ses scripts) reste", e["cle"] == "valeria" and e["livraisons"] == "macarena")
check("Outfits suit le nouveau dossier", "macarena" in ts.models_montrees() and ts.prenom("macarena") == "Valeria")
MYPULS.pop(5001)
m = next(x for x in mv.etat(lambda: MYPULS)["models"] if x["cle"] == "valeria")
check("un compte qui n'est plus sur MyPuls : montré « plus sur MyPuls », pas caché",
      [c["absent"] for c in m["comptes"]] == [False, True], m["comptes"])
mv.retirer("valeria")
check("retirée : plus dans la table, ni Outfits, ni Scripts", mv.une("valeria") is None and "macarena" not in ts.models_montrees()
      and not [x for x in sc.models([]) if x["nom"] == "Valeria"])
safe_json.write(td.REGISTRE, {"macarena": {"sources": {}}})
check("retirée : même avec des photos rangées, pas de bouton Outfits", "macarena" not in ts.models_montrees())

# ---- 3. la photo -------------------------------------------------------------
print("LA PHOTO")
b = io.BytesIO()
Image.new("RGB", (1200, 800), "blue").save(b, "PNG")
mv.poser_photo("emma", b.getvalue())
check("posée en carré 900 px JPEG", Image.open(mv.photo("emma")).size == (900, 900))
check("Scripts la prend (emma)", sc.photo("emma") == mv.photo("emma"))
check("Outfits la prend", ts.tete("emma").startswith("/vault/models/photo/emma?v="))
check("un fichier illisible : refusé", "photo lisible" in refus(mv.poser_photo, "emma", b"pas une photo"))
mv.photo("emma").unlink()

# ---- 4. le site --------------------------------------------------------------
print("LE SITE")
MYPULS[5001] = {"nom": "Valeria ✨", "plateforme": "OF"}
import web_upload as w

w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}, "va1": {"role": "va", "password": "x"}}
w._load_role_definitions = lambda: {"va": {"permissions": {"tenues": {"enabled": True}, "scripts": {"enabled": True}}}}
app = w.create_app()
import acces_mypuls
acces_mypuls._cache.update(comptes=MYPULS, comptes_t=9e18)
# le panneau relit MyPuls à chaque ouverture (force) : list_creators simulé
acces_mypuls.mcp = lambda nom, args: ({"creators": [{"id": i, "pseudo": c["nom"], "platform": {"MYM": "mym", "OF": "onlyfans"}.get(c["plateforme"], c["plateforme"].lower())}
                                                    for i, c in MYPULS.items()]} if nom == "list_creators" else {"erreur": "hors test"})


def client(nom, role):
    c = app.test_client()
    with c.session_transaction() as se:
        se["auth"], se["username"], se["role"] = True, nom, role
    return c


adm, va = client("admin", "admin"), client("va1", "va")
lazy = lambda c, t: c.get(f"/?lazy={t}", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
page = adm.get("/").get_data(as_text=True)
check("pas d'onglet « Models » dans le menu Vault", 'id="tab-vaultmodels"' not in page)
ht = lazy(adm, "tenues")
check("Outfits : le « + » pour un admin", 'class="mvt-plus"' in ht and "/vault/models/app.js" in ht)
check("Outfits : pas de « + » pour un rôle restreint", 'class="mvt-plus"' not in lazy(va, "tenues"))
check("Scripts : le « + » dans l'état d'un admin, pas d'un rôle restreint",
      'class="mvt-plus"' in adm.get("/scripts/etat").get_json().get("plus", "") and not va.get("/scripts/etat").get_json().get("plus"))
j = adm.get("/vault/models/etat").get_json()
check("état : propositions, Drive, et le CSS du panneau", j["ok"] and sorted(c["id"] for c in j["proposees"]) == [3992, 5001, 5002] and ".mvt{" in j["css"], (j.get("erreur"), sorted(c["id"] for c in j["proposees"])))
check("état et JS refusés à un rôle restreint", va.get("/vault/models/etat").status_code == 403 and va.get("/vault/models/app.js").status_code == 403)
for route, data in (("ajouter", {"mypuls": "5001", "drive": "dVa", "nom": "Pirate", "marche": "fr"}), ("retirer", {"cle": "emma"}),
                    ("tri", {"cle": "emma", "allume": "0"}), ("drive", {"cle": "emma", "drive": "dVa"})):
    r = va.post(f"/vault/models/{route}", data=data)
    check(f"{route} : refusé à un rôle restreint (garde du site)", r.status_code == 403)
check("rien n'a bougé après ces refus", mv.une("pirate") is None and mv.une("emma") and json.loads(td.CONFIG.read_text())["models"][0] == "emma")
b = io.BytesIO()
Image.new("RGB", (500, 500), "green").save(b, "JPEG")
r = adm.post("/vault/models/ajouter", data={"mypuls": "5001", "drive": "dVa", "nom": "Essai", "marche": "us",
                                            "photo": (io.BytesIO(b.getvalue()), "p.jpg")},
             content_type="multipart/form-data", headers={"Accept": "application/json"})
j = r.get_json()
check("admin : la créatrice d'essai ajoutée, photo comprise", j and j["ok"] and j["model"] == "essai" and mv.photo("essai"), j)
check("sa photo se sert aux autres rôles", va.get("/vault/models/photo/essai").status_code == 200)
check("Scripts la montre sous 🇺🇸, avec l'onglet Drive",
      any(m["cle"] == "essai-of" and m["marche"] == "us" and m["drive"] for m in adm.get("/scripts/etat").get_json()["models"]))
adm.set_cookie("va_market", "us")
check("Outfits la montre sous 🇺🇸 (livraisons « valeria »)", 'for="tns-m-valeria" data-marche="us">' in lazy(adm, "tenues"))
r = adm.post("/vault/models/retirer", data={"cle": "essai"}, headers={"Accept": "application/json"})
check("admin : retirée, elle quitte Outfits et Scripts", r.get_json()["ok"] and "tns-m-valeria" not in lazy(adm, "tenues")
      and not any(m["cle"] == "essai-of" for m in adm.get("/scripts/etat").get_json()["models"]))
check("le tri automatique n'a jamais été allumé pour elle", "valeria" not in json.loads(td.CONFIG.read_text())["models"])

# ---- 5. le verrou de l'empreinte, sur le vrai site ----------------------------
print("LE VERROU DE SCRIPTS")
safe_json.write(sk.FICHIER, {"actif": True, "cles": []})
w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}, "va1": {"role": "va", "password": "x"},
                             "samaali": {"role": "admin", "password": "x"}}
moi = client("samaali", "admin")
for qui, cl in (("propriétaire", moi), ("autre admin", adm), ("rôle restreint qui a la case", va)):
    check(f"{qui} : /scripts/etat fermé", cl.get("/scripts/etat").status_code == 403)
h = lazy(moi, "scripts")
etat = json.loads(__import__("html").unescape(h.split('data-etat="', 1)[1].split('"', 1)[0]))
check("propriétaire : l'onglet sert le verrou, pas l'écran", 'id="sco-cle"' in h and '<script src="/scripts/cle.js' in h
      and '<script src="/scripts/app.js' not in h and etat["proprio"] and etat["actif"] and not etat["ouvert"])
h = lazy(adm, "scripts")
check("autre admin : l'onglet dit fermé", 'id="sco-cle"' in h and not json.loads(__import__("html").unescape(h.split('data-etat="', 1)[1].split('"', 1)[0]))["proprio"])
check("autre admin : ne pose pas sa clé", adm.post("/scripts/cle/defi", json={"quoi": "creer"}).status_code == 400)
check("rôle restreint : le garde du site refuse le défi", va.post("/scripts/cle/defi", json={"quoi": "creer"}).status_code == 403)
check("propriétaire : défi d'enregistrement servi", moi.post("/scripts/cle/defi", json={"quoi": "creer"}).get_json()["publicKey"]["authenticatorSelection"]["userVerification"] == "required")
safe_json.write(sk.FICHIER, {"actif": False, "cles": []})

print(f"\n{OK} OK, {KO} échec(s)")
sys.exit(1 if KO else 0)
