# -*- coding: utf-8 -*-
"""tenues_drive.py — un dossier Drive à part où les photos se rangent seules,
par couleur puis par tenue.

Propriétaire, 22/12/2026 : ses models livrent des contenus où « les tenues sont
mélangées ». Il veut tout déposer au même endroit et que ce soit rangé « une par
une, pas tout d'un coup ». Une page du site lui a été montrée, il l'a refusée :
« je veux juste un truc Drive, à part ».

    TENUES/
        Emma/                  <- on dépose ici, en vrac ou par dossiers
            Blanc/
                Débardeur col V/
            À vérifier/
            Doublons/          <- la même photo livrée deux fois

LE DRIVE EST LE SEUL REGISTRE. Pas de fichier de classement chez nous : une
tenue, c'est un dossier. La renommer, la fusionner, corriger une photo se fait
donc à la main dans le Drive, et le tri suit.

UNE CORRECTION FAITE À LA MAIN N'EST JAMAIS DÉFAITE. Chaque photo rangée porte
une marque invisible (appProperties) : le tri ne reprend que ce qui n'en a pas,
ou ce qui a été remis en vrac dans le dossier de la model.

RIEN N'EST SUPPRIMÉ : le tri déplace, et seulement dans ce dossier. Il est hors
de « YOUL4B DRIVE », donc ni la synchro ni l'import (gdrive_sync) ne le voient.

UNE PHOTO PAR APPEL. On montre au modèle quelques images de chaque tenue déjà
connue, puis LA photo : une description seule (« lingerie rouge ») mettrait deux
ensembles rouges différents dans la même tenue.
"""
from __future__ import annotations

import base64
import io
import json
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import gdrive_sync
import safe_json

BOT_DIR = Path(__file__).resolve().parent
#: {"dossier": id du dossier TENUES, "alerte": id du dossier d'alerte}.
#: Sans ce fichier, rien ne tourne.
CONFIG = BOT_DIR / "data" / "tenues_drive.json"
COMPTEUR = BOT_DIR / "data" / "tenues_appels.json"

API = "https://www.googleapis.com/drive/v3/files"
DOSSIER = "application/vnd.google-apps.folder"
MODELE = "claude-haiku-5-5"
#: Plafond d'appels par jour. Une photo coûte moins de 0,1 centime : c'est un
#: garde-fou contre une boucle, pas un budget.
APPELS_MAX_JOUR = 2000
REFS_PAR_TENUE = 3
#: Images de référence dans un appel ; au-delà, les tenues les plus anciennes
#: ne sont plus montrées qu'en texte.
REFS_MAX = 60
ESSAIS_MAX = 3
#: Relire l'arbre toutes les N photos : il range à la main pendant le tri.
RELIRE_TOUS_LES = 10
#: Google met parfois quelques minutes à fabriquer la miniature d'une vidéo.
ATTENTE_MINIATURE_S = 1800
VEILLE_S = 120
PAUSE_PANNE_S = 600
PROFONDEUR_MAX = 6

MARQUE = "tenues"
A_VERIFIER = "À vérifier"
DOUBLONS = "Doublons"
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


#: Dossiers posés par le tri à la racine d'une model.
_COULEURS = {_cle(c): c for c in COULEURS[:-1]}
_COULEURS[_cle(SANS_TENUE)] = "aucune"
_A_PART = {_cle(A_VERIFIER), _cle(DOUBLONS)}


def _naturel(nom: str) -> list:
    # (0, nombre) / (1, texte) : comparer un nombre à un texte lèverait
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", nom.lower()) if x]


#: Mots sur lesquels un nom coupé ne doit pas finir.
_LIAISONS = {"à", "au", "aux", "avec", "dans", "de", "des", "du", "en", "et", "la", "le", "les",
             "ou", "par", "sans", "sous", "sur", "un", "une"}


def _court(nom: Any) -> str:
    """Un nom de dossier court, coupé entre deux mots : l'IA met parfois dix
    mots au lieu de cinq (« … avec bandes blanches sur les »)."""
    mots = re.sub(r"[/\\]+", " ", str(nom or "")).split() or ["tenue"]
    while len(" ".join(mots)) > 42 and len(mots) > 1:
        mots.pop()
    while len(mots) > 1 and mots[-1].lower() in _LIAISONS:
        mots.pop()
    t = " ".join(mots)[:42].rstrip(" ,;:-")
    return t[:1].upper() + t[1:]


# ------------------------------------------------------------- le Drive --

