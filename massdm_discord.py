# -*- coding: utf-8 -*-
"""massdm_discord.py — 📣・mass-dm : les mass DM programmes, pour les chatteurs.

Proprietaire, 26/12/2026 (dicte) : « cree un truc qui s'appelle mass DM : tous
les mass DM qui sont programmes ; ca previent les chatteurs quand est-ce que le
mass DM va partir, et la liste incluse et la liste exclue ». Il remplace le
salon 【📈】mass-dm, rempli a la main et supprime par lui le meme jour.

- un tableau par plateforme, modifie sur place : les sept jours a venir ;
- « Script en cours » : la liste ou les chatteurs rangent un fan en plein script ;
  un envoi MYM qui ne l'exclut pas est signale ;
- un message ALERTE_MIN avant chaque depart, retire une heure apres.

UNE LISTE QUE L'ON N'A PAS PU LIRE N'EST PAS « AUCUNE » : None = « non indique ».
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "massdm_discord.json"
SALON = "📣・mass-dm"
LECTEURS = ("CHATTER OF", "CHETTER MYM", "MANAGER OF", "MANAGER MYM", "MANAGEW CHETTEW", "BOSS")
NOMS = {"OF": "OnlyFans", "MYM": "MYM"}
COULEURS = {"OF": 0x00AFE8, "MYM": 0x2A8CF4}
ALERTE_MIN = 10
RETRAIT_MIN = 60
RELECTURE_S = 600
HORIZON_J = 7

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[massdm-discord] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("messages", "alertes", "prevus"):
        d.setdefault(k, {})
    return d


def _propre(t: Any) -> str:
    return " ".join(str(t or "").split()).replace("`", "").replace("*", "").replace("_", "\\_")


def _listes(x: Dict[str, Any], plat: str) -> str:
    x = {**x, "source": "OnlyFans" if plat == "OF" else "MyPuls"}

    def dit(v, vide):
        return f"non indiqué par {x['source']}" if v is None else _propre(v)[:200] or vide
    public = f"{_propre(x['public'])} · " if x.get("public") else ""
    texte = f"✅ Inclus : {public}{dit(x.get('inclus'), 'aucune liste, tout le monde' if not public else 'aucune liste')}"
    texte += f"\n⛔ Exclus : {dit(x.get('exclus'), 'personne')}"
    # MyPuls dit les groupes exclus, OnlyFans non : on ne previent que si on sait
    if x.get("exclus") is not None and "script en cours" not in x["exclus"].lower():
        texte += "\n⚠️ « Script en cours » n’est pas exclue"
    return texte + ("\n💬 Conversations en cours exclues" if x.get("conversations") else "")


def _quand(x: Dict[str, Any]) -> datetime:
    return datetime.fromisoformat(x["le"])


def tableau(plat: str, prevus: List[Dict[str, Any]], maintenant: datetime) -> Dict[str, Any]:
    import suivi_shifts as sv
    texte, jour, trop = "", "", 0
    fin = maintenant + timedelta(days=HORIZON_J)
    for x in sorted((x for x in prevus if maintenant < _quand(x) <= fin), key=_quand):
        q = _quand(x)
        bloc = "" if f"{q:%Y%m%d}" == jour else f"\n### {sv.JOURS[q.weekday()].capitalize()} {q:%d/%m}\n"
        bloc += f"🕐 **{q:%Hh%M}** · **{_propre(x['nom'])}**{' · SFS' if x.get('sfs') else ''}\n{_listes(x, plat)}\n"
        if len(texte) + len(bloc) > 3900 or trop:
            trop += 1
            continue
        jour = f"{q:%Y%m%d}"
        texte += bloc
    if trop:
        texte += f"… et {trop} autre(s) plus tard"
    return {"embeds": [{"title": f"Mass DM programmés · {NOMS[plat]}", "color": COULEURS[plat],
                        "description": texte.strip() or "Aucun mass DM programmé."}], "allowed_mentions": {"parse": []}}


def alerte(plat: str, x: Dict[str, Any], maintenant: datetime) -> Dict[str, Any]:
    q = _quand(x)
    dans = max(1, round((q - maintenant).total_seconds() / 60))
    return {"embeds": [{"title": f"⏰ Mass DM {_propre(x['nom'])} {plat} dans {dans} min ({q:%Hh%M})", "color": 0xF59E0B,
                        "description": _listes(x, plat) + (f"\n-# {_propre(x['texte'])[:150]}" if x.get("texte") else "")}],
            "allowed_mentions": {"parse": []}}


def installer(parent: Optional[str]) -> str:
    import pointage_discord as pt
    d = etat()
    if d.get("salon"):
        return d["salon"]
    gid = pt.guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    c, moi = pt._api("GET", "/users/@me")
    if c != 200 or not str((moi or {}).get("id") or "").isdigit():
        raise RuntimeError(f"identité du bot illisible ({c})")
    ids = [i for i in (pt._id_role(n) for n in LECTEURS) if i]
    if not ids:
        raise RuntimeError("rôles du serveur illisibles")
    corps = {"name": SALON, "type": 0, "permission_overwrites":
             [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
             + [{"id": i, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)} for i in ids]
             + [{"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]}
    if parent:
        corps["parent_id"] = parent
    c, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
    if c not in (200, 201) or not isinstance(s, dict):
        raise RuntimeError(f"création de {SALON} refusée ({c})")
    d["salon"] = str(s["id"])
    safe_json.write(str(ETAT), d)
    return d["salon"]


def un_tour(lire: Callable[[], Dict[str, Optional[List[Dict[str, Any]]]]], maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """Appele chaque minute par le site ; MyPuls n'est relu que toutes les 10 min.

    lire() -> {"OF": [{id, le, nom, texte, sfs, public, inclus, exclus}] | None, "MYM": ...}
    None = lecture ratee : la derniere connue reste."""
    import envois_discord as ed
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    parent = ed.etat()["salons"].get("categorie")
    if not etat().get("salon") and not parent:
        return {}                                   # la categorie arrive avec envois_discord
    salon = installer(parent)
    bilan: Dict[str, Any] = {"alertes": 0}
    if now.timestamp() - float(etat().get("lu") or 0) >= RELECTURE_S:
        lu = lire()                                 # hors verrou : MyPuls peut etre lent
        with _VERROU:
            d = etat()
            d["lu"] = now.timestamp()
            d["prevus"].update({p: L for p, L in lu.items() if L is not None})
            safe_json.write(str(ETAT), d)
    with _VERROU:
        d = etat()
        for plat in NOMS:
            if plat not in d["prevus"]:
                continue
            corps = tableau(plat, d["prevus"][plat], now)
            vieux, empreinte = d["messages"].get(plat) or {}, repr(corps)
            if vieux.get("id") and vieux.get("empreinte") == empreinte:
                continue
            code, r = 404, None
            if vieux.get("id"):
                code, r = pt._api("PATCH", f"/channels/{salon}/messages/{vieux['id']}", json=corps)
            if code == 404:
                code, r = pt._api("POST", f"/channels/{salon}/messages", json=corps)
            if code not in (200, 201) or not isinstance(r, dict):
                raise RuntimeError(f"Discord refuse le tableau {plat} ({code})")
            d["messages"][plat] = {"id": str(r["id"]), "empreinte": empreinte}
            safe_json.write(str(ETAT), d)
            bilan[plat] = "posé"
        for plat in NOMS:
            for x in d["prevus"].get(plat) or []:
                cle, reste = f"{plat}|{x['id']}|{x['le']}", (_quand(x) - now).total_seconds() / 60
                if cle in d["alertes"] or not 0 < reste <= ALERTE_MIN:
                    continue
                code, r = pt._api("POST", f"/channels/{salon}/messages", json=alerte(plat, x, now))
                if code not in (200, 201) or not isinstance(r, dict):
                    dire("alerte", f"alerte refusée par Discord ({code})")
                    continue                        # retentee dans une minute
                d["alertes"][cle] = {"id": str(r["id"]), "le": x["le"]}
                safe_json.write(str(ETAT), d)       # tout de suite : un redemarrage la reposterait
                bilan["alertes"] += 1
        for cle, a in list(d["alertes"].items()):
            if now >= datetime.fromisoformat(a["le"]) + timedelta(minutes=RETRAIT_MIN):
                if pt._api("DELETE", f"/channels/{salon}/messages/{a['id']}")[0] in (200, 204, 404):
                    d["alertes"].pop(cle)
                    safe_json.write(str(ETAT), d)
    return bilan
