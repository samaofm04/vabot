"""« Mail X » sur TRUST TWITTER et POLE TWITTER FR : une adresse mail louée
chez SMSBower, et son code.

Propriétaire, 11/12/2026, après le passage des Numéros X chez SMSBower :
« normalement, il y a des mails, il y a même des numéros. Est-ce que sur les
serveurs, tu peux connecter ça ? », « mets les mails et les numéros pour les
générateurs, avec OTP ». Sa réponse sur maquette : « Dans 📱・numéro » — le
panneau Mail X est posé sous le panneau Numéro X, dans le même salon ; aucun
salon créé, 📧・adresse-outlook (ses mails à lui, le coffre) ne bouge pas.

Le même parcours que le Numéro X (numeros_x_discord) : un formulaire déjà
déroulé aux cases vides (« juste des blancs avant la commande », 18/10/2026) ;
au clic, le même formulaire rempli, pour le seul VA qui a cliqué, un seul à
l'écran ; le code s'y écrit quand il arrive. Tout est éphémère : au-delà de
15 minutes Discord ne laisse plus éditer le message, un nouveau clic sur le
panneau remontre le mail en cours avec ce qui est arrivé entre-temps.

Le mail vient de numgen.get_mail (SMSBower, la même clé que les numéros X).
Prix lu le 11/12/2026 : 0,011 $ une adresse gmail.com pour X. Seuls les codes
reçus comptent dans les 3 du jour, comme pour les numéros : un mail rendu sans
code ne mange pas le quota.

Pas de carte dans les tickets, pas de récap : seulement le panneau du salon.
"""
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numgen
import safe_json
import verif_discord as vd
import numeros_x_discord as nx
import pole_twitter_fr as _ptf

PREFIXE = "mailsb:"
FICHIER = Path(__file__).resolve().parent / "data" / "mail_x.json"

#: Les serveurs du panneau. Le salon n'est pas ici : c'est celui du panneau
#: Numéro X (outils_tickets le note), une seule table pour les deux.
SERVEURS: Dict[str, Dict[str, Any]] = {
    vd.TWITTER_ID: {"nom": "YouLab TWITTER", "quota": 3},
    _ptf.POLE_ID: {"nom": "POLE TWITTER FR", "quota": 3},
}
SERVICE = "tw"                  # Twitter/X chez SMSBower (mails)
DOMAINE = numgen.MAIL_DOMAIN    # gmail.com, comme les mails Instagram

#: Comme un numéro : au-delà, le mail est rendu s'il n'a pas eu de code.
DUREE_MAIL_SEC = 20 * 60
JETON_SEC = nx.JETON_SEC
POLL_SEC = 5
POLL_LENT_SEC = 15
POLL_RAPIDE_JUSQUA = 180
ERREURS_MAX = 5
#: Les prises gardées pour le quota : au-delà, elles ne servent plus à rien.
PRISES_GARDEES_SEC = 3 * 86400
CLE_CREDIT = "credit:mail"      # la même alerte que les mails des salons -numero-mail : un seul compte

_VERROU = threading.RLock()
_ACHATS: set = set()            # « gid:uid » dont l'achat est en cours
_ECOUTES: Dict[str, str] = {}   # « gid:uid » -> id du mail écouté
_REPRIS = [False]


def _fond(f):
    vd._EN_FOND(f)


def _dormir(s):
    time.sleep(s)


def _log(texte: str) -> None:
    print(f"[mailsb] {texte}", flush=True)


