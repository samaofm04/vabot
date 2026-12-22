# -*- coding: utf-8 -*-
"""fans_subs.py — quel fan est derriere un nouveau sub de TRUST INSTAGRAM.

Proprietaire, 22/12/2026 : « est-ce que tu peux aussi mettre l'arobase des
fans ou pas ? »

MyPuls donne deux choses qui ne bougent pas ensemble : le compteur d'un lien
(alertes_subs) et la liste des abonnes, ou le code du lien n'est rempli qu'une
heure ou plus apres l'abonnement (nuit du 21 au 22/12 : par paquets, toutes les
30 a 60 min ; puis plus rien de 10 h a 13 h au moins). On range
donc, lien par lien, les fans DANS L'ORDRE ou ils sont arrives, et chaque
lecteur (le salon prive, l'alerte au VA) avance dans cette liste d'autant de
rangs que de subs annonces, nom connu ou non. Un fan qui arrive apres son
annonce tombe sur un rang deja passe : il n'est pas colle au sub suivant.

Jamais un nom devine : pas de fan a ce rang, pas de nom."""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

ETAT_FICHIER = Path(__file__).resolve().parent / "data" / "fans_subs.json"
#: Le compte MyPuls dont on lit les abonnes, et sa page : seule Lia recoit
#: encore des subs sur ce serveur.
CREATEUR, PAGE = 3992, "liasxcret"
#: Remplir le code compte comme une modification du fan (verifie le
#: 22/12/2026) : deux heures suffisent, et couvrent un redemarrage. Une page.
FENETRE_S = 2 * 3600
PAGES_MAX, PAGES_PREMIERE = 6, 25
RECENT_S = 2 * 86400               # abonne avant : pas un nouveau sub
GARDE_S = 3 * 86400                 # des noms de fans : pas gardes plus que necessaire
RECALAGE_S = 6 * 3600


def _dire(texte: str) -> None:
    import alertes_subs
    alertes_subs._dire("fans", texte)


def _heure(v: Any) -> float:
    try:
        return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def lire(maintenant: float = 0.0) -> Optional[Dict[str, Dict[str, Any]]]:
    """{tracking: {"n0": fans deja oublies, "l": [[id, pseudo, abonne, vu]]}}.
    Une panne de MyPuls rend ce qu'on savait ; None si on ne savait rien."""
    import mypuls
    import podium_discord as pod
    now = maintenant or time.time()
    d = safe_json.load(ETAT_FICHIER, default=None)
    premiere = not (isinstance(d, dict) and isinstance(d.get("fans"), dict))
    fans = {} if premiere else d["fans"]
    # la premiere fois, deux jours : un fan d'hier qu'on n'aurait pas vu
    # passerait pour un nouveau a son premier achat
    pages = PAGES_PREMIERE if premiere else PAGES_MAX
    depuis = dt.datetime.fromtimestamp(now - (RECENT_S if premiere else FENETRE_S), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    neufs: List[Any] = []
    for page in range(1, pages + 1):
        r = mypuls.api_get(f"creators/{CREATEUR}/fans", {"updated_since": depuis, "per_page": 200, "page": page})
        c = r.get("data") if isinstance(r, dict) and r.get("ok") else None
        if not isinstance(c, dict) or not isinstance(c.get("data"), list):
            _dire(f"abonnés illisibles ({str((r or {}).get('error'))[:80]}) : subs annoncés sans le fan")
            return None if premiere else fans
        neufs += [x for x in c["data"] if isinstance(x, dict)]
        if not (c.get("pagination") or {}).get("has_more"):
            _dire("")
            break
    else:
        _dire(f"plus de {pages} pages d'abonnés : certains subs seront annoncés sans le fan")
    connus = {str(x[0]) for f in fans.values() for x in f["l"]}
    for x in sorted(neufs, key=lambda x: _heure(x.get("subscribed_at"))):
        code, fid, abonne = str(x.get("tracking_code") or ""), str(x.get("fan_id") or ""), _heure(x.get("subscribed_at"))
        # un vieil abonne modifie aujourd'hui (il a achete) n'est pas un nouveau sub
        if not code or not fid or fid in connus or abonne < now - RECENT_S:
            continue
        connus.add(fid)
        t = pod.tracking_de(f"https://onlyfans.com/{PAGE}/{code if code.startswith('c') else 'c' + code}")
        fans.setdefault(t, {"n0": 0, "l": []})["l"].append([fid, str(x.get("pseudo") or "").strip().lstrip("@"), abonne, now])
    for f in fans.values():
        garde = [x for x in f["l"] if x[3] >= now - GARDE_S]
        f["n0"], f["l"] = f["n0"] + len(f["l"]) - len(garde), garde
    if not safe_json.write(ETAT_FICHIER, {"fans": fans}):
        raise RuntimeError(f"{ETAT_FICHIER.name} non ecrit")
    return fans


def _fin(f: Dict[str, Any]) -> int:
    return f["n0"] + len(f["l"])


def prendre(d: Dict[str, Any], fans: Dict[str, Dict[str, Any]], t: str, k: int, maintenant: float = 0.0) -> List[str]:
    """Le pseudo de chacun des k subs annonces sur `t` (« » : inconnu). Avance
    le rang garde dans l'etat `d` de l'appelant, qui l'ecrit."""
    now = maintenant or time.time()
    f = fans.get(t) or {"n0": 0, "l": []}
    rang, quand = d["rangs"].get(t) or [0, now]
    dernier = max([quand] + [x[3] for x in f["l"]])
    if rang != _fin(f) and now - dernier > RECALAGE_S:
        # l'un des deux a compte quelqu'un que l'autre ne verra jamais (compte
        # supprime) : sans recalage, chaque nom suivant serait celui d'un autre
        rang = _fin(f)
    out = [f["l"][i - f["n0"]][1] if f["n0"] <= i < _fin(f) else "" for i in range(rang, rang + k)]
    d["rangs"][t] = [rang + k, now]
    return out


def au_bout(d: Dict[str, Any], fans: Dict[str, Dict[str, Any]], t: str, maintenant: float = 0.0) -> None:
    """Un tracking decouvert avec son passe : ses fans connus en font partie."""
    if "rangs" in d:
        d["rangs"][t] = [_fin(fans[t]) if t in fans else 0, maintenant or time.time()]


def ouvrir_rangs(d: Dict[str, Any], fans: Dict[str, Dict[str, Any]], maintenant: float = 0.0) -> None:
    """Premiere fois : les fans deja connus ont deja ete annonces sans nom."""
    if not isinstance(d.get("rangs"), dict):
        d["rangs"] = {t: [_fin(f), maintenant or time.time()] for t, f in fans.items()}
