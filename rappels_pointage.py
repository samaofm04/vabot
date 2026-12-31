# -*- coding: utf-8 -*-
"""rappels_pointage.py — Le rappel de celui qui oublie de pointer.

Du 26 au 30/12/2026 : 134 chatteurs attendus, 39 clics sur Arrivée, et 18
arrivées sur 61 sans Départ. Le tableau du shift (suivi_shifts) met un rond
rouge, mais ne prévient personne.

Trois rappels, chacun UNE SEULE FOIS par shift :
- 5 min après le début : message privé à l'attendu qui n'a pas cliqué ;
- 15 min après : ceux qui n'ont toujours pas cliqué et que MyPuls n'a pas vus,
  en un seul message aux managers du marché. Le RÔLE est mentionné, dans le
  salon de suivi : « le manager en poste » n'existe pas en pratique (un seul
  pointage de manager en 7 jours) ;
- 15 min après la fin : message privé à celui qui n'a pas pointé son départ,
  avant que le shift se ferme tout seul (pointage_discord.OUBLI_H).

DEUX MODES (data/rappels_pointage_mode.json, {"mode": "reel"}). « essai », par
défaut : rien ne part, les messages s'écrivent dans data/rappels_pointage/, un
fichier par jour. Ce journal sert aussi de mémoire du « une seule fois ».

    python rappels_pointage.py               ce qui a été préparé aujourd'hui
    python rappels_pointage.py 2026-12-31    un autre jour
    python rappels_pointage.py demo          un shift inventé, sans rien toucher
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import safe_json

ARRIVEE_MIN, MANAGER_MIN, DEPART_MIN = 5, 15, 15
#: Passé ce délai le rappel ne part plus : le site relancé en plein shift
#: écrirait sinon « ton shift a commencé » trois heures après.
FENETRE_MIN = {"arrivee": 30, "manager": 60, "depart": 90}
#: Au-delà, « pas vu sur MyPuls » veut dire qu'on ne regardait pas.
MYPULS_FRAIS_S = 10 * 60
ESSAIS_MAX = 3

_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[rappels-pointage] {texte}", flush=True)


def _dossier() -> Path:
    """À côté de l'état du suivi : les tests qui le déplacent dans un dossier
    temporaire déplacent aussi ce journal, et n'écrivent pas dans data/."""
    import suivi_shifts as sv
    return Path(sv.ETAT).parent


