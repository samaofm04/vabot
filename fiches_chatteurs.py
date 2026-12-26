# -*- coding: utf-8 -*-
"""fiches_chatteurs.py — Ajouter un chatteur sur YouLab AGENCY, par formulaire.

Proprietaire, 26/12/2026 : « pour ajouter les infos, c'est mieux de faire un
bot. Le manager arrive, drop son arrobase, si l'arrobase n'est pas dans le
serveur ca ne le prend pas, drop les documents, et pour quel shift il est
prevu. Un rename automatique, avec le truc vert quand il est verifie. »

- ➕・ajouter-chatteur : deux boutons, OF et MYM. Le manager choisit parmi ceux
  qui ont deja ce role (« le tag OF ou le tag MYM, ca lui met moins de choix »),
  ceux sans documents d'abord, puis remplit : shift, prenom, models, documents.
  « Pas encore le role » garde la liste entiere du serveur.
- info-chatter-of / info-chatter-mym : L'HISTORIQUE, « toutes les personnes qui
  sont venues, qui sont parties ». La fiche et les documents y restent.
- info-of / info-mym : SEULEMENT LES PRESENTS, « ceux qui sont actifs
  actuellement, qui ont les roles ». Un chatteur qui a le role de son equipe et
  un shift y a sa fiche, meme sans passer par le formulaire (presents()), avec
  ses documents : un lien vers l'historique ne lui suffisait pas (« remets-les
  aussi au niveau des actifs », 26/12/2026). Les deux salons ont les memes acces.
- Le membre recoit le role de son equipe, celui de son shift et ☑️・Identite
  verifiee, et prend son nom (noms_equipe : « Ronel · 20h-02h MYM »).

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
from typing import Any, Dict, List, Optional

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
NOM_AJOUT, NOM_INFO_MYM = "➕・ajouter-chatteur", "🟢・infos-mym-actifs"
RESPONSABLES = ("BOSS", "MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM")
ROLE_VERIFIE = "☑️・Identité vérifiée"
#: shift -> nom du role sur le serveur
SHIFTS = {"2-8": "02h-08h", "8-14": "08h-14h", "14-20": "14h-20h", "20-2": "20h-02h"}
DOCS_MAX, DOC_OCTETS = 5, 9 * 1024 * 1024       # 10 Mo par fichier : la limite de Discord pour un bot
SALON_MARCHES = ("OF", "MYM")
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


def _archives() -> Dict[str, str]:
    x = safe_json.load(str(FICHIER_ARCHIVES), default=None)
    return x if isinstance(x, dict) else {}


def _documents(d: Dict[str, Any], archives: Dict[str, str], uid: str, marche: str) -> str:
    """« salon/message » de ses documents, ou "". Ceux de son autre equipe valent aussi."""
    for m in sorted(SALON_MARCHES, key=lambda x: x != marche):
        f = d["fiches"].get(f"{uid}:{m}") or {}
        if f.get("histo"):
            return f"{_salon(d, 'histo_' + m)}/{f['histo']}"
    return str(archives.get(uid) or "")


# ─── le formulaire ───────────────────────────────────────────────────────────

def _boutons() -> List[Dict[str, Any]]:
    return [{"type": 1, "components": [
        {"type": 2, "style": 1, "label": "Chatteur OF", "emoji": {"name": "➕"}, "custom_id": f"{PREFIXE}qui:OF"},
        {"type": 2, "style": 1, "label": "Chatteur MYM", "emoji": {"name": "➕"}, "custom_id": f"{PREFIXE}qui:MYM"}]}]


def choisir(marche: str) -> Dict[str, Any]:
    """Ceux qui ont le role de l'equipe, ceux sans documents d'abord. Un menu
    tient 25 personnes ; un message, 5 rangees, dont une pour le bouton."""
    import noms_equipe
    import pointage_discord as pt
    d, noms = etat(), noms_equipe.etat()["racines"]
    code, membres = pt._api("GET", f"/guilds/{pt.guilde()}/members?limit=1000")
    if code != 200 or not isinstance(membres, list):
        return {"content": "❌ Discord ne répond pas, réessaie dans un instant."}
    roles, archives, gens = pt.roles(), _archives(), []
    for m in membres:
        u = m.get("user") or {}
        siens = [roles.get(str(r), "").strip() for r in m.get("roles") or []]
        if u.get("bot") or pt.MARCHES[marche]["role"].upper() not in {n.upper() for n in siens}:
            continue
        uid = str(u["id"])
        nom = noms.get(uid) or noms_equipe.racine(m.get("nick"), u.get("global_name"), u.get("username"))
        shift = " et ".join(n for n in siens if pt.shift_du_role(n))
        a = bool(_documents(d, archives, uid, marche))
        gens.append((a, nom.lower(), {"label": nom[:100], "value": uid, "emoji": {"name": "✅" if a else "🆕"},
                                      "description": f"@{u.get('username')} · {shift or 'pas de shift'} · {'documents ok' if a else 'sans documents'}"[:100]}))
    gens = [o for _, _, o in sorted(gens, key=lambda g: g[:2])][:100]
    rangees = [{"type": 1, "components": [{"type": 3, "custom_id": f"{PREFIXE}choix:{marche}:{i}", "options": gens[i:i + 25],
                                           "placeholder": "Choisis le chatteur" + (f" ({i // 25 + 1})" if len(gens) > 25 else "")}]}
               for i in range(0, len(gens), 25)]
    rangees.append({"type": 1, "components": [{"type": 2, "style": 2, "label": f"Il n’a pas encore le rôle {marche}",
                                               "custom_id": f"{PREFIXE}autre:{marche}"}]})
    return {"content": f"**Quel chatteur {marche} ?**" if gens else f"Personne n’a le rôle {marche} pour l’instant.", "components": rangees}


def formulaire(marche: str, uid: str = "") -> Dict[str, Any]:
    """Sans uid : la liste du serveur en plus. Rien a relire chez Discord ici,
    un formulaire doit partir dans les 3 s."""
    import noms_equipe
    nom = noms_equipe.etat()["racines"].get(uid, "") if uid else ""
    prenom = {"type": 4, "custom_id": "prenom", "style": 1, "min_length": 2, "max_length": 20, "required": True}
    if 2 <= len(nom) <= 20:
        prenom["value"] = nom
    membre = [] if uid else [
        {"type": 18, "label": "Le chatteur", "description": "Il doit déjà être sur le serveur.",
         "component": {"type": 5, "custom_id": "membre", "min_values": 1, "max_values": 1, "required": True}}]
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi:{marche}:{uid}", "title": f"Ajouter un chatteur {marche}", "components": membre + [
        {"type": 18, "label": "Son horaire",
         "component": {"type": 3, "custom_id": "shift", "min_values": 1, "max_values": 1, "required": True,
                       "options": [{"label": r, "value": s} for s, r in SHIFTS.items()]}},
        {"type": 18, "label": "Prénom", "component": prenom},
        {"type": 18, "label": "Models", "description": "Exemple : Emma / Lola. Laisse vide si tu ne sais pas encore.",
         "component": {"type": 4, "custom_id": "models", "style": 1, "max_length": 60, "required": False}},
        {"type": 18, "label": "Documents", "description": f"{DOCS_MAX} fichiers au plus, 9 Mo chacun.",
         "component": {"type": 19, "custom_id": "docs", "min_values": 1, "max_values": DOCS_MAX, "required": True}}]}}


def lire_formulaire(data: Dict[str, Any], marche: str, uid: str) -> Dict[str, Any]:
    champs: Dict[str, Any] = {}
    for c in data.get("components") or []:
        x = c.get("component") or {}
        champs[x.get("custom_id")] = x.get("values") if x.get("values") is not None else x.get("value")
    pieces = ((data.get("resolved") or {}).get("attachments") or {})
    propre = lambda t: " ".join(re.sub(r"[`*_~|<>@#\[\]()]", " ", str(t or "")).split())      # noqa: E731
    return {"uid": uid or str((champs.get("membre") or [""])[0]), "marche": marche, "shift": str((champs.get("shift") or [""])[0]),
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
        f = {"uid": uid, "marche": m, "shift": s["shift"], "prenom": s["prenom"], "models": s["models"], "par": par,
             "compte": str((membre.get("user") or {}).get("username") or uid), "le": f"{pt._maintenant():%d/%m/%Y}"}
        histo, info = _salon(d, f"histo_{m}"), _salon(d, f"info_{m}")
        muet = {"parse": []}
        code, msg = pt._api("POST", f"/channels/{histo}/messages", files=fichiers,
                            data={"payload_json": json.dumps({"embeds": [_embed(f)], "allowed_mentions": muet})})
        if code not in (200, 201) or not isinstance(msg, dict):
            return f"❌ Discord a refusé la fiche ({code}). Rien n’est enregistré."
        f["histo"] = str(msg["id"])
        rates = []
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
        d["fiches"][cle] = f
        _ecrire(d)
    # son nom et sa fiche chez les actifs : les deux releves automatiques, tout
    # de suite au lieu d'attendre 5 minutes
    import noms_equipe
    noms_equipe._changer(lambda x: x["racines"].__setitem__(uid, s["prenom"]))
    for quoi, faire in (("la fiche chez les actifs", presents), ("son nom", noms_equipe.un_tour)):
        try:
            faire()
        except Exception as e:                          # noqa: BLE001
            print(f"[fiches-chatteurs] {quoi} : {type(e).__name__}: {e}", flush=True)
            rates.append(f"{quoi} (nouvel essai dans 5 minutes)")
    texte = f"✅ **{s['prenom']}** est ajouté : {m}, {SHIFTS[s['shift']]}. Fiche dans <#{info}>, documents dans <#{histo}>."
    return texte + (f"\n⚠️ Pas passé : {', '.join(rates)}." if rates else "")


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


def _apres(charge: Dict[str, Any], faire, rate: Dict[str, Any]) -> None:
    """Le travail long, en fond ; sa reponse remplace « réfléchit… »."""
    import verif_discord as vd

    def travail():
        try:
            corps = faire()
        except Exception as e:                          # noqa: BLE001
            print(f"[fiches-chatteurs] {type(e).__name__}: {e}", flush=True)
            corps = rate
        for _ in range(4):
            code, _r = vd.api("PATCH", f"/webhooks/{vd.app_de_reponse(charge)}/{charge.get('token')}/messages/@original",
                              json={**corps, "allowed_mentions": {"parse": []}})
            if code != 404:                             # 404 : plus rapide que l'accuse de reception
                break
            time.sleep(1)
    vd._EN_FOND(travail)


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
    action, _, reste = cid[len(PREFIXE):].partition(":")
    marche, _, uid = reste.partition(":")
    clic = charge["type"] == 3
    if clic and action == "ajout":                      # l'ancien bouton, avant sa mise a jour
        return {"type": 4, "data": {"content": "**Quelle équipe ?**", "components": _boutons(), "flags": 64}}
    if marche not in SALON_MARCHES:
        return rep("Bouton inconnu.")
    if clic and action == "qui":
        # la liste des membres se lit chez Discord : plus long que les 3 s d'un clic
        _apres(charge, lambda: choisir(marche), {"content": "❌ Erreur, réessaie dans un instant."})
        return {"type": 5, "data": {"flags": 64}}
    if clic and action == "choix":
        return formulaire(marche, str((data.get("values") or [""])[0]))
    if clic and action == "autre":
        return formulaire(marche)
    if action != "envoi" or clic:
        return rep("Bouton inconnu.")
    s = lire_formulaire(data, marche, uid)
    if s["shift"] not in SHIFTS or not s["uid"].isdigit() or not s["prenom"]:
        return rep("❌ Formulaire incomplet, recommence.")
    par = str(((charge.get("member") or {}).get("user") or {}).get("id") or "")
    _apres(charge, lambda: {"content": enregistrer(s, par)},
           {"content": "❌ Erreur pendant l’ajout. Vérifie dans les salons d’infos avant de recommencer."})
    return {"type": 5, "data": {"flags": 64}}           # « réfléchit… », remplace par la reponse


# ─── toutes les 5 minutes ────────────────────────────────────────────────────

def installer() -> None:
    """Le salon d'ajout, son bouton, et info-mym. Ne cree que ce qui manque."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if d["salons"].get("ajout") and d["salons"].get("info_MYM") and d["messages"].get("bouton") and d["messages"].get("version") == 2:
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
        corps = {"embeds": [{"title": "➕ Ajouter un chatteur", "color": VERT, "description": "Choisis son équipe."}], "components": _boutons()}
        mid, c, msg = d["messages"].get("bouton"), 404, None
        if mid:
            c, msg = pt._api("PATCH", f"/channels/{d['salons']['ajout']}/messages/{mid}", json=corps)
        if c == 404:
            c, msg = pt._api("POST", f"/channels/{d['salons']['ajout']}/messages", json=corps)
        if c not in (200, 201) or not isinstance(msg, dict):
            raise RuntimeError(f"bouton refusé ({c})")
        d["messages"].update(bouton=str(msg.get("id") or mid), version=2)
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
            f.update(parti=f"{pt._maintenant(maintenant):%d/%m/%Y}")
            _ecrire(d)
            c, _ = pt._api("PATCH", f"/channels/{_salon(d, 'histo_' + f['marche'])}/messages/{f['histo']}",
                           json={"embeds": [_embed(f)]})
            if c != 200:
                dire(f"histo{cle}", f"départ de {f['compte']} non écrit dans l'historique ({c})")
            partis.append(f["compte"])
    return partis


