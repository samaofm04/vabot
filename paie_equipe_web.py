"""paie_equipe_web.py — Paie par équipe, par quinzaine, à date et heure fixes.

Ce que fait la page (Finances > Paie équipes) :

- chaque MANAGER saisit les membres de son équipe (noms tels qu'ils
  apparaissent dans MyPuls) ;
- la personne qui gère la paye choisit une équipe et une quinzaine, et lit
  pour chaque membre : le net produit (ventes MyPuls attribuées), sa
  conversion en dollars, le % appliqué et le montant à verser — avec le
  calcul écrit en entier pour pouvoir le vérifier ;
- les quinzaines se ferment à une DATE et une HEURE fixes (par défaut le 15 à
  23:59 et le dernier jour du mois à 23:59), réglables ; une quinzaine donnée
  peut être décalée à la main (« petites différences ») ;
- à la clôture, la paye sort toute seule : un fil d'arrière-plan relève les
  ventes et FIGE le résultat (même chiffre demain qu'aujourd'hui), le bouton
  « Recalculer » le relit si MyPuls a rattaché des ventes en retard.

RÈGLES D'ARGENT reprises de l'existant (voir mypuls.py / ventes_export.py) :
- le montant d'une vente est `amount` (la colonne « Montant net » de MyPuls),
  PAS `net` qui retire déjà 20 % sur OnlyFans. L'autre base (« après frais
  plateforme ») reste disponible en réglage, explicitement ;
- EUR (MyM) converti en USD, USD (OnlyFans) pris tel quel ;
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
BASES = {"amount": "Montant net MyPuls (comme la page Revenus)",
         "after_fees": "Après frais plateforme (OF −20 %, MyM déjà net)"}


# ─────────────────────────────── stockage ────────────────────────────────

def _vide() -> dict:
    return {"settings": {}, "teams": {}, "paid": {}, "period_ends": {}, "rates": {}}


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


# ───────────────────────────── ventes MyPuls ─────────────────────────────

def _quand(brut: str):
    t = str(brut or "").strip()
    if not t:
        return None
    t = t.replace("T", " ")[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S",
                "%d/%m/%Y %H:%M"):
        try:
            return _dt.datetime.strptime(t, fmt)
        except ValueError:
            pass
    return None


def agreger_ventes(ventes, debut: _dt.datetime, fin: _dt.datetime) -> dict:
    """Ventes brutes de l'API -> totaux par chatteur, sur [début, fin].

    Pur (aucun réseau) : c'est la partie qui porte de l'argent, testée seule.
    """
    from ventes_export import est_non_attribue
    par = {}
    illisibles = {"n": 0, "eur": 0.0, "usd": 0.0}
    non_attr = {"n": 0, "eur": 0.0, "usd": 0.0}
    n_ok = 0
    for v in ventes or []:
        nom = str(v.get("attributed_user") or v.get("chatter") or "").strip()
        cur = "USD" if "USD" in str(v.get("currency") or "").upper() or "$" in str(v.get("currency") or "") else "EUR"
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
        if (not nom) or est_non_attribue(nom):
            non_attr["n"] += 1
            non_attr["eur" if cur == "EUR" else "usd"] += montant
            continue
        c = par.setdefault(_cle(nom), {"name": nom, "n": 0, "eur": 0.0, "usd": 0.0,
                                       "eur_af": 0.0, "usd_af": 0.0})
        c["n"] += 1
        if cur == "EUR":
            c["eur"] += montant
            c["eur_af"] += apres
        else:
            c["usd"] += montant
            c["usd_af"] += apres
    for c in par.values():
        for k in ("eur", "usd", "eur_af", "usd_af"):
            c[k] = round(c[k], 2)
    for blk in (illisibles, non_attr):
        blk["eur"] = round(blk["eur"], 2)
        blk["usd"] = round(blk["usd"], 2)
    return {"chatters": par, "illisibles": illisibles, "non_attribue": non_attr,
            "n_ventes": n_ok}


def _taux_pour(fin: _dt.datetime) -> dict:
    """Taux EUR→USD du jour de clôture (BCE), sinon le taux du jour."""
    import mypuls
    try:
        r = mypuls.get_eur_usd_rate_for_date(fin.strftime("%Y-%m-%d"))
        if float(r.get("rate") or 0) > 0:
            return {"rate": float(r["rate"]), "date": r.get("date") or "", "source": "BCE"}
    except Exception:
        pass
    try:
        r = mypuls.get_eur_usd_rate()
        return {"rate": float(r.get("rate") or 1.10), "date": r.get("date") or "",
                "source": r.get("source") or "jour"}
    except Exception:
        return {"rate": 1.10, "date": "", "source": "défaut"}


def relever(d: dict, cle: str) -> dict:
    """Interroge MyPuls pour une quinzaine. Réseau ; rend un relevé complet."""
    import mypuls
    debut, fin = bornes(d, cle)
    # L'API filtre par JOUR ; on élargit aux jours entiers puis on coupe à la
    # seconde ici — la clôture peut tomber en milieu de journée.
    r = mypuls.api_team_money(debut.strftime("%Y-%m-%d"), fin.strftime("%Y-%m-%d"))
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error") or "MyPuls indisponible"}
    agg = agreger_ventes(r.get("ventes") or [], debut, fin)
    agg.update({"ok": True, "period": cle,
                "start": debut.strftime("%Y-%m-%dT%H:%M:%S"),
                "end": fin.strftime("%Y-%m-%dT%H:%M:%S"),
                "fetched_at": _maintenant().strftime("%Y-%m-%dT%H:%M:%S"),
                "tronque": bool(r.get("tronque")),
                "rate": _taux_pour(fin)})
    return agg


_CACHE = {}          # cle -> (ts, relevé) pour les quinzaines ouvertes
_EN_COURS = {}       # cle -> threading.Lock : un seul relevé à la fois par quinzaine


def releve_periode(d: dict, cle: str, force: bool = False) -> dict:
    """Relevé d'une quinzaine : figé sur disque si close, cache 5 min sinon."""
    now = _maintenant()
    debut, fin = bornes(d, cle)
    if debut > now:
        return {"ok": True, "period": cle, "chatters": {}, "future": True,
                "illisibles": {"n": 0, "eur": 0, "usd": 0},
                "non_attribue": {"n": 0, "eur": 0, "usd": 0}, "n_ventes": 0,
                "rate": {"rate": 0, "source": "à venir"}}
    close = fin < now
    sig = "%s|%s" % (debut.isoformat(), fin.isoformat())
    if close and not force:
        f = _load_figees().get(cle)
        if f and f.get("sig") == sig:
            f["frozen"] = True
            return f
    if not close and not force:
        c = _CACHE.get(cle)
        if c and time.time() - c[0] < TTL_OUVERTE and c[1].get("sig") == sig:
            return c[1]
    verrou = _EN_COURS.setdefault(cle, threading.Lock())
    with verrou:
        r = relever(d, cle)
        if not r.get("ok"):
            # Jamais de faux zéro : on rend l'ancien relevé, marqué périmé.
            ancien = (_load_figees().get(cle) if close else (_CACHE.get(cle) or (0, None))[1])
            if ancien:
                ancien = dict(ancien, stale=True, stale_error=r.get("error"))
                return ancien
            return r
        r["sig"] = sig
        if close and not r.get("tronque"):
            with _LOCK:
                fg = _load_figees()
                ancien = fg.get(cle) or {}
                # Le taux saisi à la main survit à un nouveau relevé.
                if ancien.get("rate_manual"):
                    r["rate"] = ancien["rate"]
                    r["rate_manual"] = True
                fg[cle] = r
                _save_figees(fg)
            r = dict(r, frozen=True)
        else:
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
    if eur:
        etapes.append("%s × %s = %s" % (_fmt(eur, "€"), ("%.4f" % rate).replace(".", ","),
                                         _fmt(eur_en_usd, "$")))
    if usd:
        etapes.append("%s déjà en dollars" % _fmt(usd, "$"))
    if eur and usd:
        etapes.append("%s + %s = %s" % (_fmt(eur_en_usd, "$"), _fmt(usd, "$"), _fmt(total, "$")))
    etapes.append("%s × %s %% = %s" % (_fmt(total, "$"), ("%g" % pct).replace(".", ","), _fmt(pay, "$")))
    return {"n": int(stats.get("n") or 0), "eur": round(eur, 2), "usd": round(usd, 2),
            "eur_usd": eur_en_usd, "net_usd": total, "pct": pct, "pay": pay,
            "calc": etapes}


