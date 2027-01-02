"""Scraper du dashboard MyPuls.app via cookies de session.

MyPuls n'expose pas d'API publique. On scrape directement le HTML de leur
dashboard authentifié `/creator/messaging-money-team` qui contient :
- Tableau des transactions (créateur | chatteur | fan | montant | type | date)
- Tableau des performances par chatteur (Présence | Réactivité | Proposé |
  Vendu | Taux conv. | CA PPV | CA Tips | CA Total)

Auth = cookies de session navigateur (PHPSESSID + REMEMBERME). Le user doit
les copier depuis sa session Chrome.

Filtres URL supportés :
- ?start=YYYY-MM-DD&end=YYYY-MM-DD (filtre période)

Stockage : data/mypuls_cookies.json (gitignored).
"""
from __future__ import annotations
import functools
import json
import os
import re
import threading as _th
from html import unescape
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from datetime import date, timedelta

import requests
import safe_json

DATA_DIR = Path("data")
CONFIG_FILE = DATA_DIR / "mypuls_cookies.json"
CHATTERS_FILE = DATA_DIR / "mypuls_chatters.json"
CRYPTO_DIR = DATA_DIR / "mypuls_crypto"
BASE_URL = "https://mypuls.app"
TIMEOUT = 30

# Cache en mémoire pour accélérer les chargements
_STATS_CACHE: Dict[str, Any] = {}
_STATS_CACHE_TTL = 300  # 5 minutes


# ============ Config / cookies ============

def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


_VERROU_CONFIG = _th.Lock()


def save_config(cfg: dict, voulu: bool = False):
    # `voulu` : le cookie de `cfg` vient d'etre choisi (colle, envoye par
    # l'extension, confirme par le code). Sans lui, un cookie plus ancien que
    # celui du fichier ne passe pas (voir _garder_cookie_neuf).
    # Écriture ATOMIQUE (temp + replace) : un crash en plein write ne tronque plus
    # le fichier (sinon PHPSESSID + REMEMBERME perdus -> ré-auth manuelle).
    import os as _os
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # Nom de passage PROPRE A CHAQUE PROCESSUS : avec un « .tmp » commun, deux
    # processus qui ecrivaient ensemble (le site et un script, 22/12/2026) se
    # prenaient le fichier l'un a l'autre, et la lecture rendait « aucune cle ».
    tmp = CONFIG_FILE.with_suffix(CONFIG_FILE.suffix + ".%d.tmp" % _os.getpid())
    with _VERROU_CONFIG:                    # et une seule tache du site a la fois
        if not voulu:
            _garder_cookie_neuf(cfg)
        safe_json.write_text(tmp, json.dumps(cfg, indent=2, ensure_ascii=False), backup=False)
        _os.replace(str(tmp), str(CONFIG_FILE))


# ---------------------------------------------------------------------------
# API OFFICIELLE MyPuls (X-API-TOKEN). Bien plus fiable que le scraping HTML et
# surtout COMPLÈTE : le tableau des ventes scrapé ne contient pas les revenus
# "Publications" (posts), l'API si.
# ---------------------------------------------------------------------------
def save_api_token(token: str) -> bool:
    cfg = load_config()
    cfg["api_token"] = (token or "").strip()
    cfg["api_token_ok"] = False   # revalidé juste après par l'appelant
    save_config(cfg)
    return bool(cfg["api_token"])


def set_api_token_ok(ok: bool) -> None:
    """Mémorise si le token a été accepté par MyPuls (pour l'affichage)."""
    cfg = load_config()
    cfg["api_token_ok"] = bool(ok)
    save_config(cfg)


# ---------------------------------------------------------------------------
# LE TROUSSEAU — plusieurs cles, une seule interface
#
# POURQUOI PLUSIEURS. Le quota de MyPuls est de 60 requetes par minute. Si ce
# compte est tenu PAR CLE, plusieurs cles multiplient le debit ; s'il est tenu
# par compte ou par IP, elles ne changent rien. L'en-tete
# `x-ratelimit-limit` ne dit pas lequel, et personne ne le sait sans essayer.
#
# La rotation TRANCHE LA QUESTION toute seule : si le quota est par cle, une
# cle au repos laisse la place a une autre et le debit monte ; sinon rien ne
# se casse, on retombe simplement sur le meme plafond. Dans les deux cas le
# code est correct -- c'est ce qui permet d'ajouter des cles sans avoir a
# demontrer quoi que ce soit d'abord.
#
# CE N'EST PAS UNE SOLUTION A LA CONSOMMATION. Le site brulait 129 requetes
# par chargement de page ; multiplier le budget aurait cache le defaut au lieu
# de l'eteindre. Le trousseau sert a ISOLER (un gros rattrapage sur sa propre
# cle, pour qu'il ne fasse pas tomber le tableau de bord) et a encaisser une
# pointe, pas a se dispenser de compter.
#
# UNE CLE AU REPOS N'EST PAS UNE CLE MORTE. Un 429 porte `Retry-After` : on
# note l'heure de reveil et on passe a la suivante. Sans ca, on reessaierait
# la meme cle en boucle pendant qu'une autre attend, inutilisee.
# ---------------------------------------------------------------------------

def _cles_brutes() -> list:
    """Le trousseau tel qu'il est range, en migrant l'ancienne cle unique."""
    cfg = load_config()
    cles = cfg.get("api_keys")
    if isinstance(cles, list) and cles:
        return [c for c in cles if isinstance(c, dict) and (c.get("token") or "").strip()]
    # Migration douce : la cle unique historique devient la premiere du
    # trousseau, sans que personne n'ait a la recoller.
    seul = (cfg.get("api_token") or "").strip()
    if seul:
        return [{"id": "k1", "label": "Clé 1", "token": seul,
                 "ok": bool(cfg.get("api_token_ok"))}]
    return []


def api_keys(masquer: bool = True) -> list:
    """Les cles, pretes a afficher. Le jeton n'en sort JAMAIS en entier."""
    import time as _t
    out = []
    for i, c in enumerate(_cles_brutes()):
        tok = (c.get("token") or "").strip()
        e = {"id": c.get("id") or ("k%d" % (i + 1)),
             "label": c.get("label") or ("Clé %d" % (i + 1)),
             # A QUEL COMPTE elle appartient. Un numero ne dit rien : « Clé 2 »
             # se confond avec « Clé 3 », et la clé migree portait « Clé 1 »
             # alors qu'elle vient du compte principal — de quoi renommer tout
             # le trousseau pour retomber sur ses pieds. L'API donne l'adresse
             # du proprietaire, on la garde.
             "compte": c.get("compte") or "",
             "html_suite": int(c.get("html_suite") or 0),
             "ok": bool(c.get("ok")),
             "derniere_erreur": c.get("derniere_erreur") or "",
             "au_repos": max(0, int((c.get("repos_jusqua") or 0) - _t.time())),
             "appels": int(c.get("appels") or 0)}
        # Quatre caracteres suffisent a reconnaitre une cle sans la divulguer.
        e["apercu"] = ("…" + tok[-4:]) if len(tok) >= 4 else "…"
        if not masquer:
            e["token"] = tok
        out.append(e)
    return out


def save_api_keys(cles: list) -> None:
    """Range le trousseau. La premiere cle reste `api_token` pour compat."""
    cfg = load_config()
    propres = []
    for i, c in enumerate(cles or []):
        tok = str((c or {}).get("token") or "").strip()
        if not tok:
            continue
        propres.append({"id": str(c.get("id") or "k%d" % (i + 1))[:20],
                        "label": str(c.get("label") or "Clé %d" % (i + 1))[:40],
                        "compte": str(c.get("compte") or "")[:80],
                        "html_suite": int(c.get("html_suite") or 0),
                        "token": tok,
                        "ok": bool(c.get("ok")),
                        "derniere_erreur": str(c.get("derniere_erreur") or "")[:120],
                        "repos_jusqua": float(c.get("repos_jusqua") or 0),
                        "appels": int(c.get("appels") or 0)})
    cfg["api_keys"] = propres
    # TOUT CE QUI LIT `api_token` CONTINUE DE MARCHER. Une bascule d'un seul
    # tenant aurait demande de reprendre chaque appelant en meme temps ; ici
    # l'ancien champ suit le trousseau, et on migre au rythme qu'on veut.
    cfg["api_token"] = propres[0]["token"] if propres else ""
    cfg["api_token_ok"] = bool(propres[0]["ok"]) if propres else False
    save_config(cfg)


def ajouter_api_key(token: str, label: str = "") -> dict:
    """Ajoute une cle. Refuse un doublon : deux fois la meme ne double rien."""
    tok = (token or "").strip()
    if not tok:
        return {"ok": False, "error": "Jeton vide"}
    cles = _cles_brutes()
    if any((c.get("token") or "").strip() == tok for c in cles):
        return {"ok": False, "error": "Cette clé est déjà dans le trousseau"}
    n = len(cles) + 1
    ids = {c.get("id") for c in cles}
    i = n
    while ("k%d" % i) in ids:
        i += 1
    cles.append({"id": "k%d" % i, "label": (label or "").strip() or ("Clé %d" % n),
                 "token": tok, "ok": False})
    save_api_keys(cles)
    return {"ok": True, "id": "k%d" % i, "total": len(cles)}


def retirer_api_key(cle_id: str) -> dict:
    cles = [c for c in _cles_brutes() if c.get("id") != (cle_id or "")]
    save_api_keys(cles)
    return {"ok": True, "total": len(cles)}


def renommer_api_key(cle_id: str, label: str) -> dict:
    cles = _cles_brutes()
    for c in cles:
        if c.get("id") == cle_id:
            c["label"] = (label or "").strip()[:40] or c.get("label")
    save_api_keys(cles)
    return {"ok": True}


#: Les appels comptes mais pas encore ecrits, et la derniere ecriture.
#:
#: COMPTER NE DOIT PAS COUTER UNE ECRITURE DISQUE. La premiere version
#: enregistrait le fichier de configuration a CHAQUE requete reussie : sept
#: pages de ventes faisaient sept lectures + sept ecritures d'un fichier qui
#: porte aussi les cookies de session. On accumule en memoire et on ne pose
#: sur disque que de temps en temps -- un compteur d'appels perdu au
#: redemarrage n'a aucune consequence, contrairement a un fichier malmene.
_COMPTEURS: Dict[str, int] = {}
_COMPTEURS_TS = [0.0]
_COMPTEURS_PERIODE = 60.0


def _noter_cle(cle_id: str, ok: bool = None, repos_s: float = 0,
               erreur: str = "", compter: bool = False, compte: str = "",
               html: bool = None) -> None:
    """Met a jour l'etat d'une cle sans reecrire les autres.

    Un simple comptage n'ecrit rien : il s'accumule et part avec la prochaine
    ecriture utile, ou au bout d'une minute.
    """
    import time as _t
    if compter:
        _COMPTEURS[cle_id] = _COMPTEURS.get(cle_id, 0) + 1
    # Rien d'autre a dire, et l'heure d'ecrire n'est pas venue : on s'arrete
    # la. C'est le cas de l'immense majorite des appels.
    if (ok is None and repos_s <= 0 and not erreur and not compte
            and html is None
            and (_t.time() - _COMPTEURS_TS[0]) < _COMPTEURS_PERIODE):
        return
    with _VERROU_CLES:
        _COMPTEURS_TS[0] = _t.time()
        cles = _cles_brutes()
        for c in cles:
            if c.get("id") != cle_id:
                continue
            if ok is not None:
                c["ok"] = bool(ok)
            if compte:
                c["compte"] = compte[:80]
            # LA PAGE WEB N'EST PAS UNE PREUVE. MyPuls est derriere un
            # repartiteur de charge (en-tete x-iplb-instance) qui sert parfois
            # sa page a la place de l'API, avec un code 200, pour une cle
            # parfaitement valide -- constate le 05/09 apres plusieurs milliers
            # d'appels. Condamner sur une seule reponse HTML rejetait de
            # bonnes cles. On compte les fois CONSECUTIVES ; une seule reponse
            # correcte remet le compteur a zero.
            if html is True:
                c["html_suite"] = int(c.get("html_suite") or 0) + 1
                c["html_ts"] = _t.time()
            elif html is False:
                c["html_suite"] = 0
            if repos_s > 0:
                c["repos_jusqua"] = _t.time() + repos_s
            if erreur:
                c["derniere_erreur"] = erreur[:120]
            elif ok:
                c["derniere_erreur"] = ""
        # Les comptages en attente, pour TOUTES les cles : la prochaine
        # ecriture les emporte, quelle qu'en soit la raison.
        for c in cles:
            n = _COMPTEURS.pop(c.get("id"), 0)
            if n:
                c["appels"] = int(c.get("appels") or 0) + n
        save_api_keys(cles)


#: Ou en est la rotation. En memoire : deux processus tourneraient chacun sur
#: sa propre position, ce qui reste correct -- l'ordre importe peu, seul le
#: fait de ne pas taper toujours la meme cle compte.
_ROTATION = {"i": 0}

#: UN VERROU, parce que le trousseau est maintenant lu et ecrit par PLUSIEURS
#: FILS a la fois.
#:
#: `_noter_cle` fait lire-modifier-ecrire sur un fichier partage. Tant que les
#: appels etaient en serie, la sequence ne pouvait pas s'entrelacer. Des que
#: plusieurs fils tirent des pages en parallele, deux mises au repos
#: simultanees se marchent dessus : la seconde relit l'etat d'AVANT la
#: premiere et la reecrit par-dessus -- une cle saturee redevient disponible,
#: on la retape, elle rend 429, et on ne comprend pas pourquoi.
#:
#: Le meme verrou protege l'avance de la rotation : sans lui, deux fils
#: peuvent lire le meme index et partir sur la MEME cle, ce qui annule
#: exactement ce qu'on cherche a faire.
_VERROU_CLES = _th.Lock()


def _cle_disponible():
    """La prochaine cle utilisable : (id, jeton), ou (None, "") si toutes au
    repos. Rend la MOINS longtemps au repos en dernier recours, pour ne
    jamais bloquer completement."""
    import time as _t
    cles = _cles_brutes()
    if not cles:
        return None, ""
    maintenant = _t.time()
    libres = [c for c in cles if float(c.get("repos_jusqua") or 0) <= maintenant]

    # LES CLES FAUTIVES PASSENT EN DERNIER, elles ne sont pas retirees.
    #
    # Une cle refusee (401) ou qui rend du HTML n'est pas « en attente » : elle
    # ne se reparera pas toute seule. Continuer a la servir une fois sur dix
    # ferait echouer une page au hasard, et le diagnostic serait « ca marche
    # parfois » -- le pire des symptomes. On la garde a l'ecart tant qu'une
    # autre repond, sans l'effacer : c'est a l'ecran de la montrer et a
    # quelqu'un de la remplacer.
    # Une cle REFUSEE (401) est fautive tout de suite : elle ne se reparera
    # pas. Une cle qui rend du HTML ne l'est qu'apres SEUIL_HTML fois de
    # suite -- en deca, c'est le repartiteur de MyPuls qui hoquette, pas la
    # cle qui est mauvaise.
    saines = [c for c in libres
              if "refusée" not in str(c.get("derniere_erreur") or "")
              and (int(c.get("html_suite") or 0) < SEUIL_HTML
                   or maintenant - float(c.get("html_ts") or 0) > PAUSE_HTML_S)]
    if saines:
        libres = saines

    if libres:
        with _VERROU_CLES:
            _ROTATION["i"] = (_ROTATION["i"] + 1) % len(libres)
            c = libres[_ROTATION["i"]]
        return c.get("id"), (c.get("token") or "").strip()
    # Toutes au repos : on prend celle qui se reveille le plus tot. Elle
    # rendra peut-etre 429, et c'est mieux que de ne rien tenter -- l'appelant
    # saura que le quota est atteint au lieu de recevoir « pas de cle ».
    c = min(cles, key=lambda x: float(x.get("repos_jusqua") or 0))
    return c.get("id"), (c.get("token") or "").strip()


def api_token() -> str:
    """La cle a utiliser MAINTENANT. Une seule cle : c'est elle, comme avant."""
    _id, tok = _cle_disponible()
    return tok


def api_configured() -> bool:
    return bool(api_token())


#: LES EN-TETES DE TOUT APPEL A L'API.
#:
#: Le scraping annonce un navigateur depuis toujours ; l'API, elle, partait
#: avec « python-requests/2.32.5 ». Un repartiteur qui filtre les robots sert
#: exactement ce qu'on observait : sa page web, avec un code 200, par
#: intermittence et d'autant plus volontiers que le debit monte. Une bonne
#: cle passait alors pour mauvaise.
#:
#: On annonce donc la meme chose que le reste du site. Ce n'est pas un
#: deguisement : l'appel reste authentifie par X-API-TOKEN, et MyPuls
#: documente cette API pour des outils comme le notre.
_UA_API = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def _entetes_api(token: str) -> dict:
    return {"X-API-TOKEN": token, "Accept": "application/json",
            "User-Agent": _UA_API}


def _reprises_possibles() -> int:
    """Combien de fois on peut retenter avec une AUTRE cle.

    Une seule reprise suffisait tant qu'une cle fautive etait l'exception.
    Avec dix cles collees d'un coup, plusieurs peuvent etre mauvaises : la
    reprise unique retombait sur une autre mauvaise et l'appel echouait quand
    meme. On s'autorise autant d'essais qu'il y a de cles -- la rotation en
    sert une differente a chaque fois -- plafonne a cinq, parce qu'au-dela
    ce n'est plus une cle fautive, c'est le trousseau entier.
    """
    return max(0, min(5, len(_cles_brutes()) - 1))


def api_get(path: str, params: dict = None, _essai: int = 0) -> dict:
    """GET sur l'API MyPuls. Retourne {ok, data} ou {ok: False, error}.

    TOURNE SUR LE TROUSSEAU. Une cle qui prend un 429 est mise au repos
    pendant la duree que MyPuls annonce (`Retry-After`), et l'appel est
    RETENTE avec la suivante. Sans cette reprise, la rotation ne servirait a
    rien : on rendrait l'erreur alors qu'une autre cle attend, inutilisee.

    Une seule reprise : au-dela, soit toutes les cles sont saturees -- et le
    quota est manifestement compte ailleurs que par cle -- soit le probleme
    n'est pas le quota. Insister ferait tourner la boucle sans rien apprendre.
    """
    cle_id, tok = _cle_disponible()
    if not tok:
        return {"ok": False, "error": "Aucun token API MyPuls (Settings → MyPuls)"}
    import requests
    url = f"{BASE_URL}/api/v1/{path.lstrip('/')}"
    try:
        r = requests.get(url, headers=_entetes_api(tok),
                         params=params or {}, timeout=TIMEOUT)
    except Exception as e:
        return {"ok": False, "error": f"Connexion API impossible : {e}"}

    if r.status_code == 429:
        # MyPuls dit quand revenir : on le croit, plutot que de deviner.
        try:
            repos = float(r.headers.get("Retry-After") or 60)
        except (TypeError, ValueError):
            repos = 60.0
        _noter_cle(cle_id, repos_s=max(1.0, min(300.0, repos)),
                   erreur="quota atteint (429)")
        if _essai < _reprises_possibles():
            return api_get(path, params, _essai=_essai + 1)
        return {"ok": False, "error": "Quota MyPuls atteint (429), "
                                      "réessai dans %ds" % int(repos)}

    if r.status_code in (401, 403):
        # 401 = la cle est mauvaise ; 403 = elle est bonne mais n'a pas la
        # portee. On ne les confond pas : la premiere se remplace, la
        # seconde demande un compte owner / team leader.
        _noter_cle(cle_id, ok=(r.status_code == 403),
                   erreur=("clé refusée (401)" if r.status_code == 401
                           else "hors périmètre (403)"))
        # UNE CLE FAUTIVE NE DOIT PAS FAIRE TOMBER L'APPEL. Avec dix cles au
        # trousseau, la rotation finit forcement par tomber sur celle qui a
        # ete mal collee ; sans reprise, une page entiere echouerait une fois
        # sur dix, au hasard, et le diagnostic serait « ca marche parfois ».
        # ON RETENTE AUSSI SUR 403, et c'est un changement de raisonnement.
        #
        # Le commentaire ci-dessus supposait qu'un 403 vaut pour tout le
        # trousseau : « la portee demande un compte owner ». Vrai quand
        # toutes les cles couvrent le meme perimetre ; faux ici. Mesure du
        # 21/09/2026 sur la creatrice 3673 (Lola), chaque cle testee une par
        # une : HUIT des onze rendent 200, trois rendent 403. Une creatrice
        # ajoutee sur un compte n'est visible que par les cles de ce compte.
        #
        # Sans reprise, elle apparaissait ou disparaissait selon la cle tiree
        # au hasard — le « ca marche parfois » que ce fichier dit justement
        # vouloir eviter. Le nombre d'essais reste borne : si AUCUNE cle n'a
        # le droit, on rend la meme erreur, juste un peu plus tard.
        if r.status_code in (401, 403) and _essai < _reprises_possibles():
            return api_get(path, params, _essai=_essai + 1)
        return {"ok": False, "error": f"Token API refusé (HTTP {r.status_code})"}
    if r.status_code == 404:
        return {"ok": False, "error": f"Endpoint introuvable : {url}"}
    if r.status_code != 200:
        return {"ok": False, "error": f"HTTP {r.status_code} : {r.text[:200]}"}
    try:
        d = r.json()
    except Exception:
        # DU HTML A LA PLACE DU JSON, c'est MyPuls qui sert sa page de
        # connexion : le jeton n'en est pas un (un cookie colle a la place
        # d'une cle d'API, par exemple). Mesure du 05/09/2026, apres l'ajout
        # de plusieurs cles d'un coup. Meme traitement qu'un 401 : on marque
        # la cle et on laisse une autre repondre.
        _noter_cle(cle_id, html=True,
                   erreur="MyPuls a répondu par une page web (répartiteur ?)")
        if _essai < _reprises_possibles():
            return api_get(path, params, _essai=_essai + 1)
        return {"ok": False,
                "error": "Réponse non-JSON — cette clé n'est pas un X-API-TOKEN "
                         "(Settings › MyPuls › Tester chaque clé)"}
    # Une reponse correcte efface la suite de HTML : la cle va bien.
    _noter_cle(cle_id, ok=True, compter=True, html=False)
    return {"ok": True, "data": d}


def api_post(path: str, corps: dict = None, _essai: int = 0) -> dict:
    """POST sur l'API MyPuls : une CREATION. Rend {ok, data, statut} ou
    {ok: False, error, statut, rien_cree}.

    Une creation ne se retente pas comme une lecture : MyPuls ne sait pas
    effacer un tracking, un second envoi apres une reponse perdue en laisserait
    deux, a vie. « rien_cree » dit donc ce que la reponse PROUVE :
      - True  : MyPuls a refuse avant d'agir (pas de cle, 400, 401, 403, 404,
                422, 429). Sur 401 / 403 / 429 on change de cle, comme api_get
                (une creatrice n'est visible que par les cles de son compte) ;
      - False : on ne sait pas (delai depasse, coupure, 5xx, 2xx illisible).
                Jamais de second envoi ici : l'appelant regarde ce qui existe.
    """
    cle_id, tok = _cle_disponible()
    if not tok:
        return {"ok": False, "statut": 0, "rien_cree": True,
                "error": "Aucun token API MyPuls (Settings → MyPuls)"}
    import requests
    url = f"{BASE_URL}/api/v1/{path.lstrip('/')}"
    try:
        r = requests.post(url, headers=_entetes_api(tok), json=corps or {}, timeout=TIMEOUT)
    except Exception as e:
        # parti ou pas, on ne le sait pas : un delai depasse peut cacher une
        # creation faite
        return {"ok": False, "statut": 0, "rien_cree": False,
                "error": f"l'API n'a pas répondu ({type(e).__name__})"}
    code = r.status_code

    def raison() -> str:
        try:
            d = r.json()
            if isinstance(d, dict):
                txt = " | ".join(str(d[k]) for k in ("message", "error", "detail", "invalid_group_ids")
                                 if d.get(k))
                if txt:
                    return txt[:200]
        except Exception:
            pass
        import re as _re
        return _re.sub(r"\s+", " ", _re.sub(r"<[^>]+>", " ", r.text or ""))[:200] or "réponse vide"

    if code == 429:
        try:
            repos = float(r.headers.get("Retry-After") or 60)
        except (TypeError, ValueError):
            repos = 60.0
        _noter_cle(cle_id, repos_s=max(1.0, min(300.0, repos)), erreur="quota atteint (429)")
        if _essai < _reprises_possibles():
            return api_post(path, corps, _essai=_essai + 1)
        return {"ok": False, "statut": 429, "rien_cree": True,
                "error": "Quota MyPuls atteint (429), réessai dans %ds" % int(repos)}
    if code in (401, 403):
        _noter_cle(cle_id, ok=(code == 403),
                   erreur=("clé refusée (401)" if code == 401 else "hors périmètre (403)"))
        if _essai < _reprises_possibles():
            return api_post(path, corps, _essai=_essai + 1)
        return {"ok": False, "statut": code, "rien_cree": True,
                "error": f"Token API refusé (HTTP {code})"}
    if code in (400, 404, 405, 422):
        return {"ok": False, "statut": code, "rien_cree": True, "error": f"HTTP {code} : {raison()}"}
    if code not in (200, 201):
        return {"ok": False, "statut": code, "rien_cree": False, "error": f"HTTP {code} : {raison()}"}
    try:
        d = r.json()
    except Exception:
        # la page web du repartiteur a la place du JSON (voir api_get) : la
        # demande n'a sans doute pas atteint l'API, mais rien ne le prouve
        _noter_cle(cle_id, html=True, erreur="MyPuls a répondu par une page web (répartiteur ?)")
        return {"ok": False, "statut": code, "rien_cree": False,
                "error": "MyPuls a répondu par une page web au lieu de l'API"}
    _noter_cle(cle_id, ok=True, compter=True, html=False)
    return {"ok": True, "data": d, "statut": code}


def api_session() -> dict:
    """Vérifie le token (GET /session)."""
    return api_get("session")


def api_creators() -> dict:
    """Liste des creators du périmètre (GET /creators)."""
    return api_get("creators")


def api_creators_parsed() -> list:
    """Créateurs normalisés : [{id, pseudo, platform, currency, active}].
    L'API donne EXPLICITEMENT la plateforme (mym/onlyfans) et la devise ->
    plus besoin de deviner à partir du nom ou de la devise."""
    res = api_creators()
    if not res.get("ok"):
        return []
    d = res.get("data")
    items = d if isinstance(d, list) else None
    if items is None and isinstance(d, dict):
        inner = d.get("data")
        items = inner.get("data") if isinstance(inner, dict) else inner
    out = []
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        out.append({
            "id": it.get("id"),
            "pseudo": (it.get("pseudo") or it.get("name") or "").strip(),
            "platform": (it.get("platform") or "").strip().lower(),
            "currency": (it.get("currency") or "").strip().upper(),
            "active": bool(it.get("active", True)),
        })
    return out


_API_CREATORS_CACHE: Dict[str, Any] = {}     # {"t": ts, "v": [...]}
_API_CREATORS_TTL = 300                      # 5 min, comme _API_OVERVIEW_TTL


def api_creators_cached(force: bool = False) -> list:
    """api_creators_parsed() avec cache 5 min PARTAGÉ dashboard + facture.
    La page Facture appelait /creators une fois PAR LIGNE (N+1) : ici, 1 fois."""
    import time as _t
    hit = _API_CREATORS_CACHE.get("v")
    if hit and not force and (_t.time() - _API_CREATORS_CACHE.get("t", 0)) < _API_CREATORS_TTL:
        return hit
    out = api_creators_parsed()
    if out:                      # on ne met JAMAIS une liste vide en cache
        _API_CREATORS_CACHE["v"] = out
        _API_CREATORS_CACHE["t"] = _t.time()
        return out
    return hit or []             # API en vrac -> on ressert le dernier bon état


_API_STATS_CACHE: Dict[str, Any] = {}
_API_STATS_TTL = 300


# ---- Dernier BON relevé par (créatrice, période), persisté sur disque ----
# L'API MyPuls a des ratés réguliers -> sans ça, chaque créatrice en erreur
# tombait à 0 $ et le dashboard affichait « Total PARTIEL » en boucle.
_LASTGOOD_FILE = DATA_DIR / "mypuls_stats_lastgood.json"
_LASTGOOD_LOCK = _th.Lock()
_LASTGOOD_MEM: Dict[str, Any] = {}
_LASTGOOD_LOADED = [False]


