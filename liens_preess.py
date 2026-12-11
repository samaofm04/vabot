"""TRUST INSTAGRAM : les liens preess.me d'un VA, et la demande d'un lien de plus.

Propriétaire, 12/12/2026 : « 5 liens pour chaque personne […] 5 liens
différents. Et ils peuvent ajouter des liens autant qu'ils veulent […] jusqu'à
20. Mais toujours avec le même truc de la page ». Ces liens vivent dans
OpenScale (youl4b.com/ls) : même page que le lien du VA, même tracking, une
adresse différente sur preess.me.

Le bot ne parle PAS à OpenScale : la clé de la passerelle est réservée à root,
et la donner au bot lui ouvrait tout OpenScale. Deux fichiers font le pont :

- `data/liens_openscale.json`, écrit par le service root du VPS
  (`/root/liens_va_openscale.py`), LU ici : les adresses de chaque VA et le
  résultat des dernières demandes ;
- `data/liens_openscale_demandes/<serveur>_<VA>_<id>.json`, écrit ici : une
  demande = un fichier. systemd lance le service dès que le dossier n'est plus
  vide ; il crée le lien, publie le résultat et retire le fichier.

Ce module ne fait qu'ajouter : les liens GetMySocial du VA ne sont ni lus ni
touchés ici.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

#: TRUST INSTAGRAM seul (« uniquement pour Instagram », 12/12/2026).
SERVEURS = {"1488331963575177247"}
#: « jusqu'à 100. Mais après, ça fait beaucoup 100. […] jusqu'à 20 »
MAX = 20
#: Une demande plus vieille n'attend plus personne : le service répond en
#: quelques secondes, et un fichier resté là ne doit pas bloquer le VA à vie.
DEMANDE_PERIMEE_S = 180
_NOM_DEMANDE = re.compile(r"^(\d{5,25})_(\d{5,25})_([0-9a-f]{16})\.json$")


def _data() -> Path:
    return Path(__file__).resolve().parent / "data"


def _fichier() -> Path:
    return _data() / "liens_openscale.json"


def _dossier_demandes() -> Path:
    return _data() / "liens_openscale_demandes"


def _etat() -> Dict[str, Any]:
    import safe_json
    f = _fichier()
    d = safe_json.load_or_prev(f) if f.exists() else {}
    return d if isinstance(d, dict) else {}


def liens(gid: Any, uid: Any) -> List[str]:
    """Les adresses preess.me de ce VA, dans l'ordre (la 1re = son lien). Vide
    hors de TRUST INSTAGRAM, ou si le service ne lui en a pas encore donné."""
    if str(gid) not in SERVEURS:
        return []
    v = (_etat().get("liens") or {}).get(f"{gid}:{uid}")
    return [str(u) for u in v if isinstance(u, str) and u.startswith("https://")][:MAX] \
        if isinstance(v, list) else []


def en_attente(gid: Any, uid: Any) -> bool:
    """Une demande de ce VA attend-elle encore le service ?"""
    d = _dossier_demandes()
    if not d.is_dir():
        return False
    debut, maintenant = f"{gid}_{uid}_", time.time()
    for f in d.iterdir():
        try:
            if f.name.startswith(debut) and _NOM_DEMANDE.match(f.name) \
                    and maintenant - f.stat().st_mtime < DEMANDE_PERIMEE_S:
                return True
        except OSError:
            continue
    return False


def demander(gid: Any, uid: Any, par: Any = "") -> str:
    """Note la demande d'un lien de plus et rend son identifiant.

    Le fichier est écrit À CÔTÉ du dossier puis déplacé dedans : le service
    part dès que le dossier n'est plus vide, il ne doit jamais y trouver un
    fichier à moitié écrit (ni un .tmp qu'il prendrait pour une demande)."""
    did = secrets.token_hex(8)
    d = _dossier_demandes()
    d.mkdir(parents=True, exist_ok=True)
    nom = f"{gid}_{uid}_{did}.json"
    if not _NOM_DEMANDE.match(nom):
        raise ValueError("serveur ou VA illisible")
    tmp = _data() / f".liens_openscale_demande_{did}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps({"cle": f"{gid}:{uid}", "par": str(par or ""), "quand": int(time.time())}))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, d / nom)
    return did


def resultat(did: str) -> Optional[Dict[str, Any]]:
    r = (_etat().get("resultats") or {}).get(str(did))
    return r if isinstance(r, dict) else None


def attendre(did: str, secondes: float = 60.0, pas: float = 1.0) -> Optional[Dict[str, Any]]:
    """Le résultat de la demande ({ok, url} ou {ok: False, erreur}), ou None
    si le service n'a pas répondu à temps."""
    fin = time.time() + secondes
    while True:
        r = resultat(did)
        if r is not None or time.time() >= fin:
            return r
        time.sleep(pas)
