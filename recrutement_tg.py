# -*- coding: utf-8 -*-
"""recrutement_tg.py — Recruter sur Telegram, accueillir sur YouLab AGENCY.

Proprietaire, 22/12/2026 : « les potentiels interesses soient rediriges vers
un bot qui leur donne le lien du canal Discord de recrutement, et qu'un des
bots Discord fasse la veille des nouveaux arrivants et le notifie a @andeye7
@MINI BOSS @MANAGER MYM @MANAGER OF @MANAGEW CHETTEW. Les arrivants ne voient
que le seul canal de recrutement et rien d'autre. » Les annonces, elles,
partent par l'automatisation native de Telegram : ce bot ne publie RIEN.

LE PARCOURS
  annonce Telegram -> t.me/<bot> -> bouton vers l'invitation Discord -> le
  nouveau recoit le role CANDIDAT et ne voit que 📩・recrutement -> Siri y
  poste une ligne qui mentionne les responsables.

POURQUOI UN ROLE, ET PAS @everyone. Le 22/12, douze salons du serveur
(presence, bilan-jour, bilan-quinzaine, les salons d'Alicia, Sarah et Julia)
etaient ouverts a tous. Les fermer a @everyone les aurait aussi fermes aux
chatteurs qui ne les voient que par la. Le role Candidat, lui, porte un refus
de voir ces salons-la et n'est donne qu'aux arrivants : rien ne change pour
les membres deja presents.

POURQUOI L'INVITATION DONNE LE ROLE (role_ids). Siri n'a pas de programme
branche sur Discord : il relit les membres toutes les PERIODE_S secondes. Un
role pose apres coup aurait laisse les bilans visibles pendant ce temps. Le
releve ne rattrape que ceux qui entrent par un AUTRE lien.

LE CANDIDAT RETENU : des qu'un responsable lui donne un autre role, Candidat
lui est retire (sinon les salons ouverts a tous lui resteraient fermes).

Rien ne se passe sur Discord avant « Activer » sur la page /recrutement-tg.

Trois fichiers, un seul ecrivain chacun (page, fil Discord, fil Telegram) :
deux fils sur le meme JSON se seraient efface leurs ecritures.
"""
from __future__ import annotations

import hashlib
import html
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
F_REGLAGES = DATA_DIR / "recrutement_tg.json"            # ecrit par la page
F_DISCORD = DATA_DIR / "recrutement_tg_discord.json"     # ecrit par le fil Discord
F_TELEGRAM = DATA_DIR / "recrutement_tg_bot.json"        # ecrit par le fil Telegram

NOM_SALON = "📩・recrutement"
NOM_ROLE = "🆕 Candidat"
SUJET = "Bienvenue ! Présente-toi ici (expérimenté ou débutant, tes disponibilités), puis écris au responsable du recrutement."
PSEUDO_A_PREVENIR = "andeye7"
#: Celui que le candidat contacte une fois sur Discord (modifiable sur la page).
#: Toujours ecrit SANS @ cote Telegram : « @boya02_0 » y deviendrait un lien
#: vers le compte Telegram de ce nom, qui peut etre n'importe qui.
RESPONSABLE = "boya02_0"
#: Les roles a prevenir : (libelle, noms acceptes). « MANAGEW CHETTEW » est
#: l'orthographe du serveur ; les autres graphies, au cas ou il serait corrige.
ROLES_A_PREVENIR = (
    ("MINI BOSS", ("miniboss",)),
    ("MANAGER MYM", ("managermym",)),
    ("MANAGER OF", ("managerof",)),
    ("MANAGEW CHETTEW", ("managewchettew", "managerchetter", "managerchatter", "managerchatteur")),
)
PERIODE_S = 15
RELECTURE_SALONS_S = 60          # un salon ouvert cree apres coup est masque dans la minute
RELECTURE_INVITATION_S = 600
MAX_PAR_TOUR = 10

# permissions Discord
INVITER, GERER_SALONS, ADMIN = 1 << 0, 1 << 4, 1 << 3
VOIR, ECRIRE, LIENS, HISTORIQUE = 1 << 10, 1 << 11, 1 << 14, 1 << 16
MENTIONNER, GERER_ROLES = 1 << 17, 1 << 28