def _lastgood_load():
    if _LASTGOOD_LOADED[0]:
        return
    _LASTGOOD_LOADED[0] = True
    try:
        if _LASTGOOD_FILE.exists():
            d = json.loads(_LASTGOOD_FILE.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                _LASTGOOD_MEM.update(d)
    except Exception:
        pass


def _lastgood_save():
    import time as _t
    try:
        # purge : les périodes de plus de 45 jours ne seront plus re-demandées
        cut = _t.time() - 45 * 86400
        for k in [k for k, v in _LASTGOOD_MEM.items() if (v or {}).get("ts", 0) < cut]:
            _LASTGOOD_MEM.pop(k, None)
        tmp = _LASTGOOD_FILE.with_suffix(".json.tmp")
        safe_json.write_text(tmp, json.dumps(_LASTGOOD_MEM, ensure_ascii=False))
        os.replace(str(tmp), str(_LASTGOOD_FILE))
    except Exception:
        pass


def api_creator_stats_cached(creator_id, date_from: str, date_to: str) -> dict:
    """api_creator_stats() avec cache 5 min par (créatrice, période).
    Les ÉCHECS ne sont pas mis en cache (un 429 passager se rattrape seul) MAIS
    on ressert alors le DERNIER BON relevé (persisté) marqué stale=True :
    mieux vaut un chiffre d'il y a 10 min qu'un faux 0."""
    import time as _t
    key = f"{creator_id}|{date_from}|{date_to}"
    hit = _API_STATS_CACHE.get(key)
    if hit and (_t.time() - hit[0]) < _API_STATS_TTL:
        return hit[1]
    r = api_creator_stats(creator_id, date_from, date_to)
    if r.get("ok"):
        _API_STATS_CACHE[key] = (_t.time(), r)
        if len(_API_STATS_CACHE) > 200:
            _API_STATS_CACHE.clear()
        try:
            rev = ((r.get("data") or {}).get("revenue") or {})
            with _LASTGOOD_LOCK:
                _lastgood_load()
                _LASTGOOD_MEM[key] = {"ts": _t.time(), "revenue": rev}
                _lastgood_save()
        except Exception:
            pass
        return r
    # Échec -> dernier bon relevé si on en a un
    with _LASTGOOD_LOCK:
        _lastgood_load()
        lg = _LASTGOOD_MEM.get(key)
    if lg and isinstance(lg.get("revenue"), dict):
        return {"ok": True, "stale": True, "stale_ts": lg.get("ts"),
                "data": {"revenue": lg["revenue"]}}
    return r


def api_creator_stats(creator_id, date_from: str = "", date_to: str = "") -> dict:
    """Statistiques d'un creator sur une période (GET /creators/{id}/stats)."""
    p = {}
    if date_from:
        p["from"] = date_from
    if date_to:
        p["to"] = date_to
    return api_get(f"creators/{creator_id}/stats", p)


_API_DAY_CACHE: Dict[str, Any] = {}
_API_DAY_TTL = 300  # 5 min, comme les autres caches API


def api_revenue_by_day(creator_id, date_from: str = "", date_to: str = "") -> dict:
    """Revenus journaliers d'un creator (GET /creators/{id}/revenue-by-day).

    Cache 5 min PAR CREATRICE, succes uniquement — meme regle que
    api_creator_stats_cached. Sans lui, api_revenue_series ne pouvait etre
    econome qu'en mettant en cache la SERIE AGREGEE : une seule creatrice en
    429 et la courbe amputee etait servie 5 minutes comme si elle etait
    complete. Avec ce cache, refuser une serie incomplete ne coute qu'un
    rappel des creatrices qui ont echoue, pas de toutes.
    """
    import time as _t
    key = f"{creator_id}|{date_from}|{date_to}"
    hit = _API_DAY_CACHE.get(key)
    if hit and (_t.time() - hit[0]) < _API_DAY_TTL:
        return hit[1]
    p = {}
    if date_from:
        p["from"] = date_from
    if date_to:
        p["to"] = date_to
    r = api_get(f"creators/{creator_id}/revenue-by-day", p)
    if r.get("ok"):
        _API_DAY_CACHE[key] = (_t.time(), r)
        if len(_API_DAY_CACHE) > 200:
            _API_DAY_CACHE.clear()
    return r


_API_OVERVIEW_CACHE: Dict[str, Any] = {}
_API_OVERVIEW_TTL = 300  # 5 min

#: REPOS APRES UN AGREGAT PARTIEL.
#:
#: Un agregat ampute (une creatrice en 429 ou en timeout) n'etait PAS mis en
#: cache, pour ne pas afficher un total partiel comme s'il etait complet. La
#: precaution est juste, la consequence ne l'etait pas : sans cache, le rendu
#: suivant relancait les trente-trois requetes, qui retombaient sur la meme
#: minute saturee, qui produisait un nouvel agregat partiel. La saturation
#: s'entretenait elle-meme, et le premier 429 suffisait a l'installer.
#:
#: On garde donc le resultat -- AVEC ses drapeaux `errors` et `stale`, que
#: l'ecran affiche deja -- mais tres brievement : de quoi absorber la rafale
#: de rendus d'une meme page sans figer une valeur incomplete.
_API_PARTIEL_TTL = 45

#: SERVIR D ABORD, RAFRAICHIR ENSUITE.
#:
#: Un agregat coute une trentaine d appels HTTP -- un par creatrice, jusqu a
#: trente secondes chacun au pire. Tant que le cache etait frais, la page
#: sortait en quelques millisecondes ; des qu il expirait, le clic suivant
#: repayait la note entiere, et le proprietaire voyait son tableau de bord
#: « toujours en train de calculer ». Cinq periodes, cinq caches : la
#: probabilite de tomber sur une expiration etait forte.
#:
#: On rend desormais la valeur perimee TOUT DE SUITE, et on lance le calcul
#: en tache de fond. La page est instantanee des le deuxieme affichage, les
#: chiffres ont au pire quelques minutes -- l ecran le dit -- et le nombre
#: d appels reste le meme qu avant : un rafraichissement par fenetre de TTL,
#: jamais deux en parallele sur la meme periode.
_API_OVERVIEW_EN_COURS: set = set()
_API_OVERVIEW_LOCK = _th.Lock()
#: Au-dela, une valeur perimee n est plus resservie : mieux vaut attendre que
#: de montrer les revenus d il y a une heure.
_API_OVERVIEW_PERIME_MAX = 3600

# OnlyFans marché US (ids MyPuls). Le reste des comptes OnlyFans = marché FR.
# UNE seule liste, celle de revenus_segments : la copie d'ici avait oublié
# Seren, que l'autre table aurait dû porter aussi — deux tables, deux réponses.
from revenus_segments import OF_US_IDS as OF_US_CREATOR_IDS


def _creatrices_recentes(jours: int = 45) -> Dict[int, str]:
    """{id: nom} des créatrices relevées avec du chiffre ces `jours` derniers jours.

    C'est la liste des ATTENDUES : une créatrice qui disparaît de /creators en
    sortait du total sans un mot — Jessye et Khloé, le 11/10/2026, et le
    relevé restait marqué « complet ». Le nom vient du dernier cache de
    scraping ; à défaut, l'id.
    """
    import time as _t
    with _LASTGOOD_LOCK:
        _lastgood_load()
        items = list(_LASTGOOD_MEM.items())
    seuil = _t.time() - jours * 86400
    ids = set()
    for k, v in items:
        try:
            if (v or {}).get("ts", 0) >= seuil and float(((v or {}).get("revenue") or {}).get("total") or 0) > 0:
                ids.add(int(str(k).split("|", 1)[0]))
        except (TypeError, ValueError):
            continue
    try:
        noms = {int(i): str(n) for n, i in (load_config().get("creators_cache") or {}).items()}
    except Exception:
        noms = {}
    return {i: noms.get(i) or f"créatrice MyPuls n°{i}" for i in ids}


def _complement_infloww(creators, date_from: str, date_to: str, segment: str = "all",
                        exclude=()) -> Optional[dict]:
    """Infloww pour les créatrices OnlyFans que MyPuls ne voit pas (revenus_infloww).

    Le banc d'essai ne lit jamais Infloww : la clé du poste est réelle, et un
    test qui bouche MyPuls verrait sinon s'ajouter les vraies ventes du jour.
    """
    if os.environ.get("VABOT_BANC_ESSAI"):
        return None
    try:
        import revenus_infloww
        # « vue » = COMPTÉE par MyPuls : une créatrice listée mais inactive n'y
        # entre dans aucun total, Infloww doit pouvoir la reprendre
        return revenus_infloww.complement(
            [c.get("id") for c in creators if c.get("active")], date.fromisoformat(date_from),
            date.fromisoformat(date_to), segment, exclude,
            [(c.get("id"), c.get("pseudo")) for c in creators if c.get("platform") == "onlyfans"],
            _creatrices_recentes())
    except Exception as e:                       # noqa: BLE001
        # Une panne ici ne doit pas emporter MyPuls : on la DIT, comme une
        # créatrice en erreur.
        return {"creatrices": [], "erreurs": [f"Infloww : {type(e).__name__} {str(e)[:60]}"],
                "manquantes": [], "a_classer": [], "a_rattacher": []}


def ventes_infloww_hors_mypuls(creator_id, date_from: str, date_to: str) -> Optional[dict]:
    """Pour la Facture : les ventes Infloww d'une créatrice que MyPuls ne compte
    plus, sinon None. Même règle et même banc d'essai que _complement_infloww.
    Lève infloww.ErreurInfloww si Infloww ne répond pas."""
    if os.environ.get("VABOT_BANC_ESSAI"):
        return None
    import revenus_infloww
    vus = [c.get("id") for c in api_creators_cached() if c.get("active")]
    return revenus_infloww.net_hors_mypuls(creator_id, date.fromisoformat(date_from),
                                           date.fromisoformat(date_to), vus)


def _relancer_overview(key, date_from, date_to, eur_usd, exclude, segment="all"):
    """Recalcule un agregat perime en tache de fond, une seule fois a la fois.

    Le verrou n'est pas une precaution theorique : cinq onglets ouverts sur la
    meme periode lanceraient cinq fois trente requetes sur la meme minute, ce
    qui est exactement la rafale que MyPuls repond par des 429.
    """
    with _API_OVERVIEW_LOCK:
        if key in _API_OVERVIEW_EN_COURS:
            return
        _API_OVERVIEW_EN_COURS.add(key)

    def _tourner():
        try:
            api_overview(date_from, date_to, eur_usd, force=True, exclude=exclude, segment=segment)
        except Exception:
            pass
        finally:
            with _API_OVERVIEW_LOCK:
                _API_OVERVIEW_EN_COURS.discard(key)

    try:
        _th.Thread(target=_tourner, name="mypuls-overview", daemon=True).start()
    except Exception:
        with _API_OVERVIEW_LOCK:
            _API_OVERVIEW_EN_COURS.discard(key)


def api_overview(date_from: str, date_to: str, eur_usd: float = 1.14,
                 force: bool = False, exclude=None, segment="all") -> dict:
    """Revenus agrégés via l'API officielle, sur une période.

    IMPORTANT : l'API renvoie déjà du NET (frais plateforme déduits) — on
    n'applique donc AUCUNE déduction supplémentaire. Les montants EUR (MyM) sont
    convertis en USD. Retourne {ok, total_usd, segments, types, creators}.
    """
    import time as _t
    # modèles écartées (ex bella) : mêmes règles de match que le chemin scraping
    _excl = {re.sub(r"[^a-z0-9]", "", str(x).lower()) for x in (exclude or set())}
    key = f"{date_from}|{date_to}|{eur_usd}|{','.join(sorted(_excl))}|{segment}"
    hit = _API_OVERVIEW_CACHE.get(key)
    if hit and not force:
        _age = _t.time() - hit[0]
        _ttl = (_API_PARTIEL_TTL
                if (hit[1].get("errors") or hit[1].get("stale"))
                else _API_OVERVIEW_TTL)
        if _age < _ttl:
            return dict(hit[1], age_s=int(_age))
        # PERIME MAIS EXPLOITABLE : on le rend tel quel, et on recalcule
        # derriere. L appelant n attend rien ; l ecran affiche l age.
        if _age < _API_OVERVIEW_PERIME_MAX:
            _relancer_overview(key, date_from, date_to, eur_usd, exclude, segment)
            return dict(hit[1], age_s=int(_age), rafraichissement=True)
    if not api_configured():
        return {"ok": False, "error": "Token API MyPuls absent"}
    creators = api_creators_cached(force=force)
    if not creators:
        return {"ok": False, "error": "Aucun creator renvoyé par l'API"}

    seg = {"mym": 0.0, "of_fr": 0.0, "of_us": 0.0}
    types = {"Subscriptions": 0.0, "Posts": 0.0, "Messages": 0.0,
             "Tips": 0.0, "Referrals": 0.0, "Streams": 0.0}
    # split par famille de plateforme : permet au dashboard de calculer un BRUT
    # par type (les commissions different : OnlyFans 20 %, MyM 26 %)
    types_of = dict(types)
    types_mym = dict(types)
    per_creator, errors, stale = [], [], []
    # Ce qu'aucune carte ne reconnait : compte a part, jamais perdu.
    hors_type = {"montant": 0.0, "libelles": []}

    def _hors_libelle(k):
        """Note un libelle mis a l'ecart : sans doublon, et plafonne pour ne
        pas transformer la reponse en liste a rallonge."""
        t = str(k)
        if t not in hors_type["libelles"] and len(hors_type["libelles"]) < 12:
            hors_type["libelles"].append(t)
    def _retenue(c) -> bool:
        """Créatrice à compter. Un seul point de décision : le préchargement et
        la boucle doivent porter EXACTEMENT sur le même ensemble."""
        from revenus_segments import LUES_CHEZ_INFLOWW, creator_segment
        if not c.get("active") or c.get("id") in LUES_CHEZ_INFLOWW:
            return False
        if segment != "all" and creator_segment(c.get("id"), c.get("platform")) != segment:
            return False
        _ps = re.sub(r"[^a-z0-9]", "", str(c.get("pseudo") or "").lower())
        # modèle écartée (le scraping l'excluait, l'API doit aussi)
        return not (_excl and any(_ps == e or _ps.startswith(e) for e in _excl))

    # Préchargement en parallèle. Chaque relevé coûtait un aller-retour HTTP de
    # 30 s au pire, ET ILS PARTAIENT L'UN APRÈS L'AUTRE : avec une vingtaine de
    # créatrices la page Revenus tenait un worker pendant des minutes, si bien
    # que /home/overview finissait en 503 — le serveur n'avait plus un seul
    # worker libre pour ses propres pages.
    # On ne remplit ici que le CACHE. La boucle qui suit reste séquentielle et
    # inchangée : c'est elle qui additionne de l'argent, on n'y touche pas. Si
    # le préchargement échoue, elle se comporte exactement comme avant.
    try:
        from concurrent.futures import ThreadPoolExecutor as _Pool
        _a_charger = [c for c in creators if _retenue(c)]
        if len(_a_charger) > 1:
            with _Pool(max_workers=6) as _ex:
                list(_ex.map(
                    lambda _c: api_creator_stats_cached(_c["id"], date_from, date_to),
                    _a_charger))
    except Exception:
        pass          # préchargement best-effort : la boucle sait se débrouiller

    for c in creators:
        if not _retenue(c):
            continue
        r = api_creator_stats_cached(c["id"], date_from, date_to)
        if not r.get("ok"):
            errors.append(f"{c.get('pseudo') or c.get('id')}: {str(r.get('error'))[:60]}")
            continue
        if r.get("stale"):
            stale.append(str(c.get("pseudo") or c.get("id")))
        rev = ((r.get("data") or {}).get("revenue") or {})
        cur = (rev.get("currency") or c.get("currency") or "USD").upper()
        rate = eur_usd if cur == "EUR" else 1.0
        total_usd = float(rev.get("total") or 0) * rate
        if c.get("platform") == "onlyfans":
            seg["of_us" if c.get("id") in OF_US_CREATOR_IDS else "of_fr"] += total_usd
        else:
            seg["mym"] += total_usd
        for k, v in (rev.get("by_type") or {}).items():
            bucket = famille_api(k)
            try:
                _amt = float(v or 0) * rate
            except (TypeError, ValueError):
                # Convertir AVANT de trancher faisait dependre tout l'agregat
                # d'un champ qu'on a justement decide de ne pas comprendre :
                # by_type={'message': 100, 'breakdown': {...}} levait une
                # TypeError, et api_overview partait en erreur EN ENTIER.
                # Son seul appelant (page Revenus) avale l'exception dans un
                # except large : la page retombait SANS RIEN DIRE sur les
                # chiffres du scraping, qui ne contiennent pas les revenus
                # « post » — total sous-evalue, seule trace un log.warning.
                # Une case illisible est donc mise de cote avec son libelle
                # (son montant, lui, reste inconnu : il ne peut pas entrer
                # dans "montant"), et le reste de la creatrice est compte.
                _hors_libelle("%s (montant illisible)" % k)
                continue
            if not bucket:
                # Un libelle que _MAP ne connait pas etait jete : le montant
                # restait dans total_usd mais dans AUCUNE carte, si bien que
                # la somme des cartes ne recoupait plus le total et que
                # personne ne pouvait dire d'ou venait l'ecart. C'est
                # exactement ainsi que « Media prive » avait disparu du cote
                # scraping. On le garde, avec son libelle en clair.
                hors_type["montant"] += _amt
                _hors_libelle(k)
                continue
            types[bucket] += _amt
            (types_of if c.get("platform") == "onlyfans" else types_mym)[bucket] += _amt
        if total_usd:
            per_creator.append({"pseudo": c.get("pseudo"), "usd": round(total_usd, 2),
                                "platform": c.get("platform"), "id": c.get("id"),
                                "source": "mypuls"})
    # CE QUE MYPULS NE VOIT PAS. Depuis le 11/10/2026, Jessye et Khloé sortaient
    # de toutes les périodes sans un mot. Infloww les apporte, une créatrice
    # entière à la fois (jamais une vente des deux côtés), et celles que
    # personne ne voit sont NOMMÉES : le bandeau « Total PARTIEL » les cite.
    _cpl = _complement_infloww(creators, date_from, date_to, segment, _excl) or {}
    for x in _cpl.get("creatrices") or []:
        seg[x["segment"]] += x["net"]
        for k, v in x["types"].items():
            types[k] += v
            types_of[k] += v
        if x["hors"]["montant"]:
            hors_type["montant"] += x["hors"]["montant"]
            for lib in x["hors"]["libelles"]:
                _hors_libelle(lib)
        if x["net"]:
            per_creator.append({"pseudo": x["nom"], "usd": round(x["net"], 2),
                                "platform": "onlyfans", "id": x["id_mypuls"],
                                "source": "infloww"})
    errors += _cpl.get("erreurs") or []
    per_creator.sort(key=lambda x: -x["usd"])
    out = {"ok": True, "total_usd": round(sum(seg.values()), 2),
           "segments": {k: round(v, 2) for k, v in seg.items()},
           "types": {k: round(v, 2) for k, v in types.items()},
           "types_of": {k: round(v, 2) for k, v in types_of.items()},
           "types_mym": {k: round(v, 2) for k, v in types_mym.items()},
           # Tant que "montant" vaut 0, la somme des cartes recoupe total_usd.
           "types_hors": {"montant": round(hors_type["montant"], 2),
                          "libelles": hors_type["libelles"]},
           "creators": per_creator, "errors": errors, "stale": stale,
           # absences DURABLES (pas une lecture ratée) : le relevé reste
           # valable pour ce qui est lisible, mais le total est partiel
           "manquantes": _cpl.get("manquantes") or [],
           "infloww": [x["nom"] for x in _cpl.get("creatrices") or []],
           "a_classer": _cpl.get("a_classer") or [],
           "a_rattacher": _cpl.get("a_rattacher") or []}
    # UN AGRÉGAT AMPUTÉ EST GARDÉ, MAIS BRIÈVEMENT (45 s au lieu de 5 min).
    # Ne rien garder du tout relançait les trente-trois requêtes au rendu
    # suivant, sur la même minute saturée : la panne se réalimentait. Le
    # résultat part avec ses drapeaux `errors` / `stale`, que l'écran affiche
    # — un total partiel ne peut donc pas passer pour complet.
    _API_OVERVIEW_CACHE[key] = (_t.time(), out)
    if len(_API_OVERVIEW_CACHE) > 40:
        _API_OVERVIEW_CACHE.clear()
    return out


_API_SERIES_CACHE: Dict[str, Any] = {}
_API_SERIES_TTL = 300


def api_revenue_series(date_from: str, date_to: str, eur_usd: float = 1.14, segment="all") -> dict:
    """Série journalière AGRÉGÉE toutes créatrices actives, en USD (API officielle).

    Somme les /creators/{id}/revenue-by-day de chaque créatrice active, converti
    par devise (EUR MyM -> USD au taux fourni). Contrairement au scraping, la
    série couvre TOUTES les créatrices (le chart scrapé tronquait au top 10) et
    convertit au lieu d'additionner EUR et USD bruts. Cache 5 min.
    Retourne {ok, days:[...], usd:[...], errors:[...]}.
    """
    import time as _t
    key = f"{date_from}|{date_to}|{eur_usd}|{segment}"
    hit = _API_SERIES_CACHE.get(key)
    if hit:
        # Même règle que l'agrégat : une série amputée ne vaut que 45 s, une
        # série complète cinq minutes.
        _ttl = (_API_PARTIEL_TTL if hit[1].get("error") or hit[1].get("errors")
                else _API_SERIES_TTL)
        if (_t.time() - hit[0]) < _ttl:
            return hit[1]
    if not api_configured():
        return {"ok": False, "error": "Token API MyPuls absent"}
    creators = api_creators_cached()
    if not creators:
        return {"ok": False, "error": "Aucun creator renvoyé par l'API"}
    # Retirées ICI, pas dans la boucle plus bas : un patch local du serveur
    # (dashboard-performance) réécrit cette boucle. La toucher le faisait
    # sauter, lui et les trois patchs du dashboard qui le suivent (02/01/2027).
    from revenus_segments import LUES_CHEZ_INFLOWW
    creators = [c for c in creators if c.get("id") not in LUES_CHEZ_INFLOWW]
    sums: Dict[str, float] = {}
    sums_of: Dict[str, float] = {}    # split par plateforme : permet au
    sums_mym: Dict[str, float] = {}   # dashboard de calculer un BRUT par jour
    order: List[str] = []          # ordre des jours du 1er retour OK (même
    errors = []                    # période partout -> mêmes labels)
    from revenus_segments import creator_segment
    for c in creators:
        if segment != "all" and creator_segment(c.get("id"), c.get("platform")) != segment:
            continue
        if not c.get("active"):
            continue
        r = api_revenue_by_day(c["id"], date_from, date_to)
        if not r.get("ok"):
            errors.append(f"{c.get('pseudo') or c.get('id')}: {str(r.get('error'))[:60]}")
            continue
        dd = (r.get("data") or {})
        labels = [str(x) for x in (dd.get("labels") or [])]
        vals = dd.get("revenue_by_day") or []
        cur = (dd.get("currency") or c.get("currency") or "USD").upper()
        rate = eur_usd if cur == "EUR" else 1.0
        bucket = sums_of if c.get("platform") == "onlyfans" else sums_mym
        if not order:
            order = labels
        for d_i, v in zip(labels, vals):
            try:
                amt = float(v or 0) * rate
                sums[d_i] = sums.get(d_i, 0.0) + amt
                bucket[d_i] = bucket.get(d_i, 0.0) + amt
            except Exception:
                pass
    # Les mêmes créatrices qu'api_overview prend chez Infloww, jour de Paris
    # par jour de Paris : sans elles, la courbe ne recoupait plus le total.
    _cpl = _complement_infloww(creators, date_from, date_to, segment) or {}
    _par_iso = {str(d)[:10]: d for d in sums}
    for x in _cpl.get("creatrices") or []:
        for jour, usd in (x.get("jours") or {}).items():
            d_i = _par_iso.setdefault(jour, jour)
            sums[d_i] = sums.get(d_i, 0.0) + usd
            sums_of[d_i] = sums_of.get(d_i, 0.0) + usd
    errors += _cpl.get("erreurs") or []
    days = [d for d in order if d in sums] + sorted(k for k in sums if k not in order)
    if not days and hit:
        # API en vrac (429, timeout) -> on ressert la dernière bonne série
        # plutôt que de faire retomber la courbe sur le scraping
        return hit[1]
    out = {"ok": bool(days), "days": days,
           "usd": [round(sums[d], 2) for d in days],
           "usd_of": [round(sums_of.get(d, 0.0), 2) for d in days],
           "usd_mym": [round(sums_mym.get(d, 0.0), 2) for d in days],
           "errors": errors}
    if not days:
        out["error"] = "; ".join(errors) or "Aucune donnée"
    # Une série AMPUTÉE est gardée 45 s, pas 5 minutes : servir une courbe
    # partielle comme si elle était complète serait faux, mais ne rien garder
    # faisait retenter seize requêtes à chaque rendu, sur la minute même où
    # l'API venait de refuser. Un échec franc, lui, n'est jamais mis en cache.
    if out["ok"]:
        _API_SERIES_CACHE[key] = (_t.time(), out)
        if len(_API_SERIES_CACHE) > 40:
            _API_SERIES_CACHE.clear()
    return out


SFS_INBOX_FILE = DATA_DIR / "sfs_inbox.json"
_SFS_INBOX_CACHE: Dict[str, Any] = {}
#: LE CACHE DOIT COUVRIR L'INTERVALLE DES DEMANDEURS, sinon il ne sert a rien.
#: Le navigateur redemande l'inbox toutes les 180 s et le cache durait 120 s :
#: il etait TOUJOURS expire a l'arrivee du poll, donc chaque onglet ouvert
#: payait 16 requetes reelles toutes les trois minutes -- environ 5 par minute,
#: en permanence, sur un quota de 60. Le collecteur de fond (force=True, toutes
#: les 300 s) est le seul qui doive vraiment aller chercher ; les navigateurs
#: lisent ce qu'il a rapporte.
_SFS_INBOX_TTL = 300


def api_sfs_inbox(force: bool = False) -> dict:
    """Messages ENTRANTS des fans (propositions SFS potentielles), via l'API.

    Source : GET /creators/{id}/conversations/unread pour chaque créatrice
    active (1 appel chacune — MyM ET OnlyFans, l'API couvre les deux). L'API ne
    liste QUE les non-lues : chaque passage FUSIONNE dans data/sfs_inbox.json
    (jamais d'écrasement) pour qu'un message déjà lu par un chatteur ne
    disparaisse pas de l'historique. Cache mémoire 2 min.
    Retourne {ok, items:[{key, creator, platform, fan_id, fan_name, content,
    at, seen_at}]} trié du plus récent au plus ancien.
    """
    import time as _t
    hit = _SFS_INBOX_CACHE.get("v")
    if hit and not force and (_t.time() - _SFS_INBOX_CACHE.get("t", 0)) < _SFS_INBOX_TTL:
        return hit
    if not api_configured():
        return {"ok": False, "error": "Token API MyPuls absent"}
    try:
        store = json.loads(SFS_INBOX_FILE.read_text(encoding="utf-8"))
        if not isinstance(store, dict):
            store = {}
    except Exception:
        store = {}
    items: Dict[str, Any] = store.get("items") or {}
    errors = []
    nouveaux = 0
    for c in api_creators_cached():
        if not c.get("active"):
            continue
        r = api_get(f"creators/{c['id']}/conversations/unread")
        if not r.get("ok"):
            errors.append(f"{c.get('pseudo') or c['id']}: {str(r.get('error'))[:60]}")
            continue
        data = ((r.get("data") or {}).get("data")) or []
        for conv in data:
            if not isinstance(conv, dict):
                continue
            lm = conv.get("last_message") or {}
            if (lm.get("from") or "") != "fan":
                continue                      # on ne garde que l'ENTRANT
            key = f"{c['id']}|{conv.get('chat_ref') or conv.get('fan_id')}|{lm.get('at') or ''}"
            if key in items:
                continue
            items[key] = {
                "key": key,
                "creator": (c.get("pseudo") or "").strip() or f"#{c['id']}",
                "creator_id": c.get("id"),
                "platform": c.get("platform") or "",
                "fan_id": conv.get("fan_id"),
                "fan_name": (conv.get("fan_name") or "").strip(),
                "content": str(lm.get("content") or "")[:600],
                "at": lm.get("at") or "",
                "unread_count": conv.get("unread_count") or 0,
                "seen_at": int(_t.time()),
            }
            nouveaux += 1
    if nouveaux:
        try:
            # borne : garder les 3000 plus récents (par date de découverte)
            if len(items) > 3000:
                keep = sorted(items.values(), key=lambda x: x.get("seen_at", 0),
                              reverse=True)[:3000]
                items = {x["key"]: x for x in keep}
            SFS_INBOX_FILE.parent.mkdir(parents=True, exist_ok=True)
            safe_json.write_text(SFS_INBOX_FILE, json.dumps({"items": items}, ensure_ascii=False))
        except Exception as e:
            errors.append(f"sauvegarde: {e}")
    lst = sorted(items.values(), key=lambda x: str(x.get("at") or ""), reverse=True)
    out = {"ok": True, "items": lst[:400], "nouveaux": nouveaux, "errors": errors}
    _SFS_INBOX_CACHE["v"] = out
    _SFS_INBOX_CACHE["t"] = _t.time()
    return out


def refresh_pushs(creator_id) -> Dict[str, Any]:
    """Déclenche le bouton orange « MAJ » de la page Pushs d'une créatrice.

    Endpoint découvert par la sonde : /creator/{id}/refresh-push (attribut rel
    du bouton #action-btn). Demande à MYPULS de resynchroniser SES données —
    aucun appel vers OnlyFans/MyM de notre côté. POST d'abord, repli GET.
    """
    if not is_configured():
        return {"ok": False, "error": "Cookies MyPuls non configurés"}
    s = _make_session()
    if s is None:
        return {"ok": False, "error": "Session MyPuls indisponible"}
    url = f"{BASE_URL}/creator/{int(creator_id)}/refresh-push"
    try:
        r = s.post(url, timeout=TIMEOUT,
                   headers={"X-Requested-With": "XMLHttpRequest"})
        if r.status_code in (404, 405):
            r = s.get(url, timeout=TIMEOUT,
                      headers={"X-Requested-With": "XMLHttpRequest"})
        _save_rotated_cookies(s)
        # un refresh déjà en cours / cooldown peut répondre autre chose que 200 :
        # on remonte le statut, l'appelant loggue sans s'arrêter
        return {"ok": r.status_code in (200, 202), "status": r.status_code,
                "body": (r.text or "")[:160]}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def refresh_all_pushs(pause_s: float = 4.0) -> Dict[str, Any]:
    """Clique « MAJ » pour TOUTES les créatrices, avec une pause entre chaque
    (on reste poli avec MyPuls). Retourne le détail par créatrice."""
    import time as _t
    cr = list_creators()
    creators = cr.get("creators") or {}
    if not creators:
        return {"ok": False, "error": cr.get("error") or "Aucune créatrice"}
    detail, ok_n = {}, 0
    for name, cid in creators.items():
        r = refresh_pushs(cid)
        detail[name] = r.get("status") or r.get("error")
        if r.get("ok"):
            ok_n += 1
        _t.sleep(max(1.0, pause_s))
    print(f"[refresh-pushs] {ok_n}/{len(creators)} créatrices rafraîchies", flush=True)
    return {"ok": ok_n > 0, "reussites": ok_n, "total": len(creators), "detail": detail}


_PUSH_REFRESH_DAILY = {"on": False}


def start_pushs_refresh_daily(hour: int = 0, minute: int = 5) -> bool:
    """Chaque nuit à 00h05 (heure serveur) : clique « MAJ » pour chaque
    créatrice, attend 2 min que MyPuls resynchronise, puis recollecte les SFS
    reçus. Plus jamais de pushs figés depuis une semaine."""
    if _PUSH_REFRESH_DAILY["on"]:
        return False
    import threading
    import time as _t
    import datetime as _dt

    def _loop():
        while True:
            now = _dt.datetime.now()
            nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if nxt <= now:
                nxt += _dt.timedelta(days=1)
            _t.sleep(max(60, (nxt - now).total_seconds()))
            try:
                if is_configured():
                    refresh_all_pushs()
                    _t.sleep(120)              # laisser MyPuls resynchroniser
                    if api_configured():
                        api_sfs_inbox(force=True)
                    # compteurs d'abonnés du Setup SFS : mis à jour chaque nuit
                    # (le tri de la sidebar par audience reste juste tout seul)
                    try:
                        import sfs_setup
                        n = sfs_setup.autofill_mypuls_if_stale(force=True)
                        print(f"[refresh-pushs] compteurs abonnés : {n} identité(s) à jour",
                              flush=True)
                    except Exception as e:
                        print(f"[refresh-pushs] autofill subs: {e}", flush=True)
            except Exception as e:
                print(f"[refresh-pushs] nightly: {type(e).__name__}: {e}", flush=True)

    threading.Thread(target=_loop, daemon=True, name="pushs-refresh-daily").start()
    _PUSH_REFRESH_DAILY["on"] = True
    print(f"[refresh-pushs] job nocturne armé ({hour:02d}h{minute:02d})", flush=True)
    return True


_SFS_POLLER = {"on": False}


def start_sfs_inbox_poller(interval: int = 300) -> bool:
    """Collecte AUTOMATIQUE des SFS reçus, en tâche de fond (thread démon).

    L'API ne liste que les conversations NON LUES : plus on passe souvent,
    moins on rate de messages lus rapidement par un chatteur. Toutes les
    `interval` secondes (min 60) : 1 appel API par créatrice active, fusion
    dans data/sfs_inbox.json. Si le token API n'est pas (encore) configuré,
    le cycle est simplement sauté — le poser plus tard suffit, sans redémarrage.
    """
    if _SFS_POLLER["on"]:
        return False
    import threading
    import time as _t

    def _loop():
        while True:
            try:
                if api_configured():
                    r = api_sfs_inbox(force=True)
                    n = r.get("nouveaux") or 0
                    if n:
                        print(f"[sfs-inbox] {n} nouveau(x) message(s) entrant(s) archivé(s)",
                              flush=True)
                    for e in (r.get("errors") or [])[:3]:
                        print(f"[sfs-inbox] {e}", flush=True)
            except Exception as e:
                print(f"[sfs-inbox] poller: {type(e).__name__}: {e}", flush=True)
            _t.sleep(max(60, interval))

    threading.Thread(target=_loop, daemon=True, name="sfs-inbox-poller").start()
    _SFS_POLLER["on"] = True
    print(f"[sfs-inbox] collecte auto démarrée (toutes les {max(60, interval)}s)", flush=True)
    return True


def save_cookies(phpsessid: str, rememberme: str = ""):
    cfg = load_config()
    cfg["PHPSESSID"] = (phpsessid or "").strip()
    if rememberme:
        cfg["REMEMBERME"] = rememberme.strip()
    # des cookies neufs : le refus note par auto_refresh visait les anciens
    cfg.pop("cookies_refuses", None)
    save_config(cfg, voulu=True)


def get_cookies() -> Dict[str, str]:
    cfg = load_config()
    out: Dict[str, str] = {}
    if cfg.get("PHPSESSID"):
        out["PHPSESSID"] = cfg["PHPSESSID"]
    if cfg.get("REMEMBERME"):
        out["REMEMBERME"] = cfg["REMEMBERME"]
    return out


def is_configured() -> bool:
    c = get_cookies()
    return bool(c.get("PHPSESSID")) or bool(c.get("REMEMBERME"))


# ============ Mapping identité VA -> nom modèle MyPuls ============

def get_model_for_identity(identity: str) -> str:
    return load_config().get("model_map", {}).get(identity.lower().strip(), "")


def set_model_for_identity(identity: str, model_name: str):
    cfg = load_config()
    mapping = cfg.get("model_map", {})
    ident = identity.lower().strip()
    clean = model_name.strip()
    if clean:
        mapping[ident] = clean
    else:
        mapping.pop(ident, None)
    cfg["model_map"] = mapping
    save_config(cfg)


def list_model_map() -> Dict[str, str]:
    return load_config().get("model_map", {})


# ============ HTTP session ============

def _make_session() -> Optional[requests.Session]:
    cookies = get_cookies()
    if not cookies:
        return None
    s = requests.Session()
    # Set cookies with the domain so they get sent + Set-Cookie peut les remplacer
    for name, value in cookies.items():
        s.cookies.set(name, value, domain="mypuls.app", path="/")
    _poser_appareil(s)
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    })
    return s


