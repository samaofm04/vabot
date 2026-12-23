# -*- coding: utf-8 -*-
"""connexions_discord.py — Le salon « connexions MyPuls » de la direction.

Proprietaire, 23/12/2026 : « fais un salon pour les managers, boss, mini boss
qui dit quand quelqu'un se connecte et les infos a savoir ; et quand
l'appareil de quelqu'un change, ca dit attention nouvel appareil, avec un
bouton pour couper les acces ».

- Une connexion : une ligne, SANS notification (drapeau 4096) ;
- un nouvel appareil, un nouveau pays, deux endroits a la fois : une alerte qui
  notifie, avec « 🚫 Couper les acces » ;
- une fois coupe, le message le dit (qui, quand, sur quoi) et porte « ✅ Remettre
  les acces », pour les BOSS seulement (« moi je peux le reactiver »).

A cote, un salon par horaire et par marche (connexions_shifts.py) : quatre OF,
quatre MYM, dans la meme categorie.

Qui se connecte et ce qui est nouveau : multi_appareils.suivre(). Couper et
remettre : acces_mypuls.py, comme la planche. Ici, seulement Discord.

C'EST SIRI QUI POSTE (verif_discord), comme pour le pointage : le bot principal
n'est volontairement pas sur YouLab AGENCY. Les clics arrivent sur
/discord/interactions, prefixe « cnx: ».

PAS DE BOUTON pour un admin MyPuls (MyPuls refuse) ni pour qui a acces a
Amelia_xoxo MYM (« on ne touche jamais aux personnes de ce compte ») : le
message dit pourquoi. La regle est relue au clic, pas seulement a l'envoi.
"""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "connexions_discord.json"
PREFIXE = "cnx:"
NOM = "🔐・connexions-mypuls"
SUJET = ("Qui se connecte à MyPuls et depuis où. Un nouvel appareil ou deux endroits à la fois : "
         "alerte avec un bouton pour couper le chat.")
CATEGORIE = "🔐 CONNEXIONS MYPULS"
#: cle -> nom du salon. « general » : le journal et les alertes ; les autres :
#: le tableau d'un horaire.
SALONS = {"general": NOM}
for _m in ("OF", "MYM"):
    for _s, _i in (("2-8", "🌙"), ("8-14", "🌅"), ("14-20", "☀️"), ("20-2", "🌃")):
        _a, _b = (int(x) for x in _s.split("-"))
        SALONS[f"{_m}|{_s}"] = f"{_i}・{_m.lower()}-{_a:02d}h-{_b:02d}h"
#: Noms exacts sur YouLab AGENCY, releves le 23/12/2026.
ROLES = ("BOSS", "MINI BOSS", "MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM")
ROLE_REMETTRE = "BOSS"
SILENCE = 1 << 12
ROUGE, ORANGE, VERT, GRIS = 0xE5484D, 0xF5A524, 0x30A46C, 0x8B8D98
COUPES_MAX = 500

_VERROU = threading.RLock()


def _etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT, None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("salons", {})          # cle de SALONS (ou « categorie ») -> identifiant
    d.setdefault("coupes", {})          # message -> {uid, cids, par, le}
    return d


def _noter_coupe(message: str, uid: int, cids: List[int], par: str) -> None:
    with _VERROU:
        d = _etat()
        d["coupes"][str(message)] = {"uid": uid, "cids": cids, "par": par, "le": time.time()}
        for k in sorted(d["coupes"], key=lambda k: d["coupes"][k]["le"])[:-COUPES_MAX]:
            d["coupes"].pop(k)
        safe_json.write(ETAT, d)


# ─── le salon ────────────────────────────────────────────────────────────────

