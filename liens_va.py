"""Le lien d'un VA : un tracking link MyPuls, et le lien GetMySocial dessus.

Un VA a besoin d'une adresse à poster sur Twitter. Cette adresse doit être à
LUI SEUL, sinon rien ne marche : le podium ne saurait plus qui a amené quel
clic, et MyPuls ne saurait plus quel abonné vient de qui.

La chaîne, dans cet ordre, et l'ordre compte :

1. MyPuls crée le tracking link. C'est lui qui fabrique le code (« c112 ») et
   l'adresse « onlyfans.com/<modèle>/c112 ». L'API publique ne sait que LIRE —
   la création vit dans l'interface, on passe donc par la session à cookies,
   comme le fait déjà le rafraîchissement des pushs.
2. GetMySocial crée le lien court qui pointe dessus, nommé « va_@pseudo », dans
   l'espace des VA. C'est ce lien-là que compte le podium.

MYPULS NE SAIT PAS SUPPRIMER UN TRACKING LINK. Aucune route de suppression
n'existe dans son interface. Un lien créé par erreur reste là pour toujours :
d'où le garde-fou d'unicité — on refuse plutôt que de créer un doublon — et le
refus net quand la configuration manque, plutôt que de deviner une modèle.
"""
from __future__ import annotations

import copy
import json
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, Optional

import contextlib as _contextlib

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
CONFIG_FICHIER = DATA_DIR / "liens_va_config.json"
ETAT_FICHIER = DATA_DIR / "liens_va.json"

EQUIPE_VA = "tm_6ab46ebb11a0232c11211b1a"     # EMY TWITTER
TWITTER_ID = "1445108485090971710"
THREADS_ID = "1498948161039896586"

# YouLab THREADS a SON espace : ranger ses liens dans EMY TWITTER les
# melangerait aux liens Twitter, dans le podium comme dans la paie.
# Proprietaire, 13/10/2026 : « pour Threads c'est pas avec un lien de
# tracking, faut juste dupliquer le lien de VA Threads » — emythreads, l'A/B
# seren/emy 50/50. Le duplicata garde l'A/B (verifie : 13 seren / 17 emy sur
# 30 visiteurs). Surchargeable par la cle « threads » de liens_va_config.json.
# « sans_prenom » : l'adresse du lien ne porte aucun prénom (mots_sans_prenom).
ESPACE_THREADS = {"equipe": "tm_6ab51e03b299b7e3ba6ff7bf",      # EMY THREADS
                  "gabarit": "lnk_6acdd0a53fb996c565a47e90",    # getmysocial.com/emythreads
                  "sans_prenom": True, "plateforme": "Threads",
                  # la copie temporaire d'une variante part d'ici, pas du
                  # gabarit : emythreads porte lui-même un A/B, emythreadsb
                  # (Emy, deeplink Threads) n'en a pas
                  "source_variante": "lnk_6acdd2c93fb996c565a48982",
                  # l'espace n'a QUE les groupes des managers (synchroniser,
                  # étape 3) : « de base y avait 2 groupes et c'est tout »
                  "groupes_managers_seuls": True}

# Twitter, 14/10/2026 : le meme 50/50 que emythreads, mais chaque moitie au
# tracking du VA. Proprietaire : « exactement le meme lien juste pour Twitter,
# le mec il a son tracking link », puis « avec 2 tracking links, un pour Emy et
# un pour Seren ». Le lien garde son tracking Emy (creator_id de la config) ;
# `poids` % des visiteurs partent sur SON tracking Seren (poser_variante).
# Surchargeable par la cle « variante » de liens_va_config.json ; {} ou false
# l'eteint pour les liens a venir.
# Proprietaire, 29/10/2026 : « on m'a demande que ce soit 2/3 […] 66.7 pour
# Lia, et le reste Seren ». GetMySocial prend les decimales (relu 66.7 / 33.3) :
# le poids n'est plus arrondi en entier.
VARIANTE_TWITTER = {"modele": "Seren", "creator_id": 3867, "poids": 33.3}

# Propriétaire, 01/11/2026 : « 30 % des liens sans tracking, sur la page de
# base », « 2/3 et 1/3 comme d'hab ». L'A/B d'un lien de VA a quatre branches :
# le tracking du VA chez la model du lien (controle), son tracking Seren
# (variante), et deux pages de base SANS tracking, « Base Lia » et « Base
# Seren » (copies figées des comptes OnlyFans) — 46,7 + 20 = 66,7 pour la
# model, 23,3 + 10 = 33,3 pour Seren, 30 % sans tracking. Posé à la main ce
# jour-là sur les 54 liens des trois TRUST (relus chez GetMySocial), puis par
# poser_bases sur chaque lien créé ou réparé. Surchargeable par la clé
# « sans_tracking » de liens_va_config.json ; {} ou false : les liens restent
# à deux branches, comme avant.
SANS_TRACKING = {"controle": 46.7, "variante": 23.3, "base_modele": 20, "base_variante": 10}

# Agency VA INSTAGRAM (22/10/2026), « comme Twitter » : espace EMY IG (« MIG »
# à l'oral), tracking MyPuls chez Emy au nom du VA, 100 % Emy, jamais de
# variante. D'abord un lien direct (« pour le moment mets juste le lien
# direct »), puis, le 23/10 : « mets la landing de base, comme dans Youl4b le
# retour de Jessye » — la page « Emy ♡ » de JESSY LE RETOUR (template arthur),
# copiée, son bouton OnlyFans vers le tracking du VA (_poser_tracking). Le
# gabarit vit DANS EMY IG (« emyigbase », recopie à l'identique d'une landing
# de JESSY LE RETOUR, bouton vers le profil d'Emy) : GetMySocial refuse de
# copier un lien d'une autre équipe (« link_not_in_team », constaté le 23/10).
# Sans gabarit, le lien direct revient. Surchargeable par la clé « agency_ig »
# de liens_va_config.json.
AGENCY_IG_ID = "1488331963575177247"
ESPACE_AGENCY_IG = {"equipe": "tm_6ada83b07218da6450e65862",      # EMY IG
                    # « emyigbase » : la page Emy ♡ de JESSY LE RETOUR, dans EMY IG
                    "gabarit": "lnk_6ada9ed9cf84f313d19d14ae", "landing": True,
                    "direct": True,
                    "sans_prenom": True, "plateforme": "Instagram",
                    # le lien est ouvert depuis Instagram : sortir de son
                    # navigateur intégré dès la page chargée, comme les liens
                    # de Threads (propriétaire, 23/10/2026 : « active le deeplink »)
                    "deeplink": "pageload",
                    # la moitié Seren (24/10/2026) : copie de « emyigserenbase »,
                    # lien direct d'EMY IG vers onlyfans.com/seren.vale, sa
                    # destination remplacée par le tracking Seren du VA
                    "source_variante": "lnk_6adc91b2c2f08bda9012135f"}

# Les serveurs Discord dont les VA ont un lien GetMySocial (voir espace()).
SERVEURS = {TWITTER_ID, THREADS_ID, AGENCY_IG_ID}

# Un lien GetMySocial est lu par des gens sur Twitter : il doit ressembler au
# compte, pas a une reference interne. D'ou des mots doux plutot qu'un tirage
# au hasard. La base vient de la modele (« emy »), le reste de cette liste.
MOTS_DOUX = ("cute", "lovee", "baby", "angel", "honey", "sweet", "bby", "doll",
             "cherry", "peachy", "bunny", "kitty", "candy", "lovely", "sugar",
             "dreamy", "starr", "pearl", "cutie", "babe", "kisses", "sweetie",
             "princess", "lil", "berry", "bloom", "glow", "velvet", "coco")


def mots_doux(base: str, essai: int = 0) -> str:
    """« emycute », « emylovee »… Un shortcode qui a l'air d'un vrai compte.

    Au-dela de la liste, on recommence avec un chiffre : « emycute2 ». Mieux
    vaut un chiffre qu'un tirage illisible — le lien se lit a voix haute.
    """
    base = re.sub(r"[^a-z0-9]+", "", str(base or "emy").lower())[:12] or "emy"
    mot = MOTS_DOUX[essai % len(MOTS_DOUX)]
    tour = essai // len(MOTS_DOUX)
    return f"{base}{mot}" + (str(tour + 1) if tour else "")


#: Les mots doux de Threads : ceux qui se lisent bien avec deux y (« angelyy »,
#: « cherryy »). Pas « lovee », « sweetie », « kisses », « princess » :
#: « loveeyy », « kissesyy » ne ressemblent plus à un compte. Une longueur
#: (25) première avec les pas de mots_sans_prenom (7 et 37).
MOTS_THREADS = ("angel", "cute", "baby", "honey", "sweet", "doll", "cherry", "peachy",
                "bunny", "kitty", "candy", "lovely", "sugar", "dreamy", "starr", "pearl",
                "babe", "lil", "berry", "bloom", "glow", "velvet", "coco", "bby", "cutie")


def _deux_y(mot: str) -> str:
    """« angel » → « angelyy », « honey » → « honeyy » : deux y à la fin."""
    return mot + ("y" if mot.endswith("y") else "yy")


#: Essais d'adresse avant d'abandonner. Les adresses GetMySocial sont communes
#: à tous les comptes : le 15/10/2026, pour le VA 71, les douze premiers mots
#: seuls (« velvetyy », « honeyy », « candyy »…) étaient TOUS pris, et la
#: création comme le renommage abandonnaient. Après les 25 mots seuls viennent
#: les paires (« angelpearlyy »), presque toujours libres.
ESSAIS_ADRESSE = 60


def mots_sans_prenom(graine: str, essai: int = 0) -> str:
    """« angelyy », « cuteyy », « bunnyy »… Une adresse SANS prénom (Threads).

    Propriétaire, 13/10/2026, pour Threads : « il ne doit pas y avoir de emy,
    ça doit être sans nom », « genre angel, vraiment sans prénom » — le
    premier lien créé était sorti « emyangel » —, puis « tu peux mettre genre
    deux y à la fin ». Un mot doux et deux y. Les adresses GetMySocial sont
    communes à tous les comptes : un mot seul est presque toujours pris
    (« cute », « baby » : 403), avec deux y bien moins (« angelyy »,
    « cuteyy », « bunnyy » libres le 13/10 ; « honeyy », « dollyy » pris).
    Chaque mot de MOTS_THREADS une fois, puis deux mots doux et deux y, jamais le
    même deux fois. Le point de départ dépend du lien (`graine`, son nom) :
    deux VA qui créent leur lien n'usent pas leurs essais sur les mêmes noms.
    """
    n = len(MOTS_THREADS)
    h = int(hashlib.md5(str(graine or "").encode("utf-8")).hexdigest(), 16)
    if essai < n:
        # 7 est premier avec la longueur de la liste : chaque mot passe une fois
        return _deux_y(MOTS_THREADS[(h + essai * 7) % n])
    # puis les paires (a, b), a != b ; un pas premier avec leur nombre les
    # parcourt sans retomber deux fois sur la même
    i = (h + (essai - n) * 37) % (n * (n - 1))
    a, b = divmod(i, n - 1)
    if b >= a:
        b += 1
    return _deux_y(MOTS_THREADS[a] + MOTS_THREADS[b])


def _lire(chemin: Path, defaut):
    try:
        return safe_json.load(chemin, default=defaut) or defaut
    except Exception:
        return defaut


def config() -> Dict[str, Any]:
    """{creator_id, modele, equipe, gabarit} — ce qu'il faut savoir avant de créer."""
    return _lire(CONFIG_FICHIER, {})


def _etat() -> Dict[str, Any]:
    return _lire(ETAT_FICHIER, {})


_ETAT_DU_DISQUE = _etat     # voir lien_de


class RegistreNonEcrit(OSError):
    """Le registre des liens n'a pas pu être écrit (disque plein, droits)."""


# Un seul « lire, modifier, écrire » à la fois sur liens_va.json : il est
# réécrit en entier, par la synchro, les reprises et les créations, chacune
# dans son fil. Jamais tenu pendant un appel à GetMySocial ou à MyPuls.
_REGISTRE_VERROU = __import__("threading").RLock()


def _registre_sous_verrou(f):
    def tenu(*a, **k):
        with _REGISTRE_VERROU:
            return f(*a, **k)
    tenu.__name__, tenu.__doc__ = f.__name__, f.__doc__
    return tenu


def _ecrire(d: Dict[str, Any]) -> None:
    # safe_json rend False sans lever : jeté, un lien créé pour de bon chez
    # GetMySocial et MyPuls passait pour noté, puis se refaisait en double
    if not safe_json.write_text(ETAT_FICHIER, json.dumps(d, ensure_ascii=False, indent=2)):
        raise RegistreNonEcrit(f"{ETAT_FICHIER.name} non écrit")


def _cree_mais_pas_note(url: str, tracking: str) -> Dict[str, Any]:
    """Le lien existe, le registre ne le sait pas : le manager doit le lire,
    avec l'adresse, sinon il reclique et en crée un second."""
    print(f"[lien] ALERTE : {url} créé mais absent du registre ({ETAT_FICHIER.name} non écrit)",
          flush=True)
    return {"ok": False, "tracking": tracking,
            "erreur": f"le lien {url} est créé, mais le site n'a pas pu le noter (disque plein ?). "
                      "Ne reclique pas, ça en créerait un deuxième : préviens l'admin."}


def mypuls_actif() -> bool:
    """La création du tracking link chez MyPuls est-elle autorisée ?

    Fermée par défaut, et par choix : MyPuls ne sait pas supprimer un tracking
    link. Tant que l'interrupteur est fermé, on ne crée que le lien
    GetMySocial, qui se défait, lui.
    """
    return bool(config().get("mypuls_actif"))


def espace(gid: str = "") -> Dict[str, Any]:
    """Où vivent les liens des VA de ce serveur, et comment on les fabrique :
    {equipe, gabarit, base_shortcode, plateforme, tracking}.

    Un seul endroit qui le décide : créer, couper, supprimer et ranger lisent
    tous ici — deux tables auraient fini par envoyer un lien Threads chez
    Twitter. « tracking » : un tracking link MyPuls avant le lien (Twitter,
    quand l'interrupteur est ouvert) ; jamais sur Threads. « variante » : le
    50/50 vers une autre modèle, chacune à son tracking (Twitter) ; None sans
    tracking — une moitié sans tracking ne serait rattachée à personne.
    """
    c = config()
    # Threads : ses trackings par VA (Emy + Seren, comme Twitter) s'ouvrent
    # par la clé « threads » : {"tracking": true} de la config. La logique vit
    # dans un patch local du VPS (99-threads-mypuls-20261015, 15/10/2026) :
    # ces lignes restent telles quelles pour qu'il s'applique encore.
    if str(gid) == THREADS_ID:
        sur = c.get("threads") if isinstance(c.get("threads"), dict) else {}
        e = dict(ESPACE_THREADS, **{k: v for k, v in sur.items() if v})
        e["tracking"] = False
        e["variante"] = None
        return e
    v = c.get("variante", VARIANTE_TWITTER)
    v = dict(VARIANTE_TWITTER, **v) if isinstance(v, dict) and v else (
        dict(VARIANTE_TWITTER) if v is True else None)
    return {"equipe": str(c.get("equipe") or EQUIPE_VA),
            "gabarit": str(c.get("gabarit") or ""),
            "base_shortcode": str(c.get("base_shortcode") or c.get("modele") or "emy"),
            "plateforme": "Twitter", "tracking": mypuls_actif(),
            # Proprietaire, 14/10/2026, une fois le 50/50 Emy / Seren pose :
            # « pour les noms des liens GMS ca doit pas avoir de nom ». Comme
            # Threads : « angelyy », plus « emycute » — le lien mene aussi chez
            # Seren. Les liens deja postes gardent leur adresse (la changer
            # casserait ce que le VA a mis sur Twitter). Cle « sans_prenom » :
            # false pour revenir a « emy » + mot doux.
            "sans_prenom": bool(c.get("sans_prenom", True)),
            "variante": v if mypuls_actif() else None}


def manque(gid: str = "") -> str:
    """Ce qui empêche de créer un lien aujourd'hui, en une phrase. « » si tout va."""
    c = config()
    e = espace(gid)
    if e["tracking"] and not c.get("creator_id"):
        return ("aucune créatrice choisie : le tracking link serait créé chez "
                "n'importe qui. À poser dans data/liens_va_config.json "
                "(creator_id, modele).")
    if e.get("direct") and not e.get("gabarit"):
        # lien direct (Agency) : il n'a de sens que vers SON tracking
        return "" if e["tracking"] else ("suivi MyPuls fermé : un lien direct sans "
                                         "tracking ne serait rattaché à personne.")
    if not e.get("gabarit"):
        return ("aucun lien gabarit GetMySocial pour l'espace des VA : la "
                "création copie un lien existant (boutons, pixels, design). "
                "À poser dans data/liens_va_config.json (gabarit).")
    return ""


# ─── MyPuls : le tracking link ───────────────────────────────────────────
def creer_tracking(nom: str, creator_id: Optional[int] = None) -> Dict[str, Any]:
    """Crée un tracking link chez MyPuls. Rend {ok, url, code, erreur}.

    Le lien est créé pour la créatrice SÉLECTIONNÉE : on bascule d'abord, sinon
    il atterrit chez la précédente — et on ne peut pas l'effacer ensuite.
    """
    import mypuls
    cid = int(creator_id or config().get("creator_id") or 0)
    if not cid:
        return {"ok": False, "refuse": True, "erreur": "aucune créatrice choisie"}
    nom = str(nom or "").strip()[:60]
    if not nom:
        return {"ok": False, "refuse": True, "erreur": "nom vide"}

    s = mypuls._make_session()
    if s is None:
        return {"ok": False, "refuse": True, "erreur": "session MyPuls indisponible (cookies)"}
    try:
        s.get(f"{mypuls.BASE_URL}/switch-creator/{cid}?from=app_pushs",
              timeout=mypuls.TIMEOUT, allow_redirects=True)
        page = s.get(f"{mypuls.BASE_URL}/tracking-stats/", timeout=mypuls.TIMEOUT)
        jeton = ""
        m = re.search(r'<meta name="csrf-token" content="([^"]+)"', page.text)
        if m:
            jeton = m.group(1)
        avant = {l["code"] for l in _tracking_de(s, page.text)}
        r = s.post(f"{mypuls.BASE_URL}/tracking-stats/create",
                   data={"name": nom, "_token": jeton},
                   headers={"X-CSRF-TOKEN": jeton,
                            "X-Requested-With": "XMLHttpRequest",
                            "Accept": "application/json"},
                   timeout=mypuls.TIMEOUT)
        mypuls._save_rotated_cookies(s)
        if r.status_code != 200:
            # LA RAISON, pas seulement le code : le tracking MYM d'Amelia
            # revenait « HTTP 400 » (03/10/2026) sans rien pour savoir quoi
            # changer, et la session MyPuls n'existe que sur le VPS.
            return {"ok": False, "refuse": True,
                    "erreur": f"MyPuls a refusé (HTTP {r.status_code}) : {_raison_refus(r)}"}
        try:
            rep = r.json()
        except Exception:
            return {"ok": False, "erreur": "MyPuls a répondu autre chose que du JSON "
                                           "(session expirée ?)"}
        if not rep.get("success"):
            return {"ok": False, "refuse": True, "erreur": str(rep.get("message") or "refus MyPuls")[:140]}

        # MyPuls ne rend pas toujours le lien créé : on relit la page et on
        # prend celui qui n'y était pas. Deviner le code (« le dernier + 1 »)
        # donnerait une adresse qui n'existe pas.
        page2 = s.get(f"{mypuls.BASE_URL}/tracking-stats/", timeout=mypuls.TIMEOUT)
        neufs = [l for l in _tracking_de(s, page2.text) if l["code"] not in avant]
        vise = [l for l in neufs if l["nom"] == nom] or neufs
        if not vise:
            # l'adresse dans la reponse de creation, si MyPuls la donne
            dedans = _adresse_dans(rep)
            if dedans:
                return {"ok": True, "url": dedans, "code": "", "erreur": ""}
            return {"ok": False, "reponse": rep,
                    "erreur": "créé, mais introuvable à la relecture — à vérifier à la main dans MyPuls"}
        return {"ok": True, "url": vise[0]["url"], "code": vise[0]["code"], "erreur": ""}
    except Exception as e:
        return {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:120]}"}


def _tracking_existant(nom: str, creator_id: int) -> Optional[Dict[str, Any]]:
    """{url, code} du tracking déjà nommé `nom` chez cette créatrice (API
    MyPuls, toutes ses pages), None s'il n'y en a pas ou si l'API se tait."""
    try:
        import mypuls
        for page in range(1, 6):
            res = mypuls.api_get("tracking-links", {"per_page": 500, "page": page})
            if not res.get("ok"):
                return None
            d = res.get("data")
            items = d.get("data") if isinstance(d, dict) else d
            items = [it for it in (items or []) if isinstance(it, dict)]
            for it in items:
                if (str(it.get("creator_id")) == str(int(creator_id))
                        and str(it.get("name") or "").strip() == nom and it.get("url")):
                    return {"url": str(it["url"]), "code": str(it.get("code") or "")}
            if len(items) < 500:
                break
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] recherche du tracking « {nom} » : {type(e).__name__}: {e}", flush=True)
    return None


def _creer_ou_reprendre(nom: str, creator_id: Optional[int] = None) -> Dict[str, Any]:
    """Le tracking `nom` chez cette créatrice : celui qui existe déjà, sinon un
    neuf. MyPuls ne supprime rien : un essai raté après la création (VA 75 et
    76, 15/10/2026 : « créé, mais introuvable à la relecture ») laissait un
    tracking au nom du VA ; le clic suivant en créait un second, à vie."""
    cid = int(creator_id or config().get("creator_id") or 0)
    if cid:
        ex = _tracking_existant(nom, cid)
        if ex:
            print(f"[lien] tracking « {nom} » déjà chez MyPuls ({ex['url']}) : repris", flush=True)
            return {"ok": True, "url": ex["url"], "code": ex["code"], "repris": True, "erreur": ""}
    return creer_tracking(nom, creator_id) if creator_id else creer_tracking(nom)


def _raison_refus(r) -> str:
    """Le message d'une reponse MyPuls en erreur (JSON Laravel : message +
    errors par champ), sinon le debut du texte brut."""
    try:
        d = r.json()
        if isinstance(d, dict):
            morceaux = [str(d.get("message") or "")]
            for champ, msgs in (d.get("errors") or {}).items():
                morceaux.append(f"{champ}: {' '.join(map(str, msgs)) if isinstance(msgs, list) else msgs}")
            txt = " | ".join(m for m in morceaux if m)
            if txt:
                return txt[:300]
    except Exception:                                        # noqa: BLE001
        pass
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text or ""))[:300] or "réponse vide"


def _adresse_dans(o) -> str:
    """Une adresse OnlyFans / MYM n'importe ou dans une reponse JSON."""
    if isinstance(o, str):
        return o if re.match(r"https?://(www\.)?(onlyfans\.com|mym\.(fans|me))/", o) else ""
    vals = o.values() if isinstance(o, dict) else (o if isinstance(o, list) else [])
    for v in vals:
        a = _adresse_dans(v)
        if a:
            return a
    return ""


def _tracking_de(session, html: str):
    """Les tracking links lus dans la page : [{code, nom, url}]. Les adresses
    MYM aussi (le 03/10/2026, un tracking MYM cree etait « introuvable a la
    relecture » : seules les adresses OnlyFans etaient lues) -- leur code est
    l'adresse entiere, la comparaison avant/apres ne garde que la nouvelle."""
    out, vus = [], set()
    # LE NOM DE CHAQUE TRACKING, lu sur sa ligne du tableau
    # (<tr id="row-link-N"> … <div class="fw-bold">NOM</div> … l'adresse).
    # Il restait vide : depuis la garde du 15/10/2026 (patch local du VPS,
    # 99-z-tracking-creator-guard), qui ne retient plus que le tracking AU BON
    # NOM, chaque création « créé, mais introuvable à la relecture » — le
    # tracking existait chez MyPuls (VA 75 c83, VA 76 c84), le lien jamais.
    import html as _html
    for r in re.finditer(r'<tr id="row-link-\d+"(.*?)</tr>', html or "", re.S):
        ligne = r.group(1)
        n = re.search(r'<div class="fw-bold">\s*(.*?)\s*</div>', ligne, re.S)
        nom = _html.unescape(re.sub(r"<[^>]+>", "", n.group(1))).strip() if n else ""
        o = re.search(r'https://onlyfans\.com/([A-Za-z0-9._-]+)/(c\d+)', ligne)
        if o and o.group(2) not in vus:
            vus.add(o.group(2))
            out.append({"code": o.group(2), "nom": nom, "url": o.group(0)})
            continue
        y = re.search(r'https?://(?:www\.)?mym\.(?:fans|me)/[A-Za-z0-9._~/?=&%-]+', ligne)
        if y:
            url = y.group(0).rstrip("/.&?")
            if url not in vus:
                vus.add(url)
                out.append({"code": url, "nom": nom, "url": url})
    # ce que le tableau n'a pas donné (page d'une autre forme) : par l'adresse
    for m in re.finditer(r'https://onlyfans\.com/([A-Za-z0-9._-]+)/(c\d+)', html):
        code = m.group(2)
        if code in vus:
            continue
        vus.add(code)
        out.append({"code": code, "nom": "", "url": m.group(0)})
    for m in re.finditer(r'https?://(?:www\.)?mym\.(?:fans|me)/[A-Za-z0-9._~/?=&%-]+', html):
        url = m.group(0).rstrip("/.&?")
        if url in vus:
            continue
        vus.add(url)
        out.append({"code": url, "nom": "", "url": url})
    return out


