# -*- coding: utf-8 -*-
"""fiches_chatteurs.py — Ajouter un chatteur sur YouLab AGENCY, par formulaire.

Proprietaire, 26/12/2026 : « pour ajouter les infos, c'est mieux de faire un
bot. Le manager arrive, drop son arrobase, si l'arrobase n'est pas dans le
serveur ca ne le prend pas, drop les documents, et pour quel shift il est
prevu. Un rename automatique, avec le truc vert quand il est verifie. »

- 🪪・ajouter-chatteur : un bouton, vu des managers. Il ouvre UN formulaire :
  membre (liste du serveur), equipe et shift, prenom, models, documents.
- info-chatter-of / info-chatter-mym : L'HISTORIQUE, « toutes les personnes qui
  sont venues, qui sont parties ». La fiche et les documents y restent.
- info-of / info-mym : SEULEMENT LES PRESENTS, « ceux qui sont actifs
  actuellement, qui ont les roles ». Un chatteur qui a le role de son equipe et
  un shift y a sa fiche, meme sans passer par le formulaire (presents()). Elle
  renvoie aux documents : une piece d'identite n'est pas recopiee deux fois.
- Le membre recoit le role de son equipe, celui de son shift et ☑️・Identite
  verifiee, et devient « ✅ Prenom OF 20h-02h Emma ».

LE DEPART SE VOIT TOUT SEUL : celui qui quitte le serveur, ou perd le role de
son equipe, sort de info-of / info-mym, et son historique dit « parti le … ».
Une lecture ratee n'est pas un depart : seul un « membre inconnu » de Discord,
ou un membre lu sans son role, compte.

Les documents ne sont JAMAIS ecrits sur le serveur du site : ils passent en
memoire du formulaire au salon. Comme pointage_discord, aucun programme
branche sur Discord : les clics arrivent par /discord/interactions.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

PREFIXE = "fch:"
FICHIER_ETAT = Path(__file__).resolve().parent / "data" / "fiches_chatteurs.json"
#: {uid: "salon/message"} : ou sont les documents deposes avant le formulaire
#: (reprise des anciens salons, 26/12/2026). Le site le lit, ne l'ecrit pas.
FICHIER_ARCHIVES = FICHIER_ETAT.with_name("fiches_archives.json")
CATEGORIE_STAFF = "1508060921581277294"
#: Les salons qui existaient deja ; info-mym manquait, ce module le cree.
#: L'historique a ete refait au propre le 26/12/2026 (🪪・infos-chatteurs-of /
#: -mym, une fiche par personne) ; les anciens info-chatter-* restent a cote.
SALONS = {"info_OF": "1551724729587728434",
          "histo_OF": "1586466952472301658", "histo_MYM": "1586466958902173839"}
NOM_AJOUT, NOM_INFO_MYM = "🪪・ajouter-chatteur", "【🪪】info-mym"
RESPONSABLES = ("BOSS", "MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM")
ROLE_VERIFIE = "☑️・Identité vérifiée"
#: shift -> nom du role sur le serveur
SHIFTS = {"2-8": "02h-08h", "8-14": "08h-14h", "14-20": "14h-20h", "20-2": "20h-02h"}
DOCS_MAX, DOC_OCTETS = 5, 9 * 1024 * 1024       # 10 Mo par fichier : la limite de Discord pour un bot
VERT, GRIS = 0x30A46C, 0x6B7280

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle) != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[fiches-chatteurs] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(FICHIER_ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("salons", "messages", "fiches", "presents"):
        d.setdefault(k, {})
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(str(FICHIER_ETAT), d)


def _salon(d: Dict[str, Any], cle: str) -> Optional[str]:
    return SALONS.get(cle) or d["salons"].get(cle)


def pseudo(prenom: str, marche: str, shift: str, models: str) -> str:
    """« ✅ Ronel MYM 20h-02h Emma ». Discord coupe a 32 : les models d'abord,
    puis le prenom ; jamais l'equipe ni le shift."""
    fixe = f" {marche} {SHIFTS[shift]}"
    base = f"✅ {prenom}"[:32 - len(fixe)].rstrip() + fixe
    long = f"{base} {models}".strip()
    if len(long) <= 32:
        return long
    premier = re.split(r"[\s,/+-]+", models.strip())[0]
    return f"{base} {premier}" if len(base) + 1 + len(premier) <= 32 else base


# ─── le formulaire ───────────────────────────────────────────────────────────

