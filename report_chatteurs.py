# -*- coding: utf-8 -*-
"""report_chatteurs.py — Le report global : comment vont les chatteurs, semaine par semaine.

Proprietaire, 27/12/2026 (dicte, en appel) : dans le bilan de chaque shift, la
presence (panne de courant en plus, absence avec motif), le partage d'ecran et
des notes de 1 a 5 ; « faudrait que je puisse a la fin avoir un report
globalement de comment ils vont ».

RIEN N'EST SAISI ICI : tout est relu dans les rapports des managers
(rapport_managers.charger), un fichier par jour, marche et shift. Une seule
saisie, un seul endroit : sinon la page et le bilan finiraient par dire deux
choses differentes.

Une personne sur deux marches (OF 8h-14h ET MYM 8h-14h) a deux lignes : son
travail n'est pas le meme, et le rapport est tenu par shift.

L'ESTIMATION EN % N'EST QU'UN ESSAI, montree au proprietaire seul : la grille
dictee le 27/12 (base 8 %, regles jusqu'a 14 %, bonus jusqu'a 16 %) n'est
jamais appliquee a la paie. Aucun montant ici.
"""
from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import rapport_managers as rp

JOURS_COURTS = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
NOTE_COUL = {1: "#f87171", 2: "#fb923c", 3: "#f5c542", 4: "#a3e635", 5: "#4ade80"}
ICONES_PRESENCE = {"present": "✅", "absent": "❌", "absent_j": "📝", "retard": "⏰", "retard_j": "⏱️",
                   "repos": "😴", "panne": "🔌"}
ICONES_PARTAGE = {"ecran": "🖥️", "partiel": "◐", "aucun": "🚫"}


def _e(t: Any) -> str:
    return html.escape(str(t if t is not None else ""), quote=True)


def lundi_de(jour: Optional[str]) -> date:
    try:
        d = date.fromisoformat(str(jour)[:10]) if jour else date.today()
    except ValueError:
        d = date.today()
    return d - timedelta(days=d.weekday())


def _cle_nom(nom: Any) -> str:
    return str(nom or "").strip().casefold()


# ─── lecture ────────────────────────────────────────────────────────────────

def periode(genre: str, ref: Optional[str] = None, aujourdhui: Optional[date] = None) -> Dict[str, Any]:
    """La semaine (lundi-dimanche) ou le mois qui contient `ref`.

    Proprietaire, 27/12/2026 : « un truc sur le mois, je vois tout de A a Z ».
    `apres` est None quand la periode suivante n'a pas encore commence."""
    aujourdhui = aujourdhui or date.today()
    try:
        r = date.fromisoformat((str(ref) + "-01")[:10] if ref and len(str(ref)) == 7 else str(ref)[:10]) if ref else aujourdhui
    except ValueError:
        r = aujourdhui
    if genre == "mois":
        debut = r.replace(day=1)
        suivant = (debut + timedelta(days=32)).replace(day=1)
        jours = [(debut + timedelta(days=i)).isoformat() for i in range((suivant - debut).days)]
        avant = (debut - timedelta(days=1)).replace(day=1)
        titre = f"{MOIS[debut.month - 1].capitalize()} {debut.year}"
    else:
        genre = "semaine"
        debut = r - timedelta(days=r.weekday())
        suivant = debut + timedelta(days=7)
        jours = [(debut + timedelta(days=i)).isoformat() for i in range(7)]
        avant = debut - timedelta(days=7)
        fin = debut + timedelta(days=6)
        titre = f"Semaine du {debut.day:02d}/{debut.month:02d} au {fin.day:02d}/{fin.month:02d}"
    return {"genre": genre, "debut": debut, "jours": jours, "titre": titre, "avant": avant,
            "apres": suivant if suivant <= aujourdhui else None,
            "courante": debut <= aujourdhui < suivant}