ACCUEIL_DEFAUT = (
    "👋 Salut et bienvenue chez YouLab Agency !\n\n"
    "Merci de l'intérêt que tu portes à notre annonce. Nous sommes une agence, "
    "et nous recrutons en ce moment pour agrandir notre équipe.\n\n"
    "💰 Rémunération : 14 % de commission\n"
    "🎁 Possibilité de primes\n"
    "🪙 Paiement : en crypto\n"
    "🕒 Plusieurs horaires disponibles\n"
    "🎓 Expérimenté ou débutant : une formation est prévue si tu débutes\n\n"
    "👉 Pour postuler :\n"
    "1. Rejoins notre serveur Discord : {lien}\n"
    "2. Présente-toi dans le salon de recrutement : expérimenté ou débutant, et tes disponibilités\n"
    "3. Écris ensuite au responsable du recrutement : {responsable}. Si tu as de "
    "l'expérience, envoie-lui tes preuves en privé 📸\n\n"
    "N'écris qu'à cette personne : elle s'occupe de ta candidature."
)
#: Dictees par le proprietaire le 22/12/2026 : ce que les candidats demandent.
INFOS_DEFAUT = (
    {"titre": "💰 Combien et comment ça paye ?",
     "texte": "💰 La rémunération est de 14 % de commission.\n🎁 Des primes sont possibles.\n🪙 Le paiement se fait en crypto.\n\n"
              "Une question sur le calcul ou les dates de paiement ? Rejoins notre "
              "Discord et pose-la au responsable, {responsable} :\n{lien}"},
    {"titre": "ℹ️ Je veux d'autres informations",
     "texte": "Pour plus d'informations, rejoins notre serveur Discord avec le lien "
              "du message d'accueil. Le voici à nouveau :\n{lien}\n\n"
              "Une fois sur le serveur, contacte le responsable : {responsable}. Il "
              "répondra à tes questions."},
)
BOUTON = "🎯 Rejoindre le recrutement"
#: Les informations que le proprietaire fait envoyer par le bot : un bouton chacune.
MAX_INFOS = 8
#: Une meme personne ne recoit pas l'accueil en boucle si elle ecrit dix fois.
REPOS_ACCUEIL_S = 30
CONFIDENTIALITE = (
    "🔒 Ce bot garde seulement une empreinte de ton identifiant Telegram et la "
    "date de ton premier message, pour compter les candidats. Tes messages ne "
    "sont pas conservés. Envoie /supprimer pour effacer cette trace."
)
#: Affiche sur la page. Source : telegram.org/faq_spam et core.telegram.org/api/scheduled-messages
CONSEILS = (
    "Publie seulement dans des groupes qui acceptent les annonces de recrutement. Dans le doute, demande à l'admin : "
    "ce sont les signalements des membres et des admins qui font limiter un compte.",
    "Telegram Premium permet de répéter un message programmé (une fois par jour au plus), mais ne protège pas d'une limite pour spam.",
    "Une fois par semaine et par groupe suffit le plus souvent. Suis la règle du groupe si elle est plus stricte.",
    "N'écris jamais en premier à des inconnus en privé : laisse-les venir au bot par le lien de l'annonce.",
    "Dis clairement qui recrute, pour quel travail et comment c'est payé. Mets un seul lien : celui du bot.",
    "Un admin supprime ton annonce ou te demande d'arrêter : retire le message programmé de ce groupe.",
    "Compte limité : arrête tout envoi et écris à @SpamBot. Continuer allonge la limite, qui peut devenir définitive.",
)

ETAT: Dict[str, Any] = {"discord": "", "telegram": "", "username": "", "tour": 0.0}
_VERROU_REGLAGES = threading.Lock()
_STOP = threading.Event()
_FILS: List[threading.Thread] = []


