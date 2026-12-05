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


# ─── « 📄 Ta page · ✏️ Modifier » (05/12/2026) ────────────────────────────
# Propriétaire, devant le menu d'un VA d'élite : « c'est où […] pour modifier
# le lien […] changer la page ? ». Ici le lien du VA EST sa page (copie du
# gabarit de l'équipe ELITE IG) : pas de registre pages_va, pas de seconde
# page. Même fenêtre que TRUST TWITTER (photo, nom, bio, texte du bouton,
# fond), posée directement sur son lien -- le chemin de POLE TWITTER FR
# (pole_twitter_fr.modifier_ma_page). Seul le bouton OnlyFans change de
# texte : son adresse (le tracking) et le Telegram ne bougent jamais.
ELITE_IG_ID = "1578356194911715410"
_VERROU_PAGES = __import__("threading").Lock()


def _fichier_pages():
    from pathlib import Path
    return Path(__file__).resolve().parent / "data" / "elite_pages.json"


def _pages() -> Dict[str, Any]:
    import safe_json
    f = _fichier_pages()
    d = safe_json.load_or_prev(f) if f.exists() else {}
    return d if isinstance(d, dict) else {}


def page_du_va(uid: str) -> Tuple[str, Dict[str, Any]]:
    """("lien", sa fiche de lien) si ce VA a un lien en service, sinon ("", {})."""
    import liens_va as lv
    f = lv.lien_de(ELITE_IG_ID, str(uid)) or {}
    if not (f.get("link_id") and f.get("public_url")) or f.get("actif", True) is False:
        return "", {}
    return "lien", f


def champs_de_page(uid: str) -> Dict[str, Any]:
    """Ce que le VA a écrit ici (nom, bio, bouton) : préremplit la fenêtre."""
    if not page_du_va(uid)[0]:
        return {}
    return dict((_pages().get(str(uid)) or {}).get("champs") or {})


def modifier_ma_page(uid: str, nom=None, bio=None, bouton=None,
                     photo=None, fond=None) -> Dict[str, Any]:
    """Change ce qui est donné (None : on n'y touche pas) sur le lien du VA,
    puis relit chez GetMySocial. Rend {ok, faits, erreur}."""
    import gms
    import liens_fr
    import pages_va as pv
    import safe_json
    uid = str(uid)
    quoi, f = page_du_va(uid)
    if not quoi:
        return {"ok": False, "erreur": "pas encore de lien (🔗 Créer son lien d'abord)"}
    lid = str(f["link_id"])
    imgs = pv.envoyer_images("", photo=photo, fond=fond)
    if not imgs.get("ok"):
        return {"ok": False, "erreur": imgs.get("erreur") or "images refusées"}
    lu = gms.get_link(lid)
    lu = lu.get("link") if lu.get("ok") and isinstance(lu.get("link"), dict) else {}
    if not lu:
        return {"ok": False, "erreur": "page illisible chez GetMySocial"}
    champs: Dict[str, Any] = {"display_name": str(lu.get("display_name") or "")}
    faits = []
    if nom is not None:
        champs["name_user"] = pv.avec_couleur_du_modele(pv.nettoyer(nom, pv.MAX_NOM), lu.get("name_user"))
        faits.append("nom")
    if bio is not None:
        champs["bio"] = pv.avec_couleur_du_modele(pv.nettoyer(bio, pv.MAX_BIO, lignes=4), lu.get("bio"))
        faits.append("bio")
    if fond:
        champs["background_image"] = imgs["fond"]
        faits.append("fond")
    if photo:
        champs.update(profile_picture=imgs["photo"], show_profile_picture=True,
                      profile_picture_slides=[{"url": imgs["photo"], "media_type": "image"}])
        faits.append("photo")
    if bouton is not None:
        boutons = [dict(b) for b in (lu.get("buttons") or []) if isinstance(b, dict)]
        suivis = [b for b in boutons if liens_fr.plateforme(b.get("url")) == "of"]
        if not suivis:
            return {"ok": False, "erreur": "aucun bouton OnlyFans sur la page"}
        for b in suivis:
            b["label"] = pv.nettoyer(bouton, pv.MAX_BOUTON)
        champs["buttons"] = boutons               # le tableau ENTIER : tracking et Telegram gardés
        faits.append("bouton")
    if not faits:
        return {"ok": True, "faits": [], "erreur": ""}
    r = gms.update_link(lid, champs)
    if not r.get("ok"):
        return {"ok": False, "erreur": "GetMySocial refuse : " + str(r.get("error") or "")[:140]}
    relu = gms.get_link(lid)
    relu = relu.get("link") if relu.get("ok") and isinstance(relu.get("link"), dict) else {}
    rates = [k for k in ("name_user", "bio", "profile_picture", "background_image")
             if k in champs and str(relu.get(k) or "") != str(champs[k] or "")]
    if "buttons" in champs:
        # sans ça, un tracking perdu à l'écriture passerait pour une réussite
        adresses = lambda l: sorted(str(b.get("url")) for b in l.get("buttons") or [])   # noqa: E731
        if adresses(lu) != adresses(relu):
            rates.append("buttons")
    if rates:
        print(f"[elite] page {lid} de {uid} relue autrement : {rates}", flush=True)
        return {"ok": False, "faits": faits, "erreur": "relu autrement chez GetMySocial : " + ", ".join(rates)}
    with _VERROU_PAGES:
        d = _pages()
        c = d.setdefault(uid, {}).setdefault("champs", {})
        if nom is not None:
            c["nom"] = pv.nettoyer(nom, pv.MAX_NOM)
        if bio is not None:
            c["bio"] = pv.nettoyer(bio, pv.MAX_BIO, lignes=4)
        if bouton is not None:
            c["bouton"] = pv.nettoyer(bouton, pv.MAX_BOUTON)
        d[uid]["modifiee"] = int(time.time())
        safe_json.write(_fichier_pages(), d)
    print(f"[elite] page {lid} de {uid} modifiée : {faits}", flush=True)
    return {"ok": True, "faits": faits, "erreur": ""}