# ─── État ─────────────────────────────────────────────────────────────────
def _lire() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, default={}) or {}
    if not isinstance(d, dict):
        _log(f"{FICHIER.name} n'est pas un objet JSON : repart à vide")
        d = {}
    for k in ("actifs", "messages"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    if not isinstance(d.get("prises"), list):
        d["prises"] = []
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(FICHIER, d, indent=1):
        _log(f"écriture de {FICHIER.name} refusée")


def _actif(cle: str) -> Optional[Dict[str, Any]]:
    a = _lire()["actifs"].get(cle)
    return a if isinstance(a, dict) else None


def _maj(cle: str, act_id: str, **champs) -> Optional[Dict[str, Any]]:
    """Complète le mail `act_id` de `cle` ; None si ce n'est plus lui
    (« Autre » l'a remplacé entre-temps). La prise du jour suit : c'est elle
    que le quota relit."""
    with _VERROU:
        d = _lire()
        a = d["actifs"].get(cle)
        if not isinstance(a, dict) or str(a.get("id")) != str(act_id):
            return None
        a.update(champs)
        for pr in d["prises"]:
            if isinstance(pr, dict) and str(pr.get("id")) == str(act_id):
                for k in ("code_le", "clos"):
                    if k in champs:
                        pr[k] = champs[k]
        _ecrire(d)
        return a


def _vivant(a: Optional[Dict[str, Any]]) -> bool:
    return bool(a) and not a.get("clos") and \
        time.time() - float(a.get("pris_le") or 0) < DUREE_MAIL_SEC


def _jour(ts) -> str:
    """Le jour d'un instant, à l'heure du Bénin comme les numéros
    (cogs.numeros.jour_benin) : un seul minuit pour les deux quotas."""
    return str(nx._num().jour_benin(ts))


def mails_du_jour(uid: str, gid: str, maintenant: Optional[float] = None) -> int:
    """Les mails de `uid` qui comptent aujourd'hui : ceux qui ont reçu un
    code, et celui qui attend encore le sien. Un mail rendu ou expiré sans
    code ne compte pas."""
    now = time.time() if maintenant is None else maintenant
    jour, cle, n = _jour(now), f"{gid}:{uid}", 0
    for pr in _lire()["prises"]:
        if not isinstance(pr, dict) or pr.get("cle") != cle or _jour(pr.get("le") or 0) != jour:
            continue
        if pr.get("code_le") or (not pr.get("clos") and now - float(pr.get("le") or 0) < DUREE_MAIL_SEC):
            n += 1
    return n


# ─── Dessin (le formulaire du Numéro X) ───────────────────────────────────
BLANC = "`" + " " * 24 + "`"
BLANC_CODE = nx.BLANC_CODE
TITRE = "## Mail X"


def _bouton(action: str, label: str, emoji: str, style: int, act_id: str = "") -> Dict[str, Any]:
    return {"type": 2, "style": style, "label": label, "emoji": {"name": emoji},
            "custom_id": PREFIXE + action + (":" + act_id if act_id else "")}


def _prendre_bouton() -> Dict[str, Any]:
    return _bouton("prendre", "Prendre un mail", "📧", 3)


def _mail(a: Dict[str, Any]) -> str:
    # En code : une adresse avec « _ » passait en italique et perdait ses tirets bas.
    return "`%s`" % str(a.get("valeur") or "?").replace("`", "")


def vue_panneau() -> List[Dict[str, Any]]:
    return nx._vue([TITRE, "📧 " + BLANC, "🔐 " + BLANC_CODE], [_prendre_bouton()])


def vue_attente(texte: str, a: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    if a:
        return nx._vue([TITRE, "📧 " + _mail(a), "🔐 " + texte])
    return nx._vue([TITRE, "📧 " + texte, "🔐 " + BLANC_CODE])


def vue_close(texte: str) -> List[Dict[str, Any]]:
    return nx._vue([TITRE, "📧 " + BLANC, "🔐 " + BLANC_CODE, texte], [_prendre_bouton()])


def vue_actif(a: Dict[str, Any]) -> List[Dict[str, Any]]:
    act_id = str(a.get("id") or "")
    code = a.get("code")
    if code:
        ligne = "**%s**" % code
        boutons = [_bouton("fini", "C'est bon", "✅", 3, act_id),
                   _bouton("retry", "Nouveau code", "🔄", 1, act_id),
                   _bouton("autre", "Autre", "🔁", 2, act_id)]
    else:
        ligne = "⏳ En attente du code…"
        boutons = [_bouton("autre", "Autre", "🔁", 2, act_id),
                   _bouton("annuler", "Annuler", "❌", 4, act_id)]
    return nx._vue([TITRE, "📧 " + _mail(a), "🔐 " + ligne, a.get("souci") or ""], boutons)


# ─── Le message du VA ─────────────────────────────────────────────────────
def _texte(texte: str) -> Dict[str, Any]:
    return {"type": 4, "data": {"content": texte, "flags": nx.EPHEMERE}}


def _repondre(p: Dict[str, Any], cle: str, comps: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sur le message éphémère lui-même : changé sur place. Sur le panneau du
    salon : un NOUVEAU message, pour le seul cliqueur, qui efface le
    précédent — jamais deux formulaires pour un même mail."""
    jeton, app = str(p.get("token") or ""), vd.app_de_reponse(p)
    source = int(((p.get("message") or {}).get("flags")) or 0)
    with _VERROU:
        d = _lire()
        avant = d["messages"].get(cle)
        d["messages"][cle] = {"jeton": jeton, "app": app, "le": time.time()}
        _ecrire(d)
    if source & nx.EPHEMERE:
        return {"type": 7, "data": {"components": comps}}
    if isinstance(avant, dict) and avant.get("jeton") and avant.get("jeton") != jeton and \
            time.time() - float(avant.get("le") or 0) < JETON_SEC:
        try:
            _fond(lambda: _effacer(avant))
        except Exception as e:
            _log(f"effacement de l'ancien message non lancé ({type(e).__name__}: {e})")
    return {"type": 4, "data": {"flags": nx.V2 | nx.EPHEMERE, "components": comps}}


def _effacer(m: Dict[str, Any]) -> None:
    code, corps = vd.api("DELETE", f"/webhooks/{m.get('app') or ''}/{m['jeton']}/messages/@original")
    if code not in (204, 404):      # 404 : déjà fermé par la personne
        _log(f"ancien message non effacé : HTTP {code} {str(corps)[:160]}")


def _redessiner(cle: str, comps: Optional[List[Dict[str, Any]]] = None) -> int:
    a = _actif(cle)
    m = _lire()["messages"].get(cle)
    if not isinstance(m, dict) or not m.get("jeton") or (comps is None and not a):
        return 0
    if time.time() - float(m.get("le") or 0) > JETON_SEC:
        # Le message ne s'édite plus (jeton de 15 min) : le prochain clic du
        # VA sur le panneau le redessine avec ce qui est arrivé entre-temps.
        _log(f"{(a or {}).get('valeur', cle)} : jeton expiré, affichage au prochain clic")
        return 0
    code, corps = vd.api("PATCH", f"/webhooks/{m.get('app') or ''}/{m['jeton']}/messages/@original",
                         json={"components": comps or vue_actif(a), "allowed_mentions": {"parse": []}})
    if code != 200:
        _log(f"message éphémère non mis à jour : HTTP {code} {str(corps)[:160]}")
    return code


# ─── Clics ────────────────────────────────────────────────────────────────
def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """La réponse à un clic « mailsb: », ou None si ce n'est pas le nôtre :
    l'appelant (web_upload, /discord/interactions) passe au module suivant."""
    p = p or {}
    if p.get("type") != 3:
        return None
    cid = str((p.get("data") or {}).get("custom_id") or "")
    if not cid.startswith(PREFIXE):
        return None
    gid = str(p.get("guild_id") or "")
    conf = SERVEURS.get(gid)
    if not conf:
        return _texte("Ce bouton ne sert pas sur ce serveur.")
    membre = p.get("member") or {}
    user = membre.get("user") or {}
    uid = str(user.get("id") or "")
    if not uid.isdigit():
        return _texte("Compte introuvable.")
    _reprendre_ecoutes()
    morceaux = cid[len(PREFIXE):].split(":")
    action, act_id = morceaux[0], (morceaux[1] if len(morceaux) > 1 else "")
    cle = f"{gid}:{uid}"
    if action == "prendre":
        return _prendre(p, gid, uid, cle, membre, conf)
    if action in ("retry", "autre", "annuler", "fini"):
        return _agir(p, gid, uid, cle, membre, conf, action, act_id)
    return _texte("Action inconnue.")


def _quota_refus(uid: str, gid: str, membre: Dict[str, Any], conf: Dict[str, Any]) -> str:
    """"" si ce VA peut prendre un mail. Le staff n'est pas bridé. Un compte
    du jour illisible refuse : mieux qu'un quota qui ne tient plus."""
    if nx._staff(membre, gid):
        return ""
    try:
        n = mails_du_jour(uid, gid)
    except Exception as e:
        _log(f"compte du jour illisible pour {uid} ({type(e).__name__}: {e}) : refus")
        return "❌ Impossible de lire ton compte du jour : réessaie dans un instant."
    q = int(conf.get("quota") or 3)
    if n >= q:
        return "📵 %d codes reçus aujourd'hui : c'est le maximum. Reviens demain." % q
    return ""


def _prendre(p, gid, uid, cle, membre, conf):
    if not numgen.smsbower_key():
        _log("clic « Prendre un mail » : clé SMSBower absente")
        return _repondre(p, cle, vue_close(
            "❌ Mails indisponibles : la clé SMSBower n'est pas posée. Préviens un admin."))
    with _VERROU:
        if cle in _ACHATS:
            return {"type": 6}                    # le mail arrive dans le message courant
        a = _actif(cle)
        if _vivant(a):
            # Un mail déjà payé : on le remontre, on n'en rachète pas.
            rep = _repondre(p, cle, vue_actif(a))
            _assurer_ecoute(cle, a)
            return rep
        refus = _quota_refus(uid, gid, membre, conf)
        if refus:
            return _repondre(p, cle, vue_close(refus))
        _ACHATS.add(cle)
    # Le message d'abord, l'achat ensuite : l'achat écrit le mail dans LE
    # message courant, qui doit déjà être celui-ci.
    rep = _repondre(p, cle, vue_attente("⏳ Recherche d'un mail…"))
    try:
        _fond(lambda: _acheter(cle, gid, uid))
    except Exception as e:
        with _VERROU:
            _ACHATS.discard(cle)
        _log(f"achat non lancé pour {uid} ({type(e).__name__}: {e})")
        return _repondre(p, cle, vue_close("❌ Impossible pour le moment : réessaie dans un instant."))
    return rep


def _souci_achat(res: Any) -> str:
    """Le refus tel que le VA le lit. Un solde vide se dit en clair et
    prévient le staff (numgen.alerter_staff) ; recharger reste au propriétaire."""
    if not numgen.sans_credit(res):
        return "❌ " + str(res)[:200]
    etat = numgen.alerter_staff(CLE_CREDIT, (
        "⚠️ **Mail SMSBower sans crédit** (« %s ») : les VA ne peuvent plus prendre de mail "
        "(TRUST TWITTER, POLE TWITTER FR, salons -numero-mail). À recharger sur smsbower.app."
        % str(res)[:120]))
    if etat not in ("envoye", "deja", "hors production"):
        _log(f"alerte « {CLE_CREDIT} » non envoyée au staff : {etat}")
    return "❌ Service de mails sans crédit : le staff est prévenu."


def _acheter(cle, gid, uid):
    try:
        ok, res = numgen.get_mail(SERVICE, DOMAINE)
        if not ok or not isinstance(res, dict) or not res.get("mail"):
            _log(f"achat refusé pour {uid} : {res}")
            _redessiner(cle, vue_close(_souci_achat(res if not ok else "adresse vide rendue par SMSBower")))
            return
        numgen.fin_alerte(CLE_CREDIT)
        maintenant = int(time.time())
        a = {"id": str(res["id"]), "valeur": str(res["mail"]), "stale": str(res.get("stale") or ""),
             "par": uid, "pris_le": maintenant}
        with _VERROU:
            d = _lire()
            d["actifs"][cle] = a
            d["prises"] = [pr for pr in d["prises"] if isinstance(pr, dict)
                           and maintenant - float(pr.get("le") or 0) < PRISES_GARDEES_SEC]
            d["prises"].append({"cle": cle, "id": a["id"], "le": maintenant})
            _ecrire(d)
        _log(f"{a['valeur']} pris par {uid}")
        _redessiner(cle)
        _assurer_ecoute(cle, a)
    finally:
        with _VERROU:
            _ACHATS.discard(cle)


def _agir(p, gid, uid, cle, membre, conf, action, act_id):
    with _VERROU:
        if cle in _ACHATS:
            return {"type": 6}
        a = _actif(cle)
        if not a or str(a.get("id")) != act_id or a.get("clos"):
            # Un bouton d'un ancien message : on montre ce qui est vrai maintenant.
            if a and str(a.get("id")) != act_id and _vivant(a):
                return _repondre(p, cle, vue_actif(a))
            return _repondre(p, cle, vue_close("Ce mail n'est plus actif."))
        a = _maj(cle, act_id, souci="") or a
        if action == "fini":
            if not a.get("code") and _vivant(a):
                return _repondre(p, cle, vue_actif(a))    # « C'est bon » sans code : rien à clore
            _maj(cle, act_id, clos="fini")
        elif action == "retry":
            if not a.get("code") or not _vivant(a):
                return _repondre(p, cle, vue_actif(a) if _vivant(a) else vue_close("Ce mail n'est plus actif."))
            # Le code déjà lu devient « l'ancien » : get_mail_code attend qu'il change.
            a = _maj(cle, act_id, stale=str(a.get("code") or ""), code=None) or a
    if action == "fini":
        _fond(lambda: numgen.mail_finish(act_id))
        return _repondre(p, cle, vue_close("✅ C'est bon."))
    if action == "retry":
        rep = _repondre(p, cle, vue_actif(a))
        _assurer_ecoute(cle, a)
        return rep
    rep = _repondre(p, cle, vue_attente("⏳ Annulation…" if action == "annuler" else "⏳ Autre mail…", a))
    _fond(lambda: _rendre(cle, gid, uid, membre, conf, act_id, action))
    return rep


def _rendu_ok(rendu: Any) -> bool:
    """SMSBower a-t-il repris le mail ? Un dict dont le statut n'est ni 0 ni
    absent (la même lecture que cogs/numeros._rendu_ok)."""
    return isinstance(rendu, dict) and rendu.get("status") not in (0, "0", None)


def _rendre(cle, gid, uid, membre, conf, act_id, action):
    a = _actif(cle)
    if not a or str(a.get("id")) != act_id:
        return
    if a.get("code"):
        numgen.mail_finish(act_id)                # il a servi : clos, rien à rembourser
    else:
        rendu = numgen.mail_cancel(act_id)
        if not _rendu_ok(rendu):
            # Compté et dit : un mail non repris reste payé.
            _log(f"{action} de {a.get('valeur')} : rendu refusé par SMSBower ({str(rendu)[:160]})")
    _maj(cle, act_id, clos="remplace" if action == "autre" else "annule")
    _log(f"{a.get('valeur')} : {action} par {uid}")
    if action == "annuler":
        _redessiner(cle, vue_close(
            "❌ Mail annulé." if a.get("code")
            else "❌ Mail annulé : il ne compte pas dans tes %d du jour." % int(conf.get("quota") or 3)))
        return
    refus = _quota_refus(uid, gid, membre, conf)
    if refus:
        _redessiner(cle, vue_close(refus))
        return
    with _VERROU:
        if cle in _ACHATS:
            return
        _ACHATS.add(cle)
    _acheter(cle, gid, uid)


# ─── Écoute du code ───────────────────────────────────────────────────────
def _assurer_ecoute(cle: str, a: Dict[str, Any]) -> None:
    act_id = str(a.get("id") or "")
    with _VERROU:
        if not act_id or a.get("code") or not _vivant(a) or _ECOUTES.get(cle) == act_id:
            return
        _ECOUTES[cle] = act_id
    try:
        _fond(lambda: _ecouter(cle, act_id))
    except Exception as e:
        with _VERROU:
            _ECOUTES.pop(cle, None)
        _log(f"écoute de {act_id} non lancée ({type(e).__name__}: {e})")


def _ecouter(cle: str, act_id: str) -> None:
    erreurs = 0
    try:
        while True:
            a = _actif(cle)
            if not a or str(a.get("id")) != act_id or a.get("clos") or a.get("code"):
                return
            age = time.time() - float(a.get("pris_le") or 0)
            if age >= DUREE_MAIL_SEC:
                _maj(cle, act_id, clos="expire")
                if a.get("code_le"):
                    # Il a déjà servi (« Nouveau code » en attente) : rien à rendre.
                    _log(f"{a.get('valeur')} : pas de nouveau code, mail expiré")
                    _redessiner(cle, vue_close("⌛ Ce mail ne reçoit plus de code (expiré). Prends-en un autre."))
                    return
                rendu = numgen.mail_cancel(act_id)        # rendu s'il peut encore l'être
                _log(f"{a.get('valeur')} : aucun code en {DUREE_MAIL_SEC // 60} min"
                     + ("" if _rendu_ok(rendu) else f", rendu refusé par SMSBower ({str(rendu)[:120]})"))
                quota = int((SERVEURS.get(cle.split(":", 1)[0]) or {}).get("quota") or 3)
                _redessiner(cle, vue_close(
                    "⌛ Aucun code en 20 min : mail rendu, il ne compte pas dans tes %d du jour." % quota))
                return
            etat, val = numgen.get_mail_code(act_id, str(a.get("stale") or ""))
            if etat == "code" and val:
                if _maj(cle, act_id, code=val, code_le=int(time.time()), souci=""):
                    _log(f"{a.get('valeur')} : code reçu")
                    _redessiner(cle)
                return
            if etat == "error":
                erreurs += 1
                _log(f"{a.get('valeur')} : lecture du code en échec ({erreurs}/{ERREURS_MAX}) : {val}")
                if erreurs >= ERREURS_MAX:
                    _maj(cle, act_id, souci="❌ Écoute du code interrompue (%s). Reclique sur "
                                            "« Prendre un mail » pour la relancer." % str(val)[:80])
                    _redessiner(cle)
                    return
            else:
                erreurs = 0
            _dormir(POLL_SEC if age < POLL_RAPIDE_JUSQUA else POLL_LENT_SEC)
    finally:
        with _VERROU:
            if _ECOUTES.get(cle) == act_id:
                _ECOUTES.pop(cle, None)


def _reprendre_ecoutes() -> None:
    """Après un redémarrage, un mail en attente n'était plus écouté : son code
    arrivait chez SMSBower et ne s'affichait jamais (vu sur les numéros X le
    17/10/2026). Relancé au démarrage et au premier clic qui suit."""
    with _VERROU:
        if _REPRIS[0]:
            return
        _REPRIS[0] = True
    try:
        actifs = _lire()["actifs"]
    except Exception as e:
        _log(f"reprise des écoutes impossible ({type(e).__name__}: {e})")
        return
    n = 0
    for cle, a in list(actifs.items()):
        if cle.split(":", 1)[0] in SERVEURS and isinstance(a, dict) and _vivant(a) and not a.get("code"):
            _assurer_ecoute(cle, a)
            n += 1
    if n:
        _log(f"reprise : {n} mail(s) en attente réécouté(s)")


def demarrer() -> None:
    """Au démarrage du site : les mails en attente sont réécoutés."""
    def _go():
        _dormir(20)                          # laisser le site se lever
        _reprendre_ecoutes()
    threading.Thread(target=_go, daemon=True).start()
