# -*- coding: utf-8 -*-
"""sfs_discord.py — La categorie 🔁 SFS de YouLab AGENCY.

Proprietaire, 26/12/2026 (dicte) : « cree une categorie SFS, avec fiche SFS et
planning SFS de la semaine pour chacune [...] uniquement celles qui sont
activees. Sur mon site c'est deja en place, autant prendre les images et les
drop ici, et quand il y a un changement, faire le changement. Comme ca mes
equipes savent directement les SFS. »

- 📋・fiche-sfs : le message « SFS DISPO » du site (Setup SFS), un par page.
- 📅・planning-sfs : une image par compte, cette semaine et la suivante.

« Activees » = le meme interrupteur que le site (⚙ Reglages du planning SFS)
et « Inclure » du Setup SFS. Rien n'est decide ici : web_upload donne les SFS
et les fiches, ce module dessine et tient les messages a jour, SUR PLACE :
personne n'est notifie a chaque changement.

UN RELEVE VIDE N'EST PAS « PLUS DE SFS » : cookie MyPuls mort, la liste arrive
vide. Les messages restent alors tels quels.
"""
from __future__ import annotations

import io
import json
import os
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "sfs_discord.json"
CATEGORIE, SALON_FICHE, SALON_PLANNING = "🔁 SFS", "📋・fiche-sfs", "📅・planning-sfs"
LECTEURS = ("CHATTER OF", "CHETTER MYM", "MANAGER OF", "MANAGER MYM", "MANAGEW CHETTEW", "BOSS")
JOURS = ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")
NOMS = {"OF": "OnlyFans", "MYM": "MYM"}
COULEURS = {"OF": 0x00AFE8, "MYM": 0x2A8CF4}
ETATS = {"envoye": ("envoyé", (74, 222, 128)), "prevu": ("prévu", (96, 165, 250)),
         "retire": ("retiré", (150, 150, 158))}

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[sfs-discord] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("salons", "plannings", "fiches"):
        d.setdefault(k, {})
    return d


def periode(jour: date) -> List[date]:
    """Du lundi de cette semaine au dimanche de la suivante."""
    lundi = jour - timedelta(days=jour.weekday())
    return [lundi + timedelta(days=i) for i in range(14)]


# ─── l'image ─────────────────────────────────────────────────────────────────

LARGEUR, MARGE, ENTETE, TITRE_SEM, CARTE = 1640, 24, 84, 62, 236


