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
- un salon par model (🚨・emma-mym, 🚨・lola-of) et un message : chaque fan, son
  attente, le lien direct vers sa conversation, et qui l'a pris.

QUI EST PREVENU : celui qui a pris le fan s'il est en shift ; sinon tous les
chatteurs en shift sur cette model. A 5, 10, 15, 20, 30 min, 1 h et 2 h : le
message est alors REPOSTE (une modification ne notifie personne) et l'ancien
retire, pour que le salon montre toujours la situation du moment. Entre deux
paliers il est seulement modifie. Fan repondu = il disparait ; plus personne
n'attend = le message disparait.

DEUX MODES (data/alertes_fans.json) : « essai » — salons visibles des seuls
admins, mentions affichees sans notifier ; « en_ligne » — chatteurs et managers
voient le salon et sont notifies. ouvrir() passe de l'un a l'autre.

UNE LECTURE RATEE N'EST PAS « TOUT LE MONDE A REPONDU » : le message de la
model reste tel quel et l'erreur va au journal.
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
LIGNES_MAX = 20
MARCHES = {"onlyfans": "OF", "mym": "MYM"}
CATEGORIES = {"MYM": "🚨 FANS EN ATTENTE · MYM", "OF": "🚨 FANS EN ATTENTE · OF"}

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
    d.setdefault("salons", {})
    d.setdefault("messages", {})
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


def composer(compte: Dict[str, Any], fans: List[Dict[str, Any]], equipe: List[Dict[str, Any]],
             pris: Dict[Tuple[int, str], Dict[str, Any]], paliers_dits: Dict[str, Any], mode: str) -> Dict[str, Any]:
    """{"corps", "ping": bool, "paliers"} pour une model."""
    par_uid = {str(c["uid"]): c for c in equipe if c.get("uid")}
    a_prevenir: List[str] = []
    lignes, ping, libres, nouveaux = [], False, 0, {}
    for f in fans:
        p = pris.get((compte["id"], f["fan"])) or {}
        tenant = par_uid.get(p.get("uid") or "-")
        cle, pal = f"{f['fan']}@{f['at']}", palier(f["age"])
        nouveaux[cle] = pal
        if pal > int(paliers_dits.get(cle) or 0):
            ping = True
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
    embed = {"title": f"🚨 {compte['pseudo']} · {n} fan{'s' if n > 1 else ''} sans réponse"[:250],
             "description": "\n".join(lignes)[:4000],
             "color": 0xEF4444 if any(f["age"] >= 15 for f in fans) else 0xF59E0B,
             "footer": {"text": "Clique sur le fan pour ouvrir sa conversation" + (
                 f" · {libres} à prendre" if libres else "")}}
    texte = " ".join(f"<@{d}>" for d in a_prevenir)
    if texte:
        texte += " un fan attend une réponse" if n == 1 else " des fans attendent une réponse"
    return {"corps": {"content": texte[:1900], "embeds": [embed], "allowed_mentions":
                      {"parse": [], "users": a_prevenir[:100]} if mode == "en_ligne" else {"parse": []}},
            "ping": ping, "paliers": nouveaux}


# ─── un passage ──────────────────────────────────────────────────────────────

