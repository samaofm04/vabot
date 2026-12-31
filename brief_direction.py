# -*- coding: utf-8 -*-
"""brief_direction.py — le brief du matin, pour le proprietaire seul.

UN message a 9 h : la veille (net du chat par model face au meme jour de la
semaine d'avant, absents et retards, VA a payer sans adresse), puis ce qui
attend une decision (pages demandees par des VA, absences annoncees, recrues).
Un seul message et pas deux : ces demandes sont rares (4 le 31/12/2026), un
second message chaque matin n'aurait presque rien dit.

EN ESSAI PAR DEFAUT : le brief se compose et s'ecrit dans data/brief_direction.json,
RIEN ne part. Il ne part que si data/brief_direction_reglages.json dit
{"mode": "reel", "chat_id": <son Telegram>} — fichier absent, illisible ou
autre mot = essai ; sans chat_id, ou s'il a change chez tg_perso, rien ne part.

OU IL PARTIRAIT : le Telegram prive du proprietaire, deja relie a son bot perso
par « /proprio <code> » (tg_perso, proprio_chat_id). JAMAIS le groupe des
alertes SFS (alertes_echeances) : le brief porte des montants, et d'autres
lisent ce groupe.

UNE SOURCE ILLISIBLE S'ECRIT « — » AVEC SA RAISON, JAMAIS 0 : « 0 absent » un
matin ou le releve est casse ferait croire que tout le monde etait la.

Trois etages : mesurer() lit, composer() ecrit le texte (pure, sans disque ni
reseau), tour() decide si c'est l'heure et note. Appele toutes les 15 min par
cogs/alertes.py, sur la seule machine de production.
"""
from __future__ import annotations

import html
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER = DATA_DIR / "brief_direction.json"
REGLAGES = DATA_DIR / "brief_direction_reglages.json"
PARIS = ZoneInfo("Europe/Paris")

#: 9 h, et jusqu'a 22 h si le bot etait arrete a 9 h : un brief en retard vaut
#: mieux qu'un matin sans rien.
HEURES = (9, 22)
JOURNAL_MAX = 30
ESSAIS_MAX = 3
MODELS_MAX = 8
NOMS_MAX = 8
DEMANDES_MAX = 6
#: Infloww se lit en une minute environ quand rien n'est en memoire ; personne
#: n'attend devant un ecran ici.
ATTENTE_INFLOWW_S = 120
#: La lecture des VA est refaite toutes les deux heures : plus vieille que ca, elle
#: est en panne, et son nombre ne vaut plus rien.
LOT_VIEUX_S = 36 * 3600
TEXTE_MAX = 4000                    # Telegram coupe a 4096

#: Un passage dure plusieurs minutes (Infloww) : le cog recharge pendant ce
#: temps en lancerait un second, qui lirait le journal avant la note du premier.
_TOUR = threading.Lock()

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre")


# ─── lire ────────────────────────────────────────────────────────────────────

def _json(chemin, lire=safe_json.load) -> Dict[str, Any]:
    """Le fichier, {} s'il n'existe pas encore. LEVE s'il existe sans se lire :
    les lecteurs des modules rendent {} dans ce cas, et « rien n'attend »
    s'ecrirait alors sur un fichier casse."""
    if not Path(chemin).exists():
        return {}
    d = lire(chemin, default=None)
    if not isinstance(d, dict):
        raise ValueError(f"{Path(chemin).name} illisible")
    return d


def lire_net(jour: date) -> Dict[str, Any]:
    """Le net du chat par model, ce jour et sept jours plus tot, par la porte de
    la page Revenus chatteurs : le brief et la page disent le meme chiffre."""
    import mypuls
    import revenus_chatteurs as rc
    import revenus_managers as rm
    taux = float(mypuls.get_eur_usd_rate()["rate"])
    comptes = rc.comptes()

    def un(j: date) -> Dict[str, Any]:
        res = rc.stats_equipe(j.isoformat(), j.isoformat(), attente=ATTENTE_INFLOWW_S)
        if not res.get("ok"):
            raise RuntimeError("MyPuls ne répond pas")
        mat = rm.matrice(res.get("transactions") or [], taux, {**comptes, **rc.comptes_infloww(res)})
        i = res.get("infloww") or {}
        manque = ""
        if res.get("perime"):
            manque = "MyPuls ne répond pas, chiffres d'une lecture d'avant"
        elif i.get("en_cours"):
            manque = "sans Infloww, encore en lecture"
        elif i.get("erreurs"):
            manque = "Infloww incomplet"
        autres = int(i.get("ecartees") or 0)
        return {"models": {k: {"nom": l["nom"], "net": l["total"]} for k, l in mat["lignes"].items()},
                "manque": manque, "ecartees": mat["ecartees"], "autre_devise": autres}
    cur = un(jour)
    try:
        avant = un(jour - timedelta(days=7))
    except Exception as e:                              # noqa: BLE001
        # le net d'hier se donne quand meme, sans sa comparaison
        avant = {"models": None, "manque": raison(e), "ecartees": 0}
    return {"jour": cur, "avant": avant}


