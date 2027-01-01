# -*- coding: utf-8 -*-
"""scripts_site.py — l'onglet « Scripts » (menu Vault), la copie des scripts
d'OnlyChat sur le site, model par model.

Propriétaire, 27/12/2026 : « un truc qui s'appelle script […] en bas de
Vault », « je veux tout pareil », « si je les modifie au niveau d'OnlyChat ça
les modifie également » ; le nom est celui du dossier du vault ; et « des
messages entre […] pour mes chatteurs […] qui ne sera pas présente au niveau
de OnlyChat ».

Ce qui est gardé, par model, dans data/scripts_site/<model>.json : le script
tel que le site le montre, et `base`, la dernière version vue sur OnlyChat.
C'est `base` qui dit qui a changé : OnlyChat seul (le site suit), le site seul
(il reste à envoyer), ou les deux (le propriétaire choisit, rien n'est écrasé).

Rien ne part tout seul vers OnlyChat : un envoi, un interrupteur, un
rangement sont toujours un clic. Les messages « nego », « entre », « debut » et
« fin » n'ont pas de place dans la forme envoyée (onlychat_mcp.pour_envoi) ;
ceux d'« apres » servent aux deux : l'IA d'OnlyChat, et les chatteurs sur MyPuls.

Depuis le 31/12/2026, pour le marché français : un script de MyPuls dont le
titre porte ONLYCHAT arrive ici tout seul (copie, jamais l'inverse sans un
clic), et c'est lui que l'écran montre. Propriétaire : « s'il y a un script où
on retrouve OnlyChat au niveau de MyPuls, il apparaît ici […] ça lui fait un
copier-coller, et ici on peut le travailler », « s'il n'y a pas [ONLYCHAT dans
le titre], ils ne vont pas apparaître sur mon site ». Les autres scripts
restent dans le fichier, comptés sous la liste, jamais écartés sans le dire.
"""
from __future__ import annotations

import collections
import copy
import datetime
import difflib
import html
import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import onlychat_mcp as oc
import safe_json
import scripts_drive as sd
import scripts_mypuls as smp       # il importe ce module aussi : ne s'en servir que dans les fonctions

BOT_DIR = Path(__file__).resolve().parent
DOSSIER = BOT_DIR / "data" / "scripts_site"
VUES = DOSSIER / "vues"
#: Au-delà, ouvrir la page relit OnlyChat en fond.
FRAIS_S = 120
VAULT_S = 600
#: Au-delà, un script ONLYCHAT de MyPuls est relu en entier même si sa ligne
#: n'a pas bougé : `updated_at` ne change pas quand on retouche une étape (vu le
#: 31/12/2026 : deux scripts de Lola modifiés à 03 h 16 gardaient leur date du
#: 05/10). Ouvrir l'onglet ou cliquer sur ⟳ relit tout de suite.
MP_ENTIER_S = 600
#: Le plus qu'un clic attend la fin d'une relecture déjà en route.
ATTENTE_S = 90
#: La longueur d'un message d'après (OnlyChat n'en prend pas plus).
MAX_APRES = 1000

#: Les models et leurs comptes (MYM, OnlyFans) : models_vault.py, la table que
#: le propriétaire remplit lui-même par le « + ». Jusqu'au 30/12/2026, deux
#: listes en dur ici (SUR_OF, SEULEMENT_OF) et fiches_modeles.MODELES.
#: OnlyChat ne sert QUE le marché français. Propriétaire, 30/12/2026 : « le
#: truc marché US, c'est pas branché », « le marché français où je fais ça
#: pour l'instant ». Une model
#: US prend ses dossiers, ses médias et ses scripts sur MyPuls, jamais sur
#: OnlyChat, même si une clé y montre une créatrice du même nom.
MARCHE_ONLYCHAT = "fr"

_VERROU = threading.RLock()
_SYNCHRO: Dict[str, Dict[str, Any]] = {}
_CACHE: Dict[str, Any] = {}
_PLACES = threading.BoundedSemaphore(4)
#: Posés par register().
_MYPULS: Callable[[str, Dict[str, Any]], Dict[str, Any]] = lambda o, a: {"erreur": "MyPuls n'est pas branché ici."}
_COMPTES: Callable[[], Dict[int, Dict[str, Any]]] = lambda: {}
#: Le verrou de l'empreinte (scripts_cle.Verrou), posé par register() quand le
#: site lui passe `proprietaire`. Sans lui (les tests, une copie), pas de verrou.
_CLE: Any = None
#: Remplaçable par les tests : l'attente quand MyPuls dit « Rate limit ».
_pause: Callable[[float], None] = time.sleep


class Refus(RuntimeError):
    """Une demande que le site ne peut pas suivre, dite en clair."""


