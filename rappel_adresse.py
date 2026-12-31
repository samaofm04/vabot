"""Rappel d'adresse de paiement avant la clôture de la quinzaine.

Constat du 31/12/2026 : 65 VA TRUST avaient quelque chose à recevoir sur la
quinzaine et aucune adresse USDC. Le seul rappel existant
(suivi_va.annoncer_primes) ne part qu'aux gagnants de la semaine ; les autres
étaient relancés à la main, le jour du paiement.

- de J-3 au dernier jour de la quinzaine : un rappel par personne, une fois.
  VA : dans son ticket, avec le bouton 💳. Chatteur : en message privé ;
- la veille de la clôture au soir : au propriétaire, la liste de ceux qui
  restent. En MESSAGE PRIVÉ Discord et pas par alertes_echeances : ce
  Telegram-là est un groupe, tout le monde y lirait les noms.

SEULS CEUX QUI ONT QUELQUE CHOSE À RECEVOIR. Sans ce tri, le rappel irait à
plus de cent VA d'un coup sur TRUST INSTAGRAM. Un montant illisible n'est pas
un zéro ni un dû : compté, dit, jamais relancé.

AUCUN MONTANT ne sort de ce module, pas même vers le propriétaire.

DEUX MODES (data/rappel_adresse.json, {"mode": ...}) : « essai », le défaut,
aussi quand le fichier manque ou est abîmé : chaque message est écrit au
journal, rien ne part. « reel » : les messages partent.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html as _html
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
CONFIG = DATA_DIR / "rappel_adresse.json"
JOURNAL = DATA_DIR / "rappel_adresse_journal.json"

JOURS_AVANT = 3
#: Deux passages par jour (heure de Paris) : lire la paie des chatteurs
#: interroge MyPuls, pas question de le faire à chaque réveil du démon.
HEURES = (11, 18)
FIN_HEURES = 22
ESSAIS_MAX = 3               # par passage et par envoi raté
#: Au-delà, la lecture des VA est trop vieille pour dire qui a gagné.
AGE_MAX_VA_S = 36 * 3600
CHEMIN = "/rappel-adresses"
PAGE_CHATTEUR = "https://youl4b.com/mes-revenus"

_VERROU = threading.Lock()
_DEMARRE = False


def mode() -> str:
    # lu sans safe_json.load : il se rabat sur l'ancienne version (.prev), et
    # un fichier effacé pour tout couper aurait remis « reel »
    try:
        d = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = None
    return "reel" if isinstance(d, dict) and d.get("mode") == "reel" else "essai"


# ─── quand ───────────────────────────────────────────────────────────────
def maintenant_paris() -> dt.datetime:
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("Europe/Paris"))


def quinzaine(jour: dt.date) -> Tuple[dt.date, dt.date]:
    import mes_revenus                       # la même que la page des chatteurs
    return mes_revenus.quinzaine(jour)


def passage_du(quand: dt.datetime) -> str:
    """« 2026-12-28 11 » : le passage dû à cet instant, "" hors fenêtre."""
    jour = quand.date()
    _d, fin = quinzaine(jour)
    if (fin - jour).days > JOURS_AVANT or not HEURES[0] <= quand.hour < FIN_HEURES:
        return ""
    return f"{jour.isoformat()} {max(h for h in HEURES if h <= quand.hour)}"


def heure_de_la_liste(quand: dt.datetime) -> bool:
    """La veille au soir ; le dernier jour aussi, si la veille a été manquée."""
    reste = (quinzaine(quand.date())[1] - quand.date()).days
    return reste == 0 or (reste == 1 and quand.hour >= HEURES[-1])


# ─── qui ─────────────────────────────────────────────────────────────────
def releve_vas(jour: dt.date) -> Tuple[List[Dict[str, Any]], List[str], bool]:
    """([VA avec un gain et sans adresse], remarques, lu ?).

    Les gains viennent de la lecture que stats_trust tient déjà à jour sur
    disque : relire tous les VA prendrait deux minutes et du quota GetMySocial."""
    import stats_trust
    import suivi_va
    import tickets_discord as tk
    debut = quinzaine(jour)[0].isoformat()
    d = safe_json.load(stats_trust.LOTS_FICHIER, None)
    lots = d.get("lots") if isinstance(d, dict) else None
    bons = [(float(l.get("fin") or 0), l) for k, l in (lots or {}).items()
            if str(k).startswith(debut + "|") and isinstance(l, dict) and not l.get("incomplet")
            and isinstance(l.get("lignes"), dict)
            # ni une lecture qui s'arrête au milieu de la quinzaine : ceux qui
            # n'ont gagné que depuis manqueraient sans que rien ne le dise
            and str(k).split("|")[-1] >= (jour - dt.timedelta(days=1)).isoformat()
            and time.time() - float(l.get("fin") or 0) < AGE_MAX_VA_S]
    if not bons:
        return [], ["VA : pas de lecture récente de la quinzaine"], False
    lot = max(bons, key=lambda x: x[0])[1]
    adresses = suivi_va.paiements()
    if adresses is None:
        # sans ça, un fichier abîmé ferait relancer tous ceux qui l'ont donnée
        return [], ["VA : adresses illisibles"], False
    # ce que la lecture n'a pas su lire (fiches, départs) se dit ici aussi
    rem = [f"VA : {r}" for r in lot.get("remarques") or []]
    if not lot.get("gens"):
        # des fiches illisibles rendent une lecture « complète » de zéro VA
        return [], rem or ["VA : aucun VA dans la dernière lecture"], False
    tickets = tk._etat_lu().get("tickets") or {}
    if not tickets:
        # _etat_lu rend {} sur un fichier abîmé : tous paraîtraient sans ticket
        return [], rem + ["VA : tickets illisibles"], False
    out, illisibles, partis = [], 0, 0
    for p in lot.get("gens") or []:
        cle = f"{p.get('gid')}:{p.get('uid')}"
        gagne = (lot["lignes"].get(cle) or {}).get("gagne")
        if gagne is None:
            illisibles += 1
            continue
        if float(gagne) <= 0 or cle in adresses:
            continue
        f = tickets.get(cle) or {}
        if f.get("parti"):
            partis += 1
            continue
        out.append({"cle": f"va:{cle}", "genre": "va", "groupe": f"TRUST {str(p.get('plateforme') or '').upper()}",
                    "nom": f"VA {p.get('numero') or '?'}", "gid": str(p.get("gid")), "uid": str(p.get("uid")),
                    "salon": str(f.get("salon") or ""),
                    "souci": "" if f.get("salon") else "pas de ticket"})
    if illisibles:
        rem.append(f"{illisibles} VA au gain illisible, non relancés")
    if partis:
        rem.append(f"{partis} VA partis du serveur, non relancés")
    return out, rem, True


def releve_chatteurs(jour: dt.date) -> Tuple[List[Dict[str, Any]], List[str], bool]:
    """([chatteurs avec une paie et sans adresse], remarques, lu ?) : la même
    base de paie que l'écran Revenus chatteurs (mypuls.base_paie_usd)."""
    import mes_revenus as mr
    import mypuls
    import revenus_chatteurs as rc
    import web_upload as w
    debut = quinzaine(jour)[0]
    res = rc.stats_equipe(debut.isoformat(), jour.isoformat(), use_cache=True)
    if not res.get("ok"):
        return [], ["Chatteurs : ventes illisibles"], False
    inf = res.get("infloww") or {}
    # Infloww absent : ses ventes manquent, on garde les autres et on repasse
    complet = not (inf.get("en_cours") or inf.get("erreurs"))
    rem = [] if complet else ["Chatteurs : ventes Infloww incomplètes"]
    fiches = mypuls._load_chatters()
    if not fiches:
        # le fichier abîmé rend {} : tout le monde paraîtrait sans adresse
        return [], ["Chatteurs : fiches de paie illisibles"], False
    taux = float(mypuls.get_eur_usd_rate()["rate"])
    membres = w._membres_chatting_par_rest()
    if membres is None:
        rem.append("Chatteurs : le bot ne voit pas le serveur de chatting")
        complet = False
    try:
        from revenus_names import chatter_display_names
        noms = chatter_display_names(mypuls.load_config().get("creators_cache") or {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[rappel-adresse] noms des chatteurs : {type(e).__name__}: {e}", flush=True)
        noms = {}
    periode = f"{debut.isoformat()}_{jour.isoformat()}"
    out: Dict[str, Dict[str, Any]] = {}
    for c in res.get("chatters") or []:
        cle = str(c.get("name") or "").strip().lower()
        if c.get("non_attribue") or not cle:
            continue
        pct = float(mypuls.get_chatter_meta(cle)["commission_pct"])
        if mypuls.base_paie_usd(c, taux) * pct <= 0 or mypuls.is_chatter_paid(cle, periode):
            continue
        f = fiches.get(cle) or {}
        discord = mr.norm(f.get("discord"))
        # deux comptes MyPuls pour une personne : l'adresse d'un seul suffit
        siennes, uid = mr.fiches_du_discord(discord, fiches, membres) if discord else ([cle], "")
        if any(str((fiches.get(k) or {}).get("crypto_address") or "").strip() for k in siennes or [cle]):
            continue
        # la clé est l'e-mail du compte MyPuls : ni au journal, ni sur la page
        nom = next((str(n) for n in (noms.get(cle), f.get("discord_nom"), f.get("original_name"))
                    if n and "@" not in str(n)), f"@{discord}" if discord else "sans nom")
        ident = uid or hashlib.sha256((discord or cle).encode()).hexdigest()[:12]
        out[ident] = {"cle": f"chatteur:{ident}", "genre": "chatteur", "groupe": "Chatteurs", "nom": nom,
                      "gid": "", "uid": uid, "salon": "",
                      "souci": "" if uid else ("introuvable sur Discord" if discord else "aucun Discord relié")}
    return list(out.values()), rem, complet


def releve(jour: dt.date) -> Tuple[List[Dict[str, Any]], List[str], bool]:
    gens, remarques, complet = [], [], True
    for nom, lire in (("VA", releve_vas), ("Chatteurs", releve_chatteurs)):
        try:
            g, r, lu = lire(jour)
        except Exception as e:                               # noqa: BLE001
            print(f"[rappel-adresse] {nom} : {type(e).__name__}: {e}", flush=True)
            g, r, lu = [], [f"{nom} : lecture en panne"], False
        gens += g
        remarques += r
        complet = complet and lu
    return gens, remarques, complet


# ─── quoi ────────────────────────────────────────────────────────────────
def message(p: Dict[str, Any], fin: dt.date) -> Dict[str, Any]:
    """Le corps du message Discord d'une personne."""
    tete = f"💳 La quinzaine se termine le **{fin.strftime('%d/%m')}**."
    if p["genre"] == "va":
        return {"content": f"<@{p['uid']}> {tete} Il manque ton **adresse USDC** pour ta paie.",
                "allowed_mentions": {"users": [p["uid"]]},
                # le bouton du ticket : tickets_discord traite déjà ce clic
                "components": [{"type": 1, "components": [
                    {"type": 2, "style": 1, "label": "Mon adresse USDC",
                     "custom_id": f"usdc:set:{p['uid']}", "emoji": {"name": "💳"}}]}]}
    return {"content": f"{tete} Il manque ton **adresse de paiement** : <{PAGE_CHATTEUR}>"}


def _par_groupe(gens: List[Dict[str, Any]]) -> List[Tuple[str, List[Dict[str, Any]]]]:
    g: Dict[str, List[Dict[str, Any]]] = {}
    for p in gens:
        g.setdefault(p["groupe"], []).append(p)
    return sorted(g.items())


def texte_liste(gens: List[Dict[str, Any]], remarques: List[str], fin: dt.date) -> str:
    lignes = [f"💳 **Sans adresse de paiement : {len(gens)}** · clôture le {fin.strftime('%d/%m')}"]
    # les remarques avant les noms : en dernier, la coupe finale les emportait
    lignes += [f"⚠️ {r[:200]}" for r in remarques[:5]]
    if len(remarques) > 5:
        lignes.append(f"⚠️ {len(remarques) - 5} autres remarques sur la page")
    groupes = _par_groupe(gens)
    place = min(380, (1800 - len("\n".join(lignes))) // max(1, len(groupes)) - 60)
    for groupe, ps in groupes:
        noms = [p["nom"] + (f" ({p['souci']})" if p.get("souci") else "") for p in ps]
        # Discord refuse au-delà de 2000 caractères ; ce qui est coupé est compté
        vus: List[str] = []
        for n in noms:
            if len(", ".join(vus + [n])) > place:
                break
            vus.append(n)
        reste = len(noms) - len(vus)
        lignes.append(f"**{groupe} ({len(ps)})** : " + ", ".join(vus) + (f" … et {reste} autres" if reste else ""))
    return "\n".join(lignes)[:1850] + f"\n<https://youl4b.com{CHEMIN}>"


# ─── envoyer (mode réel seulement) ───────────────────────────────────────
def _mp(uid: str, corps: Dict[str, Any]) -> str:
    """Message privé par le bot du serveur de chatting ; "" ou la raison. Le
    même chemin que web_upload._mr_mp, qui vit dans create_app et ne s'importe
    pas."""
    import verif_discord
    import web_upload as w
    serveur = w._chatting_par_rest()
    if not serveur:
        return "le bot ne voit pas le serveur de chatting"
    code, canal = verif_discord._http(serveur["bot"], "POST", "/users/@me/channels", json={"recipient_id": str(uid)})
    if code not in (200, 201) or not isinstance(canal, dict) or not canal.get("id"):
        return f"message privé refusé ({code})"
    code, r = verif_discord._http(serveur["bot"], "POST", f"/channels/{canal['id']}/messages", json=corps)
    if code in (200, 201):
        return ""
    return "messages privés fermés" if isinstance(r, dict) and r.get("code") == 50007 else f"refusé par Discord ({code})"


def envoyer(p: Dict[str, Any], corps: Dict[str, Any]) -> str:
    """"" si c'est parti, sinon la raison."""
    if p["genre"] != "va":
        return _mp(p["uid"], corps)
    import tickets_discord as tk
    code, _r = tk._api("POST", f"/channels/{p['salon']}/messages", json=corps)
    return "" if code in (200, 201) else f"refusé par Discord ({code})"


# ─── le passage ──────────────────────────────────────────────────────────
def _journal() -> Optional[Dict[str, Any]]:
    """None si le fichier existe mais ne se lit pas : repartir de zéro
    renverrait chaque rappel une seconde fois."""
    d = safe_json.load(JOURNAL, None)
    if isinstance(d, dict):
        return d
    return None if JOURNAL.exists() else {}


def _dest(p: Dict[str, Any]) -> str:
    return f"ticket de {p['nom']}, {p['groupe']}" if p["genre"] == "va" else f"MP Discord de {p['nom']}"


def passage(quand: Optional[dt.datetime] = None,
            lire: Optional[Callable[[dt.date], Tuple[List[Dict[str, Any]], List[str], bool]]] = None,
            partir: Optional[Callable[[Dict[str, Any], Dict[str, Any]], str]] = None) -> Dict[str, Any]:
    """Un passage : relancer chacun une fois, puis la liste la veille au soir.
    En essai, `partir` n'est jamais appelé."""
    quand = quand or maintenant_paris()
    du = passage_du(quand)
    if not du:
        return {"fait": False, "pourquoi": "hors fenêtre"}
    with _VERROU:
        m = mode()
        j = _journal()
        if j is None:
            print("[rappel-adresse] journal illisible : aucun rappel ce passage", flush=True)
            return {"fait": False, "pourquoi": "journal illisible"}
        debut, fin = quinzaine(quand.date())
        # rangé par mode : un rappel d'essai ne doit pas compter comme envoyé
        # le jour où l'on passe en réel
        q = j.setdefault(m, {}).setdefault(debut.isoformat(), {})
        faits, passages = q.setdefault("rappels", {}), q.setdefault("passages", {})
        e = passages.setdefault(du, {"essais": 0, "complet": False})
        if e["complet"] or e["essais"] >= ESSAIS_MAX:
            return {"fait": False, "pourquoi": "déjà passé"}
        for vieux in sorted(j[m])[:-6]:
            j[m].pop(vieux)
        gens, remarques, complet = (lire or releve)(quand.date())
        e["essais"] += 1
        bilan: Dict[str, Any] = {"fait": True, "mode": m, "prets": 0, "partis": 0, "rates": 0,
                                 "injoignables": 0, "liste": False}

        def traiter(range_: Dict[str, Any], cle: str, p: Dict[str, Any], dest: str, corps: Dict[str, Any]) -> bool:
            """Vrai si le journal s'écrit encore."""
            f = range_.get(cle) or {}
            if f.get("etat") in ("essai", "parti", "en cours") or f.get("essais", 0) >= ESSAIS_MAX:
                return True
            f = {"quand": quand.strftime("%Y-%m-%d %H:%M"), "dest": dest, "texte": corps["content"],
                 "essais": f.get("essais", 0) + 1, "etat": "essai" if m == "essai" else "en cours"}
            range_[cle] = f
            if m == "essai":
                bilan["prets"] += 1
                return True
            # noté AVANT de partir : une coupure au milieu ne fait pas un doublon
            if not safe_json.write(JOURNAL, j):
                range_.pop(cle)
                return False
            try:
                souci = (partir or envoyer)(p, corps)
            except Exception as x:                           # noqa: BLE001
                souci = f"{type(x).__name__}"
            f["etat"] = "raté" if souci else "parti"
            if souci:
                f["souci"] = souci
            bilan["rates" if souci else "partis"] += 1
            return bool(safe_json.write(JOURNAL, j))

        ecrit = True
        for p in gens:
            if p.get("souci"):
                bilan["injoignables"] += 1               # reste dans la liste du propriétaire
                continue
            ecrit = traiter(faits, p["cle"], p, _dest(p), message(p, fin))
            if not ecrit:
                break
        e["complet"] = complet and ecrit
        # une liste sans les chatteurs passerait pour complète : on attend les
        # autres essais du passage, puis elle part avec sa remarque
        if ecrit and heure_de_la_liste(quand) and (complet or e["essais"] >= ESSAIS_MAX) and (gens or remarques):
            for p in gens:
                f = faits.get(p["cle"]) or {}
                if f.get("etat") == "raté":
                    p["souci"] = f.get("souci") or "pas joint"
                elif f.get("etat") == "en cours":        # coupé au milieu, jamais renvoyé
                    p["souci"] = "envoi à vérifier"
            import mes_revenus
            proprio = str(mes_revenus.acces().get("proprietaire") or "")
            if proprio:
                avant = q.get("liste") or {}
                traiter(q, "liste", {"genre": "proprietaire", "uid": proprio}, "MP Discord du propriétaire",
                        {"content": texte_liste(gens, remarques, fin)})
                apres = q.get("liste") or {}
                bilan["liste"] = apres is not avant and apres.get("etat") in ("essai", "parti")
            else:
                print("[rappel-adresse] liste non préparée : propriétaire inconnu", flush=True)
        if not safe_json.write(JOURNAL, j):
            print("[rappel-adresse] journal non écrit", flush=True)
        print(f"[rappel-adresse] {du}h ({m}) : {bilan}" + (f" | {' ; '.join(remarques)}" if remarques else ""), flush=True)
        return bilan


def demarrer() -> bool:
    """Le démon ; à n'appeler que sur la machine propriétaire."""
    global _DEMARRE
    if _DEMARRE:
        return False
    _DEMARRE = True

    def boucle():
        while True:
            time.sleep(600)
            try:
                passage()
            except Exception as e:                           # noqa: BLE001
                print(f"[rappel-adresse] {type(e).__name__}: {e}", flush=True)

    threading.Thread(target=boucle, daemon=True, name="rappel-adresse").start()
    print(f"[rappel-adresse] armé, mode {mode()}", flush=True)
    return True


# ─── la page ─────────────────────────────────────────────────────────────
_CSS = """*{box-sizing:border-box}body{margin:0;background:#0f0f11;color:#f4f4f5;font:14px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:820px;margin:0 auto;padding:22px 16px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 8px}
.f{color:#a1a1aa}.m{display:inline-block;background:#f59e0b;color:#1c0a02;border-radius:7px;padding:2px 9px;font-weight:700;font-size:12px}
.m.r{background:#4ade80}.c{background:#18181b;border:1px solid #2a2a2f;border-radius:10px;padding:12px 14px;margin:8px 0;white-space:pre-wrap;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse}td{padding:7px 8px;border-bottom:1px solid #2a2a2f}td:last-child{text-align:right;color:#a1a1aa}"""


def page_html(quand: dt.datetime, gens: List[Dict[str, Any]], remarques: List[str]) -> str:
    """Ce qui partirait maintenant. Ouvrir la page n'écrit et n'envoie rien."""
    h = _html.escape
    debut, fin = quinzaine(quand.date())
    m, j = mode(), _journal()
    q = ((j or {}).get(m) or {}).get(debut.isoformat()) or {}
    faits = q.get("rappels") or {}
    if j is None:
        remarques = ["Journal illisible : aucun rappel ne part"] + remarques
    o = [f"<!doctype html><html lang=fr><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
         f"<meta name=robots content=noindex><title>Rappels d'adresse</title><style>{_CSS}</style><main>"
         f"<h1>💳 Sans adresse de paiement : {len(gens)}</h1>"
         f"<div class=f><span class='m{' r' if m == 'reel' else ''}'>{'RÉEL' if m == 'reel' else 'ESSAI, rien ne part'}</span> "
         f"Quinzaine du {debut.strftime('%d/%m')} au {fin.strftime('%d/%m')} · rappels dès le "
         f"{(fin - dt.timedelta(days=JOURS_AVANT)).strftime('%d/%m')}</div>"]
    o += [f"<div class=c>⚠️ {h(r)}</div>" for r in remarques]
    for genre, titre in (("va", "Message au VA, dans son ticket"), ("chatteur", "Message privé au chatteur")):
        ex = next((p for p in gens if p["genre"] == genre and not p.get("souci")), None)
        if ex:
            t = message(ex, fin)["content"].replace(f"<@{ex['uid']}>", "@" + ex["nom"]).replace("**", "")
            o.append(f"<h2>{titre}</h2><div class=c>{h(t)}{'<br>[💳 Mon adresse USDC]' if genre == 'va' else ''}</div>")
    for groupe, ps in _par_groupe(gens):
        o.append(f"<h2>{h(groupe)} ({len(ps)})</h2><table>")
        for p in ps:
            f = faits.get(p["cle"]) or {}
            etat = p.get("souci") or {"essai": "préparé le " + str(f.get("quand")), "parti": "envoyé le " + str(f.get("quand")),
                                      "raté": f"raté : {f.get('souci')}", "en cours": "envoi à vérifier"}.get(
                                          str(f.get("etat")), "pas encore relancé")
            o.append(f"<tr><td>{h(p['nom'])}<td>{h(etat)}")
        o.append("</table>")
    if q.get("liste"):
        o.append(f"<h2>Ta liste, {h(str(q['liste'].get('quand')))}</h2><div class=c>{h(str(q['liste'].get('texte')))}</div>")
    return "".join(o) + "</main></html>"


def installer(app, est_admin: Callable[[], bool], est_proprietaire: Callable[[], bool]) -> None:
    """La page, réservée aux comptes à accès complet ; en essai, au
    propriétaire seul. GET seulement."""
    from flask import Response

    @app.route(CHEMIN)
    def rappel_adresses_page():
        if not est_admin() or (mode() != "reel" and not est_proprietaire()):
            return Response("Réservé à l'administration.", status=403, mimetype="text/plain")
        quand = maintenant_paris()
        gens, remarques, _c = releve(quand.date())
        r = Response(page_html(quand, gens, remarques), mimetype="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        return r