def lire_presence(jour: date) -> Dict[str, Any]:
    """Absents et retards, dans les rapports deja ecrits : le planning
    (_rm_chatteurs) est enferme dans create_app, et le pointage automatique y a
    deja range chaque chatteur attendu. Le choix d'un manager passe devant."""
    import rapport_managers as rp
    out: Dict[str, Any] = {"absents": [], "retards": [], "justifies": 0, "inconnus": 0,
                           "vus": 0, "sans_releve": 0}
    for marche in rp.MARCHES:
        for shift in rp.SHIFTS:
            chemin = rp.chemin_json(jour.isoformat(), marche, shift)
            if not _json(chemin):
                out["sans_releve"] += 1
                continue
            for nom, c in rp.charger(jour.isoformat(), marche, shift)["chatteurs"].items():
                out["vus"] += 1
                etat = rp.etat_effectif(c)
                x = {"nom": nom, "shift": f"{marche} {shift.replace('-', 'h-')}h"}
                if etat == "absent":
                    out["absents"].append(x)
                elif etat == "retard":
                    m = re.search(r"\((\d+) min de retard\)", str(c.get("auto_motif") or ""))
                    out["retards"].append(dict(x, minutes=int(m.group(1)) if m else None))
                elif etat in ("absent_j", "retard_j"):
                    out["justifies"] += 1
                elif not etat:
                    out["inconnus"] += 1
    if not out["vus"]:
        raise RuntimeError("aucun rapport relevé ce jour-là")
    return out


def lire_adresses(jour: date) -> Dict[str, Any]:
    """Les VA qui ont GAGNE quelque chose cette quinzaine sans avoir donne
    d'adresse. Pas tous les « a renseigner » de /trust/liens : le 31/12/2026
    ils etaient 299, dont 65 seulement avaient de l'argent a recevoir."""
    import stats_trust as st
    import suivi_va
    adresses = suivi_va.paiements()
    if adresses is None:
        raise RuntimeError("adresses illisibles")
    debut = jour.replace(day=1 if jour.day <= 15 else 16).isoformat()
    lots = [l for k, l in (_json(st.LOTS_FICHIER).get("lots") or {}).items()
            if k.split("|")[0] == debut and k.split("|")[-1] >= jour.isoformat()
            and isinstance(l, dict) and not l.get("incomplet")]
    if not lots:
        raise RuntimeError("quinzaine pas encore lue")
    lot = max(lots, key=lambda l: float(l.get("fin") or 0))
    if time.time() - float(lot.get("fin") or 0) > LOT_VIEUX_S:
        raise RuntimeError("dernière lecture trop vieille")
    par, sans, pas_lus = {}, 0, 0
    for p in lot.get("gens") or []:
        cle = f"{p['gid']}:{p['uid']}"
        gagne = (lot["lignes"].get(cle) or {}).get("gagne")
        if (adresses.get(cle) or {}).get("adresse"):
            continue
        if gagne is None:
            pas_lus += 1
        elif gagne > 0:
            sans += 1
            par[p["plateforme"]] = par.get(p["plateforme"], 0) + 1
    return {"sans": sans, "par": par, "pas_lus": pas_lus}


def _lien(gid: Any, salon: Any, message: Any) -> str:
    return f"https://discord.com/channels/{gid}/{salon}/{message}" if gid and salon and message else ""


def lire_pages(_jour: date) -> List[Dict[str, Any]]:
    import pages_va
    import recrutement_confirme as rc
    noms = {g: n for g, n in rc.TRUST.values()}
    return [{"quoi": f"Page demandée par un VA, {noms.get(str(x.get('gid')), 'autre serveur')}",
             "ts": float(x.get("quand") or 0),
             # la copie du staff d'abord : c'est la que se trouvent ✅ et ❌
             "lien": _lien(x.get("gid"), x.get("staff_salon"), x.get("staff_message"))
             or _lien(x.get("gid"), x.get("salon"), x.get("message"))}
            for x in (_json(pages_va.FICHIER).get("demandes") or {}).values()
            if isinstance(x, dict) and x.get("etat") == "attente"]


