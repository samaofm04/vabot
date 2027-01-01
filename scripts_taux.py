"""Taux d'achat de l'IA dans Scripts. Les compteurs restent en mémoire."""
from __future__ import annotations

import calendar
import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import onlychat_mcp as oc

_PARIS = ZoneInfo("Europe/Paris")
_JOUR = timedelta(days=1)
_SEMAINE = 7 * _JOUR
_LOG = logging.getLogger(__name__)
_DUREE = 600
_CACHE = {}
_EN_COURS = set()
_VERROU = threading.Lock()
# Les lectures de l'écran passent par le même limiteur OnlyChat. On laisse
# de la place pour les clics même si plusieurs models sont ouvertes ensemble.
_FILS = ThreadPoolExecutor(max_workers=3, thread_name_prefix="scripts-taux")


def periodes(choix, debut="", fin="", maintenant=None):
    """Jours civils inclus. Un dimanche de changement d'heure ne fait pas 24 h."""
    jour = (maintenant or datetime.now(_PARIS)).astimezone(_PARIS).date()
    lundi = jour - jour.weekday() * _JOUR
    semaines = [(lundi - i * _SEMAINE, lundi - i * _SEMAINE + 6 * _JOUR) for i in range(7, -1, -1)]
    if choix == "mois":
        a = jour.replace(day=1)
        b = jour.replace(day=calendar.monthrange(jour.year, jour.month)[1])
        avant = a - _JOUR
        precedente = (avant.replace(day=1), avant)
    else:
        if choix in ("semaine", "derniere"):
            a, b = semaines[-1 if choix == "semaine" else -2]
        elif choix == "dates":
            a, b = date.fromisoformat(debut), date.fromisoformat(fin)
            if a.isoformat() != debut or b.isoformat() != fin or not 0 <= (b - a).days < 366:
                raise ValueError
        else:
            raise ValueError
        precedente = (a - (b - a) - _JOUR, a - _JOUR)
    return (a, b), precedente, semaines


def _nombre(d, nom):
    v = d.get(nom) if isinstance(d, dict) else None
    if isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 16:
        v = int(v)
    if type(v) not in (int, float) or not 0 <= v <= 2**53 - 1 or int(v) != v:
        raise ValueError(nom)
    return int(v)


def _bilan(offres, achats):
    if achats > offres:
        raise ValueError("achats supérieurs aux offres")
    return {"offres": offres, "achats": achats, "taux": 100 * achats / offres if offres else None}


def _contenu(d, *noms):
    # Ne pas prendre la première liste venue : elle peut porter les jours
    # ou les chatteurs et non le total des ventes de l'IA.
    while isinstance(d, dict) and "aiOffersSent" not in d:
        suite = next((d[n] for n in (*noms, "data", "result") if isinstance(d.get(n), (dict, list))), None)
        if suite is None:
            break
        d = suite
    return d


def _global(d):
    d = _contenu(d, "stats", "totals")
    if isinstance(d, list) and len(d) == 1:
        d = d[0]
    bilan = _bilan(_nombre(d, "aiOffersSent"), _nombre(d, "aiOffersPaid"))
    # Les deux compteurs donnent la précision nécessaire pour l'évolution.
    # unlockRatio peut être arrondi et exprimé en fraction ou en pourcentage.
    if bilan["offres"]:
        ratio = d.get("unlockRatio")
        try:
            r = float(ratio)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("unlockRatio") from None
        if (isinstance(ratio, bool) or not 0 <= r <= 100
                or not any(math.isclose(x, bilan["taux"], abs_tol=0.5) for x in (r, 100 * r))):
            raise ValueError("unlockRatio incohérent")
    return bilan


def _scripts(d):
    lignes = _contenu(d, "scripts", "scriptStats", "stats", "items", "results")
    if not isinstance(lignes, list):
        raise ValueError("liste des scripts")
    bilans = {}
    for s in lignes:
        # Sur le vrai compte (01/01), l'identifiant du script s'appelle
        # canonicalScriptId : sans lui, toute la colonne restait vide.
        ident = (s.get("canonicalScriptId") or s.get("scriptId") or s.get("id")) if isinstance(s, dict) else None
        if type(ident) not in (int, str) or not ident:
            _LOG.warning("get_script_stats : script sans identifiant")
            continue
        ident = str(ident)
        try:
            if ident in bilans:
                raise ValueError("identifiant en double")
            etapes = s.get("steps", s.get("stepStats"))
            if not isinstance(etapes, list) or not etapes:
                raise ValueError("steps")
            offres = achats = 0
            for e in etapes:
                # OnlyChat compte aussi les étapes gratuites comme payées.
                # Si le prix manque, retirer l'étape fausserait le script entier.
                if _nombre(e, "price") > 0:
                    n = _nombre(e, "messagesSent")
                    p = _nombre(e, "paidCount")
                    if p > n:
                        raise ValueError("paidCount supérieur à messagesSent")
                    offres += n
                    achats += p
            bilans[ident] = _bilan(offres, achats)
        except ValueError as ex:
            _LOG.warning("get_script_stats : script sans chiffre (%s)", ex)
            bilans[ident] = None
    return bilans


