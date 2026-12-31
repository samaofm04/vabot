# -*- coding: utf-8 -*-
"""Un membre MyPuls connecte a deux endroits a la fois : on coupe son chat.

Le proprietaire soupconnait des comptes de chatteurs pirates ou pretes : un
meme identifiant ouvert sur deux appareils en meme temps, dont un ailleurs.
Il veut que le serveur coupe tout seul, et pouvoir remettre d'un clic.

ETEINT PAR DEFAUT (23/12/2026) : « pour le moment ne coupe pas, mets un
bouton anti double appareil, et quand je l'active ca fait ca, sinon c'est a
la mano ». Tant que l'interrupteur de /acces-mypuls est eteint, rien n'est
coupe : le salon de la direction (connexions_discord.py) dit qui se
connecte et quel appareil est nouveau, et un manager coupe au bouton.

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

COUPER ET REMETTRE : acces_mypuls.py, le meme chemin que la planche des
acces. On y lit aussi pourquoi « couper » garde une permission sans chat,
et qui n'est jamais touche (Amelia_xoxo MYM, Lia, admins, cles API). Un
membre qui a acces a Amelia_xoxo MYM est SEULEMENT signale : le
proprietaire ne veut pas qu'on touche aux personnes de ce compte.

NE JAMAIS ECARTER EN SILENCE

Un membre a deux appareils dont une IP manque, une coupure refusee par
MyPuls, une page qui ne repond plus : tout part dans le salon de la
direction. Le cog (cogs/multiappareils.py) ne fait qu'envoyer ce que tour()
rend.
"""
from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import acces_mypuls as acces
import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "multi_appareils.json"
#: Les appareils deja vus de chaque membre : ce qui permet de dire « nouveau ».
CONNUS = DATA / "appareils_mypuls.json"

URL_DIRECT = "https://mypuls.app/creator/team-live/data"
#: Le seul compte dont un acces suffit a rendre le membre intouchable.
COMPTE_A_PART = 769
TOLERANCE_JOURS = 30
#: Un signalement sans coupure (admin, Amelia MYM, IP manquante) ne se
#: repete pas a chaque minute pour les memes appareils.
RAPPEL_SIGNALEMENT_S = 6 * 3600
#: La page des acces et la boucle lisent la meme page MyPuls : une lecture
#: sert 10 s (MyPuls lui-meme ne se met a jour que toutes les 10 s).
CACHE_DIRECT_S = 10
#: Une page rechargee ou un ecran en veille fait disparaitre un membre une
#: minute ou deux : en dessous de cette absence, ce n'est pas une connexion.
ABSENCE_S = 30 * 60

#: tour() et reactiver() lisent puis ecrivent le meme fichier, depuis deux
#: fils du bot (la boucle et le clic du bouton) : sans ce verrou, la fin
#: d'un tour reecrivait une reactivation faite pendant ses appels.
_VERROU = threading.RLock()
_cache_direct: Dict[str, Any] = {"t": 0.0, "lu": None}


# ---------------------------------------------------------------- etat ----

def _etat_vide() -> Dict[str, Any]:
    return {"couper": False, "coupes": {}, "tolerances": {}, "signales": {},
            "lecture": {"ok": None, "depuis": 0, "erreur": ""}}


def charger() -> Dict[str, Any]:
    """« couper » ne vient jamais de la copie .prev : effacer le fichier pour
    arreter rallumait la coupure automatique. Les appareils toleres et les
    coupures en cours, eux, en sont repris."""
    e = safe_json.load_reglages(ETAT, interrupteurs=("couper",))
    base = _etat_vide()
    if isinstance(e, dict):
        base.update(e)
    base["couper"] = base["couper"] is True
    return base


def sauver(e: Dict[str, Any]) -> None:
    safe_json.write(ETAT, e)


def _garder(e: Dict[str, Any]) -> None:
    """sauver, pour la boucle : elle a lu l'etat avant d'interroger MyPuls.
    L'interrupteur du disque l'emporte, sinon elle effacait une extinction
    faite entre-temps."""
    sauver({**e, "couper": charger()["couper"]})


# ------------------------------------------------------------ MyPuls ----

def lire_direct(frais: bool = False) -> Dict[str, Any]:
    """La page Equipe en direct, ou la raison pour laquelle on ne l'a pas."""
    if not frais and _cache_direct["lu"] is not None and time.time() - _cache_direct["t"] < CACHE_DIRECT_S:
        return _cache_direct["lu"]
    lu = _lire_direct()
    _cache_direct.update(t=time.time(), lu=lu)
    return lu