def lire_absences(_jour: date) -> List[Dict[str, Any]]:
    import absences_chatteurs as ab
    d = _json(ab.FICHIER_ETAT)
    lot = [x for x in (d.get("demandes") or {}).values() if x.get("statut") == "attente"]
    gid = ""
    if lot:
        try:
            import pointage_discord
            gid = pointage_discord.guilde() or ""
        except Exception:                               # noqa: BLE001
            pass                                        # sans lien, la demande se dit quand meme
    return [{"quoi": f"{ab.TYPES.get(x.get('type'), 'Absence')} annoncé{'' if x.get('type') == 'retard' else 'e'} par {x.get('nom')}",
             "ts": float(x.get("ts") or 0),
             "lien": _lien(gid, (d.get("salons") or {}).get("demandes"), x.get("message"))} for x in lot]


def lire_recrues(_jour: date) -> List[Dict[str, Any]]:
    import recrutement_confirme as rc
    d = _json(rc.FICHIER)
    return [{"quoi": "Recrue à confirmer", "ts": rc._ts(x.get("arrivee")) or 0,
             "lien": _lien(rc.GID, d.get("salon"), x.get("message"))}
            for x in (d.get("recrues") or {}).values()
            if isinstance(x, dict) and x.get("statut") == rc.A_CONFIRMER]


SOURCES: Dict[str, Callable[[date], Any]] = {
    "net": lire_net, "presence": lire_presence, "adresses": lire_adresses,
    "pages": lire_pages, "absences": lire_absences, "recrues": lire_recrues}


def raison(e: BaseException) -> str:
    """Seuls nos propres messages sont recopies. Celui d'une panne reseau porte
    l'adresse appelee, et celle de Telegram contient le jeton du bot."""
    return str(e)[:120] if type(e) in (RuntimeError, ValueError) else type(e).__name__


def mesurer(jour: date, sources: Optional[Dict[str, Callable]] = None) -> Dict[str, Dict[str, Any]]:
    """{source: {"ok": valeur} ou {"erreur": raison}} : une source en panne
    n'emporte pas les autres."""
    out = {}
    for nom, lire in (SOURCES if sources is None else sources).items():
        try:
            out[nom] = {"ok": lire(jour)}
        except Exception as e:                          # noqa: BLE001
            out[nom] = {"erreur": raison(e)}
            print(f"[brief] {nom} : {raison(e)}", flush=True)
    return out


# ─── ecrire ──────────────────────────────────────────────────────────────────

def _usd(v: float) -> str:
    return f"{round(v):,}".replace(",", " ") + " $"


def _ecart(v: float, avant: Optional[float]) -> str:
    if avant is None:
        return ""
    if avant <= 0:
        return " (rien la semaine d'avant)" if v > 0 else ""
    p = round(100 * (v - avant) / avant)
    return f" ({'+' if p > 0 else ''}{p} %)"


def _noms(lot: List[str]) -> str:
    return ", ".join(lot[:NOMS_MAX]) + (f" et {len(lot) - NOMS_MAX} autres" if len(lot) > NOMS_MAX else "")


