# -*- coding: utf-8 -*-
"""📊 ACTIVITÉ du POLE IG FR : un salon par model, le posting de la quinzaine.

Demandé le 29/12/2026 par le propriétaire, en appel : « fais un salon à part,
une catégorie à part », « un salon pour chacune », « les mêmes carrés qu'il y a
sur le site », « que de la quinzaine », et en haut une image avec juste la date
(« Mardi 29 · jour 14/16 », écrite normalement).

UNE SEULE SOURCE : la page Posting tracking (suivi_posting.py). Les VA, leurs
fiches, la couleur de chaque jour et la note sont ceux du site, calculés par
les mêmes fonctions (fiches → avec_les_roles → rattacher) : un VA vert sur le
site est vert ici. Rien n'est recalculé à part.

Le module ne parle pas à Discord : il rend les messages (Components v2) et
l'image ; le cog cogs/pseudomodel.py les pose.
"""
from __future__ import annotations

import calendar
import datetime as _dt
import io
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

ETAT_FILE = Path("data") / "activite_pole.json"
CATEGORIE = "📊 ACTIVITÉ"
PREFIXE_SALON = "📊・activité-"
IMAGE = "date.png"

JOURS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
#: les carrés du site (suivi_posting._CL : ok / moy / bas, gris sans relevé)
CARRE = {"vert": "🟩", "orange": "🟧", "rouge": "🟥", "gris": "⬜"}
AUJOURDHUI = "⏳"


def etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT_FILE, {}) or {}
    d.setdefault("salons", {})
    d.setdefault("messages", {})
    return d


def ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(ETAT_FILE, d)


# ─── la quinzaine ────────────────────────────────────────────────────────────

def fin_quinzaine(debut: _dt.date) -> _dt.date:
    """Les quinzaines du classement : 1 → 15, 16 → fin du mois."""
    if debut.day <= 15:
        return debut.replace(day=15)
    return debut.replace(day=calendar.monthrange(debut.year, debut.month)[1])


def titre_date(auj: _dt.date, debut: _dt.date) -> str:
    """« Mardi 29 · jour 14/16 »."""
    fin = fin_quinzaine(debut)
    return f"{JOURS[auj.weekday()]} {auj.day} · jour {(auj - debut).days + 1}/{(fin - debut).days + 1}"


# ─── les VA, comme sur le site ───────────────────────────────────────────────

def par_model(d: Dict[str, Any], membres: Optional[List[dict]]) -> Dict[str, List[dict]]:
    """{model: [fiche]} à partir de suivi_posting.fiches(), filtré comme la
    page (rattacher). Classé : la meilleure note d'abord, sans note ensuite."""
    import suivi_posting as sp
    tri = sp.rattacher(d["fiches"], membres)
    out: Dict[str, List[dict]] = {}
    for f in tri["fiches"]:
        out.setdefault(f["identite"], []).append(f)
    for m in out:
        out[m].sort(key=lambda f: (f.get("note") is None, -(f.get("note") or 0), f["va"].lower()))
    return out


def carres(f: dict, jours: List[_dt.date], auj: _dt.date) -> str:
    s = ""
    for j in jours:
        if j > auj:
            break
        s += AUJOURDHUI if j == auj else CARRE.get((f["jours"].get(j) or {}).get("couleur"), "⬜")
    return s


def pastille(note: Optional[float]) -> str:
    """La note de la quinzaine, avec les seuils du site (80 % et 50 %)."""
    if note is None:
        return "⚪"
    return "🟢" if note >= 16 else "🟠" if note >= 10 else "🔴"


def _virgule(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def ligne(f: dict, jours: List[_dt.date], auj: _dt.date) -> str:
    if f.get("vide"):
        return f"**{f['va']}** · ⚪ pas encore de comptes au suivi"
    if f.get("note") is None:
        return f"**{f['va']}** · ⚪ pas encore jugé\n{carres(f, jours, auj)}"
    return f"**{f['va']}** · {pastille(f['note'])} **{_virgule(f['note'])}/20**\n{carres(f, jours, auj)}"


def corps(model: str, fiches_m: List[dict], jours: List[_dt.date], auj: _dt.date,
          couleur: int) -> Dict[str, Any]:
    """Le message d'un salon : l'image de la date, la légende, les VA."""
    debut = jours[0]
    fin = fin_quinzaine(debut)

    def texte(x):
        return {"type": 10, "content": x}

    lignes = [ligne(f, jours, auj) for f in fiches_m] or ["Personne."]
    # 4000 caractères par message : on coupe en plusieurs blocs de texte
    blocs, cur = [], ""
    for x in lignes:
        if len(cur) + len(x) + 2 > 3500:
            blocs.append(cur)
            cur = ""
        cur = (cur + "\n\n" + x) if cur else x
    blocs.append(cur)
    return {"flags": 1 << 15, "allowed_mentions": {"parse": []},
            "components": [{"type": 17, "accent_color": couleur or 0x4E5058, "components": [
                {"type": 12, "items": [{"media": {"url": f"attachment://{IMAGE}"}}]},
                texte(f"-# Quinzaine du {debut:%d/%m} au {fin:%d/%m} · un carré par jour\n"
                      "-# 🟩 80 % des comptes ont posté · 🟧 50 % · 🟥 moins · ⬜ relevé manquant · "
                      "⏳ aujourd'hui, jugé demain"),
                {"type": 14, "divider": True, "spacing": 1},
                texte(f"## {model.capitalize()} · {len(fiches_m)} VA"),
            ] + [texte(b) for b in blocs]}],
            "attachments": [{"id": 0, "filename": IMAGE}]}


# ─── l'image de la date ──────────────────────────────────────────────────────

_POLICES = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf")


def image(titre: str, couleur: int) -> bytes:
    """Un bandeau 1000 × 200 : la couleur de la model qui fond vers le noir de
    Discord, et la date en blanc."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = 1000, 200
    c = couleur or 0x5865F2
    r0, g0, b0 = (c >> 16) & 255, (c >> 8) & 255, c & 255
    r1, g1, b1 = 0x1E, 0x1F, 0x22
    im = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(im)
    for x in range(w):
        t = x / (w - 1)
        px.line([(x, 0), (x, h)], fill=(round(r0 + (r1 - r0) * t), round(g0 + (g1 - g0) * t),
                                        round(b0 + (b1 - b0) * t)))
    police = None
    for p in _POLICES:
        if Path(p).is_file():
            police = ImageFont.truetype(p, 64)
            break
    police = police or ImageFont.load_default()
    _x0, y0, _x1, y1 = px.textbbox((0, 0), titre, font=police)
    px.text((44, (h - (y1 - y0)) // 2 - y0), titre, font=police, fill=(255, 255, 255))
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()
