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
# Une coupure d'une seconde laissait « Pas de chiffre » dix minutes.
_DUREE_ECHEC = 60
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


def _bilan_onlyfans(ratio, scripts):
    if ratio is None or scripts is None:
        return None
    _, _, offres = scripts
    if offres is None:
        return None
    # La somme des paidCount est plus basse sur OnlyFans. Garder le taux
    # fourni, même après l'arrondi du nombre d'achats.
    return {"offres": offres, "achats": round(ratio * offres), "taux": 100 * ratio if offres else None}


def _contenu(d, *noms, champ="aiOffersSent"):
    # Ne pas prendre la première liste venue : elle peut porter les jours
    # ou les chatteurs et non le total des ventes de l'IA.
    while isinstance(d, dict) and champ not in d:
        suite = next((d[n] for n in (*noms, "data", "result") if isinstance(d.get(n), (dict, list))), None)
        if suite is None:
            break
        d = suite
    return d


def _ratio(d):
    ratio = d.get("unlockRatio") if isinstance(d, dict) else None
    try:
        r = float(ratio)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("unlockRatio") from None
    if isinstance(ratio, bool) or not 0 <= r <= 100:
        raise ValueError("unlockRatio incohérent")
    return r


def _global(d, onlyfans=False):
    d = _contenu(d, "stats", "totals", champ="unlockRatio" if onlyfans else "aiOffersSent")
    if isinstance(d, list) and len(d) == 1:
        d = d[0]
    if onlyfans:
        r = _ratio(d)
        if r > 1:
            raise ValueError("unlockRatio hors de [0, 1]")
        return r
    bilan = _bilan(_nombre(d, "aiOffersSent"), _nombre(d, "aiOffersPaid"))
    # Les deux compteurs donnent la précision nécessaire pour l'évolution.
    # unlockRatio peut être arrondi et exprimé en fraction ou en pourcentage.
    if bilan["offres"]:
        r = _ratio(d)
        if not any(math.isclose(x, bilan["taux"], abs_tol=0.5) for x in (r, 100 * r)):
            raise ValueError("unlockRatio incohérent")
    return bilan


def _prix(e, onlyfans):
    if not onlyfans:
        return _nombre(e, "price")
    prix = e.get("price") if isinstance(e, dict) else None
    if type(prix) not in (int, float) or not 0 <= prix < math.inf:
        raise ValueError("price")
    return prix


def _scripts(d, details=None, *, offres_onlyfans=None):
    lignes = _contenu(d, "scripts", "scriptStats", "stats", "items", "results")
    if not isinstance(lignes, list):
        raise ValueError("liste des scripts")
    onlyfans = offres_onlyfans is not None
    bilans = {}
    for s in lignes:
        if onlyfans:
            # Ne jamais donner un total partiel si une ligne est illisible.
            offres_onlyfans.append(None)
        # Sur le vrai compte (01/01), l'identifiant du script s'appelle
        # canonicalScriptId : sans lui, toute la colonne restait vide.
        ident = (s.get("canonicalScriptId") or s.get("scriptId") or s.get("id")) if isinstance(s, dict) else None
        if type(ident) not in (int, str) or not ident:
            _LOG.warning("get_script_stats : script sans identifiant")
            if details is not None:
                # Une ligne illisible pourrait appartenir à un script manquant.
                details[None] = None
            continue
        ident = str(ident)
        try:
            if ident in bilans:
                raise ValueError("identifiant en double")
            etapes = s.get("steps", s.get("stepStats"))
            if not isinstance(etapes, list) or not etapes:
                raise ValueError("steps")
            # OnlyChat compte aussi les étapes gratuites comme payées.
            payantes = [(e, _nombre(e, "messagesSent")) for e in etapes if _prix(e, onlyfans) > 0]
            total = sum(n for _, n in payantes)
            if onlyfans:
                # Sur OnlyFans, le total ne dépend d'aucun paidCount.
                offres_onlyfans[-1] = total
            achats = 0
            for e, n in payantes:
                p = _nombre(e, "paidCount")
                if p > n:
                    raise ValueError("paidCount supérieur à messagesSent")
                achats += p
            bilans[ident] = _bilan(total, achats)
        except ValueError as ex:
            _LOG.warning("get_script_stats : script sans chiffre (%s)", ex)
            bilans[ident] = None
        if details is not None:
            details[ident] = None
            if bilans[ident] is not None:
                try:
                    details[ident] = _etapes(etapes, onlyfans)
                except ValueError as ex:
                    # Les envois gratuits et l'ordre n'entrent pas dans le taux.
                    _LOG.warning("get_script_stats : étapes illisibles (%s)", ex)
    return bilans


def _etapes(etapes, onlyfans=False):
    mesures = []
    for e in etapes:
        prix = _prix(e, onlyfans)
        mesures.append({"id": str(e.get("stepId") or ""), "numero": _nombre(e, "order") + 1,
                        "prix": prix, "envois": _nombre(e, "messagesSent"),
                        "achats": _nombre(e, "paidCount") if prix else 0})
    mesures.sort(key=lambda e: e["numero"])
    if len({e["numero"] for e in mesures}) != len(mesures):
        raise ValueError("order en double")
    return mesures


