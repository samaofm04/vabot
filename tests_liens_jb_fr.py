# -*- coding: utf-8 -*-
"""tests_liens_jb_fr.py — quatre liens GetMySocial neufs par VA de You FR.

Propriétaire, 10/11/2026, devant l'équipe GetMySocial « VA JB FR » : « je veux
que tout le monde ait un lien pour les 4 models Amelia, Emma, Lola et
Alicia », « crée que des nouveaux liens », et dans 🗓️・répartition-va,
chaque VA « sous les 4 models ».

Ce que ce fichier prouve, sans réseau et sans rien écrire dans le vrai data/ :
  1. Qui : You FR seul, les 4 models, les membres qui ont un rôle de model.
  2. La création : la PAGE d'abord (dans VA JB FR, dans le groupe de la
     model, à l'image de la page modèle, sans bouton OF/MYM), puis les
     trackings à son nom, puis les boutons vers eux ; registre à part ;
     idempotent.
  3. Les ratés : page refusée = aucun tracking et arrêt ; adresse prise =
     la suivante ; tracking raté = page gardée et reprise ; boutons refusés =
     trackings gardés et repris (jamais recréés) ; plafond de l'offre = arrêt.
  4. Le passage : tout ce qui manque, arrêt après deux échecs de suite.
  5. La liste : sous les 4 models, chaque VA avec son lien JB ; Sarah et
     Julia restent par rôle.
  6. Le cog : passage des 30 minutes et rôle donné.

Lancement : python tests_liens_jb_fr.py
"""
from __future__ import annotations

import asyncio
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

VRAIS = [BOT / "data" / n for n in ("liens_jb_fr.json", "liens_va_fr.json", "jailbreak.json",
                                     "jb_va_liens.json", "comptes_tickets.json")]
AVANT = [f.stat().st_mtime if f.exists() else None for f in VRAIS]

import gms                              # noqa: E402
import guild_features as gf             # noqa: E402
import liens_fr                         # noqa: E402
import liens_jb_fr as lj                # noqa: E402
import liens_va                         # noqa: E402

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label
          + (f"  [{str(detail)[:400]}]" if detail and not cond else ""))


ns = types.SimpleNamespace
TMP = pathlib.Path(tempfile.mkdtemp(prefix="tst_liens_jb_"))
lj.ETAT = TMP / "liens_jb_fr.json"
import salon_liens as _sl               # noqa: E402
_sl.ETAT = TMP / "salon_liens_etat.json"     # le cog appelle aussi le salon 🔗・liens
lj.time.sleep = lambda s: None
# Les sections 1 à 6 essaient l'ANCIEN chemin (page GetMySocial d'abord), gardé
# dans le code ; la section 7 essaie celui en service depuis le 12/12/2026.
lj.SANS_GMS = False
YOU_FR, YOU_US = int(gf.YOU_FR_GUILD_ID), int(gf.YOU_US_GUILD_ID)

# ── faux GetMySocial et MyPuls ────────────────────────────────────────────
GABARITS = {
    m: {"id": f"lnk_{m}tlg", "shortcode": f"{m}tlg", "bio": f"Bio {m}", "name_user": m.capitalize(),
        "profile_picture": f"https://images.getmysocial.com/{m}/pp.jpg",
        "profile_picture_slides": [{"url": f"https://images.getmysocial.com/{m}/s1.jpg",
                                    "media_type": "image", "_id": "abc"}],
        "background_image": f"https://images.getmysocial.com/{m}/bg.jpg",
        "background_color": 0, "texts_color": 0, "buttons_styles": 0, "template": 0,
        "font_family": 1, "verified_badge": True, "location": {"display": 0, "text_color": ""},
        "whitelabel": True,
        "status": "active", "group_id": None, "team_id": None, "notes": None,
        "buttons": ([{"block_id": "b1", "label": "Mon OF", "url": "https://onlyfans.com/lashwana/c45",
                      "icon_url": None}] if m in ("amelia", "lola") else [])
        + [{"block_id": "b2", "label": "Mon MYM", "url": "https://mym.fans/Lashwanaargm",
            "icon_url": f"https://images.getmysocial.com/{m}/i.png"}]}
    for m in ("amelia", "emma", "lola", "alicia")}
