# -*- coding: utf-8 -*-
"""fiches_modeles.py — La fiche de presentation de chaque model, sur YouLab AGENCY.

Proprietaire, 26/12/2026 (dicte) : « tu mets une image de chacune des modeles,
et moi je drop un texte dedans [...] un bouton, il n'y a que moi qui ai le droit
de le modifier, avec les managers et les mini-boss [...] la photo est
synchronisee [...] un par modele, et un dossier qui s'appelle carrement fiche de
modele [...] fiche Emma, fiche Alicia ».

- 📁 FICHES MODÈLES : un salon par model, un seul message : photo, texte, bouton
  « Modifier », qui ouvre le texte actuel, pret a etre change.
- une seule fiche par model, meme si elle est sur MYM et OnlyFans.
- la photo vient de la page PUBLIQUE de la model sur MYM, pas de MyPuls : le
  26/12/2026, MyPuls montrait encore l'ancienne photo d'Emma et de Julia, et
  seulement en 100 pixels.

Une page MYM illisible ne retire rien : la derniere photo reste.
"""
from __future__ import annotations

import base64
import html
import io
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import safe_json

PREFIXE = "fmd:"
DOSSIER = Path(__file__).resolve().parent / "data"
ETAT, PHOTOS = DOSSIER / "fiches_modeles.json", DOSSIER / "fiches_modeles"
CATEGORIE = "📁 FICHES MODÈLES"
MODELES = {"Emma": "Emmabrn", "Alicia": "Alicia_valen", "Lola": "Lolatacrush", "Amelia": "Amelia_xoxo", "Julia": "Julia_dv"}
EDITEURS = ("BOSS", "MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM", "MINI BOSS")
LECTEURS = EDITEURS + ("CHATTER OF", "CHETTER MYM")
VIDE = "*Fiche à remplir : clique sur « Modifier ».*"
ROSE = 0xEC4899
PHOTO_S = 3600              # une photo de profil change rarement : un regard par heure
FILS = 1 << 35 | 1 << 36 | 1 << 38

_VERROU = threading.RLock()     # le fichier, le temps d'une lecture ou d'une ecriture
_PUBLICATION = threading.Lock()  # Discord : lent, donc jamais sous _VERROU (un clic a 3 s)
_VU: Dict[str, float] = {}
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[fiches-modeles] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("salons", {})
    d.setdefault("fiches", {})
    return d


def _noter(nom: str, **champs) -> None:
    with _VERROU:
        d = etat()
        d["fiches"].setdefault(nom, {}).update(champs)
        safe_json.write(str(ETAT), d)


# ─── la photo ────────────────────────────────────────────────────────────────

def lire_photo(page: str) -> Optional[Tuple[str, str]]:
    """(empreinte, adresse) de la photo de profil dans une page MYM.

    L'adresse est signee, donc differente a chaque lecture : seul le chemin du
    media, ecrit dedans en base64, dit si la photo a change."""
    m = re.search(r'property="og:image"\s+content="([^"]+)"', page)
    if not m:
        return None
    url = html.unescape(m.group(1))
    u = urlparse(url)
    if u.scheme != "https" or not (u.hostname or "").endswith(".mym.fans"):
        return None
    bout = u.path.rsplit("/", 1)[-1]
    try:
        cle = str(json.loads(base64.b64decode(bout + "=" * (-len(bout) % 4)))["key"])
    except (ValueError, KeyError, TypeError):
        return None                                     # l'image par defaut de MYM, pas une photo
    return cle, url


def _telecharger(url: str) -> bytes:
    import requests
    r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.content


def suivre_photo(nom: str) -> None:
    from PIL import Image, ImageOps
    fichier = PHOTOS / f"{nom.lower()}.jpg"
    lu = lire_photo(_telecharger(f"https://mym.fans/{MODELES[nom]}").decode("utf-8", "replace"))
    if not lu:
        raise RuntimeError("photo introuvable sur sa page MYM")
    if lu[0] == etat()["fiches"].get(nom, {}).get("photo") and fichier.exists():
        return
    with Image.open(io.BytesIO(_telecharger(lu[1]))) as im:
        carre = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (900, 900))
    b = io.BytesIO()
    carre.save(b, "JPEG", quality=92)
    PHOTOS.mkdir(parents=True, exist_ok=True)
    if not safe_json.write_text(fichier, b.getvalue(), backup=False):
        raise RuntimeError("photo non enregistrée")
    _noter(nom, photo=lu[0])


# ─── les salons et les messages ──────────────────────────────────────────────

def installer() -> Dict[str, str]:
    """Le dossier et un salon par model. Ne cree que ce qui manque."""
    import pointage_discord as pt
    salons = etat()["salons"]
    if all(salons.get(k) for k in ("categorie", *MODELES)):
        return salons
    gid = pt.guilde()
    c, moi = pt._api("GET", "/users/@me")
    if not gid or c != 200 or not isinstance(moi, dict):
        raise RuntimeError(f"serveur ou bot introuvable ({c})")
    droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
              {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY | 1 << 15), "deny": "0"}]
    for n in LECTEURS:
        rid = pt._id_role(n)
        if not rid:
            raise RuntimeError(f"rôle {n} introuvable")
        droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND | FILS)})
    for cle in ("categorie", *MODELES):
        if salons.get(cle):
            continue
        corps = ({"name": CATEGORIE, "type": 4} if cle == "categorie" else
                 {"name": f"📋・fiche-{cle.lower()}", "type": 0, "parent_id": salons["categorie"]})
        c, s = pt._api("POST", f"/guilds/{gid}/channels", json={**corps, "permission_overwrites": droits})
        if c not in (200, 201) or not isinstance(s, dict):
            raise RuntimeError(f"création de {corps['name']} refusée ({c})")
        salons[cle] = str(s["id"])
        with _VERROU:
            d = etat()
            d["salons"][cle] = salons[cle]
            safe_json.write(str(ETAT), d)
    return salons


