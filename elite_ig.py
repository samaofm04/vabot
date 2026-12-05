"""ELITE INSTAGRAM : le « 📋 Ton menu » de TRUST dans le <pseudo>-lien.

Propriétaire, 05/12/2026 : « mets ce menu sur un truc de plus […] dans le
serv, mais avant menu, sync avec Lia ». Le dossier d'un VA d'élite est celui de
Youl4b, fait par Ryuk (cogs/welcome) ; son premier salon, <pseudo>-lien, porte
le menu des serveurs TRUST (lien, stats, paiement), posé par Nasse.

Ce module ne fait que le pont : il note le salon comme « ticket » du VA
(tickets_discord, clé gid:uid) et demande le menu. Tout le reste -- créer le
lien, le couper, l'adresse USDC, les stats -- est le code de TRUST, inchangé.
"""
from __future__ import annotations

import time
from typing import Any, Dict, Tuple

#: Le tour des départs : un VA parti a son lien coupé (tickets_discord.
#: suivre_departs, un appel par VA).
DEPARTS_S = 3600
_DERNIERS: Dict[str, float] = {}


def _noter(tk, gid: str, uid: str, salon: str) -> bool:
    """La fiche de ce VA pointe sur ce salon. Rend True si elle a changé."""
    cle = f"{gid}:{uid}"
    with tk._VERROU:
        etat = tk._etat()
        fiches = etat.setdefault("tickets", {})
        f = fiches.get(cle)
        if isinstance(f, dict) and str(f.get("salon") or "") == salon and f.get("confirme"):
            return False
        neuve = dict(f) if isinstance(f, dict) else {"ouvert": int(time.time()), "essai": False}
        if str(neuve.get("salon") or "") != salon:
            # salon refait (dossier supprimé puis recréé) : l'ancien menu est
            # parti avec lui
            for k in ("menu", "menu_v2", "menu_rangs", "menu_empreinte", "accueil"):
                neuve.pop(k, None)
        neuve["salon"] = salon
        # Sans « confirme », le menu portait « ⭐ Confirmer le VA », dont le
        # clic échoue ici : ce serveur n'a ni essai ni rôle ⭐.
        neuve.setdefault("confirme", {"par": "elite", "quand": int(time.time())})
        neuve["boutons"] = tk.BOUTONS_VERSION
        fiches[cle] = neuve
        tk._ecrire_etat(etat)
    return True


def salon_pret(gid: Any, uid: Any, salon: Any, nom: str = "") -> str:
    """Le -lien de ce VA existe : sa fiche, puis son menu. Rend ce que
    ramener_menu a fait (« ramene », « deja », « echec »). Ne lève jamais."""
    gid, uid, salon = str(gid), str(uid), str(salon)
    try:
        import tickets_discord as tk
        import verif_discord as vd
        if gid != tk.ELITE_IG_ID:
            return "echec"
        _noter(tk, gid, uid, salon)
        with vd.sur_serveur(gid):
            r = tk.ramener_menu(gid, uid, salon)
        if r == "echec":
            # dit, pas tu : le salon reste vide jusqu'au tour suivant
            print(f"[elite] menu de {nom or uid} non posé dans {salon}", flush=True)
        return r
    except Exception as e:                                   # noqa: BLE001
        print(f"[elite] {nom or uid} : {type(e).__name__}: {e}", flush=True)
        return "echec"


def suivre(gid: Any, salons: Dict[str, Tuple[str, str]]) -> Dict[str, Any]:
    """Le tour des 10 minutes : chaque -lien a son menu, à jour (un lien créé,
    une adresse posée), et toutes les heures les départs. `salons` :
    {uid: (id du salon, pseudo)}."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"menus": {}, "departs": None}
    for uid, (salon, nom) in sorted((salons or {}).items()):
        bilan["menus"][str(uid)] = salon_pret(gid, uid, salon, nom)
    try:
        import tickets_discord as tk
        import verif_discord as vd
        if time.time() - _DERNIERS.get(gid, 0.0) >= DEPARTS_S:
            _DERNIERS[gid] = time.time()
            with vd.sur_serveur(gid):
                bilan["departs"] = tk.suivre_departs(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[elite] départs de {gid} : {type(e).__name__}: {e}", flush=True)
    return bilan
