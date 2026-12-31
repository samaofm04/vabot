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

UNE LECTURE DE MYPULS NE FAIT PAS FOI SEULE : il rend parfois un dossier vide
ou en retard (31/12/2026). Le repère d'un fichier est lu une fois, ici, et ne
descend jamais sous le plus grand numéro déjà connu dans le dossier (noté pour
une photo, ou montré par MyPuls au dépôt de l'envoi) ; une photo n'est
oubliée que si le dossier, relu, ne la montre toujours pas.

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
#: Les pauses avant de relire un dossier que MyPuls rend vide, ou sans des
#: photos qu'on y connaît : il n'est cru que s'il le redit à chaque fois.
#: 4 secondes au plus, et seulement dans ce cas-là.
RELIRE_S = (2, 2)

_VERROU = threading.RLock()
_REVEIL = threading.Event()
#: Ce qui envoie en ce moment : l'écran y lit le pourcentage du fichier.
_ENVOYEUR: Any = None
_FIL: Optional[threading.Thread] = None
#: Comment lire un fichier selon l'écran qui l'envoie (« scripts » :
#: scripts_drive.octets). Sans entrée : la lecture donnée à demarrer().
LIRE: Dict[str, Callable[[str], Any]] = {}
#: (model, dossier) -> le plus récent média que MyPuls y a montré à relire(),
#: que les écrans appellent juste avant de déposer un envoi dans un dossier
#: qui existe déjà. deposer() le garde dans l'envoi : dans un dossier rempli à
#: la main, aucun numéro noté ne contredirait sinon une lecture vide.
_VUS: Dict[tuple, int] = {}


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


def _numero(v: Any, cle: str = "numero") -> int:
    """Un numéro MyPuls gardé dans le suivi : celui d'une photo arrivée, ou le
    `vu` d'un envoi. 0 : inconnu."""
    try:
        return int(v.get(cle) or 0)
    except (AttributeError, TypeError, ValueError):
        return 0                        # une ligne d'une autre forme n'arrête pas la file


def _of(mp, compte: int) -> bool:
    """Un compte OnlyFans ? MyPuls y montre un dossier en retard, souvent vide
    juste après l'envoi : ce qu'une lecture n'y montre pas ne prouve rien.
    Dans le doute, oui."""
    try:
        return bool(getattr(mp, "_est_of", lambda c: False)(compte))
    except Exception as x:                                        # noqa: BLE001
        print(f"[tenues] plateforme du compte {compte} illisible ({type(x).__name__}) : traite comme OnlyFans", flush=True)
        return True


def relire(model: str, dossier: str, mp) -> None:
    """Oublie les photos qui ne sont PLUS dans le dossier chez MyPuls. Le
    22/12/2026 il avait vidé 12/26 pour recommencer : le site les croyait
    encore dedans et ne renvoyait rien. Dans le doute, une photo reste « déjà
    là » : mieux vaut ne pas la renvoyer que la mettre en double.

    Une lecture ne suffit pas pour oublier. Le 31/12/2026, pendant l'envoi du
    script 3 d'Emma, MyPuls a rendu son dossier VIDE une fois, entre deux
    lectures justes : tombée ici, cette lecture aurait fait oublier tout le
    dossier, et les photos seraient reparties en double. Une photo n'est
    oubliée que si le dossier, relu après chaque pause de RELIRE_S, ne la
    montre à aucune lecture ; un dossier vraiment vidé le redit à chaque fois."""
    debut = int(time.time())
    doute: Optional[set] = None         # les photos qu'aucune lecture n'a montrées
    for tour, pause in enumerate((0, *RELIRE_S)):
        if pause:
            time.sleep(pause)
        try:
            compte = _compte(model)
            ids = [x["id"] for x in mp.contenu(compte, dossier)]
        except Exception as x:                                    # noqa: BLE001
            print(f"[tenues] contenu du dossier illisible : {type(x).__name__} {x}"[:200], flush=True)
            return
        if ids:
            _VUS[(model, str(dossier))] = max(_VUS.get((model, str(dossier)), 0), *ids)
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
            of = _of(mp, compte)
            partis = []
            for i, v in deja.items():
                if doute is not None and i not in doute:
                    continue            # une lecture d'avant la montrait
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
            revues = [i for i in doute or () if i in deja and i not in partis]
            if revues:
                print(f"[tenues] dossier {dossier} de {model} : {len(revues)} photos absentes d'une lecture, "
                      "pas de la suivante : gardees", flush=True)
            if partis and tour < len(RELIRE_S):
                doute = set(partis)     # pas cru sur une lecture : relu après la pause
                continue
            for i in partis:
                del deja[i]
            if partis:
                safe_json.write(FICHIER, d)
                print(f"[tenues] {len(partis)} photos de {model} ne sont plus dans le dossier {dossier}", flush=True)
            return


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
        vu = _VUS.get((model, str(dossier["id"])), 0)
        e = {"id": uuid.uuid4().hex[:12], "model": model, "dossier": dossier, "photos": l, "par": par, "source": source,
             "quand": int(time.time()), "raison": "", **({"suite": suite} if suite else {}),
             **({"desactivees": int(desactivees)} if desactivees else {}),
             # le plus récent média du dossier au dépôt : gardé avec l'envoi, il
             # vaut encore après un redémarrage, et pour un envoi déposé d'un
             # autre processus que celui de la file (31/12/2026)
             **({"vu": vu} if vu else {}),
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


def _repere(mp, model: str, compte: int, dossier: str, numeros: List[int]) -> int:
    """Le repère du fichier qui va partir : le plus récent média du dossier.
    Lu ICI, une fois ; noté dans la file, puis donné tel quel au dépôt. Le
    31/12/2026 (script 3 d'Emma, MYM), le dépôt le relisait de son côté et
    MyPuls lui a rendu le dossier vide : 005.png est parti avec le repère 0 et
    a reçu le numéro du plus vieux média du dossier, celui de 001.png ; puis
    006.png celui de 005.png. Le script aurait été rempli avec 14 médias sur 15.

    `numeros` : ceux déjà notés pour ce dossier (0 : inconnu), et le plus
    récent média que MyPuls y montrait au dépôt de l'envoi. Un média arrivé
    après eux porte un numéro plus grand : sous le plus grand d'entre eux, la
    lecture est vide ou en retard, et c'est lui le repère. Un dossier rendu
    vide alors qu'on y connaît des médias est d'abord relu après chaque pause
    de RELIRE_S : il peut contenir des médias que le site n'a jamais vus.
    Rien de tout cela n'arrête la file."""
    lu, relu = int(mp.repere(compte, dossier) or 0), 0
    while numeros and not lu and relu < len(RELIRE_S):
        time.sleep(RELIRE_S[relu])
        relu += 1
        try:
            lu = int(mp.repere(compte, dossier) or 0)
        except Exception as x:                                    # noqa: BLE001
            # la relecture est une précaution : qu'elle rate n'arrête pas l'envoi
            print(f"[tenues] relecture du dossier {dossier} de {model} ratee : {type(x).__name__} {x}"[:200], flush=True)
            break
    plancher = max(numeros or [0])
    if relu:
        print(f"[tenues] dossier {dossier} de {model} rendu vide alors que des medias y sont connus : relu {relu} fois, "
              + ("toujours vide" if not lu else "il les montre de nouveau"), flush=True)
    if lu < plancher:
        print(f"[tenues] dossier {dossier} de {model} : repere lu {lu}, sous le plus grand numero connu {plancher} ; {plancher} garde", flush=True)
    return max(lu, plancher)


def _remonte(suivi: str, plancher: int, nom: str) -> str:
    """Le suivi « clé|repère » d'un fichier repris, son repère jamais sous le
    plus grand numéro déjà connu dans le dossier. Ce qu'a écrit le code d'avant
    le 31/12/2026 peut porter le repère d'une lecture vide (0 pour 005.png) :
    repris tel quel après un redémarrage, il ferait dire arrivé, ou visible, un
    fichier qui ne l'est pas, avec le numéro d'un autre."""
    cle, barre, repere = suivi.rpartition("|")
    if not barre or not repere.isdigit() or int(repere) >= plancher:
        return suivi
    print(f"[tenues] {nom} repris : son repere {repere} est sous le plus grand numero connu {plancher} ; {plancher} garde", flush=True)
    return f"{cle}|{plancher}"


def _arrivee(mp, compte: int, dossier: str, p: Dict[str, Any], plancher: int = 0) -> str:
    """Après une coupure : le suivi de la photo si le dossier la montre, sinon
    vide. Un seul fichier part à la fois : un média plus récent est celui-ci."""
    suivi = _remonte(f"|{p['repere']}", plancher, p["nom"])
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
            # ce qu'on connaît du dossier : les numéros notés (0 : inconnu), et le
            # plus récent média que MyPuls y montrait quand l'envoi a été déposé
            numeros = [_numero(v) for v in _deja(d, e["model"], e["dossier"]["id"]).values()]
            numeros += [_numero(e, "vu")] if _numero(e, "vu") else []
        safe_json.write(FICHIER, d)
    if not p:
        return False
    global _ENVOYEUR
    _ENVOYEUR, mp.avance, mp.numero = mp, 0, None
    raison, media, compte, dossier = "", p.get("media") or "", _compte(e["model"]), e["dossier"]["id"]
    if _of(mp, compte):
        # OnlyFans : un dossier rendu vide ou en retard y est l'état normal, et
        # le numéro vient du service d'envoi sans avoir été vu dans le dossier.
        # Ni relecture ni plancher : le repère y reste la lecture, comme avant.
        numeros = []
    plancher = max(numeros or [0])

    def noter(**k) -> None:
        """Écrit tout de suite : après une coupure, un fichier reçu ne repart pas."""
        with _VERROU:
            d = _lire()
            next(x for x in next(x for x in d["envois"] if x["id"] == e["id"])["photos"] if x["id"] == p["id"]).update(k)
            safe_json.write(FICHIER, d)
    try:
        media = _remonte(media, plancher, p["nom"])
        if not media and p.get("doute"):
            media = _arrivee(mp, compte, dossier, p, plancher)
            noter(media=media, doute=False)
        if not media:
            repere = _repere(mp, e["model"], compte, dossier, numeros)
            noter(repere=repere)
            media = str(mp.envoyer(compte, dossier, p["nom"], LIRE.get(e.get("source", ""), lire)(p["id"]), repere=repere) or "")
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
            deja, numero = _deja(d, e["model"], e["dossier"]["id"]), mp.numero
            pris, n = {_numero(v): i for i, v in deja.items() if i != p["id"]}, _numero({"numero": numero})
            if n and n in pris:
                # un numéro ne désigne qu'un média : noté pour deux photos, il est
                # faux pour l'une d'elles, et le script qui se remplit ensuite en
                # sautait une sans le dire (001.png et 005.png d'Emma, 31/12/2026).
                # Inconnu (0, comme sur OnlyFans) : elle est alors comptée manquante.
                autre = next((x.get("nom") for y in d["envois"] for x in y.get("photos") or [] if x.get("id") == pris[n]), None) or pris[n]
                print(f"[tenues] {p['nom']} : le numero {numero} est deja celui de {autre} dans le dossier {e['dossier']['id']} "
                      f"de {e['model']} ; note inconnu (0)", flush=True)
                numero = 0
            deja[p["id"]] = {"media": media, "numero": numero, "quand": int(time.time())}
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
