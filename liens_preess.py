"""TRUST INSTAGRAM et ELITE INSTAGRAM : les liens preess.me d'un VA, et la
demande d'un lien de plus.

Propriétaire, 12/12/2026 : « 5 liens pour chaque personne […] 5 liens
différents. Et ils peuvent ajouter des liens autant qu'ils veulent […] jusqu'à
20. Mais toujours avec le même truc de la page ». Ces liens vivent dans
OpenScale (youl4b.com/ls) : même page que le lien du VA, même tracking, une
adresse différente sur preess.me.

Le bot ne parle PAS à OpenScale : la clé de la passerelle est réservée à root,
et la donner au bot lui ouvrait tout OpenScale. Deux fichiers font le pont :

- `data/liens_openscale.json`, écrit par le service root du VPS
  (`/root/liens_va_openscale.py`), LU ici : les adresses de chaque VA et le
  résultat des dernières demandes ;
- `data/liens_openscale_demandes/<serveur>_<VA>_<id>.json`, écrit ici : une
  demande = un fichier. systemd lance le service dès que le dossier n'est plus
  vide ; il crée le lien, publie le résultat et retire le fichier.

Ce module ne fait qu'ajouter : les liens GetMySocial du VA ne sont ni lus ni
touchés ici.

Le même jour, après la mise en ligne : « tu leur donnes un à chacun […] le
plus, là maintenant il est automatique, juste il est bridé à 5, et au-delà de
5, il faut juste une request que je peux accepter tranquillement […] Sinon ils
vont abuser ». Le service ne publie donc que les liens DONNÉS au VA (un au
départ) ; ➕ en donne un de plus tout de suite jusqu'à AUTO, puis passe par une
demande que le staff accepte ou refuse (registre `data/liens_preess_demandes.json`,
tenu ici ; le clic et les messages sont dans tickets_discord).

ELITE INSTAGRAM, le même jour : « tu peux refaire les liens aussi pour Elite
Instagram ? […] tu leur mets directement chacun d'entre eux à disposition 5
liens […] quand je fais plus, ça fait la même chose ». Même pont, même ➕ ; le
service leur DONNE 5 liens d'office (son réglage, pas le nôtre) : leur ➕ est
donc tout de suite « Demander un lien », la règle de TRUST INSTAGRAM.

Toujours le 12/12, sur les deux serveurs : chaque lien se modifie (template Général / Blonde / Brune,
ou les textes et images du VA). Même pont : une demande porte alors une
« action », le service écrit la page et publie le template et les textes de
chaque lien (`details`).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

#: TRUST INSTAGRAM (« uniquement pour Instagram », 12/12/2026) et ELITE
#: INSTAGRAM (demandé le même jour). Twitter, Threads : jamais sans demande.
SERVEURS = {"1488331963575177247", "1578356194911715410"}
#: « jusqu'à 100. Mais après, ça fait beaucoup 100. […] jusqu'à 20 »
MAX = 20
#: « bridé à 5, et au-delà de 5, il faut juste une request »
AUTO = 5
#: Demandes gardées au registre (les plus anciennes tranchées partent).
DEMANDES_GARDEES = 500
_VERROU = threading.RLock()
#: Une demande plus vieille n'attend plus personne : le service répond en
#: quelques secondes, et un fichier resté là ne doit pas bloquer le VA à vie.
DEMANDE_PERIMEE_S = 180
_NOM_DEMANDE = re.compile(r"^(\d{5,25})_(\d{5,25})_([0-9a-f]{16})\.json$")
#: Le service refuse une demande plus longue (il la lit bornée).
DEMANDE_OCTETS_MAX = 4000


def _data() -> Path:
    return Path(__file__).resolve().parent / "data"


def _fichier() -> Path:
    return _data() / "liens_openscale.json"


def _dossier_demandes() -> Path:
    return _data() / "liens_openscale_demandes"


def _etat() -> Dict[str, Any]:
    import safe_json
    f = _fichier()
    d = safe_json.load_or_prev(f) if f.exists() else {}
    return d if isinstance(d, dict) else {}


def _etat_lu() -> Dict[str, Any]:
    """L'état pour LECTURE SEULE : l'objet est partagé entre tous les lecteurs
    (safe_json.load_cached), ne rien y modifier. Chaque menu redessiné relisait
    le fichier entier pour un seul lien ; c'était la première dépense du fil
    qui redessine les menus (20/12/2026)."""
    import safe_json
    try:
        d = safe_json.load_cached(_fichier(), {})
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def liens(gid: Any, uid: Any) -> List[str]:
    """Les adresses preess.me de ce VA, dans l'ordre (la 1re = son lien). Vide
    hors de SERVEURS, ou si le service ne lui en a pas encore donné."""
    if str(gid) not in SERVEURS:
        return []
    v = (_etat_lu().get("liens") or {}).get(f"{gid}:{uid}")
    return [str(u) for u in v if isinstance(u, str) and u.startswith("https://")][:MAX] \
        if isinstance(v, list) else []


def premier(gid: Any, uid: Any) -> str:
    """Son lien n°1 sur preess.me (« » s'il n'en a pas encore) : l'adresse que
    le menu montre sous « 🔗 Ton lien » à la place de GetMySocial (12/12/2026,
    « pour tout ce qu'Instagram […] uniquement des pages qu'on a, nous, du
    niveau de OpenScale »)."""
    urls = liens(gid, uid)
    return urls[0] if urls else ""


def en_attente(gid: Any, uid: Any) -> bool:
    """Une demande de ce VA attend-elle encore le service ?"""
    d = _dossier_demandes()
    if not d.is_dir():
        return False
    debut, maintenant = f"{gid}_{uid}_", time.time()
    for f in d.iterdir():
        try:
            if f.name.startswith(debut) and _NOM_DEMANDE.match(f.name) \
                    and maintenant - f.stat().st_mtime < DEMANDE_PERIMEE_S:
                return True
        except OSError:
            continue
    return False


def _dossier_images() -> Path:
    return _data() / "liens_openscale_images"


def demander(gid: Any, uid: Any, par: Any = "", corps: Optional[Dict[str, Any]] = None,
             images: Optional[Dict[str, Optional[bytes]]] = None) -> str:
    """Note une demande et rend son identifiant. Sans `corps` : un lien de
    plus. Avec : une page à modifier (demander_look, demander_modif).

    Le fichier est écrit À CÔTÉ du dossier puis déplacé dedans : le service
    part dès que le dossier n'est plus vide, il ne doit jamais y trouver un
    fichier à moitié écrit (ni un .tmp qu'il prendrait pour une demande).
    Les images partent AVANT la demande, dans leur propre dossier, sous
    l'identifiant de la demande : le service les prend de là, jamais d'un
    chemin écrit dans la demande."""
    did = secrets.token_hex(8)
    d = _dossier_demandes()
    d.mkdir(parents=True, exist_ok=True)
    nom = f"{gid}_{uid}_{did}.json"
    if not _NOM_DEMANDE.match(nom):
        raise ValueError("serveur ou VA illisible")
    contenu: Dict[str, Any] = {"cle": f"{gid}:{uid}", "par": str(par or ""), "quand": int(time.time())}
    contenu.update(corps or {})
    for quoi, octets in (images or {}).items():
        if not octets:
            continue
        if quoi not in ("photo", "fond"):
            raise ValueError("image inconnue")
        di = _dossier_images()
        di.mkdir(parents=True, exist_ok=True)
        tmp_i = _data() / f".liens_openscale_image_{did}_{quoi}.tmp"
        with open(tmp_i, "wb") as f:
            f.write(octets)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_i, di / f"{did}_{quoi}")
        contenu[quoi] = True
    texte = json.dumps(contenu, ensure_ascii=False)
    if len(texte.encode("utf-8")) > DEMANDE_OCTETS_MAX:
        raise ValueError("demande trop longue")
    tmp = _data() / f".liens_openscale_demande_{did}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texte)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, d / nom)
    return did


# ─── Chaque lien se modifie (12/12/2026) ─────────────────────────────
# Propriétaire : « rendre n'importe quelle page modifiable […] par défaut la
# page template générale, en rose. Et après, tu mets les différents templates,
# blonde et l'autre », « changer, c'est l'image en fond et les écritures »,
# puis « mets que celui de base déjà sur les liens et après c'est eux qui
# changent ». Le service a remis toutes les pages au template de base ; ici le
# VA choisit un template ou écrit les siens, lien par lien. Le service ne
# touche que la page : adresse, tracking, 80/20, pays et Telegram restent.
#: (clé, emoji, libellé), dans l'ordre du choix ; le 1er est celui de base.
LOOKS = (("general", "✨", "Général"), ("blonde", "🟡", "Blonde"), ("brune", "🟤", "Brune"))


def details(gid: Any, uid: Any) -> List[Dict[str, str]]:
    """Pour chaque lien du VA, dans l'ordre de liens() : {look, nom, bio,
    bouton} tels que le service les a lus sur la page ({} s'il ne l'a pas
    encore publié)."""
    n = len(liens(gid, uid))
    v = (_etat_lu().get("details") or {}).get(f"{gid}:{uid}")
    v = v if isinstance(v, list) else []
    return [{k: str(x) for k, x in v[i].items()} if i < len(v) and isinstance(v[i], dict) else {}
            for i in range(n)]


def demander_look(gid: Any, uid: Any, n: int, look: str, par: Any = "") -> str:
    """Le template `look` sur le lien n°n du VA."""
    if look not in {c for c, _e, _l in LOOKS}:
        raise ValueError("template inconnu")
    return demander(gid, uid, par, {"action": "look", "n": int(n), "look": look})


def demander_modif(gid: Any, uid: Any, n: int, par: Any = "", nom: Optional[str] = None,
                   bio: Optional[str] = None, bouton: Optional[str] = None,
                   photo: Optional[bytes] = None, fond: Optional[bytes] = None) -> str:
    """Ce que le VA a écrit dans la fenêtre, sur le lien n°n. None : inchangé
    (une bio « » est une bio effacée)."""
    corps: Dict[str, Any] = {"action": "modifier", "n": int(n)}
    for cle, v in (("nom", nom), ("bio", bio), ("bouton", bouton)):
        if v is not None:
            corps[cle] = str(v)
    return demander(gid, uid, par, corps, {"photo": photo, "fond": fond})


def basculer(gid: Any, uid: Any, actif: bool, par: Any = "", secondes: float = 45.0) -> Dict[str, Any]:
    """Met TOUTES les pages du VA en pause dans OpenScale, ou rallume celles que
    ce chemin a coupées. Rend {ok, erreur} ; sans lien publié : ok, rien à faire
    (le service n'en crée pas pour un VA coupé)."""
    if not liens(gid, uid):
        return {"ok": True, "erreur": ""}
    r = attendre(demander(gid, uid, par, {"action": "statut", "actif": bool(actif)}), secondes)
    if r and r.get("ok"):
        return {"ok": True, "erreur": ""}
    return {"ok": False, "erreur": str((r or {}).get("erreur") or "OpenScale n'a pas répondu, reclique dans un instant.")}


def resultat(did: str) -> Optional[Dict[str, Any]]:
    r = (_etat().get("resultats") or {}).get(str(did))
    return r if isinstance(r, dict) else None


def attendre(did: str, secondes: float = 60.0, pas: float = 1.0) -> Optional[Dict[str, Any]]:
    """Le résultat de la demande ({ok, url} ou {ok: False, erreur}), ou None
    si le service n'a pas répondu à temps."""
    fin = time.time() + secondes
    while True:
        r = resultat(did)
        if r is not None or time.time() >= fin:
            return r
        time.sleep(pas)


# ─── Les demandes au-delà de AUTO ────────────────────────────────────────
def _fichier_demandes() -> Path:
    return _data() / "liens_preess_demandes.json"


def _demandes() -> Dict[str, Any]:
    import safe_json
    f = _fichier_demandes()
    d = safe_json.load_or_prev(f) if f.exists() else {}
    return d if isinstance(d, dict) else {}


def _ecrire_demandes(d: Dict[str, Any]) -> None:
    import safe_json
    tranchees = sorted((k for k, x in d.items() if x.get("etat") != "attente"),
                       key=lambda k: int(d[k].get("quand") or 0))
    for k in tranchees[:max(0, len(d) - DEMANDES_GARDEES)]:
        d.pop(k, None)
    _data().mkdir(parents=True, exist_ok=True)
    safe_json.write(_fichier_demandes(), d)


def demande(did: Any) -> Dict[str, Any]:
    x = _demandes().get(str(did))
    return dict(x) if isinstance(x, dict) else {}


def demande_en_attente(gid: Any, uid: Any) -> str:
    """L'identifiant de la demande de ce VA qui attend le staff, ou « »."""
    for did, x in _demandes().items():
        if isinstance(x, dict) and x.get("etat") == "attente" \
                and str(x.get("gid")) == str(gid) and str(x.get("uid")) == str(uid):
            return str(did)
    return ""


def creer_demande(gid: Any, uid: Any, par: Any = "", salon: Any = "") -> Dict[str, Any]:
    """Note la demande AVANT toute réponse (disque, sous verrou) : un second
    clic, même rapide, la trouve. Rend {id, deja}."""
    with _VERROU:
        deja = demande_en_attente(gid, uid)
        if deja:
            return {"id": deja, "deja": True}
        d = _demandes()
        did = secrets.token_hex(5)
        d[did] = {"gid": str(gid), "uid": str(uid), "par": str(par or ""), "salon": str(salon or ""),
                  "etat": "attente", "quand": int(time.time())}
        _ecrire_demandes(d)
        return {"id": did, "deja": False}


def noter_demande(did: Any, **champs: Any) -> None:
    with _VERROU:
        d = _demandes()
        if isinstance(d.get(str(did)), dict):
            d[str(did)].update({k: str(v) for k, v in champs.items()})
            _ecrire_demandes(d)


def trancher(did: Any, etat: str, par: Any = "") -> bool:
    """Passe une demande EN ATTENTE à `etat` (acceptee, refusee, annulee).
    Faux si elle ne l'était plus : deux membres du staff qui cliquent en même
    temps ne créent pas deux liens."""
    with _VERROU:
        d = _demandes()
        x = d.get(str(did))
        if not isinstance(x, dict) or x.get("etat") != "attente":
            return False
        x.update(etat=etat, decide_par=str(par or ""), decide_quand=int(time.time()))
        _ecrire_demandes(d)
        return True


def rouvrir(did: Any) -> None:
    """Le lien n'a pas pu être créé après un ✅ : la demande attend de nouveau,
    ses boutons servent encore."""
    with _VERROU:
        d = _demandes()
        x = d.get(str(did))
        if isinstance(x, dict) and x.get("etat") == "acceptee":
            x.update(etat="attente")
            x.pop("decide_par", None)
            _ecrire_demandes(d)
