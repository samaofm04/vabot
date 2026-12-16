"""paie_equipe_web.py — Paie par équipe, par quinzaine, à date et heure fixes.

Ce que fait la page (Finances > Paie équipes) :

- TOUS les membres sont lus dans MyPuls (/users : pseudo + e-mail) et leurs
  ventes rattachées par user_id (/team/money) : personne n'a rien à recopier ;
- la personne qui gère la paye choisit une quinzaine OU une période libre à
  la minute près, et lit pour chaque membre : le net produit, sa conversion
  en dollars au cours du jour, le % appliqué et le montant à verser — avec
  le calcul écrit en entier pour pouvoir le vérifier ;
- les équipes sont un simple rangement : un manager y place ses membres en
  les cherchant par pseudo ou e-mail ;
- les quinzaines se ferment à une DATE et une HEURE fixes (par défaut le 15 à
  23:59 et le dernier jour du mois à 23:59), réglables ; une quinzaine donnée
  peut être décalée à la main (« petites différences ») ;
- à la clôture, la paye sort toute seule : un fil d'arrière-plan relève les
  ventes et FIGE le résultat (même chiffre demain qu'aujourd'hui), le bouton
  « Recalculer » le relit si MyPuls a rattaché des ventes en retard.

RÈGLES D'ARGENT reprises de l'existant (voir mypuls.py / ventes_export.py) :
- MyPuls rend deux montants : `amount` (brut) et `net`, identiques sur MyM,
  différents de 20 % sur OnlyFans (la commission de la plateforme). La paie
  des chatteurs se fait sur le NET depuis la décision du propriétaire du
  18/11/2026 (voir mypuls.part_usd_payee) : c'est la base par défaut ici.
  Le brut reste disponible en réglage, explicitement ;
- OnlyFans et MyM sont dans la MÊME API : la plateforme d'une vente est celle
  de sa créatrice (/creators), à défaut sa devise (USD = OnlyFans) ;
- EUR converti en USD, USD pris tel quel ;
- les ventes « Indéterminé (Créatrice) » n'appartiennent à personne : jamais
  payées ;
- une vente dont la date est illisible n'est PAS payée : elle est comptée à
  part et signalée.

Données : data/paie_equipes.json (équipes, réglages, paiements) et
data/paie_equipes_figees.json (relevés figés des quinzaines closes).
Toutes les écritures passent par safe_json (atomiques, avec .prev).
"""
from __future__ import annotations

import calendar
import datetime as _dt
import json
import re
import threading
import time
import uuid
from pathlib import Path

import safe_json

DATA_DIR = Path("data")
PAIE_FILE = DATA_DIR / "paie_equipes.json"
FIGE_FILE = DATA_DIR / "paie_equipes_figees.json"
BOT_DIR = Path(__file__).parent.resolve()
_LOCK = threading.RLock()

#: Clôtures par défaut : le 15 à 23:59, le dernier jour du mois à 23:59.
DEFAULT_CUTOFFS = [{"day": 15, "time": "23:59"}, {"day": "last", "time": "23:59"}]
#: Le % proposé en liste va de 1 à PCT_LISTE_MAX ; au-delà, champ libre.
PCT_LISTE_MAX = 20
#: Plafond absolu d'un % saisi à la main (garde-fou contre une faute de frappe).
PCT_MAX = 100.0
#: Délai entre la clôture et le relevé automatique : laisse à MyPuls le temps
#: d'enregistrer les dernières ventes de la quinzaine.
DELAI_RELEVE_MIN = 15
#: Cache des quinzaines OUVERTES (les closes sont figées sur disque).
TTL_OUVERTE = 300
# Une quinzaine close n'est PAS définitive chez MyPuls. Le 16/12/2026, entre
# 15 h 51 et 16 h 09, le chatteur de plusieurs ventes de la quinzaine du 1er au
# 15 a changé (un manager corrige les rattachements avant la paie) : le relevé
# figé donnait 378 € à un chatteur qui en avait 907, et la page Revenus, qui
# relit à chaque fois, avait raison contre celle-ci. On relit donc une
# quinzaine close toutes les dix minutes pendant 45 jours ; le relevé sur
# disque ne sert plus que de repli si MyPuls ne répond pas, et de point de
# comparaison pour DIRE ce qui a bougé.
TTL_CLOSE = 600
RELECTURE_JOURS = 45
_RELU = {}
BASES = {"after_fees": "Net : OnlyFans après les 20 % de frais, MyM tel quel (règle de la page Revenus)",
         "amount": "Brut : OnlyFans avant les 20 % de frais"}
#: La base quand rien n'est réglé. Le NET : décision du propriétaire du
#: 18/11/2026 pour la paie des chatteurs. Avec le brut, cette page aurait
#: versé 25 % de plus que la page Revenus sur chaque vente OnlyFans.
BASE_DEFAUT = "after_fees"
PLATS = {"of": "OnlyFans", "mym": "MyM"}


def _base(d: dict) -> str:
    b = (d.get("settings") or {}).get("base")
    return b if b in BASES else BASE_DEFAUT


# ─────────────────────────────── stockage ────────────────────────────────

def _vide() -> dict:
    return {"settings": {}, "teams": {}, "members": {}, "paid": {}, "period_ends": {},
            "rates": {}, "legacy": []}


def _load() -> dict:
    try:
        d = safe_json.load_or_prev(PAIE_FILE)
    except FileNotFoundError:
        if PAIE_FILE.exists():
            # Présent mais illisible, et pas de .prev : ne JAMAIS repartir à
            # vide en silence — la première sauvegarde effacerait les équipes.
            raise RuntimeError(f"{PAIE_FILE.name} illisible et sans copie .prev")
        d = _vide()
    if not isinstance(d, dict):
        raise RuntimeError(f"{PAIE_FILE.name} n'est pas un objet JSON")
    for k, v in _vide().items():
        if not isinstance(d.get(k), type(v)):
            d[k] = v
    return d


def _save(d: dict):
    safe_json.write_text(PAIE_FILE, json.dumps(d, ensure_ascii=False, indent=1))


def _load_figees() -> dict:
    try:
        d = safe_json.load_or_prev(FIGE_FILE)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        if FIGE_FILE.exists():
            raise RuntimeError(f"{FIGE_FILE.name} illisible et sans copie .prev")
        return {}


def _save_figees(d: dict):
    safe_json.write_text(FIGE_FILE, json.dumps(d, ensure_ascii=False, indent=1))


def _cle(nom: str) -> str:
    """Clé de rapprochement d'un nom : casse et espaces ignorés."""
    return re.sub(r"\s+", " ", str(nom or "").strip()).lower()


# ─────────────────────────────── horloge ─────────────────────────────────

def _maintenant() -> _dt.datetime:
    """Heure de Paris, sans fuseau (les dates MyPuls arrivent sans fuseau)."""
    try:
        from zoneinfo import ZoneInfo
        return _dt.datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None, microsecond=0)
    except Exception:
        return _dt.datetime.now().replace(microsecond=0)


def _hhmm(t) -> tuple:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(t or ""))
    if not m:
        return 23, 59
    h, mi = int(m.group(1)), int(m.group(2))
    return (h, mi) if 0 <= h <= 23 and 0 <= mi <= 59 else (23, 59)


def cutoffs(settings: dict) -> list:
    """Clôtures valides, triées dans le mois. Toujours au moins une."""
    out = []
    for c in (settings or {}).get("cutoffs") or []:
        if not isinstance(c, dict):
            continue
        day = c.get("day")
        if day != "last":
            try:
                day = int(day)
            except (TypeError, ValueError):
                continue
            if not 1 <= day <= 31:
                continue
        h, mi = _hhmm(c.get("time"))
        out.append({"day": day, "time": "%02d:%02d" % (h, mi)})
    if not out:
        out = [dict(c) for c in DEFAULT_CUTOFFS]
    out.sort(key=lambda c: (32 if c["day"] == "last" else c["day"], c["time"]))
    # Deux clôtures le même jour à la même heure feraient une quinzaine vide.
    uniq, vus = [], set()
    for c in out:
        k = (c["day"], c["time"])
        if k not in vus:
            vus.add(k)
            uniq.append(c)
    return uniq


def _fin_defaut(annee: int, mois: int, cut: dict) -> _dt.datetime:
    dernier = calendar.monthrange(annee, mois)[1]
    jour = dernier if cut["day"] == "last" else min(int(cut["day"]), dernier)
    h, mi = _hhmm(cut["time"])
    # La minute de clôture est INCLUSE : 23:59 couvre jusqu'à 23:59:59.
    return _dt.datetime(annee, mois, jour, h, mi, 59)


_RE_PERIODE = re.compile(r"^(\d{4})-(\d{2})-P(\d{1,2})$")


def _parse_periode(cle: str):
    m = _RE_PERIODE.match(str(cle or ""))
    if not m:
        return None
    a, mo, n = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (2000 <= a <= 2100 and 1 <= mo <= 12 and n >= 1):
        return None
    return a, mo, n


def _precedente(cle: str, nb: int) -> str:
    a, mo, n = _parse_periode(cle)
    if n > 1:
        return "%04d-%02d-P%d" % (a, mo, n - 1)
    a, mo = (a - 1, 12) if mo == 1 else (a, mo - 1)
    return "%04d-%02d-P%d" % (a, mo, nb)


def _suivante(cle: str, nb: int) -> str:
    a, mo, n = _parse_periode(cle)
    if n < nb:
        return "%04d-%02d-P%d" % (a, mo, n + 1)
    a, mo = (a + 1, 1) if mo == 12 else (a, mo + 1)
    return "%04d-%02d-P1" % (a, mo)