def lire(jours: List[str], attendus: Optional[Dict[tuple, List[str]]] = None, *, racine=None,
         aujourdhui: Optional[date] = None) -> Dict[str, Any]:
    """{"jours": [...], "lignes": [...]} : une ligne par (marche, shift, chatteur).

    `attendus` : {(marche, shift): [noms du planning]} ; un chatteur attendu
    dont rien n'est rempli de la semaine a quand meme sa ligne, vide : un nom
    qui manque sans explication, c'est « le report est faux »."""
    aujourdhui = aujourdhui or date.today()
    lignes: Dict[tuple, Dict[str, Any]] = {}

    def ligne(m, s, nom):
        k = (m, s, _cle_nom(nom))
        if k not in lignes:
            lignes[k] = {"marche": m, "shift": s, "nom": str(nom), "jours": {}, "a_la_main": False}
        return lignes[k]

    for (m, s), noms in (attendus or {}).items():
        for n in noms:
            if n and not rp._PAS_UN_CHATTEUR.search(str(n)):
                ligne(m, s, n)
    illisibles = 0
    for j in jours:
        if date.fromisoformat(j) > aujourdhui:
            continue
        for m in rp.MARCHES:
            for s in rp.SHIFTS:
                try:
                    d = rp.charger(j, m, s, racine=racine)
                except Exception:           # noqa: BLE001
                    illisibles += 1
                    continue
                for nom, c in (d.get("chatteurs") or {}).items():
                    if rp._PAS_UN_CHATTEUR.search(str(nom)):
                        continue            # « Indéterminé (Créatrice) » n'est pas un chatteur
                    etat = rp.etat_effectif(c)
                    case = {"etat": "" if etat == "panne" else etat,
                            "auto": bool(not c.get("etat") and c.get("etat_auto")),
                            "panne": bool(c.get("panne") or etat == "panne"),
                            "partage": c.get("partage") or "",
                            "pourquoi": c.get("pourquoi") or "",
                            "commentaire": c.get("commentaire") or ""}
                    for k, _ in rp.NOTES:
                        if c.get(k):
                            case[k] = c[k]
                    if not any(v for k, v in case.items() if k != "auto"):
                        continue            # une place creee sans rien dedans
                    lg = ligne(m, s, nom)
                    lg["jours"][j] = case
    res = []
    for lg in lignes.values():
        lg["resume"] = resume(lg["jours"], len(jours) / 7)
        res.append(lg)
    res.sort(key=lambda x: (rp.MARCHES.index(x["marche"]), rp.SHIFTS.index(x["shift"]), x["nom"].casefold()))
    return {"jours": jours, "lignes": res, "illisibles": illisibles}


def attendus() -> Dict[tuple, List[str]]:
    """{(marche, shift): [noms]} : le planning des chatteurs, lu comme le
    rapport des managers le lit (_rm_chatteurs) — memes noms, sinon un
    chatteur aurait deux lignes. Sans les photos : 56 shifts a lire."""
    import chatting
    res: Dict[tuple, List[str]] = {}
    for edt in chatting.list_edts():
        nom_edt = str(edt.get("name") or "").upper()
        if edt.get("kind") == "manager" or "MANAGER" in nom_edt:
            continue
        m = "MYM" if "MYM" in nom_edt else ("OF" if "ONLYFANS" in nom_edt or nom_edt.endswith(" OF") else "")
        if m not in rp.MARCHES:
            continue
        rows = edt.get("rows") or []
        par_roles = any(str(r.get("roles_etat") or "") == "ok" for r in rows)
        for row in rows:
            etat = str(row.get("roles_etat") or "")
            if (par_roles and etat != "ok") or etat == "perdu":
                continue
            cr = str(row.get("creneau") or "").lower().replace("h", "")
            s = "-".join([x.strip().lstrip("0") or "0" for x in cr.split("-")][:2])
            nom = str(row.get("pseudo") or "").strip()
            if s in rp.SHIFTS and nom:
                res.setdefault((m, s), []).append(nom)
    return res


