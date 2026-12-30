# -*- coding: utf-8 -*-
"""personnes_photos.py — combien de personnes sur une photo ou une vidéo,
avant qu'elle parte dans le vault (OnlyFans / MYM, par MyPuls).

Propriétaire, 30/12/2026 : on ne met personne sur ces sites sans son
consentement. Une photo où l'on voit deux personnes ou plus porte
« ⚠️ 2 personnes : consentement requis » et n'est plus cochée par « ☑ Tout »,
à l'écran Tenues comme dans le Drive des Scripts. Il peut la recocher
lui-même : ce module avertit, il n'interdit rien.

CALCUL LOCAL, jamais un service extérieur : YOLOX-s, le détecteur d'objets du
« model zoo » d'OpenCV (licence Apache 2.0), lu par cv2.dnn, déjà installé
pour tenues_proches.py. Classe « person » de COCO, confiance 0,5. Le fichier
du modèle (35 Mo) n'est pas dans git : téléchargé une fois dans data/modeles/,
son empreinte SHA-256 vérifiée, sinon refusé. Essai du 30/12/2026 sur des
images publiques : 4 personnes sur « bus », 2 sur « zidane », 1 sur un
portrait, 0 sur une image unie ; ~35 ms par image sur un Mac.

Une vidéo : cinq images réparties sur sa durée (ffmpeg, qui ne lit du Drive
que les morceaux utiles), le maximum compte. Sans ffmpeg, la miniature seule,
et le résultat le dit (« i » : le nombre d'images vues).

LE RÉSULTAT est gardé par fichier dans data/personnes_photos.json, sous l'id
du Drive, avec son md5 : un fichier remplacé est recompté. Un fichier qu'on
n'arrive pas à lire n'est JAMAIS tenu pour « une personne » : l'écran le
montre « non analysée », avec la raison.
"""
from __future__ import annotations

import hashlib
import subprocess
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import safe_json

BOT_DIR = Path(__file__).resolve().parent
FICHIER = BOT_DIR / "data" / "personnes_photos.json"
MODELE = BOT_DIR / "data" / "modeles" / "object_detection_yolox_2022nov.onnx"
URL = "https://huggingface.co/opencv/object_detection_yolox/resolve/main/object_detection_yolox_2022nov.onnx"
SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
VERSION = 1
SEUIL = 0.5
#: À partir de là, l'écran avertit et « ☑ Tout » laisse la photo.
ALERTE = 2
TAILLE = 640
IMAGES_VIDEO = 5
ESSAIS_MAX = 3
#: Le site tourne dans le même processus : une pause entre deux fichiers.
PAUSE_S = 0.05

_VERROU = threading.RLock()
_RESEAU = threading.Lock()
_NET: Any = None
#: La raison pour laquelle le détecteur ne tourne pas (modèle absent, cv2…).
_PANNE = ""
#: id -> (md5, lire). `lire()` rend une liste d'images (chemins ou octets).
_FILE: "OrderedDict[str, Tuple[str, Callable[[], List[Any]]]]" = OrderedDict()
_REVEIL = threading.Event()
_FIL: Optional[threading.Thread] = None
_CACHE: Optional[Dict[str, Any]] = None
_SALE = 0
#: Le calcul ne tourne que là où tenues_drive tourne (le VPS) : sur une copie
#: du projet ou dans un test, il lirait le Drive et téléchargerait le modèle.
_ACTIF = False
ETEINT = "détecteur éteint sur cette copie du site"


# ------------------------------------------------------------ le détecteur --

