# -*- coding: utf-8 -*-
"""tenues_drive.py — le dossier Drive TENUES : les photos des models, reçues
sur Telegram, prêtes à être mises dans MyPuls.

Propriétaire, 22/12/2026 : « Je mets les jour par jour, les feeds, les push et
les stories », « on ne met pas les reels », « de base, tu me les organises
directement ». Il prend un dossier et l'envoie lui-même dans MyPuls, sans
retrier : une même tenue se suit, sous le même nom dans les quatre dossiers.

    TENUES/Emma/Feed/Blanc 1 - Feed 01.jpg
                     Blanc 1 - Feed 02.jpg
               /Push/Blanc 1 - Push 01.jpg
               /Stories/…   /Día a día/…

LA CATÉGORIE VIENT DU SUJET TELEGRAM, jamais de l'image : elle est écrite dans
drive_queue (data/telegram_weekly_receipts.sqlite3), la file du bot des
livraisons. Cette base est ouverte en LECTURE SEULE. Tout ce qui n'est pas dans
CATEGORIES reste dehors, à commencer par les reels.

DES COPIES, faites par Google à partir du fichier livré (même qualité) : les
originaux ne bougent pas, et rien n'est jamais supprimé.

UNE PHOTO N'EST TRAITÉE QU'UNE FOIS. data/tenues_registre.json garde ce qui a
été copié : une copie qu'il a sortie du dossier après l'avoir envoyée dans
MyPuls ne revient pas, et un fichier qu'il a renommé garde le nom choisi.

UNE PHOTO PAR APPEL, avec quelques images de chaque tenue déjà connue : une
description seule mettrait deux ensembles rouges différents sous le même nom.
"""
from __future__ import annotations

import base64
import io
import json
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import gdrive_sync
import safe_json

BOT_DIR = Path(__file__).resolve().parent
#: {"dossier": id du dossier TENUES, "models": ["emma"], "alerte": …}. Une model
#: qui n'y est pas n'est pas rangée ; sans ce fichier, rien ne tourne.
CONFIG = BOT_DIR / "data" / "tenues_drive.json"
REGISTRE = BOT_DIR / "data" / "tenues_registre.json"
COMPTEUR = BOT_DIR / "data" / "tenues_appels.json"
LIVRAISONS = BOT_DIR / "data" / "telegram_weekly_receipts.sqlite3"
#: Les dossiers de la semaine de chaque model, où elle peut aussi déposer.
SEMAINES = BOT_DIR / "data" / "telegram_content_drive.json"

#: Sujet Telegram -> dossier.
CATEGORIES = {"feed": "Feed", "push": "Push", "historias": "Stories", "lifestyle": "Día a día"}

API = "https://www.googleapis.com/drive/v3/files"
DOSSIER = "application/vnd.google-apps.folder"
CHAMPS = "id,name,mimeType,parents,md5Checksum,size,createdTime,thumbnailLink,appProperties,trashed"
#: Ce que MyPuls prend sans conversion.
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "video/mp4": "mp4"}
MODELE = "claude-haiku-5-5"
#: Plafond d'appels par jour. Une photo coûte moins de 0,1 centime : c'est un
#: garde-fou contre une boucle, pas un budget.
APPELS_MAX_JOUR = 2000
REFS_PAR_TENUE = 3
#: Images de référence dans un appel ; au-delà, les tenues les plus anciennes
#: ne sont plus montrées qu'en texte.
REFS_MAX = 60
ESSAIS_MAX = 3
#: Google met parfois quelques minutes à fabriquer la miniature d'une vidéo.
ATTENTE_MINIATURE_S = 1800
#: Relecture des dossiers de la semaine (une cinquantaine par model), et âge
#: d'un dépôt avant de le prendre : un fichier Telegram y passe d'abord, sa
#: ligne dans drive_queue (la bonne heure) arrive juste après.
DEPOTS_S = 900
VEILLE_S = 120
PAUSE_PANNE_S = 600

MARQUE = "tenues"
#: Tenue pas claire : un nom neutre plutôt qu'un mauvais regroupement.
AUTRE = "Autre"
SANS_TENUE = "Sans tenue"
ALERTE = "⚠ Tri arrêté"
COULEURS = ["blanc", "noir", "gris", "beige", "marron", "rouge", "rose", "orange", "jaune",
            "vert", "bleu", "violet", "multicolore", "aucune"]
