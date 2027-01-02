"""Ventes OnlyFans lues chez Infloww, pour les créatrices que MyPuls ne voit pas.

Depuis le 11/10/2026 vers 20 h 15 (Paris), aucune clé MyPuls ne voit plus
Jessye (3107) ni Khloé (3108) : « Creator not in your scope ». Le dashboard les
retirait de TOUTES les périodes, sans un mot — 19 049,84 $ nets manquaient à
septembre, 9 463,71 $ à octobre au 26 (audit du 26/10/2026). Infloww les a,
vente par vente, et concordait au centime avec MyPuls sur les seize jours où
les deux les voyaient.

Règles, chacune pour une raison :
- une créatrice ne vient JAMAIS des deux sources : visible chez MyPuls, elle
  reste à MyPuls (Emy) — et MyPuls reprend la main tout seul le jour où il
  revoit Jessye ou Khloé ;
- le rattachement se fait par pseudo OnlyFans (revenus_segments.COMPTES_OF),
  le seul identifiant que les deux sources partagent ;
- jours de Paris, comme MyPuls : la page /infloww découpe en UTC, et ses
  chiffres du jour ne se comparent pas à ceux du dashboard (25/10 : Emy
  526,36 $ en UTC, 595,84 $ à Paris) ;
- `undo` et `pending_return` sont exclus (infloww.STATUTS_EXCLUS) ;
- net = net d'Infloww, en USD ; les types passent par mypuls.famille_api, la
  même table que MyPuls — deux tables de classement, deux comportements.

Lecture seule : ce module n'écrit que le cache d'infloww.py.
"""
import datetime as dt
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

import infloww
from revenus_segments import ATTENDUES_INFLOWW, COMPTES_OF, LUES_CHEZ_INFLOWW, RETIREES, creator_segment

PARIS = ZoneInfo("Europe/Paris")
CHEMIN = "/v1/transactions"
CHEMIN_PERF = "/v1/transaction-perf/details"


def _norm(s: Any) -> str:
    """« Khloe 💕 » -> « khloe », « Khloé » -> « khloe » : pour comparer des
    noms, jamais pour classer de l'argent (ça, ce sont les ids)."""
    t = unicodedata.normalize("NFKD", str(s or ""))
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _compte(cid: int) -> Optional[Tuple[str, str]]:
    return LUES_CHEZ_INFLOWW.get(cid) or COMPTES_OF.get(cid)


def _comptees(vus: Iterable[Any]) -> set:
    """Les ids que MyPuls COMPTE : ceux qu'il liste, sauf les créatrices dont
    les revenus se lisent chez Infloww (LUES_CHEZ_INFLOWW)."""
    return {int(v) for v in vus if str(v).lstrip("-").isdigit()} - set(LUES_CHEZ_INFLOWW)


def _id_mypuls(pseudo_of: str) -> Optional[int]:
    p = str(pseudo_of or "").strip().lower()
    for cid, (_nom, ps) in [*LUES_CHEZ_INFLOWW.items(), *COMPTES_OF.items()]:
        if ps == p:
            return cid
    return None


def jour_paris(ms: Any) -> str:
    try:
        v = int(float(ms or 0))
    except (TypeError, ValueError):
        return ""
    if not v:
        return ""
    return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).astimezone(PARIS).date().isoformat()


def _demi_mois(debut: dt.date, fin: dt.date) -> Iterable[Tuple[dt.date, dt.date]]:
    """Tranches calées sur le calendrier (1-15, 16-fin de mois).

    Calées pour être PARTAGÉES : « Aujourd'hui », « Cette semaine » et « Ce
    mois » relisent les mêmes tranches en cache au lieu d'une fenêtre chacune.
    Un demi-mois et pas un mois : à Paris, octobre dure 31 jours ET une heure
    (passage à l'heure d'hiver), juste au-dessus des 31 jours qu'Infloww
    accepte par requête.
    """
    d = dt.date(debut.year, debut.month, 1 if debut.day <= 15 else 16)
    while d <= fin:
        if d.day == 1:
            f = d.replace(day=15)
        else:
            f = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        yield d, f
        d = f + dt.timedelta(days=1)


def _ms_paris(jour: dt.date) -> dt.datetime:
    return dt.datetime.combine(jour, dt.time(0, 0), PARIS).astimezone(dt.timezone.utc)