def fin_periode(d: dict, cle: str) -> _dt.datetime:
    """Fin d'une quinzaine : décalage manuel s'il existe, sinon la clôture réglée."""
    cuts = cutoffs(d["settings"])
    a, mo, n = _parse_periode(cle)
    man = (d.get("period_ends") or {}).get(cle)
    if man:
        try:
            return _dt.datetime.strptime(man, "%Y-%m-%dT%H:%M").replace(second=59)
        except ValueError:
            pass
    return _fin_defaut(a, mo, cuts[min(n, len(cuts)) - 1])


def bornes(d: dict, cle: str) -> tuple:
    """(début, fin) inclusifs. Le début = une seconde après la fin de la
    quinzaine précédente : un décalage manuel de l'une décale l'autre, et
    aucune vente ne tombe entre deux quinzaines ni dans les deux."""
    nb = len(cutoffs(d["settings"]))
    fin = fin_periode(d, cle)
    debut = fin_periode(d, _precedente(cle, nb)) + _dt.timedelta(seconds=1)
    return debut, fin


def periode_de(d: dict, instant: _dt.datetime) -> str:
    """La quinzaine qui contient cet instant."""
    nb = len(cutoffs(d["settings"]))
    cle = "%04d-%02d-P1" % (instant.year, instant.month)
    # Recule d'un cran de sécurité (décalages manuels), puis avance.
    cle = _precedente(_precedente(cle, nb), nb)
    for _ in range(nb * 4):
        if fin_periode(d, cle) >= instant:
            return cle
        cle = _suivante(cle, nb)
    return cle


MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def _fr(dt: _dt.datetime) -> str:
    return "%d %s %s à %s" % (dt.day, MOIS[dt.month], dt.year, dt.strftime("%H:%M"))


def libelle_periode(d: dict, cle: str) -> str:
    debut, fin = bornes(d, cle)
    return "Du %d %s %s au %d %s %s" % (debut.day, MOIS[debut.month],
                                          debut.strftime("%H:%M"), fin.day,
                                          MOIS[fin.month], fin.strftime("%H:%M"))


def liste_periodes(d: dict, nb_passees: int = 8) -> list:
    now = _maintenant()
    nb = len(cutoffs(d["settings"]))
    cur = periode_de(d, now)
    cles = [cur]
    c = cur
    for _ in range(nb_passees):
        c = _precedente(c, nb)
        cles.append(c)
    cles.insert(0, _suivante(cur, nb))
    out = []
    for k in cles:
        debut, fin = bornes(d, k)
        out.append({"key": k, "label": libelle_periode(d, k),
                    "start": debut.strftime("%Y-%m-%dT%H:%M:%S"),
                    "end": fin.strftime("%Y-%m-%dT%H:%M:%S"),
                    "closed": fin < now, "current": k == cur,
                    "future": debut > now,
                    "shifted": k in (d.get("period_ends") or {})})
    return out


# ───────────────────────── membres (annuaire MyPuls) ─────────────────────
#
# CE QUE L'API DONNE VRAIMENT (lu sur /api/doc.json et sur des ventes réelles
# le 16/12/2026) :
#   /users       -> user_id, email, is_owner, last_activity_at,
#                   creators[].pseudo  (le pseudo de la personne, par créatrice)
#   /team/money  -> attributed_user_id + attributed_user = SON E-MAIL
#
# La première version rapprochait les ventes d'un NOM tapé à la main. Or la
# vente porte l'e-mail et l'équipe se connaît par son pseudo : rien ne pouvait
# correspondre, tous les membres sortaient « introuvables ». Désormais tout se
# rattache par user_id, et personne n'a plus rien à recopier : les membres
# viennent de /users, leurs ventes de /team/money.

ANNUAIRE_CACHE = DATA_DIR / "paie_equipes_annuaire_cache.json"
TTL_ANNUAIRE = 600
_ANNUAIRE = {"ts": 0.0, "membres": None}


def _lire_annuaire(membres_api) -> dict:
    """Réponse de /users -> {uid: {uid, email, pseudo, pseudos, is_owner}}. Pur."""
    from collections import Counter
    out = {}
    for m in membres_api or []:
        if not isinstance(m, dict) or m.get("user_id") is None:
            continue
        uid = str(m.get("user_id"))
        pseudos = [str((c or {}).get("pseudo") or "").strip()
                   for c in (m.get("creators") or []) if isinstance(c, dict)]
        pseudos = [p for p in pseudos if p]
        # Le pseudo le plus fréquent d'abord ; les autres restent cherchables.
        ordre = [p for p, _n in Counter(pseudos).most_common()]
        out[uid] = {"uid": uid, "email": str(m.get("email") or "").strip(),
                    "pseudo": ordre[0] if ordre else "", "pseudos": ordre,
                    "is_owner": bool(m.get("is_owner")),
                    # Ses créatrices : c'est ce qui dit s'il travaille sur
                    # OnlyFans, sur MyM, ou sur les deux.
                    "creators": sorted({str(c.get("creator_id")) for c in (m.get("creators") or [])
                                        if isinstance(c, dict) and c.get("creator_id") is not None}),
                    "last": str(m.get("last_activity_at") or "")}
    return out


def annuaire(force: bool = False) -> dict:
    """{ok, membres:{uid:…}, error?}. Cache 10 min, dernier bon relevé gardé
    sur disque : une panne de /users ne doit pas effacer les pseudos."""
    if _ANNUAIRE["membres"] is not None and not force and time.time() - _ANNUAIRE["ts"] < TTL_ANNUAIRE:
        return {"ok": True, "membres": _ANNUAIRE["membres"]}
    erreur = None
    try:
        import mypuls
        r = mypuls.api_users()
        if r.get("ok"):
            membres = _lire_annuaire(r.get("membres"))
            if membres:
                _ANNUAIRE.update(ts=time.time(), membres=membres)
                try:
                    safe_json.write_text(ANNUAIRE_CACHE, json.dumps(membres, ensure_ascii=False))
                except Exception:
                    pass
                return {"ok": True, "membres": membres}
            erreur = "MyPuls ne renvoie aucun membre sur /users"
        else:
            erreur = str(r.get("error") or "/users indisponible")
    except Exception as e:
        erreur = str(e)
    ancien = _ANNUAIRE["membres"]
    if ancien is None:
        try:
            ancien = json.loads(ANNUAIRE_CACHE.read_text(encoding="utf-8"))
        except Exception:
            ancien = None
    return {"ok": False, "membres": ancien or {}, "error": erreur, "stale": bool(ancien)}


# ───────────────────────────── ventes MyPuls ─────────────────────────────

