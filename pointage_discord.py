# -*- coding: utf-8 -*-
"""pointage_discord.py — Le pointage des chatteurs sur YouLab AGENCY.

Proprietaire, 22/12/2026 : « cree sur le serveur un salon OF et un salon MYM
pointage, avec plusieurs boutons, et un salon suivi OF et un autre MYM [...] un
truc suivi qui me montre en direct l'arrivee du chatteur, sa pause et quand il
part. »

- 🕐・début-fin-de-shift : UN SEUL salon pour les deux equipes, un message avec
  quatre boutons (Arrivee, Pause, Reprise, Depart). Visible des chatteurs
  (roles CHATTER OF / CHETTER MYM) et de leurs managers ; personne n'y ecrit.
  Le marche vient du role ; celui qui a les deux choisit en arrivant.
  Proprietaire, 26/12/2026 : « tu l'appelles debut, fin de shift [...] juste
  un truc avec un menu [...] on peut pas ecrire dans ce salon ». Avant : un
  salon par marche, en double des salons ou l'on ecrivait debut / fin.
- 📡・suivi-of / 📡・suivi-mym : quatre tableaux par jour, un par shift
  (suivi_shifts). Visible des managers du marche (et des admins).

C'EST SIRI QUI FAIT TOUT, SANS PROGRAMME BRANCHE SUR DISCORD. Les clics
arrivent sur /discord/interactions (web_upload), comme ceux des autres
modules : aucun bot de plus sur le serveur des chatteurs. Le bot principal n'y
est pas, volontairement : il y lancerait toute la machinerie des VA.

Les salons ne se creent que si Siri a « Gerer les salons » sur le serveur : il
n'y a ete invite qu'avec « Gerer les roles ». installer() le dit au lieu
d'echouer en silence, et le site reessaie tout seul toutes les 5 minutes.
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

PREFIXE = "ptg:"
#: Les noms du serveur des chatteurs, en minuscules : LA liste, que
#: web_upload reprend aussi. Une liste FERMEE, jamais un prefixe (« YouLab
#: AGENCY THREADS » commence pareil). Le serveur a ete renomme « POLE
#: CHATTING FR » (constate le 27/12/2026) : sans ce nom, le site ne le
#: trouvait plus — ni membres, ni roles, ni photos, et le pointage disait
#: « pas relie ».
NOMS_GUILDE = ("pole chatting fr", "youlab agency", "youl4b agency", "youlab chatting", "youl4b chatting")
FUSEAU = "Europe/Paris"
DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER_ETAT = DATA_DIR / "pointage_discord.json"
DOSSIER_JOURNAL = DATA_DIR / "pointage"
FICHIER_ROLES = DATA_DIR / "pointage_roles.json"    # les noms des roles, pour repondre des le redemarrage

MARCHES: Dict[str, Dict[str, Any]] = {
    "OF": {"lib": "OnlyFans", "role": "CHATTER OF", "manager": "MANAGER OF", "couleur": 0x00AFE8,
           "suivi": "📡・suivi-of"},
    "MYM": {"lib": "MYM", "role": "CHETTER MYM", "manager": "MANAGER MYM", "couleur": 0x2A8CF4,
            "suivi": "📡・suivi-mym"},
}
CATEGORIE = "⏱️ POINTAGE"
SALON_POINTAGE = "🕐・début-fin-de-shift"
AUTO = "AUTO"            # le marche des boutons communs : il se lit dans le role
SHIFTS = ("2-8", "8-14", "14-20", "20-2")
AVANT_SHIFT_MIN = 45     # pointer jusqu'a 45 min avant, c'est pointer pour ce shift
TRES_EN_AVANCE_H = 2     # plus tot que ca, c'est un remplacement sur le shift en cours
TOLERANCE_MIN = 5        # au-dela : en retard
ATTENTE_CLIC_S = 1.0     # Discord coupe a 3 s, trajet compris : au-dela, on repond « réfléchit… »
OUBLI_H = 2              # un depart oublie se clot tout seul 2 h apres la fin du shift

ACTIONS = {
    "arrivee": ("🟢", "Arrivée", 3, 0x22C55E),
    "pause": ("⏸️", "Pause", 2, 0xF59E0B),
    "reprise": ("▶️", "Reprise", 1, 0x3B82F6),
    "depart": ("🔴", "Départ", 4, 0xEF4444),
}

# permissions Discord
VIEW, SEND, EMBED, HISTORY, MANAGE_CHANNELS, ADMIN = 1 << 10, 1 << 11, 1 << 14, 1 << 16, 1 << 4, 1 << 3

_VERROU = threading.RLock()
_VERROU_ROLES = threading.Lock()    # a part : _VERROU est tenu pendant des appels a Discord (installer)
_CACHE: Dict[str, Any] = {"gid": None, "gid_ts": 0.0, "roles": None, "roles_ts": 0.0}


def _zone():
    from zoneinfo import ZoneInfo
    return ZoneInfo(FUSEAU)


def _maintenant(m: Optional[datetime] = None) -> datetime:
    return (m or datetime.now(_zone())).astimezone(_zone())


def _hm(dt: datetime) -> str:
    return dt.astimezone(_zone()).strftime("%Hh%M")


def _duree(s: float) -> str:
    m = int(max(0, s) // 60)
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else f"{m} min"


def _api(methode: str, chemin: str, **kw):
    import verif_discord as _vd
    gid = guilde()
    return _vd.api(methode, chemin, gid=gid, **kw)


# ─── le serveur et ses roles ─────────────────────────────────────────────────

def guilde() -> Optional[str]:
    """L'identifiant de YouLab AGENCY, vu par un des bots sans programme."""
    with _VERROU:
        if _CACHE["gid"] and time.time() - _CACHE["gid_ts"] < 3600:
            return _CACHE["gid"]
    try:
        import verif_discord as _vd
        for b in _vd.bots():
            if not b.get("pret"):
                continue
            code, gs = _vd._http(b, "GET", "/users/@me/guilds")
            if code != 200 or not isinstance(gs, list):
                continue
            for g in gs:
                if " ".join(str(g.get("name") or "").lower().split()) in NOMS_GUILDE:
                    with _VERROU:
                        _CACHE.update(gid=str(g["id"]), gid_ts=time.time(), perms=int(g.get("permissions") or 0))
                    return str(g["id"])
    except Exception:                                   # noqa: BLE001
        pass
    return None