def _lire_tranche(chemin: str, prefixe: str, forme, creator_id: str,
                  a: dt.date, b: dt.date) -> Dict[str, Any]:
    """Les ventes de [a 00:00, b 23:59:59.999] heure de Paris, en cache.

    endTime jamais dans le futur (Infloww le refuse) : la tranche en cours
    s'arrête à « maintenant moins une minute », et sa clé de cache ne porte
    pas l'heure — elle se relit au bout de dix minutes, comme les autres
    lectures récentes d'infloww.py.
    """
    debut = _ms_paris(a)
    fin = min(_ms_paris(b + dt.timedelta(days=1)) - dt.timedelta(milliseconds=1),
              infloww._maintenant())
    if fin <= debut:
        return {"l": [], "tronque": False}

    def fab():
        lot, tronque = infloww._pages(chemin, {
            "creatorId": creator_id, "platformCode": infloww.PLATEFORME, "limit": 100,
            "startTime": infloww._ms(debut), "endTime": infloww._ms(fin)})
        return {"l": [forme(x) for x in lot], "tronque": tronque}
    # dix minutes pour ce qui bouge encore (retenue OnlyFans d'environ 7 jours,
    # remboursements), une heure pour le reste
    duree = infloww._duree_pour(b, recent_jours=8)
    return infloww._avec_cache(f"{prefixe}:{creator_id}:{a}:{b}", fab, duree)[0] or {}


def _tranche(creator_id: str, a: dt.date, b: dt.date) -> Dict[str, Any]:
    """Le registre des ventes (/v1/transactions) : ce que lit le dashboard."""
    return _lire_tranche(CHEMIN, "paris:ventes", infloww._vente, creator_id, a, b)


def _tranche_perf(creator_id: str, a: dt.date, b: dt.date) -> Dict[str, Any]:
    """Les memes ventes AVEC le chatteur credite (/v1/transaction-perf/details) :
    ce que lit la page Revenus chatteurs. Meme decoupe en demi-mois de Paris,
    donc memes tranches en cache d'une periode a l'autre."""
    return _lire_tranche(CHEMIN_PERF, "paris:perf", infloww._vente_perf, creator_id, a, b)


def ventes_paris(creator_id: str, debut: dt.date, fin: dt.date) -> Dict[str, Any]:
    """Les ventes d'une créatrice Infloww sur des jours de Paris, résumées.

    Rend, en dollars : net, brut, types {carte: net}, hors {montant, libelles},
    jours {AAAA-MM-JJ: net}, nb, exclues (undo / pending_return), ecartees
    (devise inattendue — comptées, jamais jetées en silence).
    Lève infloww.ErreurInfloww si une tranche ne se lit pas, ou si la
    pagination a été coupée : un total tronqué ne doit pas passer pour complet.
    """
    import mypuls
    taches = [(lambda a=a, b=b: _tranche(creator_id, a, b)) for a, b in _demi_mois(debut, fin)]
    lignes: List[Dict[str, Any]] = []
    for v, err in infloww._parallele(taches):
        if err is not None:
            raise err
        if (v or {}).get("tronque"):
            raise infloww.ErreurInfloww("liste de ventes coupée par le garde-fou de pagination")
        lignes += (v or {}).get("l") or []
    d0, d1 = debut.isoformat(), fin.isoformat()
    net = brut = 0
    types: Dict[str, int] = {}
    jours: Dict[str, int] = {}
    hors = {"montant": 0, "libelles": []}
    vus, nb, exclues, ecartees = set(), 0, 0, 0
    for x in lignes:
        j = jour_paris(x.get("t"))
        if not (d0 <= j <= d1):
            continue
        # une même vente ne compte qu'une fois, même si deux tranches la rendaient
        cle = x.get("id") or x.get("tx")
        if cle:
            if cle in vus:
                continue
            vus.add(cle)
        if x.get("statut") in infloww.STATUTS_EXCLUS:
            exclues += 1
            continue
        if (x.get("devise") or infloww.DEVISE) != infloww.DEVISE:
            ecartees += 1
            continue
        n = int(x.get("net") or 0)
        nb += 1
        net += n
        brut += int(x.get("brut") or 0)
        jours[j] = jours.get(j, 0) + n
        carte = mypuls.famille_api(x.get("type"))
        if carte:
            types[carte] = types.get(carte, 0) + n
        else:
            hors["montant"] += n
            lib = str(x.get("type") or "(type vide)")
            if lib not in hors["libelles"] and len(hors["libelles"]) < 12:
                hors["libelles"].append(lib)
    return {"net": net / 100, "brut": brut / 100,
            "types": {k: v / 100 for k, v in types.items()},
            "hors": {"montant": hors["montant"] / 100, "libelles": hors["libelles"]},
            "jours": {k: v / 100 for k, v in sorted(jours.items())},
            "nb": nb, "exclues": exclues, "ecartees": ecartees}