def _bloc_net(m: Dict[str, Any], jour: date) -> List[str]:
    if "erreur" in m:
        return [f"💰 Net du chat : — ({m['erreur']})"]
    cur, av = m["ok"]["jour"], m["ok"]["avant"]
    # deux lectures incompletes ne se comparent pas : Infloww absent d'un seul
    # cote ferait « -60 % » sans qu'une vente ait bouge
    comparable = av["models"] is not None and not cur["manque"] and not av["manque"]
    avant = av["models"] if comparable else None

    def d_avant(k):
        return None if avant is None else (avant.get(k) or {}).get("net", 0.0)
    total = sum(x["net"] for x in cur["models"].values())
    t_avant = None if avant is None else sum(x["net"] for x in avant.values())
    suite = f" face au {JOURS[jour.weekday()]} d'avant" if t_avant else ""
    out = [f"💰 Net du chat : {_usd(total)}" + _ecart(total, t_avant) + suite]
    if cur["manque"]:
        out.append(f"⚠️ {cur['manque']}")
    elif not comparable:
        out.append(f"⚠️ pas de comparaison ({av['manque']})")
    # une model tombee a 0 hier doit se voir : c'est justement l'alerte
    cles = [k for k in set(cur["models"]) | set(avant or {})
            if (cur["models"].get(k) or {}).get("net", 0) or (d_avant(k) or 0)]
    net = {k: (cur["models"].get(k) or {}).get("net", 0.0) for k in cles}
    cles.sort(key=lambda k: (-net[k], -(d_avant(k) or 0), k))
    for k in cles[:MODELS_MAX]:
        nom = (cur["models"].get(k) or (avant or {}).get(k))["nom"]
        out.append(f"• {nom} : {_usd(net[k])}{_ecart(net[k], d_avant(k))}")
    reste = cles[MODELS_MAX:]
    if reste:
        out.append(f"• {len(reste)} autre{'s' if len(reste) > 1 else ''} : {_usd(sum(net[k] for k in reste))}")
    if cur["ecartees"]:
        out.append(f"⚠️ {cur['ecartees']} vente{'s' if cur['ecartees'] > 1 else ''} sans model, pas comptée{'s' if cur['ecartees'] > 1 else ''}")
    n = cur.get("autre_devise") or 0
    if n:
        out.append(f"⚠️ {n} vente{'s' if n > 1 else ''} Infloww dans une autre devise, pas comptée{'s' if n > 1 else ''}")
    return out


def _bloc_presence(m: Dict[str, Any]) -> List[str]:
    if "erreur" in m:
        return [f"👥 Absents et retards : — ({m['erreur']})"]
    p = m["ok"]
    out = [f"❌ Absents : {len(p['absents'])}"]
    if p["absents"]:
        out.append(_noms([f"{x['nom']} ({x['shift']})" for x in p["absents"]]))
    out.append(f"⏰ Retards : {len(p['retards'])}")
    if p["retards"]:
        pires = sorted(p["retards"], key=lambda x: -(x["minutes"] or 0))
        out.append(_noms([f"{x['nom']} {x['minutes']} min ({x['shift']})" if x["minutes"] is not None
                          else f"{x['nom']} ({x['shift']})" for x in pires]))
    notes = [f"{n} {t}{'s' if n > 1 else ''}" for n, t in
             ((p["justifies"], "justifié"), (p["inconnus"], "non vérifiable")) if n]
    if p["sans_releve"]:
        notes.append(f"{p['sans_releve']} shift{'s' if p['sans_releve'] > 1 else ''} sans relevé")
    if notes:
        out.append("En plus : " + ", ".join(notes))
    return out


def _bloc_adresses(m: Dict[str, Any]) -> List[str]:
    if "erreur" in m:
        return [f"💳 VA à payer sans adresse : — ({m['erreur']})"]
    a = m["ok"]
    det = ", ".join(f"{k} {n}" for k, n in sorted(a["par"].items(), key=lambda x: -x[1]))
    out = [f"💳 VA à payer sans adresse : {a['sans']}" + (f" ({det})" if det else "")]
    if a["pas_lus"]:
        out.append(f"⚠️ {a['pas_lus']} VA pas lus")
    if a["sans"]:
        out.append("https://youl4b.com/trust/liens")
    return out


def _depuis(ts: float, maintenant: datetime) -> str:
    if not ts:
        return ""
    j = (maintenant.date() - datetime.fromtimestamp(ts, PARIS).date()).days
    return ", depuis aujourd'hui" if j <= 0 else f", depuis {j} jour{'s' if j > 1 else ''}"


def _bloc_decisions(mesures: Dict[str, Any], maintenant: datetime) -> List[str]:
    lot, pannes = [], []
    for source, lib in (("pages", "pages des VA"), ("absences", "absences"), ("recrues", "recrues")):
        m = mesures.get(source) or {"erreur": "pas lu"}
        if "erreur" in m:
            pannes.append(f"— {lib} : {m['erreur']}")
        else:
            lot += m["ok"]
    if not lot and not pannes:
        return []                           # rien n'attend : pas de ligne pour le dire
    lot.sort(key=lambda x: x["ts"] or 0)    # le plus vieux d'abord
    out = [f"🗳️ Attend une décision : {len(lot) or '—'}"]     # une source en panne : pas de 0
    for x in lot[:DEMANDES_MAX]:
        out.append(f"• {x['quoi']}{_depuis(x['ts'], maintenant)}")
        if x["lien"]:
            out.append(x["lien"])
    if len(lot) > DEMANDES_MAX:
        out.append(f"• et {len(lot) - DEMANDES_MAX} de plus")
    return out + pannes


