"""text_pool.py - Bibliotheque de textes (Names, Usernames, Bios, CTAs).

Pools de textes a piocher pour les VAs (display names, usernames Insta,
bios de profil, story CTAs). Chaque entree peut etre marquee comme
utilisee par une identite specifique.

Stockage : data/text_pool.json
Structure :
{
    "names":     [{"id": "uuid", "text": "...", "used_by": null|"<identity>", "added_at": "ISO"}],
    "usernames": [...],
    "bios":      [...],
    "ctas":      [...]
}
"""
from __future__ import annotations

import functools
import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
import safe_json

DATA_DIR = Path("data")
POOL_FILE = DATA_DIR / "text_pool.json"

# Categories supportees (utilises comme cles json et tab IDs)
CATEGORIES = ("names", "usernames", "bios", "ctas")

CATEGORY_META = {
    "names": {
        "label": "Names",
        "icon": "👤",
        "color": "#3b82f6",
        "placeholder": "Sophie Martin",
        "desc": "Display names (nom affiche sur le profil Insta)",
        "max_len": 50,
    },
    "usernames": {
        "label": "Usernames",
        "icon": "@",
        "color": "#a855f7",
        "placeholder": "sophie_mtn22",
        "desc": "Handles @ pour le compte Instagram",
        "max_len": 30,
    },
    "bios": {
        "label": "Bios",
        "icon": "📝",
        "color": "#22c55e",
        "placeholder": "21 · 🇫🇷 · DM me",
        "desc": "Bios de profil Insta (max 150 char)",
        "max_len": 150,
    },
    "ctas": {
        "label": "CTAs",
        "icon": "📲",
        "color": "#f59e0b",
        "placeholder": "Lien dans la bio 💋",
        "desc": "Textes call-to-action pour story / posts",
        "max_len": 200,
    },
}


_VERROU = threading.RLock()


def _d_un_seul_tenant(f):
    """Lire, changer, ecrire : une demande a la fois. « Supprimer » envoie une
    demande par texte coche, toutes ensemble : chacune relisait le fichier
    d'avant les autres et le reecrivait. Sur 12 textes supprimes, 11 revenaient
    (mesure du 31/12/2026)."""
    @functools.wraps(f)
    def tenu(*a, **k):
        with _VERROU:
            return f(*a, **k)
    return tenu


def _load() -> Dict[str, Any]:
    if not POOL_FILE.exists():
        return {c: [] for c in CATEGORIES}
    try:
        data = safe_json.load_or_prev(POOL_FILE)
        for c in CATEGORIES:
            if c not in data:
                data[c] = []
        return data
    except Exception:
        return {c: [] for c in CATEGORIES}


def _save(data: Dict[str, Any]):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(POOL_FILE, json.dumps(data, indent=2, ensure_ascii=False))


def list_entries(category: str, only_available: bool = False,
                 identity: Optional[str] = None) -> List[Dict[str, Any]]:
    """identity : None = tout ; "" = entrées SANS identité (pool commun) ;
    "<ident>" = entrées assignées à cette identité (onglets Bios/CTA du site)."""
    if category not in CATEGORIES:
        return []
    items = _load().get(category, [])
    if only_available:
        items = [x for x in items if not x.get("used_by")]
    if identity is not None:
        ident = (identity or "").strip().lower()
        if ident:
            items = [x for x in items if (x.get("identity") or "").lower() == ident]
        else:
            items = [x for x in items if not x.get("identity")]
    return items


def norm_texte(t: str) -> str:
    """Forme normalisee servant a reconnaitre un doublon : minuscules, sans
    ponctuation ni emoji, espaces ecrases. « Viens voir ! 🔥 » et « viens
    voir » sont le MEME texte — avant, seule l'egalite au caractere pres
    comptait et les doublons passaient a travers."""
    import re as _re
    import unicodedata as _ud
    t = _ud.normalize("NFKC", str(t or "")).lower()
    t = _re.sub(r"[^0-9a-zà-ÿ\s]", " ", t)
    return _re.sub(r"\s+", " ", t).strip()


@_d_un_seul_tenant
def add_entry(category: str, text: str, identity: str = "") -> Dict[str, Any]:
    """Ajoute une entree au pool (identity optionnelle : onglets par identité
    du site ; vide = pool commun, comme avant). Retourne l entry ou l erreur."""
    if category not in CATEGORIES:
        return {"ok": False, "error": "categorie invalide"}
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "vide"}
    max_len = CATEGORY_META[category]["max_len"]
    if len(text) > max_len:
        text = text[:max_len]
    identity = (identity or "").strip().lower()
    data = _load()
    # Dedupe : skip si meme texte deja present POUR LA MEME identite
    # (deux models peuvent volontairement avoir le meme CTA).
    cible = norm_texte(text)
    for e in data[category]:
        if (e.get("identity") or "").lower() != identity:
            continue
        if e.get("text") == text or (cible and norm_texte(e.get("text")) == cible):
            return {"ok": False, "error": "already_exists", "entry": e}
    entry = {
        "id": uuid.uuid4().hex[:12],
        "text": text,
        "used_by": None,
        "added_at": datetime.utcnow().isoformat(timespec="seconds"),
    }
    if identity:
        entry["identity"] = identity
    data[category].append(entry)
    _save(data)
    return {"ok": True, "entry": entry}


def add_bulk(category: str, raw_text: str, identity: str = "") -> Dict[str, Any]:
    """Bulk add : prend du texte multi-ligne et ajoute chaque ligne non vide."""
    if category not in CATEGORIES:
        return {"ok": False, "error": "categorie invalide"}
    lines = [l.strip() for l in (raw_text or "").splitlines()]
    added = 0
    dupes = 0
    for line in lines:
        if not line:
            continue
        res = add_entry(category, line, identity=identity)
        if res.get("ok"):
            added += 1
        elif res.get("error") == "already_exists":
            dupes += 1
    return {"ok": True, "added": added, "duplicates": dupes}


@_d_un_seul_tenant
def delete_entry(category: str, entry_id: str) -> bool:
    if category not in CATEGORIES:
        return False
    data = _load()
    before = len(data[category])
    data[category] = [x for x in data[category] if x.get("id") != entry_id]
    if len(data[category]) != before:
        _save(data)
        return True
    return False


@_d_un_seul_tenant
def mark_used(category: str, entry_id: str, identity: str) -> bool:
    """Marque une entree comme utilisee par une identite (ou None pour reset)."""
    if category not in CATEGORIES:
        return False
    data = _load()
    for e in data[category]:
        if e.get("id") == entry_id:
            e["used_by"] = (identity or "").strip() or None
            if e["used_by"]:
                e["used_at"] = datetime.utcnow().isoformat(timespec="seconds")
            _save(data)
            return True
    return False


def pick_next(category: str) -> Optional[Dict[str, Any]]:
    """Renvoie la premiere entree non utilisee (FIFO)."""
    for e in list_entries(category, only_available=True):
        return e
    return None


def stats() -> Dict[str, Any]:
    """Stats par categorie : total, available, used."""
    data = _load()
    out: Dict[str, Any] = {}
    for c in CATEGORIES:
        items = data.get(c, [])
        used = sum(1 for x in items if x.get("used_by"))
        out[c] = {
            "total": len(items),
            "used": used,
            "available": len(items) - used,
        }
    return out
