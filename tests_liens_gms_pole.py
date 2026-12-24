# -*- coding: utf-8 -*-
"""tests_liens_gms_pole.py — « Lien GetMySocial » du pôle IG (24/12/2026).

Sans réseau et sans rien écrire dans le vrai data/ :
  1. La création reprend les trackings du lien du VA (aucun créé), part en
     Bridge sur un domaine qui accepte encore les liens, garde le 18+.
  2. Hors France → Lexie : seulement pour les VA de Noum.
  3. L'ancien lien GetMySocial est montré tel quel, après les neufs.
  4. Les ratés : page relue autrement = coupée et jamais donnée ; plafond.
  5. La modification ne renvoie pas les boutons (tracking gardé).
  6. Un premier lien par model, la photo d'OpenScale, le changement de nom.

Lancement : python tests_liens_gms_pole.py
"""
from __future__ import annotations

import copy
import io
import os
import pathlib
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
os.chdir(BOT)
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

VRAIS = [BOT / "data" / n for n in ("liens_jb_fr.json", "liens_gms_pole.json")]
AVANT = [f.stat().st_mtime if f.exists() else None for f in VRAIS]

import gms                              # noqa: E402
import liens_fr                         # noqa: E402
import liens_gms_pole as lgp            # noqa: E402
import liens_jb_fr as lj                # noqa: E402
import liens_va                         # noqa: E402
import pages_va                         # noqa: E402
import safe_json                        # noqa: E402

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label
          + (f"  [{str(detail)[:400]}]" if detail and not cond else ""))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="tst_gms_pole_"))
lj.ETAT = TMP / "liens_jb_fr.json"
lgp.ETAT = TMP / "liens_gms_pole.json"
lj.time.sleep = lambda s: None

TRK = {"of": "https://onlyfans.com/amelia.mrn/c149", "mym": "https://mym.fans/app/t/abc"}
safe_json.write(lj.ETAT, {"liens": {
    "71:amelia": {"numero": 3, "display_name": "Amelia JB 3 @vieux", "link_id": "lnk_vieux",
                  "public_url": "https://getmysocial.com/ameliapeachy", "trackings": dict(TRK)},
    "72:amelia": {"numero": 4, "display_name": "Amelia JB 4 @neuf", "link_id": "", "preess": True,
                  "public_url": "https://preess.me/ameliacoco", "trackings": dict(TRK)}}})

GABARIT = {"id": "lnk_tlg", "bio": "Bio", "name_user": "Amelia", "whitelabel": True,
           "domain": "getmysocial.com", "deeplink_mode": "tap",
           "buttons": [{"block_id": "b1", "label": "OF", "url": "https://onlyfans.com/lashwana/c45"},
                       {"block_id": "b2", "label": "MYM", "url": "https://mym.fans/Lashwana"}]}
PAGES, APPELS, COUPES = {}, [], []
ABIME = {"v": False}
REFUS = {"v": ""}


def faux_call_tool(nom, args=None, **k):
    args = copy.deepcopy(args or {})
    APPELS.append((nom, args))
    if nom == "create_link":
        if REFUS["v"]:
            return {"ok": False, "error": REFUS["v"]}
        lid = f"lnk_new{len(PAGES) + 1}"
        PAGES[lid] = {**args, "id": lid, "domain": args.get("domain")}
        return {"ok": True, "data": {"id": lid, "domain": args.get("domain")}}
    if nom == "update_link":
        PAGES.get(args.get("link_id"), {}).update(args)
        return {"ok": True, "data": {"id": args.get("link_id")}}
    return {"ok": False, "error": "inattendu"}


def faux_get_link(lid, team=None):
    page = copy.deepcopy(PAGES.get(lid) or {})
    if ABIME["v"]:
        page["buttons"] = copy.deepcopy(GABARIT["buttons"])
    return {"ok": True, "link": page}


gms._call_tool = faux_call_tool
gms.get_link = faux_get_link
gms.disable_link = lambda lid: (COUPES.append(lid), {"ok": True})[1]
gms.adresse_du_lien = lambda lid, sc="", lien=None: f"https://{(lien or {}).get('domain')}/{sc}"
liens_fr.lien_de_base = lambda m: "lnk_tlg"
liens_fr.lire_lien = lambda lid: copy.deepcopy(GABARIT)
liens_fr.gms_indisponible = lambda: ""
liens_fr.creer_tracking = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("aucun tracking à créer"))
liens_fr._mots_doux = lambda model, essai: f"{model}doux{essai}"
liens_va.groupe_manager = lambda equipe, nom: "grp"


