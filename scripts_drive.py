# -*- coding: utf-8 -*-
"""scripts_drive.py — les dossiers Drive d'une model dans l'écran Scripts, et
l'envoi de leurs médias dans un dossier du vault MYM, un par un.

Propriétaire, 27/12/2026 : « dans le Vault il y a Outfits, il devrait y avoir
aussi Scripts, et je peux envoyer les trucs du Drive directement là-bas, dans
les catégories, avec des envois un par un ».

Le Drive est seulement LU. L'envoi est celui de l'écran Tenues
(tenues_envoi.py) : même file, même ordre, un fichier ne part que quand le
précédent est visible. Deux files sépareraient les mêmes gestes, et deux envois
à la fois mélangeraient l'ordre.

Le 27/12/2026, les dossiers « SCRIPT … » des models avaient leurs étapes
(Etapa 00 à 10) mais presque aucun média : les dossiers vides sont comptés et
dits à l'écran, sinon on croirait que la page ne les trouve pas.
"""
from __future__ import annotations

import mmap
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List

import safe_json
import tenues_drive as td
import tenues_envoi as te

SOURCE = "scripts"
#: Le dossier du Drive des models lu ici ; 01 et 02 ne le sont pas.
RAYON = "03"
TMP = td.BOT_DIR / "data" / "scripts_site" / "envoi_tmp"
FRAIS_S = 600
#: Dossiers demandés d'un coup au Drive ; un par un, une model prenait 30 s.
LOT = 40
PROFONDEUR = 10
#: Place laissée libre sur le disque du serveur après une copie de passage.
LIBRE = 3 << 30

_CACHE: Dict[str, tuple] = {}
_VERROUS: Dict[str, threading.Lock] = {}


def _naturel(nom: str) -> list:
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", td._cle(nom))]


def _lot(parents: List[str], dossiers: bool) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    jeton = ""
    while True:
        prm = {"q": "(" + " or ".join(f"'{p}' in parents" for p in parents) + ") and trashed = false and mimeType "
               + ("=" if dossiers else "!=") + f" '{td.DOSSIER}'", "pageSize": 1000,
               "fields": "nextPageToken, files(id,name,parents,mimeType,size,md5Checksum,videoMediaMetadata(durationMillis))"}
        if jeton:
            prm["pageToken"] = jeton

        def _page():
            r = td.gdrive_sync._session_thread().get(td.API, params=prm, timeout=60)
            td.gdrive_sync._ok(r, "listage")
            return r.json()
        d = td.gdrive_sync._avec_reprise(_page)
        out += d.get("files") or []
        jeton = d.get("nextPageToken") or ""
        if not jeton:
            return out


def _enfants(parents: List[str], dossiers: bool = True) -> List[Dict[str, Any]]:
    lots = [parents[i:i + LOT] for i in range(0, len(parents), LOT)]
    if not lots:
        return []
    with ThreadPoolExecutor(4) as ex:
        return [f for l in ex.map(lambda p: _lot(p, dossiers), lots) for f in l]


def est_all(nom: str) -> bool:
    """« ALL PHOTOS », « ALL VIDEOS », « All vídeo »… : les dossiers qu'il
    range lui-même, dans l'ordre d'envoi."""
    return bool(re.match(r"all ?(photo|foto|video|vid)", td._cle(nom)))