def _vers_paris(d: _dt.datetime) -> _dt.datetime:
    try:
        from zoneinfo import ZoneInfo
        return d.astimezone(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    except Exception:
        # Pas de base de fuseaux (Windows sans tzdata) : MyPuls écrit déjà ses
        # dates avec le décalage de Paris, on garde l'heure telle qu'écrite.
        return d.replace(tzinfo=None)


def _quand(brut: str):
    """Date d'une vente, en heure de Paris sans fuseau. Les ventes de l'API
    arrivent en « 2026-12-16T11:14:11+01:00 »."""
    t = str(brut or "").strip()
    if not t:
        return None
    try:
        d = _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
        if d.tzinfo is not None:
            d = _vers_paris(d)
        return d.replace(microsecond=0)
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return _dt.datetime.strptime(t, fmt)
        except ValueError:
            pass
    return None


def plateformes() -> dict:
    """{creator_id: "of" | "mym"} d'après /creators, qui donne la plateforme
    EXPLICITEMENT. Vide si l'API ne répond pas : on retombe alors sur la
    devise de chaque vente (USD = OnlyFans, EUR = MyM)."""
    try:
        import mypuls
        out = {}
        for c in mypuls.api_creators_cached() or []:
            pf = str(c.get("platform") or "").lower()
            if c.get("id") is None:
                continue
            if "onlyfans" in pf or pf == "of":
                out[str(c.get("id"))] = "of"
            elif "mym" in pf:
                out[str(c.get("id"))] = "mym"
        return out
    except Exception:
        return {}


def _bloc() -> dict:
    return {"n": 0, "eur": 0.0, "usd": 0.0, "eur_af": 0.0, "usd_af": 0.0}


def agreger_ventes(ventes, debut: _dt.datetime, fin: _dt.datetime, plats: dict = None) -> dict:
    """Ventes brutes de l'API -> totaux par MEMBRE (user_id), sur [début, fin],
    avec pour chacun sa part OnlyFans (`of`) et sa part MyM (`mym`).

    `plats` : {creator_id: "of"|"mym"} (voir plateformes()). Une vente dont la
    créatrice n'y est pas est classée par sa devise, et COMPTÉE (`plat_devinee`).

    Pur (aucun réseau) : c'est la partie qui porte de l'argent, testée seule.
    """
    from ventes_export import est_non_attribue
    plats = plats or {}
    par = {}
    illisibles = {"n": 0, "eur": 0.0, "usd": 0.0}
    non_attr = {"n": 0, "eur": 0.0, "usd": 0.0,
                "of": {"n": 0, "eur": 0.0, "usd": 0.0}, "mym": {"n": 0, "eur": 0.0, "usd": 0.0}}
    n_ok = 0
    n_plat = {"of": 0, "mym": 0}
    devinees = 0
    # Le détail, par plateforme : par créatrice et par type de vente, combien
    # il y en a en tout et combien MyPuls n'attribue à personne. Le 16/12/2026,
    # 370 ventes OnlyFans sur 543 étaient sans membre : un seul total ne dit
    # ni où, ni sur quoi.
    detail = {k: {"creatrices": {}, "types": {}, "methodes": {}} for k in PLATS}

    def _cpt():
        return {"n": 0, "eur": 0.0, "usd": 0.0, "na_n": 0, "na_eur": 0.0, "na_usd": 0.0}
    for v in ventes or []:
        mail = str(v.get("attributed_user") or v.get("chatter") or "").strip()
        uid = v.get("attributed_user_id")
        dev = str(v.get("currency") or "").upper()
        cur = "USD" if ("USD" in dev or "$" in dev) else "EUR"
        try:
            montant = float(v.get("amount") or 0)
        except (TypeError, ValueError):
            montant = 0.0
        try:
            apres = float(v.get("net") if v.get("net") is not None else v.get("net_apres_frais") or 0)
        except (TypeError, ValueError):
            apres = 0.0
        quand = _quand(v.get("date"))
        if quand is None:
            illisibles["n"] += 1
            illisibles["eur" if cur == "EUR" else "usd"] += montant
            continue
        if quand < debut or quand > fin:
            continue
        n_ok += 1
        pf = plats.get(str(v.get("creator_id")))
        if pf not in PLATS:
            pf = "of" if cur == "USD" else "mym"
            devinees += 1
        n_plat[pf] += 1
        dk = "eur" if cur == "EUR" else "usd"
        orphelin = uid is None and ((not mail) or est_non_attribue(mail))
        genre = str(v.get("kind") or "").strip().lower() or "autre"
        sous = str(v.get("type") or "").strip().lower()
        typ = genre if (not sous or sous == genre) else "%s|%s" % (genre, sous)
        cid = str(v.get("creator_id")) if v.get("creator_id") is not None else "?"
        dp = detail[pf]
        cr = dp["creatrices"].get(cid)
        if cr is None:
            cr = dp["creatrices"][cid] = dict(_cpt(), name=str(v.get("creator") or "").strip(),
                                              na_msg=0, na_types={})
        for b in (cr, dp["types"].setdefault(typ, _cpt())):
            b["n"] += 1
            b[dk] += montant
            if orphelin:
                b["na_n"] += 1
                b["na_" + dk] += montant
        if orphelin:
            t = cr["na_types"].setdefault(typ, {"n": 0, "eur": 0.0, "usd": 0.0})
            t["n"] += 1
            t[dk] += montant
            if v.get("message_id"):
                cr["na_msg"] += 1       # la vente vient d'un message : quelqu'un, ou quelque chose, l'a envoyé
        else:
            meth = str(v.get("attribution_method") or "").strip().lower() or "?"
            if v.get("is_forced"):
                meth += " (forcée à la main)"
            dp["methodes"][meth] = dp["methodes"].get(meth, 0) + 1
        if orphelin:
            non_attr["n"] += 1
            non_attr[dk] += montant
            non_attr[pf]["n"] += 1
            non_attr[pf][dk] += montant
            continue
        # user_id d'abord ; une vente sans identifiant mais avec un e-mail
        # reste rattachée à cet e-mail plutôt que de disparaître.
        cle = str(uid) if uid is not None else "mail:" + mail.lower()
        c = par.get(cle)
        if c is None:
            c = par[cle] = dict(_bloc(), name=mail, of=_bloc(), mym=_bloc())
        if mail and not c["name"]:
            c["name"] = mail
        for b in (c, c[pf]):
            b["n"] += 1
            b[dk] += montant
            b[dk + "_af"] += apres
    for c in par.values():
        for b in (c, c["of"], c["mym"]):
            for k in ("eur", "usd", "eur_af", "usd_af"):
                b[k] = round(b[k], 2)
    for blk in (illisibles, non_attr, non_attr["of"], non_attr["mym"]):
        blk["eur"] = round(blk["eur"], 2)
        blk["usd"] = round(blk["usd"], 2)
    for dp in detail.values():
        blocs = list(dp["types"].values())
        for cr in dp["creatrices"].values():
            blocs.append(cr)
            blocs.extend(cr["na_types"].values())
        for b in blocs:
            for k in ("eur", "usd", "na_eur", "na_usd"):
                if k in b:
                    b[k] = round(b[k], 2)
    return {"chatters": par, "illisibles": illisibles, "non_attribue": non_attr,
            "n_ventes": n_ok, "n_plat": n_plat, "plat_devinee": devinees, "detail": detail}


# ───────────────────────── chatteurs Infloww ─────────────────────────────
# Certains comptes OnlyFans sont chattés dans Infloww, pas dans MyPuls. MyPuls
# en voit les ventes mais aucun expéditeur : le 16/12/2026, Lia comptait
# 47 635 messages en quinze jours, aucun envoyé par un membre MyPuls, et ses
# 360 ventes n'étaient donc à personne. Le propriétaire a confirmé (« Oui,
# Infloww ») : pour ces comptes-là, le chatteur d'une vente se lit dans Infloww.
#
# UN COMPTE NE VIENT JAMAIS DES DEUX SOURCES. On ne lit Infloww que pour un
# compte que MyPuls voit ET dont il n'attribue AUCUNE vente sur la période ;
# dès qu'il en attribue une, MyPuls garde la main — sinon la même vente
# pourrait être payée à deux personnes.

# Le pseudo sous lequel Infloww connaît un compte, quand ce n'est pas celui de
# revenus_segments. Lia y est notée « liasxcret », qu'Infloww ne rend pas (ni
# connecté ni supprimé) ; il rend « aileney », avec le 16/12/2026 exactement
# les ventes que MyPuls donne à Lia du 1er au 15/12 : 360 ventes, 9 161,67 $
# des deux côtés. Ce n'est pas une supposition, et la page continue de comparer
# les deux totaux à chaque affichage : un mauvais pseudo se verrait aussitôt.
PSEUDOS_INFLOWW = {"3992": "aileney"}


def comptes_infloww() -> dict:
    """{id MyPuls: {nom, pseudo OnlyFans}} — la table de revenus_segments, la
    seule qui relie un compte MyPuls à son pseudo chez Infloww."""
    try:
        from revenus_segments import COMPTES_OF
        return {str(cid): {"nom": nom, "pseudo": PSEUDOS_INFLOWW.get(str(cid), ps)}
                for cid, (nom, ps) in COMPTES_OF.items()}
    except Exception:
        return {}


def noms_infloww() -> dict:
    """{id d'employé Infloww: {nom, statut}}. Vide si Infloww ne répond pas :
    un nom manquant ne doit jamais empêcher de régler un % ou une équipe."""
    try:
        import infloww
        if not infloww.configure():
            return {}
        return {str(e.get("id")): e for e in (infloww.employes().get("liste") or []) if e.get("id")}
    except Exception:
        return {}


def agreger_infloww(lignes, debut: _dt.datetime, fin: _dt.datetime) -> dict:
    """Lignes de infloww.ventes_attribuees -> totaux par employé sur [début, fin]
    (heure de Paris). Montants Infloww en centimes. Pur.

    Une vente sans employé n'est à personne ; remboursées (`undo`,
    `pending_return`) et autres devises sont comptées à part, jamais payées.
    """
    try:
        import infloww
        exclus, devise = tuple(infloww.STATUTS_EXCLUS), infloww.DEVISE
    except Exception:
        exclus, devise = ("undo", "pending_return"), "USD"
    par = {}
    out = {"n": 0, "usd": 0.0, "sans_n": 0, "sans_usd": 0.0, "exclues": 0, "autres": 0, "illisibles": 0,
           "types": {}}
    for v in lignes or []:
        try:
            ms = int(float(v.get("t") or 0))
        except (TypeError, ValueError):
            ms = 0
        quand = _quand(_dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).isoformat()) if ms else None
        if quand is None:
            out["illisibles"] += 1
            continue
        if quand < debut or quand > fin:
            continue
        if (v.get("devise") or devise) != devise:
            out["autres"] += 1
            continue
        if v.get("statut") in exclus:
            out["exclues"] += 1
            continue
        brut_tx = float(v.get("brut") or 0)
        attr = float(v.get("attribue") if v.get("attribue") is not None else brut_tx)
        # Le net d'Infloww porte sur la vente entière : si seule une part est
        # créditée au chatteur, son net suit la même proportion.
        net = float(v.get("net") or 0) * (attr / brut_tx if brut_tx else 0.0)
        brut, net = attr / 100.0, net / 100.0
        out["n"] += 1
        out["usd"] += brut
        eid = str(v.get("employe") or "")
        # Par type, tel qu'Infloww le nomme : MyPuls ne compte que médias
        # payants et pourboires, Infloww peut créditer autre chose — la page
        # le montre au lieu de le laisser deviner.
        ty = out["types"].setdefault(str(v.get("type") or "?"), {"n": 0, "usd": 0.0, "sans_n": 0})
        ty["n"] += 1
        ty["usd"] = round(ty["usd"] + brut, 2)
        if not eid:
            ty["sans_n"] += 1
            out["sans_n"] += 1
            out["sans_usd"] += brut
            continue
        b = par.setdefault(eid, {"n": 0, "usd": 0.0, "usd_af": 0.0})
        b["n"] += 1
        b["usd"] += brut
        b["usd_af"] += net
    for b in par.values():
        b["usd"], b["usd_af"] = round(b["usd"], 2), round(b["usd_af"], 2)
    out["usd"], out["sans_usd"] = round(out["usd"], 2), round(out["sans_usd"], 2)
    out["par"] = par
    return out