def formulaire() -> Dict[str, Any]:
    choix = [{"label": f"{m} · {r}", "value": f"{m}:{s}"} for m in ("OF", "MYM") for s, r in SHIFTS.items()]
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi", "title": "Ajouter un chatteur", "components": [
        {"type": 18, "label": "Le chatteur", "description": "Il doit déjà être sur le serveur.",
         "component": {"type": 5, "custom_id": "membre", "min_values": 1, "max_values": 1, "required": True}},
        {"type": 18, "label": "Équipe et shift",
         "component": {"type": 3, "custom_id": "shift", "min_values": 1, "max_values": 1, "required": True, "options": choix}},
        {"type": 18, "label": "Prénom",
         "component": {"type": 4, "custom_id": "prenom", "style": 1, "min_length": 2, "max_length": 20, "required": True}},
        {"type": 18, "label": "Models", "description": "Exemple : Emma / Lola. Laisse vide si tu ne sais pas encore.",
         "component": {"type": 4, "custom_id": "models", "style": 1, "max_length": 60, "required": False}},
        {"type": 18, "label": "Documents", "description": f"{DOCS_MAX} fichiers au plus, 9 Mo chacun.",
         "component": {"type": 19, "custom_id": "docs", "min_values": 1, "max_values": DOCS_MAX, "required": True}}]}}


def lire_formulaire(data: Dict[str, Any]) -> Dict[str, Any]:
    champs: Dict[str, Any] = {}
    for c in data.get("components") or []:
        x = c.get("component") or {}
        champs[x.get("custom_id")] = x.get("values") if x.get("values") is not None else x.get("value")
    pieces = ((data.get("resolved") or {}).get("attachments") or {})
    marche, _, shift = str((champs.get("shift") or [""])[0]).partition(":")
    propre = lambda t: " ".join(re.sub(r"[`*_~|<>@#\[\]()]", " ", str(t or "")).split())      # noqa: E731
    return {"uid": str((champs.get("membre") or [""])[0]), "marche": marche, "shift": shift,
            "prenom": propre(champs.get("prenom")), "models": propre(champs.get("models")),
            "docs": [pieces[str(i)] for i in champs.get("docs") or [] if isinstance(pieces.get(str(i)), dict)]}


def _telecharger(piece: Dict[str, Any]) -> bytes:
    """Tout de suite : l'adresse signee d'une piece jointe expire."""
    import requests
    r = requests.get(str(piece.get("url")), timeout=(10, 60))
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.content


def _embed(f: Dict[str, Any]) -> Dict[str, Any]:
    parti = f.get("parti")
    # l'identifiant ne change jamais, meme s'il change de pseudo ou s'en va :
    # « si quelqu'un scam, je peux retrouver son arrobase » (26/12/2026)
    champs = [("Discord", f"<@{f['uid']}>"), ("Pseudo", f"`@{f['compte']}`"), ("Identifiant", f"`{f['uid']}`"), ("Équipe", f["marche"]), ("Shift", SHIFTS[f["shift"]]),
              ("Models", f["models"] or "à définir"), ("Ajouté", f"le {f['le']} par <@{f['par']}>")]
    if parti:
        champs.append(("Parti", f"le {parti}"))
    return {"title": f"{'🔴' if parti else '✅'} {f['prenom']}", "color": GRIS if parti else VERT,
            "fields": [{"name": n, "value": v[:1024], "inline": True} for n, v in champs]}


