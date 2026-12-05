"""recrutement_confirme.py — la prime de recrutement en deux temps.

Propriétaire, 03/12/2026 : « il y a beaucoup de VA qui arrivent, qui rentrent
et qui partent […] il ne suffit pas juste de ramener des gars, ou dans le pire
des cas on peut leur donner 5 centimes. Et le reste […] attribué quand le mec
rejoint soit Twitter, soit Thread, soit Instagram, et qui soit vérifié. Et
même à ce moment, il y a un bouton à confirmer pour moi, les boss ».
Relevé du jour : 269 recrues dans la semaine, 14 vérifiées sur un TRUST —
les 0,20 $ payaient surtout des passages.

La règle, depuis la mise en route (`debut`, noté une fois) :

- 0,05 $ à l'arrivée sur TRUST Agency (la déclaration d'entretien_parrainage,
  hors git, dont le prix est ramené à PRIX_ARRIVEE : voir installer) ;
- 0,20 $ quand la recrue est membre VÉRIFIÉ de TRUST TWITTER, THREADS ou
  INSTAGRAM, et qu'un BOSS a confirmé — bouton sous sa carte dans le salon
  ✅・recrues-à-confirmer (vu des BOSS seuls), ou page /recrutement du site.
  Comptés dans la semaine de la confirmation : une semaine close ne bouge plus.

Ce qui était déclaré avant `debut` garde ses 0,20 $ : c'était annoncé.

Une carte par recrue vue sur un TRUST, réécrite quand son état change
(arrivée, vérifiée, confirmée) plutôt qu'un message par événement : une
cinquantaine de recrues par semaine passent par un TRUST.

Les membres des quatre serveurs sont relus toutes les 5 minutes. Un serveur
illisible ne fait conclure à aucun départ : son état d'avant est gardé, et dit.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import html as _h
import json
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import safe_json

GID = "1552152470464110703"                      # TRUST Agency (recrutement)
BOSS = "1566773023128690848"
#: plateforme → (serveur, nom affiché) : les trois serveurs où une recrue travaille
TRUST = {
    "twitter": ("1445108485090971710", "TRUST TWITTER"),
    "threads": ("1498948161039896586", "TRUST THREADS"),
    "agency": ("1488331963575177247", "TRUST INSTAGRAM"),
}
PRIX_ARRIVEE = 5
PRIX_CONFIRME = 20
NOM_SALON = "✅・recrues-à-confirmer"
SUJET = "Les recrues vues sur un TRUST : un BOSS confirme, le recruteur touche le reste de sa prime."
VOIR, ECRIRE, LIENS, HISTORIQUE = 1024, 2048, 16384, 65536

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER = DATA_DIR / "recrutement_confirme.json"
#: La clé du lien des BOSS, dans son propre fichier (0600) : celle des managers
#: (stats_trust) ne doit pas ouvrir une page où l'on débloque une prime.
CLE_FICHIER = DATA_DIR / "recrutement_cle.json"
#: Propriétaire, 05/12/2026 : « met plutôt un lien trust ». La page des BOSS
#: est sur trust-ofm.com, ouverte par un lien à clé, sans compte du dashboard
#: (la connexion du dashboard n'existe pas sur ce domaine).
CHEMIN_TRUST = "/trust/recrutement"
PERIODE_S = 300
#: au plus autant de cartes posées ou réécrites par tour ; le reste au suivant
MAX_PAR_TOUR = 10
TZ = ZoneInfo("Europe/Paris")
PREFIXE = "recrue:"

ATTENTE, A_CONFIRMER, CONFIRMEE, REFUSEE = "attente", "a_confirmer", "confirmee", "refusee"

LOCK = threading.RLock()
_TOUR = threading.Lock()
_DEMARRE = False
_DIT: Dict[str, str] = {}


def cle() -> str:
    """La clé du lien des BOSS, créée au premier appel puis toujours la même.
    Lève OSError si elle n'a pas pu être écrite : un lien dont la clé change à
    chaque lecture ne marcherait qu'une fois."""
    with LOCK:
        d = safe_json.load(CLE_FICHIER, {})
        d = dict(d) if isinstance(d, dict) else {}
        k = str(d.get("cle") or "")
        if len(k) >= 20:
            return k
        d["cle"], d["cree"] = secrets.token_urlsafe(24), int(time.time())
        if not safe_json.write(CLE_FICHIER, d):
            raise OSError(f"clé du lien de recrutement non écrite ({CLE_FICHIER})")
        try:
            CLE_FICHIER.chmod(0o600)
        except Exception:
            pass
        return d["cle"]


