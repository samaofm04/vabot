# -*- coding: utf-8 -*-
"""fast_lien.py — un lien Instagram posé dans « id-fast-lien » reçoit sa vidéo.

POURQUOI
    Propriétaire, 18/12/2026 : « quand je mets un lien, automatiquement tu me
    mets la vidéo, et tu me remets le lien avec la vidéo. Comme ça je peux
    toujours avoir la trace de la vidéo avec le lien. » Discord n'affiche rien
    de lisible pour un lien Instagram, et un reel supprimé emporte sa vidéo :
    le bot poste donc le lien ET le fichier, qui se lit dans Discord et reste
    même si le reel disparaît. « Je drop le lien et il est remplacé par la
    vidéo avec le bon lien » : le message d'origine est supprimé une fois la
    vidéo postée (la règle est dans cogs/fastlien.py).

CE QUI COÛTE
    Une requête HikerAPI par publication (/v1/media/by/code, ~0,001 $).
    Gratuit : un fichier déjà sur le disque (bangers, veille, téléchargeur),
    les octets (CDN), et un lien « /share/… », qu'Instagram résout par une
    simple redirection.

RÉSERVE À PART
    data/fast_lien_hiker.json, 100 requêtes par jour (~0,10 $ au plus). Pas
    celle du téléchargeur : le jour de la mise en service, les VA en avaient
    déjà pris 264 sur 300 à 14 h — un lien posé le soir aurait attendu le
    lendemain parce que d'autres avaient téléchargé des comptes.

CE MODULE NE PARLE PAS À DISCORD
    Il lit un texte, résout, télécharge, allège et tient le registre : tout se
    teste sans bot. L'envoi dans le salon est dans cogs/fastlien.py.
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, urljoin, urlparse

import safe_json

_ICI = Path(__file__).resolve().parent
DATA_DIR = _ICI / "data"
REGISTRE = DATA_DIR / "fast_lien.json"
BUDGET_FILE = DATA_DIR / "fast_lien_hiker.json"
#: Requêtes HikerAPI par jour (UTC). Modifiable sans code : clé « plafond »
#: du fichier, comme pour le téléchargeur.
PLAFOND_JOUR = 100
#: Les vidéos allégées, le temps de l'envoi (effacées ensuite).
ALLEGES = DATA_DIR / "telechargement" / "fast_lien"

#: Les salons suivis, par leur nom sans décor (welcome.nom_sans_decor).
SALONS = ("id-fast-lien",)

#: Borne basse du rattrapage. D'abord posée à la mise en service (18/12,
#: 13:30 UTC) pour ne pas déverser d'office 43 remplacements que personne
#: n'avait demandés ; le propriétaire a dit le jour même « reprendre les
#: anciens » : elle est donc avant le premier lien du salon (12/12).
DEPUIS = datetime(2026, 12, 1, tzinfo=timezone.utc)

#: Au-delà, les liens d'un même message sont comptés et dits, pas traités :
#: un message de 40 liens viderait la réserve du jour.
MAX_LIENS = 5
#: Essais avant de répondre « vidéo introuvable » (un par passage de boucle).
MAX_ESSAIS = 3
#: Messages gardés au registre : le rattrapage ne relit que les 100 derniers.
MAX_REGISTRE = 3000

_URL = re.compile(r"https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/[^\s<>|\"']*",
                  re.I)
_MEDIA = ("reel", "reels", "p", "tv")
_CODE = re.compile(r"^[A-Za-z0-9_-]{5,}$")
_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
       "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 "
       "Safari/604.1")


# ───────────────────────────────────────────────────────────── liens ──

def _media(url: str) -> Tuple[str, str]:
    """(mot-clé, shortcode) si l'adresse est celle d'une publication, sinon
    ("", "")."""
    segs = [s for s in urlparse(url).path.split("/") if s]
    # « /pseudo/reel/CODE/ » existe aussi : le mot-clé n'est pas toujours premier
    for i, s in enumerate(segs[:-1]):
        if s.lower() in _MEDIA and i <= 1 and (i == 0 or segs[0].lower() != "share"):
            code = segs[i + 1]
            # « /reels/audio/123 » n'est pas une publication
            if _CODE.match(code) and code.lower() != "audio":
                return s.lower(), code
    return "", ""


def lien_propre(mot: str, code: str) -> str:
    """L'adresse d'une publication sans ce que le partage y colle (« ?igsh= »,
    « ?hvrq= »…) : c'est elle qui est reposée avec la vidéo."""
    return f"https://www.instagram.com/{'reel' if mot in ('reel', 'reels') else 'p'}/{code}/"