DOUTES = ("vêtements peu visibles", "deux tenues possibles")

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["tenue_connue", "couleur", "tenue", "doute"],
    "properties": {
        "tenue_connue": {"type": "integer", "description": "numéro de la tenue connue, 0 si aucune"},
        "couleur": {"type": "string", "enum": COULEURS},
        "tenue": {"type": "string", "description": "la tenue en 2 à 5 mots, sans la couleur"},
        "doute": {"type": "string", "enum": ["aucun", *DOUTES]}}}

CONSIGNE = """Tu ranges les photos d'une créatrice par TENUE, pour qu'elle retrouve ses vêtements.
D'abord viennent les tenues déjà connues (« Tenue N », avec une ou plusieurs images), puis la photo à classer.
- tenue_connue : le numéro de la tenue connue si ce sont LES MÊMES vêtements (même coupe, même couleur, même motif), même si le lieu ou la pose changent. Sinon 0.
- couleur : la couleur principale des vêtements, pas celle du décor ; « aucune » s'il n'y a pas de vêtement.
- tenue : les vêtements visibles, sans la couleur.
- doute : « aucun » dès que le haut (ou la robe) se voit assez pour le reconnaître. Une tenue nouvelle n'est pas un doute : mets tenue_connue à 0 et doute à « aucun ». « vêtements peu visibles » s'ils sont presque hors cadre, cachés ou flous. « deux tenues possibles » si tu hésites vraiment entre deux tenues connues, ou entre une tenue connue et une nouvelle.
Deux vêtements de même couleur mais de coupe différente sont deux tenues différentes.
Le haut décide : un même haut avec un bas différent ou hors cadre reste la même tenue.
Regarde seulement les vêtements."""


class Panne(Exception):
    """Le tri entier doit attendre (clé, crédit, réseau, plafond) : la photo
    n'y est pour rien et ne perd pas un essai."""


class PasPrete(Exception):
    """Google n'a pas encore fabriqué la miniature : au prochain passage."""


def _cle(nom: str) -> str:
    t = unicodedata.normalize("NFKD", str(nom or "")).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


# ------------------------------------------------------------- le Drive --

def _enfants(sess, parent: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    jeton = ""
    while True:
        prm = {"q": f"'{parent}' in parents and trashed = false", "pageSize": 1000,
               "orderBy": "createdTime", "fields": f"nextPageToken, files({CHAMPS})"}
        if jeton:
            prm["pageToken"] = jeton

        def _page():
            r = sess.get(API, params=prm, timeout=60)
            gdrive_sync._ok(r, "listage")
            return r.json()
        d = gdrive_sync._avec_reprise(_page)
        out += d.get("files") or []
        jeton = d.get("nextPageToken") or ""
        if not jeton:
            return out


def _creer(sess, parent: str, nom: str) -> str:
    def _faire():
        r = sess.post(API, params={"fields": "id"}, timeout=60,
                      json={"name": nom, "parents": [parent], "mimeType": DOSSIER})
        gdrive_sync._ok(r, f"dossier « {nom} »")
        return r.json()["id"]
    return gdrive_sync._avec_reprise(_faire)


def _sous_dossier(sess, parent: str, nom: str) -> str:
    """Cherché à chaque fois, pas gardé en mémoire : un dossier qu'il a mis à
    la corbeille recevrait sinon les copies suivantes, hors de sa vue."""
    for f in _enfants(sess, parent):
        if f["mimeType"] == DOSSIER and _cle(f["name"]) == _cle(nom):
            return f["id"]
    return _creer(sess, parent, nom)


def _copier(sess, source: str, parent: str, nom: str) -> str:
    def _faire():
        r = sess.post(f"{API}/{source}/copy", params={"fields": "id"}, timeout=120,
                      json={"name": nom, "parents": [parent], "appProperties": {MARQUE: source}})
        gdrive_sync._ok(r, f"copie « {nom} »")
        return r.json()["id"]
    return gdrive_sync._avec_reprise(_faire)


def _petite(octets: bytes, cote: int) -> bytes:
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(octets)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((cote, cote))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=82)
        return b.getvalue()