def relever_infloww(debut: _dt.datetime, fin: _dt.datetime, detail_of: dict, plats: dict) -> dict:
    """Les chatteurs Infloww : ceux des comptes que MyPuls n'attribue à
    personne, et ceux des comptes OnlyFans que MyPuls ne voit pas du tout
    (accord du propriétaire le 16/12/2026 : Emy, Jessye, Khloé, Luna —
    11 281 $, 1 820 $, 1 731 $ et 2 284 $ sur la quinzaine, dans aucune page
    de paie jusque-là).

    Rend {ok, comptes: [{cid, nom, pseudo, etat, seul, …}], chatters: {"ifw:<id>": bloc}}.
    etat : « lu », « mypuls » (MyPuls attribue : on ne lit JAMAIS, une vente
    ne se paie pas deux fois), « hors_mypuls » (ni MyPuls ni Infloww ne le
    rendent), « illisible » (attendu dans Infloww, que la clé ne voit pas),
    « erreur ». seul = True : compte absent de MyPuls, lu dans Infloww seul.
    `ok` False = un compte à lire ne l'a pas été : le dire, ne pas figer.
    """
    out = {"ok": True, "comptes": [], "chatters": {}, "passager": False}
    for cid, c in comptes_infloww().items():
        mp = ((detail_of or {}).get("creatrices") or {}).get(cid) or {}
        f = {"cid": cid, "nom": c["nom"], "pseudo": c["pseudo"],
             "mypuls_n": int(mp.get("n") or 0), "mypuls_usd": float(mp.get("usd") or 0)}
        if cid not in (plats or {}):
            f["etat"] = "hors_mypuls"
        elif f["mypuls_n"] > int(mp.get("na_n") or 0):
            f["etat"] = "mypuls"
        else:
            f["etat"] = "a_lire"
        out["comptes"].append(f)

    def _fin():
        out["comptes"].sort(key=lambda f: str(f["nom"]).lower())
        return out

    def _echec(msg, passager):
        for f in out["comptes"]:
            if f["etat"] == "a_lire":
                f["etat"], f["erreur"] = "erreur", msg
        out.update(ok=False, error=msg, passager=passager)
        return _fin()

    try:
        import infloww
        if not infloww.configure():
            # Sans clé, rien ne dit qu'il existe des comptes Infloww : seuls
            # ceux qu'on devait y lire sont en défaut.
            if any(f["etat"] == "a_lire" for f in out["comptes"]):
                return _echec("la clé Infloww n'est pas réglée sur le site", False)
            return _fin()
        connectees = list(infloww.creatrices() or [])
    except Exception as e:
        # Aussi sans compte « à lire » : des chatteurs payés sur Infloww seul
        # manqueraient à la page sans un mot.
        return _echec("Infloww ne répond pas : %s" % str(e)[:160], True)

    par_pseudo, vus, a_faire = {}, set(), []
    for f in out["comptes"]:
        par_pseudo.setdefault(f["pseudo"].lower(), f)
    for x in connectees:
        ps = str(x.get("userName") or "").strip()
        if not ps:
            continue
        f = par_pseudo.get(ps.lower())
        if f is None or ps.lower() in vus:
            # Compte que la table du site ne connaît pas (Luna), ou second
            # compte Infloww du même pseudo (c'est arrivé pour Emy) : une
            # fiche à lui, jamais écarté ni fondu dans un autre.
            nom = str(x.get("nickName") or x.get("name") or ps).strip() or ps
            f = {"cid": "", "pseudo": ps, "mypuls_n": 0, "mypuls_usd": 0.0, "etat": "hors_mypuls",
                 "nom": nom if ps.lower() not in vus else "%s (2e compte Infloww)" % nom}
            out["comptes"].append(f)
            par_pseudo.setdefault(ps.lower(), f)
        vus.add(ps.lower())
        if f["etat"] == "mypuls":
            continue
        f["seul"] = f["etat"] == "hors_mypuls"
        a_faire.append((f, x))
    for f in out["comptes"]:
        if f["etat"] == "a_lire" and f["pseudo"].lower() not in vus:
            # Réglage de la clé, pas une panne : l'état ne changera pas tout seul.
            f["etat"] = "illisible"
            out["ok"] = False

    noms = noms_infloww() if a_faire else {}
    d0 = (debut - _dt.timedelta(days=1)).date()
    d1 = min((fin + _dt.timedelta(days=1)).date(), _dt.datetime.now(_dt.timezone.utc).date())
    for f, c in a_faire:
        if d1 < d0:
            f.update(etat="lu", n=0, usd=0.0, sans_n=0, sans_usd=0.0, chatteurs=0, types={})
            continue
        try:
            r = infloww.ventes_attribuees(str(c.get("id") or ""), d0, d1)
        except Exception as e:
            f["etat"], f["erreur"] = "erreur", str(e)[:200]
            out.update(ok=False, passager=True)
            continue
        a = agreger_infloww(r.get("lignes"), debut, fin)
        f.update(etat="lu", n=a["n"], usd=a["usd"], sans_n=a["sans_n"], sans_usd=a["sans_usd"],
                 exclues=a["exclues"], autres_devises=a["autres"], illisibles=a["illisibles"],
                 chatteurs=len(a["par"]), tronque=bool(r.get("tronque")), types=a["types"])
        if r.get("tronque"):
            out.update(ok=False, passager=True)
        for eid, b in a["par"].items():
            uid = "ifw:" + eid
            ch = out["chatters"].get(uid)
            if ch is None:
                ch = out["chatters"][uid] = dict(
                    _bloc(), name="", source="infloww", comptes=[], of=_bloc(), mym=_bloc(),
                    pseudo=str((noms.get(eid) or {}).get("nom") or "").strip() or ("employé Infloww %s" % eid))
            for blk in (ch, ch["of"]):
                blk["n"] += b["n"]
                blk["usd"] = round(blk["usd"] + b["usd"], 2)
                blk["usd_af"] = round(blk["usd_af"] + b["usd_af"], 2)
            ch["comptes"].append(f["nom"])
    return _fin()


def _taux_du_jour() -> dict:
    import mypuls
    try:
        r = mypuls.get_eur_usd_rate()
        return {"rate": float(r.get("rate") or 1.10), "date": r.get("date") or "",
                "source": "cours du jour (BCE)"}
    except Exception:
        return {"rate": 1.10, "date": "", "source": "défaut"}


def _taux_pour(fin: _dt.datetime) -> dict:
    """Taux EUR→USD du jour de clôture (BCE), sinon le cours du jour."""
    import mypuls
    try:
        r = mypuls.get_eur_usd_rate_for_date(fin.strftime("%Y-%m-%d"))
        if float(r.get("rate") or 0) > 0:
            return {"rate": float(r["rate"]), "date": r.get("date") or "",
                    "source": "cours du jour de clôture (BCE)"}
    except Exception:
        pass
    return _taux_du_jour()


#: Durée maximale d'une période libre (l'API refuse au-delà de 92 jours).
JOURS_MAX = 90


def plage(d: dict, cle: str = "", debut: str = "", fin: str = "") -> dict:
    """La période demandée : une quinzaine (cle) ou une plage libre à la minute.

    Rend {ok, key, start, end, custom, label} ou {ok: False, error}.
    """
    if debut or fin:
        try:
            a = _dt.datetime.strptime(str(debut)[:16], "%Y-%m-%dT%H:%M")
            b = _dt.datetime.strptime(str(fin)[:16], "%Y-%m-%dT%H:%M").replace(second=59)
        except ValueError:
            return {"ok": False, "error": "Dates illisibles : choisis un début et une fin (date et heure)."}
        if b <= a:
            return {"ok": False, "error": "La fin doit être après le début."}
        if (b - a).days > JOURS_MAX:
            return {"ok": False, "error": "Période trop longue : %d jours au maximum." % JOURS_MAX}
        return {"ok": True, "custom": True, "start": a, "end": b,
                "key": "libre|%s|%s" % (a.strftime("%Y-%m-%dT%H:%M"), b.strftime("%Y-%m-%dT%H:%M")),
                "label": "Du %s au %s" % (_fr(a), _fr(b))}
    if not _parse_periode(cle):
        cle = periode_de(d, _maintenant())
    a, b = bornes(d, cle)
    return {"ok": True, "custom": False, "start": a, "end": b, "key": cle,
            "label": libelle_periode(d, cle)}


def relever(pl: dict) -> dict:
    """Interroge MyPuls pour une période. Réseau ; rend un relevé complet."""
    import mypuls
    debut, fin = pl["start"], pl["end"]
    # L'API filtre par jour, dans SON fuseau : on demande un jour de marge de
    # chaque côté et on coupe ici, à la seconde, sur l'heure de Paris. Sans
    # marge, une clôture en milieu de journée ou un décalage de fuseau ferait
    # perdre des ventes sans un mot.
    r = mypuls.api_team_money((debut - _dt.timedelta(days=1)).strftime("%Y-%m-%d"),
                              (fin + _dt.timedelta(days=1)).strftime("%Y-%m-%d"))
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error") or "MyPuls indisponible"}
    plats = plateformes()
    agg = agreger_ventes(r.get("ventes") or [], debut, fin, plats)
    ifw = relever_infloww(debut, fin, agg["detail"]["of"], plats)
    agg["chatters"].update(ifw.pop("chatters"))
    # Les ventes d'un compte lu dans Infloww ne sont plus « à personne » : on
    # les retire du compte des non attribuées, où elles auraient fait croire
    # que cet argent n'est payé à aucun chatteur.
    na, dof = agg["non_attribue"], agg["detail"]["of"]
    for f in ifw["comptes"]:
        cr = dof["creatrices"].get(f["cid"])
        if f["etat"] != "lu" or not cr:
            continue
        cr["infloww"] = True
        for blk in (na, na["of"]):
            blk["n"] -= cr["na_n"]
            blk["eur"] = round(blk["eur"] - cr["na_eur"], 2)
            blk["usd"] = round(blk["usd"] - cr["na_usd"], 2)
        for t, b in (cr.get("na_types") or {}).items():
            tt = dof["types"].get(t)
            if tt:
                tt["na_n"] -= b["n"]
                tt["na_eur"] = round(tt["na_eur"] - b["eur"], 2)
                tt["na_usd"] = round(tt["na_usd"] - b["usd"], 2)
    # Les ventes d'un compte absent de MyPuls s'ajoutent au compte des ventes :
    # sans elles, l'onglet annoncerait 531 ventes pour un montant qui en
    # couvre plus du double.
    for f in ifw["comptes"]:
        if f["etat"] == "lu" and f.get("seul"):
            agg["n_ventes"] += f["n"]
            agg["n_plat"]["of"] += f["n"]
    agg["infloww"] = ifw
    close = fin < _maintenant()
    agg.update({"ok": True, "period": pl["key"],
                "start": debut.strftime("%Y-%m-%dT%H:%M:%S"),
                "end": fin.strftime("%Y-%m-%dT%H:%M:%S"),
                "fetched_at": _maintenant().strftime("%Y-%m-%dT%H:%M:%S"),
                "tronque": bool(r.get("tronque")),
                # Quinzaine close : le cours du jour de clôture, figé avec le
                # relevé. Sinon : le cours du marché aujourd'hui.
                "rate": _taux_pour(fin) if (close and not pl["custom"]) else _taux_du_jour()})
    return agg