def net_hors_mypuls(cid: Any, debut: dt.date, fin: dt.date, vus: Iterable[Any]
                    ) -> Optional[Dict[str, Any]]:
    """Les ventes (ventes_paris) d'UNE créatrice de la table que MyPuls ne compte
    pas — la Facture, avec la même règle que le dashboard, donc les mêmes
    chiffres. None si MyPuls la compte, si la table ne la rattache pas ou si
    Infloww ne l'a pas ; lève infloww.ErreurInfloww si la lecture rate."""
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        return None
    if not _compte(cid) or cid in _comptees(vus):
        return None
    if not infloww.configure():
        return None
    pseudo = _compte(cid)[1]
    c = next((x for x in infloww.creatrices()
              if str(x.get("userName") or "").strip().lower() == pseudo), None)
    return ventes_paris(str(c.get("id")), debut, fin) if c else None


def _attendue(c: Dict[str, Any]) -> Optional[str]:
    """La clé d'ATTENDUES_INFLOWW qui désigne cette créatrice Infloww, s'il y en a une."""
    noms = [_norm(c.get(k)) for k in ("name", "nickName", "userName")]
    for cle in ATTENDUES_INFLOWW:
        if any(n and (n == cle or n.startswith(cle)) for n in noms):
            return cle
    return None


def _trier(c: Dict[str, Any], vus, excl, noms_mp
           ) -> Tuple[str, str, Optional[int], str, str, bool]:
    """Ce qu'Infloww doit apporter pour UNE créatrice connectée.

    Rend (sort, nom, id MyPuls, pseudo, segment, à classer). sort vide = à lire
    ici ; sinon « mypuls » (MyPuls la voit : elle reste à MyPuls),
    « a_rattacher » (MyPuls a un compte OnlyFans du même nom : la compter ici
    la doublerait) ou « ecartee » (modèle écartée des revenus).

    UNE SEULE règle pour le dashboard (complement) et pour la page Revenus
    chatteurs (ventes_chatteurs). Deux tris de la même liste finiraient par
    diverger : une créatrice comptée d'un côté et pas de l'autre, ou comptée
    deux fois.
    """
    pseudo = str(c.get("userName") or "").strip().lower()
    cid = _id_mypuls(pseudo)
    if cid is not None and cid in vus:
        return "mypuls", _compte(cid)[0], cid, pseudo, "", False
    nom = _compte(cid)[0] if cid is not None else str(
        c.get("name") or c.get("nickName") or pseudo).strip()
    if cid in LUES_CHEZ_INFLOWW and any(i is None and m.startswith(_norm(nom)) for m, i in noms_mp):
        # Si MyPuls se remet à rendre ses ventes (Revenus chatteurs passe alors
        # leur nom, sans id), elles sont déjà là : les relire les doublerait.
        return "a_rattacher", nom, cid, pseudo, "", False
    if cid is None:
        # Une créatrice que la table ne connaît pas, mais dont MyPuls a un
        # compte OnlyFans du même nom : la compter ici la doublerait.
        n = _norm(c.get("name") or c.get("nickName"))
        if n and any(m == n or m.startswith(n) or n.startswith(m) for m, _ in noms_mp):
            return "a_rattacher", nom, cid, pseudo, "", False
    if excl and any(_norm(x).startswith(e) for e in excl for x in (nom, pseudo)):
        return "ecartee", nom, cid, pseudo, "", False
    if cid is not None:
        return "", nom, cid, pseudo, creator_segment(cid, "onlyfans"), False
    seg = ATTENDUES_INFLOWW.get(_attendue(c) or "") or None
    if seg is None:
        # marché inconnu : comptée en OF FR en attendant, et DIT (a_classer)
        return "", nom, cid, pseudo, "of_fr", True
    return "", nom, cid, pseudo, seg, False


