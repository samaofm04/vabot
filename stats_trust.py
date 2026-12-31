"""Tous les VA de TRUST TWITTER, TRUST INSTAGRAM et TRUST THREADS sur une seule
page, triable : la page de la direction.

Propriétaire, 07/11/2026, devant le lien JESSY LE RETOUR de Youl4b (Spam)
(/infloww/liens?c=emy) : « j'aimerais avoir un lien exprès pour le Trust. Pour
Trust Twitter, Trust Instagram et même Trust Thread », « trié par rentable » :
« par nombre de subs, ascendant, descendant, nombre de clics ascendant,
descendant, la meilleure LTV, la pire LTV, le coût par sub ». Pour lui et les
managers seulement (réponse du même jour) : le coût par sub est un montant
d'agence, il ne va pas chez les VA.

- Les chiffres d'un VA sont ceux de sa page perso (stats_va.chiffres) : mêmes
  clics GetMySocial, mêmes subs MyPuls « à son nom », mêmes clics Infloww, même
  « Gagné » (grille aux subs de TRUST INSTAGRAM et TWITTER, aux clics pour
  THREADS). Deux règles auraient donné deux chiffres pour la même chose.
- LTV = le « $ / sub » de sa page : revenu net MyPuls de ses liens ÷ ses subs.
  Coût / sub = Gagné ÷ subs. Marge / sub = LTV − coût / sub : ce que rapporte un
  sub une fois le VA payé (« rentable »).
- La page montre près de 300 VA. Ils sont relus EN FOND, une période à la fois :
  d'abord les subs et les montants de tous (listes MyPuls, sans GetMySocial),
  puis les clics, quelques VA à la fois (CLICS_A_LA_FOIS). Le bot relit de
  lui-même les périodes les plus regardées (prelire). La page s'affiche tout de
  suite avec ce qui est déjà lu et
  se recharge seule jusqu'à la fin. Une période relue est gardée CACHE_S, et
  sa dernière lecture complète reste sur disque : rouvrir la page, même après
  un redémarrage, la montre tout de suite pendant la relecture. La
  liste de chaque espace GetMySocial n'est lue qu'une fois par lecture
  (podium_discord.listes_du_lot) ; une période en file que plus personne ne
  regarde en sort ; trois VA lents d'affilée (source muette) arrêtent la
  lecture, le reste est dit au pied de la page et un nouvel essai suit.
- Une clé (data/stats_trust_cle.json, 0600, hors git) ouvre la page sans compte,
  à donner aux managers ; un admin connecté l'ouvre sans clé et y lit le lien.
- Un VA illisible n'est jamais écarté en silence : sa ligne reste, avec « — »
  et la raison au pied de la page.
"""
from __future__ import annotations

import datetime as dt
import hmac
import html as _html
import secrets
import threading
import time
from typing import Any, Dict, List, Mapping, Optional, Tuple

import abonnes_muets
import domaines
import safe_json
import stats_va as sv

#: (guild, code dans l'adresse, nom) dans l'ordre des onglets.
SERVEURS: Tuple[Tuple[str, str, str], ...] = (
    (sv.TWITTER_ID, "tw", "Twitter"),
    (sv.AGENCY_IG_ID, "ig", "Instagram"),
    (sv.THREADS_ID, "th", "Threads"),
)
_PAR_CODE = {c: (g, n) for g, c, n in SERVEURS}
_PAR_GID = {g: (c, n) for g, c, n in SERVEURS}
CLE_FICHIER = sv.DATA_DIR / "stats_trust_cle.json"
#: Le lien des managers est sur trust-ofm.com depuis le 08/11/2026
#: (propriétaire, devant la page : « remove truc youl4b ») ; la page répond
#: aussi sur youl4b.com : les liens déjà donnés et l'admin connecté y restent.
SITE = domaines.SITE_TRUST
CHEMIN = "/trust/liens"
#: Une période relue est gardée 10 min, comme la page perso.
CACHE_S = 600
#: Périodes choisies à la main (hors raccourcis) qu'on peut faire lire par
#: jour : chacune relit tous les VA, sur les quotas du podium et de la paie
#: (10 000 lectures GetMySocial par jour et par clé) -- à froid, ~80 à 180
#: lectures de pays par période ; 30 permettaient jusqu'à ~6 000 lectures.
PERIODES_JOUR_MAX = 10
#: Périodes gardées en mémoire ; au-delà, la plus ancienne sort.
LOTS_MAX = 12
#: Les lectures finies et complètes, gardées aussi sur disque (0600, hors git :
#: elles portent le revenu net de chaque VA). Propriétaire, 19/12/2026, devant
#: « Lecture en cours : 0 / 297 VA » et un tableau de tirets : « ça prend trop
#: de temps pour charger ça ». Mesuré ce jour-là : 18 s à 0 / 297 (les listes
#: MyPuls) puis ~4 VA par seconde, un appel GetMySocial chacun -- près de deux
#: minutes, à refaire à chaque redémarrage du bot (un par déploiement) puisque
#: rien ne restait en mémoire. GetMySocial jette les appels en rafale (gms.py :
#: « 8 threads = 429 en masse ») : lire plusieurs VA à la fois n'est pas une
#: option. Donc : la dernière lecture s'affiche tout de suite, la nouvelle la
#: remplace quand elle est finie.
LOTS_FICHIER = sv.DATA_DIR / "stats_trust_lots.json"
#: Une lecture sur disque plus vieille que ça n'est plus remise en mémoire.
LOTS_GARDES_S = 7 * 86400
#: Au-delà, le bandeau dit de quand date la lecture montrée (sinon « la
#: lecture précédente » suffit : elle a quelques minutes).
AGE_DIT_S = 3600
#: Recharge de la page tant que la lecture n'est pas finie, en secondes.
RECHARGE_S = 8
#: Une période EN FILE que plus personne ne regarde depuis ça (la page en
#: attente se recharge toutes les RECHARGE_S) en sort sans être lue : sans ça,
#: quatre dates essayées par un manager passaient avant la quinzaine du
#: propriétaire, plusieurs minutes chacune. Une lecture commencée va au bout :
#: un onglet de téléphone suspendu une minute la faisait repartir de zéro.
ABANDON_S = 60
#: Un VA lu en plus de LENT_S a attendu le délai d'une source muette (30 s par
#: appel MyPuls, ~94 s par appel Infloww) ; LENTS_MAX d'affilée : la lecture
#: s'arrête, le reste est dit au pied de la page, et un nouvel essai part
#: ESSAI_S plus tard (la page se recharge jusque-là). Une lecture complète
#: d'avant reste affichée : elle n'est pas remplacée par des lignes vides.
LENT_S = 60
LENTS_MAX = 3
ESSAI_S = 300

#: Propriétaire, 19/12/2026, après la lecture gardée sur disque : « optimiser
#: [...] ce temps-là pour qu'il soit très, très court » -- les trois pistes
#: proposées, « les trois ».
#: 1. Les subs et les montants d'abord (stats_va.chiffres sans_clics) : la
#:    première passe ne dépasse pas PASSE1_MAX_S, MyPuls muet ne doit pas
#:    retarder les clics de plusieurs minutes.
PASSE1_MAX_S = 90
#: 2. Les clics de plusieurs VA à la fois. GetMySocial jette les rafales sur
#:    UNE clé (gms.py : ~2,5 appels par seconde passent), mais les lectures
#:    tournent sur les cinq clés du compte (gms._choisir_cle). Au premier
#:    refus (HTTP 429) vu pendant un lot : les VA restés sans clics sont relus
#:    un par un, et les lots suivants repassent à un VA à la fois pendant
#:    SEUL_S. POUR REVENIR à un seul fil : CLICS_A_LA_FOIS = 1.
CLICS_A_LA_FOIS = 3
SEUL_S = 3600
#: 3. Le bot relit de lui-même « Cette quinzaine » et « Depuis toujours »
#:    quand leur lecture a plus de PRELECTURE_S : la page les montre sans
#:    attendre. Coût : ~450 appels GetMySocial par période et par passage,
#:    répartis sur les cinq clés (10 000 lectures par jour et par clé).
#:    POUR COUPER : PRELECTURE_S = 0.
PRELECTURE_S = 2 * 3600
#: Réveil de la prélecture, et délai après le démarrage du bot (laisser le
#: site et les autres relevés se lever : mesuré le 19/12, une lecture lancée
#: dans la minute du redémarrage a pris 6 min au lieu de 2).
PRELECTURE_REVEIL_S = 300

