"""Les adresses de paiement que le chatteur a confirmees.

Proprietaire, 21/12/2026 : « un truc en mode adresse validee … pour que je
sache que le chatter il a bien valide ». Avant de virer la paie, il veut voir
d'un coup d'oeil que l'adresse vient du chatteur lui-meme, et pas seulement
d'une capture lue ou d'un copier-coller.

RANGE PAR ADRESSE, pas par chatteur : la validation vaut pour CETTE adresse.
Si l'adresse change (le chatteur en donne une autre, le proprietaire la
corrige), elle n'est plus validee, sans rien avoir a effacer — une validation
rangee par nom serait restee cochee sur une adresse que personne n'a vue.

Deux origines, gardees : « chatteur » (il l'a confirmee lui-meme, sur
/mes-revenus, connecte par son Discord) et « admin » (le proprietaire a eu
son accord ailleurs, en MP par exemple, et la valide d'un clic).
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Optional

import safe_json

try:
    from mypuls import DATA_DIR as _DATA
except Exception:                                            # noqa: BLE001
    _DATA = Path(__file__).resolve().parent / "data"

FICHIER = Path(_DATA) / "adresses_validees.json"


def _cle(adresse: str) -> str:
    return str(adresse or "").strip()


def toutes() -> Dict[str, dict]:
    try:
        d = safe_json.load(FICHIER, {})
    except Exception:                                        # noqa: BLE001
        d = {}
    return d if isinstance(d, dict) else {}


def de(adresse: str) -> Optional[dict]:
    cle = _cle(adresse)
    return toutes().get(cle) if cle else None


def valider(adresse: str, par: str, qui: str = "") -> dict:
    """par : "chatteur" ou "admin". qui : le Discord du chatteur, ou le compte
    du dashboard qui a valide."""
    cle = _cle(adresse)
    if not cle:
        raise ValueError("adresse vide")
    d = toutes()
    d[cle] = {"par": par, "qui": str(qui or "")[:60], "date": time.strftime("%Y-%m-%d %H:%M")}
    safe_json.write(FICHIER, d)
    return d[cle]


def retirer(adresse: str) -> None:
    cle = _cle(adresse)
    d = toutes()
    if cle in d:
        del d[cle]
        safe_json.write(FICHIER, d)


# ─── A qui est l'adresse ────────────────────────────────────────────────────
# Proprietaire, 21/12/2026 : « est-ce que je peux mettre directement a qui
# c'est l'adresse … il faut que je puisse le selectionner sans avoir a te
# demander ». Le choix passe avant la fiche manager et avant le partage
# detecte (revenus_ui.qui_recoit). Range par ADRESSE, comme la confirmation.
FICHIER_PROPRIOS = Path(_DATA) / "adresses_proprietaires.json"


def proprietaires() -> Dict[str, dict]:
    try:
        d = safe_json.load(FICHIER_PROPRIOS, {})
    except Exception:                                        # noqa: BLE001
        d = {}
    return d if isinstance(d, dict) else {}


def poser_proprietaire(adresse: str, nom: str, qui: str = "") -> Optional[dict]:
    """`nom` vide : on revient au calcul automatique."""
    cle = _cle(adresse)
    if not cle:
        raise ValueError("adresse vide")
    d = proprietaires()
    nom = str(nom or "").strip()[:60]
    if nom:
        d[cle] = {"nom": nom, "qui": str(qui or "")[:60], "date": time.strftime("%Y-%m-%d %H:%M")}
    else:
        d.pop(cle, None)
    safe_json.write(FICHIER_PROPRIOS, d)
    return d.get(cle)