def complement(vus: Iterable[Any], debut: dt.date, fin: dt.date, segment: str = "all",
               exclure: Iterable[str] = (), of_mypuls: Iterable[Tuple[Any, str]] = (),
               recentes: Optional[Dict[int, str]] = None) -> Dict[str, Any]:
    """Ce qu'Infloww ajoute à un agrégat MyPuls sur [debut, fin], jours de Paris.

    vus       : ids que MyPuls compte (actifs dans /creators) ;
    exclure   : noms normalisés des modèles écartées (EXCLUDED_MODELS) ;
    of_mypuls : (id, pseudo) des créatrices OnlyFans de MyPuls — garde-fou
                contre une créatrice des deux côtés que la table ne rattache
                pas encore ;
    recentes  : {id: nom} des créatrices relevées avec du chiffre ces 45
                derniers jours : si l'une disparaît partout, le total est
                PARTIEL et il faut le dire.

    Rend {creatrices: [{nom, id_mypuls, pseudo_of, segment, net, brut, types,
    hors, jours, nb}], erreurs: [texte] (lecture ratée : passager),
    manquantes: [{nom, segment, raison}] (absence durable), a_classer: [nom]
    (marché inconnu, comptée en OF FR), a_rattacher: [nom]}.
    """
    vus = _comptees(vus)
    excl = {e for e in exclure if e}
    out: Dict[str, Any] = {"creatrices": [], "erreurs": [], "manquantes": [],
                           "a_classer": [], "a_rattacher": []}
    connectees: Optional[List[Dict[str, Any]]] = None
    panne = ""
    if not infloww.configure():
        panne = "clé Infloww absente"
    else:
        try:
            connectees = infloww.creatrices()
        except infloww.ErreurInfloww as e:
            panne = f"Infloww injoignable ({str(e)[:60]})"
    pseudos = {str(c.get("userName") or "").strip().lower() for c in connectees or []}
    noms_mp = [(_norm(p), cid) for cid, p in of_mypuls if _norm(p) and cid not in LUES_CHEZ_INFLOWW]
    couvertes = set()          # ids MyPuls que l'une ou l'autre source compte
    for c in connectees or []:
        sort, nom, cid, pseudo, seg, a_classer = _trier(c, vus, excl, noms_mp)
        if sort == "a_rattacher":
            out["a_rattacher"].append(nom)
        if sort:
            continue
        if cid is not None:
            couvertes.add(cid)
        if a_classer:
            out["a_classer"].append(nom)
        if segment != "all" and seg != segment:
            continue
        try:
            v = ventes_paris(str(c.get("id")), debut, fin)
        except infloww.ErreurInfloww as e:
            out["erreurs"].append(f"{nom} (Infloww): {str(e)[:60]}")
            continue
        out["creatrices"].append(dict(v, nom=nom, id_mypuls=cid, pseudo_of=pseudo, segment=seg))

    def manque(nom, seg, raison, passagere=False):
        if segment != "all" and seg != segment:
            return
        if passagere:
            out["erreurs"].append(f"{nom}: {raison}")
        else:
            out["manquantes"].append({"nom": nom, "segment": seg, "raison": raison})

    attendues_ids = dict(recentes or {})
    for cid, (nom, _ps) in COMPTES_OF.items():
        attendues_ids.setdefault(cid, nom)
    for cid, nom in sorted(attendues_ids.items()):
        # (LUES_CHEZ_INFLOWW : son absence est dite plus bas, par ATTENDUES_INFLOWW)
        if cid in vus or cid in couvertes or cid in LUES_CHEZ_INFLOWW:
            continue
        if any(_norm(nom).startswith(e) for e in excl):
            continue
        # retiree expres : plus attendue des que la periode commence apres son depart
        if cid in RETIREES and debut.isoformat() >= RETIREES[cid]:
            continue
        seg = creator_segment(cid, "onlyfans" if cid in COMPTES_OF else "")
        ps = COMPTES_OF.get(cid, ("", ""))[1]
        if ps and ps in pseudos:
            continue                       # lue chez Infloww, hors du segment demandé
        if panne and ps:
            manque(nom, seg, panne, passagere=True)
        else:
            manque(nom, seg, "plus vue par MyPuls" + (", ni par Infloww" if ps else ""))
    for cle, seg_a in ATTENDUES_INFLOWW.items():
        if any(_attendue(c) == cle for c in connectees or []):
            continue
        if any(m == cle or m.startswith(cle) for m, _ in noms_mp):
            continue                       # arrivée chez MyPuls : comptée là-bas
        nom = cle.capitalize()
        if panne:
            manque(nom, seg_a or "of_fr", panne, passagere=True)
        else:
            manque(nom, seg_a or "of_fr", "pas encore visible par la clé Infloww du site")
    return out