def _enfants(sess, parents: List[str]) -> List[Dict[str, Any]]:
    """Le contenu de PLUSIEURS dossiers à la fois : une requête par dossier
    ferait des dizaines d'appels à chaque passage."""
    out: List[Dict[str, Any]] = []
    for i in range(0, len(parents), 25):
        lot = " or ".join(f"'{p}' in parents" for p in parents[i:i + 25])
        jeton = ""
        while True:
            prm = {"q": f"({lot}) and trashed = false", "pageSize": 1000, "orderBy": "createdTime",
                   "fields": "nextPageToken, files(id,name,mimeType,parents,md5Checksum,size,"
                             "createdTime,description,thumbnailLink,appProperties)"}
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
                break
    return out


def _creer(sess, parent: str, nom: str) -> str:
    def _faire():
        r = sess.post(API, params={"fields": "id"}, timeout=60,
                      json={"name": nom, "parents": [parent], "mimeType": DOSSIER})
        gdrive_sync._ok(r, f"dossier « {nom} »")
        return r.json()["id"]
    return gdrive_sync._avec_reprise(_faire)


def _deplacer(sess, f: Dict[str, Any], vers: str, note: str = "") -> None:
    """Déplace et marque dans la MÊME requête : une coupure entre les deux
    laisserait une photo rangée mais reprise au passage suivant."""
    corps: Dict[str, Any] = {"appProperties": {MARQUE: vers}}
    if note and not f.get("description"):
        corps["description"] = note
    prm = {"fields": "id"}
    ici = (f.get("parents") or [""])[0]
    if ici != vers:
        prm.update(addParents=vers, removeParents=ici)

    def _faire():
        gdrive_sync._ok(sess.patch(f"{API}/{f['id']}", params=prm, json=corps, timeout=60),
                        f"rangement de « {f['name']} »")
    gdrive_sync._avec_reprise(_faire)
    f["parents"], f["appProperties"] = [vers], {MARQUE: vers}


def _est_media(f: Dict[str, Any]) -> bool:
    return str(f.get("mimeType") or "").startswith(("image/", "video/"))


def _marquee(f: Dict[str, Any]) -> bool:
    return bool((f.get("appProperties") or {}).get(MARQUE))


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


# ------------------------------------------------------- lire le dossier --

class Arbre:
    """Ce qu'il y a dans le dossier d'une model, relu avant de trier."""

    def __init__(self, sess, racine: str):
        self.sess, self.racine = sess, racine
        self.couleurs: Dict[str, str] = {}          # couleur -> id
        self.a_part: Dict[str, str] = {}            # « À vérifier », « Doublons » -> id
        self.tenues: List[Dict[str, Any]] = []      # {id, nom, couleur, photos}
        self.par_md5: Dict[str, str] = {}
        noms, parent = {racine: ""}, {}
        contenu: Dict[str, List[Dict[str, Any]]] = {}
        niveau = [racine]
        for _ in range(PROFONDEUR_MAX):
            suivant = []
            for f in _enfants(sess, niveau):
                p = (f.get("parents") or [""])[0]
                if f.get("mimeType") == DOSSIER:
                    noms[f["id"]], parent[f["id"]] = f["name"], p
                    suivant.append(f["id"])
                    if p == racine:
                        c = _COULEURS.get(_cle(f["name"]))
                        if c:
                            self.couleurs.setdefault(c, f["id"])
                        elif _cle(f["name"]) in _A_PART:
                            self.a_part.setdefault(_cle(f["name"]), f["id"])
                elif _est_media(f):
                    contenu.setdefault(p, []).append(f)
            niveau = suivant
            if not niveau:
                break
        for d, photos in contenu.items():
            if d == racine or d in self.a_part.values():
                continue
            sous_couleur = _COULEURS.get(_cle(noms.get(parent.get(d, ""), "")), "")
            # une couleur, ou un dossier fait à la main où il a mis des photos
            # déjà rangées : c'est une tenue aussi, sous le nom qu'il a choisi
            if not sous_couleur and not any(_marquee(f) for f in photos):
                continue
            for f in photos:
                if f.get("md5Checksum"):
                    self.par_md5.setdefault(f["md5Checksum"], d)
            if d not in self.couleurs.values():
                self.tenues.append({"id": d, "nom": noms[d], "couleur": sous_couleur, "photos": photos})

    def dossier_couleur(self, couleur: str) -> str:
        if couleur not in self.couleurs:
            nom = SANS_TENUE if couleur == "aucune" else couleur.capitalize()
            self.couleurs[couleur] = _creer(self.sess, self.racine, nom)
        return self.couleurs[couleur]

    def dossier_a_part(self, nom: str) -> str:
        if _cle(nom) not in self.a_part:
            self.a_part[_cle(nom)] = _creer(self.sess, self.racine, nom)
        return self.a_part[_cle(nom)]

    def nouvelle(self, couleur: str, nom: str) -> Dict[str, Any]:
        pris = {_cle(t["nom"]) for t in self.tenues if t["couleur"] == couleur}
        base, n = nom, 2
        while _cle(nom) in pris:
            nom, n = f"{base} {n}", n + 1
        t = {"id": _creer(self.sess, self.dossier_couleur(couleur), nom), "nom": nom,
             "couleur": couleur, "photos": []}
        self.tenues.append(t)
        return t