def _sous_bascule(creer):
    """creer_tracking sous mypuls._OF_SWITCH_LOCK.

    MyPuls ne retient QU'UNE créatrice par session : une bascule d'un autre
    relevé (files OF, pushs MYM, subs MYM de subs_va) entre la nôtre et la
    création poserait le tracking chez elle — et il ne s'efface jamais.
    Posé en enveloppe, pas dans le corps : les patchs locaux du VPS
    (99-z-tracking-creator-guard) réécrivent ce corps, une ligne de plus
    dedans les ferait tomber en silence."""
    import functools

    @functools.wraps(creer)
    def enveloppe(*a, **kw):
        try:
            import mypuls
            verrou = getattr(mypuls, "_OF_SWITCH_LOCK", None) or _contextlib.nullcontext()
        except Exception:                                    # noqa: BLE001
            verrou = _contextlib.nullcontext()
        with verrou:
            return creer(*a, **kw)
    enveloppe.brut = creer
    return enveloppe


creer_tracking = _sous_bascule(creer_tracking)


# ─── GetMySocial : le lien court ─────────────────────────────────────────
def creer_gms(nom: str, url: str, gid: str = "") -> Dict[str, Any]:
    """Duplique le gabarit de l'espace du serveur vers un lien neuf.

    Le duplicata garde les boutons, les pixels, l'A/B et le design du gabarit,
    et reste dans le meme espace : seul le nom change, et la destination
    quand `url` est donnee (« » : celle du gabarit, voulu sur Threads).
    """
    import gms
    e = espace(gid)
    gabarit = str(e.get("gabarit") or "")
    equipe = str(e.get("equipe") or EQUIPE_VA)
    base = str(e.get("base_shortcode") or "emy")
    direct = bool(e.get("direct") and not gabarit)
    if direct and not url:
        return {"ok": False, "erreur": "lien direct sans destination"}
    if not gabarit and not direct:
        return {"ok": False, "erreur": "aucun gabarit GetMySocial"}
    for essai in range(ESSAIS_ADRESSE):
        # Threads et Twitter : aucune base, aucun prénom (voir mots_sans_prenom)
        sc = mots_sans_prenom(nom, essai) if e.get("sans_prenom") else mots_doux(base, essai)
        landing = bool(e.get("landing") and gabarit)
        r = (gms.create_directlink(sc, url, nom, team_id=equipe,
                                   deeplink_mode=str(e.get("deeplink") or "")) if direct
             # une landing ne prend pas d'URL : son bouton, plus bas
             else gms.duplicate_link(gabarit, sc, nom, "" if landing else url, equipe))
        if r.get("ok"):
            lien = r.get("link") or {}
            lid = str(lien.get("id") or "")
            # sans tracking (MyPuls fermé) la page garde le bouton du gabarit,
            # le profil de la model : comme un lien direct sans URL gardait la
            # destination du sien. Sans ce « and url », la copie était coupée
            # (« lien ou tracking manquant ») et le VA n'avait pas de lien.
            if landing and url:
                pose = _poser_tracking(lid, url, nom, equipe)
                if not pose.get("ok"):
                    # la copie garde le tracking d'un autre VA (celui du
                    # gabarit) : coupée, jamais donnée — ni supprimée
                    gms.disable_link(lid)
                    return {"ok": False, "erreur": f"landing {sc} copiée mais bouton non posé "
                                                   f"({pose.get('erreur')}) : copie coupée"}
            return {"ok": True, "shortcode": sc,
                    "url": gms.adresse_du_lien(lid, sc, lien),
                    "id": lid, "erreur": ""}
        # « shortcode deja pris » est le seul echec qu'on repasse : tout le
        # reste (droits, gabarit absent) se repeterait a l'identique
        if "shortcode" not in str(r.get("error") or "").lower():
            return {"ok": False, "erreur": str(r.get("error") or "refus GetMySocial")[:140]}
    return {"ok": False, "erreur": f"{ESSAIS_ADRESSE} noms essayés, tous pris"}


#: Un bouton de la landing qui mène chez OnlyFans : celui qui reçoit le
#: tracking du VA (la page de JESSY LE RETOUR n'en a qu'un).
_RE_OF = re.compile(r"https?://(?:www\.)?onlyfans\.com/", re.I)


def _poser_tracking(lid: str, tracking: str, nom: str, equipe: str) -> Dict[str, Any]:
    """Le bouton OnlyFans d'une landing copiée vers `tracking`, relu ensuite.
    Les boutons sont renvoyés tels quels (update_link remplace tout le
    tableau), seule leur adresse change. Rend {ok, erreur}."""
    import gms
    if not (lid and tracking):
        return {"ok": False, "erreur": "lien ou tracking manquant"}
    lu = gms._call_tool("get_link", {"link_id": lid, "team_id": equipe})
    copie = lu.get("data") if lu.get("ok") else None
    if isinstance(copie, dict) and isinstance(copie.get("data"), dict) and "buttons" not in copie:
        copie = copie["data"]
    boutons = (copie or {}).get("buttons") if isinstance(copie, dict) else None
    if not boutons:
        # le texte de GetMySocial gardé : un 429 sur cette lecture comptait
        # comme un vrai refus (3 essais, place « à reprendre » 24 h)
        return {"ok": False, "erreur": "copie illisible ou sans bouton"
                + (f" ({str(lu.get('error'))[:100]})" if not lu.get("ok") and lu.get("error") else "")}
    neufs = []
    for b in boutons:
        b2 = dict(b)
        if _RE_OF.match(str(b2.get("url") or "")):
            b2["url"] = tracking
        neufs.append(b2)
    if not any(b.get("url") == tracking for b in neufs):
        return {"ok": False, "erreur": "aucun bouton OnlyFans sur la landing"}
    r = gms._call_tool("update_link", {"link_id": lid, "team_id": equipe,
                                       "display_name": nom[:60], "buttons": neufs})
    if not r.get("ok"):
        return {"ok": False, "erreur": str(r.get("error") or "update_link refusé")[:120]}
    relu = gms._call_tool("get_link", {"link_id": lid, "team_id": equipe})
    d = relu.get("data") if relu.get("ok") else None
    if isinstance(d, dict) and isinstance(d.get("data"), dict) and "buttons" not in d:
        d = d["data"]
    restes = [b.get("url") for b in ((d or {}).get("buttons") or []) if isinstance(d, dict)
              and _RE_OF.match(str(b.get("url") or "")) and b.get("url") != tracking]
    if not isinstance(d, dict) or restes:
        return {"ok": False, "erreur": f"relu : bouton(s) encore ailleurs {restes[:2]}"
                + (f" (relecture : {str(relu.get('error'))[:100]})"
                   if not relu.get("ok") and relu.get("error") else "")}
    return {"ok": True}


# ─── Les pays qui comptent ───────────────────────────────────────────────
# Propriétaire, 29/10/2026 : « dès que les mecs ne sont pas des USA,
# Australie, Canada, les pays en gros anglophones qui ont de l'argent, il faut
# que tu les renvoies vers le lien qui n'a pas de tracking link, juste le lien
# du compte de base ». Un visiteur d'ailleurs part sur le compte OnlyFans de
# la model, sans tracking : son abonnement ne compte pour aucun VA. La part
# Seren aussi : ses autres pays partent sur le compte de base de la model du
# LIEN (« juste le lien du compte de base de Lia »).
# GetMySocial n'a pas de « sinon » : on liste tous les AUTRES pays, la
# destination du lien (le tracking) reste celle des pays cibles. Vérifié le
# 29/10 sur un lien d'essai : un pays absent de la liste va à la destination,
# des deux côtés de l'A/B, et la variante copiée garde la liste de sa source.
# Sur une landing, la liste tient sur le bouton OnlyFans : posée sur la page,
# GetMySocial l'efface sans erreur. Clé « pays » de liens_va_config.json :
# {"cibles": [...]} change la liste, {} coupe la règle pour les liens à venir.
# Propriétaire, 03/11/2026 : « le Béninois et le Malgache, il a le lien de
# tracking, comme le mec US », sur les trois TRUST — prévenu qu'un abonnement
# pris depuis là par le VA ou ses proches comptera dans sa paie.
PAYS_CIBLES = ("US", "CA", "AU", "GB", "NZ", "IE", "BJ", "MG")
# Propriétaire, 11/11/2026 : « maintenant bloque plus les clics ni rien de
# bizarre du coup pour Twitter, Threads et IG ». Le compte OnlyFans de Lia
# bloque lui-même 210 pays sur 227 depuis ce jour-là (via MyPuls) : renvoyer
# les autres pays vers le compte de base ne sert plus, et sur Threads la
# France, l'Allemagne, la Suisse… qu'OnlyFans laisse passer partaient encore
# sans tracking (perdus pour le VA). La règle est
# donc COUPÉE par défaut : plus aucune liste posée, ni à la création, ni par
# la reprise, ni au rallumage. Les listes déjà posées ont été retirées à la
# main le 11/11 (109 liens des trois TRUST, relus). Pour la remettre : clé
# « pays » {"cibles": [...]} de la config — et effacer d'abord « pays_cibles »
# des fiches et des pages, sinon _marquer_liste_pays les croit déjà posées.
FILTRE_PAYS = False
# Propriétaire, 29/11/2026 : les pays qu'OnlyFans laisse ouverts sur Lia
# depuis le 11/11 « soient les seuls trucs qui envoient vers les comptes OF »
# avec le tracking du VA ; tous les autres pays vers le compte de Lia, sans
# tracking — Bénin et Madagascar compris (« c'est quand même le Bénin sans le
# tracking link »). La règle est rallumée par la clé « pays » de la config du
# VPS ({"cibles": PAYS_OF_OUVERTS}), mêmes pays sur les trois TRUST.
PAYS_OF_OUVERTS = ("US", "CA", "GB", "AU", "NZ", "DE", "CH", "AT", "NL", "BE", "FR",
                   "IE", "NO", "SE", "DK", "FI", "LU")
# les territoires du CLDR (babel), relevés le 29/10/2026 : la même liste que
# celle posée à la main sur les liens existants ce jour-là
TOUS_LES_PAYS = (
    "AC AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO "
    "BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CP CR CU CV CW CX CY CZ DE DG "
    "DJ DK DM DO DZ EA EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN "
    "GP GQ GR GS GT GU GW GY HK HM HN HR HT HU IC ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE "
    "KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML "
    "MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF "
    "PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN "
    "SO SR SS ST SV SX SY SZ TA TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY "
    "UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW").split()
#: Au-delà, un lien dont la règle des pays échoue encore attend la main.
ESSAIS_PAYS = 5

_RE_COMPTE_OF = re.compile(r"^(https?://(?:www\.)?onlyfans\.com/[^/?#]+)/?(?:[/?#]|$)", re.I)


def base_de(url: Any) -> str:
    """Le compte de base d'un tracking OnlyFans, sans son code :
    « https://onlyfans.com/liasxcret » pour « …/liasxcret/c63 ». "" ailleurs."""
    m = _RE_COMPTE_OF.match(str(url or "").strip())
    return m.group(1) if m else ""


def cibles_pays() -> Optional[set]:
    """Les pays qui gardent le tracking ; None quand la règle est coupée
    (clé « pays » : {}, ou absente tant que FILTRE_PAYS est faux). Une clé
    mal écrite lève ValueError plutôt que de deviner : {"cibles": "US"} lu
    lettre par lettre, ou « UK » au lieu de « GB », enverrait des pays cibles
    sur le compte de base sans un mot."""
    c = config()
    if "pays" not in c:
        return set(PAYS_CIBLES) if FILTRE_PAYS else None
    p = c["pays"]
    if isinstance(p, dict) and not p:
        return None
    if not isinstance(p, dict) or not isinstance(p.get("cibles"), list) or not p["cibles"]:
        raise ValueError('clé « pays » illisible : {} ou {"cibles": ["US", …]}')
    cibles = {str(x).strip().upper() for x in p["cibles"]}
    inconnus = sorted(cibles - set(TOUS_LES_PAYS))
    if inconnus:
        raise ValueError(f"pays cibles inconnus {inconnus} (codes ISO : GB, pas UK)")
    return cibles


def regles_pays(base: str) -> list:
    """Les geofilters d'un lien de VA : chaque pays hors des cibles vers `base`,
    le compte de base de la model. [] quand la règle est coupée."""
    cibles = cibles_pays()
    if cibles is None:
        return []
    if not base or base_de(base) != base:
        raise ValueError(f"compte de base illisible : {base!r}")
    try:
        from babel import Locale
        noms = Locale("en").territories
    except Exception:                                        # noqa: BLE001
        noms = {}       # le nom n'est qu'un libellé de l'éditeur GetMySocial
    return [{"country_code": c, "country_name": noms.get(c, c), "destination_url": base}
            for c in TOUS_LES_PAYS if c not in cibles]


def poser_pays(lid: str, equipe: str, base: Optional[str] = None) -> Dict[str, Any]:
    """Pose regles_pays() sur un lien : le lien lui-même s'il est direct, son
    bouton OnlyFans si c'est une landing ; relu ensuite. Rend {ok, erreur}.

    `base` : le compte vers lequel partent les autres pays. Par défaut celui
    de la destination du lien : la model du lien fait foi, pas la config — un
    lien passé sur une autre model (passer_sur) suit sans rien changer
    ailleurs. Une copie de variante le reçoit du lien principal.

    N'interrompt jamais l'appelant : toute erreur revient dans `erreur`."""
    import gms
    try:
        if cibles_pays() is None:
            return {"ok": True, "coupe": True, "erreur": ""}
        lu = gms.get_link(lid, equipe)
        l = lu.get("link") if lu.get("ok") else None
        if not l:
            return {"ok": False, "erreur": f"lien illisible ({str(lu.get('error'))[:80]})"}
        landing = l.get("type") == "landing"
        of = [b for b in l.get("buttons") or [] if _RE_OF.match(str(b.get("url") or ""))]
        if landing and not of:
            return {"ok": False, "erreur": "aucun bouton OnlyFans sur la landing"}
        if base is None:
            base = base_de(of[0].get("url") if landing else l.get("url"))
        if not base:
            return {"ok": False, "erreur": "compte de base inconnu : destination hors OnlyFans"}
        regles = regles_pays(base)
        if landing:
            r = gms.update_link(lid, {"buttons": [
                dict(b, geofilters=regles) if _RE_OF.match(str(b.get("url") or "")) else b
                for b in l.get("buttons") or []]}, equipe)
        else:
            r = gms.update_link(lid, {"geofilters": regles}, equipe)
        if not r.get("ok"):
            return {"ok": False, "erreur": str(r.get("error") or "update_link refusé")[:120]}
        lu = gms.get_link(lid, equipe)
        l = lu.get("link") if lu.get("ok") else None
        if not l:
            # le texte de GetMySocial gardé : un 429 ici n'est pas un refus
            # des pays (pages_va.erreur_passagere le reconnaît)
            return {"ok": False, "erreur": "écrit, mais relecture impossible"
                    + (f" ({str(lu.get('error'))[:100]})" if lu.get("error") else "")}
        poses = [b.get("geofilters") for b in l.get("buttons") or []
                 if _RE_OF.match(str(b.get("url") or ""))] if landing else [l.get("geofilters")]
        voulu = {(x["country_code"], x["destination_url"]) for x in regles}
        if not poses or any({(x.get("country_code"), x.get("destination_url"))
                             for x in (g or [])} != voulu for g in poses):
            return {"ok": False, "erreur": "relu sans la bonne liste des pays"}
        return {"ok": True, "base": base, "erreur": ""}
    except Exception as ex:                                  # noqa: BLE001
        return {"ok": False, "erreur": f"{type(ex).__name__}: {str(ex)[:100]}"}


def groupes(equipe: str, essais: int = 3) -> Optional[Dict[str, str]]:
    """{nom en minuscules: identifiant} des groupes d'un espace. None si on ne sait pas.

    Passe par l'outil MCP, PAS par `gms.group_id_by_name` : celui-ci interroge
    l'API privée avec un cookie de session que le serveur n'a pas — il rendait
    donc « aucun groupe », et chaque clic aurait fabriqué un « YAZID » de plus.

    None et {} veulent dire deux choses différentes : « je ne sais pas » et
    « il n'y en a aucun ». Confondre les deux, c'est créer à l'aveugle.
    """
    import time as _t
    import gms
    for essai in range(max(1, essais)):
        r = gms._call_tool("list_groups", {"team_id": equipe})
        if r.get("ok"):
            d = r.get("data") or {}
            items = d.get("data") if isinstance(d, dict) else d
            out: Dict[str, str] = {}
            for g in (items or []):
                if isinstance(g, dict) and g.get("name") and g.get("id"):
                    out[str(g["name"]).strip().lower()] = str(g["id"])
            return out
        # l'outil est limité en débit : on laisse passer l'orage une fois
        if "429" in str(r.get("error") or "") and essai + 1 < essais:
            _t.sleep(22)
            continue
        return None
    return None


def groupe_manager(equipe: str, nom: str) -> str:
    """L'identifiant du groupe GetMySocial au nom du manager, créé s'il manque.

    Ranger les liens par manager, c'est retrouver d'un coup d'œil qui suit qui
    — et repérer celui qui n'a plus personne. Le groupe est cherché par son
    nom avant d'être créé : deux groupes « YAZID » seraient pires que zéro.
    """
    import gms
    nom = str(nom or "").strip()[:40]
    if not nom:
        return ""
    try:
        connus = groupes(equipe)
        if connus is None:
            # On ne SAIT PAS ce qui existe : creer a l'aveugle ferait un
            # deuxieme « YAZID » a chaque clic. On renonce au rangement, le
            # lien lui-meme est deja cree et ne risque rien.
            print(f"[lien] groupes illisibles : « {nom} » non rangé cette fois",
                  flush=True)
            return ""
        deja = connus.get(nom.lower())
        if deja:
            return deja
        r = gms._call_tool("create_group", {"name": nom, "team_id": equipe})
        if not r.get("ok"):
            print(f"[lien] groupe « {nom} » non créé : {str(r.get('error'))[:100]}",
                  flush=True)
            return ""
        d = r.get("data") or {}
        g = d.get("group") if isinstance(d, dict) and isinstance(d.get("group"), dict) else d
        gid = (g or {}).get("id") or (g or {}).get("_id") or (g or {}).get("groupId") or ""
        if gid:
            return str(gid)
        # créé mais identifiant illisible : on relit plutôt que d'abandonner
        return (groupes(equipe) or {}).get(nom.lower(), "")
    except Exception as e:
        print(f"[lien] groupe « {nom} » : {type(e).__name__}: {e}", flush=True)
        return ""


def ranger(equipe: str, link_id: str, nom_groupe: str) -> str:
    """Range un lien dans le groupe du manager. Rend le nom rangé, ou « »."""
    import gms
    if not (link_id and nom_groupe):
        return ""
    gid = groupe_manager(equipe, nom_groupe)
    if not gid:
        return ""
    try:
        r = gms.assign_link_to_group(link_id, gid, team_id=equipe)
        if r.get("ok"):
            return nom_groupe
        print(f"[lien] rangement refusé : {str(r.get('error'))[:100]}", flush=True)
    except Exception as e:
        print(f"[lien] rangement : {type(e).__name__}: {e}", flush=True)
    return ""


def numero_de(pseudo: str) -> int:
    """Le numero de VA, pris dans la table du podium — une seule source.

    Reserve avant la creation, parce que le nom du tracking link le porte
    (« Twitter VA 1 @abdoul »). Un second essai pour le meme pseudo retombe
    sur le meme numero : la table est indexee par le pseudo.
    """
    try:
        import podium_discord as pod
        return int(pod.numeros([pseudo], attribuer=True).get(pseudo) or 0)
    except Exception as e:
        print(f"[lien] numero de VA indisponible : {type(e).__name__}: {e}", flush=True)
        return 0


# ─── la chaîne ───────────────────────────────────────────────────────────
def lien_de(gid: str, uid: str) -> Dict[str, Any]:
    # Une COPIE de la fiche, prise dans l'etat garde en memoire : relire et
    # redecoder tout le fichier a chaque fiche prenait 18 % du calcul du bot
    # (30/12/2026). Copiee, elle reste modifiable par l'appelant.
    # Un _etat remplace (les bancs d'essai le font) reste la source.
    etat = _etat() if _etat is not _ETAT_DU_DISQUE else (
        safe_json.load_cached(ETAT_FICHIER, default={}) or {})
    return copy.deepcopy((etat.get("liens") or {}).get(f"{gid}:{uid}") or {})


