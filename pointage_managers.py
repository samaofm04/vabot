# -*- coding: utf-8 -*-
"""pointage_managers.py — Le pointage des managers chatting, avec « Je suis là ».

Proprietaire, 23/12/2026 (dicte) : « un debut de shift pour les managers chatter
egalement, avec un bouton qu'ils doivent cliquer toutes les 10 minutes ; s'il y
en a qui partent en pause et tout. C'est juste la pour etre sur que le mec, il
travaille. »

- 🕐・pointage-managers : Arrivee, ✅ Je suis la, Pause, Reprise, Depart. Vu des
  managers, qui n'y ecrivent pas ;
- 📡・suivi-managers : chaque evenement, et un tableau en direct repose en bas.
  Vu des BOSS seulement : c'est eux que ca renseigne.

LES 10 MINUTES partent du dernier signe de vie (n'importe quel bouton). Passe
RAPPEL_S, le manager est mentionne dans le salon de pointage avec le bouton ;
GRACE_S plus tard sans clic, le suivi dit « ne repond pas ». Un nouveau rappel
remplace le precedent toutes les 10 min. Sans reponse pendant ABANDON_S, le shift
se clot tout seul a son dernier signe de vie, et les rappels s'arretent.

LE TEMPS DE TRAVAIL ne compte pas ses pauses, ni ses silences : un silence part
du dernier signe de vie, des que GRACE_S est depassee.

En pause : aucun rappel. Les managers ont des heures libres (pas de shift au
planning) : ni retard ni avance ici, a la difference de pointage_discord.

Siri poste, les clics arrivent sur /discord/interactions (prefixe « ptm: »).
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "pointage_managers.json"
JOURNAL = DATA / "pointage_managers"
PREFIXE = "ptm:"
RAPPEL_S = 10 * 60
GRACE_S = 5 * 60
ABANDON_S = 60 * 60
#: Un arret du site ne doit pas passer pour un silence du manager.
TROU_S = 4 * 60

ROLES = ("MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM")
LECTEURS_SUIVI = ("BOSS",)
CATEGORIE = "⏱️ POINTAGE"
SALONS = {"pointage": "🕐・pointage-managers", "suivi": "📡・suivi-managers"}
BOUTONS = {"arrivee": ("🟢", "Arrivée", 3), "la": ("✅", "Je suis là", 1), "pause": ("⏸️", "Pause", 2),
           "reprise": ("▶️", "Reprise", 2), "depart": ("🔴", "Départ", 4)}
COULEURS = {"arrivee": 0x22C55E, "pause": 0xF59E0B, "reprise": 0x3B82F6, "depart": 0xEF4444,
            "silence": 0xEF4444, "retour": 0x22C55E, "abandon": 0x6B7280}

#: L'etat seulement, jamais pendant un appel a Discord : un clic doit repondre
#: en moins de 3 s, meme si les rappels partent au meme moment.
_VERROU = threading.RLock()
_VERROU_SUIVI = threading.Lock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[pointage-managers] {texte}", flush=True)


def _hm(ts: float) -> str:
    import pointage_discord as pt
    return pt._hm(datetime.fromtimestamp(ts, pt._zone()))


def _duree(s: float) -> str:
    import pointage_discord as pt
    return pt._duree(s)


def etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT, None)
    d = d if isinstance(d, dict) else {}
    for k in ("salons", "messages", "presences"):
        d.setdefault(k, {})
    return d


def _noter(evt: Dict[str, Any]) -> None:
    import pointage_discord as pt
    jour = datetime.fromtimestamp(evt["ts"], pt._zone()).date().isoformat()
    p = JOURNAL / f"{jour}.json"
    d = safe_json.load(p, None)
    d = d if isinstance(d, dict) else {"jour": jour, "evenements": []}
    d["evenements"].append(evt)
    JOURNAL.mkdir(parents=True, exist_ok=True)
    safe_json.write(p, d)


# ─── un clic ─────────────────────────────────────────────────────────────────

def _travail(p: Dict[str, Any], jusqua: float) -> int:
    return int(max(0, jusqua - p["arrivee"] - p.get("pauses_s", 0) - p.get("silences_s", 0)))


def _bilan(p: Dict[str, Any]) -> str:
    t = f"{_duree(p['travail_s'])} de travail"
    if p.get("pauses_s", 0) >= 60:
        t += f", {_duree(p['pauses_s'])} de pause"
    if p.get("silences_s", 0) >= 60:
        t += f", {_duree(p['silences_s'])} sans réponse"
    if p.get("rappels"):
        t += f" · {p['repondus']}/{p['rappels']} rappels répondus"
    return t


def pointer(action: str, uid: str, nom: str, now: float) -> Dict[str, Any]:
    """Applique un clic. Rend {"ok", "texte", "evts": [...], "rappel": message a
    retirer}. Aucun appel a Discord ici : testable tel quel."""
    def non(texte):
        return {"ok": False, "texte": texte, "evts": [], "rappel": ""}

    with _VERROU:
        d = etat()
        p = d["presences"].get(uid) or {}
        statut = p.get("statut") or "parti"
        evts: List[Dict[str, Any]] = []

        def evt(quoi, **plus):
            evts.append({"ts": now, "uid": uid, "nom": nom, "action": quoi, **plus})

        if action != "arrivee" and statut == "parti":
            return non("Tu n’es pas en poste : clique d’abord sur **Arrivée**.")
        if action == "arrivee":
            if statut != "parti":
                return non(f"Tu es déjà en poste depuis **{_hm(p['arrivee'])}**.")
            p = {"nom": nom, "statut": "en_poste", "arrivee": now, "vu": now, "depuis": now, "pauses_s": 0, "silences_s": 0,
                 "rappels": 0, "repondus": 0}
            evt("arrivee")
            texte = (f"🟢 Arrivée notée à **{_hm(now)}**. Clique sur **✅ Je suis là** toutes les "
                     f"{RAPPEL_S // 60} minutes : je te mentionne ici quand c’est l’heure.")
        else:
            if action == "reprise" and statut != "pause":
                return non("Tu n’es pas en pause.")
            if action == "pause" and statut == "pause":
                return non("Tu es déjà en pause : clique sur **Reprise** en revenant.")
            if action == "la" and statut == "pause":
                return non("Tu es en pause : clique sur **Reprise** en revenant.")
            if statut == "en_poste":
                if p.get("silence"):
                    muet = int(now - p["depuis"])
                    p["silences_s"] += muet
                    evt("retour", silence_s=muet)
                elif p.get("rappel_le"):
                    p["repondus"] += 1
                p.pop("silence", None)
            if action == "la":
                texte = f"✅ Noté à **{_hm(now)}**. Prochain clic vers **{_hm(now + RAPPEL_S)}**."
            elif action == "pause":
                p.update(statut="pause", pause_debut=now)
                evt("pause")
                texte = f"⏸️ Pause notée à **{_hm(now)}**. Pas de rappel pendant ta pause ; clique sur **Reprise** en revenant."
            elif action == "reprise":
                duree = int(now - p.pop("pause_debut"))
                p.update(statut="en_poste", pauses_s=p["pauses_s"] + duree)
                evt("reprise", pause_s=duree)
                texte = f"▶️ Reprise notée à **{_hm(now)}** (pause de {_duree(duree)})."
            elif action == "depart":
                if statut == "pause":
                    p["pauses_s"] += int(now - p.pop("pause_debut"))
                p.update(statut="parti", depart=now, travail_s=_travail(p, now))
                evt("depart", bilan=_bilan(p))
                texte = f"🔴 Départ noté à **{_hm(now)}** · {_bilan(p)}. Merci !"
            else:
                return non("Bouton inconnu.")
        # « vu » : son dernier clic. « depuis » : d'ou comptent les 10 min ;
        # il avance aussi quand le rappel n'a pas pu lui etre envoye.
        p.update(nom=nom, vu=now, depuis=now)
        p.pop("rappel_le", None)
        rappel = str(p.pop("rappel_msg", "") or "")
        d["presences"][uid] = p
        safe_json.write(ETAT, d)
        for e in evts:
            _noter(e)
    return {"ok": True, "texte": texte, "evts": evts, "rappel": rappel}


# ─── les messages ────────────────────────────────────────────────────────────

def ligne(e: Dict[str, Any]) -> str:
    qui, t = f"<@{e['uid']}>", _hm(e["ts"])
    return {
        "arrivee": f"🟢 {qui} commence à **{t}**",
        "pause": f"⏸️ {qui} part en pause à **{t}**",
        "reprise": f"▶️ {qui} reprend à **{t}** · pause de {_duree(e.get('pause_s') or 0)}",
        "depart": f"🔴 {qui} part à **{t}** · {e.get('bilan') or ''}",
        "silence": f"⚠️ {qui} **ne répond pas** · dernier clic à {_hm(e.get('vu') or e['ts'])}",
        "retour": f"✅ {qui} répond de nouveau à **{t}** · {_duree(e.get('silence_s') or 0)} sans réponse",
        "abandon": f"⚫ {qui} sans réponse depuis {_duree(ABANDON_S)} : shift clos à son dernier clic, "
                   f"**{_hm(e.get('vu') or e['ts'])}** · {e.get('bilan') or ''}",
    }[e["action"]]


def tableau(now: float) -> Dict[str, Any]:
    poste, muets, pause = [], [], []
    for uid, p in sorted(etat()["presences"].items(), key=lambda kv: kv[1].get("arrivee") or 0):
        if p.get("statut") == "pause":
            pause.append(f"<@{uid}> depuis {_hm(p['pause_debut'])}")
        elif p.get("statut") == "en_poste":
            r = f" · {p['repondus']}/{p['rappels']} rappels répondus" if p.get("rappels") else ""
            (muets if p.get("silence") else poste).append(
                f"<@{uid}> depuis {_hm(p['arrivee'])} · dernier clic {_hm(p['vu'])}{r}")
    champs = [{"name": f"{t} ({len(l)})", "value": "\n".join(l)[:1024] or "Personne", "inline": False}
              for t, l in (("🟢 En poste", poste), ("⚠️ Ne répond pas", muets), ("⏸️ En pause", pause))]
    return {"title": "📡 En direct · Managers", "color": 0xEF4444 if muets else 0x22C55E if poste else 0x6B7280,
            "fields": champs, "footer": {"text": f"Mis à jour à {_hm(now)}"}}


def _boutons(*lesquels: str) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": [{"type": 2, "style": BOUTONS[a][2], "label": BOUTONS[a][1],
                                        "emoji": {"name": BOUTONS[a][0]}, "custom_id": PREFIXE + a}
                                       for a in lesquels]}]


def _message_pointage() -> Dict[str, Any]:
    return {"embeds": [{"title": "🕐 Pointage · Managers", "color": 0x3B82F6, "description": (
        "**🟢 Arrivée** en commençant\n"
        f"**✅ Je suis là** toutes les {RAPPEL_S // 60} minutes : tu es mentionné ici quand c’est l’heure\n"
        "**⏸️ Pause** quand tu t’absentes, **▶️ Reprise** en revenant\n"
        "**🔴 Départ** quand tu as fini")}], "components": _boutons(*BOUTONS)}


# ─── Discord ─────────────────────────────────────────────────────────────────

def installer() -> None:
    """Cree les deux salons et pose les boutons, s'ils manquent. Leve sinon."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if all(d["salons"].get(k) for k in SALONS) and d["messages"].get("boutons"):
            return
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur YouLab AGENCY introuvable")
        code, lot = pt._api("GET", f"/guilds/{gid}/channels")
        if code != 200 or not isinstance(lot, list):
            raise RuntimeError(f"salons illisibles ({code})")
        c, moi = pt._api("GET", "/users/@me")
        moi = str((moi or {}).get("id") or "") if c == 200 and isinstance(moi, dict) else ""
        cat = next((x for x in lot if x.get("type") == 4 and x.get("name") == CATEGORIE), None)
        for cle, noms_roles in (("pointage", LECTEURS_SUIVI + ROLES), ("suivi", LECTEURS_SUIVI)):
            if d["salons"].get(cle):
                continue
            s = next((x for x in lot if x.get("type") == 0 and x.get("name") == SALONS[cle]), None)
            if not s:
                droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
                for r in noms_roles:
                    rid = pt._id_role(r)
                    if not rid:
                        dire(f"role{r}", f"rôle {r} introuvable : il ne verra pas {SALONS[cle]}")
                        continue
                    droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
                if moi.isdigit():
                    droits.append({"id": moi, "type": 1, "deny": "0",
                                   "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY)})
                corps = {"name": SALONS[cle], "type": 0, "permission_overwrites": droits}
                if cat:
                    corps["parent_id"] = str(cat["id"])
                code, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
                if code not in (200, 201) or not isinstance(s, dict):
                    raise RuntimeError(f"création de {SALONS[cle]} refusée ({code})")
                print(f"[pointage-managers] {SALONS[cle]} créé ({s['id']})", flush=True)
            d["salons"][cle] = str(s["id"])
            safe_json.write(ETAT, d)
        if not d["messages"].get("boutons"):
            code, m = pt._api("POST", f"/channels/{d['salons']['pointage']}/messages", json=_message_pointage())
            if code not in (200, 201) or not isinstance(m, dict):
                raise RuntimeError(f"boutons non posés ({code})")
            d["messages"]["boutons"] = str(m["id"])
            safe_json.write(ETAT, d)


def _suivre(evts: List[Dict[str, Any]], now: float) -> None:
    """Les evenements, puis le tableau repose en bas. Sans evenement (un simple
    « Je suis la ») le tableau est seulement modifie : rien ne defile."""
    import pointage_discord as pt
    with _VERROU_SUIVI:
        d = etat()
        sid, vieux = d["salons"].get("suivi"), d["messages"].get("tableau")
        if not sid:
            return
        corps = {"embeds": [tableau(now)], "allowed_mentions": {"parse": []}}
        if not evts and vieux:
            code, _ = pt._api("PATCH", f"/channels/{sid}/messages/{vieux}", json=corps)
            if code == 200:
                return
        for e in evts:
            code, _ = pt._api("POST", f"/channels/{sid}/messages", json={
                "embeds": [{"description": ligne(e), "color": COULEURS[e["action"]]}], "allowed_mentions": {"parse": []}})
            if code not in (200, 201):
                print(f"[pointage-managers] suivi non posté ({code}) : {ligne(e)}", flush=True)
        if vieux:
            pt._api("DELETE", f"/channels/{sid}/messages/{vieux}")
        code, m = pt._api("POST", f"/channels/{sid}/messages", json=corps)
        with _VERROU:
            d = etat()
            d["messages"]["tableau"] = str(m["id"]) if code in (200, 201) and isinstance(m, dict) else ""
            safe_json.write(ETAT, d)


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Un clic ; None si ce n'est pas le sien."""
    cid = str((p.get("data") or {}).get("custom_id") or "")
    if p.get("type") != 3 or not cid.startswith(PREFIXE):
        return None
    import pointage_discord as pt
    import verif_discord as vd

    def rep(texte):
        return {"type": 4, "data": {"content": texte, "flags": 64}}

    membre = p.get("member") or {}
    u = membre.get("user") or {}
    uid = str(u.get("id") or "")
    action = cid[len(PREFIXE):]
    if action not in BOUTONS or str(p.get("channel_id") or "") != etat()["salons"].get("pointage"):
        return rep("Bouton inconnu.")
    noms = pt.roles()
    miens = {noms.get(str(r), "").strip().upper() for r in membre.get("roles") or []}
    if not uid.isdigit() or not miens & set(ROLES):
        return rep("Ce pointage est pour les managers chatting.")
    now = pt._maintenant().timestamp()
    nom = str(membre.get("nick") or u.get("global_name") or u.get("username") or "?")
    r = pointer(action, uid, nom, now)
    if r["ok"]:
        def suite():
            if r["rappel"]:
                pt._api("DELETE", f"/channels/{p.get('channel_id')}/messages/{r['rappel']}")
            _suivre(r["evts"], now)
        vd._EN_FOND(suite)
    return rep(r["texte"])


# ─── chaque minute ───────────────────────────────────────────────────────────

def un_tour(now: Optional[float] = None) -> List[Dict[str, Any]]:
    """Les rappels, les silences, les shifts abandonnes. Appele chaque minute."""
    import pointage_discord as pt
    installer()
    now = now or pt._maintenant().timestamp()
    evts: List[Dict[str, Any]] = []
    a_rappeler: List[str] = []
    a_retirer: List[str] = []
    with _VERROU:
        d = etat()
        salon = d["salons"]["pointage"]
        trou = now - float(d.get("tour") or now)
        d["tour"] = now
        for uid, p in d["presences"].items():
            if p.get("statut") != "en_poste":
                continue
            if trou > TROU_S:
                # Le site etait arrete : personne n'a pu cliquer ni etre rappele.
                p["depuis"] = max(p["depuis"], now - RAPPEL_S)
                p.pop("rappel_le", None)
            muet = now - p["depuis"]
            if muet >= ABANDON_S:
                p["silences_s"] += int(muet)
                p.update(statut="parti", depart=p["depuis"], travail_s=_travail(p, now))
                evts.append({"ts": now, "uid": uid, "nom": p["nom"], "action": "abandon", "vu": p["vu"], "bilan": _bilan(p)})
                a_retirer.append(p.pop("rappel_msg", ""))
                p.pop("silence", None)
                p.pop("rappel_le", None)
                continue
            if muet >= RAPPEL_S + GRACE_S and not p.get("silence"):
                p["silence"] = True
                evts.append({"ts": now, "uid": uid, "nom": p["nom"], "action": "silence", "vu": p["vu"]})
            if muet >= RAPPEL_S and now - float(p.get("rappel_le") or 0) >= RAPPEL_S:
                a_rappeler.append(uid)
        safe_json.write(ETAT, d)
        for e in evts:
            _noter(e)
    for uid in a_rappeler:
        code, m = pt._api("POST", f"/channels/{salon}/messages", json={
            "content": f"<@{uid}> toujours là ? Clique sur le bouton.",
            "components": _boutons("la", "pause", "depart"), "allowed_mentions": {"users": [uid]}})
        mid = str(m["id"]) if code in (200, 201) and isinstance(m, dict) else ""
        with _VERROU:
            d = etat()
            p = d["presences"][uid]
            if p.get("statut") != "en_poste" or now - p["depuis"] < RAPPEL_S:
                a_retirer.append(mid)                   # il a clique pendant l'envoi
            elif mid:
                a_retirer.append(p.get("rappel_msg") or "")
                p.update(rappel_le=now, rappel_msg=mid, rappels=p["rappels"] + 1)
                dire("rappel", "")
            else:
                # Pas prevenu : ce temps ne lui est pas compte en silence.
                dire("rappel", f"rappel refusé par Discord ({code})")
                p["depuis"] = now - RAPPEL_S
            safe_json.write(ETAT, d)
    for mid in a_retirer:
        if mid:
            pt._api("DELETE", f"/channels/{salon}/messages/{mid}")
    if evts or not d["messages"].get("tableau"):
        _suivre(evts, now)
    return evts