def _fichiers_de(docs: str) -> Dict[str, Any]:
    """Les pieces du message « salon/message », en memoire, relues chez Discord :
    l'adresse d'une piece jointe expire."""
    import pointage_discord as pt
    salon, _, mid = docs.partition("/")
    c, m = pt._api("GET", f"/channels/{salon}/messages/{mid}")
    pieces = (m.get("attachments") or []) if c == 200 and isinstance(m, dict) else []
    if not pieces:
        raise RuntimeError(f"documents illisibles ({c})")
    return {f"files[{i}]": (str(x.get("filename") or f"document-{i + 1}"), _telecharger(x),
                            str(x.get("content_type") or "application/octet-stream")) for i, x in enumerate(pieces)}


def _carte(gid: str, p: Dict[str, str], docs: str, joints: bool) -> Dict[str, Any]:
    champs = [("Discord", f"<@{p['uid']}>"), ("Pseudo", f"`@{p['compte']}`"), ("Identifiant", f"`{p['uid']}`"), ("Horaire", p["shift"])]
    if p.get("models"):
        champs.append(("Models", p["models"]))
    if not docs:
        champs.append(("Documents", "⚠️ Aucun retrouvé"))
    corps: Dict[str, Any] = {"embeds": [{"title": f"✅ {p['nom']}", "color": VERT,
                                         "fields": [{"name": n, "value": v, "inline": True} for n, v in champs]}],
                             "components": [], "allowed_mentions": {"parse": []}}
    if docs and not joints:                             # pas pu les joindre : au moins le lien
        corps["components"] = [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Ses documents", "emoji": {"name": "📎"},
                                                           "url": f"https://discord.com/channels/{gid}/{docs}"}]}]
    return corps


