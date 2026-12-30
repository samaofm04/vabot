# -*- coding: utf-8 -*-
"""Couper et remettre le chat d'un membre MyPuls : UN SEUL endroit le fait.

La planche des acces (/acces-mypuls) et la coupure automatique des membres
connectes a deux endroits (multi_appareils.py) passent toutes deux par ici.
Deux facons de couper vaudraient deux comportements : l'une aurait remis
des droits que l'autre ne connaissait pas (piege « deux mappings » du
CLAUDE.md, qui a deja coute 598 fichiers invisibles cote Drive).

LE SERVEUR PARLE A MYPULS PAR SON CONNECTEUR (MCP)

https://mypuls.app/api/v1/mcp accepte la cle API ordinaire du site en
Bearer (essaye le 23/12/2026) : list_team_members, set_team_member_access…
Avant, la planche du Mac notait chaque clic et attendait qu'une session
Claude ouverte fasse la coupure ; ici le clic agit tout de suite.

COUPER = GARDER UNE PERMISSION SANS CHAT, PAS RETIRER L'ACCES

Un membre a zero droit disparait de la page Equipe et set_team_member_access
ne sait plus le remettre : il faut le reinviter par e-mail, que le MCP ne
montre pas (vu le 22/12 avec Aade). On pose donc PERMS_COUPE (« Chat -
Revenu individuel », qui n'ouvre aucun chat) et on garde ses droits d'avant
dans data/acces_mypuls.json, rendus tels quels a la remise. MyPuls
n'envoie pas d'e-mail pour ce changement (would_email_member: false).

JAMAIS TOUCHES : Amelia_xoxo MYM (769, « un truc completement a part »,
22/12) et Lia (3992, « tu touches pas du tout »). Les admins de l'equipe et
les cles API : MyPuls refuse de toute facon.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import safe_json

DATA = Path(__file__).resolve().parent / "data"
FICHIER = DATA / "acces_mypuls.json"
URL_MCP = "https://mypuls.app/api/v1/mcp"

COMPTES_INTOUCHABLES = {769: "Amelia_xoxo MYM", 3992: "Lia"}
PERMS_COUPE = ["MESSAGING_MONEY"]
PERMS_ADMIN = {"TEAM_ACCESS", "TEAM_ACCESS_SCOPED"}
#: Le « chat standard » donne a un compte jamais ouvert (planche du 22/12).
PERMS_CHAT = ["MESSAGING", "MESSAGING_FAN_INFO", "MESSAGING_GROUPS",
              "MESSAGING_INBOX_SETTINGS", "MESSAGING_MONEY", "MESSAGING_SCHEDULE"]
CACHE_EQUIPE_S = 60
JOURNAL_MAX = 2000

_VERROU = threading.RLock()
_cache: Dict[str, Any] = {"t": 0.0, "membres": {}, "comptes": {}, "comptes_t": 0.0}


# ------------------------------------------------------------ MyPuls ----

def mcp(nom: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Un outil du connecteur MyPuls. Rend le structuredContent ou {"erreur"}."""
    import requests
    import mypuls
    tok = mypuls.api_token()
    if not tok:
        return {"erreur": "aucune clé API MyPuls"}
    h = dict(mypuls._entetes_api(tok))
    h["Accept"] = "application/json, text/event-stream"
    h["Content-Type"] = "application/json"
    corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": nom, "arguments": args}}
    try:
        r = requests.post(URL_MCP, headers=h, json=corps, timeout=90)
    except Exception as ex:
        return {"erreur": "MyPuls ne répond pas (%s)" % type(ex).__name__}
    t = r.text or ""
    try:
        d = json.loads(t[t.find("{"):t.rfind("}") + 1])
    except ValueError:
        return {"erreur": "HTTP %s, réponse illisible" % r.status_code}
    if d.get("error"):
        return {"erreur": str(d["error"].get("message") or d["error"])[:300]}
    res = d.get("result") or {}
    if res.get("isError"):
        txt = " ".join(c.get("text", "") for c in res.get("content") or [])
        return {"erreur": txt[:300] or "refusé"}
    return res.get("structuredContent") or {}