liens_fr.lien_de_base = lambda m: GABARITS[m]["id"] if m in GABARITS else ""
liens_fr.lire_lien = lambda lid: dict(GABARITS[lid[4:-3]])
liens_fr.gms_indisponible = lambda: PAUSE["v"]
liens_va.groupe_manager = lambda equipe, nom: f"grp_{nom.lower()}" if equipe == lj.EQUIPE else ""
PAUSE = {"v": ""}
APPELS = []
PRIS = {"ameliacandy2"}
REFUS = {"create": "", "update": "", "tracking": False}
_n = {"lien": 0, "trk": 0}


def faux_call_tool(nom, args=None, **k):
    APPELS.append((nom, dict(args or {})))
    if nom == "create_link":
        if REFUS["create"]:
            return {"ok": False, "error": REFUS["create"]}
        if args["shortcode"] in PRIS:
            return {"ok": False, "error": "409 shortcode_taken"}
        PRIS.add(args["shortcode"])
        _n["lien"] += 1
        return {"ok": True, "data": {"id": f"lnk_new{_n['lien']}", "shortcode": args["shortcode"]}}
    if nom == "update_link":
        if REFUS["update"]:
            return {"ok": False, "error": REFUS["update"]}
        return {"ok": True, "data": {"id": args["link_id"]}}
    return {"ok": False, "error": "inattendu"}


def faux_tracking(nom, cid):
    APPELS.append(("tracking", {"nom": nom, "cid": cid}))
    if REFUS["tracking"]:
        return {"ok": False, "erreur": "MyPuls refuse"}
    _n["trk"] += 1
    if cid in (769, 1733, 1116, 2896):
        return {"ok": True, "url": f"https://mym.fans/app/t/{nom}"}
    return {"ok": True, "url": f"https://onlyfans.com/x/c{_n['trk']}"}


gms._call_tool = faux_call_tool
liens_fr.creer_tracking = faux_tracking
liens_fr._mots_doux = lambda model, essai: f"{model}candy{essai - 6}"


def appels(nom):
    return [a for n, a in APPELS if n == nom]


def reset():
    APPELS.clear()
    for f in TMP.iterdir():
        f.unlink()
    REFUS.update(create="", update="", tracking=False)
    PAUSE["v"] = ""


class Role:
    def __init__(self, name):
        self.name = name


def membre(uid, name, roles=(), bot=False):
    return ns(id=uid, name=name, bot=bot, roles=[Role(r) for r in roles])


def guilde(gid=YOU_FR, membres=None):
    return ns(id=gid, name="You FR", members=membres if membres is not None else [
        membre(1, "york_emerick12", ("Amelia", "Emma")), membre(2, "faxx103", ("Amelia",)),
        membre(3, "noum0075"), membre(4, "Ryuk.exe", ("Ryuk",), bot=True),
        membre(5, "fandresena0372", ("Lola",))])


# ── 1. Qui ────────────────────────────────────────────────────────────────
print("\n── 1. Qui")
check("You FR : les 4 models", lj.models_du_serveur(ns(id=YOU_FR)) == ("amelia", "emma", "lola", "alicia"))
check("You US, Va IG : aucun", not lj.models_du_serveur(ns(id=YOU_US))
      and not lj.models_du_serveur(ns(id=1505418484052394004)))
g = guilde()
check("les VA : un rôle de model au moins, ni bot, triés",
      lj.vas_du_serveur(g) == [(5, "fandresena0372"), (2, "faxx103"), (1, "york_emerick12")],
      lj.vas_du_serveur(g))
check("12 liens à créer (3 VA × 4 models)", len(lj.manquants(g)) == 12, lj.manquants(g))

# ── 2. La création ────────────────────────────────────────────────────────
print("\n── 2. La création")
reset()
r = lj.creer(2, "faxx103", "amelia")
creations = appels("create_link")
check("créé, au nom « Amelia JB 1 @faxx103 »", r["ok"] and r["display_name"] == "Amelia JB 1 @faxx103", r)
c0 = creations[0] if creations else {}
check("la page d'abord : dans l'équipe VA JB FR, groupe Amelia, page de type landing",
      c0.get("team_id") == lj.EQUIPE and c0.get("group_id") == "grp_amelia" and c0.get("type") == "landing")