def enregistrer(s: Dict[str, Any], par: str) -> str:
    """Tout le travail apres l'envoi du formulaire ; rend ce que le manager lit."""
    import pointage_discord as pt
    gid, m, uid = pt.guilde(), s["marche"], s["uid"]
    code, membre = pt._api("GET", f"/guilds/{gid}/members/{uid}")
    if code == 404:
        return "❌ Cette personne n’est pas sur le serveur. Invite-la d’abord, puis recommence."
    if code != 200 or not isinstance(membre, dict):
        return f"❌ Discord ne répond pas ({code}). Rien n’est enregistré, recommence dans un instant."
    if (membre.get("user") or {}).get("bot"):
        return "❌ C’est un bot, pas un chatteur."
    fichiers = {}
    for i, p in enumerate(s["docs"]):
        nom = str(p.get("filename") or f"document-{i + 1}")
        if int(p.get("size") or 0) > DOC_OCTETS:
            return f"❌ {nom} est trop lourd (9 Mo au plus). Rien n’est enregistré."
        try:
            fichiers[f"files[{i}]"] = (nom, _telecharger(p), str(p.get("content_type") or "application/octet-stream"))
        except Exception as e:                          # noqa: BLE001
            print(f"[fiches-chatteurs] document illisible : {type(e).__name__}", flush=True)
            return f"❌ Je n’ai pas pu lire {nom}. Rien n’est enregistré, renvoie-le."
    if not fichiers:
        return "❌ Aucun document reçu. Rien n’est enregistré."
    with _VERROU:
        d = etat()
        cle = f"{uid}:{m}"
        avant = d["fiches"].get(cle) or {}
        f = {"uid": uid, "marche": m, "shift": s["shift"], "prenom": s["prenom"], "models": s["models"], "par": par,
             "compte": str((membre.get("user") or {}).get("username") or uid), "le": f"{pt._maintenant():%d/%m/%Y}"}
        histo, info = _salon(d, f"histo_{m}"), _salon(d, f"info_{m}")
        if not info:
            return f"❌ Le salon info-{m.lower()} n’existe pas encore. Réessaie dans 5 minutes."
        muet = {"parse": []}
        code, msg = pt._api("POST", f"/channels/{histo}/messages", files=fichiers,
                            data={"payload_json": json.dumps({"embeds": [_embed(f)], "allowed_mentions": muet})})
        if code not in (200, 201) or not isinstance(msg, dict):
            return f"❌ Discord a refusé la fiche ({code}). Rien n’est enregistré."
        f["histo"] = str(msg["id"])
        docs = {"type": 1, "components": [{"type": 2, "style": 5, "label": "Ses documents", "emoji": {"name": "📎"},
                                           "url": f"https://discord.com/channels/{gid}/{histo}/{f['histo']}"}]}
        code, msg = pt._api("POST", f"/channels/{info}/messages",
                            json={"embeds": [_embed(f)], "components": [docs], "allowed_mentions": muet})
        rates = []
        if code in (200, 201) and isinstance(msg, dict):
            f["info"] = str(msg["id"])
            if avant.get("info"):                       # deja present : sa nouvelle fiche remplace l'ancienne
                pt._api("DELETE", f"/channels/{info}/messages/{avant['info']}")
        else:
            rates.append(f"la fiche dans info-{m.lower()} ({code})")
            f["info"] = avant.get("info")
        # les roles : son equipe, son shift, identite verifiee
        noms = pt.roles(True)
        ids = {n.strip().upper(): i for i, n in noms.items()}
        a_lui = {str(r) for r in membre.get("roles") or []}
        for nom in (pt.MARCHES[m]["role"], SHIFTS[s["shift"]], ROLE_VERIFIE):
            rid = ids.get(nom.upper())
            ok = rid in a_lui or (rid and pt._api("PUT", f"/guilds/{gid}/members/{uid}/roles/{rid}")[0] in (200, 204))
            if not ok:
                rates.append(f"le rôle {nom}")
            elif nom == pt.MARCHES[m]["role"]:
                f["role_ok"] = True                     # sans lui, le releve le croirait parti
        # un ancien shift fausserait son retard au pointage ; celui de son autre equipe reste
        gardes = {s["shift"]} | {x["shift"] for k, x in d["fiches"].items()
                                 if x["uid"] == uid and k != cle and not x.get("parti")}
        for sh, nom in SHIFTS.items():
            rid = ids.get(nom.upper())
            if sh not in gardes and rid in a_lui and pt._api("DELETE", f"/guilds/{gid}/members/{uid}/roles/{rid}")[0] not in (200, 204):
                rates.append(f"retirer le rôle {nom}")
        nick = pseudo(s["prenom"], m, s["shift"], s["models"])
        if pt._api("PATCH", f"/guilds/{gid}/members/{uid}", json={"nick": nick})[0] not in (200, 204):
            rates.append("le renommage")
        d["fiches"][cle] = f
        _ecrire(d)
    texte = f"✅ **{s['prenom']}** est ajouté : {m}, {SHIFTS[s['shift']]}. Fiche dans <#{info}>, documents dans <#{histo}>."
    return texte + (f"\n⚠️ Pas passé : {', '.join(rates)}. À faire à la main." if rates else f"\nSon nom est maintenant « {nick} ».")


