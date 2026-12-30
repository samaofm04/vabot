"""verif_discord.py — Verification anti-fraude a l'entree du serveur Discord
« YouLab - Entretien (Réglement) », via le bot Siri (ex-SEVEN).

LE PARCOURS
  1. Un nouveau ne voit qu'un salon, #🔐┃vérification, avec le bouton
     « Se vérifier ». Le reste du serveur (salons ET liste des membres) est
     reserve au role ✅ Vérifié.
  2. Le clic arrive ici par HTTP (Interactions Endpoint de l'application :
     pas de processus bot a faire tourner). On repond, en message visible
     par lui seul, un lien PERSONNEL signe, valable 15 minutes, a usage
     unique : /verif/<jeton>. UN SEUL lien vit a la fois : un nouveau clic
     efface le message precedent et rend l'ancien lien caduc (sinon les
     messages s'empilaient dans #verification, et chaque vieux lien
     pouvait encore reposter une alerte).
  3. Discord ne donne JAMAIS l'IP d'un membre a un bot : c'est la page web
     qui la voit. Elle releve aussi une empreinte de l'appareil.
  4. Decision (decider) :
       - IP hors Bénin / Madagascar                              -> SUSPECT :
         role 🚩 Suspect, alerte « fraude » dans #🚩┃suspicions ; le
         membre, lui, lit « en attente » : un responsable peut l'accepter
         a la main (demande du proprietaire, 23/09/2026) ;
         (un VPN n'est pas interdit : il est signale, le pays de l'IP decide)
       - meme appareil qu'un autre compte                        -> EN ATTENTE,
         role ⏳ En attente, alerte avec boutons Accepter / Refuser
         pour un manager dans #⏳┃en-attente ;
       - fuseau horaire du telephone incoherent (Europe/Paris
         derriere une IP beninoise : VPN non detecte)            -> EN ATTENTE ;
       - deja bloque, en attente ou refuse une fois               -> EN ATTENTE
         (sinon il suffirait de recommencer jusqu'a passer) ;
       - sinon                                                   -> OK, role
         ✅ Vérifié pose, bienvenue dans #bienvenue (il est mentionne), et
         une ligne dans #✅┃entrées (avec l'IP) pour le staff.

PLUSIEURS SERVEURS
  Entretien (le premier) et YouLab THREADS passent par le meme bouton, la
  meme page et les memes fiches ; chacun a ses roles et ses salons
  (serveur()). Sur THREADS, « auto » est faux : meme parfaite, une entree
  attend un manager (demande du proprietaire, 23/09/2026). La meme
  personne verifiee sur les deux n'est pas un double compte ; refusee ou
  bannie sur l'un, elle est signalee sur l'autre.

POURQUOI L'IP SEULE NE FAIT PAS UN DOUBLE COMPTE
  Au Bénin et a Madagascar, beaucoup de gens sortent sur Internet par la
  meme IP (reseau mobile, cybercafe). Bloquer sur l'IP refuserait de vrais
  VA. Le double compte se juge sur l'APPAREIL : l'identifiant garde dans
  le navigateur, ou l'empreinte technique ET la meme IP ensemble.
  L'empreinte seule ne suffit pas : deux Tecno du meme modele, meme
  version de Chrome, donnent la meme ; elle est seulement signalee, comme
  l'IP partagee.

DONNEES
  data/verif_membres.json : une fiche par membre (IP, pays, FAI, VPN,
  fuseau, empreinte). Purgee au-dela de 90 jours. La page previent le
  membre avant de relever quoi que ce soit.

DEUX BOTS (24/09/2026)
  Siri (ex-SEVEN) sert Twitter et Entretien. YouLab THREADS aura son propre
  bot : un bot absent d'un serveur ne peut rien y ecrire, donc un defaut de
  code ne pourra plus poster chez Threads ce qui etait pour Twitter. Tant que
  ce second bot n'est pas pret (application + cle publique + jeton), Siri
  continue de servir Threads, comme avant. Voir « Les bots » plus bas : tout
  appel passe par api(), qui choisit le bot du serveur vise.

Aucun secret dans ce fichier : les identifiants Discord et la cle PUBLIQUE
de l'application ne sont pas des secrets. Le jeton de Siri est lu dans
SEVEN_BOT_TOKEN ou data/seven_bot_token, celui du bot Threads dans
THREADS_BOT_TOKEN ou data/threads_bot_token ; la cle de signature des liens
est creee au premier usage dans data/verif_secret.
"""
from __future__ import annotations

import base64
import contextlib
import contextvars
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

import domaines
import safe_json

# ─── Configuration (identifiants Discord, pas des secrets) ────────────────
APP_ID = "1552153790701117480"
CLE_PUBLIQUE_APP = "77740f51e42a72067e175348c5e58e1ef4fad20a9f2b4074884cb38b46076d77"  # verify_key (publique)
GUILD_ID = "1552152470464110703"
ROLE_VERIFIE = "1552167021037490306"      # ✅ Vérifié
ROLE_MANAGER = "1552167022324879422"      # 🛡️ Manager
ROLE_ATTENTE = "1552170116685504515"      # ⏳ En attente
ROLE_SUSPECT = "1552170118140919889"      # 🚩 Suspect
SALON_ALERTES = "1552167029253869610"     # ✅┃entrées : chaque entree reussie, avec son IP
SALON_ATTENTE = "1552170120632205314"     # ⏳┃en-attente : a valider par un manager
SALON_SUSPICIONS = "1552170122288963648"  # 🚩┃suspicions : alertes fraude
SALON_BIENVENUE = "1552152471281860611"
SALONS_ETAPES = {"info": "1552159098600955924", "explication": "1552159099796328478",
                 "commencement": "1552159101763461193", "instagram": "1552159912849580136",
                 "threads": "1552159910454624296", "twitter": "1552159110244470825"}
SITE = "https://youl4b.com"

# Serveurs geres en plus d'Entretien. « auto » faux : chaque entree attend
# un manager, meme depuis le Benin ou Madagascar.
# Le serveur 1445108485090971710 s'est appele « YouLab THREADS » un temps, puis
# est redevenu « YouLab TWITTER ». Le vrai serveur Threads est arrive le
# 24/09/2026 : chacun son nom, sinon on finit par verifier les gens sur le
# mauvais serveur.
TWITTER_ID = "1445108485090971710"
THREADS_ID = "1498948161039896586"
# Le serveur FR des VA Instagram (03/10/2026). Ses VA sont geres par les bots
# discord.py (main.py) ; la verification y passe par Luigi (ex-Siri,
# application de Siri), admin du serveur. « porte » : l'arrivee ne cree plus
# le ticket, c'est ✅ Verifie qui le cree (cogs/welcome.py). « quetes » faux :
# pas de quete du jour ici.
VA_IG_ID = "1505418484052394004"
# Agency VA INSTAGRAM (22/10/2026) : monté « comme Twitter », servi par Wario
# seul (voir bots()).
AGENCY_IG_ID = "1488331963575177247"
SERVEURS_EXTRA: Dict[str, Dict[str, Any]] = {
    TWITTER_ID: {
        "nom": "YouLab TWITTER", "auto": False,
        "role_verifie": "1552192933690744883", "role_manager": "1552192935100026881",
        "role_attente": "1552192936597520466", "role_suspect": "1552192939051188316",
        "salon_entrees": "1552192947766960158", "salon_attente": "1552192949851525131",
        "salon_suspicions": "1552192951600545843", "salon_bienvenue": "1552192944944058408",
        "etapes": {},
        # ce que la bienvenue montre, dans l'ordre (salons de base du 23/09/2026)
        "parcours": [("📋 Lis les règles", "1552353723768901692"),
                     ("💰 Comment tu es payé", "1552353733357215754"),
                     ("📚 Les formations", "1552353730387644426"),
                     ("❓ Tes questions", "1552353726910431253")],
    },
    # Copie de Twitter du 24/09/2026 : memes roles, memes salons, memes regles
    # (aucune entree ne passe seule). Identifiants releves dans la table de
    # copie data/threads_copie.json.
    THREADS_ID: {
        "nom": "YouLab THREADS", "auto": False,
        "role_verifie": "1552664944456245329", "role_manager": "1552664941050331140",
        "role_attente": "1552664956095303680", "role_suspect": "1552664959173787769",
        "salon_entrees": "1552665151885549652", "salon_attente": "1552665155656228934",
        "salon_suspicions": "1552665158659346583", "salon_bienvenue": "1552664986055090247",
        "etapes": {},
        "parcours": [("📋 Lis les règles", "1552665136383402175"),
                     ("💰 Comment tu es payé", "1552664989167517758"),
                     ("📚 Les formations", "1552665145434706040"),
                     ("❓ Tes questions", "1552665139424141333")],
    },
    # Proprietaire, 03/10/2026 : Benin et Madagascar comme ailleurs, un
    # resultat propre passe seul, les 164 membres deja la verifies d'office,
    # le ticket cree des la verification.
    VA_IG_ID: {
        "nom": "Va IG", "auto": True,
        "role_verifie": "1555740262767001710", "role_manager": "1505821464375328798",
        "role_attente": "1555740268085379243", "role_suspect": "1555740273240449081",
        "salon_entrees": "1555740303309144064", "salon_attente": "1555740310817079317",
        "salon_suspicions": "1555740328269717555", "salon_bienvenue": "",
        "salon_verification": "1555740464668483654",
        "etapes": {}, "parcours": [],
        # Proprietaire, 03/10/2026 : « laisse pour le moment tout le monde en
        # verifie ». Porte FERMEE = l'arrivee cree le ticket comme avant et pose
        # ✅ Verifie d'office (cogs/welcome.py). Rouverte le 23/10/2026
        # (« ouvre aussi la porte de va ig ») : l'arrivant se vérifie dans
        # 🔐・vérification, montré à @everyone (caché à ✅ Vérifié), attend en
        # ⏳ dans 👋・salle-d-attente, et son ticket vient avec ✅ Vérifié.
        "porte": True, "quetes": False,
    },
    # Agency VA INSTAGRAM (22-23/10/2026), « comme Twitter », servi par Wario.
    # Vérification branchée le 23/10/2026 (propriétaire : « oui branche la
    # vérification ») sur les salons copiés de Twitter : le panneau « Se
    # vérifier » de 🔐・vérification (posé par Wario, agency_accueil), décision
    # des managers dans ✅┃entrées, bienvenue dans ✅・membres-vérifiés, puis le
    # ticket (tickets_discord). Le serveur était déjà fermé aux nouveaux (seul
    # l'accueil leur est ouvert) : aucun droit de salon n'est touché. Pas de
    # quête du jour.
    AGENCY_IG_ID: {
        "nom": "Agency VA INSTAGRAM", "auto": False,
        "role_verifie": "1562953421508837426", "role_manager": "1531694421379383356",
        "role_attente": "1531695510547861744", "role_suspect": "1562953425371537468",
        "salon_entrees": "1562974587585699960",       # ✅┃entrées (staff)
        "salon_attente": "1562974593944264754",       # ⏳┃en-attente (staff)
        "salon_suspicions": "1562974600520925294",    # 🚩┃suspicions (staff)
        "salon_bienvenue": "1562974542953975978",     # ✅・membres-vérifiés
        "salon_verification": "1562974555423776848",  # 🔐・vérification
        "etapes": {},
        "parcours": [("📋 Lis les infos", "1531696186522734746"),        # ℹ️・informations
                     ("💰 Comment tu es payé", "1531696033116065963"),   # 💳・paiements
                     ("📚 Les formations", "1531698896454287390"),       # 🎓・formation
                     ("❓ Tes questions", "1531703501296504962")],       # 💬・général
        "quetes": False,
    },
}
# POLE TWITTER FR (25/11/2026) : copie de TRUST TWITTER pour le marché FR,
# mêmes règles (aucune entrée ne passe seule). Ses ids sont ceux de Twitter
# traduits (pole_twitter_fr) ; le panneau de vérification est posé par le
# code (salon_verification), celui de Twitter l'avait été à la main. Les
# salons du parcours de Twitter n'existent plus : ceux d'ici.
import pole_twitter_fr as _ptf
POLE_TWITTER_FR_ID = _ptf.POLE_ID
SERVEURS_EXTRA[POLE_TWITTER_FR_ID] = dict(
    _ptf.traduire(SERVEURS_EXTRA[TWITTER_ID]), nom="POLE TWITTER FR",
    salon_verification=_ptf.traduire("1552192942385537034"),   # 🔐・vérification
    parcours=[("📢 Les annonces", "1575135244372279356"),       # 📣・annonces
              ("💰 Comment tu es payé", "1575135327478358228"),  # 💳・paiements
              ("📚 Les formations", "1575135265939390534"),      # 🎓・formation
              ("❓ Tes questions", "1575135212545904730")])      # 💬・discussions
# Va IG : 🛡️ Manager (17/10/2026). Le role ci-dessus est BOSS, qui passe de
# toute facon (administrateur) : un vrai manager de Va IG etait refuse. Pose
# ici et pas dans le dictionnaire : un patch du serveur s'appuie sur sa ligne.
SERVEURS_EXTRA[VA_IG_ID]["role_manager"] = "1555968604032213102"

PAYS_AUTORISES = {"BJ": "Bénin", "MG": "Madagascar"}
# Fuseaux attendus pour ces deux pays. Un telephone beninois peut annoncer
# Africa/Lagos (meme heure, reglage Android courant).
FUSEAUX_ATTENDUS = {
    "BJ": {"Africa/Porto-Novo", "Africa/Lagos", "Africa/Cotonou"},
    "MG": {"Indian/Antananarivo", "Africa/Nairobi", "Africa/Addis_Ababa"},
}
DUREE_LIEN_S = 15 * 60
DELAI_MIN_PAGE_S = 3          # un humain met plus de 3 s a cliquer ; un script non
ESSAIS_MAX_24H = 3            # au-dela, chaque essai rate reposterait une alerte
CONSERVATION_S = 90 * 86400

API = "https://discord.com/api/v10"
DATA_DIR = Path(__file__).resolve().parent / "data"
FICHES = DATA_DIR / "verif_membres.json"
SECRET_FILE = DATA_DIR / "verif_secret"
LIENS = DATA_DIR / "verif_liens.json"   # le lien actif de chaque membre (et de quoi effacer son message)
_VERROU = threading.Lock()
_EN_COURS: set = set()        # jetons en cours de verification (la geolocalisation prend du temps)
_UIDS_EN_COURS: set = set()   # un membre = une verification a la fois, quel que soit le nombre de liens
_DECISIONS_EN_COURS: set = set()  # un membre = une decision de manager a la fois


def _en_fond(f):
    """Travail apres la reponse a Discord (3 s maximum pour repondre).
    Remplacee par un appel direct dans les tests.

    Le fil emporte une COPIE du contexte : un fil neuf part d'un contexte
    vide, et le travail differe d'un clic sur Threads perdait son serveur
    courant (sur_serveur) — il serait parti avec le bot par defaut."""
    ctx = contextvars.copy_context()
    threading.Thread(target=ctx.run, args=(f,), daemon=True).start()


_EN_FOND = _en_fond

# Plages IP de Cloudflare (publiees sur cloudflare.com/ips). Sert a savoir si
# l'en-tete CF-Connecting-IP vient VRAIMENT de Cloudflare : un visiteur qui
# attaque le serveur en direct peut ecrire cet en-tete lui-meme.
_CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
    "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
    "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32",
    "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32")]


