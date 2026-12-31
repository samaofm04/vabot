# -*- coding: utf-8 -*-
"""models_vault.py — LA table des créatrices d'Outfits (Tenues) et de Scripts.

Propriétaire, 30/12/2026 (dicté) : « pour intégrer les prochaines… je veux
plus que ce soit toi qui le fasses… je vais pouvoir faire ça
personnellement », puis : « ça me les propose [les créatrices de mon
MyPuls] et après ça me dit associer ça à quel drive […] quand j'associe au
drive, c'est bon », « uniquement pour Outfit et pour Script », « pouvoir
gérer les envois ».

Jusqu'au 30/12/2026, quatre listes en dur décidaient la même chose :
`tenues_site.MODELS` + `NOMS`, `scripts_site.SUR_OF` + `SEULEMENT_OF`,
`tenues_envoi.COMPTES`. Un oubli dans l'une, et une model apparaissait dans
Tenues mais pas dans Scripts, ou partait vers le mauvais compte MyPuls. Elles
lisent toutes cette table désormais.

LE PARCOURS (bouton « + » d'Outfits et de Scripts, accès complets) :
  1. une créatrice de son MyPuls pas encore ajoutée (list_creators, en direct) ;
  2. le dossier Drive à lui associer : un sous-dossier de « 03 — ALL —
     Contenus classés », le dossier « bien rangé » du Drive des models (le 01
     est celui où elles déposent, le 02 celui des copies) ;
  3. le nom affiché et le drapeau 🇫🇷 / 🇺🇸, et c'est fini.

Une entrée = une PERSONNE, avec ses comptes (MYM, OnlyFans, ou les deux) :

    {"cle": "valeria", "nom": "Valeria", "livraisons": "valeria",
     "drive": {"id": "1Ab…", "nom": "Valeria content"},
     "comptes": [{"plateforme": "onlyfans", "mypuls": 5001, "pseudo": "Valeria ✨"}]}

- `cle` : le prénom en minuscules, jamais changé après coup. Les scripts du
  site sont rangés sous `cle` (MYM) et `cle-of` (OnlyFans).
- `livraisons` : le nom du dossier Drive sans « content » — c'est aussi celui
  des livraisons Telegram (drive_queue : paloma, valeria… relevé sur le VPS le
  30/12/2026) et des dossiers du tri (TENUES/<Model>). Une créatrice ajoutée à
  un dossier Drive déjà pris rejoint la personne qui l'a : c'est son deuxième
  compte (Lola MYM + Lola OnlyFans).

Le MARCHÉ 🇫🇷 / 🇺🇸 n'est PAS ici : il vit dans marche.py, la table de la
Bibliothèque. Un deuxième drapeau ici aurait fini par dire autre chose.

LE TRI AUTOMATIQUE (tenues_drive.py, data/tenues_drive.json) n'est JAMAIS
allumé par un ajout : c'est un interrupteur à part, par créatrice, éteint au
départ, qu'il manie lui-même.

Tant que le fichier n'existe pas, la table vaut BASE : le marché français tel
qu'il était. Le marché US part vide : les deux models US branchées à la main
le 30/12/2026 en ont été retirées à sa demande, il ajoute lui-même qui il veut.
"""
from __future__ import annotations

import io
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

BOT_DIR = Path(__file__).resolve().parent
FICHIER = BOT_DIR / "data" / "models_vault.json"
PHOTOS = BOT_DIR / "data" / "models_vault"
PLATEFORMES = ("mym", "onlyfans")
#: Le dossier du Drive des models où sont proposés les dossiers à associer.
RAYON = "03"
DRIVE_S = 600