def creer_pour(gid: str, uid: str, pseudo: str, par: str = "",
               manager: str = "") -> Dict[str, Any]:
    """Toute la chaîne pour un VA. Rend {ok, public_url, tracking, erreur}.

    Refuse si ce VA en a déjà un : MyPuls ne sait pas supprimer, un doublon
    resterait à vie et fausserait les deux classements.
    """
    import time as _t
    deja = lien_de(gid, uid)
    if deja.get("public_url"):
        return {"ok": False, "deja": True, "erreur": "ce VA a déjà un lien",
                "public_url": deja["public_url"], "tracking": deja.get("tracking", "")}
    empeche = manque(gid)
    if empeche:
        return {"ok": False, "erreur": empeche}
    e = espace(gid)

    n = numero_de(pseudo)
    if not n:
        return {"ok": False, "erreur": "numéro de VA indisponible : rien n'a été créé"}

    # Le meme nom des deux cotes : « Twitter VA 1 @abdoul ». Le podium
    # retrouve la personne derriere l'arobase, donc rien a reconcilier.
    # Threads : « Threads VA 1 @abdoul », le meme numero (une seule table).
    nom = f'{e["plateforme"]} VA {n} @{pseudo}'[:60]
    t = {"ok": True, "url": "", "code": ""}
    if e["tracking"]:
        t = _creer_ou_reprendre(nom)
        if not t.get("ok"):
            return {"ok": False, "erreur": "MyPuls : " + t.get("erreur", "")}
    # sans URL, le duplicata garde la destination du gabarit. Sur Twitter :
    # le lien marche et ses clics sont comptes a part, mais l'abonne n'est pas
    # encore rattache a CE VA chez MyPuls — dit au manager, pas cache. Sur
    # Threads, c'est le but : la copie de emythreads, A/B compris.
    g = creer_gms(nom, t["url"], gid)
    if not g.get("ok"):
        if t.get("url"):
            # le tracking link est créé et ne peut pas être défait : on le DIT,
            # pour qu'il soit repris à la main plutôt que perdu
            return {"ok": False, "tracking": t["url"],
                    "erreur": f'GetMySocial : {g.get("erreur")} — le tracking link '
                              f'{t["code"]} existe déjà chez MyPuls, à réutiliser.'}
        return {"ok": False, "erreur": "GetMySocial : " + str(g.get("erreur") or "")}
    # rangé au nom du manager : un lien perdu dans « Ungrouped » n'apprend rien
    groupe = ranger(str(e["equipe"]), g.get("id", ""), manager)
    # hors des pays cibles : le compte de base de la model (voir PAYS_CIBLES).
    # Raté, le lien marche quand même (tous les pays sur le tracking) : la
    # fiche le dit (« pays » : false) et reprendre_pays le repose
    pays = poser_pays(g.get("id", ""), str(e["equipe"]))
    if not pays.get("ok"):
        print(f"[lien] {g.get('shortcode')} : pays non filtrés ({pays.get('erreur')})", flush=True)

    try:
        with _REGISTRE_VERROU:
            d = _etat()
            (d.setdefault("liens", {}))[f"{gid}:{uid}"] = {
                "pseudo": pseudo, "numero": n, "groupe": groupe, "manager": manager,
                # garde l'identifiant GetMySocial : le deplacement s'en sert, et le
                # retrouver par shortcode coute une liste entiere a chaque fois
                "link_id": g.get("id", ""),
                "public_url": g["url"], "shortcode": g["shortcode"],
                "tracking": t["url"], "code": t["code"], "par": str(par),
                "pays": bool(pays.get("ok")), "pays_erreur": str(pays.get("erreur") or ""),
                "quand": int(_t.time())}
            _ecrire(d)
    except RegistreNonEcrit:
        return _cree_mais_pas_note(g["url"], t["url"])
    # le 50/50 APRES le lien : un echec ici laisse un lien qui marche (tout
    # chez la premiere modele), note dans la fiche et repris par
    # reprendre_variantes ; dans l'autre ordre, un echec GetMySocial aurait
    # laisse deux trackings MyPuls orphelins au lieu d'un
    var = None
    if e.get("variante"):
        try:
            rv = poser_variante(gid, uid)
        except Exception as ex:                              # noqa: BLE001
            # le lien est cree et note : une exception ici ne doit pas faire
            # croire au manager que rien n'a marche
            rv = {"ok": False, "erreur": f"{type(ex).__name__}: {str(ex)[:120]}"}
        var = {"ok": bool(rv.get("ok")), "modele": e["variante"]["modele"],
               "poids": float(e["variante"]["poids"]), "tracking": rv.get("tracking", ""),
               "cookie": bool(rv.get("cookie")), "erreur": rv.get("erreur", "")}
    elif e.get("base_seule"):
        # Lia seule (Twitter depuis le 02/11/2026, Threads et Agency le 03/11) :
        # 30 % vers la page de la model, sans tracking. Raté ici,
        # reprendre_bases le refait à la synchro suivante
        rb = poser_base_seule(gid, uid)
        if not rb.get("ok"):
            print(f"[lien] page de base {gid}:{uid} non posée : {rb.get('erreur')}", flush=True)
    elif SEREN_EN_PAUSE and g.get("id"):
        # Threads : le lien neuf est une copie de emythreads, 50/50 Seren
        # compris. Éteint tout de suite ; raté (cookie), couper_seren le
        # reprend à la synchro suivante.
        try:
            _couper_lien(str(gid), str(e["equipe"]), g["id"], g.get("shortcode", ""),
                         nom, f"{gid}:{uid}")
        except Exception as ex:                              # noqa: BLE001
            print(f"[lien] Seren en pause : {g.get('shortcode')} : {type(ex).__name__}: {ex}",
                  flush=True)
    return {"ok": True, "numero": n, "public_url": g["url"], "groupe": groupe,
            "shortcode": g["shortcode"], "tracking": t["url"],
            # Threads n'a pas de tracking link a venir : rien de provisoire
            "provisoire": e["plateforme"] == "Twitter" and not e["tracking"],
            "plateforme": e["plateforme"], "variante": var, "pays": bool(pays.get("ok")),
            "erreur": ""}


# ─── le 50/50 de Twitter : la moitié des visiteurs chez une autre modèle ─────
def _sans_prefixe(lid: Any) -> str:
    s = str(lid or "").strip()
    return s[4:] if s.startswith("lnk_") else s