# ─── calculs ────────────────────────────────────────────────────────────────

def resume(par_jour: Dict[str, Dict[str, Any]], semaines: float = 1.0) -> Dict[str, Any]:
    cases = list(par_jour.values())
    compte = {k: sum(1 for c in cases if c.get("etat") == k) for k in ("present", "retard_j", "retard", "absent_j", "absent", "repos")}
    compte["panne"] = sum(1 for c in cases if c.get("panne"))
    partages = [c["partage"] for c in cases if c.get("partage")]
    moy: Dict[str, Optional[float]] = {}
    for k, _ in rp.NOTES:
        v = [c[k] for c in cases if isinstance(c.get(k), int)]
        moy[k] = round(sum(v) / len(v), 1) if v else None
    vals = [v for v in moy.values() if v is not None]
    return {"compte": compte, "partage_complet": sum(1 for p in partages if p == "ecran"),
            "partage_note": len(partages), "moyennes": moy,
            "generale": round(sum(vals) / len(vals), 1) if vals else None,
            "estimation": estimation(compte, partages, moy, semaines)}


def estimation(compte: Dict[str, int], partages: List[str], moy: Dict[str, Optional[float]],
               semaines: float = 1.0) -> Dict[str, Any]:
    """La grille dictee le 27/12/2026, EN ESSAI : jamais appliquee a la paie.

    Base 8 %. Regles jusqu'a 14 % : call 2, ecran 1, comportement 1, qualite
    du chat 2 (1 si moyen). Bonus jusqu'a 16 % : comportement exemplaire 1
    (se regagne dans la periode : c'est la periode qui compte), chatting
    excellent avec ventes 1. Une note de 4 ou plus = acquis, 3 = moyen.
    Presence : aucun absent et au plus un retard PAR SEMAINE = 2 ; au plus
    un absent par semaine = 1 (sur un mois, la meme exigence qu'en semaine).
    Seuls les retards et absences NON justifies comptent (27/12 : « faire
    vraiment la difference entre les deux »)."""
    def moyenne(*cles):
        v = [moy[k] for k in cles if moy.get(k) is not None]
        return sum(v) / len(v) if v else None

    def pts(val, plein, moyen=0):
        if val is None:
            return 0
        return plein if val >= 4 else (moyen if val >= 3 else 0)

    vus = sum(compte.get(k, 0) for k in ("present", "retard_j", "retard", "absent_j", "absent"))
    if not vus:
        call = 0
    elif compte["absent"] == 0 and compte["retard"] <= max(1, int(semaines)):
        call = 2
    elif compte["absent"] <= max(1, int(semaines)):
        call = 1
    else:
        call = 0
    comportement = moyenne("comportement", "consignes")
    chat = moyenne("chatting", "reponse")
    lignes = [
        ("Présence en call", call, 2),
        ("Partage d’écran", 1 if partages and sum(p == "ecran" for p in partages) >= 0.8 * len(partages) else 0, 1),
        ("Comportement et consignes", pts(comportement, 1), 1),
        ("Qualité du chat et réponse", pts(chat, 2, 1), 2),
        ("Bonus comportement exemplaire", 1 if (moy.get("comportement") or 0) >= 4.5 and (moy.get("consignes") or 5) >= 4.5 else 0, 1),
        ("Bonus chatting excellent + ventes", 1 if (moy.get("chatting") or 0) >= 4.5 else 0, 1),
    ]
    rien = not vus and not partages and all(v is None for v in moy.values())
    return {"pct": 8 + sum(p for _, p, _ in lignes), "lignes": lignes, "vide": rien}


# ─── page ───────────────────────────────────────────────────────────────────