def classer(url: str) -> dict:
    """{url, genre: media|share|autre, code, propre} pour UNE adresse."""
    segs = [s.lower() for s in urlparse(url).path.split("/") if s]
    mot, code = _media(url)
    if code:
        return {"url": url, "genre": "media", "code": code,
                "propre": lien_propre(mot, code)}
    if segs and segs[0] == "share" and len(segs) >= 2:
        return {"url": url, "genre": "share", "code": "", "propre": ""}
    # profil, story, audio… : pas de vidéo à joindre
    return {"url": url, "genre": "autre", "code": "", "propre": ""}


def _nettoyer(brut: str) -> str:
    return brut.rstrip(").,;!]*_~>")


def liens(texte: str) -> List[dict]:
    """Les adresses Instagram d'un message, dans l'ordre, sans doublon."""
    vus, out = set(), []
    for brut in _URL.findall(texte or ""):
        url = _nettoyer(brut)
        c = classer(url)
        cle = c["code"] or url
        if cle in vus:
            continue
        vus.add(cle)
        out.append(c)
    return out


def pur(texte: str) -> bool:
    """Vrai si le message n'est QUE des liens de publication (ou /share/).

    Seul un tel message peut être remplacé par celui du bot : supprimer un
    message qui porte aussi une phrase, ou un lien de profil que le bot ne
    reprend pas, ferait perdre ce que son auteur a écrit.
    """
    tous = liens(texte)
    if not tous or len(tous) > MAX_LIENS:
        return False
    if any(l["genre"] == "autre" for l in tous):
        return False
    return not _URL.sub("", texte or "").strip()


def resoudre_share(url: str, timeout: int = 20) -> Tuple[str, str, str]:
    """(shortcode, lien propre, erreur) d'un lien « instagram.com/share/… ».

    Instagram répond par une redirection vers /reel/<code>/ : aucune requête
    payante. ("", "", "") = le lien mène ailleurs qu'à une publication (un
    profil partagé) ; une erreur = panne, à retenter.
    """
    import requests
    suivant = url
    for _ in range(4):
        try:
            r = requests.get(suivant, allow_redirects=False, timeout=timeout,
                             headers={"User-Agent": _UA})
        except Exception as e:                                # noqa: BLE001
            return "", "", f"{type(e).__name__}: {str(e)[:100]}"
        if r.status_code not in (301, 302, 303, 307, 308):
            if r.status_code == 200:
                # page servie sans redirection : rien à en tirer sans la lire
                return "", "", ""
            return "", "", f"HTTP {r.status_code}"
        cible = urljoin(suivant, r.headers.get("location") or "")
        # Depuis une IP de serveur, Instagram renvoie parfois à la page de
        # connexion : la vraie destination est dans « next ».
        if "/accounts/login" in cible:
            nxt = (parse_qs(urlparse(cible).query).get("next") or [""])[0]
            cible = urljoin("https://www.instagram.com/", nxt) if nxt else cible
        mot, code = _media(cible)
        if code:
            return code, lien_propre(mot, code), ""
        if "/accounts/login" in cible:
            return "", "", "Instagram demande une connexion"
        if urlparse(cible).path.strip("/").lower().startswith("share"):
            suivant = cible
            continue
        return "", "", ""
    return "", "", "trop de redirections"


# ────────────────────────────────────────────────────────── fichiers ──

_VERROU_BUDGET = threading.Lock()


def budget() -> dict:
    """{jour, utilise, plafond, restant} de la réserve de ce salon."""
    d = safe_json.load(BUDGET_FILE, default={})
    d = d if isinstance(d, dict) else {}
    try:
        plafond = int(d.get("plafond") or PLAFOND_JOUR)
    except (TypeError, ValueError):
        plafond = PLAFOND_JOUR
    jour = time.strftime("%Y-%m-%d", time.gmtime())
    utilise = int(d.get("utilise") or 0) if d.get("jour") == jour else 0
    return {"jour": jour, "utilise": utilise, "plafond": plafond,
            "restant": max(0, plafond - utilise)}


def _consommer() -> bool:
    """Réserve UNE requête avant l'appel ; faux si la réserve est vide.

    Fermé si le compteur ne s'écrit pas : même règle que
    hiker_medias._consommer, un garde-fou qui s'autorise tout seul quand ça
    va mal n'en est pas un.
    """
    with _VERROU_BUDGET:
        e = budget()
        if e["restant"] < 1:
            return False
        brut = safe_json.load(BUDGET_FILE, default={})
        neuf = {"jour": e["jour"], "utilise": e["utilise"] + 1}
        if isinstance(brut, dict) and brut.get("plafond"):
            neuf["plafond"] = brut["plafond"]
        if not safe_json.write(BUDGET_FILE, neuf):
            print("[fast-lien] compteur HikerAPI non écrit, appel refusé", flush=True)
            return False
        return True


