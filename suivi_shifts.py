# -*- coding: utf-8 -*-
"""suivi_shifts.py — 📡・suivi-of / 📡・suivi-mym : quatre tableaux par jour.

Proprietaire, 26/12/2026 (dicte) : « pour les suivis, ca serait bien que ce
soit separe tous les jours en 4, en fonction des 4 shifts : les presences
attendues, et ce qui se passe concretement. Si le mec arrive en avance, il est
trace comme arrive en avance [...] je peux directement check que la personne a
shifte, ou que lui il est absent pour l'instant. »

Avant : une ligne par clic et un tableau de ceux qui avaient clique. Rien ne
disait QUI MANQUAIT. Ici chaque shift du jour a son message, modifie sur place :
les attendus viennent du planning, le reste des boutons (pointage_discord).
Les jours passes restent au-dessus, un bloc de quatre par jour.

« ABSENT » VEUT DIRE « N'A PAS POINTE ». Beaucoup travaillent sans cliquer :
quand MyPuls a vu la personne pendant son shift, le tableau le dit au lieu de
la donner absente. Une ligne du planning sans Discord n'est jamais absente :
on ne sait pas qui c'est.
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "suivi_shifts.json"
CACHE_EQUIPE_S = 300
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}
_equipes: Dict[str, float] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[suivi-shifts] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("shifts", {})
    return d


def _plat(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def attendus_de(equipe: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Le planning, une ligne par personne (deux models = une seule presence)."""
    vus: Dict[str, Dict[str, Any]] = {}
    for c in equipe:
        cle = str(c.get("did") or "") or _plat(c.get("nom"))
        if not cle:
            continue
        a = vus.setdefault(cle, {"nom": str(c.get("nom") or "?"), "did": str(c.get("did") or "")})
        if c.get("repos"):
            a["repos"] = True
    return list(vus.values())