def publier(nom: str) -> str:
    """Met le message de cette model a jour, sur place ; le repose s'il a disparu."""
    import pointage_discord as pt
    with _PUBLICATION:
        d = etat()
        f, salon = d["fiches"].get(nom, {}), d["salons"][nom]
        empreinte = repr((f.get("texte") or "", f.get("photo") or ""))
        if f.get("msg") and f.get("empreinte") == empreinte:
            return "inchangé"
        embed = {"title": f"Fiche {nom}", "description": f.get("texte") or VIDE, "color": ROSE}
        corps = {"embeds": [embed], "attachments": [], "allowed_mentions": {"parse": []},
                 "components": [{"type": 1, "components": [{"type": 2, "style": 2, "label": "Modifier", "emoji": {"name": "✏️"},
                                                            "custom_id": f"{PREFIXE}modifier:{nom}"}]}]}
        kw: Dict[str, Any] = {"json": corps}
        fichier = PHOTOS / f"{nom.lower()}.jpg"
        if fichier.exists():
            embed["image"] = {"url": f"attachment://{fichier.name}"}
            corps["attachments"] = [{"id": 0, "filename": fichier.name}]
            kw = {"data": {"payload_json": json.dumps(corps)}, "files": {"files[0]": (fichier.name, fichier.read_bytes(), "image/jpeg")}}
        c, r = 404, None
        if f.get("msg"):
            c, r = pt._api("PATCH", f"/channels/{salon}/messages/{f['msg']}", **kw)
        if c == 404:
            c, r = pt._api("POST", f"/channels/{salon}/messages", **kw)
        if c not in (200, 201) or not isinstance(r, dict):
            raise RuntimeError(f"Discord refuse le message ({c})")
        _noter(nom, msg=str(r["id"]), empreinte=empreinte)
        return "posé"


def _publier_dit(nom: str) -> str:
    try:
        res = publier(nom)
        dire(nom, "")
        return res
    except Exception as e:                              # noqa: BLE001
        dire(nom, f"{nom} : {type(e).__name__}: {e}")
        return "erreur"


def un_tour() -> Dict[str, str]:
    """Appele toutes les 5 minutes par le site."""
    try:
        installer()
        dire("installation", "")
    except Exception as e:                              # noqa: BLE001
        dire("installation", f"installation : {type(e).__name__}: {e}")
        return {}
    bilan = {}
    for nom in MODELES:
        if time.time() - _VU.get(nom, 0) >= PHOTO_S:
            _VU[nom] = time.time()
            try:
                suivre_photo(nom)
                dire("photo " + nom, "")
            except Exception as e:                      # noqa: BLE001
                dire("photo " + nom, f"photo de {nom} : {type(e).__name__}: {e}")
        bilan[nom] = _publier_dit(nom)
    return bilan


# ─── le bouton ───────────────────────────────────────────────────────────────

def _autorise(membre: Dict[str, Any]) -> bool:
    import pointage_discord as pt
    try:
        if int(membre.get("permissions") or 0) & pt.ADMIN:
            return True
    except (TypeError, ValueError):
        pass
    noms = pt.roles()
    return any(noms.get(str(r), "").strip().upper() in EDITEURS for r in membre.get("roles") or [])


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None

    def rep(t):
        return {"type": 4, "data": {"content": t, "flags": 64}}

    membre = charge.get("member") or {}
    if not _autorise(membre):
        return rep("Réservé aux managers et aux mini-boss.")
    action, _, nom = cid[len(PREFIXE):].partition(":")
    if nom not in MODELES:
        return rep("Fiche inconnue.")
    if action == "modifier" and charge["type"] == 3:
        case = {"type": 4, "custom_id": "texte", "style": 2, "required": False, "max_length": 4000,
                "placeholder": "Âge, ville, études, caractère, ce qu’elle aime…"}
        actuel = etat()["fiches"].get(nom, {}).get("texte") or ""
        if actuel:
            case["value"] = actuel[:4000]
        return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi:{nom}", "title": f"Fiche {nom}",
                                    "components": [{"type": 18, "label": "Présentation", "component": case}]}}
    if action != "envoi" or charge["type"] != 5:
        return rep("Bouton inconnu.")
    lu = [c["component"] for c in data.get("components") or [] if (c.get("component") or {}).get("custom_id") == "texte"]
    if not lu:
        return rep("❌ Texte illisible, rien n’a été changé.")
    nouveau = str(lu[0].get("value") or "").strip()
    with _VERROU:
        f = etat()["fiches"].get(nom, {})
        ancien = f.get("texte") or ""
        if nouveau == ancien:
            return rep("Rien n’a changé.")
        # l'ancien texte est garde : une fiche videe par erreur se retrouve
        _noter(nom, texte=nouveau, historique=((f.get("historique") or []) + [
            {"le": int(time.time()), "par": str((membre.get("user") or {}).get("id") or ""), "avant": ancien}])[-20:])
    # la photo repart avec le message : trop long pour les 3 s d'un clic. Si ca
    # echoue, le passage des 5 minutes le refait.
    threading.Thread(target=_publier_dit, args=(nom,), daemon=True).start()
    return rep(f"✅ Fiche {nom} enregistrée.")
