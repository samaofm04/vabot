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
    30 jours). La page donne la moyenne des posts par compte qui tourne et
    par jour, sur la période choisie. « Posts / jour » a été retiré (27/12 :
    « il porte à confusion »).

LA PÉRIODE, LE CLASSEMENT, L'ORDRE DES MODELS (propriétaire, 27/12 au soir)
    Les périodes de TRUST (subs_va.periodes) : aujourd'hui, hier, cette
    quinzaine, la précédente, 7 et 30 derniers jours, depuis toujours. Le
    relevé ne garde que 30 jours de publications : « depuis toujours » vaut
    pour les subs et les clics, le posting y reste sur 30 jours, et c'est dit.
    Les VA se classent par présence, comptes, posting, subs ou clics. Les models
    se déplacent dans la barre (appui long, puis glisser), ordre gardé pour
    tout le monde : data/suivi_posting.json, clé « ordre ».

QUI EST COMPTÉ (propriétaire, 27/12)
    « C'est uniquement des personnes qui ont un rôle sur le serveur POLE IG
    FR/US, les autres c'est normal qu'ils soient pas là. » Une fiche est
    montrée si son VA porte sur Discord le rôle de cette model. Le pseudo de
    la fiche n'est pas toujours celui du serveur (broseur0368 y est
    broseur0368_11791, priscah0908_23400 y est priscaa_777) : voir
    rattacher(). Une fiche cachée qui a des comptes est nommée sur la page.