def comptes(force: bool = False) -> Dict[int, Dict[str, Any]]:
    """creator_id -> {nom, plateforme}. Les comptes changent rarement : 1 h.
    force : relu tout de suite (le panneau « + » d'Outfits et Scripts : sans
    ça, une créatrice reconnectée à MyPuls n'y apparaissait qu'une heure après)."""
    if not force and _cache["comptes"] and time.time() - _cache["comptes_t"] < 3600:
        return _cache["comptes"]
    out: Dict[int, Dict[str, Any]] = {}
    offset = 0
    while True:
        d = mcp("list_creators", {"offset": offset} if offset else {})
        if "erreur" in d:
            if out:
                break
            raise RuntimeError("comptes MyPuls : " + d["erreur"])
        for c in d.get("creators") or []:
            pf = (c.get("platform") or "").lower()
            out[int(c["id"])] = {"nom": str(c.get("pseudo") or c["id"]),
                                 "plateforme": "MYM" if pf == "mym" else "OF" if pf == "onlyfans" else pf.upper()}
        offset += len(d.get("creators") or [])
        if not d.get("has_more") or not d.get("creators"):
            break
    _cache.update(comptes=out, comptes_t=time.time())
    return out


def equipe(force: bool = False) -> Dict[int, Dict[str, Any]]:
    """user_id -> {name, accounts: {creator_id: [permissions]}, admin, presence}."""
    with _VERROU:
        if not force and _cache["membres"] and time.time() - _cache["t"] < CACHE_EQUIPE_S:
            return _cache["membres"]
    d = mcp("list_team_members", {"presence_days": 7, "with_catalog": False,
                                  "include_invitations": False})
    if "erreur" in d:
        raise RuntimeError("liste de l'équipe MyPuls : " + d["erreur"])
    out = {}
    for m in d.get("members") or []:
        acc = {int(a["creator_id"]): list(a.get("permissions") or []) for a in m.get("accounts") or []}
        perms = set(m.get("permissions") or []).union(*[set(v) for v in acc.values()] or [set()])
        out[int(m["user_id"])] = {
            "name": str(m.get("name") or m["user_id"]),
            "accounts": acc,
            "admin": bool(perms & PERMS_ADMIN),
            "api": str(m.get("name") or "").lower().startswith("api"),
            "presence": m.get("presence") or {},
        }
    with _VERROU:
        _cache.update(t=time.time(), membres=out)
    return out


def _noter_cache(uid: int, cid: int, perms: List[str]) -> None:
    """Le cache suit chaque changement reussi : la page ne relit pas toute
    l'equipe apres chaque clic, et ne montre pas un etat d'il y a 60 s."""
    with _VERROU:
        m = _cache["membres"].get(uid)
        if m is not None:
            m["accounts"][cid] = list(perms)


# ---------------------------------------------------------- jugement ----

def etat_compte(perms: Optional[List[str]]) -> str:
    """« chat », « coupe » (dans l'equipe, sans chat) ou « aucun »."""
    if not perms:
        return "aucun"
    return "chat" if "MESSAGING" in perms else "coupe"


def touchable(info: Dict[str, Any], cid: int) -> Optional[str]:
    """None si on peut couper/remettre ce compte pour ce membre, sinon pourquoi pas."""
    if info.get("api"):
        return "compte API"
    if info.get("admin"):
        return "admin de l'équipe : MyPuls refuse de le modifier"
    if cid in COMPTES_INTOUCHABLES:
        return COMPTES_INTOUCHABLES[cid] + " : on n'y touche pas"
    return None


# --------------------------------------------------------- sauvegarde ----

def _charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("sauvegarde", {})
    d.setdefault("journal", [])
    return d


def sauvegarde(uid: int) -> Dict[int, List[str]]:
    with _VERROU:
        return {int(k): v for k, v in (_charger()["sauvegarde"].get(str(uid)) or {}).items()}


def journal(n: int = 50) -> List[Dict[str, Any]]:
    with _VERROU:
        return list(reversed(_charger()["journal"][-n:]))