#: Le marché français du 30/12/2026, tel que les listes en dur le donnaient.
#: Ids MyPuls lus sur list_creators ce jour-là. Sarah n'a pas de compte :
#: Outfits seulement, comme avant.
BASE: List[Dict[str, Any]] = [
    {"cle": "emma", "nom": "Emma", "comptes": [{"plateforme": "mym", "pseudo": "Emmabrn", "mypuls": 1733}]},
    {"cle": "alicia", "nom": "Alicia", "comptes": [{"plateforme": "mym", "pseudo": "Alicia_valen", "mypuls": 2896}]},
    {"cle": "lola", "nom": "Lola", "comptes": [{"plateforme": "mym", "pseudo": "Lolatacrush", "mypuls": 1116},
                                               {"plateforme": "onlyfans", "pseudo": "Lola", "mypuls": 3673}]},
    {"cle": "amelia", "nom": "Amelia", "comptes": [{"plateforme": "mym", "pseudo": "Amelia_xoxo", "mypuls": 769},
                                                   {"plateforme": "onlyfans", "pseudo": "Amelia", "mypuls": 3106}]},
    {"cle": "julia", "nom": "Julia", "comptes": [{"plateforme": "mym", "pseudo": "Julia_dv", "mypuls": 679},
                                                 {"plateforme": "onlyfans", "pseudo": "Julia", "mypuls": 3109}]},
    {"cle": "sarah", "nom": "Sarah", "comptes": []},
]

_VERROU = threading.RLock()
_DIT: Dict[str, bool] = {}
_DRIVE: Dict[str, Any] = {}
#: La lecture des sous-dossiers du « 03 » ; remplaçable dans les tests.
LIRE_DRIVE: Optional[Callable[[], Dict[str, Any]]] = None


class Refus(ValueError):
    """Une demande que la table ne peut pas suivre, dite en clair."""