def passage(api: Callable[..., Tuple[int, Any]], comptes: List[Dict[str, Any]],
            equipes: Dict[str, List[Dict[str, Any]]], maintenant: datetime,
            lire: Callable[[int, datetime], List[Dict[str, Any]]] = en_attente,
            pris: Optional[Dict[Tuple[int, str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """equipes = {"OF": [{nom, modele, did, uid}], "MYM": [...]} en shift."""
    with _VERROU:
        d = etat()
        pris = _PRIS if pris is None else pris
        bilan: Dict[str, Any] = {}
        for c in comptes:
            marche = MARCHES.get(str(c.get("platform") or ""))
            salon = (d["salons"].get(str(c["id"])) or {}).get("id")
            if not salon:
                continue
            cle = str(c["id"])
            vieux = d["messages"].get(cle) or {}
            equipe = [e for e in equipes.get(marche) or [] if travaille(e.get("modele"), c["pseudo"], marche)]
            try:
                # Personne en shift sur cette model : personne a prevenir.
                fans = lire(c["id"], maintenant) if equipe else []
            except Exception as e:                      # noqa: BLE001
                _dire(f"lu{cle}", f"{c['pseudo']} illisible : {e}")
                continue
            _dire(f"lu{cle}", "")
            if not fans:
                if vieux.get("id"):
                    code, _ = api("DELETE", f"/channels/{salon}/messages/{vieux['id']}")
                    if code not in (200, 204, 404):
                        continue                        # retente au prochain passage
                d["messages"].pop(cle, None)
                continue
            m = composer(c, fans, equipe, pris, vieux.get("paliers") or {}, d["mode"])
            bilan[c["pseudo"]] = len(fans)
            if vieux.get("id") and not m["ping"]:
                corps = {**m["corps"], "content": vieux.get("texte") or ""}
                code, _ = api("PATCH", f"/channels/{salon}/messages/{vieux['id']}", json=corps)
                if code == 200:
                    d["messages"][cle] = {**vieux, "paliers": m["paliers"]}
                    continue
                if code != 404:
                    continue
            code, msg = api("POST", f"/channels/{salon}/messages", json=m["corps"])
            if code not in (200, 201) or not isinstance(msg, dict):
                _dire(f"post{cle}", f"{c['pseudo']} : Discord refuse le message ({code})")
                continue
            _dire(f"post{cle}", "")
            d["messages"][cle] = {"id": str(msg["id"]), "paliers": m["paliers"], "texte": m["corps"]["content"]}
            _ecrire(d)                                  # sans attendre : un redemarrage ici doublerait le message
            if vieux.get("id"):
                api("DELETE", f"/channels/{salon}/messages/{vieux['id']}")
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


def nom_salon(compte: Dict[str, Any], marche: str) -> str:
    """🚨・emma-mym : le prenom du planning, sinon le pseudo du compte."""
    import chatting
    p = _norm(compte["pseudo"])
    noms = [_norm(m) for m in (chatting.MODELES_OF if marche == "OF" else chatting.MODELES_MYM)]
    court = next((n for n in noms if p.startswith(n) or p.endswith(n)), p or str(compte["id"]))
    return f"🚨・{court}-{marche.lower()}"


def installer(comptes: List[Dict[str, Any]]) -> None:
    """Un salon PAR MODEL (proprietaire, 22/12/2026 : « creer un truc pour
    chaque modele »), une categorie par marche (« un tri entre OF et MYM »). Ne
    cree que ce qui manque."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if any(m in d["salons"] for m in MARCHES.values()):
            # Avant : deux salons communs, OF et MYM. Leurs messages ne sont
            # plus suivis ; les salons eux-memes ne sont pas supprimes ici.
            d["anciens_salons"] = {m: d["salons"].pop(m) for m in list(d["salons"]) if m in MARCHES.values()}
            d["messages"] = {}
            _ecrire(d)
        manquants = [c for c in comptes if str(c["id"]) not in d["salons"]]
        if not manquants and not d.get("categorie") and not d.get("a_ranger"):
            return
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur YouLab AGENCY introuvable")

        def creer(corps):
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {corps['name']} refusée ({c})")
            return str(s["id"])
        cats = d.setdefault("categories", {})
        if d.get("categorie"):                          # l'ancienne, commune : elle devient celle de MYM
            c, _ = pt._api("PATCH", f"/channels/{d['categorie']}", json={"name": CATEGORIES["MYM"]})
            if c not in (200, 404):
                raise RuntimeError(f"catégorie non renommée ({c})")
            if c == 200:
                cats["MYM"] = d["categorie"]
            d["a_ranger"] = [k for k, x in d["salons"].items() if x["marche"] == "OF" or c == 404]
            d.pop("categorie")
            _ecrire(d)
        a_ranger = [d["salons"][k]["marche"] for k in d.get("a_ranger") or [] if k in d["salons"]]
        for m in sorted({MARCHES[c["platform"]] for c in manquants} | set(a_ranger)):
            if not cats.get(m):
                cats[m] = creer({"name": CATEGORIES[m], "type": 4, "permission_overwrites": _droits(m, "essai")})
                _ecrire(d)
        pris = {x.get("nom") for x in d["salons"].values()}
        for c in sorted(manquants, key=lambda c: (MARCHES[c["platform"]], _norm(c["pseudo"]))):
            m = MARCHES[c["platform"]]
            nom = nom_salon(c, m)
            if nom in pris:                             # deux comptes de la meme model
                nom = f"🚨・{_norm(c['pseudo']) or c['id']}-{m.lower()}"
            d["salons"][str(c["id"])] = {"marche": m, "nom": nom, "id": creer({
                "name": nom, "type": 0, "parent_id": cats[m], "permission_overwrites": _droits(m, d["mode"]),
                "topic": f"Les fans de {c['pseudo']} qui attendent une réponse depuis plus de 5 minutes. "
                         "Clique sur le fan pour ouvrir sa conversation."[:1000]})}
            pris.add(nom)
            _ecrire(d)
        for k in list(d.get("a_ranger") or []):
            if k in d["salons"]:
                x = d["salons"][k]
                c, _ = pt._api("PATCH", f"/channels/{x['id']}", json={"parent_id": cats[x["marche"]]})
                if c != 200:
                    _dire(f"range{k}", f"{x['nom']} non déplacé ({c})")
                    continue
            d["a_ranger"].remove(k)
            _ecrire(d)


def retirer_en_trop() -> List[str]:
    """Supprime les salons d'alertes qui ne servent plus : models non suivies
    et les deux anciens salons communs. Seulement ceux que CE module a crees, et
    seulement s'ils ne contiennent que les messages du bot : un salon supprime
    ne se recupere pas, donc un mot ecrit par quelqu'un le fait garder."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        en_trop = [("salons", k, s["id"], s["nom"]) for k, s in d["salons"].items()
                   if k.isdigit() and int(k) not in SUIVIES]
        en_trop += [("anciens_salons", k, i, f"ancien salon {k}") for k, i in (d.get("anciens_salons") or {}).items()]
        if not en_trop:
            return []
        c, moi = pt._api("GET", "/users/@me")
        if c != 200 or not isinstance(moi, dict):
            _dire("menage", f"salons en trop gardés : bot non reconnu ({c})")
            return []
        retires = []
        for ou, k, sid, nom in en_trop:
            c, msgs = pt._api("GET", f"/channels/{sid}/messages?limit=100")
            if c != 404:
                if c != 200 or not isinstance(msgs, list):
                    _dire(f"menage{sid}", f"{nom} gardé : contenu illisible ({c})")
                    continue
                if len(msgs) >= 100 or any(str((m.get("author") or {}).get("id")) != str(moi["id"]) for m in msgs):
                    _dire(f"menage{sid}", f"{nom} gardé : il contient autre chose que les alertes du bot")
                    continue
                c, _ = pt._api("DELETE", f"/channels/{sid}")
                if c not in (200, 204, 404):
                    _dire(f"menage{sid}", f"{nom} : suppression refusée ({c})")
                    continue
            d[ou].pop(k, None)
            d["messages"].pop(k, None)
            _ecrire(d)
            retires.append(nom)
            print(f"[alertes-fans] salon retiré : {nom}", flush=True)
        return retires


def ouvrir(mode: str = "en_ligne") -> Dict[str, Any]:
    """Passe de l'essai au reel (ou l'inverse) : droits des salons puis
    notifications, dans cet ordre."""
    import pointage_discord as pt
    if mode not in ("essai", "en_ligne"):
        raise ValueError(mode)
    with _VERROU:
        d = etat()
        for s in d["salons"].values():
            c, _ = pt._api("PATCH", f"/channels/{s['id']}", json={"permission_overwrites": _droits(s["marche"], mode)})
            if c != 200:
                return {"ok": False, "erreur": f"{s['nom']} : Discord refuse ({c})"}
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
    ids = (pm.ids_par_nom() or {}).get("ids") or {}
    chatters = mypuls._load_chatters()
    equipes = {}
    for m in MARCHES.values():
        equipes[m] = [{**c, "uid": str(pm._uid_de(c["nom"], c.get("discord") or "", chatters, ids) or "")}
                      for c in equipe_en_shift(m)]
    comptes = [c for c in mypuls.api_creators_cached() if c.get("active") and c.get("platform") in MARCHES
               and int(c["id"]) in SUIVIES]
    installer(comptes)
    retirer_en_trop()
    return passage(pt._api, comptes, equipes, datetime.now(ZoneInfo("Europe/Paris")))