check("… à l'image de la page modèle (bio, photo, fond, diapos)",
      c0.get("bio") == "Bio amelia" and c0.get("profile_picture", "").endswith("/amelia/pp.jpg")
      and c0.get("background_image", "").endswith("/amelia/bg.jpg")
      and c0.get("profile_picture_slides") == [{"url": "https://images.getmysocial.com/amelia/s1.jpg",
                                                 "media_type": "image"}], c0)
check("… sans aucun bouton OF/MYM (jamais le compte d'exemple)", c0.get("buttons") == [], c0.get("buttons"))
check("… types adaptés (couleurs en texte, pas de buttons_styles nombre, location sans vide)",
      c0.get("background_color") == "0" and "buttons_styles" not in c0
      and c0.get("location") == {"display": 0} and "status" not in c0 and "notes" not in c0, c0)
check("… adresse prise : la suivante (ameliacandy2 → ameliacandy3)",
      [a["shortcode"] for a in creations] == ["ameliacandy2", "ameliacandy3"], creations)
trk = appels("tracking")
check("puis les trackings, à son nom, OF et MYM d'Amelia",
      [(t["nom"], t["cid"]) for t in trk] == [("Amelia_JB_1_faxx103", 769), ("Amelia_JB_1_faxx103", 3106)]
      or sorted((t["nom"], t["cid"]) for t in trk) == [("Amelia_JB_1_faxx103", 769), ("Amelia_JB_1_faxx103", 3106)],
      trk)
maj = appels("update_link")
urls = [b.get("url") for b in (maj[0].get("buttons") if maj else [])]
check("puis les boutons, vers SES trackings, sans block_id",
      len(maj) == 1 and maj[0]["link_id"] == "lnk_new1" and maj[0]["team_id"] == lj.EQUIPE
      and any("onlyfans.com/x/" in u for u in urls) and "https://mym.fans/app/t/Amelia_JB_1_faxx103" in urls
      and not any("lashwana" in u.lower() for u in urls)
      and not any("block_id" in b for b in maj[0]["buttons"]), maj)
check("… et chaque bouton demande le 18+ au premier appui (09/12/2026)",
      bool(maj) and len(maj[0]["buttons"]) == 2
      and all(b.get("is_age_restricted") is True for b in maj[0]["buttons"]), maj)
check("le 18+ ne touche ni un bouton hors OF/MYM, ni les appels sans `majeur` (Twitter FR)",
      [b.get("is_age_restricted") for b in liens_fr.boutons_remplaces(
          [{"label": "TG", "url": "https://t.me/x"}, {"label": "OF", "url": "https://onlyfans.com/a/c1"}],
          {"of": "https://onlyfans.com/a/c9"}, majeur=True)] == [None, True]
      and [b.get("is_age_restricted") for b in liens_fr.boutons_remplaces(
          [{"label": "OF", "url": "https://onlyfans.com/a/c1"}], {"of": "https://onlyfans.com/a/c9"})] == [None])
e = lj.lien_de(2, "amelia")
check("whitelabel recopié à la création ET reposé avec les boutons",
      c0.get("whitelabel") is True and maj and maj[0].get("whitelabel") is True)
check("noté dans le registre à part (data/liens_jb_fr.json)",
      e and e["public_url"] == "https://getmysocial.com/ameliacandy3" and e["link_id"] == "lnk_new1"
      and lj.lien_public(2, "amelia") == e["public_url"], e)
n = len(APPELS)
r2 = lj.creer(2, "faxx103", "amelia")
check("idempotent : déjà là, rendu sans aucun appel", r2["ok"] and r2["deja"] and len(APPELS) == n)
r3 = lj.creer(1, "york_emerick12", "emma")
check("Emma : MYM seul, numéro 1 de la model Emma",
      r3["ok"] and r3["display_name"] == "Emma JB 1 @york_emerick12"
      and list(r3["trackings"]) == ["mym"], r3)
r4 = lj.creer(1, "york_emerick12", "amelia")
check("deuxième lien Amelia : numéro 2", r4["display_name"] == "Amelia JB 2 @york_emerick12", r4)