def salon(cle: str = "general", refaire: bool = False) -> str:
    """L'identifiant de ce salon, cree s'il manque. Leve si c'est impossible."""
    import pointage_discord as pt
    with _VERROU:
        d = _etat()
        if d["salons"].get(cle) and not refaire:
            return d["salons"][cle]
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur YouLab AGENCY introuvable")
        code, lot = pt._api("GET", f"/guilds/{gid}/channels")
        if code != 200 or not isinstance(lot, list):
            raise RuntimeError(f"salons de YouLab AGENCY illisibles ({code})")
        ids = {r: pt._id_role(r) for r in ROLES}
        manque = [r for r, i in ids.items() if not i]
        if manque:
            print(f"[connexions] rôles introuvables, sans accès aux salons : {', '.join(manque)}", flush=True)
        c, moi = pt._api("GET", "/users/@me")
        moi = str((moi or {}).get("id") or "") if c == 200 and isinstance(moi, dict) else ""
        droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
        droits += [{"id": i, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)}
                   for i in ids.values() if i]
        if moi.isdigit():
            droits.append({"id": moi, "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"})

        def trouver(k, nom, type_, **plus):
            # D'abord le sien, meme renomme a la main ; sinon par son nom : un
            # etat perdu ne doit pas faire un deuxieme salon du meme nom.
            deja = (next((x for x in lot if str(x["id"]) == d["salons"].get(k)), None)
                    or next((x for x in lot if x.get("name") == nom and x.get("type") == type_), None))
            if not deja:
                code, deja = pt._api("POST", f"/guilds/{gid}/channels", json={
                    "name": nom, "type": type_, "permission_overwrites": droits, **plus})
                if code not in (200, 201) or not isinstance(deja, dict):
                    raise RuntimeError(f"création de {nom} refusée ({code})")
                print(f"[connexions] {nom} créé ({deja['id']})", flush=True)
            d["salons"][k] = str(deja["id"])
            safe_json.write(ETAT, d)
            return d["salons"][k]

        cat = trouver("categorie", CATEGORIE, 4)
        sujet = SUJET if cle == "general" else "Qui, sur cet horaire du planning, est connecté à MyPuls. Mis à jour chaque minute."
        return trouver(cle, SALONS[cle], 0, parent_id=cat, topic=sujet)


# ─── les messages ────────────────────────────────────────────────────────────

def _propre(t: Any, n: int = 60) -> str:
    """Un nom vient de MyPuls : ni mise en forme, ni mention, ni lien."""
    return re.sub(r"([\\*_~`|\[\]()<>#@])", r"\\\1", str(t or "?"))[:n]


def _ligne(a: Dict[str, Any], sur: bool = True) -> str:
    ic = "📱" if a.get("type") == "mobile" else "💻"
    bouts = [f"{ic} **{_propre(a.get('appareil'))}**", _propre(a.get("lieu"))]
    if a.get("operateur"):
        bouts.append(_propre(a["operateur"], 40).title() if a["operateur"].isupper() else _propre(a["operateur"], 40))
    bouts.append(f"IP `{a['ip']}`" if a.get("ip") not in (None, "", "?") else "IP cachée")
    if sur and a.get("comptes"):
        bouts.append("sur " + ", ".join(_propre(c, 30) for c in a["comptes"]))
    return " · ".join(bouts)


def _bouton_couper(uid: int) -> Dict[str, Any]:
    return {"type": 1, "components": [{"type": 2, "style": 4, "label": "Couper les accès",
                                       "emoji": {"name": "🚫"}, "custom_id": f"{PREFIXE}couper:{uid}"}]}


def _bouton_remettre(uid: int) -> Dict[str, Any]:
    return {"type": 1, "components": [{"type": 2, "style": 3, "label": "Remettre les accès",
                                       "emoji": {"name": "✅"}, "custom_id": f"{PREFIXE}remettre:{uid}"}]}