_CACHE = {}          # cle -> (ts, relevé) pour ce qui n'est pas figé
_EN_COURS = {}       # cle -> threading.Lock : un seul relevé à la fois par période
#: Version du format des relevés figés. v2 = ventes rattachées par user_id
#: (v1 les rangeait par nom : ces relevés-là sont relus, pas réutilisés).
SIG_V = "v7"


def _membres_modifies(avant: dict, apres: dict) -> list:
    """Les membres dont les ventes ont changé entre deux lectures d'une même
    période : [{uid, pseudo, n: [avant, après], usd: [avant, après]}], le
    montant étant le brut tout confondu, en dollars à 1 pour 1 (il ne sert
    qu'à dire « ça a bougé, et de combien à peu près »)."""
    out = []
    for uid in sorted(set(avant) | set(apres)):
        a, b = avant.get(uid) or {}, apres.get(uid) or {}
        va = (int(a.get("n") or 0), round(float(a.get("eur") or 0), 2), round(float(a.get("usd") or 0), 2))
        vb = (int(b.get("n") or 0), round(float(b.get("eur") or 0), 2), round(float(b.get("usd") or 0), 2))
        if va != vb:
            out.append({"uid": uid, "pseudo": b.get("pseudo") or a.get("pseudo") or "",
                        "n": [va[0], vb[0]], "eur": [va[1], vb[1]], "usd": [va[2], vb[2]]})
    return out


def releve_periode(pl: dict, force: bool = False) -> dict:
    """Relevé d'une période : figé sur disque si quinzaine close, cache 5 min sinon."""
    now = _maintenant()
    cle, debut, fin = pl["key"], pl["start"], pl["end"]
    if debut > now:
        return {"ok": True, "period": cle, "chatters": {}, "future": True,
                "illisibles": {"n": 0, "eur": 0, "usd": 0},
                "non_attribue": {"n": 0, "eur": 0, "usd": 0}, "n_ventes": 0,
                "n_plat": {"of": 0, "mym": 0}, "plat_devinee": 0,
                "rate": _taux_du_jour()}
    figeable = fin < now and not pl["custom"]
    sig = "%s|%s|%s" % (SIG_V, debut.isoformat(), fin.isoformat())
    fige = None
    if figeable:
        f = _load_figees().get(cle)
        if f and f.get("sig") == sig:
            fige = f
            definitif = (now - fin).days > RELECTURE_JOURS
            if not force and (definitif or time.time() - _RELU.get(cle, 0) < TTL_CLOSE):
                return dict(f, frozen=True, definitif=definitif)
    if not force:
        # Aussi pour une quinzaine close qu'on n'a pas pu figer (relevé
        # incomplet) : sans ce cache, chaque affichage relisait tout.
        c = _CACHE.get(cle)
        if c and time.time() - c[0] < TTL_OUVERTE and c[1].get("sig") == sig:
            return c[1]
    verrou = _EN_COURS.setdefault(cle, threading.Lock())
    with verrou:
        r = relever(pl)
        if not r.get("ok"):
            # Jamais de faux zéro : on rend l'ancien relevé, marqué périmé.
            ancien = (fige if figeable else (_CACHE.get(cle) or (0, None))[1])
            if ancien and ancien.get("sig") == sig:
                # Une minute avant de réessayer : sinon chaque affichage
                # relançait une lecture vouée à échouer.
                _RELU[cle] = time.time() - TTL_CLOSE + 60
                return dict(ancien, frozen=figeable, stale=True, stale_error=r.get("error"))
            return r
        r["sig"] = sig
        if figeable and not r.get("tronque") and not (r.get("infloww") or {}).get("passager"):
            if fige:
                bouge = _membres_modifies(fige.get("chatters") or {}, r.get("chatters") or {})
                if bouge:
                    r["revision"] = {"avant": fige.get("fetched_at"), "vu": r.get("fetched_at"), "membres": bouge}
                elif fige.get("revision"):
                    r["revision"] = fige["revision"]
            _RELU[cle] = time.time()
            with _LOCK:
                fg = _load_figees()
                fg[cle] = r
                _save_figees(fg)
            r = dict(r, frozen=True)
        else:
            if len(_CACHE) > 40:            # les périodes libres s'accumulent
                _CACHE.clear()
            _CACHE[cle] = (time.time(), r)
        return r


# ─────────────────────────────── calcul ──────────────────────────────────

def _fmt(v: float, sym: str) -> str:
    s = "{:,.2f}".format(v).replace(",", " ").replace(".", ",")
    return ("%s €" % s) if sym == "€" else ("$%s" % s)


def calcul_membre(stats: dict, pct: float, rate: float, base: str) -> dict:
    """Le calcul d'UN membre, avec son explication écrite. Pur."""
    stats = stats or {}
    af = base == "after_fees"
    eur = float(stats.get("eur_af" if af else "eur") or 0)
    usd = float(stats.get("usd_af" if af else "usd") or 0)
    eur_en_usd = round(eur * rate, 2)
    total = round(eur_en_usd + usd, 2)
    pay = round(total * pct / 100.0, 2)
    etapes = []
    # Payé sur le net : on écrit d'où il vient, sinon le chiffre ne se
    # retrouve nulle part sur MyPuls, qui affiche le brut.
    brut_usd, brut_eur = float(stats.get("usd") or 0), float(stats.get("eur") or 0)
    if af and abs(brut_eur - eur) >= 0.01:
        etapes.append("%s brut − frais de la plateforme = %s" % (_fmt(brut_eur, "€"), _fmt(eur, "€")))
    if eur:
        etapes.append("%s × %s = %s" % (_fmt(eur, "€"), ("%.4f" % rate).replace(".", ","),
                                         _fmt(eur_en_usd, "$")))
    if af and abs(brut_usd - usd) >= 0.01:
        etapes.append("%s brut − frais de la plateforme = %s" % (_fmt(brut_usd, "$"), _fmt(usd, "$")))
    elif usd:
        etapes.append("%s déjà en dollars" % _fmt(usd, "$"))
    if eur and usd:
        etapes.append("%s + %s = %s" % (_fmt(eur_en_usd, "$"), _fmt(usd, "$"), _fmt(total, "$")))
    etapes.append("%s × %s %% = %s" % (_fmt(total, "$"), ("%g" % pct).replace(".", ","), _fmt(pay, "$")))
    return {"n": int(stats.get("n") or 0), "eur": round(eur, 2), "usd": round(usd, 2),
            "eur_usd": eur_en_usd, "net_usd": total, "pct": pct, "pay": pay,
            "calc": etapes}


def _pct_connus() -> dict:
    """e-mail (minuscules) -> % déjà réglé sur la page Revenus."""
    try:
        import mypuls
        return {str(k).lower(): float(v.get("commission_pct"))
                for k, v in (mypuls._load_chatters() or {}).items()
                if isinstance(v, dict) and v.get("commission_pct") is not None}
    except Exception:
        return {}


def taux_retenu(d: dict, releve: dict) -> dict:
    """Le taux appliqué : celui saisi à la main pour cette période, sinon
    celui du relevé (cours du jour, ou du jour de clôture si figé)."""
    man = (d.get("rates") or {}).get(releve.get("period") or "")
    if man:
        return {"rate": float(man), "source": "saisi à la main", "date": "", "manual": True}
    r = dict(releve.get("rate") or {})
    r["rate"] = float(r.get("rate") or 0) or 1.10
    return r


def _usd(stats: dict, rate: float, base: str) -> float:
    """Le total en dollars d'un bloc de ventes, selon la base de la paie."""
    stats = stats or {}
    af = "_af" if base == "after_fees" else ""
    return round(float(stats.get("eur" + af) or 0) * rate + float(stats.get("usd" + af) or 0), 2)