# ── 3. Les ratés ──────────────────────────────────────────────────────────
print("\n── 3. Les ratés")
reset()
REFUS["create"] = "400 invalid_request: bad field"
r = lj.creer(2, "faxx103", "lola")
check("page refusée : AUCUN tracking créé, arrêt demandé",
      not r["ok"] and r["arret"] and not appels("tracking") and not lj.lien_de(2, "lola"), r)

reset()
REFUS["create"] = "403 plan_limit_reached"
r = lj.creer(2, "faxx103", "lola")
check("plafond de l'offre : arrêt, aucun tracking", not r["ok"] and r["arret"] and not appels("tracking"), r)

reset()
REFUS["tracking"] = True
r = lj.creer(2, "faxx103", "lola")
ech = lj._echec_de(2, "lola")
check("tracking raté : page gardée dans « echecs »", not r["ok"] and ech and ech["link_id"], (r, ech))
REFUS["tracking"] = False
APPELS.clear()
r = lj.creer(2, "faxx103", "lola")
check("… le passage suivant REPREND la page (aucune autre création)",
      r["ok"] and not appels("create_link") and r["link_id"] == ech["link_id"]
      and not lj._echec_de(2, "lola"), r)

reset()
REFUS["update"] = "500 boom"
r = lj.creer(2, "faxx103", "emma")
ech = lj._echec_de(2, "emma")
check("boutons refusés : trackings gardés", not r["ok"] and ech and ech["trackings"].get("mym"), ech)
REFUS["update"] = ""
APPELS.clear()
r = lj.creer(2, "faxx103", "emma")
check("… le passage suivant reprend page ET trackings (aucun tracking recréé)",
      r["ok"] and not appels("tracking") and not appels("create_link")
      and r["trackings"] == ech["trackings"], r)

reset()
PAUSE["v"] = "GetMySocial est en pause (quota du jour épuisé) jusque vers 09h33"
r = lj.creer(2, "faxx103", "alicia")
check("GetMySocial en pause : rien, arrêt", not r["ok"] and r["arret"] and not APPELS, r)

reset()
_vrai_call = gms._call_tool
_n429 = {"n": 0}


def _call_429(nom, args=None, **k):
    if nom == "create_link" and _n429["n"] < 2:
        _n429["n"] += 1
        APPELS.append(("429", {}))
        return {"ok": False, "error": "Error 429 (rate_limit_exceeded): RATE_LIMITED: retry after 10s."}
    return _vrai_call(nom, args, **k)


gms._call_tool = _call_429
r = lj.creer(2, "faxx103", "alicia")
gms._call_tool = _vrai_call
check("429 : attend le délai donné et réessaie, le lien est créé",
      r["ok"] and _n429["n"] == 2 and len(appels("create_link")) == 1, r)

# ── 4. Le passage ─────────────────────────────────────────────────────────
print("\n── 4. Le passage")
reset()
g = guilde()
b = lj.assurer(g)
check("les 12 liens créés, aucun échec", len(b["crees"]) == 12 and not b["echecs"], b)
check("plus rien à créer ensuite", lj.manquants(g) == [])
b = lj.assurer(g)
check("second passage : rien", not b["crees"] and not b["echecs"], b)

reset()
REFUS["tracking"] = True
b = lj.assurer(g)
check("deux échecs de suite : arrêt, la suite n'est pas tentée",
      len(b["echecs"]) == 2 and b["arret"]
      and len({a["display_name"] for a in appels("create_link")}) == 2, b)
REFUS["tracking"] = False

# ── 5. La liste ───────────────────────────────────────────────────────────
print("\n── 5. La liste")
import repartition_va as rv             # noqa: E402
rv.page_comptes = lambda gid, uid, nom, model: f"https://youl4b.com/mes-comptes/{uid}{model}"
import cartes_va_fr as cv               # noqa: E402
cv._statuts_gms = lambda: {}
liens_fr.lien_de = lambda uid, model: {"public_url": f"https://getmysocial.com/vaig{uid}{model}",
                                       "link_id": "x"}
reset()
g = guilde()
lj.assurer(g)
cols = [("amelia", [("faxx103", 2), ("york_emerick12", 1)]), ("emma", [("york_emerick12", 1)]),
        ("sarah", []), ("julia", [("york_emerick12", 1)]), ("lola", [("fandresena0372", 5)]),
        ("alicia", [])]
