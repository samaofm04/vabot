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

COMBIEN DE POSTS (propriétaire, 27/12)
    « Pour l'instant c'est un seul post minimum. Bientôt […] 3, 4 posts par
    jour. » Le minimum par compte et par jour se règle sur la page (admins) :
    data/suivi_posting.json, clé posts_min, 1 par défaut. Un compte n'est
    « posté » un jour que s'il atteint ce minimum ; à 1, c'est exactement le
    « a publié » de jb_objectifs. Le nombre vient de reel_days (reels par jour
    de publication, ~12 visibles par relevé, l'historique fusionné garde
    30 jours). La page donne aussi la moyenne sur 7, 14 ou 30 jours : posts
    par jour de la fiche, et posts par compte qui tourne et par jour.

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
REGLAGES_DEFAUT = {"objectif": 30, "vert": 0.80, "orange": 0.50, "posts_min": 1}
POSTS_MIN_MAX = 10
PERIODES = (7, 14, 30)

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
        try:
            if 1 <= int(lu.get("posts_min") or 0) <= POSTS_MIN_MAX:
                r["posts_min"] = int(lu["posts_min"])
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


def regler_posts_min(valeur) -> int:
    """Enregistre le minimum de posts par compte et par jour (1 à
    POSTS_MIN_MAX). Les autres clés du fichier sont gardées telles quelles."""
    v = int(valeur)
    if not 1 <= v <= POSTS_MIN_MAX:
        raise ValueError(f"minimum hors de 1..{POSTS_MIN_MAX} : {v}")
    try:
        lu = safe_json.load(REGLAGES_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        lu = {}
    lu = dict(lu) if isinstance(lu, dict) else {}
    lu["posts_min"] = v
    if not safe_json.write(REGLAGES_FILE, lu):
        raise OSError("réglage non écrit")
    return v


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

def nb_posts(s: dict, jour_iso: str) -> int:
    """Posts publiés ce jour-là d'après le relevé. reel_days compte les
    reels ; post_days (des vues) dit seulement « au moins un »."""
    try:
        n = int((s.get("reel_days") or {}).get(jour_iso) or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        try:
            n = 1 if int((s.get("post_days") or {}).get(jour_iso) or 0) > 0 else 0
        except (TypeError, ValueError):
            n = 0
    return n


def jour_compte(compte: dict, stats: dict, jour: _dt.date, maintenant: float,
                silence: int, warmup: int, posts_min: int = 1) -> str:
    """L'état d'UN compte pour UN jour de Paris.

    Tourne et compte : « ok » (a posté), « warmup » (compté posté), « non »
    (tourne, n'a pas posté — ou moins que `posts_min` —, jour relevé), « attente » (jour pas encore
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
    s = (stats or {}).get(e["handle"]) or {}
    if e["publie_aujourdhui"] and (posts_min <= 1
                                   or nb_posts(s, jour.isoformat()) >= posts_min):
        return "ok"
    if e["warmup"]:
        return "warmup"
    douteux = (not s) or bool(s.get("error") or s.get("stale") or s.get("a_verifier"))
    # La fenêtre de silence (48 h) en jours de publication : ce jour et la
    # veille. Les jours d'avant ne disent pas « il tourne ».
    tourne = bool(e["publie_aujourdhui"])          # a posté, sous le minimum
    for i in range(1, max(1, -(-silence // 86400))):
        veille = (jour - _dt.timedelta(days=i)).isoformat()
        if tourne or _ob.etat_compte(compte, stats, t, veille, silence, warmup)["publie_aujourdhui"]:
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


def _moyenne(periode: List[_dt.date], posts: Dict[_dt.date, int],
             par_jour: Dict[_dt.date, List[str]]) -> dict:
    """Moyenne sur des jours finis : posts par jour de la fiche, et posts par
    compte qui tournait et par jour. Un compte non relevé, banni, qui dort ou
    pas encore ajouté ce jour-là n'entre pas au dénominateur."""
    total = sum(posts[d] for d in periode)
    comptes_jours = sum(1 for d in periode for e in par_jour[d]
                        if e in ("ok", "warmup", "non"))
    return {"jour": round(total / len(periode), 1) if periode else None,
            "compte": round(total / comptes_jours, 2) if comptes_jours else None,
            "total": total, "comptes_jours": comptes_jours}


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
    passe = [hier - _dt.timedelta(days=i) for i in range(max(PERIODES))]
    jours = sorted({d for s in semaines for d in s} | set(passe))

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
            posts = {d: 0 for d in passe}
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
                    etat = jour_compte(a, stats, d, maintenant, silence,
                                       warmup, reg["posts_min"])
                    par_jour[d].append(etat)
                    # mêmes jours au numérateur qu'au dénominateur de la
                    # moyenne : un banni ou un compte qui dort n'y entre pas
                    if d in posts and etat in ("ok", "warmup", "non"):
                        posts[d] += nb_posts(s, d.isoformat())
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
                "moyennes": {p: _moyenne(passe[:p], posts, par_jour) for p in PERIODES},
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
                    "les autres ne comptent pas. Un compte est posté un jour s'il a publié au moins {m} post(s) ce jour-là. "
                    "Pourcentage = comptes postés ÷ {obj} (ou plus si le VA a plus de {obj} "
                    "comptes qui tournent). Note = pourcentage × 20. Un compte en warm-up compte comme posté. "
                    "Un seul relevé par jour, vers 5 h : un jour n'est jugé que le lendemain matin."),
        "raison": {"futur": "à venir", "attente": "en attente du relevé",
                   "manquant": "relevé manquant"},
        "nr": "non relevé(s)", "gris": "en attente ou relevé manquant",
        "rien": "Aucune fiche VA sur les models du POLE IG FR.",
        "moy_sur": "Moyenne sur", "j": "{p} j",
        "posts_jour": "Posts / jour", "posts_compte": "Posts / compte / jour",
        "moy_bulle": "{t} posts en {p} jours · {cj} journées de comptes qui tournent",
        "minimum": "Posté = au moins {m} post(s) par compte et par jour",
        "min_label": "Posts minimum par compte et par jour",
        "enregistrer": "Enregistrer",
        "enregistre": "Réglage enregistré : {m} post(s) minimum par compte et par jour.",
        "refuse": "Réglage refusé : {m}",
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
                    "the others do not count. An account is posted on a day if it published at least {m} post(s) that day. "
                    "Percentage = accounts posted ÷ {obj} (or more if the VA has more than "
                    "{obj} running accounts). Score = percentage × 20. An account in warm-up counts as posted. "
                    "Only one scan a day, around 5 am: a day is only judged the next morning."),
        "raison": {"futur": "upcoming", "attente": "waiting for the scan",
                   "manquant": "missing scan"},
        "nr": "not scanned", "gris": "waiting or missing scan",
        "rien": "No VA on the POLE IG FR models.",
        "moy_sur": "Average over", "j": "{p} d",
        "posts_jour": "Posts / day", "posts_compte": "Posts / account / day",
        "moy_bulle": "{t} posts in {p} days · {cj} running account-days",
        "minimum": "Posted = at least {m} post(s) per account and per day",
        "min_label": "Minimum posts per account and per day",
        "enregistrer": "Save",
        "enregistre": "Setting saved: {m} post(s) minimum per account and per day.",
        "refuse": "Setting refused: {m}",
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
.outils{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.outils .sem{margin-bottom:0}
.outils .lab{font-size:12px;opacity:.6}
.pm7,.pm14,.pm30{display:none}
body.p7 .pm7,body.p14 .pm14,body.p30 .pm30{display:inline}
body.p7 .per .b7,body.p14 .per .b14,body.p30 .per .b30{background:#232326;opacity:1}
th.sep,td.sep{border-left:1px solid #232326}
form.regle{display:flex;gap:8px;align-items:center;font-size:12px;margin-left:auto}
form.regle select,form.regle button{background:#141416;color:inherit;border:1px solid #2a2a2e;border-radius:7px;padding:4px 8px;font:inherit;font-size:12px}
form.regle button{cursor:pointer;font-weight:700}
.msg{background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.3);border-radius:9px;padding:7px 12px;font-size:13px;margin-bottom:12px;display:inline-block}
.msg.ko{background:rgba(239,68,68,.12);border-color:rgba(239,68,68,.3)}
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
              langue: str = "fr", maintenant: Optional[float] = None,
              peut_regler: bool = False, message: str = "",
              message_ko: bool = False) -> str:
    """La page entière, rendue côté serveur. Les boutons ne font que
    basculer des classes (semaine, période) : rien n'est recalculé côté
    client. `peut_regler` : le choix du minimum de posts (admins)."""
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
        mj = mc = ""
        for p in PERIODES:
            m = f["moyennes"][p]
            bulle = _e(t["moy_bulle"].format(t=m["total"], p=p, cj=m["comptes_jours"]))
            mj += (f"<span class='pm{p}' title='{bulle}'>"
                   + ("<span class='nul'>—</span>" if m["jour"] is None else f"{m['jour']:g}") + "</span>")
            mc += (f"<span class='pm{p}' title='{bulle}'>"
                   + ("<span class='nul'>—</span>" if m["compte"] is None else
                      f"<span class='{'ok' if m['compte'] >= reg['posts_min'] else 'bas'}'>{m['compte']:g}</span>")
                   + "</span>")
        lignes.append(
            f"<tr><td><b>{_e(f['va'])}</b></td><td>{_e(f['identite'].capitalize())}</td>"
            f"<td class='r'><span class='{'ok' if n >= obj else 'bas'}'>{n}</span>"
            f"<span class='sur'>/{obj}</span>{bannis}</td>"
            f"<td class='r' title='{_e(_infobulle(h, d['hier'], t))}'><span class='{cl_h}'>{h['k']}</span>"
            f"<span class='sur'>/{h['den']}</span></td>{pts}<td class='r'>{notes}</td>"
            f"<td class='r sep'>{mj}</td><td class='r'>{mc}</td></tr>")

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
        f"<th class='r sep'>{t['posts_jour']}</th><th class='r'>{t['posts_compte']}</th>"
        "</tr></thead><tbody>" + "".join(lignes) + "</tbody></table></div>"
    ) if lignes else f"<p class='sous'>{_e(t['rien'])}</p>"

    return (
        f"<!doctype html><html lang='{_e(langue)}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='robots' content='noindex'><meta name='color-scheme' content='dark'>"
        f"<title>{_e(t['titre'])} · {_e(t['sous'])}</title><style>{_CSS}</style></head><body class='p{PERIODES[0]}'>"
        f"<div class='haut'><h1>{_e(t['titre'])}</h1><span class='tag'>{_e(t['sous'])}</span>"
        f"<a class='retour' href='/'>{_e(t['retour'])}</a></div>"
        f"<p class='sous'>{_e(t['obj'].format(obj=obj))}</p>"
        f"<div class='resume'><span>{_e(resume)}</span><span>{_e(releve)}</span>"
        + (f"<span>{_e(t['vides'].format(n=d['vides']))}</span>" if d["vides"] else "")
        + "</div>"
        + (f"<div class='msg{' ko' if message_ko else ''}'>{_e(message)}</div>" if message else "")
        + "<div class='outils'><div class='sem'>"
        f"<button type='button' class='b0' onclick=\"document.body.classList.remove('prec')\">{_e(t['cette'])}</button>"
        f"<button type='button' class='b1' onclick=\"document.body.classList.add('prec')\">{_e(t['derniere'])}</button>"
        f"</div><span class='lab'>{_e(t['moy_sur'])}</span><div class='sem per'>"
        + "".join(f"<button type='button' class='b{p}' onclick=\"document.body.classList.remove("
                  + ",".join(f"'p{q}'" for q in PERIODES) + f");document.body.classList.add('p{p}')\">"
                  f"{_e(t['j'].format(p=p))}</button>" for p in PERIODES)
        + f"</div><span class='lab'>{_e(t['minimum'].format(m=reg['posts_min']))}</span>"
        + (f"<form class='regle' method='post' action='/suivi-posting/reglage'>"
           f"<label for='pm'>{_e(t['min_label'])}</label><select id='pm' name='posts_min'>"
           + "".join(f"<option value='{i}'{' selected' if i == reg['posts_min'] else ''}>{i}</option>"
                     for i in range(1, POSTS_MIN_MAX + 1))
           + f"</select><button>{_e(t['enregistrer'])}</button></form>" if peut_regler else "")
        + "</div>" + corps +
        "<div class='legende'>"
        f"<span class='pt vert'></span>≥ {v} %<span class='pt orange'></span>≥ {o} %"
        f"<span class='pt rouge'></span>&lt; {o} %<span class='pt gris'></span>{_e(t['gris'])}"
        f"<br>{_e(t['legende'].format(obj=obj, w=d['warmup'], m=reg['posts_min']))}</div>"
        "</body></html>"
    )
