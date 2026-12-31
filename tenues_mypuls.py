# -*- coding: utf-8 -*-
"""tenues_mypuls.py — déposer un fichier dans un dossier de la médiathèque
MyPuls d'une créatrice MYM. Le transport de tenues_envoi.py.

C'est le chemin de la page « Envoyer dans le cloud » de MyPuls
(/upload/cloud?creator=<compte>), relevé le 22/12/2026 : un ticket, le fichier
par morceaux, la fin de l'envoi, puis le traitement chez MYM.

LE BON COMPTE, OU RIEN. Chaque appel porte la clé de la créatrice, et son
numéro quand il écrit ; la page doit répondre PAGE_CREATOR_ID = le compte demandé,
sinon rien ne part. Le compte ACTIF de MyPuls n'est ni lu ni changé : les
relevés du site s'en servent en même temps.

Il ne sait que lister, créer un dossier et déposer. Rien pour publier, écrire à
un fan, déplacer ou supprimer.
"""
from __future__ import annotations

import mimetypes
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

from tenues_envoi import Incertain, Perdu, Refus

BASE = "https://mypuls.app"
_CLE = r"[1-9A-HJ-NP-Za-km-z]{12}"
MORCEAU_MAX = 8 * 1024 * 1024
ESSAIS = 3
CLE_S = 3600
#: Entre deux « Actualiser » d'un même dossier.
ACTUALISER_S = 20


def micro_zoom(nom: str, octets: bytes) -> bytes:
    """Photo zoomée de moins de 1 %, sans ses métadonnées. OnlyFans reconnaît
    une photo déjà envoyée et la range à sa date d'origine, tout en bas : le
    30/12/2026, SCRIPT DEBERES de Lexie s'est rempli dans le désordre ainsi.
    Le zoom change un peu à chaque envoi : un renvoi reste un nouveau fichier.
    Les vidéos partent telles quelles."""
    import io
    import random
    if str(mimetypes.guess_type(nom)[0] or "").startswith("video/"):
        return _zoom_video(nom, octets) if zoom_video_actif() else octets
    if not str(mimetypes.guess_type(nom)[0] or "").startswith("image/"):
        return octets
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(octets))
        fmt = (im.format or "").upper()
        if fmt not in ("JPEG", "PNG", "WEBP"):
            return octets
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA", "L"):
            im = im.convert("RGBA" if "A" in im.mode or im.mode == "P" else "RGB")
        l, h = im.size
        z = random.uniform(0.004, 0.009)
        dx, dy = max(1, round(l * z / 2)), max(1, round(h * z / 2))
        im = im.crop((dx, dy, l - dx, h - dy)).resize((l, h), Image.LANCZOS)
        # deux zooms tirés peuvent tomber sur le même nombre de pixels : un
        # carré de 8 points au hasard, éclairci de quelques nuances (assez pour
        # passer la compression JPEG, trop peu pour se voir), rend chaque
        # envoi unique
        x, y = random.randrange(max(1, l - 8)), random.randrange(max(1, h - 8))
        bandes = list(im.crop((x, y, x + 8, y + 8)).split())
        for i in range(3 if im.mode == "RGBA" else len(bandes)):     # jamais la transparence
            bandes[i] = bandes[i].point(lambda v: min(255, v + 4) if v < 128 else v - 4)
        carre = Image.merge(im.mode, bandes)
        im.paste(carre, (x, y))
        if fmt == "JPEG" and im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        b = io.BytesIO()
        im.save(b, fmt, **({"quality": 95, "subsampling": 0} if fmt == "JPEG" else {"quality": 95} if fmt == "WEBP" else {}))
        return b.getvalue()
    except Exception as x:                                        # noqa: BLE001
        print(f"[tenues] micro-zoom de {nom} impossible, envoi tel quel : {type(x).__name__} {x}", flush=True)
        return octets


#: Propriétaire, 30/12/2026 : « ce zoom, de base, il soit désactivé et c'est à
#: moi de l'activer ». Relu à chaque vidéo : le changer ne redémarre rien.
ZOOM_VIDEO = Path(__file__).resolve().parent / "data" / "tenues_zoom.json"


