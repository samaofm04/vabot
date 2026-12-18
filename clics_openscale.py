"""Les clics des pages preess.me d'un VA, lus dans data/clics_openscale.json.

Propriétaire, 15/12/2026, TRUST INSTAGRAM : « les gars ne voient pas les
clics [...] prends les clics du press [...] pour le mettre au niveau de son
lien Trust pour qu'il puisse check les clics ». Leurs liens sont des pages
preess.me (OpenScale) depuis le 11/12 ; GetMySocial ne voyait plus rien.

- Le fichier est écrit par un service root du VPS (/root/clics_openscale.py,
  minuteur openscale-clics.timer, toutes les 10 min) : le bot ne lit jamais la
  base OpenScale lui-même.
- Seulement les pages preess (« uniquement le press ») : pas les liens directs
  touchh.me derrière leurs boutons, qui compteraient le même passage deux fois.
- La mesure est celle de GetMySocial « gms_bouton » : clics de bouton,
  humains, un visiteur une fois par jour et par lien, jours de Paris.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import safe_json

FICHIER = Path(__file__).resolve().parent / "data" / "clics_openscale.json"


def _etat() -> Optional[Dict[str, Any]]:
    try:
        d = safe_json.load_or_prev(FICHIER) if FICHIER.exists() else None
    except Exception as e:                                   # noqa: BLE001
        print(f"[clics-openscale] fichier illisible : {type(e).__name__}: {e}", flush=True)
        return None
    return d if isinstance(d, dict) and isinstance(d.get("liens"), dict) else None


def slug(adresse: Any) -> str:
    """« https://preess.me/lialovee » -> « lialovee »."""
    s = str(adresse or "").strip().rstrip("/")
    return s.rsplit("/", 1)[-1] if "preess.me/" in s else ""


def releve_a() -> Optional[int]:
    """L'heure (epoch) du dernier relevé du service, None si le fichier manque
    ou ne la porte pas : une page qui montre ces clics dit quand ils datent."""
    e = _etat()
    try:
        return int(e["quand"]) if e and e.get("quand") else None
    except (TypeError, ValueError):
        return None


def clics(adresses: Iterable[Any], periodes: List[Tuple[dt.date, dt.date]],
          pays: Iterable[str]) -> Optional[List[Tuple[int, int]]]:
    """[(clics des `pays`, clics tous pays)] des pages, une paire par période
    (bornes incluses). None si le fichier manque : jamais un faux zéro."""
    e = _etat()
    if e is None:
        return None
    pays_q = {str(p).upper() for p in pays}
    slugs = [s for s in (slug(a) for a in adresses) if s]
    out: List[Tuple[int, int]] = []
    for d0, d1 in periodes:
        a, b = d0.isoformat(), d1.isoformat()
        n_pays = n_tout = 0
        for s in slugs:
            for jour, v in ((e["liens"].get(s) or {}).items()):
                if not (a <= jour <= b) or not isinstance(v, list) or len(v) != 2:
                    continue
                n_tout += int(v[0] or 0)
                n_pays += sum(int(n or 0) for p, n in (v[1] or {}).items() if p in pays_q)
        out.append((n_pays, n_tout))
    return out


# ─── les pages d'un dossier OpenScale (17/12/2026) ───────────────────────
# Propriétaire, 17/12/2026 : un panneau « Tracking Sub – YouLab ELITE » dont
# les personnes sont les pages du dossier « YouLab Elite » d'OpenScale (« tous
# les stats, il faut que ça vienne sur ce truc-là »). Le même service root
# publie, à côté des clics, la liste des pages : le bot ne lit toujours pas la
# base lui-même.
#   data/pages_openscale.json :
#   {"quand": epoch, "pages": {slug: {"titre", "dossier", "dest", "statut", "cree"}}}
# « dossier » est le chemin entier (« Emy LE RETOUR / YouLab Elite »). Les
# liens directs touchh.me derrière les boutons n'y sont pas : ce ne sont pas
# des pages, et leurs passages compteraient deux fois.
FICHIER_PAGES = Path(__file__).resolve().parent / "data" / "pages_openscale.json"


def pages(dossier: Any) -> Optional[Dict[str, Dict[str, Any]]]:
    """{slug: {titre, dossier, dest, statut, cree}} des pages du `dossier`
    (chemin entier, casse ignorée). None si le fichier manque ou est
    illisible : jamais une équipe vide inventée."""
    try:
        d = safe_json.load_or_prev(FICHIER_PAGES) if FICHIER_PAGES.exists() else None
    except Exception as e:                                   # noqa: BLE001
        print(f"[clics-openscale] pages illisibles : {type(e).__name__}: {e}", flush=True)
        return None
    if not isinstance(d, dict) or not isinstance(d.get("pages"), dict):
        return None
    # un panneau peut couvrir plusieurs dossiers (« Local Madagascar » avec
    # ceux des manageurs) : une liste de chemins vaut leur réunion
    voulus = {str(x or "").strip().casefold()
              for x in ((dossier,) if isinstance(dossier, str) or dossier is None else dossier)}
    return {str(s): dict(p) for s, p in d["pages"].items()
            if isinstance(p, dict) and str(p.get("dossier") or "").strip().casefold() in voulus}


def pages_relevees_a() -> Optional[int]:
    """L'heure (epoch) de la dernière liste de pages publiée, None sans elle."""
    try:
        d = safe_json.load_or_prev(FICHIER_PAGES) if FICHIER_PAGES.exists() else None
        return int(d["quand"]) if isinstance(d, dict) and d.get("quand") else None
    except Exception:                                        # noqa: BLE001
        return None