def composer(m: Dict[str, Any], noms: Dict[int, str], blocage: str = "") -> List[Dict[str, Any]]:
    """Le ou les messages Discord d'un message de multi_appareils.tour()."""
    g = m["genre"]
    if g == "aveugle":
        return [{"embeds": [{"color": GRIS, "title": "👁️ Connexions MyPuls illisibles",
                             "description": "Plus aucune connexion n'est vue tant que ça dure.\n" + m["erreur"]}]}]
    if g == "revu":
        return [{"embeds": [{"color": VERT, "title": "👁️ Connexions MyPuls lues de nouveau"}], "flags": SILENCE}]
    if g == "connexions":
        blocs = []
        for x in m["membres"]:
            blocs.append(f"🟢 **{_propre(x['nom'])}** se connecte" + (" · premier relevé de ses appareils" if x.get("premier") else "")
                         + "\n" + "\n".join(_ligne(a) for a in x["appareils"]))
        lots, cours = [], ""
        for b in blocs:                 # 4096 caracteres par embed : on decoupe, on ne tronque pas
            if cours and len(cours) + len(b) > 3800:
                lots.append(cours)
                cours = ""
            cours += ("\n\n" if cours else "") + b[:3800]
        lots.append(cours)
        return [{"embeds": [{"color": VERT, "description": t}], "flags": SILENCE} for t in lots]

    champs = []
    inedits = m.get("inedits") or []
    nom = _propre(m["nom"], 60)
    nb = len(m["appareils"])
    if g == "coupe":
        couleur = ROUGE
        titre = (f"🚫 {nom} coupé : connecté à {nb} endroits" if m.get("faits")
                 else f"⚠️ {nom} connecté à {nb} endroits : la coupure a échoué")
    elif g == "signale":
        couleur, titre = ORANGE, f"⚠️ {nom} connecté sur {nb} appareils, pas la même connexion"
        if "IP" in m["raison"]:
            titre = f"⚠️ {nom} connecté sur {nb} appareils, IP cachée"
        if any(i["motif"] == "appareil" for i in inedits):
            titre = f"⚠️ Attention, nouvel appareil : {nom}, connecté sur {nb} appareils"
    else:
        couleur = ORANGE
        titre = (f"⚠️ Attention, nouvel appareil : {nom}" if any(i["motif"] == "appareil" for i in inedits)
                 else f"⚠️ Attention, nouveau pays : {nom}")
    if inedits:
        champs.append({"name": "Nouveau", "value": "\n".join(
            _ligne(i) + ("\n↳ même navigateur et même opérateur que d'habitude : peut-être ses cookies effacés"
                         if i.get("semblable") else "") for i in inedits)[:1024]})
        if m.get("avant"):
            champs.append({"name": "D'habitude", "value": "\n".join(_ligne(a, sur=False) for a in m["avant"])[:1024]})
    vus = {i["cle"] for i in inedits}
    autres = [a for a in m["appareils"] if a["cle"] not in vus]
    if autres:
        champs.append({"name": "Connecté aussi sur" if inedits else "Appareils connectés",
                       "value": "\n".join(_ligne(a) for a in autres)[:1024]})
    if m.get("faits"):
        champs.append({"name": "Chat retiré sur", "value": ", ".join(str(noms.get(c, c)) for c in m["faits"])[:1024]})
    if m.get("echecs"):
        champs.append({"name": "MyPuls a refusé", "value": "\n".join(
            f"{noms.get(x['creator_id'], x['creator_id'])} : {x['erreur']}" for x in m["echecs"])[:1024]})
    corps: Dict[str, Any] = {"embeds": [{"color": couleur, "title": titre[:256], "fields": champs}]}
    if g == "coupe" and m.get("faits"):
        corps["components"] = [_bouton_remettre(m["user_id"])]
    elif blocage:
        corps["embeds"][0]["footer"] = {"text": ("Pas de bouton : " + blocage)[:2048]}
    else:
        corps["components"] = [_bouton_couper(m["user_id"])]
    return [corps]


def _blocage(uid: int) -> str:
    """Pourquoi ce membre n'aura pas de bouton. Equipe illisible : le bouton
    reste, le clic relira la regle."""
    import acces_mypuls as acces
    import multi_appareils as ma
    try:
        return ma.pourquoi_pas_couper(acces.equipe().get(uid))
    except Exception:                                   # noqa: BLE001
        return ""


def publier(msgs: List[Dict[str, Any]], noms: Dict[int, str]) -> List[Dict[str, Any]]:
    """Poste tout. Rend ceux que Discord n'a pas pris : le cog les envoie
    alors au proprietaire en prive, au lieu de les perdre."""
    import pointage_discord as pt
    rates = []
    for m in msgs:
        try:
            uid = int(m.get("user_id") or 0)
            for corps in composer(m, noms, _blocage(uid) if m["genre"] in ("nouveau", "signale") else ""):
                corps["allowed_mentions"] = {"parse": []}
                code, r = pt._api("POST", f"/channels/{salon()}/messages", json=corps)
                if code == 404:                         # salon supprime a la main : on le refait
                    code, r = pt._api("POST", f"/channels/{salon(refaire=True)}/messages", json=corps)
                if code not in (200, 201) or not isinstance(r, dict):
                    raise RuntimeError(f"Discord refuse le message ({code})")
                if m["genre"] == "coupe" and m.get("faits"):
                    _noter_coupe(str(r["id"]), uid, list(m["faits"]), "automatique")
        except Exception as e:                          # noqa: BLE001
            print(f"[connexions] {m.get('genre')} non publié : {type(e).__name__}: {e}", flush=True)
            rates.append(m)
    return rates


# ─── les boutons ─────────────────────────────────────────────────────────────

def _roles_de(membre: Dict[str, Any]) -> set:
    import pointage_discord as pt
    noms = pt.roles()
    return {noms.get(str(r), "").strip().upper() for r in membre.get("roles") or []}


