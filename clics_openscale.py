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