# ───────────── la page Revenus chatteurs : les ventes, chatteur par chatteur ─────────────
# Décision du propriétaire, 19/12/2026 (« branche inflow stp », puis « à part
# pour Lia où il y a déjà MyPuls ») : la page Revenus chatteurs ne montrait que
# Lia en OF US. Emy, Khloé, Jessye, Luna et Lexie sont chattées dans Infloww,
# MyPuls ne les voit pas : 1 442 ventes, 38 418 $ bruts du 20/11 au 19/12,
# absentes de la page sans un mot.
#
# Les ventes sont rendues À LA FORME DE MYPULS (creator / chatter / fan /
# amount / currency / type / date) : la page, son graphique, ses filtres et la
# paie les lisent alors sans une seule règle de plus.

#: Les libellés que la page attend : ceux de MyPuls. mypuls.categorie_transaction
#: et revenus_chatteurs.famille les classent, sans table de classement de plus.
LIBELLES_CHATTEURS = {"Messages": "Média privé", "Tips": "Pourboires"}


def _nom_employe(eid: str, annuaire: Dict[str, str]) -> str:
    """Le nom du chatteur. Un employé absent de l'annuaire garde ses ventes,
    sous le même libellé que la page Paie équipes."""
    return annuaire.get(eid) or ("employé Infloww %s" % eid)


def _date_paris(ms: Any) -> str:
    """L'instant d'une vente, en ISO à l'heure de Paris (lu par revenus_dates)."""
    try:
        v = int(float(ms or 0))
    except (TypeError, ValueError):
        return ""
    if not v:
        return ""
    return (dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc)
            .astimezone(PARIS).isoformat(timespec="seconds"))


