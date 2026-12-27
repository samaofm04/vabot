# -*- coding: utf-8 -*-
"""POLE IG FR · Posting tracking : une page à part, /suivi-posting.

POURQUOI (propriétaire, 27/12/2026, à l'oral)
    « Le but, c'est que chaque VA gère et poste tous les jours sur minimum
    30 comptes. » Puis : « ne touche pas Activité, Accounts by identity […]
    fais-moi une page complètement toute seule […] quand je clique, je vois
    les différents VA et c'est tout. » D'où une page autonome, en lecture
    seule, qui ne décore aucune autre page du site.

L'UNITÉ : LA FICHE (VA × model)
    « Le mec s'engage pour chaque modèle. C'est comme si c'était un VA
    différent. » Un VA sur deux models a deux lignes, deux objectifs de
    trente, deux notes — comme dans la colonne de gauche de la page des VA.

SEULS COMPTENT LES COMPTES QUI TOURNENT (propriétaire, 27/12)
    « Les comptes qui tournent, c'est 2 jours. Si après 2 jours il ne poste
    pas, c'est que le compte il tourne pas […] les autres, on les compte
    pas. » C'est la règle « actif » de jb_objectifs : un post dans les 48 h
    (jb_activity.silence_sec) ou un compte en warm-up. Le « n / 30 » du
    jour est ce `actif` tel quel. Pour un jour passé, la date du DERNIER post
    ne dit plus rien (elle est souvent postérieure) : on prend la même
    fenêtre sur les jours de publication — a posté ce jour-là ou la veille,
    ou était en warm-up. Les autres sont montrés à part, en gris, sans
    entrer ni dans le n ni dans le pourcentage.

LA RÈGLE D'UN JOUR, par fiche (validée le 27/12)
    pourcentage = comptes postés ÷ max(30, comptes qui tournent) — « 67 % » pour un
    VA qui poste sur ses vingt comptes ; note = pourcentage × 20 ;
    vert ≥ 80 %, orange ≥ 50 %, rouge en dessous ; la note de la semaine est
    la moyenne des jours jugés. Objectif et seuils : data/suivi_posting.json
    (REGLAGES_DEFAUT sinon).

UNE SEULE SOURCE
    « A posté tel jour », « en warm-up » et « banni » sont ceux de
    jb_objectifs.etat_compte, appelé pour le jour voulu : la même lecture de
    reel_days / post_days (jour de PUBLICATION, heure de Paris) que celle qui
    décide déjà le report de minuit, et le même warm-up (_regles(), trois
    jours en production) — un compte en warm-up compte comme posté. Ce
    module n'ajoute qu'une question : ce jour-là a-t-il été relevé ?

CE QU'ON NE SAIT PAS, ET QU'ON DIT
    Le relevé Instagram passe une fois par jour, vers 5 h (PASSAGES_PAR_JOUR,
    patch du VPS : quota HikerAPI). Le jour en cours n'est donc jamais jugé :
    pastille grise « en attente du relevé ». Un compte dont le relevé a raté
    n'est pas un oubli : il est « non relevé », et une fiche dont la moitié
    des comptes l'est reste grise ce jour-là — jamais rouge.

Hors périmètre (27/12) : pénalités, Discord, l'objectif de vingt de
jb_objectifs (report, paie) et la paie. Rien ici n'écrit quoi que ce soit.
"""
from __future__ import annotations

import datetime as _dt
import html as _html
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import jb_objectifs as _ob
import safe_json

REGLAGES_FILE = Path("data") / "suivi_posting.json"
REGLAGES_DEFAUT = {"objectif": 30, "vert": 0.80, "orange": 0.50}

try:
    from zoneinfo import ZoneInfo
    _PARIS = ZoneInfo("Europe/Paris")
except Exception:                                   # noqa: BLE001
    _PARIS = None

# Seuls champs du relevé qui servent ici. Le fichier fait ~18 Mo : on le
# relit quand il change, pas à chaque affichage, et on n'en garde que ça.
_CHAMPS = ("reel_days", "post_days", "last_post_at", "last_reel_at",
           "scraped_at", "banned", "error", "stale", "a_verifier")
_MEMO: Dict[str, object] = {"sig": None, "stats": {}}
_VERROU = threading.Lock()