def calcul_paie(d: dict, releve: dict, membres_api: dict, plat: str = "all",
                plats: dict = None) -> dict:
    """Une ligne par membre : ventes, conversion, %, montant. Pur.

    TOUT LE MONDE Y EST, sans saisie : les membres de /users, plus quiconque a
    vendu sur la période (un membre retiré de MyPuls depuis reste payable),
    plus ceux déjà rangés dans une équipe.

    `plat` = "of" ou "mym" : la section d'UNE plateforme. N'y figurent que les
    membres qui y travaillent (une de leurs créatrices y est) ou qui y ont
    vendu, avec leurs seules ventes de cette plateforme. « Payé » n'y existe
    pas : une paie se marque une fois, sur le total, pas deux fois par moitié.
    """
    plat = plat if plat in PLATS else "all"
    plats = plats or {}
    base = _base(d)
    defaut = float(d["settings"].get("default_pct") or 0)
    rate = taux_retenu(d, releve)["rate"]
    chatters = releve.get("chatters") or {}
    cle_p = releve.get("period") or ""
    paid = d.get("paid") or {}
    reg = d.get("members") or {}
    connus = _pct_connus()
    lignes = []
    tot_plat = {"of": 0.0, "mym": 0.0}
    for uid in set(membres_api) | set(chatters) | set(reg):
        a = membres_api.get(uid) or {}
        c = chatters.get(uid)
        c_tout = c
        m = reg.get(uid) or {}
        if a.get("is_owner") and not c and not m.get("team"):
            continue                      # un propriétaire sans vente n'est pas un chatteur
        # Où il travaille : ses créatrices (/users), plus là où il a vendu.
        ou = {plats[x] for x in (a.get("creators") or []) if x in plats}
        ou |= {k for k in PLATS if ((c or {}).get(k) or {}).get("n")}
        ifw = uid.startswith("ifw:")
        if ifw:
            ou.add("of")                  # Infloww ne chatte que de l'OnlyFans
        of_usd, mym_usd = _usd((c or {}).get("of"), rate, base), _usd((c or {}).get("mym"), rate, base)
        # Les totaux des onglets se comptent sur TOUT LE MONDE, avant le tri par
        # section : sinon l'onglet MyM affichait, depuis la section OnlyFans,
        # le MyM des seuls membres OnlyFans.
        tot_plat["of"] += of_usd
        tot_plat["mym"] += mym_usd
        if plat != "all":
            if plat not in ou:
                continue
            c = (c or {}).get(plat)
        email = a.get("email") or (c or {}).get("name") or m.get("email") or ""
        pseudo = a.get("pseudo") or (c_tout or {}).get("pseudo") or m.get("pseudo") or ""
        if m.get("pct") is not None:
            pct, pct_defaut = float(m["pct"]), False
        else:
            pct, pct_defaut = float(connus.get(email.lower(), defaut)), True
        p = paid.get("%s|%s" % (cle_p, uid))
        deja = bool(p)
        if plat != "all":
            p = None
        if p:
            # Payé = figé : ce qui a été versé ne bouge plus. L'écart avec le
            # calcul d'aujourd'hui est signalé.
            calc = dict(p.get("calc") or {})
            calc["ecart"] = round(calcul_membre(c, pct, rate, base)["pay"] - float(calc.get("pay") or 0), 2)
        else:
            calc = calcul_membre(c, pct, rate, base)
        calc.update({"uid": uid, "pseudo": pseudo, "email": email,
                     "pseudos": a.get("pseudos") or ([pseudo] if pseudo else []),
                     "team": m.get("team") or "", "pct_defaut": pct_defaut and not p,
                     "connu": ifw or uid in membres_api,
                     "source": "infloww" if ifw else "mypuls",
                     "comptes": sorted(set((c_tout or {}).get("comptes") or [])),
                     "plats": sorted(ou), "of_usd": of_usd, "mym_usd": mym_usd,
                     "paid_tout": deja,
                     "paid": bool(p), "paid_at": (p or {}).get("at"), "paid_by": (p or {}).get("by")})
        lignes.append(calc)
    lignes.sort(key=lambda x: (-x["net_usd"], (x["pseudo"] or x["email"]).lower()))
    tot = {"net_usd": round(sum(x["net_usd"] for x in lignes), 2),
           "pay": round(sum(x["pay"] for x in lignes), 2),
           "paid": round(sum(x["pay"] for x in lignes if x["paid"]), 2),
           "n_membres": len(lignes),
           "n_vendeurs": sum(1 for x in lignes if x["n"]),
           "of_usd": round(tot_plat["of"], 2), "mym_usd": round(tot_plat["mym"], 2)}
    return {"rows": lignes, "totals": tot, "rate": rate, "base": base, "plat": plat}


def migrer_anciens(d: dict, membres_api: dict) -> bool:
    """Les équipes de la première version listaient des NOMS tapés à la main.
    On les rattache à un vrai membre (pseudo ou e-mail) ; ce qui ne correspond
    à personne est gardé dans `legacy` et signalé, jamais jeté en silence."""
    if not membres_api:
        return False
    change = False
    index = {}
    for uid, a in membres_api.items():
        for nom in [a.get("email"), (a.get("email") or "").split("@")[0]] + list(a.get("pseudos") or []):
            if nom:
                index.setdefault(_cle(nom), uid)
    for tid, t in d["teams"].items():
        anciens = t.pop("members", None)
        if anciens is None:
            continue
        change = True
        for m in anciens:
            uid = index.get(_cle((m or {}).get("name")))
            if uid and uid not in d["members"]:
                d["members"][uid] = {"pct": m.get("pct"), "team": tid}
            elif not uid:
                d.setdefault("legacy", []).append({"name": m.get("name"), "team": t.get("name")})
    return change


# ───────────────────────── relevé automatique ────────────────────────────

_FIL = {"started": False}
#: quinzaine -> heure du dernier relevé automatique tenté. Un relevé qui ne
#: se fige pas (MyPuls en panne, ou trop de pages : « tronqué ») était relancé
#: toutes les 5 minutes, jusqu'à 40 requêtes à chaque fois — de quoi entamer le
#: quota de 60/min partagé avec tout le site. Une tentative par heure suffit.
_DERNIER_ESSAI = {}


def _boucle_auto():
    """À chaque clôture (+ DELAI_RELEVE_MIN), relève et fige la quinzaine."""
    time.sleep(60)
    while True:
        try:
            d = _load()
            now = _maintenant()
            nb = len(cutoffs(d["settings"]))
            pl = plage(d, _precedente(periode_de(d, now), nb))     # la dernière close
            if now >= pl["end"] + _dt.timedelta(minutes=DELAI_RELEVE_MIN):
                fg = _load_figees().get(pl["key"])
                sig = "%s|%s|%s" % (SIG_V, pl["start"].isoformat(), pl["end"].isoformat())
                if (not fg or fg.get("sig") != sig) and \
                        time.time() - _DERNIER_ESSAI.get(pl["key"], 0) > 3600:
                    _DERNIER_ESSAI[pl["key"]] = time.time()
                    r = releve_periode(pl, force=True)
                    print("[paie_equipe] relevé auto %s : %s" % (
                        pl["key"], "ok" if r.get("frozen") else r.get("error") or "non figé"), flush=True)
        except Exception as e:
            print("[paie_equipe] relevé auto : %s" % e, flush=True)
        time.sleep(300)


def _demarrer_fil():
    if _FIL["started"]:
        return
    _FIL["started"] = True
    threading.Thread(target=_boucle_auto, name="paie-equipe-auto", daemon=True).start()


# ─────────────────────────────── page ────────────────────────────────────

def render_page() -> str:
    # ?v=<date du fichier> : Cloudflare met en cache les .js, Y COMPRIS un 404.
    # Au premier déploiement, une requête arrivée avant le redémarrage a fait
    # garder « 404 » au cache pendant plusieurs minutes : la page restait
    # vide alors que le serveur répondait. L'adresse change à chaque version.
    try:
        v = int((BOT_DIR / "paie_equipe_app.js").stat().st_mtime)
    except OSError:
        v = 0
    return (
        "<div id='pe-root' style='max-width:1500px;margin:0 auto;width:100%'>"
        "<div style='display:flex;align-items:center;gap:10px;color:#888;font-size:13px;padding:30px 0'>"
        "Chargement de la paie des équipes…</div></div>"
        "<script src='/paieequipe/app.js?v=" + str(v) + "' defer></script>"
    )


