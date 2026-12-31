# -*- coding: utf-8 -*-
"""red_points_managers.py — Les red points des managers chatting.

Proprietaire, 31/12/2026 (dicte) : « un truc expres pour le manager [...] a
partir de 15 minutes, ca dit attention, bientot tu vas te manger un red point.
Et a partir de 20 minutes, ca lui met un red point. » Puis : « c'est un truc
separe, c'est pas la meme chose » que les alertes des chatteurs.

CE QUI EST LU : la lecture de la minute faite par alertes_fans (memes models
suivies, memes fans sans reponse, meme regle « personne en shift sur la model =
personne a prevenir »). MyPuls n'est pas interroge une seconde fois.

QUI : les managers du marche (roles MANAGER OF / MANAGER MYM sur YouLab AGENCY)
dont le role de shift couvre le shift en cours ; sans role de shift, tous les
shifts (meme regle que leur page du rapport).

QUAND, pour chaque fan :
- 15 min sans reponse : ⚠️ avertissement aux managers, une fois ;
- 20 min : 🟥 un red point a CHAQUE manager en shift sur ce marche, une fois
  par fan et par message du fan. Un fan dont les 20 min tombaient avant le
  debut du shift n'en donne pas : le manager qui arrive n'y est pour rien.
  Personne en shift : le red point est note « sans manager », jamais jete.

OU (proprietaire, 31/12 : « un salon pour chaque modele, et un truc report des
red points ») : une categorie a part, « 🟥 RED POINTS · MANAGERS », un salon par
model suivie (🟥・emma-mym) que lisent les managers de son marche, et
📋・report-red-points, BOSS seulement : chaque red point donne, et le total du
jour et des 7 jours de chaque manager.

DEUX MODES (data/red_points_managers.json), comme alertes_fans : « essai » —
salons visibles des seuls admins, mentions affichees sans notifier, mais les
red points sont COMPTES (pour voir ce que ca donnerait) ; « en_ligne » — les
managers voient leur salon et sont notifies. ouvrir() passe de l'un a l'autre.
Les red points ne touchent pas a la paie.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER_ETAT = DATA_DIR / "red_points_managers.json"
AVERTIR_MIN = 15
POINT_MIN = 20
#: Au-dela, la lecture d'alertes_fans est trop vieille pour juger.
FRAICHEUR_S = 180
GARDER_JOURS = 62
CATEGORIE = "🟥 RED POINTS · MANAGERS"
REPORT = "📋・report-red-points"
LECTEURS_REPORT = ("BOSS",)
DEBUTS = {"2-8": 2, "8-14": 8, "14-20": 14, "20-2": 20}

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def _dire(cle: str, texte: str) -> None:
    if _DIT.get(cle) != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[red-points] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    """Le mode ne vient jamais de la copie de secours (meme piege
    qu'alertes_fans : effacer le fichier doit couper)."""
    d = safe_json.load_reglages(FICHIER_ETAT)
    d = d if isinstance(d, dict) else {}
    d["mode"] = "en_ligne" if d.get("mode") in ("en_ligne", "reel") else "essai"
    for k in ("salons", "avertis"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    if not isinstance(d.get("points"), list):
        d["points"] = []
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(str(FICHIER_ETAT), d)


def _garder(d: Dict[str, Any]) -> None:
    """Le mode du disque l'emporte : une coupure faite pendant le passage tient."""
    mode = etat()["mode"]
    _ecrire({**d, "mode": mode, **({"droits": mode} if mode == "en_ligne" else {})})


# ─── le shift ────────────────────────────────────────────────────────────────

def shift_et_debut(maintenant: datetime) -> Tuple[str, str, datetime]:
    """(jour, shift, debut du shift), a Paris."""
    import rapport_managers as rp
    jour, shift = rp.shift_courant(maintenant)
    j = datetime.fromisoformat(jour)
    debut = maintenant.replace(year=j.year, month=j.month, day=j.day, hour=DEBUTS[shift],
                               minute=0, second=0, microsecond=0)
    return jour, shift, debut


def managers_du_shift(managers: Dict[str, Dict[str, Any]], marche: str, shift: str) -> List[Dict[str, Any]]:
    """[{nom, did}] des managers de ce marche sur ce shift, d'apres leurs roles."""
    res = []
    for pseudo, m in sorted(managers.items()):
        if marche in (m.get("marches") or []) and shift in (m.get("shifts") or []):
            res.append({"nom": str(m.get("affiche") or pseudo), "did": str(m.get("did") or ""), "pseudo": pseudo})
    return res


# ─── la decision (sans Discord ni MyPuls : testable telle quelle) ─────────────

def decider(lectures: Dict[int, Dict[str, Any]], managers: Callable[[str], List[Dict[str, Any]]],
            maintenant: datetime, debut_shift: datetime, d: Dict[str, Any]) -> Dict[str, Any]:
    """{"avertir": {cid: [fan]}, "points": {cid: [fan]}} ; note dans d ce qui
    est decide pour ne jamais le redire."""
    deja = {p["cle"] for p in d["points"]}
    avertir: Dict[int, List[Dict[str, Any]]] = {}
    points: Dict[int, List[Dict[str, Any]]] = {}
    for cid, lu in lectures.items():
        if (maintenant - lu["t"]).total_seconds() > FRAICHEUR_S:
            _dire(f"vieux{cid}", f"{lu['compte'].get('pseudo')} : lecture trop vieille, rien décidé")
            continue
        _dire(f"vieux{cid}", "")
        for f in lu["fans"]:
            try:
                at = datetime.fromisoformat(f["at"])
            except (KeyError, ValueError):
                _dire(f"at{cid}", f"{lu['compte'].get('pseudo')} : un fan sans heure de message, ignoré")
                continue
            age = int((maintenant - at).total_seconds() // 60)
            cle = f"{cid}:{f['fan']}@{f['at']}"
            g = {**f, "age": age, "cle": cle}
            if age >= POINT_MIN:
                if cle in deja:
                    continue
                if at + timedelta(minutes=POINT_MIN) < debut_shift:
                    deja.add(cle)                       # d'avant le shift : pas a ce manager-la
                    continue
                points.setdefault(cid, []).append(g)
                deja.add(cle)
                mgrs = managers(lu["marche"]) or [{"nom": "", "did": "", "pseudo": ""}]
                for m in mgrs:
                    d["points"].append({"cle": cle, "ts": maintenant.isoformat(), "jour": maintenant.date().isoformat(),
                                        "marche": lu["marche"], "compte": cid, "model": lu["compte"].get("pseudo"),
                                        "fan": f["fan"], "fan_nom": f.get("nom"), "manager": m["pseudo"],
                                        "manager_nom": m["nom"], "did": m["did"], "mode": d["mode"]})
            elif age >= AVERTIR_MIN and cle not in d["avertis"]:
                d["avertis"][cle] = maintenant.isoformat()
                avertir.setdefault(cid, []).append(g)
    # le menage : un avertissement de plus de 4 h ne sert plus, un point se garde 2 mois
    limite = (maintenant - timedelta(hours=4)).isoformat()
    d["avertis"] = {k: v for k, v in d["avertis"].items() if v >= limite}
    vieux = (maintenant - timedelta(days=GARDER_JOURS)).date().isoformat()
    d["points"] = [p for p in d["points"] if p["jour"] >= vieux]
    return {"avertir": avertir, "points": points}


def totaux_du_jour(d: Dict[str, Any], jour: str, marche: Optional[str] = None,
                   depuis: Optional[str] = None) -> List[Tuple[str, int]]:
    """[(manager, red points)] du jour (ou depuis ce jour-la), le plus puni d'abord."""
    n: Dict[str, int] = {}
    for p in d["points"]:
        # un red point d'essai ne compte pas une fois en ligne
        dans = (depuis <= p["jour"] <= jour) if depuis else p["jour"] == jour
        if dans and (marche is None or p["marche"] == marche) and p.get("mode", "essai") == d["mode"]:
            n[p["manager_nom"] or "sans manager"] = n.get(p["manager_nom"] or "sans manager", 0) + 1
    return sorted(n.items(), key=lambda x: (-x[1], x[0]))


def composer(quoi: str, compte: Dict[str, Any], fans: List[Dict[str, Any]], mgrs: List[Dict[str, Any]],
             pris: Dict[Tuple[int, str], Dict[str, Any]], totaux: List[Tuple[str, int]], mode: str) -> Dict[str, Any]:
    """Le message Discord d'un avertissement (quoi="avertir") ou d'un red point."""
    import alertes_fans as af
    dids = [m["did"] for m in mgrs if m.get("did")]
    lignes = []
    for f in sorted(fans, key=lambda f: -f["age"])[:af.LIGNES_MAX]:
        p = pris.get((compte["id"], f["fan"])) or {}
        qui = f"pris par {af._echappe(p['nom'])}" if p.get("uid") and p.get("nom") else "**personne ne l’a pris**"
        lignes.append(f"{'🟥' if quoi == 'points' else '⚠️'} **{f['age']} min** · "
                      f"[{af._dans_lien(f.get('nom') or 'fan')}]({af.lien(compte['id'], compte['platform'], f['fan'])}) · {qui}")
    if len(fans) > af.LIGNES_MAX:
        lignes.append(f"… et {len(fans) - af.LIGNES_MAX} autres")
    n = len(fans)
    s = "s" if n > 1 else ""
    sans = "" if mgrs else "\n\n*Aucun manager en shift sur ce marché : red point noté « sans manager ».*"
    if quoi == "points":
        titre = f"🟥 Red point{s} · {compte['pseudo']} · {n} fan{s} sans réponse depuis {POINT_MIN} min"
        texte = " ".join(f"<@{x}>" for x in dids) + (f" 🟥 tu prends {n} red point{s}" if dids else "")
        couleur = 0xDC2626
    else:
        titre = f"⚠️ {compte['pseudo']} · {n} fan{s} sans réponse depuis {AVERTIR_MIN} min"
        texte = " ".join(f"<@{x}>" for x in dids) + (
            f" ⚠️ attention, dans {POINT_MIN - AVERTIR_MIN} min tu te manges un red point" if dids else "")
        couleur = 0xF59E0B
    pied = "Aujourd’hui : " + " · ".join(f"{nom} {k}" for nom, k in totaux) if totaux else "Aucun red point aujourd’hui"
    embed = {"title": titre[:250], "description": ("\n".join(lignes) + sans)[:4000], "color": couleur,
             "footer": {"text": pied[:2000]}}
    return {"content": texte.strip()[:1900], "embeds": [embed],
            "allowed_mentions": {"parse": [], "users": dids[:100]} if mode == "en_ligne" else {"parse": []}}


def passage(api: Callable[..., Tuple[int, Any]], lectures: Dict[int, Dict[str, Any]],
            managers: Callable[[str], List[Dict[str, Any]]], maintenant: datetime,
            pris: Optional[Dict[Tuple[int, str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    import alertes_fans as af
    pris = af._PRIS if pris is None else pris
    with _VERROU:
        d = etat()
        jour, shift, debut = shift_et_debut(maintenant)
        dec = decider(lectures, managers, maintenant, debut, d)
        _garder(d)                                      # decide = note, meme si Discord refuse ensuite
        bilan = {"avertis": 0, "points": 0}
        for quoi in ("avertir", "points"):
            for cid, fans in dec[quoi].items():
                lu = lectures[cid]
                salon = (d["salons"].get(str(cid)) or {}).get("id")
                if not salon:
                    _dire(f"salon{cid}", f"{lu['compte'].get('pseudo')} sans salon : {quoi} non affiché (compté quand même)")
                    continue
                corps = composer(quoi, lu["compte"], fans, managers(lu["marche"]), pris,
                                 totaux_du_jour(d, jour, lu["marche"]), d["mode"])
                code, _ = api("POST", f"/channels/{salon}/messages", json=corps)
                if code not in (200, 201):
                    _dire(f"post{cid}{quoi}", f"{lu['compte'].get('pseudo')} : Discord refuse le message ({code})")
                    continue
                _dire(f"post{cid}{quoi}", "")
                bilan["avertis" if quoi == "avertir" else "points"] += len(fans)
        if dec["points"] and (d.get("report") or {}).get("id"):
            corps = composer_report(d, dec["points"], lectures, jour)
            code, _ = api("POST", f"/channels/{d['report']['id']}/messages", json=corps)
            _dire("report", "" if code in (200, 201) else f"report refusé par Discord ({code})")
        return bilan


def composer_report(d: Dict[str, Any], points: Dict[int, List[Dict[str, Any]]],
                    lectures: Dict[int, Dict[str, Any]], jour: str) -> Dict[str, Any]:
    """Le message du report : qui prend quoi, puis les totaux. Jamais de
    mention : c'est un releve pour la direction, pas une alerte."""
    cles = {f["cle"] for fans in points.values() for f in fans}
    lignes = []
    for p in d["points"]:
        if p["cle"] in cles:
            cid = int(p["compte"])
            lu = lectures.get(cid) or {}
            f = next((x for x in points.get(cid, []) if x["cle"] == p["cle"]), {})
            lignes.append(f"🟥 **{p['manager_nom'] or 'sans manager'}** · {p['model']} · "
                          f"{f.get('age', POINT_MIN)} min · {p['marche']}")
    debut7 = (datetime.fromisoformat(jour) - timedelta(days=6)).date().isoformat()
    def tab(t):
        return "\n".join(f"{nom} · **{k}**" for nom, k in t) or "aucun"
    embed = {"title": f"🟥 {len(lignes)} red point{'s' if len(lignes) > 1 else ''} donné{'s' if len(lignes) > 1 else ''}",
             "description": "\n".join(lignes[:40])[:4000], "color": 0xDC2626,
             "fields": [{"name": "Aujourd’hui", "value": tab(totaux_du_jour(d, jour))[:1000], "inline": True},
                        {"name": "7 derniers jours", "value": tab(totaux_du_jour(d, jour, depuis=debut7))[:1000], "inline": True}]}
    if d["mode"] != "en_ligne":
        embed["footer"] = {"text": "Mode essai : les managers ne voient rien et ne sont pas notifiés"}
    return {"content": "", "embeds": [embed], "allowed_mentions": {"parse": []}}


# ─── les salons ──────────────────────────────────────────────────────────────

def _droits(marche: Optional[str], mode: str) -> List[Dict[str, Any]]:
    """Essai : le bot seul (les admins voient tout). En ligne : les managers du
    marche lisent le salon de leur model, sans ecrire ; le report (marche None)
    est lu des BOSS. Les chatteurs ne voient jamais ces salons."""
    import pointage_discord as pt
    gid = pt.guilde()
    c, u = pt._api("GET", "/users/@me")
    moi = str((u or {}).get("id") or "") if c == 200 and isinstance(u, dict) else ""
    res = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
    if moi.isdigit():
        res.append({"id": moi, "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"})
    if mode == "en_ligne":
        for nom in (LECTEURS_REPORT if marche is None else (pt.MARCHES[marche]["manager"],)):
            rid = pt._id_role(nom)
            if not rid:
                raise RuntimeError(f"rôle {nom} introuvable")
            res.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    return res


def nom_salon(compte: Dict[str, Any], marche: str) -> str:
    """🟥・emma-mym : le meme nom que le salon des alertes fans, autre pastille."""
    import alertes_fans as af
    return "🟥・" + af.nom_salon(compte, marche).split("・", 1)[-1]


def installer(comptes: List[Dict[str, Any]]) -> None:
    """Un salon par model lue, et le report. Ne cree que ce qui manque."""
    import alertes_fans as af
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        manquants = [c for c in comptes if str(c["id"]) not in d["salons"]]
        if d.get("categorie") and (d.get("report") or {}).get("id") and not manquants:
            return
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur YouLab AGENCY introuvable")

        def creer(corps):
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {corps['name']} refusée ({c})")
            return str(s["id"])
        if not d.get("categorie"):
            d["categorie"] = creer({"name": CATEGORIE, "type": 4, "permission_overwrites": _droits(None, "essai")})
            _garder(d)
        if not (d.get("report") or {}).get("id"):
            d["report"] = {"nom": REPORT, "id": creer({
                "name": REPORT, "type": 0, "parent_id": d["categorie"], "permission_overwrites": _droits(None, d["mode"]),
                "topic": "Chaque red point donné à un manager, et les totaux du jour et des 7 jours."})}
            _garder(d)
        pris = {x.get("nom") for x in d["salons"].values()}
        for c in sorted(manquants, key=lambda c: (af.MARCHES[c["platform"]], af._norm(c["pseudo"]))):
            m = af.MARCHES[c["platform"]]
            nom = nom_salon(c, m)
            if nom in pris:                             # deux comptes de la meme model
                nom = f"🟥・{af._norm(c['pseudo']) or c['id']}-{m.lower()}"
            d["salons"][str(c["id"])] = {"marche": m, "nom": nom, "id": creer({
                "name": nom, "type": 0, "parent_id": d["categorie"], "permission_overwrites": _droits(m, d["mode"]),
                "topic": (f"{c['pseudo']} : ⚠️ à {AVERTIR_MIN} min sans réponse, 🟥 red point au manager "
                          f"en shift à {POINT_MIN} min.")[:1000]})}
            pris.add(nom)
            _garder(d)


def ouvrir(mode: str = "en_ligne") -> Dict[str, Any]:
    """Essai <-> en ligne : droits des salons, puis notifications."""
    import pointage_discord as pt
    if mode not in ("essai", "en_ligne"):
        raise ValueError(mode)
    refus = []
    with _VERROU:
        d = etat()
        if mode == "en_ligne":
            d["droits"] = mode
            _ecrire(d)
        cibles = [(s["marche"], s) for s in d["salons"].values()]
        if (d.get("report") or {}).get("id"):
            cibles.append((None, d["report"]))
        for m, s in cibles:
            c, _ = pt._api("PATCH", f"/channels/{s['id']}", json={"permission_overwrites": _droits(m, mode)})
            if c == 404 and mode == "essai":
                continue
            if c != 200:
                refus.append(f"{s['nom']} : Discord refuse ({c})")
        if refus:
            return {"ok": False, "erreur": ", ".join(refus)}
        d["mode"] = d["droits"] = mode
        _ecrire(d)
    return {"ok": True, "mode": mode}


def _refermer() -> bool:
    d = etat()
    if d["mode"] == "en_ligne" or d.get("droits") != "en_ligne":
        return True
    r = ouvrir("essai")
    _dire("referme", "" if r["ok"] else f"coupé, mais les salons restent visibles : {r['erreur']}")
    return bool(r["ok"])


def un_tour(managers_par_role: Callable[[], Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """Appele chaque minute, juste apres alertes_fans.un_tour.
    managers_par_role() -> {pseudo: {affiche, did, marches, shifts}}."""
    import alertes_fans as af
    import pointage_discord as pt
    from zoneinfo import ZoneInfo
    if not _refermer():
        return {}
    lectures = dict(af.LECTURES)
    installer([lu["compte"] for lu in lectures.values()])
    maintenant = datetime.now(ZoneInfo("Europe/Paris"))
    _jour, shift, _debut = shift_et_debut(maintenant)
    tous = managers_par_role() or {}
    if not tous:
        # Roles illisibles (Discord en panne) : ne rien decider plutot que de
        # noter des red points « sans manager » qui ne seraient jamais redonnes.
        _dire("managers", "aucun manager lu sur YouLab AGENCY : passage sauté")
        return {}
    _dire("managers", "")
    return passage(pt._api, lectures, lambda m: managers_du_shift(tous, m, shift), maintenant)
