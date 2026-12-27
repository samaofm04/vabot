# -*- coding: utf-8 -*-
"""onlychat_mcp.py — parler à OnlyChat par son connecteur officiel.

Adresse : https://mcp.only-chat.ai/mcp, en JSON-RPC, une clé « oc_live_… »
faite par le propriétaire de l'organisation (Account › API Keys). Le client de
l'extension (extension-onlychat-ia/mcp.js) parle au même endroit.

Ce fichier ne sait rien de la page Scripts : il garde la clé, respecte les
limites (120 lectures et 30 écritures par minute et par clé) et traduit les
réponses. Les réponses n'ont pas de schéma publié : la lecture accepte donc
les deux formes connues (mediaIds du connecteur, mediaFiles + mediaOrder de
l'application) au lieu d'en supposer une.
"""
from __future__ import annotations

import collections
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

URL = "https://mcp.only-chat.ai/mcp"
FICHIER_CLE = Path(__file__).resolve().parent / "data" / "scripts_site" / "cle.json"

#: En dessous des vraies limites : l'extension du Mac peut servir la même clé.
LECTURES_MIN, ECRITURES_MIN = 90, 24
_LIT = ("get_", "list_", "count_")
_PASSAGES: Dict[str, collections.deque] = {"lit": collections.deque(), "ecrit": collections.deque()}
_VERROU = threading.Lock()

RYTHMES = ("instant", "few", "normal", "many")


class Erreur(RuntimeError):
    """Ce qu'OnlyChat a répondu, en clair. `code` : 401 = clé refusée ;
    0 = pas de réponse du tout (une écriture a pu passer quand même)."""

    def __init__(self, texte: str, code: int = 400):
        super().__init__(texte)
        self.code = code


# --------------------------------------------------------------- la clé ----

def fiche_cle() -> Dict[str, Any]:
    d = safe_json.load_cached(FICHIER_CLE, {})
    return d if isinstance(d, dict) else {}


def cle() -> str:
    return str(fiche_cle().get("cle") or "").strip()


def enregistrer_cle(valeur: str, par: str) -> int:
    """Essaie la clé sur la liste des models AVANT de la garder : une clé mal
    copiée n'écrase pas une clé qui marche. Rend le nombre de models vues."""
    v = (valeur or "").strip()
    if v.lower().startswith("bearer "):
        v = v[7:].strip()
    if not re.fullmatch(r"oc_live_[A-Za-z0-9_\-]{8,200}", v):
        raise Erreur("Clé mal copiée : elle commence par oc_live_ et n'a pas d'espace.")
    vus = createurs(cle_=v)
    FICHIER_CLE.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(FICHIER_CLE, {"cle": v, "le": time.time(), "par": par or ""}, backup=False):
        raise Erreur("La clé n'a pas pu être écrite sur le serveur.")
    try:
        os.chmod(FICHIER_CLE, 0o600)
    except OSError:
        pass
    return len(vus)


# ------------------------------------------------------------- l'appel ----

def _attendre(genre: str) -> None:
    limite = LECTURES_MIN if genre == "lit" else ECRITURES_MIN
    while True:
        with _VERROU:
            q, t = _PASSAGES[genre], time.time()
            while q and t - q[0] > 60:
                q.popleft()
            if len(q) < limite:
                q.append(t)
                return
            reste = 60 - (t - q[0]) + .05
        time.sleep(min(reste, 5))


def _poster(cle_: str, corps: Dict[str, Any]) -> Tuple[int, str]:
    """Le seul endroit qui sort sur le réseau : les tests le remplacent."""
    import requests
    r = requests.post(URL, json=corps, timeout=60, headers={
        "Authorization": "Bearer " + cle_, "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"})
    # sans ça, requests lit le flux en latin-1 et abîme les accents et emojis
    return r.status_code, r.content.decode("utf-8", "replace")


def _json_du_texte(t: str) -> Any:
    """La réponse arrive en JSON simple ou en flux « data: … »."""
    t = t.strip()
    if t.startswith("{"):
        return json.loads(t)
    for ligne in reversed(t.splitlines()):
        if ligne.startswith("data:") and "{" in ligne:
            return json.loads(ligne[5:].strip())
    raise ValueError("réponse sans JSON")