def _autorise(charge: Dict[str, Any]) -> bool:
    import pointage_discord as pt
    membre = charge.get("member") or {}
    try:
        if int(membre.get("permissions") or 0) & pt.ADMIN:
            return True
    except (TypeError, ValueError):
        pass
    noms = pt.roles()
    return any(noms.get(str(r), "").strip().upper() in RESPONSABLES for r in membre.get("roles") or [])


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Le bouton (type 3) puis le formulaire envoye (type 5)."""
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None

    def rep(texte):
        return {"type": 4, "data": {"content": texte, "flags": 64}}

    if not _autorise(charge):
        return rep("Réservé aux managers.")
    if cid == f"{PREFIXE}ajout" and charge["type"] == 3:
        return formulaire()
    if cid != f"{PREFIXE}envoi" or charge["type"] != 5:
        return rep("Bouton inconnu.")
    s = lire_formulaire(data)
    if s["marche"] not in ("OF", "MYM") or s["shift"] not in SHIFTS or not s["uid"].isdigit() or not s["prenom"]:
        return rep("❌ Formulaire incomplet, recommence.")
    par = str(((charge.get("member") or {}).get("user") or {}).get("id") or "")
    import verif_discord as vd

    def travail():
        try:
            texte = enregistrer(s, par)
        except Exception as e:                          # noqa: BLE001
            print(f"[fiches-chatteurs] ajout : {type(e).__name__}: {e}", flush=True)
            texte = "❌ Erreur pendant l’ajout. Vérifie dans les salons d’infos avant de recommencer."
        for _ in range(4):
            code, _r = vd.api("PATCH", f"/webhooks/{vd.app_de_reponse(charge)}/{charge.get('token')}/messages/@original",
                              json={"content": texte, "allowed_mentions": {"parse": []}})
            if code != 404:                             # 404 : plus rapide que l'accuse de reception
                break
            time.sleep(1)
    vd._EN_FOND(travail)
    return {"type": 5, "data": {"flags": 64}}           # « réfléchit… », remplace par la reponse


# ─── toutes les 5 minutes ────────────────────────────────────────────────────

def installer() -> None:
    """Le salon d'ajout, son bouton, et info-mym. Ne cree que ce qui manque."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if d["salons"].get("ajout") and d["salons"].get("info_MYM") and d["messages"].get("bouton"):
            return
        gid = pt.guilde()
        c, moi = pt._api("GET", "/users/@me")
        if not gid or c != 200 or not isinstance(moi, dict):
            raise RuntimeError(f"serveur ou bot introuvable ({c})")

        def creer(cle, nom, sujet, noms_roles):
            if d["salons"].get(cle):
                return
            droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
                      {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]
            for n in noms_roles:
                rid = pt._id_role(n)
                if not rid:
                    raise RuntimeError(f"rôle {n} introuvable")
                droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json={
                "name": nom, "type": 0, "parent_id": CATEGORIE_STAFF, "topic": sujet, "permission_overwrites": droits})
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {nom} refusée ({c})")
            d["salons"][cle] = str(s["id"])
            _ecrire(d)
        creer("info_MYM", NOM_INFO_MYM, "Les chatteurs MYM présents, avec leurs informations.",
              ("BOSS", "MANAGEW CHETTEW", "MANAGER MYM"))
        creer("ajout", NOM_AJOUT, "Ajouter un chatteur : ses informations, ses documents, son shift.", RESPONSABLES)
        if not d["messages"].get("bouton"):
            c, msg = pt._api("POST", f"/channels/{d['salons']['ajout']}/messages", json={
                "embeds": [{"title": "🪪 Ajouter un chatteur", "color": VERT}],
                "components": [{"type": 1, "components": [{"type": 2, "style": 3, "label": "Ajouter un chatteur",
                                                           "emoji": {"name": "➕"}, "custom_id": f"{PREFIXE}ajout"}]}]})
            if c not in (200, 201) or not isinstance(msg, dict):
                raise RuntimeError(f"bouton refusé ({c})")
            d["messages"]["bouton"] = str(msg["id"])
            _ecrire(d)


def relever_departs(maintenant: Optional[datetime] = None) -> List[str]:
    import pointage_discord as pt
    gid, partis = pt.guilde(), []
    for cle in [k for k, f in etat()["fiches"].items() if not f.get("parti")]:
        with _VERROU:
            d = etat()
            f = d["fiches"].get(cle) or {}
            if not f or f.get("parti"):
                continue
            code, membre = pt._api("GET", f"/guilds/{gid}/members/{f['uid']}")
            if code == 404 and (membre or {}).get("code") == 10007:         # « Unknown Member »
                pass
            elif code == 200 and isinstance(membre, dict) and f.get("role_ok"):
                rid = pt._id_role(pt.MARCHES[f["marche"]]["role"])
                if not rid or rid in {str(r) for r in membre.get("roles") or []}:
                    continue
            else:
                continue
            if f.get("info"):
                c, _ = pt._api("DELETE", f"/channels/{_salon(d, 'info_' + f['marche'])}/messages/{f['info']}")
                if c not in (200, 204, 404):
                    continue                            # retente au prochain passage
            f.update(parti=f"{pt._maintenant(maintenant):%d/%m/%Y}", info=None)
            _ecrire(d)
            c, _ = pt._api("PATCH", f"/channels/{_salon(d, 'histo_' + f['marche'])}/messages/{f['histo']}",
                           json={"embeds": [_embed(f)]})
            if c != 200:
                dire(f"histo{cle}", f"départ de {f['compte']} non écrit dans l'historique ({c})")
            partis.append(f["compte"])
    return partis