def _norm(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _lire(p: Path) -> Dict[str, Any]:
    if p == F_REGLAGES:
        # « actif » ne vient jamais de la copie .prev : elle disait encore
        # « active », et effacer le fichier pour arreter rallumait le bot. Le
        # token, le lien et les textes, eux, en sont repris.
        d = safe_json.load_reglages(p, interrupteurs=("actif",))
        return {**d, "actif": d["actif"] is True} if isinstance(d, dict) and "actif" in d else d or {}
    d = safe_json.load(str(p), default=None)
    return d if isinstance(d, dict) else {}


def _ecrire(p: Path, d: Dict[str, Any]) -> None:
    if safe_json.write(str(p), d) is False:
        raise RuntimeError(f"écriture de {p.name} refusée")


def _dire(quoi: str, texte: str) -> None:
    """L'etat affiche sur la page ; au journal seulement quand il change."""
    if ETAT.get(quoi) != texte:
        ETAT[quoi] = texte
        if texte:
            print(f"[recrutement-tg] {quoi} : {texte}", flush=True)


# ─── Discord : lecture ───────────────────────────────────────────────────────

def _guilde() -> Optional[str]:
    import pointage_discord as pd
    return pd.guilde()


def _api(methode: str, chemin: str, **kw):
    import verif_discord as vd
    return vd.api(methode, chemin, gid=_guilde(), **kw)


def _ok(code: int) -> bool:
    return 200 <= int(code or 0) < 300


def _exiger(quoi: str, code: int, corps: Any) -> Any:
    if not _ok(code):
        detail = corps.get("message") if isinstance(corps, dict) else ""
        raise RuntimeError(f"{quoi} : refusé par Discord ({code} {detail or ''})".strip())
    return corps


def permissions_siri(gid: str) -> int:
    code, gs = _api("GET", "/users/@me/guilds")
    for g in _exiger("lecture des serveurs", code, gs) or []:
        if str(g.get("id")) == gid:
            return int(g.get("permissions") or 0)
    raise RuntimeError("Siri n'est pas sur YouLab AGENCY")


def lire_membres(gid: str) -> List[Dict[str, Any]]:
    """Tous les membres, ou une erreur : une liste amputee ferait passer des
    presents pour des departs, puis pour des arrivees."""
    res: List[Dict[str, Any]] = []
    apres = "0"
    while True:
        code, lot = _api("GET", f"/guilds/{gid}/members?limit=1000&after={apres}")
        _exiger("lecture des membres", code, lot)
        res += lot
        if len(lot) < 1000:
            return res
        apres = str(lot[-1]["user"]["id"])


def responsable(reglages: Dict[str, Any]) -> str:
    return str(reglages.get("responsable") or RESPONSABLE)


def cibles(roles: List[Dict[str, Any]], membres: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Qui prevenir : {"roles": [role], "membre": id, "responsable": id, "manque": [noms]}."""
    ids = {str((m.get("user") or {}).get("username") or "").lower(): str(m["user"]["id"]) for m in membres}
    trouves, manque = [], []
    for lib, noms in ROLES_A_PREVENIR:
        r = [x for x in roles if _norm(x.get("name")) in noms]
        trouves += r
        if not r:
            manque.append("@" + lib)
    resp = responsable(_lire(F_REGLAGES))
    manque += ["@" + p for p in dict.fromkeys((PSEUDO_A_PREVENIR, resp)) if p not in ids]
    return {"roles": trouves, "membre": ids.get(PSEUDO_A_PREVENIR, ""),
            "responsable": ids.get(resp, ""), "manque": manque}


def visible_du_candidat(salon: Dict[str, Any], gid: str, base: int, role: str = "") -> bool:
    """Ce salon se voit-il avec le seul role Candidat ? (calcul de Discord :
    droits de @everyone, puis son exception, puis celle du role)"""
    p = base
    exceptions = {str(o.get("id")): o for o in salon.get("permission_overwrites") or []}
    for i in (gid, role):
        o = exceptions.get(i) if i else None
        if o:
            p = (p & ~int(o.get("deny") or 0)) | int(o.get("allow") or 0)
    return bool(p & VOIR)


def salons_ouverts(salons, roles, gid: str, role: str = "", sauf: str = "") -> List[Dict[str, Any]]:
    base = next((int(r.get("permissions") or 0) for r in roles if str(r["id"]) == gid), 0)
    return [s for s in salons if str(s["id"]) != sauf and visible_du_candidat(s, gid, base, role)]


def manques_siri(perms: int) -> List[str]:
    if perms & ADMIN:
        return []
    return [nom for bit, nom in ((GERER_ROLES, "Gérer les rôles"), (GERER_SALONS, "Gérer les salons"),
                                 (INVITER, "Créer une invitation")) if not perms & bit]


def roles_muets(roles_cibles, perms: int) -> List[str]:
    """Les roles que Siri ecrirait sans que personne soit notifie."""
    if perms & (ADMIN | MENTIONNER):
        return []
    return ["@" + str(r.get("name")) for r in roles_cibles if not r.get("mentionable")]


def diagnostic() -> Dict[str, Any]:
    """Lecture seule, pour la page : ce qui se passera a l'activation."""
    gid = _guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    perms = permissions_siri(gid)
    c1, roles = _api("GET", f"/guilds/{gid}/roles")
    c2, salons = _api("GET", f"/guilds/{gid}/channels")
    _exiger("lecture des rôles", c1, roles)
    _exiger("lecture des salons", c2, salons)
    cib = cibles(roles, lire_membres(gid))
    d = _lire(F_DISCORD)
    return {"manques": manques_siri(perms), "introuvables": cib["manque"],
            "muets": roles_muets(cib["roles"], perms),
            "ouverts": [str(s.get("name")) for s in
                        salons_ouverts(salons, roles, gid, str(d.get("role") or ""), str(d.get("salon") or ""))
                        if s.get("type") != 4]}


# ─── Discord : installation ──────────────────────────────────────────────────

def installer(gid: str, d: Dict[str, Any], membres: List[Dict[str, Any]]) -> None:
    """Role, salons masques, salon de recrutement, invitation — dans cet
    ordre : l'invitation n'existe que lorsque tout le reste est ferme."""
    manque = manques_siri(permissions_siri(gid))
    if manque:
        raise RuntimeError("Siri n'a pas : " + ", ".join(manque))
    code, roles = _api("GET", f"/guilds/{gid}/roles")
    _exiger("lecture des rôles", code, roles)
    code, salons = _api("GET", f"/guilds/{gid}/channels")
    _exiger("lecture des salons", code, salons)

    # Repris par son nom si l'etat a ete perdu : jamais deux roles, deux salons.
    role = next((r for r in roles if str(r["id"]) == d.get("role")), None) \
        or next((r for r in roles if r.get("name") == NOM_ROLE), None)
    if role is None:
        code, role = _api("POST", f"/guilds/{gid}/roles",
                          json={"name": NOM_ROLE, "permissions": "0", "mentionable": False, "hoist": True})
        _exiger("création du rôle Candidat", code, role)
    if d.get("role") != str(role["id"]):
        d["role"] = str(role["id"])
        d.pop("invitation", None)            # l'ancienne donnait l'ancien role
        _ecrire(F_DISCORD, d)

    cib = cibles(roles, membres)
    d["cibles"] = {"roles": [str(r["id"]) for r in cib["roles"]], "membre": cib["membre"],
                    "responsable": cib["responsable"]}

    salon = next((s for s in salons if str(s["id"]) == d.get("salon")), None) \
        or next((s for s in salons if s.get("name") == NOM_SALON), None)
    for s in salons_ouverts(salons, roles, gid, d["role"], str((salon or {}).get("id") or "")):
        ancien = next((o for o in s.get("permission_overwrites") or [] if str(o.get("id")) == d["role"]), {})
        code, r = _api("PUT", f"/channels/{s['id']}/permissions/{d['role']}",
                       json={"type": 0, "allow": str(int(ancien.get("allow") or 0) & ~VOIR),
                             "deny": str(int(ancien.get("deny") or 0) | VOIR)})
        _exiger(f"masquer {s.get('name')} aux candidats", code, r)

    if salon is None:
        code, moi = _api("GET", "/users/@me")
        _exiger("identité de Siri", code, moi)
        lire_ecrire = str(VOIR | ECRIRE | HISTORIQUE)
        droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(VOIR)},
                  {"id": d["role"], "type": 0, "allow": lire_ecrire, "deny": "0"},
                  {"id": str(moi["id"]), "type": 1, "allow": str(VOIR | ECRIRE | LIENS | HISTORIQUE), "deny": "0"}]
        droits += [{"id": i, "type": 0, "allow": lire_ecrire, "deny": "0"} for i in d["cibles"]["roles"]]
        droits += [{"id": i, "type": 1, "allow": lire_ecrire, "deny": "0"}
                   for i in dict.fromkeys((cib["membre"], cib["responsable"])) if i]
        code, salon = _api("POST", f"/guilds/{gid}/channels",
                           json={"name": NOM_SALON, "type": 0, "topic": SUJET, "permission_overwrites": droits})
        _exiger("création du salon de recrutement", code, salon)
    if d.get("salon") != str(salon["id"]):
        d["salon"] = str(salon["id"])
        d.pop("invitation", None)
        _ecrire(F_DISCORD, d)

    if d.get("invitation") and time.time() - float(d.get("invitation_vue") or 0) > RELECTURE_INVITATION_S:
        code, _r = _api("GET", f"/invites/{d['invitation']}")
        if code == 404:                      # supprimee a la main : on en refait une
            d.pop("invitation", None)
        elif _ok(code):
            d["invitation_vue"] = time.time()
    if not d.get("invitation"):
        code, inv = _api("POST", f"/channels/{d['salon']}/invites",
                         json={"max_age": 0, "max_uses": 0, "unique": True, "role_ids": [d["role"]]})
        _exiger("création de l'invitation", code, inv)
        d["invitation"], d["invitation_vue"] = str(inv["code"]), time.time()
    _ecrire(F_DISCORD, d)