def _date_courte(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{JOURS_COURTS[d.weekday()]} {d.day:02d}/{d.month:02d}"


def _note_html(v: Any) -> str:
    if not isinstance(v, (int, float)):
        return "<span class='rg-vide'>·</span>"
    return (f"<span class='rg-n' style='background:{NOTE_COUL[max(1, min(5, int(round(v))))]}'>"
            f"{_e(v if isinstance(v, int) else str(v).replace('.', ','))}</span>")


def cle_ligne(lg: Dict[str, Any]) -> str:
    return f"{lg['marche']}|{lg['shift']}|{lg['nom']}"


def _presence_txt(case: Optional[Dict[str, Any]]) -> str:
    case = case or {}
    t = dict(rp.ETATS).get(case.get("etat"), "")
    if case.get("panne"):
        t = (t + " + " if t else "") + "🔌 Panne de courant"
    if t and case.get("auto"):
        t += " (automatique)"
    return t


def _score(r: Dict[str, Any], proprio: bool) -> str:
    score = ""
    if r["generale"] is not None:
        score += (f"<span class='faible'>moyenne</span><span class='rg-moy' style='color:{NOTE_COUL[int(round(r['generale']))]}'>"
                  f"{str(r['generale']).replace('.', ',')}</span><span class='faible'>/ 5</span>")
    est = r["estimation"]
    if proprio and not est["vide"]:
        detail = "Essai, pas appliqué à la paie · base 8 %\n" + "\n".join(
            f"{lib} : {p} / {sur}" for lib, p, sur in est["lignes"])
        score += f"<span class='rg-essai' title='{_e(detail)}'>≈ {est['pct']} % · essai</span>"
    return score


def _chips(r: Dict[str, Any]) -> str:
    c = r["compte"]
    chips = [f"<span class='rg-chip'>{_e(lib)} <b>{c[k]}</b></span>"
             for k, lib in (("present", "✅ présent"), ("retard_j", "⏱️ retard justifié"), ("retard", "⏰ retard non justifié"),
                            ("absent_j", "📝 absence justifiée"), ("absent", "❌ absence non justifiée"),
                            ("panne", "🔌 panne"), ("repos", "😴 repos")) if c[k]]
    if r["partage_note"]:
        chips.append(f"<span class='rg-chip'>🖥️ partage complet <b>{r['partage_complet']}/{r['partage_note']}</b></span>")
    return "".join(chips)


def _carte(lg: Dict[str, Any], per: Dict[str, Any], aujourdhui: str, proprio: bool, lien: str = "") -> str:
    r = lg["resume"]
    jours = per["jours"]
    mois = per["genre"] == "mois"

    def rangee(lib, cellule, moy=""):
        return (f"<tr><td>{_e(lib)}</td>" + "".join(cellule(lg["jours"].get(j)) for j in jours)
                + f"<td class='rg-moycol'>{moy}</td></tr>")

    def presence(case):
        if not case or not (case.get("etat") or case.get("panne")):
            return "<td><span class='rg-vide'>·</span></td>"
        ic = ICONES_PRESENCE.get(case.get("etat"), "") + ("🔌" if case.get("panne") else "")
        titre = _presence_txt(case) + (" · " + case["pourquoi"] if case.get("pourquoi") else "")
        return f"<td title='{_e(titre)}'{' class=rg-auto' if case.get('auto') else ''}>{_e(ic)}</td>"

    def partage(case):
        p = (case or {}).get("partage")
        if not p:
            return "<td><span class='rg-vide'>·</span></td>"
        return f"<td title='{_e(dict(rp.PARTAGES).get(p, ''))}'>{_e(ICONES_PARTAGE.get(p, ''))}</td>"

    def note(k):
        return lambda case: f"<td>{_note_html((case or {}).get(k))}</td>"

    def entete(j):
        d = date.fromisoformat(j)
        lib = f"{JOURS_COURTS[d.weekday()][0].upper()}<br>{d.day}" if mois else _date_courte(j)
        classes = " ".join(x for x in ("auj" if j == aujourdhui else "", "we" if mois and d.weekday() == 6 else "") if x)
        return f"<th class='{classes}'>{lib}</th>"

    tete = ("<tr><th></th>" + "".join(entete(j) for j in jours)
            + f"<th>{'Mois' if mois else 'Semaine'}</th></tr>")
    corps = (rangee("Présence", presence)
             + rangee("Partage d’écran", partage,
                      f"{r['partage_complet']}/{r['partage_note']}" if r["partage_note"] else "<span class='rg-vide'>·</span>")
             + "".join(rangee(lib, note(k), _note_html(r["moyennes"][k])) for k, lib in rp.NOTES))
    nom = (f"<a class='rg-nom' href='{_e(lien)}' title='Sa fiche : tout, jour par jour'>{_e(lg['nom'])} ›</a>"
           if lien else f"<span class='rg-nom'>{_e(lg['nom'])}</span>")
    return (f"<div class='rg-carte'><div class='rg-tete'>{nom}"
            f"<div class='rg-chips'>{_chips(r)}</div><div class='rg-score'>{_score(r, proprio)}</div></div>"
            f"<div style='overflow-x:auto'><table class='rg-table{' rg-mois' if mois else ''}'>{tete}{corps}</table></div></div>")


def _detail(lg: Dict[str, Any], per: Dict[str, Any]) -> str:
    """La fiche, de A a Z : chaque jour rempli sur une ligne, avec tout."""
    lignes = []
    for j in per["jours"]:
        case = lg["jours"].get(j)
        if not case:
            continue
        notes = "".join(f"<td>{_note_html(case.get(k))}</td>" for k, _ in rp.NOTES)
        lignes.append(
            f"<tr><td style='white-space:nowrap'>{_e(_date_courte(j))}</td>"
            f"<td{' class=rg-auto' if case.get('auto') else ''}>{_e(_presence_txt(case)) or '<span class=rg-vide>·</span>'}</td>"
            f"<td>{_e(dict(rp.PARTAGES).get(case.get('partage'), '')) or '<span class=rg-vide>·</span>'}</td>"
            + notes
            + f"<td class='rg-texte'>{_e(case.get('pourquoi'))}</td><td class='rg-texte'>{_e(case.get('commentaire'))}</td></tr>")
    if not lignes:
        return "<div class='rg-vides'>Rien de rempli sur cette période.</div>"
    tete = ("<tr><th>Jour</th><th>Présence</th><th>Partage d’écran</th>"
            + "".join(f"<th>{_e(lib)}</th>" for _, lib in rp.NOTES) + "<th>Motif</th><th>Commentaire du manager</th></tr>")
    return ("<div class='rg-carte'><div class='rg-tete'><span class='rg-nom'>Jour par jour</span>"
            f"<span class='faible'>{len(lignes)} jour(s) rempli(s)</span></div>"
            f"<div style='overflow-x:auto'><table class='rg-table rg-classe rg-detail'>{tete}{''.join(lignes)}</table></div></div>")


def _classement(lignes: List[Dict[str, Any]], proprio: bool, titre: str, lien_de) -> str:
    """En haut : tout le monde sur une ligne, du mieux note au moins bien."""
    notes = sorted((lg for lg in lignes if lg["jours"]),
                   key=lambda lg: (-(lg["resume"]["generale"] or 0), lg["nom"].casefold()))
    rangs = []
    for lg in notes:
        r, c = lg["resume"], lg["resume"]["compte"]
        pres = " ".join(f"{ic} {c[k]}" for k, ic in (("present", "✅"), ("retard_j", "⏱️"), ("retard", "⏰"), ("absent_j", "📝"), ("absent", "❌"), ("panne", "🔌")) if c[k])
        rangs.append(
            f"<tr><td><a class='rg-lien' href='{_e(lien_de(lg))}'>{_e(lg['nom'])} ›</a></td>"
            f"<td><span style='color:{'#00afe8' if lg['marche'] == 'OF' else '#2a8cf4'};font-weight:700'>{_e(lg['marche'])}</span>"
            f" {_e(lg['shift'].replace('-', 'h-'))}h</td>"
            f"<td>{_e(pres) or '<span class=rg-vide>·</span>'}</td>"
            f"<td>{_e(str(r['partage_complet']) + '/' + str(r['partage_note'])) if r['partage_note'] else '<span class=rg-vide>·</span>'}</td>"
            f"<td>{_note_html(r['generale'])}</td>"
            + (f"<td><span class='rg-essai' title='Essai, pas appliqué à la paie'>≈ {r['estimation']['pct']} %</span></td>" if proprio else "")
            + "</tr>")
    tete = ("<tr><th>Chatteur</th><th>Shift</th><th>Présence</th><th>Partage complet</th><th>Moyenne /5</th>"
            + ("<th>Essai %</th>" if proprio else "") + "</tr>")
    return (f"<div class='rg-carte'><div class='rg-tete'><span class='rg-nom'>Classement · {_e(titre)}</span>"
            "<span class='faible'>moyenne des notes de 1 à 5 · clique un nom pour sa fiche</span></div>"
            f"<div style='overflow-x:auto'><table class='rg-table rg-classe'>{tete}{''.join(rangs)}</table></div></div>")


_CSS = """
.mr .rg-barre{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 14px}
.mr .rg-pill{display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:999px;text-decoration:none;font-weight:700;font-size:13px;color:#fff;background:#1f1f23;border:1px solid #2a2a2f}
.mr .rg-pill.on{background:#3f3f46}.mr .rg-pill.on.of{background:#00afe8}.mr .rg-pill.on.mym{background:#2a8cf4}
.mr .rg-groupe{margin:22px 0 8px;display:flex;align-items:center;gap:10px;font-weight:800;font-size:15px}
.mr .rg-carte{background:var(--mpt-carte);border:1px solid var(--mpt-bord);border-radius:14px;padding:14px 16px;margin:0 0 12px}
.mr .rg-tete{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px}
.mr .rg-nom{font-weight:800;font-size:15px;color:var(--mpt-texte);text-decoration:none}
.mr a.rg-nom:hover,.mr .rg-lien:hover{color:var(--mpt-acc)}
.mr .rg-lien{color:var(--mpt-texte);text-decoration:none;font-weight:700}
.mr .rg-chips{display:flex;gap:6px;flex-wrap:wrap}
.mr .rg-chip{font-size:12px;padding:3px 9px;border-radius:999px;background:var(--mpt-champ);border:1px solid var(--mpt-bord);white-space:nowrap}
.mr .rg-score{margin-left:auto;display:flex;gap:10px;align-items:center}
.mr .rg-moy{font-size:20px;font-weight:800}
.mr .rg-essai{font-size:12.5px;padding:4px 10px;border-radius:999px;border:1px dashed #a78bfa;color:#c4b5fd;font-weight:700;cursor:help;white-space:nowrap}
.mr .rg-table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
.mr .rg-table th{font-size:11px;color:var(--mpt-faible);font-weight:600;padding:6px 4px;text-align:center;border-bottom:1px solid var(--mpt-bord)}
.mr .rg-table th:first-child,.mr .rg-table td:first-child{text-align:left;width:190px;font-size:11px;font-weight:700;color:var(--mpt-faible);text-transform:uppercase;letter-spacing:.03em}
.mr .rg-table td{padding:5px 4px;text-align:center;border-bottom:1px solid var(--mpt-detail);font-size:13px}
.mr .rg-table tr:last-child td{border-bottom:0}
.mr .rg-table th.auj{color:var(--mpt-acc)}
.mr .rg-mois th:not(:first-child){font-size:10px;padding:4px 1px;line-height:1.2}
.mr .rg-mois td:not(:first-child){padding:4px 1px;font-size:11.5px}
.mr .rg-mois th.we{border-right:1px solid var(--mpt-bord)}
.mr .rg-mois .rg-n{min-width:20px;font-size:11px;padding:1px 0}
.mr .rg-n{display:inline-block;min-width:26px;padding:2px 0;border-radius:999px;color:#0b0b0d;font-weight:800;font-size:12.5px}
.mr .rg-vide{color:#4a4a52}
.mr .rg-moycol{font-weight:800}
.mr .rg-auto{opacity:.55}
.mr .rg-vides{color:var(--mpt-faible);font-size:12.5px;margin:0 0 12px;padding:9px 14px;border:1px dashed var(--mpt-bord);border-radius:10px}
.mr .rg-classe td,.mr .rg-classe th{text-align:left!important;text-transform:none!important;letter-spacing:0!important;font-size:13px!important;color:var(--mpt-texte)!important;font-weight:500!important;width:auto!important}
.mr .rg-classe th{font-size:11px!important;color:var(--mpt-faible)!important}
.mr .rg-detail td,.mr .rg-detail th{vertical-align:top}
.mr .rg-texte{max-width:320px;white-space:pre-wrap;color:var(--mpt-faible)!important;font-size:12.5px!important}
@media (max-width:760px){.mr .rg-table th:first-child,.mr .rg-table td:first-child{width:auto}.mr .rg-score{margin-left:0}}
"""


def page(*, per: Dict[str, Any], donnees: Dict[str, Any], filtre: str = "", chatteur: str = "",
         proprio: bool = False, css_site: str = "", css_page: str = "", dans_site: bool = False,
         onglets: str = "", aujourdhui: Optional[str] = None) -> str:
    from urllib.parse import urlencode
    aujourdhui = aujourdhui or date.today().isoformat()
    lignes = [lg for lg in donnees["lignes"] if not filtre or lg["marche"] == filtre]
    fiche = [lg for lg in donnees["lignes"] if chatteur and cle_ligne(lg) == chatteur]
    mois = per["genre"] == "mois"

    def url(**change) -> str:
        q = {"periode": per["genre"], "ref": per["debut"].isoformat(), "marche": filtre, "chatteur": chatteur}
        q.update(change)
        if dans_site:
            q["dans_site"] = "1"
        return "/rapport-managers/report?" + urlencode({k: v for k, v in q.items() if v})

    def ref_de(d):
        return d.isoformat() if d else ""

    mot = "mois" if mois else "semaine"
    nav = (f"<a class='btn' href='{_e(url(ref=ref_de(per['avant'])))}' aria-label='{'Mois' if mois else 'Semaine'} d’avant'>‹</a>"
           f"<b style='font-size:14px'>{_e(per['titre'])}</b>"
           + (f"<a class='btn' href='{_e(url(ref=ref_de(per['apres'])))}' aria-label='{'Mois' if mois else 'Semaine'} d’après'>›</a>"
              if per["apres"] else "")
           + ("" if per["courante"] else f"<a class='btn' href='{_e(url(ref=aujourdhui))}'>{'Ce mois-ci' if mois else 'Cette semaine'}</a>"))
    genres = "".join(
        f"<a class='rg-pill{' on' if g == per['genre'] else ''}' href='{_e(url(periode=g, ref=per['debut'].isoformat()))}'>{lib}</a>"
        for g, lib in (("semaine", "Semaine"), ("mois", "Mois")))
    corps: List[str] = []
    if chatteur:
        # La fiche d'un chatteur : sa carte de la periode, puis tout, jour par jour.
        retour = f"<a class='btn' href='{_e(url(chatteur=''))}'>‹ Tout le monde</a>"
        if not fiche:
            corps.append(f"<div class='rg-barre'>{retour}</div><div class='rg-vides'>Ce chatteur n’a rien sur cette période.</div>")
        for lg in fiche:
            coul = "#00afe8" if lg["marche"] == "OF" else "#2a8cf4"
            corps.append(f"<div class='rg-barre'>{retour}<span class='rg-groupe' style='margin:0'><span style='color:{coul}'>"
                         f"{'OnlyFans' if lg['marche'] == 'OF' else 'MYM'}</span><span>· {lg['shift'].replace('-', 'h – ')}h</span></span></div>")
            corps.append(_carte(lg, per, aujourdhui, proprio))
            corps.append(_detail(lg, per))
        barres = f"<div class='rg-barre'>{nav}</div><div class='rg-barre'>{genres}</div>"
    else:
        pills = "".join(
            f"<a class='rg-pill{' on' if f == filtre else ''}{' ' + f.lower() if f else ''}' href='{_e(url(marche=f))}'>{lib}</a>"
            for f, lib in (("", "Tous"), ("OF", "OnlyFans"), ("MYM", "MYM")))
        barres = (f"<div class='rg-barre'>{nav}</div><div class='rg-barre'>{genres}"
                  f"<span style='width:10px'></span>{pills}</div>")
        if any(lg["jours"] for lg in lignes):
            corps.append(_classement(lignes, proprio, per["titre"], lambda lg: url(chatteur=cle_ligne(lg))))
        par_groupe: Dict[tuple, List[Dict[str, Any]]] = {}
        for lg in lignes:
            par_groupe.setdefault((lg["marche"], lg["shift"]), []).append(lg)
        for (m, sh), lgs in par_groupe.items():
            coul = "#00afe8" if m == "OF" else "#2a8cf4"
            corps.append(f"<div class='rg-groupe'><span style='color:{coul}'>{'OnlyFans' if m == 'OF' else 'MYM'}</span>"
                         f"<span>· {sh.replace('-', 'h – ')}h</span></div>")
            corps += [_carte(lg, per, aujourdhui, proprio, url(chatteur=cle_ligne(lg))) for lg in lgs if lg["jours"]]
            # Au planning mais rien de rempli : une ligne, pas un tableau vide par personne.
            vides = [lg["nom"] for lg in lgs if not lg["jours"]]
            if vides:
                corps.append(f"<p class='rg-vides'>Rien de rempli ce{'' if mois else 'tte'} {mot} : {_e(', '.join(vides))}</p>")
        if not lignes:
            corps.append(f"<div class='mypuls-section'><p class='faible' style='margin:0'>Aucun chatteur au planning ni dans les rapports sur cette période.</p></div>")
    if donnees.get("illisibles"):
        corps.append(f"<p class='faible'>{donnees['illisibles']} rapport(s) de shift illisible(s) sur la période : pas comptés.</p>")
    legende = ("<p class='sous'>Tout vient des bilans de shift remplis par les managers · ✅ présent · ⏱️ retard justifié · ⏰ retard non justifié · 📝 absence justifiée · ❌ absence non justifiée · "
               "😴 repos · 🔌 panne de courant · 🖥️ partage complet · ◐ partiel · 🚫 aucun · grisé = pointage automatique"
               + (" · <b>≈ % essai</b> : grille du 27/12, pas appliquée à la paie, visible par toi seul" if proprio else "")
               + "</p>")
    titre = (f"Fiche de {fiche[0]['nom']}" if fiche else "Report global des chatteurs")
    return ("<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<meta name='robots' content='noindex'><title>{_e(titre)}</title>"
            f"<style>{css_site}</style><style>{css_page}</style><style>{_CSS}</style>"
            + ("<style>html,body{background:transparent!important;padding:0!important;margin:0!important}.mr{max-width:none!important;margin:0!important;padding:0 4px!important}</style>" if dans_site else "")
            + "</head><body><div class='mr mp-revenue-section'>"
            + onglets
            + "<div class='mr-titre'><div>" + ("" if dans_site and not fiche else f"<h1>📈 {_e(titre)}</h1>")
            + legende + "</div></div>"
            + barres + "".join(corps) + "</div></body></html>")