def dessiner(nom: str, plat: str, sfs: List[Dict[str, Any]], jour: date) -> bytes:
    """Deux rangees de sept jours. `sfs` : [{d, t, qui, etat, photo}]."""
    from PIL import Image, ImageDraw, ImageOps
    import sessions_image as si
    jours = periode(jour)
    cases = {j.isoformat(): sorted((s for s in sfs if s["d"] == j.isoformat()), key=lambda s: s["t"]) for j in jours}
    hauts = [max([1] + [len(cases[j.isoformat()]) for j in sem]) * CARTE + 10 for sem in (jours[:7], jours[7:])]
    H = ENTETE + sum(TITRE_SEM + h + 14 for h in hauts) + MARGE
    img = Image.new("RGB", (LARGEUR, H), (15, 15, 18))
    d = ImageDraw.Draw(img)
    f_t, f_j, f_h, f_p = si.police("bold", 38), si.police("bold", 23), si.police("bold", 23), si.police("regular", 20)
    accent = tuple((COULEURS[plat] >> x) & 255 for x in (16, 8, 0))
    nom = si.nettoyer(nom, f_t)
    d.text((MARGE, 24), nom, font=f_t, fill=(255, 255, 255))
    d.text((MARGE + d.textlength(nom, font=f_t) + 18, 36), NOMS[plat], font=f_j, fill=accent)
    larg = (LARGEUR - 2 * MARGE - 6 * 10) // 7
    y = ENTETE
    for n, (sem, haut) in enumerate(zip((jours[:7], jours[7:]), hauts)):
        for i, j in enumerate(sem):
            x = MARGE + i * (larg + 10)
            auj = j == jour
            d.rounded_rectangle((x, y, x + larg, y + TITRE_SEM + haut), 14, fill=(26, 26, 31),
                                outline=accent if auj else (44, 44, 52), width=3 if auj else 1)
            d.text((x + 14, y + 16), f"{JOURS[i]} {j:%d/%m}", font=f_j, fill=accent if auj else (212, 212, 220))
            for k, s in enumerate(cases[j.isoformat()]):
                yy = y + TITRE_SEM - 6 + k * CARTE
                boite = (x + 8, yy, x + larg - 8, yy + 150)
                photo = None
                if s.get("photo") and os.path.isfile(s["photo"]):
                    try:
                        with Image.open(s["photo"]) as im:
                            photo = ImageOps.fit(im.convert("RGB"), (larg - 16, 150), centering=(0.5, 0.3))
                    except Exception:                   # noqa: BLE001
                        photo = None                    # image abimee : la case reste, sans photo
                if photo:
                    masque = Image.new("L", photo.size, 0)
                    ImageDraw.Draw(masque).rounded_rectangle((0, 0, *photo.size), 10, fill=255)
                    img.paste(photo, boite[:2], masque)
                else:
                    d.rounded_rectangle(boite, 10, fill=(40, 40, 48))
                    d.text(((boite[0] + boite[2]) / 2, yy + 75), "SFS", font=f_t, fill=(90, 90, 102), anchor="mm")
                lib, coul = ETATS[s["etat"]]
                d.text((x + 14, yy + 158), s["t"].replace(":", "h"), font=f_h, fill=(255, 255, 255))
                d.text((x + larg - 14, yy + 160), lib, font=f_p, fill=coul, anchor="ra")
                d.text((x + 14, yy + 190), si.ajuster(d, s["qui"], f_p, larg - 28), font=f_p, fill=(190, 190, 200))
        y += TITRE_SEM + haut + 14
    b = io.BytesIO()
    img.save(b, "PNG", optimize=True)
    return b.getvalue()


# ─── les messages ────────────────────────────────────────────────────────────