def zoom_video_actif() -> bool:
    import safe_json
    return bool((safe_json.load(ZOOM_VIDEO, default={}) or {}).get("video"))


def regler_zoom_video(actif: bool) -> bool:
    import safe_json
    safe_json.write(ZOOM_VIDEO, {"video": bool(actif)})
    return bool(actif)


def _zoom_video(nom: str, octets: bytes) -> bytes:
    """Même micro-zoom pour une vidéo, réencodée par ffmpeg. Le codec, la
    profondeur et les repères de couleur de l'original sont gardés : une vidéo
    HDR d'iPhone réencodée en simple H.264 ressortait délavée. Un échec arrête
    l'envoi : l'original partirait comme un doublon, rangé tout en bas."""
    import json
    import os
    import random
    import subprocess
    import tempfile
    ext = os.path.splitext(nom)[1].lower() or ".mp4"
    with tempfile.TemporaryDirectory(prefix="zoom-") as d:
        src, dst = os.path.join(d, "src" + ext), os.path.join(d, "dst" + ext)
        with open(src, "wb") as f:
            f.write(octets)
        try:
            v = json.loads(subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",   # avec la rotation
                 "-of", "json", src], capture_output=True, timeout=60, check=True).stdout)["streams"][0]
            l, h = int(v["width"]), int(v["height"])
            # une vidéo filmée debout sur iPhone est stockée couchée (3840×2160)
            # avec « tourner de 90° » ; ffmpeg la tourne avant le filtre : la
            # remettre en 3840×2160 l'écrasait (DEPORTE et DEBERES de Lexie, 30/12/2026)
            rot = 0
            for sd in v.get("side_data_list") or []:
                if sd.get("rotation") is not None:
                    rot = int(float(sd["rotation"]))
            rot = rot or int(float((v.get("tags") or {}).get("rotate") or 0))
            if abs(rot) % 180 == 90:
                l, h = h, l
            z = random.uniform(0.004, 0.009)
            # un grain d'une nuance, tiré au hasard : deux envois ne font jamais
            # le même fichier, même quand le zoom tombe sur les mêmes pixels
            filtre = (f"crop=iw*{1 - z:.5f}:ih*{1 - z:.5f},scale={l - l % 2}:{h - h % 2}:flags=lanczos,"
                      f"noise=alls=1:allf=t:all_seed={random.randrange(1, 2**31)}")
            hevc = v.get("codec_name") == "hevc"
            # « zoom rapide » (propriétaire, 30/12/2026) : en « fast » sur 2 cœurs,
            # 22 s de vidéo 4K HDR à 60 i/s prenaient plus de 13 minutes ;
            # « ultrafast » sur tous les cœurs, un peu plus gros, même rendu à l'œil
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a?",
                   "-map_metadata", "-1", "-map_chapters", "-1", "-vf", filtre,
                   "-c:v", "libx265" if hevc else "libx264", "-preset", "ultrafast",
                   "-crf", "20" if hevc else "18", "-c:a", "copy", "-movflags", "+faststart"]
            if hevc:
                cmd += ["-tag:v", "hvc1", "-x265-params", "log-level=error"]
            if v.get("pix_fmt"):
                cmd += ["-pix_fmt", v["pix_fmt"]]
            for cle, opt in (("color_primaries", "-color_primaries"), ("color_transfer", "-color_trc"), ("color_space", "-colorspace")):
                if v.get(cle) and v[cle] != "unknown":
                    cmd += [opt, v[cle]]
            subprocess.run(cmd + [dst], capture_output=True, timeout=1800, check=True)
            with open(dst, "rb") as f:
                sortie = f.read()
        except subprocess.CalledProcessError as x:
            raise Refus(f"Micro-zoom de la vidéo « {nom} » impossible ({(x.stderr or b'').decode(errors='replace')[-200:].strip()}) : rien n'est parti.")
        except Exception as x:                                    # noqa: BLE001
            raise Refus(f"Micro-zoom de la vidéo « {nom} » impossible ({type(x).__name__}) : rien n'est parti.")
    if not sortie:
        raise Refus(f"Micro-zoom de la vidéo « {nom} » vide : rien n'est parti.")
    return sortie