def _telecharger() -> None:
    import requests
    MODELE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODELE.with_suffix(f".{threading.get_ident()}.tmp")
    h = hashlib.sha256()
    try:
        with requests.get(URL, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for b in r.iter_content(1 << 20):
                    h.update(b)
                    f.write(b)
        if h.hexdigest() != SHA256:
            raise RuntimeError("le modèle téléchargé n'a pas la bonne empreinte")
        tmp.replace(MODELE)
    finally:
        tmp.unlink(missing_ok=True)


def _reseau():
    """Le détecteur, chargé une fois. Lève une exception avec la raison."""
    global _NET
    with _RESEAU:
        if _NET is None:
            import cv2
            if not MODELE.is_file():
                print("[personnes] téléchargement du modèle YOLOX-s (35 Mo)", flush=True)
                _telecharger()
            h = hashlib.sha256(MODELE.read_bytes()).hexdigest()
            if h != SHA256:
                raise RuntimeError("le fichier du modèle n'a pas la bonne empreinte")
            _NET = cv2.dnn.readNet(str(MODELE))
        return _NET


def _grilles():
    import numpy as np
    g, s = [], []
    for pas in (8, 16, 32):
        n = TAILLE // pas
        yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        g.append(np.stack((xv, yv), 2).reshape(-1, 2))
        s.append(np.full((n * n, 1), pas))
    return np.concatenate(g).astype(np.float32), np.concatenate(s).astype(np.float32)


_G: Any = None


def _ouvrir(image: Any):
    import cv2
    import numpy as np
    if isinstance(image, (bytes, bytearray, memoryview)):
        im = cv2.imdecode(np.frombuffer(bytes(image), np.uint8), cv2.IMREAD_COLOR)
    elif isinstance(image, np.ndarray):
        im = image
    else:
        im = cv2.imread(str(image), cv2.IMREAD_COLOR)
    if im is None or not im.size:
        raise ValueError("image illisible")
    return im


def compter_image(image: Any) -> Tuple[int, List[float]]:
    """(personnes vues, leurs confiances). `image` : chemin, octets ou tableau BGR."""
    global _G
    import cv2
    import numpy as np
    im = _ouvrir(image)
    if _G is None:
        _G = _grilles()
    h, w = im.shape[:2]
    r = min(TAILLE / h, TAILLE / w)
    toile = np.full((TAILLE, TAILLE, 3), 114, np.uint8)       # la marge grise du modèle
    toile[:int(h * r), :int(w * r)] = cv2.resize(im, (max(1, int(w * r)), max(1, int(h * r))))
    net = _reseau()
    with _RESEAU:                                               # un réseau, une image à la fois
        net.setInput(cv2.dnn.blobFromImage(toile.astype(np.float32)))
        o = net.forward()[0]
    xy = (o[:, :2] + _G[0]) * _G[1]
    wh = np.exp(np.clip(o[:, 2:4], -10, 10)) * _G[1]
    score = o[:, 4] * o[:, 5]                                   # objet × classe 0, « person »
    k = score > SEUIL
    if not k.any():
        return 0, []
    boites = np.concatenate([xy[k] - wh[k] / 2, wh[k]], 1)
    garde = np.array(cv2.dnn.NMSBoxes(boites.tolist(), score[k].tolist(), SEUIL, 0.45), int).ravel()
    return len(garde), sorted((round(float(x), 2) for x in score[k][garde]), reverse=True)


def compter(images: Iterable[Any]) -> Dict[str, Any]:
    """Le maximum sur plusieurs images (celles d'une vidéo)."""
    n, s, vues = 0, [], 0
    for im in images:
        a, b = compter_image(im)
        vues += 1
        if a > n:
            n, s = a, b
    if not vues:
        raise ValueError("aucune image lue")
    return {"n": n, "s": s, "i": vues}


def images_video(source: str, duree_s: float, entetes: str = "", nombre: int = IMAGES_VIDEO) -> List[bytes]:
    """`nombre` images réparties sur la vidéo, en JPEG. `source` : un chemin ou
    une adresse (ffmpeg n'en lit que les morceaux nécessaires)."""
    out = []
    pas = [duree_s * (k + 0.5) / nombre for k in range(nombre)] if duree_s > 0 else [0]
    for t in pas:
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error"] + (["-headers", entetes] if entetes else []) + \
              ["-ss", f"{t:.2f}", "-i", source, "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        if r.returncode == 0 and r.stdout:
            out.append(r.stdout)
    return out


# --------------------------------------------------------------- le cache --

def _lire_cache() -> Dict[str, Any]:
    global _CACHE
    if _CACHE is None:
        d = safe_json.load(FICHIER, default={}) or {}
        _CACHE = d if isinstance(d, dict) else {}
    return _CACHE


def _ecrire(force: bool = False) -> None:
    global _SALE
    if _SALE and (force or _SALE >= 10):
        if not safe_json.write(FICHIER, _lire_cache()):
            print("[personnes] résultats impossibles à écrire", flush=True)
        _SALE = 0


def _connu(i: str, md5: str = "") -> Any:
    """Le résultat gardé : un nombre, la raison d'un échec définitif, ou None."""
    with _VERROU:
        e = _lire_cache().get(i)
        if e and e.get("v") == VERSION and (not md5 or not e.get("md5") or e.get("md5") == md5):
            if "n" in e:
                return e["n"]
            if e.get("essais", 0) >= ESSAIS_MAX:
                return e.get("raison") or "illisible"
        return None


def valeur(i: str, md5: str = "") -> Any:
    """Ce que l'écran affiche : un nombre (personnes vues), None (pas encore
    analysée) ou un texte (non analysée, et pourquoi)."""
    with _VERROU:
        v = _connu(i, md5)
        if v is not None:
            return v
        if i in _FILE and (_PANNE or not _ACTIF):
            return _PANNE or ETEINT
        return None


def etats(fichiers: Iterable[Tuple[str, str]]) -> Dict[str, Any]:
    return {i: valeur(i, m) for i, m in fichiers}


def demander(fichiers: Iterable[Tuple[str, str, Callable[[], List[Any]]]], devant: bool = False) -> int:
    """Met dans la file ce qui n'est pas encore compté. `devant` : la page
    ouverte passe avant le reste. Rend le nombre de fichiers en attente."""
    neufs, fichiers = 0, list(fichiers)
    with _VERROU:
        # devant : posés un à un en tête, donc à l'envers pour garder leur ordre
        for i, md5, lire in (fichiers[::-1] if devant else fichiers):
            if _connu(i, md5) is not None:
                _FILE.pop(i, None)
                continue
            if i in _FILE and not devant:
                continue
            _FILE[i] = (md5, lire)
            if devant:
                _FILE.move_to_end(i, last=False)
            neufs += 1
        n = len(_FILE)
        _lancer()
    if neufs:
        _REVEIL.set()
    return n


def _lancer() -> None:
    global _FIL
    with _VERROU:
        if _ACTIF and _FILE and (_FIL is None or not _FIL.is_alive()):
            _FIL = threading.Thread(target=_boucle, name="personnes-photos", daemon=True)
            _FIL.start()


def demarrer() -> None:
    """Appelé par tenues_drive.demarrer(), sur la machine qui range les photos."""
    global _ACTIF
    _ACTIF = True
    _lancer()


def traiter_un() -> bool:
    """Compte le premier fichier de la file. Rend False quand elle est vide."""
    global _PANNE, _SALE
    with _VERROU:
        if not _FILE:
            _ecrire(force=True)
            return False
        i, (md5, lire) = next(iter(_FILE.items()))
        if _connu(i, md5) is not None:          # compté entre-temps
            _FILE.pop(i, None)
            return True
    try:
        _reseau()
        _PANNE = ""
    except Exception as e:                                        # noqa: BLE001
        # le détecteur, pas la photo : rien n'est noté contre elle
        raison = f"détecteur indisponible ({type(e).__name__})"
        if raison != _PANNE:
            print(f"[personnes] {raison} : {e}"[:240], flush=True)
        _PANNE = raison
        return False
    try:
        r = {"v": VERSION, "md5": md5, **compter(lire()), "quand": int(time.time())}
    except Exception as e:                                        # noqa: BLE001
        with _VERROU:
            vieux = _lire_cache().get(i) or {}
            essais = (vieux.get("essais", 0) if vieux.get("md5") == md5 and "n" not in vieux else 0) + 1
            r = {"v": VERSION, "md5": md5, "essais": essais, "raison": f"illisible ({type(e).__name__})"}
        print(f"[personnes] {i} : {type(e).__name__} {e}"[:200], flush=True)
    with _VERROU:
        _lire_cache()[i] = r
        _SALE += 1
        _FILE.pop(i, None)
        if "n" not in r and r["essais"] < ESSAIS_MAX:
            _FILE[i] = (md5, lire)                                # repris après les autres
        _ecrire()
    return True


def _boucle() -> None:
    while True:
        try:
            if traiter_un():
                time.sleep(PAUSE_S)
                continue
        except Exception as e:                                    # noqa: BLE001
            print(f"[personnes] {type(e).__name__} {e}"[:200], flush=True)
        # file vide, ou détecteur en panne : on attend une demande (ou 10 min)
        _REVEIL.wait(600 if not _PANNE else 300)
        _REVEIL.clear()


# ------------------------------------------------------ lire sur le Drive --

def lire_drive(i: str, video: bool = False, duree_s: float = 0) -> Callable[[], List[Any]]:
    """Comment lire un fichier du Drive : sa vignette (celle que l'écran montre,
    déjà gardée par tenues_site.fichier), et pour une vidéo cinq images."""
    def lire() -> List[Any]:
        if video:
            try:
                l = _images_drive(i, duree_s)
                if l:
                    return l
            except Exception as e:                                # noqa: BLE001
                print(f"[personnes] vidéo {i} par ffmpeg : {type(e).__name__} {e}"[:200], flush=True)
        import tenues_site
        return [tenues_site.fichier(i, True)]
    return lire


def _images_drive(i: str, duree_s: float) -> List[bytes]:
    import shutil
    if not shutil.which("ffmpeg"):
        return []
    import gdrive_sync
    from google.auth.transport.requests import Request
    sess = gdrive_sync._session_thread()
    if duree_s <= 0:                    # Tenues ne garde pas la durée de ses vidéos
        r = sess.get(f"https://www.googleapis.com/drive/v3/files/{i}", params={"fields": "videoMediaMetadata(durationMillis)"}, timeout=60)
        gdrive_sync._ok(r, "durée d'une vidéo")
        duree_s = int((r.json().get("videoMediaMetadata") or {}).get("durationMillis") or 0) / 1000
    c = sess.credentials
    if not c.valid:
        c.refresh(Request())
    return images_video(f"https://www.googleapis.com/drive/v3/files/{i}?alt=media",
                        duree_s, f"Authorization: Bearer {c.token}\r\n")