def _miniature(sess, f: Dict[str, Any], cote: int) -> bytes:
    """La miniature faite par GOOGLE : quelques Ko au lieu de l'original, et
    elle existe aussi pour les vidéos et les HEIC des iPhone, que le serveur
    ne sait pas ouvrir."""
    lien = str(f.get("thumbnailLink") or "")
    if re.match(r"https://[a-z0-9.-]+\.googleusercontent\.com/", lien):
        r = sess.get(re.sub(r"=s\d+$", "", lien) + f"=s{cote}", timeout=60)
        if r.status_code == 200 and r.content:
            return _petite(r.content, cote)
    if str(f.get("mimeType")) in ("image/jpeg", "image/png", "image/webp") \
            and int(f.get("size") or 0) < 30_000_000:
        r = sess.get(f"{API}/{f['id']}", params={"alt": "media"}, timeout=120)
        gdrive_sync._ok(r, f"lecture de « {f['name']} »")
        return _petite(r.content, cote)
    raise PasPrete(f["name"])


# ------------------------------------------------------ les livraisons --

def livraisons(model: str) -> List[Dict[str, Any]]:
    """Les fichiers livrés sur Telegram et déjà dans le Drive, du plus ancien
    au plus récent."""
    base = sqlite3.connect(f"file:{LIVRAISONS}?mode=ro", uri=True, timeout=20)
    try:
        lignes = base.execute(
            "select drive_id, category, stamp, message from drive_queue where lower(model) = ? "
            "and status = 'done' and drive_id is not null order by stamp, message", (model,)).fetchall()
    finally:
        base.close()
    return [{"id": i, "cat": CATEGORIES[c], "recu": time.strftime("%Y-%m-%d", time.localtime(int(t or 0))),
             "quand": [int(t or 0), int(m or 0)]} for i, c, t, m in lignes if i and c in CATEGORIES]


_DEPOTS: Dict[str, float] = {}


def depots(sess, model: str) -> List[Dict[str, Any]]:
    """Les fichiers mis DIRECTEMENT dans ses dossiers Drive de la semaine, sans
    passer par Telegram : Alicia ne livre que comme ça (484 fichiers restés
    invisibles jusqu'au 23/12/2026). [] entre deux relectures."""
    if time.time() - _DEPOTS.get(model, 0) < DEPOTS_S:
        return []
    out: List[Dict[str, Any]] = []
    for sem in ((safe_json.load(SEMAINES, default={}) or {}).get("weeks") or {}).values():
        for c, d in ((sem.get(model) or {}).get("categories") or {}).items():
            if c not in CATEGORIES or not d.get("folder_id"):
                continue
            for n, f in enumerate(_enfants(sess, d["folder_id"])):
                if not str(f["mimeType"]).startswith(("image/", "video/")) or _age(f) < DEPOTS_S:
                    continue
                t = int(time.time() - _age(f))
                out.append({"id": f["id"], "cat": CATEGORIES[c], "quand": [t, n],
                            "recu": time.strftime("%Y-%m-%d", time.localtime(t))})
    _DEPOTS[model] = time.time()
    return sorted(out, key=lambda x: x["quand"])


def _lire_registre() -> Dict[str, Any]:
    """Un registre ABÎMÉ lève au lieu de valoir « vide » : tout serait sinon
    recopié une deuxième fois."""
    if not REGISTRE.exists():
        return {}
    d = safe_json.load_or_prev(REGISTRE)
    if not isinstance(d, dict):
        raise RuntimeError("registre des tenues illisible")
    return d


def _ecrire_registre(d: Dict[str, Any]) -> None:
    if not safe_json.write(REGISTRE, d):
        raise RuntimeError("registre des tenues impossible à écrire")


_NOM = re.compile(r"^(.+?) - (.+) (\d+)\.[A-Za-z0-9]+$")


def nom_lisible(nom: str) -> str:
    """Le nom de ce que le site sert et envoie : un HEIC y est converti en JPEG
    (tenues_site._lisible). La copie du Drive, elle, reste l'original."""
    return re.sub(r"\.(heic|heif)$", ".jpg", nom, flags=re.I)


def _etiquette(nom: str) -> str:
    m = _NOM.match(nom)
    return m.group(1).strip() if m else ""


def tenue_finale(reg: Dict[str, Any], tenue: str) -> str:
    """La tenue qui a recueilli `tenue` (tenues_fusion.py), ou elle-même."""
    vues = set()
    while tenue not in vues:
        vues.add(tenue)
        dans = (reg.get("tenues", {}).get(tenue) or {}).get("dans")
        if not dans:
            return tenue
        tenue = dans
    return tenue