def _parcourir(cle: str) -> Dict[str, Any]:
    racine = str((safe_json.load(td.SEMAINES, default={}) or {}).get("root_id") or "")
    if not racine:
        raise te.Refus("Le dossier Drive des models n'est pas connu du site.")
    # Propriétaire, 28/12/2026 : « faut que ça soit à partir du dossier numéro 3 »
    # (« 03 — ALL — Contenus classés »), où les HEIC, que MYM refuse, sont presque
    # tous déjà convertis. Avant, les originaux du 01 passaient devant.
    ordre = [f["id"] for f in _enfants([racine]) if f["name"].startswith(RAYON)]
    if not ordre:
        raise te.Refus("Le dossier « 03 — ALL — Contenus classés » n'est plus dans le Drive des models.")
    ou: Dict[str, List[tuple]] = {}
    niveau: List[str] = []
    import models_vault                 # la même lecture que le « + » d'Outfits et Scripts
    tetes = [f for f in _enfants(ordre) if models_vault.cle_drive(f["name"]) == cle]
    for f in sorted(tetes, key=lambda f: ordre.index(f["parents"][0])):
        ou[f["id"]] = []
        niveau.append(f["id"])
    rang = {i: n for n, i in enumerate(niveau)}
    for _ in range(PROFONDEUR):
        if not niveau:
            break
        suite = []
        enfants = _enfants(niveau)
        # Propriétaire, 30/12/2026 : « pour le uploading, tu te bases uniquement
        # sur les ALL ». Un dossier qui a des « ALL PHOTOS » / « ALL VIDEOS »
        # n'est lu que par eux : ses Etapas, Fotos et Duplicados, des copies
        # rangées autrement, prenaient sinon parfois la place de l'original.
        avec_all = {x for f in enfants if est_all(f["name"]) for x in f.get("parents") or []}
        enfants = [f for f in enfants if est_all(f["name"]) or not (set(f.get("parents") or []) & avec_all)]
        for f in enfants:
            p = next((x for x in f.get("parents") or [] if x in ou), "")
            if p and f["id"] not in ou:
                ou[f["id"]] = ou[p] + [(f["id"], f["name"])]
                rang[f["id"]] = rang[p]
                suite.append(f["id"])
        niveau = suite
    groupes: Dict[str, Dict[str, Any]] = {}
    places: Dict[str, tuple] = {}
    for i, chemin in ou.items():
        n = next((k for k, x in enumerate(chemin) if "script" in td._cle(x[1])), -1)
        # « …/Scripts/Script 3/Etapa 01 » : le script est le dernier dossier de ce nom
        while 0 <= n < len(chemin) - 1 and "script" in td._cle(chemin[n + 1][1]):
            n += 1
        script = n >= 0
        if not script:
            # un dossier par reel (le 27/12/2026, plus de 40 chez Lola) : ensemble, sous leur semaine
            n = next((k for k, x in enumerate(chemin) if td._cle(x[1]) == "reels"), len(chemin) - 1)
        tete = chemin[n] if chemin else (i, "")
        g = groupes.setdefault(tete[0], {"id": tete[0], "nom": tete[1] or cle.capitalize(), "ou": " / ".join(x[1] for x in chemin[:max(n, 0)]),
                                         "script": script, "rang": rang[i], "parts": {}})
        places[i] = (g, " / ".join(x[1] for x in chemin[n + 1:]))
    vus, copies, autres = set(), 0, 0
    fichiers = [(f, next((x for x in f.get("parents") or [] if x in places), "")) for f in _enfants(list(ou), False)]
    for f, p in sorted(((f, p) for f, p in fichiers if p), key=lambda x: (rang[x[1]], _naturel(x[0]["name"]))):
        genre = str(f["mimeType"]).split("/")[0]
        if genre not in ("image", "video"):
            autres += 1
            continue
        if f["id"] in vus or (f.get("md5Checksum") and f["md5Checksum"] in vus):
            copies += 1
            continue
        vus.update(x for x in (f["id"], f.get("md5Checksum")) if x)
        g, part = places[p]
        g["parts"].setdefault(part, []).append(
            {"id": f["id"], "nom": td.nom_lisible(f["name"]), "type": "video" if genre == "video" else "photo", "taille": int(f.get("size") or 0),
             "md5": f.get("md5Checksum") or "",
             "duree": int((f.get("videoMediaMetadata") or {}).get("durationMillis") or 0) // 1000})
    pleins = [g for g in groupes.values() if g["parts"]]
    for g in pleins:
        g["parts"] = [{"nom": k, "medias": g["parts"][k]} for k in sorted(g["parts"], key=_naturel)]
        tout = [m for p in g["parts"] for m in p["medias"]]
        g["photos"], g["videos"] = sum(m["type"] == "photo" for m in tout), sum(m["type"] == "video" for m in tout)
    # les semaines sont dans le nom des dossiers : la plus récente en haut
    pleins.sort(key=lambda g: _naturel(g["nom"]))
    pleins.sort(key=lambda g: _naturel(g["ou"]), reverse=True)
    pleins.sort(key=lambda g: (not g["script"], g.pop("rang")))
    return {"groupes": pleins, "vides": sum(g["script"] and not g["parts"] for g in groupes.values()), "copies": copies, "autres": autres,
            "trouve": bool(tetes)}


def index(cle: str, force: bool = False) -> Dict[str, Any]:
    """Les dossiers pleins de la model, scripts d'abord. Une lecture à la fois."""
    if cle not in te.comptes():
        raise te.Refus("Pas de compte MyPuls relié à cette créatrice pour l'envoi du Drive.")
    demande = time.time()
    with _VERROUS.setdefault(cle, threading.Lock()):
        t, d = _CACHE.get(cle, (0, None))
        if d is None or (t < demande if force else time.time() - t > FRAIS_S):
            d = _parcourir(cle)
            _CACHE[cle] = (time.time(), d)
            try:
                # compter les personnes d'avance, photos d'abord (plus rapides)
                import personnes_photos
                personnes_photos.demander([x[:3] for x in sorted(a_compter(d), key=lambda x: x[3])])
            except Exception as e:                                # noqa: BLE001
                print(f"[scripts] personnes de {cle} : {type(e).__name__} {e}"[:200], flush=True)
    return {**d, "lu": int(_CACHE[cle][0])}


def a_compter(d: Dict[str, Any], groupe: str = "") -> List[tuple]:
    """Pour personnes_photos.py : (id, md5, lecture, vidéo ?), d'un dossier ou de tous."""
    import personnes_photos
    return [(m["id"], m.get("md5") or "", personnes_photos.lire_drive(m["id"], m["type"] == "video", m.get("duree") or 0), m["type"] == "video")
            for g in d["groupes"] if not groupe or g["id"] == groupe for p in g["parts"] for m in p["medias"]]


def personnes(cle: str, groupe: str) -> Dict[str, Any]:
    """Les personnes vues sur les médias d'un dossier (tous si `groupe` est
    vide) ; ceux qui attendent passent en tête de la file."""
    import personnes_photos
    l = a_compter(index(cle), groupe)
    personnes_photos.demander([x[:3] for x in l], devant=True)   # ce qui est déjà compté n'y va pas
    return {"p": personnes_photos.etats((x[0], x[1]) for x in l), "alerte": personnes_photos.ALERTE}


def _medias(cle: str) -> Dict[str, Dict[str, Any]]:
    return {m["id"]: m for g in index(cle)["groupes"] for p in g["parts"] for m in p["medias"]}


def vignette(cle: str, i: str) -> Path:
    # l'index dit ce qui est montrable : sans ça, l'adresse servirait n'importe
    # quel fichier du Drive de l'agence
    if i not in _medias(cle):
        raise te.Refus("Média inconnu.")
    import tenues_site
    return tenues_site.fichier(i, True)


def octets(i: str):
    """Le fichier entier, pour l'envoi. Une vidéo de script pèse des centaines
    de Mo : elle passe par le disque (effacée aussitôt), pas par la mémoire du
    bot, et n'est pas gardée comme les photos de Tenues."""
    r = td.gdrive_sync._session_thread().get(f"{td.API}/{i}", params={"alt": "media"}, timeout=120, stream=True)
    td.gdrive_sync._ok(r, "lecture d'un média")
    TMP.mkdir(parents=True, exist_ok=True)
    for vieux in TMP.iterdir():                 # reste d'une coupure ; un seul envoi à la fois
        vieux.unlink(missing_ok=True)
    annonce = int(r.headers.get("Content-Length") or 0)
    if shutil.disk_usage(TMP).free - annonce < LIBRE:
        r.close()
        raise te.Refus("Plus assez de place sur le serveur pour ce fichier.")
    f = TMP / f"{threading.get_ident()}-{int(time.time())}"
    try:
        with open(f, "wb") as s:
            for b in r.iter_content(1 << 20):
                s.write(b)
        taille = f.stat().st_size
        if not taille or (annonce and taille != annonce):
            raise te.Refus("Le Drive a coupé pendant la lecture du fichier.")
        with open(f, "rb") as s:
            if s.read(12)[4:8] == b"ftyp" and taille < 60 << 20:
                import tenues_site
                s.seek(0)
                b = s.read()
                lisible = tenues_site._lisible(b)
                if lisible is not b:            # une photo HEIC, rendue en JPEG
                    return lisible
            return mmap.mmap(s.fileno(), 0, access=mmap.ACCESS_READ)
    finally:
        r.close()
        f.unlink(missing_ok=True)


def _etapes(cle: str, photos: List[str]) -> List[List[str]]:
    """Ses médias coupés en étapes : un dossier « Etapa … » d'un script en fait
    une, dans l'ordre où il les a pris ; le reste va ensemble."""
    ou = {m["id"]: (g["id"], p["nom"]) if g["script"] else ("", "") for g in index(cle)["groupes"] for p in g["parts"] for m in p["medias"]}
    out: Dict[tuple, List[str]] = {}
    for i in dict.fromkeys(photos):
        out.setdefault(ou[i], []).append(i)
    return list(out.values())


def envoyer(cle: str, photos: Any, dossier: str, nouveau: str, mp, par: str = "", script: bool = False) -> Dict[str, Any]:
    connues = {i: m["nom"] for i, m in _medias(cle).items()}
    photos = [str(x) for x in photos] if isinstance(photos, list) else []
    if not photos:
        raise te.Refus("Choisis au moins un média.")
    if dossier:
        dos = next((x for x in te.dossiers(cle, mp) if x["id"] == str(dossier)), None)
        if not dos:
            raise te.Refus("Ce dossier n'est plus dans le vault. Recharge la page.")
        te.relire(cle, dos["id"], mp)
    else:
        # l'envoi serait refusé APRÈS la création du dossier, qui resterait vide
        te.verifier(cle, photos, connues)
        dos = te.creer_dossier(cle, nouveau, mp)
    te.deposer(cle, dos, photos, par, connues=connues, source=SOURCE,
               suite={"etapes": _etapes(cle, photos)} if script else None)
    return {"dossier": dos}


def demarrer(lire: Callable[[str], Any] = octets) -> None:
    te.LIRE[SOURCE] = lire
