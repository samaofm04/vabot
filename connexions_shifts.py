# -*- coding: utf-8 -*-
"""connexions_shifts.py — Un salon par horaire : qui est connecte a MyPuls.

Proprietaire, 23/12/2026 (dicte) : « quatre trucs pour OF et quatre trucs pour
MYM en fonction des horaires ; quand le mec commence a utiliser son compte
MyPuls, si le mec de 8h-14h est la, ca met connecte de 8h-14h ».

Un message par salon, modifie sur place chaque minute : chaque chatteur du
planning de cet horaire, connecte ou pas, depuis quand et sur quoi. Rien n'est
reposte, donc personne n'est notifie ; les alertes sont dans le salon commun
(connexions_discord).

QUEL JOUR : le shift en cours ; 45 min avant le debut, le tableau passe au shift
suivant, et d'ici la il garde le bilan du dernier.

QUI EST QUI : le planning donne le nom et le Discord du chatteur, presence_mypuls
le relie a son compte MyPuls (le meme lien que le rapport et les alertes fans).
Un chatteur pas relie est affiche comme tel, jamais « pas connecte ».

« PAS VU » SEULEMENT SI L'ON REGARDAIT : on compte le temps reellement lu de
chaque shift. Lance ou coupe au milieu, le bilan le dit au lieu d'accuser
quelqu'un de ne pas etre venu.

UNE LECTURE RATEE N'EST PAS « TOUT LE MONDE EST PARTI » : le tableau reste.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "connexions_shifts.json"
RETARD_MIN = 10
#: Un rechargement de page ne fait pas un depart.
PARTI_S = 5 * 60
CACHE_EQUIPE_S = 300
#: En dessous de cette part du shift reellement lue, « pas vu » ne prouve rien.
LU_MIN = 0.9
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")

_DIT: Dict[str, str] = {}
_equipes: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[connexions-shifts] {texte}", flush=True)


def instance(shift: str, maintenant: datetime) -> Tuple[str, datetime, datetime]:
    """(jour, debut, fin) du shift que le tableau montre."""
    import pointage_discord as pt
    for decal in (1, 0, -1):
        jour = (maintenant.date() + timedelta(days=decal)).isoformat()
        debut, fin = pt.bornes(jour, shift)
        if debut - timedelta(minutes=pt.AVANT_SHIFT_MIN) <= maintenant:
            return jour, debut, fin
    raise AssertionError("un shift a toujours commence dans les dernieres 24 h")


def noter(fiche: Dict[str, Any], equipe: List[Dict[str, Any]], direct: Dict[int, Dict[str, Any]],
          maintenant: datetime, debut: datetime, fin: datetime) -> None:
    """Retient, pour ce shift, la premiere et la derniere connexion."""
    import pointage_discord as pt
    import multi_appareils as ma
    if maintenant >= fin:
        return
    now = maintenant.timestamp()
    if maintenant >= debut:
        # Deux passages espaces de plus de 3 min : entre les deux on ne
        # regardait pas (redemarrage, cookie mort).
        avant = float(fiche.get("lu_a") or 0)
        ecart = now - max(avant, debut.timestamp())
        fiche["lu_s"] = float(fiche.get("lu_s") or 0) + (ecart if 0 < ecart <= 180 else 0)
        fiche["lu_a"] = now
    vus = fiche["vus"]
    for c in equipe:
        m = direct.get(int(c.get("uid") or 0))
        if not m:
            continue
        v = vus.get(str(c["uid"]))
        if v is None:
            # Lance en plein shift, ou connecte avant : MyPuls dit depuis
            # quand, sans remonter avant l'ouverture du shift.
            ouverture = (debut - timedelta(minutes=pt.AVANT_SHIFT_MIN)).timestamp()
            v = vus[str(c["uid"])] = {"de": min(now, max(float(m.get("since") or now), ouverture))}
        v["a"] = now
        v["sur"] = [{"appareil": a["appareil"], "type": a["type"], "lieu": a["lieu"]}
                    for a in ma.appareils_lisibles(m)]


def composer(marche: str, shift: str, jour: str, debut: datetime, fin: datetime, maintenant: datetime,
             equipe: List[Dict[str, Any]], fiche: Dict[str, Any]) -> Dict[str, Any]:
    import connexions_discord as cnx
    import pointage_discord as pt
    now, fini, vus = maintenant.timestamp(), maintenant >= fin, fiche["vus"]
    part = min(1.0, float(fiche.get("lu_s") or 0) / (fin - debut).total_seconds())

    def hm(ts):
        return pt._hm(datetime.fromtimestamp(ts, pt._zone()))

    lignes, la = [], 0
    for c in equipe:
        qui = f"**{cnx._propre(c['nom'])}**" + (f" · <@{c['did']}>" if c.get("did") else "")
        v = vus.get(str(c.get("uid") or "-"))
        if not c.get("uid"):
            rang, txt = 4, f"❔ {qui}\n-# compte MyPuls pas relié à cette ligne du planning"
        elif v and not fini and now - v["a"] < PARTI_S:
            la += 1
            sur = ", ".join(f"{'📱' if a['type'] == 'mobile' else '💻'} {cnx._propre(a['appareil'])} ({cnx._propre(a['lieu'])})"
                            for a in v.get("sur") or [])
            rang, txt = 0, f"🟢 {qui}\n-# connecté depuis {hm(v['de'])}" + (f" · {sur}" if sur else "")
        elif v:
            rang = 1
            txt = (f"☑️ {qui}\n-# connecté de {hm(v['de'])} à {hm(v['a'])}" if fini
                   else f"🟠 {qui}\n-# déconnecté, vu de {hm(v['de'])} à {hm(v['a'])}")
        elif fini and part < LU_MIN:
            rang, txt = 3, (f"➖ {qui}\n-# " + ("le suivi n'existait pas encore pendant ce shift" if not fiche.get("lu_s") else
                            f"pas vu, mais MyPuls n'a été lu que {int(part * 100)} % du shift"))
        elif fini:
            rang, txt = 2, f"❌ {qui}\n-# pas vu sur MyPuls pendant ce shift"
        elif maintenant < debut + timedelta(minutes=RETARD_MIN):
            rang, txt = 3, f"⚪ {qui}\n-# pas encore connecté"
        else:
            rang, txt = 2, f"🔴 {qui}\n-# pas connecté, le shift a commencé à {pt._hm(debut)}"
        lignes.append((rang, str(c["nom"]).lower(), txt))
    lignes.sort()
    a, b = (int(x) for x in shift.split("-"))
    j = datetime.fromisoformat(jour)
    etat = "shift terminé" if fini else "à venir" if maintenant < debut else "en cours"
    texte, reste = "", 0
    for _, _, x in lignes:
        if len(texte) + len(x) > 3900:
            reste += 1
        else:
            texte += ("\n" if texte else "") + x
    if reste:
        texte += f"\n… et {reste} autre(s)"
    n_vus = sum(1 for c in equipe if str(c.get("uid") or "-") in vus)
    return {"embeds": [{
        "title": f"{pt.MARCHES[marche]['lib']} · {a:02d}h-{b:02d}h · {JOURS[j.weekday()]} {j:%d/%m}",
        "description": texte or "Personne au planning sur cet horaire.",
        "color": 0x6B7280 if fini else 0x30A46C if la else pt.MARCHES[marche]["couleur"],
        "footer": {"text": f"{etat} · {la}/{len(equipe)} connecté(s)" if not fini else
                   f"{etat} · {n_vus}/{len(equipe)} vu(s)"}}],
        "allowed_mentions": {"parse": []}}


def _equipe(lire: Callable[[str, str, str], List[Dict[str, Any]]], marche: str, jour: str, shift: str,
            relier: Callable[[Dict[str, Any]], str]) -> List[Dict[str, Any]]:
    cle = f"{jour}|{marche}|{shift}"
    t, eq = _equipes.get(cle, (0.0, []))
    if time.time() - t < CACHE_EQUIPE_S:
        return eq
    vues, eq = set(), []
    for c in lire(marche, jour, shift):
        uid = str(relier(c) or "")
        if uid and uid in vues:                         # deux lignes du planning pour la meme personne
            continue
        vues.add(uid)
        eq.append({"nom": c["nom"], "did": c.get("did") or "", "uid": uid})
    if len(_equipes) > 40:
        _equipes.clear()
    _equipes[cle] = (time.time(), eq)
    return eq


def un_tour(lire_equipe: Callable[[str, str, str], List[Dict[str, Any]]],
            maintenant: Optional[datetime] = None,
            relier: Optional[Callable[[Dict[str, Any]], str]] = None) -> Dict[str, str]:
    """Appele chaque minute par le site."""
    import connexions_discord as cnx
    import multi_appareils as ma
    import pointage_discord as pt
    lu = ma.lire_direct()
    if not lu["ok"]:
        dire("direct", f"tableaux laissés tels quels : {lu['erreur']}")
        return {}
    dire("direct", "")
    direct = {int(m.get("userId") or 0): m for m in lu["membres"] if m.get("devices")}
    if relier is None:
        import mypuls
        import presence_mypuls as pm
        table: Dict[str, Any] = {}

        def relier(c):
            if not table:                               # equipes en cache : rien a relire a chaque minute
                # presence_mypuls ne connait que qui a vendu ; la liste de
                # l'equipe ajoute les autres, sans passer devant.
                try:
                    import acces_mypuls as acces
                    table["ids"] = {pm._norm(i["name"]): u for u, i in acces.equipe().items()}
                except Exception as e:                  # noqa: BLE001
                    table["ids"] = {}
                    dire("equipe", f"liste de l'équipe illisible : {type(e).__name__}: {e}")
                lus = pm.ids_par_nom() or {}
                table["ids"].update(lus.get("ids") or {})
                table["pseudos"] = lus.get("pseudos") or {}
                table["chatters"] = mypuls._load_chatters()
            # Les memes indices que le pointage : sans les pseudos d'equipe ni
            # l'identifiant Discord, Itokiana (« Mickael ») et Angelio
            # (« Baadooo ») restaient « pas relie » ici seulement (28/12/2026).
            return str(pm._uid_de(c["nom"], c.get("discord") or "", table["chatters"], table["ids"],
                                  table["pseudos"], str(c.get("did") or "")) or "")
    maintenant = pt._maintenant(maintenant)
    d = safe_json.load(ETAT, None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("messages", {})
    d.setdefault("shifts", {})
    bilan = {}
    for cle in [k for k in cnx.SALONS if k != "general"]:
        marche, shift = cle.split("|")
        try:
            jour, debut, fin = instance(shift, maintenant)
            equipe = _equipe(lire_equipe, marche, jour, shift, relier)
            fiche = d["shifts"].setdefault(f"{jour}|{cle}", {"vus": {}})
            noter(fiche, equipe, direct, maintenant, debut, fin)
            # suivi_shifts dit « pas pointe, mais vu sur MyPuls » grace a ce lien
            fiche["equipe"] = [{"did": c["did"], "uid": c["uid"]} for c in equipe]
            corps = composer(marche, shift, jour, debut, fin, maintenant, equipe, fiche)
            vieux = d["messages"].get(cle) or {}
            empreinte = repr(corps)
            if vieux.get("id") and vieux.get("empreinte") == empreinte:
                bilan[cle] = "inchangé"
                continue
            code, r = 404, None
            if vieux.get("id"):
                code, r = pt._api("PATCH", f"/channels/{cnx.salon(cle)}/messages/{vieux['id']}", json=corps)
            if code == 404:                             # premier passage, ou message/salon supprime
                code, r = pt._api("POST", f"/channels/{cnx.salon(cle)}/messages", json=corps)
                if code == 404:
                    code, r = pt._api("POST", f"/channels/{cnx.salon(cle, refaire=True)}/messages", json=corps)
            if code not in (200, 201) or not isinstance(r, dict):
                raise RuntimeError(f"Discord refuse le tableau ({code})")
            d["messages"][cle] = {"id": str(r["id"]), "empreinte": empreinte}
            safe_json.write(ETAT, d)                    # tout de suite : un redemarrage doublerait le message
            bilan[cle] = "posté"
            dire(cle, "")
        except Exception as e:                          # noqa: BLE001
            bilan[cle] = "erreur"
            dire(cle, f"{cle} : {type(e).__name__}: {e}")
    limite = (maintenant.date() - timedelta(days=60)).isoformat()
    d["shifts"] = {k: v for k, v in d["shifts"].items() if k[:10] >= limite}
    safe_json.write(ETAT, d)
    return bilan