def _norme(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


# ------------------------------------------------------------- la marque ----

#: Ce qui, dans le titre d'un script, dit « celui-ci est pour OnlyChat ». Pas
#: suivi d'une lettre : « ONLY CHATTE » et « OnlyChatter » ne sont pas la marque
#: (leur nom serait parti sur OnlyChat sous « … TE »).
MARQUE = re.compile(r"only\s*chat(?![a-zà-öø-ÿ])", re.I)
#: Ce qui colle la marque au reste du titre : « 19. LIT · ONLYCHAT ». Sans les
#: parenthèses ni les crochets : avec eux, « 30. NUIT · ONLYCHAT (copie) »
#: partait sous « 30. NUIT copie) » et « 19. LIT (rouge) · ONLYCHAT » sous
#: « 19. LIT (rouge ». Ils ne partent qu'en paire, autour de la marque seule.
_COLLE = r"[\s·•|/:_—–-]*"
_ENTOUREE = r"[(\[{]\s*" + MARQUE.pattern + r"\s*[)\]}]"
_AVEC_COLLE = re.compile(_COLLE + r"(?:" + _ENTOUREE + r"|" + MARQUE.pattern + r")" + _COLLE, re.I)
_A_LA_FIN = re.compile(r"(?:" + _COLLE + _ENTOUREE + r"|" + _COLLE + MARQUE.pattern + r")\s*$", re.I)


def marque(nom: Any) -> bool:
    return bool(MARQUE.search(str(nom or "")))


def sans_marque(nom: Any) -> str:
    """Le nom tel qu'OnlyChat le porte : « 19. LIT · ONLYCHAT » -> « 19. LIT ».
    Un nom fait de la seule marque reste entier : jamais un nom vide."""
    t = str(nom or "").strip()
    return _AVEC_COLLE.sub(" ", t).strip() or t


def _nom_site(ici: str, la: str) -> str:
    """Le nom à garder sur le site quand OnlyChat dit `la`. Seule la marque
    les sépare : celui du site reste. Renommé là-bas : son nouveau nom, avec
    la marque du site remise — sans elle le script sortirait de l'écran."""
    if not marque(ici) or marque(la):
        return la
    if sans_marque(ici) == la.strip():
        return ici
    fin = _A_LA_FIN.search(ici)
    suite = fin.group(0).rstrip() if fin else ""
    if not suite.strip():
        suite = " · ONLYCHAT"
    elif re.match(r"[\w(\[{]", suite):
        suite = " " + suite             # la marque collée au nom, ou le nom fait d'elle seule
    return la.strip() + suite


def _nom_oc(s: Dict[str, Any]) -> str:
    """Le nom qui part sur OnlyChat : sans la marque, qui ne sert qu'à MyPuls
    et au site. Sauf si le script d'OnlyChat la porte déjà dans son propre
    nom : on ne le renomme pas dans son dos."""
    return s["nom"].strip() if marque((s.get("base") or {}).get("nom")) else sans_marque(s["nom"])


# ------------------------------------------------------------- les models ----

#: Un seul fil à la fois relit la liste des models sur OnlyChat.
_RELIT_CREATEURS = threading.Lock()


def _createurs(force: bool = False) -> List[Dict[str, Any]]:
    """Les models de l'organisation OnlyChat, relues toutes les 10 min. En
    cas de panne, la dernière liste connue."""
    if not oc.cles():
        return []
    c = _CACHE.get("createurs")
    if c and not force and time.time() - c[0] < VAULT_S:
        return c[1]
    # Un autre fil relit déjà : la liste connue, sans attendre ni retenter.
    # Sans ça, douze vignettes demandées ensemble pendant une panne passaient
    # toutes le contrôle d'âge avant le premier échec (la remise en cache ne
    # venait qu'après) : 36 essais réseau, et autant de fils du site — il en
    # a 16 pour tout youl4b.com — pendus à OnlyChat. Sans liste connue, la
    # panne déjà notée est redite tout de suite ; sinon, ou sur un clic
    # (`force`), on attend son tour.
    p = _CACHE.get("createurs_panne")
    if not _RELIT_CREATEURS.acquire(blocking=force or not (c or p)):
        if c:
            return c[1]
        raise oc.Erreur(p[1], p[2])
    try:
        c = _CACHE.get("createurs")     # celui qui tenait le verrou vient peut-être de finir
        if c and not force and time.time() - c[0] < VAULT_S:
            return c[1]
        p = _CACHE.get("createurs_panne")
        if p and not force and time.time() - p[0] < 60:
            raise oc.Erreur(p[1], p[2])
        try:
            l = oc.createurs()
        except oc.Erreur as ex:
            # En panne : un seul nouvel essai par minute. Sans ça, chaque requête
            # de l'onglet (une par vignette) refaisait trois essais réseau, et tout
            # l'écran attendait, même pour une model qui ne passe pas par OnlyChat.
            if c:
                _CACHE["createurs"] = (time.time() - VAULT_S + 60, c[1])
                return c[1]
            garde = safe_json.load(DOSSIER / "createurs.json", None)
            # une liste vide ne dit rien : la prendre pour vraie affichait « cette
            # model n'est pas dans l'organisation de la clé » au lieu de la panne
            if isinstance(garde, list) and garde:
                _CACHE["createurs"] = (time.time() - VAULT_S + 60, garde)
                return garde
            # ni liste en mémoire ni fichier (premier démarrage pendant la
            # panne) : l'échec aussi est retenu une minute
            _CACHE["createurs_panne"] = (time.time(), str(ex), ex.code)
            raise
        _CACHE["createurs"] = (time.time(), l)
        _CACHE.pop("createurs_panne", None)
        safe_json.write(DOSSIER / "createurs.json", l, backup=False)
        return l
    finally:
        _RELIT_CREATEURS.release()


def models(createurs: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Les models de l'agence d'abord, puis les autres d'OnlyChat. Lola,
    Amelia et Julia y sont deux fois, MYM et OnlyFans : ce sont deux comptes,
    avec chacun ses scripts. Le lien se fait par le pseudo du compte ou le
    prénom ; deux comptes OnlyFans du même prénom : aucun n'est choisi à sa
    place, ils sont montrés à part."""
    import marche
    import models_vault
    cs = list(createurs if createurs is not None else [])
    out, pris = [], set()
    envoi = sd.te.comptes()

    def relier(nom: str, pf: str, pseudo: str, mk: str) -> str:
        """La créatrice OnlyChat de ce compte : MYM par le pseudo ou le
        prénom, OnlyFans par le prénom, et jamais pour le marché US : une
        créatrice OnlyChat du même nom qu'une model US reste alors à part,
        du côté FR."""
        if mk != MARCHE_ONLYCHAT:
            return ""
        if pf == "mym":
            eux = [c for c in cs if c["plateforme"] == "mym" and _norme(c["nom"]) in (_norme(pseudo), _norme(nom))][:1]
        else:
            eux = [c for c in cs if c["plateforme"] != "mym" and _norme(c["nom"]) == _norme(nom)]
            eux = eux if len(eux) == 1 else []
        pris.update(c["id"] for c in eux)
        return eux[0]["id"] if eux else ""
    for v in models_vault.toutes():
        mk = marche.de(v["cle"])
        for c in v["comptes"]:
            out.append({"cle": v["cle"] + ("" if c["plateforme"] == "mym" else "-of"), "nom": v["nom"],
                        "compte": c["pseudo"] if c["plateforme"] == "mym" else v["nom"], "mypuls": c["mypuls"],
                        "plateforme": c["plateforme"], "oc": relier(v["nom"], c["plateforme"], c["pseudo"], mk),
                        "marche": mk, "onlychat": mk == MARCHE_ONLYCHAT, "livraisons": v["livraisons"],
                        # l'onglet Drive : sur le compte où partent ses envois
                        "drive": bool(c["mypuls"]) and envoi.get(v["livraisons"]) == c["mypuls"]})
    for c in cs:
        if c["id"] not in pris:
            # une créatrice d'OnlyChat est du marché d'OnlyChat, même si son
            # nom est celui d'une model US (l'ancienne « 𝓁𝑒𝓍𝒾𝑒 » d'OnlyChat)
            out.append({"cle": "oc-" + re.sub(r"[^A-Za-z0-9_-]", "", c["id"]), "nom": c["nom"], "compte": c["nom"],
                        "marche": MARCHE_ONLYCHAT, "onlychat": True,
                        "plateforme": c["plateforme"], "oc": c["id"]})
    return out


def _dk(m: Dict[str, Any]) -> str:
    """La clé des envois du Drive (tenues_envoi, scripts_drive) : le nom de
    livraisons de la créatrice, pas la clé de ses scripts (« -of »)."""
    return m.get("livraisons") or m["cle"]


def model(cle: str) -> Dict[str, Any]:
    try:
        cs = _createurs()
    except oc.Erreur:
        cs = []
    m = next((x for x in models(cs) if x["cle"] == cle), None)
    if not m:
        raise Refus("Model inconnue.")
    return m


def _compte_mypuls(m: Dict[str, Any]) -> Optional[int]:
    """Le compte MyPuls de la model, None si elle n'en a pas (une créatrice
    vue seulement sur OnlyChat). MyPuls muet : Refus, ce n'est pas « aucun »."""
    try:
        comptes = _COMPTES()
    except RuntimeError as e:
        raise Refus(f"MyPuls ne répond pas ({str(e)[:120]}).")
    # l'id choisi dans Vault › Models d'abord ; sinon, par le pseudo
    n = m.get("mypuls") if m.get("mypuls") in comptes else None
    n = n if n is not None else next((i for i, c in comptes.items() if _norme(c.get("nom")) == _norme(m["compte"])
                                      and str(c.get("plateforme")).upper().startswith("MYM" if m["plateforme"] == "mym" else "OF")), None)
    return None if n is None else int(n)


def _mypuls_id(m: Dict[str, Any]) -> int:
    n = _compte_mypuls(m)
    if n is None:
        raise Refus(f"{m['nom']} n'a pas de compte relié sur MyPuls.")
    return n


# ------------------------------------------------------------- le fichier ----

def _fichier(cle: str) -> Path:
    return DOSSIER / f"{re.sub(r'[^A-Za-z0-9_-]', '', cle)}.json"


def lire(cle: str) -> Dict[str, Any]:
    d = safe_json.load(_fichier(cle), {})
    d = d if isinstance(d, dict) else {}
    # paires : média du vault MyPuls -> le même sur OnlyChat ; apparies : ce
    # qu'on a su faire de chaque dossier (voir _apparier)
    for k, v in (("scripts", {}), ("dossiers", []), ("corbeille", []), ("descriptions", {}), ("medias", {}), ("lu", 0),
                 ("paires", {}), ("apparies", {})):
        d.setdefault(k, v)
    return d


def _cases(d: Dict[str, Any]) -> None:
    """La case « Chauffe » de chaque étape, remise d'accord avec ses lignes. À
    chaque écriture de la fiche, d'où qu'elle vienne : les fonctions qui
    déplacent des lignes n'ont pas à y penser."""
    for s in (d.get("scripts") or {}).values():
        for e in s.get("etapes") or []:
            if "chauffe" in e:
                e["chauffe"] = _chauffe(e["chauffe"], e.get("entre") or [])
                if not e["chauffe"]:
                    del e["chauffe"]


def _ecrire(cle: str, d: Dict[str, Any]) -> None:
    _cases(d)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(_fichier(cle), d):
        raise Refus("Écriture impossible sur le serveur : rien n'est enregistré.")


def _jeter(d: Dict[str, Any], s: Dict[str, Any], motif: str) -> None:
    """Une version qu'on remplace reste 200 fois dans la corbeille du model."""
    d["corbeille"] = ([{"le": time.time(), "motif": motif, "script": copy.deepcopy(s)}] + d["corbeille"])[:200]


# ------------------------------------------------------------- comparer ----

def forme(s: Dict[str, Any]) -> Dict[str, Any]:
    """Ce qui compte pour dire « pareil » : le contenu envoyé, sans les ids
    (OnlyChat en refait) ni les messages réservés au site. Le nom se compare
    sans la marque ONLYCHAT : elle ne part pas là-bas."""
    def med(l):
        return [f"{m['src']}:{m['id']}" for m in l]
    return {"nom": sans_marque(s["nom"]), "description": s["description"].strip(), "strict": bool(s["strict"]),
            "heures": float(s["heures"]), "depensiers": bool(s["depensiers"]),
            "etapes": [{"message": e["message"].strip(), "avant": e["avant"].strip(), "prix": e["prix"], "promo": bool(e["promo"]),
                        "prix_promo": e["prix_promo"] if e["promo"] else 0, "medias": med(e["medias"]), "rythme": e["rythme"],
                        "suite": bool(e["suite"]), "attendre": bool(e["attendre"]),
                        "apres": [[p["texte"].strip(), int(p["delai"]), med(p["medias"])] for p in e["apres"]]} for e in s["etapes"]]}


def differences(avant: Optional[Dict[str, Any]], apres: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ce qui change, en lignes lisibles : {ou, quoi, avant, apres}. `ou` est
    le numéro de l'étape, 0 pour le script lui-même."""
    b = forme(apres)
    a = forme(avant) if avant else {**{k: "" for k in b}, "etapes": []}
    out = [{"ou": 0, "quoi": k, "avant": a[k], "apres": b[k]} for k in b if k != "etapes" and a[k] != b[k]
           and (avant or k in ("nom", "description"))]
    for i in range(max(len(a["etapes"]), len(b["etapes"]))):
        x = a["etapes"][i] if i < len(a["etapes"]) else None
        y = b["etapes"][i] if i < len(b["etapes"]) else None
        if x is None or y is None:
            out.append({"ou": i + 1, "quoi": "ajoutee" if x is None else "retiree", "avant": (x or {}).get("message", ""), "apres": (y or {}).get("message", "")})
            continue
        for k in y:
            if x[k] != y[k]:
                if k == "medias":
                    out.append({"ou": i + 1, "quoi": k, **smp.ecart_medias(x[k], y[k])})
                    continue
                if k == "apres":
                    out += _ecarts_apres(i + 1, x[k], y[k])
                    continue
                out.append({"ou": i + 1, "quoi": k, "avant": x[k], "apres": y[k]})
    return out


def _ecarts_apres(ou: int, a: List[Any], b: List[Any]) -> List[Dict[str, Any]]:
    """Les après-médias d'une étape, un par ligne : ajouté (`avant` à None),
    retiré (`apres` à None) ou changé. L'équipe les réécrit aussi, sur MyPuls :
    la fenêtre disait « 2 → 2 », et un texte qu'il n'avait jamais vu partait à
    l'IA sur son clic."""
    paires: Dict[int, int] = {}                 # place dans `b` -> place dans `a`
    for meme in (lambda x, y: x == y, lambda x, y: x[0] == y[0]):
        for j, y in enumerate(b):
            i = next((i for i, x in enumerate(a) if i not in paires.values() and meme(x, y)), None) if j not in paires else None
            if i is not None:
                paires[j] = i
    paires.update(_reecrites([x[0] for x in a], [y[0] for y in b], set(range(len(a))) - set(paires.values()), set(range(len(b))) - set(paires)))

    def dit(x):
        return {"texte": x[0], "delai": x[1], "medias": len(x[2])}
    out = [{"ou": ou, "quoi": "apres", "avant": dit(a[i]), "apres": None} for i in range(len(a)) if i not in paires.values()]
    for j, y in enumerate(b):
        if j not in paires:
            out.append({"ou": ou, "quoi": "apres", "avant": None, "apres": dit(y)})
        elif a[paires[j]] != y:
            x = a[paires[j]]
            out.append({"ou": ou, "quoi": "apres", "avant": dit(x), "apres": dit(y), **({"medias": smp.ecart_medias(x[2], y[2])} if x[2] != y[2] else {})})
    suite = [paires[j] for j in sorted(paires)]
    if suite != sorted(suite):
        out.append({"ou": ou, "quoi": "apres_ordre"})
    return out


def etat_de(s: Dict[str, Any]) -> str:
    """site : jamais envoyé · prive : gardé hors d'OnlyChat · conflit · a_envoyer
    · absent : effacé là-bas · pareil."""
    if s.get("prive"):
        return "prive"
    if not s.get("oc_id"):
        return "site"
    if s.get("absent"):
        return "absent"
    if s.get("conflit"):
        return "conflit"
    return "pareil" if s.get("base") and forme(s) == forme(s["base"]) else "a_envoyer"


# --------------------------------------------------- recevoir d'OnlyChat ----

_LIBRES = ("actif", "premier", "ordre", "dossier", "groupe", "cree", "maj")


def _vide(nom: str) -> Dict[str, Any]:
    return {"cle": uuid.uuid4().hex[:12], "oc_id": "", "nom": nom, "description": "", "strict": False, "heures": 1.5, "depensiers": False,
            "etapes": [], "actif": False, "premier": False, "ordre": None, "dossier": "", "groupe": "", "cree": "", "maj": "",
            "debut": [], "fin": [], "orphelins": [], "vault": "", "prive": False, "v": 1}


def _greffer(s: Dict[str, Any], r: Dict[str, Any], par_place: bool = False) -> None:
    """Met dans `s` le contenu d'OnlyChat `r`, en gardant les messages des
    chatteurs. Ils suivent leur étape par son id ; après un envoi
    (`par_place`), l'étape neuve prend son id à la même place. Ceux d'une
    étape disparue vont dans `orphelins`, jamais à la poubelle sans le dire."""
    vieux = s["etapes"]
    par_id = {e["id"]: e for e in vieux if e.get("id")}
    neuves, repris = [], set()
    la_mp = collections.Counter(x.strip() for x in _lignes_mp((s.get("mp") or {}).get("base")))
    ici_mp = collections.Counter([x.strip() for e in vieux for x, _ in _lignes_de(e)] + [x.strip() for k in ("debut", "fin") for x in s.get(k) or []])
    for i, e in enumerate(copy.deepcopy(r["etapes"])):
        v = par_id.get(e["id"]) or (vieux[i] if par_place and i < len(vieux) else None)
        if v is not None and v["cle"] not in repris:
            e["cle"], e["nego"], e["entre"] = v["cle"], v.get("nego") or [], v.get("entre") or []
            if v.get("chauffe"):
                e["chauffe"] = v["chauffe"]
            # À la liaison, la copie venue de MyPuls porte déjà les après-médias
            # en lignes des chatteurs : ils y seraient écrits une deuxième fois.
            neufs = collections.Counter(_apres_dits(e)) - collections.Counter(_apres_dits(v))
            if s.get("base"):
                # Ensuite, seulement celui que l'équipe a passé aux chatteurs (il
                # était un après-média) : « Garder celle d'OnlyChat » le rendait à
                # l'étape et le laissait aussi là. Seulement s'ils l'avaient alors plus
                # de fois que MyPuls : écrit exprès dans les deux cases, il y reste.
                etaient = collections.Counter(_apres_dits(next((b for b in s["base"]["etapes"] if b.get("id") == e["id"]), {})))
                neufs = collections.Counter({x: min(n, etaient[x], n + ici_mp[x] - la_mp[x]) for x, n in neufs.items() if la_mp[x]})
            if +neufs:
                for ou, k in [(e, "nego"), (e, "entre")] + ([(s, "fin")] if i == len(r["etapes"]) - 1 else []):
                    l = list(ou.get(k) or [])
                    for x in [x for x in l if x.strip() in neufs]:
                        if neufs[x.strip()] > 0:
                            neufs[x.strip()] -= 1
                            l.remove(x)
                            ou[k] = l
            e["mp_id"] = v.get("mp_id") or ""       # l'étape de MyPuls qu'elle copie, si elle en copie une
            repris.add(v["cle"])
        else:
            e["cle"], e["nego"], e["entre"], e["mp_id"] = uuid.uuid4().hex[:8], [], [], ""
        neuves.append(e)
    for v in vieux:
        perdus = [t for t in (v.get("nego") or []) + (v.get("entre") or []) if t.strip()]
        if v["cle"] not in repris and perdus:
            s["orphelins"] = (s.get("orphelins") or []) + perdus
    s["etapes"] = neuves
    for k in ("description", "strict", "heures", "depensiers"):
        s[k] = r[k]
    s["nom"] = _nom_site(s["nom"], r["nom"])
    s.pop("conflit", None)


def _cle_nom(nom: Any) -> str:
    """Pour retrouver un script par son nom, marque à part. Un nom sans lettre
    ni chiffre (des émojis seuls) se compare tel quel, jamais comme « vide »."""
    x = sans_marque(nom)
    return _norme(x) or x


def _etape_nue(e: Dict[str, Any]) -> bool:
    """L'étape n'a que ce que MyPuls connaît : ni message d'avant, ni promo,
    ni messages d'après, ni rythme à elle."""
    return (not e["avant"].strip() and not e["promo"] and not e["apres"] and e["rythme"] == "normal"
            and not e["suite"] and bool(e["attendre"]))


def _nu(s: Dict[str, Any]) -> bool:
    """Le script n'a que ce que MyPuls connaît (nom, messages, prix, médias) :
    rien de ce qui ne vit que sur OnlyChat n'y a encore été écrit ici."""
    return (not s["description"].strip() and not s["strict"] and float(s["heures"]) == 1.5 and not s["depensiers"]
            and all(_etape_nue(e) for e in s["etapes"]))


_ADRESSE = re.compile(r"(?:https?://|\burl:\s*)\S+", re.I)


def _sans_adresse(e: BaseException, texte: bool = True) -> str:
    """Une erreur, pour le journal : son type, son code HTTP et, si `texte`,
    son message sans aucune adresse. L'adresse d'un média est signée (48 h) :
    « 403 Client Error … for url: <adresse> » la recopiait en clair dans le
    journal du bot. Pour un téléchargement, pas de message du tout : une
    coupure réseau porte le chemin et la signature sans « https:// » devant."""
    code = getattr(getattr(e, "response", None), "status_code", None)
    dit = _ADRESSE.sub("<adresse>", str(e))[:300] if texte else ""
    return " ".join(x for x in (type(e).__name__, str(code or ""), dit) if x)


#: Ce qui a déjà été dit au journal : une ligne quand ça change, pas une par relecture.
_DEJA_DIT: Dict[str, str] = {}


def _dire(quoi: str, texte: str) -> None:
    if _DEJA_DIT.get(quoi) != texte:
        _DEJA_DIT[quoi] = texte
        if texte:
            print(texte, flush=True)


def _memes_etapes(ici: List[Any], la: List[Any], paires: Dict[str, str]) -> bool:
    """Les étapes du site (`_ici(s)[1]`) et celles de MyPuls (`_la(base)[1]`)
    sont-elles les mêmes ? Un média d'OnlyChat sans jumeau connu (« oc: ») ne se
    compare pas, et « pas comparable » n'est pas « différent » : sur OnlyFans,
    où rien ne s'apparie, chaque réunion rangeait les transitions dans
    « orphelins » pour de bon, et chaque lien par le nom demandait de choisir
    entre deux versions identiques. Mêmes messages, mêmes prix, autant de
    médias : ce sont les mêmes étapes. Seul le média sans jumeau connu ne se
    compare pas : les autres se comparent toujours, et un média de MyPuls qui a
    déjà son jumeau ailleurs n'est pas celui-là (un seul « oc: » dans le script
    faisait passer deux médias connus et différents pour « les mêmes », et le
    choix n'était pas proposé)."""
    return len(ici) == len(la) and all(
        a == p and b == q and len(x) == len(y) and all(i == j or (str(i).startswith("oc:") and j not in paires) for i, j in zip(x, y))
        for (a, b, x), (p, q, y) in zip(ici, la))


def _meler(ou: Dict[str, Any], k: str, la: List[str], e: Optional[Dict[str, Any]]) -> None:
    """Les lignes bleues d'une place (`ou[k]`) réunies à celles que MyPuls y a
    (`la`) : l'ordre de MyPuls, où les chatteurs les lisent, et chaque ligne que
    le site a en plus derrière celle qu'elle suit ici. Ajoutées à la fin, celles
    de MyPuls y changeaient d'ordre à l'écriture suivante, sans que personne ait
    rien touché. Une ligne que l'étape `e` tient en « négociation » ne part pas
    là-bas (voir smp.voulu) : si MyPuls la porte, elle passe à sa place, sinon
    elle serait en double ici, ou retirée là-bas."""
    ici, nego = list(ou.get(k) or []), list((e or {}).get("nego") or [])
    suite = iter(ici)
    if all(x in suite for x in la):
        return                              # le site porte déjà tout cela, dans cet ordre
    for x in _en_plus(la, [], ici)[1]:
        if x in nego:
            nego.remove(x)
    if e is not None:
        e["nego"] = nego
    out, reste, j = list(la), collections.Counter(la), 0
    for x in ici:
        if reste[x] > 0:
            reste[x] -= 1
            j = (out.index(x, j) if x in out[j:] else out.index(x)) + 1
        else:
            out.insert(j, x)
            j += 1
    ou[k] = out


def _a_sa_place(s: Dict[str, Any], lieux: List[Tuple[Dict[str, Any], str, List[str], Dict[str, Any]]]) -> None:
    """À la liaison, avant _meler place par place (`lieux` : où, le champ, ce que
    MyPuls y tient, l'étape dont la négociation compte) : une ligne bleue que les
    deux ont, rangée ailleurs ici, va où MyPuls la tient — les chatteurs la lisent
    là. Sans ça chaque place la croyait en plus : deux fois ici, puis écrite deux
    fois là-bas. Celle qui attendait dans « à replacer » et que MyPuls tient à une
    place n'attend plus."""
    trop = [collections.Counter(ou.get(k) or []) - collections.Counter(la) for ou, k, la, _ in lieux]
    for n, (ou, k, la, e) in enumerate(lieux):
        manque = collections.Counter(la) - collections.Counter(ou.get(k) or []) - collections.Counter((e or {}).get("nego") or [])
        for x in manque.elements():
            q = min((q for q in range(len(lieux)) if trop[q][x] > 0), key=lambda q: abs(q - n), default=None)
            if q is not None:
                trop[q][x] -= 1
                l = list(lieux[q][0][lieux[q][1]])
                del l[len(l) - 1 - l[::-1].index(x)]
                lieux[q][0][lieux[q][1]] = l
            elif x in (s.get("orphelins") or []):
                s["orphelins"] = list(s["orphelins"])
                s["orphelins"].remove(x)


def _du_connu(connu: Dict[str, Any]) -> Dict[str, Any]:
    """La version connue de MyPuls (`_vu`), remise en script : pour la proposer au choix."""
    sm = _vide(connu["nom"])
    if connu.get("lignes_mp"):
        sm["lignes_mp"] = connu["lignes_mp"]
    sm["debut"], sm["fin"] = list(connu["debut"]), list(connu["fin"])
    for e in connu["etapes"]:
        sm["etapes"].append({**_etape(e["message"], e["prix"], e["medias"], e["entre"]), "mp_id": e.get("mp_id") or ""})
    return sm


def _reunir(d: Dict[str, Any], s: Dict[str, Any], c: Dict[str, Any]) -> None:
    """`s`, relié à OnlyChat et travaillé ici, et `c`, la copie brute que MyPuls
    vient de donner sous le même nom avec la marque, ne font qu'un script. `s`
    garde son contenu et son lien, prend le titre de MyPuls et son suivi ; `c`
    part à la corbeille du site. Comme pour un script de « Tout importer »
    rebaptisé là-bas (_ranger_mypuls). Si les deux ne disent pas la même chose,
    rien n'est écrasé : les deux versions attendent un choix."""
    inverse = {v: k for k, v in d["paires"].items()}
    _jeter(d, c, "réunie au script déjà relié à OnlyChat")
    _jeter(d, s, "avant de prendre le titre ONLYCHAT de MyPuls")
    connu = c["mp"].get("base") or {}
    memes = _memes_etapes(_ici(s, inverse)[1], _la(connu)[1], d["paires"])
    # Les deux dans la langue de MyPuls : un après-média ou une négociation d'ici,
    # que la copie porte en ligne bleue, est la même ligne (pas une de plus).
    derniere = ((connu.get("etapes") or [{}])[-1].get("mp_id") or "") if memes else ""
    plan = _plat(s, memes)
    plan_c = _plat(c, bool(derniere and c["etapes"] and c["etapes"][-1].get("mp_id") == derniere))
    # Né de MyPuls (« Tout importer ») : ses lignes bleues en viennent déjà, et
    # on ne sait pas lesquelles il avait reçues. Une ligne de la copie qu'il n'a
    # pas a pu être retirée ou réécrite ici exprès : remise dans son étape, elle
    # revenait à côté de sa version réécrite. Elle attend dans « orphelins » —
    # rien de bleu ne se perd, rien ne se remet en place tout seul.
    ne_la_bas = bool(s.get("mypuls"))
    if memes and not ne_la_bas:
        smp.fin_unique(s)               # (rangée ici sous la dernière étape, là-bas à « la fin » : la même ligne arrivait en double)
    if memes:
        # Mêmes étapes que MyPuls (`connu`), à la même place : chacune prend SON
        # numéro, et les lignes bleues que la copie garde sous ce numéro. Pas
        # par la place dans `c` : une copie déjà reliée a pu suivre OnlyChat
        # (étape ajoutée, retirée ou déplacée là-bas), ses étapes ne sont alors
        # plus celles de MyPuls une à une — la transition allait à la mauvaise
        # étape, ou nulle part, et l'écran disait « pareil ».
        par_mp = {e["mp_id"]: e for e in c["etapes"] if e.get("mp_id")}
        if not ne_la_bas:
            _a_sa_place(s, [(s, "debut", c.get("debut") or [], {})]
                        + [(a, "entre", (par_mp.get(b.get("mp_id") or "") or {}).get("entre") or [], a) for a, b in zip(s["etapes"], connu.get("etapes") or [])]
                        + [(s, "fin", c.get("fin") or [], s["etapes"][-1] if s["etapes"] else {})])
        for a, b in zip(s["etapes"], connu.get("etapes") or []):
            a["mp_id"] = b.get("mp_id") or ""
            sienne = par_mp.get(a["mp_id"]) or {}
            if not ne_la_bas:
                # (exemplaire par exemplaire, comme _suivre : le même message
                # deux fois à une étape de la copie arrive deux fois)
                _meler(a, "entre", sienne.get("entre") or [], a)
                a["nego"] = (a.get("nego") or []) + _en_plus(sienne.get("nego") or [], [], a.get("nego") or [])[1]
                if sienne.get("chauffe"):
                    a["chauffe"] = (a.get("chauffe") or []) + sienne["chauffe"]     # (rangée par _cases à l'écriture)
    if not ne_la_bas:
        ailleurs = collections.Counter() if memes else collections.Counter([x for e in s["etapes"] for x in (e.get("entre") or []) + (e.get("nego") or [])])
        # … ni celle qu'il tient à l'autre bout (au début ici, à la fin là-bas)
        bout = {k: collections.Counter() if memes else collections.Counter(s.get(o) or []) - collections.Counter(c.get(o) or [])
                for k, o in (("debut", "fin"), ("fin", "debut"))}
        for k in ("debut", "fin"):
            la = []
            for x in c.get(k) or []:        # (étapes différentes : la ligne que le site tient dans une étape n'est pas doublée ici)
                if bout[k][x] > 0 and x not in (s.get(k) or []):
                    bout[k][x] -= 1
                elif ailleurs[x] > 0 and x not in (s.get(k) or []):
                    ailleurs[x] -= 1
                else:
                    la.append(x)
            _meler(s, k, la, s["etapes"][-1] if memes and k == "fin" and s["etapes"] else None)
    # Tout ce que la copie porte de bleu et que le script ne porte pas encore,
    # où que ce soit — étapes différentes, étape que MyPuls n'a pas, script né
    # de MyPuls — attend dans « orphelins ». Rien de bleu ne se perd, et c'est
    # compté : la copie porte un message deux fois, le script une, il en attend
    # un (jugés par le texte, les deux se fondaient en un seul).
    n_ici = collections.Counter([x for e in s["etapes"] for x in (e.get("entre") or []) + (e.get("nego") or [])]
                                + list(s.get("debut") or []) + list(s.get("fin") or []) + list(s.get("orphelins") or []))
    rang: collections.Counter = collections.Counter()
    a_part = list(s.get("orphelins") or [])
    for x in (list(c.get("orphelins") or []) + [x for e in c["etapes"] for x in (e.get("entre") or []) + (e.get("nego") or [])]
              + list(c.get("debut") or []) + list(c.get("fin") or [])):
        rang[x] += 1
        if x.strip() and rang[x] > n_ici[x]:
            a_part.append(x)
    s["orphelins"] = a_part
    _en_cases(s, plan, plan_c)
    s["nom"], s["mp"], s["v"] = c["nom"], c["mp"], s.get("v", 1) + 1
    if not memes and connu:
        # Deux contenus : rien n'est écrasé, et le choix est proposé (« Changé
        # ici et sur MyPuls »), comme quand la copie prend le lien. Avant : le
        # contenu d'OnlyChat à l'écran, « Pas pareil que MyPuls », et aucun
        # bouton vers la version de MyPuls. Refaite d'après ce que MyPuls en
        # dit, pas d'après `c` : une copie déjà reliée porte des médias d'OnlyChat.
        # (`reuni` : le site n'a jamais porté la version connue, voir _ranger_mypuls ;
        # `jamais` : il n'a même rien reçu d'elle, voir _reprendre)
        s["mp"]["conflit"] = {**_du_connu(connu), "reuni": True, **({} if ne_la_bas else {"jamais": True})}
    elif memes:
        smp.a_comparer(s, connu, inverse)
    smp.perimer(s)                      # (une version envoyée avant la réunion n'a pas les lignes bleues de la copie)
    s["vault"] = s.get("vault") or c.get("vault") or ""
    del d["scripts"][c["cle"]]


def _comme_mypuls(s: Dict[str, Any], r: Dict[str, Any], paires: Dict[str, str]) -> bool:
    """À la liaison : la copie venue de MyPuls et le script d'OnlyChat
    disent-ils la même chose, sur ce que MyPuls connaît ? Les médias se
    comparent par leurs paires : un média du vault sans jumeau connu n'est
    « pareil » à aucun."""
    def chez_oc(l):
        return [x["id"] if x["src"] == "oc" else paires.get(x["id"], "mym:" + x["id"]) for x in l]

    def dit(x):
        return str(x or "").replace("\r\n", "\n").strip()
    return (sans_marque(s["nom"]) == sans_marque(r["nom"]) and len(s["etapes"]) == len(r["etapes"])
            and all(dit(a["message"]) == dit(b["message"]) and round(float(a["prix"]), 2) == round(float(b["prix"]), 2)
                    and chez_oc(a["medias"]) == [x["id"] for x in b["medias"]] for a, b in zip(s["etapes"], r["etapes"])))


def _miroir(s: Dict[str, Any]) -> bool:
    """Un script du site qui n'est que le reflet de celui d'OnlyChat : jamais
    retouché ici, aucun message pour les chatteurs."""
    return bool(s.get("oc_id") and s.get("base") and not s.get("touche") and not s.get("mypuls")
                and not s.get("mp") and not s.get("conflit") and not s.get("debut") and not s.get("fin") and not s.get("orphelins")
                and not any(e.get("nego") or e.get("entre") for e in s["etapes"]) and forme(s) == forme(s["base"]))


def recevoir(cle: str, distants: List[Dict[str, Any]], dossiers: List[Dict[str, Any]], attente: Any = (),
             depuis: Optional[float] = None) -> Dict[str, int]:
    """Range dans le site ce que montre OnlyChat. Rend ce qui s'est passé.
    `attente` : les noms dont la copie de MyPuls n'a pas encore ses médias
    appariés ; leur script d'OnlyChat ne change pas de main ce tour-là.
    `depuis` : quand cette lecture d'OnlyChat a commencé. Un script envoyé
    d'ici depuis est plus neuf que ce qu'elle a lu : il attend le tour suivant
    (sinon l'ancienne version revenait sur le site, dite « pareil », et le
    script tout juste créé passait pour effacé là-bas).
    Une ligne `leger` (relecture après un bouton de la liste) ne porte que les
    réglages du script : eux seuls sont repris."""
    n = {"nouveaux": 0, "suivis": 0, "conflits": 0, "absents": 0, "relies": 0, "ambigus": 0}
    ambigus: List[str] = []
    separes: List[str] = []
    prises: List[Tuple[str, Any]] = []

    def parti(s: Dict[str, Any]) -> bool:
        return bool(depuis and float(s.get("envoye") or 0) >= depuis)
    with _VERROU:
        d = lire(cle)
        par_oc = {s["oc_id"]: s for s in d["scripts"].values() if s.get("oc_id")}
        la_bas = {r["oc_id"] for r in distants}
        for r in distants:
            s = par_oc.get(r["oc_id"])
            if s is not None and parti(s):
                continue
            if r.get("leger"):
                if s is not None:
                    for k in _LIBRES:
                        s[k] = r[k]
                    s.pop("absent", None)
                continue
            nr = _cle_nom(r["nom"])
            seul = sum(1 for x in distants if _cle_nom(x["nom"]) == nr) == 1
            # Sans lien — ou dont le script d'OnlyChat n'existe plus : effacé
            # là-bas puis refait sous le même nom, la copie restait « Effacé sur
            # OnlyChat » pour toujours, et le script vivant, sans la marque,
            # caché derrière « Les voir ». (Déjà vu absent à une lecture
            # d'avant : une liste incomplète, une fois, ne fait changer personne
            # de script.)
            libres = [x for x in d["scripts"].values() if not x.get("prive")
                      and (not x.get("oc_id") or (x.get("absent") and x["oc_id"] not in la_bas and not parti(x)))]
            # la copie de MyPuls (ou un script du site) qui porte ce nom, marque à part
            marques = [x for x in libres if marque(x["nom"]) and _cle_nom(x["nom"]) == nr]
            if seul and len(marques) > 1 and (s is None or not marque(s["nom"])):
                # plusieurs titres marqués pour un seul script là-bas : le site ne choisit pas, et le dit
                n["ambigus"] += 1
                ambigus.append(f"« {r['nom']} » ({len(marques)})")
            # (pas ce tour-ci si la copie attend ses paires : elle prendrait le lien
            # sans pouvoir se comparer, et resterait en « deux versions » pour de bon)
            if s is not None and seul and len(marques) == 1 and not marque(s["nom"]) and nr not in attente:
                c = marques[0]
                if _miroir(s):
                    # le script d'OnlyChat était arrivé ici avant sa copie de MyPuls :
                    # son reflet, jamais retouché, laisse le lien à la copie
                    _jeter(d, s, "remplacé par sa copie ONLYCHAT de MyPuls")
                    c["vault"] = c.get("vault") or s.get("vault") or ""
                    del d["scripts"][s["cle"]]
                    del par_oc[r["oc_id"]]
                    s = None
                elif not s.get("mp") and c.get("mp") and not c.get("touche") and not c["mp"].get("conflit"):
                    # Retouché ici (ou avec des messages bleus) : il garde son
                    # travail et son lien, et prend le titre et le suivi de la
                    # copie, restée brute. Avant : la copie brute à l'écran,
                    # « Pas encore sur OnlyChat », son envoi refusé, et le script
                    # travaillé — celui qui tourne là-bas — caché derrière « Les voir ».
                    # (Aussi la copie dont l'ancien script d'OnlyChat a été effacé :
                    # écartée parce qu'elle gardait son numéro, elle restait « Effacé
                    # sur OnlyChat » pour toujours, et le script refait, caché.)
                    par_oc.pop(c.get("oc_id") or "", None)
                    _reunir(d, s, c)
                    n["relies"] += 1
                else:
                    # deux scripts travaillés pour un seul là-bas : le site ne choisit pas, et le dit
                    separes.append(f"« {r['nom']} »")
            if s is None:
                # Relié par le nom, mais seulement à un script qui porte la
                # marque : sans ça, un homonyme sans marque (les anciens dossiers
                # « 19 » à « 23 » de Lola) prenait le lien de la copie. Sans
                # marque, un seul cas : un envoi parti d'ici dont la réponse
                # s'est perdue — c'est bien le même script.
                tentes = [x for x in libres if not marque(x["nom"]) and x.get("tente") and _cle_nom(x["tente"].get("nom")) == nr
                          and time.time() - float(x["tente"].get("le") or 0) < 86400]
                memes = marques or tentes
                s = memes[0] if len(memes) == 1 and seul else None
                if s is None:
                    s = _vide(r["nom"])
                    d["scripts"][s["cle"]] = s
                else:
                    n["relies"] += 1
                    if s.get("oc_id"):
                        # son script d'OnlyChat a été effacé, celui-ci porte son nom :
                        # c'est sa suite. Le contenu reste, pas les numéros de l'ancien
                        # (étapes, messages d'après) ni ce qu'on savait de lui.
                        par_oc.pop(s["oc_id"], None)
                        for k in ("base", "conflit", "absent"):
                            s.pop(k, None)
                        for e in s["etapes"]:
                            e["id"] = ""
                            for q in e["apres"]:
                                q["id"] = ""
                s["oc_id"] = r["oc_id"]
                s.pop("tente", None)
                par_oc[r["oc_id"]] = s
                n["nouveaux"] += 1
            base = s.get("base")
            for k in _LIBRES:
                s[k] = r[k]
            s.pop("absent", None)
            if base and forme(r) == forme(base):
                # OnlyChat n'a pas bougé : ce que le site a changé reste
                s["base"] = r
                s.pop("conflit", None)
                continue
            ici, la = forme(s), forme(r)
            touche = ici != forme(base) if base else bool(s["etapes"])
            if ici == la or (not base and s.get("mp") and _nu(s) and _comme_mypuls(s, r, d["paires"])):
                # pareil — ou, à la liaison, pareil sur tout ce que MyPuls
                # connaît : le reste (description, messages d'après, rythme)
                # n'existe que sur OnlyChat, le site le prend
                _greffer(s, r, par_place=True)
            elif touche:
                s["conflit"] = r
                n["conflits"] += 1
                continue
            else:
                _greffer(s, r)
                n["suivis"] += 1
            s["base"], s["v"] = r, s.get("v", 0) + 1
        for i, s in par_oc.items():
            if i not in la_bas and not s.get("absent") and not parti(s):
                s["absent"] = time.time()
                n["absents"] += 1
        entiere = not any(r.get("leger") for r in distants)
        # Un envoi dont le site n'a pas su la fin (réponse perdue, site coupé) :
        # OnlyChat porte cette version, alors MyPuls la reçoit aussi ; sinon elle
        # n'est pas passée, et ne part nulle part. Avant : OnlyChat à jour, MyPuls
        # resté à l'ancienne version, et « pas encore envoyé » à l'écran.
        for s in d["scripts"].values():
            p = s.get("part")
            if not p or (cle, s["cle"]) in _ENVOIS or (depuis and float(p["ecrit"]) >= depuis):
                continue                # (encore en route, ou partie pendant cette lecture)
            r = next((r for r in distants if s.get("oc_id") and r["oc_id"] == s["oc_id"]), None)
            if (r or {}).get("leger") or (r is None and (not entiere or _cle_nom(s["nom"]) in attente)):
                continue                # (pas relue cette fois-ci)
            if r and forme(r) == p["forme"]:
                prises.append((s["cle"], (float(p["le"]), p["envoi"])))
            else:
                s.pop("part")
        d["dossiers"] = dossiers
        if entiere:
            # (une relecture légère n'a relu aucun script : pas de « Relu à l'instant »)
            d["lu"] = time.time()
        _ecrire(cle, d)
        for sid, avec in prises:
            smp.demander(cle, sid, parti=avec)      # (`part` s'efface là : coupé avant, la relecture suivante recommence)
    if entiere:
        # Une relecture légère ne compte pas les noms (ses lignes sortent avant) :
        # elle ne dit rien, et n'efface pas ce qui a été dit — sinon la ligne
        # revenait au journal après chaque bouton de la liste.
        _dire(f"ambigus-{cle}", f"[scripts] {cle} : plusieurs scripts du site portent le même nom avec la marque, aucun n'est relié à OnlyChat : "
                                 f"{', '.join(sorted(ambigus))}" if ambigus else "")
        _dire(f"separes-{cle}", f"[scripts] {cle} : deux scripts du site pour un seul d'OnlyChat (l'un relié, l'autre marqué ONLYCHAT), "
                                 f"le site ne les réunit pas : {', '.join(sorted(separes))}" if separes else "")
    return n


#: Ce que l'appariement a répondu pour une copie à la dernière relecture
#: entière : (model, script) -> raisons. En mémoire : la copie jamais comparée
#: est réessayée à chaque relecture entière, qui le refait.
_POURQUOI: Dict[Tuple[str, str], List[str]] = {}


def _lire_onlychat(m: Dict[str, Any], leger: bool = False) -> Dict[str, int]:
    """`leger` : après un bouton de la liste (allumer, premier, ranger). Seuls
    les réglages ont pu bouger, et ils sont dans la ligne de list_scripts
    (vérifié le 31/12/2026 sur 15 scripts ; get_script, lui, ne rend ni
    l'ordre, ni le dossier, ni « premier »). Un script déjà connu n'est donc
    pas relu en entier. Sans ça chaque clic relisait tous les scripts un par
    un : à 30 scripts, le troisième clic de la minute restait pendu au
    limiteur d'OnlyChat (90 lectures par minute)."""
    t0 = time.time()
    qui = {"creatorId": m["oc"], "platform": m["plateforme"]}
    dossiers = [{"id": str(x.get("id")), "nom": str(x.get("name") or ""), "ordre": x.get("order") or 0,
                 "actif": x.get("isActive")} for x in oc.liste(oc.appeler("list_script_folders", qui), "folders") if x.get("id")]
    distants = []
    connus = {s["oc_id"]: s["base"] for s in lire(m["cle"])["scripts"].values() if s.get("oc_id") and s.get("base")}
    for x in oc.pages("list_scripts", qui, "scripts"):
        garde = connus.get(str(x.get("id")))
        if garde and leger:
            distants.append({"oc_id": str(x["id"]), "nom": str(x.get("name") or garde["nom"]), "leger": True,
                             **{k: v for k, v in oc.script({**x, "steps": []}, m["plateforme"]).items() if k in _LIBRES}})
            continue
        if garde and x.get("updatedAt") and garde["maj"] == x["updatedAt"]:
            # pas retouché depuis : inutile de le relire en entier
            r = {**garde, **{k: v for k, v in oc.script({**x, "steps": []}, m["plateforme"]).items() if k in _LIBRES}}
        else:
            entier = oc.objet(oc.appeler("get_script", {**qui, "scriptId": str(x["id"])}), "script")
            if not isinstance(entier.get("steps"), list):
                raise oc.Erreur(f"OnlyChat n'a pas rendu les étapes de « {x.get('name')} » : rien n'a été changé.")
            r = oc.script({**x, **entier}, m["plateforme"])
        distants.append(r)
    for x in dossiers:
        # Aucun compte n'a encore de dossier de scripts (relevé le 31/12/2026) : on
        # ne sait pas si OnlyChat en dit l'état. S'il ne le dit pas, celui de ses
        # scripts : un dossier où tout est éteint s'affichait allumé.
        x["actif"] = bool(x["actif"]) if x["actif"] is not None else any(r["actif"] for r in distants if r["dossier"] == x["id"])
    # Avant de ranger : comparer une copie de MyPuls au script d'OnlyChat du
    # même nom demande de savoir quel média du vault est lequel sur OnlyChat.
    noms, ici, attente = {_cle_nom(r["nom"]) for r in distants}, lire(m["cle"])["scripts"], set()
    la_bas = {r["oc_id"] for r in distants}
    for s in list(ici.values()):
        # (aussi la copie dont le script d'OnlyChat a disparu : elle peut reprendre un script du même nom)
        libre = not s.get("oc_id") or bool(s.get("absent") and s["oc_id"] not in la_bas)
        # La copie reliée sans avoir pu être comparée (son dossier était refusé,
        # ou pas encore importé : _apparier rend alors une raison, sans lever) :
        # elle restait en « deux versions » pour toujours, son dossier n'étant
        # plus jamais réessayé — seules les copies sans lien l'étaient.
        sans_base = bool(s.get("oc_id") and s.get("conflit") and not s.get("base") and not s.get("absent"))
        if (s.get("mp") and (libre or (sans_base and not leger)) and not s.get("prive")
                and marque(s["nom"]) and _cle_nom(s["nom"]) in noms):
            if leger:
                attente.add(_cle_nom(s["nom"]))     # pas d'appariement dans la requête d'un clic : au prochain tour
                continue
            try:
                # (sa réponse est gardée pour la fenêtre du choix : « pas encore
                # importé », « plusieurs dossiers de ce nom », « déposés à la même
                # seconde » ne sont notés nulle part dans la fiche, et la copie
                # restait en « deux versions » sans que l'écran dise pourquoi)
                _POURQUOI[(m["cle"], s["cle"])] = _apparier(m, [x["id"] for e in s["etapes"] for x in e["medias"] if x["src"] == "mym"],
                                                             [sans_marque(s["nom"])], [s.get("vault") or ""])
            except Refus as ex:
                # MyPuls n'a pas su lister le dossier : sans ses paires, la copie
                # passerait pour différente du script d'OnlyChat. Ce script-là
                # attend le prochain tour ; les autres sont rangés.
                if libre:
                    attente.add(_cle_nom(s["nom"]))
                dit = _ADRESSE.sub("<adresse>", str(ex))[:300]
                _POURQUOI[(m["cle"], s["cle"])] = [dit]
                print(f"[scripts] {m['cle']} « {s['nom']} » : médias pas encore appariés ({dit}), "
                      f"{'relié' if libre else 'comparé'} au prochain tour", flush=True)
    relies = {s.get("oc_id") for s in ici.values()}
    n = recevoir(m["cle"], [r for r in distants if r["oc_id"] in relies or _cle_nom(r["nom"]) not in attente],
                 sorted(dossiers, key=lambda z: z["ordre"]), attente, depuis=t0)
    n["attente"] = len(attente)
    _reconnaitre(m, [r for r in distants if not r.get("leger")])
    return n


#: get_media_batch annonce « 100 max ». Mesuré le 31/12/2026 : sur OnlyFans il
#: refuse dès 21 (« Invalid request parameters »), sur MYM 63 passent. Par 100,
#: la relecture d'une créatrice OnlyFans finissait toujours sur cette erreur.
LOT_MEDIAS = 20


def _reconnaitre(m: Dict[str, Any], scripts: List[Dict[str, Any]]) -> None:
    """Va chercher le type et la durée des médias des scripts qu'on n'a pas
    encore vus : sans ça l'éditeur prend une vidéo pour une photo et cache le
    réglage « attendre avant d'envoyer la vidéo »."""
    connus = lire(m["cle"])["medias"]
    ids = [x["id"] for s in scripts for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]
    ids = [i for i in dict.fromkeys(ids) if f"oc:{i}" not in connus]
    for k in range(0, len(ids), LOT_MEDIAS):
        try:
            r = oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": ids[k:k + LOT_MEDIAS]})
        except oc.Erreur as ex:
            # Les scripts sont déjà rangés : ne pas savoir si un média est une
            # photo ou une vidéo ne fait pas de toute la relecture un échec
            # (la page affichait l'erreur en rouge à chaque passage). Ces
            # médias seront redemandés au prochain tour, et un par un à
            # l'ouverture du script (_connaitre).
            print(f"[scripts] {m['cle']} : type de {len(ids) - k} média(s) pas encore lu ({ex})", flush=True)
            return
        _retenir(m, "oc", [y for y in (oc.media(x) for x in oc.liste(r, "medias", "media")) if y["id"]])


# ---------------------------------------------------- recevoir de MyPuls ----

def _mp_patient(outil: str, args: Dict[str, Any], essais: int = 4) -> Dict[str, Any]:
    """MyPuls limite le débit : « Rate limit reached » se retente, en attendant
    un peu plus à chaque fois. Toute autre erreur remonte tout de suite."""
    for k in range(essais):
        try:
            return _mp(outil, args)
        except Refus as e:
            if "rate limit" not in str(e).lower() or k == essais - 1:
                raise
            _pause(4 * (k + 1))
    return {}


def _ligne(x: Dict[str, Any]) -> str:
    """Ce que list_scripts dit d'un script, pour voir d'un coup s'il a bougé."""
    return json.dumps([x.get(k) for k in ("name", "active", "updated_at", "steps", "paid_steps", "paid_steps_total_price")],
                      ensure_ascii=False, default=str)


def _vu(sm: Dict[str, Any]) -> Dict[str, Any]:
    """Ce que MyPuls dit d'un script (déjà mis dans la forme du site) : gardé
    pour savoir, à la lecture suivante, s'il a changé là-bas."""
    return {**({"lignes_mp": sm["lignes_mp"]} if sm.get("lignes_mp") else {}),
            "nom": sm["nom"], "debut": list(sm["debut"]), "fin": list(sm["fin"]),
            "etapes": [{"mp_id": e.get("mp_id") or "", "message": e["message"], "prix": e["prix"],
                        "medias": [x["id"] for x in e["medias"]], "entre": list(e["entre"])} for e in sm["etapes"]]}


def _meme_vue(base: Optional[Dict[str, Any]], neuf: Dict[str, Any]) -> bool:
    # La première lecture des numéros des lignes bleues sur une ancienne
    # fiche ne doit ni déclencher de conflit, ni périmer l'envoi en attente.
    return base == neuf or bool(base and "lignes_mp" not in base and base == {k: v for k, v in neuf.items() if k != "lignes_mp"})


def _la(b: Dict[str, Any]) -> List[Any]:
    return [str(b.get("nom") or "").strip(),
            [[e["message"].strip(), smp.prix(e["prix"]), list(e["medias"])] for e in b.get("etapes") or []]]


def _ici(s: Dict[str, Any], inverse: Dict[str, str]) -> List[Any]:
    """Le script du site, réduit à ce que MyPuls connaît : nom, et par étape
    message, prix, médias (ceux d'OnlyChat ramenés à leur numéro du vault).
    Les messages bleus n'y sont pas : en ajouter ici n'est pas « avoir touché »
    le script, sinon la moindre transition écrite bloquerait le suivi."""
    return [s["nom"].strip(),
            [[e["message"].strip(), smp.prix(e["prix"]),      # (entier : MyPuls ne prend pas les centimes)
              [x["id"] if x["src"] == "mym" else inverse.get(x["id"], "oc:" + x["id"]) for x in e["medias"]]] for e in s["etapes"]]]


def _lignes_mp(b: Optional[Dict[str, Any]]) -> List[str]:
    """Les lignes bleues d'une version de MyPuls (`_vu`, ou le script entier),
    une par exemplaire : le même texte posé à deux endroits compte deux fois."""
    b = b or {}
    return [x for e in b.get("etapes") or [] for x in e.get("entre") or []] + list(b.get("debut") or []) + list(b.get("fin") or [])


def _en_plus(la: List[str], connues: List[str], ici: List[str]) -> Tuple[List[str], List[str]]:
    """À une place (les lignes après une étape, le début, la fin) : les
    exemplaires que MyPuls y a de PLUS qu'avant (`connues`), dans son ordre,
    en deux listes — ceux que le site y porte déjà de lui-même, ceux qui lui
    manquent. Exemplaire par exemplaire, pas texte par texte : de vrais
    scripts portent deux fois le même message au même endroit, et jugé par le
    texte seul un exemplaire se perdait (le même message après une étape et à
    la fin, celui de la fin réécrit ici, l'autre descendu à la fin là-bas) ou
    revenait en double (l'un des deux réécrit ici, les deux changés de place
    là-bas)."""
    n_conn, n_ici = collections.Counter(connues), collections.Counter(ici)
    vu: collections.Counter = collections.Counter()
    deja: List[str] = []
    manquent: List[str] = []
    for x in la:
        vu[x] += 1
        if vu[x] <= n_conn[x]:
            continue                        # cet exemplaire était déjà à cette place
        (deja if vu[x] <= n_ici[x] else manquent).append(x)
    return deja, manquent


def _apres_dits(e: Dict[str, Any]) -> List[str]:
    """Les après-médias d'une étape que MyPuls peut porter : ceux qui ont un texte."""
    return [t for t in (_texte(p.get("texte"), 3000).strip() for p in e.get("apres") or []) if t]


def _lignes_de(e: Dict[str, Any]) -> List[Tuple[str, str]]:
    """L'aller : toutes les lignes d'une étape pour les chatteurs, dans l'ordre où
    ils s'en servent (celui de MyPuls), chacune avec sa case. Une seule source
    pour les après-médias : ceux d'OnlyChat."""
    entre = e.get("entre") or []
    n = len(_chauffe(e.get("chauffe") or [], entre))
    return ([(x, "apres") for x in _apres_dits(e)] + [(x.strip(), "nego") for x in e.get("nego") or [] if x.strip()]
            + [(x, "chauffe" if k < n else "entre") for k, x in enumerate(entre)])


def _finit(s: Dict[str, Any], *versions: Optional[Dict[str, Any]]) -> bool:
    """La dernière étape d'ici est-elle aussi la dernière de MyPuls (la première de
    ces versions qui la connaît) ? Là-bas ses lignes sont alors « la fin ». Sinon
    elles y sont sous son numéro : rangées dans la fin, elles passaient pour
    absentes de l'étape, et y revenaient en double."""
    i = s["etapes"][-1].get("mp_id") if s["etapes"] else ""
    ids = next((l for l in ([e.get("mp_id") for e in (b or {}).get("etapes") or []] for b in versions) if i and i in l), [""])
    return ids[-1] == i


def _plat(s: Dict[str, Any], replier: bool = True) -> Dict[str, Any]:
    """Met `s` dans la langue de MyPuls, où les lignes sous une étape forment UNE
    liste : `entre` la porte entière, `fin` pour la dernière étape (`replier`, voir _finit).
    Tout ce qui suit, réunit ou compare travaille là-dessus ; rend de quoi la
    remettre dans ses cases (_en_cases). Une étape sans après-média ni
    négociation ne change pas."""
    plan = {"etapes": [], **{k: list(s.get(k) or []) for k in ("debut", "fin", "orphelins")}}
    for k, e in enumerate(s["etapes"]):
        lignes = _lignes_de(e)
        plan["etapes"].append({"cle": e["cle"], "lignes": lignes, "avant": {c: e[c] for c in ("apres", "nego", "entre", "chauffe") if c in e}})
        if any(c in ("apres", "nego") for _, c in lignes):
            e["apres"], e["nego"], e["entre"] = [], [], [x for x, _ in lignes]
            if replier and k == len(s["etapes"]) - 1:
                s["fin"], e["entre"] = e["entre"] + plan["fin"], []
    return plan


def _a_leur_rang(la: List[str], ici: List[str], a_soi: List[int]) -> List[str]:
    """`la` (MyPuls), et les lignes d'`ici` qu'il n'a pas (`a_soi`, leurs places),
    chacune derrière la dernière ligne qu'elle suivait ici, sans passer celles
    qu'elle précédait."""
    out = list(la)
    for q in a_soi:
        devant, derriere, j = collections.Counter(ici[:q]), set(ici[q + 1:]), 0
        for i, x in enumerate(out):
            if devant[x] > 0:
                devant[x] -= 1
                j = i + 1
            elif x in derriere:
                break
        out.insert(j, ici[q])
    return out


def _reecrites(avant: List[str], apres: List[str], vieux: Any, neufs: Any) -> Dict[int, int]:
    """Quelle ligne d'`apres` est une ligne d'`avant` réécrite sur place (place
    neuve -> place d'avant), parmi les places `neufs` et `vieux` : celle qui lui
    ressemble, sinon, quand il y en a autant qu'avant, celle du même rang. Une
    pour une : une ligne ajoutée à côté n'en est pas une deuxième."""
    out: Dict[int, int] = {}
    for quoi, i, i2, j, j2 in difflib.SequenceMatcher(None, avant, apres, False).get_opcodes():
        if quoi != "replace":
            continue
        pairs = [(difflib.SequenceMatcher(None, avant[a], apres[b]).ratio(), a, b) for a in range(i, i2) for b in range(j, j2)]
        pairs = [(a, b) for r, a, b in sorted(pairs, key=lambda x: -x[0]) if r >= .5]
        for a, b in pairs + ([(i + k, j + k) for k in range(i2 - i)] if i2 - i == j2 - j else []):
            if a in vieux and b in neufs and b not in out and a not in out.values():
                out[b] = a
    return out


def _corriger(s: Dict[str, Any], sm: Dict[str, Any], base: Optional[Dict[str, Any]], privees: set) -> Optional[Dict[str, Any]]:
    """Un après-média ou une négociation que l'équipe a réécrit sur MyPuls l'est
    aussi ici, sur place, avant de suivre le reste ; rend la version connue,
    corrigée pareil. Avec un brouillon en cours, _suivre ôte l'ancienne ligne et
    pose la neuve en dernier : un après-média corrigé là-bas sortait de sa case,
    et OnlyChat le perdait à l'envoi suivant."""
    if not base or not any(c in ("apres", "nego") for e in s["etapes"] for _, c in _lignes_de(e)):
        return base
    base = copy.deepcopy(base)
    n_la, n_av = collections.Counter(_lignes_mp(sm)), collections.Counter(_lignes_mp(base))
    partis, venus = n_av - n_la, n_la - n_av
    plat = copy.deepcopy(s)
    _plat(plat)
    ici = set(_lignes_mp(plat)) | set(plat.get("orphelins") or [])

    def places(b: Dict[str, Any]) -> Dict[str, List[str]]:
        return {e["mp_id"]: b["fin"] if e is b["etapes"][-1] else e["entre"] for e in b["etapes"] if e.get("mp_id")}
    connues, la = places(base), places(sm)
    for e in s["etapes"]:
        l, neuves = connues.get(e.get("mp_id") or ""), la.get(e.get("mp_id") or "")
        if not l or not neuves:
            continue
        dits = [p for p in e.get("apres") or [] if _texte(p.get("texte"), 3000).strip()]
        nego = [x for x in e.get("nego") or [] if x.strip()]
        zone = [x.strip() for x, _ in _lignes_de(e)] + ([x.strip() for x in s.get("fin") or []] if e is s["etapes"][-1] else [])
        vieilles = list(l)
        for j, i in _reecrites(vieilles, neuves, {i for i, x in enumerate(l) if partis[x] > 0}, {j for j, x in enumerate(neuves) if venus[x] > 0}).items():
            a, b = vieilles[i], neuves[j]
            # le même message deux fois sous cette étape : l'exemplaire du même rang, et seulement si le site en a autant
            ou = [k for k, x in enumerate(zone) if x == a]
            k = ou[vieilles[:i].count(a)] if len(ou) == vieilles.count(a) else len(zone)
            if partis[a] <= 0 or venus[b] <= 0 or b in ici or k >= len(dits) + len(nego) or (k < len(dits) and len(b) > MAX_APRES):
                continue
            if k < len(dits):
                if b in privees:
                    continue
                dits[k]["texte"] = b
            else:
                nego[k - len(dits)] = b
                e["nego"] = list(nego)
            l[i] = b
            partis[a] -= 1
            venus[b] -= 1
    return base


def _anciennes(s: Dict[str, Any], plan: Dict[str, Any], zones: List[List[str]]) -> List[Optional[int]]:
    """Pour chaque étape, laquelle elle était dans `plan` : la même fiche, sinon
    une étape disparue entre les mêmes voisines (effacée puis refaite sur MyPuls
    sous un autre numéro), celle dont elle a le plus de lignes."""
    rangs = {e["cle"]: k for k, e in enumerate(plan["etapes"])}
    out: List[Optional[int]] = [rangs.get(e["cle"]) for e in s["etapes"]]
    restees = list(out)
    for j, k in enumerate(restees):
        if k is not None:
            continue
        a = next((x for x in reversed(restees[:j]) if x is not None), -1)
        b = next((x for x in restees[j + 1:] if x is not None), len(rangs))
        communes = {x: sum((collections.Counter(zones[j]) & collections.Counter(t.strip() for t, _ in plan["etapes"][x]["lignes"])).values())
                    for x in range(a + 1, b) if x not in out}
        if communes and max(communes.values()):
            out[j] = max(communes, key=lambda x: communes[x])
    return out


def _en_cases(s: Dict[str, Any], plan: Dict[str, Any], aussi: Optional[Dict[str, Any]] = None) -> None:
    """Le retour : la liste de chaque étape, telle que _plat l'avait mise et que
    MyPuls l'a changée depuis, recoupée en quatre morceaux qui se suivent ;
    l'ordre ne bouge jamais. La case d'une ligne se sait par son texte,
    exemplaire par exemplaire, ou parce qu'elle en remplace une sur place.

    `apres` est à part, parce qu'il part chez OnlyChat : du haut de la liste, on
    s'arrête à la première ligne connue d'une autre case ; il va jusqu'au dernier
    après-média de CETTE étape vu avant. Sans cet arrêt, une étape effacée sur
    MyPuls laissait ses lignes sous celle d'avant, et la négociation de celle-ci,
    prise entre deux après-médias, partait à l'IA. Ensuite, la coupe qui change
    le moins de lignes de case. `aussi` : les lignes d'une autre fiche réunie à
    celle-ci."""
    tout = plan["etapes"] + (aussi["etapes"] if aussi else [])
    if not any(c in ("apres", "nego") for v in tout for _, c in v["lignes"]):
        return
    der, n_vieux = len(s["etapes"]) - 1, len(plan["etapes"])
    brutes = [list(e.get("entre") or []) + (list(s.get("fin") or []) if k == der else []) for k, e in enumerate(s["etapes"])]
    zones = [[x.strip() for x in l] for l in brutes]
    anciennes = _anciennes(s, plan, zones)
    # chaque ligne d'avant : (étape, texte, case, message d'après entier)
    vieilles: List[List[Tuple[str, str, Any]]] = []
    for k, v in enumerate(tout):
        messages = iter([p for p in v["avant"].get("apres") or [] if _texte(p.get("texte"), 3000).strip()])
        vieilles.append([(x.strip(), c, next(messages) if c == "apres" else None) for x, c in v["lignes"]]
                        + [(x.strip(), "fin", None) for x in (plan["fin"] if k == n_vieux - 1 else [])])
    hors = [x for k in ("debut", "orphelins") for x in (collections.Counter(plan[k]) - collections.Counter(s.get(k) or [])).elements()]
    vieilles.append([(x.strip(), "hors", None) for x in hors + ((aussi["debut"] + aussi["fin"] + aussi["orphelins"]) if aussi else [])])
    # un texte des chatteurs, même un exemplaire de plus : jamais un après-média
    bleues = {x for l in vieilles for x, c, _ in l if c != "apres"} | {x.strip() for x in plan["debut"] + plan["orphelins"]}
    privees = plan.get("privees") or set()
    libres = {(k, i) for k, l in enumerate(vieilles) for i in range(len(l))}
    d_ou: List[List[Optional[Tuple[int, int]]]] = [[None] * len(z) for z in zones]

    def tenir(z: int, j: int, k: int, i: int) -> None:
        d_ou[z][j] = (k, i)
        libres.discard((k, i))
    for z, k in enumerate(anciennes):                       # restée à sa place
        if k is not None:
            for a, b, n in difflib.SequenceMatcher(None, [x for x, _, _ in vieilles[k]], zones[z], False).get_matching_blocks():
                for q in range(n):
                    tenir(z, b + q, k, a + q)
    par_texte: Dict[str, List[Tuple[int, int]]] = {}
    for k, i in sorted(libres):
        par_texte.setdefault(vieilles[k][i][0], []).append((k, i))
    for chez_elle in (True, False):                         # changée de place, sous la même étape d'abord
        for z, l in enumerate(zones):
            for j, x in enumerate(l):
                if d_ou[z][j] is None:
                    c = next((c for c in par_texte.get(x, []) if c in libres and (c[0] == anciennes[z] or not chez_elle)), None)
                    if c:
                        tenir(z, j, *c)
    # partie dans la préchauffe ou « à replacer » : elle n'est pas à la place d'une autre
    for x in [x.strip() for k in ("debut", "orphelins") for x in (collections.Counter(s.get(k) or []) - collections.Counter(plan[k])).elements()]:
        libres.discard(next((c for c in par_texte.get(x, []) if c in libres), None))
    for z, k in enumerate(anciennes):                       # réécrite sur place
        if k is not None:
            for j, i in _reecrites([x for x, _, _ in vieilles[k]], zones[z], {i for q, i in libres if q == k}, {j for j, c in enumerate(d_ou[z]) if c is None and zones[z][j] not in bleues}).items():
                tenir(z, j, k, i)
    # Réécrite ET changée de place entre deux lectures : la ligne disparue qui lui
    # ressemble le plus, où que ce soit. Prise pour une ligne ajoutée, une
    # négociation montée entre deux après-médias partait à l'IA, et un
    # après-média y perdait son délai et ses médias.
    proches = []
    for z, j in [(z, j) for z, l in enumerate(d_ou) for j, c in enumerate(l) if c is None and zones[z][j] not in bleues]:
        m = difflib.SequenceMatcher(None, "", zones[z][j])
        for k, i in libres:
            m.set_seq1(vieilles[k][i][0])
            if m.real_quick_ratio() >= .6 and m.quick_ratio() >= .6 and m.ratio() >= .6:      # (les deux premiers : sans eux, un script entier réécrit prenait des secondes)
                proches.append((-m.ratio(), k, i, z, j))
    for _, k, i, z, j in sorted(proches):
        if (k, i) in libres and d_ou[z][j] is None:
            tenir(z, j, k, i)
    for z, (e, k) in enumerate(zip(s["etapes"], anciennes)):
        v = plan["etapes"][k] if k is not None else None
        lues = [vieilles[c[0]][c[1]] if c else None for c in d_ou[z]]
        if not any(c in ("apres", "nego") for _, c in (v or {"lignes": []})["lignes"]) and not any(q and q[1] == "nego" for q in lues):
            continue                                        # rien d'après-média ni de négociation ici : comme _suivre l'a laissée
        if v and v["cle"] == e["cle"] and (z == der) == (k == n_vieux - 1) and zones[z] == [x for x, _, _ in vieilles[k]]:
            # rien n'a bougé : la fiche d'avant, telle quelle
            e.pop("chauffe", None)
            e.update(v["avant"])
            if z == der:
                s["fin"] = plan["fin"]
            continue
        siens = (v or {"avant": {}})["avant"].get("apres") or []
        n, muets = 0, [p for p in siens if not _texte(p.get("texte"), 3000).strip()]    # (sans texte, MyPuls ne les connaît pas)
        for j, q in enumerate(lues):
            if zones[z][j] in privees or (q[1] != "apres" if q else zones[z][j] in bleues):
                break
            if q and any(q[2] is p for p in siens):
                n = j + 1
        # (ce que l'éditeur ne garderait pas entier dans cette case reste aux chatteurs)
        n = min([n, max(0, 20 - len(muets))] + [j for j in range(n) if len(zones[z][j]) > MAX_APRES and not (lues[j] and lues[j][0] == zones[z][j])])
        apres: List[Dict[str, Any]] = []
        for texte, q in zip(zones[z][:n], lues):
            p = q[2] if q else None
            if p is None or not any(p is x for x in siens):     # ajoutée, ou venue d'une autre étape (son délai et ses médias la suivent)
                p = {"id": "", "texte": texte, "delai": p["delai"] if p else 30,
                     "medias": copy.deepcopy(p["medias"]) if p else []}
            elif q[0] != texte:
                p["texte"] = texte
            apres.append(p)
        place = 0                                               # un message sans texte reste derrière celui qu'il suivait
        for p in siens:
            k_ = next((x for x, y in enumerate(apres) if y is p), None)
            if k_ is not None:
                place = k_ + 1
            elif any(p is x for x in muets):
                apres.insert(place, p)
                place += 1
        rangs = {"nego": 0, "chauffe": 1, "entre": 1 if z == der else 2, "fin": 1 if z == der else 2}
        cases = _couper([rangs.get(q[1]) if q else None for q in lues[n:]], 2 if z == der else 3)
        reste = brutes[z][n:]
        a, b = cases.count(0), cases.count(0) + cases.count(1)
        e["apres"], e["nego"], e["entre"] = apres, reste[:a], [] if z == der else reste[a:]
        e.pop("chauffe", None)
        if z == der:
            s["fin"] = reste[a:]
        elif b > a:
            e["chauffe"] = reste[a:b]


def _suivre(s: Dict[str, Any], sm: Dict[str, Any], paires: Dict[str, str], base: Optional[Dict[str, Any]] = None,
            choisi: bool = False) -> None:
    """Met dans `s` la version de MyPuls `sm`. Une étape suit la sienne par
    son numéro MyPuls et garde tout ce que MyPuls ne connaît pas (messages
    d'avant et d'après, promo, rythme, messages bleus). Rien de bleu écrit ici
    ne se perd : ce que le site avait ajouté à une étape disparue va dans
    `orphelins`. `base` : la version de MyPuls connue jusque-là ; une ligne
    qu'elle avait et que la nouvelle n'a plus a été retirée ou réécrite
    là-bas, elle part d'ici aussi, que son étape soit restée ou non (sinon
    l'ancienne et la nouvelle restaient côte à côte). Une ligne que
    MyPuls a seulement changée de place (étape effacée, ajoutée ou refaite
    là-bas) suit ce déplacement, une seule fois. Tout se compte exemplaire par
    exemplaire : le même message existe parfois deux fois dans un script.
    `choisi` : il a cliqué « Prendre celle de MyPuls ». Les lignes des étapes
    qu'il avait retirées ici reviennent alors aussi, là où MyPuls les tient.
    Tout se joue sur la liste entière de chaque étape, celle de MyPuls (_plat) ;
    elle est remise dans ses cases à la fin (_en_cases)."""
    inverse = {v: k for k, v in paires.items()}
    # Même entièrement réécrite et déplacée, une négociation garde son
    # numéro. Par le texte seul elle pouvait devenir un message OnlyChat.
    publics = {x for e in s["etapes"] for x in _apres_dits(e)}
    anciens = (base or {}).get("lignes_mp") or {}
    # Même texte dans deux cases : quand l'ordre connu et celui de la
    # fiche coïncident, on peut distinguer les exemplaires par leur numéro.
    lignes = ([(x, "debut") for x in s.get("debut") or []]
              + [ligne for e in s["etapes"] for ligne in _lignes_de(e)]
              + [(x, "fin") for x in s.get("fin") or []])
    secrets = {i for i, x in anciens.items() if x not in publics}
    if list(anciens.values()) == [x for x, _ in lignes]:
        secrets = {i for i, (_, case) in zip(anciens, lignes) if case != "apres"}
    privees = {x for i, x in (sm.get("lignes_mp") or {}).items() if i in secrets and x not in publics}
    base = _corriger(s, sm, base, privees)
    replie = _finit(s, base, sm)
    plan = _plat(s, replie)
    plan["privees"] = privees
    vieux = s["etapes"]
    # combien d'après-médias et de négociations en tête de chaque liste
    tetes = {(id(s), "fin") if replie and e is vieux[-1] else (id(e), "entre"): sum(c in ("apres", "nego") for _, c in p["lignes"]) for p, e in zip(plan["etapes"], vieux)}
    par_mp = {e["mp_id"]: e for e in vieux if e.get("mp_id")}
    la_bas = {em.get("mp_id") for em in sm["etapes"] if em.get("mp_id")}
    avant = {e.get("mp_id"): e for e in (base or {}).get("etapes") or [] if e.get("mp_id")}
    n_base = collections.Counter(_lignes_mp(base))
    # combien d'exemplaires de chaque ligne sont NEUFS là-bas : MyPuls en a plus qu'avant, où que ce soit
    neufs = collections.Counter(_lignes_mp(sm)) - n_base
    # … et combien il en MANQUE ici de ceux que la version connue portait (où que le site les ait rangés)
    manque = n_base - collections.Counter([x for e in vieux for x in (e.get("entre") or []) + (e.get("nego") or [])]
                                          + list(s.get("debut") or []) + list(s.get("fin") or []) + list(s.get("orphelins") or []))
    otees: collections.Counter = collections.Counter()      # ôtés d'ici de la place où `base` les tenait
    chauffes = [x for e in vieux for x in e.get("chauffe") or []]
    attendaient = list(s.get("orphelins") or [])            # déjà à part avant cette lecture
    du_tour: List[str] = []                                 # mis à part par cette lecture : ce que le site avait écrit à une étape disparue là-bas
    # (où, champ, [(ligne, MyPuls l'a de plus qu'avant à cette place)])
    a_poser: List[Tuple[Dict[str, Any], str, List[Tuple[str, bool]]]] = []
    # les places où le site porte ce que MyPuls portait, rien de plus (sauf, en tête, ses après-médias et négociations : voir `lignes`)
    intactes: List[Tuple[Dict[str, Any], str, List[str], List[str], List[str], int, List[int]]] = []

    def du_vault(e: Dict[str, Any]) -> List[str]:
        return [x["id"] if x["src"] == "mym" else inverse.get(x["id"], "oc:" + x["id"]) for x in e["medias"]]

    def lignes(ou: Dict[str, Any], k: str, la: List[str], connues: List[str]) -> None:
        ici = list(ou.get(k) or [])
        # Un après-média ou une négociation écrit, corrigé ou retiré ici et pas encore
        # là-bas n'est pas « avoir touché » les chauffes et la transition : sans ça
        # celle que l'équipe corrigeait passait en dernier, et l'envoi suivant
        # réécrivait l'ordre de MyPuls.
        n = tetes.get((id(ou), k), 0)
        m = len(connues) - len(ici) + n
        if m >= 0 and (n or not m) and [x.strip() for x in ici[n:]] == [x.strip() for x in connues[m:]]:
            pareilles = difflib.SequenceMatcher(None, connues[:m], ici[:n], False).get_matching_blocks()
            deja_la = {b.b + q for b in pareilles for q in range(b.size)}
            intactes.append((ou, k, la, connues, list(ici), n, [q for q in range(n) if q not in deja_la]))
        n_ici, n_p = collections.Counter(ici), collections.Counter(la)
        for x, c in collections.Counter(connues).items():
            # Ce que MyPuls a retiré de CETTE place part d'ici aussi, exemplaire
            # par exemplaire, sans descendre sous ce qu'il y garde (le site en
            # avait peut-être déjà retiré un de lui-même).
            for _ in range(max(0, min(c - n_p[x], n_ici[x] - n_p[x]))):
                del ici[len(ici) - 1 - ici[::-1].index(x)]
                n_ici[x] -= 1
                otees[x] += 1
        ou[k] = ici
        # Ce que MyPuls a de plus qu'avant ici : posé plus bas, quand on sait
        # ce qui a quitté sa place (une ligne peut remonter d'une étape).
        deja, manquent = _en_plus(la, connues, ici)
        for x in deja:
            # le site l'avait écrit là de lui-même : l'exemplaire neuf, c'est celui-là
            if neufs[x] > 0:
                neufs[x] -= 1
        a_poser.append((ou, k, [(x, True) for x in manquent]))
    neuves, repris = [], set()
    tenues = set(par_mp)                                    # les étapes de la version connue que le site a encore
    a_leur_place: collections.Counter = collections.Counter()   # les lignes que MyPuls garde à une étape qui revient
    for k, em in enumerate(sm["etapes"]):
        v = par_mp.get(em.get("mp_id") or "")
        connu = em.get("mp_id")             # le numéro sous lequel `base` garde les lignes de cette étape
        if v is None and k < len(vieux):
            c = vieux[k]
            # MyPuls a redonné un numéro à cette étape (effacée puis refaite à
            # l'identique) : même place, même contenu, c'est elle — sinon son
            # message d'avant, ses messages d'après et sa promo partaient sans trace
            if (c["cle"] not in repris and (c.get("mp_id") or "") not in la_bas and c["message"].strip() == em["message"].strip()
                    and smp.prix(c["prix"]) == smp.prix(em["prix"]) and du_vault(c) == [x["id"] for x in em["medias"]]):
                v = c
                # (`base` la connaît sous son ancien numéro — quand elle le connaît :
                # sans ça ses lignes passaient pour neuves, et celle réécrite ici
                # revenait à côté. Un script né de « Tout importer » puis réuni à sa
                # copie ONLYCHAT garde les numéros d'un AUTRE script de MyPuls :
                # `base` tient alors ces lignes sous le numéro neuf.)
                connu = c["mp_id"] if c.get("mp_id") in avant else connu
                v["mp_id"] = em.get("mp_id") or ""
        if v is None or v["cle"] in repris:
            # (ses lignes bleues aussi passent par le tri plus bas : celle qu'une
            # étape d'ici portait réécrite revenait avec la copie de l'étape.
            # Celles que `base` tenait déjà à cette étape — le site avait retiré
            # l'étape — ne sont pas « de plus » : voir le tri.)
            v = {**copy.deepcopy(em), "entre": []}
            n_conn = collections.Counter((avant.get(em.get("mp_id")) or {}).get("entre") or [])
            rang: collections.Counter = collections.Counter()
            cand = []
            for x in em["entre"]:
                rang[x] += 1
                cand.append((x, rang[x] > n_conn[x]))
            a_leur_place += rang & n_conn
            a_poser.append((v, "entre", cand))
            neuves.append(v)
            continue
        repris.add(v["cle"])
        tenues.add(connu)
        # (9,86 est à 10 là-bas : tant que l'arrondi est le même, les centimes d'ici restent)
        v["message"], v["prix"] = em["message"], v["prix"] if smp.prix(v["prix"]) == smp.prix(em["prix"]) else em["prix"]
        la = [x["id"] for x in em["medias"]]
        if du_vault(v) != la:
            # relié à OnlyChat : ses médias y portent le nom d'OnlyChat, quand on connaît le jumeau
            v["medias"] = [{"src": "oc", "id": paires[i]} if s.get("oc_id") and i in paires else {"src": "mym", "id": i} for i in la]
        lignes(v, "entre", em["entre"], (avant.get(connu) or {}).get("entre") or [])
        neuves.append(v)
    for v in vieux:
        if v["cle"] in repris:
            continue
        # Une étape d'ici qui disparaît. Les lignes que la version connue tenait
        # à cette étape, MyPuls les a retirées de là — comme d'une place qui
        # reste (voir `lignes`) : elles partent d'ici, et celle qu'il a seulement
        # changée de place (l'étape effacée là-bas, sa ligne passée sous l'étape
        # d'avant) est reposée par le tri. Sans ça, effacée là-bas AVEC son
        # étape, elle restait dans « Messages à replacer » d'un script jamais
        # retouché ici, affiché « Comme sur MyPuls ». Ce que le site y avait
        # écrit de lui-même (négociation, ligne réécrite ou ajoutée) attend à part.
        connues = collections.Counter((avant.get(v.get("mp_id")) or {}).get("entre") or [])
        du_tour += [x for x in v.get("nego") or [] if x.strip()]
        for x in v.get("entre") or []:
            if connues[x] > 0:
                connues[x] -= 1
                otees[x] += 1
            elif x.strip():
                du_tour.append(x)
    if neuves and not vieux:
        s["prive"] = False              # ce n'était qu'une liste de messages : c'est devenu un script
    s["etapes"], s["nom"] = neuves, sm["nom"]
    for k in ("debut", "fin"):
        lignes(s, k, sm[k], (base or {}).get(k) or [])
    # Il reprend la version de MyPuls : les lignes des étapes qu'il avait
    # retirées ici (l'éditeur retire une étape AVEC ses lignes) reviennent, même
    # si MyPuls ne les tient plus à cette étape-là. Elle est devenue la dernière
    # (ses lignes y sont « la fin »), elle a été refaite sous un autre numéro, ou
    # effacée en laissant sa ligne sous l'étape d'avant : la ligne passait pour
    # « retirée exprès », n'arrivait nulle part, et comme elle était notée connue
    # elle ne serait plus jamais venue. Seulement sur ce clic : en suivant tout
    # seul, une ligne réécrite ailleurs avant de retirer son étape reviendrait à
    # côté de sa version réécrite.
    # Celles de la dernière étape, MyPuls les tient dans « la fin ».
    revenues: collections.Counter = collections.Counter()
    fin_revient = bool(choisi and avant and list(avant)[-1] not in tenues)
    if choisi:
        if fin_revient:
            ici = collections.Counter(list(s["fin"]) + [x for x, _ in a_poser[-1][2]])
            for x in sm["fin"]:
                if ici[x] > 0:
                    ici[x] -= 1
                else:
                    a_poser[-1][2].append((x, False))
                    a_leur_place[x] += 1
        revenues = collections.Counter([x for i, e in avant.items() if i not in tenues for x in e.get("entre") or []]
                                       + (list(base["fin"]) if fin_revient else [])) - a_leur_place
    # Le tri. Un exemplaire que MyPuls a DE PLUS qu'avant à une place ne s'y pose
    # que s'il est neuf là-bas (MyPuls a ce message plus de fois qu'avant), ou
    # s'il cherche sa place ici : ôté à l'instant de celle où `base` le tenait
    # (la place est restée, ou son étape a disparu là-bas), ou écrit ici à une
    # étape qui disparaît et mis à part par cette lecture. Une ligne
    # que MyPuls avait déjà et que le site n'a plus a été retirée ou réécrite
    # ici exprès : elle revenait à côté de sa version réécrite dès qu'un prix
    # changeait là-bas, puis — jugée place par place — dès que MyPuls la
    # changeait de place (étape effacée, ajoutée ou refaite là-bas). Celle que
    # le site a rangée ailleurs reste où il l'a mise. Et celle qui attendait
    # DÉJÀ à part (« à replacer ou à retirer » : c'est au propriétaire de le
    # dire) ne se remet pas en place toute seule parce que MyPuls l'a changée
    # de place — elle revenait, elle aussi, à côté de sa version réécrite.
    #
    # Un exemplaire que `base` tenait déjà à cette étape, quand l'étape revient
    # (retirée ici, puis MyPuls repris) : c'est le sien. Il sort de l'attente
    # s'il y est ; sinon il revient avec elle tant que le site a ce message
    # moins de fois que la version connue — l'éditeur retire une étape avec ses
    # lignes, elle revenait nue. S'il l'a autant (rangé ailleurs ici avant de
    # retirer l'étape), il reste où le site l'a mis.
    #
    # Compté exemplaire par exemplaire : un exemplaire neuf, ôté ou en attente
    # ne sert qu'une fois. Celui qui est pris dans l'attente n'y est plus — la
    # ligne d'une étape effacée là-bas suivait dans l'étape d'avant ET restait
    # dans « Messages à replacer » ; les autres y restent : jugé par le texte,
    # celui qui attendait partait sans un mot dès que le même message existait
    # ailleurs dans le script.
    #
    # En deux temps : ce que MyPuls a DE PLUS à une place d'abord, ce qui revient
    # avec une étape ensuite. Dans l'ordre des places, l'étape qui revient prenait
    # l'exemplaire mis à part par cette lecture alors que son propre crédit
    # (`manque`) lui restait : la place où MyPuls venait de mettre le même message
    # n'avait plus rien à prendre.
    poses = [[False] * len(cand) for _, _, cand in a_poser]
    for revient in (False, True):
        for (_, _, cand), mis in zip(a_poser, poses):
            for j, (x, de_plus) in enumerate(cand):
                if not revient:
                    if not de_plus:
                        continue
                    if neufs[x] > 0:
                        neufs[x] -= 1
                    elif otees[x] > 0:
                        otees[x] -= 1
                    elif x in du_tour:
                        du_tour.remove(x)
                    else:
                        continue
                else:
                    if mis[j] or (de_plus and revenues[x] <= 0):
                        continue
                    if x in attendaient:
                        attendaient.remove(x)
                    elif x in du_tour:
                        du_tour.remove(x)
                    elif manque[x] > 0:
                        manque[x] -= 1
                    else:
                        continue
                    if de_plus:
                        revenues[x] -= 1
                mis[j] = True
    for (ou, k, cand), mis in zip(a_poser, poses):
        ou[k] = ou[k] + [x for (x, _), oui in zip(cand, mis) if oui]
    # Une place que le site n'avait pas touchée suit MyPuls telle quelle, l'ordre
    # aussi. Une ligne corrigée là-bas passait en dernier, derrière la transition
    # qu'elle devait préparer, sortait de la case « Chauffe », et la copie
    # automatique remettait ce mauvais ordre sur MyPuls.
    for ou, k, la, connues, ici, n, a_soi in intactes:
        la = list(la)
        for x in (collections.Counter(la + [ici[q] for q in a_soi]) - collections.Counter(ou[k])).elements() if n else ():
            if x in la:
                la.remove(x)                # retirée ou réécrite ici, pas encore là-bas
        suivie = _a_leur_rang(la, ici, a_soi)
        if collections.Counter(ou[k]) == collections.Counter(suivie):
            if k == "entre" and ou.get("chauffe"):
                ou["chauffe"] = _chauffe_suit(ou["chauffe"], connues, la)
            ou[k] = suivie
    if fin_revient and not collections.Counter(sm["fin"]) - collections.Counter(s["fin"]):
        _meler(s, "fin", sm["fin"], None)                   # (revenues en dernier : elles étaient avant « la fin »)
    for e in neuves:
        if e["cle"] not in repris and chauffes:
            e["chauffe"] = _chauffe(chauffes, e["entre"])   # étape refaite ou ajoutée là-bas : ses lignes gardent leur case
    s["orphelins"] = attendaient + du_tour
    _en_cases(s, plan)


def _reprendre(s: Dict[str, Any], sm: Dict[str, Any], paires: Dict[str, str], base: Optional[Dict[str, Any]]) -> None:
    """« Prendre celle de MyPuls ». Le plus souvent, _suivre suffit. Mais à une
    liaison par le nom, le site n'a jamais rien reçu de cette version (`jamais`),
    alors qu'elle est notée connue : ses lignes du début et de la fin passaient
    pour « déjà venues, retirées ici exprès », restaient dans « à replacer » d'un
    script dit pareil, et deux clics plus tard partaient aussi de là-bas. Là, tout
    ce qu'elle porte est neuf ici, à sa place et dans son ordre ; ce qui est en
    place n'attend plus."""
    if not sm.get("jamais"):
        return _suivre(s, sm, paires, base, choisi=True)
    plan = _plat(s, _finit(s, sm))
    n_ici, n_la = collections.Counter(_lignes_mp(s)), collections.Counter(_lignes_mp(sm))
    _suivre(s, sm, paires, None, choisi=True)
    lieux = [(s, "debut", sm["debut"], None)] + [(e, "entre", em["entre"], e) for e, em in zip(s["etapes"], sm["etapes"])] + [(s, "fin", sm["fin"], None)]
    trop = collections.Counter(_lignes_mp(s)) - (n_ici | n_la)
    for ou, k, la, e in lieux:
        _meler(ou, k, la, e)
        for x in (collections.Counter(ou[k]) - collections.Counter(la)).elements():
            if trop[x] > 0:                 # rangée ici à une autre place : celle de MyPuls l'emporte, une seule fois
                trop[x] -= 1
                del ou[k][len(ou[k]) - 1 - ou[k][::-1].index(x)]
    s["orphelins"] = list((collections.Counter(s.get("orphelins") or []) - n_la).elements())
    _en_cases(s, plan)


def _bleues_neuves(s: Dict[str, Any], sm: Dict[str, Any], base: Optional[Dict[str, Any]], en_place: bool = True) -> None:
    """Le site garde son contenu et `sm` devient la version connue de MyPuls :
    ses lignes bleues que `base`, la version connue jusque-là, n'avait pas
    viennent quand même. Sans ça elles étaient notées « connues » sans être
    jamais arrivées, et _suivre, qui n'ajoute que ce qui est neuf là-bas, ne
    les apportait plus jamais. `en_place` : dans leur étape (par son numéro
    MyPuls), au début ou à la fin. Sinon — un script né de MyPuls dont on ne
    sait pas ce qu'il en avait reçu : une ligne qu'il n'a pas a pu être retirée
    ou réécrite ici exprès — toutes dans « orphelins », à replacer ou à retirer."""
    replie = _finit(s, base, sm)
    plan = _plat(s, replie)
    replie = replie and bool(plan["etapes"]) and any(c in ("apres", "nego") for _, c in plan["etapes"][-1]["lignes"])
    avant = {e.get("mp_id"): e for e in (base or {}).get("etapes") or [] if e.get("mp_id")}
    par_mp = {e["mp_id"]: e for e in s["etapes"] if e.get("mp_id")}
    # combien de fois le site porte déjà chaque message, où que ce soit (à part compris)
    n_ici = collections.Counter([x for e in s["etapes"] for x in (e.get("entre") or []) + (e.get("nego") or [])]
                                + list(s.get("debut") or []) + list(s.get("fin") or []) + list(s.get("orphelins") or []))
    # « Neuve » : MyPuls l'a plus de fois qu'avant, où que ce soit. Jugée place
    # par place, une ligne déjà connue que MyPuls avait seulement changée de
    # place (une étape ajoutée après elle), ou dont l'étape avait été refaite
    # sous un autre numéro, passait pour neuve : doublée, ou revenue dans
    # « Messages à replacer » à côté de sa version réécrite ici.
    # (Exemplaire par exemplaire, comme _suivre : un exemplaire de plus là-bas
    # n'arrive qu'une fois, et celui que le site avait déjà écrit à cette place
    # de lui-même est celui-là.)
    neufs = collections.Counter(_lignes_mp(sm)) - collections.Counter(_lignes_mp(base))
    sans_place: List[str] = []
    # chaque place de MyPuls : (où sur le site — None : nulle part —, champ, ce qu'il y a là-bas, ce qu'il y avait avant)
    lieux: List[Tuple[Optional[Dict[str, Any]], str, List[str], List[str]]] = [
        (par_mp.get(em.get("mp_id") or "") if en_place else None, "entre", em.get("entre") or [], (avant.get(em.get("mp_id")) or {}).get("entre") or [])
        for em in sm["etapes"]]
    if replie:                              # (les lignes de la dernière étape sont dans la fin, ici et dans `base` : posée devant, une neuve passait pour un après-média)
        lieux = [(s, "fin", la, (base or {}).get("fin") or []) if ou is s["etapes"][-1] else (ou, k, la, connues) for ou, k, la, connues in lieux]
    lieux += [(s if en_place else None, k, sm.get(k) or [], (base or {}).get(k) or []) for k in ("debut", "fin")]
    tri = [(ou, k, *_en_plus(la, connues, (ou.get(k) or []) if ou is not None else [])) for ou, k, la, connues in lieux]
    for _, _, deja, _ in tri:
        for x in deja:
            if neufs[x] > 0:
                neufs[x] -= 1
    for ou, k, _, manquent in tri:
        for x in manquent:
            if neufs[x] <= 0:
                continue                    # connu, seulement changé de place là-bas : il ne revient pas
            neufs[x] -= 1
            if ou is None:
                sans_place.append(x)
            else:
                ou[k] = (ou.get(k) or []) + [x]
    # Sans place ici : à part. L'étape n'existe pas sur le site : l'exemplaire
    # est neuf là-bas, il attend, même si le site porte le même message ailleurs
    # (comme _suivre, qui le pose : écarté parce que « déjà là », il était noté
    # connu sans être jamais arrivé). On ne sait pas ce que le script avait reçu
    # (`en_place` faux) : seulement ce que le site n'a pas déjà — compté, lui
    # aussi : MyPuls porte le message deux fois, le site une, il en attend un.
    rang: collections.Counter = collections.Counter()
    a_part = list(s.get("orphelins") or [])
    for x in sans_place:
        rang[x] += 1
        if x.strip() and (en_place or rang[x] > n_ici[x]):
            a_part.append(x)
    s["orphelins"] = a_part
    _en_cases(s, plan)


def _visible(s: Dict[str, Any]) -> str:
    """Tout ce qu'un script porte sur le site, pour savoir si une lecture de
    MyPuls y a changé quelque chose (le numéro MyPuls d'une étape n'en est
    pas). Les étapes entières : une étape remplacée par sa version brute perd
    son message d'avant et ses messages d'après, cela doit se voir aussi."""
    # (`or []` : une vieille fiche sans « orphelins » en reçoit une liste vide au
    # premier suivi — ce n'est pas un changement, pas de corbeille ni de version en plus pour rien)
    return json.dumps([s["nom"], s.get("debut") or [], s.get("fin") or [], s.get("orphelins") or [], bool(s.get("prive")),
                       [{k: v for k, v in e.items() if k != "mp_id"} for e in s["etapes"]]], sort_keys=True)


def _ecarts_mp(s: Dict[str, Any], sm: Dict[str, Any], inverse: Dict[str, str]) -> List[Dict[str, Any]]:
    """Ce qui sépare le script du site de sa version MyPuls, dans la forme de
    differences() : seulement ce que MyPuls connaît (nom, message, prix, médias)."""
    a, b = _ici(s, inverse), _la(_vu(sm))
    out = [] if a[0] == b[0] else [{"ou": 0, "quoi": "nom", "avant": a[0], "apres": b[0]}]
    for i in range(max(len(a[1]), len(b[1]))):
        x = a[1][i] if i < len(a[1]) else None
        y = b[1][i] if i < len(b[1]) else None
        if x is None or y is None:
            out.append({"ou": i + 1, "quoi": "ajoutee" if x is None else "retiree", "avant": (x or [""])[0], "apres": (y or [""])[0]})
            continue
        for k, quoi in enumerate(("message", "prix", "medias")):
            if x[k] != y[k]:
                out.append({"ou": i + 1, "quoi": quoi, **(smp.ecart_medias(x[k], y[k]) if quoi == "medias" else {"avant": x[k], "apres": y[k]})})
    return out


def etat_mp(s: Dict[str, Any], inverse: Dict[str, str]) -> str:
    """Où en est un script par rapport à sa copie de MyPuls : "" (il n'en a
    pas) · absent (effacé là-bas) · conflit · pareil · different (retouché ici
    depuis la dernière lecture)."""
    mp = s.get("mp")
    if not mp:
        return ""
    if mp.get("absent"):
        return "absent"
    if mp.get("conflit"):
        return "conflit"
    return "pareil" if _ici(s, inverse) == _la(mp.get("base") or {}) else "different"


def _lire_mypuls(m: Dict[str, Any], entier: bool = False) -> Dict[str, int]:
    """Copie sur le site les scripts de MyPuls dont le titre porte ONLYCHAT.
    Lit MyPuls, n'écrit que sur le site. Un par un : MyPuls limite le débit."""
    i = _compte_mypuls(m)
    if i is None:
        return _sans_compte(m["cle"])
    _dire(f"sans-compte-{m['cle']}", "")
    t0 = time.time()
    r = _mp_patient("list_scripts", {"creator_id": i})
    if not isinstance(r.get("scripts"), list):
        # Une réponse sans liste (une erreur que MyPuls ne nomme pas) passait
        # pour « zéro script » : toutes les copies se disaient effacées là-bas.
        raise Refus("MyPuls n'a pas rendu la liste de ses scripts : rien n'a été changé.")
    tous = [x for x in r["scripts"] if isinstance(x, dict) and x.get("id")]
    connus = {s["mp"]["id"]: s["mp"] for s in lire(m["cle"])["scripts"].values() if s.get("mp")}
    lus = []
    for x in tous:
        if not marque(x.get("name")):
            continue
        c = connus.get(str(x["id"]))
        if c and not entier and c.get("ligne") == _ligne(x) and time.time() - float(c.get("lu") or 0) < MP_ENTIER_S:
            lus.append((x, None))           # sa ligne n'a pas bougé, et il a été relu en entier il y a peu
            continue
        r = _mp_patient("get_script", {"creator_id": i, "script_id": x["id"]})
        if not isinstance(r.get("steps"), list):
            raise Refus(f"MyPuls n'a pas rendu les étapes de « {x.get('name')} » : rien n'a été changé.")
        lus.append((x, r))
    return _ranger_mypuls(m["cle"], tous, lus, depuis=t0)


#: La liste des comptes de MyPuls est gardée une heure (acces_mypuls) : un
#: compte qui y manque n'est cru parti que s'il manque encore après.
SANS_COMPTE_S = 3600


def _sans_compte(cle: str) -> Dict[str, int]:
    """La model n'a plus de compte relié sur MyPuls : ses copies ne sont plus
    suivies, et l'écran le dit (« effacé sur MyPuls »). Sans ça elles restaient
    « suivies » pour toujours : la corbeille les refusait (« il reviendrait à
    la prochaine lecture ») alors que plus rien ne pouvait les ramener. Pas dès
    la première lecture : la liste des comptes peut être incomplète (une page
    en panne), et toutes les copies d'une model passeraient pour effacées."""
    with _VERROU:
        d = lire(cle)
        if not any(s.get("mp") and not s["mp"].get("absent") for s in d["scripts"].values()):
            return {}
        depuis = float(d.get("sans_compte") or 0)
        if not depuis:
            d["sans_compte"] = time.time()
            _ecrire(cle, d)
        if not depuis or time.time() - depuis < SANS_COMPTE_S:
            return {}
    n = _ranger_mypuls(cle, [], [], compte=False)
    _dire(f"sans-compte-{cle}", f"[scripts] {cle} : plus de compte relié sur MyPuls depuis plus d'une heure, "
                                 f"ses copies ONLYCHAT ne sont plus suivies")
    return n


def _ranger_mypuls(cle: str, tous: List[Dict[str, Any]], lus: List[Any], compte: bool = True, depuis: Optional[float] = None) -> Dict[str, int]:
    """Range sur le site ce que MyPuls montre de ses scripts ONLYCHAT. Site
    pas touché depuis la dernière lecture : il suit. Touché des deux côtés :
    rien n'est écrasé, les deux versions attendent un choix. `compte=False` :
    la model n'a plus de compte là-bas (voir _sans_compte)."""
    n = {"nouveaux": 0, "suivis": 0, "conflits": 0, "absents": 0, "marques": len(lus), "autres": len(tous) - len(lus)}
    maintenant = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _VERROU:
        d = lire(cle)
        if compte:
            d.pop("sans_compte", None)
        paires = d["paires"]
        inverse = {v: k for k, v in paires.items()}
        par_mp = {s["mp"]["id"]: s for s in d["scripts"].values() if s.get("mp")}
        faits = set(d.get("importes") or [])
        laisses = smp.laisses(cle, d, tous, depuis)     # ceux que le site est en train d'écrire là-bas
        connues = {k: copy.deepcopy(s["mp"].get("base")) for k, s in par_mp.items()}
        for x, r in [y for y in lus if str(y[0]["id"]) not in laisses]:
            k = str(x["id"])
            s = par_mp.get(k)
            ligne = {"titre": str(x.get("name") or ""), "maj": str(x.get("updated_at") or ""), "actif": bool(x.get("active"))}
            if s is not None:
                s["mp"].update(ligne)
                s["mp"].pop("absent", None)
            if r is None:
                continue
            sm = _de_mypuls(x, r) or {**_vide(_texte(x.get("name"), 200).strip() or "Script"), "mypuls": k}
            # La description de MyPuls est une note d'équipe (« Copie de … faite
            # le … »), pas le texte que lit l'IA d'OnlyChat : elle ne vient pas.
            sm["description"] = ""
            neuf = _vu(sm)
            if s is None:
                # déjà repris par « Tout importer » : c'est lui, sous son
                # nouveau titre, pas un deuxième script
                # (envoyé sur OnlyChat ou pas : écarté quand il y était déjà, il
                # se dédoublait — la copie brute affichée, le script travaillé
                # caché avec le lien, et l'envoi de la copie refusé)
                vieux = next((y for y in d["scripts"].values() if y.get("mypuls") == k and not y.get("mp")), None)
                # … ou celui qui porte déjà ce nom avec la marque : le même, pas une deuxième fiche
                jumeau = smp.homonyme(d, x, tous) if vieux is None else None
                vieux = vieux or jumeau
                if vieux is not None and (jumeau or vieux.get("v", 1) > 1 or vieux.get("touche") or vieux.get("oc_id")):
                    # retouché ici : il garde son travail (messages bleus
                    # compris) et prend seulement le titre de MyPuls
                    _jeter(d, vieux, "relié à MyPuls sous son titre ONLYCHAT")
                    vieux["nom"], vieux["v"], s = sm["nom"], vieux.get("v", 1) + 1, vieux
                    if jumeau:
                        smp.fin_unique(s)
                    memes = _memes_etapes(_ici(s, inverse)[1], _la(neuf)[1], paires)
                    if memes:
                        for a, b in zip(s["etapes"], sm["etapes"]):
                            a["mp_id"] = b.get("mp_id") or ""
                    # Ce que MyPuls a de bleu et que ce script n'a pas : ajouté
                    # là-bas depuis l'import, ou retiré ici exprès — on ne sait
                    # pas. Ça attend dans « orphelins » : avant, la version de
                    # MyPuls devenait « connue » sans que ces lignes soient
                    # jamais venues, et elles n'arrivaient plus. Un jumeau aux
                    # mêmes étapes n'a rien reçu de MyPuls : là, elles viennent
                    # à leur place, dans l'ordre de là-bas.
                    if jumeau and memes:
                        plan = _plat(s)
                        _a_sa_place(s, [(s, "debut", sm["debut"], {})] + [(a, "entre", b["entre"], a) for a, b in zip(s["etapes"], sm["etapes"])]
                                    + [(s, "fin", sm["fin"], s["etapes"][-1] if s["etapes"] else {})])
                        for a, b in zip(s["etapes"], sm["etapes"]):
                            _meler(a, "entre", b["entre"], a)
                        _meler(s, "debut", sm["debut"], None)
                        _meler(s, "fin", sm["fin"], s["etapes"][-1] if s["etapes"] else None)
                        _en_cases(s, plan)
                    else:
                        _bleues_neuves(s, sm, None, en_place=False)
                    if jumeau and not memes:
                        jumeau["choix"] = {**sm, "reuni": True, "jamais": True}     # deux contenus : rien n'est écrasé, il choisit
                else:
                    memes = False
                    if vieux is not None:
                        _jeter(d, vieux, "repris de MyPuls sous son titre ONLYCHAT")
                        sm.update(cle=vieux["cle"], vault=vieux.get("vault") or "", cree=vieux.get("cree") or maintenant, v=2)
                    else:
                        sm["cree"] = maintenant
                    s = d["scripts"][sm["cle"]] = sm
                s["mp"] = {"id": k, **ligne, "base": neuf, "ligne": _ligne(x), "lu": time.time()}
                if memes:
                    smp.a_comparer(s, neuf, inverse)
                if jumeau:
                    s["mypuls"] = k
                    s["mp"].update({"conflit": s.pop("choix")} if "choix" in s else {})
                par_mp[k] = s
                faits.add(f"mypuls:{k}")
                n["nouveaux"] += 1
                continue
            mp = s["mp"]
            mp.update(ligne=_ligne(x), lu=time.time())
            aligne = mp.pop("aligne", None)     # posé par enregistrer(), ne vaut que pour cette lecture-ci
            base = mp.get("base") or neuf
            renomme = False
            if neuf["nom"] != base.get("nom") and s["nom"].strip() == str(base.get("nom") or "").strip():
                # Pas renommé ici : le nom du site est le titre de MyPuls, il le
                # suit sans attendre un choix (comme plus bas quand le titre perd
                # la marque), que le reste ait été retouché ici ou non — la
                # version d'avant reste à la corbeille. Sans ça, ONLYCHAT retiré
                # puis remis dans le titre là-bas, la copie retouchée ici — ou
                # celle dont une étape travaillée ici avait été refaite là-bas
                # entre-temps — restait derrière « Les voir », avec un choix posé
                # sur le seul titre, et « Garder celle de YouLab » l'y laissait.
                # Et pour un simple renommage là-bas, le choix ne laissait que
                # l'ancien titre avec le travail d'ici, ou le nouveau sans lui.
                # Le choix en attente prend le titre lui aussi : sinon il
                # s'effaçait juste dessous (il ne valait plus la version connue)
                # sans que personne ait choisi.
                _jeter(d, s, "avant de suivre MyPuls")
                s["nom"], s["v"] = sm["nom"], s.get("v", 1) + 1
                base = mp["base"] = {**base, "nom": neuf["nom"]}
                for v in (mp.get("conflit"), aligne):
                    if v:
                        v["nom"] = sm["nom"]
                renomme = True
                if _meme_vue(base, neuf):
                    n["suivis"] += 1
            if _meme_vue(base, neuf):
                mp["base"] = neuf
                # MyPuls est revenu à la version connue : plus de choix à faire —
                # sauf si le choix porte sur cette version-là (posé à la réunion
                # avec un script travaillé ici, voir _reunir : il s'effaçait à la
                # lecture entière suivante, sans que personne ait choisi). Et
                # celui-là tombe quand le site dit la même chose que MyPuls
                # (aligné à la main dans l'éditeur) : sinon « Changé ici et sur
                # MyPuls », et une fenêtre sans une seule différence.
                # Changé là-bas puis remis comme avant, le choix de la réunion
                # reste aussi : le site n'a jamais porté cette version connue, il
                # n'y avait plus aucun bouton vers elle.
                c = mp.get("conflit")
                if c and _ici(s, inverse) == _la(neuf):
                    mp.pop("conflit")
                elif c and _vu(c) != neuf:
                    if c.get("reuni"):
                        mp["conflit"] = {**sm, "reuni": True, "jamais": bool(c.get("jamais"))}
                    else:
                        mp.pop("conflit")
                continue
            ici = _ici(s, inverse)
            la_meme = next((v for v in (base, neuf, aligne) if v and ici == _la(v)), None)
            if la_meme:
                # pas retouché ici depuis la dernière lecture (ou retouché
                # pareil, ou depuis qu'il s'est aligné à la main sur une version
                # de MyPuls qui a encore changé) : le site suit MyPuls
                avant = copy.deepcopy(s)
                for a, b in zip(s["etapes"], la_meme["etapes"]):
                    a["mp_id"] = b["mp_id"]         # même place, même contenu : c'est la même étape
                # Suivre, oui — sauf si une étape travaillée ici (message
                # d'avant, messages d'après, promo, rythme : MyPuls ne les
                # connaît pas, « pas touché » ne les regarde pas) n'y survit
                # pas : refaite là-bas sous un autre numéro avec un texte
                # corrigé, ou vidée de ses médias, elle arrivait brute et son
                # travail partait sans un mot. Là, les deux versions attendent.
                essai = copy.deepcopy(s)
                _suivre(essai, sm, paires, base)
                gardees = {e["cle"] for e in essai["etapes"]}
                if any(e["cle"] not in gardees and not _etape_nue(e) for e in s["etapes"]):
                    mp["conflit"] = sm
                    n["conflits"] += 1
                    continue
                _suivre(s, sm, paires, base)
                mp["base"] = neuf
                mp.pop("conflit", None)
                change = _visible(s) != _visible(avant)
                if change and not renomme:
                    # (renommé juste au-dessus : sa version d'avant est déjà à la
                    # corbeille, sous son ancien titre. Une deuxième, « nouveau
                    # titre, anciennes étapes », n'a jamais existé pour personne et
                    # prenait une des 200 places.)
                    _jeter(d, avant, "avant de suivre MyPuls")
                    s["v"] = s.get("v", 1) + 1
                if change or renomme:
                    n["suivis"] += 1
            elif aligne == neuf:
                # Aligné à la main sur cette version-là, puis retravaillé ici :
                # MyPuls n'a pas bougé depuis, il n'y a rien à choisir. Comme
                # « Garder celle de YouLab » : le site garde son contenu, ce que
                # MyPuls a de bleu en plus arrive, et cette version est connue.
                avant = copy.deepcopy(s)
                _bleues_neuves(s, sm, base)
                mp["base"] = neuf
                if _visible(s) != _visible(avant):
                    _jeter(d, avant, "avant de suivre MyPuls")
                    s["v"] = s.get("v", 1) + 1
                    n["suivis"] += 1
            else:
                c = mp.get("conflit") or {}
                mp["conflit"] = {**sm, "reuni": True, "jamais": bool(c.get("jamais"))} if c.get("reuni") else sm
                n["conflits"] += 1
        # Deux fiches pour un script : jusqu'au 31/12/2026 le lien par le nom n'existait
        # pas, MyPuls donnait une copie brute à côté de la fiche travaillée. Jamais
        # touchée, elle lui laisse son lien.
        for x, _ in lus:
            k = str(x["id"])
            c = par_mp.get(k)
            if k in laisses or not c or c.get("touche") or c.get("oc_id") or c["mp"].get("conflit"):
                continue
            s = smp.homonyme(d, x, tous, sauf=c)
            if s and s.get("oc_id") and not s.get("absent"):
                _reunir(d, s, c)
                s["mypuls"], par_mp[k] = k, s
        # un script suivi qui n'est plus là-bas, ou dont le titre a perdu la marque
        par_id, relus = {str(x["id"]): x for x in tous}, {str(x["id"]) for x, _ in lus}
        for k, s in par_mp.items():
            if k in relus or k in laisses:
                continue
            x, mp = par_id.get(k), s["mp"]
            if x is None:
                if not mp.get("absent"):
                    mp["absent"] = time.time()
                    n["absents"] += 1
                continue
            mp.pop("absent", None)
            titre, base = _texte(x.get("name"), 200).strip(), mp.get("base") or {}
            if titre and s["nom"].strip() == str(base.get("nom") or "").strip() and s["nom"] != titre:
                # le nom du site est le titre de MyPuls : sans ONLYCHAT là-bas,
                # le script sort de l'écran (il reste dans le fichier, compté)
                s["nom"], s["v"] = titre, s.get("v", 1) + 1
            if titre and base:
                base["nom"] = titre
            if titre and mp.get("conflit"):
                # Le choix en attente porte le titre du moment, lui aussi : tranché
                # pendant que le titre n'avait pas la marque, il rendait au script
                # son ancien titre (« Prendre celle de MyPuls »), ou notait l'ancien
                # comme connu (« Garder celle de YouLab ») — et au retour de la
                # marque le nom d'ici ne suivait plus, la copie restait cachée.
                mp["conflit"]["nom"] = titre
            mp.update(titre=str(x.get("name") or ""), maj=str(x.get("updated_at") or ""), actif=bool(x.get("active")), ligne="")
        for k, s in par_mp.items():
            mp = s["mp"]
            if k not in connues or not _meme_vue(connues[k], mp["base"]):
                smp.perimer(s)          # MyPuls a changé, ou la fiche vient de lui être reliée
            smp.plus_brouillon(s, inverse)
            if k not in laisses and smp.contredit(s, paires):
                n["conflits"] += 1
        d["importes"] = sorted(faits)
        if compte:
            # (sans compte, MyPuls n'a pas été lu : pas de « Relu à l'instant » à l'écran)
            d["lu_mp"] = time.time()
        # ceux que MyPuls a sans la marque : pas copiés (c'est la règle), mais comptés et dits
        ici = {str(y.get("mypuls") or "") for y in d["scripts"].values()} | set(par_mp)
        n["hors"] = sum(1 for x in tous if not marque(x.get("name")) and str(x["id"]) not in ici)
        _ecrire(cle, d)
    _dire(f"autres-{cle}", f"[scripts] {cle} : {n['autres']} script(s) de MyPuls sans ONLYCHAT dans le titre ne sont pas suivis "
                            f"(dont {n['hors']} absents du site)" if n["autres"] else "")
    return n


def synchroniser(cle: str, attendre: bool = False, force: bool = False, entier: bool = False, mypuls: bool = True,
                 leger: bool = False) -> Dict[str, Any]:
    """Relit MyPuls puis OnlyChat pour une model, en fond, une seule fois à la
    fois. MyPuls d'abord : ses copies ONLYCHAT doivent être sur le site avant
    que les scripts d'OnlyChat cherchent à qui se relier. Si MyPuls échoue,
    OnlyChat n'est pas lu ce tour-là — sinon chaque script d'OnlyChat se
    ferait un reflet sans marque, à défaire ensuite. `entier` : relire tous les
    scripts de MyPuls, même ceux dont la ligne n'a pas bougé. `mypuls=False` :
    après un clic qui n'a touché qu'OnlyChat (un interrupteur), lui seul.
    `leger` : ce clic n'a touché qu'un réglage, la liste d'OnlyChat suffit
    (voir _lire_onlychat)."""
    e = _SYNCHRO.setdefault(cle, {"en_cours": False, "erreur": "", "fait": 0, "bilan": {}, "mypuls": {}})
    limite = time.time() + ATTENTE_S
    while True:
        with _VERROU:
            if not e["en_cours"]:
                if not force and time.time() - e["fait"] < FRAIS_S:
                    return e
                e["en_cours"] = True
                break
            # Une relecture tourne déjà. Qui attend la sienne (après un clic
            # sur un interrupteur, avant de dire « le site vient de le relire »)
            # patiente : revenir tout de suite laissait l'état d'avant le clic.
            if not attendre or time.time() > limite:
                return e
        time.sleep(0.2)

    def faire():
        try:
            m = model(cle)
            # une créatrice vue seulement sur OnlyChat n'a pas de compte MyPuls
            if mypuls and m["onlychat"] and "mypuls" in m:
                e["mypuls"] = _lire_mypuls(m, entier)
            if m["oc"] and oc.cles():
                e["bilan"] = _lire_onlychat(m, leger)
            e["erreur"] = ""
        except (oc.Erreur, Refus) as ex:
            e["erreur"] = str(ex)
        except Exception as ex:                                    # noqa: BLE001
            print(f"[scripts] lecture de MyPuls et d'OnlyChat pour {cle} : {_sans_adresse(ex)}", flush=True)
            e["erreur"] = f"La lecture de MyPuls et d'OnlyChat a échoué ({type(ex).__name__})."
        finally:
            # aussi après une panne : sinon la page relance toutes les 5 s. Pas
            # après une relecture légère : elle n'a relu aucun script, et
            # repoussait la relecture entière de deux minutes à chaque clic (un
            # script retouché sur OnlyChat restait « pareil » pendant toute une
            # série de clics).
            if not leger:
                e["fait"] = time.time()
            e["en_cours"] = False
            smp.passage(cle)            # ce qui reste à porter sur MyPuls, même si OnlyChat n'a pas répondu
    if attendre:
        faire()
    else:
        threading.Thread(target=faire, daemon=True, name=f"scripts-{cle}").start()
    return e


# ------------------------------------------------------------ enregistrer ----

def _texte(v: Any, n: int) -> str:
    return str(v or "").replace("\r\n", "\n")[:n]


def _nombre(v: Any, mini: float, maxi: float, defaut: float) -> float:
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return defaut
    return min(max(x, mini), maxi) if x == x else defaut


def _medias_propres(l: Any) -> List[Dict[str, str]]:
    out = []
    for m in l if isinstance(l, list) else []:
        i = str(m.get("id") or "") if isinstance(m, dict) else ""
        if m and m.get("src") in ("oc", "mym") and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) and {"src": m["src"], "id": i} not in out:
            out.append({"src": m["src"], "id": i})
    return out[:60]


def _lignes(l: Any) -> List[str]:
    # Sans blanc au bord, comme MyPuls les rend : avec une espace ou un retour à
    # la ligne de trop, la ligne n'était plus reconnue quand l'équipe la
    # corrigeait là-bas. L'ancienne restait, et y était réécrite à côté de la neuve.
    return [t for t in (_texte(x, 2000).strip() for x in (l if isinstance(l, list) else [])[:60]) if t]


def _couper(cases: List[Optional[int]], n: int) -> List[int]:
    """Range une liste en `n` cases qui se suivent, quand on sait de laquelle
    était chaque ligne (None : on ne sait pas). Les coupures qui changent le moins
    de lignes de case ; à égalité, les plus hautes."""
    # mieux[j][c] : combien de lignes, depuis la j-ième, gardent leur case si aucune n'est avant la case c
    mieux = [[0] * n]
    for x in reversed(cases):
        l = [mieux[0][c] + (x == c) for c in range(n)]
        mieux.insert(0, [max(l[c:]) for c in range(n)])
    out, c = [], 0
    for j, x in enumerate(cases):
        c = max(q for q in range(c, n) if mieux[j + 1][q] + (x == q) == mieux[j][c])
        out.append(c)
    return out


def _coupe(chaudes: List[Optional[bool]]) -> int:
    """Combien de lignes, depuis le début, sont de la chauffe."""
    return _couper([None if x is None else 0 if x else 1 for x in chaudes], 2).count(0)


def _chauffe(l: List[str], entre: List[str]) -> List[str]:
    """La case « Chauffe » d'une étape (chauffer, puis amener la suite) : toujours
    le DÉBUT de `entre`, qui garde toutes les lignes bleues de l'étape dans
    l'ordre. Ni la copie MyPuls, ni les relectures, ni le choix entre deux
    versions n'ont donc à connaître la case, et ranger les lignes n'en change
    jamais l'ordre : une ligne que l'équipe avait mise en premier sur MyPuls
    passait derrière la chauffe dès qu'on enregistrait une description. `l` : les
    lignes qu'on sait de la chauffe (celles de tout un script, parfois)."""
    reste, chaudes = collections.Counter(_texte(x, 2000).strip() for x in l), []
    for x in entre:
        chaudes.append(reste[x.strip()] > 0)
        reste[x.strip()] -= 1
    return entre[:_coupe(chaudes)]


def _chauffe_suit(chauffe: List[str], connues: List[str], la: List[str]) -> List[str]:
    """La case « Chauffe » quand MyPuls a changé les lignes de l'étape (`connues`
    -> `la`) : une ligne réécrite sur place garde la sienne, une ligne ajoutée ou
    déplacée prend celle où l'équipe l'a posée."""
    n, chaudes = len(_chauffe(chauffe, connues)), [None] * len(la)
    for quoi, i, i2, j, j2 in difflib.SequenceMatcher(None, connues, la, False).get_opcodes():
        for k in range(j, j2 if quoi in ("equal", "replace") else j):
            # (plus de lignes qu'avant, ou moins : celle d'avant qui lui ressemble le plus)
            v = i + k - j if i2 - i == j2 - j else max(range(i, i2), key=lambda q: difflib.SequenceMatcher(None, connues[q], la[k]).ratio())
            chaudes[k] = v < n
    return la[:_coupe(chaudes)]


def enregistrer(cle: str, sid: str, recu: Dict[str, Any], par: str = "") -> Dict[str, Any]:
    """Garde sur le site ce que l'éditeur envoie. Rien ne part ailleurs."""
    filtre = model(cle)["onlychat"]         # avant le verrou : model() peut relire OnlyChat
    with _VERROU:
        d = lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            raise Refus("Ce script n'existe plus : recharge la page.")
        if int(recu.get("v") or 0) != int(s.get("v", 1)):
            raise Refus("Ce script a changé pendant que tu l'éditais (ici, sur OnlyChat ou sur MyPuls). Copie ton texte puis recharge la page.")
        nom = _texte(recu.get("nom"), 200).strip()
        if not nom:
            raise Refus("Il faut un nom.")
        if filtre and marque(s["nom"]) and not marque(nom):
            raise Refus("Garde ONLYCHAT dans le titre : sans lui, le script sort de cet écran.")
        vieilles, etapes = {e["cle"]: e for e in s["etapes"]}, []
        for e in (recu.get("etapes") if isinstance(recu.get("etapes"), list) else [])[:50]:
            v = vieilles.get(str(e.get("cle") or "")) or {}
            va = {p.get("id"): p for p in v.get("apres") or [] if p.get("id")}
            prix, promo = round(_nombre(e.get("prix"), 0, 100000, 0), 2), bool(e.get("promo"))
            entre = _lignes(e.get("entre"))
            chauffe = _chauffe(_lignes(e.get("chauffe")), entre)
            etapes.append({
                "cle": v.get("cle") or uuid.uuid4().hex[:8], "id": v.get("id") or "", "mp_id": v.get("mp_id") or "",
                "message": _texte(e.get("message"), 3000), "avant": _texte(e.get("avant"), 1000), "prix": prix, "promo": promo,
                "prix_promo": round(_nombre(e.get("prix_promo"), 0, 100000, 0), 2),
                "medias": _medias_propres(e.get("medias")), "rythme": e.get("rythme") if e.get("rythme") in oc.RYTHMES else "normal",
                "suite": bool(e.get("suite")), "attendre": bool(e.get("attendre")), 
                # pour les chatteurs seulement : négocier l'étape, puis chauffer le fan et amener la suivante
                "nego": _lignes(e.get("nego")), "entre": entre, **({"chauffe": chauffe} if chauffe else {}),
                "apres": [{"id": p.get("id") if p.get("id") in va else "", "texte": _texte(p.get("texte"), MAX_APRES),
                           "delai": int(_nombre(p.get("delai"), 0, 86400, 30)), "medias": _medias_propres(p.get("medias"))}
                          for p in (e.get("apres") if isinstance(e.get("apres"), list) else [])[:20]
                          # (ajouté et laissé vide : il s'en va comme les lignes des autres cases, au lieu de bloquer l'envoi)
                          if _texte(p.get("texte"), MAX_APRES).strip() or _medias_propres(p.get("medias"))]})
        _jeter(d, s, "avant l'enregistrement" + (f" de {par}" if par else ""))
        vieux = copy.deepcopy(s)
        s.update(nom=nom, description=_texte(recu.get("description"), 10000), strict=bool(recu.get("strict")),
                 heures=round(_nombre(recu.get("heures"), .5, 48, 1.5) * 2) / 2, depensiers=bool(recu.get("depensiers")), etapes=etapes,
                 debut=_lignes(recu.get("debut")), fin=_lignes(recu.get("fin")), orphelins=_lignes(recu.get("orphelins")))
        s["v"], s["touche"] = s.get("v", 1) + 1, time.time()
        mp = s.get("mp") or {}
        c = mp.get("conflit")
        if c and not _ecarts_mp(s, c, {v: k for k, v in d["paires"].items()}):
            # Aligné à la main sur la version proposée : plus rien à choisir. Sans
            # ça le bandeau « Changé ici et sur MyPuls » restait, avec une fenêtre
            # sans une seule différence, jusqu'à la lecture entière suivante de
            # MyPuls (dix minutes). La version connue ne bouge pas : si MyPuls en
            # a une plus récente, la lecture suivante la suit, lignes bleues comprises.
            # `aligne` : cette version-là, gardée jusqu'à cette lecture. Le travail
            # continue souvent avant elle, et elle y voyait « touché des deux
            # côtés » : elle reposait un choix entre ce qu'il venait d'écrire et la
            # version sur laquelle il s'était déjà aligné.
            for a, b in zip(s["etapes"], c["etapes"]):
                a["mp_id"] = b.get("mp_id") or ""       # même place, même contenu : c'est la même étape
            mp["aligne"] = _vu(mp.pop("conflit"))
        smp.garde_ici(cle, vieux, s, {v: k for k, v in d["paires"].items()})     # gardé ici : rien ne part avant qu'il l'envoie
        _ecrire(cle, d)
        return copy.deepcopy(s)


def ajouter(cle: str, nom: str, vault: str = "", medias: Any = ()) -> Dict[str, Any]:
    """Un script de plus, sur le site seulement. Venu d'un dossier du vault,
    il en prend le nom : c'est le même nom partout."""
    nom = _texte(nom, 200).strip()
    if not nom:
        raise Refus("Il faut un nom.")
    with _VERROU:
        d = lire(cle)
        for s in d["scripts"].values():
            if vault and s.get("vault") == vault:
                raise Refus(f"« {s['nom']} » est déjà dans tes scripts.")
        s = _vide(nom)
        s["etapes"] = _en_etapes(list(medias))
        s["vault"], s["cree"] = vault, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        d["scripts"][s["cle"]] = s
        _ecrire(cle, d)
        return copy.deepcopy(s)


def _etape(message: str = "", prix: float = 0, medias: Any = (), suite: Any = ()) -> Dict[str, Any]:
    return {"cle": uuid.uuid4().hex[:8], "id": "", "message": message, "avant": "", "prix": prix, "promo": False, "prix_promo": 0,
            "medias": [{"src": "mym", "id": i} for i in medias], "rythme": "normal", "suite": False, "attendre": True,
            "nego": [], "entre": list(suite), "apres": []}


def _dossier_entier(m: Dict[str, Any], dossier: str) -> List[str]:
    """Les médias d'un dossier du vault, du premier envoyé au dernier."""
    out, suite = [], ""
    for _ in range(20):
        r = medias_vault(m, dossier, suite)
        out += [x["id"] for x in r["medias"]]
        suite = r["suite"]
        if not suite:
            break
    return list(dict.fromkeys(reversed(out)))


def _en_etapes(ids: List[str]) -> List[Dict[str, Any]]:
    # rien ne dit où couper : par 60, le plus qu'une étape accepte
    return [_etape(medias=ids[k:k + 60]) for k in range(0, len(ids), 60)]


def _de_mypuls(x: Dict[str, Any], r: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Un script de MyPuls dans la forme du site. Là-bas chaque message est une
    étape : celles qui portent un média restent des étapes ; les textes seuls
    sont ce que le chatteur dit entre deux médias, donc des transitions. Un
    script sans aucun média est une liste de messages prêts, jamais envoyée."""
    s = _vide(_texte(x.get("name"), 200).strip() or "Script")
    s["description"], s["mypuls"], ou = _texte(x.get("description"), 10000), str(x["id"]), s["debut"]
    for e in r.get("steps") or []:
        texte, ids = _texte(e.get("text"), 3000).strip(), [str(i) for i in e.get("media_ids") or []]
        if ids:
            s["etapes"].append(_etape(texte, round(_nombre(e.get("price"), 0, 100000, 0), 2), ids[:60]))
            s["etapes"][-1]["mp_id"] = str(e.get("id") or "")
            ou = s["etapes"][-1]["entre"]
        elif texte:
            if e.get("id"):
                s.setdefault("lignes_mp", {})[str(e["id"])] = texte
            ou.append(texte)
    if s["etapes"]:
        s["fin"], s["etapes"][-1]["entre"] = s["etapes"][-1]["entre"], []
    s["prive"] = not s["etapes"]
    return s if s["etapes"] or s["debut"] else None


def importer_tout(cle: str) -> Dict[str, Any]:
    """Tous les scripts d'une model d'un coup : ceux de MyPuls avec leurs
    étapes, puis les dossiers de scripts du vault qui n'en ont pas. Lit MyPuls,
    écrit seulement sur le site. Relancé, n'ajoute que ce qui manque."""
    from concurrent.futures import ThreadPoolExecutor
    m = model(cle)
    i = _mypuls_id(m)
    faits = set(lire(cle).get("importes") or [])
    tous = _mp("list_scripts", {"creator_id": i}).get("scripts") or []
    dossiers = [x for x in vault(m, True) if x["script"]]
    a_lire = [x for x in tous if f"mypuls:{x['id']}" not in faits]
    with ThreadPoolExecutor(4) as p:
        fiches = list(p.map(lambda x: _mp("get_script", {"creator_id": i, "script_id": x["id"]}), a_lire))
        contenus = dict(zip([x["id"] for x in dossiers], p.map(lambda x: _dossier_entier(m, x["id"]), dossiers)))
    neufs, n = [], {"scripts": 0, "messages": 0, "dossiers": 0, "vides": 0, "doubles": 0, "deja": len(tous) - len(a_lire)}
    for x, r in zip(a_lire, fiches):
        s = _de_mypuls(x, r)
        n["vides"] += s is None
        if s:
            neufs.append(s)
    # le type et la vignette de ceux qu'aucun dossier n'a montrés
    connus = set(lire(cle)["medias"])
    manque = list(dict.fromkeys(y["id"] for s in neufs for e in s["etapes"] for y in e["medias"] if f"mym:{y['id']}" not in connus))

    def voir(k: str) -> Optional[Dict[str, Any]]:
        try:
            g = _mp("get_media", {"creator_id": i, "media_id": k}).get("media") or {}
        except Refus:
            return None
        return {"id": k, "type": str(g.get("type") or "photo"), "duree": str(g.get("duration") or ""), "vignette": g.get("thumb_url") or "",
                "description": (g.get("meta") or {}).get("description") or ""} if g else None
    with ThreadPoolExecutor(4) as p:
        _retenir(m, "mym", [x for x in p.map(voir, manque) if x])

    def corps(s: Dict[str, Any]) -> str:
        s = copy.deepcopy(s)
        _plat(s)                            # (ses après-médias et ses négociations sont des lignes là-bas)
        return json.dumps([_norme(s["nom"].replace("(copie)", "")), s["debut"], s["fin"], [[e["message"], e["prix"], e["medias"], e["entre"]] for e in s["etapes"]]])
    maintenant = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _VERROU:
        d = lire(cle)
        faits, vus = set(d.get("importes") or []), {corps(s) for s in d["scripts"].values()}
        for s in neufs:
            if f"mypuls:{s['mypuls']}" in faits:        # deux clics en même temps
                continue
            if corps(s) in vus:
                n["doubles"] += 1
                continue
            vus.add(corps(s))
            s["cree"] = maintenant
            d["scripts"][s["cle"]] = s
            n["scripts" if s["etapes"] else "messages"] += 1
        for x in dossiers:
            if f"vault:{x['id']}" in faits or any(s.get("vault") == x["id"] for s in d["scripts"].values()):
                continue
            la = set(contenus[x["id"]])
            # le script tiré de ce dossier : au moins la moitié de ses médias y sont
            def part(s):
                ids = [y["id"] for e in s["etapes"] for y in e["medias"] if y["src"] == "mym"]
                return sum(k in la for k in ids) / len(ids) if ids else 0
            libres = [s for s in d["scripts"].values() if not s.get("vault") and not s.get("prive") and not s.get("absent")]
            s = max(libres, key=part, default=None)
            if s is None or part(s) < .5:
                s = next((s for s in libres if _norme(s["nom"]) == _norme(x["nom"])), None)
            if s:
                s["vault"] = x["id"]
            elif la:
                s = _vide(x["nom"])
                s.update(vault=x["id"], cree=maintenant, etapes=_en_etapes(contenus[x["id"]]))
                d["scripts"][s["cle"]] = s
                n["dossiers"] += 1
            else:
                n["vides"] += 1
                continue                                # vide aujourd'hui : repris une fois rempli
            faits.add(f"vault:{x['id']}")
        d["importes"] = sorted(faits | {f"mypuls:{x['id']}" for x in a_lire})
        _ecrire(cle, d)
    return n


#: Envoi fini -> quand on a commencé à chercher ses médias dans le vault.
_CHERCHE: Dict[str, float] = {}
CHERCHE_S = 120
#: Un remplissage où il restait des médias à placer est retenté, de plus en
#: plus tard (2 min, 4, 8… une heure au plus), et pas sans fin.
REMPLIR_ESSAIS = 8
#: Envoi -> (quand, combien de fois de suite, pourquoi) MyPuls a refusé de
#: montrer son dossier au premier essai. Réessayé de plus en plus tard, comme
#: un remplissage incomplet (2 min, 4, 8… une heure au plus).
_REFUSE: Dict[str, Tuple[float, int, str]] = {}


def _a_retenter(dit: Dict[str, Any], numeros: Dict[str, str]) -> bool:
    """Un remplissage déjà noté mérite-t-il un nouvel essai ? Seulement s'il
    reste des fichiers à placer dont la file connaît le numéro : MyPuls montre
    parfois un dossier en retard, et la file corrige parfois un numéro. Un
    fichier sans numéro (OnlyFans n'en rend pas) ne se retrouvera pas : le
    relire ne servirait à rien. Un remplissage noté avant le 31/12/2026 n'a pas
    `restent` : il n'est pas retenté, on ne saurait pas quoi ne pas remettre.
    Les essais où MyPuls n'a pas répondu (`pannes`) comptent aussi : sans eux
    le dossier d'un envoi était redemandé toutes les 2 min, sans fin."""
    n = max(int(dit.get("essais") or 1), 1) + int(dit.get("pannes") or 0)
    return (n < REMPLIR_ESSAIS and any(numeros.get(i) for i in dit.get("restent") or [])
            and time.time() - float(dit.get("le") or 0) > min(CHERCHE_S * 2 ** (n - 1), 3600))


def remplir(m: Dict[str, Any]) -> Dict[str, Any]:
    """Met dans leur script les médias du Drive arrivés dans le vault. Le
    script du dossier, sinon celui du même nom, sinon un neuf. Seulement sur
    le site : rien ne part sur OnlyChat. Rend l'état du dernier envoi.

    Ce qui n'a pas pu être placé est compté et gardé (`restent`) : `manquent`,
    les fichiers pas (encore) dans le dossier ou sans numéro ; `doubles`, ceux
    qui portent le numéro d'un autre fichier du même envoi. Avant, un numéro
    en double sautait sans un mot (un script rempli à 14 médias sur 15), et un
    remplissage noté avec des manquants n'était jamais retenté."""
    dit: Dict[str, Any] = {}
    a_moi: Optional[bool] = None
    for e in sd.te.arrives(_dk(m), sd.SOURCE):
        avant = lire(m["cle"]).get("remplis", {}).get(e["id"]) or {}
        dit = avant
        if avant and not _a_retenter(avant, e["numeros"]):
            continue
        vu = _REFUSE.get(e["id"])
        if not avant and vu and time.time() - vu[0] < min(CHERCHE_S * 2 ** (vu[1] - 1), 3600):
            # MyPuls vient de refuser ce dossier : pas redemandé à chaque
            # rafraîchissement (la page relançait toutes les 6 s), et les envois
            # suivants n'attendent plus derrière lui — avant, l'erreur arrêtait
            # tout : un dossier que MyPuls ne montre plus bloquait le rangement
            # de tous les envois d'après. La carte dit pourquoi (pas « MYM le
            # range… », qui ferait redemander la page toutes les 2 s).
            dit = {"refus": vu[2]}
            continue
        if a_moi is None:
            # La file envoie au MYM de la model, sinon à son OnlyFans. La fiche
            # de l'autre compte (« lola-of ») voit les mêmes envois : sans ça,
            # elle cherchait leurs médias dans son propre vault, n'y trouvait
            # rien et notait « N manquants » pour des médias bien arrivés ailleurs.
            la_file = sd.te.comptes().get(_dk(m))
            a_moi = la_file is None or _compte_mypuls(m) == int(la_file)
        if not a_moi:
            return {}
        encore = bool(avant)                      # un nouvel essai : seulement ce qui restait à placer
        dos = str(e["dossier"]["id"])
        a_voir = set(avant.get("restent") or []) if encore else {i for ids in e["suite"]["etapes"] for i in ids}
        voulus = {n for i, n in e["numeros"].items() if n and i in a_voir}
        # le dossier fait foi : un numéro qui n'y est pas serait une autre photo
        la, suite = {}, ""
        try:
            for _ in range(12):
                r = medias_vault(m, dos, suite)
                la.update({x["id"]: x for x in r["medias"]})
                suite = r["suite"]
                if not suite or voulus <= set(la):
                    break
        except Refus as ex:
            if encore:
                # MyPuls ne répond pas : l'heure de l'essai avance quand même, sinon
                # chaque rafraîchissement de la page relisait le dossier (« 429 »).
                # La panne est comptée à part : elle allonge l'attente suivante et
                # borne le nombre d'essais, sans passer pour un essai fait.
                with _VERROU:
                    d = lire(m["cle"])
                    if (d.get("remplis", {}).get(e["id"]) or {}) == avant:
                        d["remplis"][e["id"]] = {**avant, "le": time.time(), "pannes": int(avant.get("pannes") or 0) + 1}
                        _ecrire(m["cle"], d)
            else:
                # (la raison ira sur la carte : sans adresse — MyPuls en met parfois une,
                # signée, dans son message d'erreur — et finie par un point)
                pourquoi = _ADRESSE.sub("<adresse>", str(ex))[:300].rstrip()
                pourquoi += "" if pourquoi[-1:] in (".", "!", "?", "…") else "."
                _REFUSE[e["id"]] = (time.time(), (_REFUSE.get(e["id"]) or (0, 0, ""))[1] + 1, pourquoi)
            raise
        _REFUSE.pop(e["id"], None)
        if not encore and not voulus <= set(la) and time.time() - _CHERCHE.setdefault(e["id"], time.time()) < CHERCHE_S:
            return {"attend": True}
        with _VERROU:
            d = lire(m["cle"])
            if (d.get("remplis", {}).get(e["id"]) or {}) != avant:       # deux pages ouvertes : une seule remplit
                dit = d.get("remplis", {}).get(e["id"]) or {}
                continue
            libres = [s for s in d["scripts"].values() if not s.get("absent")]
            if encore and avant.get("cle"):
                # le script du premier essai, et lui seul : retiré depuis, il n'est ni refait ni remplacé par un autre
                s = next((s for s in libres if s["cle"] == avant["cle"]), None)
                if s is None:
                    dit = {**avant, "cle": "", "essais": REMPLIR_ESSAIS, "le": time.time()}
                    d["remplis"][e["id"]] = dit
                    _ecrire(m["cle"], d)
                    print(f"[scripts] {m['cle']} envoi {e['id']} : le script rempli au premier essai n'est plus là, "
                          f"{len(avant.get('restent') or [])} média(s) restent à ranger à la main", flush=True)
                    continue
            else:
                s = next((s for s in libres if s.get("vault") == dos), None) or \
                    next((s for s in libres if not s.get("vault") and _norme(s["nom"]) == _norme(e["dossier"]["nom"])), None) or \
                    next((s for s in libres if not s.get("vault") and not s.get("mp") and marque(s["nom"]) and _cle_nom(s["nom"]) == _cle_nom(e["dossier"]["nom"])
                          and not any(t["medias"] for t in s["etapes"])), None)
                # (la dernière : « 41. BAIN · ONLYCHAT » fait par « Nouveau script », encore
                # vide, est bien celui du dossier « 41. BAIN ». Déjà rempli, ou copie de MyPuls
                # qui attend ses médias de là-bas : on n'y touche pas.)
            inverse = {v: k for k, v in d["paires"].items()}

            def numero(x: Dict[str, Any], inverse: Dict[str, str] = inverse) -> str:
                # Un média parti sur OnlyChat est revenu sous le numéro de sa fiche :
                # c'est toujours lui. Sans ça, après un envoi du script, un second
                # envoi du Drive dans le même dossier remettait les mêmes médias.
                return x["id"] if x["src"] == "mym" else inverse.get(x["id"], "")
            deja = {numero(x) for t in (s["etapes"] if s else []) for l in (t["medias"], *(p["medias"] for p in t["apres"])) for x in l} - {""}
            vus: set = set()                      # les numéros déjà portés par un fichier de CET envoi
            etapes, ajouts, restent, manquent, doubles, places = [], [], [], 0, 0, 0
            vieux: Optional[Dict[str, Any]] = None
            for ids in e["suite"]["etapes"]:
                l = []
                for i in ids:
                    n = e["numeros"].get(i)
                    if i not in a_voir:           # réglé à un essai d'avant
                        if n:
                            vus.add(n)
                    elif n is None:               # jamais arrivé dans le vault : l'envoi lui-même le dit
                        pass
                    elif not n or n not in la:
                        restent.append(i)
                        manquent += 1
                    elif n in vus:
                        # deux fichiers, un seul numéro : la file s'est trompée pour l'un des deux
                        restent.append(i)
                        doubles += 1
                    else:
                        vus.add(n)
                        if n not in deja:
                            l.append(n)
                if not l:
                    continue
                places += len(l)
                # Les fichiers de la même étape du Drive, par leur numéro et à leur
                # place. Pas ceux restés à placer à ce tour : un numéro en double est
                # celui d'un fichier d'une AUTRE étape, et le retardataire l'y suivait.
                rang = {e["numeros"][j]: k for k, j in enumerate(ids) if e["numeros"].get(j) and j not in restent}
                chez = next((t for t in s["etapes"] if any(numero(x) in rang for x in t["medias"])), None) if encore and s else None
                if chez is not None:
                    # arrivés en retard : avec ceux de la même étape, pas dans une étape à part en bas du script
                    ajouts.append((chez, l, rang))
                else:
                    etapes.append(_etape(medias=l))
            if s is None and etapes:
                # (sans la marque ONLYCHAT, donc hors de la liste : la carte de l'envoi le dit,
                # voir `hors_liste`. La lui donner ici empêchait la copie de MyPuls au même
                # titre de se relier à OnlyChat : deux lignes pareilles, aucune ne partait.)
                s = _vide(_texte(e["dossier"]["nom"], 200).strip() or "Script")
                s["cree"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                d["scripts"][s["cle"]] = s
            elif etapes or ajouts:
                vieux = copy.deepcopy(s)
                _jeter(d, s, "avant l'ajout des médias du Drive")
                s["v"] = s.get("v", 1) + 1
            if etapes or ajouts:
                s["vault"], s["touche"] = s.get("vault") or dos, time.time()
                for chez, l, rang in ajouts:
                    for n in l:
                        # à sa place du Drive (avant le premier média de l'étape qui le
                        # suit là-bas), pas à la fin : l'ordre de l'étape se perdait
                        k = next((q for q, x in enumerate(chez["medias"]) if rang.get(numero(x), -1) > rang[n]), len(chez["medias"]))
                        chez["medias"].insert(k, {"src": "mym", "id": n})
                s["etapes"] += etapes
                if vieux:
                    smp.garde_ici(m["cle"], vieux, s, inverse)      # ajoutés ici, envoyés par personne encore
            dit = {"cle": s["cle"] if s else "", "places": int(avant.get("places") or 0) + places,
                   "manquent": manquent, "doubles": doubles, "restent": restent,
                   "essais": int(avant.get("essais") or 0) + 1, "le": time.time(),
                   **({"pannes": int(avant["pannes"])} if avant.get("pannes") else {})}
            d["remplis"] = dict(list({**d.get("remplis", {}), e["id"]: dit}.items())[-100:])
            _ecrire(m["cle"], d)
        _CHERCHE.pop(e["id"], None)
        if manquent or doubles:
            print(f"[scripts] {m['cle']} envoi {e['id']} : {places} média(s) placés, {manquent} pas dans le dossier ou sans numéro, "
                  f"{doubles} avec le numéro d'un autre fichier (essai {dit['essais']})", flush=True)
        for k in [k for k in _CACHE if k.endswith("-" + m["cle"])]:
            _CACHE.pop(k, None)
    return dit


# ----------------------------------------------------------------- envoyer ----

def _resoudre(m: Dict[str, Any], s: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Remplace les médias du vault MyPuls par leurs jumeaux d'OnlyChat. Rend
    ceux qui n'en ont pas, et ce qui l'explique."""
    tous = [x for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]
    voulus = [x["id"] for x in tous if x["src"] == "mym"]
    if not voulus:
        return [], []
    pourquoi = _apparier(m, voulus, [sans_marque(s["nom"])], [s.get("vault") or ""])
    paires, manquent = lire(m["cle"])["paires"], []
    for x in tous:
        if x["src"] == "mym":
            if x["id"] in paires:
                x["src"], x["id"] = "oc", paires[x["id"]]
            else:
                manquent.append(x["id"])
    return manquent, pourquoi


def _vivantes(m: Dict[str, Any], ids: Any) -> set:
    """Celles de ces fiches qui existent encore sur OnlyChat. get_media_batch
    laisse de côté, sans rien dire, celles qu'il ne connaît plus (relevé le
    31/12/2026 chez sept créatrices)."""
    ids, out = sorted(set(ids)), set()
    for k in range(0, len(ids), LOT_MEDIAS):
        try:
            r = oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": ids[k:k + LOT_MEDIAS]})
        except oc.Erreur as e:
            if e.code != 400:
                raise
            # (« Invalid request parameters », tel quel à l'écran : ni ce qui a manqué, ni si le script était parti)
            raise Refus("OnlyChat n'a pas voulu dire si les médias de ce script existent encore. Rien n'est parti : réessaie dans une minute.") from e
        out |= {str(y.get("id")) for y in oc.liste(r, "medias", "media")}
    return out & set(ids)


def controler(m: Dict[str, Any], s: Dict[str, Any]) -> List[str]:
    """Ce qui ferait refuser l'envoi, dit avant de partir."""
    out = [] if s["etapes"] else ["Il n'y a encore aucune étape."]
    for i, e in enumerate(s["etapes"], 1):
        if m["plateforme"] == "mym" and 0 < e["prix"] < 5:
            out.append(f"Étape {i} : sur MYM, un prix est gratuit ou de 5 € au moins.")
        if e["promo"] and e["prix_promo"] >= e["prix"]:
            out.append(f"Étape {i} : le prix réduit doit être plus bas que le prix.")
        if e["prix"] and not e["medias"]:
            out.append(f"Étape {i} : payante, mais sans média.")
        if not e["message"].strip() and not e["medias"]:
            out.append(f"Étape {i} : vide, ni message ni média.")
        if any(not p["texte"].strip() for p in e["apres"]):
            out.append(f"Étape {i} : un message d'après est vide.")
    return out


def _sur_onlychat(m: Dict[str, Any]) -> None:
    if not m.get("onlychat", True):
        raise Refus(f"{m['nom']} est du marché US : il n'est pas branché sur OnlyChat, tout vient de MyPuls.")


def _relier(cle: str) -> Dict[str, Any]:
    m = model(cle)
    _sur_onlychat(m)
    if not oc.cles():
        raise Refus("La clé OnlyChat n'est pas encore posée (bouton 🔑).")
    if not m["oc"]:
        raise Refus(f"{m['nom']} n'est pas dans l'organisation OnlyChat de cette clé.")
    return m


#: Les envois en route : (model, script). En mémoire — le site tourne dans un seul processus.
_ENVOIS: set = set()


def envoyer(cle: str, sid: str, v: int, essai: bool) -> Dict[str, Any]:
    """`essai` : dit seulement ce qui changerait. Sinon l'envoie, puis relit
    OnlyChat, qui a le dernier mot sur ce qui est enregistré."""
    if essai:
        return _envoyer(cle, sid, v, True)
    # Un seul envoi à la fois par script : deux clics à une seconde d'écart
    # (deux onglets, deux admins) passaient tous deux le contrôle du nom et
    # créaient deux scripts sur OnlyChat. Le second, arrivé après la fin du
    # premier, tombe sur le contrôle de version. (`tente` ne sert pas à ça : il
    # reste posé après une réponse perdue et bloquerait le nouvel essai.)
    with _VERROU:
        if (cle, sid) in _ENVOIS:
            raise Refus("Un envoi de ce script est déjà en cours : attends qu'il finisse.")
        _ENVOIS.add((cle, sid))
    try:
        s = lire(cle)["scripts"].get(sid)
        parti = (time.time(), smp.extrait(s)) if s else None
        r = _envoyer(cle, sid, v, False)
    finally:
        _ENVOIS.discard((cle, sid))
    # Pris par OnlyChat (ou déjà pareil) : la copie MyPuls part aussi. Refusé,
    # quelle qu'en soit la raison : rien ne part nulle part. L'écran disait « Rien
    # n'est parti » ou « ce script a changé », et la version — celle d'une collègue
    # parfois — était écrite chez MyPuls quand même (relecture du 31/12/2026).
    if r.get("envoye"):
        smp.demander(cle, sid, parti=parti)
    return r


def _comme_la_bas(s: Dict[str, Any], paires: Dict[str, str]) -> Dict[str, Any]:
    """Le script tel qu'il partirait : ses médias du vault ramenés à leur jumeau
    d'OnlyChat quand on le connaît (une copie : la fiche n'est pas touchée)."""
    s = copy.deepcopy(s)
    for e in s["etapes"]:
        for l in (e["medias"], *(q["medias"] for q in e["apres"])):
            for x in l:
                if x["src"] == "mym" and x["id"] in paires:
                    x["src"], x["id"] = "oc", paires[x["id"]]
    return s


def _acter(x: Dict[str, Any], r: Dict[str, Any], greffer: bool = True) -> None:
    """La fiche prend acte de ce qu'OnlyChat porte : `r`, relu là-bas à
    l'instant, devient la version connue. À la fin d'un envoi, et quand un envoi
    d'avant y est passé sans que la fiche l'ait su."""
    if greffer:
        _greffer(x, r, par_place=True)
    # get_script ne rend ni « premier », ni l'ordre, ni le dossier (relevé le
    # 31/12/2026 ; seule la liste les donne) : ceux de la fiche restent. Sans
    # ça, après chaque envoi, le script sortait de son dossier à l'écran,
    # partait en bas de liste et perdait « premier », jusqu'à la relecture.
    r.update({k: x.get(k, r[k]) for k in ("premier", "ordre", "dossier")})
    for k in _LIBRES:
        x[k] = r[k]
    x["base"], x["v"], x["envoye"] = r, x.get("v", 1) + 1, time.time()
    x.pop("absent", None)           # il vient d'être relu là-bas : il y est


def _envoyer(cle: str, sid: str, v: int, essai: bool) -> Dict[str, Any]:
    m = _relier(cle)
    t0 = time.time()
    s = lire(cle)["scripts"].get(sid)
    if not s or int(v or 0) != int(s.get("v", 1)):
        raise Refus("Ce script a changé entre-temps : recharge la page.")
    if s.get("prive"):
        raise Refus("Ce script est gardé seulement sur YouLab.")
    if s.get("absent"):
        raise Refus("Ce script a été effacé sur OnlyChat. Fais-en une copie pour le renvoyer.")
    s, telle = copy.deepcopy(s), smp.extrait(s)
    souci = controler(m, s)
    if souci:
        return {"souci": souci}
    qui = {"creatorId": m["oc"], "platform": m["plateforme"]}
    la = None
    if s["oc_id"]:
        la = oc.script(oc.objet(oc.appeler("get_script", {**qui, "scriptId": s["oc_id"]}), "script"), m["plateforme"])
        if s.get("conflit") or not s.get("base") or forme(la) != forme(s["base"]):
            with _VERROU:
                d = lire(cle)
                x = d["scripts"].get(sid)
                # Un envoi de ce script a fini entre la lecture de la fiche et
                # celle d'OnlyChat (un autre onglet, un essai pendant l'envoi) :
                # ce qu'on vient de relire là-bas est SA version, pas une retouche.
                # Sans ça : « deux versions », sans rien à choisir.
                if x is None or int(x.get("v", 1)) != int(s.get("v", 1)):
                    raise Refus("Ce script a changé entre-temps : recharge la page.")
                if essai and (cle, sid) in _ENVOIS:
                    # L'envoi d'un autre onglet est encore en route (update_script
                    # passé, fiche pas encore écrite) : `v` n'a pas bougé, et ce
                    # qu'on vient de lire là-bas est SA version.
                    raise Refus("Un envoi de ce script est déjà en cours : attends qu'il finisse.")
                if forme(la) == forme(_comme_la_bas(x, d["paires"])):
                    # OnlyChat porte déjà exactement ce que le site a : un envoi
                    # d'avant y est passé sans que la fiche le sache (réponse
                    # d'update_script perdue, relecture de fin d'envoi en panne), ou
                    # le script a été aligné à la main. Rien à choisir : la fiche en
                    # prend acte, comme à la fin d'un envoi. Avant : « Changé des
                    # deux côtés », une fenêtre sans une seule différence, et
                    # « Garder celle d'OnlyChat » sortait de leur étape les messages
                    # bleus des étapes neuves.
                    _acter(x, la)
                    _ecrire(cle, d)
                    return {"changes": [], "nouveau": False, "actif": bool(la["actif"])} if essai else {"envoye": True, "rien": True}
                x["conflit"] = la
                _ecrire(cle, d)
            return {"conflit": True}
    else:
        # Jamais envoyé : si OnlyChat a déjà un script de ce nom, l'envoi en
        # créerait un deuxième. Une copie ONLYCHAT a d'habitude déjà le sien, et
        # le lien se fait à la relecture (envoyée avant, ou renvoyée après une
        # réponse perdue, elle le doublait). Un homonyme sans la marque ne se
        # relie plus par le nom : lui aussi partait en double.
        k = _cle_nom(s["nom"])
        if any(_cle_nom(x.get("name")) == k for x in oc.pages("list_scripts", qui, "scripts")):
            e = synchroniser(cle, attendre=True, force=True, mypuls=False)
            if (lire(cle)["scripts"].get(sid) or {}).get("oc_id"):
                raise Refus("OnlyChat avait déjà ce script. Le site vient de le relier : regarde son état avant de l'envoyer.")
            if e.get("en_cours") or e.get("erreur"):
                # pas relu (une autre relecture dure, ou celle-ci a échoué) : le
                # conseil « change son nom » ferait créer le doublon sous un autre nom
                raise Refus("OnlyChat a déjà un script de ce nom, et le site n'a pas pu le relire à l'instant pour le relier. Réessaie dans une minute.")
            raise Refus("OnlyChat a déjà un script de ce nom, et le site ne l'a pas relié à celui-ci. "
                        "Pour envoyer celui-ci à part, change son nom.")
    manquent, pourquoi = _resoudre(m, s)
    if manquent:
        # le bouton « Importer le dossier » n'aide que si le dossier n'est pas
        # encore sur OnlyChat : pas quand il y est et que l'ordre n'est pas sûr,
        # ni quand il y est déjà trouvé (noté dans `apparies`) et que les médias
        # sans jumeau viennent d'un autre dossier — le clic redemandait le
        # dossier du script, déjà importé, et la même fenêtre revenait sans fin
        la_bas = str(s.get("vault") or "") in lire(cle)["apparies"]
        return {"manquent": len(manquent), "dossier": s.get("vault") or "",
                # (aucun dossier n'explique : le site ne sait pas d'où viennent ces médias, et le dit)
                "pourquoi": pourquoi or ["aucun dossier du vault déjà importé sur OnlyChat ne contient ces médias : "
                                         "importe d'abord leur dossier là-bas, sous le même nom"],
                "importer": bool(s.get("vault")) and (any("pas encore importé" in x for x in pourquoi) or (not pourquoi and not la_bas))}
    # Un dossier refait là-bas (effacé puis réimporté) donne de nouveaux numéros
    # à ses photos : les anciens partaient sans un mot, l'étape arrivait vide
    # chez les fans et la fiche disait « Comme sur OnlyChat ».
    siens = {x["id"] for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l}
    partis = siens - _vivantes(m, siens)
    if partis:
        ou = [str(n) for n, e in enumerate(s["etapes"], 1) if any(x["id"] in partis for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l)]
        return {"manquent": len(partis), "dossier": s.get("vault") or "", "importer": False,
                "pourquoi": [f"étape{'s' if len(ou) > 1 else ''} {', '.join(ou)} : ces médias n'existent plus sur OnlyChat (leur dossier a sans doute été "
                             "refait là-bas). Retire-les du script, puis reprends-les dans « Choisir les médias », onglet « Vault OnlyChat »"]}
    # la marque ne sert qu'à MyPuls et au site : là-bas le script porte son nom nu
    s["nom"] = _nom_oc(s)
    changes = differences(la, s)
    if essai:
        return {"changes": changes, "nouveau": not s["oc_id"], "actif": bool(la and la["actif"])}
    if not changes:
        return {"envoye": True, "rien": True}
    corps = oc.pour_envoi(s, m["plateforme"])
    if s["depensiers"] != bool(la and la["depensiers"]):
        corps["hiddenBelowFirstTier"] = s["depensiers"]
    if smp.ACTIF:
        with _VERROU:
            # Notée avant de partir, comme elle s'écrira sur MyPuls et comme OnlyChat
            # la rendra : si le site ne sait pas la fin de cet envoi, la relecture
            # dira s'il est passé, et la copie MyPuls suivra (voir recevoir).
            d = lire(cle)
            if sid in d["scripts"]:
                d["scripts"][sid]["part"] = {"le": t0, "ecrit": time.time(), "envoi": telle, "forme": forme(s)}
                _ecrire(cle, d)
    if s["oc_id"]:
        oc.appeler("update_script", {**qui, "scriptId": s["oc_id"], **corps})
        oid = s["oc_id"]
    else:
        if s.get("dossier"):
            corps["folderId"] = s["dossier"]
        for e in corps["steps"]:
            e.pop("id", None)
            for p in e["postMessages"]:
                p.pop("id", None)
        with _VERROU:
            # noté avant de partir : si la réponse se perd, la relecture
            # reconnaît le script créé à ce nom au lieu d'en faire un autre
            d = lire(cle)
            if sid in d["scripts"]:
                d["scripts"][sid]["tente"] = {"nom": corps["name"], "le": time.time()}
                _ecrire(cle, d)
        rep = oc.appeler("create_script", {**qui, **corps})
        oid = str(oc.objet(rep, "script").get("id") or (rep.get("scriptId") if isinstance(rep, dict) else "") or "")
        if not oid:
            raise Refus("OnlyChat a répondu sans donner le script créé. Clique sur ⟳ : il sera relié par son nom.")
        with _VERROU:
            # noté tout de suite : si la relecture échoue, le prochain envoi
            # met à jour ce script au lieu d'en créer un deuxième
            d = lire(cle)
            if sid in d["scripts"]:
                # (l'heure aussi : une relecture commencée avant la création ne
                # l'a pas dans sa liste, elle le dirait « effacé sur OnlyChat »)
                d["scripts"][sid].update(oc_id=oid, envoye=time.time())
                d["scripts"][sid].pop("tente", None)
                _ecrire(cle, d)
    r = oc.script(oc.objet(oc.appeler("get_script", {**qui, "scriptId": oid}), "script"), m["plateforme"])
    with _VERROU:
        d = lire(cle)
        x = d["scripts"].get(sid)
        if x is None:
            raise Refus("Le script est envoyé, mais il a disparu du site entre-temps : clique sur ⟳.")
        _acter(x, r, greffer=x.get("v") == s.get("v"))
        _ecrire(cle, d)
    # ce qu'OnlyChat a gardé autrement que demandé se voit, au lieu de passer
    ecarts = differences(s, r)
    if ecarts:
        print(f"[scripts] {cle} « {s['nom']} » : OnlyChat a gardé autre chose sur {len(ecarts)} point(s)", flush=True)
    return {"envoye": True, "ecarts": ecarts}


def agir(cle: str, action: str, sid: str = "", val: Any = None) -> Dict[str, Any]:
    """Les boutons de la liste. Chacun fait une chose, sur un clic."""
    if action == "synchroniser":
        _oublier(cle)                   # « relire » : un dossier importé là-bas à l'instant se voit tout de suite
        lire_descriptions(cle, tout=True)
        return {"synchro": dict(synchroniser(cle, force=True, entier=True))}
    if action in ("prive", "corbeille", "garder", "garder_mp", "copier"):
        return _agir_ici(cle, action, sid, val)
    if action in ("porter", "reglage_mypuls"):
        return smp.agir(cle, action, sid, val)
    if action == "decrire":
        return raconter(cle, sid, bool(val))
    m = _relier(cle)
    qui = {"creatorId": m["oc"], "platform": m["plateforme"]}
    perdu = False
    try:
        if action == "dossier_creer":
            oc.appeler("create_script_folder", {**qui, "name": _texte(val, 100).strip() or "Dossier"})
        elif action == "dossier_renommer":
            oc.appeler("update_script_folder", {**qui, "folderId": sid, "name": _texte(val, 100).strip() or "Dossier"})
        elif action == "dossier_actif":
            oc.appeler("set_script_folder_active", {**qui, "folderId": sid, "isActive": bool(val)})
            _noter_actif(cle, bool(val), dossier=sid)
        else:
            s = lire(cle)["scripts"].get(sid)
            if not s or not s.get("oc_id") or s.get("absent"):
                raise Refus("Ce script n'est pas sur OnlyChat.")
            ce = {**qui, "scriptId": s["oc_id"]}
            if action == "actif":
                oc.appeler("set_script_active", {**ce, "isActive": bool(val)})
                _noter_actif(cle, bool(val), sid)
            elif action == "premier":
                oc.appeler("set_first_script", {**ce, "firstScriptToUse": bool(val)})
            elif action == "dossier":
                oc.appeler("move_script_to_folder", {**ce, "folderId": str(val) if val else None})
            elif action == "dupliquer":
                oc.appeler("duplicate_script", {**ce, "name": _nom_oc(s)[:190] + " (copie)"})
            else:
                raise Refus("Action inconnue.")
    except oc.Erreur as ex:
        if ex.code:
            raise
        # Aucune réponse : le clic est peut-être passé quand même. L'écran disait
        # « OnlyChat ne répond pas » et gardait éteint un script que l'IA donnait
        # peut-être déjà. On relit, et on dit que c'est à vérifier.
        perdu = True
    e = synchroniser(cle, attendre=True, force=True, mypuls=False, leger=True)
    # Le clic est parti ; si la relecture n'a pas pu suivre (une autre dure
    # encore, ou OnlyChat n'a pas répondu), l'écran le dit au lieu de montrer
    # l'ancien état comme si le clic n'avait rien fait.
    return {**({"perdu": True} if perdu else {}), **({"pas_relu": True} if e.get("en_cours") or e.get("erreur") else {})}


def _noter_actif(cle: str, val: bool, sid: str = "", dossier: str = "") -> None:
    """OnlyChat vient de prendre l'interrupteur (d'un script, ou de tout un
    dossier) : la fiche le note tout de suite. Si la relecture qui suit
    n'aboutit pas, l'écran montrait éteint un script que l'IA donnait déjà."""
    with _VERROU:
        d = lire(cle)
        for s in d["scripts"].values():
            if s.get("oc_id") and not s.get("absent") and (s["cle"] == sid or (dossier and s.get("dossier") == dossier)):
                s["actif"] = val
        for x in d["dossiers"]:
            if dossier and x["id"] == dossier:
                x["actif"] = val
        try:
            _ecrire(cle, d)
        except Refus as ex:
            # OnlyChat a déjà pris le clic : répondre « rien n'est enregistré »
            # laissait croire éteint un script que l'IA donnait déjà. La
            # relecture qui suit échoue pareil, et l'écran dit « fait, pas relu ».
            print(f"[scripts] {cle} : interrupteur pris par OnlyChat, pas noté ici ({ex})", flush=True)


def _agir_ici(cle: str, action: str, sid: str, val: Any) -> Dict[str, Any]:
    # avant le verrou : model() peut relire OnlyChat. Hors du marché d'OnlyChat,
    # MyPuls n'est plus relu (synchroniser) : rien ne ramènerait une copie retirée.
    relu = action != "corbeille" or model(cle)["onlychat"]
    with _VERROU:
        d = lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            raise Refus("Ce script n'existe plus : recharge la page.")
        if action == "prive":
            if s.get("oc_id") and not s.get("absent"):
                raise Refus("Ce script est déjà sur OnlyChat.")
            s["prive"] = bool(val)
        elif action == "corbeille":
            if s.get("oc_id") and not s.get("absent"):
                raise Refus("Ce script vit sur OnlyChat : efface-le là-bas, il partira d'ici aussi.")
            if (s.get("porte") or {}).get("creer"):
                # MyPuls le crée ALLUMÉ : la fiche partie, plus rien ne savait qu'il fallait l'éteindre.
                raise Refus("Le site est en train de créer ce script sur MyPuls : réessaie dans quelques minutes.")
            mp = s.get("mp") or {}
            if relu and mp and not mp.get("absent") and marque(mp.get("titre")):
                # Retirée d'ici, la copie revenait brute à la lecture suivante
                # (deux minutes au plus) : le travail fait sur le site restait
                # dans la corbeille, que rien ne sait rouvrir.
                raise Refus("Ce script suit sa copie de MyPuls : retiré d'ici, il reviendrait à la prochaine lecture. "
                            "Pour l'enlever, retire ONLYCHAT de son titre sur MyPuls, ou efface-le là-bas.")
            _jeter(d, s, "retiré")
            del d["scripts"][sid]
        elif action == "copier":
            n = copy.deepcopy(s)
            n.update(cle=uuid.uuid4().hex[:12], oc_id="", nom=s["nom"][:190] + " (copie)", actif=False, premier=False, ordre=None,
                     groupe="", maj="", vault="", v=1, cree=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            # la copie n'est ni le script d'OnlyChat ni celui de MyPuls : elle ne suit aucun des deux
            for k in ("base", "conflit", "absent", "envoye", "mp", "mypuls", "tente", "porte", "brouillon", "part"):
                n.pop(k, None)
            for e in n["etapes"]:
                e.update(id="", cle=uuid.uuid4().hex[:8], mp_id="")
                for p in e["apres"]:
                    p["id"] = ""
            d["scripts"][n["cle"]] = n
            _ecrire(cle, d)
            return {"cle": n["cle"]}
        elif action == "garder_mp":
            mp = s.get("mp") or {}
            sm = mp.get("conflit")
            if not sm:
                raise Refus("Il n'y a plus de choix à faire : recharge la page.")
            _jeter(d, s, "choix entre le site et MyPuls")
            if val == "mypuls":
                # (une ligne qui attendait sans place et que cette version pose dans une étape n'attend plus : _suivre)
                _reprendre(s, sm, d["paires"], mp.get("base"))
                smp.oublier(s)              # il a renoncé à la sienne : plus d'envoi à finir
            else:
                # Le site garde son contenu, mais ce que MyPuls a ajouté de bleu
                # vient quand même : la fenêtre du choix ne montre que les textes,
                # les prix et les médias. Sans ça la transition neuve, notée
                # « connue » ici, n'arrivait plus jamais.
                _bleues_neuves(s, sm, mp.get("base"))
            # dans les deux cas, cette version de MyPuls est maintenant connue
            mp["base"] = _vu(sm)
            mp.pop("conflit")
            mp.pop("a_comparer", None)      # (il a vu les deux : plus rien à découvrir)
            s.pop("part", None)
            smp.plus_brouillon(s, {v: k for k, v in d["paires"].items()})
            if (s.get("porte") or {}).get("envoi"):
                smp.oublier(s)              # une version envoyée avant ce choix ne le défait pas ; le brouillon attend toujours
        else:
            r = s.get("conflit")
            if not r:
                raise Refus("Il n'y a plus de choix à faire : recharge la page.")
            _jeter(d, s, "choix entre les deux versions")
            if val == "onlychat":
                # jamais relié : ses étapes n'ont pas encore de numéro OnlyChat,
                # les messages bleus suivent la leur par sa place. Pareil quand
                # les deux versions disent la même chose (un choix posé après
                # une réponse perdue : rien à choisir) : par le numéro, les
                # messages bleus des étapes neuves, encore sans numéro ici,
                # sortaient de leur étape.
                _greffer(s, r, par_place=not s.get("base") or forme(r) == forme(_comme_la_bas(s, d["paires"])))
            else:
                s.pop("conflit")
            s["base"] = r
        s["v"] = s.get("v", 1) + 1
        _ecrire(cle, d)
        return {}


# ---------------------------------------------------------------- médias ----

def _garde(nom: str, duree: float, faire: Callable[[], Any], force: bool = False) -> Any:
    c = _CACHE.get(nom)
    if c and not force and time.time() - c[0] < duree:
        return c[1]
    v = faire()
    _CACHE[nom] = (time.time(), v)
    return v


def _vieille(nom: str) -> bool:
    """Une liste gardée depuis plus de 20 s : elle date peut-être d'avant un import."""
    return time.time() - (_CACHE.get(nom) or (0,))[0] > 20


def _mp(outil: str, args: Dict[str, Any]) -> Dict[str, Any]:
    r = _MYPULS(outil, args)
    if r.get("erreur"):
        raise Refus("MyPuls : " + str(r["erreur"]))
    return r


#: « SCRIPT BED VERT », « 1. LIT/MARON », « nouveau script déc », « 7 PINK
#: CHAMBRE » ; pas « 8/26 » ni « 08/2026 », qui sont des mois.
_EST_SCRIPT = re.compile(r"script|^\s*\d+\s*\.?\s*[^\d/\s.]", re.I)


def vault(m: Dict[str, Any], force: bool = False) -> List[Dict[str, Any]]:
    i = _mypuls_id(m)

    def faire():
        return [{"id": str(c["id"]), "nom": str(c.get("name") or "").strip(), "photos": int(c.get("photos") or 0),
                 "videos": int(c.get("videos") or 0), "script": bool(_EST_SCRIPT.search(str(c.get("name") or ""))),
                 "n": int(c.get("total") or (int(c.get("photos") or 0) + int(c.get("videos") or 0))), "dernier": _instant(c.get("latest_media_at"))}
                for c in _mp("list_media_collections", {"creator_id": i}).get("collections") or []]
    return _garde("vault-" + m["cle"], VAULT_S, faire, force)


def _retenir(m: Dict[str, Any], src: str, l: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Garde l'essentiel de chaque média vu (type, durée, adresse de la
    vignette) : l'éditeur montre ses médias sans tout relire. La description
    écrite sur le site passe devant celle du fournisseur.

    `lu` dans une fiche : l'heure où OnlyChat a été interrogé. Une description
    relue ou écrite là-bas depuis passe devant : la liste d'un dossier est
    gardée dix minutes, et rouvrir « Choisir les médias » après avoir décrit
    ramenait la colonne « Descriptions » de 46/46 à 0/46 (01/01/2027)."""
    with _VERROU:
        d = lire(m["cle"])
        avant = json.dumps(d["medias"], sort_keys=True)
        lues = _DESC_LUES.get(m["cle"], {}) if src == "oc" else {}
        l = [{**x, "description": d["medias"][f"oc:{x['id']}"].get("description") or ""}
             if x.get("lu") and lues.get(x["id"], 0) > x["lu"] and f"oc:{x['id']}" in d["medias"] else x for x in l]
        for x in l:
            d["medias"][f"{src}:{x['id']}"] = {k: x.get(k) for k in ("type", "duree", "vignette", "description") if x.get(k)}
        if json.dumps(d["medias"], sort_keys=True) != avant:
            _ecrire(m["cle"], d)
        desc = d["descriptions"]
    return [{"src": src, "id": x["id"], "type": x["type"], "duree": x["duree"],
             "description": desc.get(f"{src}:{x['id']}", x.get("description") or "")} for x in l]


# --- la description des médias chez OnlyChat : tout ce que son IA sait d'une photo
#
# Une description écrite là-bas (à la main, ou par « Describe with AI », la
# nuit) ne change ni le script ni sa date : aucune relecture ne la voyait. Le
# 31/12/2026 la fiche d'Emma en comptait 133 quand OnlyChat en avait 300. Elles
# se relisent donc à part, en fond, quand quelqu'un regarde la page : celles qui
# manquent toutes les cinq minutes, les autres une fois par jour.
SANS_DESC_S, DESC_S = 300, 86400
#: Par lots : sur MYM 63 passent (31/12/2026), sur OnlyFans pas plus de LOT_MEDIAS.
LOT_DESC = 50
_DESC_LUES: Dict[str, Dict[str, float]] = {}    # model -> média d'OnlyChat -> quand sa description a été lue (ou écrite) là-bas
_DESC_PANNE: Dict[str, float] = {}              # model -> la dernière lecture qui a échoué
_DESC_FILS: Dict[str, bool] = {}                # model en cours de lecture -> « tout relire » demandé entre-temps


def _medias_poses(s: Dict[str, Any]) -> List[Dict[str, str]]:
    return [x for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]


def _jumeau_oc(d: Dict[str, Any], x: Dict[str, str]) -> str:
    """Le numéro OnlyChat d'un média d'un script ; "" s'il n'y a pas (encore) son jumeau."""
    return x["id"] if x["src"] == "oc" else str(d["paires"].get(x["id"]) or "")


def _decrit(d: Dict[str, Any], i: str) -> bool:
    return bool(str((d["medias"].get("oc:" + i) or {}).get("description") or "").strip())


def decrits(d: Dict[str, Any], s: Dict[str, Any]) -> List[int]:
    """[médias décrits chez OnlyChat, médias] d'un script, chacun compté une
    fois. Un média du vault sans jumeau là-bas compte, et n'est pas décrit."""
    tous = {_jumeau_oc(d, x) or "mym:" + x["id"] for x in _medias_poses(s)}
    return [sum(1 for i in tous if _decrit(d, i)), len(tous)]


def lire_descriptions(cle: str, tout: bool = False) -> None:
    """Relit en fond, une seule fois à la fois, la description des médias posés
    dans les scripts d'une model. `tout` : même celles lues il y a peu (⟳).
    Une panne ne dit rien à l'écran : le compte d'avant reste, et un passage
    reprend cinq minutes après (la page redemandait sinon toutes les 5 s)."""
    with _VERROU:
        t0 = time.time()
        if cle in _DESC_FILS:
            _DESC_FILS[cle] = _DESC_FILS[cle] or tout       # ⟳ pendant une lecture : un passage complet la suit
            return
        if not tout and t0 - _DESC_PANNE.get(cle, 0) < SANS_DESC_S:
            return
        d, lues = lire(cle), _DESC_LUES.setdefault(cle, {})
        # les scripts montrés d'abord : ce sont eux qu'il regarde
        ids = dict.fromkeys(i for s in sorted(d["scripts"].values(), key=lambda s: not marque(s["nom"])) for i in (_jumeau_oc(d, x) for x in _medias_poses(s)) if i)
        ids = [i for i in ids if tout or t0 - lues.get(i, 0) > (DESC_S if _decrit(d, i) else SANS_DESC_S)]
        if not ids and d.get("lu_desc"):
            return
        _DESC_FILS[cle] = False

    def faire():
        try:
            m = model(cle)
            if not (m["oc"] and m["onlychat"] and oc.cles()):
                return
            n, souci, fin = LOT_DESC if m["plateforme"] == "mym" else LOT_MEDIAS, None, t0 + 120
            for k in range(0, len(ids), n):
                # la moitié des lectures de la minute reste aux clics et aux envois
                while oc.lectures(m["oc"]) >= oc.LECTURES_MIN // 2 and time.time() < fin:
                    _pause(1)
                lot, quand = ids[k:k + n], time.time()
                try:
                    r = oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": lot})
                except oc.Erreur as ex:
                    if souci:
                        raise
                    souci = ex                          # un lot refusé ne cache pas les autres
                    continue
                fiches, vus = [], lire(cle)["medias"]
                for y in (oc.media(x) for x in oc.liste(r, "medias", "media")):
                    if y["id"]:
                        # seule la description intéresse ici : une réponse sans le type ferait d'une vidéo connue une photo
                        vu = vus.get("oc:" + y["id"]) or {}
                        fiches.append({**y, **{c: vu[c] for c in ("type", "duree") if vu.get(c)}, "vignette": y["vignette"] or vu.get("vignette") or "", "lu": quand})
                _retenir(m, "oc", fiches)
                for i in lot:
                    lues[i] = max(lues.get(i, 0), quand)
            with _VERROU:
                d = lire(cle)
                if not d.get("lu_desc") and not (souci and len(ids) <= n):
                    d["lu_desc"] = time.time()          # avant, le compte de la fiche est faux : l'écran attend
                    _ecrire(cle, d)
            if souci:
                raise souci
            _DESC_PANNE.pop(cle, None)
        except Exception as ex:                                    # noqa: BLE001
            _DESC_PANNE[cle] = time.time()
            print(f"[scripts] {cle} : descriptions pas encore toutes relues ({_sans_adresse(ex)})", flush=True)
        finally:
            with _VERROU:
                if _DESC_FILS.pop(cle, False):
                    lire_descriptions(cle, tout=True)
    try:
        threading.Thread(target=faire, daemon=True, name=f"descriptions-{cle}").start()
    except RuntimeError as ex:          # plus un fil de libre : la model restait « en cours » jusqu'au redémarrage
        with _VERROU:
            _DESC_FILS.pop(cle, None)
            _DESC_PANNE[cle] = t0
        print(f"[scripts] {cle} : descriptions pas relues ({ex})", flush=True)


def medias_vault(m: Dict[str, Any], dossier: str, suite: str = "") -> Dict[str, Any]:
    a: Dict[str, Any] = {"creator_id": _mypuls_id(m), "limit": 50}
    if dossier:
        a["collection_id"] = dossier
    if suite:
        a["cursor"] = suite
    r = _mp("list_media", a)
    l = [{"id": str(x["id"]), "type": str(x.get("type") or "photo"), "duree": str(x.get("duration") or ""), "vignette": x.get("thumb_url") or "",
          "description": (x.get("meta") or {}).get("description") or ""} for x in r.get("media") or []]
    return {"medias": _retenir(m, "mym", l), "suite": r.get("next_cursor") or ""}


def dossiers_medias(m: Dict[str, Any], force: bool = False) -> List[Dict[str, Any]]:
    def faire():
        l = oc.liste(oc.appeler("list_folders", {"creatorId": m["oc"], "platform": m["plateforme"]}), "folders")
        return [{"id": str(x["id"]), "nom": str(x.get("name") or ""), "n": x.get("mediaCount") or x.get("mediasCount") or (x.get("_count") or {}).get("medias") or 0,
                 "mym": bool(x.get("fromMym"))}     # importé du vault MYM : le seul cas où ses médias ont un jumeau chez MyPuls
                for x in l if x.get("id")]
    return _garde("ocd-" + m["cle"], VAULT_S, faire, force)


def medias_onlychat(m: Dict[str, Any], dossier: str, force: bool = False) -> List[Dict[str, Any]]:
    def faire():
        quand = time.time()
        return [{**oc.media(x), "lu": quand} for x in oc.pages("list_media", {"creatorId": m["oc"], "platform": m["plateforme"], "folderId": dossier}, "medias", "media")]
    l = _garde(f"ocm-{m['cle']}-{dossier}", VAULT_S, faire, force)
    _retenir(m, "oc", l)
    return l


# ---------------------------------------------------- apparier les médias ----
# Un média du vault MyPuls et le même sur OnlyChat n'ont aucun identifiant en
# commun (vérifié le 31/12/2026 : le `mymMediaId` d'OnlyChat est un UUID de MYM,
# absent de tout ce que rend MyPuls, et le numéro de MyPuls n'est nulle part
# chez OnlyChat). Ce qui les relie, c'est leur place dans le dossier : OnlyChat
# crée les fiches d'un import en une fois et les liste de la plus récente à la
# plus ancienne, ce qui redonne l'ordre du dépôt sur MYM — celui que suivent
# aussi les numéros de MyPuls. Mesuré sur les 26 dossiers de Lola (900 médias) :
# à la même place, même type et même durée de vidéo, partout, sauf entre des
# médias déposés à la même seconde, qu'OnlyChat range dans un ordre à lui
# (6 vidéos sur 900, toutes dans ce cas). Entre deux photos rien ne se
# contrôle : ce qui n'est pas sûr reste sans jumeau, et c'est dit.

#: Un import d'OnlyChat tient en moins d'une seconde (0,3 s pour 90 médias).
#: Des fiches créées à plus de LOT_S d'écart : le dossier a été importé en
#: plusieurs fois, et l'ordre de sa liste ne dit plus rien.
LOT_S = 20
#: Au-delà, le refus d'apparier le dossier d'un script est réessayé.
REFUS_S = 120
REFUS_MAX_S = 3600


def _secondes(v: Any) -> Optional[int]:
    """107, « 01:47 », « 1:01:47 » : des secondes. None quand il n'y en a pas."""
    if v in (None, "") or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(round(v))
    try:
        n = 0
        for x in str(v).strip().split(":"):
            n = n * 60 + int(x)
        return n
    except ValueError:
        try:
            return int(round(float(str(v).replace(",", "."))))
        except ValueError:
            return None


def _instant(v: Any) -> Optional[float]:
    try:
        t = datetime.datetime.fromisoformat(str(v or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    # sans fuseau : lue en UTC, pas à l'heure du serveur — les dates de MyPuls
    # et d'OnlyChat se comparent entre elles
    return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).timestamp()


def _genre(t: Any) -> str:
    t = str(t or "").lower()
    return "video" if "vid" in t else "audio" if "aud" in t or "voice" in t else "photo"


def _rangs(A: List[Dict[str, Any]], B: List[Dict[str, Any]]) -> Tuple[Dict[str, str], List[str], str]:
    """Le cœur de l'appariement, sans réseau. `A` : des médias du vault, du
    plus ancien au plus récent ; `B` : ceux d'OnlyChat, dans l'ordre de sa
    liste. Chacun {id, genre, duree (secondes ou None), quand (instant)}.
    Rend (paires, flous, refus) — `flous` : les médias du vault dont la place
    n'est pas sûre, laissés sans jumeau ; `refus` : pourquoi rien n'est apparié."""
    if len(A) != len(B):
        return {}, [], f"{len(A)} dans le vault, {len(B)} sur OnlyChat"

    def colle(x, y):
        if x["genre"] != y["genre"]:
            return False
        # une photo ne se contrôle pas ; une vidéo, à sa durée, à 1 s près
        return x["genre"] == "photo" or (x["duree"] is not None and y["duree"] is not None and abs(x["duree"] - y["duree"]) <= 1)
    paires: Dict[str, str] = {}
    flous: List[str] = []
    i = 0
    while i < len(A):
        j = i + 1
        while j < len(A) and A[j]["quand"] == A[i]["quand"]:
            j += 1
        if j - i == 1:
            if not colle(A[i], B[i]):
                return {}, [], f"à la place {i + 1}, ce n'est pas le même média des deux côtés (type ou durée)"
            paires[A[i]["id"]] = B[i]["id"]
        else:
            # déposés à la même seconde : seul ce qui se reconnaît sans doute est apparié
            for genre in ("photo", "video", "audio"):
                xa, xb = [x for x in A[i:j] if x["genre"] == genre], [y for y in B[i:j] if y["genre"] == genre]
                if len(xa) != len(xb):
                    return {}, [], f"aux places {i + 1} à {j}, pas les mêmes types des deux côtés"
                if genre == "photo":
                    if len(xa) == 1:
                        paires[xa[0]["id"]] = xb[0]["id"]
                    else:
                        flous += [x["id"] for x in xa]
                    continue
                choix = {x["id"]: [y["id"] for y in xb if colle(x, y)] for x in xa}
                if any(not c for c in choix.values()):
                    return {}, [], f"aux places {i + 1} à {j}, une vidéo n'a pas la même durée des deux côtés"
                if all(len(c) == 1 for c in choix.values()) and len({c[0] for c in choix.values()}) == len(xa):
                    paires.update({a: c[0] for a, c in choix.items()})
                else:
                    flous += [x["id"] for x in xa]      # deux vidéos de la même durée : laquelle est laquelle ?
        i = j
    return paires, flous, ""


def _vault_entier(m: Dict[str, Any], dossier: str) -> List[Dict[str, Any]]:
    """Tous les médias d'un dossier du vault, du plus ancien au plus récent
    (les numéros de MyPuls suivent le dépôt), dans la forme de _rangs."""
    i, vus, suite = _mypuls_id(m), {}, ""
    for _ in range(60):
        a: Dict[str, Any] = {"creator_id": i, "collection_id": dossier, "limit": 50}
        if suite:
            a["cursor"] = suite
        r = _mp_patient("list_media", a)
        vus.update({str(x["id"]): x for x in r.get("media") or [] if isinstance(x, dict) and x.get("id")})
        suite = r.get("next_cursor") or ""
        if not suite:
            break
    else:
        raise Refus("Ce dossier du vault est trop gros pour être relu en entier.")
    # au passage, de quoi montrer ces médias dans l'éditeur sans les relire un par un
    _retenir(m, "mym", [{"id": k, "type": str(x.get("type") or "photo"), "duree": str(x.get("duration") or ""), "vignette": x.get("thumb_url") or "",
                         "description": (x.get("meta") or {}).get("description") or ""} for k, x in vus.items()])
    return [{"id": k, "genre": _genre(x.get("type")), "duree": _secondes(x.get("duration")), "quand": _instant(x.get("posted_at"))}
            for k, x in sorted(vus.items(), key=lambda z: (len(z[0]), z[0]))]


def _apparier_dossier(m: Dict[str, Any], c: Dict[str, Any], f: Dict[str, Any], frais: bool = False, noter: bool = True) -> Dict[str, str]:
    """Apparie le dossier du vault `c` au dossier OnlyChat du même nom `f`, et
    note dans la fiche ce qui a été fait, ou pourquoi rien ne l'a été.
    `frais` : relit la liste d'OnlyChat au lieu de la reprendre du cache de
    10 min (le refus « passager » durait sinon un quart d'heure : la même liste
    rendait le même refus). Sans `noter` : rend les paires trouvées, la fiche ne
    bouge pas (voir _jumelles_du_dossier)."""
    # (le vault est lu même si le dossier ne sera pas apparié : ses numéros,
    # gardés avec le refus, disent quel script attend ce dossier-là)
    A: List[Dict[str, Any]] = _vault_entier(m, c["id"])
    B: List[Dict[str, Any]] = []
    refus = "" if f.get("mym") else "sur OnlyChat, ce dossier ne vient pas du vault MYM"
    if not refus:
        l = medias_onlychat(m, f["id"], force=frais)
        if not frais and len(l) != f["n"]:
            # (pas une liste qu'on vient de relire : le nombre vient de la liste
            # des dossiers, gardée 10 min, et la même liste était lue deux fois)
            l = medias_onlychat(m, f["id"], force=True)
        B = [{"id": y["id"], "genre": _genre(y["type"]), "duree": _secondes(y["duree"]), "quand": _instant(y.get("cree"))} for y in l]
    # les dossiers qui existent là-bas en ce moment : pour savoir si celui d'avant vit toujours
    vivants = {x["id"] for x in dossiers_medias(m)}
    with _VERROU:
        d = lire(m["cle"])
        paires, neuves = d["paires"], {}
        flous: List[str] = []
        flous_oc: List[str] = []
        vieux = d["apparies"].get(c["id"]) or {}
        refait: Optional[Tuple[Dict[str, str], List[str], List[str]]] = None
        # Le dossier d'OnlyChat où CE dossier a ses paires. « oc » dit seulement
        # lequel a été regardé au dernier passage (_apparier en a besoin) : un
        # passage refusé face à un autre dossier — celui du vault renommé — y
        # notait cet autre dossier, qui passait deux minutes après pour « celui
        # d'avant », et les paires justes étaient refaites avec ses fiches.
        chez, y_sont = str(vieux.get("chez") or vieux.get("oc") or ""), False
        # Les médias que ce dossier a reliés lui-même. Un relevé d'avant ce champ :
        # tous ceux qu'il comptait, sauf si son refus disait déjà que leurs jumeaux
        # ne sont pas ici. Tout autre refus n'est posé que lorsqu'ils y étaient tous :
        # « pas de refus » en plus, et le dossier à qui le site avait demandé un
        # réimport (« importé en plusieurs fois », « déposé après l'import »)
        # n'était jamais refait, refusé pour toujours avec ses paires mortes.
        siens: List[str]
        if isinstance(vieux.get("par_ici"), list):
            siens = list(vieux["par_ici"])
        elif vieux.get("par_ici", vieux.get("faits")) and "leur jumeau dans ce dossier" not in str(vieux.get("refus") or ""):
            siens = [x["id"] for x in A if x["id"] in paires]
        else:
            siens = []
        if not refus:
            # Les médias laissés sans jumeau au passage d'avant (déposés à la
            # même seconde) sont connus des deux côtés : mis à part, sinon ils
            # passaient pour « ajoutés au milieu » et plus rien de neuf n'était apparié.
            # (Celui qui a un jumeau depuis ne l'a eu que d'un AUTRE dossier, un média
            # rangé dans deux dossiers du vault : il reste à part ici, avec sa fiche
            # d'ici. Sorti de cette liste seule, plus rien n'était mis à part, et le
            # dossier était refusé pour « une fiche déplacée » que personne n'a déplacée.)
            flous = list(vieux.get("flous") or [])
            flous_oc = list(vieux.get("flous_oc") or [])
            a_part = len(flous_oc) == len(flous)        # un relevé d'avant ce champ : rien à mettre à part
            ea, eb = (set(flous), set(flous_oc)) if a_part else (set(), set())
            pris = set(paires.values())
            ra = [x for x in A if x["id"] not in paires and x["id"] not in ea]
            rb = [y for y in B if y["id"] not in pris and y["id"] not in eb]
            la_bas = {y["id"] for y in B}
            lies = [x["id"] for x in A if x["id"] in paires and x["id"] not in ea]
            partis = sum(1 for i in lies if paires[i] not in la_bas) + sum(1 for i in flous_oc if i not in la_bas)
            y_sont = not partis
            tout_parti = bool(partis and B and partis == len(lies) + len(flous_oc))
            # Le dossier d'en face est-il bien celui d'avant ? Le même numéro, ou
            # celui d'avant n'existe plus là-bas (effacé, puis réimporté sous un
            # autre numéro). Un dossier du vault RENOMMÉ se retrouve face à un
            # autre dossier d'OnlyChat, où aucun de ses jumeaux ne vit : pris pour
            # un réimport, ses paires justes étaient jetées et refaites au rang
            # avec les fiches d'un autre — des paires fausses, sans un mot.
            meme = not chez or chez == f["id"] or chez not in vivants
            if tout_parti and not (la_bas & pris) and (not lies or (siens and meme)):
                # Plus AUCUN jumeau connu dans ce dossier : il a été effacé puis
                # réimporté en entier là-bas (ce que demandent les refus « importé
                # en plusieurs fois » et « déposé après l'import »). Ses paires ne
                # mènent plus à rien : on repart de zéro, avec tous les contrôles
                # d'un premier appariement. Avant : refusé pour toujours (« remets
                # la fiche dans ce dossier », alors qu'elle n'existe plus).
                # (Seulement les paires faites ICI : un média rangé dans deux
                # dossiers du vault garde le jumeau trouvé par l'autre.
                # Et seulement si aucune fiche d'ici n'est déjà la jumelle d'un
                # média d'ailleurs : ce ne serait pas un dossier tout neuf.
                # Sans aucune paire à lui — toutes ses photos déposées à la même
                # seconde — il n'a rien à perdre : il repart de zéro aussi.)
                refait = ({i: paires.pop(i) for i in lies if i in siens}, flous, flous_oc)
                flous, flous_oc, a_part, partis = [], [], True, 0
                ra, rb = list(A), list(B)
            if partis:
                # Un média effacé puis réimporté sur OnlyChat revient sous un
                # autre numéro, en tête de liste : pris pour un nouveau, il était
                # relié au premier média du vault qui attendait — une paire fausse.
                # Dès qu'un jumeau connu manque, l'ordre du dossier ne prouve plus rien.
                refus = (f"{partis} média(s) déjà reliés n'ont pas (ou plus) leur jumeau dans ce dossier sur OnlyChat : l'ordre n'y est pas sûr. "
                         "Si une fiche a été déplacée là-bas, remets-la dans ce dossier")
                if tout_parti and lies and siens:
                    # (aucun n'y est plus, et ce n'est pas un réimport : un autre
                    # dossier en face, ou des fiches d'ailleurs dedans)
                    refus = (f"{partis} média(s) déjà reliés n'ont pas (ou plus) leur jumeau dans ce dossier sur OnlyChat, et ce n'est plus le dossier d'avant "
                             "(renommé dans le vault ? des fiches d'un autre dossier mises dedans ?) : leurs paires restent. "
                             "Redonne son nom au dossier du vault, ou remets les fiches à leur place")
            elif (len(ra) < len(A) or len(rb) < len(B)) and (ra != A[len(A) - len(ra):] or rb != B[:len(rb)]):
                # déjà apparié en partie : seuls des médias arrivés après, des
                # deux côtés, peuvent encore l'être
                refus = "des médias ont été ajoutés ou retirés au milieu de ce dossier depuis son appariement"
            elif ra or rb:
                ia, ib = [x["quand"] for x in ra], [y["quand"] for y in rb]
                if None in ia:
                    refus = "MyPuls ne donne pas la date de dépôt de ces médias"
                elif None in ib:
                    refus = "OnlyChat ne donne pas la date de création de ces médias"
                elif any(x > y for x, y in zip(ia, ia[1:])):
                    refus = "dans le vault, les dates de dépôt ne suivent pas les numéros"
                elif any(x <= y for x, y in zip(ib, ib[1:])):
                    refus = "OnlyChat ne liste plus ces médias du plus récent au plus ancien"
                elif ib and ib[0] - ib[-1] > LOT_S:
                    refus = "importé en plusieurs fois sur OnlyChat : l'ordre n'est pas sûr"
                elif ia and ib and max(ia) >= min(ib):
                    # Une photo retirée du vault et une autre déposée après
                    # l'import : même nombre des deux côtés, et entre photos rien
                    # d'autre ne se contrôle — quatre paires fausses sur six à
                    # l'essai. Un média déposé après la création des fiches
                    # d'OnlyChat ne peut pas être l'une d'elles.
                    refus = ("un média du vault a été déposé après l'import de ce dossier sur OnlyChat : les deux ne se répondent plus. "
                             "Il faut le réimporter en entier là-bas (toutes ses fiches refaites d'un seul coup)")
                else:
                    neuves, f2, refus = _rangs(ra, rb)
                    if not refus:
                        if not a_part:
                            flous, flous_oc = [], []
                        # (dossier refait : un média que l'autre dossier a relié garde ce
                        # jumeau-là, il est mis à part ici avec sa fiche d'ici)
                        ailleurs = [i for i in neuves if i in paires]
                        neuves = {i: v for i, v in neuves.items() if i not in paires}
                        faits = set(neuves.values())
                        flous, flous_oc = flous + f2 + ailleurs, flous_oc + [y["id"] for y in rb if y["id"] not in faits]
        if not noter:
            return {} if refus else neuves
        if refus and refait:
            # pas réapparié : les anciennes paires restent, et le refus dit les deux
            paires.update(refait[0])
            flous, flous_oc = refait[1], refait[2]
            refus = (f"{len(refait[0]) + len(refait[2])} média(s) déjà reliés n'ont plus leur jumeau dans ce dossier sur OnlyChat "
                     f"(réimporté là-bas ?), et il ne se réapparie pas : {refus}")
        paires.update(neuves)
        # combien de fois de suite ce dossier, au même nombre de médias, a été refusé : _apparier espace ses essais
        essais = 0 if not refus else int(vieux.get("essais") or 0) + 1 if vieux.get("refus") and vieux.get("vu") == [c["n"], f["n"]] else 1
        d["apparies"][c["id"]] = {"oc": f["id"], "nom": c["nom"], "vu": [c["n"], f["n"]], "n": len(A), "n_oc": len(B),
                                  "faits": sum(1 for x in A if x["id"] in paires), "flous": flous[:500], "flous_oc": flous_oc[:500],
                                  "refus": refus, "essais": essais, "le": time.time(), "par_ici": list(dict.fromkeys([*siens, *neuves]))[:3000],
                                  "chez": f["id"] if y_sont or refait or not chez else chez,
                                  # refusé : ses numéros, pour savoir qu'un script attend ce dossier-là même s'il porte un autre nom
                                  **({"ids": [x["id"] for x in A][:3000]} if refus else {}),
                                  # les mêmes photos à part qu'au passage d'avant : ce que leurs images ont dit
                                  # vaut encore. Perdu à chaque relecture du dossier, tout était retéléchargé
                                  # à chaque essai (huit vignettes toutes les dix minutes, page laissée ouverte).
                                  **{k: vieux[k] for k in ("compares", "rates") if vieux.get(k) and [vieux.get("flous"), vieux.get("flous_oc")] == [flous[:500], flous_oc[:500]]}}
        _ecrire(m["cle"], d)
        sans = sum(1 for i in flous if i not in paires)
    if refait and not refus:
        print(f"[scripts] {m['cle']} dossier « {c['nom']} » : réimporté en entier sur OnlyChat, {len(neuves)} paire(s) refaites "
              f"(les {len(refait[0])} d'avant menaient à des fiches qui n'y sont plus)", flush=True)
    if refus or sans:
        print(f"[scripts] {m['cle']} dossier « {c['nom']} » : {refus or f'{sans} média(s) à la place incertaine, laissés sans jumeau'}", flush=True)
    return neuves


#: Les vignettes d'une même photo, une de chaque côté, diffèrent de 0,05 au plus ;
#: celles de deux photos d'un même dossier, de 0,22 au moins (463 paires d'Emma
#: comparées le 31/12/2026, aucune fausse).
MEME_IMAGE = 0.10


def _empreinte(m: Dict[str, Any], src: str, i: str) -> List[float]:
    """La vignette d'un média réduite à 24 points sur 24, en gris : de quoi en
    comparer deux par le calcul. Ni gardée, ni montrée."""
    import io
    from PIL import Image, ImageOps
    with _PLACES:
        try:
            b = _telecharger(_connaitre(m, src, i).get("vignette") or "")
        except Exception:                                          # noqa: BLE001 — l'adresse signée a expiré
            b = _telecharger(_connaitre(m, src, i, frais=True).get("vignette") or "")
    with Image.open(io.BytesIO(b)) as im:
        # MyPuls en rend un carré pris au milieu, OnlyChat la photo entière : le même carré des deux côtés
        p = ImageOps.fit(ImageOps.exif_transpose(im).convert("L"), (24, 24), Image.BILINEAR).tobytes()
    moyen = sum(p) / len(p)
    large = (sum((x - moyen) ** 2 for x in p) / len(p)) ** .5 or 1
    return [(x - moyen) / large for x in p]


def _departager(m: Dict[str, Any], dossier: str) -> None:
    """Des photos déposées à la même seconde n'ont pas d'ordre sûr (`flous`) :
    leur image, si. Chacune est reliée si une seule lui ressemble en face, et si
    celle-là ne ressemble qu'à elle ; sinon, ou en panne, elle reste à part.
    (31/12/2026 : 7 photos du DÉCEMBRE d'Emma, 5 étapes que MyPuls refusait.)

    Une vignette en panne ne bloque que sa photo — avant, une seule laissait tout
    le lot sans numéro. Sûr tant que l'autre côté est lu en entier : la vraie
    jumelle d'une photo y est, et ne lui ressembler qu'à elle suffit. S'il en
    manque des deux côtés pour un même genre, la vraie peut être celle qui
    manque : rien n'est relié dans ce genre. Les essais ratés s'espacent
    (`rates`) comme un dossier refusé : 2 min, 4, 8… jusqu'à une heure."""
    v = lire(m["cle"])["apparies"].get(dossier) or {}
    a, b = list(v.get("flous") or []), list(v.get("flous_oc") or [])
    if not a or len(a) != len(b) or v.get("refus") or v.get("compares") == [a, b]:
        return
    rates = v.get("rates") or {}
    if rates and time.time() - float(rates.get("le") or 0) < _attente_refus({"essais": rates.get("n")}):
        return
    from concurrent.futures import ThreadPoolExecutor
    pannes: List[str] = []
    vues: Dict[Tuple[str, str], List[float]] = {}

    def voir(x: Tuple[str, str]) -> None:
        try:
            vues[x] = _empreinte(m, *x)
        except Exception as e:                                     # noqa: BLE001 — cette photo-là reste à part
            pannes.append(_sans_adresse(e))
    toutes = [x for i, j in zip(a, b) for x in (("mym", i), ("oc", j))]
    n = int(rates.get("n") or 0) * 4 % len(toutes)
    toutes = toutes[n:] + toutes[:n]    # (pas toujours les mêmes d'abord : quatre vignettes mortes cachaient les autres)
    with ThreadPoolExecutor(4) as ex:
        # Quatre d'abord : si aucune n'arrive, le serveur d'images est muet, et
        # chacune des autres attendrait jusqu'à 40 s pour rien.
        list(ex.map(voir, toutes[:4]))
        if vues:
            list(ex.map(voir, toutes[4:]))
    va, vb = {i: vues.get(("mym", i)) for i in a}, {j: vues.get(("oc", j)) for j in b}
    with _VERROU:
        d = lire(m["cle"])
        v = d["apparies"].get(dossier) or {}
        if [v.get("flous"), v.get("flous_oc")] != [a, b]:
            return                      # relu pendant ce temps
        genre = {f"{src}:{i}": _genre((d["medias"].get(f"{src}:{i}") or {}).get("type")) for src, l in (("mym", a), ("oc", b)) for i in l}
        # (un média jamais vu n'a pas de type connu : en panne, il compte pour tous les genres)
        manquent = [{genre[f"{src}:{i}"] if f"{src}:{i}" in d["medias"] else "" for i, x in l.items() if x is None} for src, l in (("mym", va), ("oc", vb))]

        def sur(g: str) -> bool:
            return not all(g in s or "" in s for s in manquent)
        pareils = [(x, y) for x in a for y in b if va[x] is not None and vb[y] is not None and genre["mym:" + x] == genre["oc:" + y] and sur(genre["mym:" + x])
                   and sum(abs(s - t) for s, t in zip(va[x], vb[y])) / len(va[x]) < MEME_IMAGE]
        na, nb = (collections.Counter(z[k] for z in pareils) for k in (0, 1))
        pris = set(d["paires"].values())
        neuves = {x: y for x, y in pareils if na[x] == nb[y] == 1 and x not in d["paires"] and y not in pris}
        d["paires"].update(neuves)
        v["flous"], v["flous_oc"] = [x for x in a if x not in neuves], [y for y in b if y not in neuves.values()]
        v["faits"] = int(v.get("faits") or 0) + len(neuves)
        if isinstance(v.get("par_ici"), list):      # (absent d'un vieux relevé : déduit de ses paires)
            v["par_ici"] += neuves
        if pannes:
            v["rates"] = {"n": int(rates.get("n") or 0) + 1, "le": time.time()}
        else:
            v.pop("rates", None)
            v["compares"] = [v["flous"], v["flous_oc"]]     # ce qui reste se ressemble trop : pas retéléchargé à chaque envoi
        _ecrire(m["cle"], d)
    print(f"[scripts] {m['cle']} dossier « {v.get('nom')} » : {len(neuves)} photo(s) de la même seconde reliée(s) par leur image, {len(v['flous'])} restent à part"
          + (f", {len(pannes)} vignette(s) en panne ({pannes[0]})" if pannes else ""), flush=True)


def _attente_refus(vu: Dict[str, Any]) -> float:
    """Avant de réessayer un dossier refusé : 2 min, puis 4, 8… jusqu'à une
    heure. Un refus qui ne passera pas (importé en plusieurs fois) faisait
    sinon relire le dossier entier chez MyPuls et OnlyChat toutes les 2 min."""
    return min(REFUS_S * 2 ** min(max(int(vu.get("essais") or 1), 1) - 1, 5), REFUS_MAX_S)


def _apparier(m: Dict[str, Any], voulus: Any, noms: Any = (), dossiers: Any = ()) -> List[str]:
    """Cherche sur OnlyChat les jumeaux de médias du vault (`voulus`, des
    numéros MyPuls) et les note dans la fiche. Le dossier du script d'abord
    (`dossiers` : son numéro dans le vault ; `noms` : le nom du script), puis
    les autres dossiers qui portent le même nom des deux côtés, un par un,
    tant qu'il en manque. Un dossier déjà regardé n'est relu que si son nombre
    de médias a changé. Lit MyPuls et OnlyChat, n'écrit que sur le site. Rend
    ce qui explique ceux qui restent sans jumeau."""
    def restent() -> List[str]:
        p = lire(m["cle"])["paires"]
        return [i for i in dict.fromkeys(voulus) if i not in p]
    if not restent():
        return []
    if not m.get("oc"):
        return []
    if m["plateforme"] != "mym":
        return ["sur OnlyFans, le site ne sait pas encore relier un média du vault MyPuls à celui d'OnlyChat"]
    cs, la = vault(m), collections.defaultdict(list)
    # (les listes d'OnlyChat se relisent ici : reprises de l'ouverture du choix,
    # gardées dix minutes, elles dataient parfois d'avant la fin de l'import, et
    # l'envoi d'une minute après était refusé pour rien)
    for f in dossiers_medias(m, force=_vieille(f"ocd-{m['cle']}")):
        la[_norme(f["nom"])].append(f)
    ici = collections.Counter(_norme(c["nom"]) for c in cs)
    cibles = {_norme(n) for n in noms if _norme(n)}

    def rang(c: Dict[str, Any]) -> int:
        return 0 if c["id"] in dossiers else 1 if _norme(c["nom"]) in cibles else 2
    pourquoi: List[str] = []
    for c in sorted(cs, key=rang):
        manque = restent()
        if not manque:
            break
        k, proche = _norme(c["nom"]), rang(c) < 2
        eux = la.get(k) or []
        if not k or ici[k] != 1 or len(eux) > 1:
            if proche:
                pourquoi.append(f"« {c['nom']} » : plusieurs dossiers portent ce nom, le site ne choisit pas")
            continue
        if not eux:
            if proche:
                pourquoi.append(f"« {c['nom']} » : pas encore importé sur OnlyChat")
            continue
        vu = lire(m["cle"])["apparies"].get(c["id"])
        connu = bool(vu and vu.get("oc") == eux[0]["id"] and vu.get("vu") == [c["n"], eux[0]["n"]])
        if connu and vu.get("refus") and "ids" not in vu:
            # Un refus noté sans les numéros du dossier (avant le 31/12/2026, ou
            # « ne vient pas du vault MYM ») : relu une fois. Sans eux, le script
            # rangé sous un autre nom ne savait jamais que c'est ce dossier qu'il
            # attend, et sa raison n'était dite nulle part.
            connu = False
        # Le dossier qui tient un média encore voulu est celui du script, quel
        # que soit son nom (« BAIN ONLYCHAT » rangé dans « 1. BAIN ROSE ») :
        # sans ça son refus n'était ni réessayé ni dit, et la copie restait en
        # « deux versions » sans raison à l'écran.
        proche = proche or bool(vu and set(manque) & set(vu.get("ids") or []))
        if connu and proche and vu.get("refus") and time.time() - float(vu.get("le") or 0) > _attente_refus(vu):
            # Un refus peut être passager (juste après l'import, une vidéo
            # encore sans durée, une liste incomplète) : gardé pour toujours, le
            # script restait « médias manquants » sans fin. Le dossier du script
            # est réessayé ; les autres attendent que leur nombre bouge.
            connu = False
        if not connu:
            _apparier_dossier(m, c, eux[0], frais=True)
            vu = lire(m["cle"])["apparies"].get(c["id"]) or {}
            proche = proche or bool(set(manque) & set(vu.get("ids") or []))
        if set(manque) & set(vu.get("flous") or []):
            _departager(m, c["id"])
            manque = restent()
            vu = lire(m["cle"])["apparies"].get(c["id"]) or {}
        n = sum(1 for i in manque if i in (vu.get("flous") or []))
        if vu.get("refus") and proche:
            pourquoi.append(f"« {c['nom']} » : {vu['refus']}")
        elif n:
            pourquoi.append(f"« {c['nom']} » : {n} média(s) déposés à la même seconde que d'autres, leur place n'est pas sûre")
    return pourquoi


def _chez_oc(v: Dict[str, Any]) -> str:
    """Le dossier d'OnlyChat où un dossier du vault MYM a vraiment des photos
    reliées (`v`, son relevé), vide sinon. Un passage refusé note aussi celui
    qu'il a regardé : le choix des photos s'ouvrait sur celui d'un autre script
    (relecture du 31/12/2026)."""
    return str(v.get("chez") or v.get("oc") or "") if v.get("par_ici") or (v.get("faits") and not v.get("refus")) else ""


#: Ouvrir un dossier n'attend pas MyPuls plus longtemps que ça (il limite son
#: débit, et _mp_patient peut patienter 24 s).
JUMELER_S = 4.0
_EN_LIEN: set = set()       # les dossiers qu'un fil regarde en ce moment : rouvrir n'en lance pas un deuxième
#: (model, dossier d'OnlyChat) -> (quand, ses photos, {média du vault MYM : le même là-bas}),
#: trouvé en ouvrant ce dossier. Gardé en mémoire, jamais dans la fiche : écrit là, il
#: comptait comme fait par un envoi, et le dossier refait sur OnlyChat avant ce premier
#: envoi, le script partait avec les anciennes photos (relecture du 31/12/2026).
_JUMELLES: Dict[Tuple[str, str], Tuple[float, List[str], Dict[str, str]]] = {}


def _paires_vues(cle: str, d: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Média du vault MYM, le même sur OnlyChat : les paires de la fiche, puis
    celles vues en ouvrant un dossier (plus fraîches, donc en dernier). Pour
    montrer et décrire ; l'envoi ne se sert que de celles de la fiche."""
    return [*d["paires"].items(), *(x for (k, _), (_, _, p) in list(_JUMELLES.items()) if k == cle for x in p.items())]


def _jumelles_du_dossier(m: Dict[str, Any], f: Dict[str, Any], ids: List[str]) -> None:
    """En ouvrant un dossier d'OnlyChat (`f`, ses photos `ids`), retrouve les
    mêmes dans le dossier du même nom du vault MYM : « Écrire avec l'IA » a
    besoin du numéro MYM d'une photo choisie là-bas, et la même photo reprise
    dans l'autre vault passait pour une autre. Une panne n'empêche pas de choisir."""
    k, moi, d = _norme(f["nom"]), (m["cle"], f["id"]), lire(m["cle"])
    vu = _JUMELLES.get(moi)
    if not (m["plateforme"] == "mym" and f["mym"] and k and ids and len(ids) == f["n"] and set(ids) - set(d["paires"].values())):
        return
    if vu and vu[1] == ids and (vu[2] or time.time() - vu[0] < VAULT_S):
        return
    with _VERROU:
        if moi in _EN_LIEN:
            return
        _EN_LIEN.add(moi)

    def faire() -> None:
        try:
            ici = [c for c in vault(m) if _norme(c["nom"]) == k]
            if len(ici) != 1 or sum(_norme(x["nom"]) == k for x in dossiers_medias(m)) != 1:
                return                  # deux dossiers de ce nom : lequel ?
            if ici[0]["n"] != f["n"] or any(_chez_oc(v) == f["id"] for i, v in d["apparies"].items() if i != ici[0]["id"]):
                return                  # l'import n'est pas fini, ou il est relié à un autre du vault (renommé depuis)
            p = _apparier_dossier(m, ici[0], f, frais=_vieille(f"ocm-{m['cle']}-{f['id']}"), noter=False)
            _JUMELLES.pop(moi, None)    # (la plus fraîche en dernier)
            _JUMELLES[moi] = (time.time(), [x["id"] for x in medias_onlychat(m, f["id"])], p)
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] {m['cle']} dossier « {f['nom']} » : ses photos pas retrouvées dans le vault MYM à l'ouverture : {_sans_adresse(e)}", flush=True)
        finally:
            _EN_LIEN.discard(moi)
    fil = threading.Thread(target=faire, daemon=True, name=f"jumelles-{m['cle']}")
    fil.start()
    fil.join(JUMELER_S)


def _dossier_mym(m: Dict[str, Any], f: Dict[str, Any], l: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Ce que le vault MYM a aujourd'hui dans le dossier d'OnlyChat `f` (ses
    médias `l`) : combien, et s'il a changé depuis l'import. Une photo remplacée
    sur MYM, ou un nouveau dossier du même nom : autant des deux côtés, le choix
    montrait l'ancienne version sans un mot, et elle partait (relecture du
    31/12/2026). Le dernier média déposé sur MYM après la dernière fiche créée
    là-bas ne peut pas y être. None : son dossier MYM n'est pas connu, ou MyPuls
    n'a rien dit (4 s au plus, la liste d'avant sert sinon)."""
    nom, moi = "vault-" + m["cle"], (m["cle"], "")
    if m["plateforme"] != "mym":
        return None

    def relire() -> None:
        try:
            vault(m)
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] {m['cle']} dossiers du vault MYM pas relus à l'ouverture d'un dossier : {_sans_adresse(e)}", flush=True)
        finally:
            _EN_LIEN.discard(moi)
    if time.time() - (_CACHE.get(nom) or (0,))[0] > VAULT_S and moi not in _EN_LIEN:
        _EN_LIEN.add(moi)
        fil = threading.Thread(target=relire, daemon=True, name=f"vault-{m['cle']}")
        fil.start()
        fil.join(JUMELER_S)
    tous, vus, k = (_CACHE.get(nom) or (0, []))[1], lire(m["cle"])["apparies"], _norme(f["nom"])
    eux = [c for c in tous if _chez_oc(vus.get(c["id"]) or {}) == f["id"]] or [c for c in tous if k and _norme(c["nom"]) == k]
    if len(eux) != 1:
        return None                     # deux dossiers de ce nom : lequel ?
    c, ici = eux[0], [_instant(y.get("cree")) for y in l]
    return {"ici": f["n"], "n": c["n"], "change": bool(c["n"] == f["n"] and c["dernier"] and ici and None not in ici and c["dernier"] >= max(ici))}


def _connaitre(m: Dict[str, Any], src: str, i: str, frais: bool = False) -> Dict[str, Any]:
    """Un média précis, relu chez son propriétaire quand on ne l'a pas (ou
    que l'adresse signée de sa vignette a expiré)."""
    x = lire(m["cle"])["medias"].get(f"{src}:{i}")
    if x and x.get("vignette") and not frais:
        return x
    if src == "mym":
        g = _mp("get_media", {"creator_id": _mypuls_id(m), "media_id": i}).get("media") or {}
        l = [{"id": i, "type": str(g.get("type") or "photo"), "duree": str(g.get("duration") or ""), "vignette": g.get("thumb_url") or "",
              "description": (g.get("meta") or {}).get("description") or ""}]
    else:
        _sur_onlychat(m)
        l = [oc.media(y) for y in oc.liste(oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": [i]}), "medias", "media")]
        l = [y for y in l if y["id"] == i]
    if not l:
        raise Refus("Média introuvable.")
    _retenir(m, src, l)
    return l[0]


def _telecharger(url: str) -> bytes:
    import requests
    if not url.startswith("https://"):
        raise Refus("adresse refusée")
    r = requests.get(url, timeout=20, stream=True)
    r.raise_for_status()
    if not r.headers.get("Content-Type", "").startswith("image/"):
        raise Refus("pas une image")
    b = r.raw.read(12_000_001, decode_content=True)
    if len(b) > 12_000_000:
        raise Refus("image trop lourde")
    return b


def _entier(m: Dict[str, Any], i: str) -> str:
    """L'adresse signée (48 h) du média entier du vault, vide sinon."""
    u = str((_mp("get_media", {"creator_id": _mypuls_id(m), "media_id": i}).get("media") or {}).get("url") or "")
    return u if u.startswith("https://") else ""


def en_grand(m: Dict[str, Any], src: str, i: str) -> Dict[str, str]:
    """Le média entier, pour le voir en grand : `url` son image, `video` ce que
    le navigateur lit, `page` où la lire quand le site n'a que son image.

    MyPuls ne donne d'une vidéo que son image (constaté le 31/12/2026 sur quatre
    comptes, MYM et OnlyFans) : mise dans un lecteur, elle ne se lisait jamais.
    La vidéo vient d'OnlyChat, où elle a sa fiche : la sienne, ou celle de sa
    jumelle du vault. Pas de jumelle connue (dossier pas importé, ou pas encore
    relié), ou OnlyChat qui ne la donne pas (`souci`) : il reste la page de
    MyPuls, comme dans Post Planning."""
    if src not in ("oc", "mym") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i):
        raise Refus("média inconnu")

    def chez_oc(n: str) -> Dict[str, str]:
        _sur_onlychat(m)
        f = next((y for y in oc.liste(oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": [n]}), "medias", "media")
                  if str(y.get("id") or "") == n), None)
        return {"genre": oc.media(f)["type"], **oc.entier(f), "page": ""} if f else {"genre": "", "url": "", "video": "", "page": ""}

    if src == "oc":
        r = chez_oc(i)
        if not (r["url"] or r["video"]):
            raise Refus("Ce média n'est plus sur OnlyChat.")
        return r
    d, souci, g = lire(m["cle"]), "", {}
    la, genre = dict(_paires_vues(m["cle"], d)).get(i) or "", str((d["medias"].get(f"mym:{i}") or {}).get("type") or "")

    def ici() -> Dict[str, str]:
        x = _mp("get_media", {"creator_id": _mypuls_id(m), "media_id": i}).get("media") or {}
        t, u = str(x.get("type") or genre or "photo").lower(), str(x.get("url") or "")
        return {"genre": "video" if "vid" in t else "audio" if "aud" in t or "voice" in t else "photo", "url": u if u.startswith("https://") else ""}
    if not (la and genre in ("video", "audio")):
        g = ici()
        if g["genre"] == "photo":
            return {**g, "video": "", "page": ""}
    if la:
        try:
            r = chez_oc(la)
            if r["video"]:
                return r
        except (Refus, oc.Erreur) as e:
            souci = str(e)              # la même vidéo se lit encore sur MyPuls : l'erreur ne ferme pas ce chemin
    g = g or ici()
    if g["genre"] == "audio":           # d'un son, l'adresse de MyPuls est le son, pas une image
        return {"genre": "audio", "url": "", "video": g["url"], "page": ""}
    import post_planning
    code = next((str(x["page"]) for x in post_planning.MODELES.values() if x["id"] == _mypuls_id(m)), "")
    return {**g, "video": "", "page": f"https://mypuls.app/c/{code}/stream/{i}.m3u8" if code and g["genre"] == "video" and i.isdigit() else "", "souci": souci}


def vignette(cle: str, src: str, i: str) -> Path:
    if src not in ("oc", "mym") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i):
        raise Refus("média inconnu")
    m = model(cle)
    f = VUES / f"{m['cle']}-{src}-{i}.jpg"
    if f.exists():
        return f
    import io
    from PIL import Image, ImageOps
    with _PLACES:
        if f.exists():
            return f
        x, b = _connaitre(m, src, i), b""
        if src == "mym" and x.get("type") == "photo":
            # la miniature de MyPuls fait 150 px (28/12/2026) : on n'y voit rien
            try:
                b = _telecharger(_entier(m, i))
            except Exception as e:                                 # noqa: BLE001
                print(f"[scripts] grande photo {i} : {_sans_adresse(e, texte=False)}", flush=True)
                f = f.with_name(f.stem + "-p.jpg")   # la petite, sans prendre la place de la grande
                if f.exists():
                    return f
        if not b:
            try:
                b = _telecharger(x.get("vignette") or "")
            except Exception:                                      # noqa: BLE001
                b = _telecharger(_connaitre(m, src, i, frais=True).get("vignette") or "")
        with Image.open(io.BytesIO(b)) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((640, 640))
            s = io.BytesIO()
            im.save(s, "JPEG", quality=82)
        VUES.mkdir(parents=True, exist_ok=True)
        if not safe_json.write_text(f, s.getvalue(), backup=False):
            raise Refus("vignette non enregistrée")
    return f


def raconter(cle: str, sid: str, finir: bool = False) -> Dict[str, Any]:
    """La description d'un script, écrite d'après ce que montrent ses médias.
    MyPuls décrit d'abord ceux qui ne le sont pas, 10 par appel (environ 20 s) :
    {"reste": n} veut dire « rappelle-moi ». Puis l'IA d'OnlyChat en fait un
    texte ; sans elle, le résumé étape par étape. Rien n'est enregistré ici."""
    m = model(cle)
    d = lire(cle)
    s = d["scripts"].get(sid)
    if not s:
        raise Refus("Ce script n'existe plus : recharge la page.")

    inverse = {v: k for k, v in _paires_vues(cle, d)}

    def chez_mym(x: Dict[str, str]) -> str:
        """Le même média dans le vault : un script venu d'OnlyChat a ses numéros à lui."""
        return x["id"] if x["src"] == "mym" else inverse.get(x["id"], "")

    def dit(x: Dict[str, str]) -> str:
        for k in (f"{x['src']}:{x['id']}", f"mym:{chez_mym(x)}"):
            t = str(d["descriptions"].get(k) or (d["medias"].get(k) or {}).get("description") or "").strip()
            if t:
                return t
        return ""
    tous = [x for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]
    vides = list(dict.fromkeys(chez_mym(x) for x in tous if chez_mym(x) and not dit(x)))
    raison = ""
    if vides and not finir:
        try:
            _mp("generate_media_descriptions", {"creator_id": _mypuls_id(m), "media_ids": vides[:10], "limit": 10})
            for i in vides[:10]:
                _connaitre(m, "mym", i, frais=True)
        except Refus as e:                      # quota du jour, droit manquant : on écrit avec ce qu'on a
            raison = str(e)
        d = lire(cle)
        n = sum(1 for i in vides if not dit({"src": "mym", "id": i}))
        if n and n < len(vides) and not raison:
            return {"reste": n, "faits": len(vides) - n}
    etapes = []
    for e in s["etapes"]:
        vu = list(dict.fromkeys(t for t in map(dit, e["medias"]) if t))
        etapes.append((e, vu))
    if not any(vu or e["message"].strip() for e, vu in etapes):
        raise Refus(raison or "Ce script n'a encore ni message ni média décrit : il n'y a rien à raconter.")
    sans, texte = len({(x["src"], x["id"]) for x in tous if not dit(x)}), ""
    if m["oc"] and oc.cles():
        try:
            t = oc.appeler("generate_script_description", {
                "creatorId": m["oc"], "platform": m["plateforme"], "mode": "improve" if s["description"].strip() else "create", "title": s["nom"],
                **({"existingDescription": s["description"][:4000]} if s["description"].strip() else {}),
                "steps": [{"kind": "ppv" if e["prix"] else "free",
                           "caption": (e["message"].strip() + (" [" + " / ".join(vu) + "]" if vu else "")).strip()[:1200]} for e, vu in etapes][:60]})
            texte = str(t.get("description") or (t.get("data") or {}).get("description") or t.get("texte") or "") if isinstance(t, dict) else ""
        except Refus as e:
            raison = raison or str(e)
    par = "onlychat" if texte else "mypuls"
    if not texte:
        texte = "\n".join(f"Étape {n} : " + (" / ".join(vu) or e["message"].strip())[:600] for n, (e, vu) in enumerate(etapes, 1) if vu or e["message"].strip())
    return {"description": texte, "par": par, "sans": sans, "raison": raison}


def decrire(cle: str, src: str, i: str, texte: str) -> Dict[str, Any]:
    """La description d'un média : gardée ici, et posée sur OnlyChat quand le
    média y est (c'est ce que lit son IA) ; depuis l'onglet Vault, seulement
    s'il n'y en a pas encore là-bas. MyPuls n'est pas touché."""
    if src not in ("oc", "mym") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i):
        raise Refus("Média inconnu.")
    m, texte = model(cle), _texte(texte, 5000).strip()
    with _VERROU:
        d = lire(cle)
        chez = i if src == "oc" else d["paires"].get(i, "")
        vu = str(d["descriptions"].get(f"{src}:{i}", (d["medias"].get(f"{src}:{i}") or {}).get("description")) or "").strip()
        d["descriptions"][f"{src}:{i}"] = texte
        if src == "oc":
            for n in [k for k, v in _paires_vues(cle, d) if v == i]:
                # un texte tapé dans l'onglet Vault, gardé ici seulement, reste
                if str(d["descriptions"].get(f"mym:{n}") or "").strip() in ("", vu, texte):
                    d["descriptions"][f"mym:{n}"] = texte
        _ecrire(cle, d)
    if not (chez and oc.cles() and m["oc"]):
        return {"onlychat": False}
    if src == "mym":
        # Depuis l'onglet Vault, on remplit un texte vide chez OnlyChat, on n'en
        # remplace jamais un : cet onglet ne le montre pas, et un texte effacé
        # là-bas ne se retrouve pas (relectures du 31/12/2026). Ni celui qui y
        # est à cet instant (la dernière lecture du site peut dater), ni celui
        # tapé ici pour OnlyChat pendant une panne, jamais parti. Il se change
        # dans l'onglet OnlyChat. Sans réponse, rien ne part, le texte reste ici.
        la_bas = str(_connaitre(m, "oc", chez, frais=True).get("description") or "").strip()
        with _VERROU:
            d = lire(cle)
            autre = {la_bas, str(d["descriptions"].get(f"oc:{chez}") or "").strip()} - {"", texte}
            if not autre:
                d["descriptions"][f"oc:{chez}"] = texte
                _ecrire(cle, d)
        if autre:
            for k in [k for k in _CACHE if k.startswith(f"ocm-{cle}-")]:
                _CACHE.pop(k, None)     # l'onglet OnlyChat montrera le texte qui vient d'être lu
            return {"onlychat": False, "autre": True}
    oc.appeler("update_media", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaId": chez, "description": texte or None})
    with _VERROU:
        d = lire(cle)
        x = d["medias"].get(f"oc:{chez}")
        if x is not None:               # (jamais vu : une fiche sans type ferait d'une vidéo une photo)
            x.pop("description", None)
            if texte:
                x["description"] = texte
            _DESC_LUES.setdefault(cle, {})[chez] = time.time()
            _ecrire(cle, d)
    # les comptes de la colonne « Descriptions » : la liste les a déjà à l'écran
    return {"onlychat": True, "decrits": {k: decrits(d, s) for k, s in d["scripts"].items() if any(_jumeau_oc(d, y) == chez for y in _medias_poses(s))}}


def importer_dossier(cle: str, dossier: str) -> Dict[str, Any]:
    """Demande à OnlyChat de prendre un dossier du vault MYM (ses médias
    seulement, jamais les fichiers). Le dossier se reconnaît à son numéro,
    sinon à son nom."""
    m = _relier(cle)
    if m["plateforme"] != "mym":
        raise Refus("Sur OnlyFans, le dossier se prend depuis OnlyChat.")
    qui = {"creatorId": m["oc"], "platform": "mym"}
    nom = next((c["nom"] for c in vault(m) if c["id"] == dossier), "")
    la = oc.liste(oc.appeler("list_vault_lists", qui), "lists", "collections")
    x = next((c for c in la if str(c.get("id") or c.get("collectionId")) == dossier), None) or \
        next((c for c in la if nom and _norme(c.get("name")) == _norme(nom)), None)
    if not x:
        raise Refus("OnlyChat ne voit pas ce dossier dans le Cloud MYM.")
    oc.appeler("sync_media", {**qui, "collectionIds": [str(x.get("id") or x.get("collectionId"))]})
    _oublier(cle)
    return {}


def _oublier(cle: str) -> None:
    """Les dossiers d'OnlyChat et leurs médias, gardés dix minutes : à relire."""
    for k in list(_CACHE):
        if k == f"ocd-{cle}" or k.startswith(f"ocm-{cle}-"):
            _CACHE.pop(k, None)


# ------------------------------------------------------------------ l'écran ----

def etat(cle: str, admin: bool, choisi: str = "", ouvre: bool = False) -> Dict[str, Any]:
    """Tout ce qu'il faut pour dessiner la page d'une model. `choisi` : le
    drapeau du haut du site ; sans model demandée (ou une inconnue), la page
    s'ouvre sur la première de ce marché, pas sur Emma sous le drapeau US.
    `ouvre` : l'onglet vient de s'ouvrir, MyPuls est relu en entier (une
    étape retouchée là-bas ne change pas la date de son script)."""
    souci = ""
    try:
        cs = _createurs()
    except oc.Erreur as e:
        cs, souci = [], str(e)
    ms = models(cs)
    m = next((x for x in ms if x["cle"] == cle), None) or next((x for x in ms if x["marche"] == choisi), ms[0])
    if admin and (m["oc"] or m["onlychat"]):
        synchroniser(m["cle"], entier=ouvre)
    if admin:
        try:                            # un envoi fini, page fermée
            remplir(m)
        except (Refus, sd.te.Refus) as e:
            print(f"[scripts] médias du Drive à ranger ({m['cle']}) : {_ADRESSE.sub('<adresse>', str(e))}", flush=True)
    # L'état de la relecture se relève AVANT la fiche. Dans l'autre ordre, une
    # relecture qui finissait entre les deux donnait « fini » avec la liste
    # d'avant : la page cessait de redemander et gardait l'ancienne liste (vu
    # aux essais : une copie de MyPuls affichée sans son lien OnlyChat).
    y = dict(_SYNCHRO.get(m["cle"]) or {})
    if admin and m["oc"] and m["onlychat"] and oc.cles():
        lire_descriptions(m["cle"])
    # (relevé avant la fiche, comme la relecture)
    descs = m["cle"] in _DESC_FILS
    d = lire(m["cle"])
    scripts, inverse, r_mp = [], {v: k for k, v in d["paires"].items()}, smp.reglage(m["cle"])
    for s in d["scripts"].values():
        x = {k: v for k, v in s.items() if k not in ("base", "conflit", "mp", "tente", "brouillon", "part")}
        x["etat"], x["porte"] = etat_de(s), smp.etat(m["cle"], s, inverse, r_mp["creer"], m["onlychat"])
        # sur le marché d'OnlyChat, l'écran ne montre que les titres qui
        # portent ONLYCHAT ; les autres sont comptés et rangés derrière un lien
        x["marque"] = marque(s["nom"])
        x["decrits"] = decrits(d, s) if m["oc"] and m["onlychat"] else None
        if s.get("conflit"):
            x["choix"] = differences(s, s["conflit"])
            if s.get("mp") and not s.get("base"):
                # La copie reliée n'a jamais pu être comparée : ses médias du
                # vault n'ont pas (tous) leur jumeau. Le dossier qui les tient,
                # et pourquoi il n'est pas apparié — sans ça la fenêtre montrait
                # « deux versions » sans rien dire de leur cause.
                sans = {z["id"] for e in s["etapes"] for z in e["medias"] if z["src"] == "mym" and z["id"] not in d["paires"]}
                notes = [f"« {v.get('nom')} » : {v['refus']}" for v in d["apparies"].values()
                         if v.get("refus") and sans & set(v.get("ids") or [])]
                # … et ce que l'appariement sait sans le noter comme un refus dans
                # la fiche : dossier pas encore importé là-bas, plusieurs dossiers
                # du même nom, photos déposées à la même seconde, MyPuls muet
                x["pourquoi"] = list(dict.fromkeys(notes + (_POURQUOI.get((m["cle"], s["cle"])) or []))) if sans else []
        mp = s.get("mp")
        if mp:
            # la copie de MyPuls : son interrupteur se lit ici, il ne se règle que là-bas
            x["mp"] = {"id": mp["id"], "titre": mp.get("titre") or "", "actif": bool(mp.get("actif")), "etat": etat_mp(s, inverse),
                       # MyPuls la redonnerait à la lecture suivante : la corbeille le dit avant de demander
                       # (pas hors du marché d'OnlyChat : MyPuls n'y est plus relu)
                       "suivi": bool(m["onlychat"] and marque(mp.get("titre")) and not mp.get("absent"))}
            if mp.get("conflit"):
                x["choix_mp"] = _ecarts_mp(s, mp["conflit"], inverse)
        scripts.append(x)
    scripts.sort(key=lambda x: (x["ordre"] is None, x["ordre"] or 0, x["cree"],
                                # importés ensemble : « Script 2 » avant « Script 10 »
                                [(0, int(y), "") if y.isdigit() else (1, 0, y.lower()) for y in re.findall(r"\d+|\D+", x["nom"])]))
    vus = {f"{z['src']}:{z['id']}" for s in scripts for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for z in l}
    comptes = {}
    for x in ms:
        z = safe_json.load_cached(_fichier(x["cle"]), {})
        l = list((z.get("scripts") or {}).values()) if isinstance(z, dict) else []
        # le chiffre de la barre des models : ce que l'écran montre
        comptes[x["cle"]] = sum(1 for s in l if marque(s.get("nom"))) if x["onlychat"] else len(l)
    if not m["onlychat"]:
        # « Pas encore sur OnlyChat » laisserait croire qu'il reste à l'envoyer
        for x in scripts:
            x["etat"] = "prive" if x["etat"] == "site" else x["etat"]
    return {"model": m["cle"], "models": [{"cle": x["cle"], "nom": x["nom"], "plateforme": x["plateforme"], "relie": bool(x["oc"]), "marche": x["marche"],
                                           "onlychat": x["onlychat"], "drive": bool(x.get("drive")),
                                           "n": comptes[x["cle"]], "photo": photo(x["cle"]) is not None} for x in ms],
            # « Relu il y a… » : la dernière lecture réussie, de MyPuls ou d'OnlyChat
            "scripts": scripts, "dossiers": d["dossiers"], "lu": max(d["lu"] or 0, d.get("lu_mp") or 0), "admin": admin,
            # le « + » (models_vault.py), le même que celui d'Outfits
            "plus": __import__("models_vault").BOUTON_PLUS if admin else "",
            "medias": {k: {**{a: b for a, b in v.items() if a in ("type", "duree")}, "description": d["descriptions"].get(k, v.get("description") or "")}
                       for k, v in d["medias"].items() if k in vus},
            "cle": bool(oc.cles()), "mypuls": r_mp,
            # `lu` : la première lecture des descriptions n'est pas finie, le compte de la fiche ne vaut rien
            "descs": {"lu": bool(d.get("lu_desc")), "en_cours": descs},
            # `premiere` : aucune lecture finie depuis le démarrage du site. Tant
            # qu'elle tourne, « pas encore sur OnlyChat » n'est pas su.
            "synchro": {"en_cours": bool(y.get("en_cours")), "premiere": bool(admin and y.get("en_cours") and not y.get("fait")),
                        "erreur": (y.get("erreur") or souci) if admin else ""}}


def photo(cle: str) -> Optional[Path]:
    import fiches_modeles
    import models_vault
    # la même personne sur MYM et sur OnlyFans : la même photo. Celle posée
    # dans Vault › Models d'abord, sinon celle de la fiche Discord (MYM).
    k = re.sub(r'[^A-Za-z0-9_-]|-of$', '', cle)
    f = models_vault.photo(k) or fiches_modeles.PHOTOS / f"{k}.jpg"
    return f if f.exists() else None


def rendu_html(langue: str = "fr") -> str:
    """La coquille : tout le reste est dessiné par scripts_app.js, qui relit
    /scripts/etat. Rien à refaire quand l'onglet est réinjecté.

    Avec le verrou (scripts_cle) : scripts_cle.js passe d'abord, demande
    l'empreinte, et ne charge scripts_app.js qu'une fois le serveur d'accord.
    Déjà ouvert (7 jours) : l'écran se charge tout de suite. Ce code tourne à
    chaque fois que l'onglet se dessine : il y refermait le verrou, et chaque
    rechargement de la page redemandait l'empreinte."""
    css = (BOT_DIR / "scripts_app.css").read_text(encoding="utf-8")
    v = int((BOT_DIR / "scripts_app.js").stat().st_mtime)
    lg = "en" if langue == "en" else "fr"
    coquille = (f'<style>{css}</style><div class="sco" id="sco-root" data-langue="{lg}">'
                f'<div class="sco-attente"></div></div>')
    if _CLE is None:
        return coquille + f'<script src="/scripts/app.js?v={v}" defer></script>'
    vc = int((BOT_DIR / "scripts_cle.js").stat().st_mtime)
    etat = html.escape(json.dumps(_CLE.etat()), quote=True)
    return (f'<div class="sco sco-cle" id="sco-cle" data-langue="{lg}" data-etat="{etat}" data-app="/scripts/app.js?v={v}"></div>'
            + coquille + f'<script src="/scripts/cle.js?v={vc}" defer></script>')


def panneau_html() -> str:
    """Settings › Intégrations › Clés OnlyChat : une ligne par clé, avec les
    models qu'elle ouvre. Jamais la valeur, seulement sa fin."""
    e = html.escape
    champ = "font-size:11px;color:#888;font-weight:600;text-transform:uppercase;letter-spacing:.05em"
    t = []
    for k in oc.cles():
        noms = ", ".join(f"{x['nom']} {'MYM' if x['plateforme'] == 'mym' else 'OF'}" for x in k.get("models") or [])
        mal = k.get("erreur")
        t.append(
            f"<div style='display:flex;gap:12px;align-items:center;padding:12px 14px;margin-bottom:8px;border-radius:8px;"
            f"border:1px solid {'rgba(239,68,68,.35)' if mal else 'rgba(148,163,184,.25)'}'><div style='flex:1;min-width:0'>"
            f"<div style='font-weight:600;font-size:13px'>{e(str(k.get('nom') or ''))} <span style='color:#888;font-weight:400;font-family:monospace'>…{e(k['cle'][-4:])}</span></div>"
            f"<div style='font-size:12px;color:#888;margin-top:3px'>{e(noms) or 'Aucune model'}</div>"
            + (f"<div style='font-size:12px;color:#f87171;margin-top:3px'>{e(str(mal))}</div>" if mal else "")
            + "</div><form method='POST' action='/settings/onlychat/retirer' style='margin:0' onsubmit=\"return confirm('Retirer cette clé du site ?')\">"
            f"<input type='hidden' name='id' value='{e(str(k.get('id')))}'>"
            "<button type='submit' style='width:auto;margin:0;background:transparent!important;border:1px solid rgba(239,68,68,.4)!important;color:#ef4444!important;font-size:12px;padding:7px 12px'>Retirer</button></form></div>")
    if not t:
        t.append("<div style='padding:12px 14px;margin-bottom:8px;border-radius:8px;border:1px solid rgba(148,163,184,.25);font-size:13px;color:#888'>Aucune clé pour l’instant.</div>")
    return "".join(t) + (
        "<form method='POST' action='/settings/onlychat/ajouter' style='display:flex;flex-direction:column;gap:8px;margin-top:18px'>"
        f"<label style='{champ}'>Nom du compte</label><input type='text' name='nom' maxlength='40' autocomplete='off' placeholder='Dorian'>"
        f"<label style='{champ}'>Clé OnlyChat</label><input type='password' name='cle' autocomplete='off' spellcheck='false' required minlength='16' "
        "placeholder='oc_live_…' style='font-family:monospace;font-size:12px'>"
        "<button type='submit' style='width:100%;margin-top:8px'>Ajouter la clé</button></form>")


def register(app, deps: Dict[str, Any]) -> None:
    """`deps` : is_auth, is_admin, onglets (-> onglets du rôle, None = tout),
    utilisateur, mypuls(outil, args), comptes() (-> comptes MyPuls),
    dire(ok, texte) (-> la page Settings avec ce message)."""
    from flask import abort, jsonify, redirect, request, send_file
    global _MYPULS, _COMPTES, _CLE
    _MYPULS, _COMPTES = deps.get("mypuls") or _MYPULS, deps.get("comptes") or _COMPTES
    sd.demarrer()
    if deps.get("depot"):
        smp.demarrer()                  # écrit chez MyPuls : le serveur seul, comme le dépôt dans le vault
    from flask import g, session
    import scripts_cle

    def _jeton_cle(j: Optional[str] = None) -> str:
        """Le jeton de l'empreinte : celui du navigateur, ou `j` à lui remettre
        ("" le reprend). Celui qu'on vient d'écrire compte tout de suite :
        « ouvrir » répond avec l'état, déjà ouvert."""
        if j is not None:
            g.scripts_jeton = j
        ecrit = g.get("scripts_jeton")
        return str(request.cookies.get(scripts_cle.Verrou.COOKIE) or "") if ecrit is None else ecrit
    if deps.get("proprietaire"):
        _CLE = scripts_cle.Verrou(lambda: scripts_cle.PROPRIETAIRE if deps["is_auth"]() and deps["proprietaire"]() else "",
                                  lambda: session, lambda: request.host, _jeton_cle)

    @app.after_request
    def _scripts_jeton(r):
        # Un seul Set-Cookie, le dernier voulu, et seulement quand le verrou a
        # changé : une autre réponse ne peut pas remettre l'ancien.
        j = g.get("scripts_jeton")
        if j is not None:
            r.set_cookie(scripts_cle.Verrou.COOKIE, j, max_age=scripts_cle.MAX_S if j else 0, expires=None if j else 0,
                         path="/", secure=True, httponly=True, samesite="Lax")
        return r

    @app.after_request
    def _scripts_sans_cache(r):
        # Verrou mis : rien de Scripts ne reste dans un cache, ni celui du
        # navigateur (24 h pour les vignettes), ni un cache entre le site et
        # lui (send_file(max_age) écrit « public »). Sinon une vignette vue
        # une fois se rouvrait sans le doigt, depuis le cache.
        if _CLE is not None and request.path.startswith("/scripts/") and not request.path.endswith(".js"):
            r.headers["Cache-Control"] = "private, no-store, max-age=0"
            r.headers["Vary"] = "Cookie"
            r.headers.pop("ETag", None)
            r.headers.pop("Last-Modified", None)
        return r

    def _onglet() -> bool:
        if not deps["is_auth"]():
            return False
        a = deps.get("onglets", lambda: None)()
        return a is None or "scripts" in a

    def _voit() -> bool:
        # le verrou de l'empreinte passe AVANT tout le reste : page, données,
        # vignettes, Drive. Verrou mis = le propriétaire seul, doigt posé.
        return _onglet() and (_CLE is None or _CLE.ouvert())

    def _repondre(faire, ecrit: bool = False, admin: bool = True):
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not _voit() or (admin and not deps["is_admin"]()):
            # « verrou » : scripts_app.js redemande l'empreinte puis rejoue la
            # demande, sans perdre ce qui était en train d'être modifié
            fermee = _CLE is not None and _CLE.actif() and not _CLE.ouvert(toucher=False)
            return jsonify({"ok": False, "erreur": "verrou" if fermee else "forbidden"}), 403
        # une autre page ne fait pas partir un envoi avec sa session
        if ecrit and (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        try:
            r = jsonify({"ok": True, **(faire() or {})})
        except (Refus, oc.Erreur, sd.te.Refus) as e:
            r = jsonify({"ok": False, "erreur": str(e)})
            r.status_code = 400
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] {request.path} : {_sans_adresse(e)}", flush=True)
            r = jsonify({"ok": False, "erreur": f"Le site n'y arrive pas ({type(e).__name__})."})
            r.status_code = 500
        r.headers["Cache-Control"] = "no-store"
        return r

    def _c() -> Dict[str, Any]:
        d = request.get_json(silent=True)
        return d if isinstance(d, dict) else {}

    def _qui() -> str:
        return deps.get("utilisateur", lambda: "")()

    def _m() -> str:
        return str(request.args.get("m") or "")

    @app.route("/scripts/app.js")
    def scripts_app_js():
        if not deps["is_auth"]():
            return "", 401
        return send_file(str(BOT_DIR / "scripts_app.js"), mimetype="text/javascript", conditional=True)

    @app.route("/scripts/cle.js")
    def scripts_cle_js():
        if not deps["is_auth"]():
            return "", 401
        return send_file(str(BOT_DIR / "scripts_cle.js"), mimetype="text/javascript", conditional=True)

    # --- le verrou de l'empreinte (scripts_cle.py). POST sous /scripts/ :
    # le garde-fou de web_upload les refuse déjà aux rôles restreints
    # (_ADMIN_ONLY_WRITE), et le propriétaire est admin.

    def _cle(faire, ecrit: bool = True):
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if _CLE is None:
            return jsonify({"ok": False, "erreur": "Pas de verrou sur cette copie du site."}), 404
        if ecrit and (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        try:
            r = jsonify({"ok": True, **(faire() or {}), "etat": _CLE.etat()})
        except scripts_cle.Refus as e:
            r = jsonify({"ok": False, "erreur": str(e), "etat": _CLE.etat()})
            r.status_code = 400
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] {request.path} : {_sans_adresse(e)}", flush=True)
            r = jsonify({"ok": False, "erreur": f"Le site n'y arrive pas ({type(e).__name__})."})
            r.status_code = 500
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/scripts/cle/etat")
    def scripts_cle_etat():
        return _cle(lambda: {}, ecrit=False)

    @app.route("/scripts/cle/defi", methods=["POST"])
    def scripts_cle_defi():
        return _cle(lambda: _CLE.defi(str(_c().get("quoi") or "")))

    @app.route("/scripts/cle/enregistrer", methods=["POST"])
    def scripts_cle_enregistrer():
        return _cle(lambda: _CLE.enregistrer(_c()))

    @app.route("/scripts/cle/ouvrir", methods=["POST"])
    def scripts_cle_ouvrir():
        return _cle(lambda: _CLE.ouvrir(_c()))

    @app.route("/scripts/cle/fermer", methods=["POST"])
    def scripts_cle_fermer():
        return _cle(lambda: _CLE.fermer())

    @app.route("/scripts/cle/interrupteur", methods=["POST"])
    def scripts_cle_interrupteur():
        return _cle(lambda: _CLE.basculer(_c().get("actif") is not False))

    @app.route("/scripts/photo/<cle>")
    def scripts_photo(cle):
        import models_vault
        f = photo(cle) if _voit() else None
        if not f:
            abort(404)
        return send_file(str(f), mimetype=models_vault.mime(f), conditional=True, max_age=3600)

    @app.route("/scripts/vignette/<cle>/<src>/<i>")
    def scripts_vignette(cle, src, i):
        if not _voit():
            abort(404)
        try:
            f = vignette(cle, src, i)
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] vignette {cle} {src} {i} : {_sans_adresse(e, texte=False)}", flush=True)
            abort(404)
        r = send_file(str(f), mimetype="image/jpeg", conditional=True, max_age=86400)
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r

    @app.route("/scripts/etat")
    def scripts_etat():
        import marche
        return _repondre(lambda: etat(_m(), bool(deps["is_admin"]()), marche.choisi(), request.args.get("ouvre") == "1"), admin=False)

    @app.route("/scripts/taux", methods=["GET"])
    def scripts_taux():
        import scripts_taux as taux
        return _repondre(lambda: taux.lire(_m(), request.args), admin=False)

    @app.route("/scripts/vault")
    def scripts_vault():
        def faire():
            # `oc` : son dossier chez OnlyChat. Un dossier renommé sur MYM après son
            # import ne se retrouvait plus là-bas par son nom.
            m = model(_m())
            l, vus = vault(m, request.args.get("force") == "1"), lire(m["cle"])["apparies"]
            return {"dossiers": [{**c, "oc": _chez_oc(vus.get(c["id"]) or {})} for c in l]}
        return _repondre(faire)

    @app.route("/scripts/dossiers-onlychat")
    def scripts_dossiers_onlychat():
        def faire():
            # `frais` : le dossier du script n'est pas dans la liste, ou vide. Elle est
            # gardée dix minutes : relue, sauf si elle vient de l'être.
            m = _relier(_m())
            return {"dossiers": dossiers_medias(m, force=bool(request.args.get("frais")) and _vieille("ocd-" + m["cle"]))}
        return _repondre(faire)

    @app.route("/scripts/medias")
    def scripts_medias():
        def faire():
            m, dos, src = model(_m()), str(request.args.get("dossier") or ""), request.args.get("src")
            if src == "oc":
                m = _relier(m["cle"])
                l, mym = medias_onlychat(m, dos), None
                try:
                    f = next((x for x in dossiers_medias(m) if x["id"] == dos), None)
                    if f and len(l) != f["n"] and _vieille(f"ocm-{m['cle']}-{dos}"):
                        l = medias_onlychat(m, dos, force=True)     # lu pendant son import : il restait vide dix minutes
                    if f:
                        _jumelles_du_dossier(m, f, [x["id"] for x in l])
                        l = medias_onlychat(m, dos)     # (la liste a pu être relue pour ça)
                        mym = _dossier_mym(m, f, l)
                    if f and f["n"] and not l:
                        _CACHE.pop(f"ocd-{m['cle']}", None)     # refait là-bas sous un autre numéro : la liste gardée montrait un dossier vide dix minutes
                except Exception as e:                             # noqa: BLE001
                    # la liste des dossiers en panne n'empêche pas de montrer celui-ci
                    print(f"[scripts] {m['cle']} dossiers d'OnlyChat pas relus : {_sans_adresse(e)}", flush=True)
                r = {"medias": _retenir(m, "oc", l), "suite": "", "mym": mym}
            else:
                r = medias_vault(m, dos, str(request.args.get("suite") or ""))
            # `jumeau` : le numéro de la même photo dans l'autre vault, quand il est
            # connu — l'écran sait alors qu'elle est déjà dans l'étape
            p = _paires_vues(m["cle"], lire(m["cle"]))
            p = {v: k for k, v in p} if src == "oc" else dict(p)
            for x in r["medias"]:
                if x["id"] in p:
                    x["jumeau"] = p[x["id"]]
            return r
        return _repondre(faire)

    @app.route("/scripts/grand")
    def scripts_grand():
        """Les adresses signées du média entier, pour le voir en grand ou lire la vidéo."""
        return _repondre(lambda: en_grand(model(_m()), str(request.args.get("src") or ""), str(request.args.get("id") or "")))

    # Settings › Intégrations › Clés OnlyChat : des formulaires, comme les
    # autres clés du site. Sous /settings/ : le garde-fou refuse les autres rôles.
    def _reglage(faire):
        if not deps["is_auth"]():
            return redirect("/")
        if not deps["is_admin"]():
            return deps["dire"](False, "Réservé aux administrateurs")
        if (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return deps["dire"](False, "Demande refusée")
        try:
            ok, mot = faire()
        except oc.Erreur as e:
            ok, mot = False, str(e)
        _CACHE.clear()
        _SYNCHRO.clear()
        return deps["dire"](ok, mot)

    @app.route("/settings/onlychat/ajouter", methods=["POST"])
    def settings_onlychat_ajouter():
        def faire():
            l = oc.ajouter_cle(request.form.get("cle") or "", request.form.get("nom") or "", _qui())
            return True, "Clé posée : " + (", ".join(x["nom"] for x in l) or "aucune model dans ce compte")
        return _reglage(faire)

    @app.route("/settings/onlychat/retirer", methods=["POST"])
    def settings_onlychat_retirer():
        return _reglage(lambda: (True, "Clé retirée du site") if oc.retirer_cle(request.form.get("id") or "") else (False, "Clé déjà retirée"))

    @app.route("/scripts/ajouter", methods=["POST"])
    def scripts_ajouter():
        def faire():
            c = _c()
            m, dos = model(str(c.get("m") or "")), str(c.get("vault") or "")
            nom = str(c.get("nom") or "")
            if dos:
                # relu si besoin : le dossier vient peut-être d'être créé par un envoi
                x = next((x for f in (False, True) for x in vault(m, f) if x["id"] == dos), None) or \
                    next((x for x in vault(m) if nom and _norme(x["nom"]) == _norme(nom)), None)
                if not x:
                    raise Refus("Ce dossier n'est plus dans le vault.")
                nom, dos = x["nom"], x["id"]
            return {"cle": ajouter(m["cle"], nom, dos, _dossier_entier(m, dos) if dos else ())["cle"]}
        return _repondre(faire, ecrit=True)

    @app.route("/scripts/importer-tout", methods=["POST"])
    def scripts_importer_tout():
        return _repondre(lambda: importer_tout(model(str(_c().get("m") or ""))["cle"]), ecrit=True)

    @app.route("/scripts/enregistrer", methods=["POST"])
    def scripts_enregistrer():
        def faire():
            c = _c()
            s = enregistrer(model(str(c.get("m") or ""))["cle"], str(c.get("cle") or ""), c.get("script") if isinstance(c.get("script"), dict) else {}, _qui())
            return {"v": s["v"]}
        return _repondre(faire, ecrit=True)

    @app.route("/scripts/envoyer", methods=["POST"])
    def scripts_envoyer():
        c = _c()
        return _repondre(lambda: envoyer(model(str(c.get("m") or ""))["cle"], str(c.get("cle") or ""), c.get("v"), c.get("essai") is not False), ecrit=True)

    @app.route("/scripts/agir", methods=["POST"])
    def scripts_agir():
        c = _c()
        return _repondre(lambda: agir(model(str(c.get("m") or ""))["cle"], str(c.get("action") or ""), str(c.get("cle") or ""), c.get("val")), ecrit=True)

    @app.route("/scripts/decrire", methods=["POST"])
    def scripts_decrire():
        c = _c()
        return _repondre(lambda: decrire(str(c.get("m") or ""), str(c.get("src") or ""), str(c.get("id") or ""), c.get("texte")), ecrit=True)

    @app.route("/scripts/importer", methods=["POST"])
    def scripts_importer():
        c = _c()
        return _repondre(lambda: importer_dossier(model(str(c.get("m") or ""))["cle"], str(c.get("dossier") or "")), ecrit=True)

    # --- du Drive au vault (scripts_drive.py)

    def _depot():
        """Ce qui dépose dans le vault MYM. Sur le serveur seulement : une
        copie du projet enverrait les mêmes fichiers une deuxième fois."""
        if deps.get("depot_code", bool)():
            raise Refus("MyPuls redemande son code par e-mail : Réglages › Cookies MyPuls.")
        if not deps.get("depot"):
            raise Refus("L'envoi vers le vault marche seulement sur le site en ligne.")
        return deps["depot"]

    @app.route("/scripts/drive")
    def scripts_drive_index():
        return _repondre(lambda: sd.index(_dk(model(_m())), request.args.get("force") == "1"))

    @app.route("/scripts/drive/vignette/<cle>/<i>")
    def scripts_drive_vignette(cle, i):
        if not _voit() or not deps["is_admin"]():
            abort(404)
        try:
            f = sd.vignette(_dk(model(cle)), i)
        except Exception as e:                                     # noqa: BLE001
            print(f"[scripts] vignette Drive {cle} {i} : {_sans_adresse(e, texte=False)}", flush=True)
            abort(404)
        r = send_file(str(f), mimetype="image/jpeg", conditional=True, max_age=86400)
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r

    @app.route("/scripts/drive/dossiers")
    def scripts_drive_dossiers():
        return _repondre(lambda: {"dossiers": sd.te.dossiers(_dk(model(_m())), _depot())})

    @app.route("/scripts/drive/envoi")
    def scripts_drive_envoi():
        def faire():
            m = model(_m())
            r = sd.te.etat(_dk(m), sd.SOURCE)
            fini = r["envoi"] and r["envoi"]["etat"] == "fini" and r["envoi"].get("suite")
            dit = remplir(m) if fini else {}
            s = lire(m["cle"])["scripts"].get(dit.get("cle") or "")
            # la liste du marché d'OnlyChat ne montre que les titres marqués : un script rempli hors d'elle se dit sur la carte de l'envoi
            hors = bool(s) and m.get("marche") == MARCHE_ONLYCHAT and not marque(s["nom"])
            return {**r, "rempli": {**dit, "hors_liste": True} if hors else dit}
        return _repondre(faire)

    @app.route("/scripts/drive/envoyer", methods=["POST"])
    def scripts_drive_envoyer():
        c = _c()
        return _repondre(lambda: sd.envoyer(_dk(model(str(c.get("m") or ""))), c.get("medias"), str(c.get("dossier") or ""),
                                            str(c.get("nouveau") or ""), _depot(), _qui(), c.get("script") is not False), ecrit=True)

    @app.route("/scripts/drive/agir", methods=["POST"])
    def scripts_drive_agir():
        c = _c()
        return _repondre(lambda: sd.te.agir(_dk(model(str(c.get("m") or ""))), str(c.get("envoi") or ""), str(c.get("action") or "")), ecrit=True)