def roles(force: bool = False) -> Dict[str, str]:
    """{id: nom} des roles du serveur, relus toutes les 10 min.

    Une liste perimee est rendue TOUT DE SUITE et relue en fond. Avant, c'est
    le clic qui la relisait : au changement de shift plusieurs chatteurs
    cliquent ensemble, Discord freine ces lectures (jusqu'a 10 s d'attente
    chacune, voir verif_discord._http) et coupe un clic au bout de 3 s —
    « L'application n'a pas répondu à temps » (chatteurs, 30/12/2026).
    Gardee aussi sur disque : sinon le premier clic apres chaque redemarrage
    l'attendait encore."""
    with _VERROU_ROLES:
        if not force and _CACHE["roles"] is None:
            d = safe_json.load(str(FICHIER_ROLES), default=None)
            if isinstance(d, dict) and d:
                _CACHE.update(roles={str(k): str(v) for k, v in d.items()}, roles_ts=0.0)
        connus = _CACHE["roles"]
        frais = time.time() - _CACHE["roles_ts"] < 600
        relire = not force and bool(connus) and not frais and not _CACHE.get("roles_relit")
        if relire:
            _CACHE["roles_relit"] = True        # une seule relecture a la fois
    if force or not connus:
        return _lire_roles()
    if relire:
        def relecture():
            try:
                _lire_roles()
            finally:
                _CACHE["roles_relit"] = False
        import verif_discord as _vd
        _vd._EN_FOND(relecture)
    return connus


def _lire_roles() -> Dict[str, str]:
    """La liste chez Discord ; la derniere connue s'il ne repond pas."""
    gid = guilde()
    code, lot = _api("GET", f"/guilds/{gid}/roles") if gid else (0, None)
    if code != 200 or not isinstance(lot, list):
        return _CACHE["roles"] or {}
    res = {str(r["id"]): str(r.get("name") or "") for r in lot}
    with _VERROU_ROLES:
        change = res != _CACHE["roles"]
        _CACHE.update(roles=res, roles_ts=time.time())
        if change or not FICHIER_ROLES.exists():
            safe_json.write(str(FICHIER_ROLES), res)
    return res