def blocages(scripts, details, objectif):
    """Classe les étapes de la période, sans modifier la fiche ni les mesures en cache."""
    faibles, chutes, peu, succes, inconnus, ecarts = [], [], [], [], [], []
    # MYM (le seul à avoir un objectif) donne des centimes, OnlyFans des unités.
    plancher = 5 if objectif is None else 500
    for s in scripts:
        if not s.get("actif"):
            continue
        cle, ident = s["cle"], str(s["oc_id"])
        etapes = details.get(ident, None if None in details else [])
        if etapes is None:
            inconnus.append({"cle": cle})
            continue
        if not any(e["envois"] for e in etapes):
            peu.append({"cle": cle, "code": "jamais"})
            continue

        # L'éditeur numérote les étapes dans l'ordre local. Une version en
        # préparation peut déjà avoir déplacé ou retiré une étape d'OnlyChat.
        ids = {i: str(e.get("id") or "") for i, e in enumerate(s.get("etapes", []), 1)}
        decalage = len(ids) != len(etapes) or any(not e["id"] or ids.get(e["numero"]) != e["id"] for e in etapes)
        if decalage:
            ecarts.append(cle)
        payantes = [e for e in etapes if e["prix"]]
        if not payantes:
            peu.append({"cle": cle, "code": "sans_offre"})
            continue
        premiere = payantes[0]
        suite = [e["envois"] for e in etapes if e["numero"] <= premiere["numero"]]
        if etapes[0]["numero"] == 1 and suite[0] >= 20 and 100 * suite[-1] < 60 * suite[0]:
            chutes.append({"cle": cle, "code": "chute", "suite": suite, "perdus": suite[0] - suite[-1],
                           "numero": premiere["numero"], "onlychat": decalage})
        for e in payantes:
            n, p = e["envois"], e["achats"]
            ligne = {"cle": cle, "numero": e["numero"], "onlychat": decalage, "premiere": e is premiere,
                     "offres": n, "achats": p}
            if n < 10:
                if n or e is premiere:
                    peu.append(dict(ligne, code="peu"))
            elif not p or (objectif is not None and 100 * p < objectif * n):
                faibles.append(dict(ligne, code="prix" if e["prix"] > plancher else "message"))
            elif objectif is not None and 100 * p >= 40 * n:
                succes.append(dict(ligne, code="hausse"))

    faibles.sort(key=lambda x: (x["achats"] / x["offres"], -x["offres"]))
    chutes.sort(key=lambda x: -x["perdus"])
    return {"priorites": faibles + chutes, "attendre": peu, "marche": succes, "inconnus": inconnus}, ecarts


def _charger(cle):
    createur, plateforme, outil, (a, b) = cle
    onlyfans = plateforme == "onlyfans"
    resultat = None
    try:
        reponse = oc.appeler(outil, {"creatorIds": [createur], "platform": plateforme,
                                    "startDate": a.isoformat(), "endDate": b.isoformat(), "timezone": _PARIS.key})
        try:
            if outil == "get_stats":
                resultat = _global(reponse, onlyfans)
            else:
                details = {}
                offres = [] if onlyfans else None
                bilans = _scripts(reponse, details, offres_onlyfans=offres)
                total = sum(offres) if onlyfans and None not in offres else None
                resultat = bilans, details, total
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
        for k, (instant, v) in list(_CACHE.items()):
            if maintenant - instant >= (_DUREE_ECHEC if v is None else _DUREE):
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
        return {"objectif": objectif, "en_cours": False, "scripts": {}, "blocages": None}

    compte = m["oc"], m["plateforme"]
    onlyfans = m["plateforme"] == "onlyfans"
    stats = {p: (*compte, "get_stats", p) for p in (periode, avant, *reversed(semaines))}
    scripts = {p: (*compte, "get_script_stats", p) for p in stats}
    cles = []
    for p in stats:
        cles.append(stats[p])
        if onlyfans or p == periode:
            cles.append(scripts[p])
    lus = _demander(cles)

    def carte(p):
        attente = stats[p] not in lus or (onlyfans and scripts[p] not in lus)
        bilan = lus.get(stats[p])
        if onlyfans:
            bilan = _bilan_onlyfans(bilan, lus.get(scripts[p]))
        return {"debut": p[0].isoformat(), "fin": p[1].isoformat(), "attente": attente, "bilan": bilan}

    actuel, precedent = carte(periode), carte(avant)
    x, y = ((c["bilan"] or {}).get("taux") for c in (actuel, precedent))
    # Un script supprimé ou simplement homonyme n'hérite jamais d'un taux.
    par_script, diagnostic = {}, None
    if lus.get(scripts[periode]) is not None:
        bilans, details, _ = lus[scripts[periode]]
        relies = [s for s in site.lire(cle)["scripts"].values()
                  if s.get("oc_id") and not s.get("absent") and not s.get("prive")]
        par_script = {s["cle"]: bilans.get(str(s["oc_id"])) for s in relies}
        diagnostic, ecarts = blocages(relies, details, objectif)
        if len(lus) == len(cles):
            manquants = sum(str(s["oc_id"]) not in bilans for s in relies)
            if manquants:
                _LOG.warning("get_script_stats : %d script(s) relié(s) sans ligne dans la réponse", manquants)
            for k in ecarts:
                _LOG.warning("get_script_stats : étapes différentes du site pour %s, numéros OnlyChat conservés", k)
    return {"objectif": objectif, "en_cours": len(lus) < len(cles), "periode": actuel, "precedente": precedent,
            "evolution": x - y if x is not None and y is not None else None,
            "semaines": [carte(p) for p in semaines], "scripts": par_script, "attente_scripts": scripts[periode] not in lus,
            "blocages": diagnostic}
