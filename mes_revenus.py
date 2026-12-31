"""Page « Mes revenus » des chatteurs : chacun voit SES chiffres, et rien d'autre.

Demande du proprietaire (21/12/2026) : une page ou le chatteur se connecte
avec son Discord, voit ses revenus « uniquement pour lui » — les autres lignes
restent floutees —, change de periode a sa guise, et peut modifier son
adresse de paiement, « uniquement si c'est le sien de compte ».

LA CONNEXION. Le site n'a pas de connexion Discord (pas de secret OAuth sur le
serveur). Le chatteur tape son pseudo, et le bot lui envoie EN MESSAGE PRIVE
un lien a usage unique. Seul le vrai titulaire du compte Discord le recoit :
c'est ce qui prouve que c'est le sien. Le lien chatteur -> Discord est celui
que le proprietaire a pose lui-meme dans l'ecran de la paie
(mypuls.discords_relies) : rien d'autre ne decide qui est qui.

CE QUI NE SORT JAMAIS D'ICI. La cle d'une fiche de paie est l'adresse e-mail
du compte MyPuls : elle reste dans la session, jamais dans la page. Les autres
chatteurs n'apparaissent que comme des lignes floues SANS donnees (des
points), pas des chiffres reels floutes au CSS — un flou se retire en deux
clics dans le navigateur.

Ce module ne fait que des calculs et du HTML ; les routes (web_upload.py)
font la session, le bot et l'enregistrement.
"""
from __future__ import annotations

import html
import json
import secrets
import threading
import time
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

DUREE_LIEN_S = 15 * 60          # un lien recu en MP vaut 15 minutes, une fois
ATTENTE_PSEUDO_S = 90           # un MP au plus toutes les 90 s pour un meme pseudo
MAX_PAR_IP_HEURE = 12           # demandes de lien par adresse IP et par heure

_VERROU = threading.Lock()
_LIENS: Dict[str, Dict[str, Any]] = {}       # empreinte du jeton -> {fiches, discord, uid, exp}
_LIENS_LUS = False


# Les liens survivent a un redemarrage du bot (29/12/2026 : le proprietaire
# demande son lien a 21:51:22, le bot redemarre a 21:51:40 pour un autre
# commit, le lien recu est « deja servi »). Sur disque, l'empreinte du jeton,
# jamais le jeton lui-meme.
def _empreinte(jeton: str) -> str:
    import hashlib
    return hashlib.sha256(str(jeton or "").encode()).hexdigest()


def _fichier_liens():
    from mypuls import DATA_DIR
    return DATA_DIR / "mes_revenus_liens.json"


def _liens_lire() -> None:
    """Sous _VERROU."""
    global _LIENS_LUS
    if _LIENS_LUS:
        return
    _LIENS_LUS = True
    try:
        import safe_json
        d = safe_json.load(_fichier_liens(), {}) or {}
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, dict) and "exp" in v:
                    _LIENS.setdefault(k, v)
    except Exception as e:                          # noqa: BLE001
        print(f"[mes-revenus] liens en cours illisibles : {type(e).__name__}: {e}", flush=True)


def _liens_ecrire() -> None:
    """Sous _VERROU."""
    try:
        import safe_json
        safe_json.write(_fichier_liens(), _LIENS)
    except Exception as e:                          # noqa: BLE001
        print(f"[mes-revenus] liens en cours non enregistres : {type(e).__name__}: {e}", flush=True)
_DERNIER_MP: Dict[str, float] = {}           # pseudo -> horodatage
_PAR_IP: Dict[str, List[float]] = {}         # ip -> horodatages


def _e(t) -> str:
    return html.escape(str(t if t is not None else ""), quote=True)


def norm(v) -> str:
    """Meme forme que chatting._norm_discord : sans @, sans espace, minuscules."""
    return str(v or "").strip().lstrip("@").strip().lower()[:40]


def est_identifiant(v) -> bool:
    v = str(v or "").strip()
    return v.isdigit() and 15 <= len(v) <= 21


# ─── Qui est qui ─────────────────────────────────────────────────────────────
def fiches_du_discord(pseudo: str, fiches: Dict[str, Any], membres: Optional[List[Dict[str, Any]]]
                      ) -> Tuple[List[str], str]:
    """(cles des fiches de paie reliees a ce Discord, identifiant Discord).

    `fiches` : le fichier des chatteurs de la paie ({cle: fiche}).
    `membres` : les membres du serveur de chatting ([{id, username}]), ou None.

    Une fiche peut porter le pseudo OU l'identifiant (chatteur relie sans
    serveur commun) : les deux sont reconnus. L'identifiant rendu est celui a
    qui le bot ecrira ; "" s'il est introuvable (le MP ne partira pas).
    """
    p = norm(pseudo)
    if not p:
        return [], ""
    par_pseudo = {norm(m.get("username")): str(m.get("id") or "") for m in (membres or [])}
    par_id = {str(m.get("id") or ""): norm(m.get("username")) for m in (membres or [])}
    uid = p if est_identifiant(p) else par_pseudo.get(p, "")
    trouvees = []
    for cle, f in (fiches or {}).items():
        if not isinstance(f, dict):
            continue
        d = norm(f.get("discord"))
        if not d:
            continue
        if d == p or (uid and d == uid) or (est_identifiant(d) and par_id.get(d) == p):
            trouvees.append(cle)
            if not uid and est_identifiant(d):
                uid = d
    return sorted(trouvees), uid


