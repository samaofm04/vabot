# -*- coding: utf-8 -*-
"""POLE IG FR/US : les liens preess.me « POLE US » des VA qui portent le rôle Lia.

POURQUOI (propriétaire, 15/12/2026, sur POLE IG FR/US)
    « dès que je lui mets le rôle [Lia], automatiquement il a son tracking
    link […] il a son lien », « quand il clique sur lien […] voilà tes
    différents liens », « lien numéro 1, 2, 3, 4, 5, avec les pages […] qu'il
    peut modifier à sa guise », « le même truc que sur Trust Instagram : le
    lien avec les petits pinceaux […] qui peut changer la PP, la bannière »,
    « jusqu'à 15 ». Ses liens vont dans un dossier « POLE US » d'OpenScale.

CE QU'EST UN LIEN POLE US
    Exactement un lien de TRUST INSTAGRAM (mêmes pages Lia : liasxcret, mêmes
    templates Général / Blonde / Brune, même Telegram), fabriqué par le MÊME
    service root du VPS (/root/liens_va_openscale.py), qui connaît POLE IG
    comme un serveur de plus : dossier « POLE US », 15 liens au plus. Le
    tracking est un tracking MyPuls NEUF sur l'OnlyFans de Lia, au nom du VA,
    créé ici ; les liens n° 2 à 15 portent le même tracking (comme TRUST).

LE PONT (le bot ne parle pas à OpenScale)
    data/liens_pole_us.json                 ÉCRIT ICI : la fiche de chaque VA
        (pseudo, numéro, adresse proposée, tracking, actif = porte le rôle).
        Le service la lit et la traite comme une fiche de liens_va.json.
    data/liens_openscale_demandes/          une demande = un fichier
        (liens_preess.demander, même format que TRUST : clé <serveur>:<VA>).
    data/liens_openscale.json               LU ICI : adresses, détails,
        résultats des demandes, sous la clé « <serveur>:<VA> ».

CE QUI NE SE REFAIT PAS
    Un tracking MyPuls ne s'efface pas : il est noté dès sa création, jamais
    recréé. Un VA qui perd le rôle garde ses liens (actif passe à faux : le
    service ne lui en crée plus) ; le rôle rendu, il les retrouve.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

#: POLE IG FR/US.
GUILD = "1569560463887442022"
#: Le rôle qui fait un VA du marché US (« tous ceux qui ont le rôle Lia,
#: c'est marché US », 15/12/2026).
ROLE = "lia"
#: L'OnlyFans de Lia dans MyPuls (list_creators : « Lia », onlyfans, 3992).
CREATRICE = 3992
#: « jusqu'à 15 » ; tous donnés sans demande au staff.
MAX = 15
#: Le service refuse un tracking d'un autre compte que ses pages modèles.
_RE_TRACKING = re.compile(r"^https://onlyfans\.com/liasxcret/c\d{1,9}$")
_RE_ADRESSE = re.compile(r"^[a-z][a-z0-9]{3,39}$")
#: Dernière demande de lien n°1 par VA : une toutes les 10 minutes au plus,
#: un service en panne ne reçoit pas une demande par passage et par VA.
_DEMANDE_N1: Dict[int, float] = {}


def _data() -> Path:
    return Path(__file__).resolve().parent / "data"


def _fichier() -> Path:
    return _data() / "liens_pole_us.json"


def _etat() -> Dict[str, Any]:
    f = _fichier()
    d = safe_json.load_or_prev(f) if f.exists() else {}
    return d if isinstance(d, dict) else {}


def _ecrire(d: Dict[str, Any]) -> bool:
    try:
        _data().mkdir(parents=True, exist_ok=True)
        safe_json.write(_fichier(), d)
        return True
    except Exception as e:                                   # noqa: BLE001
        print(f"[pole-us] registre non écrit : {type(e).__name__}: {e}", flush=True)
        return False


def cle(uid: Any) -> str:
    return f"{GUILD}:{int(uid)}"


def est_pole(guild_ou_id: Any) -> bool:
    return str(getattr(guild_ou_id, "id", guild_ou_id) or "") == GUILD


def porte_le_role(membre) -> bool:
    import pseudo_model as pm
    return bool(pm.models_du_membre(membre, (ROLE,)))


def fiche(uid: Any) -> Dict[str, Any]:
    v = (_etat().get("liens") or {}).get(cle(uid))
    return dict(v) if isinstance(v, dict) else {}


# ─────────────────────────────────────────── ce que le service a publié ──

def _publie() -> Dict[str, Any]:
    import liens_preess as lp
    return lp._etat()


def liens(uid: Any) -> List[str]:
    """Ses adresses preess.me, dans l'ordre (la 1re = son lien)."""
    v = (_publie().get("liens") or {}).get(cle(uid))
    return [str(u) for u in v if isinstance(u, str) and u.startswith("https://")][:MAX] \
        if isinstance(v, list) else []


def details(uid: Any) -> List[Dict[str, str]]:
    """{look, nom, bio, bouton} de chaque lien, dans l'ordre de liens()."""
    n = len(liens(uid))
    v = (_publie().get("details") or {}).get(cle(uid))
    v = v if isinstance(v, list) else []
    return [{k: str(x) for k, x in v[i].items()} if i < len(v) and isinstance(v[i], dict) else {}
            for i in range(n)]


def en_attente(uid: Any) -> bool:
    import liens_preess as lp
    return lp.en_attente(GUILD, int(uid))


# ───────────────────────────────────────────────────────────── demandes ──