def _ecrire(d: Dict[str, Any]) -> None:
    d["journal"] = d["journal"][-JOURNAL_MAX:]
    safe_json.write(FICHIER, d)


# ------------------------------------------------------------ actions ----

def couper(uid: int, cids: Iterable[int], par: str, raison: str) -> Dict[str, Any]:
    """Retire le chat sur ces comptes. Rend {faits, echecs, ignores}."""
    info = equipe().get(uid)
    if info is None:
        return {"faits": [], "echecs": [], "ignores": [], "erreur": "membre inconnu de MyPuls"}
    faits, echecs, ignores = [], [], []
    for cid in cids:
        cid = int(cid)
        pourquoi = touchable(info, cid)
        avant = info["accounts"].get(cid)
        if pourquoi:
            ignores.append({"creator_id": cid, "raison": pourquoi})
            continue
        if etat_compte(avant) != "chat":
            continue                       # deja sans chat : rien a faire, rien a garder
        # Un appel par compte : si MyPuls en refuse un, les autres passent
        # quand meme, et on sait exactement lequel rendre.
        r = mcp("set_team_member_access", {"user_id": uid, "creator_ids": [cid],
                                           "permissions": PERMS_COUPE})
        with _VERROU:
            d = _charger()
            if "erreur" in r:
                echecs.append({"creator_id": cid, "erreur": r["erreur"]})
            else:
                d["sauvegarde"].setdefault(str(uid), {})[str(cid)] = avant
                faits.append(cid)
                _noter_cache(uid, cid, PERMS_COUPE)
            d["journal"].append({"le": time.time(), "action": "couper", "user_id": uid,
                                 "nom": info["name"], "creator_id": cid, "par": par, "raison": raison,
                                 "ok": "erreur" not in r, "erreur": r.get("erreur", "")})
            _ecrire(d)
    return {"faits": faits, "echecs": echecs, "ignores": ignores}


def remettre(uid: int, cids: Iterable[int], par: str, raison: str = "") -> Dict[str, Any]:
    """Rend ses droits d'avant a chaque compte (le chat standard s'il n'y en a pas)."""
    info = equipe().get(uid)
    if info is None:
        return {"faits": [], "echecs": [], "ignores": [], "erreur": "membre inconnu de MyPuls"}
    garde = sauvegarde(uid)
    faits, echecs, ignores = [], [], []
    for cid in cids:
        cid = int(cid)
        pourquoi = touchable(info, cid)
        if pourquoi:
            ignores.append({"creator_id": cid, "raison": pourquoi})
            continue
        if etat_compte(info["accounts"].get(cid)) == "chat":
            continue
        # Sans droits gardes : le chat standard, AJOUTE a ce qu'il a deja sur
        # ce compte (des stats, par exemple), pour ne rien lui retirer.
        perms = garde.get(cid) or sorted(set(info["accounts"].get(cid) or []) | set(PERMS_CHAT))
        r = mcp("set_team_member_access", {"user_id": uid, "creator_ids": [cid], "permissions": perms})
        with _VERROU:
            d = _charger()
            if "erreur" in r:
                echecs.append({"creator_id": cid, "erreur": r["erreur"]})
            else:
                (d["sauvegarde"].get(str(uid)) or {}).pop(str(cid), None)
                if not d["sauvegarde"].get(str(uid)):
                    d["sauvegarde"].pop(str(uid), None)
                faits.append(cid)
                _noter_cache(uid, cid, perms)
            d["journal"].append({"le": time.time(), "action": "remettre", "user_id": uid,
                                 "nom": info["name"], "creator_id": cid, "par": par, "raison": raison,
                                 "ok": "erreur" not in r, "erreur": r.get("erreur", "")})
            _ecrire(d)
    return {"faits": faits, "echecs": echecs, "ignores": ignores}


def comptes_coupables(info: Dict[str, Any]) -> List[int]:
    """Les comptes ou ce membre a le chat et ou l'on peut le lui retirer."""
    return [cid for cid, p in info["accounts"].items()
            if etat_compte(p) == "chat" and not touchable(info, cid)]