def boutons_of(lid):
    return PAGES[lid]["buttons"]


# 1. création avec le tracking du VA
r = lgp.creer(72, "neuf", "amelia", False)
crees = [a for n, a in APPELS if n == "create_link"]
c = crees[0] if crees else {}
check("un lien est créé et son adresse rendue", r["ok"] and r["url"].startswith("https://comesayhi.page/"), r)
check("ses trackings, rien que les siens",
      [b["url"] for b in c.get("buttons", [])] == [TRK["of"], TRK["mym"]], c.get("buttons"))
check("18+ au clic sur chaque bouton", all(b.get("is_age_restricted") for b in c.get("buttons", [])))
check("Bridge, dans VA JB FR, jamais sur getmysocial.com",
      c.get("deeplink_mode") == "bridge" and c.get("team_id") == lj.EQUIPE
      and c.get("domain") == "comesayhi.page" and c.get("bridge", {}).get("handle") == c.get("shortcode"), c)
check("VA hors Noum : aucune redirection hors France",
      all(not b.get("geofilters") for b in c.get("buttons", [])))
check("il est montré ensuite, le lien preess n'est pas confondu avec un lien GetMySocial",
      lgp.urls(72, "amelia") == [r["url"]], lgp.urls(72, "amelia"))

# 2. Noum : hors FR → Lexie
APPELS.clear()
r = lgp.creer(72, "neuf", "amelia", True)
c = [a for n, a in APPELS if n == "create_link"][0]
g = c["buttons"][0].get("geofilters") or []
pays = {x["country_code"] for x in g}
check("VA de Noum : hors FR → Lexie sur chaque bouton, la France et la Belgique gardées",
      r["ok"] and all(b.get("geofilters") for b in c["buttons"]) and len(pays) > 200
      and not pays & {"FR", "BE", "CH"} and {x["destination_url"] for x in g} == {lgp.BASE_HORS_FR}, (r, len(pays)))

# 3. l'ancien lien GetMySocial d'abord
check("ancien lien JB montré tel quel", lgp.urls(71, "amelia") == ["https://getmysocial.com/ameliapeachy"])
r = lgp.creer(71, "vieux", "amelia", False)
check("un neuf passe devant, l'ancien reste",
      lgp.urls(71, "amelia") == [r["url"], "https://getmysocial.com/ameliapeachy"], lgp.urls(71, "amelia"))

# 4. les ratés
avant = lgp.urls(71, "amelia")
ABIME["v"] = True
r = lgp.creer(71, "vieux", "amelia", False)
ABIME["v"] = False
check("page relue avec d'autres adresses : coupée, jamais donnée",
      not r["ok"] and len(COUPES) == 1 and lgp.urls(71, "amelia") == avant, (r, COUPES))
REFUS["v"] = "403 plan_limit reached"
r = lgp.creer(71, "vieux", "amelia", False)
REFUS["v"] = ""
check("offre pleine : dit, rien de noté", not r["ok"] and "plein" in r["erreur"]
      and lgp.urls(71, "amelia") == avant, r)
for _ in range(lgp.MAX):
    lgp.creer(71, "vieux", "amelia", False)
check(f"jamais plus de {lgp.MAX} liens", len(lgp.urls(71, "amelia")) == lgp.MAX
      and not lgp.creer(71, "vieux", "amelia", False)["ok"], lgp.urls(71, "amelia"))
check("sans lien de base : rien n'est créé", not lgp.creer(99, "x", "amelia", False)["ok"])
check("Lia : pas de lien GetMySocial", not lgp.creer(71, "vieux", "lia", False)["ok"])

# 5. modification
vus = {}


def faux_modifier(gid, uid, pg, lid, equipe, nom, bio, bouton, couleur, photo, fond=None, noter=None):
    vus.update(lid=lid, equipe=equipe, nom=nom, bio=bio, bouton=bouton)
    noter({"nom": nom, "bio": bio})
    return {"ok": True, "faits": ["nom"], "erreur": ""}