def session_valide(sess_fiches, fiches: Dict[str, Any]) -> List[str]:
    """Les fiches de la session qui portent TOUJOURS le Discord de la connexion.

    `sess_fiches` : {cle: Discord porte par la fiche au moment de la
    connexion} (pseudo ou identifiant, tel que la paie le garde). Le
    proprietaire change le Discord d'une fiche (erreur corrigee, depart) : la
    session ouverte avec l'ancien ne voit plus cette fiche, sans attendre
    qu'elle expire.
    """
    if not isinstance(sess_fiches, dict):
        return []
    ok = []
    for cle, discord in sess_fiches.items():
        f = (fiches or {}).get(cle)
        if isinstance(f, dict) and discord and norm(f.get("discord")) == norm(discord):
            ok.append(cle)
    return sorted(ok)


# ─── Liens a usage unique et limites ────────────────────────────────────────
def limite_atteinte(pseudo: str, ip: str, maintenant: Optional[float] = None) -> str:
    """"" si la demande peut partir, sinon la raison (dite telle quelle)."""
    t = time.time() if maintenant is None else maintenant
    with _VERROU:
        recents = [x for x in _PAR_IP.get(ip, []) if t - x < 3600]
        _PAR_IP[ip] = recents
        if len(recents) >= MAX_PAR_IP_HEURE:
            return "Trop de demandes depuis cette connexion : réessaie dans une heure."
        dernier = _DERNIER_MP.get(norm(pseudo), 0.0)
        if t - dernier < ATTENTE_PSEUDO_S:
            return f"Un lien vient d'être envoyé à ce Discord : regarde tes messages privés (nouvel envoi possible dans {int(ATTENTE_PSEUDO_S - (t - dernier)) + 1} s)."
        recents.append(t)
    return ""


def noter_envoi(pseudo: str, maintenant: Optional[float] = None) -> None:
    with _VERROU:
        _DERNIER_MP[norm(pseudo)] = time.time() if maintenant is None else maintenant


def creer_lien(fiches: Dict[str, str], discord: str, uid: str, maintenant: Optional[float] = None,
               staff: str = "", par_proprio: bool = False) -> str:
    """`fiches` : {cle: Discord que porte la fiche} (voir session_valide).
    `staff` : "voir" / "modifier" pour un lien de la direction (voir acces()).
    `par_proprio` : la copie envoyee au proprietaire, qui entre a la place du
    chatteur (« pour que je puisse me connecter a leur place et faire mes
    propres tests », 21/12/2026)."""
    t = time.time() if maintenant is None else maintenant
    jeton = secrets.token_urlsafe(24)
    with _VERROU:
        _liens_lire()
        for j in [j for j, v in _LIENS.items() if v["exp"] < t]:
            _LIENS.pop(j, None)
        _LIENS[_empreinte(jeton)] = {"fiches": dict(fiches), "discord": norm(discord), "uid": str(uid),
                                     "exp": t + DUREE_LIEN_S, "staff": staff, "par_proprio": bool(par_proprio)}
        _liens_ecrire()
    return jeton


# ─── La direction ───────────────────────────────────────────────────────────
# Proprietaire, 21/12/2026 : « moi aussi, en tant que yous1m, je dois pouvoir
# tout voir. Pareil pour Boya, pour Kia, pour Enzo. Pareil pour les managers
# chatter, mais eux ne peuvent pas modifier. Il y a uniquement Boya, Kia,
# Andy qui peuvent modifier. Avec moi. »
# Pseudos Discord lus sur YouLab AGENCY le 21/12/2026 (roles BOSS / MINI BOSS
# et organigramme). Modifiable sans toucher au code : data/mes_revenus_acces.json
# avec les memes cles. Kiah a quitte l'agence le 22/12/2026 : retire.
ACCES_DEFAUT = {
    "proprietaire": "479005370438778891",               # yous1m
    "modifier": ["yous1m", "boya02_0", "andeye7"],
    "voir": ["ozen2.8", "ghost_45605", "ghost_me0436", "cdg__ghost", "skurt01577", "jes229", "im_esdras2.0"],
}


def acces() -> Dict[str, Any]:
    try:
        import safe_json
        from mypuls import DATA_DIR
        d = safe_json.load(DATA_DIR / "mes_revenus_acces.json", None)
    except Exception:                                        # noqa: BLE001
        d = None
    if not isinstance(d, dict):
        return dict(ACCES_DEFAUT)
    return {k: d.get(k, v) for k, v in ACCES_DEFAUT.items()}


def niveau_staff(pseudo: str, uid: str = "") -> str:
    """"modifier", "voir" ou "" pour ce Discord (pseudo ou identifiant)."""
    a = acces()
    qui = {norm(pseudo), str(uid or "")} - {""}
    if qui & {norm(x) for x in a.get("modifier") or []}:
        return "modifier"
    if qui & {norm(x) for x in a.get("voir") or []}:
        return "voir"
    return ""


def uid_du_pseudo(pseudo: str, membres: List[Dict[str, Any]]) -> str:
    p = norm(pseudo)
    if est_identifiant(p):
        return p
    for m in membres or []:
        if norm(m.get("username")) == p:
            return str(m.get("id") or "")
    return ""