def slug(nom: Any) -> str:
    t = unicodedata.normalize("NFKD", str(nom or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def cle_drive(nom: str) -> str:
    """« Valeria content » → « valeria ». La seule lecture d'un nom de dossier
    du 03 : scripts_drive cherche les dossiers d'une créatrice par elle aussi
    (deux lectures différentes faisaient de « María José » deux personnes)."""
    return slug(re.sub(r"\bcontent\b", "", str(nom or ""), flags=re.I))


def prenom_de(pseudo: str) -> str:
    """Un nom lisible tiré du pseudo MyPuls : « Lia ᢉ𐭩 » → « Lia »,
    « Julia_dv » → « Julia ». Il le corrige avant d'enregistrer."""
    t = unicodedata.normalize("NFKD", str(pseudo or "")).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9 _.-]", "", t).strip(" _.-")
    t = re.split(r"[ _.]", t)[0] if t else ""
    return t[:1].upper() + t[1:].lower() if t else ""


def _propre(e: Dict[str, Any]) -> Dict[str, Any]:
    cle = slug(e.get("cle") or e.get("nom"))
    comptes = []
    for c in e.get("comptes") or []:
        if not isinstance(c, dict) or c.get("plateforme") not in PLATEFORMES:
            continue
        if any(x["plateforme"] == c["plateforme"] for x in comptes):
            continue                                   # un compte par plateforme
        try:
            mp = int(c.get("mypuls")) if c.get("mypuls") not in (None, "") else None
        except (TypeError, ValueError):
            mp = None
        comptes.append({"plateforme": c["plateforme"], "pseudo": str(c.get("pseudo") or e.get("nom") or cle), "mypuls": mp})
    comptes.sort(key=lambda c: PLATEFORMES.index(c["plateforme"]))   # MYM d'abord, comme avant
    d = e.get("drive") if isinstance(e.get("drive"), dict) and e["drive"].get("id") else None
    return {"cle": cle, "nom": str(e.get("nom") or cle.capitalize()).strip(),
            "livraisons": slug(e.get("livraisons")) or cle,
            "drive": {"id": str(d["id"]), "nom": str(d.get("nom") or "")} if d else None,
            "comptes": comptes}


def toutes() -> List[Dict[str, Any]]:
    """Toute la table, dans l'ordre d'ajout."""
    d = safe_json.load_cached(FICHIER, None)
    l = d.get("models") if isinstance(d, dict) else None
    if not isinstance(l, list):
        if d is not None and not _DIT.get("illisible"):
            # un fichier illisible ne doit pas vider l'écran sans le dire
            _DIT["illisible"] = True
            print(f"[models-vault] {FICHIER.name} illisible : la liste de base sert", flush=True)
        l = BASE
    out, vues = [], set()
    for e in l:
        k = slug(e.get("cle") or e.get("nom")) if isinstance(e, dict) else ""
        if k and k not in vues:
            vues.add(k)
            out.append(_propre(e))
    return out


def une(cle: str) -> Optional[Dict[str, Any]]:
    return next((e for e in toutes() if e["cle"] == slug(cle)), None)


def par_livraisons(livraisons: str) -> Optional[Dict[str, Any]]:
    """L'entrée d'un nom de livraisons Telegram (« paloma » → sa créatrice)."""
    k = slug(livraisons)
    return next((e for e in toutes() if e["livraisons"] == k), None)


def compte(e: Optional[Dict[str, Any]], plateforme: str) -> Optional[Dict[str, Any]]:
    return next((c for c in (e or {}).get("comptes") or [] if c["plateforme"] == plateforme), None)


def compte_envoi(e: Optional[Dict[str, Any]]) -> Optional[int]:
    """Le compte MyPuls où partent ses envois (Outfits, Drive de Scripts) : MYM
    s'il y en a un, comme depuis le 22/12/2026, sinon son OnlyFans.
    Propriétaire, 30/12/2026 : « pouvoir gérer les envois », vers la créatrice
    choisie à l'ajout. Jamais automatique : chaque envoi part de son clic."""
    c = compte(e, "mym") or compte(e, "onlyfans")
    return int(c["mypuls"]) if c and c["mypuls"] else None


# ----------------------------------------------------------- l'écriture ----

def _ecrire(l: List[Dict[str, Any]]) -> None:
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(FICHIER, {"models": l, "maj": int(time.time())}, indent=2):
        raise Refus("Enregistrement impossible sur le disque.")


def _dossier(drive: Dict[str, Any], drive_id: Any) -> Dict[str, Any]:
    dos = next((x for x in drive.get("dossiers") or [] if x["id"] == str(drive_id or "")), None)
    if not dos:
        raise Refus("Choisis un dossier Drive (ou recharge la liste : il n'y est plus).")
    if not cle_drive(dos["nom"]):
        raise Refus(f"Le nom du dossier « {dos['nom']} » ne donne pas de prénom.")
    return dos


def ajouter(champs: Dict[str, Any], comptes_mypuls: Dict[int, Dict[str, Any]], drive: Dict[str, Any]) -> Dict[str, Any]:
    """`champs` : mypuls (id de la créatrice), drive (id du dossier), nom,
    marche. Un dossier déjà associé à une créatrice : le compte la rejoint."""
    try:
        i = int(str(champs.get("mypuls") or "").strip())
    except ValueError:
        raise Refus("Choisis une créatrice de MyPuls.")
    c = comptes_mypuls.get(i)
    if not c:
        raise Refus(f"La créatrice {i} n'est pas (ou plus) sur ton MyPuls.")
    pf = _plateforme(c)
    if pf not in PLATEFORMES:
        raise Refus(f"{c.get('nom')} est sur {pf or '?'} : seuls MYM et OnlyFans vont dans Outfits et Scripts.")
    dos = _dossier(drive, champs.get("drive"))
    mk = str(champs.get("marche") or "").lower()
    if mk not in ("fr", "us"):
        raise Refus("Choisis le drapeau : 🇫🇷 ou 🇺🇸.")
    nom = re.sub(r"\s+", " ", str(champs.get("nom") or "")).strip()
    with _VERROU:
        l = toutes()
        autre = next((e for e in l if any(x["mypuls"] == i for x in e["comptes"])), None)
        if autre:
            raise Refus(f"{c.get('nom')} est déjà ajoutée ({autre['nom']}).")
        k = cle_drive(dos["nom"])
        e = next((x for x in l if x["livraisons"] == k or (x["drive"] or {}).get("id") == dos["id"]), None)
        neuf = {"plateforme": pf, "pseudo": str(c.get("nom") or i), "mypuls": i}
        if e:
            # même dossier Drive = même personne : son autre plateforme
            if compte(e, pf):
                raise Refus(f"{e['nom']} a déjà un compte {'MYM' if pf == 'mym' else 'OnlyFans'} "
                            f"({compte(e, pf)['pseudo']}) sur ce dossier Drive.")
            e = _propre({**e, "comptes": e["comptes"] + [neuf], "drive": {"id": dos["id"], "nom": dos["nom"]}})
            l = [e if x["cle"] == e["cle"] else x for x in l]
        else:
            if not slug(nom):
                raise Refus("Il faut un nom.")
            if len(nom) > 40:
                raise Refus("Nom trop long (40 caractères au plus).")
            x = next((y for y in l if y["cle"] == slug(nom) or slug(y["nom"]) == slug(nom)), None)
            if x:
                raise Refus(f"« {x['nom']} » existe déjà : prends son dossier Drive pour lui ajouter ce compte.")
            e = _propre({"cle": slug(nom), "nom": nom, "livraisons": k, "drive": {"id": dos["id"], "nom": dos["nom"]},
                         "comptes": [neuf]})
            l.append(e)
        _ecrire(l)
    import marche
    if marche.de(e["cle"]) != mk:
        marche.definir(e["cle"], mk)
    return e


def changer_drive(cle: str, drive_id: str, drive: Dict[str, Any]) -> Dict[str, Any]:
    """Un autre dossier Drive. Ses livraisons et son tri suivent le nouveau
    nom ; ses scripts du site restent sous sa clé."""
    dos = _dossier(drive, drive_id)
    k = cle_drive(dos["nom"])
    with _VERROU:
        l = toutes()
        e = next((x for x in l if x["cle"] == slug(cle)), None)
        if not e:
            raise Refus("Créatrice inconnue.")
        autre = next((x for x in l if x is not e and x["livraisons"] == k), None)
        if autre:
            raise Refus(f"Ce dossier est déjà celui de {autre['nom']}.")
        if e["livraisons"] != k and tri_allume(e["livraisons"]):
            raise Refus("Éteins d'abord son tri automatique : il trie sous l'ancien dossier.")
        e["livraisons"], e["drive"] = k, {"id": dos["id"], "nom": dos["nom"]}
        _ecrire(l)
    return e


def retirer(cle: str) -> None:
    """La retire d'Outfits et de Scripts. Ses fichiers (scripts du site, photo,
    photos rangées) restent sur le disque et dans le Drive : le site n'efface
    rien. La rajouter par « + » la ramène avec eux."""
    with _VERROU:
        l = toutes()
        e = next((x for x in l if x["cle"] == slug(cle)), None)
        if not e:
            raise Refus("Créatrice inconnue.")
        if tri_allume(e["livraisons"]):
            raise Refus("Éteins d'abord son tri automatique.")
        _ecrire([x for x in l if x is not e])


# ------------------------------------------------------- le tri automatique ----

def _config() -> Optional[Dict[str, Any]]:
    import tenues_drive as td
    if not td.CONFIG.exists():
        return None
    d = safe_json.load(td.CONFIG, default=None)
    return d if isinstance(d, dict) else None


def tri_allume(livraisons: str) -> bool:
    d = _config()
    return bool(d) and slug(livraisons) in [slug(x) for x in d.get("models") or []]


def trier(cle: str, allume: bool) -> bool:
    """L'interrupteur du tri de ses photos (tenues_drive.py) : sa clé de
    livraisons dans data/tenues_drive.json, rien d'autre de ce fichier."""
    import tenues_drive as td
    e = une(cle)
    if not e:
        raise Refus("Créatrice inconnue.")
    with _VERROU:
        d = _config()
        if d is None:
            raise Refus("Le tri automatique n'est pas installé sur cette machine (data/tenues_drive.json absent).")
        l = [x for x in d.get("models") or [] if slug(x) != e["livraisons"]]
        if allume:
            l.append(e["livraisons"])
        d["models"] = l
        if not safe_json.write(td.CONFIG, d):
            raise Refus("Enregistrement impossible sur le disque.")
    return bool(allume)


# --------------------------------------------------------------- la photo ----

def photo(cle: str) -> Optional[Path]:
    """La photo posée ici, sinon celle de la fiche Discord, sinon la photo de
    profil MyPuls de l'un de ses comptes (data/mypuls_avatars). Sans ce
    dernier recours, une créatrice ajoutée par « + » restait une initiale
    (Lexie et Lia, 30/12/2026 : « pas leur pp »)."""
    f = PHOTOS / f"{slug(cle)}.jpg"
    if f.exists():
        return f
    import fiches_modeles
    f = fiches_modeles.PHOTOS / f"{slug(cle)}.jpg"
    if f.exists():
        return f
    e = une(cle)
    for c in (e or {}).get("comptes") or []:
        if c.get("mypuls"):
            f = BOT_DIR / "data" / "mypuls_avatars" / f"{int(c['mypuls'])}.img"
            if f.exists() and f.stat().st_size:
                return f
    return None


def mime(f: Path) -> str:
    """Les photos MyPuls gardent le format reçu (WEBP, PNG ou JPEG)."""
    with open(f, "rb") as fh:
        b = fh.read(12)
    return ("image/webp" if b[:4] == b"RIFF" and b[8:12] == b"WEBP" else
            "image/png" if b[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg")


def poser_photo(cle: str, octets: bytes) -> None:
    """Carré 900 px en JPEG, comme les fiches des models (fiches_modeles)."""
    from PIL import Image, ImageOps
    if not une(cle):
        raise Refus("Créatrice inconnue.")
    if len(octets) > 15 * 1024 * 1024:
        raise Refus("Photo trop lourde (15 Mo au plus).")
    try:
        with Image.open(io.BytesIO(octets)) as im:
            carre = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (900, 900))
    except Exception:                                          # noqa: BLE001
        raise Refus("Ce fichier n'est pas une photo lisible (JPG, PNG, WEBP).")
    b = io.BytesIO()
    carre.save(b, "JPEG", quality=92)
    PHOTOS.mkdir(parents=True, exist_ok=True)
    if not safe_json.write_text(PHOTOS / f"{slug(cle)}.jpg", b.getvalue(), backup=False):
        raise Refus("Photo non enregistrée.")


def photo_url(cle: str) -> str:
    f = photo(cle)
    return f"/vault/models/photo/{slug(cle)}?v={int(f.stat().st_mtime)}" if f else ""


def tete_url(cle: str) -> str:
    """La photo posée ici, sinon celle de la fiche Discord (MYM), la même que
    montre Scripts."""
    import fiches_modeles
    return photo_url(cle) or (f"/scripts/photo/{slug(cle)}" if (fiches_modeles.PHOTOS / f"{slug(cle)}.jpg").exists() else "")


# ---------------------------------------------------------------- le Drive ----

def lire_drive_par_defaut() -> Dict[str, Any]:
    """Les sous-dossiers de « 03 — ALL — Contenus classés », dans le Drive des
    models (data/telegram_content_drive.json, celui de scripts_drive)."""
    import scripts_drive as sd
    import tenues_drive as td
    racine = str((safe_json.load(td.SEMAINES, default={}) or {}).get("root_id") or "")
    if not racine:
        raise Refus("le Drive des models n'est pas connu de cette machine (data/telegram_content_drive.json).")
    rayon = [f for f in sd._enfants([racine]) if str(f["name"]).startswith(RAYON)]
    if not rayon:
        raise Refus(f"le dossier « {RAYON} — ALL — Contenus classés » n'est plus dans le Drive des models.")
    return {"parent": rayon[0]["name"],
            "dossiers": sorted(({"id": f["id"], "nom": f["name"]} for f in sd._enfants([rayon[0]["id"]])), key=lambda x: slug(x["nom"]))}


def drive(force: bool = False) -> Dict[str, Any]:
    if not force and _DRIVE.get("d") and time.time() - _DRIVE["t"] < DRIVE_S:
        return _DRIVE["d"]
    d = (LIRE_DRIVE or lire_drive_par_defaut)()
    _DRIVE.update(t=time.time(), d=d)
    return d


# ---------------------------------------------------------------- l'écran ----

def _plateforme(c: Dict[str, Any]) -> str:
    """acces_mypuls dit « MYM » / « OF » ; ici, mym / onlyfans."""
    p = str(c.get("plateforme") or "").upper()
    return "mym" if p.startswith("MYM") else "onlyfans" if p.startswith("OF") else p.lower()


def etat(comptes: Callable[[], Dict[int, Dict[str, Any]]], force: bool = False) -> Dict[str, Any]:
    """Ce qu'il faut au panneau « + » : la table, les créatrices de MyPuls pas
    encore ajoutées, et les dossiers Drive. Une créatrice ajoutée qui n'est
    plus sur MyPuls est montrée « plus sur MyPuls », jamais cachée."""
    import marche
    erreurs, cs, dr = [], None, {"parent": "", "dossiers": []}
    try:
        cs = comptes() or {}
    except Exception as e:                                     # noqa: BLE001
        erreurs.append(f"MyPuls ne répond pas ({str(e)[:120]}).")
    try:
        dr = drive(force)
    except Exception as e:                                     # noqa: BLE001
        erreurs.append(f"Drive : {str(e)[:160]}")
    l = toutes()
    pris = {c["mypuls"] for e in l for c in e["comptes"] if c["mypuls"]}
    par_dossier = {e["livraisons"]: e["nom"] for e in l}
    models = []
    for e in l:
        models.append({**e, "marche": marche.de(e["cle"]), "photo": tete_url(e["cle"]),
                       "tri": tri_allume(e["livraisons"]), "envoi": compte_envoi(e),
                       "comptes": [{**c, "absent": cs is not None and bool(c["mypuls"]) and c["mypuls"] not in cs} for c in e["comptes"]]})
    return {"models": models,
            "proposees": sorted(({"id": i, "nom": str(c.get("nom") or i), "plateforme": _plateforme(c), "prenom": prenom_de(c.get("nom"))}
                                 for i, c in (cs or {}).items() if i not in pris and _plateforme(c) in PLATEFORMES),
                                key=lambda c: (c["plateforme"], slug(c["nom"]))),
            "drive": {"parent": dr.get("parent") or "",
                      "dossiers": [{**x, "cle": cle_drive(x["nom"]), "de": par_dossier.get(cle_drive(x["nom"]), "")} for x in dr.get("dossiers") or []]},
            "tri_installe": _config() is not None, "erreur": " ".join(erreurs)}


_CSS = (
    ".mvt-fond{position:fixed;inset:0;z-index:9000;background:rgba(0,0,0,.6);display:flex;align-items:flex-start;justify-content:center;padding:40px 14px;overflow:auto}"
    ".mvt{--f:#0b0b0d;--c:#151518;--c2:#1c1c20;--b:#2a2a2f;--t:#f4f4f5;--d:#a1a1aa;--o:#f97341;--ot:#160a05;--v:#4ade80;--r:#f87171;--j:#fbbf24;"
    "background:var(--c);border:1px solid var(--b);border-radius:14px;color:var(--t);font-size:14px;line-height:1.45;width:100%;max-width:760px;padding:20px;text-align:left}"
    "body.light .mvt{--f:#fff;--c:#fff;--c2:#f5f5f6;--b:#dfdfe3;--t:#18181b;--d:#5f5f68;--v:#15803d;--r:#dc2626;--j:#a16207}"
    ".mvt *{box-sizing:border-box}.mvt.occ{cursor:progress;opacity:.7}.mvt .sp{flex:1}.mvt small{color:var(--d);font-weight:500}"
    ".mvt h2{margin:0;font-size:19px;color:var(--t)}.mvt h3{margin:18px 0 8px;font-size:14px;color:var(--t)}"
    ".mvt .mvt-n{color:var(--d);margin:4px 0 12px;font-size:13px}.mvt .mvt-tete{display:flex;align-items:center;gap:10px;margin-bottom:6px}"
    ".mvt .mvt-etapes{display:flex;gap:6px;margin:10px 0 14px;flex-wrap:wrap}.mvt .mvt-etapes span{font-size:12px;border:1px solid var(--b);border-radius:20px;padding:3px 10px;color:var(--d)}"
    ".mvt .mvt-etapes span.on{border-color:var(--o);color:var(--t)}"
    ".mvt .mvt-choix{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px}"
    ".mvt .mvt-choix button{display:flex;flex-direction:column;align-items:flex-start;gap:2px;text-align:left;background:var(--f);border:1px solid var(--b);border-radius:10px;padding:10px 12px;"
    "font:inherit;color:var(--t);cursor:pointer;width:auto;margin:0;box-shadow:none;text-transform:none}.mvt .mvt-choix button:hover{border-color:var(--o)}"
    ".mvt .mvt-choix button b{font-size:14px}"
    ".mvt .mvt-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px 16px;margin:6px 0 12px}"
    ".mvt .mvt-g>label,.mvt .mvt-ch{display:flex;flex-direction:column;gap:5px;margin:0;padding:0;font-weight:600;font-size:13px;color:var(--t)}"
    ".mvt .ch{display:block;width:100%;margin:0;background:var(--f);border:1px solid var(--b);border-radius:8px;color:var(--t);font:inherit;padding:8px 10px;height:auto;box-shadow:none}"
    ".mvt select.ch{appearance:auto}"
    # sans ça, « Aucun fichier choisi » était coupé en « A…oisi »
    ".mvt input[type=file].ch{font-size:12px;padding:6px;min-width:0;overflow:hidden}"
    ".mvt .mvt-mk{display:flex;gap:10px}.mvt .mvt-r{display:inline-flex;align-items:center;gap:7px;margin:0;border:1px solid var(--b);border-radius:8px;padding:7px 14px;font-weight:600;cursor:pointer;background:var(--f)}"
    ".mvt .mvt-r input{margin:0;width:auto}.mvt .mvt-a{display:flex;gap:8px;flex-wrap:wrap}"
    ".mvt .bt{display:inline-flex;align-items:center;justify-content:center;gap:6px;background:var(--c);border:1px solid var(--b);border-radius:8px;padding:6px 11px;"
    "font:inherit;font-weight:600;color:var(--t);cursor:pointer;white-space:nowrap;width:auto;margin:0;box-shadow:none;text-transform:none}.mvt .bt:hover{background:var(--c2)}"
    ".mvt .bt.p{background:var(--o);border-color:var(--o);color:var(--ot)}.mvt .bt.r{color:var(--r)}.mvt .bt[disabled]{opacity:.5;cursor:not-allowed}"
    ".mvt .mvt-l{border-top:1px solid var(--b);padding:9px 0;display:flex;align-items:center;gap:9px;flex-wrap:wrap}"
    ".mvt .mvt-l img,.mvt .ini{width:32px;height:32px;border-radius:50%;object-fit:cover;flex:none}"
    ".mvt .ini{display:inline-flex;align-items:center;justify-content:center;background:var(--c2);border:1px solid var(--b);font-weight:700;color:var(--d)}"
    ".mvt .mvt-c{font-size:12px;border:1px solid var(--b);border-radius:20px;padding:2px 9px;color:var(--d)}.mvt .mvt-c.abs{color:var(--j);border-color:var(--j)}"
    ".mvt .mvt-l select.ch{width:auto;max-width:190px;padding:5px 8px}"
    ".mvt .mvt-tri{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--d);cursor:pointer;margin:0}.mvt .mvt-tri input{margin:0;width:auto}"
    ".mvt .mvt-m{border-radius:8px;padding:9px 12px;margin:10px 0;border:1px solid var(--b)}"
    ".mvt .mvt-m.bon{color:var(--v);border-color:var(--v)}.mvt .mvt-m.mal{color:var(--r);border-color:var(--r)}"
)

#: Le bouton « + » des deux écrans (Outfits, Scripts) : il charge le panneau
#: à la demande. Une seule chaîne pour les deux, sinon ils divergeraient.
BOUTON_PLUS = ('<button type="button" class="mvt-plus" title="Ajouter une créatrice" '
               "onclick=\"(function(){if(window.mvtOuvrir){return window.mvtOuvrir();}var s=document.createElement('script');"
               "s.src='/vault/models/app.js?v='+Date.now();s.onload=function(){window.mvtOuvrir();};document.head.appendChild(s);})()\">+</button>")


def register(app, deps: Dict[str, Any]) -> None:
    """deps : is_auth, is_admin, comptes (acces_mypuls.comptes). Les routes
    d'écriture sont réservées aux accès complets ; leur préfixe est aussi dans
    _ADMIN_ONLY_WRITE de web_upload, pour qu'un ajout futur à l'allow-list ne
    les ouvre pas par mégarde."""
    from flask import abort, jsonify, request, send_file

    def _json(faire):
        if not deps["is_admin"]():
            r = jsonify({"ok": False, "erreur": "Réservé aux administrateurs."})
            r.status_code = 403
            return r
        try:
            r = jsonify({"ok": True, **(faire() or {})})
        except Refus as e:
            r = jsonify({"ok": False, "erreur": str(e)})
        except Exception as e:                                 # noqa: BLE001
            print(f"[models-vault] {request.path} : {type(e).__name__} {e}", flush=True)
            r = jsonify({"ok": False, "erreur": f"Le site n'y arrive pas ({type(e).__name__})."})
            r.status_code = 500
        r.headers["Cache-Control"] = "no-store"
        return r

    def _comptes():
        # relu à chaque ouverture du panneau : une créatrice reconnectée à
        # MyPuls manquait sinon jusqu'à une heure (cache d'acces_mypuls)
        try:
            return deps["comptes"](force=True)
        except TypeError:
            return deps["comptes"]()

    @app.route("/vault/models/app.js")
    def models_vault_app_js():
        if not deps["is_admin"]():
            return "", 403
        r = send_file(str(BOT_DIR / "models_vault_app.js"), mimetype="text/javascript", conditional=True)
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.route("/vault/models/etat")
    def models_vault_etat():
        return _json(lambda: {**etat(_comptes, request.args.get("force") == "1"), "css": _CSS})

    @app.route("/vault/models/photo/<cle>")
    def models_vault_photo(cle):
        # vue d'Outfits et de Scripts : pas réservée aux admins
        if not deps["is_auth"]():
            abort(404)
        f = photo(cle)
        if not f:
            abort(404)
        r = send_file(str(f), mimetype=mime(f), conditional=True)
        # a la main : send_file(max_age) ecrit « public », et un cache partage
        # (Cloudflare) resservirait la photo sans passer par la session
        r.headers["Cache-Control"] = "private, max-age=3600"
        return r

    @app.route("/vault/models/ajouter", methods=["POST"])
    def models_vault_ajouter():
        def faire():
            try:
                cs = _comptes()
            except Exception as e:                             # noqa: BLE001
                raise Refus(f"MyPuls ne répond pas ({str(e)[:120]}) : réessaie dans une minute.")
            e = ajouter(request.form.to_dict(), cs, drive())
            f = request.files.get("photo")
            if f and f.filename:
                poser_photo(e["cle"], f.read())
            return {"model": e["cle"], "nom": e["nom"]}
        return _json(faire)

    @app.route("/vault/models/drive", methods=["POST"])
    def models_vault_drive():
        return _json(lambda: {"model": changer_drive(str(request.form.get("cle") or ""), str(request.form.get("drive") or ""), drive())["cle"]})

    @app.route("/vault/models/tri", methods=["POST"])
    def models_vault_tri():
        return _json(lambda: {"tri": trier(str(request.form.get("cle") or ""), request.form.get("allume") == "1")})

    @app.route("/vault/models/retirer", methods=["POST"])
    def models_vault_retirer():
        def faire():
            retirer(str(request.form.get("cle") or ""))
            return {}
        return _json(faire)