def _lire_direct() -> Dict[str, Any]:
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
            "pays": d.get("countryName") or d.get("country") or "",
            "lieu": ", ".join(x for x in (d.get("city"), d.get("countryName") or d.get("country")) if x) or "lieu inconnu",
            "operateur": (d.get("holder") or "").split(" - ")[0][:40],
            "ip": masquer(d.get("ip") or ""),
            "reseau": reseau(d.get("ip") or ""),
            "comptes": sorted({str(o.get("creator") or "?") for o in onglets}),
        })
    return out


def pourquoi_pas_couper(info: Optional[Dict[str, Any]]) -> str:
    """« » si l'on peut couper ce membre, sinon la raison. Une seule regle
    pour la coupure automatique et pour le bouton du salon."""
    if info is None:
        return "membre absent de la liste de l'équipe MyPuls"
    if info["admin"] or info["api"]:
        return acces.touchable(info, 0)
    if acces.etat_compte(info["accounts"].get(COMPTE_A_PART)) != "aucun":
        return "a accès à Amelia_xoxo MYM : on n'y touche pas"
    if not acces.comptes_coupables(info):
        return "aucun compte où lui retirer le chat (Lia seule, ou déjà coupé)"
    return ""


# ------------------------------------------------- appareils deja vus ----

def suivre(membres: List[Dict[str, Any]], maintenant: float, reprise: bool = False) -> Dict[str, Any]:
    """Qui vient de se connecter, et avec quel appareil jamais vu.

    Rend {"connexions": [...], "nouveaux": {uid: {...}}}. Le tout premier
    releve apprend sans rien annoncer (tout y serait « nouveau »), et le
    premier appareil d'un membre est appris lui aussi. `reprise` : la page
    etait illisible, personne ne vient vraiment de se connecter."""
    d = safe_json.load(CONNUS, None)
    d = d if isinstance(d, dict) else {}
    fiches = d.setdefault("membres", {})
    premier_releve = not fiches
    connexions: List[Dict[str, Any]] = []
    nouveaux: Dict[int, Dict[str, Any]] = {}
    for m in membres:
        if (m.get("role") or "team") != "team":
            continue                                    # le proprietaire lui-meme
        apps = appareils_lisibles(m)
        if not apps:
            continue
        uid = int(m.get("userId") or 0)
        fiche = fiches.setdefault(str(uid), {"vu": 0, "appareils": {}})
        connus = fiche["appareils"]
        avant = sorted(connus.values(), key=lambda a: -float(a.get("dernier") or 0))
        pays_connus = {a.get("pays") for a in avant if a.get("pays")}
        inedits = []
        for a in apps:
            if avant and a["cle"] not in connus:
                # Meme navigateur, meme operateur : souvent ses cookies
                # effaces. On le DIT au lieu de se taire : un pirate sous
                # Chrome chez le meme operateur aurait la meme allure.
                semblable = any(x.get("appareil") == a["appareil"] and x.get("operateur") == a["operateur"]
                                for x in avant)
                inedits.append(dict(a, motif="appareil", semblable=semblable))
            elif a["pays"] and pays_connus and a["pays"] not in pays_connus:
                inedits.append(dict(a, motif="pays", semblable=False))
        base = {"user_id": uid, "nom": m.get("name") or str(uid), "appareils": apps}
        if inedits and not premier_releve:
            nouveaux[uid] = dict(base, genre="nouveau", inedits=inedits, avant=avant[:3])
        elif not premier_releve and not reprise and maintenant - float(fiche.get("vu") or 0) >= ABSENCE_S:
            connexions.append(dict(base, premier=not avant))
        fiche["nom"], fiche["vu"] = base["nom"], maintenant
        for a in apps:
            vieux = connus.get(a["cle"]) or {}
            connus[a["cle"]] = {
                "appareil": a["appareil"], "type": a["type"], "ip": a["ip"], "comptes": a["comptes"],
                # MyPuls perd parfois la ville d'une minute a l'autre : on
                # garde la derniere connue plutot que d'oublier son pays.
                "lieu": a["lieu"] if a["pays"] or not vieux.get("pays") else vieux["lieu"],
                "pays": a["pays"] or vieux.get("pays", ""),
                "operateur": a["operateur"] or vieux.get("operateur", ""),
                "premier": vieux.get("premier", maintenant), "dernier": maintenant}
    safe_json.write(CONNUS, d)
    return {"connexions": connexions, "nouveaux": nouveaux}


# ------------------------------------------------------------ actions ----