def depots(sess, models: List[Dict[str, Any]]) -> Tuple[Dict[str, List[Dict[str, Any]]], List[str]]:
    """({id de la model: photos à trier}, noms laissés de côté).

    À trier : ce qui est en vrac dans le dossier de la model, et dans les
    dossiers qu'on y a déposés tels quels (« Feed », « Shooting 12 »…). Pas ce
    qui est sous une couleur, dans « À vérifier » ou « Doublons », ni un dossier fait à la
    main où des photos déjà rangées ont été mises."""
    de = {m["id"]: m["id"] for m in models}
    noms: Dict[str, str] = {}
    vus: Dict[str, List[Dict[str, Any]]] = {}
    autres: List[str] = []
    niveau = list(de)
    for _ in range(PROFONDEUR_MAX):
        suivant = []
        for f in _enfants(sess, niveau) if niveau else []:
            p = (f.get("parents") or [""])[0]
            if p not in de:
                continue
            if f.get("mimeType") == DOSSIER:
                if p == de[p] and (_cle(f["name"]) in _COULEURS or _cle(f["name"]) in _A_PART):
                    continue
                de[f["id"]], noms[f["id"]] = de[p], f["name"]
                suivant.append(f["id"])
            elif _est_media(f):
                vus.setdefault(p, []).append(f)
            else:
                autres.append(f["name"])
        niveau = suivant
    out: Dict[str, List[Dict[str, Any]]] = {}
    for d, fichiers in vus.items():
        if d != de[d] and any(_marquee(f) for f in fichiers):
            continue
        for f in fichiers:
            f["depot"] = noms.get(d, "")
        out.setdefault(de[d], []).extend(fichiers)
    for v in out.values():
        v.sort(key=lambda f: (_naturel(f["depot"]), _naturel(f["name"])))
    return out, autres


# --------------------------------------------------------------- le tri --

_REFS: Dict[str, bytes] = {}
_ESSAIS: Dict[str, int] = {}
#: Jetons lus / écrits depuis le démarrage : pour dire ce qu'un tri a coûté.
JETONS = [0, 0]


def _image(b: bytes) -> Dict[str, Any]:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(b).decode()}}


def demander(contenu: List[Dict[str, Any]], cle: str = "") -> Dict[str, Any]:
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
            model=MODELE, max_tokens=2000, system=CONSIGNE,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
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


def _references(t: Dict[str, Any]) -> List[Dict[str, Any]]:
    """La première photo, puis celles qu'il y a mises à la main : c'est ainsi
    que ses corrections servent à la suite."""
    def a_la_main(f):
        return (f.get("appProperties") or {}).get(MARQUE) != t["id"]
    reste = t["photos"][1:]
    return (t["photos"][:1] + [f for f in reste if a_la_main(f)]
            + [f for f in reste if not a_la_main(f)])[:REFS_PAR_TENUE]


def _contenu(sess, arbre: Arbre, photo: bytes) -> List[Dict[str, Any]]:
    montrees: Dict[str, List[bytes]] = {}
    reste = REFS_MAX
    for t in reversed(arbre.tenues):
        for f in _references(t)[:reste]:
            try:
                if f["id"] not in _REFS:
                    if len(_REFS) >= 600:
                        _REFS.clear()
                    _REFS[f["id"]] = _miniature(sess, f, 256)
                montrees.setdefault(t["id"], []).append(_REFS[f["id"]])
                reste -= 1
            except Exception as e:                                # noqa: BLE001
                print(f"[tenues] reference illisible {f['name']} : {type(e).__name__}", flush=True)
    contenu: List[Dict[str, Any]] = []
    for n, t in enumerate(arbre.tenues, 1):
        contenu.append({"type": "text", "text": f"Tenue {n} : {t['couleur']}, {t['nom']}"})
        contenu += [_image(b) for b in montrees.get(t["id"], [])]
    return contenu + [{"type": "text", "text": "Photo à classer :"}, _image(photo)]


