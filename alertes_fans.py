# -*- coding: utf-8 -*-
"""alertes_fans.py — « Ce fan attend, quelqu'un doit le prendre. »

Proprietaire, 22/12/2026 : « mettre un webhook sur Discord qui va les ping et
leur dire ce fan a envoye un message, quelqu'un doit l'assigner, avec le lien
[...] attention, il n'y a pas eu de reponse depuis plus de 5 minutes. Ca
commence a partir de 5 minutes. »

TOUTES LES MINUTES, pour les models de SUIVIES travaillees sur le shift en cours :
- MyPuls donne les conversations sans reponse (`conversations/unanswered`,
  sans contenu de message, prevu pour etre lu toutes les 1 a 5 min) ;
- son journal d'equipe dit qui a pris le fan (`fan_assigned`) ;
- un salon par marche (🚨・fans-of, 🚨・fans-mym) et, dedans, une fiche par
  model, toujours a la meme place : chaque fan, son attente, le lien direct
  vers sa conversation, et qui l'a pris.

UN SALON OF, UN SALON MYM (proprietaire, 26/12/2026 : « juste un truc OF et MYM,
et les planches qui s'affichent a cote [...] ou le mec il peut se reperer
directement »). Avant : un salon par model, dont le message etait reposte a
chaque alerte. Dans un salon commun, les models auraient change de place sans
arret : les fiches sont donc MODIFIEES sur place, et c'est une ligne d'alerte,
sous elles, qui est repostee pour notifier.

QUI EST PREVENU : celui qui a pris le fan s'il est en shift ; sinon tous les
chatteurs en shift sur cette model. A 5, 10, 15, 20, 30 min, 1 h et 2 h : la
ligne d'alerte est alors REPOSTEE (une modification ne notifie personne) et
l'ancienne retiree. Plus personne n'attend = elle disparait.

DEUX MODES (data/alertes_fans.json) : « essai » — salons visibles des seuls
admins, mentions affichees sans notifier ; « en_ligne » — chatteurs et managers
voient le salon et sont notifies. ouvrir() passe de l'un a l'autre.

UNE LECTURE RATEE N'EST PAS « TOUT LE MONDE A REPONDU » : la fiche de la
model reste telle quelle et l'erreur va au journal.
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER_ETAT = DATA_DIR / "alertes_fans.json"
PALIERS = (5, 10, 15, 20, 30, 60, 120)     # minutes
OUBLI_MIN = 240          # au-dela : du passif, pas une alerte
LIGNES_MAX = 10          # par fiche : a 20, une model chargee poussait les autres hors de l'ecran
MARCHES = {"onlyfans": "OF", "mym": "MYM"}
CATEGORIE = "🚨 FANS EN ATTENTE"
SALONS = {"OF": "🚨・fans-of", "MYM": "🚨・fans-mym"}

#: Le code de chaque compte dans l'adresse de MyPuls (/c/<code>/chat#<fan>).
#: L'API ne le donne pas ; releve dans le menu du chat le 22/12/2026.
CODES = {
    679: "4tHmnqgaLiAZ", 769: "a4moRLfAxkuE", 1116: "jiqsRBar1yb7", 1121: "7gisJ8TUTQF2",
    1141: "T1afuxMDRafn", 1317: "N4PvDoUbF7J7", 1469: "Y5emay9CNkCU", 1733: "HC1Up5EGd2hn",
    2896: "6eoQjKua8JHd", 3106: "jGKATbTrPixm", 3109: "czBbmBoZrrK7", 3673: "NtAA1iDshq4Y",
    3992: "3Rbtk3PhXRsq", 4561: "M67ZeH5Uu4k4",
}

#: Les seuls comptes surveilles (proprietaire, 22/12/2026 : « uniquement Emma,
#: Lola, Alicia [MYM], et sur OF Amelia, Lola et Julia »).
SUIVIES = {1733: "Emma MYM", 1116: "Lola MYM", 2896: "Alicia MYM",
           3106: "Amelia OF", 3673: "Lola OF", 3109: "Julia OF"}

_VERROU = threading.RLock()
_PRIS: Dict[Tuple[int, str], Dict[str, Any]] = {}       # (compte, fan) -> {"at","uid","nom"}
_JOURNAL = {"plein": False}
_DIT: Dict[str, str] = {}


def _dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle) != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[alertes-fans] {texte}", flush=True)


def _norm(t) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(FICHIER_ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("mode", "essai")
    d.setdefault("salons", {})      # {"OF": id, "MYM": id}
    d.setdefault("fiches", {})      # {compte: {"id", "vu", "paliers"}}
    d.setdefault("alertes", {})     # {"OF": id du message qui notifie}
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(str(FICHIER_ETAT), d)


# ─── MyPuls ──────────────────────────────────────────────────────────────────

def _outil(nom: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Un outil MCP de MyPuls : le journal d'equipe n'existe pas dans l'API
    classique (essaye le 22/12/2026, « endpoint introuvable »)."""
    import mypuls
    import requests
    _cle, tok = mypuls._cle_disponible()
    if not tok:
        raise RuntimeError("aucune clé MyPuls")
    r = requests.post(f"{mypuls.BASE_URL}/api/v1/mcp", timeout=30, headers={
        **mypuls._entetes_api(tok), "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args}})
    if r.status_code != 200:
        raise RuntimeError(f"MyPuls {nom} : HTTP {r.status_code}")
    return json.loads(r.json()["result"]["content"][0]["text"])


def appliquer_prises(evenements: List[Dict[str, Any]], pris: Dict[Tuple[int, str], Dict[str, Any]]) -> None:
    """Rejoue le journal, du plus ancien au plus recent. Le meme evenement lu
    deux fois ne change rien."""
    for e in sorted(evenements, key=lambda x: str(x.get("at") or "")):
        at, cid, det = str(e.get("at") or ""), e.get("creator_id"), e.get("details") or {}
        if e.get("action") == "fans_unassigned":
            # « tout liberer » : ses fans a lui (self), ou tous ceux du compte
            for k, v in pris.items():
                if k[0] == cid and v["at"] <= at and (det.get("scope") != "self" or v["uid"] == str(e.get("user_id"))):
                    v.update(at=at, uid="", nom="")
            continue
        cle = (cid, str(e.get("fan_id") or "").split(":")[-1])
        if pris.get(cle, {}).get("at", "") > at:
            continue
        libre = det.get("change") == "release"
        pris[cle] = {"at": at, "uid": "" if libre else str(e.get("user_id") or ""),
                     "nom": "" if libre else str(e.get("user") or "")}


def lire_prises() -> None:
    """Qui a pris quel fan. Tout depuis hier la premiere fois, puis les 200
    dernieres lignes."""
    from zoneinfo import ZoneInfo
    hier = (datetime.now(ZoneInfo("Europe/Paris")).date() - timedelta(days=1)).isoformat()
    lot: List[Dict[str, Any]] = []
    for page in range(1 if _JOURNAL["plein"] else 12):
        r = _outil("get_team_activity", {"action": "fan_assigned", "from": hier, "limit": 200,
                                         "offset": page * 200, "by_member": False})
        lot += r.get("items") or []
        if not r.get("has_more"):
            break
    lot += _outil("get_team_activity", {"action": "fans_unassigned", "from": hier, "limit": 50,
                                        "by_member": False}).get("items") or []
    with _VERROU:
        appliquer_prises(lot, _PRIS)
        _JOURNAL["plein"] = True
        for k in [k for k, v in _PRIS.items() if v["at"][:10] < hier]:
            _PRIS.pop(k, None)


def en_attente(cid: int, maintenant: datetime) -> List[Dict[str, Any]]:
    """Les fans de ce compte sans reponse depuis 5 min a 4 h, le plus RECENT
    d'abord : c'est lui qu'on rattrape encore, et avec 30 fans en attente (Lola,
    22/12/2026) il tombait dans les « … et 15 autres ». Leve si MyPuls ne repond pas."""
    import mypuls
    r = mypuls.api_get(f"creators/{cid}/conversations/unanswered")
    if not r.get("ok"):
        raise RuntimeError(str(r.get("error"))[:120])
    res = []
    for x in ((r.get("data") or {}).get("data")) or []:
        try:
            at = datetime.fromisoformat(str(x.get("last_fan_message_at")))
        except ValueError:
            continue
        age = int((maintenant - at).total_seconds() // 60)
        if PALIERS[0] <= age < OUBLI_MIN:
            res.append({"fan": str(x.get("fan_id")), "nom": str(x.get("fan_name") or "Fan"),
                        "at": at.isoformat(), "age": age})
    return sorted(res, key=lambda f: f["age"])


# ─── qui, et quoi dire ───────────────────────────────────────────────────────

def lien(cid: int, plateforme: str, fan: str) -> str:
    code = CODES.get(int(cid))
    if not code:
        _dire(f"code{cid}", f"compte {cid} sans code d'adresse : lien direct impossible (CODES)")
        return "https://mypuls.app/creators"
    return f"https://mypuls.app/c/{code}/{'of/' if plateforme == 'onlyfans' else ''}chat#{fan}"


def travaille(modele: str, pseudo_compte: str, marche: str) -> bool:
    """« Emma+Lola » travaille Emmabrn et Lolatacrush. Une ligne sans model les
    fait toutes : celles que le planning propose pour ce marche. Lia n'y est
    pas (tenue par l'IA d'OnlyChat) : ses fans n'alertent personne."""
    import chatting
    noms = [_norm(m) for m in re.split(r"[+,/]", str(modele or "")) if _norm(m)]
    noms = noms or [_norm(m) for m in (chatting.MODELES_OF if marche == "OF" else chatting.MODELES_MYM)]
    p = _norm(pseudo_compte)
    # Chloé est « Talittlechloe » sur MyPuls : le nom n'est pas toujours devant
    return any(p.startswith(n) or p.endswith(n) for n in noms)


def palier(age: int) -> int:
    return max([p for p in PALIERS if p <= age], default=0)


def _duree(m: int) -> str:
    return f"{m} min" if m < 60 else f"{m // 60}h{m % 60:02d}"


def _echappe(t: str) -> str:
    return re.sub(r"([\\*_~`|\[\]()<>])", r"\\\1", t)[:60]


def _dans_lien(t: str) -> str:
    """Le nom d'un fan, comme texte d'un lien. Discord y AFFICHE les barres
    d'echappement (« Pinkman\\_\\_ », vu le 22/12) : on ne protege donc pas, on
    retire les seuls signes qui casseraient le lien ou sa mise en forme."""
    return re.sub(r"[\\*~`|\[\]()<>]", "", t).strip()[:60] or "fan"


def _embed(compte: Dict[str, Any], titre: str, texte: str, couleur: int, pied: str = "") -> Dict[str, Any]:
    e = {"title": f"{compte['pseudo']} · {titre}"[:250], "description": texte[:4000], "color": couleur}
    return {**e, "footer": {"text": pied}} if pied else e


def composer(compte: Dict[str, Any], fans: List[Dict[str, Any]], equipe: List[Dict[str, Any]],
             pris: Dict[Tuple[int, str], Dict[str, Any]], paliers_dits: Dict[str, Any]) -> Dict[str, Any]:
    """La fiche d'une model : {"embed", "prevenir": [ids Discord], "paliers"}.
    prevenir n'est rempli que si un fan vient de passer un palier."""
    if not equipe:
        return {"embed": _embed(compte, "personne en shift", "💤 Aucun chatteur prévu en ce moment.", 0x6B7280),
                "prevenir": [], "paliers": {}}
    if not fans:
        return {"embed": _embed(compte, "à jour", "✅ Aucun fan n’attend.", 0x30A46C), "prevenir": [], "paliers": {}}
    par_uid = {str(c["uid"]): c for c in equipe if c.get("uid")}
    a_prevenir: List[str] = []
    lignes, libres, nouveaux = [], 0, {}
    for f in fans:
        p = pris.get((compte["id"], f["fan"])) or {}
        tenant = par_uid.get(p.get("uid") or "-")
        cle, pal = f"{f['fan']}@{f['at']}", palier(f["age"])
        nouveaux[cle] = pal
        if pal > int(paliers_dits.get(cle) or 0):
            for c in ([tenant] if tenant else equipe):
                if c.get("did") and c["did"] not in a_prevenir:
                    a_prevenir.append(c["did"])
        if tenant:
            qui = f"pris par <@{tenant['did']}>" if tenant.get("did") else f"pris par {_echappe(tenant['nom'])}"
        else:
            libres += 1
            qui = "**à prendre**" + (f" ({_echappe(p['nom'])} n’est plus en shift)" if p.get("uid") else "")
        lignes.append(f"{'🔴' if f['age'] >= 15 else '🟠'} **{_duree(f['age'])}** · "
                      f"[{_dans_lien(f['nom'])}]({lien(compte['id'], compte['platform'], f['fan'])}) · {qui}")
    reste = len(lignes) - LIGNES_MAX
    if reste > 0:
        lignes = lignes[:LIGNES_MAX] + [f"… et {reste} autre{'s' if reste > 1 else ''} fan{'s' if reste > 1 else ''} qui attend{'ent' if reste > 1 else ''}"]
    n = len(fans)
    return {"embed": _embed(compte, f"{n} fan{'s' if n > 1 else ''} sans réponse", "\n".join(lignes),
                            0xEF4444 if any(f["age"] >= 15 for f in fans) else 0xF59E0B,
                            "Clique sur le fan pour ouvrir sa conversation" + (f" · {libres} à prendre" if libres else "")),
            "prevenir": a_prevenir, "paliers": nouveaux}


# ─── un passage ──────────────────────────────────────────────────────────────

def _poser(api, d: Dict[str, Any], salon: str, ordre: List[str], embeds: Dict[str, Dict[str, Any]]) -> None:
    """Pose ou met a jour les fiches d'un salon. Une fiche manque (premiere
    fois, effacee a la main, model ajoutee) : toutes sont reposees, seul moyen
    de les garder dans l'ordre."""
    fiches = d["fiches"]
    for cid in ordre:
        f, vu = fiches.get(cid) or {}, json.dumps(embeds.get(cid), ensure_ascii=False)
        if not f.get("id") or cid not in embeds or f.get("vu") == vu:
            continue
        code, _ = api("PATCH", f"/channels/{salon}/messages/{f['id']}", json={"embeds": [embeds[cid]]})
        if code == 200:
            f["vu"] = vu
        elif code == 404:
            f.pop("id")
    if all((fiches.get(cid) or {}).get("id") for cid in ordre):
        return
    if any(cid not in embeds for cid in ordre):
        return                                          # une model illisible : on attend de pouvoir toutes les poser
    for cid in ordre:
        f = fiches.setdefault(cid, {})
        if f.get("id"):
            code, _ = api("DELETE", f"/channels/{salon}/messages/{f['id']}")
            if code not in (200, 204, 404):
                return
            f.pop("id")
    for cid in ordre:
        code, msg = api("POST", f"/channels/{salon}/messages",
                        json={"embeds": [embeds[cid]], "allowed_mentions": {"parse": []}})
        if code not in (200, 201) or not isinstance(msg, dict):
            _dire(f"post{salon}", f"fiches : Discord refuse le message ({code})")
            return
        fiches[cid].update(id=str(msg["id"]), vu=json.dumps(embeds[cid], ensure_ascii=False))
        _ecrire(d)                                      # sans attendre : un redemarrage ici doublerait la fiche
    _dire(f"post{salon}", "")


def passage(api: Callable[..., Tuple[int, Any]], comptes: List[Dict[str, Any]],
            equipes: Dict[str, List[Dict[str, Any]]], maintenant: datetime,
            lire: Callable[[int, datetime], List[Dict[str, Any]]] = en_attente,
            pris: Optional[Dict[Tuple[int, str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """equipes = {"OF": [{nom, modele, did, uid}], "MYM": [...]} en shift."""
    with _VERROU:
        d = etat()
        pris = _PRIS if pris is None else pris
        bilan: Dict[str, Any] = {}
        rang = {cid: i for i, cid in enumerate(SUIVIES)}
        for marche in MARCHES.values():
            salon = d["salons"].get(marche)
            siens = sorted([c for c in comptes if MARCHES.get(str(c.get("platform") or "")) == marche],
                           key=lambda c: rang.get(c["id"], 99))
            if not salon or not siens:
                continue
            embeds, prevenir, dits, attendent, rate = {}, [], {}, 0, False
            for c in siens:
                cle = str(c["id"])
                equipe = [e for e in equipes.get(marche) or [] if travaille(e.get("modele"), c["pseudo"], marche)]
                try:
                    # Personne en shift sur cette model : personne a prevenir.
                    fans = lire(c["id"], maintenant) if equipe else []
                except Exception as e:                  # noqa: BLE001
                    _dire(f"lu{cle}", f"{c['pseudo']} illisible : {e}")
                    rate = True
                    continue
                _dire(f"lu{cle}", "")
                f = d["fiches"].setdefault(cle, {})
                dits[cle] = f.get("paliers") or {}
                m = composer(c, fans, equipe, pris, dits[cle])
                embeds[cle] = m["embed"]
                attendent += len(fans)
                bilan[c["pseudo"]] = len(fans)
                if m["prevenir"]:
                    prevenir.append((c["pseudo"], len(fans), m["prevenir"]))
                f["paliers"] = m["paliers"]
            _poser(api, d, salon, [str(c["id"]) for c in siens], embeds)
            vieille = d["alertes"].get(marche)
            if prevenir:
                ids = list(dict.fromkeys(i for _, _, lot in prevenir for i in lot))[:100]
                texte = "\n".join(f"🚨 **{_echappe(nom)}** · {n} fan{'s' if n > 1 else ''} · " + " ".join(f"<@{i}>" for i in lot)
                                  for nom, n, lot in prevenir)
                code, msg = api("POST", f"/channels/{salon}/messages", json={
                    "content": texte[:1900], "allowed_mentions":
                    {"parse": [], "users": ids} if d["mode"] == "en_ligne" else {"parse": []}})
                if code not in (200, 201) or not isinstance(msg, dict):
                    _dire(f"alerte{marche}", f"alerte {marche} : Discord refuse le message ({code})")
                    for cle, p in dits.items():         # personne n'a ete prevenu : on retente au prochain passage
                        d["fiches"][cle]["paliers"] = p
                    continue
                _dire(f"alerte{marche}", "")
                d["alertes"][marche] = str(msg["id"])
                _ecrire(d)
            elif not vieille or attendent or rate:
                continue
            else:
                d["alertes"].pop(marche)
            if vieille:
                api("DELETE", f"/channels/{salon}/messages/{vieille}")
        _ecrire(d)
        return bilan


# ─── les salons ──────────────────────────────────────────────────────────────

def _droits(marche: str, mode: str) -> List[Dict[str, Any]]:
    import pointage_discord as pt
    gid = pt.guilde()
    c, u = pt._api("GET", "/users/@me")
    moi = str((u or {}).get("id") or "") if c == 200 and isinstance(u, dict) else ""
    res = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
    if moi.isdigit():
        res.append({"id": moi, "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"})
    if mode == "en_ligne":
        for nom in (pt.MARCHES[marche]["role"], pt.MARCHES[marche]["manager"]):
            rid = pt._id_role(nom)
            if not rid:
                raise RuntimeError(f"rôle {nom} introuvable")
            res.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    return res


def installer() -> None:
    """Une categorie, un salon OF, un salon MYM. Ne cree que ce qui manque."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if any(isinstance(x, dict) for x in d["salons"].values()):
            # Avant le 26/12/2026 : un salon par model. Notes ici, jamais
            # supprimes par ce module ; leurs messages ne sont plus suivis.
            d = {"mode": d["mode"], "remplaces": d["salons"], "salons": {}, "fiches": {}, "alertes": {}}
            _ecrire(d)
        if d.get("categorie") and all(d["salons"].get(m) for m in SALONS):
            return
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur YouLab AGENCY introuvable")

        def creer(corps):
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {corps['name']} refusée ({c})")
            return str(s["id"])
        if not d.get("categorie"):
            d["categorie"] = creer({"name": CATEGORIE, "type": 4, "permission_overwrites": _droits("OF", "essai")})
            _ecrire(d)
        for m, nom in SALONS.items():
            if not d["salons"].get(m):
                d["salons"][m] = creer({
                    "name": nom, "type": 0, "parent_id": d["categorie"], "permission_overwrites": _droits(m, d["mode"]),
                    "topic": f"Les fans {m} qui attendent une réponse depuis plus de 5 minutes, une fiche par model. "
                             "Clique sur le fan pour ouvrir sa conversation."})
                _ecrire(d)


def ouvrir(mode: str = "en_ligne") -> Dict[str, Any]:
    """Passe de l'essai au reel (ou l'inverse) : droits des salons puis
    notifications, dans cet ordre."""
    import pointage_discord as pt
    if mode not in ("essai", "en_ligne"):
        raise ValueError(mode)
    with _VERROU:
        d = etat()
        for m, sid in d["salons"].items():
            c, _ = pt._api("PATCH", f"/channels/{sid}", json={"permission_overwrites": _droits(m, mode)})
            if c != 200:
                return {"ok": False, "erreur": f"{SALONS[m]} : Discord refuse ({c})"}
        d["mode"] = mode
        _ecrire(d)
    return {"ok": True, "mode": mode}


def un_tour(equipe_en_shift: Callable[[str], List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Appele chaque minute par le site. equipe_en_shift("OF") -> [{nom,
    discord, modele, did}]."""
    import mypuls
    import pointage_discord as pt
    import presence_mypuls as pm
    from zoneinfo import ZoneInfo
    try:
        lire_prises()
    except Exception as e:                              # noqa: BLE001
        _dire("prises", f"qui a pris quel fan : illisible ({type(e).__name__}: {e})")
    else:
        _dire("prises", "")
    lus = pm.ids_par_nom() or {}
    ids, pseudos = lus.get("ids") or {}, lus.get("pseudos") or {}
    chatters = mypuls._load_chatters()
    equipes = {}
    for m in MARCHES.values():
        equipes[m] = [{**c, "uid": str(pm._uid_de(c["nom"], c.get("discord") or "", chatters, ids,
                                                       pseudos, str(c.get("did") or "")) or "")}
                      for c in equipe_en_shift(m)]
    comptes = [c for c in mypuls.api_creators_cached() if c.get("active") and c.get("platform") in MARCHES
               and int(c["id"]) in SUIVIES]
    installer()
    return passage(pt._api, comptes, equipes, datetime.now(ZoneInfo("Europe/Paris")))
