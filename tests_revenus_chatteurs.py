# -*- coding: utf-8 -*-
"""tests_revenus_chatteurs.py — la liste des chatteurs de « Revenus chatteurs ».

Lancer :  python tests_revenus_chatteurs.py       (depuis le dossier bot/)

AUCUN RESEAU, AUCUNE ECRITURE DANS data/ : l'API MyPuls est bouchonnee, et le
programme se place dans un dossier temporaire avant de monter l'application —
la fiche des chatteurs (le Discord relie) s'ecrit donc la-bas, jamais dans le
vrai data/. Ne pas lancer dans /opt/va-bot pour autant : voir CLAUDE.md.

Ce que ce fichier garde :
  - la periode d'avant : une quinzaine se compare a la quinzaine d'avant, pas
    aux 15 jours glissants (un jour manquait, tous les % sortaient trop hauts) ;
  - les messages : si MyPuls ignorait le filtre par compte, la somme serait
    multipliee par le nombre de comptes sans une erreur — on doit le VOIR ;
  - une vente sans chatteur retrouve sa ligne (elle disparaissait au filtre) ;
  - relier un Discord est refuse a un role restreint ;
  - le JavaScript rendu passe `node --check` (une apostrophe mal placee casse
    le script de la page entiere, en silence).

Avec MAQUETTE_SORTIE=/chemin/page.html, la page rendue est aussi ecrite la,
complement compris, pour la regarder dans un navigateur.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

import mypuls                      # noqa: E402
import revenus_chatteurs as rc     # noqa: E402

FAILS, OKS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label
          + (("  [%s]" % (detail,)) if detail != "" and not cond else ""))


# ============================================================ jeu d'essai
COMPTES = {"Lolatacrush": 1116, "Emmabrn": 1733, "Amelia": 3106, "Lola ღ": 3673, "Lia": 3992}
_PLATEFORMES = {1116: "mym", 1733: "mym", 3106: "onlyfans", 3673: "onlyfans", 3992: "onlyfans"}
_N = [0]


def _v(compte, chatteur, uid, montant, devise, genre, quand):
    _N[0] += 1
    return {"creator": compte, "attributed_user": chatteur, "attributed_user_id": uid,
            "fan": "fan%d" % _N[0], "amount": montant,
            "net": round(montant * (0.8 if devise == "USD" else 1), 2),
            "currency": devise, "kind": genre, "type": "", "date": quand, "payment_id": _N[0]}


VENTES = {
    "2026-11-01": [
        _v("Lolatacrush", "moyle@example.com", 1, 100, "EUR", "ppv", "2026-11-03T10:00:00+01:00"),
        _v("Lolatacrush", "moyle@example.com", 1, 50, "EUR", "tip", "2026-11-04T21:00:00+01:00"),
        _v("Lolatacrush", "Tsiry", 2, 40, "EUR", "ppv", "2026-11-05T03:00:00+01:00"),
        _v("Lolatacrush", "", None, 15.33, "EUR", "tip", "2026-11-06T12:00:00+01:00"),
        _v("Lolatacrush", "mazid", 4, 20, "EUR", "ppv", "2026-11-06T13:00:00+01:00"),
        _v("Emmabrn", "Tsiry", 2, 60, "EUR", "tip", "2026-11-07T15:00:00+01:00"),
        _v("Amelia", "Baadooo", 3, 200, "USD", "ppv", "2026-11-08T16:00:00+01:00"),
        _v("Amelia", "Ivan", 5, 120, "USD", "ppv", "2026-11-09T09:00:00+01:00"),
        _v("Lola ღ", "mazid", 4, 30, "USD", "tip", "2026-11-10T22:00:00+01:00"),
        _v("Lola ღ", "mazid", 4, 50, "USD", "ppv", "2026-11-11T23:30:00+01:00"),
        _v("Lola ღ", "Baadooo", 3, 80, "USD", "ppv", "2026-11-12T11:00:00+01:00"),
        _v("Lia", "", None, 300, "USD", "ppv", "2026-11-13T18:00:00+01:00"),
    ],
    "2026-10-16": [
        _v("Lolatacrush", "moyle@example.com", 1, 80, "EUR", "ppv", "2026-10-20T10:30:00+02:00"),
        _v("Lolatacrush", "moyle@example.com", 1, 20, "EUR", "tip", "2026-10-21T21:10:00+02:00"),
        _v("Lolatacrush", "Tsiry", 2, 100, "EUR", "ppv", "2026-10-22T04:00:00+02:00"),
        _v("Amelia", "Baadooo", 3, 100, "USD", "ppv", "2026-10-23T16:00:00+02:00"),
        _v("Lola ღ", "mazid", 4, 10, "USD", "tip", "2026-10-24T22:00:00+02:00"),
    ],
}
MESSAGES = {
    "2026-11-01": {
        "1116": {"moyle@example.com": (500, 20), "Tsiry": (300, 10), "mazid": (50, 2)},
        "1733": {"Tsiry": (200, 5)},
        "3106": {"Baadooo": (400, 30), "Ivan": (100, 8)},
        "3673": {"mazid": (250, 9), "Baadooo": (150, 12)},
        "3992": {},
    },
    "2026-10-16": {
        "1116": {"moyle@example.com": (600, 25), "Tsiry": (250, 12)},
        "1733": {}, "3106": {"Baadooo": (500, 20)}, "3673": {"mazid": (100, 3)}, "3992": {},
    },
}


def _stats_messages(debut, fin, creator="all", _ignorer_le_filtre=False):
    jour = str(debut)[:10]
    par_compte = MESSAGES.get(jour, {})
    if creator == "all" or _ignorer_le_filtre:
        somme = {}
        for lignes in par_compte.values():
            for nom, (m, e) in lignes.items():
                a = somme.setdefault(nom, [0, 0])
                a[0] += m
                a[1] += e
        lignes = {k: tuple(v) for k, v in somme.items()}
    else:
        lignes = par_compte.get(str(creator), {})
    return {"ok": True, "par_chatteur": [
        {"user": nom, "total_messages": m, "ppv_messages": e, "ppv_sold": 0, "distinct_fans": 1, "total_words": 1}
        for nom, (m, e) in lignes.items()], "non_attribues": 0}


RELEVE_INFLOWW_VIDE = {"transactions": [], "creatrices": [], "erreurs": [], "a_rattacher": [],
                       "a_classer": [], "exclues": 0, "ecartees": 0,
                       "hors_messagerie": {"nb": 0, "montant": 0.0}, "depuis": ""}


def _vi(model, chatteur, montant, genre, quand, cle):
    """Une vente Infloww telle que revenus_infloww.ventes_chatteurs la rend."""
    return {"creator": model, "chatter": chatteur, "fan": "fan-ifw", "amount": montant,
            "net_apres_frais": round(montant * 0.8, 2), "currency": "USD",
            "type": {"ppv": "Média privé", "tip": "Pourboires"}[genre], "date": quand, "context": "",
            "payment_id": "infloww:%s" % cle, "attributed_user_id": None, "source": "infloww"}


# Du 01 au 15/11 : Emy (ancien compte MyPuls 3352) et Luna (aucun compte MyPuls).
RELEVE_INFLOWW = dict(
    RELEVE_INFLOWW_VIDE,
    transactions=[
        _vi("Emy", "Francis", 100.0, "ppv", "2026-11-03T15:00:00+01:00", "a"),
        _vi("Emy", "Francis", 20.0, "tip", "2026-11-04T21:30:00+01:00", "b"),
        _vi("Emy", "", 9.0, "ppv", "2026-11-05T04:00:00+01:00", "c"),
        _vi("LunaW", "Kei", 50.0, "ppv", "2026-11-06T09:00:00+01:00", "d"),
        _vi("LunaW", "mazid", 10.0, "ppv", "2026-11-07T09:00:00+01:00", "e"),
    ],
    creatrices=[{"nom": "Emy", "id_mypuls": 3352, "id_infloww": "111", "pseudo_of": "emy.brw", "segment": "of_us", "nb": 3, "brut": 129.0},
                {"nom": "LunaW", "id_mypuls": None, "id_infloww": "222", "pseudo_of": "lunawdiference", "segment": "of_us", "nb": 2, "brut": 60.0}],
    a_rattacher=["Lia"], exclues=1, hors_messagerie={"nb": 2, "montant": 35.0})


class Bouchon:
    """Toutes les portes de MyPuls que la page et le complement empruntent."""

    NOMS = ("is_configured", "fetch_team_stats", "api_team_money", "api_team_messages_stats",
            "api_users", "list_creators", "api_creators_cached", "get_eur_usd_rate")

    def __init__(self, messages=_stats_messages, infloww=None):
        self.messages = messages
        # AUCUN RESEAU : sans ce bouchon, la page lirait le VRAI Infloww (la
        # cle du poste est reelle) et les vraies ventes du jour s'ajouteraient
        # au jeu d'essai. Par defaut Infloww n'apporte rien ; un cas qui veut
        # des ventes Infloww passe son releve.
        self.infloww = infloww

    def __enter__(self):
        self._sauve = {n: getattr(mypuls, n) for n in self.NOMS}
        self._sauve_infloww = rc._lire_infloww
        rc._lire_infloww = lambda debut, fin, noms_vus: dict(
            self.infloww if self.infloww is not None else RELEVE_INFLOWW_VIDE)
        # ... ni sa liste de creatrices, ni ses messages par model (complement)
        import infloww as _inf
        import revenus_infloww as _ri
        self._sauve_inf = (_inf.creatrices, _ri.messages_models)
        _inf.creatrices = lambda: []
        _ri.messages_models = lambda lues, a, b: {"lignes": [], "erreurs": []}
        mypuls.is_configured = lambda: True
        mypuls.api_team_money = lambda start, end, *a, **k: {
            "ok": True, "ventes": VENTES.get(str(start)[:10], []), "pages": 1,
            "total_annonce": len(VENTES.get(str(start)[:10], [])), "tronque": False}
        mypuls.api_team_messages_stats = self.messages
        mypuls.fetch_team_stats = lambda start_date="", end_date="", use_cache=True: \
            mypuls._team_stats_par_api(start_date, end_date)
        mypuls.api_users = lambda: {"ok": True, "membres": [
            {"user_id": 1, "is_active_now": True, "last_activity_at": "2026-11-18T00:42:26+01:00"},
            {"user_id": 3, "is_active_now": False, "last_activity_at": "2026-11-17T21:05:19+01:00"}]}
        mypuls.list_creators = lambda force_refresh=False: {"ok": True, "creators": dict(COMPTES)}
        mypuls.api_creators_cached = lambda force=False: [
            {"id": cid, "pseudo": nom, "platform": _PLATEFORMES[cid], "active": True}
            for nom, cid in COMPTES.items()]
        mypuls.get_eur_usd_rate = lambda force_refresh=False: {
            "rate": 1.10, "date": "2026-11-17", "source": "ecb", "cached_age_h": 1}
        rc.vider_cache()
        return self

    def __exit__(self, *a):
        for n, f in self._sauve.items():
            setattr(mypuls, n, f)
        rc._lire_infloww = self._sauve_infloww
        import infloww as _inf
        import revenus_infloww as _ri
        _inf.creatrices, _ri.messages_models = self._sauve_inf
        rc.vider_cache()
        return False


# =============================================================== le module
def test_periode():
    print("\n--- la periode d'avant ---")
    P = rc.periode_precedente
    check("1-15 novembre -> 16-31 octobre (la quinzaine d'avant, pas 15 jours glissants)",
          P("2026-11-01", "2026-11-15") == ("2026-10-16", "2026-10-31"), P("2026-11-01", "2026-11-15"))
    check("16-30 novembre -> 1-15 novembre",
          P("2026-11-16", "2026-11-30") == ("2026-11-01", "2026-11-15"), P("2026-11-16", "2026-11-30"))
    check("1-15 mars -> 16-28 fevrier (mois court)",
          P("2026-03-01", "2026-03-15") == ("2026-02-16", "2026-02-28"), P("2026-03-01", "2026-03-15"))
    check("1-15 janvier -> 16-31 decembre de l'annee d'avant",
          P("2027-01-01", "2027-01-15") == ("2026-12-16", "2026-12-31"), P("2027-01-01", "2027-01-15"))
    check("un mois entier -> le mois d'avant",
          P("2026-11-01", "2026-11-30") == ("2026-10-01", "2026-10-31"), P("2026-11-01", "2026-11-30"))
    check("7 jours quelconques -> les 7 jours juste avant",
          P("2026-11-12", "2026-11-18") == ("2026-11-05", "2026-11-11"), P("2026-11-12", "2026-11-18"))
    check("un seul jour -> la veille",
          P("2026-11-18", "2026-11-18") == ("2026-11-17", "2026-11-17"), P("2026-11-18", "2026-11-18"))
    check("les shifts : 3 h -> 2h-8h, 23 h et 1 h -> 20h-2h, heure illisible -> aucun",
          [rc.creneau(h) for h in (3, 9, 15, 23, 1, -1)] == [0, 1, 2, 3, 3, -1],
          [rc.creneau(h) for h in (3, 9, 15, 23, 1, -1)])


def test_agregat():
    print("\n--- les ventes de la periode d'avant, resserrees ---")
    with Bouchon():
        ventes = mypuls.fetch_team_stats("2026-10-16", "2026-10-31")["transactions"]
        lignes = rc.agreger_ventes(ventes)
    par = {(l[0], l[1], l[2]): l for l in lignes}
    check("une ligne par (chatteur, model, shift) : 5 ventes -> 5 lignes", len(lignes) == 5, len(lignes))
    m = par.get(("moyle@example.com", "Lolatacrush", 1))
    check("PPV de 10 h 30 : shift 8h-14h, en euros, compte comme 1 PPV debloque",
          bool(m) and m[3] == 0 and m[4] == 80 and m[5] == 80 and m[6] == 0 and m[7] == 1, m)
    m = par.get(("moyle@example.com", "Lolatacrush", 3))
    check("pourboire de 21 h 10 : shift 20h-2h, range en tips", bool(m) and m[4] == 20 and m[5] == 0 and m[6] == 20, m)
    m = par.get(("baadooo", "Amelia", 2))
    check("vente OnlyFans : marquee en dollars", bool(m) and m[3] == 1 and m[4] == 100, m)
    sans = rc.agreger_ventes([{"chatter": "", "creator": "Lia", "amount": 9, "currency": "USD",
                               "type": "Média privé", "date": "2026-10-20T10:00:00+02:00"}])
    check("une vente sans chatteur porte le nom de SA ligne (pas une cle vide)",
          sans and sans[0][0] == rc.SANS_CHATTEUR.lower(), sans)
    check("un montant illisible n'emporte pas les autres ventes",
          len(rc.agreger_ventes([{"chatter": "a", "creator": "c", "amount": "abc", "type": "PPV", "date": ""},
                                 {"chatter": "a", "creator": "c", "amount": 5, "type": "PPV", "date": ""}])) == 1)


def test_messages():
    print("\n--- messages et PPV envoyes, compte par compte ---")
    with Bouchon():
        r = rc.messages("2026-11-01", "2026-11-15", COMPTES)
    par = {(l[0], l[1]): l for l in r["lignes"]}
    check("le detail par compte recoupe le total : il est garde", r["par_compte"] is True and not r["erreurs"], r)
    check("mazid : 50 messages sur le compte MYM, 250 sur le compte OnlyFans",
          par.get(("mazid", "Lolatacrush"), [0, 0, 0])[2] == 50 and par.get(("mazid", "Lola ღ"), [0, 0, 0])[2] == 250, par)
    with Bouchon(messages=lambda d, f, creator="all": _stats_messages(d, f, creator, _ignorer_le_filtre=True)):
        r = rc.messages("2026-11-01", "2026-11-15", COMPTES)
    check("MyPuls ignore le filtre par compte : la somme gonflee n'est PAS affichee",
          r["par_compte"] is False and all(l[1] == "*" for l in r["lignes"]), r["lignes"][:3])
    check("... et c'est dit, avec les deux chiffres", any("ne recoupe pas" in e for e in r["notes"]), r["notes"])
    check("... comme un constat, pas une panne : la reponse sera gardee, sans rappeler MyPuls a chaque page",
          r["erreurs"] == [], r["erreurs"])
    with Bouchon():
        r = rc.messages("2026-11-01", "2026-11-15", {})
    check("liste des comptes vide : total tous comptes, et c'est dit",
          r["par_compte"] is False and any("liste des comptes" in e for e in r["erreurs"]), r["erreurs"])
    check("... le total rendu est le vrai (moyle : 500, pas 5 fois 500)",
          {l[0]: l[2] for l in r["lignes"]}.get("moyle@example.com") == 500, r["lignes"])
    with Bouchon(messages=lambda d, f, creator="all": {"ok": False, "error": "Quota MyPuls atteint (429)"}):
        r = rc.messages("2026-11-01", "2026-11-15", COMPTES)
    check("l'appel echoue : aucune ligne, et l'erreur est nommee",
          r["lignes"] == [] and any("429" in e for e in r["erreurs"]), r)
    appels = []

    def un_compte_refuse(d, f, creator="all"):
        appels.append(str(creator))
        if str(creator) == "1733":
            return {"ok": False, "error": "Quota MyPuls atteint (429)"}
        return _stats_messages(d, f, creator)
    with Bouchon(messages=un_compte_refuse):
        r = rc.messages("2026-11-01", "2026-11-15", COMPTES)
    check("un compte refuse : on n'insiste pas sur les suivants (pas de rafale), et c'est dit UNE fois",
          appels == ["all", "1116", "1733"] and len(r["erreurs"]) == 1 and "Emmabrn" in r["erreurs"][0], (appels, r["erreurs"]))
    check("... le total tous comptes est affiche a la place", r["par_compte"] is False and all(l[1] == "*" for l in r["lignes"]))
    appels.clear()
    with Bouchon(messages=lambda d, f, creator="all": (appels.append(str(creator)), _stats_messages(d, f, creator))[1]):
        rc.messages("2026-11-01", "2026-11-15", COMPTES)
        n = len(appels)
        rc.messages("2026-11-01", "2026-11-15", COMPTES)
    check("les messages d'un compte sont gardes en memoire : aucun nouvel appel a la deuxieme lecture",
          n == 6 and len(appels) == 6, appels)


def test_cles_et_repli():
    print("\n--- MyPuls qui flanche : les cles et les derniers chiffres lus ---")
    sauve = (mypuls._cles_brutes, mypuls.api_configured, mypuls._make_session)
    maintenant = time.time()
    cles = [{"id": "saine", "token": "t1", "html_suite": 0},
            {"id": "ecartee", "token": "t2", "html_suite": 3, "html_ts": maintenant},
            {"id": "reessayee", "token": "t3", "html_suite": 4, "html_ts": maintenant - mypuls.PAUSE_HTML_S - 5},
            {"id": "ancienne", "token": "t4", "html_suite": 3}]
    try:
        mypuls._cles_brutes = lambda: cles
        tirees = {mypuls._cle_disponible()[0] for _ in range(60)}
        check("une cle qui vient de rendre 3 pages d'affilee est ecartee",
              "ecartee" not in tirees and "saine" in tirees, tirees)
        check("... mais REESSAYEE au bout de 10 minutes (avant : ecartee pour toujours, 8 cles sur 11 le 18/11/2026)",
              "reessayee" in tirees and "ancienne" in tirees, tirees)
    finally:
        mypuls._cles_brutes = sauve[0]

    with Bouchon() as b:
        vraie = b._sauve["fetch_team_stats"]
        try:
            mypuls.api_configured = lambda: True
            mypuls._make_session = lambda: None
            mypuls._STATS_CACHE.clear()
            r = vraie("2026-11-01", "2026-11-15", use_cache=True)
            check("lecture normale : 12 ventes, rien de perime", r.get("ok") and len(r["transactions"]) == 12 and "perime" not in r)
            mypuls.api_team_money = lambda *a, **k: {"ok": False, "error": "Réponse non-JSON"}
            for v in mypuls._STATS_CACHE.values():
                v["ts"] = 1.0
            r = vraie("2026-11-01", "2026-11-15", use_cache=True)
            check("MyPuls ne repond plus : les derniers chiffres lus sont resservis, pas une page d'erreur",
                  r.get("ok") is True and len(r["transactions"]) == 12 and isinstance(r.get("perime"), dict), r.get("error"))
            check("... avec l'heure de lecture et la VRAIE cause (l'API), pas « format de page inattendu »",
                  r["perime"].get("lu_a") == 1.0 and "API MyPuls indisponible (Réponse non-JSON)" in r["perime"].get("erreur", ""),
                  r.get("perime"))
            r = vraie("2026-09-01", "2026-09-15", use_cache=True)
            check("une periode jamais lue : erreur nette, avec la vraie cause, rien d'invente",
                  r.get("ok") is False and "API MyPuls indisponible" in (r.get("error") or ""), r)
        finally:
            mypuls.api_configured, mypuls._make_session = sauve[1], sauve[2]
            mypuls._STATS_CACHE.clear()


def test_longues_periodes():
    print("\n--- « Tout » et « Année » : MyPuls refuse plus de 92 jours ---")
    T = mypuls.tranches_api
    check("15 jours : une seule tranche, l'appel part tel quel", T("2026-11-01", "2026-11-15") == [("2026-11-01", "2026-11-15")])
    tr = T("2026-01-01", "2026-11-18")
    check("l'annee (322 jours) : 4 tranches de 90 jours au plus, de la plus recente a la plus ancienne",
          len(tr) == 4 and tr[0] == ("2026-08-21", "2026-11-18") and tr[-1][0] == "2026-01-01", tr)
    from datetime import date as _d
    check("... sans trou ni chevauchement",
          all((_d.fromisoformat(tr[i][0]) - _d.fromisoformat(tr[i + 1][1])).days == 1 for i in range(len(tr) - 1))
          and all((_d.fromisoformat(f) - _d.fromisoformat(d)).days <= 89 for d, f in tr), tr)
    sauve = (mypuls._api_team_money_tranche, mypuls._api_team_messages_stats_tranche)
    appels = []

    def fausse_tranche(start, end, *a, **k):
        appels.append((start, end))
        if (_d.fromisoformat(end) - _d.fromisoformat(start)).days > 91:
            return {"ok": False, "error": "HTTP 400 : Period too large (max 92 days)."}
        # des ventes seulement depuis juin 2026
        lot = [{"creator": "Lola", "attributed_user": "moyle", "amount": 10, "currency": "EUR", "kind": "ppv",
                "date": end + "T10:00:00+01:00"}] if end >= "2026-06-01" else []
        return {"ok": True, "ventes": lot, "pages": 1, "total_annonce": len(lot), "tronque": False}
    try:
        mypuls._api_team_money_tranche = fausse_tranche
        r = mypuls.api_team_money("1970-01-01", "2026-11-18")
        check("« Tout » (depuis 1970) : lu par tranches, aucune ne depasse 92 jours, pas d'erreur",
              r.get("ok") is True and len(r["ventes"]) >= 2, (r.get("ok"), r.get("error")))
        check("... et la lecture s'arrete apres six mois sans vente, au lieu de remonter 230 tranches jusqu'en 1970",
              len(appels) <= 6 and "lecture arrêtée" in (r.get("arret") or ""), (len(appels), r.get("arret")))
        # Le 18/11, l'ecran disait « aucune vente sur 180 jours avant le
        # 2023-12-05 » alors que le trou constate COMMENCAIT a cette date.
        check("... et la phrase borne le trou constate par ses deux dates, a la francaise",
              (r.get("arret") or "").startswith("aucune vente du 24/11/2025 au 22/05/2026 (180 jours)"),
              r.get("arret"))
        appels.clear()
        r = mypuls.api_team_money("2026-11-01", "2026-11-15")
        check("une periode courte : un seul appel, comme avant", len(appels) == 1 and r.get("ok"), appels)
        mypuls._api_team_money_tranche = lambda s, e, *a, **k: (
            {"ok": False, "error": "Quota MyPuls atteint (429)"} if e < "2026-08-21" else fausse_tranche(s, e))
        r = mypuls.api_team_money("2026-01-01", "2026-11-18")
        check("une tranche refusee : la lecture echoue en le disant, pas de total ampute presente comme entier",
              r.get("ok") is False and "429" in (r.get("error") or "") and "ventes du" in (r.get("error") or ""), r.get("error"))
        mypuls._api_team_messages_stats_tranche = lambda s, e, creator="all": {
            "ok": True, "non_attribues": 1,
            "par_chatteur": [{"user": "Moyle", "total_messages": 100, "ppv_messages": 4, "ppv_sold": 1,
                              "distinct_fans": 10, "total_words": 500}]}
        r = mypuls.api_team_messages_stats("2026-01-01", "2026-11-18")
        check("messages sur une longue periode : additionnes tranche par tranche (4 x 100)",
              r.get("ok") and r["par_chatteur"][0]["total_messages"] == 400 and r["par_chatteur"][0]["ppv_messages"] == 16
              and r.get("fans_approximatifs") is True, r)
    finally:
        mypuls._api_team_money_tranche, mypuls._api_team_messages_stats_tranche = sauve
    c = rc.complement("2026-01-01", "2026-11-18", COMPTES)
    check("le complement d'une longue periode : pas de comparaison, et c'est dit (aucun appel a MyPuls)",
          c.get("ok") is True and c.get("ventes_avant") is None and c.get("avant") is None
          and any("90 jours" in n for n in c.get("notes") or []), c.get("notes"))


def test_comptes():
    print("\n--- la liste des comptes ---")
    with Bouchon():
        check("par l'API : les 5 comptes, avec leur identifiant", rc.comptes() == COMPTES, rc.comptes())
        # Le cas constate en ligne le 18/11/2026 : la lecture par cookie rend vide.
        mypuls.list_creators = lambda force_refresh=False: {"ok": False, "error": "cookie"}
        check("la lecture par cookie echoue : la liste vient quand meme de l'API", rc.comptes() == COMPTES, rc.comptes())
        mypuls.list_creators = lambda force_refresh=False: {"ok": True, "creators": {"Ancienne": 7}}
        mypuls.api_creators_cached = lambda force=False: (_ for _ in ()).throw(RuntimeError("API en panne"))
        check("l'API echoue : la lecture par cookie complete", rc.comptes() == {"Ancienne": 7}, rc.comptes())


def test_quinzaines():
    """La preparation d'avance vise les memes dates que les raccourcis, et la
    section se remplace sur place (22/12/2026)."""
    from datetime import date as _d
    import revenus_ui
    check("quinzaine : 2e moitie du mois, et la precedente",
          rc.quinzaines(_d(2026, 12, 22)) == [("2026-12-16", "2026-12-31"), ("2026-12-01", "2026-12-15")])
    check("quinzaine : au 1er janvier, la precedente est en decembre",
          rc.quinzaines(_d(2027, 1, 1)) == [("2027-01-01", "2027-01-15"), ("2026-12-16", "2026-12-31")])
    vus, garde = [], (rc.stats_equipe, rc.complement, rc.comptes)
    try:
        rc.stats_equipe = lambda d, f, use_cache=True: {"ok": True, "transactions": []}
        rc.comptes = lambda: {}
        rc.complement = lambda d, f, c, v=None, frais=False: vus.append((d, f, frais)) or {"erreurs": []}
        rc.prechauffer(_d(2026, 12, 22))
    finally:
        rc.stats_equipe, rc.complement, rc.comptes = garde
    check("preparation d'avance : les deux quinzaines, puis hier et 7 j",
          vus == [("2026-12-16", "2026-12-31", True), ("2026-12-01", "2026-12-15", True),
                  ("2026-12-21", "2026-12-21", True), ("2026-12-16", "2026-12-22", True)])
    check("changement sur place : l'ancien graphique est oublie (sinon messages et PPV restent en points)",
          "window.__mypulsChart = null" in revenus_ui.DEBUT_SCRIPTS
          and "window.mpRefreshRevenueChart = null" in revenus_ui.DEBUT_SCRIPTS)
    check("changement sur place : le script est pose, et sa fin aussi",
          "mpAllerPeriode" in revenus_ui.DEBUT_SCRIPTS and "__mpFinScripts" in revenus_ui.FIN_SCRIPTS)


def test_complement():
    print("\n--- le complement lu apres la page ---")
    with Bouchon():
        ventes = mypuls.fetch_team_stats("2026-11-01", "2026-11-15")["transactions"]
        c = rc.complement("2026-11-01", "2026-11-15", COMPTES, ventes)
        check("reponse entiere, sans erreur", c.get("ok") is True and c.get("erreurs") == [], c.get("erreurs"))
        check("compare a la quinzaine d'avant", c.get("avant") == ["2026-10-16", "2026-10-31"], c.get("avant"))
        check("les frais envoyes sont ceux du tableau de bord (OF 20 %, MYM 26 %)",
              c.get("frais") == {"of": 0.20, "mym": 0.26}, c.get("frais"))
        check("presence : moyle en ligne, Baadooo vu le 17/11, Tsiry sans fiche d'equipe -> absent",
              c["presence"].get("moyle@example.com", [None])[0] is True
              and c["presence"].get("baadooo", [None])[0] is False and "tsiry" not in c["presence"], c["presence"])
        appels = []
        vraie = mypuls.api_users
        mypuls.api_users = lambda: (appels.append(1), vraie())[1]
        rc.complement("2026-11-01", "2026-11-15", COMPTES, ventes)
        check("une reponse saine est gardee en memoire : pas de second aller-retour", appels == [], appels)
    with Bouchon(messages=lambda d, f, creator="all": {"ok": False, "error": "Quota MyPuls atteint (429)"}):
        ventes = mypuls.fetch_team_stats("2026-11-01", "2026-11-15")["transactions"]
        c = rc.complement("2026-11-01", "2026-11-15", COMPTES, ventes)
        check("messages en panne : la reponse reste ok, les ventes d'avant sont la",
              c.get("ok") is True and c.get("ventes_avant") and c.get("messages") is None, c.get("messages"))
        check("... l'erreur est remontee", any("429" in e for e in c.get("erreurs") or []), c.get("erreurs"))
        appels = []
        mypuls.api_users = lambda: (appels.append(1), {"ok": True, "membres": []})[1]
        rc.complement("2026-11-01", "2026-11-15", COMPTES, ventes)
        check("une reponse amputee n'est PAS gardee : la suivante retente", appels == [1], appels)
    check("periode illisible : refus net, pas d'exception",
          rc.complement("hier", "demain", COMPTES).get("ok") is False)


def test_messages_models():
    """Messages et PPV envoyes par model chez Infloww (21/12/2026 : l'Unlock
    ratio restait vide alors qu'Infloww les donne, par model)."""
    print("\n--- Infloww : messages et PPV envoyes par model ---")
    import datetime as dt
    import infloww
    import revenus_infloww as ri
    sauve = (infloww.configure, infloww.creatrices, infloww._aujourdhui, infloww._avec_cache, infloww._get)
    appels = []

    def get(chemin, p):
        appels.append((chemin, p["creatorIds"], p["startTime"], p["endTime"]))
        if "panne" in p["creatorIds"]:
            raise infloww.ErreurInfloww("HTTP 403")
        # rendu par platformPid, compteurs en TEXTE comme chez Infloww
        return {"data": {"list": [{"platformPid": "P-emy", "messagesSent": "100", "ppvsSent": "10"},
                                  {"platformPid": "P-luna", "messagesSent": "50", "ppvsSent": "4"},
                                  {"platformPid": "P-autre", "messagesSent": "999", "ppvsSent": "99"}]}}
    try:
        infloww.configure = lambda: True
        infloww.creatrices = lambda: [{"id": "emy", "platformPid": "P-emy"}, {"id": "luna", "platformPid": "P-luna"},
                                      {"id": "panne", "platformPid": "P-panne"}]
        infloww._aujourdhui = lambda: dt.date(2026, 12, 21)
        infloww._avec_cache = lambda cle, fab, duree=0: (fab(), 0.0)
        infloww._get = get
        lues = [{"nom": "Emy", "id_infloww": "emy"}, {"nom": "LunaW", "id_infloww": "luna"}]
        r = ri.messages_models(lues, dt.date(2026, 11, 1), dt.date(2026, 12, 31))
        check("par model, relie par platformPid ; une model non demandee n'est pas comptee",
              r["erreurs"] == [] and [x[0] for x in r["lignes"]] == ["Emy", "LunaW"], r)
        check("... decoupe en tranches de 31 jours, la fin bornee a aujourd'hui",
              [(a[2], a[3]) for a in appels] == [("2026-11-01", "2026-12-01"), ("2026-12-02", "2026-12-21")]
              and all(a[0] == "/v1/creator-report/chat-summary" for a in appels), appels)
        check("... les tranches s'additionnent (2 x 100 messages, 2 x 10 PPV)",
              r["lignes"][0] == ["Emy", 200, 20] and r["lignes"][1] == ["LunaW", 100, 8], r["lignes"])
        p = ri.messages_models(lues + [{"nom": "X", "id_infloww": "panne"}], dt.date(2026, 12, 1), dt.date(2026, 12, 10))
        check("une requete refusee : rien du tout, et l'erreur est dite (un taux sur la moitie serait faux)",
              p["lignes"] == [] and p["erreurs"] and "403" in p["erreurs"][0], p)
        check("aucune model Infloww lue : aucun appel", ri.messages_models([], dt.date(2026, 12, 1), dt.date(2026, 12, 10))
              == {"lignes": [], "erreurs": []})
    finally:
        infloww.configure, infloww.creatrices, infloww._aujourdhui, infloww._avec_cache, infloww._get = sauve

    # un compte MyPuls SANS messages MyPuls (Lia, 21/12/2026) : complete par Infloww
    sauve2 = (infloww.configure, infloww.creatrices)
    try:
        infloww.configure = lambda: True
        infloww.creatrices = lambda: [{"id": "lia", "name": "Lia", "nickName": "Lia ᢉ𐭩"},
                                      {"id": "emy", "name": "Emy", "nickName": "Emy ♡"}]
        comptes = {"Lia ᢉ𐭩": 3992, "Lola ღ": 3673, "Emy": 1}
        a = rc.models_a_completer(comptes, [["moyle", "Lola ღ", 10, 2]], [{"nom": "Emy", "id_infloww": "emy"}])
        check("Lia sans messages MyPuls : reprise chez Infloww sous son nom MyPuls ; Emy deja lue, Lola sans match",
              a == [{"nom": "Lia ᢉ𐭩", "id_infloww": "lia"}], a)
        b = rc.models_a_completer(comptes, [["x", "Lia ᢉ𐭩", 5, 1]], [])
        check("... Lia AVEC des messages MyPuls : jamais deux fois (Emy, sans messages ni lecture Infloww, l'est)",
              b == [{"nom": "Emy", "id_infloww": "emy"}], b)
        check("... messages « tous comptes » ou absents : rien",
              rc.models_a_completer(comptes, [["x", "*", 5, 1]], []) == [] and rc.models_a_completer(comptes, None, []) == [])
    finally:
        infloww.configure, infloww.creatrices = sauve2

    # le complement les porte, pour la periode et pour celle d'avant
    vrai_stats, vrai_mm = rc.stats_equipe, ri.messages_models
    try:
        with Bouchon():
            base = rc.stats_equipe
            rc.stats_equipe = lambda d, f, use_cache=True: dict(
                base(d, f, use_cache=use_cache), infloww={"creatrices": [{"nom": "Emy", "id_infloww": "emy"}]})
            vus = []
            ri.messages_models = lambda lues, a, b: (vus.append((tuple(c["nom"] for c in lues), a.isoformat())),
                                                     {"lignes": [["Emy", 300, 30]], "erreurs": []})[1]
            ventes = mypuls.fetch_team_stats("2026-12-01", "2026-12-15")["transactions"]
            c = rc.complement("2026-12-01", "2026-12-15", COMPTES, ventes)
            check("complement : messages_models et messages_models_avant, lus pour les models Infloww",
                  c.get("messages_models") == [["Emy", 300, 30]] and c.get("messages_models_avant") == [["Emy", 300, 30]]
                  and sorted(vus) == [(("Emy",), "2026-11-16"), (("Emy",), "2026-12-01")], (c.get("messages_models"), vus))
    finally:
        rc.stats_equipe, ri.messages_models = vrai_stats, vrai_mm


def test_anglais(tmp):
    """La page en anglais (21/12/2026 : « le site est en anglais, pas de
    francais ») : revenus_en.js traduit ce que les scripts ecrivent."""
    print("\n--- la page en anglais ---")
    from pathlib import Path
    import revenus_ui
    page = revenus_ui.render_revenus_ui({})
    check("le traducteur est pose apres les trois scripts de la page",
          "mpTraduireEn" in page and page.index("mpTraduireEn") > page.index("mpRevenueBase"))
    node = shutil.which("node")
    if not node:
        check("node absent : traduction non verifiee", False)
        return
    essai = r"""
global.document = {cookie: process.argv[3] || '', getElementById: () => null};
global.window = {};
require(process.argv[2]);
const t = window.mpTraduireEn;
if (!t) { console.log(JSON.stringify({fr: true})); process.exit(0); }
const e = ['Ventes des chatteurs', '4 modèles affichés', 'vu le 21/12 09:24', 'Moyle', 'Emy', '$434.52',
           'Relié à Moyle 14-20 ( EMMA ) mym · photo à jour.', 'Le petit % compare au 07/12/2026 → 13/12/2026.'];
const r = e.map(t);
console.log(JSON.stringify({r, re: r.map(x => x === null ? null : t(x))}));
"""
    f = Path(tmp) / "essai_en.js"
    f.write_text(essai, encoding="utf-8")
    chemin = str(Path(revenus_ui.__file__).resolve().parent / "revenus_en.js")
    out = json.loads(subprocess.run([node, str(f), chemin], capture_output=True, text=True).stdout)
    r = out["r"]
    check("libelles, nombres et dates traduits ; les noms et montants jamais touches",
          r == ["Chatter sales", "4 models shown", "seen 12/21 09:24", None, None, None,
                "Linked to Moyle 14-20 ( EMMA ) mym · photo up to date.",
                "The small % compares with 07/12/2026 → 13/12/2026."], r)
    check("... un texte traduit ne se retraduit pas (pas de boucle avec l'observateur)",
          all(x is None or x == y for x, y in zip(out["re"], r)), out["re"])
    fr = json.loads(subprocess.run([node, str(f), chemin, "va_lang=fr"], capture_output=True, text=True).stdout)
    check("en francais (cookie va_lang=fr) : rien n'est traduit", fr == {"fr": True}, fr)


# ================================================================ le site
def _scripts(html):
    """Les <script> rendus, sans ceux qui ne sont pas du JavaScript."""
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        attrs, corps = m.group(1), m.group(2)
        if "src=" in attrs or not corps.strip():
            continue
        if re.search(r"type=['\"]?(application/(ld\+)?json|text/template|text/plain)", attrs, re.I):
            continue
        yield corps


class _Membre:
    def __init__(self, uid, name, nick=""):
        self.id, self.name, self.global_name, self.display_name, self.nick, self.bot = uid, name, "", nick or name, nick, False
        self.display_avatar = type("A", (), {"url": "https://cdn.discordapp.com/avatars/%d/x.png?size=1024" % uid})()


class _Serveur:
    def __init__(self, gid, name, membres):
        self.id, self.name, self.members = gid, name, membres


def test_debloques_par_chatteur():
    """21/12/2026 : « 95,1 % — 369 sur 388 PPV », « litteralement impossible ».
    Les achats de PPV sans chatteur (messages de masse, automatismes) comptaient
    face aux seuls PPV envoyes en conversation : LexieW 70 pour 72."""
    print("\n== Unlock ratio : PPV debloques par un chatteur seulement")
    import datetime as dt
    import infloww
    import revenus_infloww as ri
    t = lambda jour, h=12: int(dt.datetime(2026, 12, jour, h, tzinfo=dt.timezone.utc).timestamp() * 1000)
    lignes = [
        {"id": "1", "t": t(17), "type": "Messages", "statut": "done", "devise": "USD", "employe": "e1"},
        {"id": "1", "t": t(17), "type": "Messages", "statut": "done", "devise": "USD", "employe": "e1"},   # doublon
        {"id": "2", "t": t(18), "type": "Messages", "statut": "done", "devise": "USD", "employe": ""},     # masse
        {"id": "3", "t": t(18), "type": "Messages", "statut": "undo", "devise": "USD", "employe": "e1"},   # annule
        {"id": "4", "t": t(18), "type": "Tips", "statut": "done", "devise": "USD", "employe": "e1"},       # pourboire
        {"id": "5", "t": t(25), "type": "Messages", "statut": "done", "devise": "USD", "employe": "e2"},   # hors periode
        {"id": "6", "t": t(19), "type": "Messages", "statut": "done", "devise": "USD", "employe": "e2"},
    ]
    sauve = (infloww.configure, infloww._aujourdhui, ri._tranche_perf)
    try:
        infloww.configure = lambda: True
        infloww._aujourdhui = lambda: dt.date(2026, 12, 21)
        ri._tranche_perf = lambda cid, a, b: {"l": lignes if cid == "lia" else []}
        r = ri.debloques_attribues([{"nom": "Lia ᢉ𐭩", "id_infloww": "lia"}],
                                   dt.date(2026, 12, 16), dt.date(2026, 12, 21))
        check("Infloww : 2 PPV debloques par un chatteur (doublon, masse, annule, pourboire, hors periode ecartes)",
              r == {"lignes": [["Lia ᢉ𐭩", 2]], "erreurs": []}, r)
        ri._tranche_perf = lambda cid, a, b: (_ for _ in ()).throw(infloww.ErreurInfloww("429"))
        r = ri.debloques_attribues([{"nom": "Lia ᢉ𐭩", "id_infloww": "lia"}],
                                   dt.date(2026, 12, 16), dt.date(2026, 12, 21))
        check("... une tranche illisible : rien, et une erreur dite (pas un taux sur la moitie)",
              r["lignes"] == [] and r["erreurs"], r)
    finally:
        infloww.configure, infloww._aujourdhui, ri._tranche_perf = sauve

    # le navigateur : le meme calcul que la page, sur des ventes donnees
    noeud = shutil.which("node")
    ui_js = (ICI / "revenus_ui.js").read_text(encoding="utf-8")
    m = re.search(r"  function modelsAvecEnvois\(\) \{.*?\n  function debloquesConnus\(\) \{.*?\n  \}\n", ui_js, re.S)
    check("navigateur : debloquesConnus est dans revenus_ui.js", bool(m))
    if not (m and noeud):
        return
    essai = """
var window = {__mpExcluded: new Set(), __mpCryptoData: {'(non attribué)': {non_attribue: true}}};
var complement = {messages: [['moyle', 'Lola', 100, 20]],
                  messages_models: [['LexieW', 900, 72], ['Lia', 3000, 157]],
                  debloques_models: [['Lia', 71]]};
var ventes = [];
function vend(c, h, n) { for (var i = 0; i < n; i++) ventes.push({c: c, h: h, k: 'p'}); }
vend('LexieW', 'chatteurA', 28); vend('LexieW', '(non attribué)', 42);
vend('Lia', '(non attribué)', 154); vend('Lola', 'moyle', 5); vend('Inconnue', 'chatteurB', 9);
ventes.push({c: 'LexieW', h: 'chatteurA', k: 't'});
function transactions() { return ventes.filter(function (t) { return !window.__mpExcluded.has(t.c); }); }
""" + m.group(0) + """
var a = debloquesConnus();
window.__mpExcluded = new Set(['Lia']);
var b = debloquesConnus();
console.log(JSON.stringify([a, b]));
"""
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "taux.js"
        f.write_text(essai, encoding="utf-8")
        sortie = subprocess.run([noeud, str(f)], capture_output=True, text=True)
    check("navigateur : 28 (LexieW) + 71 (Lia, par Infloww) + 5 (Lola) = 104 par un chatteur ; "
          "42 + 83 sans chatteur et 9 sur une model aux envois inconnus restent hors du taux ; "
          "Lia filtree : ni ses 71 ni ses ventes",
          sortie.stdout.strip() == '[{"np":104,"sans":134},{"np":33,"sans":51}]', sortie.stdout + sortie.stderr)


class _Bot:
    def __init__(self, serveurs, pret=True):
        self.guilds, self._pret = serveurs, pret

    def is_ready(self):
        return self._pret


def test_deux_bots():
    print("\n--- un pseudo Discord se cherche chez les DEUX bots ---")
    import web_upload as w
    sauve = (w._BOT_REF, w._BOT_ADMIN_REF)
    commun = _Serveur(1, "Va IG", [_Membre(10, "abdoul_9684")])
    chatteurs = _Serveur(2, "Youlab Chatting", [_Membre(20, "ba_doo", "BA DOO OF 14 20H")])
    try:
        w._BOT_REF, w._BOT_ADMIN_REF = _Bot([commun]), None
        w._DISCORD_RESOLVE_CACHE.clear()
        check("bot principal seul : « ba_doo » introuvable (le cas du 18/11/2026)",
              w._resolve_discord_user_by_handle("ba_doo") is None)
        w._BOT_ADMIN_REF = _Bot([commun, chatteurs])
        w._DISCORD_RESOLVE_CACHE.clear()
        info = w._resolve_discord_user_by_handle("ba_doo") or {}
        check("le bot admin voit le serveur des chatteurs : « ba_doo » est trouve, avec sa photo en 128 px",
              info.get("username") == "ba_doo" and "size=128" in (info.get("avatar_url") or ""), info)
        check("un serveur vu par les deux bots n'est compte qu'une fois",
              [g.name for g in w._guildes_des_bots()] == ["Va IG", "Youlab Chatting"],
              [g.name for g in w._guildes_des_bots()])
        options, nb, _ = w._membres_discord_pour_liste("")
        check("la liste a choisir propose les membres des deux bots", nb == 2 and "value='ba_doo'" in options, (nb, options))
        d = w._discord_du_chatteur("inconnu99")
        check("pseudo introuvable : la reponse dit sur quels serveurs on a cherche",
              d["trouve"] is False and d["verifiable"] is True and d["serveurs"] == ["Va IG", "Youlab Chatting"], d)
        w._BOT_ADMIN_REF = _Bot([chatteurs], pret=False)
        w._DISCORD_RESOLVE_CACHE.clear()
        check("un bot pas pret ne compte pas : il n'a rien regarde",
              [g.name for g in w._guildes_des_bots()] == ["Va IG"] and w._resolve_discord_user_by_handle("ba_doo") is None)
        # Le serveur de chatting : reconnu par son nom, jamais par un prefixe.
        w._BOT_REF, w._BOT_ADMIN_REF = _Bot([commun, _Serveur(3, "YouLab AGENCY THREADS", [_Membre(30, "va_threads")])]), None
        check("aucun bot sur le serveur de chatting : il n'est pas reconnu (« ... THREADS » n'est pas lui)",
              w._guilde_chatteurs() == "", w._guilde_chatteurs())
        w._BOT_ADMIN_REF = _Bot([_Serveur(4, "YouLab  Agency", [_Membre(20, "ba_doo")])])
        check("un bot le voit : son nom exact est rendu, quelle que soit la casse",
              w._guilde_chatteurs() == "YouLab  Agency", w._guilde_chatteurs())
        options, nb, _ = w._membres_discord_pour_liste(w._guilde_chatteurs())
        check("... et sa liste ne contient QUE ses membres (pas les VA des autres serveurs)",
              nb == 1 and "value='ba_doo'" in options and "abdoul_9684" not in options and "va_threads" not in options, options)
        w._BOT_REF, w._BOT_ADMIN_REF = None, None
        check("aucun bot : rien n'est verifiable, on n'accuse personne",
              w._discord_observable() is False and w._discord_du_chatteur("ba_doo")["verifiable"] is False)
    finally:
        w._BOT_REF, w._BOT_ADMIN_REF = sauve
        w._DISCORD_RESOLVE_CACHE.clear()


def test_identifiant(tmp):
    print("\n--- relier par l'IDENTIFIANT Discord (sans serveur commun) ---")
    import verif_discord
    import web_upload as w
    sauve = (w._BOT_REF, w._BOT_ADMIN_REF, verif_discord.api, mypuls.DATA_DIR, mypuls.CHATTERS_FILE)
    mypuls.DATA_DIR = pathlib.Path(tmp) / "data_id"
    mypuls.CHATTERS_FILE = mypuls.DATA_DIR / "mypuls_chatters.json"
    appels = []
    connus = {"1551685501927424071": {"id": "1551685501927424071", "username": "ba_doo",
                                      "global_name": "BA DOO OF 14 20H", "avatar": "abc123"},
              "222222222222222222": {"id": "222222222222222222", "username": "sans_photo",
                                     "global_name": None, "avatar": None}}

    def faux_api(methode, chemin, **kw):
        appels.append((methode, chemin))
        uid = chemin.rsplit("/", 1)[-1]
        return (200, connus[uid]) if uid in connus else (404, {"message": "Unknown User"})
    try:
        # Le cas du 18/11/2026 : aucun bot ne partage de serveur avec le chatteur.
        w._BOT_REF, w._BOT_ADMIN_REF = _Bot([_Serveur(1, "Va IG", [_Membre(10, "abdoul_9684")])]), None
        verif_discord.api = faux_api
        check("17 a 20 chiffres = un identifiant ; un pseudo, meme en chiffres courts, n'en est pas un",
              w._est_identifiant_discord("1551685501927424071") and not w._est_identifiant_discord("ba_doo")
              and not w._est_identifiant_discord("12345"))
        check("pendant le rendu de la page : AUCUNE lecture chez Discord",
              w._discord_du_chatteur("1551685501927424071")["trouve"] is False and appels == [], appels)
        etat = w._relier_discord_du_chatteur("Baadooo", "1551685501927424071")
        check("en reliant : la photo et le nom viennent de Discord, sans serveur commun",
              etat["trouve"] and etat["par_id"] and etat["affiche"] == "BA DOO OF 14 20H"
              and etat["avatar"] == "https://cdn.discordapp.com/avatars/1551685501927424071/abc123.png?size=128", etat)
        fiche = mypuls.get_chatter_discord_fiche("Baadooo")
        check("... et ils sont retenus sur la fiche", fiche["avatar"].endswith("abc123.png?size=128") and fiche["maj"] > 0, fiche)
        appels.clear()
        rendu = w._discord_du_chatteur(fiche["discord"], fiche)
        check("au rendu suivant : la photo retenue est servie, toujours sans lecture chez Discord",
              rendu["trouve"] and rendu["avatar"] == fiche["avatar"] and appels == [], (rendu, appels))
        etat = w._relier_discord_du_chatteur("Ivan", "222222222222222222")
        check("un compte sans photo recoit la pastille par defaut de Discord",
              etat["trouve"] and "/embed/avatars/" in etat["avatar"] and etat["affiche"] == "sans_photo", etat)
        etat = w._relier_discord_du_chatteur("Tsiry", "999999999999999999")
        check("identifiant inconnu : dit introuvable, apres verification",
              etat["trouve"] is False and etat["verifiable"] is True and etat["par_id"] is True, etat)
        appels.clear()
        check("la reverification du jour ne relit pas ce qui vient d'etre verifie",
              w._rafraichir_discord_des_chatteurs(["Baadooo", "Ivan", "Tsiry", ""]) == {} and appels == [], appels)
        # Le lendemain : la fiche a plus de 24 h.
        data = mypuls._load_chatters()
        data["baadooo"]["discord_maj"] = 1.0
        mypuls._save_chatters(data)
        connus["1551685501927424071"]["avatar"] = "nouvelle"
        maj = w._rafraichir_discord_des_chatteurs(["Baadooo", "Ivan"])
        check("... mais reprend une fiche de plus de 24 h, et sa nouvelle photo",
              list(maj) == ["Baadooo"] and maj["Baadooo"]["avatar"].endswith("nouvelle.png?size=128")
              and len(appels) == 1, (maj, appels))
        # Un chatteur relie par identifiant AVANT cette version : rien de retenu.
        mypuls.set_discord("Vieux", "1551685501927424071")
        check("un identifiant saisi sans verification retenue : pas dit introuvable, il sera verifie",
              w._discord_du_chatteur("1551685501927424071", mypuls.get_chatter_discord_fiche("Vieux"))["verifiable"] is False)
        check("... et la reverification le prend en charge",
              "Vieux" in w._rafraichir_discord_des_chatteurs(["Vieux"]))
        mypuls.set_discord("Baadooo", "autre_pseudo")
        check("changer de Discord oublie la photo de l'ancien",
              mypuls.get_chatter_discord_fiche("Baadooo") == {"discord": "autre_pseudo", "avatar": "", "nom": "", "maj": 0.0},
              mypuls.get_chatter_discord_fiche("Baadooo"))
    finally:
        (w._BOT_REF, w._BOT_ADMIN_REF, verif_discord.api, mypuls.DATA_DIR, mypuls.CHATTERS_FILE) = sauve
        w._DISCORD_RESOLVE_CACHE.clear()


def test_chatting_par_rest(tmp):
    print("\n--- le serveur de chatting lu par un bot SANS programme ---")
    import verif_discord
    import web_upload as w
    sauve = (w._BOT_REF, w._BOT_ADMIN_REF, verif_discord.bots, verif_discord._http, mypuls.DATA_DIR, mypuls.CHATTERS_FILE)
    mypuls.DATA_DIR = pathlib.Path(tmp) / "data_rest"
    mypuls.CHATTERS_FILE = mypuls.DATA_DIR / "mypuls_chatters.json"
    appels = []
    serveurs = [{"id": "1", "name": "Va IG"}, {"id": "2", "name": "YouLab AGENCY THREADS"}]
    membres = [
        {"user": {"id": "111111111111111111", "username": "tsiry0403", "global_name": "Tsiry", "avatar": "h1"}, "nick": "Tsiry 02-08 / mercredi"},
        {"user": {"id": "222222222222222222", "username": "ba_doo", "global_name": None, "avatar": None}, "nick": None},
        {"user": {"id": "333333333333333333", "username": "un_bot", "bot": True}},
    ]

    def faux_http(bot, methode, chemin, **kw):
        appels.append(chemin)
        if chemin == "/users/@me/guilds":
            return 200, list(serveurs)
        if chemin.startswith("/guilds/9/members"):
            return 200, list(membres)
        return 404, {}

    def remise_a_zero():
        w._CHATTING_REST.update({"serveur": None, "serveur_ts": 0.0, "membres": None, "membres_ts": 0.0})
        w._DISCORD_RESOLVE_CACHE.clear()
        appels.clear()
    try:
        w._BOT_REF, w._BOT_ADMIN_REF = _Bot([_Serveur(1, "Va IG", [_Membre(10, "abdoul_9684")])]), None
        verif_discord.bots = lambda: [{"id": "siri", "nom": "Siri", "app_id": "1552153790701117480", "pret": True}]
        verif_discord._http = faux_http
        remise_a_zero()
        check("aucun bot sur le serveur de chatting : rien n'est vu (« ... THREADS » n'est pas lui)",
              w._serveur_chatting() == {} and w._membres_chatting_par_rest() is None, w._serveur_chatting())
        lien = w._invitation_lecteur_chatting()
        check("le lien d'invitation est celui du bot sans programme, SANS aucune permission",
              "client_id=1552153790701117480" in lien and "permissions=0" in lien and lien.endswith("scope=bot"), lien)
        n = len(appels)
        w._serveur_chatting()
        check("la recherche du serveur est gardee en memoire (pas un appel par ouverture)", len(appels) == n, appels)

        serveurs.append({"id": "9", "name": "YouLab AGENCY"})          # il vient d'etre invite
        remise_a_zero()
        check("une fois invite : le serveur est vu par ce bot",
              w._serveur_chatting() == {"nom": "YouLab AGENCY", "source": "rest"}, w._serveur_chatting())
        liste = w._membres_chatting_par_rest() or []
        check("ses membres sont lus, les bots ecartes",
              [m["username"] for m in liste] == ["tsiry0403", "ba_doo"], [m["username"] for m in liste])
        check("le surnom du serveur sert de nom affiche, la photo est celle de Discord",
              liste and liste[0]["affiche"] == "Tsiry 02-08 / mercredi"
              and liste[0]["avatar_url"] == "https://cdn.discordapp.com/avatars/111111111111111111/h1.png?size=128", liste[:1])
        appels.clear()
        check("pendant le rendu de la page : « tsiry0403 » n'est pas cherche chez Discord",
              w._discord_du_chatteur("tsiry0403")["trouve"] is False and appels == [], appels)
        etat = w._relier_discord_du_chatteur("Tsiry", "tsiry0403")
        check("en reliant : « tsiry0403 » est trouve sur le serveur de chatting, avec sa photo",
              etat["trouve"] and etat["affiche"] == "Tsiry 02-08 / mercredi" and etat["avatar"].endswith("/h1.png?size=128"), etat)
        fiche = mypuls.get_chatter_discord_fiche("Tsiry")
        appels.clear()
        rendu = w._discord_du_chatteur(fiche["discord"], fiche)
        check("au rendu suivant : la photo retenue est servie, sans lecture chez Discord",
              rendu["trouve"] and rendu["avatar"] == etat["avatar"] and appels == [], (rendu, appels))
        check("un pseudo se retrouve aussi par le surnom du serveur ou le nom affiche",
              (w._chatteur_par_rest("Tsiry 02-08 / mercredi") or {}).get("username") == "tsiry0403"
              and (w._chatteur_par_rest("BA_DOO") or {}).get("id") == "222222222222222222")
        etat = w._relier_discord_du_chatteur("Ivan", "pas_la")
        check("un pseudo absent du serveur : dit introuvable, apres verification",
              etat["trouve"] is False and etat["verifiable"] is True, etat)
        # Un pseudo saisi AVANT l'invitation du bot : la reverification le rattrape.
        mypuls.set_discord("Baadooo", "ba_doo")
        maj = w._rafraichir_discord_des_chatteurs(["Baadooo", "Tsiry", "Ivan"])
        check("un pseudo saisi avant l'invitation est rattrape par la reverification, sans rien ressaisir",
              list(maj) == ["Baadooo"] and maj["Baadooo"]["trouve"] and "/embed/avatars/" in maj["Baadooo"]["avatar"], maj)
        appels.clear()
        check("... qui ne relit rien de ce qui vient d'etre verifie",
              w._rafraichir_discord_des_chatteurs(["Baadooo", "Tsiry", "Ivan"]) == {} and appels == [], appels)
    finally:
        (w._BOT_REF, w._BOT_ADMIN_REF, verif_discord.bots, verif_discord._http, mypuls.DATA_DIR, mypuls.CHATTERS_FILE) = sauve
        w._CHATTING_REST.update({"serveur": None, "serveur_ts": 0.0, "membres": None, "membres_ts": 0.0})
        w._DISCORD_RESOLVE_CACHE.clear()


def test_photo_model(tmp):
    print("\n--- la photo d'une model ---")
    sauve = (mypuls._make_session, mypuls.DATA_DIR)
    mypuls.DATA_DIR = pathlib.Path(tmp) / "data_photos"
    JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 20
    appels = []

    class _Rep:
        def __init__(self, type_rendu, corps, code=200):
            self.status_code, self.headers, self.content = code, {"Content-Type": type_rendu}, corps

    class _Session:
        def __init__(self, rep):
            self.rep = rep

        def get(self, *a, **k):
            appels.append(a)
            return self.rep
    try:
        check("une image se reconnait a ses premiers octets, pas a l'en-tete",
              mypuls.type_image(JPEG) == "image/jpeg" and mypuls.type_image(b"\x89PNG\r\n\x1a\n...") == "image/png"
              and mypuls.type_image(b"<!doctype html>") == "" and mypuls.type_image(b"") == "")
        # Le cas du 18/11/2026 : MyPuls renvoie vers /securite/verifier, en 200.
        mypuls._make_session = lambda: _Session(_Rep("image/jpeg", b"\n<!doctype html><title>Verification</title>"))
        r = mypuls.get_avatar_bytes(3673)
        check("cookie mort : la page de MyPuls n'est PAS servie comme une photo, meme annoncee image/jpeg",
              r.get("ok") is False, r)
        check("... et rien n'est garde sur le disque", not mypuls._fichier_avatar(3673).exists())
        mypuls._make_session = lambda: _Session(_Rep("text/html", JPEG))
        r = mypuls.get_avatar_bytes(3673)
        check("une vraie image passe, avec son vrai type", r.get("ok") is True and r.get("content_type") == "image/jpeg"
              and r.get("source") == "mypuls", r)
        check("... et elle est gardee sur le disque", mypuls._fichier_avatar(3673).read_bytes() == JPEG)
        appels.clear()
        mypuls._make_session = lambda: _Session(_Rep("text/html", b"<html>connexion</html>"))
        r = mypuls.get_avatar_bytes(3673)
        check("cookie mort ENSUITE : la photo gardee est resservie, sans rien demander a MyPuls",
              r.get("ok") is True and r.get("content") == JPEG and r.get("source") == "disque" and appels == [], (r.get("source"), appels))
        vieux = time.time() - mypuls.AVATAR_FRAIS_S - 10
        os.utime(mypuls._fichier_avatar(3673), (vieux, vieux))
        r = mypuls.get_avatar_bytes(3673)
        check("photo de plus de 7 jours et MyPuls toujours muet : l'ancienne reste servie",
              r.get("ok") is True and r.get("content") == JPEG and "ancienne" in r.get("source", "") and len(appels) == 1, r.get("source"))
        NEUVE = b"\x89PNG\r\n\x1a\n" + b"neuve" * 10
        mypuls._make_session = lambda: _Session(_Rep("image/png", NEUVE))
        r = mypuls.get_avatar_bytes(3673)
        check("... et des que MyPuls repond, elle est remplacee",
              r.get("content") == NEUVE and mypuls._fichier_avatar(3673).read_bytes() == NEUVE, r.get("source"))
        mypuls._make_session = lambda: None
        check("aucun cookie et rien sur le disque : echec dit, pas d'image inventee",
              mypuls.get_avatar_bytes(1116).get("ok") is False)
    finally:
        mypuls._make_session, mypuls.DATA_DIR = sauve
    import revenus_ui
    from datetime import date
    page = revenus_ui.render_revenus_ui({"Lola": 3673})
    check("l'adresse des photos change chaque jour (une reponse cassee n'est pas gardee 24 h)",
          '"/mypuls/avatar/3673?j=%s"' % date.today().isoformat() in page)


def test_paie_nette():
    print("\n--- la paie des chatteurs sur le net OnlyFans, depuis le 01/11/2026 ---")
    P = mypuls.part_usd_payee
    check("une vente OnlyFans du 01/11/2026 ou apres compte nette (100 $ -> 80 $) ; avant, brute",
          [P(100, "2026-11-01T00:05:00+01:00"), P(100, "2026-11-18T12:00:00+01:00"),
           P(100, "2026-10-31T23:50:00+01:00"), P(100, "2026-06-10T12:00:00+02:00")] == [80.0, 80.0, 100.0, 100.0],
          [P(100, "2026-11-01T00:05:00+01:00"), P(100, "2026-10-31T23:50:00+01:00")])
    check("... le jour se lit a l'heure de Paris : 23 h 30 UTC le 31/10 est deja le 1er novembre",
          P(100, "2026-10-31T23:30:00+00:00") == 80.0, P(100, "2026-10-31T23:30:00+00:00"))
    check("... un jour deja ecrit « AAAA-MM-JJ » et l'ancien format « JJ/MM/AAAA » sont compris",
          [P(50, "2026-11-03"), P(50, "2026-10-20"), P(50, "20/10/2026 14:00"), P(50, "03/11/2026 14:00")]
          == [40.0, 50.0, 50.0, 40.0])
    check("... une date illisible : traitee comme une vente d'aujourd'hui (le net)", P(100, "??") == 80.0)
    check("les frais retires de la paie sont ceux du mode « Net » de la page (une seule valeur)",
          mypuls.FRAIS_OF_PAIE == rc.FRAIS_OF, (mypuls.FRAIS_OF_PAIE, rc.FRAIS_OF))
    B = mypuls.base_paie_usd
    check("base de paie : MYM converti + OnlyFans tel que la paie le compte (100 EUR a 1,10 + 160 $ = 270 $)",
          B({"ca_total": 300, "ca_eur": 100, "ca_usd": 200, "ca_usd_paie": 160}, 1.10) == 270.0)
    check("... sans cette part (ancien releve en memoire) : l'ancienne base, jamais zero",
          B({"ca_total": 300, "ca_eur": 100, "ca_usd": 200}, 1.10) == 310.0)
    check("... si le journal ne recoupe pas le CA (5 %) : on retombe sur le CA entier, comme avant",
          round(B({"ca_total": 500, "ca_eur": 100, "ca_usd": 200, "ca_usd_paie": 160}, 1.10), 2) == 550.0)
    with Bouchon():
        nov = {c["name"]: c for c in mypuls.fetch_team_stats("2026-11-01", "2026-11-15")["chatters"]}
        octo = {c["name"]: c for c in mypuls.fetch_team_stats("2026-10-16", "2026-10-31")["chatters"]}
    check("quinzaine de novembre : Baadooo, 280 $ de ventes OnlyFans -> 224 $ dans sa paie",
          nov["Baadooo"]["ca_usd"] == 280.0 and nov["Baadooo"]["ca_usd_paie"] == 224.0,
          (nov["Baadooo"].get("ca_usd"), nov["Baadooo"].get("ca_usd_paie")))
    check("... mazid, 20 EUR de MYM (inchange) et 80 $ d'OnlyFans (-> 64 $) : base 86 $",
          round(B(nov["mazid"], 1.10), 2) == 86.0, round(B(nov["mazid"], 1.10), 2))
    check("... un chatteur 100 % MYM ne bouge pas (moyle : 150 EUR -> 165 $)",
          round(B(nov["moyle@example.com"], 1.10), 2) == 165.0)
    # Vu en ligne le 18/11 : 1 123,97 $ de ventes -> 899,176 $ nets. Arrondie
    # au centime AVANT le pourcentage, la base donnait 125,89 $ ; le navigateur,
    # qui n'arrondit qu'a la fin, 125,88 $.
    un = [{"name": "ivan", "ca_total": 1123.97, "ca_ppv": 1123.97, "ca_tips": 0.0, "non_attribue": False}]
    mypuls._assembler_stats([{"chatter": "ivan", "creator": "Amelia", "amount": 1123.97, "currency": "USD",
                              "type": "Média privé", "date": "2026-11-05T10:00:00+01:00", "fan": "f"}],
                            un, "2026-11-01", "2026-11-15", {})
    check("la base n'est pas arrondie avant le pourcentage : 14 % de 899,176 $ = 125,88 $, pas 125,89 $",
          round(mypuls.base_paie_usd(un[0], 1.10) * 14 / 100.0, 2) == 125.88,
          (un[0].get("ca_usd_paie"), round(mypuls.base_paie_usd(un[0], 1.10) * 14 / 100.0, 2)))
    check("quinzaine d'octobre, deja reglee sur le brut : rien n'est recalcule (Baadooo 100 $ reste 100 $)",
          octo["Baadooo"]["ca_usd_paie"] == 100.0 and octo["mazid"]["ca_usd_paie"] == 10.0,
          (octo["Baadooo"].get("ca_usd_paie"), octo["mazid"].get("ca_usd_paie")))
    # Le registre des ventes (Excel, Google Sheet) : la meme base que la page.
    import ventes_export as ve
    lignes = ve.lignes_ventes([
        {"chatter": "Baadooo", "creator": "Amelia", "amount": 200, "currency": "USD", "type": "Média privé",
         "date": "2026-11-08T16:00:00+01:00"},
        {"chatter": "Baadooo", "creator": "Amelia", "amount": 100, "currency": "USD", "type": "Média privé",
         "date": "2026-10-23T16:00:00+02:00"},
        {"chatter": "mazid", "creator": "Lolatacrush", "amount": 20, "currency": "EUR", "type": "Média privé",
         "date": "2026-11-06T13:00:00+01:00"}])
    cols, paie = ve.paie_quinzaine(lignes, commissions={"_defaut_": 10}, eur_usd=1.10)
    i_base, i_pay, i_ca = cols.index("Base de paie (USD)"), cols.index("A payer (USD)"), cols.index("CA total (USD)")
    par = {(r[1], r[0]): r for r in paie}
    nov_b = next(r for (nom, q), r in par.items() if nom == "Baadooo" and "novembre" in q)
    oct_b = next(r for (nom, q), r in par.items() if nom == "Baadooo" and "octobre" in q)
    maz = next(r for (nom, q), r in par.items() if nom == "mazid")
    check("registre : la vente OnlyFans de novembre est payee sur le net (base 160 $, a payer 16 $), le CA reste 200 $",
          nov_b[i_base] == 160.0 and nov_b[i_pay] == 16.0 and nov_b[i_ca] == 200.0, nov_b[:12])
    check("... celle d'octobre reste sur le brut (base 100 $, a payer 10 $)",
          oct_b[i_base] == 100.0 and oct_b[i_pay] == 10.0, oct_b[:12])
    check("... et une vente MYM ne change pas (20 EUR -> 22 $, a payer 2,20 $)",
          maz[i_base] == 22.0 and maz[i_pay] == 2.2, maz[:12])


def test_planning_roles():
    print("\n--- planning : les roles Discord par shift et par model, et le rangement ---")
    import copy
    import chatting
    import planning_roles as pr
    attendus = pr.roles_attendus()
    noms = [r["nom"] for r in attendus]
    check("16 roles : les 4 shifts du planning, 9 models MYM, 3 models OnlyFans",
          len(noms) == 16 and noms[:4] == chatting.CRENEAUX and "Amelia MYM" in noms and "Alicia MYM" in noms
          and "Lola OF" in noms, noms)
    check("... sans Lia (marche US), et sans doublon",
          not any(n.split()[0].lower() == "lia" for n in noms) and len(set(noms)) == 16)
    check("... chaque model d'un role existe dans la liste du planning (sinon sa case ne se choisirait pas)",
          set(pr.MODELS["mym"]) <= set(chatting.MODELES_MYM) and set(pr.MODELS["of"]) <= set(chatting.MODELES_OF),
          (pr.MODELS, chatting.MODELES_MYM, chatting.MODELES_OF))
    roles = ([{"id": str(100 + i), "name": n} for i, n in enumerate(noms)]
             + [{"id": "1", "name": "TEST"}, {"id": "2", "name": "CHETTER MYM"}, {"id": "3", "name": "CHATTER OF"}])
    ident = {r["name"]: r["id"] for r in roles}
    check("roles manquants : les 16 sur un serveur neuf, aucun quand ils y sont",
          len(pr.manquants([{"id": "2", "name": "CHETTER MYM"}])) == 16 and pr.manquants(roles) == [])
    check("... les roles de plateforme deja la (CHETTER MYM, CHATTER OF) ne sont jamais a creer",
          not any("CHETTER" in n.upper() or "CHATTER" in n.upper() for n in noms))
    check("... un role recree a la main sans accent ni majuscule est reconnu (« chloe mym », « 02H-08H »)",
          pr.manquants([{"id": "9", "name": "chloe  mym"}, {"id": "8", "name": "02H-08H"}])
          == [n for n in noms if n not in ("Chloé MYM", "02h-08h")])

    def planning():
        mym = {"id": "e1", "name": "Planning MYM", "rows": []}
        of = {"id": "e2", "name": "Planning OnlyFans", "rows": []}
        mgr = {"id": "e3", "name": "Planning Managers", "kind": "manager", "rows": [dict(chatting.nouvelle_ligne(""), pseudo="Ghost")]}
        for creneau, pseudo, dc, modele in (("02h-08h", "Jerry", "skurt01577", "Emma"), ("14h-20h", "Moyle", "moyle0502", "Emma"),
                                            ("08h-14h", "Fessal", "", "Lola"), ("20h-02h", "Sans Discord", "", "")):
            mym["rows"].append(dict(chatting.nouvelle_ligne(creneau), pseudo=pseudo, discord_username=dc, modele=modele,
                                    presence_by_week={"2026-11-16": {"lun": "Retard"}}))
        return {"edts": [mym, of, mgr]}

    def membre(pseudo, affiche, *roles_m):
        return {"username": pseudo, "affiche": affiche, "roles": [ident[r] for r in roles_m] + ["1"]}
    membres = [membre("skurt01577", "Jerry", "02h-08h", "Emma MYM"),
               membre("moyle0502", "Moyle", "20h-02h", "Lola MYM", "Julia MYM"),
               membre("nouveau", "Nouveau", "08h-14h", "14h-20h", "Chloé MYM", "Amelia OF"),
               membre("fessal_dc", "Fessal", "08h-14h", "Lola MYM"),
               membre("demi", "Demi", "02h-08h"),
               membre("autre", "Autre")]
    lus = pr.lire(membres, roles)
    check("lecture : seuls les membres qui portent un role qui nous parle, dans l'ordre du planning",
          set(lus) == {"skurt01577", "moyle0502", "nouveau", "fessal_dc", "demi"}
          and lus["nouveau"] == {"affiche": "Nouveau", "shifts": ["08h-14h", "14h-20h"], "plateformes": ["mym", "of"],
                                 "mym": ["Chloé"], "of": ["Amelia"]},
          lus.get("nouveau"))
    # « Si les mecs ont le role MYM, ils font partie de MYM ; le role OF, de OF » (19/11/2026)
    par_plateforme = pr.lire([membre("a", "A", "CHETTER MYM"), membre("b", "B", "CHATTER OF", "02h-08h"),
                              membre("c", "C", "CHETTER MYM", "CHATTER OF", "Julia OF")], roles)
    check("la plateforme se lit sur les roles CHETTER MYM et CHATTER OF que le serveur avait deja",
          par_plateforme["a"]["plateformes"] == ["mym"] and par_plateforme["b"]["plateformes"] == ["of"]
          and par_plateforme["c"]["plateformes"] == ["mym", "of"] and par_plateforme["c"]["of"] == ["Julia"],
          par_plateforme)
    d = planning()
    r = pr.ranger(d, lus)
    mym, of, mgr = d["edts"]
    par = {(x["discord_username"], x["creneau"]): x for x in mym["rows"]}
    check("deja au bon endroit : la ligne ne bouge pas, elle est seulement marquee rangee",
          par[("skurt01577", "02h-08h")]["modele"] == "Emma" and par[("skurt01577", "02h-08h")]["roles_etat"] == "ok")
    check("il change de shift : SA ligne suit, avec ses presences, et prend ses models (« Julia+Lola »)",
          ("moyle0502", "14h-20h") not in par and par[("moyle0502", "20h-02h")]["modele"] == "Julia+Lola"
          and par[("moyle0502", "20h-02h")]["presence_by_week"] == {"2026-11-16": {"lun": "Retard"}}
          and [x["affiche"] for x in r["deplaces"]] == ["Moyle"], r["deplaces"])
    check("un nouveau, deux shifts, MYM et OnlyFans : une ligne par shift dans chaque planning",
          [(x["planning"], x["creneau"]) for x in r["crees"]]
          == [("Planning MYM", "08h-14h"), ("Planning MYM", "14h-20h"),
              ("Planning OnlyFans", "08h-14h"), ("Planning OnlyFans", "14h-20h")]
          and {x["modele"] for x in of["rows"]} == {"Amelia"} and of["rows"][0]["pseudo"] == "Nouveau", r["crees"])
    check("une ligne sans Discord qui porte EXACTEMENT son surnom est rattachee, pas doublee",
          par[("fessal_dc", "08h-14h")]["pseudo"] == "Fessal" and len([x for x in mym["rows"] if x["pseudo"] == "Fessal"]) == 1
          and [x["affiche"] for x in r["rattaches"]] == ["Fessal"], r["rattaches"])
    check("une ligne sans Discord au nom inconnu n'est jamais touchee",
          [x for x in mym["rows"] if x["pseudo"] == "Sans Discord"][0].get("roles_etat") is None)
    check("un shift sans plateforme (ni MYM ni OF) : rien n'est range, et il est nomme « incomplet »",
          r["incomplets"] == [{"pseudo": "demi", "affiche": "Demi", "manque": "plateforme"}], r["incomplets"])
    d5 = planning()
    m5 = [membre("skurt01577", "Jerry", "CHETTER MYM", "14h-20h"),          # MYM + shift, pas de role de model
          membre("of_seul", "Of Seul", "CHATTER OF", "20h-02h"),
          membre("sans_shift", "Sans Shift", "CHETTER MYM")]
    r5 = pr.ranger(d5, pr.lire(m5, roles))
    jerry = [x for x in d5["edts"][0]["rows"] if x["discord_username"] == "skurt01577"][0]
    check("role MYM + role de shift, sans role de model : range dans le planning MYM, et sa model saisie a la main RESTE",
          jerry["creneau"] == "14h-20h" and jerry["modele"] == "Emma" and jerry["roles_etat"] == "ok"
          and [x["affiche"] for x in r5["sans_model"]] == ["Jerry", "Of Seul"], (jerry["creneau"], jerry["modele"], r5["sans_model"]))
    check("role OF + role de shift : une ligne dans le planning OnlyFans, model laissee vide",
          [(x["discord_username"], x["creneau"], x["modele"]) for x in d5["edts"][1]["rows"]] == [("of_seul", "20h-02h", "")])
    check("role MYM sans role de shift : pas range, nomme « il manque le shift »",
          r5["incomplets"] == [{"pseudo": "sans_shift", "affiche": "Sans Shift", "manque": "shift"}], r5["incomplets"])
    check("le planning des managers n'est jamais touche", len(mgr["rows"]) == 1 and mgr["rows"][0].get("roles_etat") is None)
    check("le rapport compte 7 lignes rangees", r["ranges"] == 7, r["ranges"])
    avant = copy.deepcopy(d)
    r2 = pr.ranger(d, lus)
    check("rejoue sans changement de role : rien ne bouge",
          d == avant and not r2["crees"] and not r2["deplaces"] and not r2["rattaches"] and r2["ranges"] == 7)
    membres[0] = membre("skurt01577", "Jerry")                       # un manager lui retire ses roles
    nb = len(mym["rows"])
    r3 = pr.ranger(d, pr.lire(membres, roles))
    check("ses roles sont retires : la ligne RESTE, avec ses presences, marquee « perdu » et nommee",
          len(mym["rows"]) == nb and par[("skurt01577", "02h-08h")]["roles_etat"] == "perdu"
          and par[("skurt01577", "02h-08h")]["presence_by_week"]
          and [(x["affiche"], x["creneau"]) for x in r3["perdus"]] == [("Jerry", "02h-08h")], r3["perdus"])
    membres[0] = membre("skurt01577", "Jerry", "02h-08h", "Emma MYM")
    pr.ranger(d, pr.lire(membres, roles))
    check("... et rendus : la marque repasse a « rangee »", par[("skurt01577", "02h-08h")]["roles_etat"] == "ok")
    sans = {"edts": [{"id": "e3", "name": "Planning Managers", "kind": "manager", "rows": []}]}
    r4 = pr.ranger(sans, lus)
    check("aucun planning MYM ni OnlyFans : rien n'est cree au hasard, les chatteurs concernes sont nommes",
          sans["edts"][0]["rows"] == [] and len(r4["sans_planning"]) == 5, r4["sans_planning"])

    # ---- les vrais surnoms du serveur (releves le 19/11/2026, premier rangement reel)
    surnoms = {"✅ Anjara": "Anjara", "✅ Ashley : 02-08": "Ashley", "✅BA DOO OF 14 20H🔴": "BA DOO",
               "CEJOTV🏀": "CEJOTV", "✅ Charbel MYM 20 2H JULIA": "Charbel", "Miranto 8 14 OF ( Amélia ) ⚠️": "Miranto",
               "✅Hér Ab  MYM 20 2H": "Hér Ab", "✅ Horacio  20h a 02h Mym Lola": "Horacio", "✅LAMAR 10% 16/1/2026": "LAMAR",
               "✅ Yédia 🐬 ( 20-02) Lola Mym": "Yédia", "✅ Odin 14-20 Emma / Alicia": "Odin",
               "✅ Romuald 14-20 /20-02( AV )": "Romuald", "AGBEDE  14-20 OF Julia ⚠️⚠️": "AGBEDE",
               "✅Renta économie d'énergie": "Renta économie d'énergie", "Nestor_Espérantos": "Nestor_Espérantos",
               "✅ Sarah MYM 20 2H": "Sarah", "Jean-luc": "Jean-luc", "229": "229"}
    rates = {s: pr.nom_propre(s) for s, attendu in surnoms.items() if pr.nom_propre(s) != attendu}
    check("le prenom se lit dans le surnom Discord : pastilles, horaires, plateforme et model en moins (18 vrais surnoms)",
          not rates, rates)
    check("... « Le roi polygame | Salomon » : les deux cotes de la barre sont des noms possibles, le prenom d'abord",
          pr.noms_possibles("Le roi polygame | Salomon") == ["Salomon", "Le roi polygame"])

    def planning2(*lignes_mym):
        mym = {"id": "e1", "name": "Planning MYM", "rows": []}
        for creneau, pseudo, dc, extra in lignes_mym:
            mym["rows"].append(dict(chatting.nouvelle_ligne(creneau), pseudo=pseudo, discord_username=dc, **extra))
        return {"edts": [mym, {"id": "e2", "name": "Planning OnlyFans", "rows": []}]}
    presence = {"presence_by_week": {"2026-11-16": {"lun": "Present"}}}
    # Le doublon du 19/11 : la ligne « Odin » du manager, et a cote celle que le rangement avait creee.
    d6 = planning2(("14h-20h", "Odin", "", dict(presence, modele="Emma")),
                   ("14h-20h", "✅ Odin 14-20 Emma / Alicia", "manitra1502", {"roles_etat": "ok"}),
                   ("02h-08h", "✅ Tsiry  02-08 / mercredi", "tsiry0403", {"roles_etat": "ok"}),
                   ("14h-20h", "salomon", "", {}))
    m6 = [membre("manitra1502", "✅ Odin 14-20 Emma / Alicia", "CHETTER MYM", "14h-20h"),
          membre("tsiry0403", "✅ Tsiry  02-08 / mercredi", "CHETTER MYM", "02h-08h"),
          membre("salomon2050", "Le roi polygame | Salomon", "CHETTER MYM", "14h-20h"),
          membre("anjara0103", "✅ Anjara", "CHETTER MYM", "20h-02h")]
    r6 = pr.ranger(d6, pr.lire(m6, roles))
    rows6 = d6["edts"][0]["rows"]
    odin = [x for x in rows6 if x["discord_username"] == "manitra1502"]
    check("doublon : la ligne « Odin » du manager recoit le Discord, garde ses presences et sa model ; la ligne vide creee a cote s'en va",
          len(odin) == 1 and odin[0]["pseudo"] == "Odin" and odin[0]["presence_by_week"] and odin[0]["modele"] == "Emma"
          and odin[0]["roles_etat"] == "ok" and [x["creneau"] for x in r6["doublons"]] == ["14h-20h"],
          ([(x["pseudo"], x["discord_username"]) for x in rows6], r6["doublons"]))
    check("... une ligne deja creee avec le surnom entier prend le prenom seul (« Tsiry »), une ligne neuve aussi (« Anjara »)",
          sorted(x["pseudo"] for x in rows6) == ["Anjara", "Odin", "Tsiry", "salomon"], [x["pseudo"] for x in rows6])
    check("... « salomon » est rattache par le prenom apres la barre, pas double",
          [x["discord_username"] for x in rows6 if x["pseudo"] == "salomon"] == ["salomon2050"]
          and sorted(x["affiche"] for x in r6["rattaches"]) == ["Le roi polygame | Salomon", "✅ Odin 14-20 Emma / Alicia"])
    avant6 = copy.deepcopy(d6)
    r6b = pr.ranger(d6, pr.lire(m6, roles))
    check("... rejoue : rien ne bouge, rien n'est recree ni retire", d6 == avant6 and not r6b["crees"] and not r6b["doublons"])
    # Une ligne creee par le rangement ou un manager a deja coche une presence n'est JAMAIS retiree.
    d7 = planning2(("14h-20h", "Odin", "", {}),
                   ("14h-20h", "✅ Odin 14-20 Emma / Alicia", "manitra1502", dict(presence, roles_etat="ok")))
    r7 = pr.ranger(d7, pr.lire(m6[:1], roles))
    check("une ligne creee qui porte une presence reste (regle 1) : pas de fusion a l'aveugle",
          len(d7["edts"][0]["rows"]) == 2 and not r7["doublons"] and not r7["rattaches"],
          [(x["pseudo"], x["discord_username"]) for x in d7["edts"][0]["rows"]])
    # Deux shifts : la ligne vide du second shift n'est pas un doublon, elle ne doit pas etre retiree puis recreee.
    d8 = planning2(("14h-20h", "Odin", "manitra1502", presence))
    m8 = [membre("manitra1502", "✅ Odin 14-20 Emma / Alicia", "CHETTER MYM", "14h-20h", "20h-02h")]
    pr.ranger(d8, pr.lire(m8, roles))
    avant8 = copy.deepcopy(d8)
    r8 = pr.ranger(d8, pr.lire(m8, roles))
    check("deux shifts : la ligne creee pour le second reste d'un rangement a l'autre (meme identifiant)",
          d8 == avant8 and len(d8["edts"][0]["rows"]) == 2 and not r8["crees"] and not r8["doublons"])
    # Le manager corrige ensuite : sa vraie ligne (presences) est sur un autre shift que la ligne vide.
    d9 = planning2(("20h-02h", "Romuald", "romuald71787", presence),
                   ("14h-20h", "Romuald", "romuald71787", {"roles_etat": "ok"}))
    r9 = pr.ranger(d9, pr.lire([membre("romuald71787", "✅ Romuald 14-20 /20-02( AV )", "CHETTER MYM", "14h-20h")], roles))
    check("vraie ligne sur un autre shift + ligne vide sur le bon : la vraie SUIT avec ses presences, la vide s'en va",
          [(x["creneau"], bool(x["presence_by_week"])) for x in d9["edts"][0]["rows"]] == [("14h-20h", True)]
          and [(x["de"], x["a"]) for x in r9["deplaces"]] == [("20h-02h", "14h-20h")] and len(r9["doublons"]) == 1,
          (d9["edts"][0]["rows"], r9["deplaces"]))

    # ---- nom et Discord qui designent deux personnes (9 lignes du vrai planning, 19/11/2026)
    d10 = planning2(("20h-02h", "Ronel", "yedia0439", presence),          # porte le Discord de Yedia
                    ("20h-02h", "Hér Ab", "ronel0753_32232", presence),   # porte celui de Ronel
                    ("20h-02h", "Eud", "herad_abol", presence),           # porte celui de Her Ab, qui a sa ligne
                    ("14h-20h", "Yédia", "", presence),
                    ("02h-08h", "Jerry", "skurt01577", presence),         # prenom + surnom : PAS une contradiction
                    ("20h-02h", "Charbel", "charbel_ancien", {}))         # un Discord sans role, un Charbel existe
    m10 = [membre("yedia0439", "✅ Yédia 🐬 ( 20-02) Lola Mym", "CHETTER MYM", "14h-20h"),
           membre("ronel0753_32232", "✅Ronel MYM 20 2H EMMA", "CHETTER MYM", "02h-08h"),
           membre("herad_abol", "✅Hér Ab  MYM 20 2H", "CHETTER MYM", "08h-14h"),
           membre("skurt01577", "✅ Skurt 2- 8 MYM EMMA", "CHETTER MYM", "02h-08h"),
           membre("charbelsensey", "✅ Charbel MYM 20 2H JULIA", "CHETTER MYM")]
    r10 = pr.ranger(d10, pr.lire(m10, roles))
    par10 = {x["pseudo"]: x for x in d10["edts"][0]["rows"]}
    check("nom et Discord de deux personnes : la ligne n'est NI deplacee NI rangee, elle est marquee et nommee avec le bon pseudo",
          par10["Ronel"]["creneau"] == "20h-02h" and par10["Ronel"]["roles_etat"] == "discordant"
          and {x["ligne"]: (x["discord_affiche"], x["attendu"]) for x in r10["discordants"]}
          == {"Ronel": ("Yédia", ["ronel0753_32232"]), "Hér Ab": ("Ronel", ["herad_abol"]), "Eud": ("Hér Ab", []),
              "Charbel": ("", ["charbelsensey"])}, r10["discordants"])
    check("... celui dont la ligne porte le Discord d'un autre n'est pas double : il attend la correction, et il est nomme",
          len(d10["edts"][0]["rows"]) == 6 and sorted(x["ligne"] for x in r10["en_attente"]) == ["Hér Ab", "Ronel"],
          r10["en_attente"])
    check("... Yedia, lui, retrouve SA ligne (sans Discord, a son prenom) ; « Jerry » relie a « Skurt » est range normalement",
          par10["Yédia"]["discord_username"] == "yedia0439" and par10["Yédia"]["roles_etat"] == "ok"
          and par10["Jerry"]["roles_etat"] == "ok" and r10["ranges"] == 2, (r10["ranges"], par10["Yédia"]))
    avant10 = copy.deepcopy(d10)
    pr.ranger(d10, pr.lire(m10, roles))
    check("... rejoue : rien ne bouge", d10 == avant10)
    par10["Ronel"]["discord_username"] = "ronel0753_32232"            # le manager corrige les deux cases
    par10["Hér Ab"]["discord_username"] = "herad_abol"
    r11 = pr.ranger(d10, pr.lire(m10, roles))
    check("la case Discord corrigee : la marque tombe, la ligne se range et suit le role (Ronel passe en 02h-08h avec ses presences)",
          par10["Ronel"]["roles_etat"] == "ok" and par10["Ronel"]["creneau"] == "02h-08h" and par10["Ronel"]["presence_by_week"]
          and par10["Hér Ab"]["creneau"] == "08h-14h" and len(d10["edts"][0]["rows"]) == 6
          and sorted(x["ligne"] for x in r11["discordants"]) == ["Charbel", "Eud"] and not r11["en_attente"],
          (r11["discordants"], r11["en_attente"]))

    # ---- la paie fait foi : « c'est deja sync dans l'autre truc, dans les payes » (19/11/2026)
    def planning12():
        d = planning2(("20h-02h", "Ronel", "yedia0439", presence),          # le Discord de Yedia
                      ("20h-02h", "Hér Ab", "ronel0753_32232", presence),   # celui de Ronel
                      ("14h-20h", "Yédia", "", presence),                   # case vide
                      ("20h-02h", "Moyle", "horacio0885", presence),        # deux Moyle au serveur, un seul dans la paie
                      ("20h-02h", "Eud", "herad_abol", presence),           # personne ne s'appelle « Eud »
                      ("08h-14h", "Sandy", "", presence),                   # deux Sandy dans la paie : on ne devine pas
                      ("02h-08h", "Jerry", "skurt01577", presence))
        d["edts"][1]["rows"] += [dict(chatting.nouvelle_ligne("14h-20h"), pseudo="Jean-luc", **presence),
                                 dict(chatting.nouvelle_ligne("14h-20h"), pseudo="AGBEDE", discord_username="agbede1997",
                                      roles_etat="ok")]
        d["edts"].append({"id": "e3", "name": "Planning Managers", "kind": "manager",
                          "rows": [dict(chatting.nouvelle_ligne(""), pseudo="Ghost")]})
        return d
    m12 = [membre("yedia0439", "✅ Yédia 🐬 ( 20-02) Lola Mym", "CHETTER MYM"),
           membre("ronel0753_32232", "✅Ronel MYM 20 2H EMMA", "CHETTER MYM", "02h-08h"),
           membre("moyle0502", "✅ Moyle 14-20 Emma", "CHETTER MYM"),
           membre("skurt01577", "✅ Skurt 2- 8 MYM EMMA", "CHETTER MYM", "02h-08h"),
           membre("agbede1997", "AGBEDE  14-20 OF Julia ⚠️⚠️", "CHATTER OF", "14h-20h")]
    paie12 = {"ronel0753_32232": ["Ronel🛑"], "yedia0439": ["Yédia🐬"], "herad_abol": ["✅Hér Ab  MYM 20 2H"],
              "moyle0283": ["Moyle ✅"], "agbede1997": ["Jean - Luc"], "skurt01577": ["Skurt 👑"],
              "sandy160": ["✅Sandy MYM 20h -2H /"], "sandy_bis": ["Sandy"], "ghost_45605": ["Ghost 🛑"]}
    d12 = planning12()
    r12 = pr.ranger(d12, pr.lire(m12, roles), paie12)
    mym12 = {x["pseudo"]: x for x in d12["edts"][0]["rows"]}
    of12 = d12["edts"][1]["rows"]
    check("la paie fait foi : une ligne au Discord d'un autre recoit le sien (Ronel, puis Her Ab qui portait celui de Ronel), l'ancien est note",
          mym12["Ronel"]["discord_username"] == "ronel0753_32232" and mym12["Hér Ab"]["discord_username"] == "herad_abol"
          and {(x["ligne"], x["de"], x["a"]) for x in r12["repris"]} >= {("Ronel", "yedia0439", "ronel0753_32232"),
                                                                       ("Hér Ab", "ronel0753_32232", "herad_abol")},
          r12["repris"])
    check("... une case Discord vide est remplie (« Yédia »), et la ligne corrigee se range aussitot (Ronel suit son role en 02h-08h)",
          mym12["Yédia"]["discord_username"] == "yedia0439" and mym12["Ronel"]["creneau"] == "02h-08h"
          and mym12["Ronel"]["roles_etat"] == "ok" and mym12["Ronel"]["presence_by_week"])
    check("... deux « Moyle » au serveur mais un seul relie dans la paie : c'est lui ; deux « Sandy » dans la paie : on ne devine pas",
          mym12["Moyle"]["discord_username"] == "moyle0283" and mym12["Sandy"]["discord_username"] == "")
    check("... « Eud » ne porte le nom de personne : laissee, marquee, nommee ; « Jerry » relie a « Skurt » n'est pas touche",
          mym12["Eud"]["discord_username"] == "herad_abol" and mym12["Eud"]["roles_etat"] == "discordant"
          and [x["ligne"] for x in r12["discordants"]] == ["Eud"] and mym12["Jerry"]["discord_username"] == "skurt01577")
    check("... « Jean - Luc » dans la paie = « Jean-luc » au planning : sa ligne recoit le Discord, la ligne vide « AGBEDE » creee a cote s'en va",
          [(x["pseudo"], x["discord_username"], x.get("roles_etat"), bool(x["presence_by_week"])) for x in of12]
          == [("Jean-luc", "agbede1997", "ok", True)] and len(r12["doublons"]) == 1, of12)
    check("... le planning des managers n'est jamais touche, meme si la paie connait « Ghost »",
          d12["edts"][2]["rows"][0]["discord_username"] == "" and len(r12["repris"]) == 5, r12["repris"])
    avant12 = copy.deepcopy(d12)
    r12b = pr.ranger(d12, pr.lire(m12, roles), paie12)
    check("... rejoue : rien ne bouge, rien n'est repris deux fois", d12 == avant12 and not r12b["repris"])
    d13 = planning12()
    r13 = pr.ranger(d13, pr.lire(m12, roles))
    check("sans les liens de la paie, rien n'est repris : les lignes restent a corriger a la main",
          not r13["repris"] and {x["pseudo"]: x["discord_username"] for x in d13["edts"][0]["rows"]}["Ronel"] == "yedia0439"
          and "Ronel" in [x["ligne"] for x in r13["discordants"]])


def test_managers(tmp):
    print("\n--- managers et mini-boss : la matrice, la paie, le fichier ---")
    import revenus_managers as rm
    sauve = mypuls.DATA_DIR
    mypuls.DATA_DIR = pathlib.Path(tmp) / "data_managers"
    try:
        comptes = {"Lola": 3673, "Emma": 1733, "Lia": 3992, "SansVente": 77}
        segments = {"Lola": "of_fr", "Emma": "mym", "Lia": "of_us", "SansVente": "mym"}

        def v(model, chatteur, montant, devise, quand):
            return {"creator": model, "chatter": chatteur, "amount": montant, "currency": devise,
                    "type": "Média privé", "date": quand}
        ventes = [
            v("Emma", "moyle", 100, "EUR", "2026-11-03T10:00:00+01:00"),      # 8h-14h, 110 $
            v("Emma", "", 50, "EUR", "2026-11-03T21:00:00+01:00"),            # 20h-2h, 55 $, sans chatteur
            v("Emma", "Indéterminé (Créatrice)", 10, "EUR", "2026-11-04T01:30:00+01:00"),   # 20h-2h (passe minuit)
            v("Lola", "baadooo", 200, "USD", "2026-11-03T16:00:00+01:00"),    # 14h-20h, brut
            v("Lola", "baadooo", 40, "USD", "pas une date"),                   # sans heure
            v("Lia", "ivan", 300, "USD", "2026-11-03T03:00:00+01:00"),         # 2h-8h
            v("", "ivan", 999, "USD", "2026-11-03T03:00:00+01:00"),            # sans model
        ]
        mat = rm.matrice(ventes, 1.10, comptes, segments)
        L = mat["lignes"]
        check("matrice : une ligne par model, rangee par son identifiant MyPuls (il survit a un renommage)",
              set(L) == {"3673", "1733", "3992", "77"}, sorted(L))
        check("... MYM en euros converti au taux de la paie, range dans son shift (10 h -> 8h-14h)",
              L["1733"]["shifts"] == [0.0, 110.0, 0.0, 66.0], L["1733"]["shifts"])
        check("... 1 h 30 du matin tombe dans le shift 20h-2h, pas dans 2h-8h", L["1733"]["shifts"][3] == 66.0)
        check("... la part sans chatteur est rendue A PART (vide, ou le libelle de MyPuls)",
              L["1733"]["sans_chatteur"] == [0.0, 0.0, 0.0, 66.0], L["1733"]["sans_chatteur"])
        # Le 18/11, la premiere version payait sur le brut OnlyFans : Esras
        # affichait 134,51 $ la ou le proprietaire attendait 108 $ (5 % du net).
        check("... OnlyFans en dollars : rendu BRUT par MyPuls, compte NET ici (200 $ -> 160 $, frais de 20 % retires)",
              L["3673"]["shifts"] == [0.0, 0.0, 160.0, 0.0] and L["3673"]["heures"][16] == 160.0, L["3673"]["shifts"])
        check("... les frais OnlyFans retires sont rendus a part (40 $ a 16 h, 48 $ sur 24 h) ; aucun sur du MYM",
              L["3673"]["frais_of_h"][16] == 40.0 and L["3673"]["frais_of"] == 48.0 and L["1733"]["frais_of"] == 0.0,
              (L["3673"]["frais_of_h"][16], L["3673"]["frais_of"], L["1733"]["frais_of"]))
        check("... une vente sans heure lisible : hors des shifts, mais dans le total de la model (24 h)",
              L["3673"]["total"] == 192.0 and L["3673"]["sans_heure"] == 32.0, L["3673"])
        check("... une vente sans model : comptee, jamais ecartee en silence", mat["ecartees"] == 1, mat["ecartees"])
        check("... une model sans vente a quand meme sa ligne (sinon on ne pourrait pas la cocher)",
              L["77"]["total"] == 0 and L["77"]["segment"] == "mym")
        check("... l'ordre : du plus gros chiffre au plus petit", mat["ordre"][:3] == ["3992", "3673", "1733"], mat["ordre"])

        g = rm.enregistrer({"role": "manager", "nom": "  Ghost  ", "pct": "3,5", "discord": "@Ghost_45605 ",
                            "cases": {"1733": [3, 1, 1, 9, "x"], "3673": [], "": [0]}})
        check("manager cree : nom nettoye, « 3,5 » lu 3.5, pseudo sans arobase en minuscules",
              g["nom"] == "Ghost" and g["pct"] == 3.5 and g["discord"] == "ghost_45605" and g["id"].startswith("m_"), g)
        check("... les cases : un ancien numero de shift est relu comme sa plage d'heures (1 -> 8h-14h, 3 -> 20h-2h), "
              "sans doublon, hors 0-3 ecartes, model sans plage non gardee",
              g["cases"] == {"1733": [[8, 14], [20, 2]]}, g["cases"])
        d = rm.du(g, mat)
        check("... il touche 3,5 % de ses cases : 110 + 66 = 176 $ -> 6,16 $",
              d["ca"] == 176.0 and d["a_payer"] == 6.16 and d["nb_cases"] == 2 and d["nb_models"] == 1, d)
        check("... dont 66 $ de ventes sans chatteur, dits a part", d["sans_chatteur"] == 66.0, d["sans_chatteur"])
        rm.enregistrer({"id": g["id"], "crypto_type": "usdc", "crypto_address": " 0xabc "})
        g2 = rm.trouver(g["id"])
        check("mise a jour partielle : l'adresse change, le carre et le pourcentage restent",
              g2["crypto_type"] == "USDC" and g2["crypto_address"] == "0xabc" and g2["cases"] == {"1733": [[8, 14], [20, 2]]}
              and g2["pct"] == 3.5, g2)
        for mauvais, quoi in (({"role": "manager", "nom": "X", "pct": "120"}, "pourcentage au-dela de 100"),
                              ({"role": "manager", "nom": "   "}, "nom vide"),
                              ({"role": "patron", "nom": "X"}, "role inconnu"),
                              ({"id": "m_inconnu", "pct": 1}, "fiche inexistante"),
                              ({"id": g["id"], "crypto_type": "DOGE"}, "crypto inconnue"),
                              ({"id": g["id"], "crypto_type": "USDC", "crypto_address": "+229 97 00 00 00"},
                               "un numero de telephone sous une crypto"),
                              ({"id": g["id"], "crypto_type": "MOMO", "crypto_address": "0xabc"},
                               "une adresse crypto sous « Mobile money »")):
            try:
                rm.enregistrer(mauvais)
                refuse = False
            except ValueError:
                refuse = True
            check("refuse : " + quoi, refuse)
        check("... et un refus n'a rien ecrit de travers", len(rm.personnes()) == 1 and rm.trouver(g["id"])["pct"] == 3.5
              and rm.trouver(g["id"])["crypto_address"] == "0xabc" and rm.trouver(g["id"])["crypto_type"] == "USDC")
        # 17/12/2026 : des chatteurs (Madagascar, Benin) sont payes en mobile
        # money. Memes champs que la crypto : operateur = reseau, numero = adresse.
        rm.enregistrer({"id": g["id"], "crypto_type": "momo", "crypto_network": "MVola",
                        "crypto_address": " +261 34 12 345 67 "})
        g3 = rm.trouver(g["id"])
        check("mobile money : un manager peut etre paye sur son numero (operateur + numero), le reste ne bouge pas",
              g3["crypto_type"] == mypuls.MOBILE_MONEY and g3["crypto_network"] == "MVola"
              and g3["crypto_address"] == "+261 34 12 345 67" and g3["pct"] == 3.5, g3)
        rm.enregistrer({"id": g["id"], "crypto_type": "usdc", "crypto_network": "", "crypto_address": "0xabc"})
        check("mobile money : la liste des operateurs est proposee avec les cryptos, sous un libelle lisible",
              mypuls.MOBILE_MONEY in mypuls.CRYPTO_TYPES and "MVola" in mypuls.CRYPTO_NETWORKS[mypuls.MOBILE_MONEY]
              and "MTN MoMo" in mypuls.CRYPTO_NETWORKS[mypuls.MOBILE_MONEY]
              and mypuls.PAIEMENT_LIBELLES[mypuls.MOBILE_MONEY] == "Mobile money")
        check("mobile money : controle de l'adresse -- numero accepte, lettres refusees, numero refuse sous une crypto, "
              "adresse crypto et champ vide acceptes",
              mypuls.erreur_paiement("MOMO", "+229 01 97 00 00 00") == "" and mypuls.erreur_paiement("momo", "0340012345") == ""
              and mypuls.erreur_paiement("MOMO", "7Yk3mPq9RtVbN2cX") != "" and mypuls.erreur_paiement("MOMO", "12") != ""
              and mypuls.erreur_paiement("USDC", "+261 34 12 345 67") != ""
              and mypuls.erreur_paiement("USDC", "0xabc") == "" and mypuls.erreur_paiement("MOMO", "") == ""
              and mypuls.erreur_paiement("", "0340012345") == "")

        # ---- heures libres (« shift 8-12 », « 22h-4h »)
        check("heures : 8h-12h = 8, 9, 10, 11 ; 22h-4h passe minuit ; « de 8 h a 8 h » = la journee",
              rm.heures_de([8, 12]) == [8, 9, 10, 11] and rm.heures_de([22, 4]) == [22, 23, 0, 1, 2, 3]
              and len(rm.heures_de([8, 8])) == 24)
        check("matrice : les ventes sont rendues HEURE PAR HEURE (10 h, 21 h, 1 h pour Emma)",
              L["1733"]["heures"][10] == 110.0 and L["1733"]["heures"][21] == 55.0 and L["1733"]["heures"][1] == 11.0
              and sum(L["1733"]["heures"]) == 176.0 and L["1733"]["sans_chatteur_h"][21] == 55.0, L["1733"]["heures"])
        libre = {"role": "manager", "pct": 10}
        check("heures libres 8h-12h : la vente de 10 h compte, celle de 21 h non",
              rm.du(dict(libre, cases={"1733": [[8, 12]]}), mat)["ca"] == 110.0)
        check("heures libres 22h-4h : seule la vente de 1 h 30 compte (celle de 21 h est avant)",
              rm.du(dict(libre, cases={"1733": [[22, 4]]}), mat)["ca"] == 11.0)
        d2 = rm.du(dict(libre, cases={"1733": [[20, 2], [22, 4]]}), mat)
        check("deux plages qui se recoupent (20h-2h et 22h-4h) : les heures communes ne paient qu'une fois",
              d2["ca"] == 66.0 and d2["a_payer"] == 6.6 and d2["nb_cases"] == 2, d2)
        check("une plage illisible est ecartee, une plage libre est gardee telle quelle",
              rm._cases({"1733": [[8, 12], [25, 3], ["a", 2], [22, 4], [8, 12]]}) == {"1733": [[8, 12], [22, 4]]})

        b = rm.enregistrer({"role": "miniboss", "nom": "Kiah", "pct": 2})
        base = dict(rm.trouver(b["id"]))
        check("mini-boss « Tout » : 2 % du NET de toutes les models sur 24 h (ventes sans heure comprises)",
              rm.du(base, mat)["ca"] == round(176 + 192 + 240, 2) and rm.du(base, mat)["a_payer"] == 12.16, rm.du(base, mat))
        check("mini-boss « MYM » : les models MYM seulement, deja nettes", rm.du(dict(base, portee="mym"), mat)["ca"] == 176.0)
        dof = rm.du(dict(base, portee="of"), mat)
        check("mini-boss « OnlyFans » : OF FR et OF US ensemble, en net (540 $ brut -> 432 $), frais dits (108 $)",
              dof["ca"] == 432.0 and dof["frais_of"] == 108.0 and dof["a_payer"] == 8.64, dof)
        check("mini-boss « Choisir » : les models cochees, rien d'autre",
              rm.du(dict(base, portee="choix", models=["3992"]), mat)["ca"] == 240.0)
        dman = rm.du({"role": "manager", "pct": 5, "cases": {"3673": [[14, 20]], "1733": [[8, 14]]}}, mat)
        check("manager sur une model OnlyFans et une MYM : 5 % de (160 net + 110) = 13,50 $, pas 5 % du brut",
              dman["ca"] == 270.0 and dman["a_payer"] == 13.5 and dman["frais_of"] == 40.0, dman)

        # ---- un manager paye sur son EQUIPE de chatteurs (16/12/2026)
        C = mat["chatteurs"]
        check("matrice : le net de chaque chatteur, 24 h et toutes models (ni la vente sans chatteur, ni le libelle MyPuls)",
              set(C) == {"moyle", "baadooo", "ivan"} and mat["ordre_chatteurs"] == ["ivan", "baadooo", "moyle"], sorted(C))
        check("... OnlyFans net de ses frais, vente sans heure comprise (200 + 40 $ brut -> 192 $), MYM converti (110 $)",
              C["baadooo"] == {"nom": "baadooo", "total": 192.0, "frais_of": 48.0, "n": 2, "models": ["Lola"]}
              and C["moyle"]["total"] == 110.0 and C["ivan"]["total"] == 240.0, C)
        eq = {"role": "manager", "pct": 5, "base": "equipe", "chatteurs": ["Moyle ", "BAADOOO", "personne@nulle.part"],
              "cases": {"3992": [[2, 8]]}}
        deq = rm.du(eq, mat)
        check("manager sur son equipe : 5 % de (110 + 192) = 15,10 $ ; son carre (Lia, 240 $) n'est pas lu",
              deq["ca"] == 302.0 and deq["a_payer"] == 15.1 and deq["frais_of"] == 48.0 and deq["nb_cases"] == 0, deq)
        check("... un chatteur de l'equipe sans vente vaut zero et reste compte dans l'equipe (3)",
              deq["nb_chatteurs"] == 3 and deq["sans_chatteur"] == 0.0 and deq["nb_models"] == 2, deq)
        check("... la meme fiche remise sur son carre : 240 $, l'equipe n'est plus lue",
              rm.du(dict(eq, base="cases"), mat)["ca"] == 240.0 and rm.du(dict(eq, base="cases"), mat)["nb_chatteurs"] == 0)
        check("... une equipe ne ramasse jamais les ventes sans chatteur, meme si on y glisse le libelle de MyPuls",
              rm.du({"role": "manager", "pct": 5, "base": "equipe", "chatteurs": ["Indéterminé (Créatrice)", ""]}, mat)["ca"] == 0.0)
        fe = rm.enregistrer({"role": "manager", "nom": "Equipe", "pct": 5, "base": "equipe",
                             "chatteurs": ["Moyle ", "baadooo", "MOYLE", "", "Indéterminé (Créatrice)"]})
        check("enregistrer : l'equipe est gardee en cles propres (minuscules, sans doublon, sans « non attribue »)",
              fe["base"] == "equipe" and fe["chatteurs"] == ["baadooo", "moyle"], fe)
        fe2 = rm.enregistrer({"id": fe["id"], "pct": 6, "base": "cases"})
        check("... changer de base ou de pourcentage n'efface pas l'equipe (on peut y revenir sans rien recocher)",
              fe2["base"] == "cases" and fe2["chatteurs"] == ["baadooo", "moyle"] and fe2["pct"] == 6.0, fe2)
        try:
            rm.enregistrer({"id": fe["id"], "base": "au hasard"})
            refuse = False
        except ValueError:
            refuse = True
        check("... une base inconnue est refusee, la fiche ne bouge pas", refuse and rm.trouver(fe["id"])["base"] == "cases")
        check("une fiche d'avant (ni base ni equipe) se relit sur son carre, equipe vide",
              all(p.get("base") in rm.BASES and isinstance(p.get("chatteurs"), list) for p in rm.charger()["personnes"])
              and rm.trouver(g["id"])["base"] == "cases" and rm.trouver(g["id"])["chatteurs"] == [])

        check("paye : coche pour UNE periode", rm.marquer_paye(g["id"], "2026-11-01", "2026-11-15", True, 6.16) == [g["id"]]
              and rm.payes("2026-11-01", "2026-11-15") == [g["id"]] and rm.payes("2026-11-16", "2026-11-30") == [])
        check("... et le montant verse ce jour-la est garde (il reste explicable si la regle change ensuite)",
              rm.montants_payes("2026-11-01", "2026-11-15") == {g["id"]: 6.16}
              and rm.montants_payes("2026-11-16", "2026-11-30") == {}, rm.montants_payes("2026-11-01", "2026-11-15"))
        check("... et decoche : la case et le montant partent ensemble",
              rm.marquer_paye(g["id"], "2026-11-01", "2026-11-15", False) == []
              and rm.montants_payes("2026-11-01", "2026-11-15") == {})
        check("retirer : la fiche quitte la liste mais reste gardee (rien n'est efface)",
              rm.retirer(g["id"]) is True and rm.trouver(g["id"]) is None
              and [r.get("nom") for r in rm.charger()["retires"]] == ["Ghost"])
        brut = (mypuls.DATA_DIR / "mypuls_managers.json").read_text(encoding="utf-8")
        check("le fichier est ecrit, lisible, par safe_json", json.loads(brut)["personnes"][0]["nom"] == "Kiah")
    finally:
        mypuls.DATA_DIR = sauve


def test_site(tmp):
    print("\n--- la page et ses deux routes ---")
    import web_upload as w
    sauve = (w._load_web_users, w._discord_observable, w._resolve_discord_user_by_handle,
             w._membres_discord_pour_liste, mypuls.DATA_DIR, mypuls.CHATTERS_FILE)
    sauve_guilde = w._serveur_chatting
    # Tout ce qui s'ecrit pendant ce cas tombe dans le dossier temporaire.
    os.chdir(tmp)
    mypuls.DATA_DIR = pathlib.Path(tmp) / "data"
    mypuls.CHATTERS_FILE = mypuls.DATA_DIR / "mypuls_chatters.json"
    try:
        app = w.create_app()
        app.config["TESTING"] = True
        # Les deux comptes existent : is_auth refuse une session dont le
        # compte n'est plus dans le fichier.
        w._load_web_users = lambda: {"chatteur1": {"role": "chatter", "password": "x"},
                                     "mont1": {"role": "montage", "password": "x"},
                                     "boss": {"role": "owner", "password": "x"}}
        w._discord_observable = lambda: True
        w._resolve_discord_user_by_handle = lambda h, g="": (
            {"id": "42", "username": "ba_doo", "display_name": "Baadooo",
             "avatar_url": "https://cdn.discordapp.com/avatars/42/a.png?size=128"}
            if str(h).lower() == "ba_doo" else None)
        w._membres_discord_pour_liste = lambda g="": (
            "<option value='ba_doo'>Baadooo</option><option value='tsiry.r'>Tsiry</option>", 2, False)
        admin = app.test_client()
        with admin.session_transaction() as s:
            s["auth"], s["username"], s["role"] = True, "boss", "owner"
        chatteur = app.test_client()
        with chatteur.session_transaction() as s:
            s["auth"], s["username"], s["role"] = True, "chatteur1", "chatter"

        with Bouchon():
            # ---- relier un Discord
            r = chatteur.post("/mypuls/chatter/set_discord", data={"name": "Baadooo", "discord": "ba_doo"})
            check("role restreint : relier un Discord est refuse (403)", r.status_code == 403, r.status_code)
            check("... et rien n'a ete ecrit", mypuls.get_chatter_discord("Baadooo") == "")
            r = admin.post("/mypuls/chatter/set_discord", data={"name": "Baadooo", "discord": "@Ba_Doo "})
            j = r.get_json() or {}
            check("admin : le pseudo est garde sans arobase, en minuscules, et la photo revient",
                  j.get("ok") and j.get("discord") == "ba_doo" and j.get("trouve") is True
                  and "cdn.discordapp.com" in (j.get("avatar") or ""), j)
            check("... il est sur la fiche du chatteur", mypuls.get_chatter_discord("Baadooo") == "ba_doo")
            # Un patch local du serveur s'accroche a ce dictionnaire : une cle
            # de plus l'a fait tomber le 18/11/2026 (adresses crypto perdues
            # de vue sur la page de paie).
            check("... la fiche garde EXACTEMENT ses six cles (un patch du serveur s'y accroche)",
                  sorted(mypuls.get_chatter_meta("Baadooo")) == ["commission_pct", "crypto_address", "crypto_file",
                                                                 "crypto_network", "crypto_type", "paid_periods"],
                  sorted(mypuls.get_chatter_meta("Baadooo")))
            check("... la commission de la fiche n'a pas bouge",
                  mypuls.get_chatter_meta("Baadooo")["commission_pct"] == mypuls.DEFAULT_COMMISSION_PCT)
            j = (admin.post("/mypuls/chatter/set_discord", data={"name": "Tsiry", "discord": "inconnu99"}).get_json() or {})
            check("pseudo que le bot ne trouve pas : garde, mais dit introuvable",
                  j.get("ok") and j.get("discord") == "inconnu99" and j.get("trouve") is False
                  and j.get("verifiable") is True and not j.get("avatar"), j)
            j = (admin.post("/mypuls/chatter/set_discord",
                            data={"name": "Indéterminé (Créatrice)", "discord": "x"}).get_json() or {})
            check("« Indéterminé (Créatrice) » n'est pas un chatteur : rien a relier", j.get("ok") is False, j)
            j = (admin.post("/mypuls/chatter/set_discord", data={"name": "Tsiry", "discord": ""}).get_json() or {})
            check("pseudo vide : le lien est retire", j.get("ok") and mypuls.get_chatter_discord("Tsiry") == "", j)

            # ---- deposer la photo d'une model (cookie MyPuls absent du serveur)
            import io
            JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 30
            anonyme = app.test_client()
            depot = "/mypuls/avatar/3673/deposer"
            r = anonyme.post(depot, data={"photo": (io.BytesIO(JPEG), "a.jpg")}, content_type="multipart/form-data")
            check("depot sans session ni jeton : refuse (403)", r.status_code == 403, r.status_code)
            check("un role restreint ne peut pas demander de jeton (403)",
                  chatteur.get("/mypuls/avatars/jeton").status_code == 403)
            jeton = (admin.get("/mypuls/avatars/jeton").get_json() or {}).get("jeton") or ""
            check("un acces complet recoit un jeton de depot", len(jeton) == 32)
            r = anonyme.post(depot, data={"jeton": "faux" * 8, "photo": (io.BytesIO(JPEG), "a.jpg")},
                             content_type="multipart/form-data")
            check("un jeton invente : refuse (403)", r.status_code == 403, r.status_code)
            r = anonyme.post(depot, data={"jeton": jeton, "photo": (io.BytesIO(b"<html>pas une image</html>"), "a.jpg")},
                             content_type="multipart/form-data")
            check("avec le jeton, autre chose qu'une image : refuse (400)", r.status_code == 400, r.status_code)
            r = anonyme.post("/mypuls/avatar/424242/deposer", data={"jeton": jeton, "photo": (io.BytesIO(JPEG), "a.jpg")},
                             content_type="multipart/form-data")
            check("avec le jeton, un compte que le site ne connait pas : refuse (404)", r.status_code == 404, r.status_code)
            r = anonyme.post(depot, data={"jeton": jeton, "photo": (io.BytesIO(JPEG), "a.jpg")},
                             content_type="multipart/form-data")
            check("avec le jeton, la photo d'une model connue : acceptee, et la reponse est lisible depuis mypuls.app",
                  r.status_code == 200 and (r.get_json() or {}).get("ok")
                  and r.headers.get("Access-Control-Allow-Origin") == "https://mypuls.app", (r.status_code, r.get_json()))
            sauve_session = mypuls._make_session
            try:
                mypuls._make_session = lambda: None          # aucun cookie sur le serveur
                r = admin.get("/mypuls/avatar/3673")
                check("... elle est servie ensuite, meme sans aucun cookie MyPuls",
                      r.status_code == 200 and r.data == JPEG and r.mimetype == "image/jpeg", (r.status_code, r.mimetype))
                r = admin.get("/mypuls/avatar/1116")
                check("... une model sans photo deposee : 404, et la reponse n'est pas gardee",
                      r.status_code == 404 and "no-store" in (r.headers.get("Cache-Control") or ""), (r.status_code, r.headers.get("Cache-Control")))
            finally:
                mypuls._make_session = sauve_session

            # ---- le complement
            url = "/mypuls/chatters/complement.json?start=2026-11-01&end=2026-11-15"
            check("complement : refuse sans session (401)", app.test_client().get(url).status_code == 401)
            monteur = app.test_client()
            with monteur.session_transaction() as s:
                s["auth"], s["username"], s["role"] = True, "mont1", "montage"
            check("complement : refuse a un role qui n'a pas l'ecran des revenus (403)",
                  monteur.get(url).status_code == 403, monteur.get(url).status_code)
            # Le role « chatter » possede l'onglet Revenus : il lit ici ce
            # qu'il voit deja sur la page, rien de plus.
            check("complement : suit la garde de l'onglet (un role qui a l'ecran le lit)",
                  chatteur.get(url).status_code == 200, chatteur.get(url).status_code)
            comp = admin.get(url).get_json() or {}
            check("complement : rendu a l'admin, sans erreur", comp.get("ok") is True and comp.get("erreurs") == [],
                  comp.get("erreurs"))

            # ---- le planning des chatteurs : il se sert des memes fonctions Discord
            # Le 18/11/2026, en refaisant les photos Discord de cette page, la
            # fonction _etat_discord a ete supprimee alors que le planning
            # l'appelle : « Erreur de chargement » pendant des heures, sans une
            # ligne au journal. Aucun test ne rendait le planning avec un pseudo.
            import chatting
            sauve_chat = (chatting.DATA_DIR, chatting.PLANNING_FILE)
            chatting.DATA_DIR = pathlib.Path(tmp) / "data"
            chatting.PLANNING_FILE = chatting.DATA_DIR / "chatting_planning.json"
            try:
                edt = chatting.create_edt("Planning MYM")
                for pseudo_dc in ("ba_doo", "inconnu_du_serveur", ""):
                    ligne = chatting.add_row(edt["id"], "08h-14h")
                    chatting.update_cell(edt["id"], ligne["id"], "discord_username", pseudo_dc)
                r = admin.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"})
                plan = r.get_data(as_text=True)
                check("planning des chatteurs : l'onglet se charge avec des pseudos Discord dans ses lignes",
                      r.status_code == 200 and "Erreur de chargement" not in plan
                      and plan.count("data-field='discord_username'") == 3, (r.status_code, plan[:120]))
                check("... un pseudo trouve porte sa photo et « Rattache a », un pseudo absent est signale",
                      "Rattache a Baadooo" in plan and "cdn.discordapp.com/avatars/42" in plan
                      and "inconnu_du_serveur" in plan and "⚠" in plan)
                bord, titre, pastille = w._etat_discord("ba_doo", 2, "")
                check("... et le verdict vient d'une seule fonction, toujours la (bordure verte pour un pseudo trouve)",
                      bord == "#22c55e" and titre == "Rattache a Baadooo" and "<img" in pastille, (bord, titre))
                check("... sans pseudo : rien a dire, rien a accuser", w._etat_discord("", 0, "")[0] == "#2a2a2a")
                # Un onglet qui plante doit l'ECRIRE au journal.
                import io, contextlib
                sauve_rendu = w._render_chatplanning_html
                tampon = io.StringIO()
                try:
                    w._render_chatplanning_html = lambda: (_ for _ in ()).throw(NameError("fonction_disparue"))
                    appli2 = w.create_app()
                    appli2.config["TESTING"] = True
                    c2 = appli2.test_client()
                    with c2.session_transaction() as s2:
                        s2["auth"], s2["username"], s2["role"] = True, "boss", "owner"
                    with contextlib.redirect_stdout(tampon), contextlib.redirect_stderr(tampon):
                        casse = c2.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                finally:
                    w._render_chatplanning_html = sauve_rendu
                check("un onglet qui plante affiche son message ET ecrit la cause au journal (plus jamais en silence)",
                      "Erreur de chargement" in casse and "chatplanning" in tampon.getvalue()
                      and "fonction_disparue" in tampon.getvalue(), tampon.getvalue()[-200:])
                # ---- les roles Discord du planning : creer, ranger, afficher
                import planning_roles as pr_site
                import verif_discord
                noms_r = [x["nom"] for x in pr_site.roles_attendus()]
                serveur_r = {"roles": [{"id": "1", "name": "CHETTER MYM", "permissions": "0"}], "droit": False, "postes": []}

                def faux_http(bot, methode, chemin, **kw):
                    if methode == "POST" and chemin.endswith("/roles"):
                        if not serveur_r["droit"]:
                            return 403, {"message": "Missing Permissions"}
                        serveur_r["postes"].append(kw.get("json"))
                        serveur_r["roles"].append({"id": str(200 + len(serveur_r["roles"])), "name": kw["json"]["name"],
                                                   "permissions": "0"})
                        return 200, serveur_r["roles"][-1]
                    if methode == "GET" and chemin.endswith("/roles"):
                        return 200, list(serveur_r["roles"])
                    return 404, {}
                sauve_r = (w._chatting_par_rest, w._membres_chatting_par_rest, verif_discord._http)
                w._chatting_par_rest = lambda: {"bot": {"id": "siri", "nom": "Siri"}, "gid": "777", "nom": "YouLab AGENCY"}
                membres_r = []
                w._membres_chatting_par_rest = lambda: list(membres_r)
                verif_discord._http = faux_http
                w._CHATTING_REST.update({"roles": None, "roles_ts": 0.0, "rangement_ts": time.time()})
                try:
                    check("roles du planning : refuse sans session (401) et a un chatteur (403)",
                          app.test_client().post("/chatting/roles/creer").status_code == 401
                          and chatteur.post("/chatting/roles/creer").status_code == 403
                          and chatteur.post("/chatting/roles/ranger").status_code == 403)
                    jc = admin.post("/chatting/roles/creer").get_json() or {}
                    check("creer les roles sans le droit : Discord refuse, le site le DIT et donne le lien du droit, rien n'est cree",
                          jc.get("ok") is False and "Gérer les rôles" in (jc.get("message") or "")
                          and "permissions=268435456" in (jc.get("lien") or "") and serveur_r["postes"] == [], jc)
                    serveur_r["droit"] = True
                    jc = admin.post("/chatting/roles/creer").get_json() or {}
                    check("creer les roles avec le droit : les 16, sans aucune permission, et rien d'autre n'est touche",
                          jc.get("ok") is True and [x["name"] for x in serveur_r["postes"]] == noms_r
                          and all(x["permissions"] == "0" and x["mentionable"] is False for x in serveur_r["postes"])
                          and serveur_r["roles"][0]["name"] == "CHETTER MYM", jc.get("message"))
                    jc2 = admin.post("/chatting/roles/creer").get_json() or {}
                    check("... recliquer ne cree rien en double", jc2.get("ok") is True and len(serveur_r["postes"]) == 16, jc2)
                    ident_r = {x["name"]: x["id"] for x in serveur_r["roles"]}
                    membres_r.append({"id": "42", "username": "ba_doo", "affiche": "Baadooo", "pseudos": ["ba_doo", "Baadooo"],
                                      "avatar_url": "", "roles": [ident_r["20h-02h"], ident_r["Sarah MYM"], ident_r["Kiara MYM"]]})
                    membres_r.append({"id": "43", "username": "tout_neuf", "affiche": "Tout Neuf", "pseudos": ["tout_neuf"],
                                      "avatar_url": "", "roles": [ident_r["14h-20h"], ident_r["Alicia MYM"]]})
                    jr = admin.post("/chatting/roles/ranger").get_json() or {}
                    lignes_r = {x["discord_username"]: x for x in chatting.get_edt(edt["id"])["rows"] if x.get("discord_username")}
                    check("ranger : la ligne de ba_doo passe de 08h-14h a 20h-02h avec « Kiara+Sarah », un nouveau est cree",
                          jr.get("ok") is True and lignes_r["ba_doo"]["creneau"] == "20h-02h"
                          and lignes_r["ba_doo"]["modele"] == "Kiara+Sarah" and lignes_r["tout_neuf"]["creneau"] == "14h-20h"
                          and lignes_r["tout_neuf"]["modele"] == "Alicia" and lignes_r["tout_neuf"]["pseudo"] == "Tout Neuf",
                          (jr.get("message"), {k: (v["creneau"], v["modele"]) for k, v in lignes_r.items()}))
                    check("... la ligne d'un pseudo sans role n'a pas bouge",
                          lignes_r["inconnu_du_serveur"]["creneau"] == "08h-14h" and not lignes_r["inconnu_du_serveur"].get("roles_etat"))
                    plan2 = admin.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    # 20/12/2026 : seules les lignes qu'un role de shift a rangees s'affichent
                    check("planning : une ligne sans role de shift est masquee, celles des roles restent",
                          "value='inconnu_du_serveur'" not in plan2 and "value='ba_doo'" in plan2
                          and "value='tout_neuf'" in plan2 and "id='chat-sans-role'" in plan2
                          and "sans_role=1" in plan2 and "les afficher" in plan2,
                          plan2[plan2.find("id='chat-sans-role'"):][:400] if "id='chat-sans-role'" in plan2 else "note absente")
                    plan2_tout = admin.get("/?lazy=chatplanning&sans_role=1", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    check("... rien n'est efface : « les afficher » la remontre, et propose de revenir aux roles",
                          "value='inconnu_du_serveur'" in plan2_tout and "value='ba_doo'" in plan2_tout
                          and "n’afficher que les rôles" in plan2_tout
                          and len(chatting.get_edt(edt["id"])["rows"]) == len(lignes_r) + sum(
                              1 for x in chatting.get_edt(edt["id"])["rows"] if not x.get("discord_username")),
                          plan2_tout[plan2_tout.find("id='chat-sans-role'"):][:400])
                    check("la barre « Rôles Discord » dit ce qui a ete range, sans role a creer, avec le bouton",
                          "id='chat-roles'" in plan2 and "<b>2</b> lignes rangées" in plan2 and "rôles à créer" not in plan2
                          and "Ranger maintenant" in plan2 and "rangé d&#x27;après ses rôles Discord" in plan2,
                          plan2[plan2.find("id='chat-roles'"):][:300] if "id='chat-roles'" in plan2 else "barre absente")
                    # un chatteur qui n'a que le role MYM du serveur et un shift, et un autre sans shift
                    serveur_r["roles"].append({"id": "900", "name": "CHETTER MYM", "permissions": "0"})
                    membres_r.append({"id": "44", "username": "mym_seul", "affiche": "Mym Seul", "pseudos": ["mym_seul"],
                                      "avatar_url": "", "roles": ["900", ident_r["02h-08h"]]})
                    membres_r.append({"id": "45", "username": "pas_de_shift", "affiche": "Pas De Shift", "pseudos": ["pas_de_shift"],
                                      "avatar_url": "", "roles": ["900"]})
                    admin.post("/chatting/roles/ranger")
                    lignes_p = {x["discord_username"]: x for x in chatting.get_edt(edt["id"])["rows"] if x.get("discord_username")}
                    plan_p = admin.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    check("role CHETTER MYM + shift, sans role de model : range dans le planning MYM ; sans shift : nomme dans la barre",
                          lignes_p["mym_seul"]["creneau"] == "02h-08h" and "pas_de_shift" not in lignes_p
                          and "1 ont le rôle MYM ou OF mais pas de rôle de shift : Pas De Shift" in plan_p
                          and "Rangés sans rôle de model" in plan_p and "Mym Seul" in plan_p,
                          plan_p[plan_p.find("id='chat-roles'"):][:500] if "id='chat-roles'" in plan_p else "barre absente")
                    membres_r[:] = membres_r[:2]
                    membres_r[0]["roles"] = []
                    admin.post("/chatting/roles/ranger")
                    plan3_roles = admin.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    check("role retire : la ligne quitte l'ecran toute seule (masquee, pas effacee)",
                          plan3_roles.count("chat-role-perdu") == 0 and len(chatting.get_edt(edt["id"])["rows"]) == 5,
                          plan3_roles.count("chat-role-perdu"))
                    plan3 = admin.get("/?lazy=chatplanning&sans_role=1", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    check("role retire : les lignes restent et portent « rôle retiré », la barre nomme les chatteurs",
                          len(chatting.get_edt(edt["id"])["rows"]) == 5 and plan3.count("chat-role-perdu") == 2
                          and "Rôle retiré, ligne gardée : " in plan3 and "Baadooo (20h-02h)" in plan3
                          and "Mym Seul (02h-08h)" in plan3,
                          plan3[plan3.find("id='chat-roles'"):][:500])
                    # nom et Discord qui designent deux personnes : dit sur la ligne ET dans la barre
                    membres_r.append({"id": "46", "username": "ronel0753", "affiche": "✅Ronel MYM 20 2H EMMA",
                                      "pseudos": ["ronel0753"], "avatar_url": "", "roles": ["900", ident_r["02h-08h"]]})
                    membres_r.append({"id": "47", "username": "yedia0439", "affiche": "✅ Yédia 🐬 ( 20-02)",
                                      "pseudos": ["yedia0439"], "avatar_url": "", "roles": ["900", ident_r["14h-20h"]]})
                    ligne_d = chatting.add_row(edt["id"], "20h-02h")
                    chatting.update_cell(edt["id"], ligne_d["id"], "pseudo", "Ronel")
                    chatting.update_cell(edt["id"], ligne_d["id"], "discord_username", "yedia0439")
                    nb_d = len(chatting.get_edt(edt["id"])["rows"])
                    jd = admin.post("/chatting/roles/ranger").get_json() or {}
                    plan_d = admin.get("/?lazy=chatplanning&sans_role=1", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    ronel_d = [x for x in chatting.get_edt(edt["id"])["rows"] if x["id"] == ligne_d["id"]][0]
                    check("nom et Discord de deux personnes : la ligne reste a sa place, porte « autre Discord ? », la barre dit quel pseudo mettre",
                          ronel_d["creneau"] == "20h-02h" and ronel_d["roles_etat"] == "discordant"
                          and plan_d.count("chat-role-discordant") == 1
                          and "Nom et Discord ne concordent pas sur 1 ligne" in plan_d
                          and "« Ronel » (20h-02h) porte le Discord de Yédia → le sien : <b>ronel0753</b>" in plan_d
                          and "Attendent cette correction pour être rangés" in plan_d
                          and "ne concordent pas" in (jd.get("message") or "")
                          and len(chatting.get_edt(edt["id"])["rows"]) == nb_d + 1,       # + la ligne de Yedia, pas de doublon de Ronel
                          (jd.get("message"), plan_d[plan_d.find("Nom et Discord"):][:300]))
                    chatting.update_cell(edt["id"], ligne_d["id"], "discord_username", "ronel0753")
                    check("... le manager corrige la case : la marque tombe tout de suite, sans attendre le rangement suivant",
                          not [x for x in chatting.get_edt(edt["id"])["rows"] if x["id"] == ligne_d["id"]][0].get("roles_etat"))
                    admin.post("/chatting/roles/ranger")
                    ronel_d = [x for x in chatting.get_edt(edt["id"])["rows"] if x["id"] == ligne_d["id"]][0]
                    check("... et au rangement suivant la ligne suit son role (02h-08h)",
                          ronel_d["creneau"] == "02h-08h" and ronel_d["roles_etat"] == "ok", ronel_d)
                    # la paie fait foi : les Discord deja relies la-bas sont repris, l'ancien pseudo reste au journal
                    membres_r.append({"id": "155168550192742407", "username": "elna_dc", "affiche": "Elnadèse",
                                      "pseudos": ["elna_dc"], "avatar_url": "", "roles": []})
                    mypuls.set_discord("compte-herab@test", "herad_abol", nom="✅Hér Ab  MYM 20 2H")
                    mypuls.set_discord("compte-elna@test", "155168550192742407", nom="Elnadèse")   # relie par IDENTIFIANT
                    ids_p = {}
                    for nom_p, dc_p in (("Hér Ab", "yedia0439"), ("Elnadèse", "")):
                        l_p = chatting.add_row(edt["id"], "20h-02h")
                        chatting.update_cell(edt["id"], l_p["id"], "pseudo", nom_p)
                        chatting.update_cell(edt["id"], l_p["id"], "discord_username", dc_p)
                        ids_p[nom_p] = l_p["id"]
                    jp = admin.post("/chatting/roles/ranger").get_json() or {}
                    apres_p = {x["id"]: x for x in chatting.get_edt(edt["id"])["rows"]}
                    plan_r = admin.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    journal_p = [(x["ligne"], x["de"], x["a"]) for x in pr_site.journal_des_reprises()]
                    check("la paie fait foi : la ligne « Hér Ab » qui portait le Discord de Yedia recoit le sien, et l'ancien reste au journal",
                          apres_p[ids_p["Hér Ab"]]["discord_username"] == "herad_abol"
                          and ("Hér Ab", "yedia0439", "herad_abol") in journal_p
                          and "2 Discord repris de la paie" in (jp.get("message") or ""), (jp.get("message"), journal_p))
                    check("... un chatteur relie dans la paie par son IDENTIFIANT : la case vide recoit son pseudo (traduit par la liste des membres)",
                          apres_p[ids_p["Elnadèse"]]["discord_username"] == "elna_dc" and ("Elnadèse", "", "elna_dc") in journal_p)
                    check("... la barre le dit, avant → maintenant",
                          "2 Discord repris de la paie" in plan_r and "yedia0439 → <b>herad_abol</b>" in plan_r
                          and "« Elnadèse » (20h-02h) : <b>elna_dc</b>" in plan_r,
                          plan_r[plan_r.find("Discord repris"):][:300] if "Discord repris" in plan_r else "ligne absente")
                    vue_c = chatteur.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
                    check("un chatteur voit le planning mais pas la barre des roles ni ses boutons",
                          "data-field='discord_username'" in vue_c and "id='chat-roles'" not in vue_c)
                    if shutil.which("node"):
                        rates_p = []
                        for i_s, bloc_s in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", plan2, re.S)):
                            f_s = pathlib.Path(tmp) / ("planning_%d.js" % i_s)
                            f_s.write_text(bloc_s, encoding="utf-8")
                            if subprocess.run([shutil.which("node"), "--check", str(f_s)], capture_output=True).returncode != 0:
                                rates_p.append(i_s)
                        check("les scripts de la page du planning passent node --check (le bouton des roles y est)",
                              not rates_p and "window.chatRoles" in plan2, rates_p)
                finally:
                    w._chatting_par_rest, w._membres_chatting_par_rest, verif_discord._http = sauve_r
            finally:
                chatting.DATA_DIR, chatting.PLANNING_FILE = sauve_chat

            # ---- managers et mini-boss : acces complets seulement
            url_m = "/mypuls/managers.json?start=2026-11-01&end=2026-11-15"
            check("managers : refuse sans session (401)", app.test_client().get(url_m).status_code == 401)
            check("managers : refuse a un chatteur, qui a pourtant l'onglet Revenus (403)",
                  chatteur.get(url_m).status_code == 403, chatteur.get(url_m).status_code)
            jm = admin.get(url_m).get_json() or {}
            check("managers : l'admin recoit la matrice, les 4 shifts et une liste vide",
                  jm.get("ok") is True and jm.get("personnes") == [] and len(jm.get("creneaux") or []) == 4
                  and "1116" in (jm.get("matrice") or {}).get("lignes", {}), jm.get("erreur"))
            fiche = {"role": "manager", "nom": "Ghost", "pct": 10, "discord": "ba_doo", "cases": {"1116": [[8, 14]]}}
            corps = {"fiche": fiche, "start": "2026-11-01", "end": "2026-11-15"}
            r = chatteur.post("/mypuls/managers/enregistrer", json=corps)
            check("managers : un role restreint ne peut rien enregistrer (403)", r.status_code == 403, r.status_code)
            import revenus_managers as rm_site
            check("... et rien n'a ete ecrit", rm_site.personnes() == [])
            jr = admin.post("/mypuls/managers/enregistrer", json=corps).get_json() or {}
            pers = jr.get("personne") or {}
            # Lolatacrush, 8h-14h : 100 + 15,33 (sans chatteur) + 20 euros, a 1,10
            check("managers : cree, et la fiche revient recalculee sur la periode (148,86 $ -> 14,89 $ a 10 %)",
                  jr.get("ok") is True and pers.get("ca") == 148.86 and pers.get("a_payer") == 14.89, pers)
            check("... la part sans chatteur est dite (16,86 $)", pers.get("sans_chatteur") == 16.86, pers.get("sans_chatteur"))
            check("... et la photo Discord est trouvee et retenue",
                  pers.get("discord_trouve") is True and "cdn.discordapp.com" in (pers.get("photo") or ""), pers.get("photo"))
            check("... les plages reviennent en heures, et la matrice porte les 24 heures",
                  pers.get("cases") == {"1116": [[8, 14]]} and len(jm["matrice"]["lignes"]["1116"]["heures"]) == 24, pers.get("cases"))
            jl = admin.post("/mypuls/managers/enregistrer", json={"fiche": {"id": pers.get("id"), "cases": {"1116": [[10, 11]]}},
                                                                "start": "2026-11-01", "end": "2026-11-15"}).get_json() or {}
            check("managers : des heures libres (10h-11h) : seule la vente de 10 h compte (110 $)",
                  (jl.get("personne") or {}).get("ca") == 110.0 and (jl.get("personne") or {}).get("cases") == {"1116": [[10, 11]]},
                  jl.get("personne"))
            jo = admin.post("/mypuls/managers/enregistrer", json={"fiche": {"id": pers.get("id"), "cases": {"3106": [[14, 20], [8, 14]]}},
                                                                "start": "2026-11-01", "end": "2026-11-15"}).get_json() or {}
            check("managers : sur une model OnlyFans, la paie est sur le NET (320 $ brut -> 256 $ -> 25,60 $ a 10 %)",
                  (jo.get("personne") or {}).get("ca") == 256.0 and (jo.get("personne") or {}).get("a_payer") == 25.6
                  and (jo.get("personne") or {}).get("frais_of") == 64.0, jo.get("personne"))
            # ---- le meme manager paye sur son equipe de chatteurs, puis remis sur son carre
            mat_c = ((admin.get(url_m).get_json() or {}).get("matrice") or {})
            premier = (mat_c.get("ordre_chatteurs") or [""])[0]
            check("managers : la matrice porte le net de chaque chatteur",
                  bool(premier) and (mat_c.get("chatteurs") or {}).get(premier, {}).get("total", 0) > 0, mat_c.get("ordre_chatteurs"))
            je = admin.post("/mypuls/managers/enregistrer", json={
                "fiche": {"id": pers.get("id"), "base": "equipe", "chatteurs": [premier.upper()]},
                "start": "2026-11-01", "end": "2026-11-15"}).get_json() or {}
            pe = je.get("personne") or {}
            check("managers : paye sur son equipe, la fiche revient avec le chiffre de SES chatteurs (10 %)",
                  je.get("ok") is True and pe.get("base") == "equipe" and pe.get("chatteurs") == [premier]
                  and pe.get("nb_chatteurs") == 1 and pe.get("ca") == mat_c["chatteurs"][premier]["total"]
                  and pe.get("a_payer") == round(pe.get("ca") * 0.10, 2), pe)
            check("... son carre est garde pendant ce temps", pe.get("cases") == {"3106": [[8, 14], [14, 20]]}, pe.get("cases"))
            admin.post("/mypuls/managers/enregistrer", json={"fiche": {"id": pers.get("id"), "base": "cases", "cases": {"1116": [[8, 14]]}}})
            ko = admin.post("/mypuls/managers/enregistrer", json={"fiche": {"id": pers.get("id"), "pct": "abc"}}).get_json() or {}
            check("managers : un pourcentage illisible est refuse avec son message", ko.get("ok") is False and "ourcentage" in (ko.get("erreur") or ""), ko)
            rp = admin.post("/mypuls/managers/paye", json={"id": pers.get("id"), "start": "2026-11-01", "end": "2026-11-15", "paye": True})
            check("managers : « Paye » retient le montant calcule PAR LE SERVEUR ce jour-la (14,89 $)",
                  (rp.get_json() or {}).get("paye_montants") == {pers.get("id"): 14.89}
                  and (admin.get(url_m).get_json() or {}).get("paye_montants") == {pers.get("id"): 14.89}, rp.get_json())
            check("managers : « Paye » coche pour la periode affichee, pas pour une autre",
                  (rp.get_json() or {}).get("paye") == [pers.get("id")]
                  and (admin.get(url_m).get_json() or {}).get("paye") == [pers.get("id")]
                  and (admin.get("/mypuls/managers.json?start=2026-10-16&end=2026-10-31").get_json() or {}).get("paye") == [])
            check("... un chatteur ne peut ni cocher ni retirer (403)",
                  chatteur.post("/mypuls/managers/paye", json={"id": pers.get("id"), "start": "a", "end": "b", "paye": True}).status_code == 403
                  and chatteur.post("/mypuls/managers/retirer", json={"id": pers.get("id")}).status_code == 403)
            w._render_mypuls_section_html.invalidate()
            vue_chatteur = chatteur.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
            check("la page servie a un chatteur ne contient ni le nom du manager ni ce qu'il touche",
                  "Ghost" not in vue_chatteur and "$14.89" not in vue_chatteur and "148.86" not in vue_chatteur
                  and "mypuls_managers" not in vue_chatteur and "window.__mpManagersUrl" in vue_chatteur)
            check("managers : retirer range la fiche de cote",
                  (admin.post("/mypuls/managers/retirer", json={"id": pers.get("id")}).get_json() or {}).get("ok") is True
                  and (admin.get(url_m).get_json() or {}).get("personnes") == []
                  and len(rm_site.charger()["retires"]) == 1)

            # ---- les posts (case « Posts » du bloc du haut)
            url_p = "/mypuls/chatters/posts.json?start=2026-11-01&end=2026-11-15"
            check("posts : refuse sans session (401)", app.test_client().get(url_p).status_code == 401)
            check("posts : refuse a un role qui n'a pas l'ecran des revenus (403)",
                  monteur.get(url_p).status_code == 403, monteur.get(url_p).status_code)
            sauve_p = (mypuls.api_overview, mypuls.api_configured, mypuls.api_creators_cached,
                       mypuls.api_creator_stats_cached)
            appels_p = []

            def faux_agregat(d0, d1, taux=1.14, force=False, exclude=None, segment="all"):
                appels_p.append((segment, tuple(sorted(exclude or ()))))
                of, mym = {"all": (80.0, 7.4), "mym": (0.0, 7.4), "of_us": (60.0, 0.0), "of_fr": (20.0, 0.0)}[segment]
                return {"ok": True, "types": {"Posts": of + mym, "Messages": 999.0},
                        "types_of": {"Posts": of}, "types_mym": {"Posts": mym}, "errors": [], "manquantes": []}
            try:
                mypuls.api_overview = faux_agregat
                mypuls.api_configured = lambda: True
                mypuls.api_creators_cached = lambda force=False: [{"id": 1, "active": True}, {"id": 2, "active": False}]
                lus = []
                mypuls.api_creator_stats_cached = lambda cid, d0, d1: lus.append(cid) or {"ok": True}
                rp = admin.get(url_p).get_json() or {}
                check("posts : par segment, [net, brut] -- le brut remonte chaque plateforme a son taux (OF /0,80, MYM /0,74)",
                      rp.get("ok") is True and rp.get("posts") == {"all": [87.4, 110.0], "mym": [7.4, 10.0],
                                                                    "of_us": [60.0, 75.0], "of_fr": [20.0, 25.0]},
                      rp)
                check("... lu par la fonction du Dashboard, avec la meme liste de models ecartees",
                      [a[0] for a in appels_p] == ["all", "mym", "of_us", "of_fr"]
                      and all(a[1] == tuple(sorted(w.MODELES_ECARTES_REVENUS)) for a in appels_p), appels_p)
                check("... et les creatrices actives sont lues une a une avant l'agregat (pas de rafale)",
                      lus == [1], lus)
                long_p = admin.get("/mypuls/chatters/posts.json?start=2026-01-01&end=2026-11-18").get_json() or {}
                check("posts : au-dela de 90 jours, rien (MyPuls refuse), sans erreur",
                      long_p.get("posts") is None and long_p.get("erreurs") == [] and len(appels_p) == 4, long_p)
                check("posts : rien de partiel quand tout est lu", rp.get("partiel") is False, rp.get("partiel"))
                mypuls.api_overview = lambda *a, **k: dict(faux_agregat(*a, **k), manquantes=[{"nom": "n°3867"}])
                check("posts : une creatrice que MyPuls ne voit plus du tout ne rend pas le chiffre « partiel »",
                      (admin.get(url_p).get_json() or {}).get("partiel") is False)
                mypuls.api_overview = lambda *a, **k: dict(faux_agregat(*a, **k), errors=["Lia: 429"])
                check("posts : une lecture ratee, si -- le chiffre est alors un minimum",
                      (admin.get(url_p).get_json() or {}).get("partiel") is True)
                mypuls.api_overview = lambda *a, **k: {"ok": False, "error": "Quota MyPuls atteint (429)"}
                ko = admin.get(url_p).get_json() or {}
                check("posts : MyPuls en panne -> pas de chiffre, et la cause est dite",
                      ko.get("posts") is None and "429" in " ".join(ko.get("erreurs") or []), ko)
            finally:
                (mypuls.api_overview, mypuls.api_configured, mypuls.api_creators_cached,
                 mypuls.api_creator_stats_cached) = sauve_p

            # ---- les adresses de paiement (16/12/2026 : « fais comme pour les VA, le QR code »)
            # Adresses inventees : aucune n'est celle de quelqu'un.
            ADR_SOL = "7Yk3mPq9RtVbN2cXzL5wHd8FgJ4sKa6UeQoTiWnBvCxE"
            ADR_LONGUE = "z" * 190
            mypuls.set_crypto_address("mazid", "USDC", "Solana", ADR_SOL)
            mypuls.set_crypto_address("Baadooo", "ETH", "Ethereum (ERC20)", ADR_LONGUE)
            mypuls.set_crypto_file("moyle@example.com", "moyle.png")
            # Mobile money (17/12/2026) : numero invente, enregistre PAR LA ROUTE.
            NUMERO = "+261 34 12 345 67"
            admin.post("/mypuls/chatter/set_crypto", data={"name": "Tsiry", "crypto_type": "momo",
                                                           "crypto_network": "MVola", "crypto_address": NUMERO})
            fiche_momo = mypuls.get_chatter_meta("Tsiry")
            check("mobile money : la route enregistre l'operateur et le numero d'un chatteur",
                  fiche_momo["crypto_type"] == mypuls.MOBILE_MONEY and fiche_momo["crypto_network"] == "MVola"
                  and fiche_momo["crypto_address"] == NUMERO, fiche_momo)
            admin.post("/mypuls/chatter/set_crypto", data={"name": "Tsiry", "crypto_type": "MOMO",
                                                           "crypto_network": "MVola", "crypto_address": ADR_SOL})
            admin.post("/mypuls/chatter/set_crypto", data={"name": "mazid", "crypto_type": "USDC",
                                                           "crypto_network": "Solana", "crypto_address": NUMERO})
            check("... une adresse crypto sous « Mobile money », un numero sous une crypto : refuses, rien n'est ecrase",
                  mypuls.get_chatter_meta("Tsiry")["crypto_address"] == NUMERO
                  and mypuls.get_chatter_meta("mazid")["crypto_address"] == ADR_SOL)
            # ---- la page
            # Comme en ligne le 18/11/2026 : la lecture par cookie ne rend rien.
            mypuls.list_creators = lambda force_refresh=False: {"ok": False, "error": "cookie"}
            w._render_mypuls_section_html.invalidate()
            page = admin.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
            m = re.search(r"window\.__mpCreatorAvatars=(\{.*?\});</script>", page, re.S)
            photos = json.loads(m.group(1)) if m else {}
            check("les photos des models sont la meme quand la lecture par cookie rend vide",
                  str(photos.get("Lola ღ")).startswith("/mypuls/avatar/3673?j=") and len(photos) == 5, photos)
            check("la liste des chatteurs est dans la page", "id='mp-tab-chatters'" in page, len(page))
            check("les deux boutons du tableau de bord y sont ($ / €, Net / Brut)",
                  "mp-fx-cur" in page and "mp-fx-mode" in page and "mpFxToggle('mode')" in page)
            # 16/12/2026 : « Brut » reste en memoire du navigateur faisait prendre
            # 1 315,63 $ pour une erreur face aux 907,08 EUR net de MyPuls.
            ui_js = (pathlib.Path(rc.__file__).resolve().parent / "revenus_ui.js").read_text(encoding="utf-8")
            corps_brut = ui_js.split("function enBrut()", 1)[1].split("\n", 1)[0]
            check("la page s'ouvre en Net : « Brut » tient le temps de l'onglet, plus dans la memoire du navigateur",
                  "sessionStorage" in corps_brut and "localStorage" not in corps_brut
                  and "setItem('vabot_dash_mode'" not in ui_js and "sessionStorage.setItem(CLE_BRUT" in ui_js, corps_brut)
            # 21/12/2026 : « 16 916,81 € + 48 176,23 $ » (MYM en euros, OnlyFans
            # en dollars) — « soit euro soit dollar, je veux pas les deux ».
            corps_devise = ui_js.split("function devise()", 1)[1].split("\n", 1)[0]
            check("une seule devise a la fois : dollars par defaut, euros au clic, jamais « € + $ »",
                  "'ORIG'" not in corps_devise and "'USD'" in corps_devise and "'EUR'" in corps_devise
                  and "vabot_dash_cur" not in ui_js.split("function devise()", 1)[1][:4000]
                  and "'€ + $'" not in ui_js and "ecrireOrigine" not in ui_js
                  and "argentDe(tous, 'v')" in ui_js, corps_devise)
            check("... le net OnlyFans est arrondi vente par vente, comme MyPuls (10 489,75 $, pas 10 489,77 $)",
                  "centimes(a * (1 - FRAIS.of))" in ui_js.split("function base(", 1)[1].split("}", 1)[0])
            m = re.search(r"window\.__mpChatterExtra = (\{.*?\});</script>", page, re.S)
            extra = json.loads(m.group(1)) if m else {}
            check("le Discord relie de Baadooo arrive avec sa photo",
                  extra.get("Baadooo", {}).get("avatar", "").startswith("https://cdn.discordapp.com/"), extra)
            check("la liste des membres n'est PAS dans la page (elle est servie a tous les roles)",
                  "<datalist id='mp-discord-membres'></datalist>" in page and "value='ba_doo'" not in page)
            w._serveur_chatting = lambda: {"nom": "YouLab AGENCY", "source": "bot"}
            j = admin.get("/mypuls/chatters/membres_discord.json").get_json() or {}
            check("... elle est lue a part par un acces complet, pour le serveur de chatting",
                  j.get("ok") and "value='ba_doo'" in (j.get("options") or "") and j.get("nb") == 2
                  and j.get("serveur") == "YouLab AGENCY", j)
            w._serveur_chatting = lambda: {}
            j = admin.get("/mypuls/chatters/membres_discord.json").get_json() or {}
            check("... aucun bot sur le serveur de chatting : liste VIDE (on ne propose pas les VA a la place)",
                  j.get("ok") and j.get("options") == "" and j.get("nb") == 0 and j.get("serveur") == "", j)
            check("... et le lien pour inviter le bot lecteur est fourni, sans permission",
                  "permissions=0" in (j.get("invitation") or ""), j.get("invitation"))
            check("... et refusee a un role restreint, meme s'il a l'onglet Revenus (403)",
                  chatteur.get("/mypuls/chatters/membres_discord.json").status_code == 403,
                  chatteur.get("/mypuls/chatters/membres_discord.json").status_code)
            m = re.search(r"window\.__mpTransactions = (\[.*?\]);</script>", page, re.S)
            tx = json.loads(m.group(1)) if m else []
            check("chaque vente porte sa famille (PPV / pourboire)",
                  len(tx) == 12 and sorted({t.get("k") for t in tx}) == ["p", "t"], [t.get("k") for t in tx])
            sans = [t for t in tx if t.get("h") == rc.SANS_CHATTEUR]
            check("les 2 ventes sans chatteur portent le nom de leur ligne (plus de cle vide)",
                  len(sans) == 2 and not [t for t in tx if not t.get("h")], [t.get("h") for t in tx])
            check("... et cette ligne existe dans le tableau, jamais payee",
                  "data-chatter='(non attribué)'" in page and "mp-row-orphelin" in page)
            m = re.search(r"window\.__mpCryptoData = (\{.*?\});</script>", page, re.S)
            crypto = json.loads(m.group(1)) if m else {}
            check("... commission nulle pour elle dans le recalcul du navigateur",
                  crypto.get(rc.SANS_CHATTEUR, {}).get("commission_pct") == 0.0
                  and crypto.get(rc.SANS_CHATTEUR, {}).get("non_attribue") is True, crypto.get(rc.SANS_CHATTEUR))
            check("le script de la liste est celui du look TRUST", "mp-trust" in page and "mpRevenueBase" in page)
            m = re.search(r"window\.__mpAdresseQr=(\{.*?\});</script>", page, re.S)
            dessins = json.loads(m.group(1)) if m else {}
            import qr_code
            check("adresse d'un chatteur : son QR est dans la page, range par ADRESSE, le meme dessin que chez les VA",
                  dessins.get(ADR_SOL) == qr_code.svg(ADR_SOL) and crypto.get("mazid", {}).get("address") == ADR_SOL,
                  sorted(dessins))
            check("... une adresse trop longue pour un QR n'en a pas (elle reste ecrite), sans emporter les autres",
                  ADR_LONGUE not in dessins and crypto.get("Baadooo", {}).get("address") == ADR_LONGUE
                  and len(dessins) == 1, sorted(k[:8] for k in dessins))
            check("... une capture sans adresse : pas de QR fabrique, la page sait qu'il y a une capture",
                  crypto.get("moyle@example.com", {}).get("has_screenshot") is True
                  and not crypto.get("moyle@example.com", {}).get("address"), crypto.get("moyle@example.com"))
            check("... le QR ne peut pas refermer le <script> qui le porte",
                  m is not None and "<" not in m.group(1) and "\\u003csvg" in m.group(1))
            m = re.search(r"window\.__mpAdresseLogos=(\{.*?\});</script>", page, re.S)
            logos = json.loads(m.group(1)) if m else {}
            check("... les logos USDC, Solana et Ethereum sont ceux des pages des VA",
                  sorted(logos) == ["ethereum", "solana", "usdc"]
                  and all(u.startswith("/static/usdc/") for u in logos.values()), logos)
            check("... la case sait ouvrir le QR en grand, copier l'adresse, montrer la capture et renseigner l'adresse",
                  all(x in page for x in ("function ouvrirQr(", "mp-qr-zoom", "Adresse copiée", "mp-t-capture",
                                          "'à renseigner'", "mp-t-modif")))
            check("mobile money : la page porte le numero ENTIER du chatteur, son operateur, et aucun QR pour lui",
                  crypto.get("Tsiry", {}).get("type") == mypuls.MOBILE_MONEY and crypto.get("Tsiry", {}).get("address") == NUMERO
                  and crypto.get("Tsiry", {}).get("network") == "MVola" and NUMERO not in dessins, crypto.get("Tsiry"))
            check("... le formulaire propose « Mobile money » et ses operateurs, deja choisi chez ce chatteur, avec les bons mots",
                  "<option value='MOMO' selected>Mobile money</option>" in page
                  and "<option value='MOMO'>Mobile money</option>" in page
                  and 'window.__mpMobileMoney = "MOMO"' in page and '"MOMO": ["MVola"' in page
                  and ">Opérateur</label>" in page and ">Numéro</label>" in page and ">Blockchain</label>" in page)
            check("... la case sait ecrire le numero en entier, le copier, et changer les mots du formulaire",
                  all(x in page for x in ("function estMomo(", "mp-t-numero", "Copier le numéro", "'+ numéro'",
                                          "labNet.textContent = momo ? 'Opérateur' : 'Blockchain'")))
            import revenus_ui
            check("... un numero de mobile money n'a pas de QR, meme lu directement dans les fiches",
                  revenus_ui.qr_des_adresses({"a": {"crypto_type": "momo", "crypto_address": NUMERO},
                                              "b": {"crypto_type": "USDC", "crypto_address": ADR_SOL}})
                  == {ADR_SOL: qr_code.svg(ADR_SOL)})
            check("... fiches illisibles (pas un dictionnaire, adresse vide) : ignorees sans casser",
                  revenus_ui.qr_des_adresses({"a": "x", "b": {"crypto_address": "  "}, "c": None,
                                              "d": {"crypto_address": ADR_SOL}}) == {ADR_SOL: qr_code.svg(ADR_SOL)})
            # Le cas du 18/11/2026 : « Reset cookies » clique, plus aucun cookie.
            sauve_cfg = (mypuls.is_configured, mypuls.api_configured)
            try:
                mypuls.is_configured = lambda: False
                mypuls.api_configured = lambda: True
                w._render_mypuls_section_html.invalidate()
                sans = admin.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
                check("sans aucun cookie, mais avec des cles d'API : la page s'affiche quand meme",
                      "id='mp-tab-chatters'" in sans and "Cookies non configurés" not in sans)
                check("... et elle dit ce qui manque (les photos des models), sans rien bloquer",
                      "Aucun cookie MyPuls" in sans)
                mypuls.api_configured = lambda: False
                w._render_mypuls_section_html.invalidate()
                rien = admin.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
                check("ni cookie ni cle : la, le formulaire des cookies reste propose",
                      "Cookies non configurés" in rien and "id='mp-tab-chatters'" not in rien)
            finally:
                mypuls.is_configured, mypuls.api_configured = sauve_cfg
                w._render_mypuls_section_html.invalidate()
            check("sans revenu saisi a la main : ni les quatre cases a zero ni le formulaire « Nouveau revenu »",
                  "Nouveau revenu" not in page and "Chatteurs uniques" not in page and "Aucun revenu enregistré" not in page)
            check("le bouton « Réduire » n'est plus la (la ligne entiere ouvre et referme)", "mp-t-reduire" not in page)
            check("les photos de la legende portent leur couleur de repli et l'adresse du jour",
                  "data-couleur='#" in page and re.search(r"/mypuls/avatar/\d+\?j=\d{4}-\d\d-\d\d' data-couleur", page) is not None)

            # ---- la paie des chatteurs : nette depuis le 01/11/2026, serveur ET navigateur
            def a_payer(html, nom):
                m = re.search(r"data-chatter='%s' class='mp-chatter-row'>.*?class='mp-cell-pay'[^>]*>\$([\d.]+)</td>"
                              % re.escape(nom), html, re.S)
                return float(m.group(1)) if m else None
            check("page de novembre : Baadooo est paye sur le net OnlyFans (14 % de 224 $ = 31,36 $, plus 39,20 $)",
                  a_payer(page, "Baadooo") == 31.36, a_payer(page, "Baadooo"))
            check("... mazid : 14 % de (22 $ de MYM + 64 $ d'OnlyFans net) = 12,04 $ ; moyle, tout en MYM, ne bouge pas (23,10 $)",
                  a_payer(page, "mazid") == 12.04 and a_payer(page, "moyle@example.com") == 23.1,
                  (a_payer(page, "mazid"), a_payer(page, "moyle@example.com")))
            m = re.search(r"data-mp-stat='total_pay_usd'[^>]*>\$([\d.]+)<", page)
            check("... le total a payer suit (95,34 $), et la base est ecrite sous le titre",
                  m is not None and float(m.group(1)) == 95.34 and "Paie calculée sur le net depuis le 01/11/2026" in page,
                  m and m.group(1))
            w._render_mypuls_section_html.invalidate()
            page_oct = admin.get("/?tab=revenus&mp_start=2026-10-16&mp_end=2026-10-31").get_data(as_text=True)
            check("page d'octobre (quinzaine deja reglee) : Baadooo reste a 14 % du brut (14,00 $), rien n'est recalcule",
                  a_payer(page_oct, "Baadooo") == 14.0, a_payer(page_oct, "Baadooo"))
            check("la regle est donnee au navigateur, avec les memes constantes que le serveur",
                  "window.__mpPaieNet = {depuis:'%s', frais:%s};" % (mypuls.PAIE_NET_DEPUIS, mypuls.FRAIS_OF_PAIE) in page)
            fonction = re.search(r"function mpPayUsd\(d, pct, rate, perfCa\)\{.*?\n\}\n", page, re.S)
            noeud = shutil.which("node")
            if fonction and noeud:
                essai = (fonction.group(0) + "console.log(JSON.stringify(["
                         "mpPayUsd({ca_eur:20, ca_usd:80, ca_usd_paie:64}, 14, 1.10, 100),"
                         "mpPayUsd({ca_eur:20, ca_usd:80, ca_usd_paie:64}, 14, 1.10, null),"
                         "mpPayUsd({ca_eur:20, ca_usd:80}, 14, 1.10, 100),"
                         "mpPayUsd({ca_eur:20, ca_usd:80, ca_usd_paie:64}, 14, 1.10, 500)].map(function(x){return Math.round(x*100)/100;})));")
                f_js = pathlib.Path(tmp) / "paie.js"
                f_js.write_text(essai, encoding="utf-8")
                sortie_js = subprocess.run([noeud, str(f_js)], capture_output=True, text=True).stdout.strip()
                check("navigateur (mpPayUsd) : meme montant que le serveur (12,04 $), avec ou sans table de reference ; "
                      "sans part nette l'ancien calcul ; journal qui ne recoupe pas -> table de reference, comme avant",
                      sortie_js == "[12.04,12.04,14.28,77]", sortie_js)
            else:
                check("navigateur (mpPayUsd) : la fonction est dans la page", bool(fonction), "introuvable")

            # ---- le bloc des chiffres facon Dashboard, la legende, les courbes
            cases = re.findall(r"<div class='mp-apercu-case[^>]*>.*?<div class='mp-apercu-nom'>(.*?)</div></div>", page, re.S)
            # l'interface se traduit : « Pourboires » sort « Tips » en anglais
            noms = ["Pourboires" if n == "Tips" else "Panier moyen PPV" if n == "Average PPV price" else n
                    for n in (re.sub(r"<[^>]+>", "", c).split("≈")[0].strip() for c in cases)]
            check("le bloc des chiffres est celui du Dashboard : le total a gauche, six cases",
                  "class='mp-apercu-total" in page and len(cases) == 6 and "mypuls-stats-grid'" not in page, noms)
            check("... dans l'ordre de sa capture : Panier moyen PPV (a la place de Media on demand, 21/12) et "
                  "Médias push a la place d'Abonnements et de Parrainage, « Unlock ratio » en bas a droite",
                  noms[:5] == ["Panier moyen PPV", "Posts", "Messages (PPV)", "Pourboires", "Médias push"]
                  and noms[5].startswith("Unlock ratio"), noms)
            check("... sans abonnements, parrainage ni streams",
                  not any(m in " ".join(noms) for m in ("Abonnement", "Parrainage", "Streams")), noms)
            check("... « Posts » attend son chiffre (lu apres la page, a la meme source que le Dashboard)",
                  "<span data-mp-stat='ca_posts'>…</span>" in page and "window.__mpPostsUrl = '/mypuls/chatters/posts.json?" in page)
            check("... media push : un tiret tant que MyPuls n'en envoie pas, jamais « $0.00 »",
                  "<span data-mp-stat='ca_push'>—</span>" in page and "data-mp-stat='ca_demande'" not in page)
            m_pan = re.search(r"<span data-mp-stat='panier_ppv'>\$([\d,.]+)</span>", page)
            m_ppv = re.search(r"<span data-mp-stat='ca_ppv'>\$([\d,.]+)</span>", page)
            m_nb = re.search(r"<span data-mp-stat='nb_ppv'>([\d  ]+)</span>", page)
            check("... panier moyen PPV = Messages (PPV) ÷ PPV debloques, au centime",
                  m_pan and m_ppv and m_nb and abs(float(m_pan.group(1).replace(",", ""))
                      - float(m_ppv.group(1).replace(",", "")) / int(re.sub(r"\D", "", m_nb.group(1)))) < 0.006,
                  (m_pan and m_pan.group(1), m_ppv and m_ppv.group(1), m_nb and m_nb.group(1)))
            check("... et il garde les reperes que les scripts remplissent (total, PPV, pourboires, ventes, chatteurs)",
                  all(("data-mp-stat='%s'" % k) in page for k in
                      ("ca_total", "ca_ppv", "ca_tips", "nb_tx", "active_chatters", "nb_ppv", "unlock_ratio",
                       "ca_posts", "ca_push", "panier_ppv")))
            bloc = page[page.index("<div class='mp-apercu'>"):page.index("class='mp-revenue-chart'")]
            check("... une seule devise a la fois : plus aucun « ≈ … € » dans le bloc (ni sous le total, ni sous une case)",
                  "≈" not in bloc and "data-mp-stat-eur" not in bloc)
            visible = re.sub(r"<span hidden>.*?</span></span></span>", "", bloc, flags=re.S)
            check("... ni « ventes » ni « chatteurs actifs » sous le total ; les deux compteurs restent, caches, pour les onglets",
                  "ventes<" not in visible and "chatteurs actifs" not in visible and "data-mp-stat='nb_tx'" not in visible
                  and "<span hidden><span data-mp-stat='nb_tx'>" in bloc and "data-mp-stat='active_chatters'" in bloc)
            m = re.search(r"class='mp-apercu-gros'><span data-mp-stat='ca_total'>\$([\d,]+\.\d\d)</span>", page)
            check("... le total s'ecrit au centime, comme au Dashboard", m is not None, m and m.group(1))
            # Le 18/11, la troisieme model de la legende s'affichait en bleu
            # plein : son style en ligne contenait « background:#a855f7 », que
            # les themes repeignent en couleur d'accent sur tout bouton.
            boutons = re.findall(r"<button type='button' onclick=\"mpToggleCreator[^>]*>", page)
            check("aucune case de la legende ne porte de couleur de fond en ligne (plus de case bleue)",
                  bool(boutons) and not any("background:" in b for b in boutons)
                  and all("--mp-series-color:#" in b for b in boutons), boutons[:1])
            F = rc.famille
            check("une vente « Média push » ou « Média à la demande » irait dans sa case, pas dans les PPV",
                  [F("Média push"), F("Médias push"), F("Média à la demande"), F("Media on demand"),
                   F("Média privé"), F("Pourboires"), F("")] == ["u", "u", "d", "d", "p", "t", ""],
                  [F("Média push"), F("Média à la demande"), F("Media on demand"), F("Média privé")])
            check("les courbes ne sont plus « monotones » (paliers a plat puis montees a pic)",
                  "cubicInterpolationMode" not in page and "tension:.35" in page)

            # ---- le JavaScript rendu
            node = shutil.which("node")
            if node:
                rates = []
                blocs = [b for b in _scripts(page) if "mp" in b or "fx" in b]
                for i, bloc in enumerate(blocs):
                    f = pathlib.Path(tmp) / ("bloc%d.js" % i)
                    f.write_text(bloc, encoding="utf-8")
                    p = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
                    if p.returncode:
                        rates.append((i, p.stderr.strip().splitlines()[:4]))
                check("les %d scripts rendus de la page passent node --check" % len(blocs),
                      bool(blocs) and not rates, rates[:2])
            else:
                print("     (node absent : scripts non verifies)")

            # ---- la meme page, avec des models lues chez Infloww (19/12/2026)
            with Bouchon(infloww=RELEVE_INFLOWW):
                w._render_mypuls_section_html.invalidate()
                page_i = admin.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
                seg = re.search(r"window\.__mpCreatorSegments=(\{.*?\});</script>", page_i)
                seg = json.loads(seg.group(1)) if seg else {}
                check("page : les models Infloww sont rangees en OF US (sans ca le filtre les cachait)",
                      seg.get("Emy") == "of_us" and seg.get("LunaW") == "of_us" and seg.get("Lolatacrush") == "mym", seg)
                tx_i = re.search(r"window\.__mpTransactions = (\[.*?\]);</script>", page_i)
                tx_i = json.loads(tx_i.group(1)) if tx_i else []
                check("page : leurs ventes sont dans le journal du navigateur, avec chatteur, heure de Paris et dollars",
                      any(t["c"] == "Emy" and t["h"] == "Francis" and t["a"] == 100.0 and t["t"] == 15
                          and t["u"] == 1 and t["k"] == "p" and t["day"] == "2026-11-03" for t in tx_i),
                      [t for t in tx_i if t["c"] == "Emy"][:2])
                check("page : la vente Infloww sans chatteur porte le nom de la ligne « non attribue »",
                      any(t["c"] == "Emy" and t["h"] == rc.SANS_CHATTEUR and t["a"] == 9.0 for t in tx_i))
                check("page : la note dit ce qui vient d'Infloww", "Lues chez Infloww" in page_i and "Emy, LunaW" in page_i)
                check("page : sans photo deposee, celle d'Emy se cherche par son ancien compte MyPuls, et Luna reste en initiales",
                      '"Emy": "/mypuls/avatar/3352' in page_i and '"LunaW": "/' not in page_i)
                # ---- les photos deposees (proprietaire, 19/12/2026 : « tu n'utilises pas leur PP »)
                dossier = pathlib.Path(tmp) / "photos_infloww"       # jamais le vrai data/
                dossier.mkdir(parents=True, exist_ok=True)
                rc.DOSSIER_PHOTOS_INFLOWW = dossier
                png = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 40)
                (dossier / "222.img").write_bytes(png)
                (dossier / "111.img").write_bytes(b"<html>pas une image</html>")
                w._render_mypuls_section_html.invalidate()
                page_p = admin.get("/?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15").get_data(as_text=True)
                check("page : Luna, sans aucun compte MyPuls, montre sa photo deposee",
                      '"LunaW": "/infloww/avatar/222?v=' in page_p, re.findall(r'"LunaW": "[^"]*"', page_p))
                leg = re.search(r"<button[^>]*data-mp-legend='LunaW'.*?</button>", page_p, re.S)
                check("page : la LEGENDE du graphique montre aussi sa photo (elle est faite par le serveur, pas par le navigateur)",
                      bool(leg) and "<img src='/infloww/avatar/222?v=" in leg.group(0), leg.group(0)[:300] if leg else None)
                leg = re.search(r"<button[^>]*data-mp-legend='Lolatacrush'.*?</button>", page_p, re.S)
                check("page : ... et une model MyPuls y garde la sienne",
                      bool(leg) and "<img src='/mypuls/avatar/1116?j=" in leg.group(0), leg.group(0)[:300] if leg else None)
                rp = admin.get("/infloww/avatar/222")
                check("la photo deposee est servie telle quelle, comme une image",
                      rp.status_code == 200 and rp.data == png and rp.mimetype == "image/png", (rp.status_code, rp.mimetype))
                rp = admin.get("/infloww/avatar/111")
                check("un fichier qui n'est pas une image n'est jamais servi (et ne se garde pas dans le navigateur)",
                      rp.status_code == 404 and "no-store" in (rp.headers.get("Cache-Control") or ""),
                      (rp.status_code, rp.headers.get("Cache-Control")))
                check("sans photo deposee : 404", admin.get("/infloww/avatar/333").status_code == 404)
                check("sans session, aucune photo n'est servie",
                      app.test_client().get("/infloww/avatar/222").status_code in (302, 401, 403))
                rc.DOSSIER_PHOTOS_INFLOWW = None
                if node:
                    rates_i = []
                    for i, bloc in enumerate(b for b in _scripts(page_i) if "mp" in b or "fx" in b):
                        f = pathlib.Path(tmp) / ("bloc_i%d.js" % i)
                        f.write_text(bloc, encoding="utf-8")
                        pr = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
                        if pr.returncode:
                            rates_i.append((i, pr.stderr.strip().splitlines()[:4]))
                    check("page : avec Infloww, les scripts rendus passent toujours node --check", not rates_i, rates_i[:2])
            w._render_mypuls_section_html.invalidate()

            sortie = os.environ.get("MAQUETTE_SORTIE")
            if sortie:
                # Le complement est servi sur place : la page se regarde sans serveur.
                bouchon = ("<script>window.__compBouchon=%s;(function(){var f=window.fetch;"
                           "window.fetch=function(u,o){if(String(u).indexOf('complement.json')>=0)"
                           "return Promise.resolve({status:200,json:function(){return Promise.resolve(window.__compBouchon);}});"
                           "return f?f(u,o):Promise.reject('hors ligne');};})();</script>"
                           % json.dumps(comp, ensure_ascii=False).replace("<", "\\u003c"))
                pathlib.Path(sortie).write_text(page.replace("<head>", "<head>" + bouchon, 1), encoding="utf-8")
                print("     page ecrite : " + sortie)
    finally:
        (w._load_web_users, w._discord_observable, w._resolve_discord_user_by_handle,
         w._membres_discord_pour_liste, mypuls.DATA_DIR, mypuls.CHATTERS_FILE) = sauve
        w._serveur_chatting = sauve_guilde
        os.chdir(str(ICI))


def test_infloww():
    """Les models lues chez Infloww (proprietaire, 19/12/2026 : « branche
    inflow stp », « a part pour Lia ou il y a deja MyPuls »)."""
    print("\n--- Infloww : les models que MyPuls ne voit pas ---")
    import datetime as dt
    import infloww
    import revenus_infloww as ri

    def ms(iso):
        return int(dt.datetime.fromisoformat(iso).timestamp() * 1000)

    def ligne(cle, iso, genre="Messages", employe="E1", brut=1000, statut="done", source="", devise="USD", attribue=None):
        return {"id": cle, "tx": cle, "t": ms(iso), "type": genre, "source": source, "statut": statut,
                "brut": brut, "frais": brut // 5, "net": brut - brut // 5, "devise": devise,
                "fan": "1", "fan_nom": "gary", "regle": "", "employe": employe,
                "attribue": brut if attribue is None else attribue}

    LIGNES = {
        "emy": [
            ligne("a", "2026-11-03T14:00:00+00:00"),                              # 15 h a Paris, Francis
            ligne("a", "2026-11-03T14:00:00+00:00"),                              # rendue deux fois
            ligne("b", "2026-11-04T20:30:00+00:00", "Tips", source="Chat", brut=2000),
            ligne("c", "2026-11-05T03:00:00+00:00", employe=""),                  # message que personne n'a signe
            ligne("d", "2026-11-05T10:00:00+00:00", "Posts", employe=""),         # hors conversation
            ligne("e", "2026-11-05T11:00:00+00:00", "Tips", employe="", source="Profile", brut=2500),
            ligne("f", "2026-11-06T10:00:00+00:00", statut="undo"),               # remboursee
            ligne("g", "2026-11-06T11:00:00+00:00", devise="EUR"),                # autre devise
            ligne("h", "2026-11-15T23:30:00+00:00"),                              # 16/11 a 0 h 30 a Paris : hors periode
            ligne("i", "2026-11-07T10:00:00+00:00", employe="E9", brut=700),      # employe absent de l'annuaire
            ligne("j", "2026-11-08T10:00:00+00:00", "Posts", employe="E1", brut=1500),  # un post CREDITE a un chatteur
        ],
        "luna": [ligne("k", "2026-11-06T08:00:00+00:00", employe="E2", brut=5000)],
        "khloe": [],
    }
    CONNECTEES = [
        {"id": "emy", "name": "Emy", "nickName": "Emy ♡", "userName": "emy.brw"},
        {"id": "lia", "name": "Lia", "nickName": "Lia ᢉ𐭩", "userName": "aileney"},
        {"id": "luna", "name": "LunaW", "nickName": "Luna", "userName": "lunawdiference"},
        {"id": "khloe", "name": "Khloe", "nickName": "Khloe", "userName": "khloecute"},
        {"id": "jess", "name": "Jessye", "nickName": "Jessye", "userName": "jessyewdiference"},
    ]
    sauve = (infloww.configure, infloww.creatrices, infloww.employes, infloww._aujourdhui, ri._tranche_perf)
    lus = []

    def tranche(cid, a, b):
        lus.append(cid)
        if cid == "khloe":
            raise infloww.ErreurInfloww("HTTP 500")
        return {"l": LIGNES.get(cid, []) if a.day == 1 else [], "tronque": False}
    try:
        infloww.configure = lambda: True
        infloww.creatrices = lambda: CONNECTEES
        infloww.employes = lambda: {"liste": [{"id": "E1", "nom": "Francis"}, {"id": "E2", "nom": "Kei"}], "tronque": False}
        infloww._aujourdhui = lambda: dt.date(2026, 12, 19)
        ri._tranche_perf = tranche
        # MyPuls voit Lia (3992) et Jessye (3107) ; pas Emy, Khloe ni Luna.
        r = ri.ventes_chatteurs([3992, 3107], dt.date(2026, 11, 1), dt.date(2026, 11, 15), (),
                                [(3992, "Lia ᢉ𐭩"), (3107, "Jessye")])
        tx = r["transactions"]
        par = {t["payment_id"]: t for t in tx}
        check("Lia, visible chez MyPuls, n'est JAMAIS lue chez Infloww (son pseudo y differe : c'est son NOM qui la garde)",
              "lia" not in lus and r["a_rattacher"] == ["Lia"], (lus, r["a_rattacher"]))
        check("Jessye, que MyPuls revoit, reste a MyPuls", "jess" not in lus, lus)
        check("Emy et Luna, que MyPuls ne voit pas, sont lues", {"emy", "luna"} <= set(lus), lus)
        check("une vente a la forme de MyPuls : model, chatteur, brut en dollars, libelle de MyPuls, heure de Paris",
              par["infloww:a"] == {"creator": "Emy", "chatter": "Francis", "fan": "gary", "amount": 10.0,
                                   "net_apres_frais": 8.0, "currency": "USD", "type": "Média privé",
                                   "date": "2026-11-03T15:00:00+01:00", "context": "",
                                   "payment_id": "infloww:a", "attributed_user_id": None, "source": "infloww"},
              par.get("infloww:a"))
        check("une vente rendue deux fois ne compte qu'une fois", sum(1 for t in tx if t["payment_id"] == "infloww:a") == 1)
        check("un pourboire de conversation est un pourboire du chatteur",
              par["infloww:b"]["type"] == "Pourboires" and par["infloww:b"]["chatter"] == "Francis" and par["infloww:b"]["amount"] == 20.0)
        check("un message que personne n'a signe reste visible, sans chatteur (« non attribue », jamais paye)",
              par["infloww:c"]["chatter"] == "" and par["infloww:c"]["amount"] == 10.0)
        check("un post et un pourboire de profil sans chatteur ne sont pas des ventes de conversation : comptes A PART",
              "infloww:d" not in par and "infloww:e" not in par
              and r["hors_messagerie"] == {"nb": 2, "montant": 35.0}, r["hors_messagerie"])
        check("... mais un post CREDITE a un chatteur lui reste (meme regle que Paie equipes)",
              par.get("infloww:j", {}).get("chatter") == "Francis" and par["infloww:j"]["type"] == "Posts")
        check("une vente remboursee est exclue, et comptee", "infloww:f" not in par and r["exclues"] == 1, r["exclues"])
        check("une autre devise est ecartee, et comptee", "infloww:g" not in par and r["ecartees"] == 1, r["ecartees"])
        check("une vente du 16 a 0 h 30 (Paris) est hors d'une periode qui finit le 15", "infloww:h" not in par)
        check("un employe absent de l'annuaire garde ses ventes, sous le libelle de Paie equipes",
              par["infloww:i"]["chatter"] == "employé Infloww E9", par["infloww:i"]["chatter"])
        check("Khloe en erreur : NOMMEE, et aucune vente partielle sous son nom",
              any("Khlo" in e and "500" in e for e in r["erreurs"]) and not any(t["creator"].startswith("Khlo") for t in tx),
              r["erreurs"])
        check("chaque model lue porte son segment (Luna n'a aucun compte MyPuls : sans lui « OF US » la cacherait)",
              {c["nom"]: (c["segment"], c["id_mypuls"], c["id_infloww"], c["nb"]) for c in r["creatrices"]}
              == {"Emy": ("of_us", 3352, "emy", 5), "LunaW": ("of_us", None, "luna", 1)},
              r["creatrices"])
        vieux = ri.ventes_chatteurs([], dt.date(2020, 1, 1), dt.date(2026, 11, 15), (), [(3992, "Lia")])
        check("Infloww ne garde qu'un an : la lecture part de la, et le DIT",
              vieux["depuis"] == "2025-12-19", vieux["depuis"])
        infloww.configure = lambda: False
        sans = ri.ventes_chatteurs([], dt.date(2026, 11, 1), dt.date(2026, 11, 15))
        check("sans cle Infloww : rien n'est lu, et c'est ecrit", sans["transactions"] == [] and sans["erreurs"] == ["clé Infloww absente"], sans["erreurs"])
    finally:
        infloww.configure, infloww.creatrices, infloww.employes, infloww._aujourdhui, ri._tranche_perf = sauve

    # ---- la fusion (pure)
    with Bouchon():
        avant = mypuls.fetch_team_stats("2026-11-01", "2026-11-15")
        gele = json.dumps(avant, sort_keys=True, default=str)
        f = rc.fusionner(avant, RELEVE_INFLOWW)
        check("fusionner ne modifie pas les stats MyPuls (elles sont gardees en memoire pour d'autres pages)",
              json.dumps(avant, sort_keys=True, default=str) == gele)
        T0, T1 = avant["totals"], f["totals"]
        check("les ventes Infloww s'AJOUTENT : 5 ventes, 189 $ de plus, les euros ne bougent pas",
              T1["nb_transactions"] == T0["nb_transactions"] + 5 and round(T1["ca_usd"] - T0["ca_usd"], 2) == 189.0
              and T1["ca_eur"] == T0["ca_eur"], (T0["ca_usd"], T1["ca_usd"]))
        ch = {c["name"]: c for c in f["chatters"]}
        check("un chatteur Infloww a sa ligne : ventes, PPV, pourboires",
              (ch["Francis"]["ca_total"], ch["Francis"]["ca_ppv"], ch["Francis"]["ca_tips"], ch["Francis"]["nb_ventes"])
              == (120.0, 100.0, 20.0, 2), ch.get("Francis"))
        check("... et sa paie se calcule sur le NET, comme tout OnlyFans depuis le 01/11",
              ch["Francis"]["ca_usd"] == 120.0 and round(ch["Francis"]["ca_usd_paie"], 2) == 96.0
              and round(mypuls.base_paie_usd(ch["Francis"], 1.1), 2) == 96.0, ch["Francis"])
        na0 = next(c for c in avant["chatters"] if c.get("non_attribue"))
        na1 = [c for c in f["chatters"] if c.get("non_attribue")]
        check("la vente Infloww sans chatteur rejoint la ligne « non attribue », sans en creer une seconde",
              len(na1) == 1 and round(na1[0]["ca_total"] - na0["ca_total"], 2) == 9.0, [c["name"] for c in na1])
        check("meme nom chez MyPuls et chez Infloww (mazid) : la ligne est commune, et c'est DIT",
              f["infloww"]["homonymes"] == ["mazid"]
              and round(ch["mazid"]["ca_total"] - next(c for c in avant["chatters"] if c["name"] == "mazid")["ca_total"], 2) == 10.0,
              f["infloww"].get("homonymes"))
        check("le graphique a une courbe par model Infloww",
              {"Emy": 129.0, "LunaW": 60.0}.items() <= {d["label"]: d["total"] for d in f["chart"]["datasets"]}.items(),
              [(d["label"], d["total"]) for d in f["chart"]["datasets"]])
        dates = [t["date"] for t in f["transactions"]]
        check("les ventes restent rangees de la plus recente a la plus ancienne", dates == sorted(dates, reverse=True), dates[:4])
        check("un releve vide ne change rien, et le dit (aucune model lue)",
              rc.fusionner(avant, RELEVE_INFLOWW_VIDE)["totals"] == T0
              and rc.fusionner(avant, RELEVE_INFLOWW_VIDE)["infloww"]["nb"] == 0)

    # ---- la porte de la page
    with Bouchon(infloww=RELEVE_INFLOWW):
        r = rc.stats_equipe("2026-11-01", "2026-11-15")
        check("stats_equipe : MyPuls + Infloww", r["totals"]["nb_transactions"] == 17 and r["infloww"]["nb"] == 5,
              r["totals"]["nb_transactions"])
        check("... segments et anciens comptes des models Infloww, pour le filtre et les photos",
              rc.segments_infloww(r) == {"Emy": "of_us", "LunaW": "of_us"} and rc.comptes_infloww(r) == {"Emy": 3352})
        note = rc.note_infloww_html(r)
        check("la note de la page nomme les models lues, ce qui n'est pas compte, et les homonymes",
              "Emy" in note and "LunaW" in note and "5 ventes" in note and "2 ventes, 35,00 $" in note
              and "1 remboursée exclue." in note and "mazid" in note, note)
        os.environ["VABOT_BANC_ESSAI"] = "1"
        try:
            b = rc.stats_equipe("2026-11-01", "2026-11-15")
        finally:
            del os.environ["VABOT_BANC_ESSAI"]
        check("au banc d'essai, Infloww n'est jamais lu", "infloww" not in b and b["totals"]["nb_transactions"] == 12)
        comp = rc.complement("2026-11-01", "2026-11-15", rc.comptes(), r["transactions"])
    with Bouchon(infloww=dict(RELEVE_INFLOWW_VIDE, transactions=[
            _vi("Emy", "Francis", 40.0, "ppv", "2026-10-20T15:00:00+02:00", "z")],
            creatrices=[{"nom": "Emy", "id_mypuls": 3352, "segment": "of_us", "nb": 1, "brut": 40.0}])):
        comp = rc.complement("2026-11-01", "2026-11-15", rc.comptes(), r["transactions"])
        check("la periode d'avant passe par la meme porte : le % d'un chatteur Infloww compare a ses ventes d'avant, pas a zero",
              any(l[0] == "francis" and l[1] == "Emy" and l[4] == 40.0 for l in comp.get("ventes_avant") or []),
              [l for l in comp.get("ventes_avant") or [] if l[0] == "francis"])

    # ---- Infloww en panne, ou trop long
    sauve_ok = mypuls.fetch_team_stats
    try:
        mypuls.fetch_team_stats = lambda *a, **k: {"ok": False, "error": "MyPuls en panne"}
        check("MyPuls en panne : sa reponse est rendue telle quelle, Infloww n'est pas lu",
              rc.stats_equipe("2026-11-01", "2026-11-15") == {"ok": False, "error": "MyPuls en panne"})
    finally:
        mypuls.fetch_team_stats = sauve_ok
    with Bouchon():
        def casse(debut, fin, noms):
            raise RuntimeError("reseau coupe")
        rc._lire_infloww = casse
        r = rc.stats_equipe("2026-11-01", "2026-11-15")
        check("Infloww en panne : les chiffres MyPuls restent, et la panne est ECRITE sur la page",
              r["totals"]["nb_transactions"] == 12 and "reseau coupe" in " ".join(r["infloww"]["erreurs"])
              and "reseau coupe" in rc.note_infloww_html(r), r.get("infloww"))
        rc.vider_cache()
        feu = threading.Event()
        rappels = []

        def lent(debut, fin, noms):
            feu.wait(5)
            return dict(RELEVE_INFLOWW)
        rc._lire_infloww = lent
        rc.APRES_INFLOWW.append(lambda: rappels.append(1))
        try:
            r = rc.stats_equipe("2026-11-01", "2026-11-15", attente=0.05)
            check("Infloww trop long : la page part sans lui, avec les chiffres MyPuls, et le DIT",
                  r["totals"]["nb_transactions"] == 12 and r["infloww"]["en_cours"] is True
                  and "encore en lecture" in rc.note_infloww_html(r), r.get("infloww"))
            feu.set()
            for _ in range(100):
                if rappels:
                    break
                time.sleep(0.02)
            check("... la lecture finit en tache de fond et previent le site (il oublie sa page gardee en memoire)", rappels == [1], rappels)
            r = rc.stats_equipe("2026-11-01", "2026-11-15", attente=0.05)
            check("... et le rechargement suivant montre Infloww", r["totals"]["nb_transactions"] == 17 and not r["infloww"].get("en_cours"))
        finally:
            feu.set()
            rc.APRES_INFLOWW.pop()

    # ---- ce qui ne lit PAS Infloww, volontairement
    src_w = (ICI / "web_upload.py").read_text(encoding="utf-8")
    matrice = src_w.split("def _managers_matrice(", 1)[1].split("\n    def ", 1)[0]
    check("la paie des managers et mini-boss ne lit pas Infloww (un perimetre « OnlyFans » changerait de paie sans decision)",
          "mypuls.fetch_team_stats(" in matrice and "stats_equipe" not in matrice
          and "stats_equipe" not in (ICI / "revenus_managers.py").read_text(encoding="utf-8"))
    check("la page, le complement et la periode d'avant passent par UNE porte (stats_equipe)",
          src_w.count("stats_equipe(") == 2
          and (ICI / "revenus_chatteurs.py").read_text(encoding="utf-8").count("prec = stats_equipe(") == 1,
          src_w.count("stats_equipe("))


if __name__ == "__main__":
    test_periode()
    test_infloww()
    test_agregat()
    test_messages()
    test_cles_et_repli()
    test_longues_periodes()
    test_comptes()
    test_complement()
    test_quinzaines()
    test_messages_models()
    test_debloques_par_chatteur()
    test_deux_bots()
    test_paie_nette()
    test_planning_roles()
    _tmp = tempfile.mkdtemp(prefix="tests_revenus_chatteurs_")
    try:
        test_photo_model(_tmp)
        test_identifiant(_tmp)
        test_chatting_par_rest(_tmp)
        test_managers(_tmp)
        test_site(_tmp)
        test_anglais(_tmp)
    except Exception as e:                                   # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("la page et ses routes : testables", False, repr(e)[:160])
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)
    print("\n%d OK, %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    sys.exit(1 if FAILS else 0)
