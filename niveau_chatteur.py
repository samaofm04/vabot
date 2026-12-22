# -*- coding: utf-8 -*-
"""niveau_chatteur.py — Le niveau de chatting d'un chatteur, dans les deux sens.

LA REGLE DU PROPRIETAIRE (22/12/2026)

« Rajoute à côté de statut dans le planning le niveau de chatting. C'est à moi
de le définir, et cette définition va leur attribuer un rôle automatiquement
sur le Discord. À l'inverse, si sur Discord je mets le rôle, c'est ici que ça
va apparaître. »

LE ROLE DISCORD EST LA SEULE VERITE. Rien n'est garde a cote : un niveau
recopie dans le planning finirait par contredire le role (deux endroits qui
decident la meme chose). La colonne LIT le role, le choix POSE le role.

Les trois roles existent deja sur YouLab AGENCY (🥉 DÉBUTANT, 🥈 INTERMÉDIAIRE,
🥇 AVANCÉ). « 🎓・CHATTER FORMÉ » n'est pas un niveau : on n'y touche jamais.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional, Tuple

#: (cle, libelle, mot du nom de role, fond, texte)
NIVEAUX = [
    ("debutant", "🥉 Débutant", "debutant", "#fdba74", "#7c2d12"),
    ("intermediaire", "🥈 Intermédiaire", "intermediaire", "#d4d4d8", "#27272a"),
    ("avance", "🥇 Avancé", "avance", "#fde047", "#713f12"),
]
CLES = [n[0] for n in NIVEAUX]


def _norm(t) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def roles_niveau(roles: Optional[List[Dict[str, Any]]]) -> Dict[str, str]:
    """{cle: id du role} d'apres les noms « 🥉・CHATTER DÉBUTANT »."""
    noms = {"chatter" + mot: cle for cle, _l, mot, _f, _t in NIVEAUX}
    res: Dict[str, str] = {}
    for r in roles or []:
        cle = noms.get(_norm(r.get("name")))
        if cle and cle not in res:
            res[cle] = str(r.get("id"))
    return res


def niveau_de(roles_membre, roles: Optional[List[Dict[str, Any]]]) -> str:
    """Le niveau porte par ce membre ("" si aucun). Deux roles a la fois : le
    plus haut, le temps que quelqu'un retire l'autre."""
    ids = {str(x) for x in roles_membre or []}
    res = ""
    for cle, rid in sorted(roles_niveau(roles).items(), key=lambda x: CLES.index(x[0])):
        if rid in ids:
            res = cle
    return res


def poser(http: Callable[..., Tuple[int, Any]], gid: str, uid: str, cle: str,
          roles: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Donne le role du niveau `cle` ("" = aucun) et retire les autres niveaux.
    {"ok", "roles": [ids apres], "erreur"}. Le nouveau role est pose AVANT de
    retirer l'ancien : un refus de Discord ne laisse personne sans niveau."""
    if cle and cle not in CLES:
        return {"ok": False, "erreur": "Niveau inconnu."}
    ids = roles_niveau(roles)
    if cle and cle not in ids:
        return {"ok": False, "erreur": "Le rôle de ce niveau n'existe pas sur le serveur Discord."}
    code, m = http("GET", f"/guilds/{gid}/members/{uid}")
    if code != 200 or not isinstance(m, dict):
        return {"ok": False, "erreur": "Discord ne répond pas pour ce chatteur, réessaie."}
    siens = [str(x) for x in (m.get("roles") or [])]

    def _refus(code):
        return ("Discord refuse : Siri n'a pas le droit de donner ce rôle." if code == 403
                else f"Discord n'a pas pris le changement (HTTP {code}), réessaie.")
    if cle and ids[cle] not in siens:
        code, _ = http("PUT", f"/guilds/{gid}/members/{uid}/roles/{ids[cle]}")
        if code not in (200, 204):
            return {"ok": False, "erreur": _refus(code), "roles": siens}
        siens.append(ids[cle])
    for k, rid in ids.items():
        if k != cle and rid in siens:
            code, _ = http("DELETE", f"/guilds/{gid}/members/{uid}/roles/{rid}")
            if code not in (200, 204):
                return {"ok": False, "erreur": _refus(code), "roles": siens}
            siens.remove(rid)
    return {"ok": True, "roles": siens, "erreur": ""}