def _garder_cookie_neuf(cfg: dict) -> bool:
    """Remet dans `cfg` les cookies du fichier s'ils sont PLUS NEUFS que ceux
    qu'on s'apprete a y ecrire (meme compte). True si c'etait le cas.

    Le cookie envoye par l'extension le 21/12/2026 a ete remplace dans la
    matinee par celui du 18/11, mort. Une session ouverte avant l'envoi, puis
    reenregistree apres, fait exactement cela ; laquelle, les journaux ne le
    disent pas. D'ou la ligne ecrite ici, avec les fonctions qui appelaient.
    Un cookie deja refuse par MyPuls ne se defend pas."""
    try:
        la = load_config()
        neuf, vieux = _morceaux_rememberme(la.get("REMEMBERME", "")), _morceaux_rememberme(cfg.get("REMEMBERME", ""))
        if not neuf or not vieux or la.get("cookies_refuses") or neuf[0] != vieux[0] or neuf[1] <= vieux[1]:
            return False
        for nom in ("PHPSESSID", "REMEMBERME"):
            if la.get(nom):
                cfg[nom] = la[nom]
        # la marque « refuse » visait le vieux cookie
        cfg.pop("cookies_refuses", None)
        import time as _t
        import traceback
        jour = lambda t: _t.strftime("%d/%m %H:%M", _t.localtime(t))          # noqa: E731
        qui = " < ".join(f.name for f in reversed(traceback.extract_stack(limit=7)[:-1]))
        print(f"[cookies] MyPuls : garde le cookie valable jusqu'au {jour(neuf[1])}, un plus ancien "
              f"({jour(vieux[1])}) allait le remplacer (par {qui})", flush=True)
        return True
    except Exception as e:                                        # noqa: BLE001
        print(f"[cookies] MyPuls : comparaison impossible ({type(e).__name__})", flush=True)
        return False


def _save_rotated_cookies(session: requests.Session, voulu: bool = False) -> bool:
    """Après une requête, vérifie si MyPuls a rotaté nos cookies (Set-Cookie)
    et persiste les nouvelles valeurs. Retourne True si changement.

    REMEMBERME est rotaté à chaque request réussie (~+1 jour de validité).
    PHPSESSID peut aussi changer si l'ancien expire.
    """
    cfg = load_config()
    changed = False
    appareil = False
    for c in session.cookies:
        if c.domain not in ("mypuls.app", ".mypuls.app", ""):
            continue
        if c.name in ("PHPSESSID", "REMEMBERME"):
            old = cfg.get(c.name, "")
            if c.value and c.value != old:
                cfg[c.name] = c.value
                changed = True
        elif c.name == COOKIE_APPAREIL and c.value and c.value != cfg.get(COOKIE_APPAREIL, ""):
            cfg[COOKIE_APPAREIL] = c.value
            appareil = True
    if changed and not voulu and _garder_cookie_neuf(cfg):
        changed = False
    if changed:
        import time as _t
        cfg["last_refreshed"] = int(_t.time())
    if voulu and (changed or appareil):
        save_config(cfg, voulu=True)
    elif changed or appareil:
        save_config(cfg)
    return changed


#: Le cookie par lequel MyPuls reconnait un APPAREIL. Sa page « Confirmez
#: votre connexion » le pose ; une fois le code saisi avec « Se souvenir de cet
#: appareil pendant un an », c'est lui qui evite de redemander le code a chaque
#: session neuve. Le site le garde donc a cote de PHPSESSID et REMEMBERME, et
#: le renvoie a chaque requete. Ni « Reset cookies » ni un cookie remis par
#: l'extension ne l'effacent : il designe le site, pas une connexion.
COOKIE_APPAREIL = "mp_dev"


def _poser_appareil(session: requests.Session) -> None:
    """Ajoute a une session le cookie d'appareil garde par le site, s'il y en a un."""
    try:
        valeur = load_config().get(COOKIE_APPAREIL)
        if valeur:
            session.cookies.set(COOKIE_APPAREIL, str(valeur), domain="mypuls.app", path="/")
    except Exception:
        pass


# ---- Le cookie REMEMBERME : son compte, son echeance, sa remise -------------
#
# 18/11/2026. Forme relevee sur le cookie du site, sans lire sa valeur : quatre
# morceaux separes par « : » (ecrits %3A) -- « App.Entity.User », le compte en
# base64, l'echeance (epoch, 7 jours apres chaque renouvellement), la
# signature. Une signature et pas un jeton garde chez MyPuls : on en DEDUIT
# (ce n'est pas verifie) que le cookie du navigateur et celui du site vivent
# chacun leur vie, et que seul un changement de mot de passe les tue.
_ENTETES_NAVIGATEUR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


def _morceaux_rememberme(valeur: str) -> Optional[Tuple[str, int]]:
    """(compte, echeance) d'un REMEMBERME, None s'il est illisible.

    Le compte sort tel qu'il est ecrit dans le cookie : il ne sert qu'a etre
    COMPARE (compte_rememberme en rend une empreinte), jamais affiche."""
    from urllib.parse import unquote
    morceaux = unquote(str(valeur or "").strip()).split(":")
    # Symfony 5 : classe, compte, echeance, signature. Symfony 6 : sans la
    # classe. L'echeance est le premier morceau fait de 9 a 11 chiffres.
    for i in (2, 1):
        if len(morceaux) > i + 1 and morceaux[i].isdigit() and 9 <= len(morceaux[i]) <= 11:
            return ":".join(morceaux[:i]), int(morceaux[i])
    return None


def compte_rememberme(valeur: str) -> str:
    """Empreinte du COMPTE d'un REMEMBERME, "" s'il est illisible.

    Une empreinte et pas le compte : assez pour dire « meme compte » ou
    « autre compte », sans que l'adresse du compte sorte du cookie."""
    import hashlib
    m = _morceaux_rememberme(valeur)
    return hashlib.sha256(m[0].encode("utf-8")).hexdigest()[:16] if m else ""


def echeance_rememberme(valeur: Optional[str] = None) -> Optional[int]:
    """L'echeance (epoch) du REMEMBERME donne, ou de celui du site."""
    m = _morceaux_rememberme(load_config().get("REMEMBERME", "") if valeur is None else valeur)
    return m[1] if m else None


def _essai_profil(cookies: Dict[str, str], timeout: int = TIMEOUT) -> Dict[str, Any]:
    """Charge /profil avec CES cookies, sans rien enregistrer.

    Rend {"ok": True, "session": s} ou {"ok": False, "error", "refuse"}.
    « refuse » : MyPuls a rendu sa page de connexion, donc ces cookies ne
    valent plus rien. Une panne (reseau, 500) n'est PAS un refus : la
    confondre ferait dire « cookie mort » au site un jour de maintenance."""
    s = requests.Session()
    for nom, v in cookies.items():
        s.cookies.set(nom, v, domain="mypuls.app", path="/")
    # la session ouverte ici doit etre celle de l'appareil deja confirme :
    # sans lui, chaque renouvellement (deux fois par jour) redemanderait le code
    _poser_appareil(s)
    s.headers.update(_ENTETES_NAVIGATEUR)
    try:
        r = s.get(f"{BASE_URL}/profil", timeout=timeout, allow_redirects=True)
    except Exception as e:
        return {"ok": False, "refuse": False, "error": f"Erreur réseau : {e}"}
    if r.status_code == 200 and not _detect_login_redirect(r.text):
        return {"ok": True, "session": s}
    # 401 : MyPuls dit lui-meme « pas connecte ». Un 403 ou un 5xx peut venir
    # d'un pare-feu ou d'une maintenance : pas un refus.
    if r.status_code in (200, 401):
        return {"ok": False, "refuse": True, "error": "Cookies expirés ou révoqués"}
    return {"ok": False, "refuse": False, "error": f"MyPuls a répondu HTTP {r.status_code}"}


def _noter_refus_cookies():
    """MyPuls vient de refuser le cookie du site. On garde la date du PREMIER
    refus : c'est elle que Reglages et l'extension montrent."""
    import time as _t
    cfg = load_config()
    if not cfg.get("cookies_refuses"):
        cfg["cookies_refuses"] = int(_t.time())
        save_config(cfg)


def _lever_refus_cookies():
    cfg = load_config()
    if cfg.pop("cookies_refuses", None):
        save_config(cfg)


def cookies_etat() -> Dict[str, Any]:
    """L'etat des cookies du site, SANS aucune valeur : pour Reglages et pour
    l'extension Chrome (extension_cookies/)."""
    cfg = load_config()
    rem = cfg.get("REMEMBERME", "")
    return {
        "present": bool(cfg.get("PHPSESSID") or rem),
        "rememberme": bool(rem),
        "expire": echeance_rememberme(rem) if rem else None,
        "renouvele": cfg.get("last_refreshed") or None,
        "refuse_depuis": cfg.get("cookies_refuses") or None,
        # MyPuls demande son code par e-mail (voir VERIFICATION_MYPULS)
        "code_depuis": cfg.get("verification_demandee") or None,
        # ... et a refuse d'en envoyer un de plus (« trop de codes aujourd'hui »)
        "code_plafond": cfg.get("code_plafond") or None,
    }


def remettre_rememberme(rememberme: str, forcer: bool = False) -> Dict[str, Any]:
    """Remet les cookies du site a partir du REMEMBERME du navigateur, envoye
    par l'extension Chrome. Il est ESSAYE avant d'etre enregistre.

    Le REMEMBERME seul suffit : envoye sans PHPSESSID, MyPuls ouvre une
    session NEUVE et rend un REMEMBERME prolonge (le mecanisme d'auto_refresh,
    qui tourne deux fois par jour). Le site a ainsi sa propre session : se
    deconnecter de MyPuls dans le navigateur ne la coupe pas.

    Refuse sans rien toucher : un cookie illisible ou echu, un cookie que
    MyPuls n'accepte pas, et le cookie d'un AUTRE compte que celui du site --
    sinon un compte de chatteur ouvert dans ce Chrome remplacerait celui de
    l'agence, et les ventes, les pushs et les photos viendraient du mauvais
    compte sans un message. `forcer` leve ce dernier refus."""
    import time as _t
    rememberme = str(rememberme or "").strip()
    m = _morceaux_rememberme(rememberme)
    if not m:
        return {"ok": False, "error": "cookie REMEMBERME illisible"}
    if m[1] < _t.time():
        return {"ok": False, "error": "ce cookie MyPuls est déjà échu"}
    compte = compte_rememberme(rememberme)
    ancien = compte_rememberme(load_config().get("REMEMBERME", ""))
    if ancien and ancien != compte and not forcer:
        return {"ok": False, "autre_compte": True,
                "error": "ce Chrome est connecté à un AUTRE compte MyPuls que celui du site"}
    _cfg = load_config()
    if (ancien == compte and _cfg.get("verification_demandee") and not _cfg.get("cookies_refuses")
            and (echeance_rememberme(_cfg.get("REMEMBERME", "")) or 0) > _t.time()):
        # Meme compte, cookie du site encore bon, et MyPuls attend son code :
        # essayer ce cookie ouvrirait une session neuve pour rien (voir
        # auto_refresh). Le site garde celle ou le code doit etre saisi.
        return {"ok": True, "inchange": True, "expire": echeance_rememberme(_cfg.get("REMEMBERME", "")),
                "compte_change": False}
    # 15 s : l'extension qui attend la reponse est coupee par Chrome a 30 s
    res = _essai_profil({"REMEMBERME": rememberme}, timeout=15)
    if not res["ok"]:
        if res.get("refuse"):
            return {"ok": False, "error": "MyPuls refuse ce cookie"}
        return {"ok": False, "panne": True, "error": res["error"]}
    jar = [c for c in res["session"].cookies
           if c.value and c.domain in ("mypuls.app", ".mypuls.app", "")]
    # MyPuls rend un REMEMBERME prolonge : on garde celui-la, pas celui du
    # navigateur, qui continue de servir au navigateur.
    rem_neuf = next((c.value for c in jar if c.name == "REMEMBERME" and c.value != rememberme), "")
    session_neuve = next((c.value for c in jar if c.name == "PHPSESSID"), "")
    cfg = load_config()
    cfg["REMEMBERME"] = rem_neuf or rememberme
    if session_neuve:
        cfg["PHPSESSID"] = session_neuve
    else:
        # L'ancienne session est celle de l'ANCIEN cookie, peut-etre d'un
        # autre compte : envoyee avec le REMEMBERME neuf, c'est elle que MyPuls
        # suivrait. Sans elle, la prochaine requete en ouvre une.
        cfg.pop("PHPSESSID", None)
    appareil = next((c.value for c in jar if c.name == COOKIE_APPAREIL), "")
    if appareil:
        cfg[COOKIE_APPAREIL] = appareil
    cfg["last_refreshed"] = int(_t.time())
    cfg.pop("cookies_refuses", None)
    save_config(cfg, voulu=True)
    return {"ok": True, "expire": echeance_rememberme(cfg["REMEMBERME"]),
            "compte_change": bool(ancien and ancien != compte)}


def auto_refresh() -> Dict[str, Any]:
    """Ping silencieux de MyPuls pour rafraîchir le REMEMBERME.

    Appelé périodiquement (cron) pour maintenir la session en vie sans que
    l'user ait à se reconnecter manuellement.

    Astuce : on envoie SEULEMENT le REMEMBERME (pas le PHPSESSID). Comme
    ça MyPuls considère qu'il n'y a pas de session active et invoque le
    "remember me" guard de Symfony, qui crée une nouvelle session ET émet
    un nouveau REMEMBERME avec expiry prolongé. Si on envoyait les 2
    cookies ensemble, Symfony utilise juste la session existante sans
    toucher au REMEMBERME.

    Tant que ce cron tourne (toutes les 12h), le cookie ne meurt jamais
    — sauf si l'user change son mot de passe MyPuls.
    """
    cfg = load_config()
    rememberme = cfg.get("REMEMBERME", "")
    if not rememberme:
        return {"ok": False, "error": "REMEMBERME non configuré — refresh impossible"}
    if cfg.get("verification_demandee"):
        # Cet appel ouvre une session NEUVE chez MyPuls, et il part a chaque
        # redemarrage du bot. Tant que le code de confirmation n'est pas saisi,
        # une session neuve est une « Confirmez votre connexion » de plus : le
        # 18/11/2026 le site en a ouvert quinze dans la journee, et MyPuls a
        # fini par repondre « Vous avez demandé trop de codes aujourd'hui ».
        # PAS VERIFIE que ces sessions-la usent le quota de codes (il faudrait
        # la liste des e-mails recus) : c'est une precaution. On garde donc la
        # session en cours, celle ou le code sera saisi. Le REMEMBERME vaut
        # 7 jours ; le renouvellement reprend des que le code est passe.
        return {"ok": True, "rotated": False, "attente_code": True}
    res = _essai_profil({"REMEMBERME": rememberme})
    if load_config().get("REMEMBERME", "") != rememberme:
        # remis pendant l'appel (extension Chrome, formulaire) : ce resultat
        # parle de l'ANCIEN cookie, il ne doit ni ecraser ni marquer le neuf
        return {"ok": True, "rotated": False}
    if not res["ok"]:
        if res.get("refuse"):
            _noter_refus_cookies()
        return {"ok": False, "error": res["error"]}
    # /profil s'ouvre sans le code, pas le reste. Releve le 22/12/2026 : une
    # session neuve s'est fait redemander le code (step_up_required) malgre
    # l'appareil retenu, alors que celle ou il avait ete saisi passait encore.
    # La remplacer ici, a chaque redemarrage, perdait le code du proprietaire.
    # On garde donc la session confirmee, et on ne prolonge que le REMEMBERME.
    if (cfg.get("PHPSESSID") and verification_etat(res["session"])["etat"] == "demandee"
            and verification_etat()["etat"] == "passee"):
        for c in list(res["session"].cookies):
            if c.name in ("PHPSESSID", COOKIE_APPAREIL):
                res["session"].cookies.clear(c.domain, c.path, c.name)
        print("[cookies] MyPuls : session confirmee gardee, la neuve demandait le code", flush=True)
    rotated = _save_rotated_cookies(res["session"])
    _lever_refus_cookies()
    return {"ok": True, "rotated": rotated}


def last_refresh_age_hours() -> Optional[float]:
    """Heures depuis le dernier refresh. None si jamais."""
    ts = load_config().get("last_refreshed")
    if not ts:
        return None
    import time as _t
    return (_t.time() - ts) / 3600.0


def _detect_login_redirect(html: str) -> bool:
    """Détecte si on est redirigé vers la page login (cookie expiré)."""
    if "<title>Connexion" in html:
        return True
    if 'name="login"' in html or "Mot de passe oublié" in html:
        return True
    return False


# ============ Parsing ============

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean_cell(html: str) -> str:
    txt = _HTML_TAG_RE.sub(" ", html)
    txt = unescape(txt)
    txt = _WS_RE.sub(" ", txt).strip()
    return txt


def _norm_currency(c: str) -> str:
    """'€'/'eur' -> EUR, '$'/'usd' -> USD. Défaut EUR (MyM)."""
    c = (c or "").strip().upper()
    if "USD" in c or "$" in c:
        return "USD"
    if "EUR" in c or "€" in c:
        return "EUR"
    return "EUR"


# Familles de revenus du dashboard. Sert de vocabulaire commun a tous ceux
# qui classent une vente : cartes de la page Revenus, registre, feuille de paie.
CATEGORIES_TRANSACTION = ("Messages", "Tips", "Subscriptions", "Posts",
                          "Streams", "Referrals")


def _sans_accent(t: str) -> str:
    """« Média privé » -> « media prive ». Le libelle MyPuls arrive accentue ou
    non selon la page scrapee ; comparer sur la forme nue evite d'avoir a
    prevoir les deux orthographes a chaque test."""
    import unicodedata
    plat = unicodedata.normalize("NFD", (t or "").strip().lower())
    return "".join(c for c in plat if unicodedata.category(c) != "Mn")


def categorie_transaction(libelle: str) -> str:
    """Type de vente MyPuls -> famille de revenus. Chaine EXCLUSIVE : une vente
    ne compte que dans une seule famille.

    UN SEUL endroit decide de ce classement. Quand la regle etait recopiee dans
    la feuille de paie, la copie cherchait « ppv » alors que MyPuls ecrit
    « Media prive » : la colonne PPV affichait zero et ne recoupait jamais le CA.

    Retourne "" si aucune famille ne reconnait le libelle — l'appelant doit
    compter ces montants a part, jamais les laisser tomber en silence.
    """
    ty = _sans_accent(libelle)
    if not ty:
        return ""
    if "media prive" in ty or "ppv" in ty or "message" in ty:
        return "Messages"
    if "pourboire" in ty or "tip" in ty:
        return "Tips"
    if "abonnement" in ty or "subscription" in ty:
        return "Subscriptions"
    # MyPuls est en francais : « Publication » ne contient pas « post »
    if "post" in ty or "publication" in ty:
        return "Posts"
    if "stream" in ty:
        return "Streams"
    if "referral" in ty or "parrain" in ty:
        return "Referrals"
    return ""


_MAP_API = {  # libellés API -> cartes du dashboard, correspondance EXACTE
    "message": "Messages", "post": "Posts", "tip": "Tips",
    "subscription": "Subscriptions", "sub": "Subscriptions",
    "stream": "Streams", "referral": "Referrals",
}

def famille_api(libelle) -> str:
    """La carte où ranger un libellé, du plus sûr au plus tolérant.

    _MAP seul comparait en ÉGALITÉ STRICTE. Le moindre écart chez MyPuls
    — un pluriel, un préfixe, un renouvellement d'abonnement — tombait
    donc dans « hors type », et comme cette catégorie n'était affichée
    nulle part, l'argent disparaissait de l'écran : six cartes qui
    totalisaient 5 411 $ sous un total de 12 469 $, dont « Abonnements »
    à zéro pour une agence dont c'est le premier revenu.

    Trois passes : l'égalité stricte, puis categorie_transaction() (qui
    teste des sous-chaînes et connaît le français), puis les formes que
    ni l'une ni l'autre n'attrape. Ce qui échappe encore aux trois
    atterrit dans « hors type » AVEC son libellé — et la carte « Non
    classé » du dashboard l'affiche désormais, au lieu de l'engloutir.
    """
    k = _sans_accent(str(libelle or "")).strip().lower()
    if not k:
        return ""
    if k in _MAP_API:
        return _MAP_API[k]
    f2 = categorie_transaction(libelle)
    if f2:
        return f2
    # Les abonnements sont l'essentiel du revenu OF et changent souvent de
    # nom : renouvellement, reconduction, pluriel.
    if "sub" in k or "rebill" in k or "renew" in k or "recurring" in k:
        return "Subscriptions"
    if "unlock" in k or "ppv" in k:
        return "Messages"
    if "tip" in k or "donat" in k:
        return "Tips"
    return ""


def ca_par_categorie_usd(transactions, eur_usd: float) -> tuple:
    """Log de ventes -> (montant par famille en USD, ce qui n'entre nulle part).

    Le second element n'est pas decoratif : un libelle nouveau chez MyPuls
    (c'est ainsi que « Media prive » etait passe a la trappe) doit se VOIR,
    pas disparaitre du total. Il porte le montant, le nombre de ventes et
    quelques libelles en clair pour pouvoir corriger la regle.
    """
    par = {k: 0.0 for k in CATEGORIES_TRANSACTION}
    montant_hors, nb_hors, libelles = 0.0, 0, []
    for t in (transactions or []):
        try:
            montant = float(t.get("amount") or 0)
        except (TypeError, ValueError):
            montant = 0.0
        usd = montant * (1.0 if _norm_currency(t.get("currency")) == "USD" else eur_usd)
        famille = categorie_transaction(t.get("type"))
        if famille:
            par[famille] += usd
            continue
        montant_hors += usd
        nb_hors += 1
        lib = (t.get("type") or "").strip() or "(type vide)"
        if lib not in libelles and len(libelles) < 12:
            libelles.append(lib)
    return ({k: round(v, 2) for k, v in par.items()},
            {"montant": round(montant_hors, 2), "ventes": nb_hors,
             "libelles": libelles})


def ca_usd_chatteur(c: dict, eur_usd: float) -> float:
    """CA d'un chatteur ramene en dollars, une seule devise.

    La table de performance de MyPuls empile les euros MyM et les dollars
    OnlyFans dans la meme colonne « CA Total » : tout convertir comme des euros
    gonfle la part OnlyFans d'environ 6,5 %. La ventilation par devise vient du
    log de transactions (`ca_eur` / `ca_usd`, poses par fetch_team_stats).

    Elle n'est retenue que si elle recoupe le CA affiche a 5 % pres : les deux
    tables de MyPuls ne concordent pas toujours, et un split qui ne colle pas
    au total serait pire que la conversion approchee.
    """
    total = float(c.get("ca_total") or 0)
    eur, usd = c.get("ca_eur"), c.get("ca_usd")
    if eur is not None and usd is not None and (eur + usd) > 0:
        if abs((eur + usd) - total) <= max(1.0, 0.05 * total):
            return round(eur * eur_usd + usd, 2)
    # Pas de ventilation exploitable : on retombe sur l'hypothese MyM (EUR).
    return round(total * eur_usd, 2)


# ---------------------------------------------------------------------------
# LA BASE DE LA PAIE DES CHATTEURS.
#
# Jusqu'au 31/10/2026 : MYM net (en euros, converti) + OnlyFans BRUT. MyPuls
# rend le MYM deja net et l'OnlyFans brut, et la paie prenait les dollars
# « tels quels ».
#
# DECISION DU PROPRIETAIRE, 18/11/2026 (« oui, chatteurs en net », apres avoir
# vu l'avant / apres de la quinzaine du 01 au 15/11 : 2 508,03 $ -> 2 349,78 $
# a verser) : la paie se calcule sur le NET, comme celle des managers. Les
# frais OnlyFans (20 %) sont donc retires de la part en dollars.
#
# A PARTIR DES VENTES DU 01/11/2026 SEULEMENT. Les quinzaines d'avant ont ete
# reglees sur le brut (cochees « paye » jusqu'au 15/10) : les recalculer
# ferait afficher, a cote d'une case « paye », un montant qui n'a jamais ete
# verse. La regle se decide donc VENTE PAR VENTE, sur son jour (heure de
# Paris) : une periode a cheval sur les deux (« 30 j », « Tout ») reste juste.
#
# UN SEUL ENDROIT decide : part_usd_payee. La page (serveur), le navigateur
# (qui recoit ces deux constantes) et le registre des ventes le lisent tous.
# ---------------------------------------------------------------------------
PAIE_NET_DEPUIS = "2026-11-01"
#: Les frais OnlyFans retires de la paie. Meme valeur que
#: revenus_chatteurs.FRAIS_OF (un test verifie qu'elles ne divergent pas).
FRAIS_OF_PAIE = 0.20


def part_usd_payee(montant, quand) -> float:
    """Ce qu'une vente OnlyFans (en dollars, BRUTE chez MyPuls) pese dans la
    paie d'un chatteur : le net depuis PAIE_NET_DEPUIS, le brut avant.

    `quand` : la date de la vente telle que MyPuls la rend, ou deja un jour
    « AAAA-MM-JJ ». Une date illisible est traitee comme une vente
    d'aujourd'hui (le net) : c'est la regle en vigueur, et le cas est rare.
    """
    try:
        m = float(montant or 0)
    except (TypeError, ValueError):
        return 0.0
    from revenus_dates import transaction_day
    jour = str(quand or "")[:10] if len(str(quand or "")) == 10 and str(quand)[4:5] == "-" else transaction_day(quand)
    if jour and jour < PAIE_NET_DEPUIS:
        return m
    return m * (1 - FRAIS_OF_PAIE)


def base_paie_usd(c: dict, eur_usd: float) -> float:
    """La base de la paie d'un chatteur, en dollars : sa part MYM convertie,
    plus sa part OnlyFans telle que part_usd_payee la compte (`ca_usd_paie`,
    posee par _assembler_stats).

    Memes garde-fous que ca_usd_chatteur : la ventilation par devise n'est
    retenue que si elle recoupe le CA affiche a 5 % pres ; sinon on retombe sur
    l'hypothese MyM (tout en euros), plutot que de sous-payer en silence.
    """
    total = float(c.get("ca_total") or 0)
    eur, usd = c.get("ca_eur"), c.get("ca_usd")
    if eur is not None and usd is not None and (eur + usd) > 0:
        if abs((eur + usd) - total) <= max(1.0, 0.05 * total):
            payee = c.get("ca_usd_paie")
            return eur * eur_usd + (usd if payee is None else payee)
    return total * eur_usd


def ca_chatteur_net_brut(c: dict, eur_usd: float, of_fee: float = 0.20,
                         mym_fee: float = 0.26) -> Tuple[float, float]:
    """(net, brut) en dollars d'un chatteur, pour un classement qui compare.

    ca_usd_chatteur additionne le MyM tel que MyPuls le rend (déjà NET) et le
    BRUT OnlyFans : au classement, un chatteur OF passait 25 % devant un
    chatteur MyM à vente égale (25/10/2026 : 85,00 $ affichés pour 68,00 $
    nets). Ici chaque devise est ramenée à la même base. La paie, elle, garde
    ca_usd_chatteur : sa base est une décision du propriétaire.
    """
    total = float(c.get("ca_total") or 0)
    eur, usd = c.get("ca_eur"), c.get("ca_usd")
    if eur is not None and usd is not None and (eur + usd) > 0:
        if abs((eur + usd) - total) <= max(1.0, 0.05 * total):
            net = eur * eur_usd + usd * (1 - of_fee)
            return round(net, 2), round(eur * eur_usd / (1 - mym_fee) + usd, 2)
    # même repli que ca_usd_chatteur : l'hypothèse MyM
    return round(total * eur_usd, 2), round(total * eur_usd / (1 - mym_fee), 2)