jb = lj.models_du_serveur(g)
tous = [(nom, uid) for uid, nom in lj.vas_du_serveur(g)]
cols2 = [(m, tous if m in jb else vas) for m, vas in cols]
dd = dict(rv.donnees_details(YOU_FR, cols2, jb))
check("Alicia : les 3 VA (aucun n'a le rôle), chacun avec son lien JB",
      dd["alicia"].count("**") == 6 and "🔗 " + lj.lien_public(5, "alicia") in dd["alicia"]
      and "🔗 " + lj.lien_public(1, "alicia") in dd["alicia"], dd["alicia"])
check("Amelia : le lien JB, pas celui de Va IG",
      "getmysocial.com/vaig" not in dd["amelia"] and lj.lien_public(2, "amelia") in dd["amelia"])
check("Julia (hors des 4) : par rôle, avec le lien de Va IG",
      "**york\\_emerick12**" in dd["julia"] and "getmysocial.com/vaig1julia" in dd["julia"]
      and "faxx103" not in dd["julia"], dd["julia"])
src = (BOT / "repartition_va.py").read_text(encoding="utf-8")
check("la répartition branche les 4 models sur tous les VA",
      "tous if m in jb else vas" in src and "donnees_details, guild.id, colonnes, jb" in src)

# ── 6. Le cog ─────────────────────────────────────────────────────────────
print("\n── 6. Le cog")
csrc = (BOT / "cogs" / "pseudomodel.py").read_text(encoding="utf-8")
check("passage des 30 minutes et rôle donné lancent les liens JB",
      "await self._liens_jb(guild)" in csrc and "self._lancer_liens_jb(guild)" in csrc
      and "asyncio.to_thread(lj.assurer, guild, a_faire)" in csrc)
check("un passage à la fois par serveur", "self._jb_en_cours" in csrc)
from cogs import pseudomodel as cpm     # noqa: E402
reset()
VUS = []


async def _scenario():
    cog = cpm.PseudoModel.__new__(cpm.PseudoModel)
    cog.bot, cog._taches, cog._jb_en_cours = ns(guilds=[]), set(), set()
    rv.planifier = lambda guild, delai=5.0: VUS.append(guild.id) or True
    g = guilde()
    await cog._liens_jb(g)
    return g


g = asyncio.new_event_loop().run_until_complete(_scenario())
check("le cog crée ce qui manque puis rafraîchit la liste",
      lj.manquants(g) == [] and VUS == [YOU_FR], (lj.manquants(g), VUS))

# ── 7. Sans GetMySocial : la page sur preess.me (12/12/2026) ───────────────
print("\n── 7. Sans GetMySocial")
import safe_json                        # noqa: E402
import os as _os                        # noqa: E402
check("en service : les liens neufs se créent sans GetMySocial",
      "\nSANS_GMS = True\n" in (BOT / "liens_jb_fr.py").read_text(encoding="utf-8"))
lj.SANS_GMS = True
reset()
DEM = TMP / "liens_preess_fr_demandes"
PUB = TMP / "liens_preess_fr.json"


def demandes():
    return sorted(f.name for f in DEM.iterdir()) if DEM.exists() else []


def vider_demandes():
    for f in list(DEM.iterdir()) if DEM.exists() else []:
        f.unlink()


_reset0 = reset


def reset():                            # noqa: F811
    # reset() vide TMP fichier par fichier : le dossier des demandes y vit,
    # on le retire d'abord
    vider_demandes()
    if DEM.exists():
        DEM.rmdir()
    _reset0()


reset()
PAUSE["v"] = "GetMySocial refuse tout"   # l'ancien chemin s'arrêterait net
r = lj.creer(9, "yous1m", "amelia")
e = lj.lien_de(9, "amelia") or {}
check("créé sans un seul appel à GetMySocial, même GetMySocial en panne",
      r["ok"] and not appels("create_link") and not appels("update_link"), (r, APPELS))
check("ses trackings MyPuls, à son nom, MYM et OF d'Amelia",
      sorted((t["nom"], t["cid"]) for t in appels("tracking"))
      == [("Amelia_JB_1_yous1m", 769), ("Amelia_JB_1_yous1m", 3106)] and set(e.get("trackings") or {}) == {"mym", "of"},
      appels("tracking"))
