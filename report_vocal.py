# -*- coding: utf-8 -*-
"""report_vocal.py — Chaque jour : le vocal de Boya et des managers chatting.

Proprietaire, 23/12/2026 (dicte) : « un webhook pour Boya et les managers
chatter : combien de temps en partage d'ecran, combien de temps en vocal avec le
micro allume, micro coupe. Un report par jour. »

COMMENT ON LE SAIT : Siri demande a Discord, chaque minute, l'etat vocal de chacun
(GET /guilds/…/voice-states/<id>, essaye le 23/12 : 200 en vocal, 404 sinon).
Aucun programme branche sur Discord. Sonder plutot qu'ecouter les entrees et
sorties se repare tout seul apres un redemarrage (voir cogs/presenceshift).

LA JOURNEE VA DE 02H A 02H, comme le planning : le shift 20h-02h reste entier.
Le report part juste apres 02h ; un report rate est retente, trois jours durant.

MICRO COUPE : coupe par lui, par le serveur, ou casque coupe. Le partage d'ecran
se compte a part : on partage micro allume comme coupe.

LE TEMPS NON LU EST DIT : redemarrage ou Discord en panne, la minute n'est
comptee pour personne, et le report annonce sur combien de temps il porte.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

DATA = Path(__file__).resolve().parent / "data"
DOSSIER = DATA / "report_vocal"
ETAT = DATA / "report_vocal.json"
SALON = "🎙️・report-vocal"
#: boya02_0, et bigmeech0679_70778 : meme nom affiche (« Bigmeech ») et memes
#: roles, releves le 23/12/2026. N'en suivre qu'un l'aurait dit absent.
BOYA = ("1311915771651428402", "1574740676275609642")
ROLES = ("MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM")
LECTEURS = ("BOSS",)
#: Deux passages plus espaces : entre les deux on ne regardait pas.
TROU_S = 180
CACHE_GENS_S = 600
RATTRAPAGE_J = 3
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")

_DIT: Dict[str, str] = {}
_gens: Dict[str, Any] = {"t": 0.0, "liste": []}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[report-vocal] {texte}", flush=True)


def jour_de(m: datetime) -> str:
    return (m - timedelta(hours=2)).date().isoformat()


def bornes(jour: str) -> Tuple[datetime, datetime]:
    import pointage_discord as pt
    debut = datetime.fromisoformat(jour).replace(hour=2, tzinfo=pt._zone())
    return debut, debut + timedelta(days=1)


def suivis() -> List[Dict[str, str]]:
    """Boya, puis qui porte un role de manager chatting."""
    import pointage_discord as pt
    if _gens["liste"] and time.time() - _gens["t"] < CACHE_GENS_S:
        return _gens["liste"]
    code, lot = pt._api("GET", f"/guilds/{pt.guilde()}/members?limit=1000")
    if code != 200 or not isinstance(lot, list):
        dire("membres", f"membres illisibles ({code})")
        return _gens["liste"]                           # la derniere liste connue vaut mieux que personne
    dire("membres", "")
    noms = pt.roles()
    out = []
    for m in lot:
        u = m.get("user") or {}
        uid = str(u.get("id") or "")
        if u.get("bot") or not (uid in BOYA or {noms.get(str(r), "").strip().upper() for r in m.get("roles") or []} & set(ROLES)):
            continue
        out.append({"uid": uid, "nom": "Boya" if uid in BOYA else str(u.get("global_name") or u.get("username") or "?")})
    _gens.update(t=time.time(), liste=out)
    return out


def _fichier(jour: str) -> Path:
    return DOSSIER / f"{jour}.json"


def charger(jour: str) -> Dict[str, Any]:
    d = safe_json.load(_fichier(jour), None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("lu_s", 0)
    d.setdefault("gens", {})
    return d


def compter(d: Dict[str, Any], gens: List[Dict[str, str]], etats: Dict[str, Any], ecart: float, now: float) -> None:
    """Ajoute `ecart` secondes. etats[uid] : l'etat vocal, None s'il n'est pas
    en vocal ; absent du dictionnaire si Discord n'a pas repondu."""
    d["lu_s"] += ecart
    for g in gens:
        x = d["gens"].setdefault(g["uid"], {"vocal_s": 0, "micro_s": 0, "coupe_s": 0, "ecran_s": 0, "rate_s": 0})
        x["nom"] = g["nom"]
        if g["uid"] not in etats:
            x["rate_s"] += ecart
            continue
        v = etats[g["uid"]]
        if not v:
            continue
        coupe = any(v.get(k) for k in ("mute", "deaf", "self_mute", "self_deaf", "suppress"))
        x["vocal_s"] += ecart
        x["coupe_s" if coupe else "micro_s"] += ecart
        if v.get("self_stream"):
            x["ecran_s"] += ecart
        x.setdefault("de", now)
        x["a"] = now