def composer(jour: date, mesures: Dict[str, Any], maintenant: datetime) -> str:
    """Le message. Pure : memes mesures, meme texte."""
    rate = {"erreur": "pas lu"}

    def bloc(lib, faire, *a):
        # une valeur mal formee ne doit pas emporter les autres blocs
        try:
            return faire(*a)
        except Exception as e:                          # noqa: BLE001
            print(f"[brief] {lib} : {type(e).__name__}", flush=True)
            return [f"⚠️ {lib} : — ({type(e).__name__})"]
    blocs = [[f"☀️ {JOURS[jour.weekday()].capitalize()} {jour.day} {MOIS[jour.month - 1]}"],
             bloc("Net du chat", _bloc_net, mesures.get("net") or rate, jour),
             bloc("Absents et retards", _bloc_presence, mesures.get("presence") or rate),
             bloc("VA à payer sans adresse", _bloc_adresses, mesures.get("adresses") or rate),
             bloc("Attend une décision", _bloc_decisions, mesures, maintenant)]
    texte = "\n\n".join("\n".join(b) for b in blocs if b)
    if len(texte) > TEXTE_MAX:              # a la ligne, et dit
        texte = texte[:TEXTE_MAX - 40].rsplit("\n", 1)[0] + "\n⚠️ message trop long, fin coupée"
    return texte


# ─── envoyer, ou pas ─────────────────────────────────────────────────────────

def _journal(etat: Dict[str, Any]) -> List[Dict[str, Any]]:
    j = etat.get("journal")
    return [x for x in j if isinstance(x, dict)] if isinstance(j, list) else []


def mode(reglages=None) -> str:
    try:                                                # le mode : jamais de la copie .prev
        return "reel" if _json(reglages or REGLAGES, safe_json.load_reglages).get("mode") == "reel" else "essai"
    except Exception:                                   # noqa: BLE001
        return "essai"


def envoyer_prive(texte: str) -> Tuple[str, str]:
    """(« envoye » | « refuse » | « incertain », raison), sur son Telegram a lui."""
    import tg_perso
    cfg = tg_perso.load_cfg()
    token, chat = str(cfg.get("token") or "").strip(), cfg.get("proprio_chat_id")
    if not token or not chat:
        return "refuse", "son Telegram n'est pas relié au bot (/proprio)"
    # tg_perso prend pour proprietaire QUICONQUE relie ce bot a son compte par
    # Telegram Business, sans code (_traiter_connexion). Des fans connaissent ce
    # bot : sans ce numero note a la main, les montants pourraient aller chez eux.
    try:
        attendu = _json(REGLAGES, safe_json.load_reglages).get("chat_id")
    except ValueError as e:
        return "refuse", raison(e)
    if not attendu:
        return "refuse", "chat_id absent de brief_direction_reglages.json"
    if str(attendu) != str(chat):
        return "refuse", "le Telegram relié au bot a changé : vérifier avant d'envoyer"
    try:
        tg_perso._api(token, "sendMessage", chat_id=chat, text=texte, disable_web_page_preview=True)
        return "envoye", ""
    except RuntimeError as e:               # Telegram a repondu non : rien n'est parti
        return "refuse", raison(e)
    except Exception as e:                  # noqa: BLE001
        # coupe en route : peut-etre parti. Le renvoyer en ferait deux.
        return "incertain", raison(e)


def tour(maintenant: Optional[datetime] = None, **k) -> str:
    """Un passage, un seul a la fois (« deja en cours » sinon). Voir _passage."""
    if not _TOUR.acquire(blocking=False):
        return "deja en cours"
    try:
        return _passage(maintenant, **k)
    finally:
        _TOUR.release()