#: Les tris : clé dans l'adresse -> (libellé de colonne, sens par défaut).
TRIS: Dict[str, Tuple[str, str]] = {
    "nom": ("VA", "asc"),
    "us": ("Clics comptés", "desc"), "glob": ("Clics globaux", "desc"),
    "infloww": ("Clics Infloww", "desc"), "subs": ("Subs", "desc"),
    "cvr": ("CVR", "desc"),
    # 04/12/2026 : part des abonnés qui ont écrit à la model (conversion_va) ;
    # croissant = les VA aux abonnés muets d'abord, ceux à regarder
    "conversion": ("Conversion", "asc"),
    "ltv": ("LTV", "desc"), "gagne": ("Gagné", "desc"),
    "cout": ("Coût / sub", "asc"), "marge": ("Marge / sub", "desc"),
    "gain": ("Gain / perte", "desc"),
    # 17/11/2026 : croissant = les « à renseigner » d'abord, ceux à relancer
    # avant la paie
    "adr": ("Adresse USDC", "asc"),
}
TRI_DEFAUT = ("subs", "desc")
#: Les tris demandés par le propriétaire, en raccourcis au-dessus du tableau.
RACCOURCIS_TRI: Tuple[Tuple[str, str, str], ...] = (
    ("Plus de subs", "subs", "desc"), ("Moins de subs", "subs", "asc"),
    ("Plus de clics", "glob", "desc"), ("Moins de clics", "glob", "asc"),
    ("Meilleure LTV", "ltv", "desc"), ("Pire LTV", "ltv", "asc"),
    ("Coût / sub le plus bas", "cout", "asc"), ("Coût / sub le plus haut", "cout", "desc"),
    ("Plus rentables", "marge", "desc"), ("Moins rentables", "marge", "asc"),
    ("Plus gros gains", "gain", "desc"), ("Plus grosses pertes", "gain", "asc"),
)

_VERROU = threading.Lock()
#: (du, au) -> {"fait": lot fini ou None, "encours": lot en lecture ou None}
_LOTS: Dict[Tuple[str, str], Dict[str, Any]] = {}
#: Le fichier des lectures : un seul fil le lit ou l'écrit à la fois.
_VERROU_DISQUE = threading.Lock()
_LOTS_RELUS = False
#: Les listes MyPuls du fil de lecture, gardées d'un lot à l'autre
#: (podium_discord.mypuls_du_lot) : deux périodes lues de suite partagent le
#: jour et les quinzaines.
_MP_GARDE: Dict[Tuple[str, str], Tuple[float, Any]] = {}
#: ... et leur verrou : à plusieurs fils, une liste n'est lue que par l'un d'eux.
_MP_VERROU = threading.Lock()
#: Jusqu'à quand lire un VA à la fois (GetMySocial a refusé des appels).
_SEUL_JUSQUA = 0.0
#: Les périodes que le bot relit de lui-même : jamais sorties de la file faute
#: de spectateur (_abandonnee), personne ne les regarde quand il les demande.
_PRELUES: set = set()
_FILE: List[Tuple[str, str]] = []
_FIL: Optional[threading.Thread] = None
_LECTURES: Dict[str, int] = {}
#: (du, au) -> dernier affichage de la période
_VUS: Dict[Tuple[str, str], float] = {}
#: jour -> périodes déjà comptées ce jour-là : une période sortie de la file
#: sans être lue n'est ni dans _LOTS ni dans _FILE, et chaque retour du manager
#: la recomptait sans un seul VA lu
_COMPTEES: Dict[str, set] = {}


# ─── la clé ──────────────────────────────────────────────────────────────
def _ecrire_cles(d: Dict[str, Any]) -> None:
    if not safe_json.write(CLE_FICHIER, d):
        raise OSError(f"clé de la page TRUST non écrite ({CLE_FICHIER})")
    try:
        CLE_FICHIER.chmod(0o600)
    except Exception:
        pass


def cle(code: str = "") -> str:
    """La clé de la page (code "") ou celle d'un seul serveur (tw, ig, th),
    créée au premier appel puis toujours la même. Le fichier est relu et
    complété, jamais refait : créer la clé Twitter ne doit pas changer celle
    déjà donnée aux managers. Lève OSError si elle n'a pas pu être écrite,
    ValueError pour un code inconnu."""
    if code and code not in _PAR_CODE:
        raise ValueError(f"serveur inconnu : {code!r}")
    with _VERROU:
        d = safe_json.load(CLE_FICHIER, {})
        d = dict(d) if isinstance(d, dict) else {}
        if not code:
            k = str(d.get("cle") or "")
            if len(k) >= 20:
                return k
            d["cle"], d["cree"] = secrets.token_urlsafe(24), int(time.time())
            _ecrire_cles(d)
            return d["cle"]
        par = d.get("serveurs")
        par = dict(par) if isinstance(par, dict) else {}
        f = par.get(code)
        k = str(f.get("cle") or "") if isinstance(f, dict) else ""
        if len(k) >= 20:
            return k
        k = secrets.token_urlsafe(24)
        par[code] = {"cle": k, "cree": int(time.time())}
        d["serveurs"] = par
        _ecrire_cles(d)
        return k


