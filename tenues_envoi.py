# -*- coding: utf-8 -*-
"""tenues_envoi.py — envoyer des photos de l'écran Tenues dans un dossier de
la médiathèque MyPuls, une par une, dans l'ordre choisi.

Propriétaire, 22/12/2026 : « avoir accès au folder qu'il y a sur MyPuls ou
pouvoir en créer, et envoyer un par un dans l'ordre, que tout soit nickel ».

L'ORDRE PASSE AVANT LA VITESSE. Un fichier ne part que si le précédent est
arrivé ET visible dans le dossier, traitement compris : une vidéo, plus lente,
serait sinon doublée par la photo d'après (« prendre ascendance »). Au premier
qui rate, l'envoi S'ARRÊTE, le dit, et reprend au même endroit.

JAMAIS DEUX FOIS LA MÊME dans un même dossier : `envoyes` garde ce qui y est
déjà parti. Une coupure en plein envoi ne dit pas si la photo est arrivée :
`repere` (le dernier média du dossier, noté juste avant) permet de regarder,
au lieu de renvoyer à l'aveugle.

Ce module ne publie rien et n'écrit à aucun fan : il range dans la
médiathèque, et ne sait rien faire d'autre.
"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import safe_json
import tenues_drive as td

FICHIER = td.BOT_DIR / "data" / "tenues_envois.json"


def comptes() -> Dict[str, int]:
    """Le compte MyPuls de chaque créatrice, sous son nom de livraisons
    Telegram (models_vault.py, la table du « + » d'Outfits et de Scripts) :
    son MYM, sinon son OnlyFans. Jusqu'au 30/12/2026 : une liste en dur ici,
    MYM seulement (« uniquement MYM », 22/12/2026) ; le 30/12/2026, il veut
    « pouvoir gérer les envois » des créatrices qu'il ajoute, qui sont souvent
    sur OnlyFans seul. Une créatrice sans compte n'a pas l'envoi (Sarah). Rien
    ne part jamais tout seul : chaque envoi vient de son clic."""
    import models_vault
    out = {}
    for e in models_vault.toutes():
        i = models_vault.compte_envoi(e)
        if i:
            out[e["livraisons"]] = i
    return out


GARDES = 30          # envois finis gardés pour l'écran
PHOTOS_MAX = 200
#: Le temps laissé à MyPuls pour montrer un fichier reçu, puis on s'arrête.
VISIBLE_S = {"mp4": 900, "mov": 900}
VISIBLE_DEFAUT_S = 180
REGARD_S = 3
#: Médias rendus par une lecture du dossier (tenues_mypuls.contenu).
PAGE = 48
#: Après une coupure, le temps de voir si la photo était quand même arrivée
#: (MYM met une vingtaine de secondes à montrer une image).
DOUTE_S = {"mp4": 300, "mov": 300}
DOUTE_DEFAUT_S = 90

_VERROU = threading.RLock()
_REVEIL = threading.Event()
#: Ce qui envoie en ce moment : l'écran y lit le pourcentage du fichier.
_ENVOYEUR: Any = None
_FIL: Optional[threading.Thread] = None
#: Comment lire un fichier selon l'écran qui l'envoie (« scripts » :
#: scripts_drive.octets). Sans entrée : la lecture donnée à demarrer().
LIRE: Dict[str, Callable[[str], Any]] = {}


class Refus(Exception):
    """Ce qui est dit tel quel à l'écran."""


class Perdu(Refus):
    """MyPuls a reçu le fichier mais ne l'a pas gardé : il faut le renvoyer."""


class Incertain(Refus):
    """La réponse s'est perdue à la fin : la photo est peut-être arrivée."""


def _lire() -> Dict[str, Any]:
    if not FICHIER.exists():
        return {"envois": [], "envoyes": {}}
    d = safe_json.load_or_prev(FICHIER)
    if not isinstance(d, dict):
        # vide voudrait dire « rien n'est parti » : tout repartirait en double
        raise Refus("Le suivi des envois est illisible.")
    return d


def _deja(d: Dict[str, Any], model: str, dossier: str) -> Dict[str, Any]:
    return d["envoyes"].setdefault(model, {}).setdefault(str(dossier), {})


def relire(model: str, dossier: str, mp) -> None:
    """Oublie les photos qui ne sont PLUS dans le dossier chez MyPuls. Le
    22/12/2026 il avait vidé 12/26 pour recommencer : le site les croyait
    encore dedans et ne renvoyait rien. Dans le doute, une photo reste « déjà
    là » : mieux vaut ne pas la renvoyer que la mettre en double."""
    debut = int(time.time())
    try:
        ids = [x["id"] for x in mp.contenu(_compte(model), dossier)]
    except Exception as x:                                        # noqa: BLE001
        print(f"[tenues] contenu du dossier illisible : {type(x).__name__} {x}"[:200], flush=True)
        return
    # MyPuls ne montre que les PAGE plus récents : plus vieux, on ne sait pas
    plancher = min(ids) if len(ids) >= PAGE else 0
    with _VERROU:
        d = _lire()
        deja = _deja(d, model, dossier)
        reperes = {}
        for i, v in deja.items():
            fin = str(v.get("media") or "").rsplit("|", 1)
            reperes[i] = int(fin[1]) if len(fin) == 2 and fin[1].isdigit() else None
        # OnlyFans ne rend pas de numéro, et MyPuls y montre un dossier en retard :
        # vu vide juste après l'envoi, il faisait oublier tout le dossier (52 photos
        # du FEED de Lexie, que la page disait jamais envoyées, 31/12/2026). Sans
        # numéro sur OnlyFans, une photo reste donc « déjà là ».
        try:
            of = bool(getattr(mp, "_est_of", lambda c: False)(_compte(model)))
        except Exception:                                         # noqa: BLE001
            of = True
        partis = []
        for i, v in deja.items():
            if int(v.get("quand") or 0) >= debut:
                continue
            if of and not v.get("numero"):
                continue
            if v.get("numero"):
                bas, haut = int(v["numero"]) - 1, int(v["numero"])
            elif reperes[i] is None:
                continue
            else:       # sans son numéro : entre son repère et celui de la suivante
                bas = reperes[i]
                haut = min([r for r in reperes.values() if r is not None and r > bas] or [float("inf")])
            if bas + 1 >= plancher and not any(bas < n <= haut for n in ids):
                partis.append(i)
        for i in partis:
            del deja[i]
        if partis:
            safe_json.write(FICHIER, d)
            print(f"[tenues] {len(partis)} photos de {model} ne sont plus dans le dossier {dossier}", flush=True)


def _compte(model: str) -> int:
    cs = comptes()
    if model not in cs:
        raise Refus("Pas de compte MyPuls relié à cette model.")
    return cs[model]


def _photos(model: str) -> Dict[str, str]:
    src = (td._lire_registre().get(model) or {}).get("sources") or {}
    return {i: td.nom_lisible(s["nom"]) for i, s in src.items() if s.get("nom")}


def dossiers(model: str, mp) -> List[Dict[str, Any]]:
    return [{"id": str(x["id"]), "nom": x["nom"]} for x in mp.dossiers(_compte(model))]


def creer_dossier(model: str, nom: str, mp) -> Dict[str, Any]:
    nom = " ".join(str(nom or "").split())[:60]
    if not nom:
        raise Refus("Donne un nom au dossier.")
    with _VERROU:                       # un double clic ne crée pas deux dossiers
        for x in dossiers(model, mp):
            if td._cle(x["nom"]) == td._cle(nom):
                raise Refus(f"« {x['nom']} » existe déjà : choisis-le dans la liste.")
        return {"id": str(mp.creer(_compte(model), nom)), "nom": nom}


def _refuser(d: Dict[str, Any], model: str, photos: List[str], connues: Dict[str, str]) -> None:
    if any(i not in connues for i in photos):
        raise Refus("Une des photos n'est plus dans l'écran. Recharge la page.")
    if not photos:
        raise Refus("Aucune photo cochée.")
    if len(set(photos)) > PHOTOS_MAX:
        raise Refus(f"{PHOTOS_MAX} photos au plus par envoi.")
    bloque = next((e for e in d["envois"] if e["etat"] == "arrete" and e["model"] == model), None)
    if bloque:
        # 30/12/2026 : « déjà en cours » s'affichait pour un envoi ARRÊTÉ (refusé
        # par la limite du jour d'OnlyFans) : il ne comprenait pas ce qui bloquait
        raise Refus(f"L'envoi vers « {bloque['dossier'].get('nom', '')} » est arrêté ({bloque.get('raison') or 'sans raison'}) : "
                    "reprends-le ou arrête-le avant d'en lancer un autre.")
    # un envoi en cours n'empêche plus d'en préparer un autre : il attend son
    # tour (propriétaire, 31/12/2026 : « si je sélectionne le lifestyle pour
    # les sans tenue, après je prends un autre truc et je l'envoie sur feed »)


def verifier(model: str, photos: List[str], connues: Dict[str, str]) -> None:
    """Ce qui ferait refuser l'envoi, su avant de créer un dossier pour lui."""
    _compte(model)
    with _VERROU:
        _refuser(_lire(), model, photos, connues)


def _garder(envois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Borne l'historique sans toucher à la file : seuls des envois FINIS
    sortent, les plus anciens d'abord. La coupe aux 30 dernières lignes
    emportait aussi un envoi en cours, en file ou arrêté : il disparaissait sans
    un mot dès que 30 autres étaient déposés après lui (31/12/2026 : 11 scripts
    d'Emma en attente dans une file qui comptait déjà 30 lignes)."""
    trop = sum(1 for x in envois if x.get("etat") == "fini") - GARDES
    if trop <= 0:
        return envois
    reste = []
    for x in envois:
        if trop > 0 and x.get("etat") == "fini":
            trop -= 1
        else:
            reste.append(x)
    return reste


def deposer(model: str, dossier: Dict[str, Any], photos: List[str], par: str = "",
            connues: Optional[Dict[str, str]] = None, source: str = "tenues",
            suite: Optional[Dict[str, Any]] = None, desactivees: int = 0) -> str:
    """Met un envoi dans la file, dans l'ordre reçu. `connues` : ce que l'écran
    a le droit d'envoyer ({id: nom}) ; par défaut, les photos de Tenues.
    `suite` : ce que l'écran fera des médias une fois arrivés (voir arrives).
    `desactivees` : combien de photos cochées il avait désactivées et que
    l'écran a laissées : gardé dans l'envoi, pour que sa fenêtre le dise."""
    _compte(model)
    connues, vues, l = _photos(model) if connues is None else connues, set(), []
    with _VERROU:
        d = _lire()
        _refuser(d, model, photos, connues)
        deja = _deja(d, model, dossier["id"])
        for i in photos:
            if i not in vues:
                vues.add(i)
                l.append({"id": i, "nom": connues[i], "etat": "deja" if i in deja else "attente"})
        e = {"id": uuid.uuid4().hex[:12], "model": model, "dossier": dossier, "photos": l, "par": par, "source": source,
             "quand": int(time.time()), "raison": "", **({"suite": suite} if suite else {}),
             **({"desactivees": int(desactivees)} if desactivees else {}),
             "etat": "fini" if not any(p["etat"] == "attente" for p in l)
             else "file" if any(x["etat"] in ("en_cours", "file") and x["model"] == model for x in d["envois"])
             else "en_cours"}
        d["envois"] = _garder(d["envois"] + [e])
        safe_json.write(FICHIER, d)
    _REVEIL.set()
    return e["id"]


def agir(model: str, envoi: str, action: str) -> None:
    """reprendre (la photo ratée repart), sauter (elle est laissée), arreter."""
    with _VERROU:
        d = _lire()
        e = next((x for x in d["envois"] if x["id"] == envoi and x["model"] == model), None)
        if not e or e["etat"] == "fini":
            return
        if action == "arreter":
            # la photo en route finit d'arriver ; les suivantes ne partent pas
            for p in e["photos"]:
                if p["etat"] in ("attente", "rate"):
                    p["etat"] = "laisse"
            if not any(p["etat"] == "envoi" for p in e["photos"]):
                e["etat"] = "fini"
        elif action in ("reprendre", "sauter") and e["etat"] == "arrete":
            for p in e["photos"]:
                if p["etat"] == "rate":
                    p["etat"] = "attente" if action == "reprendre" else "laisse"
            e["etat"] = "en_cours" if any(p["etat"] == "attente" for p in e["photos"]) else "fini"
        for p in e["photos"]:
            if p["etat"] == "laisse" and p.get("media"):
                # reçue par MyPuls : la renvoyer un jour ferait un double
                _deja(d, model, e["dossier"]["id"])[p["id"]] = {"media": p["media"], "quand": int(time.time())}
        e["raison"] = "" if e["etat"] != "arrete" else e["raison"]
        safe_json.write(FICHIER, d)
    _REVEIL.set()


def etat(model: str, source: str = "tenues") -> Dict[str, Any]:
    """Le dernier envoi de CET écran : la file est commune, l'affichage non."""
    with _VERROU:
        d = _lire()
    l = [e for e in d["envois"] if e["model"] == model and e.get("source", "tenues") == source]
    # montré : celui qui tourne (ou arrêté), sinon le premier en file, sinon le dernier
    vu = next((e for e in l if e["etat"] in ("en_cours", "arrete")), None) or next((e for e in l if e["etat"] == "file"), None) \
        or (l[-1] if l else None)
    for p in (vu["photos"] if vu else []):
        if p["etat"] == "envoi":
            p["pct"] = 100 if p.get("media") else int(getattr(_ENVOYEUR, "avance", 0) or 0)
    # le nom de chaque dossier déjà servi, pour marquer une photo partie ailleurs
    # que dans le dossier choisi (31/12/2026)
    noms = {str(e["dossier"]["id"]): e["dossier"].get("nom", "") for e in d["envois"] if e["model"] == model}
    return {"envoi": vu,
            "file": [{"id": e["id"], "dossier": e["dossier"].get("nom", ""), "photos": sum(1 for p in e["photos"] if p["etat"] == "attente")}
                     for e in l if e["etat"] == "file" and e is not vu],
            "envoyes": {k: sorted(v) for k, v in (d["envoyes"].get(model) or {}).items()},
            "noms": noms}


def arrives(model: str, source: str) -> List[Dict[str, Any]]:
    """Les envois finis de cet écran qui ont une suite, avec le numéro MyPuls
    de chaque fichier arrivé ({id du Drive: numéro})."""
    with _VERROU:
        d = _lire()
    out = []
    for e in d["envois"]:
        if e["model"] == model and e.get("source") == source and e["etat"] == "fini" and e.get("suite"):
            la = (d["envoyes"].get(model) or {}).get(str(e["dossier"]["id"])) or {}
            out.append({"id": e["id"], "dossier": e["dossier"], "suite": e["suite"],
                        "numeros": {p["id"]: str((la.get(p["id"]) or {}).get("numero") or "") for p in e["photos"] if p["etat"] in ("fait", "deja")}})
    return out


def _suivante(d: Dict[str, Any]):
    """La photo à envoyer. Un envoi en file (« file ») passe quand sa model n'a
    plus d'envoi en cours ni arrêté : un arrêt attend sa réponse, la file aussi.
    Une photo arrivée entre-temps par un envoi d'avant dans le même dossier
    n'est pas renvoyée : elle devient « déjà là »."""
    for e in d["envois"]:
        if e["etat"] == "file" and not any(x["model"] == e["model"] and x["etat"] in ("en_cours", "arrete") for x in d["envois"]):
            e["etat"] = "en_cours"
        if e["etat"] == "en_cours":
            deja = _deja(d, e["model"], e["dossier"]["id"])
            for p in e["photos"]:
                if p["etat"] == "attente" and p["id"] in deja and not p.get("media"):
                    p["etat"] = "deja"
                elif p["etat"] == "attente":
                    return e, p
            e["etat"] = "fini"
    return None, None


def au_demarrage() -> None:
    """Un fichier « en route » quand le site s'est arrêté. Reçu par MyPuls : on
    reprend à l'attente. Sinon on ne sait pas s'il est arrivé : le dossier est
    regardé avant de renvoyer ; sans repère pour le faire, on demande."""
    with _VERROU:
        d = _lire()
        touche = False
        for e in d["envois"]:
            for p in e["photos"]:
                if p["etat"] == "envoi" and p.get("media"):
                    p["etat"], touche = "attente", True
                elif p["etat"] == "envoi" and p.get("repere") is not None:
                    p["etat"], p["doute"], touche = "attente", True, True
                elif p["etat"] == "envoi":
                    p["etat"], e["etat"], touche = "rate", "arrete", True
                    e["raison"] = f"Coupure pendant « {p['nom']} ». Regarde dans MyPuls si elle y est."
        if touche:
            safe_json.write(FICHIER, d)


def _attendre(mp, compte: int, dossier: str, media: str, nom: str) -> None:
    """Rend la main quand le fichier est visible dans le dossier."""
    fin = time.time() + VISIBLE_S.get(nom.rsplit(".", 1)[-1].lower(), VISIBLE_DEFAUT_S)
    while not mp.visible(compte, dossier, media):
        if time.time() >= fin:
            raise Refus("MyPuls l'a reçue mais ne la montre pas encore dans le dossier.")
        time.sleep(REGARD_S)


def _arrivee(mp, compte: int, dossier: str, p: Dict[str, Any]) -> str:
    """Après une coupure : le suivi de la photo si le dossier la montre, sinon
    vide. Un seul fichier part à la fois : un média plus récent est celui-ci."""
    suivi = f"|{p['repere']}"
    fin = time.time() + DOUTE_S.get(p["nom"].rsplit(".", 1)[-1].lower(), DOUTE_DEFAUT_S)
    while not mp.visible(compte, dossier, suivi):
        if time.time() >= fin:
            return ""
        time.sleep(REGARD_S)
    print(f"[tenues] {p['nom']} etait deja arrivee : pas renvoyee", flush=True)
    return suivi


def une(mp, lire: Callable[[str], bytes]) -> bool:
    """Envoie UN fichier et attend de le voir. False quand la file est vide."""
    with _VERROU:
        d = _lire()
        e, p = _suivante(d)
        if p:
            p["etat"] = "envoi"
        safe_json.write(FICHIER, d)
    if not p:
        return False
    global _ENVOYEUR
    _ENVOYEUR, mp.avance, mp.numero = mp, 0, None
    raison, media, compte, dossier = "", p.get("media") or "", _compte(e["model"]), e["dossier"]["id"]

    def noter(**k) -> None:
        """Écrit tout de suite : après une coupure, un fichier reçu ne repart pas."""
        with _VERROU:
            d = _lire()
            next(x for x in next(x for x in d["envois"] if x["id"] == e["id"])["photos"] if x["id"] == p["id"]).update(k)
            safe_json.write(FICHIER, d)
    try:
        if not media and p.get("doute"):
            media = _arrivee(mp, compte, dossier, p)
            noter(media=media, doute=False)
        if not media:
            noter(repere=mp.repere(compte, dossier))
            media = str(mp.envoyer(compte, dossier, p["nom"], LIRE.get(e.get("source", ""), lire)(p["id"])) or "")
            if not media:
                raise Refus("MyPuls n'a pas confirmé la réception.")
            noter(media=media)
        _attendre(mp, compte, dossier, media, p["nom"])
    except Exception as x:                                        # noqa: BLE001
        if isinstance(x, Perdu):
            noter(media="")
        if isinstance(x, Incertain):
            noter(doute=True)
        raison = str(x) if isinstance(x, Refus) else f"{type(x).__name__} {x}"[:160]
        print(f"[tenues] envoi de {p['nom']} rate : {raison}", flush=True)
    with _VERROU:
        d = _lire()
        e = next(x for x in d["envois"] if x["id"] == e["id"])
        q = next(x for x in e["photos"] if x["id"] == p["id"])
        if raison:
            q["etat"], e["etat"], e["raison"] = "rate", "arrete", f"Arrêt à « {p['nom']} » : {raison}"
        else:
            q["etat"] = "fait"
            _deja(d, e["model"], e["dossier"]["id"])[p["id"]] = {"media": media, "numero": mp.numero, "quand": int(time.time())}
            if not any(x["etat"] == "attente" for x in e["photos"]):
                e["etat"] = "fini"
        safe_json.write(FICHIER, d)
    return True


def _boucle(mp, lire) -> None:
    try:
        au_demarrage()
    except Exception as x:                                        # noqa: BLE001
        print(f"[tenues] reprise des envois : {type(x).__name__} {x}", flush=True)
    while True:
        try:
            reste = une(mp, lire)
        except Exception as x:                                    # noqa: BLE001
            print(f"[tenues] file des envois : {type(x).__name__} {x}", flush=True)
            reste = False
            time.sleep(30)
        if not reste:
            _REVEIL.wait(60)
            _REVEIL.clear()


def demarrer(mp, lire: Callable[[str], bytes]) -> None:
    global _FIL
    if _FIL is None or not _FIL.is_alive():
        _FIL = threading.Thread(target=_boucle, args=(mp, lire), name="tenues-envoi", daemon=True)
        _FIL.start()