Hors périmètre (27/12) : pénalités, Discord, l'objectif de vingt de
jb_objectifs (report, paie) et la paie. Rien ici n'écrit quoi que ce soit.
"""
from __future__ import annotations

import datetime as _dt
import html as _html
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import jb_objectifs as _ob
import safe_json

REGLAGES_FILE = Path("data") / "suivi_posting.json"
REGLAGES_DEFAUT = {"objectif": 30, "vert": 0.80, "orange": 0.50, "posts_min": 1}
POSTS_MIN_MAX = 10
PERIODES = ("aujourdhui", "hier", "quinzaine", "precedente", "7j", "30j", "toujours")
PERIODE_DEFAUT = "quinzaine"
TRIS = ("presence", "comptes", "posting", "subs", "clics")
VUES = ("comptes", "subs", "clics")
#: jours de publication gardés par le relevé (jb : historique fusionné)
JOURS_RELEVE = 30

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


def ordre_models() -> List[str]:
    """L'ordre choisi des models dans la barre, [] si aucun."""
    try:
        lu = safe_json.load(REGLAGES_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        lu = {}
    o = lu.get("ordre") if isinstance(lu, dict) else None
    return [str(x).lower() for x in o] if isinstance(o, list) else []


def regler_ordre(models) -> List[str]:
    """Enregistre l'ordre des models. Une model déjà rangée qui n'est pas dans
    la liste reçue (cachée ce jour-là) garde sa place, à la suite."""
    if not isinstance(models, list) or not models or len(models) > 60:
        raise ValueError("ordre illisible")
    voulu = []
    for m in models:
        m = str(m or "").strip().lower()
        if not m or len(m) > 40:
            raise ValueError("model illisible")
        if m not in voulu:
            voulu.append(m)
    try:
        lu = safe_json.load(REGLAGES_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        lu = {}
    lu = dict(lu) if isinstance(lu, dict) else {}
    lu["ordre"] = voulu + [m for m in ordre_models() if m not in voulu]
    if not safe_json.write(REGLAGES_FILE, lu):
        raise OSError("ordre non écrit")
    return lu["ordre"]


def bornes(periode: str, auj: _dt.date) -> tuple:
    """(du, au) d'une période, jamais au-delà d'aujourd'hui ; (None, None)
    pour « depuis toujours ». Les quinzaines sont celles du classement."""
    if periode == "toujours":
        return None, None
    if periode == "aujourdhui":
        return auj, auj
    if periode == "hier":
        return auj - _dt.timedelta(days=1), auj - _dt.timedelta(days=1)
    if periode in ("7j", "30j"):
        return auj - _dt.timedelta(days=int(periode[:-1]) - 1), auj
    import subs_va
    q = {c: (a, b) for c, a, b in subs_va.periodes(auj)}
    return q["precedente"] if periode == "precedente" else q["periode"]


def _jours(a: _dt.date, b: _dt.date) -> List[_dt.date]:
    return [a + _dt.timedelta(days=i) for i in range((b - a).days + 1)]


def jours_posting(periode: str, auj: _dt.date) -> List[_dt.date]:
    a, b = bornes(periode, auj)
    if a is None:
        a, b = auj - _dt.timedelta(days=JOURS_RELEVE - 1), auj
    return _jours(a, b)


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
    elif not etats:
        # fiche sans aucun compte : rien à juger, gris (pas un rouge à 0 %)
        out["raison"] = "aucun"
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


# --- Qui est sur le serveur ---------------------------------------------------

def _sans_numero(pseudo: str) -> str:
    """« broseur0368_11791 » → « broseur0368 » : Discord ajoute ce numéro."""
    return re.sub(r"_\d+$", "", str(pseudo or "").strip().lower().lstrip("@"))


def _prenom(pseudo: str) -> str:
    """Les lettres du début : « priscah0908_23400 » → « priscah »."""
    m = re.match(r"[a-z]+", _sans_numero(pseudo))
    return m.group(0) if m else ""


def _proches(a: str, b: str) -> bool:
    """« priscah » / « priscaa » : au moins 5 lettres pareilles au début, et
    une seule d'écart à la fin."""
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 5 and n >= max(len(a), len(b)) - 1


def avec_les_roles(all_accounts: dict, membres: Optional[List[dict]]) -> dict:
    """Les fiches du site, plus une fiche vide pour chaque membre qui porte le
    rôle d'une model sans y être inscrit (propriétaire, 27/12, pour Enzo et
    Fiable : « même s'ils ont zéro compte, tu les mets quand même »). Rien
    n'est écrit : une copie, pour l'affichage."""
    out = {}
    for ident, e in (all_accounts or {}).items():
        il = str(ident or "").lower()
        accts, vas = (e, []) if isinstance(e, list) else ((e or {}).get("accounts") or [], (e or {}).get("vas") or [])
        connus = {str(v.get("discord_username") or "").strip().lower().lstrip("@") for v in vas if isinstance(v, dict)}
        # le pseudo comme nom : deux « Enzo » homonymes se fondraient sinon
        # dans la même fiche ; rattacher() le remplace par son vrai nom
        out[ident] = {"accounts": accts, "vas": list(vas) + [
            {"name": m["pseudo"], "discord_username": m["pseudo"]} for m in membres or []
            if il in m["roles"] and m["pseudo"].lower() not in connus]}
    return out


def rattacher(liste: List[dict], membres: Optional[List[dict]]) -> dict:
    """Garde les fiches dont le VA porte, sur le POLE IG, le rôle de la model.

    `membres` : [{id, pseudo, nom, photo, roles: {models en minuscules}}], sans
    les bots ni le propriétaire ; None si le serveur n'est pas lisible — tout
    est alors montré, et la page le dit.

    Le pseudo exact d'abord, puis le même sans le numéro de Discord, puis un
    prénom presque pareil : seulement parmi ceux qui ont CE rôle, dont aucune
    fiche de cette model n'a de comptes, et s'il n'y en a qu'un. Rend
    {"fiches", "cachees": n sans compte, "hors": [fiches avec comptes]}.
    """
    if membres is None:
        return {"fiches": liste, "cachees": 0, "hors": []}
    exact = {str(m.get("pseudo") or "").lower(): m for m in membres}
    court: Dict[str, list] = {}
    for m in membres:
        court.setdefault(_sans_numero(m.get("pseudo")), []).append(m)
    trouve: Dict[int, Optional[dict]] = {}
    for f in liste:
        d = f["discord"].lower()
        m = exact.get(d)
        if m is None and d and len(court.get(_sans_numero(d), [])) == 1:
            m = court[_sans_numero(d)][0]
        trouve[id(f)] = m
    pris = {(f["identite"], trouve[id(f)]["id"]) for f in liste if trouve[id(f)] and not f["vide"]}
    for f in liste:
        if trouve[id(f)] is not None or f["vide"]:
            continue
        cand = [m for m in membres if f["identite"] in m["roles"] and (f["identite"], m["id"]) not in pris
                and _proches(_prenom(f["discord"] or f["va"]), _prenom(m["pseudo"]))]
        if len(cand) == 1:
            trouve[id(f)] = cand[0]
            pris.add((f["identite"], cand[0]["id"]))
    garde, hors, cachees, vues = [], [], 0, set()
    # une personne, une ligne par model : ses fiches vides s'effacent devant
    # celle qui a des comptes ; toutes vides, une seule reste (celle qui porte
    # un vrai nom plutôt que le pseudo)
    for f in sorted(liste, key=lambda f: (f["vide"], f["va"].lower() == f["discord"].lower(), f["va"].lower())):
        m = trouve[id(f)]
        if not m or f["identite"] not in m["roles"]:
            if f["vide"]:
                cachees += 1
            else:
                hors.append(f)
            continue
        cle = (f["identite"], m["id"])
        if f["vide"] and cle in vues:
            continue
        vues.add(cle)
        f = dict(f, pseudos=[x for x in dict.fromkeys((f["discord"].lower(), m["pseudo"].lower())) if x],
                 photo=m.get("photo") or "", membre=m["pseudo"])
        # un pseudo brut (« ecksy0229_98069 ») se lit mal : le nom de la liste
        # des VA, s'il en a un
        # (et une fiche vide « Enzo X3 » n'est que Enzo)
        if m.get("nom") and (f["vide"] or f["va"].lower() in (f["discord"].lower(), m["pseudo"].lower())):
            f["va"] = m["nom"]
        garde.append(f)
    return {"fiches": garde, "cachees": cachees, "hors": hors}


def fiches(all_accounts: dict, stats: dict, est_fr: Callable[[str], bool],
           maintenant: Optional[float] = None, periode: str = PERIODE_DEFAUT) -> dict:
    """Tout le suivi d'une période, calculé une fois.

    Les VA d'une model se lisent comme sur la page des VA : ceux de la liste
    `vas` puis ceux que portent les comptes. Une fiche sans compte, masquée
    là-bas, vient ici quand même, grise (propriétaire, 27/12, pour Enzo).
    """
    maintenant = time.time() if maintenant is None else maintenant
    reg = reglages()
    silence, warmup = _ob._regles()
    aujourdhui = _date(maintenant)
    hier = aujourdhui - _dt.timedelta(days=1)
    jours = jours_posting(periode, aujourdhui)
    # le jour en cours n'est jamais jugé : il n'entre dans aucune moyenne
    passe = [d for d in jours if d < aujourdhui]

    out, dernier_releve = [], 0.0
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
            # Sans compte, la fiche reste visible, grise (propriétaire, 27/12 :
            # « oui » à « Enzo même sans compte, à 0 sur 30 ? »).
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
                # le dépli rend la ligne de Virtual Assistants à partir du
                # compte lui-même (comptes_html) ; on ne garde ici que l'état
                comptes.append({
                    "etat": ("banni" if e["banni"] else "inconnu" if e["non_mesure"]
                             else "warmup" if e.get("warmup") else
                             "tourne" if e["actif"] else "dort"),
                    "_a": a,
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
            # présence : les jours où au moins un compte a publié, sur les
            # jours que le relevé permet de juger
            juges = [d for d in passe if bj[d]["pct"] is not None]
            moy = _moyenne(passe, posts, par_jour) if siens and passe else None
            out.append({
                "identite": il,
                "va": nm,
                "discord": discord.get(nm.lower(), ""),
                "comptes": comptes,
                "vide": not siens,
                "n": n_actifs,
                "dort": n_dort,
                "bannis": sum(1 for c in comptes if c["etat"] == "banni"),
                "jours": bj,
                "note": note_semaine([bj[d] for d in passe]),
                "presence": sum(1 for d in juges if "ok" in par_jour[d]),
                "juges": len(juges),
                # sans compte : pas de moyenne (« — »), pas un 0 qui juge
                "moyenne": moy["compte"] if moy else None,
                "posts": moy["total"] if moy else 0,
                "comptes_jours": moy["comptes_jours"] if moy else 0,
            })
    return {"reglages": reg, "warmup": warmup, "aujourdhui": aujourdhui, "hier": hier,
            "jours": jours, "periode": periode, "fiches": out, "dernier_releve": dernier_releve}


# --- Les subs ----------------------------------------------------------------
# SOURCE (propriétaire, 27/12 : « combien de subs ils ont réalisé cette semaine,
# ou chaque jour »). Chaque VA du POLE IG FR a, par model, un lien JB qui porte
# ses trackings MYM et OF : data/liens_jb_fr.json, rangé par le bot
# (liens_jb_fr.py). MyPuls rend, pour une période, les nouveaux abonnés de
# chaque tracking (mypuls.api_tracking_links, UN appel pour tous les liens) —
# la même lecture que les classements de POLE TWITTER FR. Aucun montant ici.
#
# LES CLICS (27/12 : « un truc qui s'appelle click aussi ») viennent du même
# appel : les visites de ces trackings (visites_periode).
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


def _cle_p(a: Optional[_dt.date], b: Optional[_dt.date]) -> str:
    return f"{a.isoformat()}|{b.isoformat()}" if a and b else "toujours"


def periodes_subs(maintenant: float, periode: str = PERIODE_DEFAUT) -> List[tuple]:
    """Ce qu'il faut relever : (None, None) pour « depuis toujours », et chaque
    jour des 30 derniers et des deux quinzaines. La période affichée d'abord."""
    auj = _date(maintenant)
    debut = min(bornes("precedente", auj)[0], auj - _dt.timedelta(days=JOURS_RELEVE - 1))
    jours = [(d, d) for d in reversed(_jours(debut, auj))]
    a, b = bornes(periode, auj)
    if a is None:
        return [(None, None)] + jours
    return ([x for x in jours if a <= x[0] <= b] + [(None, None)]
            + [x for x in jours if not a <= x[0] <= b])


def subs_lus(periodes: List[tuple], maintenant: float) -> tuple:
    """({(a, b): {"u": {adresse: subs}, "v": {adresse: clics} ou None} ou None},
    [périodes à relire]). None : jamais relevé — la page l'écrit « … », jamais
    0. Un relevé d'avant les clics n'a pas « v » : il est relu."""
    try:
        cache = safe_json.load(SUBS_FILE, default={}) or {}
    except Exception:                               # noqa: BLE001
        cache = {}
    lus, a_lire = {}, []
    for a, b in periodes:
        e = cache.get(_cle_p(a, b)) if isinstance(cache, dict) else None
        if isinstance(e, dict) and isinstance(e.get("u"), dict):
            v = e.get("v") if isinstance(e.get("v"), dict) else None
            lus[(a, b)] = {"u": e["u"], "v": v}
            t = float(e.get("t") or 0)
            fige = b is not None and t >= _debut(b + _dt.timedelta(days=2))
            if v is None or (not fige and maintenant - t > SUBS_FRAIS):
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
                    lignes = lire(a.isoformat() if a else "", b.isoformat() if b else "")
                except Exception as e:              # noqa: BLE001
                    lignes = None
                    print(f"[suivi-posting] subs {a}..{b} illisibles : {type(e).__name__}: {e}", flush=True)
                if not lignes:
                    print(f"[suivi-posting] MyPuls muet pour {a}..{b} : relevé gardé", flush=True)
                    continue
                garde, clics = {}, {}
                # sans dates, MyPuls ne promet rien de « la période » : le
                # cumul se lit dans les totaux
                champs = ("abonnes_periode", "visites_periode") if a else ("abonnes", "visites")
                for t in lignes:
                    u = str((t or {}).get("url") or "").strip().rstrip("/")
                    if u in adresses:
                        for ou, champ in zip((garde, clics), champs):
                            try:
                                ou[u] = int(t.get(champ) or 0)
                            except (TypeError, ValueError):
                                pass
                with _SUBS_VERROU:
                    try:
                        cache = safe_json.load(SUBS_FILE, default={}) or {}
                    except Exception:               # noqa: BLE001
                        cache = {}
                    cache = dict(cache) if isinstance(cache, dict) else {}
                    cache[_cle_p(a, b)] = {"t": time.time(), "u": garde, "v": clics}
                    borne = (_dt.date.today() - _dt.timedelta(days=SUBS_GARDE_JOURS)).isoformat()
                    cache = {k: v for k, v in cache.items() if k == "toujours" or k.split("|")[-1] >= borne}
                    safe_json.write(SUBS_FILE, cache)
                time.sleep(pause)
        finally:
            with _SUBS_VERROU:
                _SUBS_TACHE["active"] = False

    threading.Thread(target=tourner, daemon=True, name="suivi-posting-subs").start()
    return True


def compter(adresses: List[str], lus: dict, periodes: List[tuple], quoi: str = "u") -> dict:
    """Subs (quoi="u") ou clics ("v") d'une fiche, additionnés sur ces périodes :
    {n, lus, sur, trouves}. n=None : rien de relevé encore. lus < sur : le
    relevé est en cours, le total est partiel. trouves=0 : MyPuls ne connaît
    aucun de ses trackings."""
    n, vus, trouves = 0, 0, set()
    for p in periodes:
        u = (lus.get(p) or {}).get(quoi)
        if u is None:
            continue
        vus += 1
        for x in adresses:
            if x in u:
                trouves.add(x)
                n += int(u[x])
    return {"n": n if vus else None, "lus": vus, "sur": len(periodes), "trouves": len(trouves)}


# --- La page ----------------------------------------------------------------
# Les textes sont choisis au rendu selon la langue, comme _TW_VIDE_TEXTES dans
# web_upload : les mettre dans i18n_en traduirait « Sam », « Mar »… sur tout
# le site, prénoms compris.

_TEXTES = {
    "fr": {
        "titre": "Posting tracking", "marque": "YouLab · POLE IG FR", "virgule": ",",
        "obj": "{obj} comptes qui tournent, postés chaque jour, par VA et par model",
        "retour": "← Retour au site",
        "p": {"aujourdhui": "Aujourd'hui", "hier": "Hier", "quinzaine": "Cette quinzaine",
              "precedente": "Quinzaine précédente", "7j": "7 derniers jours",
              "30j": "30 derniers jours", "toujours": "Depuis toujours"},
        "du_au": "du {a} au {b}", "du_au_tout": "subs et clics depuis toujours · posting : 30 derniers jours",
        "toutes": "Toutes", "glisse": "Reste appuyé sur une model pour la déplacer",
        "ordre_ko": "L'ordre n'a pas été enregistré.",
        "vue": "Jour par jour", "vues": {"comptes": "Comptes", "subs": "Subs", "clics": "Clics"},
        "classer": "Classer par",
        "tris": {"presence": "Présence", "comptes": "Comptes", "posting": "Posting", "subs": "Subs", "clics": "Clics"},
        "va": "VA", "presence": "Présence", "comptes": "Comptes", "posts_compte": "Posts / compte / jour",
        "note": "Posting", "subs": "Subs", "clics": "Clics",
        "b_presence": "Jours où au moins un de ses comptes a publié, sur les jours relevés",
        "b_comptes": "Comptes qui tournent aujourd'hui, sur l'objectif",
        "b_note": "Moyenne des jours jugés, sur 20",
        "t_va": "VA avec des comptes", "t_comptes": "comptes qui tournent", "t_posts": "posts / compte / jour",
        "t_subs": "subs", "t_clics": "clics",
        "j": "j", "sans_lien": "Pas de lien tracké : ce n'est pas 0", "inconnu_mypuls": "Lien inconnu de MyPuls",
        "partiel": "Relevé MyPuls en cours : {l} jours lus sur {s}", "pas_releve": "Pas encore relevé",
        "en_cours": "aujourd'hui, en cours",
        "relie": "@{d} sur la fiche, @{m} sur Discord",
        "subs_attente": "MyPuls : relevé en cours, rafraîchis dans une minute",
        "releve": "Relevé Instagram : {q}", "aucun_releve": "Aucun relevé Instagram lisible",
        "cachees": "Seuls les VA qui ont le rôle de la model sur le serveur POLE IG sont affichés",
        "hors": "Sans le rôle sur Discord, donc cachés : {l}",
        "serveur_ko": "Serveur Discord illisible pour l'instant : toutes les fiches sont affichées",
        "auj_juge": "Le posting d'aujourd'hui est jugé demain matin, au relevé de 5 h.",
        "modele_resume": "{v} VA · {c} comptes qui tournent", "personne": "Aucun VA avec ce rôle sur le serveur.",
        "bannis": "comptes bannis, hors du compte", "dort": "ne tournent pas (rien depuis 2 jours), hors du compte",
        "comment": "Comment c'est compté",
        "legende": ("Un compte tourne s'il a posté dans les 2 derniers jours ou s'il est en warm-up ({w} premiers jours) ; "
                    "les autres ne comptent pas. Un compte est posté un jour s'il a publié au moins {m} post(s) ce jour-là. "
                    "Posting d'un jour = comptes postés ÷ {obj} (ou plus si le VA a plus de {obj} comptes qui tournent) × 20. "
                    "Un compte en warm-up compte comme posté. Un seul relevé par jour, vers 5 h : un jour est jugé le lendemain matin. "
                    "Subs et clics = nouveaux abonnés et visites des trackings MYM et OF du lien JB de chaque VA (MyPuls, heure de Paris)."),
        "raison": {"futur": "à venir", "attente": "en attente du relevé", "manquant": "relevé manquant", "aucun": "aucun compte"},
        "nr": "non relevé(s)", "gris": "en attente ou relevé manquant",
        "rien": "Aucune fiche VA sur les models du POLE IG FR.",
        "d_ouvrir": "Voir ses comptes",
        "d_tournent": "🎯 {n}/{obj} tournent", "d_warmup": "🌱 {n} en warm-up",
        "d_dort": "💤 {n} ne tournent pas", "d_bannis": "{n} banni(s)", "d_comptes": "{n} compte(s)", "aucun_compte": "aucun compte",
        "comptes_ko": "Les comptes n'ont pas pu être affichés (voir le journal).",
        "moy_bulle": "{t} posts · {cj} journées de comptes qui tournent",
        "min_label": "Posts minimum par compte et par jour", "enregistrer": "Enregistrer",
        "enregistre": "Réglage enregistré : {m} post(s) minimum par compte et par jour.", "refuse": "Réglage refusé : {m}",
    },
    "en": {
        "titre": "Posting tracking", "marque": "YouLab · POLE IG FR", "virgule": ".",
        "obj": "{obj} running accounts, posted every day, per VA and per model",
        "retour": "← Back to the site",
        "p": {"aujourdhui": "Today", "hier": "Yesterday", "quinzaine": "This fortnight",
              "precedente": "Previous fortnight", "7j": "Last 7 days", "30j": "Last 30 days", "toujours": "All time"},
        "du_au": "{a} to {b}", "du_au_tout": "subs and clicks: all time · posting: last 30 days",
        "toutes": "All", "glisse": "Press and hold a model to move it",
        "ordre_ko": "The order was not saved.",
        "vue": "Day by day", "vues": {"comptes": "Accounts", "subs": "Subs", "clics": "Clicks"},
        "classer": "Rank by",
        "tris": {"presence": "Presence", "comptes": "Accounts", "posting": "Posting", "subs": "Subs", "clics": "Clicks"},
        "va": "VA", "presence": "Presence", "comptes": "Accounts", "posts_compte": "Posts / account / day",
        "note": "Posting", "subs": "Subs", "clics": "Clicks",
        "b_presence": "Days with at least one account posted, out of the scanned days",
        "b_comptes": "Accounts running today, out of the target",
        "b_note": "Average of the judged days, out of 20",
        "t_va": "VAs with accounts", "t_comptes": "running accounts", "t_posts": "posts / account / day",
        "t_subs": "subs", "t_clics": "clicks",
        "j": "d", "sans_lien": "No tracked link: this is not 0", "inconnu_mypuls": "Link unknown to MyPuls",
        "partiel": "MyPuls reading in progress: {l} days read out of {s}", "pas_releve": "Not read yet",
        "en_cours": "today, in progress",
        "relie": "@{d} on the record, @{m} on Discord",
        "subs_attente": "MyPuls: reading in progress, refresh in a minute",
        "releve": "Instagram scan: {q}", "aucun_releve": "No readable Instagram scan",
        "cachees": "Only VAs who have the model's role on the POLE IG server are shown",
        "hors": "Without the Discord role, so hidden: {l}",
        "serveur_ko": "Discord server not readable right now: every record is shown",
        "auj_juge": "Today's posting is judged tomorrow morning, at the 5 am scan.",
        "modele_resume": "{v} VA · {c} running accounts", "personne": "No VA with this role on the server.",
        "bannis": "banned accounts, not counted", "dort": "not running (nothing for 2 days), not counted",
        "comment": "How it is counted",
        "legende": ("An account is running if it posted in the last 2 days or is in warm-up (first {w} days); "
                    "the others do not count. An account is posted on a day if it published at least {m} post(s) that day. "
                    "A day's posting = accounts posted ÷ {obj} (or more if the VA has more than {obj} running accounts) × 20. "
                    "An account in warm-up counts as posted. Only one scan a day, around 5 am: a day is judged the next morning. "
                    "Subs and clicks = new subscribers and visits of the MYM and OF trackings of each VA's JB link (MyPuls, Paris time)."),
        "raison": {"futur": "upcoming", "attente": "waiting for the scan", "manquant": "missing scan", "aucun": "no account"},
        "nr": "not scanned", "gris": "waiting or missing scan",
        "rien": "No VA on the POLE IG FR models.",
        "d_ouvrir": "See accounts",
        "d_tournent": "🎯 {n}/{obj} running", "d_warmup": "🌱 {n} in warm-up",
        "d_dort": "💤 {n} not running", "d_bannis": "{n} banned", "d_comptes": "{n} account(s)", "aucun_compte": "no account",
        "comptes_ko": "The accounts could not be shown (see the log).",
        "moy_bulle": "{t} posts · {cj} running account-days",
        "min_label": "Minimum posts per account and per day", "enregistrer": "Save",
        "enregistre": "Setting saved: {m} post(s) minimum per account and per day.", "refuse": "Setting refused: {m}",
    },
}

# Les couleurs des écrans récents du site (planning, rapport managers) : gris
# très sombre, un seul accent orange, du vert et du rouge pour juger.
_CSS = """
*{box-sizing:border-box}
:root{--fond:#0e0e10;--carte:#18181b;--haut:#1f1f23;--bord:#2a2a2f;--texte:#f4f4f5;--faible:#a1a1aa;--acc:#f97341;--vert:#4ade80;--ambre:#f59e0b;--rouge:#f87171}
body{--ui-accent:#f97341;--ui-accent-hover:#ea5f2c;--ui-accent-text:#fb9a73;--ui-accent-rgb:249,115,65;--ui-on-accent:#1c0a02;
 margin:0 auto;max-width:1440px;background:var(--fond);color:var(--texte);font:14px/1.45 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:24px 24px 48px}
a{color:inherit;text-decoration:none}
button{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.marque{color:var(--acc);font-weight:700;font-size:12px}
.haut{display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap}
h1{font-size:24px;line-height:1.2;margin:2px 0 0;font-weight:800}
.retour{margin-left:auto;font-size:13px;color:var(--faible)}
.retour:hover{color:var(--texte)}
.sous{color:var(--faible);font-size:13px;margin:4px 0 18px}
.lib{color:var(--faible);font-size:12.5px;font-weight:600}
.pills{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.pills a,.pills button{background:none;border:1px solid var(--bord);border-radius:8px;padding:6px 12px;font-size:13px;font-weight:600;color:#d4d4d8;cursor:pointer;white-space:nowrap}
.pills a:hover,.pills button:hover{border-color:#4a4a52}
.pills .on{background:var(--acc);border-color:var(--acc);color:#1c0a02}
.dates{color:var(--faible);font-size:12.5px;margin-left:6px}
.mbar{display:flex;gap:8px;overflow-x:auto;padding:16px 2px 4px;scrollbar-width:thin}
.mb{display:inline-flex;align-items:center;gap:9px;flex:none;background:var(--carte);border:1px solid var(--bord);font-size:14px;font-weight:700;padding:6px 14px 6px 6px;border-radius:12px;cursor:pointer;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.mb small{font-size:12px;color:var(--faible);font-weight:600}
.mb:hover{border-color:#4a4a52}
.mb.on{border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc)}
.mb.bouge{opacity:.95;border-color:var(--acc);background:var(--haut);cursor:grabbing;box-shadow:0 10px 24px rgba(0,0,0,.55);transform:scale(1.05)}
.astuce{color:var(--faible);font-size:12px;margin:2px 2px 14px}
.mpp{display:inline-grid;place-items:center;width:38px;height:38px;border-radius:50%;overflow:hidden;flex:none;background:#2a2a30;color:#d4d4d8;font-weight:800;font-size:15px}
.mpp img{width:100%;height:100%;object-fit:cover;display:block;pointer-events:none}
.mpp.tous{color:var(--acc)}
.tuiles{display:none;gap:10px;flex-wrap:wrap;margin-bottom:16px}
.tuiles.vu{display:flex}
.tuiles>div{flex:1 1 130px;background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:12px 14px}
.tuiles b{display:block;font-size:24px;line-height:1.15;font-weight:800;font-variant-numeric:tabular-nums}
.tuiles span{color:var(--faible);font-size:12.5px}
.outils{display:flex;gap:10px 28px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.cadre{background:var(--carte);border:1px solid var(--bord);border-radius:14px;overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:right;font-weight:600;color:var(--faible);font-size:12.5px;padding:11px 12px;border-bottom:1px solid var(--bord);white-space:nowrap}
th.g{text-align:left}
th button{background:none;border:0;padding:0;font-weight:600;color:inherit;cursor:pointer}
th button:hover{color:var(--texte)}
th.tri button{color:var(--acc)}
th.tri button::after{content:" ↓"}
td{padding:10px 12px;border-bottom:1px solid #222226;white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums;font-weight:700}
td.g{text-align:left}
tbody:last-child tr:last-child td{border-bottom:0}
tr.va{cursor:pointer}
tr.va:hover td{background:var(--haut)}
.sur{color:var(--faible);font-weight:500;font-size:12px}
.nul{color:#6b6b74;font-weight:500}
.partiel{opacity:.65;font-style:italic}
.ok{color:var(--vert)}.moy{color:var(--ambre)}.bas{color:var(--rouge)}
.qui{display:flex;align-items:center;gap:10px}
.rang{width:20px;text-align:right;color:var(--faible);font-size:12.5px;font-weight:600;flex:none}
tr.va.un .rang{color:var(--acc);font-weight:800}
.ppw{position:relative;width:34px;height:34px;flex:none}
.pp{width:34px;height:34px;border-radius:50%;object-fit:cover;display:block}
.ini{width:34px;height:34px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:12.5px;font-weight:800;background:#2a2a30;color:#c9c9cf}
.pt-etat{position:absolute;bottom:-1px;right:-1px;width:11px;height:11px;border-radius:50%;border:2px solid var(--carte);background:#6b7280}
.pt-etat.on{background:var(--vert)}.pt-etat.banned{background:var(--rouge)}
.chev{color:#8b8b95;font-size:16px;line-height:1;transition:transform .15s}
tr.ouvert .chev{transform:rotate(90deg);color:var(--acc)}
tr.ouvert td{background:var(--haut)}
body:not([data-tri=subs]):not([data-tri=clics]) tr.vide td{opacity:.45}
tr.modele td{background:#141416;padding:14px 12px 10px;text-align:left}
tr.modele .mpp{width:30px;height:30px;margin-right:10px;vertical-align:-9px;font-size:13px}
tr.modele b{font-size:16px;font-weight:800;margin-right:10px}
tr.modele .sur{font-size:13px}
tbody.cache{display:none}
tr.det{display:none}
tr.det.vu{display:table-row}
tr.det>td{white-space:normal;background:var(--fond);padding:12px 14px 16px;text-align:left;font-weight:400}
.v{display:none;gap:3px;justify-content:flex-end;align-items:flex-end}
body[data-vue=comptes] .v-comptes,body[data-vue=subs] .v-subs,body[data-vue=clics] .v-clics{display:inline-flex}
.v i{font-style:normal;flex:none;width:26px;height:22px;border-radius:5px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}
.long i{width:11px}
.tete{display:inline-flex;gap:3px}
.tete i{font-style:normal;width:26px;text-align:center;font-size:11.5px;font-weight:600}
.tete .auj{color:var(--acc)}
i.vert{background:#1f8f4d}i.orange{background:#b8770b}i.rouge{background:#b93434}
i.gris{background:#26262b}i.futur{background:none}
i.nb{background:#26262b}i.zero{color:#5c5c66;background:none}i.enc{box-shadow:inset 0 -2px 0 var(--acc)}
.long .nb,.long .zero{align-items:flex-end;background:none}
.long i u{display:block;width:100%;background:var(--acc);border-radius:2px;min-height:1px}
.long .zero u{background:#34343a}
.long .enc{box-shadow:none}
.notes{display:flex;flex-wrap:wrap;gap:4px 18px;color:var(--faible);font-size:12.5px;margin:14px 2px 0}
.notes .alerte{color:var(--ambre)}
details.legende{color:var(--faible);font-size:12.5px;line-height:1.6;margin:10px 2px 0;max-width:900px}
details.legende summary{cursor:pointer;font-weight:600}
.pt{display:inline-block;width:12px;height:12px;border-radius:4px;vertical-align:-1px;margin:0 5px 0 12px}
.pt.vert{background:#1f8f4d}.pt.orange{background:#b8770b}.pt.rouge{background:#b93434}.pt.gris{background:#33333a}
form.regle{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:14px 2px 0;font-size:12.5px;color:var(--faible)}
form.regle select,form.regle button{background:var(--carte);color:var(--texte);border:1px solid var(--bord);border-radius:8px;padding:5px 10px;font:inherit}
form.regle button{cursor:pointer;font-weight:700}
.msg{background:#0f2a1f;border:1px solid #1f6b4a;color:#6ee7b7;border-radius:9px;padding:8px 12px;font-size:13px;margin-bottom:12px;display:inline-block}
.msg.ko{background:#2a1212;border-color:#7a2a2a;color:#fca5a5}
.det-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 10px}
.jb-acc-pill{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:700;padding:3px 9px;border-radius:8px;white-space:nowrap}
.jb-acc-pill.ok{background:rgba(74,222,128,.12);color:#4ade80}
.jb-acc-pill.ban{background:rgba(248,113,113,.12);color:#f87171}
.jb-acc-pill.warn{background:rgba(251,146,60,.14);color:#fb923c}
.jb-acc-pill.quiet{background:rgba(161,161,170,.14);color:#a1a1aa}
.jb-acc-pill.discord{background:rgba(114,137,218,.16);color:#8ea1e1}
@media(max-width:700px){body{padding:16px 12px 32px}td,th{padding:9px 9px}
 th.fixe,td.fixe{position:sticky;left:0;z-index:1;background:var(--carte)}.rang{width:14px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
"""

_CL = {"vert": "ok", "orange": "moy", "rouge": "bas"}


def _e(x) -> str:
    return _html.escape(str(x if x is not None else ""), quote=True)


def _nb(n) -> str:
    return f"{int(n):,}".replace(",", " ")


def _virgule(x, t: dict) -> str:
    return f"{x:g}".replace(".", t["virgule"])


def _infobulle(b: dict, d: _dt.date, t: dict) -> str:
    j = d.strftime("%d/%m")
    if b["pct"] is None:
        return f"{j} · {t['raison'].get(b['raison'], '')}"
    s = f"{j} · {b['k']}/{b['den']} · {round(b['pct'] * 100)} % · {_virgule(b['note'], t)}/20"
    if b["inc"]:
        s += f" · {b['inc']} {t['nr']}"
    return s


def _note(note: Optional[float], reg: dict, t: dict) -> str:
    if note is None:
        return "<span class='nul'>—</span>"
    cl = _CL["vert" if note >= reg["vert"] * 20 else
             "orange" if note >= reg["orange"] * 20 else "rouge"]
    return f"<span class='{cl}'>{_virgule(note, t)}</span><span class='sur'>/20</span>"


def _total_html(r: Optional[dict], t: dict) -> str:
    """Le total de subs ou de clics d'une ligne. Pas de lien, lien inconnu,
    pas encore relevé : dit, jamais un 0."""
    if r is None:
        return f"<span class='nul' title='{_e(t['sans_lien'])}'>—</span>"
    if r["n"] is None:
        return f"<span class='nul' title='{_e(t['pas_releve'])}'>…</span>"
    if not r["trouves"]:
        return f"<span class='nul' title='{_e(t['inconnu_mypuls'])}'>?</span>"
    if r["lus"] < r["sur"]:
        return f"<span class='partiel' title='{_e(t['partiel'].format(l=r['lus'], s=r['sur']))}'>{_nb(r['n'])}…</span>"
    return f"<span class='{'nul' if not r['n'] else ''}'>{_nb(r['n'])}</span>"


_ETATS = ("tourne", "warmup", "dort", "inconnu", "banni")


def _detail_html(f: dict, t: dict, obj: int,
                 comptes_html: Optional[Callable[[list, str], str]] = None) -> str:
    """Le dépli d'une ligne. Propriétaire, 27/12 : « c'est exactement la même
    chose que les comptes sur Virtual Assistant ». Les lignes de comptes ne
    sont donc PAS refaites ici : `comptes_html(comptes, model)` est le rendu de
    Virtual Assistants lui-même (accounts_ui.render_row), en lecture seule.
    Ici, seulement les pastilles du haut."""
    cs = f.get("comptes") or []
    if f.get("vide"):
        return f"<div class='det-meta'><span class='jb-acc-pill quiet'>{_e(t['aucun_compte'])}</span></div>"
    nb = {k: sum(1 for c in cs if c["etat"] == k) for k in _ETATS}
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
        pills.append(f"<span class='jb-acc-pill discord'>@{_e(f.get('membre') or f['discord'])}</span>")
    liste = ""
    if comptes_html:
        try:
            liste = comptes_html([c["_a"] for c in cs], f["identite"])
        except Exception as e:                      # noqa: BLE001
            print(f"[suivi-posting] comptes de {f['va']} non rendus : {type(e).__name__}: {e}", flush=True)
            liste = f"<div class='msg ko'>{_e(t['comptes_ko'])}</div>"
    return "<div class='det-meta'>" + "".join(pills) + "</div>" + liste


def _initiales(nom: str) -> str:
    morceaux = [m for m in str(nom or "").replace("_", " ").split() if m]
    return ("".join(m[0] for m in morceaux[:2]) or "?").upper()


# Rien n'est recalculé côté client : les boutons cachent, classent ou déplacent
# des lignes déjà rendues. Vue, classement et model choisis tiennent au
# rechargement (localStorage), donc aussi quand on change de période.
_JS = r"""
(function () {
  var bar = document.querySelector('.mbar'), tab = document.querySelector('table.suivi');
  function lire(k, d) { try { return localStorage.getItem('sp-' + k) || d; } catch (e) { return d; } }
  function garder(k, v) { try { localStorage.setItem('sp-' + k, v); } catch (e) {} }
  function tous(q, r) { return [].slice.call((r || document).querySelectorAll(q)); }

  window.spOuvre = function (tr) {
    var d = tr.nextElementSibling;
    tr.classList.toggle('ouvert');
    if (d && d.classList.contains('det')) { d.classList.toggle('vu'); }
  };
  function modele(m) {
    if (m && !tous('.mb').some(function (b) { return b.dataset.m === m; })) { m = ''; }
    tous('.mb').forEach(function (b) {
      b.classList.toggle('on', b.dataset.m === m); b.setAttribute('aria-pressed', b.dataset.m === m);
    });
    tous('tbody[data-m]').forEach(function (x) { x.classList.toggle('cache', !!m && x.dataset.m !== m); });
    tous('.tuiles').forEach(function (x) { x.classList.toggle('vu', x.dataset.m === m); });
    garder('modele', m);
  }
  function vue(v) {
    document.body.dataset.vue = v;
    tous('[data-vue-b]').forEach(function (b) { b.classList.toggle('on', b.dataset.vueB === v); });
    garder('vue', v);
  }
  function trier(k) {
    // un VA sans compte peut encore ramener des subs par son lien : il n'est
    // mis en bas que pour ce qui se juge sur les comptes
    var bas = k !== 'subs' && k !== 'clics';
    document.body.dataset.tri = k;
    tous('tbody[data-m]').forEach(function (tb) {
      var l = tous('tr.va', tb).map(function (tr) { return [tr, tr.nextElementSibling]; });
      l.sort(function (a, b) {
        var va = a[0].getAttribute('data-' + k), vb = b[0].getAttribute('data-' + k);
        // sans chiffre : en bas, jamais compte comme un zero
        return (bas && a[0].classList.contains('vide') - b[0].classList.contains('vide'))
          || ((va === '') - (vb === '')) || (parseFloat(vb || 0) - parseFloat(va || 0))
          || a[0].dataset.nom.localeCompare(b[0].dataset.nom);
      });
      l.forEach(function (p, i) {
        tb.appendChild(p[0]); tb.appendChild(p[1]);
        var classe = p[0].getAttribute('data-' + k) !== '' && !(bas && p[0].classList.contains('vide'));
        p[0].querySelector('.rang').textContent = classe ? i + 1 : '';
        p[0].classList.toggle('un', classe && i === 0);
      });
    });
    tous('[data-tri]').forEach(function (b) {
      b.classList.toggle('on', b.dataset.tri === k);
      if (b.parentNode.tagName === 'TH') { b.parentNode.classList.toggle('tri', b.dataset.tri === k); }
    });
    garder('tri', k);
  }
  tous('[data-tri]').forEach(function (b) { b.addEventListener('click', function () { trier(b.dataset.tri); }); });
  tous('[data-vue-b]').forEach(function (b) {
    b.addEventListener('click', function () {
      vue(b.dataset.vueB);
      // regarder les clics, c'est vouloir savoir qui en fait le plus
      trier(b.dataset.vueB === 'comptes' ? 'posting' : b.dataset.vueB);
    });
  });
  if (tab) {
    var v0 = lire('vue', 'comptes'), t0 = lire('tri', 'posting');
    vue(['comptes', 'subs', 'clics'].indexOf(v0) < 0 ? 'comptes' : v0);
    trier(['presence', 'comptes', 'posting', 'subs', 'clics'].indexOf(t0) < 0 ? 'posting' : t0);
  }
  modele(bar ? lire('modele', '') : '');
  if (!bar) { return; }
  // au telephone, la model gardee peut etre hors de l'ecran
  var on = bar.querySelector('.on');
  if (on) { bar.scrollLeft = on.offsetLeft - bar.offsetLeft - 40; }

  document.addEventListener('keydown', function (e) {
    if (e.target.closest && e.target.closest('input,select,textarea')) { return; }
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') { return; }
    var t = tous('.mb'), i = t.findIndex(function (x) { return x.classList.contains('on'); });
    i = (i + (e.key === 'ArrowRight' ? 1 : t.length - 1)) % t.length;
    modele(t[i].dataset.m);
    t[i].scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });

  // DEPLACER UNE MODEL : appui long (ou glisser a la souris), les autres se
  // poussent. « Toutes » reste devant. Au doigt, un geste rapide fait defiler
  // la barre : le deplacement ne part qu'apres l'appui.
  var pris = null, attente = 0, x0 = 0, bouge = false, avant = '', fini = 0;
  function ordre() { return tous('.mb').map(function (b) { return b.dataset.m; }).filter(Boolean); }
  function ranger() {
    ordre().forEach(function (m) {
      var tb = tous('tbody[data-m]').find(function (x) { return x.dataset.m === m; });
      if (tb) { tab.appendChild(tb); }
    });
  }
  function saisir() { clearTimeout(attente); bouge = true; pris.classList.add('bouge'); avant = ordre().join(); }
  bar.addEventListener('pointerdown', function (e) {
    var b = e.target.closest('.mb');
    if (!b || !b.dataset.m || e.button || bar.dataset.fixe) { return; }
    pris = b; x0 = e.clientX; bouge = false;
    attente = setTimeout(function () { if (pris) { saisir(); } }, 300);
  });
  document.addEventListener('pointermove', function (e) {
    if (!pris) { return; }
    if (!bouge) {
      if (Math.abs(e.clientX - x0) < 8) { return; }
      if (e.pointerType !== 'mouse') { clearTimeout(attente); pris = null; return; }
      saisir();
    }
    e.preventDefault();
    var r = bar.getBoundingClientRect();
    if (e.clientX > r.right - 30) { bar.scrollLeft += 12; } else if (e.clientX < r.left + 30) { bar.scrollLeft -= 12; }
    var cible = tous('.mb').filter(function (b) { return b !== pris && b.dataset.m; }).find(function (b) {
      var c = b.getBoundingClientRect(); return e.clientX < c.left + c.width / 2;
    });
    if (cible ? pris.nextElementSibling !== cible : bar.lastElementChild !== pris) { bar.insertBefore(pris, cible || null); }
  });
  document.addEventListener('touchmove', function (e) { if (bouge) { e.preventDefault(); } }, { passive: false });
  function lacher() {
    clearTimeout(attente);
    var b = pris; pris = null;
    if (!b || !bouge) { return; }
    bouge = false; fini = Date.now(); b.classList.remove('bouge');
    if (ordre().join() === avant) { return; }
    ranger();
    fetch('/suivi-posting/ordre', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ordre: ordre() }) })
      .then(function (r) { if (!r.ok) { throw 0; } })
      .catch(function () { alert(bar.dataset.ko); });
  }
  document.addEventListener('pointerup', lacher);
  document.addEventListener('pointercancel', lacher);
  bar.addEventListener('contextmenu', function (e) { if (pris) { e.preventDefault(); } });
  bar.addEventListener('dragstart', function (e) { e.preventDefault(); });
  bar.addEventListener('click', function (e) {
    var b = e.target.closest('.mb');
    // le relacher d'un deplacement envoie aussi un clic : il ne choisit rien
    if (b && Date.now() - fini > 250) { modele(b.dataset.m); }
  });
})();
"""


def page_html(all_accounts: dict, stats: dict, est_fr: Callable[[str], bool],
              langue: str = "fr", maintenant: Optional[float] = None,
              peut_regler: bool = False, message: str = "",
              message_ko: bool = False, liens: Optional[Dict[tuple, List[str]]] = None,
              subs: Optional[dict] = None, avatar_de: Optional[Callable[[str], str]] = None,
              subs_en_cours: bool = False, css_va: str = "", js_va: str = "",
              comptes_html: Optional[Callable[[list, str], str]] = None,
              photo_modele: Optional[Callable[[str], str]] = None,
              periode: str = PERIODE_DEFAUT, membres: Optional[List[dict]] = None) -> str:
    """La page entière, rendue côté serveur, pour une période (?p=).

    Une section par model, ses VA dedans, classés, leur photo Discord à gauche.
    `peut_regler` : minimum de posts et ordre des models (admins).
    `liens` : trackings_par_fiche() ; `subs` : subs_lus()[0] ; `membres` : les
    membres du POLE IG (voir rattacher), None si le serveur n'est pas lisible ;
    `avatar_de(pseudo Discord)` : sa photo, "" si inconnue ;
    `photo_modele(identite)` : sa photo de profil MYM, "" si aucune."""
    t = _TEXTES.get(langue, _TEXTES["fr"])
    maintenant = time.time() if maintenant is None else maintenant
    periode = periode if periode in PERIODES else PERIODE_DEFAUT
    d = fiches(avec_les_roles(all_accounts, membres), stats, est_fr, maintenant, periode)
    reg, obj, auj, jours = d["reglages"], d["reglages"]["objectif"], d["aujourdhui"], d["jours"]
    liens, subs = liens or {}, subs or {}
    tri = rattacher(d["fiches"], membres)
    du, au = bornes(periode, auj)
    totaux = [(None, None)] if du is None else [(j, j) for j in jours]
    long_ = " long" if len(jours) > 16 else ""

    par_model: Dict[str, List[dict]] = {}
    for f in d["fiches"]:
        par_model.setdefault(f["identite"], [])
    for f in tri["fiches"]:
        par_model[f["identite"]].append(f)
    rang = {m: i for i, m in enumerate(ordre_models())}
    par_model = {m: par_model[m] for m in sorted(par_model, key=lambda m: (rang.get(m, len(rang)), m))}

    for f in tri["fiches"]:
        adr: List[str] = []
        for p in f.get("pseudos") or [f["discord"].lower()]:
            adr += [u for u in liens.get((p, f["identite"]), []) if u not in adr]
        f["adr"] = adr
        f["subs"] = compter(adr, subs, totaux, "u") if adr else None
        f["clics"] = compter(adr, subs, totaux, "v") if adr else None

    def pp_modele(il: str, cl: str) -> str:
        url = ""
        if photo_modele:
            try:
                url = photo_modele(il) or ""
            except Exception:                       # noqa: BLE001
                url = ""
        ini = _e(il[:1].upper())
        if not url:
            return f"<span class='{cl}'>{ini}</span>"
        # l'image qui ne charge pas laisse l'initiale, pas une icone cassee
        return (f"<span class='{cl}'><img src='{_e(url)}' alt='' loading='lazy' referrerpolicy='no-referrer' "
                f"onerror=\"this.parentNode.textContent='{ini}'\"></span>")

    def valeur(r: Optional[dict]):
        return r["n"] if r and r["n"] is not None and r["trouves"] else None

    # la plus forte journée de chaque model : l'échelle de ses barres sur 30
    # jours (une seule pour toutes écrasait les petites à un trait)
    haut: Dict[tuple, int] = {}
    par_jour: Dict[tuple, dict] = {}
    for f in tri["fiches"]:
        for q in ("u", "v"):
            for j in jours:
                r = compter(f["adr"], subs, [(j, j)], q) if f["adr"] else None
                par_jour[(id(f), q, j)] = r
                haut[(f["identite"], q)] = max(haut.get((f["identite"], q), 1), valeur(r) or 0)

    def bande(f: dict, q: str) -> str:
        s = ""
        for j in jours:
            n, jj = valeur(par_jour[(id(f), q, j)]), j.strftime("%d/%m")
            if n is None:
                s += f"<i class='gris' title='{jj} · {_e(t['pas_releve'] if f['adr'] else t['sans_lien'])}'></i>"
                continue
            cl = ("nb" if n else "zero") + (" enc" if j == auj else "")
            dit = f"{jj} · {n}" + (f" · {t['en_cours']}" if j == auj else "")
            s += (f"<i class='{cl}' title='{_e(dit)}'>"
                  + (f"<u style='height:{max(1, round(22 * n / haut[(f['identite'], q)]))}px'></u>" if long_ else str(n)) + "</i>")
        return s

    def ligne(f: dict, il: str, k: int) -> str:
        url = f.get("photo") or ""
        if not url and avatar_de and f["discord"]:
            try:
                url = avatar_de(f["discord"]) or ""
            except Exception:                       # noqa: BLE001
                url = ""
        ini = f"<span class='ini'>{_e(_initiales(f['va']))}</span>"
        pp = (f"<img class='pp' src='{_e(url)}' alt='' loading='lazy' referrerpolicy='no-referrer'>" if url else ini)
        cs = f.get("comptes") or []
        etat_pt = ("on" if f["n"] else "banned" if cs and all(c["etat"] == "banni" for c in cs) else "")
        titre = t["d_ouvrir"]
        if f.get("membre") and f["discord"] and f["membre"].lower() != f["discord"].lower():
            titre = t["relie"].format(d=f["discord"], m=f["membre"])
        extra = ""
        if f["bannis"]:
            extra += f" <span class='sur' title='{_e(t['bannis'])}'>+{f['bannis']} 🚫</span>"
        if f["dort"]:
            extra += f" <span class='sur' title='{_e(t['dort'])}'>+{f['dort']} 💤</span>"
        n = f["n"]
        cl_n = "nul" if f["vide"] else "ok" if n >= obj * reg["vert"] else "moy" if n >= obj * reg["orange"] else "bas"
        pres = ("<span class='nul'>—</span>" if f["vide"] or not f["juges"] else
                f"<span class='{'ok' if f['presence'] == f['juges'] else 'moy' if f['presence'] * 2 >= f['juges'] else 'bas'}'>"
                f"{f['presence']}</span><span class='sur'>/{f['juges']} {_e(t['j'])}</span>")
        m = f["moyenne"]
        bulle = _e(t["moy_bulle"].format(t=f["posts"], cj=f["comptes_jours"]))
        moy = ("<span class='nul'>—</span>" if m is None else
               f"<span class='{'ok' if m >= reg['posts_min'] else 'bas'}' title='{bulle}'>{_virgule(m, t)}</span>")
        pts = "".join(f"<i class='{f['jours'][j]['couleur']}' title='{_e(_infobulle(f['jours'][j], j, t))}'></i>" for j in jours)
        tris = {"presence": (f["presence"] / f["juges"]) if f["juges"] and not f["vide"] else None,
                "comptes": n, "posting": f["note"], "subs": valeur(f["subs"]), "clics": valeur(f["clics"])}
        attrs = "".join(f" data-{c}='{'' if v is None else round(v, 4)}'" for c, v in tris.items())
        return (
            f"<tr class='va{' vide' if f['vide'] else ''}{' un' if k == 1 else ''}' data-nom='{_e(f['va'].lower())}'{attrs} onclick='spOuvre(this)'>"
            f"<td class='g fixe'><div class='qui'><span class='rang'>{'' if f['vide'] or f['note'] is None else k}</span>"
            f"<span class='ppw'>{pp}<span class='pt-etat {etat_pt}'></span></span>"
            f"<span title='{_e(titre)}'>{_e(f['va'])}</span><span class='chev'>▸</span></div></td>"
            f"<td>{pres}</td>"
            f"<td><span class='{cl_n}'>{n}</span><span class='sur'>/{obj}</span>{extra}</td>"
            f"<td>{moy}</td><td>{_note(f['note'], reg, t)}</td>"
            f"<td>{_total_html(f['subs'], t)}</td><td>{_total_html(f['clics'], t)}</td>"
            f"<td><span class='v v-comptes{long_}'>{pts}</span><span class='v v-subs{long_}'>{bande(f, 'u')}</span>"
            f"<span class='v v-clics{long_}'>{bande(f, 'v')}</span></td></tr>"
            f"<tr class='det'><td colspan='8'>{_detail_html(f, t, obj, comptes_html)}</td></tr>")

    def somme(fs: List[dict], q: str) -> str:
        rs = [f[q] for f in fs if f[q] is not None]
        if not any(r["n"] is not None for r in rs):
            return "…" if rs else "—"
        return _nb(sum(r["n"] or 0 for r in rs)) + ("…" if any(r["lus"] < r["sur"] for r in rs) else "")

    def tuiles(m: str, fs: List[dict]) -> str:
        cj = sum(f["comptes_jours"] for f in fs)
        cases = ((_nb(sum(1 for f in fs if not f["vide"])), t["t_va"]), (_nb(sum(f["n"] for f in fs)), t["t_comptes"]),
                 (_virgule(round(sum(f["posts"] for f in fs) / cj, 2), t) if cj else "—", t["t_posts"]),
                 (somme(fs, "subs"), t["t_subs"]), (somme(fs, "clics"), t["t_clics"]))
        return (f"<div class='tuiles{'' if m else ' vu'}' data-m='{_e(m)}'>"
                + "".join(f"<div><b>{v}</b><span>{_e(lib)}</span></div>" for v, lib in cases) + "</div>")

    sections = ""
    for il, fs in par_model.items():
        fs.sort(key=lambda f: (f["vide"], f["note"] is None, -(f["note"] or 0), f["va"].lower()))
        sections += (
            f"<tbody data-m='{_e(il)}'><tr class='modele'><td colspan='8'>{pp_modele(il, 'mpp')}<b>{_e(il.capitalize())}</b>"
            f"<span class='sur'>{_e(t['modele_resume'].format(v=len(fs), c=sum(f['n'] for f in fs)) if fs else t['personne'])}</span></td></tr>"
            + "".join(ligne(f, il, k) for k, f in enumerate(fs, 1)) + "</tbody>")

    barre = ""
    if len(par_model) > 1:
        barre = (f"<div class='mbar' data-ko='{_e(t['ordre_ko'])}'{'' if peut_regler else ' data-fixe=1'}>"
                 f"<button type='button' class='mb on' data-m=''><span class='mpp tous'>★</span>{_e(t['toutes'])}</button>"
                 + "".join(f"<button type='button' class='mb' data-m='{_e(il)}'>"
                           f"{pp_modele(il, 'mpp')}{_e(il.capitalize())}<small>{len(fs)}</small></button>"
                           for il, fs in par_model.items())
                 + "</div>" + f"<div class='astuce'>{_e(t['glisse']) if peut_regler else ''}</div>")

    if long_:
        tete = f"<span class='sur'>{jours[0].strftime('%d/%m')} → {jours[-1].strftime('%d/%m')}</span>"
    else:
        tete = "<span class='tete'>" + "".join(
            f"<i class='{'auj' if j == auj else ''}' title='{j.strftime('%d/%m')}'>{j.day}</i>" for j in jours) + "</span>"

    def th(cle: str, lib: str, bulle: str = "") -> str:
        return (f"<th class='{'tri' if cle == 'posting' else ''}' title='{_e(bulle)}'>"
                f"<button type='button' data-tri='{cle}'>{_e(lib)}</button></th>")

    corps = (
        "".join([tuiles("", tri["fiches"])] + [tuiles(m, fs) for m, fs in par_model.items()])
        + f"<div class='outils'><div class='pills'><span class='lib'>{_e(t['vue'])}</span>"
        + "".join(f"<button type='button' data-vue-b='{v}'{' class=on' if v == 'comptes' else ''}>{_e(t['vues'][v])}</button>" for v in VUES)
        + f"</div><div class='pills'><span class='lib'>{_e(t['classer'])}</span>"
        + "".join(f"<button type='button' data-tri='{k}'{' class=on' if k == 'posting' else ''}>{_e(t['tris'][k])}</button>" for k in TRIS)
        # #jb-main-pane : la grille des lignes de comptes de Virtual Assistants
        # n'est déclarée que sous ce bloc (accounts_ui.css).
        + "</div></div><div id='jb-main-pane'><div class='cadre'><table class='suivi'><thead><tr>"
        f"<th class='g fixe'>{_e(t['va'])}</th>" + th("presence", t["presence"], t["b_presence"])
        + th("comptes", t["comptes"], t["b_comptes"]) + f"<th>{_e(t['posts_compte'])}</th>"
        + th("posting", t["note"], t["b_note"]) + th("subs", t["subs"]) + th("clics", t["clics"])
        + f"<th>{tete}</th></tr></thead>{sections}</table></div></div>"
    ) if par_model else f"<p class='sous'>{_e(t['rien'])}</p>"

    if d["dernier_releve"]:
        q = _dt.datetime.fromtimestamp(d["dernier_releve"], _PARIS).strftime("%d/%m %Hh%M")
        notes = [_e(t["releve"].format(q=q))]
    else:
        notes = [_e(t["aucun_releve"])]
    if membres is None:
        notes.append(f"<span class='alerte'>{_e(t['serveur_ko'])}</span>")
    else:
        notes.append(_e(t["cachees"]))
    if tri["hors"]:
        liste = ", ".join(f"{f['va']} ({f['identite'].capitalize()}, {len(f['comptes'])})" for f in tri["hors"])
        notes.append(f"<span class='alerte'>{_e(t['hors'].format(l=liste))}</span>")
    if subs_en_cours:
        notes.append(f"<span class='alerte'>{_e(t['subs_attente'])}</span>")
    if periode == "aujourdhui":
        notes.append(_e(t["auj_juge"]))
    dates = (t["du_au_tout"] if du is None else du.strftime("%d/%m") if du == au else
             t["du_au"].format(a=du.strftime("%d/%m"), b=au.strftime("%d/%m")))
    v, o = round(reg["vert"] * 100), round(reg["orange"] * 100)

    return (
        f"<!doctype html><html lang='{_e(langue)}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='robots' content='noindex'><meta name='color-scheme' content='dark'>"
        f"<title>{_e(t['titre'])} · POLE IG FR</title><style>{css_va}{_CSS}</style></head>"
        "<body data-vue='comptes'>"
        f"<div class='marque'>{_e(t['marque'])}</div><div class='haut'><h1>{_e(t['titre'])}</h1>"
        f"<a class='retour' href='/'>{_e(t['retour'])}</a></div>"
        f"<p class='sous'>{_e(t['obj'].format(obj=obj))}</p>"
        + (f"<div class='msg{' ko' if message_ko else ''}'>{_e(message)}</div>" if message else "")
        + "<div class='pills'>"
        + "".join(f"<a href='/suivi-posting?p={p}'{' class=on aria-current=page' if p == periode else ''}>{_e(t['p'][p])}</a>" for p in PERIODES)
        + f"<span class='dates'>{_e(dates)}</span></div>"
        + barre + corps
        + "<div class='notes'>" + "".join(f"<span>{x}</span>" for x in notes) + "</div>"
        + (f"<form class='regle' method='post' action='/suivi-posting/reglage'>"
           f"<label for='pm'>{_e(t['min_label'])}</label><select id='pm' name='posts_min'>"
           + "".join(f"<option value='{i}'{' selected' if i == reg['posts_min'] else ''}>{i}</option>"
                     for i in range(1, POSTS_MIN_MAX + 1))
           + f"</select><button>{_e(t['enregistrer'])}</button></form>" if peut_regler else "")
        + f"<details class='legende'><summary>{_e(t['comment'])}</summary>"
        f"<span class='pt vert' style='margin-left:0'></span>≥ {v} %<span class='pt orange'></span>≥ {o} %"
        f"<span class='pt rouge'></span>&lt; {o} %<span class='pt gris'></span>{_e(t['gris'])}"
        f"<br>{_e(t['legende'].format(obj=obj, w=d['warmup'], m=reg['posts_min']))}</details>"
        + js_va + "<script>" + _JS + "</script></body></html>"
    )