def installer() -> Optional[Dict[str, str]]:
    """La categorie et ses deux salons : lus par les equipes, ecrits par le bot."""
    import pointage_discord as pt
    d = etat()
    if all(d["salons"].get(k) for k in ("categorie", "fiche", "planning")):
        return d["salons"]
    gid = pt.guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    c, moi = pt._api("GET", "/users/@me")
    if c != 200 or not str((moi or {}).get("id") or "").isdigit():
        raise RuntimeError(f"identité du bot illisible ({c})")
    ids = [i for i in (pt._id_role(n) for n in LECTEURS) if i]
    if not ids:
        raise RuntimeError("rôles du serveur illisibles")
    droits = ([{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
              + [{"id": i, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)} for i in ids]
              + [{"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY | 1 << 15),
                  "deny": "0"}])
    for cle, corps in (("categorie", {"name": CATEGORIE, "type": 4}), ("fiche", {"name": SALON_FICHE, "type": 0}),
                       ("planning", {"name": SALON_PLANNING, "type": 0})):
        if d["salons"].get(cle):
            continue
        if corps["type"] == 0:
            corps["parent_id"] = d["salons"]["categorie"]
        c, s = pt._api("POST", f"/guilds/{gid}/channels", json={**corps, "permission_overwrites": droits})
        if c not in (200, 201) or not isinstance(s, dict):
            raise RuntimeError(f"création de {corps['name']} refusée ({c})")
        d["salons"][cle] = str(s["id"])
        safe_json.write(str(ETAT), d)
    return d["salons"]


def _envoyer(salon: str, mid: str, corps: Dict[str, Any], image: Optional[bytes] = None) -> str:
    """Modifie le message ; le repose s'il a ete supprime. Rend son id."""
    import pointage_discord as pt
    corps = {**corps, "allowed_mentions": {"parse": []}}
    kw: Dict[str, Any] = {"json": corps}
    if image is not None:
        corps["attachments"] = [{"id": 0, "filename": "planning.png"}]
        kw = {"data": {"payload_json": json.dumps(corps)}, "files": {"files[0]": ("planning.png", image, "image/png")}}
    c, r = 404, None
    if mid:
        c, r = pt._api("PATCH", f"/channels/{salon}/messages/{mid}", **kw)
    if c == 404:
        c, r = pt._api("POST", f"/channels/{salon}/messages", **kw)
    if c not in (200, 201) or not isinstance(r, dict):
        raise RuntimeError(f"Discord refuse le message ({c})")
    return str(r["id"])


def _retirer(salon: str, mid: str) -> bool:
    import pointage_discord as pt
    return pt._api("DELETE", f"/channels/{salon}/messages/{mid}")[0] in (200, 204, 404)


def un_tour(lire_sfs: Callable[[str, str], Dict[str, Any]], lire_fiches: Callable[[], Dict[str, str]],
            maintenant: Optional[datetime] = None) -> Dict[str, str]:
    """Appele toutes les 5 minutes par le site.

    lire_sfs(du, au) -> {"comptes": [{cle, nom, plat}], "sfs": {cle: [...]}, "ok": {plat: bool}}
    lire_fiches()    -> {"SFS MYM": texte, ...}"""
    import pointage_discord as pt
    jour = pt._maintenant(maintenant).date()
    jours = periode(jour)
    bilan: Dict[str, str] = {}
    lu, fiches = lire_sfs(jours[0].isoformat(), jours[-1].isoformat()), lire_fiches()
    with _VERROU:
        salons = installer()
        d = etat()
        for c in lu["comptes"]:
            cle = c["cle"]
            vieux = d["plannings"].get(cle) or {}
            if not lu["ok"].get(c["plat"]):
                bilan[cle] = "relevé vide, rien touché"
                continue
            liste = lu["sfs"].get(cle) or []
            empreinte = repr((c["nom"], jour.isoformat(), sorted((s["d"], s["t"], s["qui"], s["etat"], bool(s.get("photo"))) for s in liste)))
            if vieux.get("id") and vieux.get("empreinte") == empreinte:
                bilan[cle] = "inchangé"
                continue
            try:
                a_venir = sum(1 for s in liste if s["etat"] == "prevu")
                corps = {"embeds": [{"title": f"{c['nom']} · {NOMS[c['plat']]}", "color": COULEURS[c["plat"]],
                                     "description": f"{a_venir} SFS à venir" if a_venir else "⚠️ Aucun SFS programmé",
                                     "image": {"url": "attachment://planning.png"}}]}
                mid = _envoyer(salons["planning"], vieux.get("id") or "", corps, dessiner(c["nom"], c["plat"], liste, jour))
                d["plannings"][cle] = {"id": mid, "empreinte": empreinte}
                safe_json.write(str(ETAT), d)           # tout de suite : un redemarrage doublerait le message
                bilan[cle] = "posé"
                dire(cle, "")
            except Exception as e:                      # noqa: BLE001
                bilan[cle] = "erreur"
                dire(cle, f"{cle} : {type(e).__name__}: {e}")
        # un compte coupe sur le site quitte le salon ; une liste vide, non
        gardes = {c["cle"] for c in lu["comptes"]}
        for cle in [k for k in d["plannings"] if gardes and k not in gardes and lu["ok"].get(k.split("|")[0])]:
            if _retirer(salons["planning"], d["plannings"][cle]["id"]):
                d["plannings"].pop(cle)
                bilan[cle] = "retiré"
        for cle, texte in fiches.items():
            vieux = d["fiches"].get(cle) or {}
            if not texte or (vieux.get("id") and vieux.get("texte") == texte):
                continue
            try:
                mid = _envoyer(salons["fiche"], vieux.get("id") or "", {"content": texte[:2000]})
                d["fiches"][cle] = {"id": mid, "texte": texte}
                bilan[cle] = "posé"
                dire(cle, "")
            except Exception as e:                      # noqa: BLE001
                bilan[cle] = "erreur"
                dire(cle, f"{cle} : {type(e).__name__}: {e}")
        safe_json.write(str(ETAT), d)
    return bilan