def _age(f: Dict[str, Any]) -> float:
    try:
        import calendar
        return time.time() - calendar.timegm(time.strptime(f["createdTime"][:19], "%Y-%m-%dT%H:%M:%S"))
    except (KeyError, ValueError):
        return 1e9


def classer_une(sess, arbre: Arbre, f: Dict[str, Any], cle: str,
                appel: Callable = demander) -> str:
    """Range UNE photo. Rend ce qui en a été fait, pour le journal."""
    depot = f"Dépôt : {f['depot']}" if f.get("depot") else ""

    def verifier(raison: str) -> str:
        _deplacer(sess, f, arbre.dossier_a_part(A_VERIFIER), " · ".join(x for x in (raison, depot) if x))
        return f"a verifier ({raison})"

    if (f.get("md5Checksum") or "") in arbre.par_md5:
        # la même photo livrée deux fois : à part, sinon une tenue se remplit
        # de copies (essai du 22/12 : 26 copies sur 30 photos)
        _deplacer(sess, f, arbre.dossier_a_part(DOUBLONS), depot)
        return "en double"
    try:
        photo = _miniature(sess, f, 768)
    except PasPrete:
        if _age(f) < ATTENTE_MINIATURE_S:
            return ""
        return verifier("pas d'aperçu")
    _compter_appel()
    try:
        rep = appel(_contenu(sess, arbre, photo), cle)
        n, couleur = int(rep["tenue_connue"]), rep["couleur"]
        if not 0 <= n <= len(arbre.tenues) or couleur not in COULEURS:
            raise ValueError("réponse hors sujet")
    except Panne:
        raise
    except Exception as e:                                        # noqa: BLE001
        _ESSAIS[f["id"]] = _ESSAIS.get(f["id"], 0) + 1
        print(f"[tenues] {f['name']} : {type(e).__name__} {e}"[:200], flush=True)
        if _ESSAIS[f["id"]] < ESSAIS_MAX:
            return ""
        _ESSAIS.pop(f["id"], None)
        return verifier(str(e) if isinstance(e, ValueError) and str(e).startswith("refus") else "illisible")
    _ESSAIS.pop(f["id"], None)
    if rep["doute"] != "aucun":
        idee = arbre.tenues[n - 1]["nom"] if n else _court(rep["tenue"])
        return verifier(f"{rep['doute']} ; peut-être : {idee}")
    if couleur == "aucune" and not n:
        vers = arbre.dossier_couleur("aucune")
    else:
        t = arbre.tenues[n - 1] if n else arbre.nouvelle(couleur, _court(rep["tenue"]))
        vers = t["id"]
    _deplacer(sess, f, vers, depot)
    if vers != arbre.couleurs.get("aucune"):
        t["photos"].append(f)
    if f.get("md5Checksum"):
        arbre.par_md5[f["md5Checksum"]] = vers
    return "rangee"


def tour(cle: str, appel: Callable = demander, sess=None) -> Dict[str, int]:
    """Un passage complet. Rend le compte de ce qui a été fait."""
    cfg = safe_json.load(CONFIG, default={}) or {}
    racine = cfg.get("dossier") if isinstance(cfg, dict) else ""
    bilan: Dict[str, int] = {}
    if not racine:
        return bilan
    sess = sess or gdrive_sync._session()
    models = [f for f in _enfants(sess, [racine])
              if f.get("mimeType") == DOSSIER and not f["name"].startswith(ALERTE[0])]
    a_faire, autres = depots(sess, models)
    if autres:
        bilan["pas des photos"] = len(autres)
    for m in models:
        arbre = None
        for i, f in enumerate(a_faire.get(m["id"], [])):
            if arbre is None or i % RELIRE_TOUS_LES == 0:
                arbre = Arbre(sess, m["id"])
            try:
                fait = classer_une(sess, arbre, f, cle, appel) or "plus tard"
            except gdrive_sync.ErreurDrive as e:
                # une tenue mise à la corbeille pendant le tri, un fichier
                # retiré : cette photo reviendra au prochain passage
                print(f"[tenues] {m['name']}/{f['name']} : {e}"[:200], flush=True)
                fait, arbre = "erreur Drive", None
            fait = fait.split(" (")[0]
            bilan[fait] = bilan.get(fait, 0) + 1
    return bilan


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
        time.sleep(pause)


def demarrer(cle_ia: Callable[[], str]) -> None:
    global _FIL
    if _FIL is None or not _FIL.is_alive():
        _FIL = threading.Thread(target=_boucle, args=(cle_ia,), name="tenues-drive", daemon=True)
        _FIL.start()