def mode() -> str:
    # Pas safe_json.load : fichier absent, il rendrait la copie .prev, donc
    # peut-être « reel » alors que le fichier vient d'être retiré.
    try:
        d = json.loads((_dossier() / "rappels_pointage_mode.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "essai"
    return "reel" if isinstance(d, dict) and d.get("mode") == "reel" else "essai"


def _fichier(jour: str) -> Path:
    return _dossier() / "rappels_pointage" / f"{jour}.json"


def journal(jour: str) -> Dict[str, Dict[str, Any]]:
    """{clé: rappel} des shifts de ce jour."""
    d = safe_json.load(str(_fichier(jour)), default=None)
    r = d.get("rappels") if isinstance(d, dict) else None
    return r if isinstance(r, dict) else {}


def _ecrire(jour: str, rappels: Dict[str, Dict[str, Any]]) -> bool:
    p = _fichier(jour)
    p.parent.mkdir(parents=True, exist_ok=True)
    return bool(safe_json.write(str(p), {"jour": jour, "rappels": rappels}))


# ─── ce qu'on sait du shift ──────────────────────────────────────────────────

def _verifier_lisibles(jour: str) -> None:
    """Un journal du pointage abîmé se lit comme vide : tout le monde semblait
    n'avoir pas cliqué, et aurait reçu le rappel. Pareil pour les absences.
    Un fichier qui n'existe pas encore est normal (premier clic du jour)."""
    import absences_chatteurs
    import pointage_discord as pt
    j = datetime.fromisoformat(jour).date()
    for p in [Path(absences_chatteurs.FICHIER_ETAT)] + [
            pt.DOSSIER_JOURNAL / f"{j + timedelta(days=k)}.json" for k in (-1, 0, 1)]:
        if p.exists() and not isinstance(safe_json.load(str(p), default=None), dict):
            raise RuntimeError(f"{p.name} illisible, aucun rappel préparé")


def _derniers(jour: str) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """{(marché, uid): son dernier clic}, d'après le journal du pointage."""
    import pointage_discord as pt
    j = datetime.fromisoformat(jour)
    res: Dict[Tuple[str, str], Dict[str, Any]] = {}
    evts = [e for k in (-1, 0, 1) for e in pt.journal((j + timedelta(days=k)).date().isoformat())]
    for e in sorted(evts, key=lambda e: e["ts"]):
        res[(e["marche"], str(e["uid"]))] = e
    return res


def _ont_pointe(jour: str, shift: str, now: datetime) -> Set[str]:
    """Ceux à qui il ne faut rien dire : un clic sur ce shift, ou en poste
    ailleurs. Tous marchés confondus : celui qui travaille sur OF et MYM ne
    pointe qu'une fois, et certains cliquent sur le shift d'à côté."""
    import pointage_discord as pt
    res = {str(e["uid"]) for e in pt.journal(jour) if e.get("shift") == shift}
    for (_, uid), e in _derniers(jour).items():
        if e["action"] != "depart" and pt.bornes(e["jour"], e["shift"])[1] > now:
            res.add(uid)
    return res


def _depart_oublie(jour: str, now: datetime) -> Dict[str, Tuple[str, str, Dict[str, Any]]]:
    """{uid: (marché, shift, clic)} de ceux dont le shift est fini sans Départ."""
    import pointage_discord as pt
    return {uid: (m, e["shift"], e) for (m, uid), e in _derniers(jour).items()
            if e["action"] != "depart"
            and timedelta(0) <= now - pt.bornes(e["jour"], e["shift"])[1] < timedelta(hours=pt.OUBLI_H)}


def _attendus(jour: str, marche: str, shift: str) -> List[Dict[str, Any]]:
    """Ceux qui devraient avoir cliqué : ni repos, ni absence ou retard déjà
    annoncé (validé ou à valider). Un refus ne couvre pas. Tous marchés
    confondus : le formulaire n'en fait choisir qu'un, et celui qui travaille
    sur les deux recevait quand même le rappel de l'autre."""
    import absences_chatteurs
    import pointage_discord as pt
    import suivi_shifts as sv
    prevenus = {uid for m in pt.MARCHES for uid, x in absences_chatteurs.du_shift(jour, m, shift).items()
                if x["statut"] != "non"}
    res, inconnus = [], []
    for c in (sv.etat()["shifts"].get(f"{jour}|{marche}|{shift}") or {}).get("attendus") or []:
        if c.get("repos"):
            continue
        if not c.get("did"):
            inconnus.append(str(c.get("nom") or "?"))
        elif c["did"] not in prevenus:
            res.append(c)
    if inconnus:
        dire(f"sans-discord {marche} {shift}", f"{marche} {shift} : pas de Discord au planning pour {', '.join(inconnus)}")
    return res


def _mypuls(jour: str, marche: str, shift: str, now: datetime) -> Tuple[Dict[str, float], Set[str], bool]:
    """(vus, reliés à un compte MyPuls, relevé à jour ?)."""
    import connexions_shifts as cs
    import suivi_shifts as sv
    d = safe_json.load(str(cs.ETAT), default=None)
    f = ((d or {}).get("shifts") or {}).get(f"{jour}|{marche}|{shift}") or {}
    relies = {str(e["did"]) for e in f.get("equipe") or [] if e.get("did") and e.get("uid")}
    return (sv._vus_mypuls(jour, marche, shift), relies,
            now.timestamp() - float(f.get("lu_a") or 0) <= MYPULS_FRAIS_S)


def _heures(shift: str) -> str:
    a, b = (int(x) for x in shift.split("-"))
    return f"{a:02d}h-{b:02d}h"


# ─── les trois rappels ───────────────────────────────────────────────────────

def _prive(etape: str, marche: str, shift: str, uid: str, nom: str, texte: str) -> Dict[str, Any]:
    return {"etape": etape, "marche": marche, "shift": shift, "uid": uid, "nom": nom,
            "a": f"message privé à {nom}", "texte": texte}


def preparer(jour: str, marche: str, shift: str, now: datetime,
             dits: Dict[str, Dict[str, Any]], le_mode: str) -> Dict[str, Dict[str, Any]]:
    """Les rappels à faire maintenant pour ce shift, sans rien envoyer."""
    import connexions_discord as cnx
    import pointage_discord as pt
    debut, fin = pt.bornes(jour, shift)
    depuis, apres = (now - debut).total_seconds() / 60, (now - fin).total_seconds() / 60
    salon = pt.etat()["salons"].get("pointage")
    ici = f"<#{salon}>" if salon else pt.SALON_POINTAGE
    res: Dict[str, Dict[str, Any]] = {}

    def ajouter(cle, r):
        if cle not in dits and cle not in res:
            res[cle] = r

    # Le marché n'est pas dans la clé d'un message privé : attendu sur OF et
    # sur MYM à la même heure, il en recevrait deux.
    def cle(etape, qui):
        return f"{le_mode}|{shift}|{etape}|{qui}"

    if ARRIVEE_MIN <= depuis < FENETRE_MIN["manager"]:
        pointe = _ont_pointe(jour, shift, now)
        manquent = [c for c in _attendus(jour, marche, shift) if c["did"] not in pointe]
        if manquent and depuis < FENETRE_MIN["arrivee"]:
            oublies = _depart_oublie(jour, now)
            for c in manquent:
                # « Arrivée » d'abord perdrait le départ du shift d'avant.
                clic = "clique sur **Départ** (ton shift d’avant), puis sur **Arrivée**" if c["did"] in oublies \
                    else "clique sur **Arrivée**"
                ajouter(cle("arrivee", c["did"]), _prive(
                    "arrivee", marche, shift, c["did"], c["nom"],
                    f"🕐 Ton shift {marche} **{_heures(shift)}** a commencé et tu n’as pas pointé.\n"
                    f"Si tu travailles, {clic} : {ici}\nSinon, préviens ton manager."))
        if manquent and depuis >= MANAGER_MIN:
            vus, relies, frais = _mypuls(jour, marche, shift, now)
            lignes = []
            for c in manquent:
                if vus.get(c["did"]):
                    continue
                note = "" if c["did"] in relies or not frais else " · pas relié à MyPuls, à vérifier"
                sort = str((dits.get(cle("arrivee", c["did"])) or {}).get("resultat") or "")
                if sort == "messages privés fermés":
                    note += " · messages privés fermés, pas prévenu"
                elif sort.startswith("refusé"):
                    note += " · pas prévenu"
                lignes.append(f"🔴 **{cnx._propre(c['nom'])}** · <@{c['did']}>{note}")
            if lignes:
                n = len(lignes)
                texte = (f"**{marche} · {_heures(shift)}** : {n} chatteur{'s' if n > 1 else ''} "
                         f"pas pointé{'s' if n > 1 else ''}" + (", pas vu" + ("s" if n > 1 else "") + " sur MyPuls."
                         if frais else ". MyPuls n’est pas lu en ce moment : à vérifier."))
                for i, x in enumerate(lignes):
                    if len(texte) + len(x) > 1800:      # Discord coupe à 2000
                        texte += f"\n… et {n - i} autre(s)"
                        break
                    texte += "\n" + x
                ajouter(cle("manager", marche), {
                    "etape": "manager", "marche": marche, "shift": shift, "nb": n,
                    "a": f"{pt.MARCHES[marche]['manager']} dans {pt.MARCHES[marche]['suivi']}", "texte": texte})

    if DEPART_MIN <= apres < FENETRE_MIN["depart"]:
        # Il enchaîne sur le shift suivant : le rappel d'arrivée lui a déjà
        # demandé son départ, un second message ferait doublon.
        suivants = {str(r.get("uid")) for r in _rappels_arrivee(fin, le_mode)}
        for uid, (m, sh, e) in _depart_oublie(jour, now).items():
            if (m, sh, e["jour"]) != (marche, shift, jour) or uid in suivants:
                continue
            nom = str(e.get("nom") or "?")
            ajouter(cle("depart", uid), _prive(
                "depart", marche, shift, uid, nom,
                f"🕐 Ton shift {marche} **{_heures(shift)}** est fini et ton départ n’est pas pointé.\n"
                f"Clique sur **Départ** : {ici}"))
    return res


def _rappels_arrivee(debut: datetime, le_mode: str) -> List[Dict[str, Any]]:
    """Les rappels d'arrivée déjà faits pour le shift qui commence à cette heure."""
    import pointage_discord as pt
    shift = next(s for s in pt.SHIFTS if int(s.split("-")[0]) == debut.hour)
    return [r for r in journal(debut.date().isoformat()).values()
            if r.get("etape") == "arrivee" and r.get("shift") == shift and r.get("mode") == le_mode]


def _envoyer(r: Dict[str, Any], cle: str) -> str:
    """Mode réel seulement. Rend ce que Discord en a fait."""
    import pointage_discord as pt
    # Réponse perdue en route (code 0) : on retente, alors que le message est
    # peut-être arrivé. Avec le même nonce, Discord ne le poste pas deux fois.
    unique = {"nonce": hashlib.md5(cle.encode()).hexdigest()[:24], "enforce_nonce": True}
    if r["etape"] == "manager":
        role = pt._id_role(pt.MARCHES[r["marche"]]["manager"])
        code, _ = pt._api("POST", f"/channels/{pt.etat()['salons'].get('suivi_' + r['marche'])}/messages", json={
            **unique, "content": (f"<@&{role}> " if role else "") + r["texte"],
            "allowed_mentions": {"parse": [], "roles": [role] if role else []}})
        return ("envoyé" if role else "envoyé, rôle introuvable") if code in (200, 201) else f"refusé ({code})"
    code, canal = pt._api("POST", "/users/@me/channels", json={"recipient_id": r["uid"]})
    if code in (200, 201) and isinstance(canal, dict):
        code, _ = pt._api("POST", f"/channels/{canal['id']}/messages", json={**unique, "content": r["texte"]})
    return "envoyé" if code in (200, 201) else "messages privés fermés" if code == 403 else f"refusé ({code})"


def un_tour(maintenant: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Appelé chaque minute, après les tableaux du suivi. Rend les rappels du tour."""
    import pointage_discord as pt
    now, le_mode, faits = pt._maintenant(maintenant), mode(), []
    for decal in (1, 0):                                # hier : 20h-2h finit cette nuit
        jour = (now.date() - timedelta(days=decal)).isoformat()
        for shift in pt.SHIFTS:
            debut, fin = pt.bornes(jour, shift)
            if not (ARRIVEE_MIN <= (now - debut).total_seconds() / 60 < FENETRE_MIN["manager"]
                    or DEPART_MIN <= (now - fin).total_seconds() / 60 < FENETRE_MIN["depart"]):
                continue
            for marche in pt.MARCHES:
                try:
                    faits += _un_shift(jour, marche, shift, now, le_mode)
                    dire(f"{marche} {shift}", "")
                except Exception as e:                  # noqa: BLE001
                    dire(f"{marche} {shift}", f"{jour} {marche} {shift} : {type(e).__name__}: {e}")
    return faits


def _un_shift(jour: str, marche: str, shift: str, now: datetime, le_mode: str) -> List[Dict[str, Any]]:
    _verifier_lisibles(jour)
    dits = journal(jour)
    # Refusé par une panne de Discord : on retente, trois fois en tout.
    a_retenter = {k for k, r in dits.items() if str(r.get("resultat")).startswith("refusé") and r["essais"] < ESSAIS_MAX}
    connus = {k: r for k, r in dits.items() if k not in a_retenter}
    faits = []
    for cle, r in preparer(jour, marche, shift, now, connus, le_mode).items():
        r.update(ts=now.timestamp(), heure=_hm(now), mode=le_mode,
                 essais=int((dits.get(cle) or {}).get("essais") or 0) + 1,
                 resultat="pas envoyé (essai)" if le_mode == "essai" else "envoi en cours")
        dits[cle] = r
        # Noté AVANT de partir : disque plein ou coupure, mieux vaut un rappel
        # perdu que le même chaque minute.
        if not _ecrire(jour, dits):
            raise RuntimeError("journal des rappels impossible à écrire, rien n'est envoyé")
        if le_mode == "reel":
            r["resultat"] = _envoyer(r, f"{jour}|{cle}")
            _ecrire(jour, dits)
        faits.append(r)
    return faits


def _hm(now: datetime) -> str:
    import pointage_discord as pt
    return pt._hm(now)


# ─── à lire dans un terminal ─────────────────────────────────────────────────

def lisible(jour: str) -> str:
    rappels = sorted(journal(jour).values(), key=lambda r: r["ts"])
    if not rappels:
        return f"{jour} : aucun rappel."
    n = {e: sum(1 for r in rappels if r["etape"] == e) for e in FENETRE_MIN}
    blocs = [f"{jour} : {n['arrivee']} rappel(s) d'arrivée, {n['manager']} message(s) aux managers, {n['depart']} rappel(s) de départ"]
    blocs += [f"\n{r['heure']} → {r['a']} · {r['resultat']}\n" + "\n".join("    " + x for x in r["texte"].split("\n")) for r in rappels]
    return "\n".join(blocs)


def demo() -> str:
    """Un shift inventé, minute par minute, dans un dossier temporaire."""
    import tempfile
    import absences_chatteurs as ab
    import connexions_shifts as cs
    import pointage_discord as pt
    import suivi_shifts as sv
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        sv.ETAT, cs.ETAT, ab.FICHIER_ETAT = tmp / "suivi.json", tmp / "cnx.json", tmp / "abs.json"
        pt.FICHIER_ETAT, pt.DOSSIER_JOURNAL = tmp / "etat.json", tmp / "pointage"
        jour = "2026-12-28"
        h = datetime.fromisoformat(jour).replace(hour=14, tzinfo=pt._zone())
        equipe = [("Pointe", "1"), ("Oublie", "2"), ("SurMyPuls", "3"), ("Absent", "4")]
        safe_json.write(str(sv.ETAT), {"shifts": {f"{jour}|MYM|14-20": {"attendus": [{"nom": n, "did": d} for n, d in equipe]}}})
        safe_json.write(str(cs.ETAT), {"shifts": {f"{jour}|MYM|14-20": {
            "lu_a": h.timestamp() + 900, "vus": {"30": {"de": h.timestamp() + 60}},
            "equipe": [{"did": d, "uid": d + "0"} for _, d in equipe]}}})
        for m in range(-10, 8 * 60):
            now = h + timedelta(minutes=m)
            if m == -5:
                pt.pointer("MYM", "arrivee", "1", "Pointe", ["14h-20h"], maintenant=now)
            if m == 9:
                pt.pointer("MYM", "arrivee", "2", "Oublie", ["14h-20h"], maintenant=now)
            if m == 361:
                pt.pointer("MYM", "depart", "1", "Pointe", ["14h-20h"], maintenant=now)
            un_tour(now)
        return lisible(jour)


if __name__ == "__main__":
    import pointage_discord as _pt
    _quoi = sys.argv[1] if len(sys.argv) > 1 else _pt._maintenant().date().isoformat()
    print(demo() if _quoi == "demo" else f"Mode : {mode()}\n{lisible(_quoi)}")