def _ca_by_currency(transactions) -> dict:
    """Somme des montants par devise (EUR = MyM, USD = OnlyFans)."""
    out: Dict[str, float] = {}
    for t in (transactions or []):
        cur = _norm_currency(t.get("currency"))
        try:
            out[cur] = round(out.get(cur, 0.0) + float(t.get("amount") or 0), 2)
        except Exception:
            pass
    return out


def _parse_amount(s: str) -> float:
    """Parse '18,32', '18,32 EUR', '1.234,56', '1,234.56', '18.32 USD' -> float.

    Ce qui ne se lit pas vaut 0.0 — et un 0.0 sur une colonne de montant ne
    se voit pas : la vente est simplement absente du total. Mesure sur
    l'ancienne version, qui remplacait toutes les virgules par des points sans
    regarder :
        '1.234,56'   -> 0.0   (millier a la francaise)
        '1,234.56'   -> 0.0   (millier a l'anglaise)
        '18.32 USD'  -> 0.0   (seuls « EUR » et « € » etaient retires)
        '$1,234.56'  -> 0.0
    Une seule ligne « CA Total » a 1 234,56 lue comme 0 suffit a faire
    disparaitre le chatteur du classement et sa part du chiffre.

    Regle : le DERNIER separateur rencontre est le separateur decimal, l'autre
    marque les milliers. Quand il n'y en a qu'un, on garde le comportement
    d'avant (decimal) — '1,234' vaut donc toujours 1.234, aucune lecture
    existante ne change.
    """
    if not s:
        return 0.0
    brut = str(s)
    # Une date ou une heure tombee dans une colonne de montant (decalage de
    # colonnes chez MyPuls) doit rester a zero : sans ce refus, « 05/08/2026 »
    # devient 5 082 026 une fois les separateurs otes, et un chiffre absurde
    # est bien pire qu'un zero.
    if "/" in brut or ":" in brut:
        return 0.0
    # Tout ce qui n'est pas un chiffre, un signe ou un separateur s'en va :
    # symboles et codes devise compris, dans les deux sens ('$18', '18 USD').
    t = re.sub(r"[^0-9,.\-+]", "", brut)
    if not t:
        return 0.0
    dernier_p, dernier_v = t.rfind("."), t.rfind(",")
    if dernier_p >= 0 and dernier_v >= 0:
        milliers, decimal = (",", ".") if dernier_p > dernier_v else (".", ",")
        t = t.replace(milliers, "").replace(decimal, ".")
    else:
        t = t.replace(",", ".")
    # Forme finale verifiee AVANT float() : '12.34.56' reste illisible, comme
    # avant, plutot que d'etre devine.
    if not re.fullmatch(r"[-+]?\d*\.?\d+", t):
        return 0.0
    try:
        return float(t)
    except Exception:
        return 0.0


def _premier_nombre(brut: str) -> int:
    """Le premier entier d'une case, ou 0. Pour les COMPTES, pas les montants.

    La nouvelle page ecrit « 33 (+13) » : trente-trois ventes, treize de plus
    que la periode d'avant. _parse_amount rend 0 la-dessus -- un compte faux
    qui ressemble a un compte vrai, et le seul symptome serait un tableau ou
    tout le monde a zero vente.
    """
    m = re.search(r"-?\d[\d\s.,]*", str(brut or ""))
    if not m:
        return 0
    try:
        return int(float(re.sub(r"[^\d-]", "", m.group(0)) or 0))
    except Exception:
        return 0


def _montant_illisible(brut: str) -> bool:
    """Vrai quand la case porte quelque chose et que rien n'a pu en etre lu.

    Sert a COMPTER ces cases : un montant qui ne se lit pas vaut 0.0, et un
    0.0 se confond avec une vente a zero euro. Sans ce compteur, le seul
    symptome est un CA trop bas que personne ne sait expliquer.
    """
    t = (brut or "").strip()
    if not t:
        return False
    return _parse_amount(t) == 0.0 and re.search(r"[1-9]", t) is not None