def reactiver(coupe_id: str, par: str = "") -> Dict[str, Any]:
    """Le bouton « Reactiver » : rend ses droits et tolere ces appareils."""
    with _VERROU:
        etat = charger()
        c = etat["coupes"].get(coupe_id)
        if not c:
            return {"ok": False, "erreur": "coupure inconnue"}
        if c.get("etat") == "reactive":
            return {"ok": True, "deja": True, "nom": c.get("nom")}
        uid = int(c["user_id"])
    res = acces.remettre(uid, c.get("faits") or [], par, raison="réactivé après 2 endroits")
    if res.get("erreur"):
        return {"ok": False, "nom": c.get("nom"), "erreur": res["erreur"], "echecs": []}
    if not res["echecs"]:
        apres_remise(uid, par)
    return {"ok": not res["echecs"], "nom": c.get("nom"), "rendus": res["faits"], "echecs": res["echecs"]}


def apres_remise(uid: int, par: str) -> None:
    """Le proprietaire a rendu le chat (bouton Discord ou planche) : la
    coupure est close, et ses appareils du moment sont toleres. Sans ca, la
    boucle le recoupait a la minute suivante pour les memes appareils."""
    with _VERROU:
        etat = charger()
        for c in etat["coupes"].values():
            if int(c.get("user_id") or 0) == uid and c.get("etat") == "coupe":
                c["etat"] = "reactive"
                c["reactive_le"] = time.time()
                c["reactive_par"] = par
                t = etat["tolerances"].setdefault(str(uid), {"cles": []})
                t["cles"] = sorted(set(t.get("cles") or []) | set(c.get("cles") or []))
                t["jusqua"] = time.time() + TOLERANCE_JOURS * 86400
        sauver(etat)


# --------------------------------------------------------------- tour ----

def tour(maintenant: Optional[float] = None) -> List[Dict[str, Any]]:
    """Un passage. Rend les messages a envoyer (salon de la direction)."""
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
        _garder(etat)
        return msgs
    if avant_ok is False:
        msgs.append({"genre": "revu"})
    etat["lecture"] = {"ok": True, "depuis": maintenant, "erreur": ""}

    vus = suivre(lu["membres"], maintenant, reprise=avant_ok is False)
    if vus["connexions"]:
        msgs.append({"genre": "connexions", "membres": vus["connexions"]})
    nouveaux = vus["nouveaux"]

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

        # Un seul message par membre : l'appareil inedit se dit dans l'alerte
        # « deux endroits », pas dans une deuxieme alerte a cote.
        nouveau = nouveaux.pop(uid, None)
        if nouveau:
            base.update(inedits=nouveau["inedits"], avant=nouveau["avant"])

        raison_sans_coupe = ""
        info = None
        if verdict == "ip_manquante":
            raison_sans_coupe = "MyPuls ne donne pas l'IP d'un des appareils : impossible de dire si c'est le même endroit"
        elif not charger()["couper"]:           # relu : eteint pendant la lecture de MyPuls compte
            raison_sans_coupe = "« Anti double appareil » est éteint"
        else:
            try:
                info = acces.equipe().get(uid)
                raison_sans_coupe = pourquoi_pas_couper(info)
            except Exception as ex:
                raison_sans_coupe = str(ex)

        if raison_sans_coupe:
            cle_sig = "%s|%s" % (uid, ",".join(ks))
            deja = etat["signales"].get(cle_sig)
            if verdict == "ip_manquante" and deja is not None and not nouveau:
                # Un manager qui cache sa position travaille toujours sur ses
                # deux memes appareils : le dire une fois, pas toutes les 6 h.
                etat["signales"][cle_sig] = maintenant
                continue
            if nouveau or deja is None or maintenant - float(deja) >= RAPPEL_SIGNALEMENT_S:
                etat["signales"][cle_sig] = maintenant
                msgs.append(dict(base, genre="signale", raison=raison_sans_coupe))
            continue

        res = acces.couper(uid, acces.comptes_coupables(info), "automatique",
                           raison="connecté à %d endroits" % len(base["appareils"]))
        cid = uuid.uuid4().hex[:10]
        etat["coupes"][cid] = dict(base, etat="coupe" if res["faits"] else "echec",
                                   le=maintenant, faits=res["faits"], echecs=res["echecs"])
        msgs.append(dict(base, genre="coupe", coupe_id=cid, faits=res["faits"],
                         echecs=res["echecs"]))

    msgs.extend(nouveaux.values())

    # Les signalements de plus de deux jours ne servent plus a rien.
    etat["signales"] = {k: v for k, v in etat["signales"].items()
                        if maintenant - float(v) < 2 * 86400}
    _garder(etat)
    return msgs


def noms_comptes() -> Dict[int, str]:
    """creator_id -> « pseudo MYM/OF », pour dire ou on a coupe."""
    return {cid: "%s %s" % (c["nom"], c["plateforme"]) for cid, c in acces.comptes().items()}