def _carte(gid: str, p: Dict[str, str], docs: str) -> Dict[str, Any]:
    champs = [("Discord", f"<@{p['uid']}>"), ("Pseudo", f"`@{p['compte']}`"), ("Identifiant", f"`{p['uid']}`"), ("Horaire", p["shift"])]
    if not docs:
        champs.append(("Documents", "⚠️ Aucun retrouvé"))
    corps: Dict[str, Any] = {"embeds": [{"title": f"✅ {p['nom']}", "color": VERT,
                                         "fields": [{"name": n, "value": v, "inline": True} for n, v in champs]}],
                             "components": [], "allowed_mentions": {"parse": []}}
    if docs:
        corps["components"] = [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Ses documents", "emoji": {"name": "📎"},
                                                           "url": f"https://discord.com/channels/{gid}/{docs}"}]}]
    return corps


def presents() -> Dict[str, int]:
    """info-of / info-mym suivent les roles. Ceux du formulaire y ont deja leur
    fiche (relever_departs s'en occupe)."""
    import noms_equipe
    import pointage_discord as pt
    gid, roles = pt.guilde(), pt.roles()
    code, membres = pt._api("GET", f"/guilds/{gid}/members?limit=1000")
    # une lecture ratee n'est pas un depart : on ne touche a rien
    if not roles or code != 200 or not isinstance(membres, list) or not membres:
        raise RuntimeError(f"membres illisibles ({code})")
    noms = noms_equipe.etat()["racines"]
    archives = safe_json.load(str(FICHIER_ARCHIVES), default=None) or {}
    par_uid = {str(m["user"]["id"]): m for m in membres}
    voulus = {}
    for uid, r in noms_equipe.ranger(membres, roles).items():
        m = par_uid[uid]
        nom = noms.get(uid) or noms_equipe.racine(m.get("nick"), m["user"].get("global_name"), m["user"].get("username"))
        for marche in r["listes"]:
            if marche in pt.MARCHES:
                voulus[f"{uid}:{marche}"] = {"uid": uid, "nom": nom, "compte": str(m["user"].get("username") or uid),
                                             "shift": " et ".join(r["shifts"]), "marche": marche}
    bilan = {"poses": 0, "retires": 0}
    with _VERROU:
        d = etat()
        for cle, x in list(d["presents"].items()):
            du_formulaire = (d["fiches"].get(cle) or {}).get("info")
            if cle in voulus and not du_formulaire:
                continue
            c, _ = pt._api("DELETE", f"/channels/{x['salon']}/messages/{x['id']}")
            if c in (200, 204, 404):
                d["presents"].pop(cle)
                _ecrire(d)
                bilan["retires"] += 1
        for cle, p in sorted(voulus.items(), key=lambda kv: (kv[1]["marche"], kv[1]["shift"], kv[1]["nom"].lower())):
            fiche, salon = d["fiches"].get(cle) or {}, _salon(d, f"info_{p['marche']}")
            if fiche.get("info") or not salon:
                continue
            docs = f"{_salon(d, 'histo_' + p['marche'])}/{fiche['histo']}" if fiche.get("histo") else str(archives.get(p["uid"]) or "")
            corps, x = _carte(gid, p, docs), d["presents"].get(cle) or {}
            if x.get("empreinte") == repr(corps):
                continue
            c, r = pt._api("PATCH", f"/channels/{salon}/messages/{x['id']}", json=corps) if x.get("id") else (404, None)
            if c == 404:
                c, r = pt._api("POST", f"/channels/{salon}/messages", json=corps)
            if c not in (200, 201) or not isinstance(r, dict):
                raise RuntimeError(f"fiche de {p['nom']} refusée ({c})")
            d["presents"][cle] = {"id": str(r["id"]), "salon": salon, "empreinte": repr(corps)}
            _ecrire(d)
            bilan["poses"] += 1
    return bilan


def un_tour() -> None:
    try:
        installer()
        dire("installation", "")
    except Exception as e:                              # noqa: BLE001
        dire("installation", f"installation : {type(e).__name__}: {e}")
    relever_departs()
    try:
        presents()
        dire("presents", "")
    except Exception as e:                              # noqa: BLE001
        dire("presents", f"présents : {type(e).__name__}: {e}")