def _extract_tables(html: str) -> List[Tuple[List[str], List[List[str]]]]:
    """Retourne une liste de (headers, rows). Chaque row est une liste de cellules nettoyées."""
    out: List[Tuple[List[str], List[List[str]]]] = []
    for tbl in re.findall(r"<table[^>]*>.*?</table>", html, re.DOTALL):
        headers = [_clean_cell(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", tbl, re.DOTALL)]
        rows_html: List[str] = []
        tbody_m = re.search(r"<tbody[^>]*>(.*?)</tbody>", tbl, re.DOTALL)
        body = tbody_m.group(1) if tbody_m else tbl
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.DOTALL):
            if "<th" in tr.lower():
                continue
            cells = [_clean_cell(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.DOTALL)]
            if cells:
                rows_html.append(cells)
        if headers or rows_html:
            out.append((headers, rows_html))
    return out


# ---------------------------------------------------------------------------
# LIRE PAR EN-TETE, PAS PAR POSITION
#
# Les deux tableaux etaient lus par index : row[0] le createur, row[3] le
# montant, row[8] le CA total. Ca tient tant que MyPuls ne touche a rien.
# Le 05/09/2026 il a touche : le CA total est tombe a 0 alors que CA PPV et
# CA Tips se lisaient encore, et les noms de modeles sont devenus de petits
# nombres (1 a 15 pour 23 ventes) -- soit une colonne inseree en tete du log
# et une autre avant le total.
#
# Rien ne le signalait, parce qu'une colonne decalee ne LEVE pas d'erreur :
# elle rend un nom la ou on attendait un montant, et _parse_amount rend 0.0.
# Le CA s'effondre en silence, et le classement des chatteurs se vide.
#
# On lit donc les <th>. Une colonne ajoutee, deplacee ou renommee dans une
# forme qu'on reconnait ne casse plus rien ; une colonne qu'on ne reconnait
# PAS est signalee dans le diagnostic au lieu de valoir zero.
# ---------------------------------------------------------------------------

def _norm_entete(t: str) -> str:
    """Un en-tete comparable : sans accents, sans ponctuation, en minuscules."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower().replace("'", " ").replace("-", " ")
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _largeur(rows: List[List[str]]) -> int:
    """Le nombre de colonnes que les LIGNES portent vraiment.

    Les <th> ne suffisent pas : une page peut en compter plus que ses cellules
    (deux rangees d'en-tete, un <th> dans le corps). Un index tire des seuls
    en-tetes tomberait alors au-dela de la ligne, et `_cellule` rendrait le
    defaut -- c'est-a-dire zero, sans un mot. On confronte donc les deux.
    """
    return max((len(r) for r in (rows or [])), default=0)


def _colonne(entetes: List[str], *mots: str) -> int:
    """L'index de la premiere colonne dont l'en-tete correspond, sinon -1.

    On compare sur l'en-tete NORMALISE, en exigeant un mot entier ou un
    prefixe : « ca total » ne doit pas etre trouve par « total », qui
    designerait aussi bien « total propose ». L'ordre des `mots` est celui de
    la preference.
    """
    normes = [_norm_entete(e) for e in (entetes or [])]
    for m in mots:
        m = _norm_entete(m)
        if not m:
            continue
        for i, e in enumerate(normes):
            if e == m:
                return i
        for i, e in enumerate(normes):
            if e.startswith(m + " ") or e.endswith(" " + m) or (" " + m + " ") in " %s " % e:
                return i
    return -1


def _cellule(row: List[str], i: int, defaut: str = "") -> str:
    """La cellule d'index i, ou `defaut` — un index absent ne doit pas lever."""
    if i is None or i < 0 or i >= len(row):
        return defaut
    return row[i]


def _table_par_entetes(tables, *exigences) -> int:
    """L'index du tableau qui porte TOUTES ces colonnes, sinon -1.

    Identifier les tableaux par leur contenu plutot que par leur rang : un
    tableau ajoute a la page decalait « tables[1] » et faisait lire les
    performances dans autre chose.
    """
    for i, (entetes, _rows) in enumerate(tables or []):
        if all(_colonne(entetes, *variantes) >= 0 for variantes in exigences):
            return i
    return -1


# ---------------------------------------------------------------------------
# L'EQUIPE PAR L'API — ce que le scraping faisait, en mieux
#
# /team/money rend le journal des ventes AVEC l'attribution chatteur, et
# /team/messages/stats les agregats par chatteur. C'est exactement ce que la
# page « messaging money team » affichait, et que nous lisions en grattant son
# HTML -- avec trois avantages : la devise est un champ, le type de vente est
# normalise (« ppv » / « tip » au lieu d'un libelle a interpreter), et une
# colonne ajoutee chez eux ne casse plus rien.
#
# CES ROUTES EXISTAIENT DEPUIS LE DEBUT. Elles n'avaient pas ete trouvees
# parce qu'on avait sonde « team », « transactions », « chatters » -- des
# chemins qui n'existent pas -- et que MyPuls repond 403 la ou d'autres
# repondraient 404. Un mauvais chemin ressemble donc a un refus de droits.
# Lecon : lire /api/doc avant de deduire quoi que ce soit d'un code HTTP.
#
# PAGINATION ET QUOTA. 60 requetes par minute, et une page de ventes en
# contient `per_page`. Sur quinze jours a 1392 ventes, per_page=50 demande 28
# requetes -- presque la moitie du quota d'une minute pour un seul affichage.
# On demande donc de grandes pages, et on s'arrete net a une limite de
# securite plutot que de tourner sans fin si `has_more` restait vrai.
# ---------------------------------------------------------------------------

#: Combien de reponses HTML d'affilee avant de tenir une cle pour mauvaise.
#: Trois : une seule est un hoquet du repartiteur, trois de suite n'arrivent
#: pas par hasard.
SEUIL_HTML = 3

#: Combien de temps une telle cle reste ecartee avant d'etre reessayee.
#:
#: SANS CE DELAI, UNE CLE ECARTEE L'ETAIT POUR TOUJOURS. Le compteur ne
#: retombe a zero que sur une bonne reponse de la cle — or une cle ecartee
#: n'etait plus jamais appelee, donc plus jamais remise a zero. Constate le
#: 18/11/2026 : apres un passage ou le repartiteur de MyPuls a servi des pages,
#: 8 cles sur 11 etaient ecartees alors que toutes repondaient de nouveau
#: correctement (verifie une par une). Le site tournait sur 3 cles, et la page
#: Revenus chatteurs est tombee en « Format de page inattendu ».
PAUSE_HTML_S = 600

#: Grandes pages : moins de requetes pour la meme donnee. Si l'API plafonne
#: en dessous, elle rend simplement moins d'elements et la pagination suit.
PAGE_TEAM = 500

#: Garde-fou : au-dela, on prefere une reponse incomplete ET SIGNALEE a une
#: boucle qui viderait le quota.
MAX_PAGES_TEAM = 40


def _borne_jour(v: str, fin: bool) -> str:
    """« 2026-08-31 » -> « 2026-08-31T23:59:59 » pour une fin de periode.

    UNE JOURNEE ENTIERE SE PERD SANS CA. La page de MyPuls va de 12:00 AM a
    11:59 PM ; l'API, elle, prend une date nue au debut du jour. Mesure du
    05/09/2026 sur le 16-31 aout : 1291 ventes rendues contre 1392 affichees,
    soit 101 ventes et 4 807 $ evapores -- le dernier jour, en entier. Aucune
    erreur, aucun avertissement : juste un total plus petit.

    Une valeur qui porte deja une heure est laissee telle quelle.
    """
    t = str(v or "").strip()
    if not t or "T" in t or " " in t:
        return t
    return t + ("T23:59:59" if fin else "T00:00:00")


#: MyPuls refuse toute periode de plus de 92 jours (HTTP 400 « Period too
#: large (max 92 days) », constate le 18/11/2026). On lit par tranches de 90.
JOURS_PAR_TRANCHE = 90

#: Une periode « Tout » part de 1970 : on remonte tranche par tranche et on
#: s'arrete apres ce nombre de tranches VIDES d'affilee (six mois sans une
#: vente) — sinon « Tout » couterait 230 appels pour remonter a 1970.
TRANCHES_VIDES_AVANT_ARRET = 2

#: Garde-fou : pas plus de tranches que cela par lecture (environ 5 ans).
MAX_TRANCHES = 20


def tranches_api(start: str, end: str) -> list:
    """[(debut, fin)] de 90 jours au plus, de la plus RECENTE a la plus ancienne.

    Une periode courte, ou des dates illisibles, rendent une seule tranche :
    l'appel part alors tel quel, comme avant.
    """
    try:
        d0, d1 = date.fromisoformat(str(start)[:10]), date.fromisoformat(str(end)[:10])
    except (TypeError, ValueError):
        return [(start, end)]
    if (d1 - d0).days < JOURS_PAR_TRANCHE or "T" in str(start) or "T" in str(end):
        return [(start, end)]
    tranches, fin = [], d1
    while fin >= d0:
        debut = max(d0, fin - timedelta(days=JOURS_PAR_TRANCHE - 1))
        tranches.append((debut.isoformat(), fin.isoformat()))
        fin = debut - timedelta(days=1)
    return tranches


def _jour_fr(iso) -> str:
    """« 05/12/2023 » : la date telle qu'on la lit, pour un message a l'ecran."""
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso)


def api_team_money(start: str, end: str, creator: str = "all",
                   chatter: str = "all", type_vente: str = "all") -> dict:
    """Toutes les ventes attribuees de la periode, quelle que soit sa longueur.

    AU-DELA DE 92 JOURS, MyPuls REFUSE L'APPEL. « Tout » et « Annee » ne
    marchaient donc que par l'ancien chemin (la lecture du site par cookie) ;
    le jour ou le serveur n'a plus eu de cookie (18/11/2026), ces deux
    periodes ont affiche une erreur a la place de la page. La periode est
    lue par tranches de 90 jours, de la plus recente a la plus ancienne.

    `arret` dit, s'il y a lieu, jusqu'ou on est remonte : une lecture qui
    s'arrete avant le debut demande doit se VOIR, pas se deviner.
    """
    tranches = tranches_api(start, end)
    if len(tranches) == 1:
        return _api_team_money_tranche(start, end, creator, chatter, type_vente)
    ventes, pages, tronque, total, vides, arret, lues = [], 0, False, 0, 0, "", 0
    fin_du_vide = ""
    for debut, fin in tranches:
        if lues >= MAX_TRANCHES:
            # `fin` est la premiere tranche NON lue : tout ce qui est a cette
            # date ou avant manque.
            arret = "lecture limitée à %d tranches de %d jours : les ventes du %s et d’avant ne sont pas lues" % (
                MAX_TRANCHES, JOURS_PAR_TRANCHE, _jour_fr(fin))
            tronque = True
            break
        r = _api_team_money_tranche(debut, fin, creator, chatter, type_vente)
        lues += 1
        if not r.get("ok"):
            # Une tranche perdue rend le total FAUX : on ne rend pas un
            # sous-ensemble qui ressemble a un tout.
            return {"ok": False, "error": "%s (ventes du %s au %s)" % (r.get("error"), debut, fin),
                    "page_en_echec": r.get("page_en_echec"), "ventes": ventes}
        lot = r.get("ventes") or []
        ventes.extend(lot)
        pages += int(r.get("pages") or 0)
        tronque = tronque or bool(r.get("tronque"))
        try:
            total += int(r.get("total_annonce") or 0)
        except (TypeError, ValueError):
            pass
        if lot:
            vides = 0
        else:
            vides += 1
            if vides == 1:
                fin_du_vide = fin
        if vides >= TRANCHES_VIDES_AVANT_ARRET and fin != tranches[-1][1]:
            # Les deux dates bornent le trou CONSTATE. La premiere version
            # disait « aucune vente sur 180 jours avant le <debut> » : lu a
            # l'ecran le 18/11, cela designait les six mois d'AVANT cette
            # date, qu'on n'a justement pas lus.
            arret = "aucune vente du %s au %s (%d jours) : lecture arrêtée là" % (
                _jour_fr(debut), _jour_fr(fin_du_vide),
                JOURS_PAR_TRANCHE * TRANCHES_VIDES_AVANT_ARRET)
            break
    return {"ok": True, "ventes": ventes, "pages": pages, "total_annonce": total,
            "tronque": tronque, "tranches": lues, "arret": arret}


def _api_team_money_tranche(start: str, end: str, creator: str = "all",
                            chatter: str = "all", type_vente: str = "all") -> dict:
    """Les ventes d'UNE tranche (92 jours au plus). Suit la pagination.

    Rend {ok, ventes:[...], pages, tronque, total_annonce} ou {ok: False}.
    `tronque` dit qu'on s'est arrete au garde-fou : le total serait faux, et
    l'appelant doit le SAVOIR plutot que de croire avoir tout lu.
    """
    base = {"start": _borne_jour(start, False), "end": _borne_jour(end, True),
            "creator": creator, "chatter": chatter, "type": type_vente,
            "per_page": PAGE_TEAM}

    def _page(n):
        """Une page, ou une erreur qui dit LAQUELLE."""
        r = api_get("team/money", dict(base, page=n))
        if not r.get("ok"):
            return {"ok": False, "page": n, "error": r.get("error")}
        d = r.get("data") or {}
        lot = d.get("data") if isinstance(d, dict) else None
        if not isinstance(lot, list):
            return {"ok": False, "page": n,
                    "error": "Format inattendu sur team/money"}
        return {"ok": True, "page": n, "lot": lot,
                "pagination": (d.get("pagination") or {}) if isinstance(d, dict) else {}}

    # La PREMIERE page dit combien il y en a. Sans elle on ne saurait pas
    # quoi paralleliser -- et la demander seule coute une requete, pas plus.
    p1 = _page(1)
    if not p1["ok"]:
        return {"ok": False, "error": p1["error"], "page_en_echec": 1, "ventes": []}
    pg = p1["pagination"]
    total = pg.get("total")
    total_pages = int(pg.get("total_pages") or (1 if not pg.get("has_more") else 0))
    if total_pages <= 0:
        # L API n annonce pas le nombre de pages : on retombe sur la lecture
        # en serie, guidee par has_more. Deviner ferait rater des ventes.
        ventes, page, tronque = list(p1["lot"]), 1, False
        while pg.get("has_more") and page < MAX_PAGES_TEAM:
            page += 1
            r = _page(page)
            if not r["ok"]:
                return {"ok": False, "error": r["error"],
                        "page_en_echec": page, "ventes": ventes}
            ventes.extend(r["lot"])
            pg = r["pagination"]
        return {"ok": True, "ventes": ventes, "pages": page,
                "total_annonce": total,
                "tronque": bool(pg.get("has_more")), "parallele": False}

    tronque = total_pages > MAX_PAGES_TEAM
    dernieres = min(total_pages, MAX_PAGES_TEAM)

    # LE PARALLELISME NE SERT QU AVEC PLUSIEURS CLES. Avec une seule, lancer
    # dix requetes a la fois ne fait qu atteindre son quota dix fois plus
    # vite : on reste en serie. Avec N cles, N fils -- chacun demande sa cle a
    # la rotation, donc les budgets se repartissent tout seuls.
    fils = max(1, min(len(_cles_brutes()), 8))
    pages = list(range(2, dernieres + 1))
    resultats = {1: p1["lot"]}
    echec = None

    if pages and fils > 1:
        from concurrent.futures import ThreadPoolExecutor as _Pool
        with _Pool(max_workers=fils) as pool:
            for r in pool.map(_page, pages):
                if not r["ok"]:
                    # On garde la PREMIERE page en echec : c est celle qui
                    # explique, les suivantes ne font que la repeter.
                    if echec is None or r["page"] < echec["page"]:
                        echec = r
                    continue
                resultats[r["page"]] = r["lot"]
    else:
        for n in pages:
            r = _page(n)
            if not r["ok"]:
                echec = r
                break
            resultats[n] = r["lot"]

    if echec is not None:
        # Une page perdue au milieu rend le total FAUX : on le dit, on ne rend
        # pas un sous-ensemble qui ressemble a un tout.
        return {"ok": False, "error": echec["error"],
                "page_en_echec": echec["page"],
                "ventes": [v for n in sorted(resultats) for v in resultats[n]]}

    # REMISES DANS L ORDRE : les fils rendent dans le desordre, et le journal
    # est lu comme une suite chronologique ailleurs.
    ventes = [v for n in sorted(resultats) for v in resultats[n]]
    return {"ok": True, "ventes": ventes, "pages": dernieres,
            "total_annonce": total, "tronque": tronque,
            "parallele": bool(pages and fils > 1), "fils": fils}


def api_team_messages_stats(start: str, end: str, creator: str = "all") -> dict:
    """Agregats par chatteur : messages, mots, fans, PPV proposes/vendus.

    C'est ce qui remplace « Presence / Reactivite / Propose / Vendu / Taux
    conv. », colonnes que la nouvelle page ne porte plus.

    Au-dela de 92 jours MyPuls refuse l'appel : la periode est lue par
    tranches et les compteurs additionnes. `distinct_fans` devient alors un
    MAJORANT (un fan ecrit sur deux tranches compte deux fois) : la reponse
    le dit par `fans_approximatifs`.
    """
    tranches = tranches_api(start, end)
    if len(tranches) == 1:
        return _api_team_messages_stats_tranche(start, end, creator)
    somme, non_attribues = {}, 0
    for debut, fin in tranches[:MAX_TRANCHES]:
        r = _api_team_messages_stats_tranche(debut, fin, creator)
        if not r.get("ok"):
            return {"ok": False, "error": "%s (messages du %s au %s)" % (r.get("error"), debut, fin)}
        for m in r.get("par_chatteur") or []:
            nom = str((m or {}).get("user") or "").strip()
            if not nom:
                continue
            ligne = somme.setdefault(nom.lower(), {"user": nom})
            for champ in ("total_messages", "total_words", "distinct_fans", "ppv_messages", "ppv_sold"):
                try:
                    ligne[champ] = int(ligne.get(champ) or 0) + int(m.get(champ) or 0)
                except (TypeError, ValueError):
                    pass
        try:
            non_attribues += int(r.get("non_attribues") or 0)
        except (TypeError, ValueError):
            pass
    return {"ok": True, "par_chatteur": list(somme.values()), "non_attribues": non_attribues,
            "fans_approximatifs": True}


def _api_team_messages_stats_tranche(start: str, end: str, creator: str = "all") -> dict:
    """Les agregats d'UNE tranche (92 jours au plus)."""
    r = api_get("team/messages/stats", {"start": _borne_jour(start, False),
                                        "end": _borne_jour(end, True),
                                        "creator": creator, "chatter": "all",
                                        "type": "all"})
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    d = r.get("data") or {}
    lignes = d.get("data") if isinstance(d, dict) else None
    return {"ok": True, "par_chatteur": lignes if isinstance(lignes, list) else [],
            "non_attribues": (d or {}).get("unattributed_messages")}


def api_users() -> dict:
    """Les membres de l'equipe : relie un attributed_user_id a un nom."""
    r = api_get("users")
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    d = r.get("data") or {}
    lignes = d.get("data") if isinstance(d, dict) else (d if isinstance(d, list) else [])
    return {"ok": True, "membres": lignes if isinstance(lignes, list) else []}


def _vente_api_vers_ligne(v: dict) -> dict:
    """Une vente de l'API mise a la forme que le site attend deja.

    ON GARDE LE VOCABULAIRE DU SITE. Tout ce qui consomme fetch_team_stats
    parle de creator / chatter / fan / amount / currency / type / date : le
    traduire ici plutot que partout ailleurs evite de reecrire la moitie des
    pages -- et de casser la paie en le faisant.

    `amount` ET PAS `net`, MESURE PLUTOT QUE DEDUIT. La colonne s'appelle
    « Montant net » sur leur page, ce qui invite a prendre le champ `net` --
    c'est faux. Confrontation du 05/09/2026 sur le 16-31 aout :

        champ « net »     EUR 12 817,14   USD 16 605,80
        champ « amount »  EUR 12 817,14   USD 20 757,10
        page MyPuls       EUR 12 817,14   USD 20 757,10

    Les deux champs sont identiques sur MyM et differents de 20 % sur
    OnlyFans : `net` retire deja la commission de la plateforme. Le prendre
    ferait fondre toutes les remunerations OnlyFans d'un cinquieme, sans une
    erreur nulle part. Le site applique lui-meme ces frais plus loin (OF 20 %,
    MyM 26 %) : les retirer ici les compterait deux fois.

    `net` reste rendu a part, pour qui voudra le montant apres commission
    sans le recalculer.
    """
    try:
        montant = float(v.get("amount") or 0)
    except (TypeError, ValueError):
        montant = 0.0
    try:
        apres_frais = float(v.get("net") or 0)
    except (TypeError, ValueError):
        apres_frais = 0.0
    # Le libelle lisible, pour que categorie_transaction s'applique comme
    # avant. `kind` est normalise (ppv / tip), `type` est le libelle brut.
    kind = str(v.get("kind") or "").strip().lower()
    libelle = str(v.get("type") or "").strip()
    if not libelle:
        libelle = {"ppv": "Média privé", "tip": "Pourboires"}.get(kind, kind)
    return {
        "creator": str(v.get("creator") or ""),
        "chatter": str(v.get("attributed_user") or ""),
        "fan": str(v.get("fan") or ""),
        "amount": montant,
        "net_apres_frais": apres_frais,
        "currency": str(v.get("currency") or "EUR"),
        "type": libelle,
        "date": str(v.get("date") or ""),
        "context": "",
        # Ce que le scraping ne donnait pas, et qui sert a rapprocher.
        "payment_id": v.get("payment_id"),
        "attributed_user_id": v.get("attributed_user_id"),
    }


# ---------------------------------------------------------------------------
# DECOUVRIR CE QUE L'API SERT VRAIMENT
#
# Sans jeton, MyPuls repond 401 a TOUT chemin sous /api/v1 -- meme a un nom
# invente (verifie le 05/09/2026 : /api/v1/zzz-nexiste-pas-du-tout -> 401).
# Leur authentification passe avant le routage : sonder de l'exterieur ne
# distingue donc pas « existe » de « n'existe pas ». Avec le jeton, 200 et
# 404 redeviennent lisibles.
#
# ON NE REND QUE LA FORME : chemin, code HTTP, noms des champs. Jamais un
# montant, jamais un nom de personne, jamais le jeton. C'est ce qui permet
# d'exposer cette lecture derriere le jeton du parc sans elargir ce qui est
# accessible : on apprend la STRUCTURE de l'API, pas les donnees.
# ---------------------------------------------------------------------------

def _forme_reponse(d) -> dict:
    """Les cles d'une reponse, sans son contenu."""
    f = {}
    if isinstance(d, dict):
        f["cles"] = sorted(d.keys())[:15]
        inner = d.get("data")
        if isinstance(inner, list):
            f["data"] = "liste de %d" % len(inner)
            if inner and isinstance(inner[0], dict):
                f["champs"] = sorted(inner[0].keys())[:30]
        elif isinstance(inner, dict):
            f["data"] = "objet"
            f["champs"] = sorted(inner.keys())[:30]
    elif isinstance(d, list):
        f["cles"] = "liste de %d" % len(d)
        if d and isinstance(d[0], dict):
            f["champs"] = sorted(d[0].keys())[:30]
    return f


def decouvrir_api(jours: int = 6) -> dict:
    """Quels endpoints l'API sert, et avec quels champs. Forme seulement."""
    if not api_configured():
        return {"ok": False, "error": "Aucun token API MyPuls (Settings > MyPuls)"}

    fin = date.today().isoformat()
    debut = (date.today() - timedelta(days=max(0, jours))).isoformat()
    periode = {"from": debut, "to": fin, "start": debut, "end": fin}

    # Un createur REEL : un id invente rendrait 404 pour la mauvaise raison.
    cid = ""
    try:
        crs = api_creators_cached()
        cid = str((crs[0] or {}).get("id") or "") if crs else ""
    except Exception:
        pass

    candidats = [
        ("session", None), ("creators", None),
        ("team", None), ("teams", None), ("team/members", None),
        ("chatters", periode), ("chatter", None), ("chatters/stats", periode),
        ("users", None), ("employees", None), ("staff", None),
        ("transactions", periode), ("sales", periode), ("earnings", periode),
        ("messages", periode), ("messaging-money", periode),
        ("messaging-money-team", periode),
        ("payouts", periode), ("statistics", periode), ("stats", periode),
        ("performance", periode), ("performances", periode),
        ("tracking-links", None), ("subscribers", periode),
    ]
    if cid:
        candidats += [
            ("creators/%s" % cid, None),
            ("creators/%s/stats" % cid, periode),
            ("creators/%s/revenue-by-day" % cid, periode),
            ("creators/%s/transactions" % cid, periode),
            ("creators/%s/sales" % cid, periode),
            ("creators/%s/chatters" % cid, periode),
            ("creators/%s/messages" % cid, periode),
            ("creators/%s/earnings" % cid, periode),
        ]

    tok = api_token()

    # LA LIMITE DE DEBIT EST REELLE. Une premiere passe a une trentaine
    # d'appels d'affilee a rendu 429 sur trois endpoints -- dont les deux que
    # le tableau de bord utilise vraiment. Sonder ne doit pas degrader ce qui
    # marche : on espace, et on REESSAIE les 429 apres une pause, sinon on
    # les prendrait pour des refus.
    import time as _t

    def _appel(chemin, params):
        url = "%s/api/v1/%s" % (BASE_URL, chemin)
        return requests.get(url, headers=_entetes_api(tok),
                            params=params or {}, timeout=15)

    servis, absents, autres, a_reessayer = [], [], [], []

    def _ranger(chemin, r):
        if r.status_code == 404:
            absents.append(chemin)
            return
        if r.status_code == 429:
            a_reessayer.append(chemin)
            return
        if r.status_code != 200:
            autres.append({"chemin": chemin, "code": r.status_code})
            return
        try:
            forme = _forme_reponse(r.json())
        except Exception:
            forme = {"cles": "reponse non-JSON"}
        servis.append({"chemin": chemin, **forme})

    par_chemin = dict(candidats)
    for chemin, params in candidats:
        try:
            _ranger(chemin, _appel(chemin, params))
        except Exception as e:
            autres.append({"chemin": chemin, "erreur": type(e).__name__})
        _t.sleep(0.4)

    if a_reessayer:
        _t.sleep(8)
        encore = list(a_reessayer)
        a_reessayer = []
        for chemin in encore:
            try:
                r = _appel(chemin, par_chemin.get(chemin))
                if r.status_code == 429:
                    autres.append({"chemin": chemin, "code": 429,
                                   "note": "limite de debit, deux fois"})
                else:
                    _ranger(chemin, r)
            except Exception as e:
                autres.append({"chemin": chemin, "erreur": type(e).__name__})
            _t.sleep(1.0)

    # LES DROITS DU JETON, pas ses donnees. Un 403 partout a deux lectures
    # opposees : MyPuls n'expose pas ces routes, ou ce jeton-ci n'a pas la
    # portee. `roles` tranche, et ce n'est ni un montant ni un nom.
    droits = {}
    try:
        se = api_get("session")
        if se.get("ok"):
            d = se.get("data") or {}
            d = d.get("data") if isinstance(d.get("data"), dict) else d
            droits = {
                "roles": d.get("roles"),
                "creators_count": d.get("creators_count"),
                "nb_creator_ids": len(d.get("creator_ids") or [])
                                  if isinstance(d.get("creator_ids"), list) else None,
                "authenticated": d.get("authenticated"),
            }
    except Exception:
        pass

    return {"ok": True, "createur_teste": cid or "(aucun)",
            "servis": servis, "absents": absents, "autres": autres,
            "droits_du_jeton": droits, "periode": [debut, fin]}


def limite_api() -> dict:
    """Ce que MyPuls dit de son quota, en UN seul appel.

    POURQUOI PAS UNE RAFALE. La question « combien d'appels avant 429 » se
    mesure en tapant jusqu'au refus -- et cette mesure-la degrade ce qui
    marche : la premiere passe de decouverte (30 appels) a fait tomber en 429
    les deux endpoints dont le tableau de bord depend. Les en-tetes de
    reponse portent presque toujours la meme information, gratuitement.

    LA QUESTION DERRIERE. Si le quota est compte PAR CLE, plusieurs jetons
    multiplient le debit. S'il est compte par compte, par IP ou par
    abonnement, ils ne changent rien -- et on aurait cree des comptes pour
    rien. Les en-tetes le disent parfois explicitement.

    Ne rend que des EN-TETES : aucun contenu de reponse.
    """
    if not api_configured():
        return {"ok": False, "error": "Aucun token API MyPuls"}
    try:
        r = requests.get("%s/api/v1/session" % BASE_URL,
                         headers=_entetes_api(api_token()), timeout=15)
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    interessants = {}
    for k, v in (r.headers or {}).items():
        kb = k.lower()
        if ("ratelimit" in kb or "rate-limit" in kb or kb == "retry-after"
                or kb.startswith("x-") or kb in ("server", "via")):
            interessants[k] = v[:120]
    return {"ok": True, "code": r.status_code,
            "entetes": interessants,
            "tous_les_noms": sorted((r.headers or {}).keys()),
            # L'ETAT DU TROUSSEAU avec la mesure : quand un appel echoue une
            # fois sur trois, la premiere question est « laquelle des dix ? ».
            # Masque, evidemment -- quatre caracteres par cle.
            "cles": api_keys()}


def _team_stats_par_api(start_date: str, end_date: str) -> Dict[str, Any]:
    """Les memes renseignements que la page, depuis /team/money.

    RENDRE EXACTEMENT LA MEME FORME que le scraping n'est pas de la
    politesse : une trentaine d'endroits lisent transactions / chatters /
    totals / chart. Changer la forme ici obligerait a les reecrire tous, et
    a casser la paie en le faisant.

    CE QUI CHANGE EN MIEUX :
      - la devise est un champ, plus une colonne a deviner ;
      - le type est normalise (« ppv » / « tip »), plus un libelle a
        interpreter ;
      - les montants par famille sont exacts, calcules vente par vente au
        lieu d'etre lus dans un tableau qui ne les porte plus ;
      - « Presence / Reactivite / Propose / Vendu », disparus de leur page,
        reviennent par /team/messages/stats (messages, mots, fans distincts,
        PPV proposes / vendus).
    """
    r = api_team_money(start_date, end_date)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error") or "team/money indisponible"}

    transactions = [_vente_api_vers_ligne(v) for v in r.get("ventes") or []]

    # Les agregats par chatteur. Absents ? On continue : ils enrichissent,
    # ils ne conditionnent rien -- et perdre le CA parce qu'un agregat manque
    # serait un mauvais echange.
    # Periode longue (« Tout » part de 1970) : les messages ne sont demandes
    # que depuis la premiere vente lue, pas depuis le debut theorique — sinon
    # on interrogerait MyPuls sur des annees ou l'agence n'existait pas.
    debut_messages = start_date
    if r.get("tranches") and transactions:
        from revenus_dates import transaction_day as _jour_vente
        jours = sorted(j for j in (_jour_vente(t.get("date", "")) for t in transactions) if j)
        if jours and jours[0] > str(start_date)[:10]:
            debut_messages = jours[0]
    st = api_team_messages_stats(debut_messages, end_date)
    par_membre = {}
    if st.get("ok"):
        for m in st.get("par_chatteur") or []:
            nom = str(m.get("user") or "").strip()
            if nom:
                par_membre[nom.lower()] = m

    try:
        from ventes_export import est_non_attribue as _est_non_attribue
    except Exception:
        def _est_non_attribue(_n):
            return False

    # UN CHATTEUR PAR NOM, monte depuis les ventes. La page en donnait un
    # tableau tout fait ; ici on le construit, ce qui a l'avantage de ne
    # jamais diverger du journal qu'on affiche a cote.
    par_nom: Dict[str, Dict[str, Any]] = {}
    ordre: List[str] = []
    for t in transactions:
        nom = (t.get("chatter") or "").strip()
        cle = nom.lower()
        c = par_nom.get(cle)
        if c is None:
            c = {"non_attribue": (not nom) or _est_non_attribue(nom),
                 "name": nom or "(non attribué)",
                 "presence": "", "reactivity": "", "proposed": 0, "sold": 0,
                 "conv_rate": "", "ca_ppv": 0.0, "ca_tips": 0.0,
                 "ca_total": 0.0, "nb_ventes": 0,
                 "nb_medias_prives": 0, "nb_pourboires": 0}
            par_nom[cle] = c
            ordre.append(cle)
        montant = float(t.get("amount") or 0)
        c["ca_total"] += montant
        c["nb_ventes"] += 1
        famille = categorie_transaction(t.get("type"))
        if famille == "Messages":
            c["ca_ppv"] += montant
            c["nb_medias_prives"] += 1
        elif famille == "Tips":
            c["ca_tips"] += montant
            c["nb_pourboires"] += 1

    for cle, c in par_nom.items():
        for champ in ("ca_total", "ca_ppv", "ca_tips"):
            c[champ] = round(c[champ], 2)
        m = par_membre.get(cle)
        if m:
            # « Propose » et « Vendu » redeviennent mesurables : ce sont les
            # PPV envoyes et ceux qui ont trouve preneur.
            c["proposed"] = int(m.get("ppv_messages") or 0)
            c["sold"] = int(m.get("ppv_sold") or 0)
            c["messages"] = int(m.get("total_messages") or 0)
            c["mots"] = int(m.get("total_words") or 0)
            c["fans"] = int(m.get("distinct_fans") or 0)
            if c["proposed"]:
                c["conv_rate"] = "%.0f%%" % (100.0 * c["sold"] / c["proposed"])

    chatters = [par_nom[k] for k in ordre]
    chatters.sort(key=lambda c: c["ca_total"], reverse=True)

    diagnostic = {
        "source": "api",
        "ventes_lues": len(transactions),
        "total_annonce": r.get("total_annonce"),
        "pages": r.get("pages"),
        # Une reponse tronquee rend un total FAUX : il faut que ca se voie.
        "tronque": r.get("tronque"),
        # Periode de plus de 92 jours : lue par tranches. `arret` dit jusqu'ou
        # on est remonte quand la lecture s'est arretee avant le debut demande.
        "tranches": r.get("tranches"),
        "arret": r.get("arret") or "",
        "lignes_illisibles": 0, "montants_illisibles": 0,
        "chatters_illisibles": 0,
        "agregats_chatteurs": st.get("ok"),
        "agregats_erreur": st.get("error"),
        "ventes_sans_chatteur": sum(1 for t in transactions
                                    if not (t.get("chatter") or "").strip()),
        "montant_sans_chatteur": round(
            sum(float(t.get("amount") or 0) for t in transactions
                if not (t.get("chatter") or "").strip()), 2),
    }
    return _assembler_stats(transactions, chatters, start_date, end_date,
                            diagnostic)


# ============ Fetch + parse ============

def _assembler_stats(transactions, chatters, start_date, end_date,
                     diagnostic):
    """Les totaux, la ventilation par devise et le graphique.

    LES DEUX CHEMINS PASSENT ICI. L'API et le scraping produisent les
    memes deux listes ; tout le reste -- split par devise, familles de
    vente, series par jour -- est identique. Le laisser en double
    garantirait qu'une correction n'aille que d'un cote, et c'est de
    l'argent.
    """
    # CA par DEVISE et par CHATTEUR, reconstruit depuis le log de transactions
    # (la table perf additionne EUR MyM et USD OnlyFans dans la même colonne :
    # payer là-dessus en convertissant tout comme des EUR surpaie les ventes OF).
    _by_chatter_cur: Dict[str, Dict[str, float]] = {}
    for t in transactions:
        key = (t.get("chatter") or "").strip().lower()
        if not key:
            continue
        cs = str(t.get("currency") or "").upper()
        cur = "USD" if ("USD" in cs or "$" in cs) else "EUR"
        d2 = _by_chatter_cur.setdefault(key, {"EUR": 0.0, "USD": 0.0, "USD_PAIE": 0.0})
        d2[cur] += float(t.get("amount") or 0)
        if cur == "USD":
            # la part OnlyFans telle que la PAIE la compte (net depuis le 01/11/2026)
            d2["USD_PAIE"] += part_usd_payee(t.get("amount"), t.get("date"))
    for c in chatters:
        split = _by_chatter_cur.get((c.get("name") or "").strip().lower())
        c["ca_eur"] = round(split["EUR"], 2) if split else None
        c["ca_usd"] = round(split["USD"], 2) if split else None
        # PAS arrondie au centime : c'est une base, le pourcentage vient
        # APRES. Arrondie, 1 123,97 $ x 0,8 = 899,176 devenait 899,18, et
        # 14 % donnait 125,89 $ sur la page pour 125,88 $ des qu'un filtre
        # faisait recalculer le navigateur (vu en ligne le 18/11/2026).
        c["ca_usd_paie"] = round(split["USD_PAIE"], 6) if split else None
    # Tri par CA Total décroissant
    chatters.sort(key=lambda c: c["ca_total"], reverse=True)

    # Taux du jour, deja mis en cache 24 h dans la config : sert a rendre le CA
    # dans UNE seule devise. Sans lui on retombe sur la valeur de repli, jamais
    # sur un melange silencieux.
    try:
        _taux_eur_usd = float(get_eur_usd_rate()["rate"]) or 1.14
    except Exception:
        _taux_eur_usd = 1.14
    _par_devise = _ca_by_currency(transactions)
    _cat_usd, _hors_cat = ca_par_categorie_usd(transactions, _taux_eur_usd)

    # Totaux
    totals = {
        # ATTENTION : somme BRUTE de la colonne « CA Total » de MyPuls, qui
        # empile des euros MyM et des dollars OnlyFans. Elle n'est dans aucune
        # devise — l'afficher suivie d'un « € » surevalue la part OnlyFans
        # d'environ 6,5 %. Pour un montant affichable : "ca_total_usd".
        "ca_total": round(sum(c["ca_total"] for c in chatters), 2),
        "ca_ppv": round(sum(c["ca_ppv"] for c in chatters), 2),
        "ca_tips": round(sum(c["ca_tips"] for c in chatters), 2),
        # Part du CA que MyPuls n'a rattachee a personne. Elle compte dans le
        # chiffre d'affaires — elle ne doit compter dans aucune remuneration.
        "ca_non_attribue": round(
            sum(c["ca_total"] for c in chatters if c.get("non_attribue")), 2),
        "nb_non_attribue": sum(1 for c in chatters if c.get("non_attribue")),
        # CA ventilé PAR DEVISE (depuis les transactions, seule table qui la porte).
        # EUR = MyM, USD = OnlyFans -> permet de convertir proprement et
        # d'appliquer les frais OF, au lieu d'additionner des € et des $.
        "ca_by_currency": _par_devise,
        # Le meme CA, mais dans UNE devise : chaque chatteur est converti avec
        # sa propre ventilation (ca_usd_chatteur), pas le total en bloc. C'est
        # ce montant-la qui peut etre affiche avec un symbole.
        "ca_total_usd": round(sum(ca_usd_chatteur(c, _taux_eur_usd)
                                  for c in chatters), 2),
        "eur_usd": _taux_eur_usd,
        # Les deux parts, telles que le log les porte : EUR = MyM, USD = OF.
        "ca_eur": round(_par_devise.get("EUR", 0.0), 2),
        "ca_usd": round(_par_devise.get("USD", 0.0), 2),
        # Ventilation par famille de vente, en dollars, issue du LOG (la table
        # de performance ne donne ni la devise ni le detail par type).
        # "ca_hors_categorie" recense ce qu'aucune famille ne reconnait :
        # tant qu'il vaut 0, les familles recoupent le CA du log.
        "ca_categories_usd": _cat_usd,
        "ca_hors_categorie": _hors_cat,
        "nb_transactions": len(transactions),
        "nb_chatters": len(chatters),
        # Compte des PERSONNES : les lignes « Indetermine (Creatrice) » sont
        # des ventes orphelines, pas des chatteurs de plus.
        "active_chatters": sum(1 for c in chatters
                               if c["ca_total"] > 0 and not c.get("non_attribue")),
        "period_start": start_date,
        "period_end": end_date,
    }

    # API ISO timestamps and legacy dates use the same Paris calendar days.
    from revenus_dates import transaction_day as _to_iso

    # Liste de tous les jours dans la période
    try:
        start_dt = date.fromisoformat(start_date)
        end_dt_inc = date.fromisoformat(end_date)
        # "Tout" still fetches all history; avoid decades of empty chart points.
        from revenus_periods import ALL_HISTORY_START
        if start_date == ALL_HISTORY_START:
            observed_days = [_to_iso(tx.get("date", "")) for tx in transactions]
            observed_days = [day for day in observed_days if day and start_date <= day <= end_date]
            start_dt = date.fromisoformat(min(observed_days)) if observed_days else end_dt_inc
        days_list: List[str] = []
        cur = start_dt
        while cur <= end_dt_inc:
            days_list.append(cur.isoformat())
            cur += timedelta(days=1)
    except Exception:
        days_list = []

    # Total par créateur (pour ranking) + par (jour, créateur)
    creator_totals: Dict[str, float] = {}
    by_day_creator: Dict[Tuple[str, str], float] = {}
    for tx in transactions:
        iso = _to_iso(tx["date"])
        creator = tx["creator"] or "?"
        amt = tx["amount"]
        creator_totals[creator] = creator_totals.get(creator, 0) + amt
        if iso:
            by_day_creator[(iso, creator)] = by_day_creator.get((iso, creator), 0) + amt

    # Tous les comptes restent disponibles quand on choisit MYM / OF US / OF FR.
    top_creators = sorted(creator_totals.items(), key=lambda x: x[1], reverse=True)
    top_creator_names = [c[0] for c in top_creators]

    # Datasets : un par créateur, valeurs par jour
    datasets = []
    for name in top_creator_names:
        data_points = [round(by_day_creator.get((d, name), 0), 2) for d in days_list]
        datasets.append({
            "label": name,
            "data": data_points,
            "total": round(creator_totals[name], 2),
        })

    result = {
        "ok": True,
        "transactions": transactions,
        "chatters": chatters,
        "diagnostic": diagnostic,
        "totals": totals,
        "chart": {
            "days": days_list,
            "datasets": datasets,
            "all_creators_total": round(sum(creator_totals.values()), 2),
        },
    }
    # Mettre en cache pour accélérer les prochains chargements
    return result


def fetch_team_stats(start_date: str = "", end_date: str = "", use_cache: bool = True) -> Dict[str, Any]:
    """Récupère les stats de l'équipe (transactions + chatteurs) sur une période.

    Si pas de dates : 30 derniers jours.
    L'API publique est INCLUSIVE pour end_date (end=29/05 → inclut le 29/05
    en entier). MyPuls traite end comme exclusif, donc on ajoute +1 jour
    en interne pour l'appel HTTP.

    Avec use_cache=True (par défaut), un résultat récent (<5 min) est
    retourné depuis le cache mémoire pour accélérer drastiquement les
    chargements de page (était 2-3s, devient <50ms).

    Retourne : {ok, transactions, chatters, daily, totals, error}
    """
    import time as _t

    # Période par défaut : 30 derniers jours (inclusif)
    today = date.today()
    if not end_date:
        end_date = today.isoformat()
    if not start_date:
        start_date = (today - timedelta(days=29)).isoformat()

    # Vérifier le cache
    cache_key = f"{start_date}|{end_date}"
    if use_cache:
        cached = _STATS_CACHE.get(cache_key)
        if cached and (_t.time() - cached["ts"]) < _STATS_CACHE_TTL:
            return cached["data"]
        # CACHE NÉGATIF 60 s : seul le SUCCÈS était mis en cache — cookies
        # morts = chaque chargement de page re-payait un scrape/timeout de
        # 2-30 s. Une erreur récente est resservie telle quelle 1 min.
        _neg = cached.get("neg") if cached else None
        if _neg and (_t.time() - _neg["ts"]) < 60:
            return _neg["data"]

    def _fail_ts(err: str) -> Dict[str, Any]:
        # LA VRAIE CAUSE D'ABORD. Quand l'API echoue, on retombe sur la lecture
        # du site par cookie ; si elle echoue aussi, son message (« Format de
        # page inattendu ») masquait la panne de l'API, la seule qui compte.
        if _err_api == "aucun token API":
            err = "Aucun token API ; lecture par cookie : %s" % err
        elif _err_api:
            err = "API MyPuls indisponible (%s) ; lecture par cookie : %s" % (_err_api, err)
        gardee = _STATS_CACHE.setdefault(cache_key, {"ts": 0, "data": None})
        ancien = gardee.get("data")
        if isinstance(ancien, dict) and ancien.get("ok"):
            # MyPuls ne repond pas, mais on a deja lu cette periode : mieux
            # vaut ces chiffres-la, DATES, qu'une page d'erreur a la place de
            # la paie (18/11/2026). L'ecran le dit ; rien n'est invente.
            out = dict(ancien, perime={"lu_a": gardee.get("ts") or 0, "erreur": err})
        else:
            out = {"ok": False, "error": err}
        gardee["neg"] = {"ts": _t.time(), "data": out}
        return out

    _err_api = ""

    # ── L'API D'ABORD ────────────────────────────────────────────────────
    #
    # /team/money rend le meme journal que la page, mais en JSON : la devise
    # est un champ, le type est normalise, et une colonne ajoutee chez eux ne
    # casse plus rien. Le scraping reste dessous, en repli -- il a fallu deux
    # pannes silencieuses pour comprendre qu'une page tierce ne se lit pas
    # par position, et rien ne garantit que l'API soit toujours joignable.
    #
    # LE REPLI EST DIT, jamais devine : le diagnostic porte la source, sinon
    # on ne saurait pas d'ou vient le chiffre qu'on regarde.
    if api_configured():
        _api = _team_stats_par_api(start_date, end_date)
        if _api.get("ok"):
            _STATS_CACHE[cache_key] = {"ts": int(_t.time()), "data": _api}
            return _api
        _err_api = _api.get("error") or "API indisponible"
    else:
        _err_api = "aucun token API"

    s = _make_session()
    if s is None:
        return _fail_ts("pas de cookies MyPuls")

    # Convertir end inclusif (UI) → end exclusif (MyPuls)
    try:
        end_dt = date.fromisoformat(end_date)
        end_exclusive = (end_dt + timedelta(days=1)).isoformat()
    except Exception:
        end_exclusive = end_date

    url = f"{BASE_URL}/creator/messaging-money-team?start={start_date}&end={end_exclusive}"
    try:
        r = s.get(url, timeout=TIMEOUT)
    except Exception as e:
        return _fail_ts(f"Erreur réseau : {e}")
    if r.status_code != 200:
        return _fail_ts(f"HTTP {r.status_code}")
    if _detect_login_redirect(r.text):
        return _fail_ts("Cookies expirés — reconnecte-toi sur MyPuls et recopie tes cookies")
    # Sauvegarder les cookies rotatés (REMEMBERME prolongé)
    _save_rotated_cookies(s)

    tables = _extract_tables(r.text)
    if len(tables) < 2:
        return _fail_ts(f"format de page inattendu ({len(tables)} tableaux trouvés)")

    # LES DEUX TABLEAUX SE RECONNAISSENT A LEURS COLONNES, pas a leur rang :
    # une table ajoutee a la page decalait tables[1] et faisait lire les
    # performances dans autre chose. On garde le rang comme dernier recours,
    # pour ne rien casser si les en-tetes disparaissent.
    _COLS_LOG = (("fan",), ("montant net", "montant", "net", "amount"))
    i_log = _table_par_entetes(tables, *_COLS_LOG)

    # LES TABLEAUX PAR CHATTEUR : ceux qui portent un chatteur ET un montant,
    # mais PAS de colonne « Fan » (sinon on prendrait le log lui-meme).
    #
    # Il y en a PLUSIEURS : depuis la refonte, MyPuls sort un tableau PAR
    # DEVISE (« EUR · 34 chatteurs classes », puis un bloc USD). C'est une
    # bonne nouvelle -- l'ancienne colonne « CA Total » empilait les euros MyM
    # et les dollars OnlyFans, ce que ce fichier signalait deja comme un
    # montant « dans aucune devise ». On les lit tous.
    #
    # Un tableau vide est ECARTE : la page garde la coquille de l'ancien
    # tableau de performance (huit en-tetes, une seule colonne, aucune
    # donnee). La prendre pour la source ferait tout tomber a zero.
    i_perfs = [i for i, (ent, lig) in enumerate(tables)
               if i != i_log
               and _colonne(ent, "chatter", "chatteur") >= 0
               and _colonne(ent, "montant net", "ca total", "montant") >= 0
               and _largeur(lig) >= 3]
    entetes_manquants = (i_log < 0 or not i_perfs)
    if i_log < 0:
        i_log = 0
    if not i_perfs:
        i_perfs = [1] if len(tables) > 1 else [0]
    i_perf = i_perfs[0]

    e_log = tables[i_log][0]
    # Table du log : Créateur | User (chatter) | Fan | Montant net | Devise |
    #                Type | Date | Contexte | Action
    c_creator = _colonne(e_log, "createur", "creator", "modele", "model")
    c_chatter = _colonne(e_log, "user", "chatter", "chatteur", "utilisateur")
    c_fan = _colonne(e_log, "fan", "client")
    c_amount = _colonne(e_log, "montant net", "montant", "net", "amount")
    c_cur = _colonne(e_log, "devise", "currency")
    c_type = _colonne(e_log, "type", "categorie")
    c_date = _colonne(e_log, "date")
    c_ctx = _colonne(e_log, "contexte", "context")
    # Repli sur les positions HISTORIQUES quand un en-tete manque : mieux vaut
    # l'ancienne lecture que rien. Les colonnes reellement introuvables sont
    # comptees plus bas — c'est ce compte qui doit alerter, pas un CA a zero.
    # Un index tire des en-tetes mais introuvable dans les lignes ne vaut
    # rien : on le traite comme absent, pour qu'il tombe sur le repli et soit
    # COMPTE, au lieu de rendre une case vide a chaque ligne.
    _lg = _largeur(tables[i_log][1])
    if _lg:
        c_creator, c_chatter, c_fan, c_amount, c_cur, c_type, c_date, c_ctx = [
            (i if i < _lg else -1) for i in
            (c_creator, c_chatter, c_fan, c_amount, c_cur, c_type, c_date, c_ctx)]
    _defauts_log = {"creator": 0, "chatter": 1, "fan": 2, "amount": 3,
                    "cur": 4, "type": 5, "date": 6, "ctx": 7}
    colonnes_log_manquantes = [n for n, i in (
        ("createur", c_creator), ("chatteur", c_chatter), ("fan", c_fan),
        ("montant", c_amount), ("devise", c_cur), ("type", c_type),
        ("date", c_date)) if i < 0]
    if c_creator < 0: c_creator = _defauts_log["creator"]
    if c_chatter < 0: c_chatter = _defauts_log["chatter"]
    if c_fan < 0: c_fan = _defauts_log["fan"]
    if c_amount < 0: c_amount = _defauts_log["amount"]
    if c_cur < 0: c_cur = _defauts_log["cur"]
    if c_type < 0: c_type = _defauts_log["type"]
    if c_date < 0: c_date = _defauts_log["date"]
    if c_ctx < 0: c_ctx = _defauts_log["ctx"]

    transactions: List[Dict[str, Any]] = []
    # Lignes du tableau qu'on n'a pas su lire (moins de colonnes que prevu).
    # Avant, elles disparaissaient en silence : une vente ecartee ici
    # n'apparaissait plus nulle part, et rien ne le signalait.
    lignes_illisibles = 0
    # Cases « Montant net » qui portent un chiffre mais qu'on n'a pas su lire :
    # elles valent 0.0, ce qui se confond avec une vente a zero. On les compte,
    # sinon le seul symptome est un CA trop bas que rien n'explique.
    montants_illisibles = 0
    _mini = max(c_creator, c_chatter, c_fan, c_amount, c_date) + 1
    for row in tables[i_log][1]:
        if len(row) < _mini:
            if any((c or "").strip() for c in row):
                lignes_illisibles += 1
            continue
        if _montant_illisible(_cellule(row, c_amount)):
            montants_illisibles += 1
        transactions.append({
            "creator": _cellule(row, c_creator),
            "chatter": _cellule(row, c_chatter),
            "fan": _cellule(row, c_fan),
            "amount": _parse_amount(_cellule(row, c_amount)),
            "currency": _cellule(row, c_cur, "EUR") or "EUR",
            "type": _cellule(row, c_type),
            "date": _cellule(row, c_date),
            "context": _cellule(row, c_ctx),
        })

    # Table 1 = chatter performance
    # Headers: Chatter | Présence | Réactivité | Proposé | Vendu | Taux conv. | CA PPV | CA Tips | CA Total
    # Meme regle que le registre des ventes, definie a un seul endroit.
    # Import local : ventes_export n'a pas a etre charge pour le reste.
    try:
        from ventes_export import est_non_attribue as _est_non_attribue
    except Exception:                       # module absent : on ne marque rien
        def _est_non_attribue(_n):
            return False

    # LES CHATTEURS, DEUX FORMES POSSIBLES.
    #
    # Nouvelle (05/09/2026) : « # | Chatter | Ventes | Medias prives |
    # Pourboires | Montant net | Periode prec. | Evolution | Rang », un
    # tableau par devise.
    # Ancienne : « Chatter | Presence | Reactivite | Propose | Vendu |
    # Taux conv. | CA PPV | CA Tips | CA Total ».
    #
    # ATTENTION AU CHANGEMENT DE NATURE. Dans la nouvelle, « Medias prives »
    # et « Pourboires » sont des COMPTES (12 medias, 21 pourboires), pas des
    # euros. Les brancher sur ca_ppv / ca_tips afficherait « 21 € » pour 21
    # pourboires : un chiffre faux qui a l'air vrai. Les montants par famille
    # sont donc recalcules depuis le LOG, qui porte le type de chaque vente.
    chatters: List[Dict[str, Any]] = []
    chatters_illisibles = 0
    colonnes_perf_manquantes: List[str] = []
    _par_nom: Dict[str, Dict[str, Any]] = {}
    _ordre: List[str] = []

    for _ip in i_perfs:
        e_perf, l_perf = tables[_ip][0], tables[_ip][1]
        largeur = _largeur(l_perf)
        p_name = _colonne(e_perf, "chatter", "chatteur", "user", "utilisateur")
        p_tot = _colonne(e_perf, "montant net", "ca total")
        p_nb_ventes = _colonne(e_perf, "ventes", "sales")
        p_nb_ppv = _colonne(e_perf, "medias prives", "media prive", "ppv")
        p_nb_tips = _colonne(e_perf, "pourboires", "tips")
        # Les colonnes de l'ANCIENNE forme : absentes de la nouvelle, et ce
        # n'est pas une anomalie -- elles valent alors vide, jamais un chiffre
        # invente.
        p_pres = _colonne(e_perf, "presence")
        p_reac = _colonne(e_perf, "reactivite", "reactivity")
        p_prop = _colonne(e_perf, "propose", "proposed")
        p_vend = _colonne(e_perf, "vendu", "sold")
        p_conv = _colonne(e_perf, "taux conv", "conversion")
        p_ppv_eur = _colonne(e_perf, "ca ppv")
        p_tips_eur = _colonne(e_perf, "ca tips")
        if largeur:
            (p_name, p_tot, p_nb_ventes, p_nb_ppv, p_nb_tips, p_pres, p_reac,
             p_prop, p_vend, p_conv, p_ppv_eur, p_tips_eur) = [
                (x if x < largeur else -1) for x in
                (p_name, p_tot, p_nb_ventes, p_nb_ppv, p_nb_tips, p_pres,
                 p_reac, p_prop, p_vend, p_conv, p_ppv_eur, p_tips_eur)]
        for nom, idx in (("chatteur", p_name), ("montant net", p_tot)):
            if idx < 0 and nom not in colonnes_perf_manquantes:
                colonnes_perf_manquantes.append(nom)
        if p_name < 0 or p_tot < 0:
            continue                        # ce tableau ne dit rien d'utile

        for row in l_perf:
            if len(row) <= max(p_name, p_tot):
                if any((c or "").strip() for c in row):
                    chatters_illisibles += 1
                continue
            nom = _cellule(row, p_name).strip()
            if not nom:
                continue
            cle = nom.lower()
            c = _par_nom.get(cle)
            if c is None:
                # « Indetermine (Creatrice) » n'est pas quelqu'un : MyPuls met
                # ce libelle quand la vente n'est rattachee a aucun chatteur.
                # On le MARQUE sans le retirer — l'argent a bien ete encaisse,
                # il doit rester dans le CA ; c'est la PART A PAYER qui doit
                # l'ignorer.
                c = {"non_attribue": _est_non_attribue(nom), "name": nom,
                     "presence": "", "reactivity": "", "proposed": 0,
                     "sold": 0, "conv_rate": "",
                     "ca_ppv": 0.0, "ca_tips": 0.0, "ca_total": 0.0,
                     "nb_ventes": 0, "nb_medias_prives": 0, "nb_pourboires": 0}
                _par_nom[cle] = c
                _ordre.append(cle)
            # Le montant s'ADDITIONNE entre les tableaux de devise : la
            # ventilation propre vient de ca_eur / ca_usd, poses plus bas
            # depuis le log.
            c["ca_total"] += _parse_amount(_cellule(row, p_tot))
            for champ, idx in (("nb_ventes", p_nb_ventes),
                               ("nb_medias_prives", p_nb_ppv),
                               ("nb_pourboires", p_nb_tips)):
                if idx >= 0:
                    c[champ] += _premier_nombre(_cellule(row, idx))
            for champ, idx in (("presence", p_pres), ("reactivity", p_reac),
                               ("conv_rate", p_conv)):
                if idx >= 0 and not c[champ]:
                    c[champ] = _cellule(row, idx)
            for champ, idx in (("proposed", p_prop), ("sold", p_vend)):
                if idx >= 0:
                    c[champ] += _parse_amount(_cellule(row, idx)) or 0
            # Ancienne forme : les montants par famille etaient donnes.
            if p_ppv_eur >= 0:
                c["ca_ppv"] += _parse_amount(_cellule(row, p_ppv_eur))
            if p_tips_eur >= 0:
                c["ca_tips"] += _parse_amount(_cellule(row, p_tips_eur))

    chatters = [_par_nom[k] for k in _ordre]

    # LES MONTANTS PAR FAMILLE VIENNENT DU LOG quand la page ne les donne
    # plus. Le log porte le type de chaque vente (« Media prive »,
    # « Pourboires »...) et categorie_transaction sait le classer -- c'est la
    # meme regle que partout ailleurs, pas une seconde definition.
    if not any(c["ca_ppv"] or c["ca_tips"] for c in chatters):
        _fam: Dict[str, Dict[str, float]] = {}
        for t in transactions:
            cle = (t.get("chatter") or "").strip().lower()
            if not cle:
                continue
            f = categorie_transaction(t.get("type"))
            d = _fam.setdefault(cle, {"Messages": 0.0, "Tips": 0.0})
            if f in d:
                d[f] += float(t.get("amount") or 0)
        for c in chatters:
            d = _fam.get((c["name"] or "").strip().lower())
            if d:
                c["ca_ppv"] = round(d["Messages"], 2)
                c["ca_tips"] = round(d["Tips"], 2)


    # Ce que la lecture a laisse de cote : sans ca, un ecart entre le CA
    # affiche et la somme des ventes n'a aucune explication consultable.
    _sans_nom = [t for t in transactions if not (t.get("chatter") or "").strip()]
    diagnostic = {
        # CE QUE MYPULS A ENVOYE, mot pour mot. C'est ce qui manquait le
        # 05/09 : le CA etait a zero et rien ne permettait de voir que les
        # colonnes avaient bouge. Une capture d'ecran de moins a demander.
        # D'OU VIENT LE CHIFFRE. Deux chemins mènent ici, l'API et le
        # scraping ; sans ce mot, on ne sait pas lequel a parlé.
        "source": "scraping",
        "entetes_log": list(tables[i_log][0] or []),
        "entetes_perf": list(tables[i_perf][0] or []),
        # Un tableau par devise depuis la refonte : on dit combien on en a
        # lu, sinon « 34 chatteurs classes » cote MyPuls et 34 chez nous
        # peuvent cacher un bloc USD entier laisse de cote.
        "tables_chatteurs": list(i_perfs),
        "colonnes_manquantes": colonnes_log_manquantes + colonnes_perf_manquantes,
        "tables_reconnues": not entetes_manquants,
        "nb_tables": len(tables),
        "lignes_illisibles": lignes_illisibles,
        "montants_illisibles": montants_illisibles,
        "chatters_illisibles": chatters_illisibles,
        "ventes_lues": len(transactions),
        "ventes_sans_chatteur": len(_sans_nom),
        "montant_sans_chatteur": round(sum(t.get("amount") or 0 for t in _sans_nom), 2),
    }

    _res = _assembler_stats(transactions, chatters, start_date, end_date,
                            diagnostic)
    # Mettre en cache pour accélérer les prochains chargements
    _STATS_CACHE[cache_key] = {"ts": int(_t.time()), "data": _res}
    return _res


def invalidate_cache():
    """Vide le cache (utile après update du mapping chatter, etc.)."""
    _STATS_CACHE.clear()


# ============ Factures du CRM (onglet Factures & Paiements de /profil) ============

_INVOICES_CACHE: Dict[str, Any] = {}


def fetch_invoices(use_cache: bool = True) -> Dict[str, Any]:
    """Factures & Paiements du CRM MyPuls (ce que MyPuls facture à l'agence).

    Scrape /profil (onglet #tab-invoices, présent dans le HTML de la page) et
    parse la table Date | Compte Créateur | N° facture | Montant | Statut.
    Cache mémoire 5 min.

    Retourne : {ok, invoices: [{date, date_iso, creator, number, amount, status}]}
    """
    import time as _t
    if use_cache and _INVOICES_CACHE and (_t.time() - _INVOICES_CACHE.get("ts", 0)) < 300:
        return _INVOICES_CACHE["data"]
    s = _make_session()
    if s is None:
        return {"ok": False, "error": "Cookies MyPuls non configurés"}
    # Les factures sont sur un endpoint DÉDIÉ (/profil/invoices), pas dans /profil
    # (chargé en AJAX). Confirmé via HAR 09/07 : table complète, non paginée.
    try:
        r = s.get(f"{BASE_URL}/profil/invoices", timeout=TIMEOUT, allow_redirects=True)
    except Exception as e:
        return {"ok": False, "error": f"Erreur réseau : {e}"}
    if r.status_code != 200 or _detect_login_redirect(r.text):
        return {"ok": False, "error": "Cookies expirés — reconnecte-toi sur MyPuls"}
    _save_rotated_cookies(s)

    invoices: List[Dict[str, Any]] = []
    # Lignes illisibles : comptees, sinon le total de la
    # Facture baisse sans que rien ne le dise.
    ecartees = 0
    for headers, rows in _extract_tables(r.text):
        # la table des factures est celle dont un entête contient "facture"
        if not any("facture" in (h or "").lower() for h in headers):
            continue
        # Les colonnes se repèrent à leur ENTÊTE, pas à leur rang : MyPuls a
        # échangé « Statut » et « Montant » (vu le 04/12/2026). Le montant se
        # lisait alors dans « Payée » et valait 0 : la ligne « Frais CRM
        # MyPuls » de la Facture affichait 0 $ sans une erreur.
        ent = [(h or "").strip().lower() for h in headers]

        def _col(mot: str, defaut: int) -> int:
            return next((i for i, h in enumerate(ent) if mot in h), defaut)

        i_date, i_crea, i_num = _col("date", 0), _col("compte", 1), _col("facture", 2)
        i_mont, i_stat = _col("montant", 3), _col("statut", 4)
        besoin = max(i_date, i_crea, i_num, i_mont, i_stat) + 1
        for row in rows:
            if len(row) < besoin:
                if any((c or "").strip() for c in row):
                    ecartees += 1
                continue
            d = (row[i_date] or "").strip()  # "07/07/2026 15:17"
            iso = ""
            try:
                parts = d.split(" ")[0].split("/")
                if len(parts) == 3:
                    iso = f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
            except Exception:
                pass
            montant = str(row[i_mont] or "")
            # Assez de colonnes, mais une date ou un montant qui ne se lit pas :
            # la facture manque au total tout autant (Statut et Montant echanges,
            # 04/12/2026). Un vrai « 0,00 » n'est pas compte.
            if not iso or (not _parse_amount(montant)
                           and (re.search(r"[1-9]", montant) or not re.search(r"\d", montant))):
                ecartees += 1
            invoices.append({
                "date": d,
                "date_iso": iso,
                "creator": row[i_crea],
                "number": row[i_num],
                "amount": _parse_amount(row[i_mont]),
                "status": row[i_stat],
            })
    if not invoices:
        return {"ok": False, "error": "Tableau des factures introuvable sur /profil"}
    if ecartees:
        print(f"[mypuls] factures : {ecartees} ligne(s) illisible(s), total peut-etre trop bas", flush=True)
    result = {"ok": True, "invoices": invoices, "ecartees": ecartees}
    _INVOICES_CACHE["ts"] = int(_t.time())
    _INVOICES_CACHE["data"] = result
    return result


# ============ Métadonnées par chatteur (commission % + screenshot crypto) ============

# Commission par défaut (base) appliquée à un chatteur jamais configuré.
# Les chatteurs avec un % explicitement enregistré gardent leur valeur.
DEFAULT_COMMISSION_PCT = 14.0


def _load_chatters() -> dict:
    if not CHATTERS_FILE.exists():
        return {}
    try:
        return json.loads(CHATTERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


# Un seul « lire, modifier, ecrire » a la fois sur les fiches des chatteurs.
# Chaque reglage relit tout le fichier et le reecrit en entier : deux qui se
# croisaient, et la coche « paye » de l'un effacait le % de l'autre. La page de
# paie ecrit aussi toute seule (photos Discord), juste apres son ouverture.
_CHATTERS_VERROU = _th.RLock()


def _fiches_sous_verrou(f):
    """Le reglage tient le verrou de sa lecture a son ecriture."""
    @functools.wraps(f)
    def tenu(*a, **k):
        with _CHATTERS_VERROU:
            return f(*a, **k)
    return tenu


def _save_chatters(data: dict):
    """Leve OSError si rien n'est ecrit : safe_json rend False sans lever, et la
    page affichait « paye » alors que rien n'etait sur le disque."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not _ecrire_fiches(data):
        raise OSError(f"{CHATTERS_FILE.name} non écrit : rien n'est enregistré")


def _ecrire_fiches(data: dict) -> bool:
    # Le patch local chatter-crypto-display (VPS) s'accroche a la ligne qui
    # suit et aux deux lignes vides d'apres : la changer le ferait tomber, et
    # des adresses de paiement repasseraient « a renseigner ».
    return \
    safe_json.write_text(CHATTERS_FILE, json.dumps(data, indent=2, ensure_ascii=False))


def get_chatter_meta(name: str) -> dict:
    """Retourne {commission_pct, crypto_file, crypto_type, crypto_network, crypto_address, paid_periods}."""
    data = _load_chatters()
    key = (name or "").strip().lower()
    meta = data.get(key, {})
    return {
        "commission_pct": float(meta.get("commission_pct", DEFAULT_COMMISSION_PCT)),
        "crypto_file": meta.get("crypto_file"),
        "crypto_type": meta.get("crypto_type", ""),  # USDC | ETH | SOL | TRX
        "crypto_network": meta.get("crypto_network", ""),  # ERC20 | TRC20 | SPL | etc.
        "crypto_address": meta.get("crypto_address", ""),
        # Periodes ou ce chatteur a deja ete paye (liste de strings "YYYY-MM-DD_YYYY-MM-DD")
        "paid_periods": list(meta.get("paid_periods") or []),
    }


def _period_bounds(pid: str):
    """('2026-07-01_2026-07-15') -> (debut, fin) ou None."""
    try:
        a, b = str(pid or "").split("_", 1)
        if len(a) == 10 and len(b) == 10:
            return a, b
    except Exception:
        pass
    return None


def is_chatter_paid(name: str, period_id: str) -> bool:
    """True si le chatteur a été marqué payé pour cette période.

    La case était mémorisée sur la plage de dates EXACTE : changer de préréglage
    (7 j / 30 j / quinzaine) la faisait disparaître alors que la personne avait
    bien été payée. On considère donc aussi comme payée toute plage INCLUSE dans
    une période déjà réglée.
    """
    if not period_id:
        return False
    meta = get_chatter_meta(name)
    paid = meta.get("paid_periods", []) or []
    if period_id in paid:
        return True
    cur = _period_bounds(period_id)
    if not cur:
        return False
    for p in paid:
        b = _period_bounds(p)
        if b and b[0] <= cur[0] and cur[1] <= b[1]:
            return True          # plage affichée incluse dans une période payée
    return False


@_fiches_sous_verrou
def set_chatter_paid(name: str, period_id: str, paid: bool) -> bool:
    """Marque/demarque un chatteur paye pour une periode donnee.
    period_id format : 'YYYY-MM-DD_YYYY-MM-DD' (start_end)."""
    if not name or not period_id:
        return False
    data = _load_chatters()
    key = (name or "").strip().lower()
    if key not in data:
        data[key] = {}
    periods = list(data[key].get("paid_periods") or [])
    if paid:
        if period_id not in periods:
            periods.append(period_id)
    else:
        periods = [p for p in periods if p != period_id]
    data[key]["paid_periods"] = periods
    data[key]["original_name"] = name
    _save_chatters(data)
    return True


# Mapping réseau (asset) -> liste de blockchains supportées
CRYPTO_NETWORKS = {
    "USDC": ["Ethereum", "Tron", "Solana", "BSC", "Polygon", "Arbitrum", "Optimism", "Base"],
    "ETH": ["Ethereum", "Arbitrum", "Optimism", "Base", "BSC", "Polygon", "Solana"],
    "SOL": ["Solana", "Ethereum", "BSC"],
    "TRX": ["Tron"],
}

# Mobile money. Proprietaire, 17/12/2026 : des chatteurs de Madagascar et du
# Benin ne prennent pas la paie en crypto mais sur leur telephone (MoMo,
# envoye par TapTap Send). Range dans les MEMES champs que la crypto — ce
# type, l'operateur a la place de la blockchain, le numero a la place de
# l'adresse — et pas dans un second jeu de cles : tout ce qui lit deja une
# adresse de paiement (page, managers, patch chatter-crypto-display du
# serveur) le voit sans rien changer. Un second chemin aurait laisse ces
# chatteurs « a renseigner » partout ou on l'aurait oublie.
MOBILE_MONEY = "MOMO"
CRYPTO_NETWORKS[MOBILE_MONEY] = ["MVola", "Orange Money", "Airtel Money",        # Madagascar
                                 "MTN MoMo", "Moov Money", "Celtiis Cash",       # Benin
                                 "Wave", "Autre"]
# Ce que l'ecran ecrit a la place du code (les cryptos s'ecrivent telles quelles).
PAIEMENT_LIBELLES = {MOBILE_MONEY: "Mobile money"}
CRYPTO_TYPES = list(CRYPTO_NETWORKS.keys())


def erreur_paiement(crypto_type: str, address: str) -> str:
    """Chaine vide si l'adresse va avec le moyen de paiement, sinon la raison du refus.

    Sans ca, une adresse crypto collee avec « Mobile money » choisi (ou
    l'inverse) s'enregistrait telle quelle, et l'erreur ne se voyait qu'au
    moment de payer. Un numero : des chiffres, avec + espaces . - ( ) admis.
    """
    t = (crypto_type or "").strip().upper()
    a = (address or "").strip()
    if not a:
        return ""
    numero = all(ch.isdigit() or ch in "+ .-()" for ch in a)
    chiffres = sum(ch.isdigit() for ch in a)
    if t == MOBILE_MONEY:
        if not numero or not 6 <= chiffres <= 15:
            return "Numéro de mobile money illisible (attendu : des chiffres, ex. +261 34 12 345 67)"
    elif t and numero and chiffres <= 15:
        return "Ceci ressemble à un numéro de téléphone : choisis « Mobile money »"
    return ""


@_fiches_sous_verrou
def set_crypto_address(name: str, crypto_type: str, network: str, address: str):
    """Met à jour les infos crypto (type, réseau, adresse) d'un chatteur."""
    data = _load_chatters()
    key = (name or "").strip().lower()
    if key not in data:
        data[key] = {}
    data[key]["crypto_type"] = (crypto_type or "").strip().upper()
    data[key]["crypto_network"] = (network or "").strip()
    data[key]["crypto_address"] = (address or "").strip()
    data[key]["original_name"] = name
    _save_chatters(data)


def get_chatter_discord(name: str) -> str:
    """Le pseudo Discord relie a ce chatteur ("" tant que personne ne l'a relie).

    UNE FONCTION A PART, et pas une cle de plus dans get_chatter_meta : un
    patch local du serveur (chatter-crypto-display, /root/vabot-patches)
    s'accroche aux lignes de ce dictionnaire. Y ajouter une cle l'a fait
    tomber a la mise en ligne du 18/11/2026 — les adresses crypto rangees sous
    l'ancien nom des chatteurs n'etaient plus retrouvees, et la page de paie
    les affichait « a renseigner ». Ne pas toucher a ce dictionnaire sans
    verifier que ce patch s'applique encore (`git apply --check`).
    """
    meta = _load_chatters().get((name or "").strip().lower(), {})
    return str(meta.get("discord") or "") if isinstance(meta, dict) else ""


def get_chatter_discord_fiche(name: str) -> dict:
    """{discord, avatar, nom, maj} : le Discord relie et ce qu'on en a retenu.

    `avatar` et `nom` sont ceux lus chez Discord a la derniere verification
    (`maj`, en secondes). Ils servent quand le chatteur est relie par son
    IDENTIFIANT et qu'aucun bot ne partage de serveur avec lui : la page ne
    peut alors pas le retrouver en memoire, et elle ne doit pas interroger
    Discord a chaque affichage.
    """
    meta = _load_chatters().get((name or "").strip().lower(), {})
    if not isinstance(meta, dict):
        meta = {}
    return {"discord": str(meta.get("discord") or ""),
            "avatar": str(meta.get("discord_avatar") or ""),
            "nom": str(meta.get("discord_nom") or ""),
            "maj": float(meta.get("discord_maj") or 0)}


def discords_relies() -> dict:
    """{Discord relie (pseudo ou identifiant): nom retenu chez Discord} pour
    toutes les fiches de la paie qui en portent un.

    C'est LA liste des liens chatteur -> Discord que le proprietaire a faits
    lui-meme. Le planning des chatteurs la reprend (planning_roles, regle 7)
    au lieu de faire ressaisir les memes pseudos a ses managers — qui, le
    19/11/2026, en avaient mis 9 sur la mauvaise ligne. Rien d'autre de la
    fiche ne sort d'ici (ni compte, ni adresse de paiement).
    """
    return {str(f["discord"]): str(f.get("discord_nom") or "")
            for f in _load_chatters().values() if isinstance(f, dict) and f.get("discord")}


@_fiches_sous_verrou
def set_discord(name: str, pseudo: str, avatar: str = None, nom: str = None) -> str:
    """Relie (ou delie, avec "") le Discord d'un chatteur. Rend ce qui est garde.

    `pseudo` : son pseudo, ou son identifiant (les chiffres de « Copier
    l'identifiant »). `avatar` / `nom` : ce que Discord a rendu pour lui, s'il
    a ete retrouve ; None laisse ce qui etait retenu pour le MEME Discord.

    LE LIEN VIT SUR LA FICHE DU CHATTEUR, pas dans le planning. Les deux listes
    ne portent pas les memes noms : MyPuls dit « Skurt », le planning dit
    « Jerry » pour la meme personne (constate le 18/11/2026). Passer par le
    planning aurait rattache des photos a la mauvaise ligne.
    """
    import time as _t
    pseudo = str(pseudo or "").strip().lstrip("@").strip().lower()[:40]
    data = _load_chatters()
    key = (name or "").strip().lower()
    if not key:
        return ""
    if key not in data:
        data[key] = {}
    fiche = data[key]
    avant = dict(fiche)
    if not pseudo or fiche.get("discord") != pseudo:
        # Un autre Discord (ou plus aucun) : la photo retenue n'est plus la sienne.
        for cle in ("discord_avatar", "discord_nom", "discord_maj"):
            fiche.pop(cle, None)
    if pseudo:
        fiche["discord"] = pseudo
        if avatar is not None or nom is not None:
            fiche["discord_avatar"] = str(avatar or "")
            fiche["discord_nom"] = str(nom or "")
            fiche["discord_maj"] = _t.time()
    else:
        fiche.pop("discord", None)
    fiche["original_name"] = name
    if fiche != avant:              # rien de neuf : pas de reecriture
        _save_chatters(data)
    return pseudo


@_fiches_sous_verrou
def set_commission_pct(name: str, pct: float):
    data = _load_chatters()
    key = (name or "").strip().lower()
    if key not in data:
        data[key] = {}
    # Clamp 0..100
    p = max(0.0, min(100.0, float(pct)))
    data[key]["commission_pct"] = p
    data[key]["original_name"] = name
    _save_chatters(data)


def set_crypto_file(name: str, filename: str):
    data = _load_chatters()
    key = (name or "").strip().lower()
    if key not in data:
        data[key] = {}
    data[key]["crypto_file"] = filename
    data[key]["original_name"] = name
    _save_chatters(data)


# Pas de @ au-dessus de set_crypto_file : le meme patch local s'accroche a la
# ligne vide qui la precede.
set_crypto_file = _fiches_sous_verrou(set_crypto_file)


def crypto_path_for(name: str) -> Optional[Path]:
    """Retourne le path local du screenshot crypto, ou None."""
    meta = get_chatter_meta(name)
    fn = meta.get("crypto_file")
    if not fn:
        return None
    p = CRYPTO_DIR / fn
    return p if p.exists() else None


def save_crypto_screenshot(name: str, file_bytes: bytes, original_filename: str) -> str:
    """Sauvegarde un fichier crypto pour un chatteur. Retourne le nom de fichier final."""
    CRYPTO_DIR.mkdir(parents=True, exist_ok=True)
    # Slugify name + détecter extension
    import re as _re
    slug = _re.sub(r"[^a-z0-9_-]", "_", name.lower().strip())[:40]
    ext = ""
    if "." in original_filename:
        ext = "." + original_filename.rsplit(".", 1)[-1].lower()[:5]
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        ext = ".png"
    filename = f"{slug}{ext}"
    target = CRYPTO_DIR / filename
    target.write_bytes(file_bytes)
    set_crypto_file(name, filename)
    return filename


# ============ Taux de change EUR -> USD ============

def get_eur_usd_rate(force_refresh: bool = False) -> Dict[str, Any]:
    """Retourne le taux EUR -> USD avec cache 24h.

    Source : api.frankfurter.dev (taux officiels BCE, gratuit, sans clé).
    Retourne : {rate: float, date: str, cached_age_h: float, source: str}
    """
    cfg = load_config()
    import time as _t
    cache_rate = cfg.get("eur_usd_rate")
    cache_ts = cfg.get("eur_usd_ts", 0)
    cache_date = cfg.get("eur_usd_date", "?")
    age_h = (_t.time() - cache_ts) / 3600 if cache_ts else 999

    if not force_refresh and cache_rate and age_h < 24:
        return {
            "rate": float(cache_rate),
            "date": cache_date,
            "cached_age_h": age_h,
            "source": "cache",
        }

    # Refresh depuis API
    try:
        r = requests.get(
            "https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD",
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            rate = float(data["rates"]["USD"])
            cfg["eur_usd_rate"] = rate
            cfg["eur_usd_ts"] = int(_t.time())
            cfg["eur_usd_date"] = data.get("date", "?")
            save_config(cfg)
            return {
                "rate": rate,
                "date": data.get("date", "?"),
                "cached_age_h": 0,
                "source": "api",
            }
    except Exception:
        pass

    # Fallback : utiliser le cache même si vieux
    if cache_rate:
        return {
            "rate": float(cache_rate),
            "date": cache_date,
            "cached_age_h": age_h,
            "source": "stale_cache",
        }
    # Pas de cache, pas d'API → fallback 1.1
    return {"rate": 1.10, "date": "?", "cached_age_h": 999, "source": "fallback"}


def get_eur_usd_rate_for_date(iso_date: str) -> Dict[str, Any]:
    """Taux EUR->USD BCE HISTORIQUE pour une date (mois clos). Immuable -> caché
    à vie par date dans config['eur_usd_hist']. Sert à figer un mois clos sur SON
    taux d'époque et non sur le 'latest' du jour de consultation.
    Retourne {rate, date, source} ; source in {api, cache, error}.
    (Frankfurter renvoie le dernier jour ouvré si la date tombe un week-end.)"""
    cfg = load_config()
    hist = cfg.get("eur_usd_hist") or {}
    if iso_date in hist:
        try:
            v = float(hist[iso_date])
            if v > 0:
                return {"rate": v, "date": iso_date, "source": "cache"}
        except Exception:
            pass
    try:
        r = requests.get(
            f"https://api.frankfurter.dev/v1/{iso_date}?base=EUR&symbols=USD",
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            rate = float(data["rates"]["USD"])
            if rate > 0:
                hist[iso_date] = rate
                cfg["eur_usd_hist"] = hist
                save_config(cfg)
                return {"rate": rate, "date": data.get("date", iso_date), "source": "api"}
    except Exception:
        pass
    return {"rate": 0.0, "date": iso_date, "source": "error"}


@_fiches_sous_verrou
def delete_crypto_file(name: str) -> bool:
    p = crypto_path_for(name)
    if p:
        try:
            p.unlink()
        except Exception:
            pass
    data = _load_chatters()
    key = (name or "").strip().lower()
    if key in data and "crypto_file" in data[key]:
        del data[key]["crypto_file"]
        _save_chatters(data)
        return True
    return False


CREATOR_ORDER_FILE = DATA_DIR / "mypuls_creator_order.json"


def load_creator_order() -> List[int]:
    """Liste des creator IDs dans l ordre choisi par l user. [] si jamais reorder."""
    if not CREATOR_ORDER_FILE.exists():
        return []
    try:
        data = json.loads(CREATOR_ORDER_FILE.read_text(encoding="utf-8"))
        return [int(x) for x in data if isinstance(x, (int, str)) and str(x).isdigit()]
    except Exception:
        return []


def save_creator_order(creator_ids: List[int]):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(CREATOR_ORDER_FILE, json.dumps([int(x) for x in creator_ids], indent=2))


def list_creators(force_refresh: bool = False) -> Dict[str, Any]:
    """Liste les créateurs gérés avec leur ID MyPuls.

    Scrape /creators et extrait les paires (name -> id) en splittant le HTML
    par carte <div class="creator-card"...>. Pour chaque carte :
    - name = contenu du <h5 class="...fw-bold">NAME</h5>
    - id   = premier ID trouvé via /creator/<id>/, /switch-creator/<id>,
             ou data-creator-id="<id>" dans la même carte.

    Robuste pour les createurs sans image avatar (rendu en initiale dans un
    <div class="c-avatar">) - l ancienne version regex sur img alt= les ratait.

    Cache 1h dans data/mypuls_cookies.json.
    Retourne : {ok, creators: {name: id_int}, error}
    """
    cfg = load_config()
    import time as _t
    cache = cfg.get("creators_cache", {})
    cache_ts = cfg.get("creators_cache_ts", 0)
    # TTL court (5min) - les ajouts/changements de createurs sont rares mais
    # un cache trop long masque les fixes de parser (ex: Kiara qui n etait
    # pas detectee avant)
    if not force_refresh and cache and (_t.time() - cache_ts) < 300:
        return {"ok": True, "creators": cache}

    # CACHE NÉGATIF (mémoire, 60 s) : list_creators est appelé par ~6 rendus du
    # chargement de page. Sans lui, cookies morts = chaque GET / re-payait un
    # scrape de 30 s (TIMEOUT) -> les gros pics de lenteur constatés.
    _neg = getattr(list_creators, "_neg", None)
    if not force_refresh and _neg and (_t.time() - _neg[0]) < 60:
        return _neg[1]

    def _fail(err: str) -> Dict[str, Any]:
        out = {"ok": False, "error": err}
        if cache:
            out["creators"] = cache      # on ressert le dernier bon état connu
        list_creators._neg = (_t.time(), out)
        return out

    s = _make_session()
    if s is None:
        return _fail("Cookies non configurés")
    try:
        r = s.get(f"{BASE_URL}/creators", timeout=TIMEOUT)
    except Exception as e:
        return _fail(f"Erreur réseau : {e}")
    if r.status_code != 200 or _detect_login_redirect(r.text):
        return _fail("Cookies expirés")
    list_creators._neg = None

    creators: Dict[str, int] = {}
    chunks = re.split(r'<div\s+class="creator-card', r.text)
    for chunk in chunks[1:]:  # skip preamble avant la 1ere card
        nm = re.search(r'<h5\s+class="[^"]*fw-bold[^"]*">([^<]+)</h5>', chunk)
        if not nm:
            continue
        name = nm.group(1).strip()
        if not name:
            continue
        # Trouve l ID via plusieurs patterns possibles dans la card
        cid = None
        for pat in (
            r'/creator/(\d+)/',
            r'/switch-creator/(\d+)',
            r'data-creator-id="(\d+)"',
        ):
            ids = re.findall(pat, chunk)
            if ids:
                cid = int(ids[0])
                break
        if cid:
            creators[name] = cid

    # Parse à 0 créateur (markup MyPuls changé, page A/B, rendu client…) : NE PAS
    # écraser le cache avec {} — sinon avatars/top-créateurs disparaissent 5 min
    # avec ok=True. On garde le dernier bon cache et on signale l'échec.
    if not creators:
        return {"ok": False, "error": "parser: 0 créateur (markup MyPuls changé ?)",
                "creators": cfg.get("creators_cache", {})}

    # Sauvegarder en cache
    cfg["creators_cache"] = creators
    cfg["creators_cache_ts"] = int(_t.time())
    save_config(cfg)
    return {"ok": True, "creators": creators}


def list_pushs(creator_id: int, max_pages: int = 1, days: int = 0) -> Dict[str, Any]:
    """Liste les push (messages de masse) d'un creator.

    Flux observe : GET /switch-creator/{id}?from=app_pushs (selectionne le creator),
    puis GET /pushs/page/N -> JSON {items:[...], hasMore, page}.
    Chaque item : {id, description, sentAt 'JJ/MM/AAAA HH:MM', types[], price,
    promoPrice, sales, ca, hasMod, medias:[{thumbUrl,...}]}.

    days > 0 : on pagine (dans la limite de max_pages) jusqu'a couvrir `days`
    jours en arriere — les pushs arrivent tries du plus recent au plus ancien,
    donc on s'arrete des qu'une page entiere est plus vieille que la fenetre,
    sans aspirer l'historique complet.

    Retourne {ok, pushs:[{id, description, sentAt, types, price, thumb}]}.
    """
    if not is_configured():
        return {"ok": False, "error": "Cookies MyPuls non configures"}
    s = _make_session()
    if s is None:
        return {"ok": False, "error": "Session MyPuls indisponible"}
    try:
        s.get(f"{BASE_URL}/switch-creator/{int(creator_id)}?from=app_pushs",
              timeout=TIMEOUT, allow_redirects=True)
    except Exception as e:
        return {"ok": False, "error": f"switch-creator: {e}"}
    import datetime as _dt
    cutoff = (_dt.datetime.now() - _dt.timedelta(days=days)) if days > 0 else None
    pushs: List[Dict[str, Any]] = []
    page = 1
    while page <= max(1, max_pages):
        try:
            r = s.get(f"{BASE_URL}/pushs/page/{page}", timeout=TIMEOUT)
        except Exception as e:
            return {"ok": False, "error": f"pushs page {page}: {e}"}
        if r.status_code != 200:
            break
        try:
            j = r.json()
        except Exception:
            break
        items = j.get("items", []) or []
        page_dates = []
        for it in items:
            if not isinstance(it, dict):
                continue
            medias = it.get("medias") or []
            thumb = ""
            if medias and isinstance(medias[0], dict):
                thumb = medias[0].get("thumbUrl") or ""
            pushs.append({
                "id": it.get("id"),
                "description": it.get("description") or "",
                "sentAt": it.get("sentAt") or "",
                "types": it.get("types") or [],
                "price": it.get("price") or 0,
                "thumb": thumb,
            })
            if cutoff is not None:
                try:
                    page_dates.append(_dt.datetime.strptime(
                        (it.get("sentAt") or "").strip(), "%d/%m/%Y %H:%M"))
                except Exception:
                    pass
        if not j.get("hasMore"):
            break
        # Fenetre couverte ? (le PLUS RECENT de la page est deja hors fenetre
        # -> toutes les pages suivantes le seront aussi, tri anti-chronologique)
        if cutoff is not None and page_dates and max(page_dates) < cutoff:
            break
        page += 1
    try:
        _save_rotated_cookies(s)
    except Exception:
        pass
    return {"ok": True, "pushs": pushs}


# ============ File d'attente OnlyFans (via « Accès OnlyFans (Direct) ») ============
#
# MyPuls sert l'interface OnlyFans sous SON domaine : /of/proxy charge le front
# OF, et chaque appel API repart vers mypuls.app/of-nav/api2/v2/... . C'est
# MyPuls qui porte la session OnlyFans et signe les requêtes : nos cookies
# MyPuls (PHPSESSID + REMEMBERME) suffisent, on ne touche JAMAIS à une session
# OnlyFans. Le compte OF servi est celui de la créatrice sélectionnée
# (/switch-creator/{id}), exactement comme pour les pushs MyM.
#
# /schedules rend la FILE D'ATTENTE : messages (type "chat") et posts
# programmés, donc l'avenir uniquement — une plage passée rend une liste vide,
# pas une erreur. `limit` n'est PAS une pagination : limit=5 et limit=100
# rendent la même liste complète de la plage (mesuré le 22/09/2026). Il faut
# l'en-tête Accept: application/json, sinon HTTP 400 « Accept header must be
# application/json ».
#
# Mesure du 22/09/2026 : 6 comptes OF, tous répondent — Amelia 15 messages
# programmés, Julia 14, Lola 14, Jessye 1, Khloe 0, Emy 0. Tous « 2 lists »
# (envoi de masse à des listes) : ce sont les pushs SFS, avec leur lien de
# suivi (https://onlyfans.com/<partenaire>/c<n>).

OF_QUEUE_TZ = "Europe/Paris"
_OF_LINK_RE = re.compile(r"https?://onlyfans\.com/[A-Za-z0-9_.\-]+(?:/c\d+)?")
_OF_MENTION_RE = re.compile(r"@([A-Za-z0-9_.]{2,})")

# ---- « Confirmez votre connexion » : le code par e-mail de MyPuls -----------
#
# Releve sur le serveur le 18/11/2026. Depuis le 17/11 (dernier releve bon a
# 16 h 46 UTC, premier refus a 17 h 16, quatre minutes apres le renouvellement
# du cookie de 17 h 12 qui ouvre une session neuve), MyPuls met sa page
# /securite/verifier (« Confirmez votre connexion » : un code recu par e-mail,
# case « Se souvenir de cet appareil pendant un an ») devant le changement de
# creatrice et devant l'acces OnlyFans :
#   /switch-creator/<id>        -> 302 vers /securite/verifier
#   /of-nav/api2/v2/users/me    -> 401 {"error":"step_up_required",...}
# /profil, lui, repond toujours 200 : Reglages et l'extension Chrome disaient
# « cookie bon », le proprietaire remettait ses cookies pour rien, et chaque
# lecture OnlyFans rendait « HTTP 401 » sans un mot sur la cause. Ce n'est PAS
# un cookie mort : c'est une etape que le navigateur du proprietaire a passee
# et que le site n'a pas passee. D'ou un message a part.
VERIFICATION_MYPULS = ("MyPuls demande un code de confirmation par e-mail "
                       "(« Confirmez votre connexion ») que le site n'a pas saisi")


def verification_demandee(reponse) -> bool:
    """Vrai si cette reponse de MyPuls est sa demande de code par e-mail, et
    pas une panne ni un cookie mort (voir VERIFICATION_MYPULS)."""
    try:
        if "/securite/verifier" in str(getattr(reponse, "url", "") or ""):
            return True
        if getattr(reponse, "status_code", None) in (401, 403):
            return "step_up_required" in str(getattr(reponse, "text", "") or "")[:2000]
    except Exception:
        pass
    return False


def _refus_acces_of(reponse) -> Dict[str, Any]:
    """Pourquoi l'acces OnlyFans de MyPuls n'a pas rendu 200, en clair.

    UN seul endroit le decide, pour la file d'attente et pour les abonnes du
    Setup SFS : `verification` dit a l'appelant que la cause vaut pour TOUTES
    les creatrices (inutile de la repeter quatre fois)."""
    if verification_demandee(reponse):
        noter_verification()
        return {"ok": False, "verification": True, "error": VERIFICATION_MYPULS}
    return {"ok": False, "error": f"accès OF indisponible (HTTP {reponse.status_code})"}


# ---- Saisir ce code pour le site ---------------------------------------------
#
# Le code vaut pour un appareil. Celui que le proprietaire saisit dans son
# Chrome ne sert pas au site, et l'extension ne transmet que le cookie de
# connexion. Le site passe donc l'etape lui-meme, en deux temps demandes depuis
# le dashboard (Reglages > Cookies MyPuls, et les pages Setup SFS) :
#   1. verification_envoyer_code() : POST /securite/verifier/email (_token).
#      MyPuls envoie le code a l'adresse du compte.
#   2. verification_confirmer(code) : POST /securite/verifier (_token, code,
#      trust_device=1 = « Se souvenir de cet appareil pendant un an »).
# Formulaires releves sur la page le 18/11/2026. Ce que MyPuls REPOND a ces deux
# envois n'a pas pu etre releve sans un vrai code : le succes n'est donc jamais
# lu dans la reponse, il est constate — une page que MyPuls fermait s'ouvre.
_VERIF_PAGE = "/securite/verifier"
#: Une page que MyPuls ferme tant que le code n'est pas saisi (relevee le
#: 18/11/2026 : 302 vers /securite/verifier), et qui ne change rien chez lui.
_VERIF_TEMOIN = "/creators"
#: La session qui a demande le code, gardee 20 min : le code se saisit dans
#: CELLE-LA. Entre les deux clics, un renouvellement automatique ou un envoi de
#: l'extension peut ranger une autre session dans le fichier des cookies.
_VERIF_SESSION: Dict[str, Any] = {}
_VERIF_SESSION_S = 20 * 60
_VERIF_ENVOI_MIN_S = 30
_VERIF_VERROU = _th.Lock()
#: Ce que ce processus sait deja du drapeau (None = pas encore regarde) :
#: lever_verification est appelee a chaque lecture OnlyFans reussie, elle ne
#: doit pas relire le fichier des cookies a chaque fois.
_VERIF_VU: Dict[str, Any] = {"demandee": None}


def noter_verification() -> None:
    """MyPuls vient de demander son code. La date du PREMIER constat est
    gardee : Reglages, l'extension et les pages Setup SFS la montrent."""
    if _VERIF_VU["demandee"] is True:
        return
    try:
        import time as _t
        cfg = load_config()
        if not cfg.get("verification_demandee"):
            cfg["verification_demandee"] = int(_t.time())
            save_config(cfg)
        _VERIF_VU["demandee"] = True
    except Exception:
        pass


def lever_verification() -> None:
    """Une page fermee par le code s'est ouverte : il n'est plus demande."""
    if _VERIF_VU["demandee"] is False:
        return
    try:
        cfg = load_config()
        if cfg.pop("verification_demandee", None):
            save_config(cfg)
        _VERIF_VU["demandee"] = False
    except Exception:
        pass


def _jeton_formulaire(page: str, action: str) -> str:
    """Le champ cache `_token` du formulaire qui poste vers `action`. La page
    en porte deux (envoi du code, saisie du code) : chacun a le sien."""
    for f in re.finditer(r"<form\b([^>]*)>(.*?)</form>", page or "", re.S | re.I):
        a = re.search(r"""action=["']([^"']*)["']""", f.group(1), re.I)
        if not a or a.group(1).split("?")[0].rstrip("/") != action:
            continue
        for champ in re.finditer(r"<input\b[^>]*>", f.group(2), re.I):
            if re.search(r"""name=["']_token["']""", champ.group(0), re.I):
                v = re.search(r"""value=["']([^"']*)["']""", champ.group(0), re.I)
                if v:
                    return unescape(v.group(1))
    return ""


def _message_page(page: str) -> str:
    """Ce que MyPuls ecrit dans un bandeau de sa page (« Code invalide »…),
    "" s'il n'y en a pas. Du texte nu, coupe a 200 caracteres."""
    m = re.search(r"""<div\b[^>]*class=["'][^"']*\b(?:alert|invalid-feedback|text-danger)\b[^"']*["'][^>]*>(.*?)</div>""",
                  page or "", re.S | re.I)
    if not m:
        return ""
    texte = _WS_RE.sub(" ", unescape(_HTML_TAG_RE.sub(" ", m.group(1)))).strip()
    return texte[:200]


def _refus_page(page: str) -> str:
    """Le bandeau ROUGE de la page de MyPuls, "" s'il n'y en a pas.

    Releve le 18/11/2026 apres une demande de code : HTTP 200, un renvoi vers
    /securite/verifier?cap=1 et <div class="alert alert-danger …">Vous avez
    demandé trop de codes aujourd'hui. Réessayez demain ou contactez le
    support.</div>. Un refus de MyPuls a donc le meme code HTTP qu'un succes :
    il ne se lit que la."""
    m = re.search(r"""<div\b[^>]*class=["'][^"']*\b(?:alert-danger|alert-warning|invalid-feedback|text-danger)\b[^"']*["'][^>]*>(.*?)</div>""",
                  page or "", re.S | re.I)
    if not m:
        return ""
    return _WS_RE.sub(" ", unescape(_HTML_TAG_RE.sub(" ", m.group(1)))).strip()[:200]


def _session_verification() -> Optional[requests.Session]:
    import time as _t
    s = _VERIF_SESSION.get("s")
    if s is not None and _t.time() - float(_VERIF_SESSION.get("t") or 0) < _VERIF_SESSION_S:
        return s
    s = _make_session()
    if s is not None:
        _VERIF_SESSION.update(s=s, t=_t.time())
    return s


def verification_etat(session: Optional[requests.Session] = None) -> Dict[str, Any]:
    """Ou en est le site : {"etat": "demandee" | "passee" | "cookies" | "panne", "error"}.

    Constate sur une page que MyPuls ferme tant que le code n'est pas saisi,
    jamais deduit d'un message."""
    s = session or _make_session()
    if s is None:
        return {"etat": "cookies", "error": "le site n'a plus de cookie MyPuls"}
    try:
        r = s.get(f"{BASE_URL}{_VERIF_TEMOIN}", timeout=TIMEOUT, allow_redirects=True)
    except Exception as e:
        return {"etat": "panne", "error": f"MyPuls ne répond pas ({type(e).__name__})"}
    if verification_demandee(r):
        return {"etat": "demandee"}
    if r.status_code == 200 and not _detect_login_redirect(r.text):
        return {"etat": "passee"}
    if r.status_code in (200, 401):
        return {"etat": "cookies", "error": "MyPuls ne reconnaît plus le cookie du site (il rend sa page de connexion)"}
    return {"etat": "panne", "error": f"MyPuls a répondu HTTP {r.status_code}"}


def _verification_passee(s: requests.Session) -> Dict[str, Any]:
    """La session `s` passe : on la garde (elle, et l'appareil confirme)."""
    _save_rotated_cookies(s, voulu=True)
    lever_verification()
    _VERIF_SESSION.clear()
    return {"ok": True}


def _page_du_code(s: requests.Session) -> Dict[str, Any]:
    """Ouvre la page du code avec `s`. {"page": html} si MyPuls la montre,
    sinon le verdict a rendre tel quel (deja confirmee, cookie mort, panne)."""
    try:
        r = s.get(f"{BASE_URL}{_VERIF_PAGE}", timeout=TIMEOUT, allow_redirects=True)
    except Exception as e:
        return {"ok": False, "error": f"MyPuls ne répond pas ({type(e).__name__})"}
    if r.status_code == 200 and verification_demandee(r) and _jeton_formulaire(r.text, _VERIF_PAGE):
        return {"page": r.text}
    e = verification_etat(s)
    if e["etat"] == "passee":
        return dict(_verification_passee(s), deja=True)
    if e["etat"] == "demandee":
        return {"ok": False, "error": "La page de confirmation de MyPuls n'a plus la forme connue "
                                      "(formulaire du code introuvable) : MyPuls l'a peut-être changée."}
    return {"ok": False, "cause": e["etat"], "error": e.get("error") or "MyPuls ne répond pas comme attendu"}


def verification_envoyer_code() -> Dict[str, Any]:
    """Fait envoyer par MyPuls son code de confirmation, a l'adresse e-mail du
    compte. {"ok": True} ; {"ok": True, "deja": True} si plus rien n'est
    demande ; {"ok": False, "error"} sinon."""
    import time as _t
    with _VERIF_VERROU:
        if _t.time() - float(_VERIF_SESSION.get("envoi") or 0) < _VERIF_ENVOI_MIN_S:
            return {"ok": False, "error": "Un code vient d'être demandé : regarde tes e-mails. "
                                          "Attends 30 secondes avant d'en redemander un."}
        s = _session_verification()
        if s is None:
            return {"ok": False, "cause": "cookies", "error": "Le site n'a plus de cookie MyPuls : "
                    "remets-le d'abord avec l'extension « Cookies → youl4b »."}
        vu = _page_du_code(s)
        if "page" not in vu:
            return vu
        jeton = _jeton_formulaire(vu["page"], _VERIF_PAGE + "/email")
        if not jeton:
            return {"ok": False, "error": "Le bouton « Recevoir un code par e-mail » de MyPuls est "
                                          "introuvable sur sa page : MyPuls l'a peut-être changée."}
        try:
            p = s.post(f"{BASE_URL}{_VERIF_PAGE}/email", data={"_token": jeton},
                       timeout=TIMEOUT, allow_redirects=True)
        except Exception as e:
            return {"ok": False, "error": f"MyPuls ne répond pas ({type(e).__name__})"}
        if p.status_code >= 400:
            dit = _message_page(p.text)
            return {"ok": False, "error": f"MyPuls a refusé d'envoyer le code (HTTP {p.status_code})"
                                          + (f" : {dit}" if dit else ".")}
        # la session qui attend le code, et l'appareil que MyPuls vient de nommer
        _save_rotated_cookies(s)
        noter_verification()
        # Un refus arrive en HTTP 200 (voir _refus_page). Le 18/11/2026 le site
        # affichait « Code demandé » pendant que MyPuls repondait « trop de
        # codes aujourd'hui » : le proprietaire attendait un e-mail qui ne
        # partait pas, et saisissait un vieux code.
        refus = _refus_page(p.text)
        plafond = "cap=" in str(getattr(p, "url", "") or "").partition("?")[2]
        if refus or plafond:
            if plafond:
                cfg = load_config()
                cfg["code_plafond"] = int(_t.time())
                save_config(cfg)
            return {"ok": False, "plafond": plafond,
                    "error": "MyPuls n'a pas envoyé de code. Sa réponse : « %s »"
                             % (refus or "trop de codes demandés aujourd'hui")
                             + (" Inutile de recliquer aujourd'hui : réessaie demain, une seule fois, "
                                "ou écris au support de MyPuls." if plafond else "")}
        _VERIF_SESSION["envoi"] = _t.time()
        return {"ok": True}


def verification_confirmer(code: str) -> Dict[str, Any]:
    """Saisit le code recu par e-mail, en cochant « Se souvenir de cet
    appareil ». {"ok": True} quand la page fermee s'ouvre ; sinon
    {"ok": False, "error"}, avec "refuse" si MyPuls n'a pas voulu du code."""
    code = str(code or "").strip()
    # la forme que le champ de MyPuls accepte (pattern et maxlength de sa page)
    if not re.fullmatch(r"[0-9A-Za-z -]{4,12}", code):
        return {"ok": False, "error": "Ce n'est pas un code MyPuls : 4 à 12 chiffres ou lettres, "
                                      "comme dans l'e-mail."}
    with _VERIF_VERROU:
        s = _session_verification()
        if s is None:
            return {"ok": False, "cause": "cookies", "error": "Le site n'a plus de cookie MyPuls : "
                    "remets-le d'abord avec l'extension « Cookies → youl4b »."}
        vu = _page_du_code(s)
        if "page" not in vu:
            return vu
        try:
            p = s.post(f"{BASE_URL}{_VERIF_PAGE}",
                       data={"_token": _jeton_formulaire(vu["page"], _VERIF_PAGE),
                             "code": code, "trust_device": "1"},
                       timeout=TIMEOUT, allow_redirects=True)
        except Exception as e:
            return {"ok": False, "error": f"MyPuls ne répond pas ({type(e).__name__})"}
        e = verification_etat(s)
        if e["etat"] == "passee":
            return _verification_passee(s)
        if e["etat"] == "demandee":
            dit = _message_page(getattr(p, "text", "") or "")
            return {"ok": False, "refuse": True,
                    "error": "MyPuls n'a pas accepté ce code" + (f" : « {dit} »." if dit else
                             " (faux, ou trop ancien).") + " Redemande un code et saisis le dernier reçu."}
        return {"ok": False, "cause": e["etat"], "error": e.get("error") or "MyPuls ne répond pas comme attendu"}


def _of_html_to_text(html: str) -> str:
    """<p>/<br> -> retours à la ligne, balises retirées, entités décodées.
    On part du HTML et pas de rawText : rawText colle les paragraphes
    (« ...avec l'abo 😏24 ans... »)."""
    t = re.sub(r"</p\s*>|<br\s*/?>", "\n", html or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = unescape(t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _of_local_datetime(iso: str) -> Tuple[str, str]:
    """'2026-09-23T17:00:00+00:00' -> ('2026-09-23', '19:00') en heure de Paris.
    OF parle en UTC ; le planning SFS, lui, est en heure locale — 17h UTC
    affiché tel quel aurait décalé chaque push de 2 h."""
    from datetime import datetime as _dt
    try:
        d = _dt.fromisoformat(str(iso).replace("Z", "+00:00"))
    except Exception:
        return "", ""
    try:
        from zoneinfo import ZoneInfo
        if d.tzinfo is not None:
            d = d.astimezone(ZoneInfo(OF_QUEUE_TZ))
    except Exception:
        pass
    return d.strftime("%Y-%m-%d"), d.strftime("%H:%M")


def of_queue(creator_id: int, start: str, end: str,
             session: Optional[requests.Session] = None,
             switched: bool = False) -> Dict[str, Any]:
    """File d'attente OnlyFans d'une créatrice entre `start` et `end` (AAAA-MM-JJ).

    `switched` : la créatrice vient d'être sélectionnée dans `session`
    (of_massdm_open) — inutile de recharger les 150 Ko de la page.

    Lecture seule. Retourne {ok, of_user:{id, username, name},
    items:[{id, type, date, time, text, links, mentions, lists}], error}.
    """
    s = session or _make_session()
    if s is None:
        return {"ok": False, "error": "Cookies MyPuls non configurés"}
    H = {"Accept": "application/json"}
    if not switched:
        try:
            s.get(f"{BASE_URL}/switch-creator/{int(creator_id)}?from=app_pushs",
                  timeout=TIMEOUT, allow_redirects=True)
        except Exception as e:
            return {"ok": False, "error": f"switch-creator: {e}"}
    # Qui est réellement servi ? Si le switch n'a pas pris, on lirait la file
    # de la créatrice PRÉCÉDENTE en la mettant au nom de celle-ci — d'où ce
    # contrôle avant toute lecture.
    try:
        me = s.get(f"{BASE_URL}/of-nav/api2/v2/users/me", headers=H, timeout=TIMEOUT)
    except Exception as e:
        return {"ok": False, "error": f"accès OF: {e}"}
    if me.status_code != 200:
        return _refus_acces_of(me)
    lever_verification()
    try:
        mj = me.json()
    except Exception:
        return {"ok": False, "error": "accès OF : réponse illisible"}
    of_user = {"id": mj.get("id"), "username": mj.get("username") or "",
               "name": mj.get("name") or ""}
    if not of_user["id"]:
        return {"ok": False, "error": "accès OF : pas de compte OnlyFans relié"}
    try:
        r = s.get(f"{BASE_URL}/of-nav/api2/v2/schedules", headers=H, timeout=TIMEOUT,
                  params={"limit": 500, "filter[publishDate]": start,
                          "filter[publishDateEnd]": end, "filter[timeZone]": OF_QUEUE_TZ})
    except Exception as e:
        return {"ok": False, "error": f"file d'attente: {e}", "of_user": of_user}
    if r.status_code != 200:
        return {"ok": False, "error": f"file d'attente HTTP {r.status_code}", "of_user": of_user}
    try:
        lst = r.json().get("list") or []
    except Exception:
        return {"ok": False, "error": "file d'attente : réponse illisible", "of_user": of_user}
    items: List[Dict[str, Any]] = []
    # miniatures des messages programmés : servies par le proxy OF de MyPuls
    # (« /of-nav/https://cdn2.onlyfans.com/… » ; le CDN direct répond 403).
    # Gardées À PART : ce sont des liens signés, ils n'ont rien à faire dans
    # data/of_pushs.json ni dans la page.
    thumb_urls: Dict[str, str] = {}
    full_urls: Dict[str, str] = {}   # image entière, pour les SFS seulement (notif Telegram)
    for it in lst:
        if not isinstance(it, dict):
            continue
        ent = it.get("entity") or {}
        text = _of_html_to_text(ent.get("text") or "") or (ent.get("rawText") or "").strip()
        d, tm = _of_local_datetime(ent.get("scheduledAt") or it.get("publishDateTime") or "")
        media = []
        sfs = is_sfs_text(text)
        for mm in ent.get("media") or []:
            mid = str((mm or {}).get("id") or "")
            if not _OF_MEDIA_ID_RE.match(mid):
                continue
            media.append({"id": mid, "type": "video" if mm.get("type") == "video" else "photo"})
            files = mm.get("files") or {}
            u = ((files.get("thumb") or {}).get("url") or "")
            if str(u).startswith("/of-nav/"):
                thumb_urls[mid] = u
            uf = ((files.get("full") or {}).get("url") or "")
            if sfs and mm.get("type") != "video" and str(uf).startswith("/of-nav/"):
                full_urls[mid] = uf
        items.append({
            "id": ent.get("id") or it.get("id"),
            "type": it.get("type") or ent.get("responseType") or "",
            "date": d,
            "time": tm,
            "text": text[:1200],
            "links": list(dict.fromkeys(_OF_LINK_RE.findall(text))),
            "mentions": list(dict.fromkeys(_OF_MENTION_RE.findall(text))),
            "lists": ent.get("sentRulesExtra") or "",
            "media": media,
            "media_count": max(int(ent.get("mediaCount") or 0), len(media)),
        })
    items.sort(key=lambda x: (x["date"], x["time"]))
    return {"ok": True, "of_user": of_user, "items": items, "thumb_urls": thumb_urls,
            "full_urls": full_urls}


def _of_queue_thumbs(session: requests.Session, h: str, urls: Dict[str, str],
                     jusqu_a: float, full: bool = False) -> Tuple[int, int]:
    """Copie locale des miniatures des messages programmés (créatrice
    sélectionnée dans `session`), sous le même nom que celles de l'historique
    Mass DM : une fois parti, le message retrouve la même image. Rien au-delà
    de `jusqu_a` (epoch) : le relevé ne doit pas s'éterniser, le reste vient
    au suivant. `full` : l'image entière (rangée sous le nom « .webp » des
    envois, même si OnlyFans la sert en JPEG : la route des images lit
    l'en-tête du fichier). Retourne (copiées, en échec)."""
    import time as _t
    done = failed = 0
    for mid, u in urls.items():
        p = of_massdm_media_path(h, mid, full)
        if p is None or p.exists():
            continue
        if _t.time() > jusqu_a:
            break
        try:
            r = session.get(BASE_URL + u, timeout=TIMEOUT)
        except Exception:
            failed += 1
            continue
        if r.status_code != 200 or not r.content \
                or not (r.headers.get("content-type") or "").lower().startswith("image/"):
            failed += 1
            continue
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(f"{p.name}.{os.getpid()}.{_th.get_ident()}.tmp")
            tmp.write_bytes(r.content)
            os.replace(tmp, p)
            done += 1
        except Exception:
            failed += 1
    return done, failed


def of_queue_all(days_ahead: int = 62) -> Dict[str, Any]:
    """File d'attente OnlyFans de TOUTES les créatrices OF actives (API MyPuls),
    d'aujourd'hui à +`days_ahead` jours.

    Rien n'est écarté en silence : chaque créatrice en échec est nommée dans
    `errors`, et deux créatrices renvoyant le MÊME compte OF (switch qui n'a
    pas pris) sont signalées au lieu d'être comptées deux fois.

    Au passage, l'historique Mass DM de chaque créatrice (les envois PARTIS)
    est relu et gardé dans data/of_massdm.json (of_massdm_sync). Ses échecs
    vont dans `massdm_errors`, À PART : la route traite toute créatrice citée
    dans `errors` comme une file illisible et lui remet son relevé précédent
    — un historique en panne ne doit pas ressusciter des messages déjà partis.

    Retourne {ok, items:[... + creator, creator_id, of_username],
    counters:{date: n messages}, creators:[{creator, creator_id, of_username,
    count}], errors:[str], massdm_errors:[str], start, end}.
    """
    if not is_configured():
        return {"ok": False, "error": "Cookies MyPuls non configurés"}
    if not api_configured():
        return {"ok": False, "error": "API MyPuls non configurée (liste des créatrices OF)"}
    creators = [c for c in api_creators_cached()
                if c.get("active") and c.get("platform") == "onlyfans" and c.get("id")]
    if not creators:
        return {"ok": False, "error": "Aucune créatrice OnlyFans active côté MyPuls"}
    s = _make_session()
    if s is None:
        return {"ok": False, "error": "Session MyPuls indisponible"}
    today = date.today()
    start = today.strftime("%Y-%m-%d")
    end = (today + timedelta(days=max(1, int(days_ahead)))).strftime("%Y-%m-%d")
    items: List[Dict[str, Any]] = []
    counters: Dict[str, int] = {}
    per: List[Dict[str, Any]] = []
    errors: List[str] = []
    massdm_errors: List[str] = []
    seen_of: Dict[Any, str] = {}   # id OF -> pseudo déjà servi
    seen_hash: Dict[str, str] = {}  # empreinte Mass DM -> pseudo déjà servi
    import time as _t
    budget_images = _t.time() + 20   # miniatures des programmés : 20 s par relevé au plus
    with _OF_SWITCH_LOCK:
        for c in sorted(creators, key=lambda c: str(c.get("pseudo") or "").lower()):
            pseudo = c.get("pseudo") or str(c.get("id"))
            opened = of_massdm_open(c["id"], s)
            res = of_queue(c["id"], start, end, session=s, switched=bool(opened.get("ok")))
            if not opened.get("ok"):
                massdm_errors.append(f"{pseudo}: historique Mass DM : {opened.get('error') or 'échec'}")
            elif opened["hash"] in seen_hash:
                massdm_errors.append(f"{pseudo}: même historique Mass DM que "
                                     f"{seen_hash[opened['hash']]} — sélection non prise, ignoré")
            else:
                seen_hash[opened["hash"]] = pseudo
                md = of_massdm_sync(c["id"], pseudo, s, opened,
                                    of_username=(res.get("of_user") or {}).get("username") or "")
                if not md.get("ok") or md.get("error"):
                    massdm_errors.append(f"{pseudo}: {md.get('error') or 'historique Mass DM illisible'}")
            if res.get("ok") and opened.get("ok"):
                # l'empreinte relie le message programmé à ses images
                for it in res.get("items") or []:
                    it["hash"] = opened["hash"]
                _ok_i, _ko_i = _of_queue_thumbs(s, opened["hash"], res.get("thumb_urls") or {},
                                                budget_images)
                # l'image entière des SFS programmés : celle qui part sur Telegram
                _ok_f, _ko_f = _of_queue_thumbs(s, opened["hash"], res.get("full_urls") or {},
                                                budget_images, full=True)
                _ko_i += _ko_f
                if _ko_i:
                    massdm_errors.append(f"{pseudo}: {_ko_i} miniature(s) de messages programmés "
                                         f"non copiée(s), nouvel essai au prochain relevé")
            _of_queue_one(c, pseudo, res, items, counters, per, errors, seen_of)
    try:
        _save_rotated_cookies(s)
    except Exception:
        pass
    # les images partent en fond : le jeton qui les ouvre ne vit qu'une heure
    try:
        start_massdm_media_download()
    except Exception as e:
        massdm_errors.append(f"images Mass DM : {e}")
    items.sort(key=lambda x: (x.get("date") or "", x.get("time") or "",
                              str(x.get("creator") or "")))
    return {"ok": True, "items": items, "counters": counters, "creators": per,
            "errors": errors, "massdm_errors": massdm_errors, "start": start, "end": end}


def _of_queue_one(c: Dict[str, Any], pseudo: str, res: Dict[str, Any],
                  items: List[Dict[str, Any]], counters: Dict[str, int],
                  per: List[Dict[str, Any]], errors: List[str],
                  seen_of: Dict[Any, str]) -> None:
    """Range la file d'une créatrice (résultat de of_queue) dans le relevé."""
    if not res.get("ok"):
        errors.append(f"{pseudo}: {res.get('error') or 'échec'}")
        return
    ou = res.get("of_user") or {}
    if ou.get("id") in seen_of:
        errors.append(f"{pseudo}: même compte OF que {seen_of[ou['id']]} "
                      f"(@{ou.get('username')}) — sélection non prise, ignorée")
        return
    seen_of[ou.get("id")] = pseudo
    n = 0
    for it in res.get("items") or []:
        it2 = dict(it)
        it2["creator"] = pseudo
        it2["creator_id"] = c.get("id")
        it2["of_username"] = ou.get("username") or ""
        items.append(it2)
        n += 1
        if it2.get("date") and it2.get("type") == "chat":
            counters[it2["date"]] = counters.get(it2["date"], 0) + 1
    per.append({"creator": pseudo, "creator_id": c.get("id"),
                "of_username": ou.get("username") or "", "count": n})


# ============ Historique Mass DM OnlyFans (les envois PARTIS) ============
#
# /schedules ne rend que l'à-venir : un message programmé qui part SORT de la
# file, et le planning SFS le perdait — plus aucune trace du SFS fait (signalé
# par le propriétaire le 05/10/2026). MyPuls a ouvert une page « Mass DM »
# (/of/massdm) qui garde l'historique des envois synchronisé depuis OnlyFans :
# texte, photos, destinataires, vus, et « Annulé » quand l'envoi a été retiré
# après coup (les messages promo le sont presque tous ; les SFS restent).
#
# Ce qu'on lit (mesuré le 05/10/2026) :
# - GET /switch-creator/<id>?from=app_pushs redirige, pour une créatrice OF,
#   SUR /of/massdm. La page porte window.MYPULS_OF_MASSDM (empreinte de la
#   créatrice, jeton des images valable 1 h) et l'avatar d'en-tête
#   /creator/<id>/avatar, qui dit QUELLE créatrice est servie ;
# - GET /of/massdm/page[?cursor=…] avec X-Requested-With -> JSON
#   {items, next_cursor} : 10 envois par page, du plus récent au plus ancien
#   (92 jours de Lola = 42 pages, 420 envois, 1,5 s) ;
# - les images : media.mypuls.app/of/<empreinte>/<media>.webp (960 px,
#   ~85 Ko) ou -thumb.jpg (150 px, ~7 Ko), ?token=<jeton> — 403 sans jeton.
# La même page expose /of/massdm/send et /of/massdm/queue/<id>/cancel : on ne
# les appelle JAMAIS, tout ici est en lecture.
#
# Les envois sont GARDÉS dans data/of_massdm.json, jamais purgés : c'est la
# trace. Les images sont copiées dans data/of_massdm_media/<empreinte>/, car le
# jeton qui permet de les relire expire au bout d'une heure.

OF_MASSDM_FILE = DATA_DIR / "of_massdm.json"
OF_MASSDM_MEDIA_DIR = DATA_DIR / "of_massdm_media"
OF_MASSDM_DAYS = 92          # profondeur du premier relevé, comme les pushs MyM
OF_MASSDM_REFRESH_DAYS = 2   # jours relus à chaque relevé : les vus montent encore
_OF_MASSDM_CFG_RE = re.compile(r"window\.MYPULS_OF_MASSDM\s*=\s*(\{.*?\})\s*;\s*</script>", re.S)
_OF_HEADER_CREATOR_RE = re.compile(r'header-profile-user[^>]*?src="/creator/(\d+)/avatar')
_OF_HASH_RE = re.compile(r"^[0-9a-f]{8,64}$")
_OF_MEDIA_ID_RE = re.compile(r"^\d{1,20}$")
# même règle que isSfsPush() côté page : un @, un lien onlyfans.com/ ou mym.fans
_SFS_TEXT_RE = re.compile(r"mym\.fans|onlyfans\.com/|@[a-z0-9_.]", re.I)
# MyPuls retient UNE créatrice sélectionnée par session : deux relevés qui en
# changent en même temps liraient chacun chez l'autre.
_OF_SWITCH_LOCK = _th.RLock()
_OF_MASSDM_LOCK = _th.RLock()
_OF_MEDIA_DL_LOCK = _th.Lock()
# empreinte -> (jeton, base des images, expiration) : en mémoire seulement
_OF_MEDIA_TOKENS: Dict[str, Tuple[str, str, float]] = {}


def is_sfs_text(text: str) -> bool:
    return bool(_SFS_TEXT_RE.search(text or ""))


# sans « https? » : le 26/09, Lola a envoyé « ttps://onlyfans.com/leaa2008/c57 »
_SFS_PARTNER_LINK_RE = re.compile(r"onlyfans\.com/([A-Za-z0-9_.\-]+)", re.I)


def sfs_partenaires(text: str, own: str = "") -> List[str]:
    """Comptes mis en avant par un SFS : lien onlyfans.com/<compte> et @<compte>,
    en minuscules, sans celui de la créatrice qui envoie. Sur 191 SFS en 92
    jours (05/10/2026), tous en avaient au moins un."""
    own = (own or "").lower().lstrip("@")
    out: List[str] = []
    for p in _SFS_PARTNER_LINK_RE.findall(text or "") + _OF_MENTION_RE.findall(text or ""):
        p = p.lower().rstrip(".-")
        if p and p != own and p not in out:
            out.append(p)
    return out


def _jwt_exp(jwt: str) -> float:
    """Expiration (epoch) lue dans le jeton, moins une marge ; 50 min si illisible."""
    import base64
    import time as _t
    try:
        part = jwt.split(".")[1]
        part += "=" * (-len(part) % 4)
        exp = float(json.loads(base64.urlsafe_b64decode(part)).get("exp") or 0)
        if exp > 0:
            return exp - 120
    except Exception:
        pass
    return _t.time() + 50 * 60


def of_massdm_open(creator_id: int, session: requests.Session) -> Dict[str, Any]:
    """Sélectionne la créatrice et ouvre sa page Mass DM. Retourne {ok, hash, error}.

    Vérifie sur l'avatar d'en-tête que la page servie est bien celle de
    `creator_id` : si la sélection n'a pas pris, on rangerait les envois
    d'une autre sous son nom."""
    try:
        r = session.get(f"{BASE_URL}/switch-creator/{int(creator_id)}?from=app_pushs",
                        timeout=TIMEOUT, allow_redirects=True)
        if r.status_code == 200 and "MYPULS_OF_MASSDM" not in r.text:
            r = session.get(f"{BASE_URL}/of/massdm", timeout=TIMEOUT)
    except Exception as e:
        return {"ok": False, "error": f"page Mass DM : {e}"}
    if verification_demandee(r):
        # sans ce test : « page servie pour la créatrice #None — sélection non
        # prise », qui envoyait chercher du côté du changement de créatrice
        noter_verification()
        return {"ok": False, "verification": True, "error": VERIFICATION_MYPULS}
    if r.status_code != 200:
        return {"ok": False, "error": f"page Mass DM HTTP {r.status_code}"}
    m = _OF_HEADER_CREATOR_RE.search(r.text)
    if not m and _detect_login_redirect(r.text):
        return {"ok": False, "error": "cookies MyPuls expirés"}
    served = int(m.group(1)) if m else None
    if served != int(creator_id):
        return {"ok": False, "error": f"page servie pour la créatrice #{served}, "
                                      f"pas #{int(creator_id)} — sélection non prise"}
    m = _OF_MASSDM_CFG_RE.search(r.text)
    try:
        cfg = json.loads(m.group(1)) if m else {}
    except Exception:
        cfg = {}
    h = str(cfg.get("creatorHash") or "")
    if not cfg.get("pageUrl") or not _OF_HASH_RE.match(h):
        return {"ok": False, "error": "page Mass DM sans historique (MyPuls a changé ?)"}
    jwt = str(cfg.get("jwt") or "")
    base = str(cfg.get("mediaBase") or "https://media.mypuls.app").rstrip("/")
    # le jeton part vers cette adresse : jamais ailleurs que chez MyPuls
    if jwt and re.match(r"^https://([a-z0-9-]+\.)*mypuls\.app$", base):
        _OF_MEDIA_TOKENS[h] = (jwt, base, _jwt_exp(jwt))
    return {"ok": True, "hash": h}


def _of_massdm_item(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Un envoi de /of/massdm/page, au format des messages de la file + l'envoi."""
    text = (raw.get("text") or "").strip()
    d, tm = _of_local_datetime(raw.get("sentAt") or "")
    media = []
    for mm in raw.get("media") or []:
        mid = str((mm or {}).get("id") or "")
        if _OF_MEDIA_ID_RE.match(mid):
            media.append({"id": mid, "type": "video" if mm.get("type") == "video" else "photo"})
    return {
        "id": str(raw.get("id") or ""),
        "type": "chat",
        "date": d,
        "time": tm,
        "sent_at": raw.get("sentAt") or "",
        "text": text[:1200],
        "links": list(dict.fromkeys(_OF_LINK_RE.findall(text))),
        "mentions": list(dict.fromkeys(_OF_MENTION_RE.findall(text))),
        "lists": "",
        "sent": True,
        "sent_count": int(raw.get("sentCount") or 0),
        "viewed_count": int(raw.get("viewedCount") or 0),
        "view_rate": raw.get("viewRate"),
        "canceled": bool(raw.get("isCanceled")),
        "media": media,
        "media_count": max(int(raw.get("mediaCount") or 0), len(media)),
    }


def of_massdm_sent(since: str, session: requests.Session,
                   max_pages: int = 150) -> Dict[str, Any]:
    """Envois de la créatrice DÉJÀ ouverte (of_massdm_open), du plus récent
    jusqu'au jour `since` (AAAA-MM-JJ) inclus.

    Retourne {ok, items, pages, complete, skipped, error}. complete=False : la
    lecture s'est arrêtée avant `since` (erreur, plafond) et l'erreur le dit.
    `skipped` compte les envois sans identifiant ou sans date lisible."""
    H = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
    items: List[Dict[str, Any]] = []
    cursor, pages, skipped = "", 0, 0
    while pages < max_pages:
        err, j = "", None
        try:
            r = session.get(f"{BASE_URL}/of/massdm/page", headers=H, timeout=TIMEOUT,
                            params={"cursor": cursor} if cursor else None)
            if r.status_code == 200:
                j = r.json()
            else:
                err = f"HTTP {r.status_code}"
        except Exception as e:
            err = str(e)[:120]
        if not isinstance(j, dict):
            return {"ok": pages > 0, "items": items, "pages": pages, "complete": False,
                    "skipped": skipped,
                    "error": f"historique Mass DM, page {pages + 1} : {err or 'réponse illisible'}"}
        pages += 1
        reached = False
        for raw in j.get("items") or []:
            it = _of_massdm_item(raw) if isinstance(raw, dict) else {}
            if not it.get("id") or not it.get("date"):
                skipped += 1
                continue
            if it["date"] < since:
                reached = True
                break
            items.append(it)
        cursor = str(j.get("next_cursor") or "")
        if reached or not cursor:
            return {"ok": True, "items": items, "pages": pages, "complete": True,
                    "skipped": skipped, "error": ""}
    return {"ok": True, "items": items, "pages": pages, "complete": False, "skipped": skipped,
            "error": f"historique Mass DM : arrêt à {max_pages} pages, avant le {since}"}


def _of_massdm_load() -> Dict[str, Any]:
    d = safe_json.load(OF_MASSDM_FILE, None)
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("items"), dict):
        d["items"] = {}
    if not isinstance(d.get("creators"), dict):
        d["creators"] = {}
    return d


def of_massdm_sync(creator_id: int, creator: str, session: requests.Session,
                   opened: Dict[str, Any], of_username: str = "",
                   days: int = OF_MASSDM_DAYS) -> Dict[str, Any]:
    """Relit l'historique Mass DM d'une créatrice ouverte par of_massdm_open et
    le fusionne dans data/of_massdm.json.

    Premier passage : `days` jours. Ensuite, seulement ce qui est nouveau et
    les OF_MASSDM_REFRESH_DAYS derniers jours (vus et destinataires bougent).
    Un envoi rangé n'est jamais retiré du fichier.

    Retourne {ok, new, updated, complete, skipped, error}."""
    import time as _t
    cid = str(int(creator_id))
    h = str(opened.get("hash") or "")
    floor = (date.today() - timedelta(days=max(1, int(days)))).isoformat()
    with _OF_MASSDM_LOCK:
        store = _of_massdm_load()
    for ocid, om in store["creators"].items():
        if ocid != cid and h and (om or {}).get("hash") == h:
            return {"ok": False, "error": f"même historique Mass DM que "
                                          f"{(om or {}).get('creator') or ocid} — ignoré"}
    meta = dict(store["creators"].get(cid) or {})
    covered, newest = meta.get("covered_from") or "", meta.get("newest") or ""
    since = floor
    if covered and covered <= floor and newest:
        try:
            since = max(floor, (date.fromisoformat(newest)
                                - timedelta(days=OF_MASSDM_REFRESH_DAYS)).isoformat())
        except ValueError:
            since = floor
    res = of_massdm_sent(since, session)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "historique Mass DM illisible"}
    now = int(_t.time())
    new = upd = 0
    with _OF_MASSDM_LOCK:
        store = _of_massdm_load()
        items = store["items"]
        # Un envoi déjà rangé chez une AUTRE créatrice : la sélection a changé
        # entre l'ouverture et la lecture (un autre relevé en parallèle).
        others = {k.split(":", 1)[1]: (v or {}).get("creator") or k.split(":", 1)[0]
                  for k, v in items.items() if ":" in k and not k.startswith(cid + ":")}
        clash = [it["id"] for it in res["items"] if it["id"] in others]
        if clash:
            return {"ok": False, "error": f"historique Mass DM : {len(clash)} envoi(s) déjà "
                                          f"rangé(s) chez {others[clash[0]]} — relevé ignoré"}
        for it in res["items"]:
            key = f"{cid}:{it['id']}"
            old = items.get(key) or {}
            rec = dict(it)
            rec.update({"creator": creator, "creator_id": int(cid), "hash": h,
                        "of_username": of_username or old.get("of_username") or "",
                        "first_seen": old.get("first_seen") or now, "updated": now})
            if not old:
                new += 1
            elif any(old.get(k) != rec.get(k)
                     for k in ("sent_count", "viewed_count", "canceled", "text")):
                upd += 1
            items[key] = rec
        meta = dict(store["creators"].get(cid) or {})
        if res.get("complete"):
            # lecture continue depuis le plus récent jusqu'à `since`, et
            # since <= newest : la couverture reste d'un seul tenant
            meta["covered_from"] = min(meta.get("covered_from") or since, since)
        dates = [it["date"] for it in res["items"]]
        if dates:
            meta["newest"] = max(dates + [meta.get("newest") or ""])
        meta.update({"creator": creator, "hash": h, "last_sync": now,
                     "of_username": of_username or meta.get("of_username") or "",
                     "last_error": res.get("error") or ""})
        store["creators"][cid] = meta
        if not safe_json.write(OF_MASSDM_FILE, store, indent=None):
            return {"ok": False, "error": "historique Mass DM : écriture impossible"}
    err = res.get("error") or ""
    if res.get("skipped"):
        err = (err + " · " if err else "") + f"{res['skipped']} envoi(s) sans date ni identifiant"
    return {"ok": True, "new": new, "updated": upd, "complete": bool(res.get("complete")),
            "skipped": res.get("skipped", 0), "error": err}


def of_massdm_items(since: str = "") -> List[Dict[str, Any]]:
    """Envois gardés, les plus récents d'abord ; depuis `since` (AAAA-MM-JJ) si donné."""
    with _OF_MASSDM_LOCK:
        store = _of_massdm_load()
    out = [dict(r) for r in store["items"].values()
           if isinstance(r, dict) and (not since or (r.get("date") or "") >= since)]
    out.sort(key=lambda r: (r.get("date") or "", r.get("time") or ""), reverse=True)
    return out


def of_massdm_media_path(h: str, media_id: str, full: bool = False) -> Optional[Path]:
    """Chemin local d'une image d'envoi ; None si l'empreinte ou l'id est invalide
    (ils finissent dans un chemin de fichier)."""
    h, media_id = str(h or ""), str(media_id or "")
    if not _OF_HASH_RE.match(h) or not _OF_MEDIA_ID_RE.match(media_id):
        return None
    return OF_MASSDM_MEDIA_DIR / h / (f"{media_id}.webp" if full else f"{media_id}-thumb.jpg")


def of_massdm_fetch_media(h: str, media_id: str, full: bool = False) -> Optional[Path]:
    """L'image d'un envoi : la copie locale, sinon téléchargée tant que le
    jeton de cette empreinte vit (une heure après le dernier relevé). None
    quand ni l'un ni l'autre."""
    import time as _t
    p = of_massdm_media_path(h, media_id, full)
    if p is None:
        return None
    if p.exists() and p.stat().st_size > 0:
        return p
    tok = _OF_MEDIA_TOKENS.get(str(h))
    if not tok or tok[2] < _t.time():
        return None
    jwt, base, _exp = tok
    try:
        r = requests.get(f"{base}/of/{h}/{media_id}{'.webp' if full else '-thumb.jpg'}",
                         params={"token": jwt}, timeout=TIMEOUT)
    except Exception:
        return None
    if r.status_code != 200 or not r.content \
            or not (r.headers.get("content-type") or "").lower().startswith("image/"):
        return None
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.{_th.get_ident()}.tmp")
        tmp.write_bytes(r.content)
        os.replace(tmp, p)
    except Exception:
        return None
    return p


def of_massdm_download_pending(max_files: int = 1500, budget_s: float = 600) -> Dict[str, Any]:
    """Copie locale des images des envois gardés : la miniature de tous, l'image
    entière des SFS (les photos de la partenaire, celles qu'on veut retrouver).

    Un seul téléchargement à la fois. Retourne {ok, done, failed, waiting}."""
    import time as _t
    if not _OF_MEDIA_DL_LOCK.acquire(blocking=False):
        return {"ok": False, "error": "téléchargement déjà en cours"}
    try:
        t0 = _t.time()
        todo = []
        for rec in of_massdm_items():
            sfs = is_sfs_text(rec.get("text"))
            for mm in rec.get("media") or []:
                todo.append((rec.get("hash"), mm.get("id"), False))
                if sfs:
                    todo.append((rec.get("hash"), mm.get("id"), True))
        done = failed = waiting = 0
        for h, mid, full in todo:
            p = of_massdm_media_path(h, mid, full)
            if p is None or p.exists():
                continue
            if done + failed >= max_files or _t.time() - t0 > budget_s:
                waiting += 1
                continue
            if of_massdm_fetch_media(h, mid, full):
                done += 1
            else:
                failed += 1
        if done or failed or waiting:
            print(f"[massdm] images : {done} copiée(s), {failed} en échec, "
                  f"{waiting} pour le prochain relevé", flush=True)
        return {"ok": True, "done": done, "failed": failed, "waiting": waiting}
    finally:
        _OF_MEDIA_DL_LOCK.release()


def start_massdm_media_download() -> bool:
    """of_massdm_download_pending en fond. False si un téléchargement tourne déjà."""
    if _OF_MEDIA_DL_LOCK.locked():
        return False
    _th.Thread(target=of_massdm_download_pending, name="of-massdm-media",
               daemon=True).start()
    return True


def type_image(octets: bytes) -> str:
    """Le type d'une image d'apres ses PREMIERS OCTETS, ou "" si ce n'en est pas une.

    On ne croit pas l'en-tete Content-Type : cookie expire, MyPuls repond 200
    avec une page (connexion, « verification de securite ») que rien d'autre
    ne distingue d'une photo.
    """
    o = bytes(octets or b"")
    if o[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if o[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if o[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if o[:4] == b"RIFF" and o[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _fichier_avatar(creator_id) -> Path:
    return DATA_DIR / "mypuls_avatars" / ("%d.img" % int(creator_id))


#: Une photo gardee sur le disque est resservie sans redemander MyPuls pendant
#: ce delai. Au-dela on redemande ; si MyPuls ne repond pas, l'ancienne reste.
AVATAR_FRAIS_S = 7 * 86400


def get_avatar_bytes(creator_id: int) -> Dict[str, Any]:
    """La photo d'une model : {ok, content, content_type, source} ou {ok: False, error}.

    GARDEE SUR LE DISQUE (data/mypuls_avatars). La photo ne vient que du site
    de MyPuls, par le cookie — l'API n'en donne aucune. Or ce cookie meurt :
    le 18/11/2026, MyPuls renvoyait la session du serveur vers
    /securite/verifier, et TOUTES les photos de models avaient disparu du
    dashboard d'un coup. Une photo recue une fois reste donc servie, meme
    cookie mort ; elle n'est redemandee qu'au bout de sept jours.
    """
    import time as _t
    try:
        chemin = _fichier_avatar(creator_id)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Identifiant de model illisible"}
    gardee, age = b"", None
    try:
        if chemin.exists():
            gardee = chemin.read_bytes()
            age = _t.time() - chemin.stat().st_mtime
    except OSError:
        gardee = b""
    type_garde = type_image(gardee)
    if type_garde and age is not None and age < AVATAR_FRAIS_S:
        return {"ok": True, "content": gardee, "content_type": type_garde, "source": "disque"}

    def _repli(erreur: str) -> Dict[str, Any]:
        if type_garde:
            return {"ok": True, "content": gardee, "content_type": type_garde, "source": "disque (ancienne)"}
        return {"ok": False, "error": erreur}

    s = _make_session()
    if s is None:
        return _repli("Cookies non configurés")
    try:
        r = s.get(f"{BASE_URL}/creator/{int(creator_id)}/avatar", timeout=TIMEOUT)
    except Exception as e:
        return _repli(f"Erreur réseau : {e}")
    if r.status_code != 200:
        return _repli(f"HTTP {r.status_code}")
    type_rendu = type_image(r.content)
    if not type_rendu:
        return _repli("MyPuls n'a pas rendu une image (cookie expiré ?)")
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write_text(chemin, r.content, backup=False)
    except Exception:
        pass                      # la photo est servie quand meme ; elle sera regardee la prochaine fois
    return {"ok": True, "content": r.content, "content_type": type_rendu, "source": "mypuls"}


#: Poids maximal d'une photo de model deposee (une pastille de 36 px n'a pas
#: besoin de plus ; au-dela, ce n'est pas une photo de profil).
AVATAR_MAX_OCTETS = 2_000_000


def deposer_avatar(creator_id, octets: bytes) -> Dict[str, Any]:
    """Range sur le disque la photo d'une model fournie de l'exterieur.

    La photo ne se lit chez MyPuls qu'avec un cookie, et le serveur n'en a pas
    toujours (le 18/11/2026 : session renvoyee vers /securite/verifier, puis
    cookies effaces). Un navigateur connecte a MyPuls, lui, la recoit : il peut
    la deposer ici. get_avatar_bytes la sert ensuite comme n'importe quelle
    photo gardee, et la remplacera par celle de MyPuls quand un cookie
    remarchera.
    """
    octets = bytes(octets or b"")
    type_rendu = type_image(octets)
    if not type_rendu:
        return {"ok": False, "error": "Ce fichier n'est pas une image (JPEG, PNG, WebP ou GIF)"}
    if len(octets) > AVATAR_MAX_OCTETS:
        return {"ok": False, "error": "Image trop lourde (%d Ko)" % (len(octets) // 1000)}
    try:
        chemin = _fichier_avatar(creator_id)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        if not safe_json.write_text(chemin, octets, backup=False):
            return {"ok": False, "error": "Écriture refusée"}
    except Exception as e:
        return {"ok": False, "error": "%s : %s" % (type(e).__name__, e)}
    return {"ok": True, "content_type": type_rendu, "taille": len(octets)}


def ping() -> Dict[str, Any]:
    """Vérifie que les cookies sont valides en chargeant /profil."""
    s = _make_session()
    if s is None:
        return {"ok": False, "error": "Cookies non configurés"}
    try:
        r = s.get(f"{BASE_URL}/profil", timeout=TIMEOUT, allow_redirects=False)
    except Exception as e:
        return {"ok": False, "error": f"Erreur réseau : {e}"}
    if r.status_code == 302:
        return {"ok": False, "error": "Cookies expirés — redirige vers login"}
    if r.status_code != 200:
        return {"ok": False, "error": f"HTTP {r.status_code}"}
    if _detect_login_redirect(r.text):
        return {"ok": False, "error": "Cookies expirés"}
    # Sauvegarder les cookies rotatés
    _save_rotated_cookies(s)
    # Extraire l'email pour confirmer l'identité
    email_match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", r.text)
    return {"ok": True, "email": email_match.group(0) if email_match else "?"}


# ---- Liens de suivi (Stats > Liens de suivi) --------------------------------
#
# Un lien de suivi porte un CODE (« c85 ») qu'on retrouve a la fin de la
# destination des liens GetMySocial : onlyfans.com/<pseudo>/c85. C'est par ce
# code qu'on rattache les abonnes MyPuls aux clics GetMySocial — jamais par le
# nom, qui s'ecrit « Bo07 » ici et « BO7 » la, « Pam Pam » ici et « PAMPAM »
# la : aucun rapprochement de noms ne tiendrait.
_TRACKING_CACHE: Dict[str, Any] = {}     # {"t": ts, "v": [...]}
_TRACKING_TTL = 600                      # 10 min


def _revenu_net(rev):
    """Le revenu net d'un lien de suivi, en dollars, ou None s'il manque.

    None et pas 0 : un revenu que MyPuls n'a pas rendu n'est pas un lien qui
    n'a rien rapporte -- divise par des abonnes, il ferait une LTV de 0 $."""
    total = rev.get("total") if isinstance(rev, dict) else rev
    if total is None or isinstance(total, bool) or total == "":
        return None
    try:
        return round(float(total), 2)
    except (TypeError, ValueError):
        return None


def api_tracking_links(force: bool = False, debut: str = "", fin: str = "") -> list:
    """Les liens de suivi, normalises. [] si l'API refuse.

    UN SEUL appel pour les ~468 lignes, garde 10 minutes. L'API MyPuls limite
    le debit — une sonde a deja pris un 429 et rendu des 403 sur tout le reste.
    Un appel par personne serait le plus sur moyen de tout faire tomber.
    """
    import time as _t
    # LE CACHE EST PAR PERIODE. Sans la periode dans la cle, demander « ce
    # mois » puis « aujourd'hui » rendait deux fois le meme resultat : la
    # seconde question recevait la reponse de la premiere, et les chiffres du
    # jour valaient ceux du mois.
    cle = "%s|%s" % (debut or "", fin or "")
    hit = _TRACKING_CACHE.get(cle)
    if hit is not None and not force and (_t.time() - _TRACKING_CACHE.get("t|" + cle, 0)) < _TRACKING_TTL:
        return hit
    _params = {"per_page": 500}
    if debut:
        _params["from"] = debut
    if fin:
        _params["to"] = fin
    res = api_get("tracking-links", _params)
    if not res.get("ok"):
        # On ne met PAS en cache un echec : la prochaine tentative doit
        # reessayer, pas servir une liste vide pendant dix minutes.
        return _TRACKING_CACHE.get(cle) or []
    d = res.get("data")
    items = d if isinstance(d, list) else None
    if items is None and isinstance(d, dict):
        inner = d.get("data")
        items = inner.get("data") if isinstance(inner, dict) else inner
    out = []
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        code = str(it.get("code") or "").strip()
        if not code:
            continue
        out.append({
            "code": code,
            "nom": str(it.get("name") or "").strip(),
            "creator_id": it.get("creator_id"),
            # L'ADRESSE COMPLETE. Un code n'est unique QUE dans une creatrice :
            # « c47 » designe cinq liens differents selon la modele, et prendre
            # le premier venu collait des campagnes SFS aux VA. L'URL porte le
            # pseudo -- « onlyfans.com/<pseudo>/c88 » -- soit exactement la
            # forme d'une destination GetMySocial. Le rapprochement se fait
            # donc sans table intermediaire, et sans ambiguite possible.
            "url": str(it.get("url") or "").strip(),
            "abonnes": it.get("subscribers_total"),
            "abonnes_periode": it.get("subscribers_period"),
            "nouveaux": it.get("new_subscribers"),
            "visites": it.get("visits_total"),
            "visites_periode": it.get("visits_period"),
            "actif": bool(it.get("active", True)),
            # LE REVENU NET DE LA PERIODE, en dollars (None si absent). Il
            # arrive dans la MEME reponse : l'image « Subs & LTV » du report
            # des clics s'en sert sans un appel de plus. Meme lecture que la
            # page Liens Infloww (infloww_liens._lire_mypuls) : `revenue`,
            # ou `revenue.total` quand MyPuls le detaille.
            "revenu": _revenu_net(it.get("revenue")),
        })
    _TRACKING_CACHE[cle] = out
    _TRACKING_CACHE["t|" + cle] = _t.time()
    return out


def tracking_par_code(creator_id=None) -> dict:
    """{code: lien de suivi}, eventuellement limite a une creatrice.

    Le code n'est unique QUE dans une creatrice : « c85 » chez l'une n'est pas
    « c85 » chez l'autre. Sans le filtre, deux modeles se voleraient leurs
    abonnes.
    """
    out = {}
    for t in api_tracking_links():
        if creator_id is not None and t.get("creator_id") != creator_id:
            continue
        out[t["code"]] = t
    return out


# ============ Abonnes OnlyFans (Setup SFS OF) ============

def of_fans_stats(creator_id: int, session: Optional[requests.Session] = None) -> Dict[str, Any]:
    """Abonnes OnlyFans d une creatrice, lus via l acces OF de MyPuls (lecture seule).

    Retourne {ok, of_user:{id, username}, abonnes, nouveaux_30j, error}.

    - abonnes : users/me.subscribersCount = abonnes ACTIFS. C est le « SUB
      Total » du Setup SFS OF — verifie le 23/09/2026 : Lola 8 800, Amelia
      5 750, Julia 3 218, pour 8K4, 5K1 et 2K9 saisis a la main un mois
      plus tot.
    - nouveaux_30j : stats/overview?by=fans -> fans.subscribers.total, les
      nouveaux abonnes sur 30 jours (« Last 30 Day » ; Lola : 599). None si
      OnlyFans ne le rend pas : l appelant garde alors l ancienne valeur.

    Le compte OF reellement servi est verifie (users/me) : un switch qui n a
    pas pris renverrait sinon les chiffres de la creatrice precedente.
    """
    s = session or _make_session()
    if s is None:
        return {"ok": False, "error": "Cookies MyPuls non configurés"}
    H = {"Accept": "application/json"}
    try:
        s.get(f"{BASE_URL}/switch-creator/{int(creator_id)}?from=app_pushs",
              timeout=TIMEOUT, allow_redirects=True)
        me = s.get(f"{BASE_URL}/of-nav/api2/v2/users/me", headers=H, timeout=TIMEOUT)
    except Exception as e:
        return {"ok": False, "error": f"accès OF: {e}"}
    if me.status_code != 200:
        return _refus_acces_of(me)
    lever_verification()
    try:
        mj = me.json()
    except Exception:
        return {"ok": False, "error": "accès OF : réponse illisible"}
    abonnes = mj.get("subscribersCount") if isinstance(mj, dict) else None
    if not isinstance(mj, dict) or not mj.get("id") or not isinstance(abonnes, int):
        return {"ok": False, "error": "accès OF : compte ou nombre d abonnés absent"}
    fin = date.today()
    debut = fin - timedelta(days=30)
    nouveaux = None
    try:
        r = s.get(f"{BASE_URL}/of-nav/api2/v2/users/me/stats/overview"
                  f"?startDate={debut}%2000%3A00%3A00&endDate={fin}%2023%3A59%3A59&by=fans",
                  headers=H, timeout=TIMEOUT)
        if r.status_code == 200:
            t = ((r.json() or {}).get("fans") or {}).get("subscribers", {}).get("total")
            nouveaux = t if isinstance(t, int) else None
    except Exception:
        nouveaux = None
    return {"ok": True, "of_user": {"id": mj.get("id"), "username": mj.get("username") or ""},
            "abonnes": abonnes, "nouveaux_30j": nouveaux}