pages_va._modifier = faux_modifier
ancien = lgp.urls(71, "amelia").index("https://getmysocial.com/ameliapeachy") + 1
r = lgp.modifier(71, "amelia", ancien, nom="Mimi")
check("✏️ de l'ancien lien : c'est bien le sien, sans toucher aux boutons",
      r["ok"] and vus["lid"] == "lnk_vieux" and vus["equipe"] == lj.EQUIPE and vus["bouton"] is None
      and lgp.liens(71, "amelia")[ancien - 1].get("nom") == "Mimi"
      and lgp.urls(71, "amelia")[ancien - 1] == "https://getmysocial.com/ameliapeachy", (r, vus))
check("numéro inconnu : refusé", not lgp.modifier(71, "amelia", 99, nom="x")["ok"])
check("l'ancien lien garde son adresse", not lgp.modifier(71, "amelia", ancien, adresse="neuf")["ok"])

# le nom (adresse) d'un lien neuf
APPELS.clear()
r = lgp.modifier(72, "amelia", 1, adresse="Emma Cutie")
maj = [a for n, a in APPELS if n == "update_link"]
check("changer le nom : « Emma Cutie » devient emmacutie, la nouvelle adresse est montrée",
      r["ok"] and r["url"].endswith("/emmacutie") and maj and maj[0]["shortcode"] == "emmacutie"
      and "buttons" not in maj[0] and lgp.urls(72, "amelia")[0] == r["url"], (r, maj))
faux_avant = gms._call_tool
gms._call_tool = lambda n, a=None, **k: {"ok": False, "error": "409 shortcode_taken"}
r = lgp.modifier(72, "amelia", 1, adresse="dejapris")
gms._call_tool = faux_avant
check("nom pris : on le dit, rien ne change",
      not r["ok"] and r["erreur"] == lgp.PRIS and lgp.urls(72, "amelia")[0].endswith("/emmacutie"), r)
check("nom trop court : refusé", not lgp.modifier(72, "amelia", 1, adresse="a!")["ok"])

# un premier lien par model, pas deux au double clic
n = len(lgp.urls(72, "amelia"))
r = lgp.creer(72, "neuf", "amelia", False, premier=True)
check("premier lien déjà là : rendu, pas recréé", r["ok"] and len(lgp.urls(72, "amelia")) == n, r)

# la photo d'OpenScale
(TMP / "liens_gms_photos").mkdir()
(TMP / "liens_gms_photos" / "emma.jpg").write_bytes(b"jpg")
envois = []
pages_va.preparer_photo = lambda octets, taille=None: (octets, "")
pages_va.envoyer_images = lambda equipe, photo=None, fond=None: (
    envois.append(equipe), {"ok": True, "photo": "https://images.getmysocial.com/e.jpg"})[1]
safe_json.write(lj.ETAT, {"liens": {f"{u}:emma": {"numero": u, "trackings": {"mym": TRK["mym"]}}
                                    for u in (81, 82)}})
APPELS.clear()
lgp.creer(81, "a", "emma", False)
lgp.creer(82, "b", "emma", False)
crees = [a for n, a in APPELS if n == "create_link"]
check("la photo de la model sur la page, envoyée une seule fois",
      len(envois) == 1 and [c.get("profile_picture") for c in crees]
      == ["https://images.getmysocial.com/e.jpg"] * 2, (envois, crees))

# 6. le menu
safe_json.write(lj.ETAT, {"liens": {}})
vue = lgp._vue("amelia", lgp.urls(72, "amelia"))
check("menu : un ✏️ par lien puis ➕, persistant",
      vue.timeout is None and [i.custom_id for i in vue.children]
      == ["gl:pen:amelia:1", "gl:pen:amelia:2", "gl:add:amelia:0"], [i.custom_id for i in vue.children])
fen = lgp._Fenetre("amelia", 1, {"bridge": True, "shortcode": "emmacutie"})
check("fenêtre d'un lien neuf : cinq champs, le nom du lien en premier",
      len(fen.children) == 5 and fen.adresse.default == "emmacutie" and lgp._Fenetre("amelia", 1, {}).adresse is None,
      len(fen.children))
check("Noum reconnu à son rôle",
      lgp.est_noum(types.SimpleNamespace(roles=[types.SimpleNamespace(name="Noum")]))
      and not lgp.est_noum(types.SimpleNamespace(roles=[types.SimpleNamespace(name="Amelia")])))

check("isolation : rien écrit dans le vrai data/",
      AVANT == [f.stat().st_mtime if f.exists() else None for f in VRAIS])
print(f"{len(OKS)} OK, {len(FAILS)} FAIL")
sys.exit(1 if FAILS else 0)