def _pct(v):
    try:
        p = round(float(str(v).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return None
    return p if 0 <= p <= PCT_MAX else None


def register(app, is_auth, is_full, username):
    """is_full() : accès complet (owner/admin) ; username() : compte connecté.

    Un rôle restreint (manager) range des membres dans SES équipes, sans voir
    ni montants ni %. La paye et les % sont réservés aux accès complets.
    """
    from flask import request, jsonify, send_file

    _demarrer_fil()

    def _moi():
        return _cle(username() or "")

    def _peut_editer(t: dict) -> bool:
        return is_full() or (_moi() and _cle(t.get("manager")) == _moi())

    def _ko(msg, code=200):
        return jsonify({"ok": False, "error": msg}), code

    def _admin():
        return is_auth() and is_full()

    def _plage_requete(d, src):
        return plage(d, src.get("period") or "", src.get("start") or "", src.get("end") or "")

    def _fiche(d, uid, ann):
        """Crée au besoin la fiche d'un membre, avec son pseudo et son e-mail
        (gardés pour rester lisibles si /users ne répond plus)."""
        a = (ann.get("membres") or {}).get(uid) or {}
        if uid.startswith("ifw:") and not a:
            nom = str((noms_infloww().get(uid[4:]) or {}).get("nom") or "").strip()
            a = {"pseudo": nom} if nom else {}
        m = d["members"].setdefault(uid, {})
        if a.get("pseudo"):
            m["pseudo"] = a["pseudo"]
        if a.get("email"):
            m["email"] = a["email"]
        return m

    @app.route("/paieequipe/app.js")
    def pe_app_js():
        if not is_auth():
            return "", 401
        p = BOT_DIR / "paie_equipe_app.js"
        if not p.exists():
            return "// paie_equipe_app.js manquant", 404
        return send_file(str(p), mimetype="text/javascript", conditional=True)

    @app.route("/paieequipe/equipes.json")
    def pe_equipes_json():
        """Les équipes et les e-mails de leurs membres. Lecture seule, sans
        appel à MyPuls : la page Revenus s'en sert pour cocher une équipe d'un
        clic (paie d'un manager sur les ventes de son équipe)."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        d = _load()
        out = []
        for tid, t in (d.get("teams") or {}).items():
            mails = sorted({str(m.get("email") or "").strip().lower()
                            for m in (d.get("members") or {}).values()
                            if m.get("team") == tid and m.get("email")})
            if mails:        # une équipe sans e-mail connu ne cocherait personne
                out.append({"id": tid, "nom": t.get("name") or "", "emails": mails})
        out.sort(key=lambda e: e["nom"].lower())
        return jsonify({"ok": True, "equipes": out})

    @app.route("/paieequipe/state")
    def pe_state():
        if not is_auth():
            return _ko("unauth", 401)
        try:
            d = _load()
        except Exception as e:
            return _ko(str(e))
        full = bool(is_full())
        refresh = request.args.get("refresh") == "1"
        ann = annuaire(force=refresh)
        plats = plateformes()
        plat = request.args.get("plat") if request.args.get("plat") in PLATS else "all"
        with _LOCK:
            d = _load()
            if migrer_anciens(d, ann.get("membres") or {}):
                _save(d)
        pl = _plage_requete(d, request.args)
        if not pl.get("ok"):
            return _ko(pl.get("error"))
        mes = {tid: t for tid, t in d["teams"].items() if full or _cle(t.get("manager")) == _moi()}
        out = {"ok": True, "full": full, "me": username() or "",
               "period": pl["key"], "custom": pl["custom"], "label": pl["label"],
               "start": pl["start"].strftime("%Y-%m-%dT%H:%M:%S"),
               "end": pl["end"].strftime("%Y-%m-%dT%H:%M:%S"),
               "now": _maintenant().strftime("%Y-%m-%dT%H:%M:%S"),
               "periods": liste_periodes(d) if full else [],
               "pct_list_max": PCT_LISTE_MAX, "pct_max": PCT_MAX,
               "plat": plat, "plats": PLATS,
               # False : /creators n'a pas répondu, la plateforme est déduite
               # de la devise des ventes et l'on ignore qui travaille où.
               "plats_ok": bool(plats),
               "annuaire": {"ok": ann.get("ok"), "error": ann.get("error"),
                            "stale": ann.get("stale"), "n": len(ann.get("membres") or {})},
               "legacy": (d.get("legacy") or []) if full else [],
               "teams": [{"id": tid, "name": t.get("name"), "manager": t.get("manager")}
                         for tid, t in sorted(mes.items(), key=lambda kv: _cle(kv[1].get("name")))]}
        if not full:
            # Le manager voit QUI existe (pseudo, e-mail) pour ranger son
            # équipe — jamais un montant, jamais un %.
            reg = d.get("members") or {}
            out["directory"] = sorted(
                [{"uid": uid, "pseudo": a.get("pseudo") or "", "email": a.get("email") or "",
                  "pseudos": a.get("pseudos") or [],
                  "plats": sorted({plats[x] for x in (a.get("creators") or []) if x in plats}),
                  "team": ((reg.get(uid) or {}).get("team") or "") if ((reg.get(uid) or {}).get("team") or "") in mes
                  else ("autre" if (reg.get(uid) or {}).get("team") else "")}
                 for uid, a in (ann.get("membres") or {}).items() if not a.get("is_owner")],
                key=lambda x: (x["pseudo"] or x["email"]).lower())
            return jsonify(out)
        out["settings"] = {"cutoffs": cutoffs(d["settings"]),
                           "base": _base(d), "bases": BASES,
                           "default_pct": float(d["settings"].get("default_pct") or 0)}
        r = releve_periode(pl, force=refresh)
        if not r.get("ok"):
            out["error_releve"] = r.get("error")
        else:
            out["pay"] = calcul_paie(d, r, ann.get("membres") or {}, plat, plats)
            out["releve"] = {k: r.get(k) for k in ("fetched_at", "n_ventes", "illisibles",
                                                   "n_plat", "plat_devinee", "detail", "infloww",
                                                   "revision", "definitif",
                                                   "non_attribue", "tronque", "frozen", "stale",
                                                   "stale_error", "future")}
            out["releve"]["rate"] = taux_retenu(d, r)
            out["releve"]["closed"] = pl["end"] < _maintenant()
        return jsonify(out)

    # ---- diagnostic : pourquoi les ventes d'un compte n'ont pas de membre ------
    @app.route("/paieequipe/diag")
    def pe_diag():
        """Lecture seule. Pour un compte (et, si demandé, un compte témoin) :
        qui y est affecté, qui y ENVOIE les messages d'après MyPuls, et qui a
        envoyé les médias payants vendus. Le 16/12/2026, les 360 ventes de Lia
        étaient sans membre alors que ses chatteurs travaillent dans MyPuls :
        ces trois lectures disent si MyPuls voit leurs messages ou non."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        import mypuls
        from collections import Counter
        d = _load()
        pl = _plage_requete(d, request.args)
        if not pl.get("ok"):
            return _ko(pl.get("error"))
        debut, fin = pl["start"].strftime("%Y-%m-%d"), pl["end"].strftime("%Y-%m-%d")
        ann = annuaire().get("membres") or {}
        noms = {str(c.get("id")): c for c in (mypuls.api_creators_cached() or [])}

        def _qui(uid):
            if uid is None:
                return "(personne)"
            a = ann.get(str(uid)) or {}
            return a.get("pseudo") or a.get("email") or ("membre %s absent de /users" % uid)

        def _lignes(r):
            dd = r.get("data") or {}
            lot = dd.get("data") if isinstance(dd, dict) else dd
            return (lot if isinstance(lot, list) else []), (dd.get("pagination") or {}) if isinstance(dd, dict) else {}

        def _compte(cid):
            out = {"id": cid, "compte": {k: (noms.get(cid) or {}).get(k) for k in ("pseudo", "platform", "active")},
                   "affectes": sorted(_qui(u) for u, a in ann.items() if cid in (a.get("creators") or []))}
            base = {"start": debut, "end": fin, "creator": cid}
            r = mypuls.api_get("team/messages/stats", dict(base))
            if not r.get("ok"):
                out["messages_erreur"] = str(r.get("error"))
            else:
                lot, _pg = _lignes(r)
                out["messages_par_membre"] = sorted(
                    [{"membre": _qui(x.get("user_id")), "uid": x.get("user_id"),
                      "messages": x.get("total_messages"), "fans": x.get("distinct_fans"),
                      "medias_payants": x.get("ppv_messages"), "vendus": x.get("ppv_sold")}
                     for x in lot if isinstance(x, dict)],
                    key=lambda x: -(x["messages"] or 0))
            vendus, page, pg, err = [], 0, {"has_more": True}, None
            while pg.get("has_more") and page < 6:
                page += 1
                r = mypuls.api_get("team/messages", dict(base, type="ppv_sold", per_page=200, page=page))
                if not r.get("ok"):
                    err = str(r.get("error"))
                    break
                lot, pg = _lignes(r)
                vendus.extend(x for x in lot if isinstance(x, dict))
                if not lot:
                    break
            if err:
                out["vendus_erreur"] = err
            minutes = Counter(str(x.get("sent_at") or "")[:16] for x in vendus)
            textes = Counter(" ".join(str(x.get("content") or "").split())[:70] for x in vendus)
            out["medias_vendus"] = {
                "lus": len(vendus), "incomplet": bool(pg.get("has_more")),
                "par_expediteur": dict(Counter(_qui(x.get("sender_user_id")) for x in vendus).most_common(12)),
                # Un envoi de masse = le même texte, à la même minute, à beaucoup de fans.
                "textes_differents": len(textes),
                "textes_les_plus_repetes": [{"n": n, "debut": t} for t, n in textes.most_common(5)],
                "minutes_a_5_envois_ou_plus": sum(1 for n in minutes.values() if n >= 5),
                "messages_dans_ces_minutes": sum(n for n in minutes.values() if n >= 5),
                "fans_differents": len({x.get("fan_id") for x in vendus}),
                "premier": min((str(x.get("sent_at") or "") for x in vendus), default=""),
                "dernier": max((str(x.get("sent_at") or "") for x in vendus), default=""),
            }
            r = mypuls.api_get("team/sales", dict(base, basis="gross"))
            out["ventes_par_membre"] = (r.get("data") if r.get("ok") else {"erreur": str(r.get("error"))})
            return out

        if request.args.get("infloww") == "1":
            # Ce que la clé Infloww du site voit : un compte absent d'ici ne
            # peut pas être lu, quel que soit le reste.
            try:
                import infloww
                par_compte = {}
                if request.args.get("ventes") == "1":
                    # Ventes de chaque compte lisible sur la période : un compte
                    # connu du site sous un autre pseudo se reconnaît à son
                    # nombre de ventes et à son total, identiques chez MyPuls.
                    d0, d1 = pl["start"], pl["end"]
                    for x in infloww.creatrices():
                        ps = str(x.get("userName") or "")
                        try:
                            r = infloww.ventes_attribuees(str(x.get("id") or ""), (d0 - _dt.timedelta(days=1)).date(),
                                                          min((d1 + _dt.timedelta(days=1)).date(),
                                                              _dt.datetime.now(_dt.timezone.utc).date()))
                            g = agreger_infloww(r.get("lignes"), d0, d1)
                            par_compte[ps] = {"n": g["n"], "usd": g["usd"], "sans_n": g["sans_n"],
                                              "sans_usd": g["sans_usd"], "chatteurs": len(g["par"]),
                                              "exclues": g["exclues"]}
                        except Exception as e:
                            par_compte[ps] = {"erreur": str(e)[:200]}
                return jsonify({"ok": True, "cle_reglee": bool(infloww.configure()),
                                "du": pl["start"].isoformat(), "au": pl["end"].isoformat(),
                                "ventes_par_compte": par_compte,
                                "comptes_attendus": comptes_infloww(),
                                "lisibles": sorted(str(x.get("userName") or "") for x in infloww.creatrices()),
                                "toutes": [{"pseudo": x.get("pseudo"), "nom": x.get("nom"), "statut": x.get("statut")}
                                           for x in infloww.toutes_creatrices()]})
            except Exception as e:
                return _ko("Infloww : %s" % str(e)[:300])
        ids = [x.strip() for x in (request.args.get("creator") or "").split(",") if x.strip()][:3]
        if not ids:
            return _ko("Paramètre creator manquant")
        return jsonify({"ok": True, "du": debut, "au": fin, "comptes": [_compte(c) for c in ids]})

    # ---- équipes (managers ET accès complets) --------------------------------

    @app.route("/paieequipe/team/save", methods=["POST"])
    def pe_team_save():
        if not is_auth():
            return _ko("unauth", 401)
        nom = (request.form.get("name") or "").strip()[:60]
        if not nom:
            return _ko("Nom d'équipe manquant")
        with _LOCK:
            d = _load()
            tid = request.form.get("id") or ""
            if tid:
                t = d["teams"].get(tid)
                if not t or not _peut_editer(t):
                    return _ko("Équipe introuvable", 404)
            else:
                tid = uuid.uuid4().hex[:10]
                t = d["teams"][tid] = {"created_at": int(time.time()),
                                       "manager": username() or ""}
            t["name"] = nom
            if is_full():
                mgr = request.form.get("manager")
                if mgr is not None:
                    t["manager"] = mgr.strip()[:60]
            t["updated_at"] = int(time.time())
            _save(d)
        return jsonify({"ok": True, "id": tid})

    @app.route("/paieequipe/team/delete", methods=["POST"])
    def pe_team_delete():
        if not is_auth():
            return _ko("unauth", 401)
        with _LOCK:
            d = _load()
            tid = request.form.get("id") or ""
            t = d["teams"].get(tid)
            if not t or not _peut_editer(t):
                return _ko("Équipe introuvable", 404)
            del d["teams"][tid]
            # Les membres restent (avec leur %), ils redeviennent « sans équipe ».
            for m in d["members"].values():
                if m.get("team") == tid:
                    m["team"] = ""
            _save(d)
        return jsonify({"ok": True})

    @app.route("/paieequipe/team/member_add", methods=["POST"])
    def pe_member_add():
        """Range un membre (uid) dans une équipe. Un membre n'a qu'UNE équipe."""
        if not is_auth():
            return _ko("unauth", 401)
        uid = (request.form.get("uid") or "").strip()
        ann = annuaire()
        with _LOCK:
            d = _load()
            if (uid not in (ann.get("membres") or {}) and uid not in d["members"]
                    and not (uid.startswith("ifw:") and uid[4:] in noms_infloww())):
                return _ko("Membre inconnu de MyPuls et d'Infloww")
            tid = request.form.get("team") or ""
            t = d["teams"].get(tid)
            if not t or not _peut_editer(t):
                return _ko("Équipe introuvable", 404)
            actuelle = (d["members"].get(uid) or {}).get("team") or ""
            if actuelle and actuelle != tid and not is_full():
                autre = d["teams"].get(actuelle) or {}
                if not _peut_editer(autre):
                    return _ko("Ce membre est déjà dans l'équipe d'un autre manager.")
            _fiche(d, uid, ann)["team"] = tid
            _save(d)
        return jsonify({"ok": True})

    @app.route("/paieequipe/team/member_remove", methods=["POST"])
    def pe_member_remove():
        if not is_auth():
            return _ko("unauth", 401)
        uid = (request.form.get("uid") or "").strip()
        with _LOCK:
            d = _load()
            m = d["members"].get(uid)
            if not m or not m.get("team"):
                return _ko("Ce membre n'est dans aucune équipe")
            t = d["teams"].get(m["team"]) or {}
            if not _peut_editer(t):
                return _ko("Équipe introuvable", 404)
            m["team"] = ""
            _save(d)
        return jsonify({"ok": True})

    # ---- paye (accès complets seulement) -------------------------------------

    @app.route("/paieequipe/pay/pct", methods=["POST"])
    def pe_pct():
        """% d'un membre (uid) ou de plusieurs (uids séparés par des virgules)."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        pct = _pct(request.form.get("pct"))
        if pct is None:
            return _ko("Pourcentage invalide (0 à %g)" % PCT_MAX)
        uids = [u.strip() for u in (request.form.get("uids") or request.form.get("uid") or "").split(",") if u.strip()]
        if not uids or len(uids) > 500:
            return _ko("Aucun membre désigné")
        ann = annuaire()
        with _LOCK:
            d = _load()
            for uid in uids:
                if not re.match(r"^[\w:@.+\-]{1,120}$", uid):
                    return _ko("Identifiant de membre invalide")
                _fiche(d, uid, ann)["pct"] = pct
            _save(d)
        return jsonify({"ok": True, "pct": pct, "n": len(uids)})

    @app.route("/paieequipe/pay/settings", methods=["POST"])
    def pe_settings():
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        try:
            cuts = json.loads(request.form.get("cutoffs") or "[]")
        except ValueError:
            return _ko("Clôtures illisibles")
        with _LOCK:
            d = _load()
            propres = cutoffs({"cutoffs": cuts})
            if len(propres) > 4:
                return _ko("4 clôtures par mois au maximum")
            if propres != cutoffs(d["settings"]) and d.get("period_ends"):
                # Les décalages manuels portent sur des numéros de quinzaine :
                # changer le découpage leur ferait viser une autre période.
                d["period_ends"] = {}
            d["settings"]["cutoffs"] = propres
            base = request.form.get("base")
            if base in BASES:
                d["settings"]["base"] = base
            if request.form.get("default_pct") is not None:
                dp = _pct(request.form.get("default_pct") or "0")
                if dp is None:
                    return _ko("% par défaut invalide")
                d["settings"]["default_pct"] = dp
            _save(d)
        _CACHE.clear()
        return jsonify({"ok": True})

    @app.route("/paieequipe/pay/period_end", methods=["POST"])
    def pe_period_end():
        """Décale la clôture d'UNE quinzaine (« petites différences »)."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        cle = request.form.get("period") or ""
        if not _parse_periode(cle):
            return _ko("Quinzaine invalide")
        fin = (request.form.get("end") or "").strip()[:16]
        with _LOCK:
            d = _load()
            if not fin:
                d["period_ends"].pop(cle, None)
            else:
                try:
                    nouv = _dt.datetime.strptime(fin, "%Y-%m-%dT%H:%M").replace(second=59)
                except ValueError:
                    return _ko("Date/heure invalide")
                nb = len(cutoffs(d["settings"]))
                prec = fin_periode(d, _precedente(cle, nb))
                suiv = fin_periode(d, _suivante(cle, nb))
                if not prec < nouv < suiv:
                    return _ko("La clôture doit tomber entre la fin de la quinzaine "
                               "précédente (%s) et celle de la suivante (%s)." % (_fr(prec), _fr(suiv)))
                d["period_ends"][cle] = fin
            _save(d)
        _CACHE.clear()
        return jsonify({"ok": True})

    @app.route("/paieequipe/pay/rate", methods=["POST"])
    def pe_rate():
        """Taux EUR→USD saisi à la main pour une période (vide = revenir au cours)."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        with _LOCK:
            d = _load()
            pl = _plage_requete(d, request.form)
            if not pl.get("ok"):
                return _ko(pl.get("error"))
            v = (request.form.get("rate") or "").strip().replace(",", ".")
            if not v:
                d["rates"].pop(pl["key"], None)
            else:
                try:
                    taux = float(v)
                except ValueError:
                    return _ko("Taux invalide")
                if not 0.5 <= taux <= 2:
                    return _ko("Taux hors de toute vraisemblance (0,5 à 2)")
                d["rates"][pl["key"]] = taux
            _save(d)
        return jsonify({"ok": True})

    @app.route("/paieequipe/pay/paid", methods=["POST"])
    def pe_paid():
        """Marque payés un ou plusieurs membres (uids) pour une quinzaine close."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        cle = request.form.get("period") or ""
        if not _parse_periode(cle):
            return _ko("« Payé » se marque sur une quinzaine, pas sur une période libre.")
        paye = request.form.get("paid") == "1"
        uids = [u.strip() for u in (request.form.get("uids") or request.form.get("uid") or "").split(",") if u.strip()]
        if not uids:
            return _ko("Aucun membre désigné")
        ann = annuaire()
        with _LOCK:
            d = _load()
            pl = plage(d, cle)
            lignes = {}
            if paye:
                if pl["end"] >= _maintenant():
                    return _ko("La quinzaine n'est pas encore close : rien à payer avant %s." % _fr(pl["end"]))
                r = releve_periode(pl)
                if not r.get("ok") or r.get("stale"):
                    return _ko("Relevé MyPuls indisponible : impossible de figer le montant payé.")
                lignes = {x["uid"]: x for x in calcul_paie(d, r, ann.get("membres") or {})["rows"]}
            for uid in uids:
                pk = "%s|%s" % (cle, uid)
                if not paye:
                    d["paid"].pop(pk, None)
                    continue
                if pk in d["paid"]:
                    continue
                x = lignes.get(uid)
                if not x:
                    return _ko("Membre introuvable sur cette quinzaine")
                d["paid"][pk] = {"at": _maintenant().strftime("%Y-%m-%dT%H:%M"),
                                 "by": username() or "",
                                 "calc": {k: x[k] for k in ("n", "eur", "usd", "eur_usd", "net_usd",
                                                            "pct", "pay", "calc")}}
            _save(d)
        return jsonify({"ok": True})