def appeler(outil: str, args: Dict[str, Any], cle_: Optional[str] = None) -> Any:
    k = cle_ or cle()
    if not k:
        raise Erreur("La clé OnlyChat n'est pas encore posée.", 401)
    lecture = outil.startswith(_LIT)
    corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": outil, "arguments": args}}
    # une lecture se retente ; une écriture jamais : elle ferait deux scripts
    for essai in range(3 if lecture else 1):
        _attendre("lit" if lecture else "ecrit")
        try:
            code, texte = _poster(k, corps)
        except Exception as ex:                                    # noqa: BLE001
            if lecture and essai < 2:
                time.sleep(1 + essai)
                continue
            raise Erreur(f"OnlyChat ne répond pas ({type(ex).__name__}).", 0)
        if code in (429, 502, 503, 504) and lecture and essai < 2:
            time.sleep(3 * (essai + 1))
            continue
        break
    try:
        d = _json_du_texte(texte)
    except ValueError:
        raise Erreur(f"Réponse illisible d'OnlyChat (HTTP {code}).", 0 if code >= 500 else code)
    if d.get("error"):
        raise Erreur(str(d["error"].get("message") or d["error"])[:400], code if code >= 400 else 400)
    res = d.get("result") or {}
    dit = "\n".join(str(c.get("text") or "") for c in res.get("content") or [] if isinstance(c, dict))
    if res.get("isError"):
        m = re.search(r"Error (\d{3})", dit)
        n = int(m.group(1)) if m else 400
        if n == 401:
            raise Erreur("OnlyChat refuse la clé : elle est fausse ou elle a été retirée.", 401)
        raise Erreur(re.sub(r"^Error \d{3} \([^)]*\):\s*", "", dit)[:400] or "OnlyChat a refusé.", n)
    if res.get("structuredContent") is not None:
        return res["structuredContent"]
    try:
        return json.loads(dit)
    except ValueError:
        return {"texte": dit}


# ------------------------------------------------- lire les réponses ----

def liste(d: Any, *noms: str) -> List[Dict[str, Any]]:
    """La liste d'une réponse, sous l'un des `noms`, `data`, `items`… Sinon la
    première liste d'objets rencontrée."""
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict)]
    if not isinstance(d, dict):
        return []
    for n in (*noms, "data", "items", "results"):
        if isinstance(d.get(n), list):
            return [x for x in d[n] if isinstance(x, dict)]
    for n in (*noms, "data", "result"):
        if isinstance(d.get(n), dict):
            return liste(d[n], *noms)
    for v in d.values():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return [x for x in v if isinstance(x, dict)]
    return []


def objet(d: Any, *noms: str) -> Dict[str, Any]:
    """L'objet d'une réponse : lui-même s'il a un id, sinon sous un nom."""
    if isinstance(d, dict):
        if d.get("id") and not any(isinstance(d.get(n), dict) for n in noms):
            return d
        for n in (*noms, "data", "result", "item"):
            if isinstance(d.get(n), dict):
                return objet(d[n], *noms)
    return {}


def pages(outil: str, args: Dict[str, Any], *noms: str, cle_: Optional[str] = None, maximum: int = 20) -> List[Dict[str, Any]]:
    out, vus = [], set()
    for i in range(maximum):
        lot = liste(appeler(outil, {**args, "pageIndex": i, "pageSize": 100}, cle_), *noms)
        neufs = [x for x in lot if x.get("id") not in vus]
        vus.update(x.get("id") for x in neufs)
        out += neufs
        if len(lot) < 100 or not neufs:
            return out
    print(f"[onlychat] {outil} : plus de {maximum * 100} lignes, la suite n'est pas lue", flush=True)
    return out


def createurs(cle_: Optional[str] = None) -> List[Dict[str, Any]]:
    out = []
    for c in pages("list_creators", {"platform": "all"}, "creators", cle_=cle_):
        out.append({"id": str(c.get("id") or ""), "nom": str(c.get("name") or c.get("username") or c.get("id")),
                    "plateforme": str(c.get("platform") or "").lower(), "ia": bool(c.get("aiEnabled"))})
    return [c for c in out if c["id"]]


def facteur(plateforme: str) -> int:
    """MYM compte en centimes (500 = 5,00 €), OnlyFans en dollars."""
    return 100 if plateforme == "mym" else 1


def _prix(v: Any, f: int) -> float:
    try:
        return round(float(v or 0) / f, 2)
    except (TypeError, ValueError):
        return 0.0


def _medias(d: Dict[str, Any]) -> List[Dict[str, str]]:
    """Les médias dans l'ordre d'envoi. mediaOrder d'abord : mediaFiles sort
    dans le désordre de la base."""
    la = [str(x.get("id") if isinstance(x, dict) else x) for x in d.get("mediaFiles") or d.get("mediaIds") or d.get("medias") or []]
    ordre = [str(x) for x in d.get("mediaOrder") or []]
    ids = [x for x in ordre if x in la or not la] + [x for x in la if x not in ordre]
    return [{"src": "oc", "id": x} for x in ids if x and x != "None"]