def _id_role(nom: str) -> Optional[str]:
    for i, n in roles().items():
        if n.strip().upper() == nom.upper():
            return i
    return None


def shift_du_role(nom: str) -> Optional[str]:
    """« 20h-02h » -> « 20-2 » ; None pour un role qui n'est pas un shift."""
    m = re.fullmatch(r"\s*(\d{1,2})\s*h?\s*[-–]\s*(\d{1,2})\s*h?\s*", str(nom or ""), re.I)
    if not m:
        return None
    s = f"{int(m.group(1))}-{int(m.group(2))}"
    return s if s in SHIFTS else None


def bornes(jour: str, shift: str) -> Tuple[datetime, datetime]:
    h1, h2 = [int(x) for x in shift.split("-")]
    debut = datetime.fromisoformat(jour).replace(hour=h1, tzinfo=_zone())
    return debut, debut + timedelta(hours=((h2 - h1) % 24) or 24)


def shift_de(maintenant: datetime, shifts_roles: List[str]) -> Tuple[str, str]:
    """(jour, shift) que ce pointage ouvre. Les shifts de ses roles d'abord ;
    un shift qui commence dans moins de AVANT_SHIFT_MIN passe avant celui qui
    se termine (19h30 : on pointe pour 20h-2h, pas pour 14h-20h)."""
    candidats = []
    for sh in (shifts_roles or SHIFTS):
        for decal in (-1, 0, 1):
            jour = (maintenant.date() + timedelta(days=decal)).isoformat()
            debut, fin = bornes(jour, sh)
            if debut - timedelta(minutes=AVANT_SHIFT_MIN) <= maintenant < fin:
                candidats.append((debut, jour, sh))
    if not candidats and shifts_roles:
        # Tres en avance (18h30 pour 20h-2h) : c'est SON shift qu'il ouvre, pas
        # celui des autres, ou il passerait pour 4 h en retard.
        for sh in shifts_roles:
            for decal in (0, 1):
                jour = (maintenant.date() + timedelta(days=decal)).isoformat()
                debut, _ = bornes(jour, sh)
                if maintenant < debut <= maintenant + timedelta(hours=TRES_EN_AVANCE_H):
                    candidats.append((debut, jour, sh))
        if candidats:
            return min(candidats)[1:]
        return shift_de(maintenant, [])
    if not candidats:
        import rapport_managers as _rp
        return _rp.shift_courant(maintenant)
    # le plus recent a commencer (ou sur le point de commencer)
    candidats.sort(key=lambda c: c[0])
    return candidats[-1][1], candidats[-1][2]


# ─── l'etat ──────────────────────────────────────────────────────────────────