def _equipe_de(d: dict) -> dict:
    """Nom de membre (clé) -> id d'équipe."""
    out = {}
    for tid, t in d["teams"].items():
        for m in t.get("members") or []:
            out[_cle(m.get("name"))] = tid
    return out


def calcul_paie(d: dict, releve: dict, team_ids=None) -> dict:
    """Paie de chaque équipe sur un relevé. Pur (aucun réseau)."""
    base = d["settings"].get("base") or "amount"
    rate = float(((releve.get("rate") or {}).get("rate")) or 0) or 1.10
    chatters = releve.get("chatters") or {}
    cle_p = releve.get("period") or ""
    paid = d.get("paid") or {}
    equipes = []
    tot = {"net_usd": 0.0, "pay": 0.0, "paid": 0.0, "n_membres": 0}
    for tid, t in sorted(d["teams"].items(), key=lambda kv: _cle(kv[1].get("name"))):
        if team_ids is not None and tid not in team_ids:
            continue
        lignes = []
        for m in t.get("members") or []:
            k = _cle(m.get("name"))
            pk = "%s|%s" % (cle_p, k)
            p = paid.get(pk)
            if p:
                # Payé = figé : ce qui a été versé ne bouge plus, même si le %
                # ou les ventes changent après coup. L'écart est signalé.
                calc = dict(p.get("calc") or {})
                actuel = calcul_membre(chatters.get(k), float(m.get("pct") or 0), rate, base)
                calc["ecart"] = round(actuel["pay"] - float(calc.get("pay") or 0), 2)
            else:
                calc = calcul_membre(chatters.get(k), float(m.get("pct") or 0), rate, base)
            calc.update({"name": m.get("name"), "found": k in chatters,
                         "paid": bool(p), "paid_at": (p or {}).get("at"),
                         "paid_by": (p or {}).get("by")})
            lignes.append(calc)
        lignes.sort(key=lambda x: -x["pay"])
        st = {"net_usd": round(sum(x["net_usd"] for x in lignes), 2),
              "pay": round(sum(x["pay"] for x in lignes), 2),
              "paid": round(sum(x["pay"] for x in lignes if x["paid"]), 2)}
        for k in ("net_usd", "pay", "paid"):
            tot[k] += st[k]
        tot["n_membres"] += len(lignes)
        equipes.append({"id": tid, "name": t.get("name"), "manager": t.get("manager"),
                        "rows": lignes, "totals": st})
    for k in ("net_usd", "pay", "paid"):
        tot[k] = round(tot[k], 2)
    # Qui a vendu sans être dans aucune équipe : personne ne doit être oublié.
    dans = _equipe_de(d)
    orphelins = []
    for k, c in chatters.items():
        if k not in dans:
            orphelins.append({"name": c["name"], "n": c["n"],
                              "net_usd": round((c["eur_af" if base == "after_fees" else "eur"]) * rate
                                               + c["usd_af" if base == "after_fees" else "usd"], 2)})
    orphelins.sort(key=lambda x: -x["net_usd"])
    return {"teams": equipes, "totals": tot, "unassigned": orphelins,
            "rate": rate, "base": base}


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
            cle = _precedente(periode_de(d, now), nb)       # la dernière close
            _, fin = bornes(d, cle)
            if now >= fin + _dt.timedelta(minutes=DELAI_RELEVE_MIN):
                fg = _load_figees().get(cle)
                debut, _f = bornes(d, cle)
                sig = "%s|%s" % (debut.isoformat(), fin.isoformat())
                if (not fg or fg.get("sig") != sig) and \
                        time.time() - _DERNIER_ESSAI.get(cle, 0) > 3600:
                    _DERNIER_ESSAI[cle] = time.time()
                    r = releve_periode(d, cle, force=True)
                    print("[paie_equipe] relevé auto %s : %s" % (
                        cle, "ok" if r.get("frozen") else r.get("error") or "non figé"), flush=True)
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
        "<div id='pe-root' style='max-width:1400px;margin:0 auto;width:100%'>"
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

    Un rôle restreint (manager) ne voit et ne modifie QUE ses équipes, sans
    les montants ni les %. La paye et les % sont réservés aux accès complets.
    """
    from flask import request, jsonify, send_file

    _demarrer_fil()

    def _moi():
        return _cle(username() or "")

    def _peut_editer(t: dict) -> bool:
        return is_full() or (_moi() and _cle(t.get("manager")) == _moi())

    def _ko(msg, code=200):
        return jsonify({"ok": False, "error": msg}), code

    @app.route("/paieequipe/app.js")
    def pe_app_js():
        if not is_auth():
            return "", 401
        p = BOT_DIR / "paie_equipe_app.js"
        if not p.exists():
            return "// paie_equipe_app.js manquant", 404
        return send_file(str(p), mimetype="text/javascript", conditional=True)

    @app.route("/paieequipe/state")
    def pe_state():
        if not is_auth():
            return _ko("unauth", 401)
        try:
            d = _load()
        except Exception as e:
            return _ko(str(e))
        full = bool(is_full())
        periodes = liste_periodes(d)
        cle = request.args.get("period") or ""
        if not _parse_periode(cle):
            cle = next((p["key"] for p in periodes if p["current"]), periodes[0]["key"])
        mes = {tid: t for tid, t in d["teams"].items() if full or _cle(t.get("manager")) == _moi()}
        out = {"ok": True, "full": full, "me": username() or "",
               "period": cle, "periods": periodes,
               "pct_list_max": PCT_LISTE_MAX, "pct_max": PCT_MAX,
               "settings": {"cutoffs": cutoffs(d["settings"]),
                            "base": d["settings"].get("base") or "amount",
                            "bases": BASES} if full else {},
               "teams": [{"id": tid, "name": t.get("name"), "manager": t.get("manager"),
                          "members": [{"name": m.get("name"),
                                       **({"pct": m.get("pct")} if full else {})}
                                      for m in t.get("members") or []]}
                         for tid, t in sorted(mes.items(), key=lambda kv: _cle(kv[1].get("name")))]}
        if full:
            r = releve_periode(d, cle, force=request.args.get("refresh") == "1")
            if not r.get("ok"):
                out["error_releve"] = r.get("error")
            else:
                out["pay"] = calcul_paie(d, r)
                out["releve"] = {k: r.get(k) for k in ("start", "end", "fetched_at", "n_ventes",
                                                       "illisibles", "non_attribue", "tronque",
                                                       "frozen", "stale", "stale_error", "future",
                                                       "rate", "rate_manual")}
        return jsonify(out)

    @app.route("/paieequipe/chatters")
    def pe_chatters():
        """Noms connus de MyPuls, pour l'autocomplétion. Noms seulement.

        /users NE DONNE PAS LES NOMS : seulement user_id, présence et dernière
        activité (voir revenus_chatteurs.presence). La première version y
        cherchait name/username et rendait une liste vide. Le nom d'un membre
        n'existe que sur ses VENTES (`attributed_user`) : on prend donc ceux
        qui ont vendu sur la quinzaine en cours et les deux précédentes
        (relevés en cache ou figés, quelques requêtes au pire), plus les
        chatteurs déjà connus de la page Revenus.
        """
        if not is_auth():
            return _ko("unauth", 401)
        noms, sources, erreurs = {}, {"ventes": 0, "revenus": 0}, []
        try:
            d = _load()
            nb = len(cutoffs(d["settings"]))
            cle = periode_de(d, _maintenant())
            for _ in range(3):
                r = releve_periode(d, cle)
                if r.get("ok"):
                    for k, c in (r.get("chatters") or {}).items():
                        if k not in noms:
                            noms[k] = c["name"]
                            sources["ventes"] += 1
                else:
                    erreurs.append(r.get("error") or "relevé indisponible")
                cle = _precedente(cle, nb)
        except Exception as e:
            erreurs.append(str(e))
        try:
            import mypuls
            from ventes_export import est_non_attribue
            for k, meta in (mypuls._load_chatters() or {}).items():
                n = str((meta or {}).get("original_name") or k).strip()
                if n and _cle(n) not in noms and not est_non_attribue(n):
                    noms[_cle(n)] = n
                    sources["revenus"] += 1
        except Exception as e:
            erreurs.append(str(e))
        return jsonify({"ok": True, "names": sorted(noms.values(), key=str.lower),
                        "sources": sources, "errors": erreurs[:3]})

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
                t = d["teams"][tid] = {"members": [], "created_at": int(time.time()),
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
            _save(d)
        return jsonify({"ok": True})

    @app.route("/paieequipe/team/member_add", methods=["POST"])
    def pe_member_add():
        if not is_auth():
            return _ko("unauth", 401)
        nom = re.sub(r"\s+", " ", (request.form.get("name") or "").strip())[:60]
        if not nom:
            return _ko("Nom du membre manquant")
        from ventes_export import est_non_attribue
        if est_non_attribue(nom):
            return _ko("« %s » n'est pas une personne : MyPuls l'écrit quand une vente "
                       "n'est attribuée à personne." % nom)
        with _LOCK:
            d = _load()
            tid = request.form.get("team") or ""
            t = d["teams"].get(tid)
            if not t or not _peut_editer(t):
                return _ko("Équipe introuvable", 404)
            ailleurs = _equipe_de(d).get(_cle(nom))
            if ailleurs:
                # Un membre dans deux équipes serait payé deux fois.
                return _ko("%s est déjà dans l'équipe « %s »." % (
                    nom, d["teams"][ailleurs].get("name")))
            pct = _pct(request.form.get("pct")) if is_full() else None
            if pct is None:
                # Point de départ : le % déjà réglé pour ce chatteur sur la
                # page Revenus. La personne qui paye le change ensuite.
                try:
                    import mypuls
                    pct = float(mypuls.get_chatter_meta(nom).get("commission_pct") or 0)
                except Exception:
                    pct = 0.0
            t.setdefault("members", []).append({"name": nom, "pct": pct,
                                                "added_at": int(time.time()),
                                                "added_by": username() or ""})
            _save(d)
        return jsonify({"ok": True})

    @app.route("/paieequipe/team/member_remove", methods=["POST"])
    def pe_member_remove():
        if not is_auth():
            return _ko("unauth", 401)
        with _LOCK:
            d = _load()
            t = d["teams"].get(request.form.get("team") or "")
            if not t or not _peut_editer(t):
                return _ko("Équipe introuvable", 404)
            k = _cle(request.form.get("name"))
            avant = len(t.get("members") or [])
            t["members"] = [m for m in t.get("members") or [] if _cle(m.get("name")) != k]
            if len(t["members"]) == avant:
                return _ko("Membre introuvable")
            _save(d)
        return jsonify({"ok": True})

    # ---- paye (accès complets seulement) -------------------------------------

    def _admin():
        return is_auth() and is_full()

    @app.route("/paieequipe/pay/pct", methods=["POST"])
    def pe_pct():
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        pct = _pct(request.form.get("pct"))
        if pct is None:
            return _ko("Pourcentage invalide (0 à %g)" % PCT_MAX)
        with _LOCK:
            d = _load()
            t = d["teams"].get(request.form.get("team") or "")
            if not t:
                return _ko("Équipe introuvable", 404)
            k = _cle(request.form.get("name"))
            m = next((m for m in t.get("members") or [] if _cle(m.get("name")) == k), None)
            if not m:
                return _ko("Membre introuvable")
            m["pct"] = pct
            _save(d)
        return jsonify({"ok": True, "pct": pct})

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
        """Taux EUR→USD saisi à la main pour une quinzaine close."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        cle = request.form.get("period") or ""
        with _LOCK:
            fg = _load_figees()
            if cle not in fg:
                return _ko("Quinzaine pas encore figée : le taux se règle après la clôture")
            v = (request.form.get("rate") or "").strip().replace(",", ".")
            if not v:
                fg[cle]["rate"] = _taux_pour(_dt.datetime.strptime(fg[cle]["end"], "%Y-%m-%dT%H:%M:%S"))
                fg[cle].pop("rate_manual", None)
            else:
                try:
                    taux = float(v)
                except ValueError:
                    return _ko("Taux invalide")
                if not 0.5 <= taux <= 2:
                    return _ko("Taux hors de toute vraisemblance (0,5 à 2)")
                fg[cle]["rate"] = {"rate": taux, "date": "", "source": "manuel"}
                fg[cle]["rate_manual"] = True
            _save_figees(fg)
        return jsonify({"ok": True})

    @app.route("/paieequipe/pay/paid", methods=["POST"])
    def pe_paid():
        """Marque payé un membre (name) ou toute une équipe (sans name)."""
        if not _admin():
            return _ko("Réservé à la personne qui gère la paye", 403)
        cle = request.form.get("period") or ""
        if not _parse_periode(cle):
            return _ko("Quinzaine invalide")
        paye = request.form.get("paid") == "1"
        with _LOCK:
            d = _load()
            t = d["teams"].get(request.form.get("team") or "")
            if not t:
                return _ko("Équipe introuvable", 404)
            qui = request.form.get("name")
            membres = [m for m in t.get("members") or []
                       if qui is None or _cle(m.get("name")) == _cle(qui)]
            if not membres:
                return _ko("Membre introuvable")
            if paye:
                _, fin = bornes(d, cle)
                if fin >= _maintenant():
                    return _ko("La quinzaine n'est pas encore close : rien à payer avant %s." % _fr(fin))
                r = releve_periode(d, cle)
                if not r.get("ok") or r.get("stale"):
                    return _ko("Relevé MyPuls indisponible : impossible de figer le montant payé.")
                rate = float((r.get("rate") or {}).get("rate") or 0) or 1.10
                base = d["settings"].get("base") or "amount"
            for m in membres:
                pk = "%s|%s" % (cle, _cle(m.get("name")))
                if paye:
                    if pk in d["paid"]:
                        continue
                    calc = calcul_membre((r.get("chatters") or {}).get(_cle(m.get("name"))),
                                         float(m.get("pct") or 0), rate, base)
                    d["paid"][pk] = {"at": _maintenant().strftime("%Y-%m-%dT%H:%M"),
                                     "by": username() or "", "team": t.get("name"),
                                     "calc": calc}
                else:
                    d["paid"].pop(pk, None)
            _save(d)
        return jsonify({"ok": True})