def script(d: Dict[str, Any], plateforme: str) -> Dict[str, Any]:
    """Un script d'OnlyChat, dans la forme du site (prix en euros ou dollars)."""
    f = facteur(plateforme)
    etapes = []
    for i, e in enumerate(sorted(d.get("steps") or [], key=lambda x: x.get("order") if isinstance(x.get("order"), (int, float)) else 0)):
        apres = [{"id": str(p.get("id") or ""), "texte": str(p.get("text") or ""), "delai": int(p.get("delaySeconds") if p.get("delaySeconds") is not None else 30),
                  "medias": _medias(p)}
                 for p in sorted(e.get("postMessages") or [], key=lambda x: x.get("order") or 0)]
        etapes.append({
            "id": str(e.get("id") or ""), "message": str(e.get("message") or ""), "avant": str(e.get("preMediaText") or ""),
            "prix": _prix(e.get("price"), f), "promo": bool(e.get("hasDiscount")), "prix_promo": _prix(e.get("discountedPrice"), f),
            "medias": _medias(e), "apres": apres,
            "rythme": e.get("approxMessagesToNextStep") if e.get("approxMessagesToNextStep") in RYTHMES else "normal",
            "suite": bool(e.get("autoAdvanceAfterPaid")),
            "attendre": True if e.get("waitBeforeVideo") is None else bool(e.get("waitBeforeVideo"))})
    dossier = d.get("folderId") or (d.get("folder") or {}).get("id")
    return {"oc_id": str(d.get("id") or ""), "nom": str(d.get("name") or ""), "description": str(d.get("description") or ""),
            "strict": bool(d.get("strictCooldownAfterFullBuy")), "heures": float(d.get("scriptTimeoutHours") or 1.5),
            "depensiers": bool(d.get("hiddenBelowFirstTier")), "etapes": etapes,
            "actif": bool(d.get("isActive")), "premier": bool(d.get("firstScriptToUse")), "ordre": d.get("sendOrder"),
            "dossier": str(dossier) if dossier else "", "groupe": str(d.get("scriptGroupId") or ""),
            "cree": str(d.get("createdAt") or ""), "maj": str(d.get("updatedAt") or "")}


def pour_envoi(s: Dict[str, Any], plateforme: str) -> Dict[str, Any]:
    """L'inverse de script() : ce qu'attendent create_script et update_script.
    Les médias doivent déjà être ceux d'OnlyChat ; les messages réservés au
    site (entre, debut, fin) ne sont pas lus ici, donc ne partent jamais."""
    f = facteur(plateforme)

    def prix(v):
        return round(v * 100) if f == 100 else round(v, 2)
    etapes = []
    for i, e in enumerate(s["etapes"]):
        x = {"message": e["message"], "preMediaText": e["avant"], "price": prix(e["prix"]), "hasDiscount": bool(e["promo"]),
             "discountedPrice": prix(e["prix_promo"]) if e["promo"] else 0, "order": i,
             "mediaIds": [m["id"] for m in e["medias"]], "approxMessagesToNextStep": e["rythme"],
             "autoAdvanceAfterPaid": bool(e["suite"]), "waitBeforeVideo": bool(e["attendre"]), "postMessages": []}
        if e.get("id"):
            x["id"] = e["id"]
        for j, p in enumerate(e["apres"]):
            y = {"order": j, "text": p["texte"], "delaySeconds": int(p["delai"]), "mediaIds": [m["id"] for m in p["medias"]]}
            if p.get("id"):
                y["id"] = p["id"]
            x["postMessages"].append(y)
        etapes.append(x)
    return {"name": s["nom"], "description": s["description"], "strictCooldownAfterFullBuy": bool(s["strict"]),
            "scriptTimeoutHours": s["heures"], "steps": etapes}


def media(d: Dict[str, Any]) -> Dict[str, Any]:
    """Un média d'OnlyChat. `mym` : les numéros qui peuvent être celui de MYM,
    pour reconnaître le même média dans le vault MyPuls."""
    numeros, adresses = [], []

    def voir(v, k=""):
        if isinstance(v, dict):
            for a, b in v.items():
                voir(b, a)
        elif isinstance(v, list):
            for b in v[:10]:
                voir(b, k)
        elif isinstance(v, (str, int)) and not isinstance(v, bool):
            t = str(v)
            if re.search(r"id$", k, re.I) and re.fullmatch(r"\d{6,}", t):
                numeros.append(t)
            if t.startswith("https://"):
                adresses.append((0 if re.search(r"thumb|preview|squar|small|poster", k, re.I) else 1, t))
    voir(d)
    t = str(d.get("type") or d.get("mediaType") or "").lower()
    return {"id": str(d.get("id") or ""), "type": "video" if "vid" in t else "audio" if "aud" in t or "voice" in t else "photo",
            "duree": d.get("duration") or "", "description": str(d.get("description") or ""),
            "vignette": sorted(adresses, key=lambda x: x[0])[0][1] if adresses else "", "mym": sorted(set(numeros)),
            "etat": str(d.get("mymStatus") or "")}