def utiliser_lien(jeton: str, maintenant: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Le contenu du lien, une seule fois ; None s'il est inconnu, deja servi ou perime."""
    t = time.time() if maintenant is None else maintenant
    with _VERROU:
        _liens_lire()
        v = _LIENS.pop(_empreinte(jeton), None)
        if v is not None:
            _liens_ecrire()
    if not v or v["exp"] < t:
        return None
    return v


# ─── Periodes ───────────────────────────────────────────────────────────────
def quinzaine(jour: date) -> Tuple[date, date]:
    if jour.day <= 15:
        return jour.replace(day=1), jour.replace(day=15)
    debut = jour.replace(day=16)
    suivant = (jour.replace(day=28) + timedelta(days=4)).replace(day=1)
    return debut, suivant - timedelta(days=1)


def periodes(aujourdhui: date) -> List[Tuple[str, str, date, date]]:
    q1, q1f = quinzaine(aujourdhui)
    q0, q0f = quinzaine(q1 - timedelta(days=1))
    mois = aujourdhui.replace(day=1)
    fin_m1 = mois - timedelta(days=1)
    return [
        ("quinzaine", "Quinzaine en cours", q1, min(q1f, aujourdhui)),
        ("quinzaine_avant", "Quinzaine d'avant", q0, q0f),
        ("7j", "7 j", aujourdhui - timedelta(days=6), aujourdhui),
        ("30j", "30 j", aujourdhui - timedelta(days=29), aujourdhui),
        ("mois", "Mois", mois, aujourdhui),
        ("mois_avant", "M-1", fin_m1.replace(day=1), fin_m1),
    ]


def lire_periode(args: Dict[str, str], aujourdhui: date) -> Tuple[str, date, date]:
    """(cle choisie ou "", debut, fin) — des dates libres sont bornees a 92 jours."""
    ps = periodes(aujourdhui)
    choix = str(args.get("p") or "")
    for cle, _l, a, b in ps:
        if cle == choix:
            return cle, a, b
    try:
        a = date.fromisoformat(str(args.get("du") or ""))
        b = date.fromisoformat(str(args.get("au") or ""))
        if a > b:
            a, b = b, a
        b = min(b, aujourdhui)
        if (b - a).days > 92:
            a = b - timedelta(days=92)
        return "", a, b
    except ValueError:
        return ps[0][0], ps[0][2], ps[0][3]


# ─── Les chiffres d'UN chatteur ─────────────────────────────────────────────
def chiffres(cles: List[str], res: Dict[str, Any], eur_usd: float,
             commission: Dict[str, float], paye: Dict[str, bool]) -> Dict[str, Any]:
    """Ses lignes de la page Revenus chatteurs, et ses ventes une par une.

    Memes chiffres que l'ecran du proprietaire : la ligne de stats_equipe du
    chatteur, la base de paie de mypuls.base_paie_usd (la MEME fonction), sa
    commission. `cles` : ses fiches (une personne peut avoir deux comptes
    MyPuls). Rien des autres chatteurs ne sort d'ici.
    """
    import mypuls
    voulu = {c.strip().lower() for c in cles}
    lignes, ventes = [], []
    for c in res.get("chatters") or []:
        if c.get("non_attribue"):
            continue
        cle = str(c.get("name") or "").strip().lower()
        if cle not in voulu:
            continue
        pct = float(commission.get(cle, mypuls.DEFAULT_COMMISSION_PCT))
        base = mypuls.base_paie_usd(c, eur_usd)
        lignes.append({"cle": cle, "ca_total": float(c.get("ca_total") or 0),
                       "ca_eur": c.get("ca_eur"), "ca_usd": c.get("ca_usd"),
                       "ca_ppv": float(c.get("ca_ppv") or 0), "ca_tips": float(c.get("ca_tips") or 0),
                       "nb_ventes": int(c.get("nb_ventes") or 0),
                       "nb_ppv": int(c.get("nb_medias_prives") or 0),
                       "nb_tips": int(c.get("nb_pourboires") or 0),
                       "pct": pct, "a_payer": round(base * pct / 100.0, 2),
                       "paye": bool(paye.get(cle))})
    for t in res.get("transactions") or []:
        if str(t.get("chatter") or "").strip().lower() in voulu:
            ventes.append({"date": str(t.get("date") or ""), "model": str(t.get("creator") or ""),
                           "type": str(t.get("type") or ""), "montant": float(t.get("amount") or 0),
                           "devise": str(t.get("currency") or "").upper() or "EUR"})
    ventes.sort(key=lambda v: v["date"], reverse=True)
    eur = sum(float(l["ca_eur"] or 0) for l in lignes if l["ca_eur"] is not None)
    usd = sum(float(l["ca_usd"] or 0) for l in lignes if l["ca_usd"] is not None)
    if not any(l["ca_eur"] is not None for l in lignes):
        eur = sum(v["montant"] for v in ventes if v["devise"] == "EUR")
        usd = sum(v["montant"] for v in ventes if v["devise"] != "EUR")
    par_model: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for v in ventes:
        m = par_model.setdefault((v["model"], v["devise"]), {"model": v["model"], "devise": v["devise"], "n": 0, "montant": 0.0})
        m["n"] += 1
        m["montant"] += v["montant"]
    # En dollars comme la page de paie : le MYM converti au taux de la paie.
    def _usd(montant, devise):
        return montant * eur_usd if devise == "EUR" else montant
    ppv_usd = sum(_usd(v["montant"], v["devise"]) for v in ventes if mypuls.categorie_transaction(v["type"]) == "Messages")
    tips_usd = sum(_usd(v["montant"], v["devise"]) for v in ventes if mypuls.categorie_transaction(v["type"]) == "Tips")
    return {"lignes": lignes, "ventes": ventes, "ppv_usd": round(ppv_usd, 2), "tips_usd": round(tips_usd, 2),
            "eur": round(eur, 2), "usd": round(usd, 2),
            # Comptes, montants et panier moyen sortent de la MEME liste de
            # ventes (comme le bloc de la page de paie) : un nombre de PPV lu
            # dans un tableau et leur montant dans l'autre donnaient un panier
            # moyen faux. Sans liste de ventes, les lignes de stats servent.
            "nb_ventes": len(ventes) if ventes else sum(l["nb_ventes"] for l in lignes),
            "nb_ppv": (sum(1 for v in ventes if mypuls.categorie_transaction(v["type"]) == "Messages") if ventes
                       else sum(l["nb_ppv"] for l in lignes)),
            "nb_tips": (sum(1 for v in ventes if mypuls.categorie_transaction(v["type"]) == "Tips") if ventes
                        else sum(l["nb_tips"] for l in lignes)),
            "a_payer": round(sum(l["a_payer"] for l in lignes), 2),
            "tout_paye": bool(lignes) and all(l["paye"] for l in lignes),
            "par_model": sorted(par_model.values(), key=lambda m: -m["montant"])}


# ─── HTML ───────────────────────────────────────────────────────────────────
# LE MEME THEME QUE LA PAGE DE PAIE (proprietaire, 21/12/2026 : « garde
# exactement le meme theme que la vraie fiche ») : la feuille revenus_ui.css,
# le bloc des chiffres facon Dashboard (.mp-apercu), les couleurs TRUST de la
# liste des chatteurs. Sans la courbe (« il ne la voit pas, bien sur »). En bas,
# tous les chatteurs avec leur photo, mais ni nom, ni chiffre, ni adresse :
# seule SA ligne est remplie, et seulement une fois son Discord connecte.
_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f0f11;color:#f4f4f5;font:14px/1.5 -apple-system,system-ui,Segoe UI,Roboto,sans-serif}
.mr{max-width:1180px;margin:0 auto;padding:22px 16px 60px;
 --mpt-carte:#18181b;--mpt-detail:#1f1f23;--mpt-bord:#2a2a2f;--mpt-texte:#f4f4f5;--mpt-faible:#a1a1aa;--mpt-acc:#f97341;--mpt-vert:#4ade80;--mpt-ambre:#f59e0b;--mpt-champ:#0e0e10}
.mr-titre{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:6px}
.mr h1{font-size:22px;margin:0}.mr .sous{color:var(--mpt-faible);font-size:13px;margin:2px 0 0}
.mr .mypuls-section{background:var(--mpr-surface);border:1px solid var(--mpr-border);border-radius:14px;padding:18px 20px;margin-bottom:18px;color:var(--mpr-text)}
.mr .periodes{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:4px}
.mr .periodes a,.mr .btn{background:transparent;border:1px solid var(--mpt-bord);color:#c9c9cf;padding:6px 12px;border-radius:7px;font-size:12.5px;font-weight:600;text-decoration:none;cursor:pointer;font-family:inherit}
.mr .periodes a[aria-current]{background:#3b82f6;border-color:#3b82f6;color:#fff}
.mr .btn-p{background:var(--mpt-acc);border-color:var(--mpt-acc);color:#1c0a02}
.mr input,.mr select{background:var(--mpt-champ);border:1px solid var(--mpt-bord);color:var(--mpt-texte);border-radius:7px;padding:7px 10px;font-size:13px;font-family:inherit}
.mr .onglet{display:inline-block;color:var(--mpt-acc);border-bottom:2px solid var(--mpt-acc);font-weight:700;font-size:13px;padding:6px 2px;margin:4px 0 12px}
.mr .liste{border:1px solid var(--mpt-bord);border-radius:10px;overflow:hidden;background:var(--mpt-carte)}
.mr .rangee{display:grid;grid-template-columns:30px minmax(170px,1.6fr) minmax(90px,.9fr) repeat(3,minmax(84px,1fr)) 70px minmax(90px,1fr) 56px minmax(120px,1fr);align-items:center;border-top:1px solid var(--mpt-bord);font-variant-numeric:tabular-nums}
.mr .rangee:first-child{border-top:0}
.mr .rangee>div{padding:13px 10px;text-align:right;min-width:0;font-size:13px}
.mr .rangee>div:nth-child(-n+3){text-align:left}
.mr .rangee.tete>div{color:var(--mpt-faible);font-size:11px;padding:11px 10px}
.mr .rangee.total{background:rgba(249,115,65,.08)}
.mr .rangee.moi{background:rgba(59,130,246,.07)}
.mr .qui{display:flex;align-items:center;gap:10px;min-width:0}
.mr .photo{flex:none;width:36px;height:36px;border-radius:50%;background:#2a2a30;display:inline-flex;align-items:center;justify-content:center;overflow:hidden;font-size:12px;font-weight:700;color:#c9c9cf}
.mr .photo img{width:100%;height:100%;object-fit:cover;display:block}
.mr .nom{font-weight:600;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mr .faible{color:var(--mpt-faible);font-size:11.5px}
.mr .cache{filter:blur(5px);user-select:none;color:#7a7a84}
.mr .vert{color:var(--mpt-vert)}.mr .orange{color:var(--mpt-acc)}.mr .ambre{color:var(--mpt-ambre)}
.mr .voile{position:relative}
.mr .dessus{position:absolute;inset:0;display:flex;align-items:flex-start;justify-content:center;padding:40px 16px}
.mr .boite{background:var(--mpt-carte);border:1px solid #3a3a42;border-radius:14px;padding:22px;max-width:430px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.55);text-align:center}
.mr .boite h2{margin:0 0 6px;font-size:18px}.mr .boite p{color:var(--mpt-faible);font-size:13px;margin:0 0 14px}
.mr .boite form{display:flex;gap:8px}.mr .boite input{flex:1}
.mr .msg{margin:0 0 14px;padding:10px 14px;border-radius:9px;font-size:13px}
.mr .msg.ok{background:#0f2a1f;border:1px solid #1f6b4a;color:#6ee7b7}.mr .msg.ko{background:#2a1212;border:1px solid #7a2a2a;color:#fca5a5}
.mr table{width:100%;border-collapse:collapse;font-size:13px}
.mr th{color:var(--mpt-faible);font-size:11px;font-weight:500;text-align:left;padding:9px 10px;border-bottom:1px solid var(--mpt-bord)}
.mr td{padding:9px 10px;border-bottom:1px solid #222227}.mr .r{text-align:right}
.mr .crypto{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;align-items:end}
.mr .crypto label{display:block;font-size:11px;color:var(--mpt-faible);font-weight:600;margin-bottom:4px}
.mr .crypto input,.mr .crypto select{width:100%}
.mr .qr{max-width:150px;border-radius:8px;border:1px solid var(--mpt-bord);display:block;margin-top:6px}
.mr h3{margin:0 0 10px;font-size:15px}
@media (max-width:760px){.mr .rangee{grid-template-columns:minmax(120px,1.4fr) repeat(2,minmax(70px,1fr))}
 .mr .rangee>div:nth-child(1),.mr .rangee>div:nth-child(3),.mr .rangee>div:nth-child(5),.mr .rangee>div:nth-child(6),.mr .rangee>div:nth-child(7),.mr .rangee>div:nth-child(9),.mr .rangee>div:nth-child(10){display:none}}
"""

_SVG = ("<svg viewBox='0 0 24 24' width='22' height='22' fill='none' stroke='currentColor' stroke-width='1.9' "
        "stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>{}</svg>")
_ICONES = {
    "panier": ("#18c9a3", "rgba(24,201,163,.12)", _SVG.format("<path d='M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z'/><path d='M3 6h18'/><path d='M16 10a4 4 0 0 1-8 0'/>")),
    "ppv": ("#c64af0", "rgba(198,74,240,.12)", _SVG.format("<path d='M7.9 20.1 3 21l.9-4.9A9 9 0 1 1 7.9 20.1Z'/><path d='M8 12h.01M12 12h.01M16 12h.01'/>")),
    "tips": ("#3775ff", "rgba(55,117,255,.12)", _SVG.format("<circle cx='12' cy='12' r='9'/><path d='M14.8 9a2.5 2 0 0 0-2.8-1.5c-1.6.2-2.5 1.1-2.5 2.2 0 2.6 5.5 1.4 5.5 4.3 0 1.1-1 2-2.6 2.1A2.7 2.7 0 0 1 9.2 15M12 6.5v1M12 16.5v1'/>")),
    "nb": ("#f59e0b", "rgba(245,158,11,.12)", _SVG.format("<path d='M3 3v18h18'/><path d='M7 15l4-4 3 3 5-6'/>")),
    "payer": ("#4ade80", "rgba(74,222,128,.12)", _SVG.format("<rect x='2' y='6' width='20' height='12' rx='2'/><circle cx='12' cy='12' r='2.5'/><path d='M6 12h.01M18 12h.01'/>")),
    "pct": ("#eb5b5b", "rgba(235,91,91,.12)", _SVG.format("<path d='M19 5 5 19'/><circle cx='6.5' cy='6.5' r='2.5'/><circle cx='17.5' cy='17.5' r='2.5'/>")),
}


def _montant(v: float, devise: str) -> str:
    s = f"{v:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} €" if devise == "EUR" else f"${s}"


def _case(valeur: str, libelle: str, icone: str, cache: bool = False) -> str:
    c, f, svg = _ICONES[icone]
    return (f"<div class='mp-apercu-case'><div class='mp-apercu-rond' style='--mpa-c:{c};--mpa-f:{f}'>{svg}</div>"
            f"<div class='mp-apercu-valeur{' cache' if cache else ''}'>{valeur}</div>"
            f"<div class='mp-apercu-nom'>{_e(libelle)}</div></div>")


def _apercu(d: Optional[Dict[str, Any]], eur_usd: float) -> str:
    """Le bloc du haut de la page de paie, avec SES chiffres (ou des points)."""
    cache = d is None
    d = d or {}
    point = "•••"
    total = d.get("eur", 0) * eur_usd + d.get("usd", 0)
    ppv_usd = d.get("ppv_usd", 0.0)
    tips_usd = d.get("tips_usd", 0.0)
    nb_ppv = int(d.get("nb_ppv") or 0)
    pct = (d.get("lignes") or [{}])[0].get("pct") if d.get("lignes") else None
    statut = ("payé ✓" if d.get("tout_paye") else "à venir") if d.get("a_payer") else ""
    return ("<div class='mp-apercu'><div class='mp-apercu-grille'>"
            "<div class='mp-apercu-total'><div class='mp-apercu-icone' aria-hidden='true'>$</div>"
            "<div><div class='mp-apercu-lib'>Tes ventes</div>"
            f"<div class='mp-apercu-gros{' cache' if cache else ''}'>{point if cache else _montant(total, 'USD')}</div></div></div>"
            + _case(point if cache else (_montant(ppv_usd / nb_ppv, "USD") if nb_ppv else "—"), "Panier moyen PPV", "panier", cache)
            + _case(point if cache else _montant(ppv_usd, "USD"), "Messages (PPV)", "ppv", cache)
            + _case(point if cache else _montant(tips_usd, "USD"), "Pourboires", "tips", cache)
            + _case(point if cache else str(int(d.get("nb_ventes") or 0)), f"Ventes · {nb_ppv} PPV débloqués" if not cache else "Ventes", "nb", cache)
            + _case(point if cache else (f"{pct:g} %" if pct is not None else "—"), "Commission", "pct", cache)
            + _case(point if cache else _montant(d.get("a_payer") or 0, "USD"), "À payer" + (f" · {statut}" if statut else ""), "payer", cache)
            + "</div></div>")


def _photo(url: str) -> str:
    if url and str(url).startswith("https://"):
        return f"<span class='photo'><img src='{_e(url)}' alt='' loading='lazy' referrerpolicy='no-referrer'></span>"
    return "<span class='photo'></span>"


def _tete_liste() -> str:
    cols = ("", "Chatteur", "Models", "Ventes", "PPV", "Pourboires", "Comm.", "À payer", "Payé", "Adresse")
    return "<div class='rangee tete'>" + "".join(f"<div>{c}</div>" for c in cols) + "</div>"


def _rangee_cachee(photo: str) -> str:
    # Des points, pas des chiffres reels : voir l'en-tete du module.
    return ("<div class='rangee'><div class='faible'></div>"
            f"<div><span class='qui'>{_photo(photo)}<span class='cache'>••••••••</span></span></div>"
            "<div class='cache'>•••••</div>" + "<div class='cache'>•••,••</div>" * 3
            + "<div class='cache'>••</div><div class='cache'>•••,••</div><div class='cache'>•</div><div class='cache'>••••••</div></div>")


def page(*, connecte: bool, nom: str = "", donnees: Optional[Dict[str, Any]] = None,
         crypto: Optional[Dict[str, Any]] = None, autres: int = 12, message: str = "",
         message_ok: bool = True, cle_periode: str = "", du: Optional[date] = None,
         au: Optional[date] = None, aujourdhui: Optional[date] = None,
         reseaux: Optional[Dict[str, List[str]]] = None, libelles: Optional[Dict[str, str]] = None,
         a_capture: bool = False, erreur_donnees: str = "", qr_svg: str = "",
         css_paie: str = "", eur_usd: float = 1.0, photos_autres: Optional[List[str]] = None,
         ma_photo: str = "", apercu: str = "", choix_apercu: Optional[List[Tuple[str, str]]] = None,
         apercu_id: str = "", confirmation: Optional[Dict[str, Any]] = None, edition: bool = False) -> str:
    """`apercu` : nom du chatteur que l'ADMIN regarde (lecture seule, rien a
    enregistrer) ; `choix_apercu` : [(identifiant opaque, nom)] de la liste ;
    `edition` : la direction qui a le droit de modifier voit les formulaires
    du chatteur choisi (chacun porte `voir`)."""
    aujourdhui = aujourdhui or date.today()
    photos_autres = list(photos_autres if photos_autres is not None else [""] * autres)
    msg = f"<div class='msg {'ok' if message_ok else 'ko'}'>{_e(message)}</div>" if message else ""
    tete = ("<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='robots' content='noindex'><meta name='referrer' content='no-referrer'><title>Mes revenus</title>"
            f"<style>{css_paie}</style><style>{_CSS}</style></head><body><div class='mr mp-revenue-section'>")
    pied = "</div></body></html>"
    d = donnees or {}
    # Les periodes (sans connexion : affichees, mais rien ne change)
    liens = []
    for cle, lib, a, b in periodes(aujourdhui):
        cur = " aria-current='date'" if cle == cle_periode else ""
        _v = f"&voir={_e(apercu_id)}" if apercu_id else ""
        liens.append(f"<a href='/mes-revenus?p={cle}{_v}'{cur}>{_e(lib)}</a>")
    du_s = (du or aujourdhui).isoformat()
    au_s = (au or aujourdhui).isoformat()
    periode_html = ("<div class='periodes'>" + "".join(liens)
                    + "<form method='GET' action='/mes-revenus' style='display:inline-flex;gap:6px;align-items:center;margin-left:6px'>"
                    f"<input type='date' name='du' value='{du_s}'><span class='faible'>→</span>"
                    f"<input type='date' name='au' value='{au_s}'>"
                    + (f"<input type='hidden' name='voir' value='{_e(apercu_id)}'>" if apercu_id else "")
                    + "<button class='btn' type='submit'>Filtrer</button></form></div>")
    # La liste des chatteurs : SA ligne (si connecte), les autres cachees
    pm = d.get("par_model") or []
    lignes_moi = ""
    if connecte:
        ca = _montant(d.get("eur", 0) * eur_usd + d.get("usd", 0), "USD")
        pct = (d.get("lignes") or [{}])[0].get("pct") if d.get("lignes") else None
        c = crypto or {}
        adr = str(c.get("crypto_address") or "")
        adr_html = (f"<span class='faible'>{_e(libelles.get(c.get('crypto_type'), c.get('crypto_type')) if libelles else c.get('crypto_type'))}</span><br>"
                    f"<span style='font-family:monospace;font-size:11.5px'>…{_e(adr[-8:])}</span>") if adr else "<a class='orange' href='#paiement'>à renseigner</a>"
        lignes_moi = ("<div class='rangee moi'><div class='faible'>★</div>"
                      f"<div><span class='qui'>{_photo(ma_photo)}<span><span class='nom'>{_e(nom)}</span><br><span class='faible'>toi</span></span></span></div>"
                      f"<div class='faible'>{_e(', '.join(m['model'] for m in pm[:3]) or '—')}</div>"
                      f"<div class='vert'>{ca}</div><div>{_montant(d.get('ppv_usd', 0), 'USD')}</div><div>{_montant(d.get('tips_usd', 0), 'USD')}</div>"
                      f"<div>{(f'{pct:g} %') if pct is not None else '—'}</div>"
                      f"<div class='vert'>{_montant(d.get('a_payer') or 0, 'USD')}</div>"
                      f"<div>{'✓' if d.get('tout_paye') else '—'}</div><div>{adr_html}</div></div>")
    liste = ("<div class='liste'>" + _tete_liste() + lignes_moi
             + "".join(_rangee_cachee(ph) for ph in photos_autres) + "</div>"
             "<p class='faible' style='margin:8px 0 0'>Les chiffres, les noms et les adresses des autres chatteurs restent privés.</p>")
    if not connecte:
        return (tete + "<div class='mr-titre'><div><h1>💬 Mes revenus</h1>"
                "<p class='sous'>Tes ventes, ta commission et ton adresse de paiement.</p></div></div>" + msg
                + "<div class='voile'><div class='mypuls-section'>" + periode_html + _apercu(None, eur_usd)
                + "<div class='onglet'>Chatteurs</div>" + liste + "</div>"
                + "<div class='dessus'><div class='boite'><h2>Connecte ton Discord pour afficher</h2>"
                  "<p>Écris ton pseudo Discord : le bot t'envoie un lien de connexion en message privé. "
                  "Tu ne verras que TA ligne.</p>"
                  "<form method='POST' action='/mes-revenus/connexion'>"
                  "<input name='discord' placeholder='ton pseudo Discord' autocomplete='username' required maxlength='40'>"
                  "<button class='btn btn-p' type='submit'>Recevoir le lien</button></form></div></div></div>" + pied)

    corps = []
    if choix_apercu is not None:
        opts = "".join(f"<option value='{_e(i)}'{' selected' if i == apercu_id else ''}>{_e(n)}</option>" for i, n in choix_apercu)
        corps.append("<div class='msg ok' style='display:flex;gap:10px;align-items:center;flex-wrap:wrap'>"
                     "<b>Direction</b> — tu vois la page du chatteur choisi"
                     + (" et tu peux modifier son adresse." if edition else ", en lecture seule.")
                     + " <a class='btn' href='/rapport-managers' style='margin-left:auto'>📝 Rapport journalier</a>"
                     + 
                     "<form method='GET' action='/mes-revenus' style='display:flex;gap:6px;margin:0'>"
                     f"<select name='voir' onchange='this.form.submit()'><option value=''>— choisir un chatteur —</option>{opts}</select>"
                     "</form></div>")
    if erreur_donnees:
        corps.append(f"<div class='msg ko'>{_e(erreur_donnees)}</div>")
    corps.append("<div class='mypuls-section'>" + periode_html + _apercu(d, eur_usd)
                 + "<p class='faible' style='margin:0 0 12px'>Calcul de l'agence, le même que sur la feuille de paie "
                   "(dollars, MYM converti au taux du jour). Le montant versé est celui que l'agence valide en fin de quinzaine.</p>"
                 + "<div class='onglet'>Chatteurs</div>" + liste + "</div>")
    if pm:
        corps.append("<div class='mypuls-section'><h3>Par model</h3><table><thead><tr><th>Model</th>"
                     "<th class='r'>Ventes</th><th class='r'>Montant</th></tr></thead><tbody>"
                     + "".join(f"<tr><td>{_e(m['model'])}</td><td class='r'>{m['n']}</td>"
                               f"<td class='r'>{_montant(m['montant'], m['devise'])}</td></tr>" for m in pm)
                     + "</tbody></table></div>")
    ventes = d.get("ventes") or []
    if ventes:
        corps.append("<div class='mypuls-section'><h3>Tes ventes (" + str(len(ventes)) + ")</h3>"
                     "<div style='max-height:520px;overflow:auto'><table><thead><tr><th>Date</th><th>Model</th><th>Type</th>"
                     "<th class='r'>Montant</th></tr></thead><tbody>"
                     + "".join(f"<tr><td>{_e(v['date'][:16].replace('T', ' '))}</td><td>{_e(v['model'])}</td>"
                               f"<td>{_e(v['type'])}</td><td class='r'>{_montant(v['montant'], v['devise'])}</td></tr>"
                               for v in ventes[:500])
                     + "</tbody></table></div></div>")
    elif not erreur_donnees:
        corps.append("<div class='mypuls-section'><p class='faible' style='margin:0'>Aucune vente à ton nom sur cette période.</p></div>")
    c = crypto or {}
    reseaux = reseaux or {}
    libelles = libelles or {}
    types = "".join(f"<option value='{_e(t)}'{' selected' if t == c.get('crypto_type') else ''}>{_e(libelles.get(t, t))}</option>"
                    for t in reseaux)
    if apercu and not edition:
        corps.append("<div class='mypuls-section' id='paiement'><h3 style='margin:0 0 4px'>Ton adresse de paiement</h3>"
                     "<p class='faible' style='margin:0'>Ici, le chatteur voit son formulaire d'adresse et sa capture. "
                     "Masqué dans l'aperçu : rien ne s'enregistre depuis cette vue.</p>"
                     + (f"<div style='width:150px;margin-top:10px'>{qr_svg}</div>" if qr_svg else "") + "</div>")
        entete = ("<div class='mr-titre'><div><h1>💬 Mes revenus</h1>"
                  f"<p class='sous'>Vu comme : <b>{_e(apercu)}</b> · du {du_s} au {au_s}</p></div></div>")
        return tete + entete + msg + "".join(corps) + pied
    _hv = f"<input type='hidden' name='voir' value='{_e(apercu_id)}'>" if (edition and apercu_id) else ""
    # « C'est bien mon adresse » : la case « Adresse confirmee » de la paie.
    _adr = str(c.get("crypto_address") or "")
    if _adr and confirmation:
        _jour = str(confirmation.get("date") or "")[:10].split("-")
        _jour = f"{_jour[2]}/{_jour[1]}" if len(_jour) == 3 else ""
        bloc_confirmer = f"<div class='msg ok' style='margin:0 0 12px'>✓ Adresse confirmée{(' le ' + _jour) if _jour else ''}.</div>"
    elif _adr:
        bloc_confirmer = ("<form method='POST' action='/mes-revenus/confirmer' class='msg ko' "
                          "style='margin:0 0 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap'>"
                          "<span>Vérifie l'adresse ci-dessous : c'est bien la tienne ?</span>"
                          f"<input type='hidden' name='address' value='{_e(_adr)}'>" + _hv +
                          "<button class='btn btn-p' type='submit'>✓ C'est bien mon adresse</button></form>")
    else:
        bloc_confirmer = ""
    corps.append(
        "<div class='mypuls-section' id='paiement'><h3 style='margin:0 0 4px'>Ton adresse de paiement</h3>"
        "<p class='faible' style='margin:0 0 12px'>C'est là que l'agence t'envoie ta paie. Vérifie-la deux fois : "
        "une adresse fausse, c'est un paiement perdu. Tu reçois un message privé à chaque changement.</p>"
        + bloc_confirmer +
        "<form method='POST' action='/mes-revenus/paiement' class='crypto'>" + _hv +
        f"<div><label>Moyen de paiement</label><select name='crypto_type' id='mr-type' required><option value=''>—</option>{types}</select></div>"
        f"<div><label>Réseau / opérateur</label><select name='crypto_network' id='mr-reseau' data-actuel='{_e(c.get('crypto_network') or '')}'></select></div>"
        f"<div style='grid-column:span 2'><label>Adresse ou numéro</label><input name='crypto_address' value='{_e(c.get('crypto_address') or '')}' "
        "maxlength='120' style='font-family:monospace' required></div>"
        "<div><button class='btn btn-p' type='submit'>Enregistrer</button></div></form>"
        "<form method='POST' action='/mes-revenus/capture' enctype='multipart/form-data' style='margin-top:14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap'>" + _hv +
        "<label class='faible' style='margin:0'>Capture de ton QR code :</label>"
        "<input type='file' name='file' accept='image/png,image/jpeg,image/webp' required>"
        "<button class='btn' type='submit'>Envoyer la capture</button></form>"
        # Le QR fabrique par le site a partir de l'adresse (qr_code.svg, le meme
        # dessin que la feuille de paie) : c'est lui que l'agence scanne. La
        # capture envoyee reste a cote, pour comparer.
        + ("<div style='display:flex;gap:16px;flex-wrap:wrap;margin-top:12px'>"
           + (f"<div><div class='faible'>QR de ton adresse</div><div style='width:150px;margin-top:6px'>{qr_svg}</div></div>" if qr_svg else "")
           + ("<div><div class='faible'>Ta capture</div><img class='qr' src='/mes-revenus/capture" + (f"?voir={_e(apercu_id)}" if apercu_id else "") + "' alt='Ta capture de paiement'></div>" if a_capture else "")
           + "</div>")
        + "</div>"
        "<script>var MR_RESEAUX=" + json.dumps(reseaux, ensure_ascii=False).replace("<", "\\u003c") + ";"
        "(function(){var t=document.getElementById('mr-type'),r=document.getElementById('mr-reseau');"
        "function maj(){var l=MR_RESEAUX[t.value]||[],a=r.getAttribute('data-actuel');r.innerHTML='';"
        "l.forEach(function(n){var o=document.createElement('option');o.value=n;o.textContent=n;if(n===a)o.selected=true;r.appendChild(o);});}"
        "t.addEventListener('change',function(){r.setAttribute('data-actuel','');maj();});maj();})();</script>")
    entete = ("<div class='mr-titre'><div><h1>💬 Mes revenus</h1>"
              + (f"<p class='sous'>Vu comme : <b>{_e(apercu)}</b> · tu peux modifier · du {du_s} au {au_s}</p></div>" if edition and apercu
                 else f"<p class='sous'>Connecté : <b>{_e(nom)}</b> · du {du_s} au {au_s}</p></div>")
              + "<form method='POST' action='/mes-revenus/deconnexion'><button class='btn' type='submit'>Se déconnecter</button></form></div>")
    return tete + entete + msg + "".join(corps) + pied


def texte_mp_proprietaire(pseudo: str, nom: str, lien: str, recu: bool) -> str:
    return ("📩 Demande de connexion à **Mes revenus**\n"
            f"Chatteur : **{nom}** (@{pseudo})" + ("" if recu else " — **il n'a PAS reçu son lien** (pas de MP possible)") + "\n\n"
            f"Te connecter à sa place (15 min, une seule fois) : <{lien}>")


def texte_mp(lien: str, rapport: bool = False) -> str:
    # Manager ou direction : le lien ouvre le rapport journalier (29/12/2026 :
    # « je fais la demande pour le rapport et ça me dit voir tes revenus »).
    if rapport:
        return ("📝 **Connexion au rapport journalier**\n"
                f"Clique ici pour ouvrir le rapport : <{lien}>\n"
                "Le lien marche une seule fois, pendant 15 minutes. "
                "Si tu n'as rien demandé, ignore ce message.")
    return ("🔐 **Connexion à tes revenus**\n"
            f"Clique ici pour voir tes revenus : <{lien}>\n"
            "Le lien marche une seule fois, pendant 15 minutes. "
            "Si tu n'as rien demandé, ignore ce message.")


def texte_mp_changement(quoi: str) -> str:
    return ("💳 **Ton moyen de paiement a été modifié** sur ta page de revenus "
            f"({quoi}).\nSi ce n'est pas toi, préviens ton manager tout de suite.")