def _suivant(reg: Dict[str, Any], noms: List[str], tenue: str, cat: str) -> int:
    """Le prochain numéro : jamais un numéro déjà donné, même si la copie a
    quitté le dossier, pour que rien ne s'écrase dans ses téléchargements."""
    n = 0
    for x in noms + [s.get("nom") or "" for s in reg["sources"].values()]:
        m = _NOM.match(x)
        if m and m.group(1).strip() == tenue and m.group(2) == cat:
            n = max(n, int(m.group(3)))
    return n + 1


def _relire(reg: Dict[str, Any], fichiers: List[Tuple[str, Dict[str, Any]]]) -> None:
    """Reprend ce qu'il a fait à la main dans les dossiers."""
    for cat, f in fichiers:
        source = (f.get("appProperties") or {}).get(MARQUE)
        if not source:
            continue
        s = reg["sources"].get(source)
        if s is None:                 # copie faite, coupure avant l'écriture
            s = reg["sources"][source] = {"cat": cat, "md5": f.get("md5Checksum"), "tenue": AUTRE,
                                          "nom": f["name"], "copie": f["id"]}
        nouvelle = _etiquette(f["name"])
        if f["name"] != s.get("nom") and nouvelle and s.get("copie") == f["id"]:
            s["nom"], s["tenue"] = f["name"], nouvelle
        if s["tenue"] not in (AUTRE, SANS_TENUE):
            reg["tenues"].setdefault(s["tenue"], {"couleur": "", "nom": ""})


# --------------------------------------------------------------- le tri --

_REFS: Dict[str, bytes] = {}
_ESSAIS: Dict[str, int] = {}
#: Jetons lus / écrits depuis le démarrage : pour dire ce qu'un tri a coûté.
JETONS = [0, 0]


def _image(b: bytes) -> Dict[str, Any]:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(b).decode()}}