def raison_plateforme(err: str) -> str:
    """Le refus dit tel quel. Avant le 30/12/2026, l'écran coupait la réponse
    d'OnlyFans à 120 signes, juste avant son message : « Daily limit exceeded »
    (la limite du jour, atteinte après ~300 fichiers de Lexie) passait pour un
    fichier trop lourd, et 012 puis 013 de DEPORTE ont été refaits pour rien."""
    import re as _re
    if "daily limit" in err.lower():
        return ("Limite du jour d'OnlyFans atteinte (« Daily limit exceeded ») : ce fichier n'est pas parti, "
                "et plus rien ne passera aujourd'hui pour cette model. Reprends demain : la suite partira dans l'ordre.")
    m = _re.search(r'message(?:\\u0022|\\?")\s*:\s*(?:\\u0022|\\?")(.+?)(?:\\u0022|\\?")', err)
    return f"La plateforme a refusé le fichier : « {m.group(1)[:160]} »." if m else f"La plateforme a refusé le fichier ({err[:200]})."


class MyPuls:
    def __init__(self, session: Callable[[], Any], code_demande: Callable[[], None] = lambda: None,
                 collections: Optional[Callable[[int], List[Dict[str, Any]]]] = None,
                 est_of: Callable[[int], bool] = lambda compte: False):
        self._session, self._code_demande, self._collections, self._est_of = session, code_demande, collections, est_of
        self._internes: Dict[tuple, str] = {}
        self._cles: Dict[int, tuple] = {}
        self._suivis: Dict[str, tuple] = {}     # dépôts de ce processus : (adresse, jeton)
        self._actualise: Dict[str, float] = {}

    # --- appels

    def _appel(self, methode: str, url: str, s=None, essais: int = ESSAIS, **k):
        """Un appel, repris sur une panne passagère. Ne sert qu'à ce qui peut
        être répété sans créer de double."""
        s = s or self._session()
        if s is None:
            raise Refus("Le site n'a plus de cookie MyPuls.")
        k.setdefault("timeout", 60)
        for n in range(1, essais + 1):
            try:
                r = s.request(methode, url, **k)
            except Exception as e:                                # noqa: BLE001
                if n == essais:
                    raise Refus(f"MyPuls ne répond pas ({type(e).__name__}).")
            else:
                if "/securite/verifier" in str(r.url) or (r.status_code in (401, 403) and "step_up_required" in r.text[:2000]):
                    self._code_demande()
                    raise Refus("MyPuls redemande son code par e-mail.")
                if r.status_code not in (408, 425, 429) and r.status_code < 500 or n == essais:
                    return r
            time.sleep(2 * n)

    @staticmethod
    def _json(r, quoi: str) -> Dict[str, Any]:
        try:
            j = r.json()
        except ValueError:
            j = None
        if r.status_code >= 300 or not isinstance(j, dict) or j.get("ok") is False:
            dit = str((j or {}).get("message") or (j or {}).get("error") or "") if isinstance(j, dict) else ""
            raise Refus(f"{quoi} : MyPuls a répondu {r.status_code}" + (f" « {dit[:120]} »." if dit else "."))
        return j

    def _cle(self, compte: int) -> str:
        """La clé de la créatrice dans les adresses, lue sur SA page d'envoi."""
        cle, t = self._cles.get(compte, ("", 0))
        if cle and time.time() - t < CLE_S:
            return cle
        page = self._appel("GET", f"{BASE}/upload/cloud?creator={int(compte)}").text
        num = re.search(r"PAGE_CREATOR_ID\s*=\s*(\d+)\s*;", page)
        cles = set(re.findall(r"""ROUTE_[A-Z_]+\s*=\s*['"]/c/(%s)/""" % _CLE, page))
        if not num or int(num.group(1)) != int(compte) or len(cles) != 1:
            raise Refus("MyPuls n'a pas ouvert la page d'envoi de ce compte : rien n'est parti.")
        self._cles[compte] = (cles.pop(), time.time())
        return self._cles[compte][0]

    def _api(self, compte: int, suite: str) -> str:
        return f"{BASE}/c/{self._cle(compte)}/{suite}"

    # --- dossiers

    def dossiers(self, compte: int) -> List[Dict[str, Any]]:
        j = self._json(self._appel("GET", self._api(compte, f"upload/uploader/collections?creator={int(compte)}"),
                                   headers={"X-Requested-With": "XMLHttpRequest"}), "Liste des dossiers")
        return [{"id": str(x["id"]), "nom": str(x.get("name") or x["id"])} for x in j.get("items") or []]

    def creer(self, compte: int, nom: str) -> str:
        avant = {x["id"] for x in self.dossiers(compte)}
        # une seule fois : répété, l'appel ferait deux dossiers du même nom
        self._json(self._appel("POST", self._api(compte, "upload/uploader/collections/create"), essais=1,
                               headers={"X-Requested-With": "XMLHttpRequest"},
                               data={"name": nom, "creator": str(int(compte))}), "Création du dossier")
        for _ in range(20):
            for x in self.dossiers(compte):
                if x["id"] not in avant and x["nom"].strip().lower() == nom.strip().lower():
                    return x["id"]
            time.sleep(1.5)
        raise Refus("Le dossier est créé, mais MyPuls ne le montre pas encore. Recharge dans une minute.")

    def _interne(self, compte: int, dossier: str) -> str:
        """Le numéro MyPuls du dossier, celui que lisent /api/collections/medias
        et « Actualiser ». Sur MYM, c'est celui de l'envoi. Sur OnlyFans, l'envoi
        donne le numéro de la liste du vault OnlyFans (30970745) et MyPuls range
        la même liste sous le sien (8872) : lu avec le premier, le dossier
        répondait 404 et l'envoi s'arrêtait au premier fichier (Lexie, 30/12/2026).
        Retrouvé par le nom, seulement s'il est unique : jamais deviné."""
        if self._collections is None:
            return str(dossier)
        cle = (int(compte), str(dossier))
        if cle in self._internes:
            return self._internes[cle]
        cols = self._collections(int(compte)) or []
        if any(str(c.get("id")) == str(dossier) for c in cols):
            self._internes[cle] = str(dossier)
            return str(dossier)
        nom = next((x["nom"] for x in self.dossiers(compte) if x["id"] == str(dossier)), None)
        if nom is None:
            raise Refus("Ce dossier n'existe plus dans MyPuls : rien n'est parti.")
        memes = [str(c["id"]) for c in cols if str(c.get("name") or "").strip() == nom.strip()]
        if len(memes) != 1:
            raise Refus(f"MyPuls ne montre pas encore le dossier « {nom} » dans sa médiathèque" if not memes else
                        f"Deux dossiers « {nom} » dans la médiathèque MyPuls : renomme l'un d'eux. Rien n'est parti.")
        self._internes[cle] = memes[0]
        return memes[0]

    def contenu(self, compte: int, dossier: str, n: int = 48) -> List[Dict[str, Any]]:
        """Les médias du dossier tels que MyPuls les montre, le premier d'abord."""
        dossier = self._interne(compte, dossier)
        # la créatrice en EN-TÊTE, comme le font les pages de MyPuls : la même
        # adresse sous /c/<clé>/ change le compte actif (constaté le 22/12/2026)
        j = self._json(self._appel("GET", f"{BASE}/api/collections/medias/{int(dossier)}?limit={n}",
                                   headers={"X-Requested-With": "XMLHttpRequest", "X-MyPuls-Creator": self._cle(compte)}), "Contenu du dossier")
        return [{"id": int(x["id"]), "type": x.get("type"), "quand": x.get("posted_at")}
                for x in j.get("items") or []]

    def repere(self, compte: int, dossier: str) -> int:
        """Le plus récent média du dossier : ce qui le dépasse est arrivé après.
        0 : MyPuls rend le dossier vide."""
        return max([x["id"] for x in self.contenu(compte, dossier)] or [0])

    # --- dépôt

    def envoyer(self, compte: int, dossier: str, nom: str, octets: bytes, repere: Optional[int] = None) -> str:
        """Dépose le fichier et rend son suivi. Le traitement se lit avec visible().
        `repere` : celui que la file vient de lire et de noter (tenues_envoi.une) ;
        donné, le dossier n'est pas relu ici. Le 31/12/2026, cette deuxième
        lecture a reçu un dossier VIDE entre deux lectures justes : le suivi de
        005.png est parti avec le repère 0, et visible() a pris pour lui le plus
        vieux média du dossier, celui de 001.png."""
        if str(dossier) not in {x["id"] for x in self.dossiers(compte)}:
            raise Refus("Ce dossier n'existe plus dans MyPuls : rien n'est parti.")
        repere = self.repere(compte, dossier) if repere is None else int(repere)
        if self._est_of(compte):
            octets = micro_zoom(nom, octets)
        genre = mimetypes.guess_type(nom)[0] or "application/octet-stream"
        fiche = {"fileName": nom, "fileSize": len(octets), "fileType": genre}
        s = self._session()
        t = self._json(self._appel("POST", self._api(compte, "upload/uploader/ticket"), s,
                                   json={"creatorId": int(compte), "galleryId": str(dossier), "duration": 0, **fiche}), "Ticket d'envoi")
        base, jeton = str(t.get("uploaderUrl") or "").rstrip("/"), str(t.get("jwt") or "")
        # le jeton part vers cette adresse : jamais ailleurs que chez MyPuls
        if not re.fullmatch(r"https://([a-z0-9-]+\.)*mypuls\.app(/[\w./-]*)?", base) or not jeton:
            raise Refus("Ticket d'envoi inattendu : rien n'est parti.")
        import requests
        u = requests.Session()                  # sans les cookies du site
        u.headers["Authorization"] = f"Bearer {jeton}"
        i = self._json(self._appel("POST", f"{base}/v1/upload/init", u, json=fiche), "Début de l'envoi")
        cle = str(i.get("uploadKey") or "")
        if not cle:
            raise Refus("MyPuls n'a pas ouvert l'envoi.")
        adresse = f"{base}/v1/upload/{quote(cle, safe='')}"
        # le rangement dans le dossier. Sa page passe outre un échec ici ; pas
        # nous : la photo arriverait hors du dossier, et l'ordre serait faux.
        self._json(self._appel("POST", self._api(compte, "upload/uploader/register"), s,
                               json={"creatorId": int(compte), "uploadKey": cle, "galleryId": str(dossier), "ofTags": []}), "Rangement dans le dossier")
        taille = max(256 * 1024, min(int(i.get("chunkSize") or 4 << 20), MORCEAU_MAX))
        fait = self.avance = 0
        while fait < len(octets):
            r = self._appel("PUT", f"{adresse}/chunk", u, data=octets[fait:fait + taille], timeout=90,
                            headers={"Content-Type": "application/octet-stream", "X-Upload-Offset": str(fait)})
            if r.status_code == 409:            # ce morceau y était déjà : il dit où reprendre
                recu = int(r.headers.get("X-Upload-Offset") or (r.json() or {}).get("received") or 0)
            else:
                recu = int(self._json(r, "Envoi du fichier").get("received") or 0)
            if recu <= fait:
                raise Refus("L'envoi du fichier n'avance plus.")
            fait = recu
            self.avance = min(100, 100 * fait // len(octets))   # lu par l'écran
        try:
            self._json(self._appel("POST", f"{adresse}/commit", u, json={}), "Fin de l'envoi")
        except Refus as x:
            raise Incertain(str(x)) from x      # la réponse perdue, pas forcément la photo
        suivi = f"{cle}|{repere}"
        self._suivis[suivi] = (adresse, jeton)
        return suivi

    def _etape(self, suivi: str) -> Optional[Dict[str, Any]]:
        if suivi not in self._suivis:
            return None                         # déposé avant un redémarrage : le dossier fera foi
        import requests
        adresse, jeton = self._suivis[suivi]
        try:
            r = requests.get(f"{adresse}/status", headers={"Authorization": f"Bearer {jeton}"}, timeout=30)
            return r.json() if r.status_code == 200 else None
        except Exception:                                         # noqa: BLE001
            return None

    def _actualiser(self, compte: int, dossier: str) -> None:
        """Le « Actualiser » du dossier dans MyPuls : il relit le cloud MYM et
        ne change rien. Sans lui, le 22/12/2026, le premier fichier d'un envoi
        apparaissait tout seul, et pas le deuxième."""
        if time.time() - self._actualise.get(dossier, 0) < ACTUALISER_S:
            return
        self._actualise[dossier] = time.time()
        self._appel("GET", f"{BASE}/creator/{self._cle(compte)}/refresh-collection/{int(self._interne(compte, dossier))}",
                    headers={"X-Requested-With": "XMLHttpRequest"})

    def visible(self, compte: int, dossier: str, suivi: str) -> bool:
        """Traité par MYM ET montré dans le dossier. MYM donne le numéro du
        média ; après un redémarrage il est perdu, et comme un seul fichier part
        à la fois, un média plus récent que le repère est celui-ci."""
        e = self._etape(suivi)
        if e and e.get("phase") in ("error", "aborted"):
            self._suivis.pop(suivi, None)
            raise Perdu(raison_plateforme(str(e.get('error') or e.get('phase'))))
        if e and e.get("phase") != "ready":
            return False
        # OnlyFans : la photo est dans la liste du vault dès « ready » (vue dans
        # l'accès direct OnlyFans), mais la médiathèque MyPuls ne la montre
        # qu'après sa synchro, bien plus tard : le 30/12/2026, l'envoi de Lexie
        # s'arrêtait sur « reçue mais pas montrée » alors qu'elle y était.
        if e and self._est_of(compte):
            self._suivis.pop(suivi, None)
            numero = str(e.get("mediaId") or "")
            self.numero = int(numero) if numero.isdigit() else 0
            return True
        numero, repere = str((e or {}).get("mediaId") or ""), int(suivi.rsplit("|", 1)[1])
        la = [x["id"] for x in self.contenu(compte, dossier)]
        plus = sorted({i for i in la if i > repere})
        if not (int(numero) in la if numero.isdigit() else plus):
            self._actualiser(compte, dossier)
            return False
        self._suivis.pop(suivi, None)
        if not numero.isdigit() and len(plus) > 1:
            # un seul fichier est parti : un seul média devrait dépasser son
            # repère. Plusieurs : le repère était trop bas, un fichier d'avant
            # est arrivé en retard, ou un média a été ajouté à la main, et le
            # numéro pris ici peut être celui d'un autre. Rien ne s'arrête ;
            # sans cette ligne, rien ne le disait non plus (31/12/2026).
            print(f"[tenues] dossier {dossier} : {len(plus)} medias au-dessus du repere {repere} pour un seul fichier parti "
                  f"({plus[0]} a {plus[-1]}) ; le plus ancien, {plus[0]}, est pris pour lui", flush=True)
        self.numero = int(numero) if numero.isdigit() else plus[0]
        return True


def du_site() -> MyPuls:
    """Avec la connexion MyPuls du site (celle où le code a été saisi)."""
    import mypuls
    return MyPuls(mypuls._make_session, mypuls.noter_verification, _collections_mcp, _est_of)


def _est_of(compte: int) -> bool:
    import acces_mypuls
    return str((acces_mypuls.comptes().get(int(compte)) or {}).get("plateforme") or "").upper() == "OF"


def _collections_mcp(compte: int) -> List[Dict[str, Any]]:
    """Les dossiers de la médiathèque, avec le numéro MyPuls, par le connecteur."""
    import acces_mypuls
    d = acces_mypuls.mcp("list_media_collections", {"creator_id": int(compte)})
    if "erreur" in d:
        raise Refus(f"MyPuls ne donne pas la liste de ses dossiers ({str(d['erreur'])[:120]}).")
    return [{"id": str(c.get("id")), "name": str(c.get("name") or "")} for c in d.get("collections") or []]