def faits(evenements: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """{uid: ce qu'il a pointe sur ce shift}. Reparti puis revenu : la premiere
    arrivee et le dernier etat."""
    res: Dict[str, Dict[str, Any]] = {}
    for e in sorted(evenements, key=lambda e: e["ts"]):
        f = res.setdefault(str(e["uid"]), {"nom": e.get("nom"), "arrivee": e["ts"], "pauses_s": 0, "travail_s": 0})
        f["etat"], f["ts"] = e["action"], e["ts"]
        if e["action"] == "reprise":
            f["pauses_s"] += int(e.get("pause_s") or 0)
        elif e["action"] == "depart":
            f["travail_s"] += int(e.get("travail_s") or 0)
            f["avance_min"] = int(e.get("avance_min") or 0)
    return res


def composer(marche: str, jour: str, shift: str, fiche: Dict[str, Any], evenements: List[Dict[str, Any]],
             vus_mypuls: Dict[str, float], maintenant: datetime,
             demandes: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    import connexions_discord as cnx
    import pointage_discord as pt
    debut, fin = pt.bornes(jour, shift)
    fini = maintenant >= fin
    pointes = faits(evenements)

    def hm(ts):
        return pt._hm(datetime.fromtimestamp(ts, pt._zone()))

    def pointe(f):
        """(rang, icone, detail) de quelqu'un qui a clique."""
        ecart = int((f["arrivee"] - debut.timestamp()) / 60)
        quand = (f"⏰ **{pt._duree(ecart * 60)} de retard**" if ecart > pt.TOLERANCE_MIN else
                 f"{pt._duree(-ecart * 60)} en avance" if ecart < 0 else "à l’heure")
        txt = f"arrivé à {hm(f['arrivee'])} · {quand}"
        if f["pauses_s"] >= 60:
            txt += f" · pause {pt._duree(f['pauses_s'])}"
        if f["etat"] == "depart":
            tot = f.get("avance_min") or 0
            txt += f" · parti à {hm(f['ts'])}, {pt._duree(f['travail_s'])} de travail"
            return 4, "☑️", txt + (f" · ⚠️ {pt._duree(tot * 60)} avant la fin" if tot > pt.TOLERANCE_MIN else "")
        if maintenant >= fin + timedelta(hours=pt.OUBLI_H):
            return 4, "☑️", txt + " · départ pas pointé"
        if f["etat"] == "pause":
            return 3, "⏸️", txt + f" · en pause depuis {hm(f['ts'])}"
        return 2, "🟢", txt

    def raison(uid):
        """Ce qu'il a annonce, et la decision (absences_chatteurs, 28/12/2026)."""
        x = (demandes or {}).get(uid)
        if not x:
            return ""
        mot = "absence" if x["type"] == "absent" else "retard"
        return {"ok": f" · 📝 **{mot} validé{'e' if mot == 'absence' else ''}** : {x['motif']}",
                "non": f" · {mot} refusé{'e' if mot == 'absence' else ''} : {x.get('refus') or x['motif']}"}.get(
                    x["statut"], f" · a prévenu ({mot}), à valider : {x['motif']}")

    lignes, reste, absents, justifies, arrives, repos = [], dict(pointes), 0, 0, 0, 0
    for c in fiche.get("attendus") or []:
        uid = c["did"] if c["did"] in reste else ""
        if not c["did"] and len(_plat(c["nom"])) >= 4:
            uid = next((u for u, f in reste.items() if _plat(c["nom"]) in _plat(f["nom"])), "")
        f = reste.pop(uid, None) if uid else None
        qui = f"**{cnx._propre(c['nom'])}**" + (f" · <@{c['did'] or uid}>" if c["did"] or uid else "")
        dem = (demandes or {}).get(c["did"] or uid) or {}
        dit = raison(c["did"] or uid)
        # un retard annonce couvre celui qui arrive tard, pas celui qui n'est jamais venu
        couvert = dem.get("statut") == "ok" and (dem["type"] == "absent" or not fini)
        if f:
            rang, icone, txt = pointe(f)
            arrives += 1
            txt += dit if f["arrivee"] - debut.timestamp() > pt.TOLERANCE_MIN * 60 else ""
        elif c.get("repos"):
            repos += 1
            rang, icone, txt = 6, "💤", "jour de repos"
        elif not c["did"]:
            rang, icone, txt = 5, "❔", "Discord pas relié à cette ligne du planning"
        elif vus_mypuls.get(c["did"]):
            rang, icone, txt = 1, "🟡", f"pas pointé, mais vu sur MyPuls dès {hm(vus_mypuls[c['did']])}" + dit
        elif couvert:
            justifies += 1
            rang, icone, txt = 1, "📝", dit[len(" · 📝 "):]
        elif maintenant < debut + timedelta(minutes=pt.TOLERANCE_MIN):
            rang, icone, txt = 5, "⚪", f"attendu à {hm(debut.timestamp())}" + dit
        elif fiche.get("cree", 0) >= fin.timestamp():
            # tableau pose apres coup : personne n'a pu le voir manquer
            rang, icone, txt = 5, "➖", "pas pointé" + dit
        else:
            absents += 1
            rang, icone, txt = 0, "🔴", ("absent" if fini else "absent pour l’instant") + dit
        lignes.append((rang, c["nom"].lower(), f"{icone} {qui}\n-# {txt}"))
    for uid, f in reste.items():
        rang, icone, txt = pointe(f)
        lignes.append((rang, str(f["nom"]).lower(), f"{icone} <@{uid}>\n-# pas prévu au planning · {txt}"))
    lignes.sort()
    texte, trop = "", 0
    for _, _, x in lignes:
        if len(texte) + len(x) > 3800:
            trop += 1
        else:
            texte += ("\n" if texte else "") + x
    if trop:
        texte += f"\n… et {trop} autre(s)"
    a, b = (int(x) for x in shift.split("-"))
    j = datetime.fromisoformat(jour)
    n = len(fiche.get("attendus") or []) - repos      # en repos : pas attendu, pas compte
    etat_ = "terminé" if fini else "à venir" if maintenant < debut else "en cours"
    return {"embeds": [{
        "title": f"{marche} · {a:02d}h-{b:02d}h · {JOURS[j.weekday()]} {j:%d/%m}",
        "description": texte or "Personne au planning sur ce shift.",
        "color": 0x6B7280 if fini or maintenant < debut else 0xE5484D if absents else 0x30A46C,
        "footer": {"text": f"{etat_} · {arrives}/{n} pointé(s)" + (f" · {absents} absent(s)" if absents else "")
                   + (f" · {justifies} justifié(s)" if justifies else "")}}],
        "allowed_mentions": {"parse": []}}


def _vus_mypuls(jour: str, marche: str, shift: str) -> Dict[str, float]:
    """{discord: premiere heure ou MyPuls l'a vu sur ce shift}."""
    import connexions_shifts as cs
    d = safe_json.load(str(cs.ETAT), default=None)
    f = ((d or {}).get("shifts") or {}).get(f"{jour}|{marche}|{shift}") or {}
    vus = f.get("vus") or {}
    return {e["did"]: float(vus[e["uid"]]["de"]) for e in f.get("equipe") or []
            if e.get("did") and e.get("uid") in vus}


def _poser(d: Dict[str, Any], marche: str, jour: str, shift: str, maintenant: datetime) -> str:
    """Met le message de ce shift a jour ; le cree s'il n'existe pas."""
    import pointage_discord as pt
    fiche = d["shifts"][f"{jour}|{marche}|{shift}"]
    evts = [e for e in pt.journal(jour) if e.get("marche") == marche and e.get("shift") == shift]
    import absences_chatteurs
    corps = composer(marche, jour, shift, fiche, evts, _vus_mypuls(jour, marche, shift), maintenant,
                     absences_chatteurs.du_shift(jour, marche, shift))
    empreinte = repr(corps)
    if fiche.get("id") and fiche.get("empreinte") == empreinte:
        return "inchangé"
    salon = pt.etat()["salons"].get(f"suivi_{marche}")
    if not salon:
        return "salon absent"
    code, r = 404, None
    if fiche.get("id"):
        code, r = pt._api("PATCH", f"/channels/{salon}/messages/{fiche['id']}", json=corps)
    if code == 404:
        if shift == pt.SHIFTS[0]:
            j = datetime.fromisoformat(jour)
            corps["content"] = f"## {JOURS[j.weekday()].capitalize()} {j.day} {MOIS[j.month - 1]}"
        code, r = pt._api("POST", f"/channels/{salon}/messages", json=corps)
    if code not in (200, 201) or not isinstance(r, dict):
        raise RuntimeError(f"Discord refuse le tableau ({code})")
    fiche.update(id=str(r["id"]), empreinte=empreinte)
    safe_json.write(str(ETAT), d)               # tout de suite : un redemarrage doublerait le message
    return "posé"


def au_clic(evt: Dict[str, Any], maintenant: Optional[datetime] = None) -> None:
    """Un pointage : le tableau de son shift suit dans la seconde."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if f"{evt['jour']}|{evt['marche']}|{evt['shift']}" in d["shifts"]:
            _poser(d, evt["marche"], evt["jour"], evt["shift"], pt._maintenant(maintenant))


def un_tour(lire_equipe: Callable[[str, str, str], List[Dict[str, Any]]],
            maintenant: Optional[datetime] = None) -> Dict[str, str]:
    """Appele chaque minute par le site : pose les quatre tableaux du jour
    (45 min avant le premier shift) et tient a jour ceux qui bougent encore."""
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    bilan: Dict[str, str] = {}
    aujourdhui = now.date().isoformat()
    cles: List[Tuple[str, str, str]] = []
    for marche in pt.MARCHES:
        for decal in (1, 0):                    # hier d'abord : 20h-2h finit cette nuit
            jour = (now.date() - timedelta(days=decal)).isoformat()
            for shift in pt.SHIFTS:
                cles.append((marche, jour, shift))
    ouvert = now >= pt.bornes(aujourdhui, pt.SHIFTS[0])[0] - timedelta(minutes=pt.AVANT_SHIFT_MIN)
    for marche, jour, shift in cles:
        cle = f"{jour}|{marche}|{shift}"
        _, fin = pt.bornes(jour, shift)
        fiche = etat()["shifts"].get(cle)
        if fiche is None and not (jour == aujourdhui and ouvert):
            continue
        if fiche and fiche.get("clos"):
            continue
        try:
            equipe = None
            # Le planning se lit hors du verrou (un clic n'attend pas), et plus
            # apres la fin : le modifier demain ne change pas ce qui s'est passe.
            if fiche is None or (now < fin and time.time() - _equipes.get(cle, 0) >= CACHE_EQUIPE_S):
                equipe = attendus_de(lire_equipe(marche, jour, shift))
                _equipes[cle] = time.time()
            with _VERROU:
                d = etat()
                fiche = d["shifts"].setdefault(cle, {"attendus": [], "cree": now.timestamp()})
                if equipe:                      # planning vide d'un coup : on garde le dernier connu
                    fiche["attendus"] = equipe
                bilan[cle] = _poser(d, marche, jour, shift, now)
                if now >= fin + timedelta(hours=pt.OUBLI_H):
                    fiche["clos"] = True
                safe_json.write(str(ETAT), d)
            dire(cle, "")
        except Exception as e:                  # noqa: BLE001
            bilan[cle] = "erreur"
            dire(cle, f"{cle} : {type(e).__name__}: {e}")
    try:
        # Apres les tableaux : les rappels lisent les attendus qu'ils viennent
        # de poser. A part : leur panne ne doit pas arreter le suivi.
        import rappels_pointage
        rappels_pointage.un_tour(now)
        dire("rappels", "")
    except Exception as e:                      # noqa: BLE001
        dire("rappels", f"rappels : {type(e).__name__}: {e}")
    with _VERROU:
        _retirer_ancien_tableau()
        d = etat()
        limite = (now.date() - timedelta(days=60)).isoformat()
        if any(k[:10] < limite for k in d["shifts"]):
            d["shifts"] = {k: v for k, v in d["shifts"].items() if k[:10] >= limite}
            safe_json.write(str(ETAT), d)
    for k in [k for k in _equipes if k[:10] < (now.date() - timedelta(days=1)).isoformat()]:
        _equipes.pop(k)
    if maintenant is None:                      # l'heure est donnee = un test : il n'ecrit pas dans data/
        import trous_shift                      # une model sans chatteur : meme lecture du planning
        trous_shift.tour_du_site(lire_equipe)
    return bilan


def _retirer_ancien_tableau() -> None:
    """Le « En direct » d'avant, que plus rien ne met a jour : il mentirait."""
    import pointage_discord as pt
    with pt._VERROU:
        d = pt.etat()
        for m in pt.MARCHES:
            vieux = d["messages"].get(f"tableau_{m}")
            if vieux:
                code, _ = pt._api("DELETE", f"/channels/{d['salons'].get(f'suivi_{m}')}/messages/{vieux}")
                if code in (200, 204, 404):
                    d["messages"].pop(f"tableau_{m}")
                    pt._ecrire_etat(d)