def _passage(maintenant: Optional[datetime] = None, *, fichier=None, reglages=None,
         sources: Optional[Dict[str, Callable]] = None,
         envoyer: Optional[Callable[[str], Tuple[str, str]]] = None) -> str:
    """Un passage. Rend ce qui s'est passe : « hors heures », « deja fait »,
    « essai », « envoye », « refuse », « incertain », « illisible »."""
    maintenant = maintenant or datetime.now(PARIS)
    fichier = Path(fichier or FICHIER)
    if not HEURES[0] <= maintenant.hour < HEURES[1]:
        return "hors heures"
    try:
        etat = _json(fichier)
    except ValueError as e:
        # sans l'etat, impossible de savoir s'il est deja parti : on se tait
        print(f"[brief] {raison(e)} : aucun brief tant que ce fichier est cassé", flush=True)
        return "illisible"
    journal = _journal(etat)
    aujourdhui = maintenant.date().isoformat()
    x = next((j for j in journal if j.get("le") == aujourdhui), None)
    m = mode(reglages)
    if x:
        # un envoi refuse se retente, avec le MEME texte ; un brief d'essai ne
        # part pas apres coup si l'interrupteur bouge dans la journee
        if not (m == "reel" and x.get("mode") == "reel" and x.get("etat") == "refuse"
                and int(x.get("essais") or 0) < ESSAIS_MAX):
            return "deja fait"
    else:
        veille = maintenant.date() - timedelta(days=1)
        x = {"le": aujourdhui, "jour": veille.isoformat(), "quand": maintenant.isoformat(timespec="seconds"),
             "mode": m, "destinataire": "Telegram privé du propriétaire",
             "texte": composer(veille, mesurer(veille, sources), maintenant), "etat": "essai", "essais": 0}
        journal = [x] + journal[:JOURNAL_MAX - 1]
    if m == "reel":
        # note AVANT d'envoyer : le bot redemarre a chaque mise en ligne, et un
        # arret entre l'envoi et la note en ferait partir un second
        x["etat"], x["essais"] = "incertain", int(x.get("essais") or 0) + 1
    if not safe_json.write(fichier, {"journal": journal}):
        print("[brief] journal non écrit : rien n'est envoyé", flush=True)
        return "illisible"
    if m == "reel":
        x["etat"], x["erreur"] = (envoyer or envoyer_prive)(x["texte"])
        safe_json.write(fichier, {"journal": journal})
    print(f"[brief] {x['jour']} : {x['etat']}" + (f" ({x['erreur']})" if x.get("erreur") else ""), flush=True)
    return x["etat"]


# ─── la page ─────────────────────────────────────────────────────────────────

ETATS = {"essai": "Essai, rien n'est parti", "envoye": "Envoyé", "refuse": "Pas parti", "incertain": "Peut-être parti"}


def page_html(journal: List[Dict[str, Any]], mode_: str) -> str:
    def carte(x):
        t = re.sub(r"(https://[^\s<]+)", r"<a href='\1' target='_blank' rel='noopener'>\1</a>",
                   html.escape(str(x.get("texte") or "")))
        etat = ETATS.get(str(x.get("etat")), "?") + (f" : {x['erreur']}" if x.get("erreur") else "")
        return (f"<article><p class='e'>{html.escape(str(x.get('quand') or '')[:16].replace('T', ' '))}"
                f" · {html.escape(etat)}</p><div class='b'>{t}</div></article>")
    corps = "".join(carte(x) for x in journal) or "<p class='e'>Le premier brief arrive à 9 h.</p>"
    return ("<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'><meta name='robots' content='noindex'>"
            "<title>Brief du matin</title><style>"
            "body{margin:0;background:#0f0f11;color:#f4f4f5;font:15px/1.5 -apple-system,system-ui,sans-serif}"
            "main{max-width:560px;margin:0 auto;padding:24px 16px 60px}h1{font-size:22px;margin:0 0 18px}"
            "h1 span{font-size:12px;border:1px solid #373a3f;border-radius:7px;padding:3px 9px;margin-left:8px;color:#a1a1aa}"
            ".b{white-space:pre-wrap;overflow-wrap:anywhere;background:#1c1e20;border:1px solid #373a3f;border-radius:14px;"
            "padding:14px 16px}.e{color:#a1a1aa;font-size:12.5px;margin:18px 0 6px}a{color:#ff6b35}</style></head><body><main>"
            f"<h1>☀️ Brief du matin<span>{'Réel' if mode_ == 'reel' else 'Essai'}</span></h1>{corps}</main></body></html>")


def register(app, deps: Dict[str, Any]) -> None:
    """GET /brief-matin, le compte du proprietaire seulement : un autre admin ne
    voit pas ces montants par ici. Lecture seule, aucune route POST."""
    from flask import Response, redirect

    @app.route("/brief-matin")
    def brief_matin_page():
        if not deps["is_auth"]() or not deps["is_proprio"]():
            return redirect("/")
        try:
            journal = _journal(_json(FICHIER))
        except ValueError as e:
            return Response(html.escape(raison(e)), status=500, mimetype="text/plain")
        r = Response(page_html(journal, mode()), mimetype="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r