check("fiche au registre : « preess », sans lien GetMySocial, adresse proposée qui commence par la model",
      e.get("preess") is True and e.get("link_id") == "" and e.get("public_url") == ""
      and e.get("shortcode", "").startswith("amelia") and e.get("display_name") == "Amelia JB 1 @yous1m", e)
check("la demande de page est déposée : <uid>_<model>.json, sans .tmp dans le dossier",
      demandes() == ["9_amelia.json"] and not [f for f in TMP.iterdir() if f.name.endswith(".tmp")], demandes())
check("pas encore de page : rien à montrer (jamais une adresse qui ne répond pas)",
      lj.lien_affiche(9, "amelia") == "" and lj.lien_public(9, "amelia") == "")
g9 = guilde(membres=[membre(9, "yous1m", ("Amelia",))])
check("le lien n'est plus « à créer » (ses trackings existent)",
      [m for _u, _n2, m in lj.manquants(g9)] == ["emma", "lola", "alicia"], lj.manquants(g9))
APPELS.clear()
r2 = lj.creer(9, "yous1m", "amelia")
check("second appel : rien de recréé (aucun tracking)", r2["ok"] and r2.get("deja") and not APPELS, (r2, APPELS))
r = lj.creer(9, "yous1m", "emma")
check("Emma : un seul tracking (MYM), pas de bouton OF",
      r["ok"] and set(r["trackings"]) == {"mym"}, r)
# le service a pris la demande, la page n'est pas encore publiée
vider_demandes()
b = lj.suivre_preess()
check("page pas encore publiée : redemandée, toujours en attente",
      b["attente"] == 2 and len(b["redemandes"]) == 2 and demandes() == ["9_amelia.json", "9_emma.json"]
      and not b["adoptes"], (b, demandes()))
b = lj.suivre_preess()
check("demande déjà dans le dossier : pas redéposée", not b["redemandes"] and b["attente"] == 2, b)
# le service publie la page d'Amelia (adresse retenue par LUI) et refuse Emma
vider_demandes()
safe_json.write(PUB, {"adresses": {}, "membres": {"9:amelia": "https://preess.me/ameliahoney2"},
                      "refus": {"9:emma": "aucune page de emma a recopier"}})
check("page publiée : le bouton la montre tout de suite, avant même le passage",
      lj.lien_affiche(9, "amelia") == "https://preess.me/ameliahoney2"
      and lj.lien_public(9, "amelia") == "https://preess.me/ameliahoney2")
b = lj.suivre_preess()
e = lj.lien_de(9, "amelia")
check("au passage : l'adresse du service entre au registre (public_url, shortcode)",
      b["adoptes"] == ["Amelia JB 1 @yous1m"] and e["public_url"] == "https://preess.me/ameliahoney2"
      and e["shortcode"] == "ameliahoney2" and e["preess"] is True, (b, e))
check("refus du service : dit, et la page d'Emma est redemandée",
      b["attente"] == 1 and len(b["refus"]) == 1 and "aucune page" in b["refus"][0]
      and demandes() == ["9_emma.json"], (b, demandes()))
b = lj.suivre_preess()
check("passage suivant : Amelia n'est plus touchée", not b["adoptes"] and b["attente"] == 1, b)
for mauvais in ("http://preess.me/x1234", "https://evil.example/ameliahoney", "https://preess.me/../etc", 7):
    safe_json.write(PUB, {"membres": {"9:emma": mauvais}})
    check(f"adresse publiée inattendue ({str(mauvais)[:28]}) : pas crue",
          lj.lien_affiche(9, "emma") == "" and not lj.suivre_preess()["adoptes"])
# les liens d'avant (GetMySocial + copie) ne changent pas
d = safe_json.load(lj.ETAT)
d["liens"]["2:amelia"] = {"public_url": "https://getmysocial.com/ameliapeachy", "shortcode": "ameliapeachy",
                          "link_id": "lnk_x", "trackings": {"of": "o", "mym": "m"}}