def publication(code: str, compteur=None) -> Tuple[Optional[dict], str]:
    """(publication normalisée, erreur) par son shortcode : 1 requête.

    On n'a ni le pseudo ni un listing, seulement l'adresse. Lève
    hiker_medias.ReserveEpuisee / SoldeEpuise : ni l'une ni l'autre n'est un
    défaut du lien.
    """
    import hiker_medias as hm
    import hiker_reels as hk
    jeton = hk.get_token()
    if not jeton:
        return None, "jeton HikerAPI absent (à renseigner sur le site)"
    if not _consommer():
        b = budget()
        raise hm.ReserveEpuisee(
            f"réserve HikerAPI de ce salon atteinte pour aujourd'hui "
            f"({b['utilise']}/{b['plafond']} vidéos), la suite part demain")
    if compteur is not None:
        compteur.requetes += 1
    data, err = hk._appel("/v1/media/by/code", jeton, 45, code=code)
    if err:
        if err.startswith("HTTP 402"):
            raise hm.SoldeEpuise("solde HikerAPI épuisé — il faut recharger le "
                                 "compte HikerAPI (hikerapi.com)")
        return None, err
    post = hm.normaliser(data if isinstance(data, dict) else {})
    return post, ("" if post else "réponse HikerAPI illisible")


def fichiers(code: str, compteur=None) -> Tuple[List[Path], str]:
    """(fichiers sur le disque, erreur) pour une publication.

    Lève hiker_medias.ReserveEpuisee / SoldeEpuise : ces deux-là ne sont pas
    un défaut du lien, l'appelant ne doit pas les compter comme un essai.
    """
    import hiker_medias as hm
    deja = hm.fichier_existant(code, 1, 1, "video")
    if deja is not None:
        if compteur is not None:
            compteur.reutilises += 1
        return [deja], ""
    post, err = publication(code, compteur)
    if post is None:
        return [], err or "publication introuvable"
    res = hm.preparer_post(post, compteur)
    chemins = [r["chemin"] for r in res if r.get("chemin")]
    if not chemins:
        return [], next((r["erreur"] for r in res if r.get("erreur")),
                        "aucun fichier")
    return chemins, ""


def _duree(src: Path) -> float:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(src)],
            capture_output=True, text=True, timeout=30).stdout
        return float(out.strip() or 0)
    except Exception:                                         # noqa: BLE001
        return 0.0


def alleger(src: Path, plafond: int, timeout: int = 300) -> Optional[Path]:
    """Une copie de la vidéo sous `plafond` octets, ou None.

    Un serveur sans boost refuse plus de 10 Mio par fichier, et un reel d'une
    minute en pèse souvent 15 à 25 : sans ça, les plus longs n'auraient laissé
    que le lien, soit exactement la trace qu'on voulait éviter de perdre.
    Même image, débit réduit, 720 de large au plus.
    """
    src = Path(src)
    duree = _duree(src)
    if duree <= 0:
        return None
    total_k = plafond * 8 * 0.92 / duree / 1000
    video_k = int(total_k - 64)
    if video_k < 250:
        # en dessous l'image n'est plus qu'une bouillie : autant le dire
        return None
    ALLEGES.mkdir(parents=True, exist_ok=True)
    dest = ALLEGES / f"{src.stem}_leger.mp4"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
           "-i", str(src),
           "-vf", "scale='min(720,iw)':-2",
           "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
           "-b:v", f"{video_k}k", "-maxrate", f"{video_k}k",
           "-bufsize", f"{video_k * 2}k",
           "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(dest)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:                                    # noqa: BLE001
        print(f"[fast-lien] allègement de {src.name} : {type(e).__name__}", flush=True)
        dest.unlink(missing_ok=True)
        return None
    if r.returncode != 0 or not dest.is_file() or dest.stat().st_size > plafond:
        print(f"[fast-lien] allègement de {src.name} raté "
              f"(code {r.returncode}) : {(r.stderr or '')[-200:]}", flush=True)
        dest.unlink(missing_ok=True)
        return None
    return dest


# ────────────────────────────────────────────────────────── registre ──

def charger() -> dict:
    d = safe_json.load(REGISTRE, default={})
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("messages"), dict):
        d["messages"] = {}
    return d


def fiche(mid) -> dict:
    e = charger()["messages"].get(str(mid))
    return e if isinstance(e, dict) else {}


def noter(mid, **champs) -> bool:
    """Met à jour la fiche d'un message ; faux si le registre ne s'écrit pas."""
    d = charger()
    e = d["messages"].get(str(mid))
    e = e if isinstance(e, dict) else {}
    e.update(champs)
    e["le"] = int(time.time())
    d["messages"][str(mid)] = e
    if len(d["messages"]) > MAX_REGISTRE:
        # les identifiants Discord croissent avec le temps : les plus petits
        # sont les plus vieux, hors de portée du rattrapage
        for vieux in sorted(d["messages"], key=int)[:-MAX_REGISTRE]:
            d["messages"].pop(vieux, None)
    ok = bool(safe_json.write(REGISTRE, d))
    if not ok:
        print("[fast-lien] registre non écrit (data/fast_lien.json)", flush=True)
    return ok