def etat() -> Dict[str, Any]:
    d = safe_json.load(str(FICHIER_ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("salons", {})
    d.setdefault("messages", {})
    d.setdefault("presences", {"OF": {}, "MYM": {}})
    for m in MARCHES:
        d["presences"].setdefault(m, {})
    return d


def _ecrire_etat(d: Dict[str, Any]) -> bool:
    return safe_json.write(str(FICHIER_ETAT), d)


def _journal(jour: str, evt: Dict[str, Any]) -> bool:
    p = DOSSIER_JOURNAL / f"{jour}.json"
    d = safe_json.load(str(p), default=None)
    d = d if isinstance(d, dict) else {"jour": jour, "evenements": []}
    d.setdefault("evenements", []).append(evt)
    return safe_json.write(str(p), d)


def journal(jour: str) -> List[Dict[str, Any]]:
    d = safe_json.load(str(DOSSIER_JOURNAL / f"{jour}.json"), default=None)
    return list((d or {}).get("evenements") or []) if isinstance(d, dict) else []


# ─── un clic ─────────────────────────────────────────────────────────────────

def pointer(marche: str, action: str, uid: str, nom: str, roles_membre: List[str],
            maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """Applique un clic. Rend {"ok", "texte" (pour le chatteur), "evt" (pour
    le suivi, si ok)}. Pur : aucune lecture de Discord ici, testable tel quel."""
    now = _maintenant(maintenant)
    shifts_roles = sorted({s for s in (shift_du_role(r) for r in roles_membre) if s},
                          key=SHIFTS.index)
    with _VERROU:
        d = etat()
        p = d["presences"][marche].get(uid) or {}
        avant = p
        # Un depart oublie : le shift est fini depuis OUBLI_H, on le clot. Une
        # arrivee le clot des la fin : c'est un second shift qui commence. Avant,
        # elle etait refusee (« déjà pointé ») et ce shift manquait pour la paye.
        if p.get("statut") in ("en_poste", "pause") and p.get("jour") and p.get("shift"):
            _, fin = bornes(p["jour"], p["shift"])
            if now >= fin + timedelta(hours=0 if action == "arrivee" else OUBLI_H):
                p = dict(p, statut="parti", depart=None, oubli=True)
        statut = p.get("statut") or "parti"
        evt = {"ts": now.timestamp(), "uid": uid, "nom": nom, "marche": marche, "action": action}

        if action == "arrivee":
            if statut in ("en_poste", "pause"):
                return {"ok": False, "texte": f"Tu es déjà pointé depuis **{_hm(datetime.fromtimestamp(p['arrivee'], _zone()))}**."}
            jour, shift = shift_de(now, shifts_roles)
            # Parti a 13h52, revenu a 13h55 : il enchaine sur 14h-20h, meme sans
            # le role de ce shift. Range dans 8h-14h (« 355 min de retard »), son
            # second shift disparaissait du suivi, donc de la paye (30/12/2026).
            if p.get("depart") and (p.get("jour"), p.get("shift")) == (jour, shift):
                jour, shift = shift_de(now, [])
            debut, _ = bornes(jour, shift)
            retard = int((now - debut).total_seconds() // 60)
            p = {"nom": nom, "statut": "en_poste", "jour": jour, "shift": shift,
                 "arrivee": now.timestamp(), "pauses_s": 0, "retard_min": max(0, retard)}
            evt.update(jour=jour, shift=shift, retard_min=max(0, retard))
            avance = int((debut - now).total_seconds() // 60)
            ret = (f"⏰ **{retard} min de retard**" if retard > TOLERANCE_MIN else
                   f"{_duree(avance * 60)} en avance" if avance > 0 else "à l’heure")
            texte = f"🟢 Arrivée notée à **{_hm(now)}** (shift {shift.replace('-', 'h–')}h) · {ret}. Bon shift !"
            if avant.get("statut") in ("en_poste", "pause"):
                texte += (f"\n⚠️ Ton départ du shift {avant['shift'].replace('-', 'h–')}h n’a pas été pointé : "
                          "préviens ton manager.")
        elif action == "pause":
            if statut != "en_poste":
                return {"ok": False, "texte": "Tu n’es pas pointé en poste : clique d’abord sur **Arrivée**."
                        if statut == "parti" else "Tu es déjà en pause : clique sur **Reprise** en revenant."}
            p = dict(p, statut="pause", pause_debut=now.timestamp())
            evt.update(jour=p["jour"], shift=p["shift"])
            texte = f"⏸️ Pause notée à **{_hm(now)}**. Clique sur **Reprise** en revenant."
        elif action == "reprise":
            if statut != "pause":
                return {"ok": False, "texte": "Tu n’es pas en pause."}
            duree = now.timestamp() - float(p.get("pause_debut") or now.timestamp())
            p = dict(p, statut="en_poste", pauses_s=int(p.get("pauses_s") or 0) + int(duree))
            p.pop("pause_debut", None)
            evt.update(jour=p["jour"], shift=p["shift"], pause_s=int(duree))
            texte = f"▶️ Reprise notée à **{_hm(now)}** (pause de {_duree(duree)})."
        elif action == "depart":
            if statut == "parti":
                return {"ok": False, "texte": "Tu n’es pas pointé : rien à clôturer."}
            pauses = int(p.get("pauses_s") or 0)
            if statut == "pause":
                pauses += int(now.timestamp() - float(p.get("pause_debut") or now.timestamp()))
            travail = now.timestamp() - float(p["arrivee"]) - pauses
            _, fin = bornes(p["jour"], p["shift"])
            tot = int((fin - now).total_seconds() // 60)
            p = dict(p, statut="parti", depart=now.timestamp(), pauses_s=pauses, travail_s=int(travail))
            p.pop("pause_debut", None)
            evt.update(jour=p["jour"], shift=p["shift"], travail_s=int(travail), pauses_s=pauses,
                       avance_min=max(0, tot))
            texte = (f"🔴 Départ noté à **{_hm(now)}** · {_duree(travail)} de travail"
                     + (f", {_duree(pauses)} de pause" if pauses >= 60 else "")
                     + (f" · ⚠️ {tot} min avant la fin du shift" if tot > TOLERANCE_MIN else "") + ". Merci !")
        else:
            return {"ok": False, "texte": "Action inconnue."}
        d["presences"][marche][uid] = p
        # Le journal fait la paye : « noté » ne se dit que si c'est ecrit.
        if not _ecrire_etat(d) or not _journal(evt["jour"], evt):
            d["presences"][marche][uid] = avant         # il pourra recliquer
            _ecrire_etat(d)
            print(f"[pointage-discord] {action} de {nom} ({uid}) PAS ENREGISTRÉ : écriture impossible", flush=True)
            return {"ok": False, "texte": "❌ Ton pointage n’a **pas** été enregistré. Reclique dans un instant ; "
                                          "si ça continue, préviens ton manager."}
    return {"ok": True, "texte": texte, "evt": evt}


def _ouvert(p: Dict[str, Any], now: datetime) -> bool:
    """Pointe en ce moment ? (un depart oublie ne compte plus, comme dans pointer)"""
    if p.get("statut") not in ("en_poste", "pause") or not p.get("jour") or not p.get("shift"):
        return False
    return now < bornes(p["jour"], p["shift"])[1] + timedelta(hours=OUBLI_H)


def marche_du_clic(action: str, uid: str, possibles: List[str],
                   maintenant: Optional[datetime] = None) -> Optional[str]:
    """Le marche d'un clic sur les boutons communs ; None s'il faut le
    demander (il a les deux roles et rien ne tranche). Celui ou il est deja
    pointe passe d'abord : sa pause et son depart n'ont pas a etre demandes."""
    if len(possibles) == 1:
        return possibles[0]
    now = _maintenant(maintenant)
    presences = etat()["presences"]
    ouverts = [m for m in possibles if _ouvert(presences[m].get(uid) or {}, now)]
    if len(ouverts) == 1:
        return ouverts[0]
    if not ouverts and action != "arrivee":
        return possibles[0]             # pointe nulle part : pointer() le lui dit
    return None


def _choix_marche(action: str, possibles: List[str]) -> Dict[str, Any]:
    em, lib, _, _ = ACTIONS[action]
    return {"type": 4, "data": {"content": f"{em} **{lib}** : pour quelle équipe ?", "flags": 64, "components": [
        {"type": 1, "components": [{"type": 2, "style": 1, "label": MARCHES[m]["lib"],
                                    "custom_id": f"{PREFIXE}{action}:{m}"} for m in possibles]}]}}


def _prive(charge: Dict[str, Any]) -> bool:
    return bool(int((charge.get("message") or {}).get("flags") or 0) & 64)


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Un clic sur un bouton de pointage ; None si ce n'est pas le sien.

    Discord n'attend que 3 s. Le pointage se fait dans un fil : pret en
    ATTENTE_CLIC_S (le cas normal), il est rendu directement ; sinon on
    accuse reception (« réfléchit… ») et la confirmation suit. Un disque ou un
    Discord lent ne donne donc plus « n'a pas répondu à temps »."""
    cid = str((charge.get("data") or {}).get("custom_id") or "")
    if charge.get("type") != 3 or not cid.startswith(PREFIXE):
        return None
    import verif_discord as _vd
    boite: Dict[str, Any] = {}
    verrou, pret = threading.Lock(), threading.Event()

    def travail():
        t0 = time.time()
        try:
            r = _repondre(charge, cid)
        except Exception as e:                          # noqa: BLE001
            print(f"[pointage-discord] clic : {type(e).__name__}: {e}", flush=True)
            r = {"type": 4, "data": {"content": "❌ Erreur, réessaie dans un instant.", "flags": 64}}
        with verrou:
            boite["rep"] = r
            en_retard = bool(boite.get("differe"))
        pret.set()
        if en_retard:
            print(f"[pointage-discord] clic lent ({time.time() - t0:.1f} s) : confirmation envoyée après coup", flush=True)
            _confirmer(charge, r)

    _vd._EN_FOND(travail)
    pret.wait(ATTENTE_CLIC_S)
    with verrou:
        if "rep" in boite:
            return boite["rep"]
        boite["differe"] = True
    return {"type": 6} if _prive(charge) else {"type": 5, "data": {"flags": 64}}


def _confirmer(charge: Dict[str, Any], r: Dict[str, Any]) -> None:
    """La reponse d'un clic lent, a la place de « réfléchit… »."""
    import verif_discord as _vd
    corps = {"content": r["data"]["content"], "components": r["data"].get("components") or []}
    code = 0
    for _ in range(4):
        code, _r = _vd.api("PATCH", f"/webhooks/{_vd.app_de_reponse(charge)}/{charge.get('token')}/messages/@original",
                           json=corps)
        if code and code != 404 and code < 500:         # 404 : plus rapide que l'accuse de reception
            break
        time.sleep(1)
    if code != 200:
        print(f"[pointage-discord] confirmation non affichée ({code})", flush=True)


def _repondre(charge: Dict[str, Any], cid: str) -> Dict[str, Any]:
    # Clic sur le choix OnlyFans / MYM (message prive) : la reponse prend sa
    # place, sinon ses boutons restent la et se cliquent une seconde fois.
    prive = _prive(charge)

    def rep(texte):
        if prive:
            return {"type": 7, "data": {"content": texte, "components": []}}
        return {"type": 4, "data": {"content": texte, "flags": 64}}

    try:
        _, action, marche = cid.split(":")[:3]
    except ValueError:
        return rep("Bouton inconnu.")
    if (marche != AUTO and marche not in MARCHES) or action not in ACTIONS:
        return rep("Bouton inconnu.")
    membre = charge.get("member") or {}
    u = membre.get("user") or {}
    uid = str(u.get("id") or "")
    nom = str(membre.get("nick") or u.get("global_name") or u.get("username") or "?")
    connus = roles()
    if any(str(r) not in connus for r in membre.get("roles") or []):
        connus = roles(True)            # un role cree depuis la derniere lecture
    noms_roles = [connus.get(str(r), "") for r in membre.get("roles") or []]
    try:
        admin = bool(int(membre.get("permissions") or 0) & ADMIN)
    except (TypeError, ValueError):
        admin = False
    siens = {n.strip().upper() for n in noms_roles}
    possibles = [m for m, c in MARCHES.items() if siens & {c["role"], c["manager"]}]
    if admin and not possibles:
        possibles = list(MARCHES)
    if marche == AUTO:
        if not uid or not possibles:
            return rep("Ce pointage est pour les chatteurs : il te manque le rôle **CHATTER OF** ou "
                       "**CHETTER MYM**. Demande-le à ton manager.")
        marche = marche_du_clic(action, uid, possibles)
        if marche is None:
            return _choix_marche(action, possibles)
    cfg = MARCHES[marche]
    if not uid or not (admin or marche in possibles):
        return rep(f"Ce pointage est pour les chatteurs **{cfg['lib']}** (rôle {cfg['role']}).")
    r = pointer(marche, action, uid, nom, noms_roles)
    if r.get("ok"):
        import verif_discord as _vd
        import suivi_shifts as _sv
        _vd._EN_FOND(lambda: _sv.au_clic(r["evt"]))
    # il lit de quelle equipe c'est : le salon est commun (proprietaire, 26/12)
    return rep(f"**Pointage {marche}**\n{r['texte']}")


# ─── l'installation des salons ───────────────────────────────────────────────

def _message_pointage() -> Dict[str, Any]:
    boutons = [{"type": 2, "style": style, "label": lib, "emoji": {"name": em},
                "custom_id": f"{PREFIXE}{action}:{AUTO}"}
               for action, (em, lib, style, _) in ACTIONS.items()]
    return {"embeds": [{"title": "🕐 Début et fin de shift", "color": 0x22C55E}],
            "components": [{"type": 1, "components": boutons}]}


def installer() -> Dict[str, Any]:
    """Cree la categorie et les trois salons s'ils manquent, et y pose les
    messages. Rend {"ok", "fait": [...], "manque": "..."}."""
    gid = guilde()
    if not gid:
        return {"ok": False, "manque": "serveur YouLab AGENCY introuvable"}
    perms = int(_CACHE.get("perms") or 0)
    if not (perms & (MANAGE_CHANNELS | ADMIN)):
        return {"ok": False, "manque": "Siri n’a pas « Gérer les salons » sur YouLab AGENCY"}
    with _VERROU:
        d = etat()
        fait = []
        code, salons = _api("GET", f"/guilds/{gid}/channels")
        if code != 200 or not isinstance(salons, list):
            # sans la liste, tous passeraient pour manquants et seraient recrees
            return {"ok": False, "manque": f"liste des salons illisible ({code})"}
        existants = {str(c["id"]) for c in salons}
        # L'identifiant DISCORD du bot (« siri » est son nom dans le registre :
        # Discord refusait la categorie, « Value "siri" is not snowflake »).
        c_moi, moi_u = _api("GET", "/users/@me")
        moi = str((moi_u or {}).get("id") or "") if c_moi == 200 and isinstance(moi_u, dict) else ""
        moi = moi if moi.isdigit() else ""
        ids = {k: _id_role(MARCHES[m][k2]) for m in MARCHES for k, k2 in ((f"role_{m}", "role"), (f"manager_{m}", "manager"))}
        lui = [{"id": moi, "type": 1, "allow": str(VIEW | SEND | EMBED | HISTORY), "deny": "0"}] if moi else []

        def creer(cle, corps):
            if d["salons"].get(cle) in existants:
                return d["salons"][cle]
            c, s = _api("POST", f"/guilds/{gid}/channels", json=corps)
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {corps.get('name')} refusée : {c} {s}")
            d["salons"][cle] = str(s["id"])
            fait.append(corps["name"])
            _ecrire_etat(d)
            return d["salons"][cle]

        cat = creer("categorie", {"name": CATEGORIE, "type": 4, "permission_overwrites":
                                  [{"id": gid, "type": 0, "allow": "0", "deny": str(VIEW)}] + lui})
        creer("pointage", {"name": SALON_POINTAGE, "type": 0, "parent_id": cat, "permission_overwrites":
                           [{"id": gid, "type": 0, "allow": "0", "deny": str(VIEW)}]
                           + [{"id": i, "type": 0, "allow": str(VIEW | HISTORY), "deny": str(SEND)}
                              for i in ids.values() if i]
                           + lui})
        if not d["messages"].get("pointage"):
            c, msg = _api("POST", f"/channels/{d['salons']['pointage']}/messages", json=_message_pointage())
            if c in (200, 201) and isinstance(msg, dict):
                d["messages"]["pointage"] = str(msg["id"])
                fait.append("boutons")
        for m, cfg in MARCHES.items():
            gerants = [i for i in (ids[f"manager_{m}"],) if i]
            creer(f"suivi_{m}", {"name": cfg["suivi"], "type": 0, "parent_id": cat, "permission_overwrites":
                                  [{"id": gid, "type": 0, "allow": "0", "deny": str(VIEW)}]
                                  + [{"id": i, "type": 0, "allow": str(VIEW | HISTORY), "deny": str(SEND)} for i in gerants]
                                  + lui})
        _ecrire_etat(d)
    return {"ok": True, "fait": fait}


_DERNIER_ESSAI = {"ts": 0.0, "dit": ""}


def installer_si_possible() -> Optional[Dict[str, Any]]:
    """Appele toutes les 5 minutes par le site : installe des que Siri en a
    le droit, et ne dit le manque qu'une fois dans le journal. Garde aussi
    pret ce qu'un clic doit savoir (cles, roles) : il n'a que 3 s."""
    import verif_discord as _vd
    _vd._relire_cles_clics()
    roles()
    d = etat()
    if all(d["salons"].get(k) for k in ("pointage", "suivi_OF", "suivi_MYM")) and d["messages"].get("pointage"):
        return None
    with _VERROU:
        _CACHE["gid_ts"] = 0.0          # relire les permissions : elles ont pu changer
    r = installer()
    texte = ("[pointage-discord] " + (f"installé : {', '.join(r['fait'])}" if r.get("ok") else f"en attente : {r.get('manque')}"))
    if texte != _DERNIER_ESSAI["dit"]:
        print(texte, flush=True)
        _DERNIER_ESSAI["dit"] = texte
    return r