def _bloc(uid: str, x: Dict[str, Any]) -> str:
    import pointage_discord as pt

    def hm(ts):
        return pt._hm(datetime.fromtimestamp(ts, pt._zone()))

    tete = f"**{x.get('nom') or '?'}** · <@{uid}>"
    rate = f"\n-# ⚠️ {pt._duree(x['rate_s'])} non mesurées" if x.get("rate_s", 0) >= 300 else ""
    if x["vocal_s"] < 60:
        return f"{tete}\nPas venu en vocal{rate}"
    return (f"{tete}\n🎧 En vocal **{pt._duree(x['vocal_s'])}** · de {hm(x['de'])} à {hm(x['a'])}\n"
            f"🎙️ Micro allumé **{pt._duree(x['micro_s'])}** · 🔇 Micro coupé **{pt._duree(x['coupe_s'])}**\n"
            f"🖥️ Partage d’écran **{pt._duree(x['ecran_s'])}**{rate}")


def composer(jour: str, d: Dict[str, Any]) -> Dict[str, Any]:
    import pointage_discord as pt
    j = datetime.fromisoformat(jour)
    debut, fin = bornes(jour)
    total = (fin - debut).total_seconds()
    pied = "Journée de 02h à 02h"
    if d["lu_s"] < total * 0.97:
        pied += f" · mesuré pendant {pt._duree(d['lu_s'])} sur 24h"
    # Ses comptes venus en vocal ; aucun : une seule ligne « pas venu ».
    siens = [(u, d["gens"][u]) for u in BOYA if u in d["gens"]]
    boya = [(u, x) for u, x in siens if x["vocal_s"] >= 60] or siens[:1]
    autres = sorted(((u, x) for u, x in d["gens"].items() if u not in BOYA), key=lambda ux: -ux[1]["vocal_s"])
    embeds = []
    if boya:
        embeds.append({"title": "🎙️ Boya", "color": 0xF59E0B, "description": "\n\n".join(_bloc(u, x) for u, x in boya)})
    embeds.append({"title": "🎙️ Managers chatting", "color": 0x3B82F6,
                   "description": "\n\n".join(_bloc(u, x) for u, x in autres)[:4000] or "Aucun manager sur le serveur."})
    embeds[-1]["footer"] = {"text": pied}
    return {"content": f"## Report vocal · {JOURS[j.weekday()]} {j.day} {MOIS[j.month - 1]}", "embeds": embeds,
            "allowed_mentions": {"parse": []}}


def publier(jour: str) -> None:
    import pointage_discord as pt
    import pointage_managers as pm
    e = safe_json.load(ETAT, None)
    e = e if isinstance(e, dict) else {}
    corps = composer(jour, charger(jour))
    code, r = (pt._api("POST", f"/channels/{e['salon']}/messages", json=corps) if e.get("salon") else (404, None))
    if code == 404:                                     # premier report, ou salon supprime
        e["salon"] = pm.salon_prive(SALON, LECTEURS)
        safe_json.write(ETAT, e)
        code, r = pt._api("POST", f"/channels/{e['salon']}/messages", json=corps)
    if code not in (200, 201):
        raise RuntimeError(f"report du {jour} refusé par Discord ({code})")
    e["publies"] = (e.get("publies") or [])[-30:] + [jour]
    safe_json.write(ETAT, e)
    print(f"[report-vocal] report du {jour} publié", flush=True)


def un_tour(maintenant: Optional[datetime] = None) -> None:
    """Appele chaque minute par le site."""
    import pointage_discord as pt
    import pointage_managers as pm
    m = pt._maintenant(maintenant)
    now, jour, gid = m.timestamp(), jour_de(m), pt.guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    e = safe_json.load(ETAT, None)
    e = e if isinstance(e, dict) else {}
    if not e.get("salon"):                              # tout de suite, pas a 02h : une erreur se voit de jour
        e["salon"] = pm.salon_prive(SALON, LECTEURS)
        safe_json.write(ETAT, e)
    gens = suivis()
    etats: Dict[str, Any] = {}
    refus = set()
    for g in gens:
        code, v = pt._api("GET", f"/guilds/{gid}/voice-states/{g['uid']}")
        if code == 200 and isinstance(v, dict):
            etats[g["uid"]] = v if v.get("channel_id") else None
        elif code == 404 and (v or {}).get("code") == 10065:    # « Unknown Voice State » : pas en vocal
            etats[g["uid"]] = None
        else:
            refus.add(code)
    dire("etats", f"état vocal illisible pour {len(gens) - len(etats)} personne(s) ({sorted(refus)})" if refus else "")
    d = charger(jour)
    ecart = now - float(d.get("lu_a") or now)
    d["lu_a"] = now
    compter(d, gens, etats, ecart if 0 < ecart <= TROU_S else 0, now)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    safe_json.write(_fichier(jour), d)
    for k in range(RATTRAPAGE_J, 0, -1):
        vieux = (datetime.fromisoformat(jour) - timedelta(days=k)).date().isoformat()
        if vieux not in (e.get("publies") or []) and _fichier(vieux).exists():
            publier(vieux)