def _charger(cle):
    createur, plateforme, outil, (a, b) = cle
    resultat = None
    try:
        reponse = oc.appeler(outil, {"creatorIds": [createur], "platform": plateforme,
                                    "startDate": a.isoformat(), "endDate": b.isoformat(), "timezone": _PARIS.key})
        try:
            resultat = _global(reponse) if outil == "get_stats" else _scripts(reponse)
        except ValueError as ex:
            _LOG.warning("%s : réponse incomplète (%s)", outil, ex)
    except Exception as ex:
        # Une erreur distante peut répéter une adresse ou un secret.
        _LOG.warning("%s : lecture impossible (%s)", outil, type(ex).__name__)
    finally:
        with _VERROU:
            _CACHE[cle] = (time.monotonic(), resultat)
            _EN_COURS.remove(cle)


def _demander(cles):
    # Une semaine peut être à la fois sur la carte, dans la courbe et
    # demandée dans un autre onglet. Une seule lecture, y compris en panne.
    with _VERROU:
        maintenant = time.monotonic()
        for k, (instant, _) in list(_CACHE.items()):
            if maintenant - instant >= _DUREE:
                del _CACHE[k]
        lus = {k: _CACHE[k][1] for k in cles if k in _CACHE}
        nouveaux = [k for k in cles if k not in lus and k not in _EN_COURS]
        _EN_COURS.update(nouveaux)
    for k in nouveaux:
        _FILS.submit(_charger, k)
    return lus


def lire(cle, args):
    import scripts_site as site

    try:
        periode, avant, semaines = periodes(args.get("periode", "semaine"), args.get("debut", ""), args.get("fin", ""))
    except (ValueError, OverflowError):
        raise site.Refus("Dates invalides (366 jours maximum).") from None

    # /etat vient de résoudre les comptes. model() pourrait relancer
    # list_creators dans le fil Flask, sous le verrou de cette autre lecture.
    connus = site._CACHE.get("createurs", (0, []))[1] if oc.cles() else []
    m = next((x for x in site.models(connus) if x["cle"] == cle), None)
    if not m:
        raise site.Refus("Model inconnue.")
    objectif = 15 if m["plateforme"] == "mym" else None
    if not m["onlychat"] or not m["oc"]:
        return {"objectif": objectif, "en_cours": False, "scripts": {}}

    compte = m["oc"], m["plateforme"]
    stats = {p: (*compte, "get_stats", p) for p in (periode, avant, *reversed(semaines))}
    scripts = (*compte, "get_script_stats", periode)
    cles = list(dict.fromkeys([stats[periode], scripts, *stats.values()]))
    lus = _demander(cles)

    def carte(p):
        return {"debut": p[0].isoformat(), "fin": p[1].isoformat(), "attente": stats[p] not in lus,
                "bilan": lus.get(stats[p])}

    actuel, precedent = carte(periode), carte(avant)
    x, y = ((c["bilan"] or {}).get("taux") for c in (actuel, precedent))
    # Un script supprimé ou simplement homonyme n'hérite jamais d'un taux.
    par_script = {}
    if lus.get(scripts) is not None:
        manquants = 0
        for s in site.lire(cle)["scripts"].values():
            if s.get("oc_id") and not s.get("absent") and not s.get("prive"):
                ident = str(s["oc_id"])
                manquants += ident not in lus[scripts]
                par_script[s["cle"]] = lus[scripts].get(ident)
        if manquants and len(lus) == len(cles):
            _LOG.warning("get_script_stats : %d script(s) relié(s) sans ligne dans la réponse", manquants)
    return {"objectif": objectif, "en_cours": len(lus) < len(cles), "periode": actuel, "precedente": precedent,
            "evolution": x - y if x is not None and y is not None else None,
            "semaines": [carte(p) for p in semaines], "scripts": par_script, "attente_scripts": scripts not in lus}