def cle_ok(k: Any) -> bool:
    """La clé donnée est-elle celle du lien des BOSS ? Temps constant ; sans
    clé créée, rien n'ouvre. Ne lève pas."""
    s_ = str(k or "").encode("utf-8")
    if len(s_) < 20:
        return False
    try:
        d = safe_json.load(CLE_FICHIER, {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[recrutement] clé illisible : {type(e).__name__}: {e}", flush=True)
        return False
    b = str((d or {}).get("cle") or "").encode("utf-8") if isinstance(d, dict) else b""
    return len(b) >= 20 and hmac.compare_digest(s_, b)


def lien() -> str:
    """Le lien des BOSS sur trust-ofm.com. Lève OSError sans clé écrite."""
    import domaines
    return f"{domaines.SITE_TRUST}{CHEMIN_TRUST}?k={cle()}"


def _dire(cle: str, texte: str) -> None:
    """Une panne qui dure ne s'imprime qu'une fois ; texte vide = rétabli."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[recrutement] {texte}", flush=True)


def _api(methode: str, chemin: str, gid: str = GID, **kw):
    import verif_discord as vd
    return vd.api(methode, chemin, gid=gid, **kw)


def _etat() -> Dict[str, Any]:
    try:
        d = safe_json.load(FICHIER, default={}) or {}
    except Exception:                                        # noqa: BLE001
        d = {}
    return d if isinstance(d, dict) else {}


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(FICHIER, d)


def dollars(centimes: int) -> str:
    """0,05 $, 0,20 $, 10 $."""
    c = int(centimes)
    return f"{c // 100} $" if c % 100 == 0 else f"{c // 100},{c % 100:02d} $"


def _ts(iso: Any) -> Optional[float]:
    try:
        return dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def _jour(iso: Any) -> str:
    t = _ts(iso)
    return dt.datetime.fromtimestamp(t, TZ).strftime("%d/%m") if t else "?"


def semaine(t: Optional[float] = None) -> str:
    """Le lundi de la semaine de `t` : celle du bilan des invitations."""
    import journal_primes
    return journal_primes.semaine(t if t is not None else time.time())


# ─── la règle ────────────────────────────────────────────────────────────────
def statut_de(serveurs: Dict[str, Any]) -> str:
    """À confirmer dès qu'elle est vérifiée sur un TRUST où elle est encore."""
    return A_CONFIRMER if any(s.get("verifie") and not s.get("parti") for s in serveurs.values()) else ATTENTE


def recrues_du_registre(etat_e: Dict[str, Any], debut: float) -> Dict[str, Dict[str, Any]]:
    """Les déclarations d'entretien_parrainage faites depuis `debut` :
    {recrue: {parrain, arrivee}}. Sans date lisible : comptée (jamais écartée
    en silence), datée de `debut`."""
    out: Dict[str, Dict[str, Any]] = {}
    for uid, r in (etat_e.get("declarations") or {}).items():
        r = r or {}
        p = str(r.get("parrain") or "")
        quand = _ts(r.get("date") or r.get("arrivee"))
        if not p or p == str(uid) or (quand is not None and quand < debut):
            continue
        out[str(uid)] = {"parrain": p, "arrivee": str(r.get("date") or r.get("arrivee") or ""),
                         "semaine": str(r.get("semaine") or ""), "centimes": int(r.get("centimes") or 0)}
    return out


def membres(gid: str) -> Optional[Dict[str, Dict[str, Any]]]:
    """Tous les membres d'un serveur, ou None s'il ne se lit pas en entier."""
    rows: Dict[str, Dict[str, Any]] = {}
    apres = ""
    for _ in range(30):
        code, page = _api("GET", f"/guilds/{gid}/members", gid=gid,
                          params={"limit": 1000, **({"after": apres} if apres else {})})
        if code != 200 or not isinstance(page, list):
            return None
        rows.update({str(m["user"]["id"]): m for m in page if isinstance(m, dict) and m.get("user")})
        if len(page) < 1000:
            return rows
        apres = str(max(int(m["user"]["id"]) for m in page))
    return None


def _nom(m: Optional[Dict[str, Any]]) -> str:
    u = (m or {}).get("user") or {}
    return str((m or {}).get("nick") or u.get("global_name") or u.get("username") or "")


def relever(recrues: Dict[str, Any], par_serveur: Dict[str, Optional[Dict[str, Any]]],
            roles: Dict[str, str]) -> int:
    """Met à jour `serveurs` et le statut de chaque recrue pas encore décidée.
    `par_serveur` : plateforme → membres (None = illisible, état gardé). Rend
    le nombre de recrues dont l'état a changé."""
    change = 0
    for uid, r in recrues.items():
        if r.get("statut") in (CONFIRMEE, REFUSEE):
            continue
        avant = json.dumps([r.get("serveurs"), r.get("statut")], sort_keys=True)
        serveurs = r.setdefault("serveurs", {})
        for p, liste in par_serveur.items():
            if liste is None:
                continue
            m = liste.get(uid)
            if m is None:
                if p in serveurs:
                    serveurs[p]["parti"] = True      # gardé : la carte dit qu'elle est repartie
                    serveurs[p]["verifie"] = False
                continue
            serveurs[p] = {"depuis": str(m.get("joined_at") or ""),
                           "verifie": bool(roles.get(p) and roles[p] in (m.get("roles") or []))}
        r["statut"] = statut_de(serveurs)
        if json.dumps([r.get("serveurs"), r.get("statut")], sort_keys=True) != avant:
            change += 1
    return change


def decider(uid: str, ok: bool, par_id: str, par_nom: str) -> str:
    """Un BOSS confirme ou refuse. Rend "" ou la raison du refus.

    Une recrue se confirme quand elle est vérifiée sur un TRUST (à confirmer),
    ou après un refus (changement d'avis). Une confirmation ne se retire pas :
    les 0,20 $ sont annoncés au recruteur."""
    with LOCK:
        d = _etat()
        r = (d.get("recrues") or {}).get(str(uid))
        if not r:
            return "Recrue inconnue."
        s = r.get("statut")
        if s == CONFIRMEE:
            return f"Déjà confirmée par {r.get('decide_par') or '?'}."
        if s == ATTENTE:
            return "Pas encore vérifiée sur un TRUST : rien à confirmer."
        if s == REFUSEE and not ok:
            return f"Déjà refusée par {r.get('decide_par') or '?'}."
        maintenant = time.time()
        r.update(statut=CONFIRMEE if ok else REFUSEE, decide_par=str(par_nom or par_id), decide_par_id=str(par_id),
                 decide_le=dt.datetime.fromtimestamp(maintenant, TZ).isoformat())
        if ok:
            r.update(centimes=PRIX_CONFIRME, semaine=semaine(maintenant))
        _ecrire(d)
    print(f"[recrutement] {uid} {'confirmée' if ok else 'refusée'} par {par_nom or par_id}", flush=True)
    return ""


def confirmations(sem: Optional[str] = None, parrain: Optional[str] = None) -> List[Dict[str, Any]]:
    """Les recrues confirmées (de la semaine `sem`, du recruteur `parrain`)."""
    with LOCK:
        recrues = dict(_etat().get("recrues") or {})
    return [dict(r, filleul=uid) for uid, r in recrues.items()
            if r.get("statut") == CONFIRMEE and (sem is None or r.get("semaine") == sem)
            and (parrain is None or r.get("parrain") == str(parrain))]


def evenements() -> List[Dict[str, Any]]:
    """Les confirmations, pour 🤝・qui-t-a-invité (journal_primes)."""
    out = []
    for r in confirmations():
        p = next((p for p, s in (r.get("serveurs") or {}).items() if s.get("verifie")), "twitter")
        out.append({"cle": f"conf:{r['filleul']}", "type": "confirmation", "plateforme": p,
                    "filleul": r["filleul"], "parrain": str(r.get("parrain") or ""),
                    "centimes": int(r.get("centimes") or PRIX_CONFIRME), "quand": _ts(r.get("decide_le")),
                    "semaine": str(r.get("semaine") or "")})
    return out


def resume(parrain: str, sem: Optional[str] = None) -> Dict[str, Any]:
    """Ce qu'un recruteur voit de ses recrues depuis la mise en route."""
    sem = sem or semaine()
    with LOCK:
        recrues = [r for r in (_etat().get("recrues") or {}).values() if r.get("parrain") == str(parrain)]
    conf = [r for r in recrues if r.get("statut") == CONFIRMEE]
    return {"a_confirmer": sum(1 for r in recrues if r.get("statut") in (ATTENTE, A_CONFIRMER)),
            "confirmees": len(conf),
            "confirmees_semaine": sum(1 for r in conf if r.get("semaine") == sem),
            "centimes_semaine": sum(int(r.get("centimes") or 0) for r in conf if r.get("semaine") == sem),
            "centimes": sum(int(r.get("centimes") or 0) for r in conf)}


# ─── ce qui change dans entretien_parrainage (hors git, VPS) ─────────────────
def bilan_lignes(rows: Dict[str, Any], week: str) -> List[tuple]:
    """Le bilan du dimanche : (recruteur, arrivées, centimes), les
    confirmations de la semaine ajoutées aux arrivées."""
    conf = confirmations(sem=week)
    du = [r for r in rows.values() if (r or {}).get("semaine") == week]
    qui = {str(r.get("parrain")) for r in du} | {str(c.get("parrain")) for c in conf}

    def total(u: str) -> int:
        return (sum(int(r.get("centimes", 0)) for r in du if str(r.get("parrain")) == u)
                + sum(int(c.get("centimes") or 0) for c in conf if str(c.get("parrain")) == u))
    return [(u, sum(1 for r in du if str(r.get("parrain")) == u), total(u))
            for u in sorted(qui, key=lambda u: (-total(u), u))]


def annoncer_arrivees() -> None:
    """Remplace entretien_parrainage.annoncer_en_attente : même message, même
    nonce (jamais deux fois), mais il dit les deux temps de la prime."""
    import entretien_parrainage as e
    with e.LOCK:
        rows = dict(e.lire().get("declarations", {}))
    for uid, row in rows.items():
        if row.get("message_id"):
            continue
        parrain, sem = row["parrain"], row["semaine"]
        total = next((c for u, _n, c in bilan_lignes(rows, sem) if u == str(parrain)), 0)
        nonce = hashlib.sha256(f"entretien-auto:{uid}".encode()).hexdigest()[:24]
        code, rep = e.api("POST", f"/channels/{e.PUBLIC}/messages", json={
            "content": (f"🤝 <@{uid}> a rejoint grâce au lien de <@{parrain}> — "
                        f"**+{dollars(int(row.get('centimes') or 0))}** pour son parrain.\n"
                        f"**+{dollars(PRIX_CONFIRME)}** de plus quand il sera vérifié sur TRUST TWITTER, "
                        "THREADS ou INSTAGRAM, et confirmé par un BOSS.\n"
                        f"Total de sa semaine : **{dollars(total)}**."),
            "allowed_mentions": {"parse": [], "users": [uid, parrain]}, "nonce": nonce, "enforce_nonce": True})
        if code not in (200, 201) or not isinstance(rep, dict):
            continue
        with e.LOCK:
            etat = e.lire()
            etat["declarations"][uid]["message_id"] = rep["id"]
            safe_json.write(e.FILE, etat)


def bilan_recruteur(uid: str, state: Dict[str, Any], now: Optional[dt.datetime] = None):
    """Remplace entretien_espaces.bilan (« 📊 Mon bilan de la semaine ») :
    mêmes semaine et forme, avec ce qui reste à confirmer."""
    import entretien_parrainage as e
    now = now or dt.datetime.now(e.TZ)
    week = e.semaine(now)
    rows = [r for r in (state.get("declarations") or {}).values()
            if r.get("parrain") == uid and r.get("semaine") == week]
    r = resume(uid, week)
    total = sum(int(x.get("centimes", 0)) for x in rows) + r["centimes_semaine"]
    debut = dt.date.fromisoformat(week)
    fin = debut + dt.timedelta(days=6)
    return week, {
        "title": "📊 Mon bilan de la semaine",
        "description": (f"<@{uid}> · Semaine du **{debut.strftime('%d/%m')} au {fin.strftime('%d/%m/%Y')}**\n\n"
                        f"🚪 **{len(rows)} arrivée(s)** · {dollars(sum(int(x.get('centimes', 0)) for x in rows))}\n"
                        f"✅ **{r['confirmees_semaine']} confirmée(s)** · {dollars(r['centimes_semaine'])}\n"
                        f"🟡 **{r['a_confirmer']} à confirmer**\n"
                        f"💰 **{dollars(total)} à payer**\n\n"
                        f"{dollars(PRIX_ARRIVEE)} à l'arrivée, {dollars(PRIX_CONFIRME)} de plus quand la personne "
                        "est vérifiée sur TRUST TWITTER, THREADS ou INSTAGRAM, et confirmée par un BOSS.\n"
                        "Clôture et paiement manuel le **dimanche à 23 h 59 (Paris)**."),
        "color": 3066992,
        "footer": {"text": "Actualisation automatique • Les semaines précédentes restent dans ce salon"}}


def installer() -> bool:
    """Branche la règle sur entretien_parrainage (VPS, hors git) : le prix de
    l'arrivée, son annonce, le bilan du dimanche et le bilan de chacun. Ces
    fonctions sont appelées par leur nom dans le module : les remplacer
    suffit, sans toucher au fichier du VPS. Sans le module (un poste) : rien.

    À appeler AVANT le démarrage de son fil : une déclaration écrite avant
    porterait encore 0,20 $."""
    try:
        import entretien_parrainage as e
    except ImportError:
        return False
    if getattr(e, "_recrutement_confirme", False):
        return True
    with LOCK:
        d = _etat()
        if not d.get("debut"):
            d["debut"] = dt.datetime.now(TZ).isoformat()
            _ecrire(d)
            print(f"[recrutement] prime en deux temps à partir de maintenant ({d['debut']})", flush=True)
    e.PRIX_CENTIMES = PRIX_ARRIVEE
    e.bilan_lignes = bilan_lignes
    e.annoncer_en_attente = annoncer_arrivees
    try:
        import entretien_espaces
        entretien_espaces.bilan = bilan_recruteur
    except ImportError:
        _dire("espaces", "entretien_espaces introuvable : « Mon bilan » garde son ancien texte")
    e._recrutement_confirme = True
    return True


# ─── les cartes du salon des BOSS ────────────────────────────────────────────
def lignes_serveurs(r: Dict[str, Any]) -> List[str]:
    out = []
    arrivee = _ts(r.get("arrivee"))
    for p, (_gid, nom) in TRUST.items():
        s = (r.get("serveurs") or {}).get(p)
        if not s:
            continue
        if s.get("parti"):
            out.append(f"🚪 **{nom}** · reparti")
            continue
        t = f"{'✅' if s.get('verifie') else '⏳'} **{nom}** · {'vérifié' if s.get('verifie') else 'pas encore vérifié'}"
        depuis = _ts(s.get("depuis"))
        if depuis:
            t += f" · depuis le {_jour(s['depuis'])}"
            # un VA déjà en place qu'on fait passer par son lien : au BOSS de voir
            if arrivee and depuis < arrivee - 3600:
                t += " ⚠️ avant son arrivée ici"
        out.append(t)
    return out


def carte(uid: str, r: Dict[str, Any], noms: Dict[str, str]) -> Dict[str, Any]:
    s = r.get("statut")
    titre, couleur = {A_CONFIRMER: ("🟡 Recrue à confirmer", 0xFEE75C),
                      CONFIRMEE: ("✅ Recrue confirmée", 0x57F287),
                      REFUSEE: ("❌ Recrue refusée", 0xED4245)}.get(s, ("⏳ Recrue pas encore vérifiée", 0x99AAB5))
    p = str(r.get("parrain") or "")
    qui = f"**{noms[uid]}** (<@{uid}>)" if noms.get(uid) else f"<@{uid}>"
    par = f"**{noms[p]}** (<@{p}>)" if noms.get(p) else f"<@{p}>"
    corps = [f"{qui}, invité par {par} · arrivé le {_jour(r.get('arrivee'))}", ""] + lignes_serveurs(r) + [""]
    if s == CONFIRMEE:
        corps.append(f"💸 {dollars(PRIX_ARRIVEE)} + **{dollars(int(r.get('centimes') or PRIX_CONFIRME))}** · "
                     f"confirmée par {r.get('decide_par') or '?'} le {_jour(r.get('decide_le'))}")
    elif s == REFUSEE:
        corps.append(f"💸 {dollars(PRIX_ARRIVEE)} seulement · refusée par {r.get('decide_par') or '?'} "
                     f"le {_jour(r.get('decide_le'))}")
    else:
        corps.append(f"💸 Déjà compté : {dollars(PRIX_ARRIVEE)} · "
                     f"{'reste à débloquer' if s == A_CONFIRMER else 'bloqué'} : **{dollars(PRIX_CONFIRME)}**")
    boutons = []
    if s == A_CONFIRMER:
        boutons = [{"type": 1, "components": [
            {"type": 2, "style": 3, "custom_id": f"{PREFIXE}ok:{uid}", "label": f"✅ Confirmer {dollars(PRIX_CONFIRME)}"},
            {"type": 2, "style": 4, "custom_id": f"{PREFIXE}non:{uid}", "label": "Refuser"}]}]
    # Le lien des BOSS sous chaque carte : le salon n'est vu que d'eux. Sans
    # clé écrite, la carte part sans ce bouton plutôt que de ne pas partir.
    try:
        ouvrir = {"type": 2, "style": 5, "url": lien(), "label": "Ouvrir la page"}
        if boutons:
            boutons[0]["components"].append(ouvrir)
        else:
            boutons = [{"type": 1, "components": [ouvrir]}]
    except Exception as e:                                   # noqa: BLE001
        _dire("cle", f"lien des BOSS absent des cartes : {type(e).__name__}: {e}")
    return {"embeds": [{"title": titre, "description": "\n".join(corps), "color": couleur}],
            "components": boutons, "allowed_mentions": {"parse": []}}


def _empreinte(c: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(c, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def assurer_salon() -> str:
    """Le salon des cartes : repris par son nom, sinon créé, caché à
    @everyone — seuls les BOSS (administrateurs) et le bot le voient."""
    with LOCK:
        salon = str(_etat().get("salon") or "")
    if salon:
        return salon
    import verif_discord as vd
    code, salons = _api("GET", f"/guilds/{GID}/channels")
    if code != 200 or not isinstance(salons, list):
        _dire("salon", f"salons de TRUST Agency illisibles (HTTP {code})")
        return ""
    c = next((x for x in salons if isinstance(x, dict) and x.get("type") == 0 and x.get("name") == NOM_SALON), None)
    if c is None:
        bot = str(vd.bot_du_serveur(GID).get("app_id") or "")
        droits = [{"id": GID, "type": 0, "allow": "0", "deny": str(VOIR)}]
        if bot:
            droits.append({"id": bot, "type": 1, "allow": str(VOIR | ECRIRE | LIENS | HISTORIQUE), "deny": "0"})
        code, c = _api("POST", f"/guilds/{GID}/channels",
                       json={"name": NOM_SALON, "type": 0, "topic": SUJET, "permission_overwrites": droits})
        if code not in (200, 201) or not isinstance(c, dict) or not c.get("id"):
            _dire("salon", f"création de {NOM_SALON} refusée (HTTP {code}) : les cartes attendent, "
                           "la page /recrutement marche sans lui")
            return ""
        print(f"[recrutement] salon {NOM_SALON} créé ({c['id']})", flush=True)
    _dire("salon", "")
    with LOCK:
        d = _etat()
        d["salon"] = str(c["id"])
        _ecrire(d)
    return str(c["id"])


def poser_carte(uid: str, salon: Optional[str] = None) -> bool:
    """Pose ou réécrit la carte d'une recrue si elle a changé."""
    with LOCK:
        d = _etat()
        r = dict((d.get("recrues") or {}).get(uid) or {})
        noms = dict(d.get("noms") or {})
    if not r:
        return False
    c = carte(uid, r, noms)
    e = _empreinte(c)
    if r.get("carte") == e:
        return False
    salon = salon or assurer_salon()
    if not salon:
        return False
    if r.get("message"):
        code, rep = _api("PATCH", f"/channels/{salon}/messages/{r['message']}", json=c)
        if code == 404:
            r["message"] = ""                                # supprimée à la main : reposée
    if not r.get("message"):
        code, rep = _api("POST", f"/channels/{salon}/messages", json=dict(
            c, nonce=hashlib.sha256(f"recrue:{uid}:{e}".encode()).hexdigest()[:24], enforce_nonce=True))
    if code not in (200, 201) or not isinstance(rep, dict) or not rep.get("id"):
        _dire("carte", f"carte de {uid} refusée par Discord (HTTP {code}) : le tour suivant reprend")
        return False
    _dire("carte", "")
    with LOCK:
        d = _etat()
        if uid in (d.get("recrues") or {}):
            d["recrues"][uid].update(message=str(rep["id"]), carte=e)
            _ecrire(d)
    return True


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Les boutons « Confirmer » et « Refuser » d'une carte. None quand ce
    n'est pas le sien."""
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if not cid.startswith(PREFIXE):
        return None
    import verif_discord as vd

    def prive(t: str) -> Dict[str, Any]:
        return {"type": 4, "data": {"content": t, "flags": 64, "allowed_mentions": {"parse": []}}}
    membre = charge.get("member") or {}
    user = membre.get("user") or {}
    qui = str(user.get("id") or "")
    if (str(charge.get("guild_id")) != GID or not qui.isdigit() or user.get("bot")
            or str(charge.get("application_id")) != str(vd.bot_du_serveur(GID).get("app_id"))):
        return prive("Ce bouton ne correspond pas à ce serveur.")
    try:
        admin = bool(int(membre.get("permissions") or 0) & 8)
    except (TypeError, ValueError):
        admin = False
    if not admin and BOSS not in (membre.get("roles") or []):
        return prive("Réservé aux BOSS.")
    _, action, uid = (cid.split(":", 2) + ["", ""])[:3]
    if action not in ("ok", "non") or not uid.isdigit():
        return prive("Action inconnue.")
    raison = decider(uid, action == "ok", qui, str(user.get("global_name") or user.get("username") or qui))
    with LOCK:
        d = _etat()
        r = dict((d.get("recrues") or {}).get(uid) or {})
        noms = dict(d.get("noms") or {})
    if not r:
        return prive(raison or "Recrue inconnue.")
    c = carte(uid, r, noms)
    with LOCK:                       # la carte est réécrite par la réponse : rien à refaire au tour
        d = _etat()
        if uid in (d.get("recrues") or {}):
            d["recrues"][uid]["carte"] = _empreinte(c)
            _ecrire(d)
    # même décidée par quelqu'un d'autre entre-temps, la carte se met à jour
    return {"type": 7, "data": c}


# ─── un tour ─────────────────────────────────────────────────────────────────
def tour() -> Dict[str, Any]:
    if not _TOUR.acquire(blocking=False):
        return {"occupe": True}
    try:
        return _tour()
    finally:
        _TOUR.release()


def _tour() -> Dict[str, Any]:
    bilan: Dict[str, Any] = {"neuves": 0, "changees": 0, "cartes": 0, "en_attente": 0}
    if not installer():
        _dire("source", "entretien_parrainage absent : rien relevé")
        return bilan
    _dire("source", "")
    import entretien_parrainage as e
    import verif_discord as vd
    with e.LOCK:
        etat_e = e.lire()
    par_serveur = {p: membres(gid) for p, (gid, _n) in TRUST.items()}
    for p, liste in par_serveur.items():
        _dire(f"membres:{p}", "" if liste is not None else
              f"membres de {TRUST[p][1]} illisibles : état d'avant gardé pour ce serveur")
    accueil = membres(GID) or {}
    roles = {p: str((vd.serveur(gid) or {}).get("role_verifie") or "") for p, (gid, _n) in TRUST.items()}
    for p, role in roles.items():
        _dire(f"role:{p}", "" if role else f"rôle ✅ Vérifié de {TRUST[p][1]} inconnu : personne n'y compte comme vérifié")
    with LOCK:
        d = _etat()
        debut = _ts(d.get("debut")) or time.time()
        recrues = d.setdefault("recrues", {})
        noms = d.setdefault("noms", {})
        for uid, r in recrues_du_registre(etat_e, debut).items():
            if uid not in recrues:
                recrues[uid] = {"parrain": r["parrain"], "arrivee": r["arrivee"], "statut": ATTENTE, "serveurs": {}}
                bilan["neuves"] += 1
        bilan["changees"] = relever(recrues, par_serveur, roles)
        for uid, r in recrues.items():
            for qui in (uid, str(r.get("parrain") or "")):
                n = next((_nom(liste.get(qui)) for liste in [accueil] + [x for x in par_serveur.values() if x]
                          if qui in liste and _nom(liste.get(qui))), "")
                if n:
                    noms[qui] = n
        _ecrire(d)
        # une carte par recrue vue sur un TRUST ; les autres n'en ont pas
        a_poser = [uid for uid, r in recrues.items()
                   if (r.get("serveurs") or r.get("message")) and r.get("carte") != _empreinte(carte(uid, r, noms))]
    bilan["en_attente"] = max(0, len(a_poser) - MAX_PAR_TOUR)
    if a_poser:
        salon = assurer_salon()
        for uid in a_poser[:MAX_PAR_TOUR] if salon else []:
            if poser_carte(uid, salon):
                bilan["cartes"] += 1
    if bilan["neuves"] or bilan["cartes"]:
        print(f"[recrutement] {bilan['neuves']} recrue(s) neuve(s), {bilan['changees']} état(s) changé(s), "
              f"{bilan['cartes']} carte(s)" + (f", {bilan['en_attente']} au tour suivant" if bilan["en_attente"] else ""),
              flush=True)
    return bilan


def demarrer() -> bool:
    """Le relevé, toutes les 5 minutes, dans son fil (web_upload.create_app,
    machine de production seulement). Une fois par processus."""
    global _DEMARRE
    with LOCK:
        if _DEMARRE:
            return False
        _DEMARRE = True

    def boucle():
        time.sleep(45)
        while True:
            try:
                import verif_discord as vd
                with vd.sur_serveur(GID):
                    tour()
            except Exception as e:                           # noqa: BLE001
                print(f"[recrutement] relevé : {type(e).__name__}: {e}", flush=True)
            time.sleep(PERIODE_S)

    threading.Thread(target=boucle, daemon=True, name="recrutement-confirme").start()
    return True


# ─── la page /recrutement (BOSS) ─────────────────────────────────────────────
#: Propriétaire, 05/12/2026 : « même design que les trucs pour les liens ».
#: La page prend la feuille de « Tes stats » / /trust/liens (stats_va._STYLE) ;
#: ici, seulement ce qu'elle n'a pas. Les colonnes sont du texte, pas des
#: chiffres : alignées à gauche, en graisse normale.
CSS = """
h2{font-size:14px;font-weight:700;margin:26px 0 8px}
a.retour{color:var(--acc);font-size:12px;text-decoration:none}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:0 0 6px}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:12px 14px}
.kpis .lab{font-size:12px;font-weight:600;color:var(--faible)}
.kpis .val{font-size:24px;font-weight:700;margin-top:2px;color:var(--acc)}
th,td{text-align:left;vertical-align:middle}
td{font-size:13px;font-weight:500;white-space:normal}
td small{display:block;color:var(--faible);font-size:11.5px;font-weight:400;margin-top:2px}
.pill{display:inline-block;border-radius:999px;padding:3px 9px;font-size:12px;font-weight:600;margin:1px 4px 1px 0;white-space:nowrap}
.ok{background:rgba(74,222,128,.14);color:#4ade80}.non{background:rgba(161,161,170,.14);color:var(--faible)}
.av{background:rgba(245,158,11,.14);color:var(--ambre)}.ko{background:rgba(239,68,68,.14);color:#f87171}
form{display:inline}
button{background:var(--acc);color:#1c0a02;border:0;border-radius:8px;padding:7px 12px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;white-space:nowrap}
button.refus{background:none;border:1px solid var(--bord);color:var(--faible);font-weight:600}
details{margin-top:18px}summary{cursor:pointer;color:var(--faible);font-size:13px;margin-bottom:8px}
.vide{color:var(--faible);font-size:13px}
.lienmgr{background:var(--carte);border:1px dashed var(--bord);border-radius:10px;padding:8px 12px;margin:0 0 14px;font-size:12px;color:var(--faible);overflow-wrap:anywhere}
.lienmgr code{color:var(--texte);user-select:all;-webkit-user-select:all}
"""


def donnees(etat_e: Optional[Dict[str, Any]] = None, sem: Optional[str] = None) -> Dict[str, Any]:
    """Ce que la page montre. `etat_e` : le registre d'entretien_parrainage
    (None hors VPS : les arrivées de la semaine ne se comptent pas)."""
    sem = sem or semaine()
    with LOCK:
        d = _etat()
    recrues = d.get("recrues") or {}
    noms = d.get("noms") or {}
    arrivees = [r for r in ((etat_e or {}).get("declarations") or {}).values() if (r or {}).get("semaine") == sem]
    conf_sem = [r for r in recrues.values() if r.get("statut") == CONFIRMEE and r.get("semaine") == sem]
    par: Dict[str, Dict[str, int]] = {}

    def ligne(p: str) -> Dict[str, int]:
        return par.setdefault(str(p), {"arrivees": 0, "sur_trust": 0, "a_confirmer": 0, "confirmees": 0, "centimes": 0})
    for r in arrivees:
        ligne(r.get("parrain"))["arrivees"] += 1
        ligne(r.get("parrain"))["centimes"] += int(r.get("centimes") or 0)
    for r in recrues.values():
        vivants = [s for s in (r.get("serveurs") or {}).values() if not s.get("parti")]
        if r.get("statut") == A_CONFIRMER:
            ligne(r.get("parrain"))["a_confirmer"] += 1
        if vivants and r.get("statut") in (ATTENTE, A_CONFIRMER):
            ligne(r.get("parrain"))["sur_trust"] += 1
    for r in conf_sem:
        ligne(r.get("parrain"))["confirmees"] += 1
        ligne(r.get("parrain"))["centimes"] += int(r.get("centimes") or 0)

    def tri(statuts, cle):
        return sorted(((u, r) for u, r in recrues.items() if r.get("statut") in statuts), key=cle, reverse=True)
    return {"semaine": sem, "debut": d.get("debut") or "", "noms": noms, "connu": etat_e is not None,
            "arrivees": len(arrivees), "du": sum(x["centimes"] for x in par.values()),
            "a_confirmer": tri((A_CONFIRMER,), lambda x: x[1].get("arrivee") or ""),
            "pas_verifiees": [(u, r) for u, r in tri((ATTENTE,), lambda x: x[1].get("arrivee") or "")
                              if any(not s.get("parti") for s in (r.get("serveurs") or {}).values())],
            "nulle_part": [(u, r) for u, r in tri((ATTENTE,), lambda x: x[1].get("arrivee") or "")
                           if not any(not s.get("parti") for s in (r.get("serveurs") or {}).values())],
            "decidees": tri((CONFIRMEE, REFUSEE), lambda x: x[1].get("decide_le") or ""),
            "confirmees_semaine": len(conf_sem), "recruteurs": par}


def _pastilles(r: Dict[str, Any]) -> str:
    e = _h.escape
    out = []
    arrivee = _ts(r.get("arrivee"))
    for p, (_gid, nom) in TRUST.items():
        s = (r.get("serveurs") or {}).get(p)
        if not s:
            continue
        court = nom.replace("TRUST ", "").capitalize()
        if s.get("parti"):
            out.append(f'<span class="pill non">{e(court)} · reparti</span>')
            continue
        avant = bool(arrivee and _ts(s.get("depuis")) and _ts(s["depuis"]) < arrivee - 3600)
        out.append(f'<span class="pill {"ok" if s.get("verifie") else "non"}">{e(court)} · '
                   f'{"vérifié" if s.get("verifie") else "pas encore vérifié"}</span>'
                   + ('<span class="pill av">déjà là avant</span>' if avant else ""))
    return "".join(out) or '<span class="vide">Sur aucun des 3 serveurs</span>'


def _style_trust() -> str:
    """La feuille des pages TRUST. Si stats_va ne se charge pas, la page sort
    sans son habillage plutôt que de ne pas sortir, et on le dit."""
    try:
        import stats_va
        return stats_va._STYLE
    except Exception as e:                                   # noqa: BLE001
        _dire("style", f"feuille TRUST illisible : {type(e).__name__}: {e}")
        return ""


def _icone() -> str:
    try:
        import domaines
        return domaines.ICONE_LIEN
    except Exception:                                        # noqa: BLE001
        return ""


def page_html(v: Dict[str, Any], message: str = "", peut_decider: bool = True,
              cle_: str = "", lien_boss: str = "") -> str:
    """`peut_decider` faux : la page se lit, sans aucun bouton (rôle non admin).
    `cle_` : la page est ouverte par le lien des BOSS (trust-ofm.com) ; ses
    boutons renvoient la clé, et rien n'y mène au dashboard, qui n'existe pas
    sur ce domaine. `lien_boss` : le lien à donner, montré à l'admin connecté."""
    e = _h.escape
    noms = v["noms"]

    def nom(uid: str) -> str:
        return e(noms.get(str(uid)) or f"@{uid}")

    def rang(uid: str, r: Dict[str, Any], action: str) -> str:
        return (f'<tr><td><b>{nom(uid)}</b><small>par {nom(r.get("parrain"))} · arrivée le '
                f'{e(_jour(r.get("arrivee")))}</small></td><td>{_pastilles(r)}</td>{action}</tr>')

    def formulaire(uid: str, ok: bool, libelle: str) -> str:
        if not peut_decider:
            return ""
        action, champ = "/recrutement/decider", ""
        if cle_:
            action, champ = CHEMIN_TRUST + "/decider", f'<input type="hidden" name="k" value="{e(cle_)}">'
        return (f'<form method="post" action="{action}">{champ}<input type="hidden" name="uid" value="{e(uid)}">'
                f'<input type="hidden" name="ok" value="{1 if ok else 0}">'
                + ('<button>' if ok else '<button class="refus">') + f'{e(libelle)}</button></form>')
    sem = dt.date.fromisoformat(v["semaine"])
    out = ['<!doctype html><html lang="fr"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">'
           '<meta name="color-scheme" content="dark">'
           '<title>Recrutement · TRUST</title>' + _icone() + '<style>' + _style_trust() + CSS + '</style></head><body>'
           '<div class="marque">TRUST · Recrutement</div>'
           '<h1>Recrues à confirmer</h1>'
           f'<p class="sous">{e(dollars(PRIX_ARRIVEE))} à l\'arrivée, {e(dollars(PRIX_CONFIRME))} de plus quand la '
           'recrue est vérifiée sur TRUST Twitter, Threads ou Instagram et que tu confirmes · semaine du '
           f'{sem.strftime("%d/%m")} au {(sem + dt.timedelta(days=6)).strftime("%d/%m")}'
           + (f' · règle en place depuis le {e(_jour(v["debut"]))}' if v["debut"] else "") + '</p>']
    if message:
        out.append(f'<p class="pill av">{e(message)}</p>')
    if lien_boss and not cle_:
        out.append('<div class="lienmgr">Lien des BOSS, ouvre cette page et ses boutons sans compte : '
                   f'<code>{e(lien_boss)}</code></div>')
    kpis = [("Arrivées cette semaine", v["arrivees"] if v["connu"] else "—"),
            ("À confirmer", len(v["a_confirmer"])),
            ("Confirmées cette semaine", v["confirmees_semaine"]),
            ("Dû aux recruteurs", dollars(v["du"]) if v["connu"] else "—")]
    out.append('<div class="kpis">' + "".join(
        f'<div class="carte"><div class="lab">{e(k)}</div><div class="val">{e(str(x))}</div></div>' for k, x in kpis)
        + '</div>')

    out.append(f'<h2>À confirmer · {len(v["a_confirmer"])}</h2>')
    if v["a_confirmer"]:
        out.append('<table><tr><th>Recrue</th><th>Serveurs TRUST</th><th>Montant</th><th></th></tr>' + "".join(
            rang(u, r, f'<td>{e(dollars(PRIX_ARRIVEE))}<small>+ {e(dollars(PRIX_CONFIRME))}</small></td><td>'
                       + formulaire(u, True, f"Confirmer {dollars(PRIX_CONFIRME)}") + " "
                       + formulaire(u, False, "Refuser") + '</td>')
            for u, r in v["a_confirmer"]) + '</table>')
    else:
        out.append('<p class="vide">Aucune recrue vérifiée sur un TRUST n\'attend ta confirmation.</p>')

    out.append(f'<h2>Sur un TRUST, pas encore vérifiées · {len(v["pas_verifiees"])}</h2>')
    if v["pas_verifiees"]:
        out.append('<table><tr><th>Recrue</th><th>Serveurs TRUST</th><th>Montant</th></tr>' + "".join(
            rang(u, r, f'<td>{e(dollars(PRIX_ARRIVEE))}<small>{e(dollars(PRIX_CONFIRME))} bloqué</small></td>')
            for u, r in v["pas_verifiees"]) + '</table>')
    else:
        out.append('<p class="vide">Personne.</p>')

    out.append('<h2>Par recruteur · cette semaine</h2>')
    if v["recruteurs"]:
        out.append('<table><tr><th>Recruteur</th><th>Arrivées</th><th>Sur un TRUST</th><th>À confirmer</th>'
                   '<th>Confirmées</th><th>Dû</th></tr>' + "".join(
                       f'<tr><td><b>{nom(u)}</b></td><td>{x["arrivees"]}</td><td>{x["sur_trust"]}</td>'
                       f'<td>{x["a_confirmer"]}</td><td>{x["confirmees"]}</td><td>{e(dollars(x["centimes"]))}</td></tr>'
                       for u, x in sorted(v["recruteurs"].items(), key=lambda kv: (-kv[1]["centimes"], kv[0])))
                   + '</table>')
    else:
        out.append('<p class="vide">Aucune arrivée attribuée cette semaine.</p>')

    out.append(f'<h2>Décidées · {len(v["decidees"])}</h2>')
    if v["decidees"]:
        def decision(u: str, r: Dict[str, Any]) -> str:
            if r.get("statut") == CONFIRMEE:
                return (f'<td>{e(dollars(PRIX_ARRIVEE + int(r.get("centimes") or 0)))}<small>complet</small></td>'
                        f'<td><span class="pill ok">Confirmée</span><small>par {e(str(r.get("decide_par") or "?"))}, '
                        f'{e(_jour(r.get("decide_le")))}</small></td>')
            return (f'<td>{e(dollars(PRIX_ARRIVEE))}<small>seulement</small></td>'
                    f'<td><span class="pill ko">Refusée</span><small>par {e(str(r.get("decide_par") or "?"))}, '
                    f'{e(_jour(r.get("decide_le")))}</small>' + formulaire(u, True, "Confirmer quand même") + '</td>')
        out.append('<table><tr><th>Recrue</th><th>Serveurs TRUST</th><th>Montant</th><th></th></tr>'
                   + "".join(rang(u, r, decision(u, r)) for u, r in v["decidees"][:100]) + '</table>')
        if len(v["decidees"]) > 100:
            out.append(f'<p class="vide">… et {len(v["decidees"]) - 100} plus anciennes.</p>')
    else:
        out.append('<p class="vide">Aucune pour l\'instant.</p>')

    n = len(v["nulle_part"])
    out.append(f'<details><summary>En attente, sur aucun des 3 serveurs · {n}</summary>')
    if n:
        out.append('<table>' + "".join(
            rang(u, r, f'<td>{e(dollars(PRIX_ARRIVEE))}<small>{e(dollars(PRIX_CONFIRME))} bloqué</small></td>')
            for u, r in v["nulle_part"][:300]) + '</table>')
        if n > 300:
            out.append(f'<p class="vide">… et {n - 300} autres.</p>')
    out.append('</details>')
    if not cle_:
        out.append('<p class="pied"><a class="retour" href="/">← Dashboard</a></p>')
    out.append('</body></html>')
    # chaque tableau dans sa boîte, comme /trust/liens : sur un téléphone,
    # c'est la boîte qui défile, pas la page. Les noms sont déjà échappés.
    return "".join(out).replace("<table>", '<div class="boite"><table>').replace("</table>", "</table></div>")
