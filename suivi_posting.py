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
           "scraped_at", "banned", "error", "stale", "a_verifier",
           # pour le détail d'une ligne, comme sur Virtual Assistants
           "followers", "daily", "weekly", "biweekly", "profile_pic_url")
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
        # le pseudo Discord de chaque VA : sa photo, et ses liens de tracking
        discord = {str(v.get("name") or "").strip().lower():
                   str(v.get("discord_username") or "").strip().lstrip("@")
                   for v in vas if isinstance(v, dict)}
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
            comptes = []
            for a in siens:
                e = _ob.etat_compte(a, stats, maintenant, aujourdhui.isoformat(),
                                    silence, warmup)
                if e["actif"]:
                    n_actifs += 1
                elif not e["banni"] and not e["non_mesure"]:
                    n_dort += 1
                s = (stats or {}).get(_ob._handle(a.get("username"))) or {}
                # le détail de la ligne (au clic) : ce que montre Virtual
                # Assistants, plus ce qui compte ici — tourne ou non, posté hier
                comptes.append({
                    "handle": _ob._handle(a.get("username")),
                    "etat": ("banni" if e["banni"] else "inconnu" if e["non_mesure"]
                             else "warmup" if e.get("warmup") else
                             "tourne" if e["actif"] else "dort"),
                    "hier": jour_compte(a, stats, hier, maintenant, silence,
                                        warmup, reg["posts_min"]),
                    "posts_hier": nb_posts(s, hier.isoformat()),
                    "posts_7": sum(nb_posts(s, d.isoformat()) for d in passe[:7]),
                    "followers": s.get("followers"), "daily": s.get("daily"),
                    "weekly": s.get("weekly"), "biweekly": s.get("biweekly"),
                    "pp": str(s.get("profile_pic_url") or ""),
                    "dernier": str(s.get("last_reel_at") or s.get("last_post_at") or ""),
                    "releve": s.get("scraped_at"),
                    "cree": a.get("created_at"),
                })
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
                "discord": discord.get(nm.lower(), ""),
                "comptes": sorted(comptes, key=lambda c: (
                    ("tourne", "warmup", "dort", "inconnu", "banni").index(c["etat"]),
                    -c["posts_7"], c["handle"])),
                "n": n_actifs,
                "dort": n_dort,
                "bannis": par_jour[aujourdhui].count("banni"),
                "hier": bj[hier],
                "semaines": [[bj[d] for d in s] for s in semaines],
                "notes": [note_semaine([bj[d] for d in s]) for s in semaines],
                "moyennes": {p: _moyenne(passe[:p], posts, par_jour) for p in PERIODES},
            })
    out.sort(key=lambda f: (f["identite"], f["va"].lower()))
    return {"reglages": reg, "warmup": warmup, "aujourdhui": aujourdhui,
            "hier": hier, "semaines": semaines, "fiches": out,
            "vides": vides, "dernier_releve": dernier_releve}


# --- Les subs ----------------------------------------------------------------
# SOURCE (propriétaire, 27/12 : « combien de subs ils ont réalisé cette semaine,
# ou chaque jour »). Chaque VA du POLE IG FR a, par model, un lien JB qui porte
# ses trackings MYM et OF : data/liens_jb_fr.json, rangé par le bot
# (liens_jb_fr.py). MyPuls rend, pour une période, les nouveaux abonnés de
# chaque tracking (mypuls.api_tracking_links, UN appel pour tous les liens) —
# la même lecture que les classements de POLE TWITTER FR. Aucun montant ici.
#
# UN APPEL PAR JOUR AFFICHÉ, gardé dans data/suivi_posting_subs.json : un jour
# relevé deux jours après sa fin est figé (MyPuls rattache des abonnés avec
# retard), les autres se relisent au plus toutes les 15 minutes. Le relevé
# tourne en tâche de fond, une période après l'autre : la page ne l'attend
# jamais, et MyPuls n'est pas mitraillé (il répond 429 si on va trop vite).

LIENS_FILE = Path("data") / "liens_jb_fr.json"
SUBS_FILE = Path("data") / "suivi_posting_subs.json"
SUBS_FRAIS = 15 * 60
SUBS_GARDE_JOURS = 45
_SUBS_VERROU = threading.Lock()
_SUBS_TACHE = {"active": False}