def presents() -> Dict[str, int]:
    """infos-of-actifs / infos-mym-actifs suivent les roles, avec ou sans
    formulaire : une seule facon d'y entrer et d'en sortir."""
    import noms_equipe
    import pointage_discord as pt
    gid, roles = pt.guilde(), pt.roles()
    code, membres = pt._api("GET", f"/guilds/{gid}/members?limit=1000")
    # une lecture ratee n'est pas un depart : on ne touche a rien
    if not roles or code != 200 or not isinstance(membres, list) or not membres:
        raise RuntimeError(f"membres illisibles ({code})")
    noms = noms_equipe.etat()["racines"]
    archives = _archives()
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
            if cle in voulus:
                continue
            c, _ = pt._api("DELETE", f"/channels/{x['salon']}/messages/{x['id']}")
            if c in (200, 204, 404):
                d["presents"].pop(cle)
                _ecrire(d)
                bilan["retires"] += 1
        for cle, p in sorted(voulus.items(), key=lambda kv: (kv[1]["marche"], kv[1]["shift"], kv[1]["nom"].lower())):
            fiche, salon = d["fiches"].get(cle) or {}, _salon(d, f"info_{p['marche']}")
            if not salon:
                continue
            p["models"] = str(fiche.get("models") or "")
            docs, x = _documents(d, archives, p["uid"], p["marche"]), d["presents"].get(cle) or {}
            fichiers = None
            if docs and x.get("docs") != docs:
                try:
                    fichiers = _fichiers_de(docs)
                    dire(f"docs{cle}", "")
                except Exception as e:                  # noqa: BLE001
                    dire(f"docs{cle}", f"documents de {p['nom']} pas joints, nouvel essai : {type(e).__name__}: {e}")
            joints = bool(fichiers) or bool(docs and x.get("docs") == docs)
            corps = _carte(gid, p, docs, joints)
            if x.get("empreinte") == repr(corps) and not fichiers:
                continue
            # sans « attachments », une modification garde les pieces deja la
            kw: Dict[str, Any] = {"json": corps}
            if fichiers:
                noms_f = [{"id": n, "filename": v[0]} for n, v in enumerate(fichiers.values())]
                kw = {"data": {"payload_json": json.dumps({**corps, "attachments": noms_f})}, "files": fichiers}
            c, r = pt._api("PATCH", f"/channels/{salon}/messages/{x['id']}", **kw) if x.get("id") else (404, None)
            if c == 404:
                if x.get("id") and joints and not fichiers:         # message efface : ses pieces avec
                    d["presents"].pop(cle)
                    _ecrire(d)
                    continue                            # repose en entier au prochain passage
                c, r = pt._api("POST", f"/channels/{salon}/messages", **kw)
            if c not in (200, 201) or not isinstance(r, dict):
                raise RuntimeError(f"fiche de {p['nom']} refusée ({c})")
            d["presents"][cle] = {"id": str(r["id"]), "salon": salon, "empreinte": repr(corps), "docs": docs if joints else ""}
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