# ─── Discord : la veille des arrivees ────────────────────────────────────────

def message_arrivee(uid: str, pseudo: str, cib: Dict[str, Any]) -> Dict[str, Any]:
    pings = ([f"<@{cib['membre']}>"] if cib.get("membre") else []) + [f"<@&{i}>" for i in cib.get("roles") or []]
    pseudo = pseudo.replace("`", "'")
    resp = cib.get("responsable")
    # Le candidat n'ecrit qu'au responsable ; les autres sont prevenus, et le
    # message le dit : cinq mentions a la suite se lisaient « contacte-les tous ».
    # Les preuves vont en prive : les candidats lisent tous ce salon.
    suite = ("Pour ta candidature :\n"
             "1️⃣ Présente-toi ici : **expérimenté** ou **débutant**, et tes disponibilités\n"
             f"2️⃣ Écris ensuite **uniquement** à <@{resp}>, le responsable du recrutement. "
             "Si tu as de l'expérience, envoie-lui tes preuves en privé 📸" if resp
             else "Présente-toi ici, un responsable te répond.")
    return {"content": f"🆕 **Nouvel arrivant** : <@{uid}> (`{pseudo}`)\n"
                       f"Bienvenue ! {suite}\n\n"
                       "-# Équipe prévenue, pas besoin de leur écrire : " + " ".join(pings),
            # une reponse perdue en route ne doit pas faire sonner tout le monde deux fois
            "nonce": f"rec{uid}", "enforce_nonce": True,
            "allowed_mentions": {"users": [x for x in dict.fromkeys((uid, cib.get("membre"), resp)) if x],
                                 "roles": list(cib.get("roles") or [])}}


def relever(gid: str, d: Dict[str, Any], membres: List[Dict[str, Any]]) -> int:
    """Annonce les nouveaux et tient le role Candidat. Rend le nombre d'annonces."""
    humains = {str(m["user"]["id"]): m for m in membres if not (m.get("user") or {}).get("bot")}
    if not isinstance(d.get("vus"), dict):
        # premier releve : ceux qui sont deja la ne sont pas des arrivants
        d["vus"] = {u: {"le": str(m.get("joined_at") or ""), "ok": True} for u, m in humains.items()}
        _ecrire(F_DISCORD, d)
        return 0
    vus, role, n = d["vus"], d["role"], 0
    change = False
    erreurs = []
    for u in [u for u in vus if u not in humains]:       # parti : son retour sera annonce
        del vus[u]
        change = True
    for u, m in humains.items():
        siens = [str(r) for r in m.get("roles") or []]
        autres = [r for r in siens if r != role]
        le = str(m.get("joined_at") or "")
        fiche = vus.get(u)
        nouveau = not fiche or fiche.get("le") != le
        if role in siens and autres:
            code, r = _api("DELETE", f"/guilds/{gid}/members/{u}/roles/{role}")
            if not _ok(code):
                erreurs.append(f"rôle Candidat non retiré à {u} ({code})")
        pose = role in siens or bool(autres)
        if not pose and (nouveau or not fiche.get("ok")):
            code, r = _api("PUT", f"/guilds/{gid}/members/{u}/roles/{role}")
            pose = _ok(code)
            if not pose:
                erreurs.append(f"rôle Candidat non donné à {u} ({code})")
        if nouveau:
            if n >= MAX_PAR_TOUR:
                continue                                 # au tour suivant
            code, r = _api("POST", f"/channels/{d['salon']}/messages",
                           json=message_arrivee(u, str(m["user"].get("username") or "?"), d.get("cibles") or {}))
            if not _ok(code):
                erreurs.append(f"arrivée de {u} non annoncée ({code})")
                continue                                 # pas note : retente au tour suivant
            n += 1
            vus[u] = {"le": le, "ok": pose}
            d["arrivees"] = int(d.get("arrivees") or 0) + 1
            _ecrire(F_DISCORD, d)                        # tout de suite : un redemarrage ne reposte rien
        elif bool(fiche.get("ok")) != pose and pose:
            fiche["ok"] = change = True
    if change:
        _ecrire(F_DISCORD, d)
    if erreurs:
        raise RuntimeError(" ; ".join(erreurs[:3]))
    return n


