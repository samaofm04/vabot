# -*- coding: utf-8 -*-
"""Les rôles « Proxy N » de You FR : prévenir quand un proxy dépasse 4 VA.

POURQUOI (propriétaire, 03/12/2026)
    « C'est 4 par proxy, un proxy pour 4 », puis « oui préviens-moi quand ça
    dépasse 4 ». Chaque rôle « Proxy N » ouvre le salon 🌐・proxy-N, où sont
    les coordonnées SOCKS5 d'un proxy. Il pose les rôles lui-même, et Discord
    ne limite pas le nombre de porteurs d'un rôle : un 5e VA verrait le salon
    sans que personne le sache.

CE QUE FAIT LE MODULE
    Il compte les porteurs de chaque rôle « Proxy N » (bots exclus). Au-delà
    de MAX, une alerte part dans le groupe Telegram des alertes staff
    (alertes_echeances.envoyer_telegram), avec les noms. Dite UNE fois pour
    un même dépassement ; redite si la liste des porteurs change en restant
    au-dessus ; oubliée quand le rôle revient à MAX ou moins.

    L'état (data/proxy_plein.json) n'est noté qu'après un envoi réussi : un
    Telegram refusé est retenté au passage suivant.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "proxy_plein.json"
#: VA au plus par proxy.
MAX = 4
_RE = re.compile(r"^\s*proxy\s*(\d+)\s*$", re.I)


def serveur(guild) -> bool:
    """Les serveurs à rôles de model (You FR) : c'est là que sont les proxys."""
    try:
        import pseudo_model as pm
        return bool(pm.serveur(guild))
    except Exception:                                        # noqa: BLE001
        return False


def porteurs(guild) -> Dict[int, List[Tuple[int, str]]]:
    """{numéro du proxy: [(id, nom d'utilisateur)]}, triés par nom. Un rôle
    « Proxy N » sans porteur y est, avec une liste vide."""
    out: Dict[int, List[Tuple[int, str]]] = {}
    numeros = {}
    for r in list(getattr(guild, "roles", None) or []):
        m = _RE.match(str(getattr(r, "name", "") or ""))
        if m:
            numeros[getattr(r, "id", None)] = int(m.group(1))
            out.setdefault(int(m.group(1)), [])
    for mb in list(getattr(guild, "members", None) or []):
        if getattr(mb, "bot", False):
            continue
        for r in list(getattr(mb, "roles", None) or []):
            n = numeros.get(getattr(r, "id", None))
            if n is not None:
                out[n].append((int(mb.id), str(getattr(mb, "name", "") or "?")))
    for n in out:
        out[n] = sorted(set(out[n]), key=lambda t: (t[1].casefold(), t[0]))
    return out


def texte(guild, n: int, vas: List[Tuple[int, str]]) -> str:
    noms = ", ".join(nom for _uid, nom in vas)
    return (f"🌐 Proxy {n} : {len(vas)} VA dessus, {MAX} au plus "
            f"({getattr(guild, 'name', '?')}).\n{noms}\n"
            f"Retire le rôle « Proxy {n} » à {len(vas) - MAX}.")


def _etat() -> dict:
    d = safe_json.load(ETAT, default={})
    return d if isinstance(d, dict) else {}


def passer(guild, envoyer=None) -> dict:
    """Un passage : les alertes à dire, dites. Fait du réseau (Telegram) :
    à appeler hors de la boucle. Rend {"alertes": [n], "leves": [n], "rates": [..]}."""
    bilan = {"alertes": [], "leves": [], "rates": []}
    if guild is None or not serveur(guild):
        return bilan
    if envoyer is None:
        import alertes_echeances as ae
        envoyer = ae.envoyer_telegram
    d = _etat()
    g = dict(d.get(str(guild.id)) or {})
    avant = dict(g)
    for n, vas in sorted(porteurs(guild).items()):
        cle = str(n)
        if len(vas) <= MAX:
            if cle in g:
                del g[cle]
                bilan["leves"].append(n)
            continue
        ids = sorted(uid for uid, _nom in vas)
        if g.get(cle) == ids:
            continue                                         # déjà dit, rien n'a bougé
        try:
            rep = envoyer(texte(guild, n, vas)) or {}
        except Exception as e:                               # noqa: BLE001
            rep = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        if rep.get("ok"):
            g[cle] = ids
            bilan["alertes"].append(n)
        else:
            bilan["rates"].append(f"Proxy {n} : {rep.get('error') or rep}"[:200])
    if g != avant:
        d[str(guild.id)] = g
        ETAT.parent.mkdir(parents=True, exist_ok=True)
        if not safe_json.write(ETAT, d, indent=1):
            print("[proxy-plein] etat non ecrit : l'alerte sera redite au prochain passage", flush=True)
    if bilan["alertes"] or bilan["leves"] or bilan["rates"]:
        print(f"[proxy-plein] {getattr(guild, 'name', '?')} : dits {bilan['alertes']}, "
              f"leves {bilan['leves']}, echecs {bilan['rates']}", flush=True)
    return bilan