def demander_lien(uid: Any, par: Any = "", premier: bool = False) -> str:
    """Un lien de plus (le n°1 si le VA n'en a pas encore). `premier` : le
    n°1 SEULEMENT -- le service ne fait rien si le VA a déjà un lien. Sans
    ça, une demande du rattrapage partie entre la création du lien et sa
    publication lui en donnait un second."""
    import liens_preess as lp
    return lp.demander(GUILD, int(uid), par, {"premier": True} if premier else None)


def demander_look(uid: Any, n: int, look: str, par: Any = "") -> str:
    import liens_preess as lp
    return lp.demander_look(GUILD, int(uid), n, look, par)


def demander_modif(uid: Any, n: int, par: Any = "", **champs: Any) -> str:
    import liens_preess as lp
    return lp.demander_modif(GUILD, int(uid), n, par, **champs)


def attendre(did: str, secondes: float = 60.0) -> Optional[Dict[str, Any]]:
    import liens_preess as lp
    return lp.attendre(did, secondes)


# ─────────────────────────────────────────────────────────────── fiches ──

def _adresse(n: int) -> str:
    """Une adresse à PROPOSER au service (il prend une autre si elle est
    prise) : « lia » + un mot doux, comme les liens des VA."""
    import liens_va
    pris = {str(v.get("shortcode") or "") for v in (_etat().get("liens") or {}).values()
            if isinstance(v, dict)}
    for essai in range(60):
        sc = str(liens_va.mots_doux(ROLE, n + essai) or "")
        if _RE_ADRESSE.match(sc) and sc not in pris:
            return sc
    return f"liapole{n}"


def _creer_fiche(uid: int, pseudo: str) -> Dict[str, Any]:
    """Le tracking MyPuls du VA et sa fiche. Sous le verrou des liens FR : la
    model active de MyPuls est un état partagé (liens_jb_fr)."""
    import liens_fr
    with liens_fr._VERROU:
        d = _etat()
        deja = (d.get("liens") or {}).get(cle(uid))
        if isinstance(deja, dict) and deja.get("tracking"):
            return {"ok": True, "deja": True}
        n = int(d.get("numero") or 0) + 1
        nom = liens_fr.nom_tracking(f"Lia_US_{n}_{pseudo}")
        t = liens_fr.creer_tracking(nom, CREATRICE)
        url = str(t.get("url") or "")
        if not (t.get("ok") and _RE_TRACKING.match(url)):
            print(f"[pole-us] {pseudo} : tracking non créé ({t.get('erreur') or url or 'sans adresse'})",
                  flush=True)
            return {"ok": False, "erreur": str(t.get("erreur") or "tracking non créé")}
        d.setdefault("liens", {})[cle(uid)] = {
            "pseudo": pseudo, "numero": n, "shortcode": _adresse(n), "tracking": url,
            "nom_tracking": nom, "actif": True, "quand": int(time.time())}
        d["numero"] = n
        if not _ecrire(d):
            # le tracking existe : on le dit fort, il faudra le reprendre à la main
            print(f"[pole-us] {pseudo} : TRACKING {url} CRÉÉ MAIS FICHE NON ÉCRITE", flush=True)
            return {"ok": False, "erreur": "fiche non écrite"}
        print(f"[pole-us] {pseudo} : VA {n}, tracking {url}", flush=True)
        return {"ok": True, "deja": False}


def suivre(guild) -> Dict[str, Any]:
    """Chaque membre au rôle Lia a sa fiche (tracking créé une fois) et, s'il
    n'a encore aucun lien, une demande de lien n°1. Le drapeau « actif » suit
    le rôle. Bloquant (MyPuls) : à lancer dans un fil."""
    bilan = {"crees": [], "echecs": [], "demandes": []}
    if not est_pole(guild):
        return bilan
    membres = [m for m in (getattr(guild, "members", None) or []) if not getattr(m, "bot", False)]
    portent = {int(m.id): str(getattr(m, "name", "") or "") for m in membres if porte_le_role(m)}
    # le drapeau actif suit le rôle (un VA parti du serveur n'est plus actif)
    d = _etat()
    change = False
    for k, v in (d.get("liens") or {}).items():
        if not isinstance(v, dict):
            continue
        actif = int(k.split(":")[1]) in portent
        if bool(v.get("actif")) != actif:
            v["actif"] = actif
            change = True
    if change:
        _ecrire(d)
    for uid, pseudo in sorted(portent.items()):
        if not pseudo:
            continue
        if not fiche(uid).get("tracking"):
            r = _creer_fiche(uid, pseudo)
            if not r.get("ok"):
                bilan["echecs"].append(f"{pseudo} : {r.get('erreur')}")
                # deux échecs : MyPuls en panne, pas la peine d'insister
                if len(bilan["echecs"]) >= 2:
                    break
                continue
            if not r.get("deja"):
                bilan["crees"].append(pseudo)
        if not liens(uid) and not en_attente(uid) \
                and time.time() - _DEMANDE_N1.get(uid, 0) > 600:
            _DEMANDE_N1[uid] = time.time()
            try:
                demander_lien(uid, par="bot (rôle Lia)", premier=True)
                bilan["demandes"].append(pseudo)
            except Exception as e:                           # noqa: BLE001
                bilan["echecs"].append(f"{pseudo} : demande non déposée ({type(e).__name__})")
    if bilan["crees"] or bilan["echecs"]:
        print(f"[pole-us] fiches {bilan['crees']}, demandes {bilan['demandes']}, "
              f"échecs {bilan['echecs']}", flush=True)
    return bilan