_INSTALLE = {"ts": 0.0}


def tour_discord() -> None:
    if not _lire(F_REGLAGES).get("actif"):
        _INSTALLE["ts"] = 0.0
        _dire("discord", "")
        d = _lire(F_DISCORD)
        if "vus" in d:
            # La reprise repart des presents : apres trois semaines de pause,
            # annoncer d'un coup tous les arrives aurait fait sonner l'equipe
            # des dizaines de fois.
            del d["vus"]
            _ecrire(F_DISCORD, d)
        return
    gid = _guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    d = _lire(F_DISCORD)
    membres = lire_membres(gid)
    if time.time() - _INSTALLE["ts"] > RELECTURE_SALONS_S or not d.get("invitation"):
        # la reference AVANT l'invitation : le premier venu est bien un arrivant
        if not isinstance(d.get("vus"), dict):
            relever(gid, d, membres)
        installer(gid, d, membres)
        _INSTALLE["ts"] = time.time()
    relever(gid, d, membres)
    ETAT["tour"] = time.time()
    _dire("discord", "en veille")


# ─── Telegram ────────────────────────────────────────────────────────────────

class TropVite(RuntimeError):
    """Telegram demande d'attendre (429) : insister prolonge le blocage."""
    def __init__(self, attente: int):
        super().__init__(f"Telegram demande d'attendre {attente} s")
        self.attente = attente


def _tg(token: str, methode: str, **params):
    """Jamais l'adresse dans une erreur : elle contient le token."""
    import requests
    import tg_perso
    attente = int(params.get("timeout") or 0) if methode == "getUpdates" else 0
    try:
        r = tg_perso._HTTP.post(f"https://api.telegram.org/bot{token}/{methode}", json=params, timeout=attente + 20)
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RuntimeError(f"Telegram injoignable ({type(e).__name__})") from None
    if not j.get("ok"):
        if j.get("error_code") == 429:
            raise TropVite(max(1, int((j.get("parameters") or {}).get("retry_after") or 30)))
        raise RuntimeError(f"{methode} : {j.get('description')}")
    return j.get("result")


def accueil(reglages: Dict[str, Any]) -> str:
    return reglages.get("accueil") or ACCUEIL_DEFAUT


def infos(reglages: Dict[str, Any]) -> List[Dict[str, str]]:
    # Ni accueil ni information : la page n'a servi qu'a coller le token. Une
    # fois l'accueil enregistre, une liste vide est un choix.
    if not reglages.get("accueil") and not reglages.get("infos"):
        return [dict(i) for i in INFOS_DEFAUT]
    return [i for i in reglages.get("infos") or [] if i.get("titre") and i.get("texte")]


def lien_discord(reglages: Dict[str, Any], d: Dict[str, Any]) -> str:
    """Celui que le proprietaire a colle, sinon celui que Siri a cree."""
    if reglages.get("lien"):
        return str(reglages["lien"])
    return f"https://discord.gg/{d['invitation']}" if d.get("invitation") else ""