safe_json.write(lj.ETAT, d)
safe_json.write(PUB, {"adresses": {"ameliapeachy": "https://preess.me/ameliapeachy"}, "membres": {}})
check("lien d'avant : sa copie preess par son shortcode, lien_public reste GetMySocial",
      lj.lien_affiche(2, "amelia") == "https://preess.me/ameliapeachy"
      and lj.lien_public(2, "amelia") == "https://getmysocial.com/ameliapeachy"
      and lj.suivre_preess()["attente"] == 1)
check("adresse proposée : jamais une adresse du registre ni une page publiée",
      lj._adresse_libre("amelia", 1) not in ("ameliapeachy", "ameliahoney2", lj.lien_de(9, "amelia")["shortcode"]))
# MyPuls refuse tout : rien au registre, rien demandé
reset()
REFUS["tracking"] = True
r = lj.creer(9, "yous1m", "lola")
check("MyPuls refuse : pas de lien, pas de fiche, pas de demande",
      not r["ok"] and not lj.lien_de(9, "lola") and demandes() == [], (r, demandes()))
REFUS["tracking"] = False
# un seul des deux trackings : la page se fera avec ce bouton seul, et c'est dit
reset()
_vrai_trk = liens_fr.creer_tracking
liens_fr.creer_tracking = lambda nom, cid: ({"ok": False, "erreur": "MYM refuse"} if cid == 1116
                                            else _vrai_trk(nom, cid))
r = lj.creer(9, "yous1m", "lola")
liens_fr.creer_tracking = _vrai_trk
check("un tracking sur deux : lien créé avec lui seul, le manque est noté",
      r["ok"] and set(r["trackings"]) == {"of"} and any("MYM" in x for x in r["soucis"]), r)
# essai raté d'avant (GetMySocial) : ses trackings sont repris
reset()
safe_json.write(lj.ETAT, {"liens": {}, "echecs": [{"uid": "9", "pseudo": "yous1m", "model": "alicia", "numero": 4,
                                                   "display_name": "Alicia JB 4 @yous1m",
                                                   "trackings": {"mym": "https://mym.fans/app/t/dejala"},
                                                   "link_id": "", "shortcode": "", "erreur": "x"}]})
r = lj.creer(9, "yous1m", "alicia")
check("essai raté d'avant : son tracking et son numéro sont repris, rien recréé",
      r["ok"] and not appels("tracking") and r["trackings"] == {"mym": "https://mym.fans/app/t/dejala"}
      and r["numero"] == 4 and not lj._echec_de(9, "alicia"), r)
# le cog : crée, attend la page, reprend l'adresse, rafraîchit
reset()
VUS.clear()
_dormi = []


async def _dodo(s):
    _dormi.append(s)
    if len(_dormi) == 2:                # le service publie pendant l'attente
        safe_json.write(PUB, {"membres": {f"9:{m}": f"https://preess.me/{m}honey9"
                                          for m in ("amelia", "emma", "lola", "alicia")}})


async def _scenario7():
    cog = cpm.PseudoModel.__new__(cpm.PseudoModel)
    cog.bot, cog._taches, cog._jb_en_cours = ns(guilds=[]), set(), set()
    cpm.asyncio.sleep = _dodo
    try:
        await cog._liens_jb(g9)
    finally:
        cpm.asyncio.sleep = asyncio.sleep


asyncio.new_event_loop().run_until_complete(_scenario7())
check("le cog : 4 liens créés, la page attendue, l'adresse reprise, la liste rafraîchie",
      lj.manquants(g9) == [] and len(_dormi) == 2 and VUS.count(YOU_FR) == 2
      and lj.lien_de(9, "lola")["public_url"] == "https://preess.me/lolahoney9"
      and not appels("create_link"), (_dormi, VUS, lj.lien_de(9, "lola")))
vider_demandes()
if DEM.exists():
    DEM.rmdir()

APRES = [f.stat().st_mtime if f.exists() else None for f in VRAIS]
check("vrai data/ intact", APRES == AVANT, list(zip([f.name for f in VRAIS], AVANT, APRES)))

print(f"\n{len(OKS)} OK, {len(FAILS)} FAIL")
if FAILS:
    print("ECHECS :")
    for f in FAILS:
        print("  - " + f)
sys.exit(1 if FAILS else 0)