def poser_variante(gid: str, uid: str) -> Dict[str, Any]:
    """Branche le 50/50 sur le lien d'un VA : `poids` % de ses visiteurs
    partent sur SON tracking chez la modèle de la variante (Seren).
    Rend {ok, tracking, cookie, erreur}.

    GetMySocial ne prend pas d'URL pour une variante : elle COPIE un autre
    lien, à l'enregistrement. D'où un lien temporaire vers le tracking Seren,
    copié dans l'A/B puis supprimé. Vérifié le 14/10/2026 sur un lien d'essai
    d'EMY TWITTER : 24 / 16 sur 40 visiteurs, et toujours 24 / 16 une fois la
    source modifiée puis supprimée — la copie est figée.

    Reprenable : le tracking Seren est noté dans la fiche DÈS sa création.
    MyPuls ne sait pas le supprimer ; un second essai (cookie recollé) le
    réutilise au lieu d'en créer un autre.
    """
    import secrets
    import time as _t
    import gms
    e = espace(gid)
    v = e.get("variante")
    if not v:
        return {"ok": False, "erreur": "pas de 50/50 sur ce serveur"}
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    fv = dict(l.get("variante") or {})
    if fv.get("posee"):
        return {"ok": True, "deja": True, "tracking": fv.get("tracking", ""), "erreur": ""}
    equipe = str(e["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, l["shortcode"])
    if not lid:
        return {"ok": False, "erreur": "lien introuvable chez GetMySocial"}
    nom = f'Twitter VA {l.get("numero") or "?"} @{l.get("pseudo") or uid}'[:60]

    def noter(**kw) -> None:
        d = _etat()
        f = (d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
        f["variante"] = dict(f.get("variante") or {}, **kw)
        _ecrire(d)

    # pas de @ ni de « with » au-dessus : le patch local 99-threads-mypuls
    # (VPS) s'accroche aux premières lignes de noter
    noter = _registre_sous_verrou(noter)

    if not fv.get("tracking"):
        # le meme nom que le tracking Emy : le podium (registre, nom MyPuls)
        # y retrouve le meme VA
        t = _creer_ou_reprendre(nom, int(v["creator_id"]))
        if not t.get("ok"):
            err = f'MyPuls ({v["modele"]}) : {t.get("erreur", "")}'
            # un refus net n'a rien créé : on pourra réessayer. Le reste
            # (créé mais introuvable, réponse illisible, coupure) a PEUT-ÊTRE
            # créé un tracking qu'on ne connaît pas : un second essai en
            # ferait un deuxième, à vie. À vérifier à la main dans MyPuls.
            noter(modele=v["modele"], posee=False, erreur=err,
                  a_verifier=not t.get("refuse"))
            return {"ok": False, "erreur": err, "mypuls": True}
        fv = {"modele": v["modele"], "creator_id": int(v["creator_id"]),
              "tracking": t["url"], "code": t["code"]}
        noter(posee=False, erreur="", **fv)

    def rate(err: str, cookie: bool = False) -> Dict[str, Any]:
        # un cookie refusé ne dit rien du lien : il ne compte pas comme essai.
        # Le reste (lien disparu, refus GetMySocial) se répéterait à chaque
        # reprise, une copie temporaire à chaque fois : au bout de
        # ESSAIS_VARIANTE, la main
        essais = int((lien_de(gid, uid).get("variante") or {}).get("essais") or 0) \
            + (0 if cookie else 1)
        noter(posee=False, erreur=err, essais=essais, a_verifier=essais >= ESSAIS_VARIANTE)
        return {"ok": False, "cookie": cookie, "tracking": fv["tracking"], "erreur": err}

    sc = "abtmp" + secrets.token_hex(5)
    r = gms.duplicate_link(e.get("source_variante") or e["gabarit"], sc,
                           f'variante {v["modele"]} - {nom}'[:60], fv["tracking"], equipe)
    if not r.get("ok"):
        return rate(f'GetMySocial : copie temporaire refusée ({str(r.get("error"))[:100]})')
    tmp = r.get("link") if isinstance(r.get("link"), dict) else {}
    tmp_id = str(tmp.get("id") or "")
    try:
        if not tmp_id:
            return rate("GetMySocial : copie temporaire sans identifiant")
        # duplicate_link avale un échec de sa mise à jour d'adresse : la copie
        # garderait celle du gabarit, et la « variante » repartirait chez Emy
        if str(tmp.get("url") or "").strip().rstrip("/").lower() != \
                str(fv["tracking"]).strip().rstrip("/").lower():
            return rate(f'GetMySocial : la copie temporaire pointe sur '
                        f'{tmp.get("url") or "?"}, pas sur le tracking {v["modele"]}{_erreur_adresse(r)}')
        # la variante est une copie FIGÉE : sa règle de pays se pose sur la
        # copie temporaire, avant l'A/B, ou jamais. Ratée, pas d'A/B : le lien
        # reste à 100 % sur la model (filtré) et reprendre_variantes refait
        # tout au passage suivant. Les autres pays partent sur le compte de
        # base de la model du LIEN, pas de la variante (voir PAYS_CIBLES)
        pays = poser_pays(tmp_id, equipe, base_de(l.get("tracking")))
        if not pays.get("ok"):
            return rate(f'GetMySocial : pays non filtrés sur la copie ({pays.get("erreur")})')
        ab = gms.poser_ab_testing(lid, tmp_id, equipe, float(v["poids"]), v["modele"])
    finally:
        if tmp_id:
            rd = gms.delete_link(tmp_id)
            if not rd.get("ok"):
                # resté dans EMY TWITTER : à effacer à la main, et c'est dit
                print(f"[lien] copie temporaire {sc} ({tmp_id}) non supprimée : "
                      f"{str(rd.get('error'))[:100]}", flush=True)
    if not ab.get("ok"):
        return rate("GetMySocial : " + str(ab.get("error") or "A/B refusé"),
                    cookie=bool(ab.get("cookie")))
    noter(posee=True, erreur="", quand=int(_t.time()), pays=bool(pays.get("ok")))
    return {"ok": True, "tracking": fv["tracking"], "erreur": ""}


#: Au-delà, une variante qui échoue pour autre chose que le cookie attend la main.
ESSAIS_VARIANTE = 3
#: Entre deux VA : MyPuls crée un tracking en trois pages, on ne l'enchaîne pas.
PAUSE_VARIANTE_S = 2.0
_REPRISE = __import__("threading").Lock()


def _empreinte(cookie: str) -> str:
    return hashlib.sha1(str(cookie or "").encode("utf-8")).hexdigest()[:12]


def en_attente(gid: str = TWITTER_ID) -> list:
    """Les fiches dont le 50/50 reste à poser : celles créées avec et restées
    en plan, ET les liens d'avant le 50/50 (propriétaire, 14/10/2026, à « tu
    veux passer les anciens en 50/50 ? » : « yes avec un tracking link »).
    Pas un lien coupé (le VA ne bosse plus : deux trackings pour rien), ni
    une variante à vérifier à la main."""
    gid = str(gid)
    out = []
    for cle, l in sorted((_etat().get("liens") or {}).items()):
        if not cle.startswith(f"{gid}:") or not l.get("shortcode") or l.get("actif") is False:
            continue
        fv = l.get("variante")
        if isinstance(fv, dict) and (fv.get("posee") or fv.get("a_verifier")):
            continue
        out.append(cle)
    return out


def reprendre_variantes(gid: str = TWITTER_ID) -> Dict[str, Any]:
    """Pose les 50/50 qui manquent, anciens liens compris. Un VA sans son
    propre tracking Emy (lien d'avant MyPuls) le reçoit d'abord (rebrancher).

    Ne fait rien sans cookie utilisable : absent, échu, ou déjà refusé (son
    empreinte est notée — un nouveau cookie collé relance tout). S'arrête au
    premier refus de cookie, ou quand MyPuls n'a pas de session : le suivant
    échouerait pareil. Un seul passage à la fois (boucle du podium et cookie
    collé peuvent se croiser)."""
    import time as _t
    import gms
    gid = str(gid)
    bilan: Dict[str, Any] = {"poses": [], "rates": [], "a_verifier": []}
    if not espace(gid).get("variante"):
        return bilan
    ck = gms.get_session_cookie()
    exp = gms.cookie_expiration(ck) if ck else None
    if not ck or (exp and exp < _t.time()) or _etat().get("cookie_refuse") == _empreinte(ck):
        bilan["cookie"] = True
        return bilan
    if not _REPRISE.acquire(blocking=False):
        bilan["occupe"] = True
        return bilan
    try:
        for i, cle in enumerate(en_attente(gid)):
            if i:
                _t.sleep(PAUSE_VARIANTE_S)
            uid = cle.split(":", 1)[1]
            l = lien_de(gid, uid)
            qui = l.get("pseudo") or cle
            if not l.get("tracking"):
                rb = rebrancher(gid, uid)
                if not rb.get("ok"):
                    if rb.get("tracking"):
                        # le tracking Emy existe, la destination n'a pas suivi :
                        # le refaire en créerait un second, à vie
                        with _REGISTRE_VERROU:
                            d = _etat()
                            f = (d.setdefault("liens", {})).setdefault(cle, {})
                            f["variante"] = dict(f.get("variante") or {}, posee=False, a_verifier=True,
                                                 erreur=f'tracking Emy {rb["tracking"]} créé, '
                                                        f'lien non rebranché : {rb.get("erreur")}')
                            _ecrire(d)
                        bilan["a_verifier"].append(qui)
                    else:
                        bilan["rates"].append(f'{qui} : {rb.get("erreur")}')
                    if "session MyPuls" in str(rb.get("erreur")):
                        break
                    continue
            r = poser_variante(gid, uid)
            if r.get("ok"):
                bilan["poses"].append(qui)
                continue
            fv = lien_de(gid, uid).get("variante") or {}
            (bilan["a_verifier"] if fv.get("a_verifier") else bilan["rates"]).append(
                f'{qui} : {r.get("erreur")}')
            if r.get("cookie"):
                with _REGISTRE_VERROU:
                    d = _etat()
                    d["cookie_refuse"] = _empreinte(ck)
                    _ecrire(d)
                bilan["cookie"] = True
                break
            if "session MyPuls" in str(r.get("erreur")):
                break
    finally:
        _REPRISE.release()
    return bilan


def refiltrer_variante(gid: str, uid: str) -> Dict[str, Any]:
    """La variante Seren d'un lien reprend la règle des pays, vers le compte de
    base de la model du lien. Copie figée : recopiée au MÊME variantId depuis
    une copie temporaire filtrée, supprimée ensuite — la méthode des 48 liens
    du 29/10/2026. Le partage ne bouge pas. Rend {ok, cookie, erreur}."""
    import secrets
    import gms
    e = espace(gid)
    l = lien_de(gid, uid)
    fv = l.get("variante") or {}
    equipe, lid = str(e["equipe"]), str(l.get("link_id") or "")
    base = base_de(l.get("tracking"))
    if not (lid and fv.get("tracking") and base):
        return {"ok": False, "erreur": "lien, tracking ou variante manquant"}
    lu = gms.lire_ab_testing(lid, equipe)
    if not lu.get("ok"):
        return {"ok": False, "cookie": bool(lu.get("cookie")),
                "erreur": "A/B illisible : " + str(lu.get("error") or "")[:100]}
    cfg = lu.get("config") or {}
    vs = [v for v in cfg.get("variants") or [] if isinstance(v, dict)]
    # 1 variante (Seren seule), ou 3 depuis le 01/11/2026 : Seren et les deux
    # pages de base (SANS_TRACKING). Celles-ci sont renvoyées telles quelles :
    # un enregistrement qui ne les citerait pas les effacerait
    v = vs[0] if len(vs) == 1 else None
    if len(vs) == 3:
        modele_v = str(fv.get("modele") or "Seren")
        seren = [x for x in vs if str(x.get("name") or "") == modele_v]
        autres = [x for x in vs if str(x.get("name") or "") != modele_v]
        if len(seren) == 1 and all(str(x.get("name") or "").startswith("Base ") and x.get("variantId")
                                   for x in autres):
            v = seren[0]
    if not cfg.get("enabled") or not v or not v.get("variantId"):
        return {"ok": False, "erreur": f"A/B inattendu, rien touché : {str(cfg)[:120]}"}
    r = gms.duplicate_link(e.get("source_variante") or e["gabarit"], "abtmp" + secrets.token_hex(5),
                           f'variante pays - {l.get("shortcode")}'[:60], fv["tracking"], equipe)
    tmp = r.get("link") if isinstance(r.get("link"), dict) else {}
    tmp_id = str(tmp.get("id") or "")
    try:
        if not (r.get("ok") and tmp_id):
            return {"ok": False, "erreur": f'copie temporaire refusée ({str(r.get("error"))[:100]})'}
        if str(tmp.get("url") or "").strip().rstrip("/").lower() != \
                str(fv["tracking"]).strip().rstrip("/").lower():
            return {"ok": False, "erreur": f'la copie temporaire pointe sur {tmp.get("url") or "?"}'
                                           + _erreur_adresse(r)}
        pays = poser_pays(tmp_id, equipe, base)
        if not pays.get("ok"):
            return {"ok": False, "erreur": f'pays non filtrés sur la copie ({pays.get("erreur")})'}
        p = gms._ab_prive("POST", lid, equipe, {
            "enabled": True, "controlWeight": cfg.get("controlWeight"),
            "variants": [{"variantId": x["variantId"],
                          "sourceLinkId": _sans_prefixe(tmp_id) if x is v else None,
                          "sourceTemplateId": None, "name": x.get("name"),
                          "weight": x.get("weight"), "description": x.get("description") or ""}
                         for x in vs]})
    finally:
        if tmp_id:
            rd = gms.delete_link(tmp_id)
            if not rd.get("ok"):
                print(f"[lien] copie temporaire {tmp_id} non supprimée : "
                      f"{str(rd.get('error'))[:100]}", flush=True)
    if not p.get("ok"):
        return {"ok": False, "cookie": bool(p.get("cookie")),
                "erreur": "A/B non recopié : " + str(p.get("error") or "")[:100]}
    relu = (gms.lire_ab_testing(lid, equipe).get("config") or {})
    rv = [x for x in relu.get("variants") or [] if isinstance(x, dict)]
    # chaque variante d'avant, à son variantId et à son poids, et aucune autre
    if not (relu.get("enabled") and len(rv) == len(vs)
            and {x.get("variantId"): x.get("weight") for x in rv}
            == {x["variantId"]: x.get("weight") for x in vs}
            and relu.get("controlWeight") == cfg.get("controlWeight")):
        return {"ok": False, "erreur": f"A/B relu autrement : {str(relu)[:120]}"}
    return {"ok": True, "erreur": ""}


#: Entre deux liens repris : GetMySocial limite le débit.
PAUSE_PAYS_S = 1.0


def reprendre_pays(gid: str) -> Dict[str, Any]:
    """Repose la règle des pays là où elle a raté (« pays » : false dans la
    fiche) : sur le lien, et sur sa variante Seren (« variante.pays » : false,
    après un changement de model). Liens coupés exclus : basculer la pose au
    rallumage. ESSAIS_PAYS essais, puis la main (« pays_a_verifier »).
    Tourne avec la synchro des liens (synchroniser, toutes les 30 min).
    Rend {poses, rates}."""
    import time as _t
    gid = str(gid)
    bilan: Dict[str, Any] = {"poses": [], "rates": []}
    if cibles_pays() is None:
        # règle coupée (11/11/2026) : rien à poser, et un « pays » : false
        # reste vrai — il serait repris si la règle revenait
        return bilan
    fiches = {c: f for c, f in (_etat().get("liens") or {}).items()
              if c.startswith(f"{gid}:") and isinstance(f, dict) and f.get("link_id")
              and f.get("actif") is not False}
    # Lia seule (Twitter le 02/11/2026, Threads et Agency le 03/11) :
    # recopier une variante Seren la remettrait — même sans la marge des 30 %
    seren = not sans_seren(gid)
    a_faire = [c for c, f in fiches.items()
               if (f.get("pays") is False and int(f.get("pays_essais") or 0) < ESSAIS_PAYS)
               or (seren and (f.get("variante") or {}).get("posee")
                   and (f.get("variante") or {}).get("pays") is False
                   and int((f.get("variante") or {}).get("pays_essais") or 0) < ESSAIS_PAYS)]
    if not a_faire:
        return bilan
    # la recopie d'une variante passe par l'écran A/B : pas en même temps
    # qu'une reprise des 50/50
    if not _REPRISE.acquire(blocking=False):
        bilan["occupe"] = True
        return bilan
    try:
        equipe = str(espace(gid)["equipe"])
        for i, cle in enumerate(a_faire):
            if i:
                _t.sleep(PAUSE_PAYS_S)
            uid = cle.split(":", 1)[1]
            f = lien_de(gid, uid)
            qui = f.get("shortcode") or cle
            if f.get("pays") is False:
                r = poser_pays(str(f["link_id"]), equipe)
                with _REGISTRE_VERROU:
                    d = _etat()
                    x = d["liens"][cle]
                    n = int(x.get("pays_essais") or 0) + 1
                    x.update(pays=bool(r.get("ok")), pays_erreur=str(r.get("erreur") or ""),
                             pays_essais=n, pays_a_verifier=not r.get("ok") and n >= ESSAIS_PAYS)
                    _ecrire(d)
                (bilan["poses"] if r.get("ok") else bilan["rates"]).append(
                    f'{qui}' + ("" if r.get("ok") else f' : {r.get("erreur")}'))
            fv = lien_de(gid, uid).get("variante") or {}
            if seren and fv.get("posee") and fv.get("pays") is False:
                r = refiltrer_variante(gid, uid)
                with _REGISTRE_VERROU:
                    d = _etat()
                    x = d["liens"][cle]
                    n = int(fv.get("pays_essais") or 0) + (0 if r.get("cookie") else 1)
                    x["variante"] = dict(x.get("variante") or {}, pays=bool(r.get("ok")),
                                         pays_erreur=str(r.get("erreur") or ""), pays_essais=n,
                                         pays_a_verifier=not r.get("ok") and n >= ESSAIS_PAYS)
                    _ecrire(d)
                (bilan["poses"] if r.get("ok") else bilan["rates"]).append(
                    f'{qui} (Seren)' + ("" if r.get("ok") else f' : {r.get("erreur")}'))
                if r.get("cookie"):
                    break           # le suivant échouerait pareil
    finally:
        _REPRISE.release()
    if bilan["poses"] or bilan["rates"]:
        print(f"[lien] pays {gid} : posés {bilan['poses'][:10]}, ratés {bilan['rates'][:5]}",
              flush=True)
    return bilan


_VARIANTES_LUES: Dict[str, Any] = {}


def trackings_variantes() -> Dict[str, list]:
    """{identifiant du lien (sans « lnk_ ») : [tracking de sa variante, puis
    ses anciens trackings]}.

    Le podium de Twitter reconnaît un VA à ses trackings, lus dans l'adresse
    du lien et de ses boutons. Celui de la variante n'y est nulle part (la
    liste des liens ne donne que l'identifiant de la variante) : sans ceci,
    la moitié Seren des clics de chaque VA n'irait à personne. Les anciens
    (passer_sur) non plus : sans eux, le tracking Emy d'un lien passé sur Lia
    cessait de compter le jour de la bascule. Relu quand le fichier change
    seulement — le podium le demande pour chaque lien."""
    try:
        mt = ETAT_FICHIER.stat().st_mtime
    except OSError:
        return {}
    cle = f"{ETAT_FICHIER}:{mt}"
    if _VARIANTES_LUES.get("cle") != cle:
        out: Dict[str, list] = {}
        for l in (_etat().get("liens") or {}).values():
            fv = l.get("variante") if isinstance(l, dict) else None
            if isinstance(fv, dict) and fv.get("posee") and fv.get("tracking") and l.get("link_id"):
                out.setdefault(_sans_prefixe(l["link_id"]), []).append(str(fv["tracking"]))
            if isinstance(l, dict) and l.get("link_id"):
                for t in anciens_trackings(l):
                    out.setdefault(_sans_prefixe(l["link_id"]), []).append(t)
        _VARIANTES_LUES.clear()
        _VARIANTES_LUES.update(cle=cle, out=out)
    return _VARIANTES_LUES["out"]


def rebrancher(gid: str, uid: str) -> Dict[str, Any]:
    """Donne son propre tracking link à un VA qui n'en avait pas.

    Sert aux liens créés avant que MyPuls soit ouvert : ils pointaient sur
    l'adresse générale de la modèle, donc leurs abonnés n'étaient rattachés à
    personne. L'ADRESSE PUBLIQUE NE CHANGE PAS — seule la destination bouge —
    donc ce que le VA a déjà posté sur Twitter continue de marcher.
    """
    import gms
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    if l.get("tracking"):
        return {"ok": False, "erreur": "ce VA a déjà son tracking link : "
                                       + str(l["tracking"])}
    if str(gid) == THREADS_ID:
        return {"ok": False, "erreur": "Threads n'a pas de tracking link : son lien "
                                       "est une copie de emythreads"}
    if not mypuls_actif():
        return {"ok": False, "erreur": "la création MyPuls est fermée"}
    equipe = str(espace(gid)["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, l["shortcode"])
    if not lid:
        return {"ok": False, "erreur": "lien introuvable chez GetMySocial"}

    nom = f'Twitter VA {l.get("numero") or "?"} @{l.get("pseudo") or uid}'[:60]
    t = creer_tracking(nom)
    if not t.get("ok"):
        return {"ok": False, "erreur": "MyPuls : " + t.get("erreur", "")}
    r = gms._call_tool("update_link", {"link_id": lid, "url": t["url"],
                                       "display_name": nom, "typeLink": "directlink"})
    if not r.get("ok"):
        # le tracking link existe et ne peut pas etre defait : on le nomme
        return {"ok": False, "tracking": t["url"],
                "erreur": f'GetMySocial : {str(r.get("error"))[:100]} — le tracking '
                          f'link {t["code"]} est cree, a rebrancher a la main.'}
    # seule écriture du registre sans verrou : le patch local 99-threads-mypuls
    # (VPS) s'accroche à ces lignes. Ne sert plus qu'aux vieux liens directs
    d = _etat()
    fiche = (d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
    fiche["tracking"], fiche["code"], fiche["link_id"] = t["url"], t["code"], lid
    _ecrire(d)
    return {"ok": True, "public_url": l.get("public_url", ""), "tracking": t["url"],
            "code": t["code"], "erreur": ""}


def changer_adresse(gid: str, uid: str) -> Dict[str, Any]:
    """Donne au lien d'un VA une adresse sans prénom (« angelyy »). Rend
    {ok, public_url, ancienne, erreur}.

    Propriétaire, 14/10/2026 : « change le lien pour ceux qui sont déjà et
    remets le bon ». Le MÊME lien GetMySocial est renommé : son A/B, ses
    trackings et ses clics restent. L'ancienne adresse cesse de marcher —
    c'est voulu, et elle est gardée dans la fiche (« anciennes_adresses »)
    pour qu'on sache d'où venait un clic perdu."""
    import gms
    e = espace(gid)
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    if not e.get("sans_prenom"):
        return {"ok": False, "erreur": "adresses sans prénom désactivées (sans_prenom)"}
    nom = f'{e["plateforme"]} VA {l.get("numero") or "?"} @{l.get("pseudo") or uid}'[:60]
    ancienne = str(l["shortcode"])
    if ancienne in {mots_sans_prenom(nom, i) for i in range(40)}:
        return {"ok": True, "deja": True, "public_url": l.get("public_url", ""),
                "ancienne": "", "erreur": ""}
    equipe = str(e["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, ancienne)
    if not lid:
        return {"ok": False, "erreur": "lien introuvable chez GetMySocial"}
    for essai in range(ESSAIS_ADRESSE):
        sc = mots_sans_prenom(nom, essai)
        r = gms._call_tool("update_link", {"link_id": lid, "shortcode": sc, "team_id": equipe})
        if r.get("ok"):
            d = r.get("data") if isinstance(r.get("data"), dict) else {}
            # relu : un « ok » qui aurait gardé l'ancienne adresse ne doit pas
            # faire afficher au VA un lien qui n'existe pas
            if d and str(d.get("shortcode") or "") != sc:
                return {"ok": False, "erreur": f"GetMySocial a gardé « {d.get('shortcode')} »"}
            with _REGISTRE_VERROU:
                etat = _etat()
                f = (etat.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
                f["anciennes_adresses"] = list(f.get("anciennes_adresses") or []) + [ancienne]
                f["shortcode"] = sc
                f["public_url"] = gms.adresse_du_lien(lid, sc, d)
                f["link_id"] = lid
                _ecrire(etat)
            return {"ok": True, "public_url": f["public_url"], "ancienne": ancienne, "erreur": ""}
        # adresse prise (elles sont communes à tout GetMySocial) : la suivante
        if "shortcode" not in str(r.get("error") or "").lower():
            return {"ok": False, "erreur": str(r.get("error") or "refus GetMySocial")[:140]}
    return {"ok": False, "erreur": f"{ESSAIS_ADRESSE} adresses essayées, toutes prises"}


def basculer(gid: str, uid: str, actif: bool) -> Dict[str, Any]:
    """Coupe ou remet en service le lien d'un VA. Rend {ok, url, actif, erreur}.

    Couper plutôt que supprimer : un VA qui ne bosse pas peut s'y remettre, et
    son adresse est déjà postée sur Twitter. Un lien coupé garde son historique
    de clics et se rallume d'un clic — un lien supprimé ne revient jamais.
    """
    import gms
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    equipe = str(espace(gid)["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, l["shortcode"])
    if not lid:
        return {"ok": False, "erreur": "lien introuvable chez GetMySocial"}
    try:
        r = gms.enable_link(lid) if actif else gms.disable_link(lid)
    except Exception as e:
        return {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:100]}"}
    if not r.get("ok"):
        return {"ok": False, "erreur": str(r.get("error") or "refus GetMySocial")[:140]}
    # un lien rallumé sans la règle des pays (coupé avant le 29/10/2026, ou
    # raté) la reçoit avant de recompter pour le VA
    pays = poser_pays(lid, equipe) if actif and l.get("pays") is not True else None
    with _REGISTRE_VERROU:
        d = _etat()
        fiche = (d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
        fiche["actif"] = bool(actif)
        fiche["link_id"] = lid
        if pays is not None:
            fiche.update(pays=bool(pays.get("ok")), pays_erreur=str(pays.get("erreur") or ""))
        try:
            _ecrire(d)
        except RegistreNonEcrit as e:
            return {"ok": False, "erreur": f"fait chez GetMySocial, mais pas noté sur le site ({e})"}
    return {"ok": True, "url": l.get("public_url", ""), "actif": bool(actif), "erreur": ""}


def est_actif(gid: str, uid: str) -> bool:
    """Un lien est en service tant qu'on ne l'a pas coupé."""
    return bool((lien_de(gid, uid) or {}).get("actif", True))


def supprimer(gid: str, uid: str) -> Dict[str, Any]:
    """Efface le lien GetMySocial d'un VA. Rend {ok, url, erreur}.

    On efface d'abord chez GetMySocial, on oublie ensuite. Dans l'autre sens,
    un echec aurait laisse un lien vivant que plus personne ne rattache a
    quelqu'un — invisible, donc jamais nettoye.
    """
    import gms
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    equipe = str(espace(gid)["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, l["shortcode"])
    if not lid:
        return {"ok": False, "erreur": "lien introuvable chez GetMySocial — "
                                       "déjà supprimé ? La fiche est laissée en place."}
    try:
        r = gms.delete_link(lid)
    except Exception as e:
        return {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:100]}"}
    if not r.get("ok"):
        return {"ok": False, "erreur": str(r.get("error") or "refus GetMySocial")[:140]}
    with _REGISTRE_VERROU:
        d = _etat()
        (d.get("liens") or {}).pop(f"{gid}:{uid}", None)
        _ecrire(d)
    return {"ok": True, "url": l.get("public_url", ""), "erreur": ""}


# ─── synchronisation : la catégorie Discord fait foi ─────────────────────
def nom_dans_categorie(nom_categorie: str) -> str:
    """« 🔵┤ Manager YAZID ├🔵 » → « YAZID ». « » si ce n'est pas une catégorie de manager."""
    m = re.search(r"Manager\s+(.+?)\s*├", str(nom_categorie or ""))
    return m.group(1).strip() if m else ""


def synchroniser(gid: str) -> Dict[str, Any]:
    """Aligne GetMySocial sur Discord. Rend un compte rendu de ce qui a bougé.

    DEUX CHOSES, et la seconde est la raison d'être de la première :

    1. Chaque manager a son groupe, même sans un seul VA. Un groupe vide dit
       « ce manager existe et n'a personne » — ce qui se voit, alors qu'un
       groupe absent ne se voit pas.
    2. Un VA dont le salon a été déplacé dans la catégorie d'un AUTRE manager
       voit son lien suivre. La catégorie Discord fait foi : c'est là qu'on
       déplace les gens à la main, donc c'est elle qui a raison.
    """
    import tickets_discord as tk
    gid = str(gid)
    equipe = str(espace(gid)["equipe"])
    bilan = {"groupes_crees": [], "deplaces": [], "sans_categorie": [], "rates": []}
    if gid not in SERVEURS:
        return bilan      # les managers de ce serveur n'ont rien a faire ici
    # la règle des pays ratée quelque part (création, model changée) : reposée
    # ici, à chaque synchro, avant tout ce qui peut s'arrêter plus bas
    try:
        reprendre_pays(gid)
    except Exception as ex:                                  # noqa: BLE001
        print(f"[lien] pays {gid} : {type(ex).__name__}: {ex}", flush=True)
    # les pages de base sans tracking (01/11/2026) qui manquent : APRÈS les
    # pays, qui recopient la variante Seren en gardant les branches telles
    # quelles ; une branche « Base <ancienne model> » est refaite ici
    try:
        reprendre_bases(gid)
    except Exception as ex:                                  # noqa: BLE001
        print(f"[lien] pages de base {gid} : {type(ex).__name__}: {ex}", flush=True)

    connus = groupes(equipe)
    if connus is None:
        bilan["rates"].append("groupes GetMySocial illisibles : rien touché")
        return bilan

    # 1. un groupe par manager, même à zéro VA
    for m in (tk.managers(gid) or []):
        nom = tk._nom_court(m)
        if not nom or nom.lower() in connus:
            continue
        if groupe_manager(equipe, nom):
            bilan["groupes_crees"].append(nom)
            connus = groupes(equipe) or connus

    # 2. les salons déplacés à la main
    code, salons = tk._api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        bilan["rates"].append(f"salons Discord illisibles (HTTP {code})")
        return bilan
    # Le nom réduit comme le lit le suivi des managers (tickets_discord) :
    # « Manager Spectrum🥷 », retapée à la main, y est la catégorie de
    # SPECTRUM — lue brute ici, elle rangeait les liens dans un groupe
    # « Spectrum🥷 », à côté du « SPECTRUM » créé à l'étape 1.
    categorie = {str(c["id"]): tk._cle_categorie(c.get("name"))
                 for c in salons if c.get("type") == 4}
    parent = {str(c["id"]): str(c.get("parent_id") or "")
              for c in salons if c.get("type") == 0}

    etat = _etat()
    liens = etat.setdefault("liens", {})
    fiches = (tk._etat().get("tickets") or {})
    ranges: Dict[str, Tuple[str, str]] = {}
    for cle, l in liens.items():
        # un lien né dans OpenScale (sans_gms) n'a rien à ranger chez GetMySocial
        if not cle.startswith(f"{gid}:") or not l.get("shortcode") or l.get("sans_gms"):
            continue
        salon = str((fiches.get(cle) or {}).get("salon") or "")
        voulu = categorie.get(parent.get(salon, ""), "")
        if not voulu:
            bilan["sans_categorie"].append(l.get("pseudo") or cle)
            continue
        if voulu.lower() == str(l.get("groupe") or "").lower():
            continue
        lid = l.get("link_id") or _id_du_lien(equipe, l["shortcode"])
        if not lid:
            bilan["rates"].append(f'{l.get("pseudo")} : lien introuvable chez GetMySocial')
            continue
        if ranger(equipe, lid, voulu):
            ranges[cle] = (voulu, lid)
            bilan["deplaces"].append(f'{l.get("pseudo")} → {voulu}')
        else:
            bilan["rates"].append(f'{l.get("pseudo")} : rangement refusé')
    if ranges:
        # le registre RELU : ranger prend des secondes par lien, et réécrire la
        # copie du début effaçait un lien créé pendant ce temps
        with _REGISTRE_VERROU:
            etat = _etat()
            liens = etat.setdefault("liens", {})
            for cle, (voulu, lid) in ranges.items():
                l = liens.get(cle)
                # supprimé ou refait entre-temps : ce n'est plus ce lien-là
                if isinstance(l, dict) and str(l.get("link_id") or lid) == str(lid):
                    l["groupe"], l["manager"], l["link_id"] = voulu, voulu, lid
            _ecrire(etat)
    # 3. Threads : l'espace n'a que les groupes de ses managers
    if espace(gid).get("groupes_managers_seuls"):
        _seulement_les_managers(gid, equipe, categorie, parent, liens, fiches, bilan)
    return bilan


def _seulement_les_managers(gid: str, equipe: str, categorie: Dict[str, str],
                            parent: Dict[str, str], liens: Dict[str, Any],
                            fiches: Dict[str, Any], bilan: Dict[str, Any]) -> None:
    """Range l'espace : un groupe par manager, et rien d'autre.

    Propriétaire, 13/10/2026, devant EMY THREADS (ABDOUL, MOMOBY, ROUCHAM,
    MANAGER) : « de base y avait 2 groupes et c'est tout, pourquoi y a
    Roucham, pourquoi y a un truc MANAGER », puis « je veux que ça soit
    automatique ». Un groupe qui ne répond plus à aucun manager (Roucham passé
    Helper, « MANAGER » né d'un surnom mal lu) est vidé de ce qu'aucune fiche
    ne tient, puis supprimé — supprimer un groupe ne supprime aucun lien, ils
    passent « sans groupe ». Dans le groupe d'un manager, un lien COUPÉ
    qu'aucune fiche ne tient (refait à neuf) en sort. Un lien actif inconnu
    reste où il est : posé à la main, peut-être. La liste des managers
    indéterminable : rien n'est touché."""
    import gms
    import tickets_discord as tk
    _fixe, _rid, liste = tk._managers_surs(gid)
    if not liste:
        bilan["rates"].append("managers indéterminables : groupes laissés tels quels")
        return
    voulus = {tk._nom_court(m).lower() for m in liste}
    # un manager parti dont la catégorie tient encore des VA garde son groupe
    # tant qu'ils n'en sont pas sortis
    for cle, l in liens.items():
        if cle.startswith(f"{gid}:") and l.get("shortcode"):
            salon = str((fiches.get(cle) or {}).get("salon") or "")
            v = categorie.get(parent.get(salon, ""), "")
            if v:
                voulus.add(v.lower())
    tenus = {str(l.get("link_id")) for cle, l in liens.items()
             if cle.startswith(f"{gid}:") and l.get("link_id")}
    connus = groupes(equipe)
    if connus is None:
        bilan["rates"].append("groupes GetMySocial illisibles : rangement remis")
        return
    for nom, grp in sorted(connus.items()):
        garde = nom in voulus
        r = gms._call_tool("list_links", {"team_id": equipe, "group_id": grp, "limit": 100})
        d = r.get("data") if r.get("ok") else None
        items = d.get("data") if isinstance(d, dict) else d
        if not isinstance(items, list):
            bilan["rates"].append(f"groupe {nom.upper()} illisible : laissé")
            continue
        sortir = [str(x.get("id")) for x in items if isinstance(x, dict) and x.get("id")
                  and str(x.get("id")) not in tenus
                  and (not garde or str(x.get("status") or "active") != "active")]
        if sortir:
            rr = gms._call_tool("remove_links_from_group",
                                {"group_id": grp, "link_ids": sortir, "team_id": equipe})
            if not rr.get("ok"):
                bilan["rates"].append(f"groupe {nom.upper()} : liens non sortis "
                                      f"({str(rr.get('error'))[:80]})")
                continue
            bilan.setdefault("sortis", []).extend(f"{s_} ({nom.upper()})" for s_ in sortir)
        if garde:
            continue
        restent = len(items) - len(sortir)
        if restent or (isinstance(d, dict) and d.get("has_more")):
            # un lien qu'une fiche tient encore dedans : l'étape 2 n'a pas pu
            # le ranger ; le groupe attend, et c'est dit
            bilan["rates"].append(f"groupe {nom.upper()} sans manager, gardé : "
                                  f"{restent} lien(s) de VA encore dedans")
            continue
        rd = gms._call_tool("delete_group", {"group_id": grp, "team_id": equipe})
        if rd.get("ok"):
            bilan.setdefault("groupes_supprimes", []).append(nom.upper())
        else:
            bilan["rates"].append(f"groupe {nom.upper()} non supprimé ({str(rd.get('error'))[:80]})")


def _id_du_lien(equipe: str, shortcode: str) -> str:
    """Retrouve l'identifiant GetMySocial d'un lien par son shortcode."""
    try:
        import gms
        r = gms.list_links_team(equipe, force_refresh=True) or {}
        for l in (r.get("links") or r.get("data") or []):
            if str(l.get("shortcode") or "") == shortcode:
                return str(l.get("id") or "")
    except Exception as e:
        print(f"[lien] recherche de {shortcode} : {type(e).__name__}: {e}", flush=True)
    return ""


# ─── Seren en pause : tout chez Emy ──────────────────────────────────────
# Propriétaire, 21/10/2026 : « tout envoyé que sur Emy, plus de Seren pour le
# moment, pour Threads et Twitter, et même pour les prochaines créations »,
# puis « ok, tout sur Emy ». Tant que SEREN_EN_PAUSE est vrai :
# - un lien neuf ne reçoit pas de variante (espace() la rend à None) ;
# - un lien neuf de Threads perd le 50/50 hérité de emythreads (creer_pour) ;
# - couper_seren éteint, à chaque passage, les A/B encore allumés de l'espace
#   du serveur, liens de VA comme liens de base (emythreads).
# Éteindre un A/B EFFACE sa variante chez GetMySocial (constaté le 21/10 :
# « Variant … not found » en la rallumant). Rien d'autre ne part : le
# tracking Seren du VA reste chez MyPuls et dans sa fiche. Pour remettre le
# 50/50 : SEREN_EN_PAUSE = False, puis remettre_seren(gid) — reprendre_variantes
# refait chaque variante vers LE MÊME tracking Seren (aucun nouveau tracking).
# COUPES_FICHIER garde chaque A/B éteint et sa config d'avant.
# Propriétaire, 24/10/2026 : « c'est fini, faut envoyer aussi sur Seren, à
# nouveau » : la pause est levée. tickets_discord._couper_seren appelle alors
# remettre_seren (sous _REPRISE), et la boucle du podium (reprendre_variantes)
# refait les variantes.
SEREN_EN_PAUSE = False
COUPES_FICHIER = DATA_DIR / "liens_seren_coupes.json"
_COUPE = __import__("threading").Lock()

# ─── Twitter : Lia seule, 30 % sans tracking ─────────────────────────────
# Propriétaire, 02/11/2026, « urgent » : « pour Twitter, uniquement pour
# Twitter, le trafic envoyé uniquement sur Lia […] only Lia 30 % sans
# tracking », puis « 70 avec tracking et 30 sans tracking, payé toujours US ».
# Un lien de VA Twitter : le tracking du VA (controle, 70 %) et la page de la
# model sans tracking (« Base Lia », 30 %), plus de Seren ni de « Base Seren ».
# Les 34 liens ont été passés à la main ce jour-là (« Base Lia » gardée sous
# son variantId) ; un lien neuf, ou repris par reprendre_bases, reçoit la même
# chose (poser_base_seule).
# Propriétaire, 03/11/2026 : « Lia seule partout » — TRUST THREADS et TRUST
# INSTAGRAM aussi, à la place de leurs quatre branches (Lia 46,7 / Seren 23,3
# / Base Lia 20 / Base Seren 10). Leurs liens sont passés ce soir-là (« Base
# Lia » gardée sous son variantId). Les trackings Seren des VA restent dans
# leurs fiches (variante.tracking, trackings_de_fiche) : leurs subs d'avant
# restent ceux du VA.
# Clé « lia_seule » de liens_va_config.json : false pour revenir à Seren (puis
# remettre les variantes : reprendre_variantes, reprendre_bases).
LIA_SEULE = {"controle": 80, "base_modele": 20}       # 70/30 jusqu'au 10/11, 80/20 depuis le 02/12
LIA_SEULE_SERVEURS = {TWITTER_ID, THREADS_ID, AGENCY_IG_ID}

# Propriétaire, 10/11/2026 : « pour TRUST Threads, Twitter, Instagram, tu peux
# remove le truc erreur stp des 30 % ». La marge sans tracking (« Base Lia »,
# 30 %) est retirée des trois TRUST : 100 % des visites sur le tracking du VA,
# liens directs, Page 1 et pages demandées d'Instagram compris. Seren reste
# retirée (sans_seren) : mettre « lia_seule » à false l'aurait ramenée, avec
# les quatre branches de SANS_TRACKING. Le code ne pose plus de « Base Lia »
# nulle part (création, reprise, pages) ; les A/B déjà posés chez GetMySocial
# s'éteignent à part, à la main, lien par lien. Clé « marge_sans_tracking » de liens_va_config.json : true
# pour la remettre — un lien passé le 10/11 garde sa note « base_seule » ok
# (et ses pages leur « bases_page ») : la reprise le sauterait, effacer ces
# notes d'abord.
MARGE_SANS_TRACKING = False
# Propriétaire, 02/12/2026 : « pour Twitter et Instagram […] quand le mec
# clique sur le lien à 20 %, comme avant », « pour TRUST Twitter et TRUST
# Instagram », puis « c'est par rapport au clic USA ». La marge revient en
# 80/20 sur ces deux serveurs seulement ; Threads reste à 100 %. Elle ne joue
# que sur les pays au tracking : hors des 17 pays, les deux branches mènent
# déjà à la page de Lia sans tracking. Les VA ont été prévenus par message
# privé le même jour, avant l'activation.
MARGE_SERVEURS = {TWITTER_ID, AGENCY_IG_ID}


def sans_seren(gid: str = "") -> bool:
    """Seren retirée des liens de ce serveur (les 3 TRUST depuis le
    03/11/2026) : ni tracking Seren créé ni variante posée. gid "" : Twitter,
    comme espace()."""
    if (str(gid) or TWITTER_ID) not in LIA_SEULE_SERVEURS:
        return False
    return config().get("lia_seule", True) is not False


def marge_sans_tracking(gid: str = "") -> bool:
    """La marge sans tracking (voir MARGE_SANS_TRACKING) : sur MARGE_SERVEURS
    (02/12/2026) ; la clé « marge_sans_tracking » de la config la force :
    true sur les trois TRUST, false nulle part."""
    v = config().get("marge_sans_tracking")
    if isinstance(v, bool):
        return v
    return MARGE_SANS_TRACKING or (str(gid) or TWITTER_ID) in MARGE_SERVEURS


def lia_seule(gid: str = "") -> Optional[Dict[str, float]]:
    """Les deux parts du 70/30 des liens de ce serveur quand Seren en est
    retirée, None sinon — et None tant que la marge sans tracking est retirée
    (10/11/2026) : plus aucune « Base Lia » posée. gid "" : Twitter, comme
    espace()."""
    if not sans_seren(gid) or not marge_sans_tracking(gid):
        return None
    return dict(LIA_SEULE)


# ─── Twitter en pages, comme TRUST INSTAGRAM ─────────────────────────────
# Propriétaire, 03/11/2026 : « mets aussi des landing pages pour Twitter comme
# pour IG ». Les 34 liens de VA sur Lia sont passés de lien direct à page ce
# soir-là (même id, même adresse : update_link avec typeLink « landing »,
# l'habillage de la page Instagram du VA 108, le tracking sur le bouton, les
# pays sur le bouton, l'A/B gardé) ; sauvegarde d'avant sur le VPS :
# data/sauvegardes_gms/twitter_avant_page_2026-11-03.json. Un lien neuf part
# de cette page (gabarit, bouton vers le profil de Lia, son bouton reçoit le
# tracking du VA). Les copies des branches de l'A/B (« Base Lia ») restent des
# liens DIRECTS : elles partent de l'ancien gabarit direct (source_variante),
# comme Agency — une copie de la page garderait son bouton. "" : liens directs.
# Propriétaire, 04/11/2026, « urgent » : « repasse toutes les pages Twitter en
# lien direct, pas de landing page » — les 34 liens repassés en direct ce
# jour-là (même id, destination = le tracking du bouton, pays sur le lien,
# A/B gardé) ; sauvegarde des pages : data/sauvegardes_gms/
# twitter_pages_avant_direct_2026-11-04.json. Un lien neuf naît direct.
# Propriétaire, 15/11/2026 : « pour les VA, Trust Instagram, Trust Twitter,
# Trust Thread, il faut que tu mettes la landing page pour tout […] en
# général […] les liens directs des VA, tu mets juste des landing pages à la
# place » — prévenu du retour du 04/11, il a confirmé (« Oui, vas-y »). Les 42
# liens directs actifs de Twitter et les 16 de Threads (plus 11 coupés sur
# Lia) sont repassés en page ce jour-là, au look Général (la page rose de
# Lia, « MY FREE 0F 🔗 » blanc, « MY TELEGRAM » dessous) : même id, même
# adresse, le tracking sur le bouton ; sauvegarde d'avant sur le VPS :
# data/sauvegardes_gms/trust_avant_pages_general_2026-11-15.json. Un lien
# neuf copie le gabarit de son équipe (GetMySocial refuse de copier d'une
# équipe à l'autre), déjà en Général : « tpltwgeneral » dans EMY TWITTER
# (deeplink au toucher du bouton), « tplthgeneral » dans EMY THREADS (deeplink
# au chargement, comme ses liens directs d'avant). Ni captcha, ni pays, ni
# safe page, ni A/B sur ces gabarits : une copie les recopierait.
# "" : les liens neufs de ce serveur redeviennent directs.
GABARIT_PAGE_TWITTER = "lnk_6afa16a808166d658bdd1e65"
GABARIT_PAGE_THREADS = "lnk_6afa16ac08166d658bdd1eab"


_espace_avec_seren = espace


def espace(gid: str = "") -> Dict[str, Any]:    # noqa: F811 — voir plus haut
    """espace() (plus haut), sans variante tant que Seren est en pause, et
    Agency VA INSTAGRAM. Enveloppe : le corps d'origine est touché par un patch
    local du VPS (99-threads-mypuls) pour Threads."""
    if str(gid) == AGENCY_IG_ID:
        c = config()
        sur = c.get("agency_ig") if isinstance(c.get("agency_ig"), dict) else {}
        e = dict(ESPACE_AGENCY_IG, **{k: v for k, v in sur.items() if v not in (None, "")})
        # Propriétaire, 24/10/2026 : « Threads, Instagram, Twitter : faut
        # envoyer aussi sur Seren ». Le 50/50 comme Twitter, mais sa variante
        # copie un lien DIRECT d'EMY IG (source_variante) : une copie de la
        # landing garderait son bouton chez Emy, et la moitié Seren finirait
        # chez Emy. Sans source : Emy seule, comme avant.
        var = (dict(VARIANTE_TWITTER)
               if mypuls_actif() and not SEREN_EN_PAUSE and e.get("source_variante") else None)
        e.update(tracking=mypuls_actif(), variante=var,
                 base_shortcode=str(c.get("base_shortcode") or c.get("modele") or "emy"))
        if sans_seren(gid):
            # Lia seule (03/11/2026) : plus de Seren ; la page de Lia à sa
            # place tant que la marge sans tracking est là (retirée le 10/11)
            e["variante"] = None
            parts = lia_seule(gid)
            if parts:
                e["base_seule"] = parts
        return e
    e = _espace_avec_seren(gid)
    if (str(gid) or TWITTER_ID) == TWITTER_ID and GABARIT_PAGE_TWITTER:
        e["source_variante"] = e.get("source_variante") or e.get("gabarit") or ""
        e.update(gabarit=GABARIT_PAGE_TWITTER, landing=True)
    if str(gid) == THREADS_ID and GABARIT_PAGE_THREADS:
        # Threads en pages (15/11/2026), ici et pas dans le corps d'origine :
        # ses lignes sont celles du patch local du VPS (99-threads-mypuls).
        # La copie d'une branche d'A/B part toujours d'un lien DIRECT
        # (emythreadsb, déjà dans ESPACE_THREADS).
        e["source_variante"] = e.get("source_variante") or e.get("gabarit") or ""
        e.update(gabarit=GABARIT_PAGE_THREADS, landing=True)
    if SEREN_EN_PAUSE:
        e["variante"] = None
    if sans_seren(gid):
        # ni tracking Seren créé, ni variante posée ; la page de base à la
        # place tant que la marge sans tracking est là (retirée le 10/11)
        e["variante"] = None
        parts = lia_seule(gid)
        if parts:
            e["base_seule"] = parts
    return e


def _noter_coupe(lid: str, **kw) -> None:
    d = _lire(COUPES_FICHIER, {})
    d = d if isinstance(d, dict) else {}
    f = (d.setdefault("liens", {})).setdefault(_sans_prefixe(lid), {})
    f.update(kw)
    safe_json.write_text(COUPES_FICHIER, json.dumps(d, ensure_ascii=False, indent=2))


def _couper_lien(gid: str, equipe: str, lid: str, shortcode: str = "", nom: str = "",
                 cle: str = "") -> Dict[str, Any]:
    """Éteint l'A/B d'un lien, noté AVANT dans COUPES_FICHIER (config d'avant,
    tracking Seren de la fiche) puis marqué dans la fiche du VA (variante.coupee).
    La fiche garde « posee » : en_attente ne la reprend pas, et le podium
    reconnaît encore les clics Seren d'avant la coupure."""
    import time as _t
    import gms
    lid = _sans_prefixe(lid)
    av = gms.lire_ab_testing(lid, equipe)
    if not av.get("ok"):
        return av
    if not av["config"].get("enabled"):
        return {"ok": True, "deja": True}
    fiche = (_etat().get("liens") or {}).get(cle) or {} if cle else {}
    _noter_coupe(lid, serveur=str(gid), equipe=equipe, shortcode=shortcode, nom=nom,
                 fiche=cle if fiche else "",
                 tracking_seren=str((fiche.get("variante") or {}).get("tracking") or ""),
                 avant=av["config"], quand=int(_t.time()), fait=False)
    r = gms.allumer_ab_testing(lid, equipe, actif=False)
    if not r.get("ok"):
        _noter_coupe(lid, erreur=str(r.get("error") or "")[:200])
        return r
    _noter_coupe(lid, fait=True, erreur="")
    if fiche:
        with _REGISTRE_VERROU:
            d = _etat()
            f = (d.get("liens") or {}).get(cle)
            if isinstance(f, dict):
                f["variante"] = dict(f.get("variante") or {}, coupee=int(_t.time()))
                _ecrire(d)
    return {"ok": True}


@_registre_sous_verrou
def _noter_eteints(gid: str, equipe: str, eteints: set) -> None:
    """Une fiche « posee » dont l'A/B est DÉJÀ éteint (à la main dans
    GetMySocial, ou bloomyy, l'essai du 21/10/2026) est marquée « coupee » elle
    aussi : sans ça, remettre_seren l'oublierait."""
    import time as _t
    d = _etat()
    vus = []
    for cle, f in (d.get("liens") or {}).items():
        fv = f.get("variante") if isinstance(f, dict) else None
        if (cle.startswith(f"{gid}:") and isinstance(fv, dict) and fv.get("posee")
                and not fv.get("coupee") and _sans_prefixe(f.get("link_id")) in eteints):
            f["variante"] = dict(fv, coupee=int(_t.time()))
            vus.append((cle, f))
    if not vus:
        return
    _ecrire(d)
    for cle, f in vus:
        _noter_coupe(f.get("link_id"), serveur=str(gid), equipe=equipe,
                     shortcode=str(f.get("shortcode") or ""), nom="", fiche=cle,
                     tracking_seren=str(f["variante"].get("tracking") or ""),
                     deja_eteint=True, quand=int(_t.time()), fait=True)


def couper_seren(gid: str) -> Dict[str, Any]:
    """Éteint les A/B encore allumés de l'espace GetMySocial de ce serveur.
    {coupes, rates, cookie?}. Lus dans la liste des liens (« ab_testing »),
    donc rien n'est appelé quand tout est déjà éteint. S'arrête au premier
    refus de cookie : le suivant échouerait pareil."""
    import time as _t
    import gms
    gid = str(gid)
    bilan: Dict[str, Any] = {"coupes": [], "rates": []}
    if not SEREN_EN_PAUSE or gid not in SERVEURS:
        return bilan
    equipe = str(espace(gid)["equipe"])
    r = gms.list_links_team(equipe, force_refresh=True) or {}
    liens = [l for l in (r.get("links") or r.get("data") or [])
             if isinstance(l, dict) and l.get("id") and isinstance(l.get("ab_testing"), dict)]
    allumes = [l for l in liens if l["ab_testing"].get("enabled")]
    _noter_eteints(gid, equipe, {_sans_prefixe(l["id"]) for l in liens
                                 if not l["ab_testing"].get("enabled")})
    if not allumes:
        return bilan
    if not _COUPE.acquire(blocking=False):
        bilan["occupe"] = True
        return bilan
    try:
        fiches = {_sans_prefixe(f.get("link_id")): cle
                  for cle, f in (_etat().get("liens") or {}).items()
                  if isinstance(f, dict) and f.get("link_id") and cle.startswith(f"{gid}:")}
        for i, l in enumerate(allumes):
            if i:
                _t.sleep(0.5)
            lid = _sans_prefixe(l["id"])
            qui = str(l.get("shortcode") or lid)
            if "seren" in str(l.get("url") or "").lower():
                # emythreads, 21/10/2026 : sa destination était Seren et sa
                # variante Emy ; l'A/B éteint, il est parti à 100 % chez Seren
                # (remis sur emy.brw/c66 à la main). Sa destination passe chez
                # Emy d'abord : on ne devine pas laquelle.
                bilan["rates"].append(f"{qui} : destination Seren ({l.get('url')}), A/B laissé")
                continue
            rc = _couper_lien(gid, equipe, lid, qui, str(l.get("display_name") or ""),
                              fiches.get(lid, ""))
            if rc.get("ok"):
                bilan["coupes"].append(qui)
                continue
            bilan["rates"].append(f'{qui} : {rc.get("error")}')
            if rc.get("cookie"):
                bilan["cookie"] = True
                break
    finally:
        _COUPE.release()
    return bilan


def remettre_seren(gid: str) -> Dict[str, Any]:
    """Le chemin du retour au 50/50, SEREN_EN_PAUSE remis à False : les fiches
    coupées repassent « à poser », et reprendre_variantes refait leur variante
    vers leur tracking Seren déjà créé. Les liens sans fiche (emythreads, les
    premiers liens de Threads) se refont à la main : leur config d'avant est
    dans COUPES_FICHIER."""
    if SEREN_EN_PAUSE:
        return {"ok": False, "erreur": "SEREN_EN_PAUSE est encore vrai"}
    gid = str(gid)
    # sous le verrou de reprendre_variantes : réécrire l'état pendant qu'elle
    # note un tracking Seren tout juste créé l'effacerait, et le passage
    # suivant en créerait un second chez MyPuls, à vie
    if not _REPRISE.acquire(blocking=False):
        return {"ok": False, "occupe": True, "erreur": "reprise des variantes en cours"}
    try:
        return _remettre_seren(gid)
    finally:
        _REPRISE.release()


@_registre_sous_verrou
def _remettre_seren(gid: str) -> Dict[str, Any]:
    d = _etat()
    n = 0
    for cle, f in (d.get("liens") or {}).items():
        fv = f.get("variante") if isinstance(f, dict) else None
        if cle.startswith(f"{gid}:") and isinstance(fv, dict) and fv.get("coupee"):
            f["variante"] = dict({k: v for k, v in fv.items() if k != "coupee"},
                                 posee=False, essais=0, a_verifier=False)
            n += 1
    if n:
        _ecrire(d)
    return {"ok": True, "a_reposer": n}


# Le tracking Seren d'un VA d'Agency doit s'appeler « Instagram VA n @pseudo » :
# _creer_ou_reprendre REPREND un tracking existant du même nom chez la même
# créatrice, et « Twitter VA n » (le nom du corps d'origine) donnerait au VA
# d'Agency le tracking du VA n de Twitter. Le patch du VPS 99-threads-mypuls
# nomme par la plateforme ; s'il venait à tomber, rien n'est créé pour Agency.
_poser_variante_sans_garde = poser_variante


def poser_variante(gid: str, uid: str) -> Dict[str, Any]:   # noqa: F811
    if str(gid) == AGENCY_IG_ID:
        import inspect
        try:
            source = inspect.getsource(_poser_variante_sans_garde)
        except (OSError, TypeError):
            source = ""
        if 'e["plateforme"]} VA' not in source:
            return {"ok": False, "erreur": "trackings Seren d'Agency nommés « Twitter VA » "
                                          "(patch 99-threads-mypuls absent) : rien créé"}
    r = _poser_variante_sans_garde(gid, uid)
    # un A/B tout juste posé n'a que Seren : les pages de base suivent
    # aussitôt (SANS_TRACKING). Ici, dans l'enveloppe, pas dans le corps :
    # le patch 99-threads-mypuls du VPS réécrit une ligne de celui-ci. Un échec
    # laisse le lien à deux branches, qui marche, et reprendre_bases le refait
    if r.get("ok") and not r.get("deja"):
        r = dict(r, bases=_bases_apres_variante(str(gid), str(uid)))
    return r


# ─── 30 % sans tracking : les pages de base dans l'A/B ───────────────────
# Voir SANS_TRACKING. Une branche de plus = une variante de plus, copie figée
# d'un lien temporaire vers le compte OnlyFans de la model, comme la variante
# Seren (poser_variante) : GetMySocial ne prend pas d'URL pour une variante.
# Méthode des 54 liens du 01/11/2026 : POST de l'écran A/B avec la variante
# Seren gardée (son variantId, sans source) et les deux pages neuves.
#: Au-delà, un lien dont les pages de base échouent encore attend la main
#: (« bases_a_verifier » dans sa fiche).
ESSAIS_BASES = 3
#: Entre deux liens repris : GetMySocial limite le débit.
PAUSE_BASES_S = 1.0
#: Liens LUS par passage de synchroniser (voir reprendre_bases) : une lecture
#: de l'A/B chacun, de quoi reconnaître les 54 liens du 01/11 en quatre passages.
BASES_PAR_PASSE = 15
#: Dont VRAIMENT posés : copies temporaires, règle des pays, enregistrement,
#: relecture, ~16 appels GetMySocial par lien. synchroniser tourne dans la
#: boucle du podium : quinze poses d'affilée la bloqueraient plusieurs
#: minutes. Les suivants sont lus puis reportés, en tête au passage suivant.
BASES_POSEES_PAR_PASSE = 3
#: Un A/B éteint chez GetMySocial (fiche posée, non coupée) ne compte pas
#: d'essai : relu à chaque passage, il coûtait pour toujours une lecture de
#: l'API privée, une seconde de pause dans la boucle du podium et une
#: réécriture de liens_va.json toutes les 30 min (relecture du 01/11/2026).
#: Il n'est relu qu'au bout de ce délai.
RELIRE_ETEINT_S = 6 * 3600
#: « bases_quand » : le dernier passage noté (réussi ou non), l'ordre de la
#: reprise. « bases_perdues » : variantId de pages de base que GetMySocial dit
#: introuvables, refaites en copies neuves au lieu d'être gardées.
_CLES_BASES = ("bases", "bases_essais", "bases_a_verifier", "bases_erreur", "bases_pour",
               "bases_quand", "bases_perdues", "bases_eteint")


def parts_sans_tracking() -> Optional[Dict[str, float]]:
    """Les quatre parts de l'A/B d'un lien de VA (voir SANS_TRACKING) ; None
    quand la clé « sans_tracking » de la config les coupe ({} ou false). Une
    clé mal écrite lève ValueError plutôt que de deviner : des parts qui ne
    font pas 100 seraient refusées par GetMySocial ou, pire, enregistrées."""
    p = config().get("sans_tracking", True)
    if p is False or p is None or (isinstance(p, dict) and not p):
        return None
    if p is True:
        p = {}
    if not isinstance(p, dict):
        raise ValueError('clé « sans_tracking » illisible : {} / false, ou {"controle": …}')
    inconnues = sorted(set(p) - set(SANS_TRACKING))
    if inconnues:
        raise ValueError(f"clé « sans_tracking » : parts inconnues {inconnues}")
    parts: Dict[str, float] = {}
    for k, defaut in SANS_TRACKING.items():
        try:
            x = round(float(p.get(k, defaut)), 1)
        except (TypeError, ValueError):
            raise ValueError(f"clé « sans_tracking » : {k} illisible ({p.get(k)!r})") from None
        if not 0 < x < 100:
            raise ValueError(f"clé « sans_tracking » : {k} hors de 0-100 ({x})")
        parts[k] = x
    if abs(sum(parts.values()) - 100) > 0.05:
        raise ValueError(f"clé « sans_tracking » : les parts font {round(sum(parts.values()), 1)}, pas 100")
    return parts


def _poids(x: Any) -> Any:
    """Un poids au dixième, entier s'il l'est (« 20 », pas « 20.0 ») : la forme
    envoyée le 01/11/2026 sur les 54 liens, et relue telle quelle."""
    x = round(float(x), 1)
    return int(x) if x.is_integer() else x


def _proche(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.05
    except (TypeError, ValueError):
        return False


def nom_de_page(page: Any) -> str:
    """« Lia » pour https://onlyfans.com/liasxcret : le nom court d'une model,
    celui de sa branche « Base Lia ». Lu dans la table des comptes OnlyFans du
    site (revenus_segments.COMPTES_OF), comme profil_of : une seule table, deux
    auraient fini par se contredire — et un nom qui change ferait refaire la
    branche de chaque lien. Une page que la table ne connaît pas garde son
    pseudo. "" quand la table est illisible : sans elle, « Base liasxcret »
    ne reconnaîtrait plus les « Base Lia » déjà posées, et les referait."""
    b = base_de(page)
    pseudo = b.rsplit("/", 1)[-1] if b else ""
    if not pseudo:
        return ""
    try:
        from revenus_segments import COMPTES_OF
        noms = {str(ps).lower(): str(nom) for nom, ps in COMPTES_OF.values() if ps and nom}
    except Exception:                                        # noqa: BLE001
        return ""
    return noms.get(pseudo.lower()) or pseudo


class _Destination(str):
    """Ce que rend _page_du_lien : une chaîne, comme avant (comparée,
    formatée telle quelle), qui porte aussi `erreur`, le texte de GetMySocial
    quand il n'a pas répondu."""
    erreur = ""


def _erreur_lue(vraie: Any) -> str:
    """« (lecture : … ) » à ajouter à un refus quand la destination n'a pas
    pu être lue : sans le texte de GetMySocial (« Error 429 … RATE_LIMITED »,
    « Quota GetMySocial epuise … »), pages_va comptait la panne comme un vrai
    refus et figeait le 70/30 d'une page « à vérifier » au 3e passage."""
    e = str(getattr(vraie, "erreur", "") or "")
    return f" (lecture : {e[:120]})" if e else ""


def _erreur_adresse(r: Any) -> str:
    """« (adresse non posée : … ) » à ajouter au refus « la copie temporaire
    pointe sur … » : gms.duplicate_link rend dans « erreur_url » le texte de
    la mise à jour d'adresse qui a échoué. Sans lui, un 429 sur cette mise à
    jour passait pour un vrai refus (pages_va.erreur_passagere ne voyait
    que l'adresse de la source, seren.vale) : 3 passages, et le 70/30 d'une
    page restait « à vérifier » 24 h à 100 % sur le tracking du VA."""
    e = str((r.get("erreur_url") if isinstance(r, dict) else "") or "")
    return f" (adresse non posée : {e[:120]})" if e else ""


def _page_du_lien(lid: str, equipe: str) -> str:
    """Le compte OnlyFans vers lequel le lien mène vraiment (sa destination,
    ou le bouton OnlyFans d'une landing), "" si GetMySocial se tait — avec,
    dans ce cas, son texte d'erreur dans `.erreur` (_Destination)."""
    import gms
    lu = gms.get_link(lid, equipe)
    l = lu.get("link") if lu.get("ok") else None
    if not isinstance(l, dict):
        vide = _Destination("")
        vide.erreur = str(lu.get("error") or ("réponse vide" if lu.get("ok") else "lecture refusée"))
        return vide
    if l.get("type") == "landing":
        of = [b for b in l.get("buttons") or [] if isinstance(b, dict) and _RE_OF.match(str(b.get("url") or ""))]
        return base_de(of[0].get("url")) if of else ""
    return base_de(l.get("url"))


def poser_bases(gid: str, uid: str, poser: bool = True) -> Dict[str, Any]:
    """Les deux pages de base sans tracking dans l'A/B du lien d'un VA, à côté
    de sa variante Seren (voir SANS_TRACKING). Rend {ok, deja?, pose?,
    reporte?, eteint?, cookie?, erreur}.

    Ne touche à rien quand l'A/B est éteint (Seren en pause), ou d'une forme
    inattendue (variante inconnue, Seren absente ou en double). Les branches
    déjà là sous leur nom et leur poids (« Base Lia », « Base Seren » des 54
    liens du 01/11/2026) sont reconnues : « deja », rien réécrit. Le résultat
    est noté dans la fiche (variante.bases, ou un compte d'essais ; au bout de
    ESSAIS_BASES, « bases_a_verifier » et plus de reprise automatique).
    `poser` faux : lecture seule, un lien à poser rend « reporte » sans rien
    noter (le plafond de reprendre_bases). « pose » : la pose a été tentée
    (les ~16 appels), réussie ou non. N'interrompt jamais l'appelant."""
    gid, uid = str(gid), str(uid)
    suivi: Dict[str, Any] = {}
    try:
        r = _poser_bases(gid, uid, poser, suivi)
    except Exception as ex:                                  # noqa: BLE001
        r = {"ok": False, "erreur": f"{type(ex).__name__}: {str(ex)[:120]}"}
    if suivi.get("pose"):
        r = dict(r, pose=True)
    if not (r.get("coupe") or r.get("config") or r.get("hors_sujet") or r.get("reporte")):
        try:
            _noter_bases(gid, uid, r)
        except Exception as ex:                              # noqa: BLE001
            print(f"[lien] pages de base {gid}:{uid} non notées : {type(ex).__name__}: {ex}",
                  flush=True)
    return r


def _poser_bases(gid: str, uid: str, poser: bool = True,
                 suivi: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    import secrets
    import gms
    try:
        parts = parts_sans_tracking()
    except ValueError as ex:
        return {"ok": False, "config": True, "erreur": str(ex)}
    if parts is None:
        return {"ok": True, "coupe": True, "erreur": ""}
    e = espace(gid)
    l = lien_de(gid, uid)
    fv = l.get("variante") or {}
    if not fv.get("posee") or fv.get("coupee"):
        return {"ok": False, "hors_sujet": True, "erreur": "pas de variante posée sur ce lien"}
    v = e.get("variante") or {}
    # le partage par model ne bouge pas : la part Seren (tracking + page) est
    # le poids de la variante. Changé d'un côté seulement (« variante » :
    # {"poids": 50}), les pages de base ramèneraient en silence à 2/3 - 1/3
    if v.get("poids") is not None and not _proche(parts["variante"] + parts["base_variante"], v["poids"]):
        return {"ok": False, "config": True,
                "erreur": f'parts sans tracking {parts} incohérentes avec le poids de la '
                          f'variante ({v["poids"]}) : rien posé'}
    equipe, lid = str(e["equipe"]), str(l.get("link_id") or "")
    pages = {"base_modele": base_de(l.get("tracking")), "base_variante": base_de(fv.get("tracking"))}
    if not (lid and all(pages.values())):
        return {"ok": False, "erreur": "lien, tracking ou tracking de la variante manquant (hors OnlyFans ?)"}
    if pages["base_modele"] == pages["base_variante"]:
        return {"ok": False, "erreur": f'la model du lien et la variante ont la même page ({pages["base_modele"]})'}
    noms = {k: nom_de_page(p) for k, p in pages.items()}
    if not all(noms.values()):
        return {"ok": False, "erreur": "nom de model illisible (revenus_segments) : rien touché"}
    noms = {k: f"Base {n}"[:40] for k, n in noms.items()}
    modele_v = str(fv.get("modele") or v.get("modele") or "Seren")

    lu = gms.lire_ab_testing(lid, equipe)
    if not lu.get("ok"):
        return {"ok": False, "cookie": bool(lu.get("cookie")),
                "erreur": "A/B illisible : " + str(lu.get("error") or "")[:120]}
    cfg = lu.get("config") or {}
    if not cfg.get("enabled"):
        return {"ok": False, "eteint": True, "erreur": "A/B éteint : rien posé"}
    vs = [x for x in cfg.get("variants") or [] if isinstance(x, dict)]
    seren = [x for x in vs if str(x.get("name") or "") == modele_v]
    autres = [x for x in vs if str(x.get("name") or "") != modele_v]
    # toute autre variante qu'une page de base serait effacée par
    # l'enregistrement, qui remplace la liste entière : on ne devine pas
    if (len(seren) != 1 or not seren[0].get("variantId") or len(autres) > 2
            or len({x.get("name") for x in autres}) != len(autres)
            or any(not str(x.get("name") or "").startswith("Base ") or not x.get("variantId")
                   for x in autres)):
        return {"ok": False, "inattendu": True, "erreur": f"A/B inattendu, rien touché : {str(cfg)[:160]}"}
    s = seren[0]
    # « bases_pour » : la page pour laquelle les branches ont été faites. Le
    # lien passé sur une autre model (passer_sur) : « Base Seren » garde son
    # nom, mais sa règle des pays mène encore chez l'ancienne — refaites toutes deux
    refaire = bool(fv.get("bases_pour")) and fv.get("bases_pour") != pages["base_modele"]
    # une page que GetMySocial a dite introuvable à un enregistrement
    # (« Variant <id> not found ») n'est plus renvoyée par son id, même si la
    # lecture la montre encore : elle serait refusée à chaque passage
    perdues = {str(x) for x in fv.get("bases_perdues") or []}
    gardees = {} if refaire else {
        k: x for k, x in ((k, next((y for y in autres if y.get("name") == n), None))
                          for k, n in noms.items()) if x and str(x.get("variantId")) not in perdues}
    if (len(gardees) == 2 and len(autres) == 2 and _proche(cfg.get("controlWeight"), parts["controle"])
            and _proche(s.get("weight"), parts["variante"])
            and all(_proche(x.get("weight"), parts[k]) for k, x in gardees.items())):
        return {"ok": True, "deja": True, "base": pages["base_modele"], "erreur": ""}
    if not poser:
        # le plafond des vraies poses de ce passage est atteint (voir
        # BASES_POSEES_PAR_PASSE) : lu, pas posé, et pas un essai
        return {"ok": False, "reporte": True,
                "erreur": "pose reportée au passage suivant (plafond du passage)"}
    if suivi is not None:
        # d'ici, une vraie pose : c'est elle que reprendre_bases plafonne
        suivi["pose"] = True

    # la destination du lien fait foi, pas la fiche : en retard sur
    # GetMySocial, elle ferait poser la page d'une autre model
    vraie = _page_du_lien(lid, equipe)
    if vraie != pages["base_modele"]:
        return {"ok": False, "erreur": f'le lien mène à {vraie or "?"}, sa fiche à '
                                       f'{pages["base_modele"]} : rien touché{_erreur_lue(vraie)}'}
    source = str(e.get("source_variante") or e.get("gabarit") or "")
    if not source:
        return {"ok": False, "erreur": "aucun lien source pour les copies temporaires"}
    copies, neuves = [], {}
    try:
        for k in ("base_modele", "base_variante"):
            if k in gardees:
                continue
            r = gms.duplicate_link(source, "abtmp" + secrets.token_hex(5),
                                   f'{noms[k].lower()} - {l.get("shortcode") or uid}'[:60],
                                   pages[k], equipe)
            tmp = r.get("link") if isinstance(r.get("link"), dict) else {}
            tid = str(tmp.get("id") or "")
            if tid:
                copies.append(tid)
            if not (r.get("ok") and tid):
                return {"ok": False, "erreur": f'GetMySocial : copie temporaire refusée '
                                               f'({str(r.get("error"))[:100]})'}
            # duplicate_link avale un échec de sa mise à jour d'adresse : la
            # copie garderait celle de sa source (un tracking, une autre page)
            if str(tmp.get("url") or "").strip().rstrip("/").lower() != pages[k].lower():
                return {"ok": False, "erreur": f'GetMySocial : la copie temporaire pointe sur '
                                               f'{tmp.get("url") or "?"}, pas sur {pages[k]}{_erreur_adresse(r)}'}
            # copie figée : sa règle des pays se pose avant l'A/B, ou jamais.
            # Les autres pays vont au compte de la model du LIEN (voir PAYS_CIBLES)
            pays = poser_pays(tid, equipe, pages["base_modele"])
            if not pays.get("ok"):
                return {"ok": False, "erreur": f'pays non filtrés sur la copie {noms[k]} '
                                               f'({pays.get("erreur")})'}
            neuves[k] = tid
        variantes = [{"variantId": s["variantId"], "sourceLinkId": None, "sourceTemplateId": None,
                      "name": s.get("name") or modele_v, "weight": _poids(parts["variante"]),
                      "description": s.get("description") or ""}]
        for k in ("base_modele", "base_variante"):
            x = gardees.get(k)
            variantes.append({"variantId": x["variantId"] if x else None,
                              "sourceLinkId": None if x else _sans_prefixe(neuves[k]),
                              "sourceTemplateId": None, "name": noms[k], "weight": _poids(parts[k]),
                              "description": (x.get("description") if x else "")
                              or "Variant based on another link"})
        p = gms._ab_prive("POST", lid, equipe, {"enabled": True, "controlWeight": _poids(parts["controle"]),
                                                "variants": variantes})
    finally:
        for tid in copies:
            rd = gms.delete_link(tid)
            if not rd.get("ok"):
                # restée dans l'espace des VA : à effacer à la main, et c'est dit
                print(f"[lien] copie temporaire {tid} non supprimée : {str(rd.get('error'))[:100]}",
                      flush=True)
    if not p.get("ok"):
        err = str(p.get("error") or "A/B refusé")[:160]
        if not re.search(r"variant\b.*not\s+found", err, re.I):
            return {"ok": False, "cookie": bool(p.get("cookie")), "erreur": "GetMySocial : " + err}
        # « Variant <id> not found » (bloomvelvetyy, 01/11/2026) : une variante
        # renvoyée par son variantId n'existe plus chez GetMySocial, quoi qu'en
        # dise la lecture. L'enregistrement en renvoie jusqu'à trois ainsi
        # (Seren, et les pages de base gardées) : l'id cité dit laquelle. Tout
        # mettre sur Seren envoyait à la main un lien qui se répare seul
        envoyes = {str(s["variantId"]): modele_v}
        envoyes.update({str(x["variantId"]): noms[k] for k, x in gardees.items()})
        cites = [vid for vid in envoyes
                 if re.search(r"(?<![\w-])" + re.escape(vid) + r"(?![\w-])", err)]
        pages_perdues = [vid for vid in cites if vid != str(s["variantId"])]
        if pages_perdues and str(s["variantId"]) not in cites:
            # une page de base se refait sans rien perdre : copie neuve au
            # passage suivant (« bases_perdues »), un essai comme un autre
            return {"ok": False, "cookie": bool(p.get("cookie")), "bases_perdues": pages_perdues,
                    "erreur": f'page {", ".join(envoyes[v] for v in pages_perdues)} '
                              f'({", ".join(pages_perdues)}) introuvable chez GetMySocial, '
                              f'refaite en copie neuve au passage suivant : {err}'}
        # Seren citée, ou seule renvoyée par son id : elle se refait à neuf, à
        # la main, pas d'improvisation ici. Un id qu'on ne reconnaît pas : la
        # main aussi, plutôt que deviner quelle branche jeter
        quoi = (f"variante {modele_v}" if str(s["variantId"]) in cites or not gardees
                else "variante d'id non reconnu (ni Seren ni une page gardée)")
        return {"ok": False, "cookie": bool(p.get("cookie")), "perdue": True,
                "erreur": f"{quoi} introuvable chez GetMySocial, à refaire : {err}"}
    relu = gms.lire_ab_testing(lid, equipe)
    rc = relu.get("config") if relu.get("ok") else None
    if not isinstance(rc, dict):
        return {"ok": False, "cookie": bool(relu.get("cookie")),
                "erreur": "A/B enregistré, relecture impossible : " + str(relu.get("error") or "")[:100]}
    rv = [x for x in rc.get("variants") or [] if isinstance(x, dict)]
    par_nom = {str(x.get("name") or ""): x for x in rv}
    voulu = {variantes[0]["name"]: parts["variante"], noms["base_modele"]: parts["base_modele"],
             noms["base_variante"]: parts["base_variante"]}
    if not (rc.get("enabled") and len(rv) == 3 and set(par_nom) == set(voulu)
            and _proche(rc.get("controlWeight"), parts["controle"])
            and all(_proche(par_nom[n].get("weight"), w) for n, w in voulu.items())
            and par_nom[variantes[0]["name"]].get("variantId") == s["variantId"]):
        return {"ok": False, "erreur": f"A/B relu autrement : {str(rc)[:160]}"}
    return {"ok": True, "base": pages["base_modele"], "erreur": ""}


@_registre_sous_verrou
def _noter_bases(gid: str, uid: str, r: Dict[str, Any]) -> None:
    """Le résultat de poser_bases dans la fiche du VA (variante.bases…), la
    fiche RELUE au moment de noter : une pose dure plusieurs secondes."""
    import time as _t
    d = _etat()
    f = (d.get("liens") or {}).get(f"{gid}:{uid}")
    if not isinstance(f, dict):
        return
    fv = dict(f.get("variante") or {})
    maintenant = int(_t.time())
    actuelle = base_de(f.get("tracking"))
    if r.get("ok") and r.get("base") and r.get("base") == actuelle:
        fv.update(bases=True, bases_erreur="", bases_essais=0, bases_a_verifier=False,
                  bases_pour=str(r["base"]), bases_quand=maintenant)
        fv.pop("bases_perdues", None)
        fv.pop("bases_eteint", None)
    elif r.get("ok"):
        # posées (ou reconnues) pour la page lue au début, mais la fiche a
        # changé de model depuis : un passer_sur tombé pendant la pose, qui a
        # noté « bases » : false. Un true ici l'écrasait, et « Base <ancienne> »
        # restait à vie. bases_pour = la page pour laquelle elles sont faites :
        # reprendre_bases refait les deux. Pas un essai : le lien n'y est pour rien
        fv.update(bases=False, bases_pour=str(r.get("base") or fv.get("bases_pour") or ""),
                  bases_erreur=f'pages faites pour {r.get("base") or "?"}, le lien est passé sur '
                               f'{actuelle or "?"} entre-temps : à refaire',
                  bases_quand=maintenant)
        fv.pop("bases_perdues", None)
        fv.pop("bases_eteint", None)
    else:
        # un cookie refusé ne dit rien du lien : pas un essai. Un A/B éteint
        # non plus : compté, le lien passait « à vérifier » au bout de
        # ESSAIS_BASES passages et n'était plus jamais repris une fois rallumé.
        # Une variante Seren perdue ne reviendra pas d'elle-même : la main tout
        # de suite, plutôt que deux copies temporaires de plus à chaque passage
        n = int(fv.get("bases_essais") or 0) + (0 if r.get("cookie") or r.get("eteint") else 1)
        if r.get("perdue"):
            n = max(n, ESSAIS_BASES)
        if r.get("bases_perdues"):
            fv["bases_perdues"] = sorted({str(x) for x in fv.get("bases_perdues") or []}
                                         | {str(x) for x in r["bases_perdues"]})
        fv.update(bases=False, bases_erreur=str(r.get("erreur") or "")[:300], bases_essais=n,
                  bases_a_verifier=n >= ESSAIS_BASES, bases_quand=maintenant,
                  bases_eteint=bool(r.get("eteint")))
    f["variante"] = fv
    _ecrire(d)


def _bases_apres_variante(gid: str, uid: str) -> Dict[str, Any]:
    """poser_bases juste après un A/B neuf (création, reprise, retour de
    Seren). L'A/B neuf n'a que Seren : la fiche oublie ses anciennes pages de
    base avant, sinon « bases » : true d'avant la coupure les ferait sauter
    par la reprise. Jamais d'exception : le lien est déjà en service."""
    try:
        # D'ABORD oublier, AVANT de lire la config : l'A/B neuf n'a que Seren
        # quelle que soit la règle. Oublié après, une sortie anticipée (pages
        # coupées, clé « sans_tracking » mal écrite) gardait « bases » : true
        # d'avant la coupure — _remettre_seren ne retire que « coupee » — et la
        # reprise sautait ce lien pour toujours une fois la règle revenue
        with _REGISTRE_VERROU:
            d = _etat()
            f = (d.get("liens") or {}).get(f"{gid}:{uid}")
            if (isinstance(f, dict) and isinstance(f.get("variante"), dict)
                    and any(k in f["variante"] for k in _CLES_BASES)):
                f["variante"] = {k: x for k, x in f["variante"].items() if k not in _CLES_BASES}
                _ecrire(d)
        try:
            if parts_sans_tracking() is None:
                return {"ok": True, "coupe": True, "erreur": ""}
        except ValueError as ex:
            print(f"[lien] pages de base {gid}:{uid} : {ex}", flush=True)
            return {"ok": False, "config": True, "erreur": str(ex)}
        r = poser_bases(gid, uid)
    except Exception as ex:                                  # noqa: BLE001
        r = {"ok": False, "erreur": f"{type(ex).__name__}: {str(ex)[:120]}"}
    if not r.get("ok"):
        print(f"[lien] pages de base {gid}:{uid} non posées : {r.get('erreur')}", flush=True)
    return r


def reprendre_bases(gid: str) -> Dict[str, Any]:
    """Pose les pages de base qui manquent : fiches en service, variante posée
    et pas coupée, « bases » pas encore vraie ni à vérifier. Les 54 liens
    passés à la main le 01/11/2026 n'ont pas la clé : une lecture chacun, ils
    sont reconnus et notés, sans rien réécrire. Même garde que
    reprendre_variantes : cookie utilisable, un passage à la fois, arrêt au
    premier refus de cookie. Tourne avec synchroniser (toutes les 30 min).
    BASES_PAR_PASSE liens LUS au plus par passage, dont BASES_POSEES_PAR_PASSE
    vraiment posés ; les autres à poser sont reportés (« reportes »). Rend
    {poses, deja, rates, a_verifier, eteints, reportes, restent, cookie?,
    config?, occupe?} ; « restent » : à reprendre au passage suivant, les
    reportés compris."""
    import time as _t
    import gms
    gid = str(gid)
    if sans_seren(gid):
        # Seren retirée : la page de base seule, ou rien du tout depuis que la
        # marge sans tracking est retirée (10/11/2026) — surtout pas les
        # quatre branches plus bas, qui remettraient Seren
        if lia_seule(gid):
            return reprendre_base_seule(gid)
        return {"poses": [], "deja": [], "rates": [], "a_verifier": [], "restent": 0}
    bilan: Dict[str, Any] = {"poses": [], "deja": [], "rates": [], "a_verifier": [],
                             "eteints": [], "reportes": [], "restent": 0}
    if SEREN_EN_PAUSE or gid not in SERVEURS:
        return bilan
    try:
        if parts_sans_tracking() is None:
            return bilan
    except ValueError as ex:
        bilan["config"] = str(ex)
        print(f"[lien] pages de base {gid} : {ex}", flush=True)
        return bilan
    liens = _etat().get("liens") or {}

    def dernier(c: str) -> int:
        try:
            return int(liens[c]["variante"].get("bases_quand") or 0)
        except (TypeError, ValueError):
            return 0
    # les moins récemment essayés d'abord : un A/B éteint (qui ne compte plus
    # d'essai) ou un lien qui échoue reprendrait sinon les mêmes places à
    # chaque passage, et les suivants n'auraient jamais leur tour. Un reporté
    # n'est pas noté : il garde sa place en tête
    a_faire = sorted(
        (c for c, f in liens.items()
         if c.startswith(f"{gid}:") and isinstance(f, dict) and f.get("link_id")
         and f.get("actif") is not False and isinstance(f.get("variante"), dict)
         and f["variante"].get("posee") and not f["variante"].get("coupee")
         and f["variante"].get("bases") is not True and not f["variante"].get("bases_a_verifier")
         and not (f["variante"].get("bases_eteint") and _t.time() - dernier(c) < RELIRE_ETEINT_S)),
        key=lambda c: (dernier(c), c))
    if not a_faire:
        return bilan
    bilan["restent"] = len(a_faire)
    ck = gms.get_session_cookie()
    exp = gms.cookie_expiration(ck) if ck else None
    if not ck or (exp and exp < _t.time()) or _etat().get("cookie_refuse") == _empreinte(ck):
        bilan["cookie"] = True
        return bilan
    # le même écran A/B que reprendre_variantes et reprendre_pays : pas en même temps
    if not _REPRISE.acquire(blocking=False):
        bilan["occupe"] = True
        return bilan
    # synchroniser tourne DANS la boucle du podium (web_upload._sync_liens_va) :
    # les 54 liens du 01/11 d'un coup la bloqueraient une bonne minute, et une
    # vraie pose coûte ~16 appels là où une lecture en coûte un. Le reste au
    # passage suivant, et c'est dit
    examines, tentees = 0, 0
    try:
        for i, cle in enumerate(a_faire[:BASES_PAR_PASSE]):
            if i:
                _t.sleep(PAUSE_BASES_S)
            examines += 1
            uid = cle.split(":", 1)[1]
            qui = lien_de(gid, uid).get("shortcode") or cle
            r = poser_bases(gid, uid, poser=tentees < BASES_POSEES_PAR_PASSE)
            if r.get("pose"):
                tentees += 1
            if r.get("reporte"):
                bilan["reportes"].append(qui)
                continue
            if r.get("config"):
                bilan["config"] = r.get("erreur")    # le suivant échouerait pareil
                break
            fv = lien_de(gid, uid).get("variante") or {}
            if r.get("ok") and fv.get("bases") is True:
                (bilan["deja"] if r.get("deja") else bilan["poses"]).append(qui)
                continue
            if r.get("ok"):
                # posées, mais la fiche a changé de model entre-temps (_noter_bases)
                bilan["rates"].append(f'{qui} : {fv.get("bases_erreur") or "non noté"}')
                continue
            if r.get("eteint"):
                bilan["eteints"].append(qui)
                continue
            (bilan["a_verifier"] if fv.get("bases_a_verifier") else bilan["rates"]).append(
                f'{qui} : {r.get("erreur")}')
            if r.get("cookie"):
                with _REGISTRE_VERROU:
                    d = _etat()
                    d["cookie_refuse"] = _empreinte(ck)
                    _ecrire(d)
                bilan["cookie"] = True
                break
    finally:
        _REPRISE.release()
    bilan["restent"] = len(a_faire) - examines + len(bilan["reportes"])
    if (any(bilan[k] for k in ("poses", "deja", "rates", "a_verifier", "eteints", "restent"))
            or bilan.get("config")):
        print(f"[lien] pages de base {gid} : posées {bilan['poses'][:10]}, déjà là "
              f"{len(bilan['deja'])}, ratées {bilan['rates'][:5]}, à vérifier "
              f"{bilan['a_verifier'][:5]}, A/B éteints {bilan['eteints'][:5]}, "
              f"restent {bilan['restent']}"
              + (f" (dont {len(bilan['reportes'])} poses reportées, plafond "
                 f"{BASES_POSEES_PAR_PASSE} par passage : {bilan['reportes'][:5]})"
                 if bilan["reportes"] else "")
              + (f", config : {bilan['config']}" if bilan.get("config") else ""), flush=True)
    return bilan


# ─── Passer le lien d'un VA sur une autre modèle ─────────────────────────
# Propriétaire, 28/10/2026 : « pour Twitter tu peux basculer sur l'autre,
# Instagram aussi et sur Threads aussi en 50/50 avec Seren, crée les trackings
# et tout », puis « il faut additionner les subs de Emy, Lia et Seren ». Le
# lien GARDE son adresse (ce que le VA a déjà posté marche encore) et sa
# moitié Seren ; seule sa destination passe sur un tracking neuf chez la
# nouvelle modèle, au MÊME nom que l'ancien (« Twitter VA 32 @bid_a » : le
# podium y lit le numéro du VA). L'ancien tracking reste dans la fiche
# (« anciens_trackings ») : ses abonnés, ceux d'avant la bascule et ceux qui
# arrivent encore, comptent toujours pour le VA. JESSY LE RETOUR (les comptes
# internes, VA 41) n'a pas de fiche ici : la bascule ne le touche pas.


def anciens_trackings(f: Dict[str, Any]) -> list:
    """Les trackings qu'un lien portait avant de passer sur une autre modèle."""
    return [str(t) for t in ((f or {}).get("anciens_trackings") or []) if t]


def trackings_de_fiche(f: Dict[str, Any]) -> list:
    """Tous les trackings d'une fiche, sans doublon : le sien, celui de sa
    variante, ses anciens. Ce qu'on additionne pour connaître ses abonnés."""
    f = f or {}
    out: list = []
    for t in [f.get("tracking"), (f.get("variante") or {}).get("tracking")] + anciens_trackings(f):
        if t and str(t) not in out:
            out.append(str(t))
    return out


def _lire_lien(lid: str, equipe: str) -> Optional[Dict[str, Any]]:
    """Le lien tel que GetMySocial le rend (get_link), None s'il se tait."""
    import gms
    lu = gms._call_tool("get_link", {"link_id": lid, "team_id": equipe})
    d = lu.get("data") if lu.get("ok") else None
    if isinstance(d, dict) and isinstance(d.get("data"), dict) and "type" not in d:
        d = d["data"]
    return d if isinstance(d, dict) else None


def passer_sur(gid: str, uid: str, creator_id: int, profil_of: str) -> Dict[str, Any]:
    """Le lien de ce VA passe sur la modèle `creator_id` (MyPuls), dont le
    profil OnlyFans est `profil_of` (« https://onlyfans.com/liasxcret »).
    Rend {ok, tracking, ancien, deja, arreter, erreur}.

    `arreter` : un tracking est apparu hors de ce profil — MyPuls l'a créé
    chez une autre créatrice, et ne sait pas le supprimer. On s'arrête là
    plutôt que d'en semer d'autres."""
    import time as _t
    import gms
    gid, uid = str(gid), str(uid)
    l = lien_de(gid, uid)
    profil = str(profil_of or "").rstrip("/").lower() + "/"
    if not l.get("shortcode") or not l.get("link_id"):
        return {"ok": False, "erreur": "ce VA n'a pas de lien"}
    if l.get("actif") is False:
        return {"ok": False, "erreur": "lien coupé : rien à basculer"}
    ancien = str(l.get("tracking") or "")
    if ancien.lower().startswith(profil):
        return {"ok": True, "deja": True, "tracking": ancien, "ancien": "", "erreur": ""}
    e = espace(gid)
    equipe, lid = str(e["equipe"]), str(l["link_id"])
    avant = _lire_lien(lid, equipe)
    if not avant:
        return {"ok": False, "erreur": "lien illisible chez GetMySocial"}
    nom = f'{e["plateforme"]} VA {l.get("numero") or "?"} @{l.get("pseudo") or uid}'[:60]
    t = _creer_ou_reprendre(nom, int(creator_id))
    if not t.get("ok"):
        return {"ok": False, "erreur": "MyPuls : " + str(t.get("erreur") or "")}
    if not str(t.get("url") or "").lower().startswith(profil):
        return {"ok": False, "arreter": True, "tracking": str(t.get("url") or ""),
                "erreur": f"tracking {t.get('url')} hors de {profil} : à vérifier dans MyPuls"}
    if avant.get("type") == "landing":
        r = _poser_tracking(lid, t["url"], str(avant.get("display_name") or nom), equipe)
    else:
        r = gms._call_tool("update_link", {"link_id": lid, "team_id": equipe, "url": t["url"]})
        r = {"ok": bool(r.get("ok")), "erreur": str(r.get("error") or "")[:120]}
    apres = _lire_lien(lid, equipe) if r.get("ok") else None
    if not apres:
        return {"ok": False, "tracking": t["url"],
                "erreur": f"GetMySocial : {r.get('erreur') or 'relecture impossible'} — "
                          f"le tracking {t['url']} existe, le lien n'a pas bougé"}
    dest = [apres.get("url")] + [b.get("url") for b in (apres.get("buttons") or [])
                                 if isinstance(b, dict)]
    if t["url"] not in dest or ancien in dest:
        return {"ok": False, "tracking": t["url"],
                "erreur": f"relu : destination {[u for u in dest if u][:2]}"}
    # l'A/B survit à update_link (vu le 13/10) ; s'il manquait, la moitié Seren
    # serait perdue sans un mot
    ab_avant = bool((avant.get("ab_testing") or {}).get("enabled"))
    ab_apres = bool((apres.get("ab_testing") or {}).get("enabled"))
    # la règle des pays suit la model : ses autres pays partent maintenant sur
    # le compte de base de la nouvelle (lu dans la destination). La variante,
    # copie figée, garde l'ancienne base jusqu'à sa recopie : « pays » : false
    # dans sa fiche, reprendre_pays la refait
    pays = poser_pays(lid, equipe)
    with _REGISTRE_VERROU:
        d = _etat()
        fiche = (d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
        anc = anciens_trackings(fiche)
        if ancien and ancien not in anc:
            anc.append(ancien)
        fiche.update(tracking=t["url"], code=str(t.get("code") or ""), anciens_trackings=anc,
                     bascule={"vers": int(creator_id), "de": ancien, "quand": int(_t.time())},
                     pays=bool(pays.get("ok")), pays_erreur=str(pays.get("erreur") or ""),
                     pays_essais=0)
        if ab_apres and (fiche.get("variante") or {}).get("posee") and not pays.get("coupe"):
            fiche["variante"] = dict(fiche["variante"], pays=False, pays_essais=0)
        # les pages de base (SANS_TRACKING) suivent aussi : « Base Emy » mènerait
        # encore chez l'ancienne model, et « Base Seren » enverrait ses autres pays
        # chez elle. « bases_pour » garde la page pour laquelle elles ont été
        # faites (l'ancienne) : reprendre_bases les refait toutes deux
        fv = fiche.get("variante") or {}
        if fv.get("posee") and base_de(ancien):
            fiche["variante"] = dict(fv, bases=False, bases_essais=0, bases_a_verifier=False,
                                     bases_pour=str(fv.get("bases_pour") or base_de(ancien)))
        _ecrire(d)
    if ab_avant and not ab_apres:
        return {"ok": False, "tracking": t["url"], "ancien": ancien,
                "erreur": "A/B perdu à la mise à jour : moitié Seren à reposer"}
    return {"ok": True, "tracking": t["url"], "ancien": ancien, "deja": False, "erreur": ""}


# ─── La créatrice d'un tracking neuf, vérifiée avant de le créer ─────────
# La garde du patch local 99-z-tracking-creator-guard (VPS) ne connaît
# qu'Emy et Seren. Depuis que les liens partent sur Lia (28/10/2026), la
# créatrice principale n'était donc plus vérifiée : une bascule MyPuls ratée
# (switch-creator renvoyé vers /souscription, vu pour Seren le 24/10) faisait
# naître le tracking du VA chez la créatrice d'avant, à vie, et chaque nouvel
# essai en semait un autre. Posée en enveloppe : ce patch réécrit le corps de
# creer_tracking, une ligne de plus dedans le ferait tomber.


def profil_of(creator_id: Any) -> str:
    """« https://onlyfans.com/liasxcret » pour 3992, d'après la table des
    comptes OnlyFans du site (revenus_segments.COMPTES_OF) ; "" si elle ne le
    connaît pas. Une seule table : deux auraient fini par se contredire."""
    try:
        from revenus_segments import COMPTES_OF
        ps = (COMPTES_OF.get(int(creator_id or 0)) or ("", ""))[1]
    except Exception:                                        # noqa: BLE001
        return ""
    return f"https://onlyfans.com/{ps}" if ps else ""


def _garde_creatrice(creer):
    import functools

    @functools.wraps(creer)
    def enveloppe(nom: str, creator_id: Optional[int] = None) -> Dict[str, Any]:
        cid = int(creator_id or config().get("creator_id") or 0)
        profil = profil_of(cid)
        if not profil:
            return creer(nom, creator_id) if creator_id else creer(nom)
        import mypuls
        verrou = getattr(mypuls, "_OF_SWITCH_LOCK", None) or _contextlib.nullcontext()
        # le même verrou (réentrant) que creer_tracking : personne ne bascule
        # MyPuls entre notre vérification et la création
        with verrou:
            s = mypuls._make_session()
            if s is None:
                return {"ok": False, "refuse": True, "erreur": "session MyPuls indisponible (cookies)"}
            try:
                b = s.get(f"{mypuls.BASE_URL}/switch-creator/{cid}?from=app_pushs",
                          timeout=mypuls.TIMEOUT, allow_redirects=True)
                page = s.get(f"{mypuls.BASE_URL}/tracking-stats/", timeout=mypuls.TIMEOUT)
            except Exception as e:                           # noqa: BLE001
                return {"ok": False, "refuse": True,
                        "erreur": f"bascule MyPuls : {type(e).__name__}: {str(e)[:100]}"}
            finally:
                # REMEMBERME tourne à chaque requête : creer_tracking relit
                # les cookies du fichier, ils doivent être les derniers
                try:
                    mypuls._save_rotated_cookies(s)
                except Exception:                            # noqa: BLE001
                    pass
            # La page du code par e-mail (« Confirmez votre connexion ») n'est
            # pas une bascule ratée : dite à part. « Page de personne » ne
            # disait à personne quoi faire (capture du 18/11/2026).
            try:
                code_demande = mypuls.verification_demandee(b) or mypuls.verification_demandee(page)
            except Exception:                                # noqa: BLE001
                code_demande = False
            if code_demande:
                return {"ok": False, "refuse": True, "code_demande": True,
                        "erreur": mypuls.VERIFICATION_MYPULS + " : rien créé"}
            profils = {p.lower() for p in re.findall(r"https?://onlyfans\.com/[a-zA-Z0-9_.]+",
                                                     page.text or "")}
            if b.status_code != 200 or page.status_code != 200 or profils != {profil.lower()}:
                return {"ok": False, "refuse": True,
                        "erreur": f"MyPuls n'a pas confirmé la créatrice {cid} ({profil}) : "
                                  f"page de {sorted(profils)[:3] or 'personne'}, rien créé"}
            r = creer(nom, creator_id) if creator_id else creer(nom)
        url = str((r or {}).get("url") or "")
        if r.get("ok") and url and not url.lower().startswith(profil.lower() + "/"):
            return {"ok": False, "arreter": True, "tracking": url,
                    "erreur": f"tracking {url} créé hors de {profil} : à vérifier dans MyPuls"}
        return r
    enveloppe.brut = getattr(creer, "brut", creer)
    return enveloppe


creer_tracking = _garde_creatrice(creer_tracking)


# ─── Le tracking créé par l'API officielle, avant la session du site ─────
# Propriétaire, 18/11/2026, capture de « Créer son lien » sur TRUST TWITTER :
# « ✗ MyPuls : MyPuls n'a pas confirmé la créatrice 3992 […] page de personne,
# rien créé » — « tu peux fixe ça ». Depuis le 17/11 à 17 h 16 UTC, MyPuls met
# « Confirmez votre connexion » (un code par e-mail) devant switch-creator :
# la garde ci-dessus lisait la page du code, n'y trouvait aucun profil et
# refusait. À raison — mais plus aucun VA ne recevait de lien (le dernier :
# VA 231, le 17/11 au matin), et MyPuls plafonne les codes par jour.
# L'API officielle (POST creators/{id}/tracking-links, clé d'API : ni session
# ni code) crée la campagne chez la créatrice NOMMÉE dans l'adresse : pas de
# bascule, donc pas de tracking né chez la voisine. Elle passe devant ; la
# session du site reste le repli quand l'API PROUVE n'avoir rien créé (refus
# net). Réponse douteuse (délai, 5xx) : on cherche le tracking par son nom et
# on s'arrête là — un second envoi en laisserait deux, à vie.
# En enveloppe, comme la garde : le patch local du VPS réécrit le corps.
#: False : comme avant le 18/11/2026, la session du site seule.
TRACKING_PAR_API = True


def _creer_par_api(nom: str, cid: int) -> Dict[str, Any]:
    """Le tracking `nom` créé chez la créatrice OnlyFans `cid` par l'API
    MyPuls. Rend {ok, url, code, erreur}. « repli » : MyPuls a refusé sans
    rien créer, la session du site peut essayer. Sans « repli », l'erreur est
    à dire telle quelle : rien d'autre à tenter sans risquer un doublon."""
    import mypuls
    profil = profil_of(cid)
    r = mypuls.api_post(f"creators/{int(cid)}/tracking-links", {"name": nom})
    if not r.get("ok"):
        raison = str(r.get("error") or "refus")[:200]
        if r.get("rien_cree"):
            return {"ok": False, "repli": True, "erreur": raison}
        ex = _tracking_existant(nom, cid)
        if ex:
            print(f"[lien] tracking « {nom} » : API douteuse ({raison}), mais il est chez MyPuls "
                  f"({ex['url']}) : repris", flush=True)
            return {"ok": True, "url": ex["url"], "code": ex["code"], "repris": True, "erreur": ""}
        print(f"[lien] tracking « {nom} » : API douteuse ({raison}), introuvable par son nom : "
              "rien tenté de plus", flush=True)
        return {"ok": False, "refuse": True,
                "erreur": f"MyPuls n'a pas répondu clairement ({raison}) : reclique dans une minute — "
                          "si le tracking a été créé entre-temps, il sera repris, pas refait"}
    d = r.get("data")
    if isinstance(d, dict) and isinstance(d.get("data"), dict):
        d = d["data"]
    d = d if isinstance(d, dict) else {}
    url = str(d.get("url") or "").strip() or _adresse_dans(r.get("data"))
    url = re.sub(r"^https?://(?:www\.)?", "https://", url).rstrip("/")
    if not url:
        ex = _tracking_existant(nom, cid)
        if ex:
            return {"ok": True, "url": ex["url"], "code": ex["code"], "repris": True, "erreur": ""}
        return {"ok": False, "reponse": r.get("data"),
                "erreur": "créé d'après l'API MyPuls, mais sans adresse dans sa réponse — "
                          "à vérifier à la main dans MyPuls"}
    if not url.lower().startswith(profil.lower() + "/"):
        return {"ok": False, "arreter": True, "tracking": url,
                "erreur": f"tracking {url} créé hors de {profil} : à vérifier dans MyPuls"}
    print(f"[lien] tracking « {nom} » créé par l'API MyPuls : {url}", flush=True)
    return {"ok": True, "url": url, "code": str(d.get("code") or "") or url.rsplit("/", 1)[-1],
            "par_api": True, "erreur": ""}


def _api_d_abord(creer):
    import functools

    @functools.wraps(creer)
    def enveloppe(nom: str, creator_id: Optional[int] = None) -> Dict[str, Any]:
        cid = int(creator_id or config().get("creator_id") or 0)
        net = str(nom or "").strip()[:60]        # le nom que creer_tracking donnerait
        refus_api = ""
        if TRACKING_PAR_API and cid and net and profil_of(cid):
            try:
                r = _creer_par_api(net, cid)
            except Exception as e:                           # noqa: BLE001
                # après l'envoi, on ne sait plus : pas de second essai ici
                print(f"[lien] tracking « {net} » par l'API : {type(e).__name__}: {e}", flush=True)
                return {"ok": False, "refuse": True,
                        "erreur": f"création par l'API MyPuls interrompue ({type(e).__name__}) : "
                                  "à vérifier dans MyPuls avant de recliquer"}
            if r.get("ok") or not r.get("repli"):
                return r
            refus_api = str(r.get("erreur") or "")
            print(f"[lien] tracking « {net} » : l'API MyPuls n'a rien créé ({refus_api}), "
                  "essai par la session du site", flush=True)
        r = creer(nom, creator_id) if creator_id else creer(nom)
        if refus_api and not r.get("ok"):
            # les deux raisons : celle de la session seule cachait que l'API
            # avait refusé d'abord, et pourquoi
            r = dict(r, erreur=f"{r.get('erreur') or 'refus'} — et par l'API MyPuls : {refus_api}"[:400])
        return r
    enveloppe.brut = getattr(creer, "brut", creer)
    return enveloppe


creer_tracking = _api_d_abord(creer_tracking)


# ─── Twitter sans Seren : la page de base seule (voir LIA_SEULE) ──────────
def poser_base_seule(gid: str, uid: str) -> Dict[str, Any]:
    """L'A/B d'un lien de VA quand Seren en est retirée (Twitter, 02/11/2026) :
    le tracking du VA (controle) et la page de sa model sans tracking
    (« Base Lia »), aux parts de LIA_SEULE. Seren et « Base Seren » sont
    retirées ; toute autre variante fait renoncer (l'enregistrement remplace
    la liste entière). Déjà en place : « deja », rien réécrit. Le résultat est
    noté dans la fiche (« base_seule ») ; au bout de ESSAIS_BASES, à vérifier
    à la main. N'interrompt jamais l'appelant."""
    gid, uid = str(gid), str(uid)
    try:
        r = _poser_base_seule(gid, uid)
    except Exception as ex:                                  # noqa: BLE001
        r = {"ok": False, "erreur": f"{type(ex).__name__}: {str(ex)[:120]}"}
    if not r.get("hors_sujet"):
        try:
            import time as _t
            with _REGISTRE_VERROU:
                d = _etat()
                f = (d.get("liens") or {}).get(f"{gid}:{uid}")
                if isinstance(f, dict):
                    avant = f.get("base_seule") if isinstance(f.get("base_seule"), dict) else {}
                    n = 0 if r.get("ok") else int(avant.get("essais") or 0) + (0 if r.get("cookie") else 1)
                    f["base_seule"] = {"ok": bool(r.get("ok")), "pour": str(r.get("base") or ""),
                                       "parts": lia_seule(gid),
                                       "erreur": str(r.get("erreur") or ""), "essais": n,
                                       "a_verifier": not r.get("ok") and n >= ESSAIS_BASES,
                                       "quand": int(_t.time())}
                    _ecrire(d)
        except Exception as ex:                              # noqa: BLE001
            print(f"[lien] page de base {gid}:{uid} non notée : {type(ex).__name__}: {ex}", flush=True)
    return r


def _poser_base_seule(gid: str, uid: str, lien: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """`lien` : {link_id, tracking, shortcode} d'un autre lien du VA sur le
    même tracking (sa page, pages_va) ; sinon le lien de sa fiche."""
    import secrets
    import gms
    parts = lia_seule(gid)
    if not parts:
        return {"ok": True, "hors_sujet": True, "erreur": ""}
    e = espace(gid)
    l = lien if lien is not None else lien_de(gid, uid)
    equipe, lid = str(e["equipe"]), str(l.get("link_id") or "")
    page = base_de(l.get("tracking"))
    if not (lid and page):
        return {"ok": False, "erreur": "lien ou tracking du VA manquant (hors OnlyFans ?)"}
    nom = nom_de_page(page)
    if not nom:
        return {"ok": False, "erreur": "nom de model illisible (revenus_segments) : rien touché"}
    nom = f"Base {nom}"[:40]
    lu = gms.lire_ab_testing(lid, equipe)
    if not lu.get("ok"):
        return {"ok": False, "cookie": bool(lu.get("cookie")),
                "erreur": "A/B illisible : " + str(lu.get("error") or "")[:120]}
    cfg = lu.get("config") or {}
    vs = [x for x in cfg.get("variants") or [] if isinstance(x, dict)]
    base = [x for x in vs if str(x.get("name") or "") == nom and x.get("variantId")]
    if (cfg.get("enabled") and len(vs) == 1 and base
            and _proche(cfg.get("controlWeight"), parts["controle"])
            and _proche(base[0].get("weight"), parts["base_modele"])):
        return {"ok": True, "deja": True, "base": page, "erreur": ""}
    modele_v = str(VARIANTE_TWITTER.get("modele") or "Seren")
    inconnues = [x for x in vs if not (str(x.get("name") or "") == modele_v
                                       or str(x.get("name") or "").startswith("Base "))]
    if inconnues or len(base) > 1:
        return {"ok": False, "inattendu": True, "erreur": f"A/B inattendu, rien touché : {str(cfg)[:160]}"}
    # la destination du lien fait foi, pas la fiche (voir _poser_bases)
    vraie = _page_du_lien(lid, equipe)
    if vraie != page:
        return {"ok": False, "erreur": f'le lien mène à {vraie or "?"}, sa fiche à {page} : rien touché'
                                       + _erreur_lue(vraie)}
    gardee = base[0] if base else None
    tid = ""
    try:
        if not gardee:
            source = str(e.get("source_variante") or e.get("gabarit") or "")
            if not source:
                return {"ok": False, "erreur": "aucun lien source pour la copie temporaire"}
            nom_tmp = f'{nom.lower()} - {l.get("shortcode") or uid}'[:60]
            r = gms.duplicate_link(source, "abtmp" + secrets.token_hex(5), nom_tmp, page, equipe)
            tmp = r.get("link") if isinstance(r.get("link"), dict) else {}
            tid = str(tmp.get("id") or "")
            if not (r.get("ok") and tid):
                return {"ok": False, "erreur": f'GetMySocial : copie temporaire refusée ({str(r.get("error"))[:100]})'}
            if str(tmp.get("url") or "").strip().rstrip("/").lower() != page.lower():
                return {"ok": False, "erreur": f'GetMySocial : la copie temporaire pointe sur '
                                               f'{tmp.get("url") or "?"}, pas sur {page}{_erreur_adresse(r)}'}
            pays = poser_pays(tid, equipe, page)
            if not pays.get("ok"):
                return {"ok": False, "erreur": f'pays non filtrés sur la copie ({pays.get("erreur")})'}
            if l.get("safe_page"):
                # une page protégée (pages_va) : la variante est figée sur la
                # copie au moment de l'enregistrement, comme ses pays — sans
                # ça, les robots des 30 % passeraient sans safe page
                sp = gms.update_link(tid, {"display_name": nom_tmp, "bot_protection": {"mode": "safe_page"}},
                                     equipe)
                if not sp.get("ok"):
                    return {"ok": False, "erreur": f'safe page non posée sur la copie ({str(sp.get("error"))[:100]})'}
        variante = {"variantId": gardee["variantId"] if gardee else None,
                    "sourceLinkId": None if gardee else _sans_prefixe(tid), "sourceTemplateId": None,
                    "name": nom, "weight": _poids(parts["base_modele"]),
                    "description": (gardee.get("description") if gardee else "")
                    or "Variant based on another link"}
        p = gms._ab_prive("POST", lid, equipe, {"enabled": True, "controlWeight": _poids(parts["controle"]),
                                                "variants": [variante]})
    finally:
        if tid:
            rd = gms.delete_link(tid)
            if not rd.get("ok"):
                print(f"[lien] copie temporaire {tid} non supprimée : {str(rd.get('error'))[:100]}", flush=True)
    if not p.get("ok"):
        return {"ok": False, "pose": True, "cookie": bool(p.get("cookie")),
                "erreur": "A/B refusé : " + str(p.get("error") or "")[:120]}
    rc = gms.lire_ab_testing(lid, equipe).get("config") or {}
    rv = [x for x in rc.get("variants") or [] if isinstance(x, dict)]
    if not (rc.get("enabled") and _proche(rc.get("controlWeight"), parts["controle"]) and len(rv) == 1
            and str(rv[0].get("name") or "") == nom and _proche(rv[0].get("weight"), parts["base_modele"])):
        return {"ok": False, "pose": True, "erreur": f"A/B relu autrement : {str(rc)[:160]}"}
    return {"ok": True, "pose": True, "base": page, "erreur": ""}


def reprendre_base_seule(gid: str) -> Dict[str, Any]:
    """reprendre_bases quand Seren est retirée (Twitter) : chaque fiche en
    service dont la page de base n'est pas notée faite (ou faite pour une autre
    model) est lue, et posée s'il le faut. Mêmes gardes et mêmes plafonds que
    reprendre_bases. Les 34 liens passés à la main le 02/11/2026 sont reconnus
    (« deja ») et notés, sans rien réécrire."""
    import time as _t
    import gms
    gid = str(gid)
    bilan: Dict[str, Any] = {"poses": [], "deja": [], "rates": [], "a_verifier": [], "restent": 0}
    liens = _etat().get("liens") or {}
    parts = lia_seule(gid)

    def note(f: Dict[str, Any]) -> Dict[str, Any]:
        return f.get("base_seule") if isinstance(f.get("base_seule"), dict) else {}
    a_faire = sorted(
        (c for c, f in liens.items()
         if c.startswith(f"{gid}:") and isinstance(f, dict) and f.get("link_id")
         and f.get("actif") is not False and not note(f).get("a_verifier")
         # « parts » : un lien posé en 70/30 (notes d'avant le 02/12/2026,
         # sans la clé) est repris pour passer aux parts du moment
         and not (note(f).get("ok") and note(f).get("pour") == base_de(f.get("tracking"))
                  and note(f).get("parts") == parts)),
        key=lambda c: (int(note(liens[c]).get("quand") or 0), c))
    if not a_faire:
        return bilan
    bilan["restent"] = len(a_faire)
    ck = gms.get_session_cookie()
    exp = gms.cookie_expiration(ck) if ck else None
    if not ck or (exp and exp < _t.time()) or _etat().get("cookie_refuse") == _empreinte(ck):
        bilan["cookie"] = True
        return bilan
    if not _REPRISE.acquire(blocking=False):
        bilan["occupe"] = True
        return bilan
    try:
        poses = 0
        for i, cle in enumerate(a_faire[:BASES_PAR_PASSE]):
            if poses >= BASES_POSEES_PAR_PASSE:
                break
            if i:
                _t.sleep(PAUSE_BASES_S)
            uid = cle.split(":", 1)[1]
            qui = str(liens[cle].get("shortcode") or cle)
            r = poser_base_seule(gid, uid)
            if r.get("pose"):
                poses += 1
            if r.get("ok"):
                bilan["deja" if r.get("deja") else "poses"].append(qui)
            else:
                bilan["rates"].append(f'{qui} : {r.get("erreur")}')
                if note(lien_de(gid, uid)).get("a_verifier"):
                    bilan["a_verifier"].append(qui)
            if r.get("cookie"):
                bilan["cookie"] = True
                break
    finally:
        _REPRISE.release()
    bilan["restent"] = max(0, bilan["restent"] - len(bilan["poses"]) - len(bilan["deja"]))
    if bilan["poses"] or bilan["rates"]:
        print(f"[lien] page de base seule {gid} : posées {bilan['poses'][:10]}, "
              f"ratées {bilan['rates'][:5]}", flush=True)
    return bilan


# ─── La page du VA suit son lien direct (pages_va, 06/11/2026) ───────────
# Un VA coupé (parti, ou « 🚫 Désactiver le lien ») ne garde pas une page
# vivante sur son tracking ; rallumé, elle revient. Sans page : rien.
_basculer_sans_page = basculer


def basculer(gid: str, uid: str, actif: bool) -> Dict[str, Any]:   # noqa: F811
    r = _basculer_sans_page(gid, uid, actif)
    if r.get("ok"):
        try:
            import contextvars
            import pages_va
            # le serveur courant (verif_discord.sur_serveur : quel bot parle)
            # suit la tâche dans le fil de pages_va
            ctx = contextvars.copy_context()

            def suivre_puis_menu() -> None:
                pages_va.suivre_bascule(gid, uid, actif)
                if not pages_va.liens_des_pages(gid, uid):
                    return              # sans page : le menu du clic est déjà juste
                try:
                    # le menu redessiné pendant le clic a lu les pages AVANT leur
                    # coupure (« 📄 Ta page » + ✏️ sous « 🚫 Désactivé ») ; rien
                    # n'est envoyé s'il n'a pas bougé
                    import tickets_discord
                    tickets_discord._maj_menu_v2(gid, uid)
                except Exception as e:                       # noqa: BLE001
                    print(f"[lien] menu de {gid}:{uid} non remis à jour après ses pages : "
                          f"{type(e).__name__}: {e}", flush=True)
            # en fond : une réponse GetMySocial par page, dans le temps du clic
            pages_va.EN_FOND(lambda: ctx.run(suivre_puis_menu))
        except Exception as e:                               # noqa: BLE001
            print(f"[lien] page de {gid}:{uid} non suivie : {type(e).__name__}: {e}", flush=True)
    return r


# La synchro (toutes les 30 min) reprend aussi les pages : coupure ratée,
# tracking changé, étapes manquées (pages_va.reprendre_pages).
_synchroniser_sans_pages = synchroniser


def synchroniser(gid: str) -> Dict[str, Any]:   # noqa: F811
    b = _synchroniser_sans_pages(gid)
    try:
        import pages_va
        if pages_va.PILOTE.get(str(gid)) or pages_va.a_des_pages(gid):
            r = pages_va.reprendre_pages(gid)
            if isinstance(b, dict) and any(r.values()):
                b["pages"] = r
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] reprise des pages {gid} : {type(e).__name__}: {e}", flush=True)
    return b


# ─── Pays riches d'Europe : Twitter et Instagram (06/11/2026) ────────────
# Propriétaire : « par rapport à tout ce qu'il y a, on a dit qu'on allait
# prendre que les trucs USA. [...] tous les pays riches », « un gros SMIC,
# comme la France, des 1500, des 2000 balles par mois », « Europe seulement »,
# puis « uniquement pour Twitter et Instagram ; pour Threads que du US comme
# d'hab ». Espagne, Italie, Portugal restent dehors (un peu sous la France).
# Ces pays GARDENT le tracking du VA (ses abonnés comptent dans sa paie) sur
# les liens et les pages de TRUST TWITTER et TRUST INSTAGRAM ; Threads
# inchangé. La branche 30 % « Base » du 70/30 n'est pas à refaire : sa copie
# vise déjà le compte de base, tous pays.
PAYS_EUROPE = ("FR", "DE", "CH", "AT", "BE", "NL", "LU", "DK", "SE", "NO", "FI", "IS",
               "MC", "LI", "AD")
import contextvars as _cv_pays                                # noqa: E402
from typing import List, Tuple                                # noqa: E402

PAYS_EN_PLUS: Dict[str, Tuple[str, ...]] = {TWITTER_ID: PAYS_EUROPE, AGENCY_IG_ID: PAYS_EUROPE}
# 29/11/2026 : une seule liste pour les trois TRUST, PAYS_OF_OUVERTS (plus
# haut) — elle contient déjà l'Europe voulue ; garder ce supplément laissait
# l'Islande, Monaco, le Liechtenstein et Andorre sur le tracking de Twitter et
# d'Instagram, alors qu'OnlyFans les bloque sur Lia.
PAYS_EN_PLUS = {}

#: l'équipe du lien que poser_pays est en train de régler : regles_pays et
#: cibles_pays n'ont que la model en main, la liste dépend du serveur
_EQUIPE_PAYS: "_cv_pays.ContextVar[str]" = _cv_pays.ContextVar("equipe_pays", default="")
_cibles_pays_sans_serveur = cibles_pays
_poser_pays_sans_serveur = poser_pays
_reprendre_pays_sans_liste = reprendre_pays


def _serveur_de_equipe(equipe: Any) -> str:
    eq = str(equipe or "")
    if not eq:
        return ""
    for g in PAYS_EN_PLUS:
        try:
            if str(espace(g).get("equipe") or "") == eq:
                return g
        except Exception:                                    # noqa: BLE001
            continue
    return ""


def cibles_pays(equipe: Any = None) -> Optional[set]:   # noqa: F811
    """Les pays qui gardent le tracking (plus haut), plus ceux du serveur de
    `equipe` (PAYS_EN_PLUS) ; sans `equipe`, celle du poser_pays en cours."""
    c = _cibles_pays_sans_serveur()
    if c is None:
        return None
    g = _serveur_de_equipe(_EQUIPE_PAYS.get() if equipe is None else equipe)
    return set(c) | set(PAYS_EN_PLUS.get(g, ()))


#: {link_id: liste posée} par ce processus : un lien créé (ou rallumé) après
#: la mise en service porte déjà la bonne liste — sans ça, sa fiche (sans
#: « pays_cibles ») passait pour ancienne et il était reposé une fois pour rien
_POSES_PAYS: Dict[str, str] = {}


def poser_pays(lid: str, equipe: str, base: Optional[str] = None) -> Dict[str, Any]:   # noqa: F811
    jeton = _EQUIPE_PAYS.set(str(equipe or ""))
    try:
        r = _poser_pays_sans_serveur(lid, equipe, base)
        if r.get("ok") and not r.get("coupe"):
            c = cibles_pays()
            if c is not None:
                _POSES_PAYS[str(lid)] = ",".join(sorted(c))
                _noter_page_posee(str(lid), _POSES_PAYS[str(lid)])
        return r
    finally:
        _EQUIPE_PAYS.reset(jeton)


def _noter_page_posee(lid: str, sig: str) -> None:
    """Une page (pages_va) dont on vient de poser les pays note la liste dans
    son registre : _POSES_PAYS vit en mémoire, et une page créée juste avant
    un redémarrage (une mise en ligne) était reposée une fois pour rien
    (relevé le 06/11 : 3 pages Instagram créées à 16:35, reposées à 16:40).
    La page est déjà notée (link_id) quand creer_page pose ses pays."""
    try:
        import pages_va as pv
        for cle, pg in (pv._lire().get("pages") or {}).items():
            if isinstance(pg, dict) and str(pg.get("link_id") or "") == lid:
                g, _s, u = str(cle).partition(":")
                if pg.get("pays_cibles") != sig:
                    pv._noter(g, u, pays_cibles=sig)
                return
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] liste des pays de la page {lid} non notée : {type(e).__name__}: {e}", flush=True)


poser_pays.__doc__ = _poser_pays_sans_serveur.__doc__


def signature_pays(gid: str) -> str:
    """La liste attendue sur les liens de ce serveur, en texte (« AD,AT,… »).
    "" quand la règle est coupée."""
    c = cibles_pays(espace(gid)["equipe"])
    return "" if c is None else ",".join(sorted(c))


def signature_pays_avant() -> str:
    """Ce que porte un lien posé avant PAYS_EN_PLUS (sans « pays_cibles »)."""
    c = _cibles_pays_sans_serveur()
    return "" if c is None else ",".join(sorted(c))


@_registre_sous_verrou
def _marquer_liste_pays(gid: str) -> List[str]:
    """Les liens de ce serveur posés avec une AUTRE liste : « pays » à refaire
    (la reprise ci-dessous, ou le rallumage pour un lien coupé), une fois par
    liste — un lien qui rate encore ne repart pas de zéro à chaque passage.
    Règle coupée ({} dans la config) : rien, elle ne vaut que pour les liens à
    venir."""
    gid = str(gid)
    if _cibles_pays_sans_serveur() is None:
        return []
    voulu, avant = signature_pays(gid), signature_pays_avant()
    d = _etat()
    marques: List[str] = []
    change = False
    for cle, f in (d.get("liens") or {}).items():
        if not (str(cle).startswith(f"{gid}:") and isinstance(f, dict) and f.get("link_id")):
            continue
        posee = f.get("pays_cibles") or (_POSES_PAYS.get(str(f["link_id"])) if f.get("pays") is True else None)
        if posee == voulu and not f.get("pays_cibles"):
            f["pays_cibles"] = voulu            # posé par ce processus : noté, rien à refaire
            change = True
            continue
        if str(posee or avant) == voulu or f.get("pays_liste_due") == voulu:
            continue
        f.update(pays=False, pays_essais=0, pays_a_verifier=False, pays_liste_due=voulu)
        marques.append(cle.split(":", 1)[1])
        change = True
    if change:
        _ecrire(d)
    if marques:
        print(f"[lien] pays {gid} : {len(marques)} lien(s) à reposer avec la nouvelle liste", flush=True)
    return marques


@_registre_sous_verrou
def _noter_liste_pays(gid: str) -> None:
    """Un lien reposé (pays vrai) note la liste qu'il porte désormais."""
    d = _etat()
    change = False
    for cle, f in (d.get("liens") or {}).items():
        if (str(cle).startswith(f"{gid}:") and isinstance(f, dict) and f.get("pays") is True
                and f.get("pays_liste_due")):
            f["pays_cibles"] = f.pop("pays_liste_due")
            change = True
    if change:
        _ecrire(d)


@_registre_sous_verrou
def _rendre_essais_passagers(gid: str) -> List[str]:
    """Une panne passagère de GetMySocial (quota, 429, session) ne compte pas
    comme un essai : la reprise d'origine compte tout, et cinq synchros de
    quota épuisé (2 h 30) figeaient un lien sur l'ancienne liste, pour
    toujours (« une fois par liste »). Rend ceux qui restent à vérifier."""
    try:
        from pages_va import erreur_passagere
    except Exception:                                        # noqa: BLE001
        return []
    d = _etat()
    change = False
    bloques: List[str] = []
    for cle, f in (d.get("liens") or {}).items():
        if not (str(cle).startswith(f"{gid}:") and isinstance(f, dict) and f.get("pays") is False):
            continue
        if erreur_passagere(f.get("pays_erreur")) and int(f.get("pays_essais") or 0) > 0:
            f.update(pays_essais=int(f["pays_essais"]) - 1, pays_a_verifier=False)
            change = True
        elif f.get("pays_a_verifier") and f.get("pays_liste_due"):
            bloques.append(str(f.get("shortcode") or cle))
    if change:
        _ecrire(d)
    return bloques


def reprendre_pays(gid: str) -> Dict[str, Any]:   # noqa: F811
    if _cibles_pays_sans_serveur() is None:
        # règle coupée (11/11/2026) : rien à poser, et pas d'alerte « encore sur
        # l'ancienne liste » chaque demi-heure pour un lien qu'on ne reposera pas
        return {"poses": [], "rates": []}
    # aussi un serveur retiré de PAYS_EN_PLUS : ses liens à l'Europe reviennent
    # à la liste de base (Threads, jamais marqué : avant == voulu, rien ne bouge)
    try:
        _marquer_liste_pays(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] pays {gid} : liste non comparée ({type(e).__name__}: {e})", flush=True)
    b = _reprendre_pays_sans_liste(gid)
    try:
        _noter_liste_pays(gid)
        bloques = _rendre_essais_passagers(gid)
        if bloques:
            # « ne jamais écarter en silence » : dit à chaque passage
            print(f"[lien] pays {gid} : {len(bloques)} lien(s) encore sur l'ancienne liste, "
                  f"à vérifier à la main : {', '.join(bloques[:8])}", flush=True)
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] pays {gid} : liste posée non notée ({type(e).__name__}: {e})", flush=True)
    return b


reprendre_pays.__doc__ = _reprendre_pays_sans_liste.__doc__



# ─── Une variante copiée d'une page (pages_va, 06/11/2026) ──────────────────
def poser_variante_copie(lid: str, equipe: str, tid: str, nom: str,
                         parts: Dict[str, float]) -> Dict[str, Any]:
    """Le 70/30 de `lid` avec UNE variante `nom`, copie figée du lien `tid`
    (pages_va.poser_base_en_page : la page des 30 % sans tracking de TRUST
    INSTAGRAM, propriétaire 06/11 « Page sans tracking »). Toujours allumé :
    éteindre l'A/B efface ses variantes chez GetMySocial (21/10) — l'A/B
    privé reste ici, pages_va n'y touche jamais lui-même. Rend la réponse de
    gms._ab_prive ({ok, error, cookie})."""
    import gms
    variante = {"variantId": None, "sourceLinkId": _sans_prefixe(tid), "sourceTemplateId": None,
                "name": nom, "weight": _poids(parts["base_modele"]),
                "description": "Variant based on another link"}
    return gms._ab_prive("POST", lid, equipe, {"enabled": True, "controlWeight": _poids(parts["controle"]),
                                               "variants": [variante]})


# ─── Rebrancher un lien qui est une page (15/11/2026) ──────────────────────
# Les liens des trois TRUST sont des pages. rebrancher() (plus haut) pose le
# tracking par « url » + typeLink « directlink » : sur une page, GetMySocial
# en refait un lien direct, sans une erreur (c'est par ce même champ que les
# pages de Twitter étaient redevenues des liens directs le 04/11). Enveloppe,
# et pas une retouche du corps : ses lignes sont celles du patch local du VPS
# (99-threads-mypuls), qui tomberait.
_rebrancher_direct = rebrancher


def rebrancher(gid: str, uid: str) -> Dict[str, Any]:    # noqa: F811 — voir plus haut
    """rebrancher() (plus haut) ; quand le lien du VA est une page, son
    tracking va sur le bouton OnlyFans (_poser_tracking) et la page reste une
    page. Un lien encore direct (les vieux liens coupés) garde l'ancien
    chemin."""
    e = espace(gid)
    l = lien_de(gid, uid)
    if not e.get("landing") or not l.get("shortcode") or l.get("tracking"):
        return _rebrancher_direct(gid, uid)
    equipe = str(e["equipe"])
    lid = str(l.get("link_id") or "") or _id_du_lien(equipe, l["shortcode"])
    lu = _lire_lien(lid, equipe) if lid else None
    if not lu or lu.get("type") != "landing":
        return _rebrancher_direct(gid, uid)
    if not (e.get("tracking") and mypuls_actif()):
        return {"ok": False, "erreur": "suivi MyPuls fermé pour ce serveur"}
    nom = f'{e["plateforme"]} VA {l.get("numero") or "?"} @{l.get("pseudo") or uid}'[:60]
    # un tracking déjà créé à ce nom est repris : MyPuls ne supprime rien
    t = _creer_ou_reprendre(nom)
    if not t.get("ok"):
        return {"ok": False, "erreur": "MyPuls : " + t.get("erreur", "")}
    pose = _poser_tracking(lid, t["url"], nom, equipe)
    if not pose.get("ok"):
        # le tracking link existe et ne peut pas être défait : on le nomme
        return {"ok": False, "tracking": t["url"],
                "erreur": f'GetMySocial : {str(pose.get("erreur"))[:100]} — le tracking '
                          f'link {t["code"]} est créé, à rebrancher à la main.'}
    with _REGISTRE_VERROU:
        d = _etat()
        fiche = (d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {})
        fiche["tracking"], fiche["code"], fiche["link_id"] = t["url"], t["code"], lid
        _ecrire(d)
    return {"ok": True, "public_url": l.get("public_url", ""), "tracking": t["url"],
            "code": t["code"], "erreur": ""}


# ─── ELITE INSTAGRAM : les liens des VA d'élite (05/12/2026) ─────────────
# Propriétaire : « mets ce menu [le 📋 Ton menu de TRUST] […] dans le serv
# […] sync avec Lia ». Un lien par VA comme sur TRUST INSTAGRAM (une page,
# le bouton vers SON tracking chez Lia), mais dans une équipe GetMySocial À
# PART et sous un autre nom, « Elite VA n @pseudo ». Dans « EMY IG » avec le
# nom « Instagram VA n @pseudo », un VA des deux serveurs aurait repris le
# tracking de son lien TRUST (_creer_ou_reprendre retrouve un tracking au
# nom identique) : ses subs comptés deux fois, payés deux fois, et ses clics
# d'élite dans le podium de TRUST INSTAGRAM, qui lit toute l'équipe.
# L'équipe et son gabarit (une page au bouton vers le profil de Lia, créée
# DANS cette équipe : GetMySocial refuse de copier d'une équipe à l'autre) se
# posent dans data/liens_va_config.json, clé « elite_ig » : {"equipe":
# "tm_…", "gabarit": "lnk_…"}. Tant qu'elle manque, RIEN n'est créé (manque) :
# sans cette branche, espace() rendait l'équipe de TWITTER pour tout serveur
# inconnu. Ni Seren ni marge sans tracking : 100 % sur le tracking du VA.
ELITE_IG_ID = "1578356194911715410"
SERVEURS.add(ELITE_IG_ID)
LIA_SEULE_SERVEURS.add(ELITE_IG_ID)

_espace_sans_elite = espace


def espace(gid: str = "") -> Dict[str, Any]:    # noqa: F811 — voir plus haut
    if str(gid) != ELITE_IG_ID:
        return _espace_sans_elite(gid)
    c = config()
    sur = c.get("elite_ig") if isinstance(c.get("elite_ig"), dict) else {}
    return {"equipe": str(sur.get("equipe") or ""), "gabarit": str(sur.get("gabarit") or ""),
            "landing": True, "sans_prenom": True, "plateforme": "Elite",
            "base_shortcode": str(c.get("base_shortcode") or c.get("modele") or "lia"),
            "tracking": mypuls_actif(), "variante": None}


_manque_sans_elite = manque


def manque(gid: str = "") -> str:    # noqa: F811 — voir plus haut
    if str(gid) == ELITE_IG_ID:
        e = espace(gid)
        if not e["equipe"] or not e["gabarit"]:
            return ("l'équipe GetMySocial des liens d'élite n'est pas encore posée "
                    "(data/liens_va_config.json, clé « elite_ig » : equipe et gabarit).")
        if not e["tracking"]:
            return "suivi MyPuls fermé : un lien d'élite sans tracking ne serait rattaché à personne."
    return _manque_sans_elite(gid)


# ─── Instagram sans GetMySocial : le lien neuf naît dans OpenScale (12/12/2026) ─
# Propriétaire, le 12/12, après le passage des liens neufs de GetMySocial sur
# thatsmy.co : « à part pour Twitter, c'est ok, et pour tout ce qu'Instagram,
# mais uniquement des pages qu'on a, nous, du niveau de OpenScale ». Sur TRUST
# INSTAGRAM et ELITE INSTAGRAM, un VA neuf n'a donc plus de lien GetMySocial :
# le bot crée son tracking MyPuls (comme avant) et choisit son adresse ; le
# service root du VPS (/root/liens_va_openscale.py, mode « nouveaux », toutes
# les 10 minutes) crée sa page preess.me/<adresse> d'après cette fiche — il ne
# lisait déjà de GetMySocial que l'adresse. Twitter et Threads : inchangés.
#
# La fiche garde la même forme (public_url, shortcode, tracking, numero,
# pseudo) : le menu, le podium et les stats la lisent telle quelle. Elle n'a
# pas de link_id et porte « sans_gms » : les reprises GetMySocial (pays,
# pages de base, rangement) l'ignorent, et pages_va.en_service la refuse —
# aucune page GetMySocial ne se crée pour ce VA. Le service, lui, la tient
# pour en service (va_en_service.py passe openscale=True).
SANS_GMS = {AGENCY_IG_ID, ELITE_IG_ID}
PREESS = "https://preess.me/"


def sans_gms(gid: Any) -> bool:
    return str(gid) in SANS_GMS


def _adresses_prises() -> set:
    """Les adresses déjà connues du bot, tous serveurs : celles de liens_va
    (OpenScale a copié les liens GetMySocial de TRUST sous la même adresse),
    des pages de pages_va et des liens preess publiés. Une adresse prise dans
    OpenScale ferait refuser le VA par le service (« adresse déjà prise »)."""
    prises: set = set()
    for f in (_etat().get("liens") or {}).values():
        if isinstance(f, dict):
            for k in ("shortcode", "shortcode_avant"):
                if f.get(k):
                    prises.add(str(f[k]).lower())
    try:
        import pages_va
        for pg in (pages_va._lire().get("pages") or {}).values():
            if isinstance(pg, dict) and pg.get("shortcode"):
                prises.add(str(pg["shortcode"]).lower())
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] adresses des pages illisibles : {type(e).__name__}: {e}", flush=True)
    try:
        import liens_preess
        for urls in (liens_preess._etat().get("liens") or {}).values():
            for u in (urls if isinstance(urls, list) else []):
                prises.add(str(u).rstrip("/").rsplit("/", 1)[-1].lower())
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] liens preess illisibles : {type(e).__name__}: {e}", flush=True)
    return prises


def _preess_libre(sc: str) -> bool:
    """preess.me/<sc> répond 404 : personne ne l'a. Faute de réponse, on
    suppose libre (la liste locale a déjà écarté les adresses connues ; le
    service refuse de toute façon une adresse prise, et le journal le dit)."""
    try:
        import requests
        return requests.get(PREESS + sc, timeout=8, allow_redirects=False).status_code == 404
    except Exception:                                        # noqa: BLE001
        return True


def adresse_neuve(nom: str, gid: str) -> str:
    """Une adresse au même goût que celles de GetMySocial (mots_sans_prenom,
    ou mots_doux), libre chez nous et sur preess.me. « » si tout est pris."""
    e = espace(gid)
    prises = _adresses_prises()
    for essai in range(ESSAIS_ADRESSE):
        sc = (mots_sans_prenom(nom, essai) if e.get("sans_prenom")
              else mots_doux(str(e.get("base_shortcode") or "emy"), essai))
        if sc.lower() not in prises and _preess_libre(sc):
            return sc
    return ""


_creer_pour_avec_gms = creer_pour


def creer_pour(gid: str, uid: str, pseudo: str, par: str = "",
               manager: str = "") -> Dict[str, Any]:    # noqa: F811 — voir plus haut
    if not sans_gms(gid):
        return _creer_pour_avec_gms(gid, uid, pseudo, par=par, manager=manager)
    import time as _t
    deja = lien_de(gid, uid)
    if deja.get("public_url"):
        return {"ok": False, "deja": True, "erreur": "ce VA a déjà un lien",
                "public_url": deja["public_url"], "tracking": deja.get("tracking", "")}
    empeche = manque(gid)
    if empeche:
        return {"ok": False, "erreur": empeche}
    e = espace(gid)
    if not e.get("tracking"):
        # la page OpenScale mène au tracking du VA : sans lui, le service la refuse
        return {"ok": False, "erreur": "suivi MyPuls fermé : un lien sans tracking ne serait "
                                       "rattaché à personne."}
    n = numero_de(pseudo)
    if not n:
        return {"ok": False, "erreur": "numéro de VA indisponible : rien n'a été créé"}
    nom = f'{e["plateforme"]} VA {n} @{pseudo}'[:60]
    sc = adresse_neuve(nom, gid)
    if not sc:
        return {"ok": False, "erreur": f"{ESSAIS_ADRESSE} adresses essayées, toutes prises : rien n'a été créé"}
    t = _creer_ou_reprendre(nom)
    if not t.get("ok"):
        return {"ok": False, "erreur": "MyPuls : " + t.get("erreur", "")}
    if not str(t.get("url") or "").startswith("https://onlyfans.com/"):
        return {"ok": False, "tracking": t.get("url", ""),
                "erreur": f'tracking {t.get("url") or "absent"} hors OnlyFans : la page ne serait pas créée'}
    url = PREESS + sc
    groupe = str(manager or "").strip()[:40]
    fiche = {"pseudo": pseudo, "numero": n, "groupe": groupe, "manager": manager,
             "link_id": "", "sans_gms": True,
             "public_url": url, "shortcode": sc,
             "tracking": t["url"], "code": t["code"], "par": str(par),
             # les pays sont ceux de la page modèle d'OpenScale
             "pays": True, "pays_erreur": "", "quand": int(_t.time())}
    parts = e.get("base_seule")
    page = base_de(t["url"])
    if parts and page:
        # le 70/30 : le service le pose sur la page d'après cette note
        fiche["base_seule"] = {"ok": True, "pour": page, "parts": parts, "erreur": "",
                               "essais": 0, "a_verifier": False, "quand": int(_t.time())}
    try:
        with _REGISTRE_VERROU:
            d = _etat()
            (d.setdefault("liens", {}))[f"{gid}:{uid}"] = fiche
            _ecrire(d)
    except RegistreNonEcrit:
        return _cree_mais_pas_note(url, t["url"])
    return {"ok": True, "numero": n, "public_url": url, "groupe": groupe,
            "shortcode": sc, "tracking": t["url"], "provisoire": False,
            "plateforme": e["plateforme"], "variante": None, "pays": True,
            "openscale": True, "erreur": ""}


# ─── Couper un lien OpenScale (25/12/2026) ─────────────────────────────
# Propriétaire : « maintenant, c'est que du OpenScale sur Instagram ». « 🚫
# Désactiver le lien » cherchait encore le lien chez GetMySocial : « lien
# introuvable chez GetMySocial » pour les VA nés dans OpenScale (leur lien
# restait vivant même après leur départ), et pour les autres seule l'ancienne
# adresse se coupait, pas celles de preess.me que leur menu montre.
_basculer_chez_gms = basculer


def basculer(gid: str, uid: str, actif: bool) -> Dict[str, Any]:    # noqa: F811 — voir plus haut
    if not sans_gms(gid):
        return _basculer_chez_gms(gid, uid, actif)
    import liens_preess
    l = lien_de(gid, uid)
    if not l.get("shortcode"):
        return _basculer_chez_gms(gid, uid, actif)           # sans lien : son refus d'avant
    # OpenScale d'abord : s'il refuse, rien n'est noté et un nouveau clic reprend
    try:
        r = liens_preess.basculer(gid, uid, actif)
    except Exception as e:                                   # noqa: BLE001
        r = {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:100]}"}
    if not r.get("ok"):
        return {"ok": False, "erreur": str(r.get("erreur") or "refus OpenScale")[:140]}
    url = liens_preess.premier(gid, uid) or str(l.get("public_url") or "")
    if not l.get("sans_gms"):
        r = _basculer_chez_gms(gid, uid, actif)              # son ancien lien suit
        return {**r, "url": url} if r.get("ok") else r
    with _REGISTRE_VERROU:
        d = _etat()
        ((d.setdefault("liens", {})).setdefault(f"{gid}:{uid}", {}))["actif"] = bool(actif)
        try:
            _ecrire(d)
        except RegistreNonEcrit as e:
            return {"ok": False, "erreur": f"fait chez OpenScale, mais pas noté sur le site ({e})"}
    return {"ok": True, "url": url, "actif": bool(actif), "erreur": ""}