def _admin(membre: Dict[str, Any]) -> bool:
    try:
        return bool(int(membre.get("permissions") or 0) & (1 << 3))
    except (TypeError, ValueError):
        return False


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Un clic du salon ; None si ce n'est pas le sien. MyPuls prend plusieurs
    secondes et Discord n'en laisse que 3 : on accuse reception (type 6), et
    l'action se fait dans un fil."""
    cid = str((p.get("data") or {}).get("custom_id") or "")
    if p.get("type") != 3 or not cid.startswith(PREFIXE):
        return None

    def non(texte):
        return {"type": 4, "data": {"content": texte, "flags": 64}}

    m = re.fullmatch(r"cnx:(couper|remettre):(\d{1,12})", cid)
    if not m:
        return non("Bouton inconnu.")
    membre = p.get("member") or {}
    # Le bouton ne vaut que dans notre salon : le meme custom_id pose ailleurs
    # ne doit rien pouvoir faire.
    if str(p.get("channel_id") or "") != _etat()["salons"].get("general"):
        return non("Ce bouton ne marche que dans le salon des connexions.")
    miens = _roles_de(membre)
    if m.group(1) == "remettre":
        if not (_admin(membre) or ROLE_REMETTRE in miens):
            return non("Seul un BOSS peut remettre les accès.")
    elif not (_admin(membre) or miens & set(ROLES)):
        return non("Réservé aux managers, mini boss et boss.")
    import verif_discord as vd
    vd._EN_FOND(lambda: _agir(p, m.group(1), int(m.group(2))))
    return {"type": 6}


def _agir(p: Dict[str, Any], action: str, uid: int) -> None:
    import acces_mypuls as acces
    import multi_appareils as ma
    import pointage_discord as pt
    import verif_discord as vd
    u = (p.get("member") or {}).get("user") or {}
    qui = str((p.get("member") or {}).get("nick") or u.get("global_name") or u.get("username") or "?")
    par = f"discord:{u.get('username') or u.get('id') or '?'}"
    message = p.get("message") or {}
    mid = str(message.get("id") or "")

    def dire(texte):
        code, _ = pt._api("POST", f"/webhooks/{vd.app_de_reponse(p)}/{p.get('token')}",
                          json={"content": texte[:1900], "flags": 64, "allowed_mentions": {"parse": []}})
        if code not in (200, 201, 204):
            print(f"[connexions] réponse à {par} refusée ({code}) : {texte[:200]}", flush=True)

    try:
        noms = {}
        try:
            noms = ma.noms_comptes()
        except Exception:                               # noqa: BLE001
            pass

        def sur(ids):
            return ", ".join(str(noms.get(c, c)) for c in ids)

        if action == "couper":
            info = acces.equipe(force=True).get(uid)
            blocage = ma.pourquoi_pas_couper(info)
            if blocage:
                dire(f"Pas coupé : {blocage}.")
                return
            res = acces.couper(uid, acces.comptes_coupables(info), par, raison="bouton du salon des connexions")
        else:
            note = _etat()["coupes"].get(mid)
            if not note or int(note["uid"]) != uid:
                dire("Je ne retrouve pas cette coupure : remets les accès depuis la planche du site.")
                return
            res = acces.remettre(uid, note["cids"], par, raison="bouton du salon des connexions")
        echecs = "\n".join(f"{noms.get(x['creator_id'], x['creator_id'])} : {x['erreur']}" for x in res["echecs"])
        if res.get("erreur"):
            dire(f"Rien de fait : {res['erreur']}.")
            return
        if action == "remettre" and not res["echecs"]:
            ma.apres_remise(uid, par)
        if echecs:
            dire("MyPuls a refusé :\n" + echecs)
        if not res["faits"] and (echecs or action == "couper"):
            if not echecs:
                dire("Déjà coupé, rien à faire.")
            return
        if action == "couper":
            _noter_coupe(mid, uid, res["faits"], par)
        # Une remise incomplete garde son bouton, pour pouvoir reessayer.
        boutons = [_bouton_remettre(uid)] if action == "couper" or res["echecs"] else [_bouton_couper(uid)]
        embeds = [dict(e) for e in message.get("embeds") or []][:1] or [{}]
        ligne = (f"🚫 **Accès coupés par {_propre(qui)}** <t:{int(time.time())}:R> : {sur(res['faits'])}"
                 if action == "couper" else
                 f"✅ **Accès remis par {_propre(qui)}** <t:{int(time.time())}:R>" + (f" : {sur(res['faits'])}" if res["faits"] else ""))
        embeds[0]["description"] = ((embeds[0].get("description") or "") + "\n" + ligne).strip()[-4000:]
        embeds[0]["color"] = ROUGE if action == "couper" else VERT
        code, _ = pt._api("PATCH", f"/channels/{p.get('channel_id')}/messages/{mid}",
                          json={"embeds": embeds, "components": boutons, "allowed_mentions": {"parse": []}})
        if code != 200:
            dire(("Coupé" if action == "couper" else "Remis") + f" sur {sur(res['faits'])} (le message n'a pas pu être mis à jour).")
    except Exception as e:                              # noqa: BLE001
        print(f"[connexions] {action} {uid} : {type(e).__name__}: {e}", flush=True)
        dire(f"Échec, rien n'est garanti : {e}. Regarde la planche du site.")
