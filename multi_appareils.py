# -*- coding: utf-8 -*-
"""Un membre MyPuls connecte a deux endroits a la fois : on coupe son chat.

Le proprietaire soupconnait des comptes de chatteurs pirates ou pretes : un
meme identifiant ouvert sur deux appareils en meme temps, dont un ailleurs.
Il veut que le serveur coupe tout seul, et pouvoir remettre d'un clic.

D'OU VIENT L'INFORMATION

De la page « Equipe en direct » de MyPuls (/creator/team-live), qui se
rafraichit toutes les 10 s en lisant /creator/team-live/data avec la
session du site (ses cookies). Pour chaque membre connecte : ses appareils
(navigateur, systeme, ville, operateur, IP, cle d'appareil) et ses onglets.
Le connecteur MyPuls (MCP) ne donne PAS ces appareils : seulement « en
ligne oui/non » et des minutes. Verifie le 23/12/2026.

« MEME ENDROIT » = MEME CONNEXION = MEME ADRESSE IP

Le proprietaire : « si c'est au meme endroit c'est ok, si c'est pas le meme
endroit c'est bizarre, c'est pas la meme connexion ». La ville et
l'operateur ne prouvent rien : le 23/12, quatre chatteurs de Cotonou
sortaient tous par le meme operateur (SBIN). Un PC branche sur le partage
de connexion du telephone, ou deux appareils sur la meme box, sortent par
la MEME IP : c'est le cas tolere. En IPv6 on compare le /64, le reseau du
foyer, parce que chaque appareil y tire sa propre adresse.

Deux telephones chacun sur ses donnees mobiles sortent par deux IP, meme
assis cote a cote : ils sont coupes, et le proprietaire les remet. Une fois
remis, CES appareils-la ne recoupent plus pendant TOLERANCE_JOURS.

COUPER = NE PLUS POUVOIR CHATTER, PAS DISPARAITRE DE L'EQUIPE

On ne retire pas l'acces : un membre a zero droit disparait de la page
Equipe, et set_team_member_access ne sait plus le remettre (il faut alors
le reinviter par e-mail, que le MCP ne montre pas — vu le 22/12 avec Aade).
On pose a la place PERMS_COUPE, une seule permission sans chat, sur chacun
de ses comptes ; ses droits d'avant sont gardes et rendus tels quels.

CE QU'ON NE TOUCHE JAMAIS

- Amelia_xoxo MYM (769) : le proprietaire, deux fois le 22/12 : « un truc
  completement a part », ne jamais toucher aux personnes qui y ont acces.
  Un membre qui y a acces est SEULEMENT signale.
- Lia (3992), marche US : « tu touches pas du tout ». Son compte Lia reste
  tel quel ; ses autres comptes sont coupes.
- Les admins (gestion d'equipe) et les cles API : MyPuls refuse de toute
  facon de les modifier par le MCP. Signales seulement.

NE JAMAIS ECARTER EN SILENCE

Un membre a deux appareils dont une IP manque, une coupure refusee par
MyPuls, une page qui ne repond plus : tout part en message au proprietaire.
Le cog (cogs/multiappareils.py) ne fait qu'envoyer ce que tour() rend.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "multi_appareils.json"

URL_DIRECT = "https://mypuls.app/creator/team-live/data"
URL_MCP = "https://mypuls.app/api/v1/mcp"

COMPTES_INTOUCHABLES = {769: "Amelia_xoxo MYM", 3992: "Lia"}
#: Le seul compte dont un acces suffit a rendre le membre intouchable.
COMPTE_A_PART = 769
#: « Chat - Revenu individuel » : ne requiert rien et n'ouvre aucun chat.
#: Garder une permission garde le membre dans l'equipe (voir plus haut).
PERMS_COUPE = ["MESSAGING_MONEY"]
PERMS_ADMIN = {"TEAM_ACCESS", "TEAM_ACCESS_SCOPED"}
TOLERANCE_JOURS = 30
#: Un signalement sans coupure (admin, Amelia MYM, IP manquante) ne se
#: repete pas a chaque minute pour les memes appareils.
RAPPEL_SIGNALEMENT_S = 6 * 3600
#: La liste de l'equipe ne change pas d'une minute a l'autre.
CACHE_EQUIPE_S = 300

#: tour() et reactiver() lisent puis ecrivent le meme fichier, depuis deux
#: fils du bot (la boucle et le clic du bouton) : sans ce verrou, la fin
#: d'un tour reecrivait une reactivation faite pendant ses appels.
_VERROU = threading.RLock()


# ---------------------------------------------------------------- etat ----

def _etat_vide() -> Dict[str, Any]:
    return {"couper": True, "coupes": {}, "tolerances": {}, "signales": {},
            "lecture": {"ok": None, "depuis": 0, "erreur": ""}}


def charger() -> Dict[str, Any]:
    e = safe_json.load(ETAT, None)
    base = _etat_vide()
    if isinstance(e, dict):
        base.update(e)
    return base


def sauver(e: Dict[str, Any]) -> None:
    safe_json.write(ETAT, e)


# ------------------------------------------------------------ MyPuls ----

def lire_direct() -> Dict[str, Any]:
    """La page Equipe en direct, ou la raison pour laquelle on ne l'a pas."""
    import mypuls
    s = mypuls._make_session()
    if s is None:
        return {"ok": False, "erreur": "aucun cookie MyPuls sur le serveur"}
    try:
        r = s.get(URL_DIRECT, timeout=20, headers={
            "Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
    except Exception as ex:
        return {"ok": False, "erreur": "MyPuls ne répond pas (%s)" % type(ex).__name__}
    try:
        mypuls._save_rotated_cookies(s)
    except Exception:
        pass
    if mypuls.verification_demandee(r):
        return {"ok": False, "erreur": "MyPuls demande de confirmer la connexion du site (code par e-mail)"}
    if r.status_code != 200 or "json" not in (r.headers.get("content-type") or ""):
        return {"ok": False, "erreur": "réponse HTTP %s (%s) : cookie MyPuls mort ?"
                % (r.status_code, (r.headers.get("content-type") or "?").split(";")[0])}
    try:
        d = r.json()
    except ValueError:
        return {"ok": False, "erreur": "réponse illisible"}
    return {"ok": True, "membres": d.get("members") or [], "genere": d.get("generatedAt")}


def mcp(nom: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Un outil du connecteur MyPuls, appele avec la cle API du site.

    Le meme serveur que celui de Claude (https://mypuls.app/api/v1/mcp) :
    il accepte la cle API ordinaire en Bearer (essaye le 23/12). Rend le
    structuredContent, ou {"erreur": ...}."""
    import requests
    import mypuls
    tok = mypuls.api_token()
    if not tok:
        return {"erreur": "aucune cle API MyPuls"}
    h = dict(mypuls._entetes_api(tok))
    h["Accept"] = "application/json, text/event-stream"
    h["Content-Type"] = "application/json"
    corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": nom, "arguments": args}}
    try:
        r = requests.post(URL_MCP, headers=h, json=corps, timeout=90)
    except Exception as ex:
        return {"erreur": "MyPuls ne répond pas (%s)" % type(ex).__name__}
    t = r.text or ""
    try:
        d = json.loads(t[t.find("{"):t.rfind("}") + 1])
    except ValueError:
        return {"erreur": "HTTP %s, réponse illisible" % r.status_code}
    if d.get("error"):
        return {"erreur": str(d["error"].get("message") or d["error"])[:300]}
    res = d.get("result") or {}
    if res.get("isError"):
        txt = " ".join(c.get("text", "") for c in res.get("content") or [])
        return {"erreur": txt[:300] or "refusé"}
    return res.get("structuredContent") or {}


_cache_equipe: Dict[str, Any] = {"t": 0.0, "membres": {}}


def equipe(force: bool = False) -> Dict[int, Dict[str, Any]]:
    """user_id -> {name, accounts: [{creator_id, permissions}], admin}."""
    if not force and time.time() - _cache_equipe["t"] < CACHE_EQUIPE_S and _cache_equipe["membres"]:
        return _cache_equipe["membres"]
    d = mcp("list_team_members", {"presence_days": 0, "with_catalog": False,
                                  "include_invitations": False})
    if "erreur" in d:
        raise RuntimeError("liste de l'équipe MyPuls : " + d["erreur"])
    out = {}
    for m in d.get("members") or []:
        perms = set(m.get("permissions") or [])
        for a in m.get("accounts") or []:
            perms |= set(a.get("permissions") or [])
        out[int(m["user_id"])] = {
            "name": m.get("name") or "",
            "accounts": [{"creator_id": int(a["creator_id"]),
                          "permissions": list(a.get("permissions") or [])}
                         for a in m.get("accounts") or []],
            "admin": bool(perms & PERMS_ADMIN),
        }
    _cache_equipe.update(t=time.time(), membres=out)
    return out


# ---------------------------------------------------------- jugement ----

def reseau(ip: str) -> str:
    """L'adresse qui dit « meme connexion » : l'IP en v4, le /64 en v6."""
    ip = (ip or "").strip()
    if ":" in ip:
        parts = ip.split(":")
        if "" in parts:  # forme abregee « :: » : on la deplie
            i = parts.index("")
            manque = 8 - (len(parts) - parts.count(""))
            parts = parts[:i] + ["0"] * manque + [p for p in parts[i:] if p]
        return ":".join(p.lower().lstrip("0") or "0" for p in parts[:4]) + "::/64"
    return ip


def masquer(ip: str) -> str:
    """Assez pour voir que deux IP different, pas l'adresse entiere."""
    ip = ip or ""
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + ":…"
    p = ip.split(".")
    return ".".join(p[:3] + ["x"]) if len(p) == 4 else (ip or "?")


def juger(membre: Dict[str, Any]) -> Optional[str]:
    """None : rien a dire. Sinon « meme_endroit », « ip_manquante » ou « ailleurs »."""
    devs = membre.get("devices") or []
    if len(devs) < 2 or (membre.get("role") or "team") != "team":
        return None
    ips = [d.get("ip") or "" for d in devs]
    if any(not ip for ip in ips):
        return "ip_manquante"
    return "meme_endroit" if len({reseau(ip) for ip in ips}) == 1 else "ailleurs"


def cles(membre: Dict[str, Any]) -> List[str]:
    return sorted(str(d.get("key") or "") for d in membre.get("devices") or [])


def tolere(etat: Dict[str, Any], uid: int, ks: List[str], maintenant: float) -> bool:
    t = etat["tolerances"].get(str(uid))
    if not t or float(t.get("jusqua") or 0) < maintenant:
        return False
    return set(ks) <= set(t.get("cles") or [])


def coupe_active(etat: Dict[str, Any], uid: int) -> Optional[str]:
    for cid, c in etat["coupes"].items():
        if int(c.get("user_id") or 0) == uid and c.get("etat") == "coupe":
            return cid
    return None


def appareils_lisibles(membre: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for d in membre.get("devices") or []:
        onglets = d.get("tabs") if isinstance(d.get("tabs"), list) else []
        out.append({
            "cle": str(d.get("key") or ""),
            "appareil": "%s sur %s" % (d.get("browser") or "?", d.get("os") or "?"),
            "type": d.get("type") or "",
            "lieu": ", ".join(x for x in (d.get("city"), d.get("countryName") or d.get("country")) if x) or "lieu inconnu",
            "operateur": (d.get("holder") or "").split(" - ")[0][:40],
            "ip": masquer(d.get("ip") or ""),
            "reseau": reseau(d.get("ip") or ""),
            "comptes": sorted({str(o.get("creator") or "?") for o in onglets}),
        })
    return out


# ------------------------------------------------------------ actions ----

def couper(uid: int, info: Dict[str, Any]) -> Dict[str, Any]:
    """Pose PERMS_COUPE sur chaque compte touchable. Rend {avant, faits, echecs}."""
    avant, faits, echecs = {}, [], []
    for a in info["accounts"]:
        cid = a["creator_id"]
        if cid in COMPTES_INTOUCHABLES or not a["permissions"]:
            continue
        if sorted(a["permissions"]) == sorted(PERMS_COUPE):
            continue
        avant[str(cid)] = a["permissions"]
    # Un appel par compte : si MyPuls en refuse un, les autres passent
    # quand meme, et on sait exactement lequel rendre.
    for cid, perms in avant.items():
        r = mcp("set_team_member_access", {"user_id": uid, "creator_ids": [int(cid)],
                                           "permissions": PERMS_COUPE})
        if "erreur" in r:
            echecs.append({"creator_id": int(cid), "erreur": r["erreur"]})
        else:
            faits.append(int(cid))
    _cache_equipe["t"] = 0.0
    return {"avant": {k: v for k, v in avant.items() if int(k) in faits},
            "faits": faits, "echecs": echecs}


def reactiver(coupe_id: str, par: str = "") -> Dict[str, Any]:
    """Rend a chaque compte ses droits d'avant, et tolere ces appareils."""
    with _VERROU:
        return _reactiver(coupe_id, par)


def _reactiver(coupe_id: str, par: str) -> Dict[str, Any]:
    etat = charger()
    c = etat["coupes"].get(coupe_id)
    if not c:
        return {"ok": False, "erreur": "coupure inconnue"}
    if c.get("etat") == "reactive":
        return {"ok": True, "deja": True, "nom": c.get("nom")}
    uid = int(c["user_id"])
    rendus, echecs = [], []
    for cid, perms in (c.get("avant") or {}).items():
        r = mcp("set_team_member_access", {"user_id": uid, "creator_ids": [int(cid)],
                                           "permissions": perms})
        if "erreur" in r:
            echecs.append({"creator_id": int(cid), "erreur": r["erreur"]})
        else:
            rendus.append(int(cid))
    c["avant"] = {k: v for k, v in (c.get("avant") or {}).items() if int(k) not in rendus}
    if not echecs:
        c["etat"] = "reactive"
        c["reactive_le"] = time.time()
        c["reactive_par"] = par
        t = etat["tolerances"].setdefault(str(uid), {"cles": []})
        t["cles"] = sorted(set(t.get("cles") or []) | set(c.get("cles") or []))
        t["jusqua"] = time.time() + TOLERANCE_JOURS * 86400
    sauver(etat)
    _cache_equipe["t"] = 0.0
    return {"ok": not echecs, "nom": c.get("nom"), "rendus": rendus, "echecs": echecs}


# --------------------------------------------------------------- tour ----

def tour(maintenant: Optional[float] = None) -> List[Dict[str, Any]]:
    """Un passage. Rend les messages a envoyer au proprietaire."""
    with _VERROU:
        return _tour(maintenant)


def _tour(maintenant: Optional[float]) -> List[Dict[str, Any]]:
    maintenant = maintenant or time.time()
    etat = charger()
    msgs: List[Dict[str, Any]] = []

    lu = lire_direct()
    avant_ok = etat["lecture"].get("ok")
    if not lu["ok"]:
        if avant_ok is not False or etat["lecture"].get("erreur") != lu["erreur"]:
            msgs.append({"genre": "aveugle", "erreur": lu["erreur"]})
        etat["lecture"] = {"ok": False, "depuis": maintenant, "erreur": lu["erreur"]}
        sauver(etat)
        return msgs
    if avant_ok is False:
        msgs.append({"genre": "revu"})
    etat["lecture"] = {"ok": True, "depuis": maintenant, "erreur": ""}

    for m in lu["membres"]:
        verdict = juger(m)
        if verdict in (None, "meme_endroit"):
            continue
        uid = int(m.get("userId") or 0)
        ks = cles(m)
        if coupe_active(etat, uid) or tolere(etat, uid, ks, maintenant):
            continue
        base = {"user_id": uid, "nom": m.get("name") or str(uid),
                "appareils": appareils_lisibles(m), "cles": ks}

        raison_sans_coupe = ""
        info = None
        if verdict == "ip_manquante":
            raison_sans_coupe = "MyPuls ne donne pas l'IP d'un des appareils : impossible de dire si c'est le même endroit"
        elif not etat.get("couper", True):
            raison_sans_coupe = "coupure automatique éteinte (mode essai)"
        else:
            try:
                info = equipe().get(uid)
            except Exception as ex:
                raison_sans_coupe = str(ex)
            if info is None and not raison_sans_coupe:
                raison_sans_coupe = "membre absent de la liste de l'équipe MyPuls"
            elif info and info["admin"]:
                raison_sans_coupe = "admin de l'équipe : MyPuls ne laisse pas le couper"
            elif info and any(a["creator_id"] == COMPTE_A_PART and a["permissions"] for a in info["accounts"]):
                raison_sans_coupe = "a accès à Amelia_xoxo MYM : on n'y touche pas"
            elif (base["nom"] or "").lower().startswith("api"):
                raison_sans_coupe = "compte API"

        if raison_sans_coupe:
            cle_sig = "%s|%s" % (uid, ",".join(ks))
            deja = etat["signales"].get(cle_sig)
            if deja is None or maintenant - float(deja) >= RAPPEL_SIGNALEMENT_S:
                etat["signales"][cle_sig] = maintenant
                msgs.append(dict(base, genre="signale", raison=raison_sans_coupe))
            continue

        res = couper(uid, info)
        cid = uuid.uuid4().hex[:10]
        etat["coupes"][cid] = dict(base, etat="coupe" if res["faits"] else "echec",
                                   le=maintenant, avant=res["avant"],
                                   faits=res["faits"], echecs=res["echecs"])
        msgs.append(dict(base, genre="coupe", coupe_id=cid, faits=res["faits"],
                         echecs=res["echecs"]))

    # Les signalements de plus de deux jours ne servent plus a rien.
    etat["signales"] = {k: v for k, v in etat["signales"].items()
                        if maintenant - float(v) < 2 * 86400}
    sauver(etat)
    return msgs



def noms_comptes() -> Dict[int, str]:
    """creator_id -> pseudo, pour dire ou on a coupe."""
    d = mcp("list_creators", {})
    out = {}
    for c in (d.get("creators") or d.get("accounts") or []):
        try:
            out[int(c.get("id") or c.get("creator_id"))] = "%s %s" % (
                c.get("pseudo") or c.get("name") or "?", (c.get("platform") or "").replace("onlyfans", "OF").replace("mym", "MYM"))
        except (TypeError, ValueError):
            pass
    return out