def _ventes_retenues(lignes: Iterable[Dict[str, Any]], d0: str, d1: str,
                     compte: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    """Les ventes de transaction-perf qui comptent : dans les jours de Paris
    [d0, d1], une seule fois, ni annulées ni dans une devise inattendue.

    UNE règle pour la liste des ventes ET pour les PPV débloqués de l'« Unlock
    ratio » : deux tris des mêmes lignes finiraient par ne plus compter la
    même chose. Ce qui est écarté est compté dans `compte` (exclues,
    ecartees), jamais jeté en silence."""
    vues = set()
    for x in lignes:
        if not (d0 <= jour_paris(x.get("t")) <= d1):
            continue
        cle = x.get("id") or x.get("tx")
        if cle:
            if cle in vues:
                continue
            vues.add(cle)
        if x.get("statut") in infloww.STATUTS_EXCLUS:
            compte["exclues"] = compte.get("exclues", 0) + 1
            continue
        if (x.get("devise") or infloww.DEVISE) != infloww.DEVISE:
            compte["ecartees"] = compte.get("ecartees", 0) + 1
            continue
        yield x


def debloques_attribues(creatrices: Iterable[Dict[str, Any]], debut: dt.date, fin: dt.date
                        ) -> Dict[str, Any]:
    """PPV débloqués PAR UN CHATTEUR, par model, chez Infloww.

    Pour les models dont MyPuls rend les ventes SANS chatteur (Lia, 21/12/2026 :
    ses 154 PPV de la quinzaine, tous « non attribué »). L'« Unlock ratio »
    ne compte que les PPV débloqués par un chatteur — les autres viennent de
    messages de masse ou d'automatismes, que les « PPV envoyés » ne comptent
    pas. Sans ce relevé, Lia n'aurait eu aucun débloqué face à 157 envoyés.
    Infloww, lui, sait qui a vendu : 71 de ces 154.

    `creatrices` : [{nom, id_infloww}]. Rend {lignes: [[nom, debloques]], erreurs}.
    Tout ou rien : un taux calculé sur la moitié des ventes d'une model serait faux.
    """
    import mypuls
    out: Dict[str, Any] = {"lignes": [], "erreurs": []}
    a_lire = [(str(c.get("nom") or ""), str(c.get("id_infloww") or ""))
              for c in creatrices or [] if c.get("nom") and c.get("id_infloww")]
    if not a_lire or not infloww.configure():
        return out
    plancher = infloww._aujourdhui() - dt.timedelta(days=infloww.HISTORIQUE_JOURS)
    debut, fin = max(debut, plancher), min(fin, infloww._aujourdhui())
    if fin < debut:
        return out
    d0, d1, compte = debut.isoformat(), fin.isoformat(), {}
    for nom, cid in a_lire:
        lignes: List[Dict[str, Any]] = []
        for a, b in _demi_mois(debut, fin):
            try:
                v = _tranche_perf(cid, a, b)
            except infloww.ErreurInfloww as e:
                return {"lignes": [], "erreurs": ["PPV débloqués Infloww : %s" % str(e)[:60]]}
            if (v or {}).get("tronque"):
                return {"lignes": [], "erreurs": ["PPV débloqués Infloww : liste de ventes coupée"]}
            lignes += (v or {}).get("l") or []
        n = sum(1 for x in _ventes_retenues(lignes, d0, d1, compte)
                if x.get("employe") and mypuls.famille_api(x.get("type")) == "Messages")
        out["lignes"].append([nom, n])
    return out


def ventes_chatteurs(vus: Iterable[Any], debut: dt.date, fin: dt.date,
                     exclure: Iterable[str] = (),
                     of_mypuls: Iterable[Tuple[Any, str]] = ()) -> Dict[str, Any]:
    """Les ventes de messagerie des créatrices que MyPuls ne voit pas, vente
    par vente, avec le chatteur qu'Infloww crédite. Jours de Paris.

    Mêmes arguments et MÊME tri que complement (_trier) : une créatrice visible
    chez MyPuls reste à MyPuls (Lia), et rien n'est compté deux fois.

    CE QUI COMPTE COMME VENTE DE CHATTEUR : toute vente créditée à un employé
    (c'est aussi ce que paie la page Paie équipes), plus les messages et
    pourboires de conversation que personne n'a signés — ils restent visibles
    en « non attribué », comme chez MyPuls. Un post ou un pourboire de profil
    sans chatteur n'est pas une vente de conversation : compté À PART
    (hors_messagerie), jamais jeté en silence.

    Rend {transactions, creatrices: [{nom, id_mypuls, pseudo_of, segment, nb,
    brut}], erreurs: [texte], a_rattacher, a_classer, exclues, ecartees,
    hors_messagerie: {nb, montant}, depuis: jour à partir duquel Infloww a
    été lu quand la période remonte plus loin que son historique}.
    """
    import mypuls
    vus = _comptees(vus)
    excl = {e for e in exclure if e}
    out: Dict[str, Any] = {"transactions": [], "creatrices": [], "erreurs": [],
                           "a_rattacher": [], "a_classer": [], "exclues": 0, "ecartees": 0,
                           "hors_messagerie": {"nb": 0, "montant": 0.0}, "depuis": ""}
    if not infloww.configure():
        out["erreurs"].append("clé Infloww absente")
        return out
    try:
        connectees = infloww.creatrices()
    except infloww.ErreurInfloww as e:
        out["erreurs"].append(f"Infloww injoignable ({str(e)[:60]})")
        return out
    # Infloww ne garde qu'un an : au-delà, ses listes reviennent VIDES sans
    # erreur. On ne lit que ce qu'il a, et on dit depuis quand.
    plancher = infloww._aujourdhui() - dt.timedelta(days=infloww.HISTORIQUE_JOURS)
    if debut < plancher:
        debut = plancher
        out["depuis"] = plancher.isoformat()
    if fin < debut:
        return out
    noms_mp = [(_norm(p), cid) for cid, p in of_mypuls if _norm(p) and cid not in LUES_CHEZ_INFLOWW]
    a_lire = []
    for c in connectees or []:
        sort, nom, cid, pseudo, seg, a_classer = _trier(c, vus, excl, noms_mp)
        if sort == "a_rattacher":
            out["a_rattacher"].append(nom)
        if sort:
            continue
        if a_classer:
            out["a_classer"].append(nom)
        a_lire.append((c, nom, cid, pseudo, seg))
    if not a_lire:
        return out

    # L'annuaire donne le nom des chatteurs. S'il ne répond pas, les ventes
    # restent, sous « employé Infloww <id> » : un nom manquant ne doit pas
    # faire disparaître une paie.
    try:
        annuaire = {str(e.get("id")): str(e.get("nom") or "").strip()
                    for e in (infloww.employes().get("liste") or []) if e.get("id")}
    except Exception as e:                       # noqa: BLE001
        annuaire = {}
        out["erreurs"].append(f"annuaire Infloww illisible ({str(e)[:60]}) : chatteurs sans nom")

    tranches = list(_demi_mois(debut, fin))
    taches, a_qui = [], []
    for i, (c, _nom, _cid, _ps, _seg) in enumerate(a_lire):
        for a, b in tranches:
            taches.append(lambda c=c, a=a, b=b: _tranche_perf(str(c.get("id")), a, b))
            a_qui.append(i)
    lignes: Dict[int, List[Dict[str, Any]]] = {}
    ratees: Dict[int, str] = {}
    for i, (v, err) in zip(a_qui, infloww._parallele(taches)):
        if err is not None:
            ratees.setdefault(i, str(err)[:60])
        elif (v or {}).get("tronque"):
            # un total tronqué ne doit pas passer pour complet
            ratees.setdefault(i, "liste de ventes coupée par le garde-fou de pagination")
        else:
            lignes.setdefault(i, []).extend((v or {}).get("l") or [])

    d0, d1 = debut.isoformat(), fin.isoformat()
    for i, (c, nom, cid, pseudo, seg) in enumerate(a_lire):
        if i in ratees:
            # TOUT ou RIEN par créatrice : la moitié de ses ventes sous son nom
            # passerait pour son chiffre.
            out["erreurs"].append(f"{nom} (Infloww): {ratees[i]}")
            continue
        nb, brut_total = 0, 0.0
        for x in _ventes_retenues(lignes.get(i) or [], d0, d1, out):
            cle = x.get("id") or x.get("tx")
            brut_tx = float(x.get("brut") or 0)
            # la part créditée, comme la page Paie équipes : le net suit la même proportion
            attr = float(x.get("attribue") if x.get("attribue") is not None else brut_tx)
            net = float(x.get("net") or 0) * (attr / brut_tx if brut_tx else 0.0)
            eid = str(x.get("employe") or "")
            carte = mypuls.famille_api(x.get("type"))
            conversation = carte == "Messages" or (
                carte == "Tips" and str(x.get("source") or "").strip().lower() == "chat")
            if not eid and not conversation:
                out["hors_messagerie"]["nb"] += 1
                out["hors_messagerie"]["montant"] = round(
                    out["hors_messagerie"]["montant"] + attr / 100.0, 2)
                continue
            nb += 1
            brut_total += attr / 100.0
            out["transactions"].append({
                "creator": nom,
                "chatter": _nom_employe(eid, annuaire) if eid else "",
                "fan": str(x.get("fan_nom") or x.get("fan") or ""),
                "amount": round(attr / 100.0, 2),
                "net_apres_frais": round(net / 100.0, 2),
                "currency": infloww.DEVISE,
                "type": LIBELLES_CHATTEURS.get(carte) or str(x.get("type") or ""),
                "date": _date_paris(x.get("t")),
                "context": "",
                "payment_id": "infloww:%s" % (cle or ""),
                "attributed_user_id": None,
                # d'où vient la vente : la page le dit, et rien ne la confond
                # avec une vente MyPuls
                "source": "infloww",
            })
        out["creatrices"].append({"nom": nom, "id_mypuls": cid, "pseudo_of": pseudo,
                                  # sa photo se range sous cet identifiant : le nom
                                  # et le pseudo changent (Lexie2 -> LexieW le 19/12)
                                  "id_infloww": str(c.get("id") or ""),
                                  "segment": seg, "nb": nb, "brut": round(brut_total, 2)})
    return out


CHEMIN_CHAT = "/v1/creator-report/chat-summary"


def models_a_completer(comptes: dict, lignes_mypuls, deja: list) -> list:
    """Les comptes MyPuls dont MyPuls ne rend AUCUN message, mais qu'Infloww
    connait : [{nom, id_infloww}], nom = celui du compte MyPuls (celui des ventes).

    Constate le 21/12/2026 : MyPuls rend les ventes de Lia mais aucune ligne de
    messages pour elle. Ses PPV debloques entraient dans l'« Unlock ratio »
    d'OF US, ses PPV envoyes non : 530 debloques pour 486 envoyes, 109 %.
    Infloww la voit (pseudo « aileney ») : ses PPV envoyes viennent de lui.
    Un compte qui a des messages MyPuls n'est JAMAIS complete : rien n'est
    compte deux fois. Messages « tous comptes » (model « * ») : on ne
    sait pas qui manque, on ne complete rien.
    """
    if not comptes or lignes_mypuls is None or not infloww.configure():
        return []
    vus = {str(l[1]) for l in lignes_mypuls or []}
    if "*" in vus:
        return []
    pris = {str(c.get("id_infloww") or "") for c in deja or []}
    noms_pris = {_norm(c.get("nom")) for c in deja or []}
    try:
        connectees = infloww.creatrices() or []
    except Exception:                                # noqa: BLE001
        return []
    out = []
    for compte in comptes:
        n = _norm(compte)
        if not n or compte in vus or n in noms_pris:
            continue
        for c in connectees:
            cid = str(c.get("id") or "")
            noms = {_norm(c.get(k)) for k in ("name", "nickName")} - {""}
            if cid and cid not in pris and any(x == n or n.startswith(x) or x.startswith(n) for x in noms):
                out.append({"nom": compte, "id_infloww": cid})
                pris.add(cid)
                break
    return out


def messages_models(creatrices: Iterable[Dict[str, Any]], debut: dt.date, fin: dt.date
                    ) -> Dict[str, Any]:
    """Messages et PPV envoyés PAR MODEL, chez Infloww (/v1/creator-report/chat-summary).

    Pourquoi par model et pas par chatteur : le rapport par employé
    (/v1/employee-report/employee-chat-summary) répond 403 « Scope validation
    failure » à la clé (portée « Employee access → All employees » non cochée,
    revérifié le 21/12/2026). Le rapport par créatrice, lui, répond. Sans lui,
    l'« Unlock ratio » et la ligne Total de la page Revenus chatteurs ne
    comptaient que les PPV envoyés chez MyPuls, alors que les PPV débloqués
    d'Emy, Khloé, Jessye, Luna et Lexie y étaient : un taux faux, ou des
    points de suspension sous un filtre où seules ces models vendent.

    `creatrices` : [{nom, id_infloww}] telles que ventes_chatteurs les a lues
    (même tri : Lia reste à MyPuls, rien n'est compté deux fois).
    Rend {lignes: [[nom, messages, ppv_envoyes]], erreurs: [texte]}.
    Jours tels qu'Infloww les agrège ; 31 jours par requête, un an d'historique.
    """
    out: Dict[str, Any] = {"lignes": [], "erreurs": []}
    par_id = {str(c.get("id_infloww") or ""): str(c.get("nom") or "")
              for c in creatrices or [] if c.get("id_infloww") and c.get("nom")}
    if not par_id or not infloww.configure():
        return out
    aujourdhui = infloww._aujourdhui()
    fin = min(fin, aujourdhui)
    debut = max(debut, aujourdhui - dt.timedelta(days=infloww.HISTORIQUE_JOURS - 1))
    if fin < debut:
        return out
    # le rapport rend platformPid (l'id OnlyFans), pas l'id Infloww : /v1/creators relie les deux
    try:
        pid_vers_id = {str(c.get("platformPid") or ""): str(c.get("id") or "")
                       for c in infloww.creatrices() or []}
    except infloww.ErreurInfloww as e:
        out["erreurs"].append("Messages Infloww : %s" % str(e)[:60])
        return out
    ids = sorted(par_id)
    somme: Dict[str, List[int]] = {}
    a = debut
    while a <= fin:
        b = min(fin, a + dt.timedelta(days=infloww.FENETRE_MAX_JOURS - 1))
        for i in range(0, len(ids), 10):          # 10 créatrices au plus par requête
            lot = ids[i:i + 10]

            def fab(lot=lot, a=a, b=b):
                d = infloww._get(CHEMIN_CHAT, {"platformCode": infloww.PLATEFORME,
                                               "creatorIds": ",".join(lot),
                                               "startTime": a.isoformat(), "endTime": b.isoformat()})
                return [[str(x.get("platformPid") or ""), infloww._n(x.get("messagesSent")),
                         infloww._n(x.get("ppvsSent"))] for x in infloww._liste(d)]
            try:
                lignes = infloww._avec_cache("chat:%s:%s:%s" % ("-".join(lot), a, b), fab,
                                             infloww._duree_pour(b))[0] or []
            except infloww.ErreurInfloww as e:
                # tout ou rien : un taux calculé sur la moitié des PPV envoyés serait faux
                return {"lignes": [], "erreurs": ["Messages Infloww : %s" % str(e)[:60]]}
            for pid, m, e in lignes:
                nom = par_id.get(pid_vers_id.get(pid, ""))
                if nom:
                    s = somme.setdefault(nom, [0, 0])
                    s[0] += m
                    s[1] += e
        a = b + dt.timedelta(days=1)
    out["lignes"] = [[nom, m, e] for nom, (m, e) in sorted(somme.items()) if m or e]
    return out