def portee(k: Any) -> Optional[str]:
    """Ce qu'ouvre la clé donnée : "tous" (la clé de la page), "tw", "ig" ou
    "th" (propriétaire, 08/11/2026 : « un lien exprès pour que Twitter, un
    pour que Instagram et un pour que Threads »), None sinon. Toutes les clés
    sont comparées en temps constant, sans sortie anticipée ; sans clé créée,
    rien n'ouvre. Ne lève pas."""
    s_ = str(k or "").encode("utf-8")
    if len(s_) < 20:
        return None
    try:
        d = safe_json.load(CLE_FICHIER, {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[stats-trust] clé illisible : {type(e).__name__}: {e}", flush=True)
        return None
    d = d if isinstance(d, dict) else {}
    par = d.get("serveurs") if isinstance(d.get("serveurs"), dict) else {}
    candidates = [("tous", d.get("cle"))] + [
        (c, (par.get(c) or {}).get("cle") if isinstance(par.get(c), dict) else None) for c in _PAR_CODE]
    trouve = None
    for nom, bonne in candidates:
        b = str(bonne or "").encode("utf-8")
        if len(b) >= 20 and hmac.compare_digest(s_, b):
            trouve = nom
    return trouve


def cle_ok(k: Any) -> bool:
    """La clé donnée ouvre-t-elle la page (toute ou un serveur) ? Ne lève pas."""
    return portee(k) is not None


def lien(code: str = "") -> str:
    return f"{SITE}{CHEMIN}?k={cle(code)}"


def liens_managers() -> List[Tuple[str, str]]:
    """[(libellé, lien)] : la page entière puis un lien par serveur, pour
    l'admin connecté. Une clé qui n'a pas pu être écrite n'emporte pas les
    autres liens : sa ligne le dit. Ne lève pas."""
    out: List[Tuple[str, str]] = []
    for lib, code in [("Tous", "")] + [(f"TRUST {n.upper()} seul", c) for _g, c, n in SERVEURS]:
        try:
            out.append((lib, lien(code)))
        except Exception as e:                               # noqa: BLE001
            print(f"[stats-trust] clé {code or 'tous'} non écrite : {type(e).__name__}: {e}", flush=True)
            out.append((lib, "clé non écrite, réessayer plus tard"))
    return out


# ─── qui est sur la page ─────────────────────────────────────────────────
def personnes() -> Tuple[List[Dict[str, Any]], List[str]]:
    """([VA], [remarques]) : les fiches de liens_va des trois serveurs, sauf
    les VA partis. Une fiche sans numéro est gardée (sa ligne dira « — ») ;
    une source illisible est remontée, pas tue."""
    import liens_va
    import tickets_discord
    remarques: List[str] = []
    try:
        fiches = (liens_va._etat().get("liens") or {})
    except Exception as e:                                   # noqa: BLE001
        return [], [f"fiches des VA illisibles : {type(e).__name__}: {e}"]
    out: List[Dict[str, Any]] = []
    for gid, code, nom in SERVEURS:
        try:
            partis = tickets_discord.partis(gid)
        except Exception as e:                               # noqa: BLE001
            partis = {}
            remarques.append(f"départs de TRUST {nom.upper()} illisibles ({type(e).__name__}) : "
                             "les VA partis peuvent y figurer")
        for k, f in fiches.items():
            g, _s, uid = str(k).partition(":")
            if g != gid or not uid or not isinstance(f, dict) or uid in partis:
                continue
            out.append({"gid": gid, "uid": uid, "code": code, "plateforme": nom,
                        "numero": f.get("numero"), "pseudo": str(f.get("pseudo") or "")})
    return out, remarques


# ─── les lectures gardées sur disque ─────────────────────────────────────
def _charger_lots() -> None:
    """Remet en mémoire, une fois par démarrage, les lectures complètes gardées
    sur disque : elles s'affichent tout de suite, et `demander` les fait relire
    si elles ont plus de CACHE_S. Une lecture déjà en mémoire n'est pas
    remplacée. Fichier absent ou illisible : dit au journal, la page lit comme
    avant. Ne lève pas."""
    global _LOTS_RELUS
    with _VERROU_DISQUE:
        if _LOTS_RELUS:
            return
        _LOTS_RELUS = True
        try:
            d = safe_json.load(LOTS_FICHIER, {})
        except Exception as e:                               # noqa: BLE001
            print(f"[stats-trust] lectures gardées illisibles : {type(e).__name__}: {e}", flush=True)
            return
        lots = d.get("lots") if isinstance(d, dict) else None
        if not isinstance(lots, dict):
            return
        remis, ecartes = 0, 0
        with _VERROU:
            for k, lot in lots.items():
                du, sep, au = str(k).partition("|")
                fin = lot.get("fin") if isinstance(lot, dict) else None
                if (not sep or not isinstance(fin, (int, float)) or isinstance(fin, bool)
                        or not isinstance(lot.get("gens"), list) or not isinstance(lot.get("lignes"), dict)
                        or lot.get("incomplet") or not 0 <= time.time() - fin < LOTS_GARDES_S):
                    ecartes += 1
                    continue
                lot.setdefault("pannes", {})
                lot.setdefault("remarques", [])
                e = _LOTS.setdefault((du, au), {"fait": None, "encours": None})
                if e.get("fait") is None:
                    e["fait"] = lot
                    remis += 1
        if remis or ecartes:
            print(f"[stats-trust] {remis} lecture(s) reprise(s) du disque, {ecartes} écartée(s) "
                  "(trop vieille ou illisible)", flush=True)


def _garder_lots() -> None:
    """Écrit sur disque les lectures finies et complètes en mémoire. Une
    écriture ratée est dite au journal et ne change rien à la page : elle
    relira après le prochain redémarrage. Ne lève pas."""
    _charger_lots()                  # jamais par-dessus des lectures pas encore relues
    with _VERROU:
        lots = {f"{du}|{au}": e["fait"] for (du, au), e in _LOTS.items()
                if e.get("fait") and not e["fait"].get("incomplet") and e["fait"].get("fin")}
    try:
        with _VERROU_DISQUE:
            # indent=None, pas de .prev : ~80 Ko par période, réécrit à chaque lecture
            ok = safe_json.write(LOTS_FICHIER, {"ecrit": int(time.time()), "lots": lots},
                                 indent=None, backup=False)
            if ok:
                try:
                    LOTS_FICHIER.chmod(0o600)
                except Exception:
                    pass
    except Exception as e:                                   # noqa: BLE001
        print(f"[stats-trust] lectures non gardées sur disque : {type(e).__name__}: {e}", flush=True)
        return
    if not ok:
        print(f"[stats-trust] lectures non gardées sur disque ({LOTS_FICHIER})", flush=True)


def lecture_voisine(du: str, au: str, jour: dt.date) -> Optional[Tuple[str, str, Dict[str, Any]]]:
    """(du, au, lot) de la même période telle qu'elle était HIER, si elle a été
    lue : une période qui finit aujourd'hui change de bornes chaque matin
    (« Cette quinzaine » : même début, un jour de plus ; « 7 / 30 derniers
    jours » : la fenêtre glisse d'un jour), et sans ça la première ouverture
    de chaque jour retombait sur deux minutes de tirets. Rien pour « depuis
    toujours » (ses bornes ne bougent pas) ni pour un seul jour (hier n'est pas
    aujourd'hui). La page dit quelle période elle montre."""
    if not du or au != jour.isoformat() or du == au:
        return None
    try:
        d = dt.date.fromisoformat(du)
    except ValueError:
        return None
    hier = jour - dt.timedelta(days=1)
    candidates = ([(du, hier.isoformat())] if d < hier else []) \
        + [((d - dt.timedelta(days=1)).isoformat(), hier.isoformat())]
    with _VERROU:
        for c in candidates:
            f = (_LOTS.get(c) or {}).get("fait")
            if f and not f.get("incomplet"):
                return c[0], c[1], f
    return None


# ─── la lecture en fond ──────────────────────────────────────────────────
def _nouveau_lot() -> Dict[str, Any]:
    return {"debut": time.time(), "fin": None, "gens": [], "lignes": {}, "pannes": {}, "remarques": []}


def _abandonnee(du: str, au: str) -> bool:
    """Plus regardée depuis ABANDON_S. Jamais affichée (appel direct) : non."""
    if (du, au) in _PRELUES:
        return False
    t = _VUS.get((du, au))
    return t is not None and time.time() - t > ABANDON_S


#: Début de la remarque d'arrêt « source muette ». Son nombre compte les VA
#: des trois serveurs : une page à un seul serveur ne la reprend pas.
ARRET = "Lecture arrêtée"


def _refus_gms(depuis: float) -> int:
    """Les appels que GetMySocial a refusés (HTTP 429) depuis `depuis`, tous
    consommateurs confondus (son journal d'appels) ; 0 s'il est illisible."""
    try:
        import gms
        return sum(1 for ts, _tag, st in list(gms._API_LOG) if ts >= depuis and st == 429)
    except Exception:                                        # noqa: BLE001
        return 0


def _premiere_passe(lot: Dict[str, Any], gens: List[Dict[str, Any]], du: str, au: str) -> None:
    """Les subs et les montants de tous les VA, sans GetMySocial : leurs lignes
    paraissent (et se trient) pendant que les clics se lisent. Un VA qui ne se
    lit pas ici n'est pas une panne : la lecture complète le reprend et dit
    pourquoi. S'arrête après PASSE1_MAX_S."""
    t0, rates, exemple = time.time(), 0, ""
    for i, p in enumerate(gens):
        if time.time() - t0 > PASSE1_MAX_S:
            print(f"[stats-trust] subs d'abord : arrêt après {PASSE1_MAX_S} s, {len(gens) - i} VA attendront "
                  "leurs clics", flush=True)
            break
        try:
            d = sv.chiffres(p["gid"], p["uid"], du, au, sans_clics=True)
        except Exception as e:                               # noqa: BLE001
            rates, exemple = rates + 1, f"{type(e).__name__}: {str(e)[:80]}"
            continue
        lot["lignes"].setdefault(f"{p['gid']}:{p['uid']}", d)
    if rates:
        print(f"[stats-trust] subs d'abord : {rates} VA sur {len(gens)} pas lus à cette passe "
              f"(ex. {exemple}), repris avec leurs clics", flush=True)


def _lire_un(lot: Dict[str, Any], p: Mapping[str, Any], du: str, au: str) -> float:
    """Lit un VA en entier dans le lot ; rend le temps pris."""
    k = f"{p['gid']}:{p['uid']}"
    t = time.time()
    try:
        d, panne = sv.chiffres(p["gid"], p["uid"], du, au), ""
    except LookupError:
        d, panne = None, "pas de fiche"
    except Exception as e:                                   # noqa: BLE001
        d, panne = None, f"{type(e).__name__} : {str(e)[:120]}"
    if d is not None:
        lot["lignes"][k] = d
        lot["pannes"].pop(k, None)
    else:
        # sa ligne « subs d'abord » ne reste pas : une lecture qui a levé ne
        # garantit plus ces chiffres-là non plus
        lot["lignes"].pop(k, None)
        lot["pannes"][k] = panne
    return time.time() - t


def _lire_tous(lot: Dict[str, Any], gens: List[Dict[str, Any]], du: str, au: str,
               listes: Dict[str, Any], fils: int) -> bool:
    """Lit chaque VA en entier, `fils` à la fois ; vrai si la lecture s'est
    arrêtée (LENTS_MAX VA de plus de LENT_S d'affilée : une source muette).
    Le premier VA de chaque serveur est lu d'abord, seul : il charge les
    listes (espaces GetMySocial, MyPuls) que tous les autres partagent."""
    import podium_discord as pod
    etat = {"i": 0, "lents": 0, "arret": False}
    verrou = threading.Lock()
    vus_codes: set = set()
    amorce = [p for p in gens if p["code"] not in vus_codes and not vus_codes.add(p["code"])]
    ordre = amorce + [p for p in gens if not any(p is a for a in amorce)]

    def un() -> bool:
        with verrou:
            if etat["arret"] or etat["i"] >= len(ordre):
                return False
            p = ordre[etat["i"]]
            etat["i"] += 1
        pris = _lire_un(lot, p, du, au)
        with verrou:
            etat["lents"] = etat["lents"] + 1 if pris > LENT_S else 0
            if etat["lents"] >= LENTS_MAX:
                etat["arret"] = True
        return True

    def fil() -> None:
        try:
            with pod.listes_du_lot(listes), pod.mypuls_du_lot(_MP_GARDE, CACHE_S, _MP_VERROU):
                while un():
                    pass
        except Exception as e:                               # noqa: BLE001
            print(f"[stats-trust] un fil de lecture s'est arrêté : {type(e).__name__}: {e}", flush=True)

    with pod.listes_du_lot(listes), pod.mypuls_du_lot(_MP_GARDE, CACHE_S, _MP_VERROU):
        for _p in amorce:
            if not un():
                break
    autres = [threading.Thread(target=fil, name=f"stats-trust-{n}", daemon=True)
              for n in range(2, max(1, fils) + 1)]
    for t in autres:
        t.start()
    fil()
    for t in autres:
        t.join()
    if etat["arret"]:
        reste = ordre[etat["i"]:]
        for q in reste:
            lot["pannes"][f"{q['gid']}:{q['uid']}"] = "pas lu : une source ne répond plus"
            lot["lignes"].pop(f"{q['gid']}:{q['uid']}", None)
        lot["remarques"].append(
            f"{ARRET} après {LENTS_MAX} VA de plus de {LENT_S} s chacun (MyPuls, Infloww "
            f"ou GetMySocial ne répond plus) : {len(reste)} VA pas lus")
        print(f"[stats-trust] lecture {du or 'toujours'}→{au} arrêtée : {len(reste)} VA pas lus", flush=True)
    return bool(etat["arret"])


def _calculer(du: str, au: str) -> Dict[str, Any]:
    """Lit tous les VA sur [du, au] (("", "") : depuis toujours) dans le lot
    « encours » de la période ; le lot passe « fait » à la fin (sauf arrêt
    « source muette » quand une lecture complète existe déjà)."""
    global _SEUL_JUSQUA
    import podium_discord as pod
    with _VERROU:
        e = _LOTS.setdefault((du, au), {"fait": None, "encours": None})
        lot = e.get("encours") or _nouveau_lot()
        e["encours"] = lot
        rien_a_montrer = e.get("fait") is None
    gens, remarques = personnes()
    lot["gens"], lot["remarques"] = gens, list(remarques)
    listes: Dict[str, Any] = {}
    # les subs d'abord : seulement quand la page n'a rien d'autre à montrer
    # (ni lecture précédente, ni la période d'hier) -- sinon personne ne les
    # verrait, et la relecture finirait plus tard pour rien
    if rien_a_montrer and lecture_voisine(du, au, pod._aujourdhui()) is None:
        with pod.listes_du_lot(listes), pod.mypuls_du_lot(_MP_GARDE, CACHE_S, _MP_VERROU):
            _premiere_passe(lot, gens, du, au)
    t0 = time.time()
    fils = 1 if time.time() < _SEUL_JUSQUA else max(1, int(CLICS_A_LA_FOIS))
    arrete = _lire_tous(lot, gens, du, au, listes, fils)
    refus = _refus_gms(t0) if fils > 1 else 0
    if refus:
        # GetMySocial a jeté des appels pendant la lecture à plusieurs fils :
        # un VA dont l'appel est tombé sort sans clics. Ceux-là sont relus un
        # par un, et les prochains lots aussi, le temps que ça retombe.
        _SEUL_JUSQUA = time.time() + SEUL_S
        sans = [p for p in gens if (lot["lignes"].get(f"{p['gid']}:{p['uid']}") or {}).get("us", 0) is None]
        print(f"[stats-trust] GetMySocial a refusé {refus} appel(s) à {fils} VA à la fois : {len(sans)} VA "
              f"sans clics relus un par un, un VA à la fois pendant {SEUL_S // 60} min", flush=True)
        if sans and not arrete:
            arrete = _lire_tous(lot, sans, du, au, listes, 1)
    lot["fin"] = time.time()
    with _VERROU:
        e = _LOTS.setdefault((du, au), {"fait": None, "encours": None})
        ancien = e.get("fait")
        e["encours"] = None
        if arrete:
            e["essai_apres"], e["echec"] = time.time() + ESSAI_S, lot["remarques"][-1]
            lot["incomplet"] = True
            # source muette : une lecture complète d'avant reste affichée
            if not (ancien and not ancien.get("incomplet")):
                e["fait"] = lot
        else:
            e.pop("essai_apres", None)
            e.pop("echec", None)
            e["fait"] = lot
        if len(_LOTS) > LOTS_MAX:
            vieux = sorted((x for x in _LOTS if x != (du, au)),
                           key=lambda x: ((_LOTS[x].get("fait") or {}).get("fin") or 0))
            for x in vieux[:len(_LOTS) - LOTS_MAX]:
                if not _LOTS[x].get("encours"):
                    _LOTS.pop(x, None)
    if not arrete:
        _garder_lots()
    return lot


def _boucle() -> None:
    global _FIL
    while True:
        with _VERROU:
            _FILE[:] = [x for x in _FILE if not _abandonnee(*x)]
            if not _FILE:
                _FIL = None
                return
            p = _FILE.pop(0)
            # marquée en lecture sous le même verrou que le pop : sans ça, une
            # 2e requête arrivée pendant personnes() la remettait en file, et
            # les ~80 VA étaient relus deux fois de suite
            _LOTS.setdefault(p, {"fait": None, "encours": None})["encours"] = _nouveau_lot()
        try:
            _calculer(*p)
        except Exception as e:                               # noqa: BLE001
            print(f"[stats-trust] lecture {p} en panne : {type(e).__name__}: {e}", flush=True)
            with _VERROU:
                (_LOTS.get(p) or {})["encours"] = None


def demander(du: str, au: str) -> None:
    """Met la période en file si elle n'est ni lue depuis moins de CACHE_S, ni
    déjà en lecture ou en attente ; un seul fil lit, une période après
    l'autre."""
    global _FIL
    _charger_lots()
    with _VERROU:
        _VUS[(du, au)] = time.time()
        for x in [x for x, t in _VUS.items() if time.time() - t > 86400]:
            _VUS.pop(x, None)
        e = _LOTS.get((du, au)) or {}
        fait = e.get("fait")
        if e.get("encours") or (du, au) in _FILE:
            return
        if time.time() < float(e.get("essai_apres") or 0):
            return
        if fait and not fait.get("incomplet") and time.time() - float(fait.get("fin") or 0) < CACHE_S:
            return
        _FILE.append((du, au))
        if _FIL is None or not _FIL.is_alive():
            _FIL = threading.Thread(target=_boucle, name="stats-trust", daemon=True)
            _FIL.start()


def prelire() -> List[Tuple[str, str]]:
    """Met en file « Depuis toujours » et « Cette quinzaine » (le préréglage
    de la page) quand leur dernière lecture complète a plus de PRELECTURE_S ou
    manque ; rend les périodes mises en file. Appelé par le démon du site
    toutes les PRELECTURE_REVEIL_S : après un redémarrage, une lecture gardée
    sur disque et encore fraîche n'est pas relue. Une lecture arrêtée par une
    source muette attend son nouvel essai (demander). Ne lève pas."""
    if not PRELECTURE_S:
        return []
    try:
        _charger_lots()
        voulues = [("", ""), tuple(sv.periode({}))]
        with _VERROU:
            _PRELUES.clear()
            _PRELUES.update(voulues)
        lancees = []
        for du, au in voulues:
            with _VERROU:
                e = _LOTS.get((du, au)) or {}
                fait = e.get("fait")
                occupe = bool(e.get("encours")) or (du, au) in _FILE
            if occupe or (fait and not fait.get("incomplet")
                          and time.time() - float(fait.get("fin") or 0) < PRELECTURE_S):
                continue
            demander(du, au)
            with _VERROU:
                if (du, au) in _FILE or (_LOTS.get((du, au)) or {}).get("encours"):
                    lancees.append((du, au))
        return lancees
    except Exception as e:                                   # noqa: BLE001
        print(f"[stats-trust] prélecture en panne : {type(e).__name__}: {e}", flush=True)
        return []


class TropDePeriodes(Exception):
    """Assez de périodes choisies à la main aujourd'hui."""


def _compter_periode(du: str, au: str, jour: dt.date) -> None:
    """Lève TropDePeriodes au-delà de PERIODES_JOUR_MAX périodes à la main
    par jour ; une période déjà en mémoire ne recompte pas, les raccourcis
    jamais."""
    if (du, au) in {(a, b) for _l, a, b in sv._raccourcis(jour)}:
        return
    with _VERROU:
        # une période déjà en mémoire ou en file ne recompte pas : sa page
        # « Lecture en attente » se recharge toutes les RECHARGE_S, et chaque
        # rechargement vidait le quota du jour, pour tout le monde
        j = jour.isoformat()
        if (du, au) in _LOTS or (du, au) in _FILE or (du, au) in _COMPTEES.get(j, ()):
            return
        for vieux in [x for x in _LECTURES if x != j]:
            _LECTURES.pop(vieux, None)
        for vieux in [x for x in _COMPTEES if x != j]:
            _COMPTEES.pop(vieux, None)
        if _LECTURES.get(j, 0) >= PERIODES_JOUR_MAX:
            raise TropDePeriodes()
        _LECTURES[j] = _LECTURES.get(j, 0) + 1
        _COMPTEES.setdefault(j, set()).add((du, au))


# ─── les lignes ──────────────────────────────────────────────────────────
def _ligne(p: Mapping[str, Any], d: Optional[Mapping[str, Any]],
           paiement: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """La ligne d'un VA : ses chiffres, et les trois qui en découlent.
    `paiement` : {adresse, reseau}, {} sans adresse, None si illisible
    (stats_va.paiement_de) ; « adr » le trie : 0 à renseigner, 1 donnée."""
    d = d or {}
    subs, gagne, ltv = d.get("subs"), d.get("gagne"), d.get("par_sub")
    if d.get("revenu_partiel"):
        # un revenu sans Emy ou Seren (retirées de MyPuls) : LTV et marge
        # seraient fausses comme le gain, « — » et la raison au pied
        ltv = None
    cout = (float(gagne) / subs) if gagne is not None and subs else None
    # Threads est payé aux clics : 0 sub et un Gagné > 0, ce n'est pas une
    # ligne illisible, c'est la plus chère (130 $ pour 0 sub sortait en bas)
    paye_sans_sub = subs == 0 and bool(gagne)
    # Gain / perte (propriétaire, 07/11 : « combien d'argent j'ai perdu sur le
    # VA ») : la règle de la page du Spam (infloww_liens), revenu net MyPuls de
    # ses liens sur la période − ce qu'il a gagné, en centimes entiers
    revenu = d.get("revenu")
    gain = (round(float(revenu) * 100) - round(float(gagne) * 100)) / 100 \
        if revenu is not None and gagne is not None else None
    num = str(p.get("numero") or "")
    return {"gid": p["gid"], "uid": str(p.get("uid") or ""), "code": p["code"], "plateforme": p["plateforme"],
            "nom": f"{p['plateforme']} VA {num}" if num.isdigit() else f"{p['plateforme']} (sans numéro)",
            "numero": int(num) if num.isdigit() else None,
            "pseudo": str(d.get("pseudo") or p.get("pseudo") or ""),
            "lu": bool(d), "us": d.get("us"), "glob": d.get("glob"), "infloww": d.get("infloww"),
            "subs": subs, "cvr": d.get("cvr"), "conversion": d.get("conversion"), "muets": d.get("muets"), "ltv": ltv, "gagne": gagne, "cout": cout,
            "paye_sans_sub": paye_sans_sub, "revenu": revenu, "gain": gain,
            "revenu_partiel": bool(d.get("revenu_partiel")),
            "paiement": paiement,
            "adr": None if paiement is None else (1 if paiement.get("adresse") else 0),
            "marge": (ltv - cout) if ltv is not None and cout is not None else None}


def trier(lignes: List[Dict[str, Any]], tri: str, sens: str) -> List[Dict[str, Any]]:
    """Triées par `tri` dans `sens` ; une valeur illisible (None) toujours en
    bas, quel que soit le sens. À égalité : serveur puis numéro."""
    def depart(x: Mapping[str, Any]) -> Tuple[int, int]:
        return ([c for _g, c, _n in SERVEURS].index(x["code"]), x["numero"] if x["numero"] is not None else 10**6)
    base = sorted(lignes, key=depart)
    if tri == "nom":
        cle_t = lambda x: (x["pseudo"] or x["nom"]).lower()     # noqa: E731
    else:
        def cle_t(x: Mapping[str, Any]) -> Any:
            if tri in ("cout", "marge") and x.get("paye_sans_sub"):
                return float("inf") if tri == "cout" else float("-inf")
            return x.get(tri)
    lus = [x for x in base if cle_t(x) is not None]
    vides = [x for x in base if cle_t(x) is None]
    return sorted(lus, key=cle_t, reverse=(sens == "desc")) + vides


def totaux(lignes: List[Mapping[str, Any]]) -> Dict[str, Any]:
    """La ligne « Total » : sommes des chiffres lus ; LTV, coût / sub et marge
    pondérés par les subs, sur un seul groupe de VA (n_groupe)."""
    def somme(c: str) -> Optional[float]:
        v = [x[c] for x in lignes if x.get(c) is not None]
        return sum(v) if v else None
    # LTV, coût et marge sur LE MÊME groupe : les VA dont paie, subs et revenu
    # sont lus (à 0 sub, aucun revenu à attribuer : sa paie compte quand même).
    # Sans ça la marge du Total pouvait contredire sa LTV et son coût.
    groupe = [x for x in lignes if x.get("gagne") is not None and x.get("subs") is not None
              and (x.get("ltv") is not None or x["subs"] == 0)]
    n = sum(x["subs"] for x in groupe)
    paie = sum(x["gagne"] for x in groupe)
    ltv = (sum((x["ltv"] or 0) * x["subs"] for x in groupe) / n) if n else None
    cout = (paie / n) if n else None
    avec_gain = [x for x in lignes if x.get("gain") is not None]
    gain = (sum(round(x["gain"] * 100) for x in avec_gain) / 100) if avec_gain else None
    return {"us": somme("us"), "glob": somme("glob"), "infloww": somme("infloww"), "subs": somme("subs"),
            "gagne": somme("gagne"), "ltv": ltv, "cout": cout, "gain": gain, "n_gain": len(avec_gain),
            "marge": (ltv - cout) if ltv is not None and cout is not None else None,
            "paye_sans_sub": bool(groupe) and not n and paie > 0, "n_groupe": len(groupe),
            "th_groupe": any(x.get("code") == "th" for x in groupe)}


# ─── la page ─────────────────────────────────────────────────────────────
def _e(s: Any) -> str:
    return _html.escape(str(s if s is not None else ""), quote=True)


def _adresse(cle_: str, s: str, du: str, au: str, tri: str, sens: str, muets: bool = False) -> str:
    from urllib.parse import urlencode
    q: Dict[str, str] = {}
    if cle_:
        q["k"] = cle_
    if s != "tous":
        q["s"] = s
    if du:
        q["du"], q["au"] = du, au
    else:
        q["tout"] = "1"
    if (tri, sens) != TRI_DEFAUT:
        q["tri"], q["sens"] = tri, sens
    if muets:
        q["muets"] = "1"
    return _e(CHEMIN + "?" + urlencode(q))


def _argent(v: Any, signe: bool = False) -> str:
    import infloww_liens as il
    if v is None:
        return "—"
    if signe and v < 0:
        return "−" + il._dollars(-v)
    return il._dollars(v)


def _formulaire(cle_: str, s: str, du: str, au: str, tri: str, sens: str, jour: dt.date,
                muets: bool = False) -> str:
    """La période, sans JavaScript, comme la page perso : un formulaire GET qui
    garde la clé, le serveur et le tri ; les raccourcis en simples liens."""
    import podium_discord as pod
    liens, deja = [], False
    for lib, d, a in sv._raccourcis(jour):
        on = ""
        if (d, a) == (du, au) and not deja:
            on, deja = ' class="on" aria-current="page"', True
        liens.append(f'<a href="{_adresse(cle_, s, d, a, tri, sens, muets)}"{on}>{_e(lib)}</a>')
    caches = "".join(f'<input type="hidden" name="{n}" value="{_e(v)}">'
                     for n, v in (("k", cle_), ("s", s if s != "tous" else ""),
                                  ("tri", tri if (tri, sens) != TRI_DEFAUT else ""),
                                  ("sens", sens if (tri, sens) != TRI_DEFAUT else ""),
                                  ("muets", "1" if muets else "")) if v)
    bornes = f'min="{_e(pod.ALLTIME_DEPUIS)}" max="{_e(jour.isoformat())}"'
    return (f'<form class="periode" method="get">{caches}<span class="lib">Période</span>'
            f'<input type="date" name="du" value="{_e(du)}" {bornes} aria-label="Date de début">'
            '<span class="fl" aria-hidden="true">→</span>'
            f'<input type="date" name="au" value="{_e(au)}" {bornes} aria-label="Date de fin">'
            '<button type="submit">OK</button></form>'
            f'<nav class="raccourcis" aria-label="Périodes">{"".join(liens)}</nav>')


_STYLE_EN_PLUS = """
body{max-width:1320px}
/* ~80 lignes : le QR plus petit, l'adresse à sa gauche, la ligne garde sa hauteur */
.adrb{flex-direction:row-reverse;align-items:center;justify-content:flex-start;gap:8px;--qr:44px}
.onglets{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.onglets a{color:var(--texte);text-decoration:none;background:var(--carte);border:1px solid var(--bord);border-radius:8px;padding:6px 12px;font-size:13px;font-weight:600;white-space:nowrap}
.onglets a.on{background:var(--acc);border-color:var(--acc);color:#1c0a02}
.onglets a span{opacity:.7;font-weight:500}
.tris{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 14px}
.tris .lib{color:var(--faible);font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.05em;margin-right:2px}
.tris a{color:var(--faible);text-decoration:none;border:1px solid var(--bord);border-radius:999px;padding:4px 10px;font-size:12px;white-space:nowrap}
.tris a.on{color:var(--acc);border-color:var(--acc)}
.muets a{color:#fdba74;border-color:#f97316;font-weight:700} .muets .fl{color:var(--faible);font-size:12px}
th a{color:inherit;text-decoration:none}
th a.on{color:var(--acc)}
td.rang{color:var(--faible);font-weight:600;font-size:12px;text-align:right;width:1%}
td.neg{color:#f87171} td.pos{color:#4ade80}
tr.total td{background:rgba(249,115,65,.08);border-bottom:2px solid var(--bord)}
tr.vide td{color:var(--faible);font-weight:400}
.encours{border:1px solid var(--ambre);color:var(--ambre);border-radius:10px;padding:8px 12px;margin:0 0 12px;font-size:13px}
.lienmgr{background:var(--carte);border:1px dashed var(--bord);border-radius:10px;padding:8px 12px;margin:0 0 14px;font-size:12px;color:var(--faible);overflow-wrap:anywhere}
.lienmgr code{color:var(--texte);user-select:all}
"""


def _gabarit(titre: str, corps: str, recharge: bool = False, recharge_s: int = RECHARGE_S,
             marque: str = "TRUST · Twitter · Instagram · Threads") -> str:
    meta = f'<meta http-equiv="refresh" content="{int(recharge_s)}">' if recharge else ""
    return f'''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark">{meta}
<title>{_e(titre)}</title><style>{sv._STYLE}{_STYLE_EN_PLUS}</style></head><body>
<div class="marque">{_e(marque)}</div>
{corps}
</body></html>'''


#: page_html sans `adresses` : elles sont lues à l'affichage.
_A_LIRE: Any = object()


def page_html(lot: Optional[Mapping[str, Any]], encours: Optional[Mapping[str, Any]], *,
              cle_: str, s: str, du: str, au: str, tri: str, sens: str,
              jour: dt.date, lien_mgr: Any = "", en_file: bool = False,
              essai_apres: float = 0.0, echec: str = "", verrou: str = "",
              adresses: Any = _A_LIRE, modifier: bool = False,
              voisine: Optional[Tuple[str, str]] = None, muets: bool = False,
              proprietaire: bool = False) -> str:
    """La page ; un seul script, le QR d'une adresse USDC en grand (stats_va.
    SCRIPT_ADRESSE), le reste marche sans. `adresses` : stats_va.paiements()
    ({« gid:uid » : {adresse, reseau}}, None si illisibles), lues ici, à
    chaque affichage, jamais gardées avec les chiffres : une adresse changée
    par 💳 doit être celle qu'on scanne pour payer. `modifier` : la page est
    ouverte par un compte du dashboard à accès complet, sans clé : chaque
    ligne porte « Modifier » (adresse_usdc) ; jamais avec une clé de manager.
    `lot` : la dernière lecture finie (ou None) ;
    `encours` : celle qui tourne (ou None) ; `en_file` : une relecture attend
    son tour ; `verrou` : le serveur d'un lien « un seul serveur » (tw, ig,
    th) : ni les autres serveurs, ni leurs VA, ni leurs comptes n'y
    paraissent. `lien_mgr` : un lien ou [(libellé, lien)]. `voisine` : (du, au)
    de `lot` quand ce n'est pas la période demandée mais celle d'hier
    (lecture_voisine) : le bandeau le dit. `muets` : seulement les VA « à
    vérifier » (abonnes_muets) ; sans effet pour qui ne voit pas la pastille.
    `proprietaire` : son compte à lui, sans clé. Tant que la pastille ou la
    feuille de paie sont en essai, lui seul les voit.
    Tout est échappé."""
    import infloww_liens as il
    montre = lot or encours or {}
    if adresses is _A_LIRE:
        adresses = sv.paiements()
    gens = list(montre.get("gens") or [])
    if verrou:
        # un lien Twitter ne doit rien dire des VA Instagram ou Threads, pas
        # même leur nombre (onglets, bandeau, pied)
        gens = [p for p in gens if p.get("code") == verrou]
        s = verrou
    lignes_tous = [_ligne(p, (montre.get("lignes") or {}).get(f"{p['gid']}:{p['uid']}"),
                          sv.paiement_de(adresses, p["gid"], p["uid"])) for p in gens]
    lignes = [x for x in lignes_tous if s == "tous" or x["code"] == s]
    regl = abonnes_muets.reglages()
    voit_muets = abonnes_muets.visible(proprietaire, regl)
    muets = muets and voit_muets         # un filtre invisible tairait des VA sans le dire
    compte_muets = ""
    if voit_muets and lignes:
        for x in lignes:
            x["muets_etat"] = abonnes_muets.etat(x["muets"], regl) if x["lu"] else "non_lu"
            if x["muets_etat"] == "aucun" and x["subs"]:
                # des subs à payer, mais aucun connu du relevé (fichier absent, abîmé
                # ou en retard) : « Aucun VA à vérifier » le passait pour bon
                x["muets_etat"] = "non_mesure"
        compte_muets = abonnes_muets.compte(
            lignes, _adresse(cle_, s, du, au, tri, sens, not muets), muets, regl,
            fini=bool(lot))
        if muets:
            lignes = [x for x in lignes if x["muets_etat"] == "verifier"]
    lignes = trier(lignes, tri, sens)
    tot = totaux(lignes)

    onglets = []
    serveurs_vus = ([(verrou, _PAR_CODE[verrou][1])] if verrou
                    else [("tous", "Tous")] + [(c, n) for _g, c, n in SERVEURS])
    for code, nom in serveurs_vus:
        n = sum(1 for x in lignes_tous if code == "tous" or x["code"] == code)
        on = ' class="on" aria-current="page"' if code == s else ""
        onglets.append(f'<a href="{_adresse(cle_, code, du, au, tri, sens, muets)}"{on}>{_e(nom)} <span>{n}</span></a>')
    puces = []
    for lib, t, se in RACCOURCIS_TRI:
        on = ' class="on" aria-current="true"' if (t, se) == (tri, sens) else ""
        puces.append(f'<a href="{_adresse(cle_, s, du, au, t, se, muets)}"{on}>{_e(lib)}</a>')

    def entete(t: str) -> str:
        lib, sens_def = TRIS[t]
        if t == tri:
            nouveau = "asc" if sens == "desc" else "desc"
            fl = " ↓" if sens == "desc" else " ↑"
            return (f'<th class="{"g" if t == "nom" else ""}"><a class="on" href="'
                    f'{_adresse(cle_, s, du, au, t, nouveau, muets)}">{_e(lib)}{fl}</a></th>')
        return (f'<th class="{"g" if t == "nom" else ""}"><a href="{_adresse(cle_, s, du, au, t, sens_def, muets)}">'
                f'{_e(lib)}</a></th>')

    def nb(v: Any) -> str:
        return sv._nb(v)

    def marge_td(v: Any) -> str:
        cls = "" if v is None else (' class="neg"' if v < 0 else ' class="pos"')
        return f"<td{cls}>{_argent(v, signe=True)}</td>"

    def th_td(v: Any, marge: bool, threads: bool) -> str:
        # Threads : Gagné paie tous les clics, les subs ne comptent que les
        # visiteurs trackés : coût / sub trop haut, marge trop basse
        if v is None or not threads:
            return marge_td(v) if marge else f"<td>{_argent(v)}</td>"
        cls = (' class="neg"' if v < 0 else ' class="pos"') if marge else ""
        return (f'<td{cls} title="subs des visiteurs envoyés sans tracking non comptés">'
                f'{_argent(v, signe=marge)}*</td>')

    def gain_td(v: Any, threads: bool) -> str:
        # Threads : Gagné paie tous les clics du lien, mais une partie des
        # visiteurs part sur une page sans tracking : leur revenu n'est compté
        # nulle part, la perte affichée est un maximum (relecture du 07/11)
        if v is None or not threads:
            return marge_td(v)
        cls = ' class="neg"' if v < 0 else ' class="pos"'
        return (f'<td{cls} title="revenu des visiteurs envoyés sans tracking non compté">'
                f'{_argent(v, signe=True)}*</td>')

    # Total : combien de VA de la liste ne peuvent pas encore être payés
    sans_adr = sum(1 for x in lignes if x["adr"] == 0)
    adr_tot = ("<td>—</td>" if adresses is None and lignes
               else f'<td><span class="manque">{sans_adr} à renseigner</span></td>' if sans_adr else "<td></td>")
    def lien_modifier(x: Mapping[str, Any]) -> str:
        if not modifier or not x.get("uid"):
            return ""
        import adresse_usdc
        return adresse_usdc.lien(x["gid"], x["uid"])

    corps_t = []
    det_tot = f"{len(lignes)} VA"
    if lignes and tot["n_groupe"] < len(lignes):
        det_tot += f" · LTV, coût, marge : {tot['n_groupe']} VA"
    if lignes and tot["n_gain"] < len(lignes):
        det_tot += f" · gain / perte : {tot['n_gain']} VA"
    corps_t.append('<tr class="total"><td class="rang"></td><td class="nom"><b>Total</b>'
                   f'<span class="det">{_e(det_tot)}</span></td>'
                   f'<td>{nb(tot["us"])}</td><td>{nb(tot["glob"])}</td><td>{nb(tot["infloww"])}</td>'
                   f'<td class="subs">{nb(tot["subs"])}</td><td></td><td></td>'
                   f'<td>{_argent(tot["ltv"])}</td><td>{_argent(tot["gagne"])}</td>'
                   + ('<td class="neg">payé, 0 sub</td><td class="neg">payé, 0 sub</td>' if tot["paye_sans_sub"]
                      else th_td(tot["cout"], False, tot["th_groupe"]) + th_td(tot["marge"], True, tot["th_groupe"]))
                   + gain_td(tot["gain"], any(x["code"] == "th" and x.get("gain") is not None for x in lignes))
                   + adr_tot + '</tr>')
    for i, x in enumerate(lignes, 1):
        cvr = il._pastille(il._pct(x["cvr"]), il.niveau(x["cvr"], il.SEUIL_CVR))
        ltv = il._pastille(il._dollars(x["ltv"]), il.niveau(x["ltv"], il.SEUIL_PAR_SUB))
        qui = ("@" + _e(x["pseudo"])) if x["pseudo"] else _e(x["nom"])
        det = f'<span class="det">{_e(x["nom"])}</span>' if x["pseudo"] else ""
        cls_tr = "" if x["lu"] else ' class="vide"'
        corps_t.append(f'<tr{cls_tr}><td class="rang">{i}</td>'
                       f'<td class="nom">{qui}{det}</td>'
                       f'<td>{nb(x["us"])}</td><td>{nb(x["glob"])}</td><td>{nb(x["infloww"])}</td>'
                       f'<td class="subs">{nb(x["subs"])}</td><td>{cvr}</td>'
                       + (abonnes_muets.cellule(il._pct(x.get("conversion")), x["muets"], x["muets_etat"])
                          if voit_muets else f'<td>{il._pct(x.get("conversion"))}</td>')
                       + f'<td>{ltv}</td>'
                       f'<td>{_argent(x["gagne"])}</td>'
                       + ('<td class="neg">payé, 0 sub</td><td class="neg">payé, 0 sub</td>'
                          if x.get("paye_sans_sub")
                          else th_td(x["cout"], False, x["code"] == "th") + th_td(x["marge"], True, x["code"] == "th"))
                       + gain_td(x["gain"], x["code"] == "th")
                       + sv.cellule_adresse(x["paiement"], lien_modifier(x)) + '</tr>')
    tableau = ('<div class="boite"><table><thead><tr><th></th>'
               + "".join(entete(t) for t in ("nom", "us", "glob", "infloww", "subs", "cvr",
                                             "conversion", "ltv", "gagne", "cout", "marge", "gain", "adr"))
               + '</tr></thead><tbody>' + "".join(corps_t) + '</tbody></table></div>')

    if verrou and echec.startswith(ARRET):
        # le nombre de VA pas lus du texte compte les trois serveurs ; ceux
        # de ce serveur sont nommés au pied (« Non lus »)
        echec = "Lecture interrompue : MyPuls, Infloww ou GetMySocial ne répond plus"
    bandeau = ""
    # ce que la page montre en attendant la lecture en cours : la période
    # d'hier (dite, ce ne sont pas les bornes demandées), ou la lecture
    # précédente, datée quand elle n'est plus de la dernière heure (une
    # lecture reprise du disque peut dater de la veille)
    montree = "La page montre la lecture précédente"
    if lot and voisine:
        montree = (f"En attendant, la page montre les chiffres du {sv._jj_mm(voisine[0])} "
                   f"au {sv._jj_mm(voisine[1])}")
    elif lot and lot.get("fin") and time.time() - float(lot["fin"]) > AGE_DIT_S:
        q, auj = sv._paris(lot["fin"]), sv._paris(time.time())
        if q and auj:
            montree = ("La page montre la lecture de " + q.strftime("%H:%M") if q.date() == auj.date()
                       else "La page montre la lecture du " + q.strftime("%d/%m à %H:%M"))
    if encours:
        a_lui = {f"{p['gid']}:{p['uid']}" for p in (encours.get("gens") or [])
                 if not verrou or p.get("code") == verrou}
        # list(...) : les fils de lecture écrivent dans ces dictionnaires
        lignes_e = list((encours.get("lignes") or {}).items())
        # une ligne « subs d'abord » (sans_clics) n'est pas encore lue en entier
        fait_n = (sum(1 for k_, v in lignes_e if k_ in a_lui and not (v or {}).get("sans_clics"))
                  + sum(1 for k_ in list(encours.get("pannes") or {}) if k_ in a_lui))
        subs_la = not lot and any(k_ in a_lui and (v or {}).get("sans_clics") for k_, v in lignes_e)
        total_n = len(a_lui)
        bandeau = ('<div class="encours">'
                   + (f"Subs et montants affichés, clics en cours : {fait_n} / {total_n} VA. " if subs_la
                      else f"Lecture en cours : {fait_n} / {total_n} VA. ")
                   + (f"{_e(montree)} et se met à jour seule." if lot else "La page se complète seule.")
                   + '</div>')
    elif essai_apres > time.time():
        h = sv._paris(essai_apres)
        bandeau = (f'<div class="encours">{_e(echec)}. '
                   + (f"{_e(montree)}. " if voisine and lot else
                      "La page montre la dernière lecture complète. " if lot and not lot.get("incomplet") else "")
                   + f'Nouvel essai à {_e(h.strftime("%H:%M") if h else "?")}, la page se recharge seule.</div>')
    elif en_file and lot:
        bandeau = ('<div class="encours">Mise à jour en attente (une autre période est en lecture). '
                   f'{_e(montree)} et se met à jour seule.</div>')
    elif not montre:
        bandeau = '<div class="encours">Lecture en attente. La page se complète seule.</div>'

    # Propriétaire, 08/11/2026, devant le pied de la page : « remove ça » puis
    # « le truc qui dit 12 VA ancien » : plus de sources, de légende, de note
    # Emy / Seren ni d'heure de lecture. Restent les pannes (VA non lus,
    # source illisible), qui ne paraissent que quand quelque chose manque :
    # sans elles, un « — » ne dirait pas pourquoi.
    marques: List[str] = []
    if adresses is None and gens:
        # sans cette ligne, un « — » dans la colonne ne dirait pas pourquoi
        marques.append("Adresses USDC illisibles (data/suivi_va.json)")
    pannes = dict(montre.get("pannes") or {})
    if verrou:
        a_lui = {f"{p['gid']}:{p['uid']}" for p in gens}
        pannes = {k_: v for k_, v in pannes.items() if k_ in a_lui}
    if pannes:
        noms = {f"{p['gid']}:{p['uid']}": f"{p['plateforme']} VA {p.get('numero') or '?'}" for p in gens}
        marques.append("Non lus : " + " · ".join(f"{noms.get(k, k)} ({v})" for k, v in sorted(pannes.items())))
    autres = [n.upper() for _g, c, n in SERVEURS if verrou and c != verrou]
    marques += [m for m in (montre.get("remarques") or [])
                if not any(f"TRUST {a}" in str(m) for a in autres)
                and not (verrou and str(m).startswith(ARRET))]
    pied = "".join(f'<p class="pied">{_e(m)}</p>' for m in marques)
    if isinstance(lien_mgr, (list, tuple)):
        lienmgr = ('<div class="lienmgr">Liens à donner aux managers (sans compte) :'
                   + "".join(f'<br>{_e(lib)} : <code>{_e(u)}</code>' for lib, u in lien_mgr) + '</div>'
                   if lien_mgr else "")
    else:
        lienmgr = (f'<div class="lienmgr">Lien à donner aux managers (sans compte) : <code>{_e(lien_mgr)}</code></div>'
                   if lien_mgr else "")
    import paie_va_trust                 # ici : ce module-là importe stats_trust
    voit_paie = modifier and paie_va_trust.visible(proprietaire)
    titre = f"VA TRUST {_PAR_CODE[verrou][1].upper()} · clics et subs" if verrou else "VA TRUST · clics et subs"
    corps = (f'<h1>📊 {_e(titre)}</h1>'
             f'<p class="sous"><b>{_e(sv._titre_periode(du, au, jour))}</b></p>'
             # la feuille de paie (paie_va_trust) : comme « Modifier », jamais avec une clé
             + ('<nav class="raccourcis"><a href="/trust/liens/paie">💸 Paie des VA</a></nav>' if voit_paie else "")
             + lienmgr + _formulaire(cle_, s, du, au, tri, sens, jour, muets)
             + f'<nav class="onglets" aria-label="Serveurs">{"".join(onglets)}</nav>'
             + f'<nav class="tris" aria-label="Tri"><span class="lib">Trier</span>{"".join(puces)}</nav>'
             + compte_muets + bandeau + tableau + pied + sv.SCRIPT_ADRESSE)
    attente = int(essai_apres - time.time()) + 1 if essai_apres > time.time() and not encours else 0
    return _gabarit(titre, corps,
                    recharge=bool(encours) or en_file or not montre or attente > 0,
                    recharge_s=min(ESSAI_S, max(RECHARGE_S, attente)) if attente > 0 else RECHARGE_S,
                    marque=_marque(verrou))


def _marque(verrou: str = "") -> str:
    return f"TRUST · {_PAR_CODE[verrou][1]}" if verrou else "TRUST · Twitter · Instagram · Threads"


def page(args: Any, cle_: str = "", lien_mgr: Any = "", verrou: str = "",
         modifier: bool = False, proprietaire: bool = False) -> Tuple[int, str]:
    """(code HTTP, HTML) de la page pour `args` (s, du, au, tout, tri, sens).
    `verrou` (tw, ig, th) : la clé n'ouvre que ce serveur, `s` est ignoré.
    Lance la lecture en fond si besoin et rend tout de suite ce qui est lu.
    Ne lève jamais : une panne s'affiche sur la page."""
    import podium_discord as pod
    args = args or {}
    if verrou not in _PAR_CODE:
        verrou = ""
    try:
        jour = pod._aujourdhui()
        s = verrou or str(args.get("s") or "tous").lower()
        if s not in _PAR_CODE:
            s = "tous"
        tri = str(args.get("tri") or TRI_DEFAUT[0]).lower()
        if tri not in TRIS:
            tri = TRI_DEFAUT[0]
        sens = str(args.get("sens") or "").lower()
        if sens not in ("asc", "desc"):
            sens = TRI_DEFAUT[1] if tri == TRI_DEFAUT[0] else TRIS[tri][1]
        du, au = sv.periode(args)
        # avant le compte : une période reprise du disque est déjà « en mémoire »
        _charger_lots()
        try:
            _compter_periode(du, au, jour)
        except TropDePeriodes:
            return 429, _gabarit("VA TRUST", '<h1>📊 VA TRUST</h1><p class="sous">Beaucoup de périodes '
                                 'demandées à la main aujourd\'hui. Les raccourcis (quinzaines, 7 et 30 '
                                 'jours…) marchent toujours.</p>'
                                 + _formulaire(cle_, s, "", "", tri, sens, jour), marque=_marque(verrou))
        demander(du, au)
        with _VERROU:
            e = dict(_LOTS.get((du, au)) or {})
            en_file = (du, au) in _FILE
        fait, voisine = e.get("fait"), None
        if fait is None:
            # jamais lue : la même période telle qu'elle était hier, en attendant
            v = lecture_voisine(du, au, jour)
            # ... seulement si une lecture est lancée, en file ou reportée : le
            # bandeau dit alors quelle période est montrée, et la page se
            # recharge. Sinon rien : jamais les chiffres d'hier sans le dire.
            if v and (e.get("encours") or en_file or float(e.get("essai_apres") or 0) > time.time()):
                voisine, fait = (v[0], v[1]), v[2]
        return 200, page_html(fait, e.get("encours"), cle_=cle_, s=s, du=du, au=au,
                              tri=tri, sens=sens, jour=jour, lien_mgr=lien_mgr, en_file=en_file,
                              essai_apres=float(e.get("essai_apres") or 0), echec=str(e.get("echec") or ""),
                              verrou=verrou, modifier=modifier, voisine=voisine, proprietaire=proprietaire,
                              muets=str(args.get("muets") or "") == "1")
    except Exception as e:                                   # noqa: BLE001
        return 200, _gabarit("VA TRUST", f'<h1>📊 VA TRUST</h1><div class="err"><b>Lecture impossible.</b>'
                             f'<br>{_e(type(e).__name__)} : {_e(str(e)[:200])}</div>', marque=_marque(verrou))