def demander(contenu: List[Dict[str, Any]], cle: str = "", consigne: str = CONSIGNE,
             schema: Dict[str, Any] = SCHEMA, modele: str = "", jetons: int = 2000) -> Dict[str, Any]:
    """Un appel au modèle. Panne = tout le tri attend ; toute autre erreur ne
    concerne que cette photo."""
    try:
        import anthropic
    except ImportError as e:
        raise Panne("module IA absent") from e
    if not cle:
        raise Panne("clé IA absente")
    try:
        r = anthropic.Anthropic(api_key=cle, timeout=60, max_retries=2).messages.create(
            model=modele or MODELE, max_tokens=jetons, system=consigne,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": contenu}])
    except anthropic.BadRequestError as e:
        if "credit" in str(e).lower():
            raise Panne("crédit IA épuisé") from e
        raise
    except anthropic.APIStatusError as e:
        if e.status_code == 413:
            raise
        raise Panne(f"l'IA a répondu {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise Panne("l'IA ne répond pas") from e
    JETONS[0] += r.usage.input_tokens
    JETONS[1] += r.usage.output_tokens
    if r.stop_reason != "end_turn":
        raise ValueError("refusée par l'IA" if r.stop_reason == "refusal" else "réponse incomplète")
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def _compter_appel() -> None:
    d = safe_json.load(COMPTEUR, default={})
    jour = time.strftime("%Y-%m-%d")
    n = int(d.get("n") or 0) if isinstance(d, dict) and d.get("jour") == jour else 0
    if n >= APPELS_MAX_JOUR:
        raise Panne(f"plafond du jour, {APPELS_MAX_JOUR} photos")
    if not safe_json.write(COMPTEUR, {"jour": jour, "n": n + 1}, backup=False):
        raise Panne("compteur impossible à écrire")   # sans lui, plus de plafond


def _infos(sess, source: str) -> Dict[str, Any]:
    r = sess.get(f"{API}/{source}", params={"fields": CHAMPS}, timeout=60)
    if r.status_code == 404:
        return {"trashed": True}
    gdrive_sync._ok(r, "lecture d'un fichier livré")
    return r.json()


def _contenu(sess, reg: Dict[str, Any], photo: bytes) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Le message envoyé, et les tenues dans l'ordre de leurs numéros."""
    par_tenue: Dict[str, List[str]] = {}
    for i, s in reg["sources"].items():
        par_tenue.setdefault(s.get("tenue") or "", []).append(i)
    # une tenue fusionnée dans une autre (tenues_fusion.py) n'est plus proposée
    ordre = [t for t in reg["tenues"] if par_tenue.get(t) and not reg["tenues"][t].get("dans")]
    montrees: Dict[str, List[bytes]] = {}
    reste = REFS_MAX
    for t in reversed(ordre):
        for i in par_tenue[t][:min(REFS_PAR_TENUE, reste)]:
            try:
                if i not in _REFS:
                    if len(_REFS) >= 600:
                        _REFS.clear()
                    _REFS[i] = _miniature(sess, _infos(sess, i), 256)
                montrees.setdefault(t, []).append(_REFS[i])
                reste -= 1
            except Exception as e:                                # noqa: BLE001
                print(f"[tenues] reference illisible ({t}) : {type(e).__name__}", flush=True)
    contenu: List[Dict[str, Any]] = []
    for n, t in enumerate(ordre, 1):
        x = reg["tenues"][t]
        contenu.append({"type": "text", "text": f"Tenue {n} : {x['couleur'] or t}, {x['nom']}"})
        contenu += [_image(b) for b in montrees.get(t, [])]
    return contenu + [{"type": "text", "text": "Photo à classer :"}, _image(photo)], ordre


def _age(f: Dict[str, Any]) -> float:
    try:
        import calendar
        return time.time() - calendar.timegm(time.strptime(f["createdTime"][:19], "%Y-%m-%dT%H:%M:%S"))
    except (KeyError, ValueError):
        return 1e9


def tenue_de(sess, reg: Dict[str, Any], f: Dict[str, Any], cle: str, appel: Callable) -> str:
    """Le nom de la tenue (« Blanc 1 ») ; « » = à reprendre au prochain passage."""
    for s in reg["sources"].values():        # la même photo, livrée ailleurs
        if s.get("md5") and s["md5"] == f.get("md5Checksum") and s.get("tenue"):
            return tenue_finale(reg, s["tenue"])
    try:
        photo = _miniature(sess, f, 768)
    except PasPrete:
        return "" if _age(f) < ATTENTE_MINIATURE_S else AUTRE
    _compter_appel()
    try:
        contenu, ordre = _contenu(sess, reg, photo)
        rep = appel(contenu, cle)
        n, couleur = int(rep["tenue_connue"]), rep["couleur"]
        if not 0 <= n <= len(ordre) or couleur not in COULEURS:
            raise ValueError("réponse hors sujet")
    except (Panne, gdrive_sync.ErreurDrive):
        raise
    except Exception as e:                                        # noqa: BLE001
        _ESSAIS[f["id"]] = _ESSAIS.get(f["id"], 0) + 1
        print(f"[tenues] {f['id']} : {type(e).__name__} {e}"[:200], flush=True)
        if _ESSAIS[f["id"]] < ESSAIS_MAX:
            return ""
        return AUTRE
    if rep["doute"] != "aucun":
        return AUTRE
    if n:
        return ordre[n - 1]
    if couleur == "aucune":
        return SANS_TENUE
    pris, k = {_cle(t) for t in reg["tenues"]}, 1
    while _cle(f"{couleur} {k}") in pris:
        k += 1
    nom = f"{couleur.capitalize()} {k}"
    reg["tenues"][nom] = {"couleur": couleur, "nom": " ".join(str(rep["tenue"]).split())[:80]}
    return nom


def dossiers_de(sess, racine: str, model: str, reg: Dict[str, Any],
                vus: Optional[Dict[str, str]] = None) -> Tuple[Dict[str, str], List[str]]:
    """Les quatre dossiers de la model, ce qu'il y a fait à la main repris
    dans `reg`, et les noms qui y sont déjà. `vus` reçoit {id: nom} de ce qui
    y est, pour ne pas relire les copies une à une."""
    maison = _sous_dossier(sess, racine, model.capitalize())
    dossiers: Dict[str, str] = {}
    fichiers: List[Tuple[str, Dict[str, Any]]] = []
    for cat in dict.fromkeys(CATEGORIES.values()):
        dossiers[cat] = _sous_dossier(sess, maison, cat)
        fichiers += [(cat, f) for f in _enfants(sess, dossiers[cat]) if f["mimeType"] != DOSSIER]
    _relire(reg, fichiers)
    if vus is not None:
        vus.update({f["id"]: f["name"] for _c, f in fichiers})
    return dossiers, [f["name"] for _c, f in fichiers]


def ranger(sess, racine: str, model: str, cle: str, appel: Callable = None) -> Dict[str, int]:
    """Copie dans les dossiers d'une model ce qui est arrivé depuis la dernière
    fois. Sans rien de neuf : pas un appel au Drive, sauf relire ses dépôts."""
    appel = appel or demander
    bilan: Dict[str, int] = {}
    tout = _lire_registre()
    reg = tout.setdefault(model, {"sources": {}, "tenues": {}})
    livrees = livraisons(model)
    la = {x["id"] for x in livrees}
    neuves = [x for x in livrees + [x for x in depots(sess, model) if x["id"] not in la]
              if x["id"] not in reg["sources"]]
    if not neuves:
        return bilan
    dossiers, noms = dossiers_de(sess, racine, model, reg)
    _ecrire_registre(tout)

    def compter(quoi: str) -> None:
        bilan[quoi] = bilan.get(quoi, 0) + 1

    for x in neuves:
        if x["id"] in reg["sources"]:
            continue
        try:
            f = _infos(sess, x["id"])
            if f.get("trashed"):
                compter("original absent")        # il peut revenir de la corbeille
                continue
            if any(s.get("md5") == f.get("md5Checksum") and s["cat"] == x["cat"]
                   for s in reg["sources"].values()):
                reg["sources"][x["id"]] = {"cat": x["cat"], "recu": x["recu"], "quand": x["quand"], "double": True}
                compter("en double")
            else:
                tenue = tenue_de(sess, reg, f, cle, appel)
                if not tenue:
                    compter("plus tard")
                    continue
                ext = EXTENSIONS.get(f["mimeType"])
                if not ext:
                    ext = f["name"].rsplit(".", 1)[-1].lower() if "." in f["name"] else "bin"
                    compter(f"format {ext}")
                nom = f"{tenue} - {x['cat']} {_suivant(reg, noms, tenue, x['cat']):02d}.{ext}"
                copie = _copier(sess, x["id"], dossiers[x["cat"]], nom)
                reg["sources"][x["id"]] = {"cat": x["cat"], "recu": x["recu"], "quand": x["quand"], "md5": f.get("md5Checksum"),
                                           "tenue": tenue, "nom": nom, "copie": copie}
                compter("rangee")
        except gdrive_sync.ErreurDrive as e:
            print(f"[tenues] {model} {x['id']} : {e}"[:200], flush=True)
            compter("erreur Drive")
            continue
        _ecrire_registre(tout)
    return bilan


def completer(model: str) -> None:
    """Ce qui sert à ORDONNER l'écran : l'heure de livraison (les premières
    photos n'avaient que le jour) et les photos presque pareilles. Une panne
    ici n'arrête pas le tri."""
    try:
        import tenues_proches
        import tenues_site
        tout = _lire_registre()
        src = (tout.get(model) or {}).get("sources") or {}
        sans = [i for i, s in src.items() if not s.get("quand") or not s.get("recu")]
        livrees = {x["id"]: x for x in livraisons(model)} if sans else {}
        dates = 0
        for i in sans:
            if i in livrees:
                src[i].update(recu=livrees[i]["recu"], quand=livrees[i]["quand"])
                dates += 1
        n = tenues_proches.completer(src, lambda i: tenues_site.fichier(i, True))
        # compter les personnes d'avance : l'écran les montre sans attendre
        import personnes_photos
        personnes_photos.demander(tenues_site.a_compter(model))
        if dates or n:
            _ecrire_registre(tout)
            print(f"[tenues] {model} : {dates} heures de livraison, {n} empreintes", flush=True)
    except Exception as e:                                        # noqa: BLE001
        print(f"[tenues] ordre de {model} : {type(e).__name__} {e}"[:200], flush=True)


def tour(cle: str, appel: Callable = None, sess=None) -> Dict[str, int]:
    cfg = safe_json.load(CONFIG, default={}) or {}
    bilan: Dict[str, int] = {}
    if not cfg.get("dossier"):
        return bilan
    import tenues_fusion
    sess = sess or gdrive_sync._session()
    # ce qu'il a déplacé à la main depuis l'écran passe avant tout
    _fusion(lambda: tenues_fusion.deplacements(sess), "déplacement")
    _fusion(lambda: tenues_fusion.plan_valide(sess), "plan de fusion")
    for m in cfg.get("models") or []:
        for quoi, n in ranger(sess, cfg["dossier"], m, cle, appel).items():
            bilan[quoi] = bilan.get(quoi, 0) + n
        # une tenue coupée en deux pendant la livraison est recollée tout de suite
        for quoi, n in (_fusion(lambda: tenues_fusion.revoir(sess, m, cle), f"fusion {m}") or {}).items():
            bilan[quoi] = bilan.get(quoi, 0) + n
        # et une livraison finie est relue par vêtement : le même jour, deux tenues
        for quoi, n in (_fusion(lambda: tenues_fusion.suite_vetements(sess, m, cle), f"relecture {m}") or {}).items():
            bilan[quoi] = bilan.get(quoi, 0) + n
        completer(m)
    return bilan


def _fusion(faire: Callable, quoi: str):
    """Une fusion ratée n'arrête pas le tri ; une panne de l'IA, si."""
    try:
        return faire()
    except Panne:
        raise
    except Exception as e:                                        # noqa: BLE001
        print(f"[tenues] {quoi} : {type(e).__name__} {e}"[:200], flush=True)
        return None


def signaler(raison: str, sess=None) -> None:
    """Le tri s'arrête : le dire LÀ OÙ IL REGARDE, par un dossier vide au nom
    clair dans TENUES. Il part à la corbeille quand le tri reprend."""
    cfg = safe_json.load(CONFIG, default={}) or {}
    nom = f"{ALERTE} : {raison}" if raison else ""
    if not cfg.get("dossier") or cfg.get("alerte_nom", "") == nom:
        return
    sess = sess or gdrive_sync._session()
    if cfg.get("alerte"):
        r = sess.patch(f"{API}/{cfg['alerte']}", params={"fields": "id"}, json={"trashed": True}, timeout=60)
        if r.status_code != 404:       # 404 : il l'a déjà enlevé
            gdrive_sync._ok(r, "retrait de l'alerte")
    cfg["alerte"] = _creer(sess, cfg["dossier"], nom) if nom else ""
    cfg["alerte_nom"] = nom
    if not safe_json.write(CONFIG, cfg):
        print("[tenues] configuration impossible a ecrire", flush=True)


_FIL: Optional[threading.Thread] = None


def _boucle(cle_ia: Callable[[], str]) -> None:
    rates, dernier = 0, ""
    while True:
        pause = VEILLE_S
        try:
            bilan = tour(cle_ia() or "")
            signaler("")
            rates = 0
            ligne = ", ".join(f"{n} {quoi}" for quoi, n in bilan.items())
            if ligne and ligne != dernier:
                print(f"[tenues] {ligne}", flush=True)
            dernier = ligne
        except Exception as e:                                    # noqa: BLE001
            rates += 1
            pause = PAUSE_PANNE_S
            print(f"[tenues] tri en pause : {type(e).__name__} {e}"[:240], flush=True)
            # une coupure passagère se répare seule : on ne le dit qu'à la 3e
            if isinstance(e, Panne) and (rates >= 3 or "l'IA" not in str(e)):
                try:
                    signaler(str(e))
                except Exception as e2:                           # noqa: BLE001
                    print(f"[tenues] alerte non posee : {type(e2).__name__}", flush=True)
        # une demande de l'écran (tenues_fusion.REVEIL) n'attend pas la fin de la pause
        import tenues_fusion
        tenues_fusion.REVEIL.wait(pause)
        tenues_fusion.REVEIL.clear()


def demarrer(cle_ia: Callable[[], str]) -> None:
    global _FIL
    import personnes_photos            # les personnes sur les photos, avant l'envoi au vault
    personnes_photos.demarrer()
    if _FIL is None or not _FIL.is_alive():
        _FIL = threading.Thread(target=_boucle, args=(cle_ia,), name="tenues-drive", daemon=True)
        _FIL.start()
    # Même garde VPS que le tri. Le contrôle local ne modifie aucune livraison.
    try:
        import tenues_tri
        tenues_tri.demarrer()
    except Exception as exc:
        print(f"[tri local] indisponible ({type(exc).__name__})", flush=True)