def trackings_par_fiche(chemin=None) -> Dict[tuple, List[str]]:
    """{(pseudo Discord, model): [adresses de tracking]}. Fichier absent ou
    illisible : {} — chaque VA s'affiche alors « pas de lien tracké »."""
    try:
        d = safe_json.load(chemin or LIENS_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        d = {}
    out: Dict[tuple, List[str]] = {}
    for v in ((d.get("liens") or {}) if isinstance(d, dict) else {}).values():
        if not isinstance(v, dict):
            continue
        cle = (str(v.get("pseudo") or "").strip().lower().lstrip("@"),
               str(v.get("model") or "").strip().lower())
        for u in (v.get("trackings") or {}).values():
            u = str(u or "").strip().rstrip("/")
            if u and u not in out.setdefault(cle, []):
                out[cle].append(u)
    return out


def _cle_p(a: _dt.date, b: _dt.date) -> str:
    return f"{a.isoformat()}|{b.isoformat()}"


def periodes_subs(maintenant: float) -> List[tuple]:
    """Les périodes à relever : chaque jour des deux semaines affichées
    (aujourd'hui compris), puis les 7, 14 et 30 derniers jours finis."""
    auj = _date(maintenant)
    hier = auj - _dt.timedelta(days=1)
    jours = [d for s in _semaines(auj) for d in s if d <= auj]
    out = [(d, d) for d in sorted(jours, reverse=True)]
    out += [(hier - _dt.timedelta(days=p - 1), hier) for p in PERIODES]
    return out


def subs_lus(periodes: List[tuple], maintenant: float) -> tuple:
    """({(a, b): {adresse: subs} ou None}, [périodes à relire]). None : jamais
    relevée — la page l'écrit « … », jamais 0."""
    try:
        cache = safe_json.load(SUBS_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        cache = {}
    lus, a_lire = {}, []
    for a, b in periodes:
        e = cache.get(_cle_p(a, b)) if isinstance(cache, dict) else None
        if isinstance(e, dict) and isinstance(e.get("u"), dict):
            lus[(a, b)] = e["u"]
            t = float(e.get("t") or 0)
            fige = t >= _debut(b + _dt.timedelta(days=2))
            if not fige and maintenant - t > SUBS_FRAIS:
                a_lire.append((a, b))
        else:
            lus[(a, b)] = None
            a_lire.append((a, b))
    return lus, a_lire


def relever_subs(a_lire: List[tuple], lire: Callable, adresses: set,
                 pause: float = 2.0) -> bool:
    """Relit ces périodes en tâche de fond. `lire(debut, fin)` rend les lignes
    MyPuls (liste vide ou None : MyPuls muet, l'ancien relevé est gardé).
    Rend False si un relevé tourne déjà."""
    if not a_lire:
        return False
    with _SUBS_VERROU:
        if _SUBS_TACHE["active"]:
            return False
        _SUBS_TACHE["active"] = True

    def tourner():
        try:
            for a, b in a_lire:
                try:
                    lignes = lire(a.isoformat(), b.isoformat())
                except Exception as e:              # noqa: BLE001
                    lignes = None
                    print(f"[suivi-posting] subs {a}..{b} illisibles : {type(e).__name__}: {e}", flush=True)
                if not lignes:
                    print(f"[suivi-posting] MyPuls muet pour {a}..{b} : relevé gardé", flush=True)
                    continue
                garde = {}
                for t in lignes:
                    u = str((t or {}).get("url") or "").strip().rstrip("/")
                    if u in adresses:
                        try:
                            garde[u] = int(t.get("abonnes_periode") or 0)
                        except (TypeError, ValueError):
                            pass
                with _SUBS_VERROU:
                    try:
                        cache = safe_json.load(SUBS_FILE, default={}) or {}
                    except Exception:               # noqa: BLE001
                        cache = {}
                    cache = dict(cache) if isinstance(cache, dict) else {}
                    cache[_cle_p(a, b)] = {"t": time.time(), "u": garde}
                    borne = (_dt.date.today() - _dt.timedelta(days=SUBS_GARDE_JOURS)).isoformat()
                    cache = {k: v for k, v in cache.items() if k.split("|")[-1] >= borne}
                    safe_json.write(SUBS_FILE, cache)
                time.sleep(pause)
        finally:
            with _SUBS_VERROU:
                _SUBS_TACHE["active"] = False

    threading.Thread(target=tourner, daemon=True, name="suivi-posting-subs").start()
    return True


def subs_fiche(adresses: List[str], lus: dict, a: _dt.date, b: _dt.date) -> dict:
    """Subs d'une fiche sur [a, b] : {n, connu, trouves}. connu=False : période
    pas encore relevée. trouves=0 : MyPuls ne connaît aucun de ses trackings."""
    u = lus.get((a, b))
    if u is None:
        return {"n": None, "connu": False, "trouves": 0}
    trouves = [x for x in adresses if x in u]
    return {"n": sum(int(u[x]) for x in trouves), "connu": True, "trouves": len(trouves)}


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
        "vue_comptes": "Comptes", "vue_subs": "Subs",
        "lien": "Lien tracké", "sans_lien": "pas de lien tracké",
        "inconnu_mypuls": "lien inconnu de MyPuls",
        "liens_n": "{n} tracking(s)", "subs_semaine": "Subs semaine",
        "subs_jour": "Subs / jour", "subs_periode": "Subs sur la période",
        "en_cours": "aujourd'hui, en cours", "pas_releve": "pas encore relevé",
        "subs_resume": "Subs hier ({j}) : {n} · cette semaine : {s}",
        "subs_attente": "Subs : relevé MyPuls en cours, rafraîchis dans une minute",
        "subs_source": ("Subs = nouveaux abonnés des trackings MYM et OF du lien JB de chaque VA "
                        "(MyPuls, par jour, heure de Paris). Un VA sans lien tracké n'a pas de chiffre : ce n'est pas 0."),
        "sans_photo": "{n} VA sans photo Discord (initiales)",
        "modele_resume": "{v} VA · {c} comptes qui tournent · hier {k} postés · subs semaine {s}",
        "d_compte": "Compte", "d_abonnes": "abonnés", "d_hier": "posts hier", "d_7": "posts 7 j",
        "d_vues": "vues sem", "d_dernier": "Dernier post", "d_ouvrir": "Voir ses comptes",
        "d_24": "vues 24 h", "d_2s": "vues 2 sem", "d_hier7": "posts hier · 7 j", "d_gain": "gain 24 h", "d_pct": "%",
        "d_tournent": "🎯 {n}/{obj} tournent", "d_warmup": "🌱 {n} en warm-up",
        "d_dort": "💤 {n} ne tournent pas", "d_bannis": "{n} banni(s)", "d_comptes": "{n} compte(s)",
        "b_tourne": "Actif", "b_warmup": "Warm-up", "b_dort": "Délai de publication dépassé",
        "b_inconnu": "Inconnu", "b_banni": "Banni",
        "h_ok": "posté hier", "h_non": "rien hier", "h_warmup": "warm-up hier",
        "h_autre": "hier non jugé", "h_dort": "ne tournait plus hier",
        "h_absent": "pas encore ajouté hier", "il_y_a_h": "il y a {n} h", "il_y_a_j": "il y a {n} j",
        "cree": "créé le {d}",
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
        "vue_comptes": "Accounts", "vue_subs": "Subs",
        "lien": "Tracked link", "sans_lien": "no tracked link",
        "inconnu_mypuls": "link unknown to MyPuls",
        "liens_n": "{n} tracking(s)", "subs_semaine": "Week subs",
        "subs_jour": "Subs / day", "subs_periode": "Subs over the period",
        "en_cours": "today, in progress", "pas_releve": "not read yet",
        "subs_resume": "Subs yesterday ({j}): {n} · this week: {s}",
        "subs_attente": "Subs: MyPuls reading in progress, refresh in a minute",
        "subs_source": ("Subs = new subscribers of the MYM and OF trackings of each VA's JB link "
                        "(MyPuls, per day, Paris time). A VA without a tracked link has no figure: it is not 0."),
        "sans_photo": "{n} VA without a Discord photo (initials)",
        "modele_resume": "{v} VA · {c} running accounts · yesterday {k} posted · week subs {s}",
        "d_compte": "Account", "d_abonnes": "followers", "d_hier": "posts yesterday", "d_7": "posts 7 d",
        "d_vues": "week views", "d_dernier": "Last post", "d_ouvrir": "See accounts",
        "d_24": "24 h views", "d_2s": "2 wk views", "d_hier7": "posts yday · 7 d", "d_gain": "24 h gain", "d_pct": "%",
        "d_tournent": "🎯 {n}/{obj} running", "d_warmup": "🌱 {n} in warm-up",
        "d_dort": "💤 {n} not running", "d_bannis": "{n} banned", "d_comptes": "{n} account(s)",
        "b_tourne": "Active", "b_warmup": "Warm-up", "b_dort": "Posting delay exceeded",
        "b_inconnu": "Unknown", "b_banni": "Banned",
        "h_ok": "posted yesterday", "h_non": "nothing yesterday", "h_warmup": "warm-up yesterday",
        "h_autre": "yesterday not judged", "h_dort": "not running yesterday",
        "h_absent": "not added yet yesterday", "il_y_a_h": "{n} h ago", "il_y_a_j": "{n} d ago",
        "cree": "created {d}",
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
.resume>span{background:#141416;border:1px solid #232326;border-radius:10px;padding:8px 12px;font-size:13px}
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
/* habillage de la page Virtual Assistants (mêmes couleurs, mêmes cartes) */
body{--ui-accent:#3b82f6;--ui-accent-hover:#2563eb;--ui-accent-text:#60a5fa;--ui-accent-rgb:59,130,246;--ui-on-accent:#fff;background:#0a0a0a}
.cadre{background:#0f0f0f;border-color:#1a1a1a}
tr.va{cursor:pointer}
tr.va .chev{display:inline-block;width:14px;font-size:15px;line-height:1;color:#888;transition:transform .15s;flex:none}
tr.va.ouvert .chev{transform:rotate(90deg);color:var(--ui-accent-text)}
tr.va.ouvert td{background:rgba(var(--ui-accent-rgb),.06)}
.ppw{position:relative;width:30px;height:30px;flex:none}
.ppw .pp,.ppw .ini{width:30px;height:30px;border:2px solid rgba(var(--ui-accent-rgb),.3)}
.pt-etat{position:absolute;bottom:-1px;right:-1px;width:11px;height:11px;border-radius:50%;border:2px solid #0f0f0f;background:#6b7280}
.pt-etat.on{background:#22c55e;box-shadow:0 0 6px rgba(34,197,94,.5)}
.pt-etat.banned{background:#ef4444}
tr.det{display:none}
tr.det.vu{display:table-row}
tr.det>td{white-space:normal;background:#0a0a0a;padding:12px 14px 16px;border-bottom:1px solid #1a1a1a}
tr.det:hover>td{background:#0a0a0a}
.det-meta{display:flex;align-items:center;gap:2px;flex-wrap:wrap;margin:0 0 10px -6px}
.jb-acc-pill{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:700;padding:3px 9px;border-radius:8px;margin-left:6px;white-space:nowrap}
.jb-acc-pill.ok{background:rgba(34,197,94,.12);color:#4ade80}
.jb-acc-pill.ban{background:rgba(248,113,113,.12);color:#f87171}
.jb-acc-pill.warn{background:rgba(251,146,60,.14);color:#fb923c}
.jb-acc-pill.quiet{background:rgba(107,114,128,.15);color:#9ca3af}
.jb-acc-pill.discord{background:rgba(114,137,218,.16);color:#7289da}
.det-liste{display:flex;flex-direction:column;gap:6px;max-width:1250px}
.det-liste .va-ig3-row{grid-template-columns:36px minmax(0,1fr) repeat(8,auto) 22px}
.det-liste .va-ig3-thead{border-radius:10px;font-size:10px;font-weight:700;color:#888;text-transform:uppercase;letter-spacing:.04em}
.va-ig3-row-handle{display:inline}
.ppc{position:relative;display:flex;align-items:center;justify-content:center;color:#9aa0a6;font-weight:800;overflow:hidden}
.ppc img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:50%}
.h-ok{color:#4ade80}.h-non{color:#f87171}.h-wu{color:#9ca3af}
.jb-dort-badge{display:inline-flex;align-items:center;gap:5px;margin-left:8px;background:rgba(251,146,60,.12);color:#fb923c;border:1px solid rgba(251,146,60,.28);font-size:10px;font-weight:700;padding:2px 9px;border-radius:20px}
.jb-wu-badge{display:inline-flex;align-items:center;gap:5px;margin-left:8px;background:rgba(107,114,128,.15);color:#9ca3af;border:1px solid rgba(107,114,128,.3);font-size:10px;font-weight:700;padding:2px 9px;border-radius:20px}
.vs{display:none}
body.vsubs .vs{display:inline}
body.vsubs .vc{display:none}
body:not(.vsubs) .mode .bc,body.vsubs .mode .bs{background:#232326;opacity:1}
tr.modele td{background:#0d0d0f;padding:14px 10px 8px;border-bottom:1px solid #232326}
tr.modele .mnom{font-size:15px;font-weight:800;margin-right:10px}
tr.modele .mres{font-size:12px;opacity:.6}
tr.modele:hover td{background:#0d0d0f}
.qui{display:flex;align-items:center;gap:9px}
.pp{width:28px;height:28px;border-radius:50%;object-fit:cover;flex:none;background:#232326}
.ini{width:28px;height:28px;border-radius:50%;flex:none;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;background:#2a2a35;color:#c7c7d9}
.sub{font-weight:800}
.sub.zero{opacity:.35;font-weight:600}
.enc{font-style:italic;opacity:.7}
.nolien{opacity:.45;font-size:12px}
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


def _sub_html(r: dict, t: dict, titre: str = "", attente: bool = False) -> str:
    if r["n"] is None:
        return f"<span class='nul' title='{_e(t['pas_releve'])}'>…</span>"
    if not r["trouves"]:
        return f"<span class='nolien' title='{_e(t['inconnu_mypuls'])}'>?</span>"
    cl = "sub zero" if r["n"] == 0 else "sub"
    if attente:
        cl += " enc"
    return f"<span class='{cl}'" + (f" title='{_e(titre)}'" if titre else "") + f">{r['n']}</span>"


def _nombre(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "—"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


_BADGES = {"tourne": "jb-ok-badge", "warmup": "jb-wu-badge", "dort": "jb-dort-badge",
           "inconnu": "jb-not-scraped-badge", "banni": "va-ig3-ban-badge"}


def _detail_html(f: dict, t: dict, obj: int, maintenant: float,
                 gains: Optional[dict] = None) -> str:
    """Le dépli d'une ligne : ses comptes, avec le markup des lignes de la
    page Virtual Assistants (va-ig3-row, même CSS) — propriétaire, 27/12 :
    « quand je clique dessus, je peux voir tous ses comptes, comme sur
    Virtual Assistant ». Lecture seule : ni mot de passe, ni e-mail, ni
    bouton de modification ici."""
    cs = f.get("comptes") or []
    nb = {k: sum(1 for c in cs if c["etat"] == k) for k in _BADGES}
    pills = [f"<span class='jb-acc-pill {'ok' if f['n'] >= obj else 'warn'}'>"
             f"{_e(t['d_tournent'].format(n=f['n'], obj=obj))}</span>"]
    if nb["warmup"]:
        pills.append(f"<span class='jb-acc-pill quiet'>{_e(t['d_warmup'].format(n=nb['warmup']))}</span>")
    if nb["dort"]:
        pills.append(f"<span class='jb-acc-pill warn'>{_e(t['d_dort'].format(n=nb['dort']))}</span>")
    if nb["banni"]:
        pills.append(f"<span class='jb-acc-pill ban'>{_e(t['d_bannis'].format(n=nb['banni']))}</span>")
    pills.append(f"<span class='jb-acc-pill quiet'>{_e(t['d_comptes'].format(n=len(cs)))}</span>")
    if f.get("discord"):
        pills.append(f"<span class='jb-acc-pill discord'>@{_e(f['discord'])}</span>")
    lignes = []
    for c in cs:
        h = _e(c["handle"])
        # l'initiale dessous, la photo par-dessus : une adresse Instagram
        # expirée (elles expirent) laisse l'initiale au lieu d'une image cassée
        pp = (f"<div class='va-ig3-row-pp ppc'>{_e(c['handle'][:1].upper() or '?')}"
              + (f"<img src='{_e(c['pp'])}' loading='lazy' referrerpolicy='no-referrer' alt='' "
                 f"onerror=\"this.remove()\">" if c["pp"] else "") + "</div>")
        badge = f"<span class='{_BADGES[c['etat']]}'>{_e(t['b_' + c['etat']])}</span>"
        if c["etat"] == "inconnu" and c.get("releve"):
            try:
                badge += (" <span class='va-ig3-row-platform'>"
                          + _dt.datetime.fromtimestamp(float(c["releve"]), _PARIS).strftime("%d/%m · %H:%M")
                          + "</span>")
            except (TypeError, ValueError, OSError):
                pass
        # gain d'abonnés des 24 h (abonnes_histo, comme Virtual Assistants) :
        # absent = historique trop court, « — », jamais « 0 »
        g = (gains or {}).get(c["handle"])
        if isinstance(g, int):
            gain = f"<span class='{'h-ok' if g > 0 else 'h-non' if g < 0 else ''}'>{g:+d}</span>" if g else "0"
            base = (c["followers"] or 0) - g if isinstance(c["followers"], int) else 0
            pct = f"{(100.0 * g / base):+.2f}%" if base > 0 and g else ("0.00%" if base > 0 else "—")
        else:
            gain, pct = "—", "—"
        cl_h, txt_h = {"ok": ("h-ok", t["h_ok"]), "non": ("h-non", t["h_non"]),
                       "warmup": ("h-wu", t["h_warmup"]), "dort": ("h-non", t["h_dort"]),
                       "banni": ("h-non", t["b_banni"]), "absent": ("h-wu", t["h_absent"]),
                       }.get(c["hier"], ("h-wu", t["h_autre"]))
        sous = f"Instagram · <span class='{cl_h}'>{_e(txt_h)}</span>"
        # created_at : un horodatage (secondes), parfois une date ISO
        try:
            cr = c["cree"]
            dc = (_dt.datetime.fromtimestamp(float(cr), _PARIS) if isinstance(cr, (int, float))
                  else _dt.datetime.fromisoformat(str(cr)[:10]))
            sous += " · " + _e(t["cree"].format(d=dc.strftime("%d/%m")))
        except (TypeError, ValueError, OSError):
            pass
        der_v, der_d = "—", ""
        try:
            dp = _dt.datetime.fromisoformat(c["dernier"].replace("Z", "+00:00"))
            if dp.tzinfo is None:
                dp = dp.replace(tzinfo=_dt.timezone.utc)
            age = int((maintenant - dp.timestamp()) // 3600)
            der_v = t["il_y_a_h"].format(n=max(age, 0)) if age < 24 else t["il_y_a_j"].format(n=age // 24)
            der_d = dp.astimezone(_PARIS).strftime("%d/%m %Hh%M")
        except (ValueError, TypeError):
            pass
        banni = " va-ig3-row-banned" if c["etat"] == "banni" else ""
        lignes.append(
            f"<div class='va-ig3-row{banni}'>{pp}"
            f"<div class='va-ig3-row-name'><div><a class='va-ig3-row-handle' target='_blank' "
            f"rel='noopener noreferrer' href='https://instagram.com/{h}/'>@{h}</a>{badge}</div>"
            f"<div class='va-ig3-row-platform'>{sous}</div></div>"
            + "".join(f"<div class='va-ig3-row-metric'><div class='va-ig3-row-num{vert}'>{v}</div>"
                      f"<div class='va-ig3-row-lab'>{_e(t[lab])}</div></div>" for v, lab, vert in (
                          (_nombre(c["followers"]), "d_abonnes", ""), (gain, "d_gain", ""),
                          (pct, "d_pct", ""), (_nombre(c["daily"]), "d_24", " va-ig3-green"),
                          (_nombre(c["weekly"]), "d_vues", " va-ig3-green"),
                          (_nombre(c["biweekly"]), "d_2s", " va-ig3-green"),
                          (f"{c['posts_hier']} · {c['posts_7']}", "d_hier7", "")))
            + f"<div class='va-ig3-row-last'><div class='va-ig3-row-last-lab'>{_e(t['d_dernier'])}</div>"
            f"<div class='va-ig3-row-last-val'>{_e(der_v)}</div><div class='va-ig3-row-last-date'>{_e(der_d)}</div></div>"
            f"<a class='va-ig3-row-open' target='_blank' rel='noopener noreferrer' href='https://instagram.com/{h}/'>→</a>"
            "</div>")
    return ("<div class='det-meta'>" + "".join(pills) + "</div><div class='det-liste'>"
            + "".join(lignes) + "</div>")


def _initiales(nom: str) -> str:
    morceaux = [m for m in str(nom or "").replace("_", " ").split() if m]
    return ("".join(m[0] for m in morceaux[:2]) or "?").upper()


def page_html(all_accounts: dict, stats: dict, est_fr: Callable[[str], bool],
              langue: str = "fr", maintenant: Optional[float] = None,
              peut_regler: bool = False, message: str = "",
              message_ko: bool = False, liens: Optional[Dict[tuple, List[str]]] = None,
              subs: Optional[dict] = None, avatar_de: Optional[Callable[[str], str]] = None,
              subs_en_cours: bool = False, css_va: str = "",
              gains: Optional[dict] = None) -> str:
    """La page entière, rendue côté serveur. Les boutons ne font que
    basculer des classes (vue, semaine, période) : rien n'est recalculé côté
    client. `peut_regler` : le choix du minimum de posts (admins).

    Une section par model, ses VA dedans, leur photo Discord à gauche
    (propriétaire, 27/12 : « l'icône à leur gauche, leur PP Discord »). La
    bascule Comptes / Subs garde les mêmes lignes et les mêmes colonnes.
    `liens` : trackings_par_fiche() ; `subs` : subs_lus()[0] ;
    `avatar_de(pseudo Discord)` : l'adresse de sa photo, "" si inconnue."""
    t = _TEXTES.get(langue, _TEXTES["fr"])
    maintenant = time.time() if maintenant is None else maintenant
    d = fiches(all_accounts, stats, est_fr, maintenant)
    reg, obj, auj = d["reglages"], d["reglages"]["objectif"], d["aujourdhui"]
    liens = liens or {}
    subs = subs or {}
    hier = d["hier"]

    tete = ""
    for i, sem in enumerate(d["semaines"]):
        for j in sem:
            cl = f"c s{i}" + (" auj" if j == auj else "")
            tete += f"<th class='{cl}'>{t['jours'][j.weekday()]}<small>{j.strftime('%d/%m')}</small></th>"
    ncol = 3 + 7 + 3

    def subs_de(f, a, b):
        adr = liens.get((f["discord"].lower(), f["identite"]), [])
        if not adr:
            return None
        return subs_fiche(adr, subs, a, b)

    par_model: Dict[str, List[dict]] = {}
    for f in d["fiches"]:
        par_model.setdefault(f["identite"], []).append(f)

    lignes, sans_photo = [], 0
    tot_subs_hier, tot_subs_sem, sem_connue = 0, 0, True
    for il, fs in par_model.items():
        k_h = sum(f["hier"]["k"] for f in fs)
        sm = 0
        for f in fs:
            for j in d["semaines"][0]:
                if j <= auj:
                    r = subs_de(f, j, j)
                    if r and r["n"] is not None:
                        sm += r["n"]
        lignes.append(
            f"<tr class='modele'><td colspan='{ncol}'><span class='mnom'>{_e(il.capitalize())}</span>"
            f"<span class='mres'>{_e(t['modele_resume'].format(v=len(fs), c=sum(f['n'] for f in fs), k=k_h, s=sm))}</span></td></tr>")
        for f in fs:
            n, h = f["n"], f["hier"]
            url = ""
            if avatar_de and f["discord"]:
                try:
                    url = avatar_de(f["discord"]) or ""
                except Exception:                   # noqa: BLE001
                    url = ""
            if url:
                pp = f"<img class='pp' src='{_e(url)}' alt='' loading='lazy' referrerpolicy='no-referrer'>"
            else:
                sans_photo += 1
                pp = f"<span class='ini'>{_e(_initiales(f['va']))}</span>"
            # le point d'état de la page Virtual Assistants : vert s'il a au
            # moins un compte qui tourne, rouge si tous sont bannis
            cs = f.get("comptes") or []
            etat_pt = ("on" if n else "banned" if cs and all(c["etat"] == "banni" for c in cs) else "")
            pp = f"<span class='ppw'>{pp}<span class='pt-etat {etat_pt}'></span></span>"
            qui = (f"<td><div class='qui'><span class='chev'>▸</span>{pp}"
                   f"<b title='{_e(t['d_ouvrir'])}'>{_e(f['va'])}</b></div></td>")
            adr = liens.get((f["discord"].lower(), f["identite"]), [])

            # --- vue Comptes
            bannis = (f" <span class='sur' title='{_e(t['bannis'])}'>+{f['bannis']}🚫</span>"
                      if f["bannis"] else "")
            if f["dort"]:
                bannis += f" <span class='dort' title='{_e(t['dort'])}'>+{f['dort']} 💤</span>"
            cl_h = _CL.get(h["couleur"], "nul")
            c_comptes = (f"<span class='vc'><span class='{'ok' if n >= obj else 'bas'}'>{n}</span>"
                         f"<span class='sur'>/{obj}</span>{bannis}</span>")
            c_hier = (f"<span class='vc' title='{_e(_infobulle(h, hier, t))}'><span class='{cl_h}'>{h['k']}</span>"
                      f"<span class='sur'>/{h['den']}</span></span>")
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

            # --- vue Subs
            if not adr:
                rien = f"<span class='nolien'>{_e(t['sans_lien'])}</span>"
                s_lien = f"<span class='vs'>{rien}</span>"
                s_hier = s_sem = s_moy = s_tot = "<span class='vs'><span class='nul'>—</span></span>"
                s_jours = ["<span class='vs'><span class='nul'>—</span></span>"] * 14
            else:
                plats = " · ".join(sorted({"MYM" if "mym." in x else "OF" if "onlyfans." in x else "?"
                                           for x in adr}, key=lambda x: (x != "MYM", x)))
                s_lien = f"<span class='vs'><span class='sur' title='{_e(t['liens_n'].format(n=len(adr)))}'>{_e(plats)}</span></span>"
                rh = subs_fiche(adr, subs, hier, hier)
                s_hier = f"<span class='vs'>{_sub_html(rh, t)}</span>"
                if rh["n"] is not None and rh["trouves"]:
                    tot_subs_hier += rh["n"]
                s_jours = []
                sem_tot = []
                for i, sem in enumerate(d["semaines"]):
                    somme, connu = 0, True
                    for j in sem:
                        if j > auj:
                            s_jours.append("<span class='vs'><span class='nul'>·</span></span>")
                            continue
                        r = subs_fiche(adr, subs, j, j)
                        s_jours.append(f"<span class='vs'>{_sub_html(r, t, t['en_cours'] if j == auj else '', j == auj)}</span>")
                        if r["n"] is None:
                            connu = False
                        else:
                            somme += r["n"]
                    sem_tot.append((somme, connu))
                if sem_tot[0][1]:
                    tot_subs_sem += sem_tot[0][0]
                else:
                    sem_connue = False
                s_sem = "<span class='vs'>" + "".join(
                    f"<span class='s{i}'>" + (f"<span class='sub'>{x}</span>" if ok else "<span class='nul'>…</span>")
                    + "</span>" for i, (x, ok) in enumerate(sem_tot)) + "</span>"
                s_moy = s_tot = "<span class='vs'>"
                for p in PERIODES:
                    r = subs_fiche(adr, subs, hier - _dt.timedelta(days=p - 1), hier)
                    if r["n"] is None:
                        v1 = v2 = "<span class='nul'>…</span>"
                    else:
                        v1, v2 = f"{round(r['n'] / p, 1):g}", f"<span class='sub'>{r['n']}</span>"
                    s_moy += f"<span class='pm{p}'>{v1}</span>"
                    s_tot += f"<span class='pm{p}'>{v2}</span>"
                s_moy += "</span>"
                s_tot += "</span>"

            pts = ""
            k = 0
            for i, sem in enumerate(f["semaines"]):
                for j, b in zip(d["semaines"][i], sem):
                    pts += (f"<td class='c s{i}'><span class='vc'><span class='pt {b['couleur']}' "
                            f"title='{_e(_infobulle(b, j, t))}'></span></span>{s_jours[k]}</td>")
                    k += 1
            lignes.append(
                f"<tr class='va' onclick='spOuvre(this)'>{qui}<td class='r'>{c_comptes}{s_lien}</td>"
                f"<td class='r'>{c_hier}{s_hier}</td>{pts}"
                f"<td class='r'><span class='vc'>{notes}</span>{s_sem}</td>"
                f"<td class='r sep'><span class='vc'>{mj}</span>{s_moy}</td>"
                f"<td class='r'><span class='vc'>{mc}</span>{s_tot}</td></tr>"
                f"<tr class='det'><td colspan='{ncol}'>{_detail_html(f, t, obj, maintenant, gains)}</td></tr>")

    juges = [f["hier"] for f in d["fiches"] if f["hier"]["pct"] is not None]
    resume = t["resume"].format(
        j=hier.strftime("%d/%m"),
        k=sum(f["hier"]["k"] for f in d["fiches"]),
        n=sum(f["hier"]["n"] for f in d["fiches"]),
        ok=sum(1 for b in juges if b["pct"] >= reg["vert"]),
        f=len(juges), v=round(reg["vert"] * 100))
    resume_subs = t["subs_resume"].format(j=hier.strftime("%d/%m"), n=tot_subs_hier,
                                          s=tot_subs_sem if sem_connue else "…")
    if d["dernier_releve"]:
        q = _dt.datetime.fromtimestamp(d["dernier_releve"], _PARIS).strftime("%d/%m %Hh%M")
        releve = t["releve"].format(q=q)
    else:
        releve = t["aucun_releve"]
    v, o = round(reg["vert"] * 100), round(reg["orange"] * 100)

    def th(vc: str, vs: str, cl: str = "r") -> str:
        return f"<th class='{cl}'><span class='vc'>{_e(vc)}</span><span class='vs'>{_e(vs)}</span></th>"

    corps = (
        "<div class='cadre'><table><thead><tr>"
        f"<th>{t['va']}</th>" + th(t["comptes"], t["lien"]) + th(t["hier"], t["hier"])
        + tete + th(t["note"], t["subs_semaine"]) + th(t["posts_jour"], t["subs_jour"], "r sep")
        + th(t["posts_compte"], t["subs_periode"])
        + "</tr></thead><tbody>" + "".join(lignes) + "</tbody></table></div>"
    ) if lignes else f"<p class='sous'>{_e(t['rien'])}</p>"

    puces = [f"<span class='vc'>{_e(resume)}</span><span class='vs'>{_e(resume_subs)}</span>", _e(releve)]
    if d["vides"]:
        puces.append(_e(t["vides"].format(n=d["vides"])))
    if sans_photo:
        puces.append(_e(t["sans_photo"].format(n=sans_photo)))
    if subs_en_cours:
        puces.append(f"<span class='vs'>{_e(t['subs_attente'])}</span>")

    return (
        f"<!doctype html><html lang='{_e(langue)}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='robots' content='noindex'><meta name='color-scheme' content='dark'>"
        f"<title>{_e(t['titre'])} · {_e(t['sous'])}</title><style>{css_va}{_CSS}</style></head>"
        f"<body class='p{PERIODES[0]}'>"
        f"<div class='haut'><h1>{_e(t['titre'])}</h1><span class='tag'>{_e(t['sous'])}</span>"
        f"<a class='retour' href='/'>{_e(t['retour'])}</a></div>"
        f"<p class='sous'>{_e(t['obj'].format(obj=obj))}</p>"
        "<div class='resume'>" + "".join(f"<span>{x}</span>" for x in puces) + "</div>"
        + (f"<div class='msg{' ko' if message_ko else ''}'>{_e(message)}</div>" if message else "")
        + "<div class='outils'><div class='sem mode'>"
        f"<button type='button' class='bc' onclick=\"document.body.classList.remove('vsubs')\">{_e(t['vue_comptes'])}</button>"
        f"<button type='button' class='bs' onclick=\"document.body.classList.add('vsubs')\">{_e(t['vue_subs'])}</button>"
        "</div><div class='sem'>"
        f"<button type='button' class='b0' onclick=\"document.body.classList.remove('prec')\">{_e(t['cette'])}</button>"
        f"<button type='button' class='b1' onclick=\"document.body.classList.add('prec')\">{_e(t['derniere'])}</button>"
        f"</div><span class='lab'>{_e(t['moy_sur'])}</span><div class='sem per'>"
        + "".join(f"<button type='button' class='b{p}' onclick=\"document.body.classList.remove("
                  + ",".join(f"'p{q}'" for q in PERIODES) + f");document.body.classList.add('p{p}')\">"
                  f"{_e(t['j'].format(p=p))}</button>" for p in PERIODES)
        + f"</div><span class='lab vc'>{_e(t['minimum'].format(m=reg['posts_min']))}</span>"
        + (f"<form class='regle vc' method='post' action='/suivi-posting/reglage'>"
           f"<label for='pm'>{_e(t['min_label'])}</label><select id='pm' name='posts_min'>"
           + "".join(f"<option value='{i}'{' selected' if i == reg['posts_min'] else ''}>{i}</option>"
                     for i in range(1, POSTS_MIN_MAX + 1))
           + f"</select><button>{_e(t['enregistrer'])}</button></form>" if peut_regler else "")
        + "</div>" + corps +
        "<div class='legende'><span class='vc'>"
        f"<span class='pt vert'></span>≥ {v} %<span class='pt orange'></span>≥ {o} %"
        f"<span class='pt rouge'></span>&lt; {o} %<span class='pt gris'></span>{_e(t['gris'])}"
        f"<br>{_e(t['legende'].format(obj=obj, w=d['warmup'], m=reg['posts_min']))}</span>"
        f"<span class='vs'>{_e(t['subs_source'])}</span></div>"
        # le dépli : une classe à basculer, le contenu est déjà rendu
        "<script>function spOuvre(tr){tr.classList.toggle('ouvert');"
        "var d=tr.nextElementSibling;if(d&&d.classList.contains('det'))d.classList.toggle('vu');}</script>"
        "</body></html>"
    )