def verifier_lien(brut: str) -> tuple:
    """(lien propre, remarque) ; RuntimeError si le lien ne mene pas chez nous."""
    if re.search(r"discord(?:app)?\.com/channels/", brut):
        raise RuntimeError("c'est l'adresse d'un salon, pas une invitation : elle ne marche que pour ceux qui sont "
                           "déjà sur le serveur. Laisse le champ vide, le bot crée la bonne invitation")
    x = re.fullmatch(r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/([\w-]+)/?(?:\?.*)?", brut)
    if not x:
        raise RuntimeError("ce n'est pas un lien d'invitation Discord (discord.gg/…)")
    code, inv = _api("GET", f"/invites/{x[1]}")
    if code == 404:
        raise RuntimeError("cette invitation Discord n'existe pas ou a expiré")
    _exiger("lecture de l'invitation", code, inv)
    if str((inv.get("guild") or {}).get("id") or "") != str(_guilde()):
        raise RuntimeError("cette invitation mène à un autre serveur que YouLab AGENCY")
    note = ""
    if inv.get("expires_at"):
        note = (f" ⚠️ Ce lien Discord expire le {str(inv['expires_at'])[:10]} : "
                "choisis « Expire après : jamais » pour qu'il reste valable.")
    return f"https://discord.gg/{x[1]}", note


def _remplir(texte: str, lien: str, reglages: Dict[str, Any]) -> str:
    return texte.replace("{lien}", lien).replace("{responsable}", responsable(reglages))


def _cle(titre: str) -> str:
    """Le bouton designe l'information par son titre, pas par son rang : un
    ancien bouton n'envoie pas une autre reponse quand la liste change."""
    return "i:" + hashlib.sha256(titre.encode("utf-8")).hexdigest()[:16]


def _clavier(reglages: Dict[str, Any], lien: str) -> Dict[str, Any]:
    return {"inline_keyboard": [[{"text": BOUTON, "url": lien}]]
            + [[{"text": i["titre"], "callback_data": _cle(i["titre"])}] for i in infos(reglages)]}


def _empreinte(token: str, uid: Any) -> str:
    """De quoi compter les personnes sans garder leur identifiant Telegram."""
    return hashlib.sha256(f"{token}/{uid}".encode()).hexdigest()[:20]


_ACCUEILLIS: Dict[Any, float] = {}


def traiter(token: str, reglages: Dict[str, Any], up: Dict[str, Any], lien: str, personnes: Dict[str, Any]) -> None:
    """Repond a un message ou a un appui sur un bouton. En prive seulement, et
    toujours a quelqu'un qui a ecrit le premier : jamais d'envoi spontane."""
    appui = up.get("callback_query")
    message = (appui or up).get("message") or {}
    chat = message.get("chat") or {}
    qui = ((appui or message).get("from")) or {}
    if chat.get("type") != "private" or qui.get("is_bot"):
        return
    uid = chat["id"]
    texte = str(message.get("text") or "").strip()
    commande = texte.split()[0].split("@")[0].lower() if texte.startswith("/") and not appui else ""

    def envoyer(contenu: str, **kw) -> None:
        _tg(token, "sendMessage", chat_id=uid, text=contenu, link_preview_options={"is_disabled": True}, **kw)

    if commande == "/supprimer":
        personnes.pop(_empreinte(token, uid), None)
        envoyer("✅ C'est effacé.")
        return
    if commande == "/privacy":
        envoyer(CONFIDENTIALITE)
        return
    if appui:
        try:                                             # arrete le sablier du bouton
            _tg(token, "answerCallbackQuery", callback_query_id=appui["id"])
        except TropVite:
            raise
        except RuntimeError:
            pass                                         # appui trop ancien : la reponse part quand meme
        choix = next((i for i in infos(reglages) if _cle(i["titre"]) == appui.get("data")), None)
    else:
        # le titre ecrit a la main vaut un appui sur le bouton
        choix = next((i for i in infos(reglages) if _norm(i["titre"]) and _norm(i["titre"]) == _norm(texte)), None)
    if choix:
        envoyer(_remplir(choix["texte"], lien, reglages), reply_markup=_clavier(reglages, lien))
    else:
        if time.time() - _ACCUEILLIS.get(uid, 0) < REPOS_ACCUEIL_S:
            return
        texte = accueil(reglages)
        if "{lien}" not in texte:                        # l'accueil donne toujours le lien
            texte += "\n\n{lien}"
        envoyer(_remplir(texte, lien, reglages), reply_markup=_clavier(reglages, lien))
        if len(_ACCUEILLIS) > 5000:
            _ACCUEILLIS.clear()
        _ACCUEILLIS[uid] = time.time()
    personnes.setdefault(_empreinte(token, uid), int(time.time()))


_BOT = {"token": ""}


def tour_telegram() -> float:
    """Un passage ; rend l'attente avant le suivant."""
    reglages = _lire(F_REGLAGES)
    token = str(reglages.get("token") or "")
    lien = lien_discord(reglages, _lire(F_DISCORD))
    if not token or not reglages.get("actif") or not lien:
        # Sans lien a donner on ne lit pas : Telegram garde les messages 24 h,
        # chacun aura sa reponse des que l'invitation existe.
        _dire("telegram", "" if not token else "en attente de l'activation et du lien Discord")
        return 10
    if token != _BOT["token"]:
        ETAT["username"] = str(_tg(token, "getMe").get("username") or "")
        _BOT["token"] = token
    t = _lire(F_TELEGRAM)
    if t.get("bot") != token.split(":")[0]:              # autre bot : ses numeros repartent de zero
        t = {"bot": token.split(":")[0], "offset": 0, "personnes": t.get("personnes") or {}}
    maj = _tg(token, "getUpdates", offset=int(t.get("offset") or 0), timeout=20,
              allowed_updates=["message", "callback_query"])
    _dire("telegram", "en ligne")
    for up in maj or []:
        try:
            traiter(token, reglages, up, lien, t.setdefault("personnes", {}))
        except TropVite as e:
            # On attend le delai demande, puis on reprend a CE message : la
            # personne aura sa reponse.
            _dire("telegram", f"⏳ {e}")
            return e.attente + 1
        except Exception as e:                           # noqa: BLE001
            # quelqu'un qui a bloque le bot ne doit pas arreter les autres
            print(f"[recrutement-tg] message {up.get('update_id')} : {type(e).__name__}: {e}", flush=True)
        t["offset"] = int(up["update_id"]) + 1
        _ecrire(F_TELEGRAM, t)
    return 0


# ─── les deux fils ───────────────────────────────────────────────────────────

def _boucle_discord() -> None:
    _STOP.wait(30)                                       # laisser le site se lever
    while not _STOP.is_set():
        try:
            tour_discord()
        except Exception as e:                           # noqa: BLE001
            _dire("discord", f"⚠️ {e}")
        _STOP.wait(PERIODE_S)


def _boucle_telegram() -> None:
    while not _STOP.is_set():
        try:
            attente = tour_telegram()
        except TropVite as e:
            _dire("telegram", f"⏳ {e}")
            attente = e.attente + 1
        except Exception as e:                           # noqa: BLE001
            _dire("telegram", f"⚠️ {e}")
            _BOT["token"] = ""
            attente = 15
        _STOP.wait(attente)


def start() -> None:
    # Le VPS seul : deux machines sur le meme token se volent les messages.
    if os.environ.get("VA_MACHINE_PROD") != "1" or any(f.is_alive() for f in _FILS):
        return
    _STOP.clear()
    _FILS[:] = [threading.Thread(target=_boucle_discord, daemon=True, name="recrutement-tg-discord"),
                threading.Thread(target=_boucle_telegram, daemon=True, name="recrutement-tg-bot")]
    for f in _FILS:
        f.start()


# ─── la page ─────────────────────────────────────────────────────────────────

def _token_deja_pris(token: str) -> bool:
    """Un autre bot Telegram du site l'ecoute deja : ils se voleraient les messages."""
    for f in ("tg_perso.json", "tg_moi.json", "tg_router.json", "veille_telegram.json"):
        d = _lire(DATA_DIR / f)
        if token in (d.get("token"), d.get("bot_token"), d.get("router_token")):
            return True
    try:
        import veille_telegram
        return token == (veille_telegram.load_config() or {}).get("bot_token")
    except Exception:                                    # noqa: BLE001
        return False


def enregistrer(form) -> str:
    token = str(form.get("token") or "").strip()
    if token:
        if not re.fullmatch(r"\d{5,}:[\w-]{30,}", token):
            return "❌ Ce token n'a pas la forme de ceux de @BotFather : rien n'est enregistré."
        if _token_deja_pris(token):
            return "❌ Ce bot sert déjà ailleurs sur le site : crées-en un autre sur @BotFather."
        try:
            _tg(token, "getMe")
        except RuntimeError as e:
            return f"❌ Telegram refuse ce token ({e}) : rien n'est enregistré."
    resp = str(form.get("responsable") or "").strip().lstrip("@").lower()
    if resp and not re.fullmatch(r"[a-z0-9._]{2,32}", resp):
        return "❌ Responsable : écris son pseudo Discord exact (ex. boya02_0). Rien n'est enregistré."
    lien, note = str(form.get("lien") or "").strip(), ""
    if lien:
        try:
            lien, note = verifier_lien(lien)
        except RuntimeError as e:
            return f"❌ Lien Discord : {e}. Rien n'est enregistré."
    fiches = []
    for n in range(MAX_INFOS):
        titre = " ".join(str(form.get(f"titre{n}") or "").split())[:60]
        texte = str(form.get(f"texte{n}") or "").replace("\r\n", "\n").strip()[:3500]
        if bool(titre) != bool(texte):
            return f"❌ Information {n + 1} : il faut un titre ET une réponse. Rien n'est enregistré."
        if titre in [f["titre"] for f in fiches]:
            return f"❌ Deux informations s'appellent « {titre} ». Rien n'est enregistré."
        if titre:
            fiches.append({"titre": titre, "texte": texte})
    with _VERROU_REGLAGES:
        r = _lire(F_REGLAGES)
        r["infos"], r["lien"], r["responsable"] = fiches, lien, resp
        if token:
            r["token"] = token
        r["accueil"] = str(form.get("accueil") or "").replace("\r\n", "\n").strip()[:3000]
        _ecrire(F_REGLAGES, r)
    return "✅ Enregistré." + note


def activer(oui: bool) -> str:
    with _VERROU_REGLAGES:
        r = _lire(F_REGLAGES)
        r["actif"] = bool(oui)
        _ecrire(F_REGLAGES, r)
    return ("✅ Activé : le salon et le lien se créent dans la minute." if oui
            else "⏸️ En pause : plus de réponse Telegram ni d'annonce. Rien n'est supprimé sur Discord.")


def page_html(message: str = "", diag: Optional[Dict[str, Any]] = None, erreur: str = "") -> str:
    e = html.escape
    r, d, t = _lire(F_REGLAGES), _lire(F_DISCORD), _lire(F_TELEGRAM)
    actif = bool(r.get("actif"))
    bot = ETAT.get("username")
    lien_bot = f"https://t.me/{bot}?start=recrutement" if bot else ""
    lignes = []
    if erreur:
        lignes.append("⚠️ " + e(erreur))
    if diag:
        if diag["manques"]:
            lignes.append("❌ Siri n'a pas sur YouLab AGENCY : <b>" + e(", ".join(diag["manques"])) + "</b>")
        if diag["introuvables"]:
            lignes.append("❌ Introuvable(s) sur le serveur : <b>" + e(", ".join(diag["introuvables"])) + "</b>")
        if diag["muets"]:
            lignes.append("⚠️ Ces rôles seraient écrits sans être notifiés : <b>" + e(", ".join(diag["muets"]))
                          + "</b>. Donne à Siri « Mentionner @everyone, @here et tous les rôles ».")
        if diag["ouverts"]:
            lignes.append(("⏳ Encore visibles des candidats" if actif else "🔒 Seront masqués aux candidats")
                          + f" ({len(diag['ouverts'])}) : " + e(", ".join(diag["ouverts"])))
        else:
            lignes.append("🔒 Aucun autre salon n'est visible des candidats.")
        if not (diag["manques"] or diag["introuvables"] or diag["muets"]):
            lignes.append("✅ Droits de Siri et personnes à prévenir : tout est bon.")
    fiches = infos(r)
    champs = ""
    for n in range(MAX_INFOS):
        f = fiches[n] if n < len(fiches) else {"titre": "", "texte": ""}
        champs += (f'<details{" open" if f["titre"] else ""}><summary>{e(f["titre"]) or f"Information {n + 1} (vide)"}</summary>'
                   f'<label for="titre{n}">Texte du bouton</label><input id="titre{n}" name="titre{n}" maxlength="60" '
                   f'placeholder="💰 Combien ça paie ?" value="{e(f["titre"])}">'
                   f'<label for="texte{n}">Réponse du bot</label><textarea id="texte{n}" name="texte{n}" '
                   f'maxlength="3500">{e(f["texte"])}</textarea></details>')
    invit = lien_discord(r, d)
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Recrutement Telegram</title><style>
:root{{--bg:#0f1115;--card:#181b22;--txt:#e8e8ea;--mut:#9aa0aa;--bord:#2a2f3a;--acc:#2563eb}}
@media (prefers-color-scheme:light){{:root{{--bg:#f5f6f8;--card:#fff;--txt:#16181d;--mut:#5f6570;--bord:#dfe2e8}}}}
body{{margin:0;background:var(--bg);color:var(--txt);font:15px/1.5 system-ui,sans-serif}}
main{{max-width:760px;margin:0 auto;padding:20px 16px 60px}} h1{{font-size:22px}} h2{{font-size:17px;margin:0 0 10px}}
.card{{background:var(--card);border:1px solid var(--bord);border-radius:12px;padding:16px;margin:14px 0}}
.mut{{color:var(--mut);font-size:13px}} label{{display:block;margin:12px 0 4px;font-weight:600}}
input,textarea{{width:100%;box-sizing:border-box;background:var(--bg);color:var(--txt);border:1px solid var(--bord);border-radius:8px;padding:8px;font:inherit}}
textarea{{min-height:140px}} details{{border-top:1px solid var(--bord);padding:8px 0}} summary{{cursor:pointer}} li{{margin:6px 0}} p{{margin:6px 0;overflow-wrap:anywhere}}
button{{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:10px 18px;font:inherit;font-weight:600;cursor:pointer;margin-top:12px}}
</style></head><body><main><h1>📩 Recrutement Telegram → Discord</h1>
{f'<p class="card" role="status">{e(message)}</p>' if message else ''}
<div class="card"><h2>État : {'🟢 activé' if actif else '⏸️ pas activé'}</h2>
<p>Telegram : {e(ETAT.get('telegram') or ('token enregistré' if r.get('token') else 'aucun token'))}</p>
<p>Discord : {e(ETAT.get('discord') or '—')}</p>
<p>Lien à mettre dans tes annonces : {f'<code>{e(lien_bot)}</code>' if lien_bot else '<span class="mut">apparaît une fois le bot en ligne</span>'}</p>
<p>Lien Discord donné par le bot : {f'<code>{e(invit)}</code>' if invit else '—'}</p>
<p class="mut">{len(t.get('personnes') or {})} personne(s) passée(s) par le bot · {int(d.get('arrivees') or 0)} arrivée(s) annoncée(s) sur Discord</p></div>
<div class="card"><h2>Vérification du serveur</h2>{''.join(f'<p>{x}</p>' for x in lignes)}</div>
<form class="card" method="post" action="/recrutement-tg/save"><h2>Le bot Telegram</h2>
<label for="token">Token (@BotFather → /newbot)</label>
<input id="token" name="token" type="password" autocomplete="off" placeholder="{'enregistré : laisser vide pour le garder' if r.get('token') else '123456:ABC…'}">
<label for="lien">Ton lien du salon Discord de recrutement</label>
<input id="lien" name="lien" type="text" autocomplete="off" placeholder="https://discord.gg/…" value="{e(r.get('lien') or '')}">
<p class="mut">Vide : le bot donne le lien créé à l'activation, qui limite l'arrivant au salon de recrutement dès son entrée. Avec ton propre lien, il peut voir les autres salons ouverts pendant une quinzaine de secondes.</p>
<label for="responsable">Responsable à contacter (son pseudo Discord)</label>
<input id="responsable" name="responsable" type="text" autocomplete="off" value="{e(responsable(r))}">
<label for="accueil">Message d'accueil</label>
<textarea id="accueil" name="accueil" style="min-height:270px">{e(accueil(r))}</textarea>
<p class="mut"><code>{{lien}}</code> est remplacé par le lien Discord et <code>{{responsable}}</code> par son pseudo, ici et dans les réponses.</p>
<h2 style="margin-top:22px">Les autres informations</h2>
<p class="mut">Chacune devient un bouton sous l'accueil. Vide les deux champs pour en retirer une.</p>
{champs}
<button>Enregistrer</button></form>
<div class="card"><h2>Publier sans faire limiter ton compte</h2>
<ul>{''.join(f'<li>{e(x)}</li>' for x in CONSEILS)}</ul></div>
<form class="card" method="post" action="/recrutement-tg/activer"><h2>{'Mettre en pause' if actif else 'Activer'}</h2>
<p class="mut">{"Le bot ne répond plus et les arrivées ne sont plus annoncées. Rien n'est supprimé sur Discord." if actif else
"Crée le rôle « Candidat » et le salon « recrutement » sur YouLab AGENCY, masque les autres salons aux candidats, puis lance le bot. Les membres déjà présents ne sont pas touchés."}</p>
<input type="hidden" name="actif" value="{'0' if actif else '1'}"><button>{'⏸️ Mettre en pause' if actif else '🚀 Activer'}</button></form>
</main></body></html>"""


def register(app, is_auth, is_admin) -> None:
    from urllib.parse import quote
    from flask import Response, redirect, request

    def _refus():
        return Response("Réservé à l'administration.", status=403, mimetype="text/plain")

    @app.route("/recrutement-tg", endpoint="recrutement_tg_page")
    def _page():
        if not (is_auth() and is_admin()):
            return redirect("/")
        diag, erreur = None, ""
        try:
            diag = diagnostic()
        except Exception as e:                           # noqa: BLE001
            erreur = str(e)
        return page_html(request.args.get("ok", ""), diag, erreur)

    @app.route("/recrutement-tg/save", methods=["POST"], endpoint="recrutement_tg_save")
    def _save():
        if not (is_auth() and is_admin()):
            return _refus()
        return redirect("/recrutement-tg?ok=" + quote(enregistrer(request.form)), code=303)

    @app.route("/recrutement-tg/activer", methods=["POST"], endpoint="recrutement_tg_activer")
    def _activer():
        if not (is_auth() and is_admin()):
            return _refus()
        return redirect("/recrutement-tg?ok=" + quote(activer(request.form.get("actif") == "1")), code=303)