def reglages() -> dict:
    """Objectif et seuils. Une valeur absente ou absurde reprend son défaut."""
    r = dict(REGLAGES_DEFAUT)
    try:
        lu = safe_json.load(REGLAGES_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        lu = {}
    if isinstance(lu, dict):
        try:
            if int(lu.get("objectif") or 0) > 0:
                r["objectif"] = int(lu["objectif"])
        except (TypeError, ValueError):
            pass
        for k in ("vert", "orange"):
            try:
                v = float(lu.get(k))
                if 0 < v <= 1:
                    r[k] = v
            except (TypeError, ValueError):
                pass
    if r["orange"] > r["vert"]:
        r["orange"] = r["vert"]
    return r


def _date(ts: float) -> _dt.date:
    return _dt.datetime.fromtimestamp(ts, _PARIS).date()


def _debut(d: _dt.date) -> float:
    return _dt.datetime(d.year, d.month, d.day, tzinfo=_PARIS).timestamp()


def stats_reduites(chemin) -> dict:
    """Le relevé Instagram réduit aux champs utiles, relu seulement s'il a
    changé (inode, date, taille). Absent ou illisible : {} — la page dit
    alors « non relevé » partout, elle n'invente rien."""
    try:
        st = os.stat(chemin)
        sig = (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    with _VERROU:
        if _MEMO["sig"] == sig:
            return _MEMO["stats"]                   # type: ignore[return-value]
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except Exception as e:                          # noqa: BLE001
        print(f"[suivi-posting] relevé illisible : {e}", flush=True)
        return _MEMO["stats"] if _MEMO["sig"] else {}   # type: ignore[return-value]
    reduit = {}
    for h, v in (brut or {}).items():
        if isinstance(v, dict):
            reduit[str(h).lower()] = {k: v[k] for k in _CHAMPS if k in v}
    with _VERROU:
        _MEMO["sig"], _MEMO["stats"] = sig, reduit
    return reduit


# --- Un compte, un jour ------------------------------------------------------

def jour_compte(compte: dict, stats: dict, jour: _dt.date, maintenant: float,
                silence: int, warmup: int) -> str:
    """L'état d'UN compte pour UN jour de Paris.

    Tourne et compte : « ok » (a posté), « warmup » (compté posté), « non »
    (tourne, n'a pas posté, jour relevé), « attente » (jour pas encore
    relevé). Hors du compte : « dort » (ne tourne pas : rien dans la
    fenêtre de silence), « absent » (pas encore sur le site), « banni ».
    Entre les deux : « ? » (relevé raté : on ne sait pas).
    """
    fin = _debut(jour + _dt.timedelta(days=1))
    try:
        cree = float(compte.get("created_at") or 0)
    except (TypeError, ValueError):
        cree = 0.0
    if cree and cree >= fin:
        return "absent"
    # jb_objectifs juge « maintenant » : pour un jour passé, maintenant est
    # la dernière seconde de ce jour (le warm-up se lit à cet instant-là).
    t = min(maintenant, fin - 1)
    e = _ob.etat_compte(compte, stats, t, jour.isoformat(), silence, warmup)
    if e["banni"]:
        return "banni"
    if e["publie_aujourdhui"]:
        return "ok"
    if e["warmup"]:
        return "warmup"
    s = (stats or {}).get(e["handle"]) or {}
    douteux = (not s) or bool(s.get("error") or s.get("stale") or s.get("a_verifier"))
    # La fenêtre de silence (48 h) en jours de publication : ce jour et la
    # veille. Les jours d'avant ne disent pas « il tourne ».
    tourne = False
    for i in range(1, max(1, -(-silence // 86400))):
        veille = (jour - _dt.timedelta(days=i)).isoformat()
        if _ob.etat_compte(compte, stats, t, veille, silence, warmup)["publie_aujourdhui"]:
            tourne = True
            break
    if fin > maintenant:
        return "attente" if tourne else ("?" if douteux else "dort")
    if douteux:
        return "?"
    try:
        releve = float(s.get("scraped_at") or 0)
    except (TypeError, ValueError):
        releve = 0.0
    if releve < fin:
        return "?"
    return "non" if tourne else "dort"


def bilan_jour(etats: List[str], jour: _dt.date, aujourdhui: _dt.date,
               reg: dict) -> dict:
    """Une fiche, un jour : pastille, chiffres, note.

    n = comptes qui tournent ; ceux qui dorment, bannis ou pas encore
    ajoutés n'entrent pas dans le compte. Un relevé raté (« ? ») rend le
    jour gris s'il pèse la moitié des comptes regardés : on ne juge pas à
    l'aveugle.
    """
    tournent = [e for e in etats if e in ("ok", "warmup", "non", "attente")]
    k = sum(1 for e in tournent if e in ("ok", "warmup"))
    inc = etats.count("?")
    n = len(tournent)
    den = max(reg["objectif"], n)
    out = {"k": k, "n": n, "den": den, "inc": inc, "dort": etats.count("dort"),
           "pct": None, "note": None, "couleur": "gris", "raison": ""}
    if jour > aujourdhui:
        out["couleur"], out["raison"] = "futur", "futur"
    elif jour == aujourdhui or "attente" in etats:
        out["raison"] = "attente"
    # La moitié de TOUT ce qu'on regarde, dormants compris : sinon une fiche
    # à zéro compte qui tourne virait au gris sur un seul relevé raté.
    elif inc and inc * 2 >= n + inc + out["dort"]:
        out["raison"] = "manquant"
    else:
        pct = k / den
        out["pct"] = pct
        out["note"] = round(min(20.0, pct * 20.0), 1)
        out["couleur"] = ("vert" if pct >= reg["vert"] else
                          "orange" if pct >= reg["orange"] else "rouge")
    return out


def note_semaine(jours: List[dict]) -> Optional[float]:
    """Moyenne des notes des jours jugés ; un jour gris ne compte pas."""
    notes = [j["note"] for j in jours if j.get("note") is not None]
    return round(sum(notes) / len(notes), 1) if notes else None


def _semaines(aujourdhui: _dt.date) -> List[List[_dt.date]]:
    """Cette semaine puis la précédente, du lundi au dimanche."""
    lundi = aujourdhui - _dt.timedelta(days=aujourdhui.weekday())
    return [[lundi + _dt.timedelta(days=i) for i in range(7)],
            [lundi - _dt.timedelta(days=7 - i) for i in range(7)]]


def fiches(all_accounts: dict, stats: dict, est_fr: Callable[[str], bool],
           maintenant: Optional[float] = None) -> dict:
    """Tout le suivi, calculé une fois.

    Les VA d'une model se lisent comme sur la page des VA : ceux de la liste
    `vas` puis ceux que portent les comptes. Une fiche sans compte est
    masquée là-bas (« Fiches vides masquées ») : elle ne vient pas ici non
    plus ; on compte celles qu'on écarte au lieu de les taire.
    """
    maintenant = time.time() if maintenant is None else maintenant
    reg = reglages()
    silence, warmup = _ob._regles()
    aujourdhui = _date(maintenant)
    hier = aujourdhui - _dt.timedelta(days=1)
    semaines = _semaines(aujourdhui)
    jours = sorted({hier} | {d for s in semaines for d in s})

    out, vides, dernier_releve = [], 0, 0.0
    for ident, entree in (all_accounts or {}).items():
        il = str(ident or "").lower()
        if not il or not est_fr(il):
            continue
        if isinstance(entree, list):
            accts, vas = entree, []
        else:
            accts = (entree or {}).get("accounts") or []
            vas = list((entree or {}).get("vas") or [])
        accts = [a for a in accts if isinstance(a, dict)]
        noms, vus = [], set()
        for v in vas + [{"name": a.get("va")} for a in accts]:
            nm = str((v.get("name") if isinstance(v, dict) else v) or "").strip()
            if nm and nm.lower() not in vus:
                noms.append(nm)
                vus.add(nm.lower())
        for nm in noms:
            siens = [a for a in accts
                     if str(a.get("va") or "").strip().lower() == nm.lower()]
            if not siens:
                vides += 1
                continue
            par_jour = {d: [] for d in jours}
            n_actifs = n_dort = 0
            for a in siens:
                e = _ob.etat_compte(a, stats, maintenant, aujourdhui.isoformat(),
                                    silence, warmup)
                if e["actif"]:
                    n_actifs += 1
                elif not e["banni"] and not e["non_mesure"]:
                    n_dort += 1
                s = (stats or {}).get(_ob._handle(a.get("username"))) or {}
                try:
                    dernier_releve = max(dernier_releve, float(s.get("scraped_at") or 0))
                except (TypeError, ValueError):
                    pass
                for d in jours:
                    par_jour[d].append(jour_compte(a, stats, d, maintenant, silence, warmup))
            bj = {d: bilan_jour(par_jour[d], d, aujourdhui, reg) for d in jours}
            out.append({
                "identite": il,
                "va": nm,
                "n": n_actifs,
                "dort": n_dort,
                "bannis": par_jour[aujourdhui].count("banni"),
                "hier": bj[hier],
                "semaines": [[bj[d] for d in s] for s in semaines],
                "notes": [note_semaine([bj[d] for d in s]) for s in semaines],
            })
    out.sort(key=lambda f: (f["va"].lower(), f["identite"]))
    return {"reglages": reg, "warmup": warmup, "aujourdhui": aujourdhui,
            "hier": hier, "semaines": semaines, "fiches": out,
            "vides": vides, "dernier_releve": dernier_releve}


# --- La page ----------------------------------------------------------------
# Les textes sont choisis au rendu selon la langue, comme _TW_VIDE_TEXTES dans
# web_upload : les mettre dans i18n_en traduirait « Sam », « Mar »… sur tout
# le site, prénoms compris.

_TEXTES = {
    "fr": {
        "titre": "Posting tracking", "sous": "POLE IG FR",
        "obj": "{obj} comptes qui tournent, postés chaque jour, par VA et par model",
        "retour": "← Retour au site",
        "cette": "Cette semaine", "derniere": "Semaine dernière",
        "va": "VA", "model": "Model", "comptes": "Comptes qui tournent", "hier": "Hier",
        "note": "Note semaine",
        "jours": ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"),
        "resume": "Hier ({j}) : {k} comptes postés sur {n} qui tournent · {ok} fiches sur {f} à {v} % ou plus",
        "dort": "ne tournent pas (rien depuis 2 jours), hors du compte",
        "releve": "Dernier relevé Instagram : {q} (heure de Paris)",
        "aucun_releve": "Aucun relevé Instagram lisible",
        "vides": "{n} VA sans compte ne sont pas montrés",
        "bannis": "comptes bannis, hors du compte",
        "legende": ("Un compte tourne s'il a posté dans les 2 derniers jours ou s'il est en warm-up ({w} premiers jours) ; "
                    "les autres ne comptent pas. Pourcentage = comptes postés ÷ {obj} (ou plus si le VA a plus de {obj} "
                    "comptes qui tournent). Note = pourcentage × 20. Un compte en warm-up compte comme posté. "
                    "Un seul relevé par jour, vers 5 h : un jour n'est jugé que le lendemain matin."),
        "raison": {"futur": "à venir", "attente": "en attente du relevé",
                   "manquant": "relevé manquant"},
        "nr": "non relevé(s)", "gris": "en attente ou relevé manquant",
        "rien": "Aucune fiche VA sur les models du POLE IG FR.",
    },
    "en": {
        "titre": "Posting tracking", "sous": "POLE IG FR",
        "obj": "{obj} running accounts, posted every day, per VA and per model",
        "retour": "← Back to the site",
        "cette": "This week", "derniere": "Last week",
        "va": "VA", "model": "Model", "comptes": "Running accounts", "hier": "Yesterday",
        "note": "Week score",
        "jours": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "resume": "Yesterday ({j}): {k} accounts posted out of {n} running · {ok} of {f} VA at {v} % or more",
        "dort": "not running (nothing for 2 days), not counted",
        "releve": "Last Instagram scan: {q} (Paris time)",
        "aucun_releve": "No readable Instagram scan",
        "vides": "{n} VA without accounts are not shown",
        "bannis": "banned accounts, not counted",
        "legende": ("An account is running if it posted in the last 2 days or is in warm-up (first {w} days); "
                    "the others do not count. Percentage = accounts posted ÷ {obj} (or more if the VA has more than "
                    "{obj} running accounts). Score = percentage × 20. An account in warm-up counts as posted. "
                    "Only one scan a day, around 5 am: a day is only judged the next morning."),
        "raison": {"futur": "upcoming", "attente": "waiting for the scan",
                   "manquant": "missing scan"},
        "nr": "not scanned", "gris": "waiting or missing scan",
        "rien": "No VA on the POLE IG FR models.",
    },
}

_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0b0b0c;color:#eee;font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif;padding:22px 26px 40px}
a{color:#93c5fd;text-decoration:none}
.haut{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:4px}
h1{font-size:22px;margin:0}
.tag{font-size:11px;font-weight:800;letter-spacing:.04em;padding:3px 9px;border-radius:999px;background:rgba(59,130,246,.16);color:#93c5fd}
.retour{margin-left:auto;font-size:13px;opacity:.8}
.sous{opacity:.6;font-size:13px;margin:2px 0 14px}
.resume{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.resume span{background:#141416;border:1px solid #232326;border-radius:10px;padding:8px 12px;font-size:13px}
.sem{display:inline-flex;gap:2px;border:1px solid #2a2a2e;border-radius:9px;padding:2px;margin-bottom:10px}
.sem button{background:none;border:0;color:inherit;font:inherit;font-size:12px;font-weight:700;padding:5px 12px;border-radius:7px;cursor:pointer;opacity:.6}
body:not(.prec) .sem .b0,body.prec .sem .b1{background:#232326;opacity:1}
.cadre{background:#101012;border:1px solid #1f1f22;border-radius:14px;overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;font-weight:600;opacity:.6;font-size:11px;padding:9px 10px;border-bottom:1px solid #232326;white-space:nowrap;text-transform:uppercase;letter-spacing:.03em}
th small{display:block;font-weight:500;font-size:10px;text-transform:none;letter-spacing:0}
th.auj{color:#60a5fa;opacity:1}
td{padding:9px 10px;border-bottom:1px solid #18181b;white-space:nowrap}
tr:last-child td{border-bottom:0}
tbody tr:hover td{background:#151518}
.r{text-align:right;font-variant-numeric:tabular-nums}
.c{text-align:center}
.sur{opacity:.5}
.dort{opacity:.4;font-size:12px}
.bas{color:#ef4444;font-weight:800}.ok{color:#22c55e;font-weight:800}.moy{color:#f59e0b;font-weight:800}.nul{opacity:.4}
.pt{display:inline-block;width:13px;height:13px;border-radius:50%;vertical-align:middle;cursor:help}
.pt.vert{background:#22c55e}.pt.orange{background:#f59e0b}.pt.rouge{background:#ef4444}
.pt.gris{border:2px solid rgba(160,160,170,.5)}
.pt.futur{border:1px dashed rgba(160,160,170,.25)}
.s1{display:none}
body.prec .s0{display:none}
body.prec td.s1,body.prec th.s1{display:table-cell}
body.prec span.s1{display:inline}
.legende{margin-top:12px;font-size:12px;opacity:.65;line-height:1.6}
.legende .pt{margin:0 3px 0 8px}
"""

_CL = {"vert": "ok", "orange": "moy", "rouge": "bas"}


def _e(x) -> str:
    return _html.escape(str(x if x is not None else ""), quote=True)


def _infobulle(b: dict, d: _dt.date, t: dict) -> str:
    j = d.strftime("%d/%m")
    if b["pct"] is None:
        return f"{j} · {t['raison'].get(b['raison'], '')}"
    s = f"{j} · {b['k']}/{b['den']} · {round(b['pct'] * 100)} % · {b['note']:g}/20"
    if b["inc"]:
        s += f" · {b['inc']} {t['nr']}"
    return s


def _note(note: Optional[float], reg: dict) -> str:
    if note is None:
        return "<span class='nul'>—</span>"
    cl = _CL["vert" if note >= reg["vert"] * 20 else
             "orange" if note >= reg["orange"] * 20 else "rouge"]
    return f"<span class='{cl}'>{note:g}</span><span class='sur'>/20</span>"


def page_html(all_accounts: dict, stats: dict, est_fr: Callable[[str], bool],
              langue: str = "fr", maintenant: Optional[float] = None) -> str:
    """La page entière, rendue côté serveur. Le seul script bascule
    « cette semaine / semaine dernière » : rien n'est recalculé côté client."""
    t = _TEXTES.get(langue, _TEXTES["fr"])
    d = fiches(all_accounts, stats, est_fr, maintenant)
    reg, obj, auj = d["reglages"], d["reglages"]["objectif"], d["aujourdhui"]

    tete = ""
    for i, sem in enumerate(d["semaines"]):
        for j in sem:
            cl = f"c s{i}" + (" auj" if j == auj else "")
            tete += f"<th class='{cl}'>{t['jours'][j.weekday()]}<small>{j.strftime('%d/%m')}</small></th>"

    lignes = []
    for f in d["fiches"]:
        n, h = f["n"], f["hier"]
        bannis = (f" <span class='sur' title='{_e(t['bannis'])}'>+{f['bannis']}🚫</span>"
                  if f["bannis"] else "")
        if f["dort"]:
            bannis += f" <span class='dort' title='{_e(t['dort'])}'>+{f['dort']} 💤</span>"
        cl_h = _CL.get(h["couleur"], "nul")
        pts = "".join(
            f"<td class='c s{i}'><span class='pt {b['couleur']}' title='{_e(_infobulle(b, j, t))}'></span></td>"
            for i, sem in enumerate(f["semaines"]) for j, b in zip(d["semaines"][i], sem))
        notes = "".join(f"<span class='s{i}'>{_note(nt, reg)}</span>" for i, nt in enumerate(f["notes"]))
        lignes.append(
            f"<tr><td><b>{_e(f['va'])}</b></td><td>{_e(f['identite'].capitalize())}</td>"
            f"<td class='r'><span class='{'ok' if n >= obj else 'bas'}'>{n}</span>"
            f"<span class='sur'>/{obj}</span>{bannis}</td>"
            f"<td class='r' title='{_e(_infobulle(h, d['hier'], t))}'><span class='{cl_h}'>{h['k']}</span>"
            f"<span class='sur'>/{h['den']}</span></td>{pts}<td class='r'>{notes}</td></tr>")

    juges = [f["hier"] for f in d["fiches"] if f["hier"]["pct"] is not None]
    resume = t["resume"].format(
        j=d["hier"].strftime("%d/%m"),
        k=sum(f["hier"]["k"] for f in d["fiches"]),
        n=sum(f["hier"]["n"] for f in d["fiches"]),
        ok=sum(1 for b in juges if b["pct"] >= reg["vert"]),
        f=len(juges), v=round(reg["vert"] * 100))
    if d["dernier_releve"]:
        q = _dt.datetime.fromtimestamp(d["dernier_releve"], _PARIS).strftime("%d/%m %Hh%M")
        releve = t["releve"].format(q=q)
    else:
        releve = t["aucun_releve"]
    v, o = round(reg["vert"] * 100), round(reg["orange"] * 100)

    corps = (
        "<div class='cadre'><table><thead><tr>"
        f"<th>{t['va']}</th><th>{t['model']}</th><th class='r'>{t['comptes']}</th>"
        f"<th class='r'>{t['hier']}</th>{tete}<th class='r'>{t['note']}</th>"
        "</tr></thead><tbody>" + "".join(lignes) + "</tbody></table></div>"
    ) if lignes else f"<p class='sous'>{_e(t['rien'])}</p>"

    return (
        f"<!doctype html><html lang='{_e(langue)}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='robots' content='noindex'><meta name='color-scheme' content='dark'>"
        f"<title>{_e(t['titre'])} · {_e(t['sous'])}</title><style>{_CSS}</style></head><body>"
        f"<div class='haut'><h1>{_e(t['titre'])}</h1><span class='tag'>{_e(t['sous'])}</span>"
        f"<a class='retour' href='/'>{_e(t['retour'])}</a></div>"
        f"<p class='sous'>{_e(t['obj'].format(obj=obj))}</p>"
        f"<div class='resume'><span>{_e(resume)}</span><span>{_e(releve)}</span>"
        + (f"<span>{_e(t['vides'].format(n=d['vides']))}</span>" if d["vides"] else "")
        + "</div>"
        "<div class='sem'>"
        f"<button type='button' class='b0' onclick=\"document.body.classList.remove('prec')\">{_e(t['cette'])}</button>"
        f"<button type='button' class='b1' onclick=\"document.body.classList.add('prec')\">{_e(t['derniere'])}</button>"
        "</div>" + corps +
        "<div class='legende'>"
        f"<span class='pt vert'></span>≥ {v} %<span class='pt orange'></span>≥ {o} %"
        f"<span class='pt rouge'></span>&lt; {o} %<span class='pt gris'></span>{_e(t['gris'])}"
        f"<br>{_e(t['legende'].format(obj=obj, w=d['warmup']))}</div>"
        "</body></html>"
    )