def serveur(gid: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """La configuration d'un serveur gere, ou None. Celle d'Entretien est
    relue dans les constantes a chaque appel : verif_config.json peut les
    avoir changees."""
    gid = str(gid or GUILD_ID)
    if gid == GUILD_ID:
        return {"id": GUILD_ID, "nom": "YouLab - Entretien", "auto": True,
                "role_verifie": ROLE_VERIFIE, "role_manager": ROLE_MANAGER,
                "role_attente": ROLE_ATTENTE, "role_suspect": ROLE_SUSPECT,
                "salon_entrees": SALON_ALERTES, "salon_attente": SALON_ATTENTE,
                "salon_suspicions": SALON_SUSPICIONS, "salon_bienvenue": SALON_BIENVENUE,
                "etapes": SALONS_ETAPES}
    c = SERVEURS_EXTRA.get(gid)
    return dict(c, id=gid) if c else None


def _cle(gid: Optional[str], uid: str) -> str:
    """Cle d'une fiche ou d'un lien. Entretien garde la cle historique (l'uid
    seul) : ses fiches deja ecrites restent lues."""
    gid = str(gid or GUILD_ID)
    return uid if gid == GUILD_ID else f"{gid}:{uid}"


def _charger_config():
    """Les identifiants poses par la mise en place (data/verif_config.json)
    completent ceux du code : on peut relancer la mise en place sans
    redeployer."""
    global CLE_PUBLIQUE_APP, ROLE_VERIFIE, ROLE_MANAGER, SALON_ALERTES, SALON_ATTENTE, SALON_SUSPICIONS
    try:
        c = safe_json.load(DATA_DIR / "verif_config.json", default={}) or {}
    except Exception:
        c = {}
    CLE_PUBLIQUE_APP = c.get("cle_publique") or CLE_PUBLIQUE_APP
    ROLE_VERIFIE = c.get("role_verifie") or ROLE_VERIFIE
    ROLE_MANAGER = c.get("role_manager") or ROLE_MANAGER
    SALON_ALERTES = c.get("salon_alertes") or SALON_ALERTES
    SALON_ATTENTE = c.get("salon_attente") or SALON_ATTENTE
    SALON_SUSPICIONS = c.get("salon_suspicions") or SALON_SUSPICIONS


# ─── Les bots : Siri, et celui de YouLab THREADS ──────────────────────────
# Le second bot n'existe pas encore. Quand son application sera creee, il
# suffira de renseigner ces deux valeurs (ici, ou « threads_app_id » et
# « threads_cle_publique » dans data/bots_config.json, qui l'emporte) et de
# deposer son jeton dans data/threads_bot_token (ou THREADS_BOT_TOKEN). Rien
# d'autre : tant qu'il manque l'une des trois, Siri garde Threads.
THREADS_APP_ID = ""
THREADS_CLE_PUBLIQUE = ""
BOTS_CONFIG = "bots_config.json"          # dans DATA_DIR
# Wario (ex-Bixby) : le bot d'Agency VA INSTAGRAM, et lui seul y agit (22/10/2026).
# Il poste aussi les résultats Infloww sur le serveur Spam (infloww_liens, par
# REST, sans bouton) : ce registre ne change rien à ces envois. Surchargeable
# par « agency_ig_app_id » / « agency_ig_cle_publique » de data/bots_config.json.
WARIO_APP_ID = "1552785601051365516"
WARIO_CLE_PUBLIQUE = "17e9e77fcfbafa571926f506d410fedf75d36b9d534bc54c3f560c7f8ed2d2fc"

# Le serveur pour lequel on travaille : pose par la route des interactions,
# la page /verif et les demons (sur_serveur). Une ContextVar et pas une
# globale : le site sert plusieurs requetes a la fois, sur plusieurs fils.
_SERVEUR_COURANT: contextvars.ContextVar = contextvars.ContextVar("serveur_discord_courant", default=None)
_SALON_SERVEUR: Dict[str, str] = {}       # salon -> serveur, appris au fil des reponses
_SALON_INCONNU: Dict[str, float] = {}     # salon qu'aucun bot n'a trouve -> quand
_SALON_INCONNU_S = 600                    # on ne resonde pas a chaque appel
_ANNONCES: Dict[str, str] = {}            # sujet -> dernier etat imprime
_RE_GUILDE = re.compile(r"^/(?:applications/\d+/)?guilds/(\d+)(?:[/?]|$)")
_RE_APPLI = re.compile(r"^/(?:webhooks|applications)/(\d+)(?:[/?]|$)")
_RE_SALON = re.compile(r"^/channels/(\d+)(?:[/?]|$)")
_RE_REPONSE = re.compile(r"^/webhooks/(\d+)/[^/?]+")     # /webhooks/<app>/<jeton d'interaction>…


def _annoncer(sujet: str, etat: str, texte: str) -> None:
    """Imprime une fois par changement d'etat : a chaque appel, le journal
    serait noye ; jamais, et personne ne saurait quel bot sert Threads."""
    if _ANNONCES.get(sujet) != etat:
        _ANNONCES[sujet] = etat
        print(texte, flush=True)


def _lire_jeton(variable_env: str, fichier: Path) -> str:
    t = (os.environ.get(variable_env) or "").strip()
    if t:
        return t
    try:
        return Path(fichier).read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def jeton_de(bot: Dict[str, Any]) -> str:
    return _lire_jeton(bot["variable_env"], bot["fichier_jeton"])


def _config_bots() -> Dict[str, Any]:
    chemin = DATA_DIR / BOTS_CONFIG
    try:
        c = safe_json.load(chemin, default={}) or {}
    except Exception as e:
        _annoncer("config", f"illisible:{type(e).__name__}",
                  f"[discord] data/{BOTS_CONFIG} illisible ({type(e).__name__}) : second bot ignore")
        return {}
    if not isinstance(c, dict):
        _annoncer("config", "pas-un-objet", f"[discord] data/{BOTS_CONFIG} n'est pas un objet JSON : ignore")
        return {}
    return c


def _manque(b: Dict[str, Any]) -> List[str]:
    """Ce qui empeche un bot de servir. Une valeur mal copiee compte comme
    absente : une cle tronquee aurait fait refuser chaque clic sans dire
    pourquoi."""
    m = []
    if not b["app_id"]:
        m.append("app_id")
    elif not re.fullmatch(r"\d{15,21}", b["app_id"]):
        m.append("app_id invalide")
    if not b["cle_publique"]:
        m.append("cle publique")
    elif not re.fullmatch(r"[0-9a-f]{64}", b["cle_publique"]):
        m.append("cle publique invalide")
    if not jeton_de(b):
        m.append("jeton")
    return m


def bots() -> List[Dict[str, Any]]:
    """Le registre des bots, Siri en premier (le bot par defaut).

    {id, nom, app_id, cle_publique, fichier_jeton, variable_env, serveurs,
    pret, manque}. Relu a chaque appel : la cle de Siri peut venir de
    verif_config.json, et le second bot devient pret quand on depose son
    jeton — sans redemarrer."""
    c = _config_bots()
    siri = {"id": "siri", "nom": "Siri", "app_id": str(APP_ID or "").strip(),
            "cle_publique": str(CLE_PUBLIQUE_APP or "").strip().lower(),
            "fichier_jeton": DATA_DIR / "seven_bot_token", "variable_env": "SEVEN_BOT_TOKEN",
            "serveurs": {TWITTER_ID, GUILD_ID, VA_IG_ID, POLE_TWITTER_FR_ID}}
    second = {"id": "threads", "nom": "Threads",
              "app_id": str(c.get("threads_app_id") or THREADS_APP_ID or "").strip(),
              "cle_publique": str(c.get("threads_cle_publique") or THREADS_CLE_PUBLIQUE or "").strip().lower(),
              "fichier_jeton": DATA_DIR / "threads_bot_token", "variable_env": "THREADS_BOT_TOKEN",
              "serveurs": {THREADS_ID}}
    wario = {"id": "agency_ig", "nom": "Wario",
             "app_id": str(c.get("agency_ig_app_id") or WARIO_APP_ID or "").strip(),
             "cle_publique": str(c.get("agency_ig_cle_publique") or WARIO_CLE_PUBLIQUE or "").strip().lower(),
             # le fichier d'infloww_liens : un seul jeton pour ses deux usages
             "fichier_jeton": DATA_DIR / "bixby_bot_token", "variable_env": "BIXBY_BOT_TOKEN",
             "serveurs": {AGENCY_IG_ID}}
    tous = (siri, second, wario)
    for b in tous:
        b["manque"] = _manque(b)
    # Les deux garde-fous qui comptent : la meme application ou le meme jeton
    # des deux cotes, et « deux bots » n'en ferait qu'un — sans le dire.
    for b in (second, wario):
        if b["app_id"] and b["app_id"] == siri["app_id"]:
            b["manque"].append("app_id identique a celui de Siri")
        jeton_b = jeton_de(b)
        if jeton_b and jeton_b == jeton_de(siri):
            b["manque"].append("jeton identique a celui de Siri")
    for b in tous:
        b["pret"] = not b["manque"]
    # Pas de repli sur Siri pour Agency : il n'est pas sur ce serveur. Wario
    # pas pret, ses appels rendent « jeton absent » et c'est dit une fois.
    _annoncer("agency_ig", "pret" if wario["pret"] else "manque:" + ",".join(wario["manque"]),
              "[discord] Agency VA INSTAGRAM servi par Wario" if wario["pret"] else
              "[discord] Wario pas pret (manque : " + ", ".join(wario["manque"])
              + ") : rien n'agit sur Agency VA INSTAGRAM")
    if second["pret"]:
        _annoncer("threads", "separe", f"[discord] YouLab THREADS servi par son propre bot "
                                       f"(application {second['app_id']}) : Siri n'y agit plus")
    else:
        # repli EXPLICITE : Threads reste a Siri, et le journal dit pourquoi
        siri["serveurs"].add(THREADS_ID)
        _annoncer("threads", "repli:" + ",".join(second["manque"]),
                  "[discord] second bot pas pret (manque : " + ", ".join(second["manque"])
                  + ") : YouLab THREADS reste servi par Siri")
    return [siri, second, wario]


def __getattr__(nom: str):
    # verif_discord.BOTS : le registre, toujours a jour (voir bots())
    if nom == "BOTS":
        return bots()
    raise AttributeError(nom)


def bot_du_serveur(gid: Optional[str] = None, _bots: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Le bot qui agit sur ce serveur. Un bot pret d'abord ; sinon celui qui
    le sert quand meme (api dira « jeton absent » plutot que d'en prendre un
    autre) ; un serveur inconnu revient a Siri."""
    bs = _bots or bots()
    g = str(gid or "")
    for b in bs:
        if g in b["serveurs"] and b["pret"]:
            return b
    for b in bs:
        if g in b["serveurs"]:
            return b
    return bs[0]


def bot_de_app(app_id: Any, _bots: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    a = str(app_id or "").strip()
    return next((b for b in (_bots or bots()) if a and b["app_id"] == a), None)


def app_de_reponse(p: Optional[Dict[str, Any]] = None, gid: Optional[str] = None) -> str:
    """L'application sous laquelle repondre a une interaction.

    Le jeton d'une interaction appartient a l'application qui a recu le clic
    (charge : application_id). Un APP_ID en dur repondait au nom de Siri a un
    clic recu par le bot Threads : Discord refuse, le message reste fige."""
    a = str((p or {}).get("application_id") or "").strip()
    if a.isdigit():
        return a
    g = gid or (p or {}).get("guild_id") or _SERVEUR_COURANT.get()
    return bot_du_serveur(g)["app_id"] or str(APP_ID)


def serveur_courant() -> Optional[str]:
    return _SERVEUR_COURANT.get()


@contextlib.contextmanager
def sur_serveur(gid: Optional[str]):
    """with sur_serveur(gid): … — tout appel Discord fait dedans (et dans le
    travail differe, voir _en_fond) part avec le bot de ce serveur. Sans
    serveur (PING, message prive), le contexte en place ne change pas."""
    if not gid:
        yield
        return
    jeton = _SERVEUR_COURANT.set(str(gid))
    try:
        yield
    finally:
        _SERVEUR_COURANT.reset(jeton)


def noter_interaction(p: Dict[str, Any]) -> None:
    """Le salon d'un clic et son serveur : un appel /channels/<id> qui suit
    saura quel bot prendre sans sonder Discord."""
    p = p or {}
    g = str(p.get("guild_id") or "")
    if not g.isdigit():
        return
    for cid in (p.get("channel_id"), (p.get("channel") or {}).get("id"),
                (p.get("message") or {}).get("channel_id")):
        if cid and str(cid).isdigit():
            _SALON_SERVEUR[str(cid)] = g


def serveur_du_salon(cid: str, _bots: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """Le serveur d'un salon : le cache, sinon on demande a chaque bot pret
    (le premier qui le voit donne son serveur). Un GET ne peut rien casser :
    le bot qui n'est pas sur ce serveur recoit juste un refus."""
    cid = str(cid)
    if cid in _SALON_SERVEUR:
        return _SALON_SERVEUR[cid]
    bs = _bots or bots()
    prets = [b for b in bs if b["pret"]]
    if not [b for b in prets if b is not bs[0]]:
        return None               # un seul bot en service : il sert tout, rien a demander
    if time.time() - _SALON_INCONNU.get(cid, 0) < _SALON_INCONNU_S:
        return None
    for b in prets:
        code, rep = _http(b, "GET", f"/channels/{cid}")
        if code == 200 and isinstance(rep, dict) and rep.get("guild_id"):
            _SALON_SERVEUR[cid] = str(rep["guild_id"])
            return _SALON_SERVEUR[cid]
    _SALON_INCONNU[cid] = time.time()
    print(f"[discord] salon {cid} introuvable par les bots "
          f"({', '.join(b['nom'] for b in prets)}) : Siri par defaut", flush=True)
    return None


def choisir_bot(chemin: str, gid: Optional[str] = None) -> Tuple[Dict[str, Any], str]:
    """(bot, pourquoi). Dans l'ordre : le serveur donne explicitement, le
    serveur courant, le serveur du chemin, l'application du chemin (jeton
    d'interaction), le serveur du salon, puis Siri.

    Le serveur courant passe AVANT le chemin : c'est le serveur du clic ou
    de la tache en cours, et seul son bot doit agir. Un appel vers un autre
    serveur part donc avec ce bot-la — qui, absent de l'autre serveur, se
    fait refuser. C'est la separation voulue."""
    bs = bots()
    if gid:
        return bot_du_serveur(gid, bs), "serveur donne"
    m = _RE_GUILDE.match(chemin)
    vise = m.group(1) if m else ""
    courant = _SERVEUR_COURANT.get()
    if courant:
        if vise and vise != courant:
            _annoncer(f"croise:{courant}:{vise}", "vu",
                      f"[discord] appel vers le serveur {vise} pendant un travail pour {courant} : "
                      f"bot de {courant} utilise ({chemin.split('?')[0][:80]})")
        return bot_du_serveur(courant, bs), "serveur courant"
    if vise:
        return bot_du_serveur(vise, bs), "chemin"
    m = _RE_APPLI.match(chemin)
    if m:
        b = bot_de_app(m.group(1), bs)
        if b and b["pret"]:
            return b, "application"
    m = _RE_SALON.match(chemin)
    if m:
        g = serveur_du_salon(m.group(1), bs)
        if g:
            return bot_du_serveur(g, bs), "salon"
    return bs[0], "defaut"


def _retenir_salons(methode: str, chemin: str, code: int, corps: Any) -> None:
    """Remplit le cache salon -> serveur avec ce que Discord vient de dire."""
    if code not in (200, 201):
        return
    base = chemin.split("?", 1)[0]
    m = re.fullmatch(r"/guilds/(\d+)/channels", base)
    if m:
        items = corps if isinstance(corps, list) else [corps]
        for c in items:
            if isinstance(c, dict) and c.get("id"):
                _SALON_SERVEUR[str(c["id"])] = m.group(1)
        return
    m = re.fullmatch(r"/channels/(\d+)", base)
    if m and methode == "GET" and isinstance(corps, dict) and corps.get("guild_id"):
        _SALON_SERVEUR[m.group(1)] = str(corps["guild_id"])


# ─── Discord REST ─────────────────────────────────────────────────────────
def _token(gid: Optional[str] = None) -> str:
    """Le jeton du bot de ce serveur (a defaut : du serveur courant, puis Siri)."""
    return jeton_de(bot_du_serveur(gid or _SERVEUR_COURANT.get()))


def configure(gid: Optional[str] = None) -> bool:
    _charger_config()
    bot = bot_du_serveur(gid or _SERVEUR_COURANT.get())
    return bool(_token(gid) and bot["cle_publique"] and ROLE_VERIFIE and SALON_ALERTES)


def _http(bot: Dict[str, Any], methode: str, chemin: str, _sans_jeton: bool = False, **kw) -> Tuple[int, Any]:
    tok = "" if _sans_jeton else jeton_de(bot)
    if not tok and not _sans_jeton:
        return 0, {"message": f"jeton du bot {bot['nom']} absent"}
    h = {"User-Agent": "DiscordBot (youl4b-verif, 1.0)"}
    if tok:
        h["Authorization"] = f"Bot {tok}"
    for _ in range(4):
        try:
            r = requests.request(methode, API + chemin, headers=h, timeout=20, **kw)
        except Exception as e:
            return 0, {"message": str(e)[:200]}
        if r.status_code == 429:
            try:
                time.sleep(min(10.0, float(r.json().get("retry_after", 1)) + 0.2))
            except Exception:
                time.sleep(1)
            continue
        try:
            corps = r.json() if r.text else {}
        except Exception:
            corps = {"message": r.text[:200]}
        if r.status_code == 401 and tok:
            # jeton revoque ou mal copie : sans cette ligne, chaque appel
            # echouait et rien ne disait lequel des deux bots etait en cause
            _annoncer(f"401:{bot['id']}", tok[-6:], f"[discord] jeton du bot {bot['nom']} REFUSE par Discord (401)")
        return r.status_code, corps
    return 429, {"message": "limite Discord"}


def api(methode: str, chemin: str, **kw) -> Tuple[int, Any]:
    """Appel REST avec le bot du serveur vise (voir choisir_bot). gid=… force
    le serveur ; il n'est pas transmis a Discord."""
    gid = kw.pop("gid", None)
    bot, _pourquoi = choisir_bot(chemin, gid)
    # Reponse a un clic recu par UNE AUTRE application que le bot en service
    # (un vieux message de Siri sur Threads, une fois le bot Threads en
    # place) : le jeton d'interaction dans l'adresse suffit a Discord. On
    # n'y joint aucun jeton de bot plutot que celui d'une autre application.
    m = _RE_REPONSE.match(chemin)
    croise = bool(m and m.group(1) != bot["app_id"])
    if croise:
        _annoncer(f"reponse:{m.group(1)}:{bot['id']}", "vu",
                  f"[discord] reponse a un clic recu par l'application {m.group(1)} pendant un travail "
                  f"du bot {bot['nom']} : envoyee sans jeton de bot")
    code, corps = _http(bot, methode, chemin, _sans_jeton=croise, **kw)
    _retenir_salons(methode, chemin, code, corps)
    return code, corps


# ─── Signature des interactions (Ed25519) ─────────────────────────────────
def cles_publiques() -> List[str]:
    """La cle de chaque bot qui en a une : les deux applications envoient
    leurs clics a la meme adresse."""
    return [b["cle_publique"] for b in bots() if b["cle_publique"]]


def signature_valide(corps: bytes, signature_hex: str, horodatage: str,
                     cle_publique_hex: Optional[str] = None) -> bool:
    """Discord signe chaque interaction : sans cette verification, n'importe
    qui pourrait appeler l'URL et se faire donner le role Vérifié. Sans cle
    donnee, toute cle d'un bot configure est acceptee — et seulement elles."""
    cles = [cle_publique_hex] if cle_publique_hex else cles_publiques()
    if not (cles and signature_hex and horodatage):
        return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        sig = bytes.fromhex(signature_hex)
    except Exception:
        return False
    for cle in cles:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(cle)).verify(sig, horodatage.encode() + corps)
            return True
        except Exception:
            continue
    return False


#: Les cles des clics, gardees en memoire (signature_du_clic).
_CLES_CLICS: Dict[str, Any] = {"cles": [], "ts": 0.0, "relit": False}
CLES_CLICS_S = 60             # au-dela : relues en fond, le clic n'attend pas
CLES_CLICS_MAX_S = 1800       # au-dela : relues avant de repondre (une cle retiree ne reste pas valable)


def _relire_cles_clics() -> List[str]:
    _charger_config()
    cles = cles_publiques()
    _CLES_CLICS.update(cles=cles, ts=time.time())
    return cles


def signature_du_clic(corps: bytes, signature_hex: str, horodatage: str) -> bool:
    """signature_valide() pour un clic de pointage, sans lire le disque. Les
    cles sont relues toutes les 5 min par pointage_discord.installer_si_possible :
    sans ca, le premier clic d'un shift, apres des heures sans clic, attendrait.

    30/12/2026 : chaque clic relisait la configuration et les jetons des bots
    (une dizaine d'acces disque) avant tout le reste. Site charge, la porte
    mettait 1,3 a 6,8 s a repondre quand l'accueil en mettait 0,4, et Discord
    coupe a 3 s : « L'application n'a pas répondu à temps ». Une signature que
    les cles gardees refusent est reessayee avec les cles relues : un bot
    qu'on vient d'ajouter marche tout de suite."""
    if not (signature_hex and horodatage):
        return False
    age = time.time() - _CLES_CLICS["ts"]
    if 0 <= age < CLES_CLICS_MAX_S and any(
            signature_valide(corps, signature_hex, horodatage, c) for c in _CLES_CLICS["cles"]):
        if age >= CLES_CLICS_S and not _CLES_CLICS["relit"]:
            _CLES_CLICS["relit"] = True

            def relecture():
                try:
                    _relire_cles_clics()
                finally:
                    _CLES_CLICS["relit"] = False
            _EN_FOND(relecture)
        return True
    return any(signature_valide(corps, signature_hex, horodatage, c) for c in _relire_cles_clics())


# ─── Liens personnels signes ──────────────────────────────────────────────
def _secret() -> bytes:
    try:
        s = SECRET_FILE.read_bytes()
        if len(s) >= 32:
            return s
    except Exception:
        pass
    s = secrets.token_bytes(48)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SECRET_FILE.with_suffix(".tmp")
    tmp.write_bytes(s)
    os.chmod(tmp, 0o600)
    os.replace(tmp, SECRET_FILE)
    return s


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def creer_jeton(user_id: str, maintenant: Optional[float] = None, gid: Optional[str] = None) -> str:
    t = int(maintenant if maintenant is not None else time.time())
    charge = f"{user_id}.{t + DUREE_LIEN_S}.{secrets.token_hex(8)}"
    if gid and str(gid) != GUILD_ID:
        charge += f".{gid}"                      # signe avec le reste : on ne change pas de serveur
    charge = charge.encode()
    sig = hmac.new(_secret(), charge, hashlib.sha256).digest()[:20]
    return _b64(charge) + "." + _b64(sig)


def lire_jeton(jeton: str, maintenant: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """{user_id, expire, nonce, guild_id} si le jeton est authentique, pas
    expire, et pour un serveur gere. Sans serveur : Entretien (liens d'avant)."""
    try:
        a, b = jeton.split(".", 1)
        charge, sig = _unb64(a), _unb64(b)
        attendu = hmac.new(_secret(), charge, hashlib.sha256).digest()[:20]
        if not hmac.compare_digest(sig, attendu):
            return None
        morceaux = charge.decode().split(".")
        if len(morceaux) not in (3, 4):
            return None
        uid, exp, nonce = morceaux[:3]
        gid = morceaux[3] if len(morceaux) == 4 else GUILD_ID
        if not uid.isdigit() or not serveur(gid):
            return None
        if int(exp) < int(maintenant if maintenant is not None else time.time()):
            return None
        return {"user_id": uid, "expire": int(exp), "nonce": nonce, "guild_id": gid}
    except Exception:
        return None


# ─── IP du visiteur ───────────────────────────────────────────────────────
def _est_cloudflare(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
        return any(a in n for n in _CLOUDFLARE)
    except Exception:
        return False


def ip_du_visiteur(entetes, adresse_directe: str) -> Tuple[str, bool]:
    """(ip, garantie).

    Le site est derriere Cloudflare : l'IP reelle est CF-Connecting-IP. Mais
    le port 80 du serveur repond aussi en direct, et la un visiteur peut
    ecrire CF-Connecting-IP lui-meme. On ne la dit GARANTIE que si nginx
    atteste (X-Real-IP, qu'il ecrase toujours) que la connexion venait
    d'une adresse Cloudflare. Sans cette attestation — nginx ne la pose pas
    encore sur « location / » — l'IP est utilisee mais signalee « non
    garantie » dans l'alerte."""
    cf = (entetes.get("CF-Connecting-IP") or "").strip()
    pair = (entetes.get("X-Real-IP") or "").strip()
    if cf:
        try:
            ipaddress.ip_address(cf)
        except Exception:
            cf = ""
    if cf and pair and _est_cloudflare(pair):
        return cf, True
    if cf:
        return cf, False
    return (adresse_directe or "").strip() or "?", False


# ─── Pays, VPN, FAI ───────────────────────────────────────────────────────
def _proxycheck(ip: str) -> Dict[str, Any]:
    try:
        r = requests.get(f"https://proxycheck.io/v2/{ip}", params={"vpn": 3, "asn": 1}, timeout=8)
        d = (r.json() or {}).get(ip) or {}
    except Exception:
        return {}
    if not d.get("isocode"):
        return {}
    return {"pays": d.get("isocode", "").upper(), "pays_nom": d.get("country", ""),
            "fai": d.get("provider") or d.get("organisation") or "", "org": d.get("organisation") or "",
            "asn": d.get("asn") or "", "ville": d.get("city") or "", "region": d.get("region") or "",
            "lat": d.get("latitude"), "lon": d.get("longitude"),
            "vpn": str(d.get("proxy", "no")).lower() == "yes" or str(d.get("vpn", "no")).lower() == "yes",
            "type": d.get("type", "")}


def _ipapi(ip: str) -> Dict[str, Any]:
    try:
        r = requests.get(f"http://ip-api.com/json/{ip}", timeout=8, params={
            "fields": "status,countryCode,country,regionName,city,lat,lon,isp,org,as,mobile,proxy,hosting"})
        d = r.json() or {}
    except Exception:
        return {}
    if d.get("status") != "success":
        return {}
    return {"pays": (d.get("countryCode") or "").upper(), "pays_nom": d.get("country", ""),
            "fai": d.get("isp", ""), "org": d.get("org", ""), "asn": (d.get("as") or "").split(" ")[0],
            "ville": d.get("city", ""), "region": d.get("regionName", ""), "lat": d.get("lat"), "lon": d.get("lon"),
            "mobile": bool(d.get("mobile")), "vpn": bool(d.get("proxy") or d.get("hosting")),
            "type": "hébergeur" if d.get("hosting") else ""}


def infos_ip(ip: str) -> Dict[str, Any]:
    """{ok, pays, pays_nom, fai, org, asn, ville, region, lat, lon, mobile,
    vpn, type, pays_autre, source, erreur}.

    Les deux services sont interroges EN MEME TEMPS et fusionnes :
    proxycheck.io fait foi pour le pays et le VPN (c'est son metier, 100
    requetes par jour sans compte), ip-api.com complete (reseau mobile ou
    fixe, numero d'AS) et prend le relais s'il est muet. S'ils ne donnent
    pas le meme pays, on le dit au staff au lieu de choisir en silence.
    Les deux en panne : ok=False, et la decision passe au manager."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        fa, fb = ex.submit(_proxycheck, ip), ex.submit(_ipapi, ip)
        a, b = fa.result(), fb.result()
    if not a and not b:
        return {"ok": False, "erreur": "pays de l'IP introuvable (services de géolocalisation muets)"}
    r = dict(b)
    r.update({k: v for k, v in a.items() if v not in (None, "")})
    r["vpn"] = bool(a.get("vpn") or b.get("vpn"))
    r["type"] = (a.get("type") if a.get("vpn") else "") or \
        (((b.get("type") or "proxy") + " selon ip-api.com") if b.get("vpn") else "")
    r["mobile"] = b.get("mobile")
    if a.get("pays") and b.get("pays") and a["pays"] != b["pays"]:
        r["pays_autre"] = f"{b.get('pays_nom') or b['pays']} selon ip-api.com"
    r["source"] = " + ".join(n for n, x in (("proxycheck.io", a), ("ip-api.com", b)) if x)
    r["ok"] = bool(r.get("pays"))
    return r


# ─── Fiches ───────────────────────────────────────────────────────────────
def _fiches() -> Dict[str, Any]:
    """Purgees a la LECTURE aussi : sinon une fiche de 91 jours comptait
    encore dans la detection des doubles comptes tant que personne n'ecrivait."""
    try:
        d = safe_json.load(FICHES, default={}) or {}
    except Exception:
        return {}
    if not isinstance(d, dict):
        return {}
    limite = time.time() - CONSERVATION_S
    return {k: v for k, v in d.items() if isinstance(v, dict) and float(v.get("ts") or 0) >= limite}


def _ecrire_fiches(d: Dict[str, Any]) -> bool:
    limite = time.time() - CONSERVATION_S
    d = {k: v for k, v in d.items() if float((v or {}).get("ts") or 0) >= limite}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ok = bool(safe_json.write_text(FICHES, json.dumps(d, ensure_ascii=False, indent=1)))
    if not ok:
        print("[verif] ECHEC d'ecriture de data/verif_membres.json", flush=True)
    return ok


def _liens() -> Dict[str, Any]:
    try:
        d = safe_json.load(LIENS, default={}) or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ecrire_liens(d: Dict[str, Any]) -> bool:
    limite = time.time() - 3600
    d = {k: v for k, v in d.items() if isinstance(v, dict) and float(v.get("ts") or 0) >= limite}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return bool(safe_json.write_text(LIENS, json.dumps(d, ensure_ascii=False)))


def _effacer_message(token: str, ts: float, app: str = "", gid: Optional[str] = None):
    """Efface le message ephemere d'un ancien clic. Discord le permet avec
    le jeton d'interaction, valable 15 minutes : au-dela, le lien est mort
    de toute facon et le message disparait au prochain rechargement.
    app : l'application qui a recu ce clic-la (gardee avec le jeton)."""
    if token and time.time() - float(ts or 0) < 14 * 60:
        chemin = f"/webhooks/{app or app_de_reponse(gid=gid)}/{token}/messages/@original"
        _EN_FOND(lambda: api("DELETE", chemin))


def _message_unique(uid: str, token: str, nonce: Optional[str] = None, gid: Optional[str] = None,
                    app: str = ""):
    """UN seul message « Se verifier » visible a la fois, quelle que soit la
    reponse (lien, « deja verifie », « en attente ») : on retient celui qui
    part et on efface le precedent. Sans nonce, le lien actif reste le meme.
    L'application du clic est gardee avec son jeton : c'est sous elle, et
    elle seule, que Discord laissera effacer ou modifier ce message."""
    cle = _cle(gid, uid)
    with _VERROU:
        liens = _liens()
        ancien = liens.get(cle) or {}
        liens[cle] = {"nonce": ancien.get("nonce", "") if nonce is None else nonce,
                      "token": str(token or ""), "ts": time.time(), "app": str(app or "")}
        _ecrire_liens(liens)
    _effacer_message(ancien.get("token", ""), ancien.get("ts", 0), ancien.get("app", ""), gid)


def _clore_lien(uid: str, nonce: str, texte: str, gid: Optional[str] = None):
    """Le lien a servi : son message ephemere affiche le resultat, sans bouton.
    L'entree RESTE (marquee utilisee) : l'effacer rendait valables les liens
    qu'il avait remplaces, et le message de resultat n'etait plus efface au
    clic suivant — deux messages sous le bouton."""
    cle = _cle(gid, uid)
    with _VERROU:
        liens = _liens()
        actif = liens.get(cle) or {}
        if actif.get("nonce") != nonce:
            return
        liens[cle] = dict(actif, utilise=True)
        _ecrire_liens(liens)
    token, ts = actif.get("token"), float(actif.get("ts") or 0)
    if token and time.time() - ts < 14 * 60:
        chemin = f"/webhooks/{actif.get('app') or app_de_reponse(gid=gid)}/{token}/messages/@original"
        _EN_FOND(lambda: api("PATCH", chemin,
                             json={"content": texte, "components": [], "allowed_mentions": {"parse": []}}))


def age_compte_jours(user_id: str) -> float:
    """Les identifiants Discord portent leur date de creation."""
    try:
        ms = (int(user_id) >> 22) + 1420070400000
        return round((time.time() * 1000 - ms) / 86400000, 1)
    except Exception:
        return -1.0


def empreinte(donnees: Dict[str, Any]) -> str:
    """Hachage stable des caracteristiques de l'appareil (pas de l'IP)."""
    parts = [str(donnees.get(k) or "") for k in
             ("canvas", "webgl", "ecran", "plateforme", "coeurs", "memoire", "fuseau", "langues", "ua")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


INDICATIFS = {"229": "BJ", "261": "MG"}


def normaliser_tel(brut: Any) -> str:
    """'+229 01 23-45.67 89' -> '+2290123456789' ; '' si inexploitable.
    L'indicatif est exige : sans lui, impossible de savoir le pays."""
    # Un numero copie depuis WhatsApp ou les contacts porte des marques de
    # direction invisibles (U+202A…) : sans ce menage, il etait refuse en boucle.
    t = re.sub(r"[\s.\-()/\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u2010-\u2015]", "", str(brut or ""))[:30]
    if t.startswith("00"):
        t = "+" + t[2:]
    # aucun indicatif ne commence par 0 : « +01 97… » est un numero local
    return t if re.fullmatch(r"\+[1-9]\d{7,14}", t) else ""


def pays_du_tel(tel: str) -> str:
    for code, pays in INDICATIFS.items():
        if tel.startswith("+" + code):
            return pays
    return ""


def resume_appareil(ua: str) -> str:
    """Ce que le navigateur dit de lui : 'Android 14 · Chrome 129', 'iPhone
    iOS 17.5 · Safari'. Chrome masque le modele exact depuis 2023."""
    ua = str(ua or "")
    os_ = ""
    m = re.search(r"Android ([\d.]+)(?:; (?:[a-z]{2}[-_][A-Za-z]{2}; )?([^;)]+))?", ua)
    if m:
        modele = re.sub(r"\s*Build/.*$", "", (m.group(2) or ""))
        modele = re.sub(r"[^A-Za-z0-9 ._+-]", "", modele).strip()[:40]
        # Chrome et Samsung Internet envoient « Android 10; K » quel que soit
        # le telephone : version et modele y sont faux, on ne les montre pas.
        reduit = modele == "K"
        os_ = ("Android" if reduit else f"Android {m.group(1)}") + (f" ({modele})" if modele and not reduit else "")
    elif "iPhone" in ua or "iPad" in ua:
        m = re.search(r"OS (\d+[_\d]*)", ua)
        os_ = ("iPad" if "iPad" in ua else "iPhone") + (f" iOS {m.group(1).replace('_', '.')}" if m else "")
    elif "Windows" in ua:
        os_ = "Windows"
    elif "Mac OS X" in ua:
        os_ = "Mac"
    elif "Linux" in ua:
        os_ = "Linux"
    nav = ""
    for motif, nom in ((r"Discord/", "appli Discord"), (r"EdgA?/(\d+)", "Edge"), (r"OPR/(\d+)", "Opera"),
                       (r"SamsungBrowser/(\d+)", "Samsung Internet"), (r"Firefox/(\d+)", "Firefox"),
                       (r"CriOS/(\d+)|Chrome/(\d+)", "Chrome"), (r"Version/[\d.]+ .*Safari", "Safari")):
        m = re.search(motif, ua)
        if m:
            v = next((g for g in m.groups() if g), "") if m.groups() else ""
            nav = nom + (f" {v}" if v else "")
            break
    if "; wv)" in ua and "Discord" not in nav:
        nav += " (navigateur intégré)"
    return " · ".join(x for x in (os_, nav) if x) or "?"


def _hash_ip(ip: str) -> str:
    return hmac.new(_secret(), ip.encode(), hashlib.sha256).hexdigest()[:20]


# ─── Decision ─────────────────────────────────────────────────────────────
_ETAT_LISIBLE = {"bloque": "bloqué", "attente": "en attente", "refuse": "refusé", "banni": "banni", "ok": "vérifié"}
_GRAVITE = {"banni": 0, "refuse": 1, "bloque": 2, "attente": 3, "ok": 4}


def decider(fiche: Dict[str, Any], autres: Dict[str, Any], manuel: bool = False) -> Dict[str, Any]:
    """{etat: ok|attente|bloque, raisons:[...], meme_appareil:[ids], meme_ip:[ids]}.

    manuel : serveur ou aucune entree ne passe seule (YouLab THREADS).
    Pure (aucun appel reseau) : c'est elle que les tests eprouvent."""
    raisons, etat = [], "ok"
    uid = str(fiche.get("user_id") or "")
    cle = _cle(fiche.get("guild_id"), uid) if uid else None
    # Les AUTRES comptes : on compare l'identifiant Discord, pas la cle des
    # fiches — la meme personne verifiee sur deux serveurs YouLab n'est pas
    # un double compte. Tous les etats comptent : un compte refuse ou banni
    # qui revient sous un autre nom est exactement ce qu'on cherche.
    autres_comptes = [v for k, v in autres.items() if str(v.get("user_id", k)) != uid]

    def ids(test):
        return sorted({str(v.get("user_id")) for v in autres_comptes if test(v)})

    def pareil(v, champ):
        return bool(fiche.get(champ)) and v.get(champ) == fiche.get(champ)
    meme_ip = ids(lambda v: pareil(v, "ip_hash"))
    meme_empreinte = ids(lambda v: pareil(v, "empreinte"))
    # Meme appareil = meme identifiant garde par le navigateur : certain.
    # Meme empreinte ET meme IP = probable, mais deux amis au meme Tecno sur
    # le meme partage de connexion donnent la meme chose : on le dit tel quel.
    meme_appareil = ids(lambda v: pareil(v, "appareil"))
    meme_modele_et_ip = sorted(set(ids(lambda v: pareil(v, "empreinte") and pareil(v, "ip_hash"))) - set(meme_appareil))
    # La navigation privee change l'identifiant, pas l'empreinte : un compte
    # refuse ou banni qui revient ainsi doit passer par un humain. « bloque »
    # n'en est pas : c'est l'etat automatique d'une IP etrangere pas encore
    # jugee, et l'empreinte ne designe qu'un MODELE de telephone — tous les
    # Tecno du meme modele tombaient en attente a cause d'un seul inconnu.
    douteux = [v for v in autres_comptes if pareil(v, "empreinte") and v.get("etat") in ("banni", "refuse")]
    empreinte_douteuse = sorted({str(v.get("user_id")) for v in douteux})
    meme_tel = ids(lambda v: pareil(v, "telephone"))
    precedent = (autres.get(cle) or {}).get("etat") if cle else None
    # le MEME compte, sur l'autre serveur YouLab
    ailleurs = sorted({_ETAT_LISIBLE.get(v.get("etat"), "?") for k, v in autres.items()
                       if str(v.get("user_id", k)) == uid and k != cle and v.get("etat") in ("banni", "refuse")})
    if not fiche.get("ip_ok"):
        etat = "attente"
        raisons.append(fiche.get("ip_erreur") or "pays de l'IP inconnu")
    else:
        if fiche.get("pays") not in PAYS_AUTORISES:
            etat = "bloque"
            raisons.append(f"IP hors Bénin/Madagascar : {fiche.get('pays_nom') or fiche.get('pays') or '?'}")
        if fiche.get("vpn"):
            # Le VPN n'est pas interdit (demande du proprietaire, 23/09/2026) :
            # il est signale au staff, et c'est le pays de l'IP qui decide.
            raisons.append(f"VPN / proxy détecté ({fiche.get('type') or 'masquage'}) — autorisé, "
                           "l'IP affichée est celle du VPN")
    if fiche.get("hors_cloudflare"):
        # le site passe toujours par Cloudflare : une requete qui arrive sans
        # a vise le serveur en direct, la ou les en-tetes IP s'inventent
        etat = "bloque" if etat == "bloque" else "attente"
        raisons.append("connexion arrivée hors Cloudflare (IP peut-être falsifiée)")
    if etat != "bloque":
        if meme_appareil:
            etat = "attente"
            raisons.append("même appareil qu'un autre compte")
        if meme_modele_et_ip:
            etat = "attente"
            raisons.append("même modèle de téléphone ET même connexion qu'un autre compte (peut être une coïncidence)")
        if empreinte_douteuse:
            etat = "attente"
            etats = sorted({_ETAT_LISIBLE.get(v.get("etat"), "?") for v in douteux})
            raisons.append(f"même modèle d'appareil qu'un compte {' / '.join(etats)}")
        if meme_tel:
            etat = "attente"
            raisons.append("même numéro de téléphone qu'un autre compte")
        tel = fiche.get("telephone") or ""
        if tel and not pays_du_tel(tel):
            etat = "attente"
            raisons.append(f"numéro hors Bénin/Madagascar ({tel[:4]}…)")
        if precedent in ("bloque", "attente", "refuse", "banni"):
            etat = "attente"
            raisons.append(f"nouvel essai après un précédent « {_ETAT_LISIBLE.get(precedent, precedent)} »")
        fz = fiche.get("fuseau") or ""
        if fiche.get("pays") in FUSEAUX_ATTENDUS and fz and fz not in FUSEAUX_ATTENDUS[fiche["pays"]]:
            etat = "attente"
            raisons.append(f"fuseau du téléphone incohérent : {fz} pour une IP {PAYS_AUTORISES.get(fiche['pays'])}")
    if ailleurs:
        # hors du bloc « pas bloque » : c'est justement le banni qui revient
        # par VPN — une IP etrangere — que le manager doit reconnaitre avant
        # de cliquer Accepter dans #suspicions
        etat = "bloque" if etat == "bloque" else "attente"
        raisons.append(f"déjà {' / '.join(ailleurs)} sur l'autre serveur YouLab")
    if etat == "bloque" and fiche.get("telephone") and not pays_du_tel(fiche["telephone"]):
        raisons.append(f"numéro hors Bénin/Madagascar ({fiche['telephone'][:4]}…)")
    if manuel and etat == "ok":
        etat = "attente"
        raisons.append("validation à la main : sur ce serveur, chaque entrée passe par un manager")
    return {"etat": etat, "raisons": raisons, "meme_appareil": meme_appareil, "meme_ip": meme_ip,
            "meme_tel": meme_tel, "meme_empreinte": [k for k in meme_empreinte if k not in meme_appareil]}


# ─── Alertes staff ────────────────────────────────────────────────────────
_COULEUR = {"ok": 0x57F287, "attente": 0xF59E0B, "bloque": 0xED4245}
_TITRE = {"ok": "✅ Entrée vérifiée", "attente": "⏳ En attente d'un manager", "bloque": "🚨 Alerte fraude — hors Bénin/Madagascar, à valider à la main"}


def _propre(x: Any, n: int = 80) -> str:
    """Texte venu du membre ou d'un service : sans accent grave ni
    mention, sinon il casserait la mise en forme de l'alerte."""
    return (str(x or "").replace("`", "'").replace("@", "@\u200b")
            .replace("[", "(").replace("]", ")").replace("\n", " "))[:n]


def lien_maps(fiche: Dict[str, Any]) -> str:
    try:
        lat, lon = float(fiche.get("lat")), float(fiche.get("lon"))
    except (TypeError, ValueError):
        return ""
    return f"https://www.google.com/maps?q={lat:.4f},{lon:.4f}"


def _qui(x: str, toutes: Optional[Dict[str, Any]]) -> str:
    """Un compte lie, lisible meme s'il a quitte le serveur (une mention
    <@id> d'un absent s'affiche « @utilisateur inconnu ») : pseudo, id et
    ce qu'il est devenu — banni ou refuse, c'est tout ce qui compte."""
    # Une fiche par serveur : lire la premiere montrait « verifie » (Entretien)
    # pour un compte banni sur THREADS. On les montre toutes, la plus grave
    # d'abord, avec leur serveur quand il y en a plusieurs.
    fs = [v for k, v in (toutes or {}).items() if str(v.get("user_id", k)) == x]
    fs.sort(key=lambda v: _GRAVITE.get(v.get("etat"), 9))
    morceaux = [f"<@{x}>"]
    pseudo = next((v["pseudo"] for v in fs if v.get("pseudo")), "")
    if pseudo:
        morceaux.append(f"`{_propre(pseudo, 30)}`")
    morceaux.append(f"`{x}`")
    etats = []
    for v in fs:
        if not v.get("etat"):
            continue
        txt = f"**{_ETAT_LISIBLE.get(v['etat'], v['etat'])}**"
        if len(fs) > 1:
            txt += f" ({(serveur(v.get('guild_id')) or {}).get('nom', '?')})"
        etats.append(txt)
    if etats:
        morceaux.append(" · ".join(etats))
    return " ".join(morceaux)


def embed_alerte(fiche: Dict[str, Any], d: Dict[str, Any], toutes: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    uid = fiche["user_id"]
    lignes_liens = []

    def liste(ids):
        lignes = ["  " + _qui(x, toutes) for x in ids[:6]]
        if len(ids) > 6:
            lignes.append(f"  … et {len(ids) - 6} autre(s)")
        return "\n".join(lignes)
    if d.get("meme_appareil"):
        lignes_liens.append("📱 **Même appareil** (même navigateur) que :\n" + liste(d["meme_appareil"]))
    if d.get("meme_tel"):
        lignes_liens.append("📞 **Même numéro** que :\n" + liste(d["meme_tel"]))
    if d.get("meme_empreinte"):
        lignes_liens.append("🧬 Même modèle de téléphone / navigateur *(peut être une coïncidence)* que :\n"
                            + liste(d["meme_empreinte"]))
    if d.get("meme_ip"):
        lignes_liens.append("🌐 Même IP *(souvent normal : réseau mobile / cybercafé)* que :\n" + liste(d["meme_ip"]))
    lieu = ", ".join(_propre(x, 40) for x in (fiche.get("ville"), fiche.get("region")) if x) or "?"
    maps = lien_maps(fiche)
    if maps:
        lieu += f"\n[📍 Voir sur Google Maps]({maps})\n*zone du réseau, pas l'adresse*"
    mobile = fiche.get("mobile")
    reseau = [_propre(fiche.get("fai"), 60) or "?"]
    if fiche.get("org") and fiche.get("org") != fiche.get("fai"):
        reseau.append(_propre(fiche.get("org"), 60))
    if fiche.get("asn"):
        reseau.append(f"`{_propre(fiche.get('asn'), 20)}`")
    reseau.append("📶 réseau mobile" if mobile else ("🏠 connexion fixe / box" if mobile is False else "type inconnu"))
    pays = _propre(fiche.get("pays_nom") or fiche.get("pays"), 40) or "?"
    if fiche.get("pays_autre"):
        pays += f"\n*(⚠️ {_propre(fiche['pays_autre'], 60)})*"
    tel = fiche.get("telephone") or ""
    champs = [
        {"name": "Membre", "value": f"<@{uid}> · `{_propre(fiche.get('pseudo'), 40) or '?'}`\nCompte créé il y a **{fiche.get('age_compte', '?')} j**", "inline": True},
        {"name": "📞 Numéro", "value": (f"`{tel}`" + ("" if pays_du_tel(tel) else " ⚠️ hors 🇧🇯/🇲🇬")) if tel else "non donné", "inline": True},
        {"name": "IP", "value": f"`{fiche.get('ip', '?')}`" + ("" if fiche.get("ip_garantie") else " *(non attestée)*"), "inline": True},
        {"name": "🌍 Pays", "value": pays, "inline": True},
        {"name": "📍 Localisation", "value": lieu, "inline": True},
        {"name": "🛰️ Opérateur / réseau", "value": "\n".join(reseau), "inline": True},
        {"name": "VPN / proxy", "value": ("oui — " + _propre(fiche.get("type"), 40)) if fiche.get("vpn") else "non", "inline": True},
        {"name": "📱 Appareil", "value": f"{_propre(fiche.get('appareil_resume'), 80) or '?'}\nécran `{_propre(fiche.get('ecran'), 20) or '?'}` · id `{(fiche.get('empreinte') or '?')[:10]}`", "inline": True},
        {"name": "⚙️ Réglages", "value": f"fuseau `{_propre(fiche.get('fuseau'), 40) or '?'}`\nlangue `{_propre(fiche.get('langue'), 40) or '?'}`", "inline": True},
    ]
    if d.get("raisons"):
        champs.append({"name": "Pourquoi", "value": "\n".join("• " + r for r in d["raisons"])[:1000], "inline": False})
    if lignes_liens:
        # par blocs entiers : une coupe a 1020 caracteres tombait au milieu
        # d'une ligne et faisait disparaitre les dernieres listes sans le dire
        garde, reste = [], 0
        for i, bloc in enumerate(lignes_liens):
            if len("\n".join(garde + [bloc])) > 980:
                reste = len(lignes_liens) - i
                break
            garde.append(bloc)
        if reste:
            garde.append(f"… {reste} autre(s) liste(s) non affichée(s) : voir data/verif_membres.json")
        champs.append({"name": "Liens avec d'autres comptes", "value": "\n".join(garde)[:1024], "inline": False})
    return {"title": _TITRE[d["etat"]], "color": _COULEUR[d["etat"]], "fields": champs,
            "footer": {"text": "YouLab • Vérification" + (f" • {fiche['source_ip']}" if fiche.get("source_ip") else "")},
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def boutons_manager(uid: str) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": [
        {"type": 2, "style": 3, "label": "Accepter", "emoji": {"name": "✅"}, "custom_id": f"verif:ok:{uid}"},
        {"type": 2, "style": 4, "label": "Refuser (expulser)", "emoji": {"name": "⛔"}, "custom_id": f"verif:kick:{uid}"},
        {"type": 2, "style": 2, "label": "Bannir", "emoji": {"name": "🔨"}, "custom_id": f"verif:ban:{uid}"},
    ]}]


def _salon_alerte(etat: str, cfg: Optional[Dict[str, Any]] = None) -> str:
    cfg = cfg or serveur()
    return {"attente": cfg["salon_attente"], "bloque": cfg["salon_suspicions"]}.get(etat) or cfg["salon_entrees"]


def _poster_alerte(fiche, d, toutes: Optional[Dict[str, Any]] = None, cfg: Optional[Dict[str, Any]] = None) -> str:
    salon = _salon_alerte(d["etat"], cfg)
    if not salon:
        return ""
    corps = {"embeds": [embed_alerte(fiche, d, toutes)], "allowed_mentions": {"parse": []}}
    if d["etat"] in ("attente", "bloque"):
        corps["components"] = boutons_manager(fiche["user_id"])
    code, rep = api("POST", f"/channels/{salon}/messages", json=corps)
    if code != 200:
        print(f"[verif] alerte NON postee pour {fiche.get('user_id')} ({d['etat']}) : HTTP {code} "
              f"{str((rep or {}).get('message') or '')[:120]}", flush=True)
        return ""
    return str(rep.get("id") or "")


def _role_code(methode: str, uid: str, role: str, gid: Optional[str] = None) -> int:
    if not role:
        return 0
    code, _ = api(methode, f"/guilds/{gid or GUILD_ID}/members/{uid}/roles/{role}")
    return code


def _role(methode: str, uid: str, role: str, gid: Optional[str] = None) -> bool:
    return _role_code(methode, uid, role, gid) in (200, 204)


def donner_role(uid: str, cfg: Optional[Dict[str, Any]] = None) -> bool:
    cfg = cfg or serveur()
    return _role("PUT", uid, cfg["role_verifie"], cfg["id"])


def _apres_validation(cfg: Optional[Dict[str, Any]]) -> str:
    """Ce qui arrive au membre une fois valide, sans lui promettre un salon
    qu'il ne voit pas. On lui disait « tu seras mentionné dans #bienvenue » ;
    or le 21/10/2026, le salon de bienvenue de Twitter, Threads et Entretien
    (✅・membres-vérifiés) n'etait ouvert qu'au staff : la mention restait
    invisible pour lui. Ce qu'il voit vraiment : son salon perso (ticket de
    tickets_discord, ou de cogs/welcome sur Va IG), ou Entretien qui s'ouvre."""
    if str((cfg or {}).get("id") or "") == GUILD_ID:
        return "Tout le serveur s'ouvrira dès que c'est fait."
    return "Ton salon perso s'ouvrira dès que c'est fait : tu y seras mentionné."


def embed_panneau(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Le panneau « Se vérifier » de Twitter et Threads (salon 🔐・vérification,
    le seul que voit un membre sans rôle). Le texte n'existait plus que dans
    Discord : celui de Twitter disait encore « Bienvenue sur YouLab THREADS »
    (copie du 24/09) et promettait #bienvenue. Les deux rôles d'attente
    ouvrent le vocal Entretiens et #annonces-entretiens (constaté le 21/10)."""
    return {"title": "🔐 Vérification obligatoire", "color": 0x5865F2,
            "description": (
                f"Bienvenue sur **{cfg['nom']}** ! Avant d'accéder au serveur, une vérification "
                "est obligatoire (anti-bot, anti-fraude, anti-double compte).\n\n"
                "👉 Clique sur **« Se vérifier »**, ouvre ton lien personnel sur ton téléphone "
                "ou ton ordinateur habituel.\n\n"
                "🎙️ En attendant, le vocal **Entretiens** et **📢・annonces-entretiens** "
                "s'ouvrent à toi : c'est là que tu passes ton entretien.\n\n"
                "🛡️ Un responsable valide ensuite ta demande **à la main**. Dès que c'est fait, "
                "le serveur s'ouvre et **ton salon perso** est créé : tu y seras mentionné, "
                "ton manager te répond là."),
            "footer": {"text": "YouLab • Vérification"}}


def reediter_panneau(gid: str, salon: str, message: str) -> int:
    """Réécrit sur place le panneau `message` (posé par le bot du serveur :
    Discord refuse d'éditer le message d'un autre). Le bouton n'est pas
    envoyé, donc pas touché. Rend le code HTTP du PATCH."""
    with sur_serveur(gid):
        code, _ = api("PATCH", f"/channels/{salon}/messages/{message}",
                      json={"embeds": [embed_panneau(serveur(gid))], "allowed_mentions": {"parse": []}})
        return code


def assurer_message_verif(gid: str) -> str:
    """Le message « Se vérifier » du salon de verification de `gid`, pose par
    le bot du serveur (le clic va a l'application qui a poste le message :
    pose par un bot discord.py, il tomberait dans le vide). Idempotent : rend
    "deja", "pose", ou la raison de l'echec. Seuls les serveurs qui
    declarent « salon_verification » sont concernes."""
    cfg = serveur(gid) or {}
    salon = cfg.get("salon_verification")
    if not salon:
        return "pas de salon de verification"
    with sur_serveur(gid):
        app = str(bot_du_serveur(gid).get("app_id") or "")
        code, msgs = api("GET", f"/channels/{salon}/messages?limit=20")
        if code != 200:
            return f"salon illisible (HTTP {code})"

        def _boutons(m):
            for rangee in m.get("components") or []:
                for c in rangee.get("components") or []:
                    yield c.get("custom_id")
        for m in msgs or []:
            auteur = str((m.get("author") or {}).get("id") or "")
            if (auteur == app or not app) and "verif:start" in set(_boutons(m)):
                return "deja"
        corps = {"embeds": [{"title": "🔐 Vérification", "color": 0x5865F2,
                             "description": "Clique sur **Se vérifier** pour accéder au serveur."}],
                 "components": [{"type": 1, "components": [
                     {"type": 2, "style": 3, "custom_id": "verif:start",
                      "label": "Se vérifier", "emoji": {"name": "✅"}}]}]}
        code, rep = api("POST", f"/channels/{salon}/messages", json=corps)
        if code != 200:
            print(f"[verif] message « Se vérifier » NON pose sur {gid} : HTTP {code} {str(rep)[:200]}", flush=True)
            return f"non pose (HTTP {code})"
        print(f"[verif] message « Se vérifier » pose sur {gid}", flush=True)
        return "pose"


def _ouvrir(uid: str, cfg: Optional[Dict[str, Any]] = None) -> int:
    """Role Vérifié, retire En attente / Suspect, et bienvenue publique.
    Rend le code HTTP de la pose du role (404 : il a quitte le serveur)."""
    cfg = cfg or serveur()
    code = _role_code("PUT", uid, cfg["role_verifie"], cfg["id"])
    if code in (200, 204):
        _role("DELETE", uid, cfg["role_attente"], cfg["id"])
        _role("DELETE", uid, cfg["role_suspect"], cfg["id"])
        poster_bienvenue(uid, cfg)
        # Le nouveau est confié à un manager, qui reçoit son salon perso.
        # Sous try/except et à la toute fin : une vérification réussie ne
        # doit jamais échouer parce qu'un salon n'a pas pu être créé.
        try:
            import tickets_discord
            tickets_discord.ouvrir_ticket(uid, cfg)
        except Exception as e:
            print(f"[ticket] {uid} : {type(e).__name__}: {e}", flush=True)
    return code


def ouvrir(uid: str, cfg: Optional[Dict[str, Any]] = None) -> bool:
    return _ouvrir(uid, cfg) in (200, 204)


def _merci_parrain(uid: str, cfg: Dict[str, Any]) -> str:
    """« 🙏 Merci @parrain de l'avoir invité ! » sous la bienvenue, comme sur
    Twitter — pour Agency, dont le parrain est relevé dans git
    (agency_accueil). Une panne du registre ne retient pas la bienvenue."""
    if str(cfg.get("id")) != AGENCY_IG_ID:
        return ""
    try:
        import agency_accueil
        p = agency_accueil.parrain_de(uid)
    except Exception:                                        # noqa: BLE001
        return ""
    return f"\n\n🙏 Merci <@{p}> de l’avoir invité !" if p else ""


def poster_bienvenue(uid: str, cfg: Optional[Dict[str, Any]] = None) -> str:
    """Le nouveau est MENTIONNE : Discord le notifie et l'amene dans
    #bienvenue, avec les etapes et le choix de sa plateforme (quand le
    serveur en a)."""
    cfg = cfg or serveur()
    salon = cfg.get("salon_bienvenue")
    if not salon:
        return ""
    s = cfg.get("etapes") or {}
    if not s:
        chiffres = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣")
        etapes = "".join(f"\n{chiffres[i]} {txt} 👉 <#{cid}>"
                         for i, (txt, cid) in enumerate((cfg.get("parcours") or [])[:6]))
        e = {"title": f"👋 Bienvenue sur {cfg['nom']} !", "color": 0x5865F2,
             "description": f"<@{uid}> vient d'arriver — validé ✅"
                            + _merci_parrain(uid, cfg)
                            + (f"\n\n**📋 Par où commencer :**{etapes}" if etapes else ""),
             "footer": {"text": "YouLab • Bienvenue dans l'équipe !"}}
        code, rep = api("POST", f"/channels/{salon}/messages",
                        json={"content": f"<@{uid}>", "embeds": [e], "allowed_mentions": {"users": [uid]}})
        return str(rep.get("id") or "") if code == 200 else ""
    e = {"title": "👋 Bienvenue dans l'agence YouLab !", "color": 0x5865F2,
         "description": (f"<@{uid}> vient d'arriver — vérifié ✅\n\n"
                         "**📋 Par où commencer :**\n"
                         f"1️⃣ Comment tu es payé 👉 <#{s['info']}>\n"
                         f"2️⃣ L'organisation 👉 <#{s['explication']}>\n"
                         f"3️⃣ L'entretien 👉 <#{s['commencement']}>\n\n"
                         "**📱 Choisis ta plateforme :**\n"
                         f"📸 Instagram 👉 <#{s['instagram']}>\n"
                         f"🧵 Threads 👉 <#{s['threads']}>\n"
                         f"🐦 Twitter (X) 👉 <#{s['twitter']}>"),
         "footer": {"text": "YouLab • Bienvenue dans l'équipe !"}}
    code, rep = api("POST", f"/channels/{salon}/messages",
                    json={"content": f"<@{uid}>", "embeds": [e], "allowed_mentions": {"users": [uid]}})
    return str(rep.get("id") or "") if code == 200 else ""


# ─── La verification elle-meme (appelee par la page) ─────────────────────
def verifier(jeton: str, donnees: Dict[str, Any], ip: str, ip_garantie: bool,
             maintenant: Optional[float] = None, hors_cloudflare: bool = False) -> Dict[str, Any]:
    """Rend {etat, message} pour la page. Ecrit la fiche, pose le role ou
    l'alerte. Le jeton ne sert qu'une fois, et seul le DERNIER lien donne
    au membre est valable."""
    _charger_config()
    j = lire_jeton(jeton, maintenant)
    if not j:
        return {"etat": "erreur", "message": "Lien expiré ou invalide. Retourne sur Discord et clique à nouveau « Se vérifier »."}
    # Le serveur est signe dans le lien : tout ce qui suit (membre lu, role,
    # alerte, ticket, message clos en fond) part avec le bot de CE serveur.
    with sur_serveur(j["guild_id"]):
        return _verifier(j, donnees, ip, ip_garantie, maintenant, hors_cloudflare)


def _verifier(j: Dict[str, Any], donnees: Dict[str, Any], ip: str, ip_garantie: bool,
              maintenant: Optional[float], hors_cloudflare: bool) -> Dict[str, Any]:
    now = maintenant if maintenant is not None else time.time()
    if donnees.get("site_web"):          # champ piege : un humain ne le voit pas
        return {"etat": "erreur", "message": "Vérification refusée."}
    # Temps passe sur la page, mesure par le navigateur lui-meme : comparer
    # son horloge a celle du serveur refusait sans fin un telephone a l'heure
    # fausse, sans arreter aucun script (qui envoie ce qu'il veut).
    try:
        duree = float(donnees["duree"]) if donnees.get("duree") is not None else None
    except (TypeError, ValueError):
        duree = None
    if duree is not None and duree < DELAI_MIN_PAGE_S:
        return {"etat": "erreur", "message": "Attends quelques secondes, puis clique à nouveau."}
    tel = normaliser_tel(donnees.get("telephone"))
    if not tel:
        # le lien n'est pas consomme : il corrige et renvoie
        return {"etat": "erreur", "message": "Numéro invalide : écris-le avec l'indicatif, par exemple +229 01 23 45 67 89 "
                                             "(Bénin) ou +261 34 12 345 67 (Madagascar)."}
    if not _token(j["guild_id"]):
        # sans token : ni role, ni alerte — le membre resterait « en attente »
        # d'un responsable que personne n'a prevenu
        print(f"[verif] jeton du bot {bot_du_serveur(j['guild_id'])['nom']} absent : "
              "verification suspendue", flush=True)
        return {"etat": "erreur", "message": "Vérification momentanément indisponible. Réessaie dans quelques minutes."}
    donnees = dict(donnees, telephone=tel)
    uid, nonce = j["user_id"], j["nonce"]
    cfg = serveur(j["guild_id"])
    cle = _cle(cfg["id"], uid)
    with _VERROU:
        actif = _liens().get(cle) or {}
        if actif.get("nonce") and actif["nonce"] != nonce:
            return {"etat": "erreur", "message": "Ce lien a été remplacé par une demande plus récente : "
                                                 "utilise le dernier lien reçu sur Discord."}
        deja = _fiches().get(cle) or {}
        if nonce in (deja.get("jetons_utilises") or []) or nonce in _EN_COURS:
            return {"etat": "erreur", "message": "Ce lien a déjà servi. Clique à nouveau « Se vérifier » sur Discord."}
        if uid in _UIDS_EN_COURS:
            return {"etat": "erreur", "message": "Une vérification est déjà en cours pour ton compte. Patiente quelques secondes."}
        essais = [t for t in (deja.get("essais") or []) if now - t < 86400]
        if len(essais) >= ESSAIS_MAX_24H:
            return {"etat": "erreur", "message": "Trop de tentatives aujourd'hui. Un manager va examiner ton cas."}
        _EN_COURS.add(nonce)
        _UIDS_EN_COURS.add(uid)
    try:
        # Hors du verrou : la geolocalisation peut prendre 10 s, les autres
        # membres n'ont pas a l'attendre. Le jeton est reserve dans _EN_COURS.
        code_m, membre = api("GET", f"/guilds/{cfg['id']}/members/{uid}")
        if code_m == 404:
            return {"etat": "erreur", "message": "Tu n'es plus sur le serveur YouLab. Rejoins-le puis clique à nouveau « Se vérifier »."}
        if code_m != 200 or not isinstance(membre, dict):
            # Sans ses roles, impossible de savoir s'il est deja passe : on
            # rejouerait bienvenue ou alerte. Le lien n'est pas consomme.
            print(f"[verif] lecture du membre {uid} impossible : HTTP {code_m}", flush=True)
            return {"etat": "erreur", "message": "Discord ne répond pas pour le moment. Réessaie dans une minute."}
        roles = membre.get("roles") or []
        # Un vieux lien ouvert apres coup ne doit ni reposter une bienvenue,
        # ni coller une alerte fraude a quelqu'un qui est deja passe.
        if cfg["role_verifie"] and cfg["role_verifie"] in roles:
            res = {"etat": "ok", "message": "✅ Tu es déjà vérifié : tout le serveur t'est ouvert."}
            _clore_lien(uid, nonce, res["message"], cfg["id"])
            return res
        if any(r and r in roles for r in (cfg["role_attente"], cfg["role_suspect"])):
            res = {"etat": "attente", "message": "⏳ Ta demande d'accès attend déjà la validation d'un responsable."}
            _clore_lien(uid, nonce, res["message"], cfg["id"])
            return res
        u = membre.get("user") or {}
        infos = infos_ip(ip)
        res = _conclure(uid, nonce, now, donnees, ip, ip_garantie, hors_cloudflare, infos,
                        str(u.get("global_name") or u.get("username") or "")[:40], cfg)
        if res["etat"] != "erreur":
            _clore_lien(uid, nonce, res["message"], cfg["id"])
        return res
    finally:
        _EN_COURS.discard(nonce)
        _UIDS_EN_COURS.discard(uid)


def _nettoyer(x: Any, garder: str, n: int) -> str:
    """Champ envoye par la page : on ne garde que les caracteres attendus.
    Un fuseau « x` [Valider](https://…) » s'affichait tel quel, lien
    compris, dans l'alerte que lit le manager."""
    return re.sub(garder, "", str(x or ""))[:n]


def _conclure(uid, nonce, now, donnees, ip, ip_garantie, hors_cloudflare, infos, pseudo,
              cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = cfg or serveur()
    cle = _cle(cfg["id"], uid)
    with _VERROU:
        toutes = _fiches()
        deja = toutes.get(cle) or {}
        # relu SOUS le verrou : calcule avant la geolocalisation, deux
        # verifications simultanees n'en comptaient qu'une
        essais = [t for t in (deja.get("essais") or []) if now - t < 86400]
        fiche = {
            "user_id": uid, "guild_id": cfg["id"], "pseudo": pseudo or deja.get("pseudo") or "",
            "ts": int(now), "ip": ip, "ip_hash": _hash_ip(ip), "ip_garantie": ip_garantie,
            "hors_cloudflare": bool(hors_cloudflare), "essais": essais + [int(now)],
            "ip_ok": infos.get("ok", False), "ip_erreur": infos.get("erreur", ""),
            "pays": infos.get("pays", ""), "pays_nom": infos.get("pays_nom", ""),
            "fai": infos.get("fai", ""), "vpn": bool(infos.get("vpn")), "type": infos.get("type", ""),
            "fuseau": _nettoyer(donnees.get("fuseau"), r"[^A-Za-z0-9/_+\-]", 60),
            "langue": _nettoyer(donnees.get("langues"), r"[^A-Za-z0-9,\-]", 60),
            "empreinte": empreinte(donnees), "appareil": _nettoyer(donnees.get("appareil"), r"[^A-Za-z0-9\-]", 64),
            "telephone": str(donnees.get("telephone") or ""),
            "appareil_resume": resume_appareil(donnees.get("ua")),
            "ecran": _nettoyer(donnees.get("ecran"), r"[^0-9x]", 20),
            "ville": infos.get("ville", ""), "region": infos.get("region", ""),
            "lat": infos.get("lat"), "lon": infos.get("lon"), "org": infos.get("org", ""),
            "asn": infos.get("asn", ""), "mobile": infos.get("mobile"), "pays_autre": infos.get("pays_autre", ""),
            "source_ip": infos.get("source", ""),
            "age_compte": age_compte_jours(uid),
            "jetons_utilises": ((deja.get("jetons_utilises") or []) + [nonce])[-10:],
        }
        d = decider(fiche, toutes, manuel=not cfg.get("auto", True))
        fiche["etat"] = d["etat"]
        fiche["raisons"] = d["raisons"]
        toutes[cle] = fiche
        if not _ecrire_fiches(toutes):
            # rien n'est fait tant que la fiche n'est pas gardee : sinon le
            # meme lien se rejouait (bienvenue et alertes en double)
            return {"etat": "erreur", "message": "Erreur technique. Réessaie dans quelques minutes."}
    if d["etat"] == "ok" and not ouvrir(uid, cfg):
        # Role refuse par Discord (role au-dessus de celui du bot, panne) :
        # le membre a reussi, mais il resterait enferme sans que personne
        # le sache. Il passe en attente, avec les boutons pour un manager.
        print(f"[verif] role Verifie NON pose pour {uid}", flush=True)
        d["etat"] = "attente"
        d["raisons"].append("vérification réussie mais le bot n'a pas pu poser le rôle ✅ Vérifié")
        with _VERROU:
            fs = _fiches()
            if cle in fs:
                fs[cle].update(etat="attente", raisons=d["raisons"])
                _ecrire_fiches(fs)
    alerte = _poster_alerte(fiche, d, toutes, cfg)
    if d["etat"] == "ok":
        return {"etat": "ok", "message": "✅ Vérification réussie ! Retourne sur Discord : tout le serveur est maintenant ouvert."}
    if not alerte:
        # Pas d'alerte = aucun responsable prevenu. On ne pose PAS le role
        # En attente / Suspect : il peut recliquer, et l'alerte repartira.
        return {"etat": "attente", "message": "⏳ Ta demande est enregistrée, mais l'équipe n'a pas pu être prévenue "
                                              "automatiquement. Reclique « Se vérifier » sur Discord dans quelques minutes."}
    role = cfg["role_attente"] if d["etat"] == "attente" else cfg["role_suspect"]
    code_r = _role_code("PUT", uid, role, cfg["id"])
    if code_r not in (200, 204):
        # Sans ce role, il peut recliquer et reposter une alerte (3 par jour
        # au plus) : on le dit, pour que les managers ne s'en etonnent pas.
        print(f"[verif] role {d['etat']} NON pose pour {uid} : HTTP {code_r} (alerte {alerte})", flush=True)
    # Pas de « refuse » a l'ecran, meme pour une IP etrangere : un Francais
    # peut etre un vrai VA, un responsable tranche avec les boutons.
    return {"etat": "attente", "message": "⏳ Ta demande d'accès doit être validée à la main par un responsable. "
                                          + _apres_validation(cfg)}


# ─── Interactions Discord (bouton « Se vérifier », boutons manager) ───────
def _permissions(membre: Dict[str, Any]) -> int:
    try:
        return int(membre.get("permissions") or 0)
    except Exception:
        return 0


def _est_manager(membre: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> bool:
    p = _permissions(membre)
    if p & 0x8 or p & 0x10000000:              # administrateur ou gestion des roles
        return True
    cfg = cfg or serveur()
    roles = membre.get("roles") or []
    role = cfg["role_manager"]
    if role and role in roles:
        return True
    # Le Helper est au même niveau qu'un manager (tickets_discord) : mêmes
    # boutons. role_helper rend « » hors des serveurs à tickets, sans appel.
    try:
        import tickets_discord
        hid = tickets_discord.role_helper(str(cfg.get("id") or ""))
    except Exception:
        hid = ""
    return bool(hid and hid in roles)


def _ephemere(texte: str, composants: Optional[list] = None) -> Dict[str, Any]:
    data = {"content": texte, "flags": 64}
    if composants:
        data["components"] = composants
    return {"type": 4, "data": data}


def _action_manager(p: Dict[str, Any], action: str, cible: str, qui: str, cfg: Optional[Dict[str, Any]] = None):
    """Le travail d'un bouton manager, APRES la reponse a Discord : quatre
    appels REST (et une attente sur limite de debit) depassaient parfois
    les 3 s, Discord affichait « echec » alors que le role etait pose, et
    un second clic reposait une bienvenue."""
    cfg = cfg or serveur()
    garder = None                                   # boutons a laisser si l'action n'aboutit pas
    if action == "ok":
        code = _ouvrir(cible, cfg)
        reussi = code in (200, 204)
        etat = "ok"
        if reussi:
            fait = "✅ accepté"
        elif code == 404:
            # parti : reessayer n'y changera rien ; Bannir reste possible
            fait = "il a quitté le serveur — rien à accepter (tu peux encore le bannir)"
            garder = [dict(r, components=[b for b in r.get("components", []) if not str(b.get("custom_id", "")).startswith("verif:ok:")])
                      for r in ((p.get("message") or {}).get("components") or [])]
        else:
            fait = f"échec de l'acceptation (HTTP {code}) — réessaie"
    elif action == "kick":
        code, _ = api("DELETE", f"/guilds/{cfg['id']}/members/{cible}")
        reussi = code in (200, 204, 404)             # 404 : deja parti, le refus tient
        fait = ("⛔ refusé et expulsé" if code != 404 else "⛔ refusé (il avait déjà quitté)") if reussi \
            else f"échec de l'expulsion (HTTP {code}) — réessaie"
        etat = "refuse"
    else:
        code, _ = api("PUT", f"/guilds/{cfg['id']}/bans/{cible}", json={"delete_message_seconds": 0})
        reussi = code in (200, 204)
        fait = "🔨 banni" if reussi else f"échec du bannissement (HTTP {code}) — réessaie"
        etat = "banni"
    if reussi:
        with _VERROU:
            toutes = _fiches()
            cle = _cle(cfg["id"], cible)
            if cle in toutes:
                toutes[cle]["etat"] = etat
                toutes[cle]["decision_manager"] = f"{fait} par {qui}"
                _ecrire_fiches(toutes)
    else:
        print(f"[verif] action manager {action} sur {cible} par {qui} : {fait}", flush=True)
    message = p.get("message") or {}
    embeds = message.get("embeds") or []
    if embeds:
        embeds[0]["footer"] = {"text": f"YouLab • Vérification — {fait} par {qui}"}
    # En cas d'echec les boutons RESTENT : sans eux, le membre garde son role
    # En attente, « Se verifier » lui est refuse, et plus personne ne peut agir.
    code_maj, _ = api("PATCH", f"/webhooks/{app_de_reponse(p, cfg['id'])}/{p.get('token')}/messages/@original",
                      json={"embeds": embeds,
                            "components": [] if reussi else (garder if garder is not None else (message.get("components") or [])),
                            "allowed_mentions": {"parse": []}})
    if code_maj != 200:
        print(f"[verif] alerte non mise a jour apres « {fait} » sur {cible} : HTTP {code_maj}", flush=True)


def traiter_interaction(p: Dict[str, Any]) -> Dict[str, Any]:
    # La route pose deja le serveur du clic ; le reposer ici garde la
    # separation des bots pour tout autre appelant (les tests, un script).
    with sur_serveur(str((p or {}).get("guild_id") or "")):
        return _traiter_interaction(p)


def _traiter_interaction(p: Dict[str, Any]) -> Dict[str, Any]:
    _charger_config()
    if p.get("type") == 1:                                  # PING de validation de Discord
        return {"type": 1}
    if p.get("type") not in (2, 3):
        return _ephemere("Action inconnue.")
    gid = str(p.get("guild_id") or "")
    cfg = serveur(gid) if gid else None
    if not cfg:
        return _ephemere("Ce bouton ne fonctionne que sur les serveurs YouLab.")
    if p.get("type") == 2:                                  # « Vérifier » et /verifier
        return _commande_verifier(p, cfg)
    membre = p.get("member") or {}
    user = membre.get("user") or {}
    cid = ((p.get("data") or {}).get("custom_id") or "")

    if cid == "verif:start":
        uid = str(user.get("id") or "")
        if not uid.isdigit():
            return _ephemere("Compte introuvable.")
        if uid in _UIDS_EN_COURS:
            return _ephemere("⏳ Ta vérification est en cours, patiente quelques secondes.")
        app = app_de_reponse(p, gid)          # l'application qui a recu CE clic
        if not configure(gid):
            print(f"[verif] clic « Se verifier » refuse : bot {bot_du_serveur(gid)['nom']} non configure (jeton ?)",
                  flush=True)
            return _ephemere("⚠️ Vérification momentanément indisponible. Réessaie dans quelques minutes.")
        roles = membre.get("roles") or []
        if cfg["role_verifie"] and cfg["role_verifie"] in roles:
            _message_unique(uid, p.get("token"), gid=gid, app=app)
            return _ephemere("✅ Tu es déjà vérifié.")
        if any(r and r in roles for r in (cfg["role_attente"], cfg["role_suspect"])):
            # un nouvel essai finirait de toute facon en attente, et reposterait
            # une alerte a chaque clic
            _message_unique(uid, p.get("token"), gid=gid, app=app)
            return _ephemere("⏳ Ta demande d'accès attend la validation d'un responsable. " + _apres_validation(cfg))
        jeton = creer_jeton(uid, gid=gid)
        # le nouveau lien remplace l'ancien, qui ne sert plus
        _message_unique(uid, p.get("token"), (lire_jeton(jeton) or {}).get("nonce", ""), gid=gid, app=app)
        return _ephemere(
            "🔐 **Vérification anti-fraude**\n"
            "Ouvre ce lien **sur ton téléphone ou ton ordinateur habituel**. "
            "Il est personnel, valable **15 minutes**, et remplace tout lien précédent.",
            [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Ouvrir la vérification",
                                         "url": f"{SITE}/verif/{jeton}"}]}])

    m = re.fullmatch(r"verif:(ok|kick|ban):(\d{5,25})", cid)
    if m:
        if not _est_manager(membre, cfg):
            return _ephemere("Réservé aux managers.")
        qui = _propre(user.get("username") or "?", 40)
        action, cible = m.group(1), m.group(2)
        verrou = f"{gid}:{cible}"
        # Apres un type 6, le bouton reste cliquable sans rien montrer tant que
        # le travail n'est pas fini : un double clic postait deux bienvenues,
        # et « Accepter » puis « Bannir » d'un autre manager laissait un banni
        # avec une bienvenue et une fiche « ok ».
        with _VERROU:
            if verrou in _DECISIONS_EN_COURS:
                return _ephemere("⏳ Une décision est déjà en cours pour ce membre.")
            _DECISIONS_EN_COURS.add(verrou)

        def tache():
            try:
                _action_manager(p, action, cible, qui, cfg)
            finally:
                _DECISIONS_EN_COURS.discard(verrou)
        _EN_FOND(tache)
        return {"type": 6}                                  # « je m'en occupe » : le message sera mis a jour

    return _ephemere("Action inconnue.")


# ─── Verifier a la main (commande des managers) ───────────────────────────
# Proprietaire, 17/10/2026 : « le role manager peut verifier des personnes ou
# les bouger du en attente ». Les boutons Accepter ne servent qu'a qui a une
# alerte : ce jour-la, 218 membres de Twitter n'avaient AUCUN role (jamais
# passes par la page), donc rien a accepter. Et donner ✅ Verifie dans
# Discord demanderait « Gerer les roles » au Manager, qui pourrait alors
# poser Helper ou les rangs du podium. La commande fait ce que fait
# « Accepter » (_ouvrir : role, ⏳ / 🚩 retires, bienvenue, ticket), et rien
# d'autre.
COMMANDE_MEMBRE = "Vérifier"        # clic droit sur un membre > Applications
COMMANDE_SLASH = "verifier"         # /verifier membre:@…
# Seuls ceux qui peuvent expulser la voient : Manager, Helper, BOSS,
# administrateurs. Un VA ne la voit pas, et _est_manager la lui refuse
# quand meme (la liste de Discord se regle a la main, serveur par serveur).
DROIT_COMMANDE = str(0x2)


def _muet(texte: str) -> Dict[str, Any]:
    """Reponse ephemere qui nomme un membre sans le notifier."""
    return {"type": 4, "data": {"content": texte[:2000], "flags": 64, "allowed_mentions": {"parse": []}}}


def _cible_de_commande(p: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, Any]], Dict[str, Any]]:
    """(id, membre, utilisateur) de la personne visee. Discord joint son
    membre dans « resolved » ; pas de membre = il n'est pas sur le serveur."""
    data = p.get("data") or {}
    if data.get("type") == 2:
        cible = str(data.get("target_id") or "")
    else:
        cible = str(next((o.get("value") for o in data.get("options") or []
                          if o.get("name") == "membre"), "") or "")
    res = data.get("resolved") or {}
    return cible, (res.get("members") or {}).get(cible), (res.get("users") or {}).get(cible) or {}


def _commande_verifier(p: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    data = p.get("data") or {}
    if (data.get("name") or "") not in (COMMANDE_MEMBRE, COMMANDE_SLASH):
        return _ephemere("Action inconnue.")
    membre = p.get("member") or {}
    if not _est_manager(membre, cfg):
        return _ephemere("Réservé aux managers.")
    cible, m_cible, u_cible = _cible_de_commande(p)
    if not cible.isdigit():
        return _ephemere("Membre introuvable.")
    if u_cible.get("bot"):
        return _muet(f"<@{cible}> est un bot : rien à vérifier.")
    if m_cible is None:
        return _muet(f"<@{cible}> n'est pas sur ce serveur.")
    roles = m_cible.get("roles") or []
    if cfg["role_verifie"] in roles and not any(r and r in roles for r in (cfg["role_attente"], cfg["role_suspect"])):
        # sans ce garde, un second « Vérifier » reposterait la bienvenue
        return _muet(f"✅ <@{cible}> est déjà vérifié.")
    qui = _propre((membre.get("user") or {}).get("username") or "?", 40)
    pseudo = _propre(u_cible.get("global_name") or u_cible.get("username") or "", 40)
    verrou = f"{cfg['id']}:{cible}"
    with _VERROU:                       # le meme verrou que les boutons Accepter
        if verrou in _DECISIONS_EN_COURS:
            return _ephemere("⏳ Une décision est déjà en cours pour ce membre.")
        _DECISIONS_EN_COURS.add(verrou)
    app, jeton = app_de_reponse(p, cfg["id"]), str(p.get("token") or "")

    def tache():
        try:
            texte = verifier_a_la_main(cible, qui, cfg, pseudo)
        except Exception as e:
            print(f"[verif] verification a la main de {cible} par {qui} : {type(e).__name__}: {e}", flush=True)
            texte = f"❌ Échec ({type(e).__name__}) — réessaie."
        finally:
            _DECISIONS_EN_COURS.discard(verrou)
        code, _ = api("PATCH", f"/webhooks/{app}/{jeton}/messages/@original",
                      json={"content": texte, "allowed_mentions": {"parse": []}})
        if code != 200:
            print(f"[verif] reponse a « Vérifier » {cible} non affichee : HTTP {code}", flush=True)
    # quatre appels REST et plus (bienvenue, ticket) : apres la reponse
    _EN_FOND(tache)
    return {"type": 5, "data": {"flags": 64}}


def verifier_a_la_main(cible: str, qui: str, cfg: Dict[str, Any], pseudo: str = "") -> str:
    """Ce que fait « Accepter », pour un membre avec ou sans alerte. Rend le
    texte montre au manager."""
    code = _ouvrir(cible, cfg)
    if code == 404:
        return f"<@{cible}> a quitté le serveur : rien à vérifier."
    if code not in (200, 204):
        print(f"[verif] verification a la main de {cible} par {qui} : role refuse (HTTP {code})", flush=True)
        return f"❌ Échec (HTTP {code}) — réessaie."
    fait = f"✅ vérifié par {qui}"
    with _VERROU:
        toutes = _fiches()
        cle = _cle(cfg["id"], cible)
        if cle in toutes:
            toutes[cle]["etat"] = "ok"
            toutes[cle]["decision_manager"] = fait
            _ecrire_fiches(toutes)
    closes = _clore_alertes(cible, fait, cfg)
    # la trace du staff : #entrees montre chaque entree, celle-ci comprise
    if cfg.get("salon_entrees"):
        c, _ = api("POST", f"/channels/{cfg['salon_entrees']}/messages", json={
            "embeds": [{"title": "✅ Vérifié par un manager", "color": _COULEUR["ok"],
                        "description": f"<@{cible}>" + (f" · `{pseudo}`" if pseudo else "") + f" — par **{qui}**",
                        "footer": {"text": "YouLab • Vérification à la main"},
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}],
            "allowed_mentions": {"parse": []}})
        if c != 200:
            print(f"[verif] trace de {cible} non postee dans #entrees : HTTP {c}", flush=True)
    print(f"[verif] {cible} verifie a la main par {qui} sur {cfg['id']} ({closes} alerte(s) close(s))", flush=True)
    return f"✅ <@{cible}> est vérifié." + (" Son alerte est close." if closes else "")


def _clore_alertes(cible: str, fait: str, cfg: Dict[str, Any]) -> int:
    """Retire les boutons des alertes du membre (⏳ en-attente, 🚩 suspicions) :
    un « Accepter » clique plus tard reposterait la bienvenue. Rend le nombre
    d'alertes closes."""
    n = 0
    for salon in {cfg.get("salon_attente"), cfg.get("salon_suspicions")} - {None, ""}:
        code, msgs = api("GET", f"/channels/{salon}/messages?limit=100")
        if code != 200 or not isinstance(msgs, list):
            print(f"[verif] alertes de {cible} non relues dans {salon} : HTTP {code}", flush=True)
            continue
        for m in msgs:
            ids = {c.get("custom_id") for r in (m.get("components") or []) for c in (r.get("components") or [])}
            if f"verif:ok:{cible}" not in ids:
                continue
            embeds = m.get("embeds") or []
            if embeds:
                embeds[0]["footer"] = {"text": f"YouLab • Vérification — {fait}"}
            c, _ = api("PATCH", f"/channels/{salon}/messages/{m.get('id')}",
                       json={"embeds": embeds, "components": [], "allowed_mentions": {"parse": []}})
            if c == 200:
                n += 1
            else:
                # posee par un autre bot (Siri sur Threads, avant Bowser) : Discord refuse
                print(f"[verif] alerte {m.get('id')} de {cible} non close : HTTP {c}", flush=True)
    return n


def enregistrer_commandes(gid: str) -> Dict[str, int]:
    """Declare « Vérifier » (menu du membre) et /verifier sur le serveur, sous
    l'application du bot de CE serveur. POST remplace la commande du meme
    nom sans toucher aux autres (/quetes, /annonce). A relancer seulement si
    elles changent : Discord les garde."""
    app = bot_du_serveur(gid)["app_id"]
    definitions = [
        {"name": COMMANDE_MEMBRE, "type": 2, "default_member_permissions": DROIT_COMMANDE},
        {"name": COMMANDE_SLASH, "type": 1, "default_member_permissions": DROIT_COMMANDE,
         "description": "Vérifier un membre : ✅ Vérifié, et il sort de ⏳ En attente",
         "options": [{"type": 6, "name": "membre", "description": "La personne à vérifier", "required": True}]},
    ]
    bilan = {}
    with sur_serveur(gid):
        for d in definitions:
            code, rep = api("POST", f"/applications/{app}/guilds/{gid}/commands", json=d)
            bilan[d["name"]] = code
            print(f"[verif] commande {d['name']} sur {gid} : HTTP {code}"
                  + ("" if code in (200, 201) else f" {str(rep)[:160]}"), flush=True)
    return bilan


# ─── Relance des alertes jamais tranchées ─────────────────────────────────
# Audit du 20/10/2026 : sur Twitter, deux alertes de ⏳┃en-attente (14 et
# 15/10) et une de 🚩┃suspicions (15/10) avaient encore leurs boutons cinq
# jours plus tard. Personne n'avait tranché et rien ne le rappelait : le
# membre restait enfermé avec son rôle d'attente. Au-delà de 48 h, le bot
# répond UNE fois sous l'alerte en mentionnant le rôle manager. Il ne décide
# rien : Accepter, Refuser et Bannir restent aux managers.
# Pas Entretien : ses alertes attendent l'entretien en vocal.
RELANCE_APRES_S = 48 * 3600
RELANCE_SERVEURS = (TWITTER_ID, THREADS_ID, VA_IG_ID, POLE_TWITTER_FR_ID)
RELANCES = DATA_DIR / "verif_relances.json"   # alerte -> sa relance, ou pourquoi aucune
RELANCE_TOUR_S = 30 * 60
# Un test ou un contrôle lancé sur le VPS (même .env) meurt avant le premier tour.
RELANCE_DEPART_S = 10 * 60
_VERROU_RELANCE = threading.Lock()
_FICHIER_RELANCEUR = None     # verrouillé tant que CE processus fait les relances


def _date_message(mid: str) -> float:
    """Heure de création d'un message Discord, lue dans son identifiant."""
    return ((int(mid) >> 22) + 1420070400000) / 1000


def _relances() -> Dict[str, Any]:
    d = safe_json.load(RELANCES, default={}) or {}
    if not isinstance(d, dict):
        return {}
    limite = time.time() - CONSERVATION_S
    return {k: v for k, v in d.items() if isinstance(v, dict) and float(v.get("ts") or 0) >= limite}


def _ecrire_relances(d: Dict[str, Any]) -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ok = bool(safe_json.write(RELANCES, d, indent=1))
    if not ok:
        print("[verif] ECHEC d'ecriture de data/verif_relances.json : relances suspendues", flush=True)
    return ok


def texte_relance(cfg: Dict[str, Any], uid: str, age_s: float, fraude: bool) -> str:
    quoi = "Alerte fraude" if fraude else "Demande d'accès"
    return (f"<@&{cfg['role_manager']}> ⏰ **{quoi} sans décision depuis {int(age_s // 86400)} jours** : "
            f"<@{uid}> attend toujours. Les boutons sont sur l'alerte citée (clic sur la citation) : "
            "✅ Accepter, ⛔ Refuser ou 🔨 Bannir.")


def relancer_alertes(gid: str, maintenant: Optional[float] = None) -> Dict[str, Any]:
    """Relance une fois chaque alerte de `gid` restée plus de RELANCE_APRES_S
    sans décision, c'est-à-dire avec encore son bouton Accepter
    (_action_manager et _clore_alertes le retirent quand un manager tranche).
    Rend le bilan du passage."""
    now = maintenant if maintenant is not None else time.time()
    cfg = serveur(gid)
    bilan: Dict[str, Any] = {"relancees": [], "recentes": 0, "deja": 0, "sans_relance": {}, "echecs": []}
    if not cfg or not cfg.get("role_manager"):
        return bilan
    with _VERROU_RELANCE, sur_serveur(cfg["id"]):
        faites = _relances()
        for salon, fraude in ((cfg.get("salon_attente"), False), (cfg.get("salon_suspicions"), True)):
            if not salon:
                continue
            code, msgs = api("GET", f"/channels/{salon}/messages?limit=100")
            if code != 200 or not isinstance(msgs, list):
                bilan["echecs"].append(f"salon {salon} illisible (HTTP {code})")
                continue
            for m in msgs:
                mid = str(m.get("id") or "")
                ids = {str(c.get("custom_id") or "") for r in (m.get("components") or [])
                       for c in (r.get("components") or [])}
                uid = next((i.split(":", 2)[2] for i in ids if i.startswith("verif:ok:")), "")
                if not uid or not mid.isdigit():
                    continue                              # tranchée, ou pas une alerte
                if mid in faites:
                    bilan["deja"] += 1
                    continue
                age = now - _date_message(mid)
                if age < RELANCE_APRES_S:
                    bilan["recentes"] += 1
                    continue
                code_m, membre = api("GET", f"/guilds/{cfg['id']}/members/{uid}")
                roles = (membre.get("roles") or []) if code_m == 200 and isinstance(membre, dict) else []
                if code_m not in (200, 404):
                    bilan["echecs"].append(f"membre {uid} illisible (HTTP {code_m})")
                    continue                              # retentée au tour suivant
                pourquoi = ""
                if code_m == 404:
                    pourquoi = "parti du serveur"
                elif cfg["role_verifie"] in roles and not any(r and r in roles for r in (cfg["role_attente"], cfg["role_suspect"])):
                    pourquoi = "déjà vérifié à la main dans Discord"
                faites[mid] = {"ts": int(now), "salon": salon, "uid": uid,
                               **({"sans_relance": pourquoi} if pourquoi else {"relance": ""})}
                # noté AVANT de poster : un fichier qu'on ne peut pas écrire
                # relancerait la même alerte à chaque tour
                if not _ecrire_relances(faites):
                    bilan["echecs"].append("data/verif_relances.json non écrit")
                    return bilan
                if pourquoi:
                    bilan["sans_relance"][uid] = pourquoi
                    continue
                code_p, rep = api("POST", f"/channels/{salon}/messages", json={
                    "content": texte_relance(cfg, uid, age, fraude),
                    "message_reference": {"message_id": mid, "fail_if_not_exists": False},
                    "allowed_mentions": {"roles": [cfg["role_manager"]]}})
                if code_p == 200:
                    faites[mid]["relance"] = str((rep or {}).get("id") or "")
                    bilan["relancees"].append(mid)
                else:
                    del faites[mid]                       # retentée au tour suivant
                    bilan["echecs"].append(f"relance de {mid} refusée (HTTP {code_p})")
                _ecrire_relances(faites)
    if bilan["relancees"] or bilan["sans_relance"] or bilan["echecs"]:
        print(f"[verif] relances {cfg['nom']} : {len(bilan['relancees'])} relancée(s), "
              f"{len(bilan['sans_relance'])} sans relance {bilan['sans_relance']}, "
              f"échecs {bilan['echecs']}", flush=True)
    return bilan


def _seul_relanceur() -> bool:
    """Un seul processus relance : le bot et un script lancé sur le VPS avec
    le même .env auraient posté chacun la sienne."""
    global _FICHIER_RELANCEUR
    if _FICHIER_RELANCEUR is not None:
        return True
    import fcntl
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        f = open(DATA_DIR / "verif_relances.lock", "w")
    except OSError:
        return False
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _FICHIER_RELANCEUR = f
    return True


def _boucle_relances() -> None:
    time.sleep(RELANCE_DEPART_S)
    while True:
        if _seul_relanceur():
            for gid in RELANCE_SERVEURS:
                try:
                    relancer_alertes(gid)
                except Exception as e:
                    print(f"[verif] relances {gid} : {type(e).__name__}: {e}", flush=True)
        time.sleep(RELANCE_TOUR_S)


def armer_relances() -> bool:
    """Sur la machine qui poste seulement (VA_MACHINE_PROD, comme les démons
    du site) : le poste de dev a son propre data/ et aurait relancé une
    seconde fois."""
    if os.environ.get("VA_MACHINE_PROD") != "1":
        return False
    if any(t.name == "verif-relances" for t in threading.enumerate()):
        return False
    threading.Thread(target=_boucle_relances, daemon=True, name="verif-relances").start()
    print("[verif] relances armées : une fois par alerte sans décision depuis 48 h", flush=True)
    return True


# ─── La page web ──────────────────────────────────────────────────────────
PAGE_HTML = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Vérification __MARQUE__</title>__ICONE__
<style>
:root{--fond:#0b0b10;--carte:#15151d;--bord:#26263a;--texte:#e8e8f0;--gris:#9a9ab0;--bleu:#5865f2;--vert:#22c55e;--orange:#f59e0b;--rouge:#ef4444}
*{box-sizing:border-box}body{margin:0;background:var(--fond);color:var(--texte);font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center;padding:16px}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:16px;padding:26px;max-width:440px;width:100%}
h1{font-size:20px;margin:0 0 8px}p{color:var(--gris);margin:8px 0}
button{width:100%;margin-top:16px;padding:14px;border:0;border-radius:10px;background:var(--bleu);color:#fff;font-weight:700;font-size:15px;cursor:pointer}
button:disabled{opacity:.6}.res{margin-top:16px;padding:12px;border-radius:10px;display:none;font-weight:600}
.ok{background:rgba(34,197,94,.12);color:var(--vert)}.attente{background:rgba(245,158,11,.12);color:var(--orange)}
.bloque,.erreur{background:rgba(239,68,68,.12);color:var(--rouge)}.petit{font-size:12px}
.piege{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
.champ{display:block;margin-top:14px;font-size:13px;color:var(--gris)}
.champ input{display:block;width:100%;margin-top:6px;padding:12px;border-radius:10px;border:1px solid var(--bord);background:var(--fond);color:var(--texte);font-size:16px}
</style></head><body><div class="carte">
<h1>🔐 Vérification __MARQUE__</h1>
<p>Pour protéger le serveur contre les faux comptes et la fraude, on vérifie ta connexion avant de t'ouvrir l'accès.</p>
<p class="petit">En continuant, tu acceptes que soient relevés <b>ton numéro de téléphone, ton adresse IP, ton pays, ta ville approximative, ton opérateur et une empreinte technique de ton appareil</b>, uniquement pour détecter la fraude et les doubles comptes. Elles sont visibles par l'équipe __MARQUE__ seulement. Le fichier de vérification est purgé au bout de 90 jours ; les alertes transmises à l'équipe sur Discord sont conservées.</p>
<div class="piege"><label>Site web<input id="site_web" tabindex="-1" autocomplete="off"></label></div>
<label class="champ">Ton numéro de téléphone (WhatsApp), avec l'indicatif
<input id="tel" type="tel" inputmode="tel" autocomplete="tel" placeholder="+229 01 23 45 67 89" maxlength="24"></label>
<button id="go">Lancer la vérification</button>
<div id="res" class="res"></div>
</div>
<script>
(function(){
  var t0 = Date.now() / 1000;
  function h(s){ var x = 0; for (var i = 0; i < s.length; i++){ x = ((x << 5) - x + s.charCodeAt(i)) | 0; } return (x >>> 0).toString(16); }
  function canvas(){ try { var c = document.createElement('canvas'); c.width = 240; c.height = 60; var g = c.getContext('2d');
    g.textBaseline = 'top'; g.font = '16px Arial'; g.fillStyle = '#f60'; g.fillRect(100, 1, 62, 20);
    g.fillStyle = '#069'; g.fillText('YouLab verif \\u2728 123', 2, 15); g.fillStyle = 'rgba(102,204,0,.7)'; g.fillText('YouLab verif \\u2728 123', 4, 17);
    return h(c.toDataURL()); } catch (e) { return ''; } }
  function webgl(){ try { var c = document.createElement('canvas'); var g = c.getContext('webgl'); if (!g) return '';
    var e = g.getExtension('WEBGL_debug_renderer_info'); return e ? (g.getParameter(e.UNMASKED_VENDOR_WEBGL) + '|' + g.getParameter(e.UNMASKED_RENDERER_WEBGL)) : ''; } catch (e) { return ''; } }
  function appareil(){ try { var k = 'yl_appareil'; var v = localStorage.getItem(k);
    if (!v) { v = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)); localStorage.setItem(k, v); } return v; } catch (e) { return ''; } }
  var bouton = document.getElementById('go'), res = document.getElementById('res');
  bouton.onclick = function(){
    var tel = (document.getElementById('tel').value || '').replace(/[\\s.\\-()\\/\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069\\ufeff\\u2010-\\u2015]/g, '');
    if (tel.indexOf('00') === 0) { tel = '+' + tel.slice(2); }
    if (!/^\\+[1-9]\\d{7,14}$/.test(tel)) {
      res.className = 'res erreur'; res.style.display = 'block';
      res.textContent = "Écris ton numéro avec l'indicatif : +229… (Bénin) ou +261… (Madagascar).";
      return;
    }
    bouton.disabled = true; bouton.textContent = 'Vérification en cours…';
    var d = {
      t0: t0, duree: performance.now() / 1000, site_web: document.getElementById('site_web').value,
      canvas: canvas(), webgl: webgl(), ecran: screen.width + 'x' + screen.height + 'x' + (screen.colorDepth || ''),
      plateforme: navigator.platform || '', coeurs: navigator.hardwareConcurrency || '', memoire: navigator.deviceMemory || '',
      fuseau: (Intl.DateTimeFormat().resolvedOptions().timeZone || ''), langues: (navigator.languages || [navigator.language]).join(','),
      ua: navigator.userAgent, appareil: appareil(), telephone: tel
    };
    fetch(location.pathname, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) })
      .then(function(r){ return r.json(); })
      .then(function(j){ res.className = 'res ' + (j.etat || 'erreur'); res.textContent = j.message || 'Erreur'; res.style.display = 'block';
        if (j.etat === 'erreur') { bouton.disabled = false; bouton.textContent = 'Réessayer'; } else { bouton.style.display = 'none'; } })
      .catch(function(){ res.className = 'res erreur'; res.textContent = 'Connexion impossible. Réessaie.'; res.style.display = 'block';
        bouton.disabled = false; bouton.textContent = 'Réessayer'; });
  };
})();
</script></body></html>"""


# À l'import : aucun démon du site n'appelle ce module à heure fixe, et le
# processus du bot l'importe dès le premier clic ou le premier tour du podium.
armer_relances()


# Agency VA INSTAGRAM (23/10/2026) : la bienvenue d'un membre validé est la
# carte de Twitter (photo, premiers pas, espace personnel), postée par
# agency_accueil — comme Twitter et Threads passent par leur module d'accueil.
# Enveloppe : le corps de poster_bienvenue est réécrit par des patchs du VPS.
_poster_bienvenue_commun = poster_bienvenue


def poster_bienvenue(uid: str, cfg: Optional[Dict[str, Any]] = None) -> str:   # noqa: F811
    cfg = cfg or serveur()
    if str((cfg or {}).get("id") or "") == AGENCY_IG_ID:
        import agency_accueil
        return agency_accueil.bienvenue(str(uid))
    return _poster_bienvenue_commun(uid, cfg)


# ─── TRUST (24/10/2026) ───────────────────────────────────────────────────
# Le propriétaire a renommé les trois serveurs : TRUST TWITTER, TRUST
# THREADS, TRUST INSTAGRAM (« oui, passe en TRUST partout »). Les textes du
# bot y disaient encore « YouLab Twitter », « Agency VA INSTAGRAM », « YouLab
# Agency », « YouLab • … » — dans git ET dans les fichiers du VPS hors git
# (twitter_accueil, threads_accueil, entretien_visuel), sous des patchs qu'on
# ne réécrit pas. Un seul point de passage : tout ce que Luigi, Bowser et
# Wario ÉCRIVENT sur ces trois serveurs passe ici et prend le nom TRUST. Va IG
# garde YouLab.
SERVEURS_TRUST = {TWITTER_ID, THREADS_ID, AGENCY_IG_ID, POLE_TWITTER_FR_ID}
_TRUST = (("YouLab Agency", "TRUST Instagram"), ("Agency VA INSTAGRAM", "TRUST INSTAGRAM"),
          ("YOULAB", "TRUST"), ("YouLab", "TRUST"))
# Le serveur de recrutement (Entretien) devient « TRUST Agency » le 07/11/2026
# (propriétaire : « remplacer systématiquement le nom YouLab par TRUST
# Agency »). Même point de passage : vérification, bienvenues, annonces des
# entretiens et parrainage (fichiers du VPS hors git compris) y écrivent tous
# par api().
SERVEURS_TRUST_AGENCY = {GUILD_ID}
_TRUST_AGENCY = (("YouLab - Entretien", "TRUST Agency - Entretien"),
                 # « dans l'agence TRUST Agency » se lisait deux fois
                 ("dans l'agence YouLab", "chez TRUST Agency"), ("dans l’agence YouLab", "chez TRUST Agency"),
                 ("l'agence YouLab", "TRUST Agency"), ("l’agence YouLab", "TRUST Agency"),
                 ("YOULAB", "TRUST AGENCY"), ("YouLab", "TRUST Agency"))


def en_trust(x: Any, table: Tuple[Tuple[str, str], ...] = _TRUST) -> Any:
    """`x` (texte, ou JSON d'un message) aux noms TRUST (ou de `table`)."""
    if isinstance(x, str):
        for avant, apres in table:
            x = x.replace(avant, apres)
        return x
    if isinstance(x, list):
        return [en_trust(y, table) for y in x]
    if isinstance(x, dict):
        return {k: en_trust(v, table) for k, v in x.items()}
    return x


def _serveur_vise(chemin: str, gid: Optional[str]) -> str:
    """Le serveur où l'appel écrit : donné, courant, dans le chemin, ou celui
    du salon (cache seulement : aucun appel de plus)."""
    if gid:
        return str(gid)
    if _SERVEUR_COURANT.get():
        return str(_SERVEUR_COURANT.get())
    m = _RE_GUILDE.match(chemin)
    if m:
        return m.group(1)
    m = re.match(r"/channels/(\d+)", chemin)
    return str(_SALON_SERVEUR.get(m.group(1)) or "") if m else ""


_api_sans_trust = api


def api(methode: str, chemin: str, **kw) -> Tuple[int, Any]:   # noqa: F811
    vise = _serveur_vise(chemin, kw.get("gid")) if methode in ("POST", "PATCH", "PUT") else ""
    table = _TRUST if vise in SERVEURS_TRUST else _TRUST_AGENCY if vise in SERVEURS_TRUST_AGENCY else None
    if table:
        if isinstance(kw.get("json"), (dict, list)):
            kw["json"] = en_trust(kw["json"], table)
        data = kw.get("data")
        if isinstance(data, dict) and isinstance(data.get("payload_json"), str):
            kw["data"] = dict(data, payload_json=en_trust(data["payload_json"], table))
    return _api_sans_trust(methode, chemin, **kw)


def table_marque(gid: Optional[str]) -> Optional[Tuple[Tuple[str, str], ...]]:
    """Les noms à mettre sur ce serveur : TRUST, TRUST Agency, ou None
    (Va IG garde YouLab). La même règle que les messages du bot (api())."""
    gid = str(gid or "")
    return _TRUST if gid in SERVEURS_TRUST else _TRUST_AGENCY if gid in SERVEURS_TRUST_AGENCY else None


_serveur_avec_staff = serveur


def serveur(gid: Optional[str] = None) -> Optional[Dict[str, Any]]:   # noqa: F811
    """serveur(), sans ✅┃entrées ni 🚩┃suspicions pour Entretien.

    08/11/2026, propriétaire : plus de vérification sur Entretien (« tout le
    monde est vérifié instantanément », entretien_ouvert), ces deux salons
    supprimés. ⏳┃en-attente reste, renommé 🎙️┃candidat-en-vocal : Peach y
    prévient les managers d'un candidat dans le vocal (salon_attente).
    Posée en enveloppe : un patch du VPS (zzzz-entretien-manuel) réécrit les
    lignes de la configuration d'Entretien, les toucher le ferait tomber.

    Même jour, plus tard : le propriétaire fait SUPPRIMER ✅・membres-vérifiés,
    le salon des bienvenues (SALON_BIENVENUE). Sans salon, poster_bienvenue ne
    poste rien ; sinon chaque « Vérifier » d'un manager tentait un POST vers un
    salon disparu (404)."""
    c = _serveur_avec_staff(gid)
    if c and str(c.get("id")) == GUILD_ID:
        c = dict(c, salon_entrees="", salon_suspicions="", salon_bienvenue="")
    return c


def page_html(gid: Optional[str] = None) -> str:
    """La page de vérification au nom du serveur du lien (07/11/2026,
    propriétaire : « enlève youl4b du titre des pages, mets trust »). Seuls
    le titre, l'en-tête et la mention de l'équipe changent : le texte que le
    script dessine pour l'empreinte (« YouLab verif ») reste le même partout,
    sinon les empreintes d'avant ne se compareraient plus à celles d'après."""
    gid = str(gid or "")
    if gid in SERVEURS_TRUST:
        return PAGE_HTML.replace("__MARQUE__", "TRUST").replace("__ICONE__", domaines.ICONE_LIEN)
    if gid in SERVEURS_TRUST_AGENCY:
        return PAGE_HTML.replace("__MARQUE__", "TRUST Agency").replace("__ICONE__", domaines.ICONE_LIEN)
    return PAGE_HTML.replace("__MARQUE__", "YouLab").replace("__ICONE__", "")
