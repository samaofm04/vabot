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
rangement sont toujours un clic. Les messages « entre », « debut » et « fin »
n'ont pas de place dans la forme envoyée (onlychat_mcp.pour_envoi).
"""
from __future__ import annotations

import copy
import html
import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import onlychat_mcp as oc
import safe_json
import scripts_drive as sd

BOT_DIR = Path(__file__).resolve().parent
DOSSIER = BOT_DIR / "data" / "scripts_site"
VUES = DOSSIER / "vues"
#: Au-delà, ouvrir la page relit OnlyChat en fond.
FRAIS_S = 120
VAULT_S = 600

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


class Refus(RuntimeError):
    """Une demande que le site ne peut pas suivre, dite en clair."""


def _norme(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


# ------------------------------------------------------------- les models ----

def _createurs(force: bool = False) -> List[Dict[str, Any]]:
    """Les models de l'organisation OnlyChat, relues toutes les 10 min. En
    cas de panne, la dernière liste connue."""
    c = _CACHE.get("createurs")
    if not oc.cles():
        return []
    if c and not force and time.time() - c[0] < VAULT_S:
        return c[1]
    try:
        l = oc.createurs()
    except oc.Erreur:
        if c:
            return c[1]
        garde = safe_json.load(DOSSIER / "createurs.json", None)
        if isinstance(garde, list):
            return garde
        raise
    _CACHE["createurs"] = (time.time(), l)
    safe_json.write(DOSSIER / "createurs.json", l, backup=False)
    return l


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


def _mypuls_id(m: Dict[str, Any]) -> int:
    try:
        comptes = _COMPTES()
    except RuntimeError as e:
        raise Refus(f"MyPuls ne répond pas ({str(e)[:120]}).")
    # l'id choisi dans Vault › Models d'abord ; sinon, par le pseudo
    n = m.get("mypuls") if m.get("mypuls") in comptes else None
    n = n if n is not None else next((i for i, c in comptes.items() if _norme(c.get("nom")) == _norme(m["compte"])
                                      and str(c.get("plateforme")).upper().startswith("MYM" if m["plateforme"] == "mym" else "OF")), None)
    if n is None:
        raise Refus(f"{m['nom']} n'a pas de compte relié sur MyPuls.")
    return int(n)


# ------------------------------------------------------------- le fichier ----

def _fichier(cle: str) -> Path:
    return DOSSIER / f"{re.sub(r'[^A-Za-z0-9_-]', '', cle)}.json"


def lire(cle: str) -> Dict[str, Any]:
    d = safe_json.load(_fichier(cle), {})
    d = d if isinstance(d, dict) else {}
    for k, v in (("scripts", {}), ("dossiers", []), ("corbeille", []), ("descriptions", {}), ("medias", {}), ("lu", 0)):
        d.setdefault(k, v)
    return d


def _ecrire(cle: str, d: Dict[str, Any]) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(_fichier(cle), d):
        raise Refus("Écriture impossible sur le serveur : rien n'est enregistré.")


def _jeter(d: Dict[str, Any], s: Dict[str, Any], motif: str) -> None:
    """Une version qu'on remplace reste 200 fois dans la corbeille du model."""
    d["corbeille"] = ([{"le": time.time(), "motif": motif, "script": copy.deepcopy(s)}] + d["corbeille"])[:200]


# ------------------------------------------------------------- comparer ----

def forme(s: Dict[str, Any]) -> Dict[str, Any]:
    """Ce qui compte pour dire « pareil » : le contenu envoyé, sans les ids
    (OnlyChat en refait) ni les messages réservés au site."""
    def med(l):
        return [f"{m['src']}:{m['id']}" for m in l]
    return {"nom": s["nom"].strip(), "description": s["description"].strip(), "strict": bool(s["strict"]),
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
                n = k in ("medias", "apres")
                out.append({"ou": i + 1, "quoi": k, "avant": len(x[k]) if n else x[k], "apres": len(y[k]) if n else y[k]})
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
    for i, e in enumerate(copy.deepcopy(r["etapes"])):
        v = par_id.get(e["id"]) or (vieux[i] if par_place and i < len(vieux) else None)
        if v is not None and v["cle"] not in repris:
            e["cle"], e["nego"], e["entre"] = v["cle"], v.get("nego") or [], v.get("entre") or []
            repris.add(v["cle"])
        else:
            e["cle"], e["nego"], e["entre"] = uuid.uuid4().hex[:8], [], []
        neuves.append(e)
    for v in vieux:
        perdus = [t for t in (v.get("nego") or []) + (v.get("entre") or []) if t.strip()]
        if v["cle"] not in repris and perdus:
            s["orphelins"] = (s.get("orphelins") or []) + perdus
    s["etapes"] = neuves
    for k in ("nom", "description", "strict", "heures", "depensiers"):
        s[k] = r[k]
    s.pop("conflit", None)


def recevoir(cle: str, distants: List[Dict[str, Any]], dossiers: List[Dict[str, Any]]) -> Dict[str, int]:
    """Range dans le site ce que montre OnlyChat. Rend ce qui s'est passé."""
    n = {"nouveaux": 0, "suivis": 0, "conflits": 0, "absents": 0}
    with _VERROU:
        d = lire(cle)
        par_oc = {s["oc_id"]: s for s in d["scripts"].values() if s.get("oc_id")}
        for r in distants:
            s = par_oc.get(r["oc_id"])
            if s is None:
                # un script préparé ici sous le même nom : c'est le même. Sert
                # aussi quand un envoi est passé sans que la réponse revienne.
                memes = [x for x in d["scripts"].values() if not x.get("oc_id") and not x.get("prive") and _norme(x["nom"]) == _norme(r["nom"])
                         and not (x.get("mypuls") and x.get("v", 1) == 1)]   # repris de MyPuls, pas retouché : ce n'est pas lui
                jumeaux = [x for x in distants if _norme(x["nom"]) == _norme(r["nom"])]
                s = memes[0] if len(memes) == 1 and len(jumeaux) == 1 else None
                if s is None:
                    s = _vide(r["nom"])
                    d["scripts"][s["cle"]] = s
                s["oc_id"] = r["oc_id"]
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
            if ici == la:
                _greffer(s, r, par_place=True)
            elif touche:
                s["conflit"] = r
                n["conflits"] += 1
                continue
            else:
                _greffer(s, r)
                n["suivis"] += 1
            s["base"], s["v"] = r, s.get("v", 0) + 1
        la = {r["oc_id"] for r in distants}
        for i, s in par_oc.items():
            if i not in la and not s.get("absent"):
                s["absent"] = time.time()
                n["absents"] += 1
        d["dossiers"], d["lu"] = dossiers, time.time()
        _ecrire(cle, d)
    return n


def _lire_onlychat(m: Dict[str, Any]) -> Dict[str, int]:
    qui = {"creatorId": m["oc"], "platform": m["plateforme"]}
    dossiers = [{"id": str(x.get("id")), "nom": str(x.get("name") or ""), "ordre": x.get("order") or 0,
                 "actif": bool(x.get("isActive", True))} for x in oc.liste(oc.appeler("list_script_folders", qui), "folders") if x.get("id")]
    distants = []
    connus = {s["oc_id"]: s["base"] for s in lire(m["cle"])["scripts"].values() if s.get("oc_id") and s.get("base")}
    for x in oc.pages("list_scripts", qui, "scripts"):
        garde = connus.get(str(x.get("id")))
        if garde and x.get("updatedAt") and garde["maj"] == x["updatedAt"]:
            # pas retouché depuis : inutile de le relire en entier
            r = {**garde, **{k: v for k, v in oc.script({**x, "steps": []}, m["plateforme"]).items() if k in _LIBRES}}
        else:
            entier = oc.objet(oc.appeler("get_script", {**qui, "scriptId": str(x["id"])}), "script")
            if not isinstance(entier.get("steps"), list):
                raise oc.Erreur(f"OnlyChat n'a pas rendu les étapes de « {x.get('name')} » : rien n'a été changé.")
            r = oc.script({**x, **entier}, m["plateforme"])
        distants.append(r)
    n = recevoir(m["cle"], distants, sorted(dossiers, key=lambda z: z["ordre"]))
    _reconnaitre(m, distants)
    return n


def _reconnaitre(m: Dict[str, Any], scripts: List[Dict[str, Any]]) -> None:
    """Va chercher le type et la durée des médias des scripts qu'on n'a pas
    encore vus : sans ça l'éditeur prend une vidéo pour une photo et cache le
    réglage « attendre avant d'envoyer la vidéo »."""
    connus = lire(m["cle"])["medias"]
    ids = [x["id"] for s in scripts for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]
    ids = [i for i in dict.fromkeys(ids) if f"oc:{i}" not in connus]
    for k in range(0, len(ids), 100):
        r = oc.appeler("get_media_batch", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaIds": ids[k:k + 100]})
        _retenir(m, "oc", [y for y in (oc.media(x) for x in oc.liste(r, "medias", "media")) if y["id"]])


def synchroniser(cle: str, attendre: bool = False, force: bool = False) -> Dict[str, Any]:
    """Relit OnlyChat pour une model, en fond, une seule fois à la fois."""
    e = _SYNCHRO.setdefault(cle, {"en_cours": False, "erreur": "", "fait": 0, "bilan": {}})
    with _VERROU:
        if e["en_cours"] or not oc.cles() or (not force and time.time() - e["fait"] < FRAIS_S):
            return e
        e["en_cours"] = True

    def faire():
        try:
            m = model(cle)
            if m["oc"]:
                e["bilan"] = _lire_onlychat(m)
            e["erreur"] = ""
        except (oc.Erreur, Refus) as ex:
            e["erreur"] = str(ex)
        except Exception as ex:                                    # noqa: BLE001
            print(f"[scripts] lecture OnlyChat de {cle} : {type(ex).__name__} {ex}", flush=True)
            e["erreur"] = f"La lecture d'OnlyChat a échoué ({type(ex).__name__})."
        finally:
            # aussi après une panne : sinon la page relance toutes les 5 s
            e["fait"], e["en_cours"] = time.time(), False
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
    return [t for t in (_texte(x, 2000) for x in (l if isinstance(l, list) else [])[:60]) if t.strip()]


def enregistrer(cle: str, sid: str, recu: Dict[str, Any], par: str = "") -> Dict[str, Any]:
    """Garde sur le site ce que l'éditeur envoie. Rien ne part ailleurs."""
    with _VERROU:
        d = lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            raise Refus("Ce script n'existe plus : recharge la page.")
        if int(recu.get("v") or 0) != int(s.get("v", 1)):
            raise Refus("Ce script a changé pendant que tu l'éditais (ici ou sur OnlyChat). Copie ton texte puis recharge la page.")
        nom = _texte(recu.get("nom"), 200).strip()
        if not nom:
            raise Refus("Il faut un nom.")
        vieilles, etapes = {e["cle"]: e for e in s["etapes"]}, []
        for e in (recu.get("etapes") if isinstance(recu.get("etapes"), list) else [])[:50]:
            v = vieilles.get(str(e.get("cle") or "")) or {}
            va = {p.get("id"): p for p in v.get("apres") or [] if p.get("id")}
            prix, promo = round(_nombre(e.get("prix"), 0, 100000, 0), 2), bool(e.get("promo"))
            etapes.append({
                "cle": v.get("cle") or uuid.uuid4().hex[:8], "id": v.get("id") or "",
                "message": _texte(e.get("message"), 3000), "avant": _texte(e.get("avant"), 1000), "prix": prix, "promo": promo,
                "prix_promo": round(_nombre(e.get("prix_promo"), 0, 100000, 0), 2),
                "medias": _medias_propres(e.get("medias")), "rythme": e.get("rythme") if e.get("rythme") in oc.RYTHMES else "normal",
                "suite": bool(e.get("suite")), "attendre": bool(e.get("attendre")), 
                # pour les chatteurs seulement : négocier l'étape, puis amener la suivante
                "nego": _lignes(e.get("nego")), "entre": _lignes(e.get("entre")),
                "apres": [{"id": p.get("id") if p.get("id") in va else "", "texte": _texte(p.get("texte"), 1000),
                           "delai": int(_nombre(p.get("delai"), 0, 86400, 30)), "medias": _medias_propres(p.get("medias"))}
                          for p in (e.get("apres") if isinstance(e.get("apres"), list) else [])[:20]]})
        _jeter(d, s, "avant l'enregistrement" + (f" de {par}" if par else ""))
        s.update(nom=nom, description=_texte(recu.get("description"), 10000), strict=bool(recu.get("strict")),
                 heures=round(_nombre(recu.get("heures"), .5, 48, 1.5) * 2) / 2, depensiers=bool(recu.get("depensiers")), etapes=etapes,
                 debut=_lignes(recu.get("debut")), fin=_lignes(recu.get("fin")), orphelins=_lignes(recu.get("orphelins")))
        s["v"], s["touche"] = s.get("v", 1) + 1, time.time()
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
            ou = s["etapes"][-1]["entre"]
        elif texte:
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


def remplir(m: Dict[str, Any]) -> Dict[str, Any]:
    """Met dans leur script les médias du Drive arrivés dans le vault. Le
    script du dossier, sinon celui du même nom, sinon un neuf. Seulement sur
    le site : rien ne part sur OnlyChat. Rend l'état du dernier envoi."""
    dit: Dict[str, Any] = {}
    for e in sd.te.arrives(_dk(m), sd.SOURCE):
        dit = lire(m["cle"]).get("remplis", {}).get(e["id"]) or {}
        if dit:
            continue
        dos, voulus = str(e["dossier"]["id"]), {n for n in e["numeros"].values() if n}
        # le dossier fait foi : un numéro qui n'y est pas serait une autre photo
        la, suite = {}, ""
        for _ in range(12):
            r = medias_vault(m, dos, suite)
            la.update({x["id"]: x for x in r["medias"]})
            suite = r["suite"]
            if not suite or voulus <= set(la):
                break
        if not voulus <= set(la) and time.time() - _CHERCHE.setdefault(e["id"], time.time()) < CHERCHE_S:
            return {"attend": True}
        with _VERROU:
            d = lire(m["cle"])
            if e["id"] in d.get("remplis", {}):       # deux pages ouvertes : une seule remplit
                dit = d["remplis"][e["id"]]
                continue
            libres = [s for s in d["scripts"].values() if not s.get("absent")]
            s = next((s for s in libres if s.get("vault") == dos), None) or \
                next((s for s in libres if not s.get("vault") and _norme(s["nom"]) == _norme(e["dossier"]["nom"])), None)
            deja = {x["id"] for t in (s["etapes"] if s else []) for l in (t["medias"], *(p["medias"] for p in t["apres"])) for x in l if x["src"] == "mym"}
            pris, etapes = set(deja), []
            for ids in e["suite"]["etapes"]:
                l = [n for n in (e["numeros"].get(i) for i in ids) if n in la and not (n in pris or pris.add(n))]
                if l:
                    etapes.append(_etape(medias=l))
            places = len(pris) - len(deja)
            if s is None and etapes:
                s = _vide(_texte(e["dossier"]["nom"], 200).strip() or "Script")
                s["cree"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                d["scripts"][s["cle"]] = s
            elif etapes:
                _jeter(d, s, "avant l'ajout des médias du Drive")
                s["v"] = s.get("v", 1) + 1
            if etapes:
                s["vault"], s["touche"] = s.get("vault") or dos, time.time()
                s["etapes"] += etapes
            dit = {"cle": s["cle"] if s else "", "places": places,
                   "manquent": sum(1 for n in e["numeros"].values() if n not in la)}
            d["remplis"] = dict(list({**d.get("remplis", {}), e["id"]: dit}.items())[-100:])
            _ecrire(m["cle"], d)
        _CHERCHE.pop(e["id"], None)
        for k in [k for k in _CACHE if k.endswith("-" + m["cle"])]:
            _CACHE.pop(k, None)
    return dit


# ----------------------------------------------------------------- envoyer ----

def _resoudre(m: Dict[str, Any], s: Dict[str, Any]) -> List[str]:
    """Remplace les médias du vault MyPuls par ceux d'OnlyChat. Rend ceux
    qu'OnlyChat n'a pas encore."""
    tous = [x for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for x in l]
    if not any(x["src"] == "mym" for x in tous):
        return []
    par_mym: Dict[str, str] = {}
    for f in dossiers_medias(m):
        if all(x["src"] == "oc" or x["id"] in par_mym for x in tous):
            break
        for x in medias_onlychat(m, f["id"]):
            for k in x["mym"]:
                par_mym.setdefault(k, x["id"])
    manquent = []
    for x in tous:
        if x["src"] == "mym":
            if x["id"] in par_mym:
                x["src"], x["id"] = "oc", par_mym[x["id"]]
            else:
                manquent.append(x["id"])
    return manquent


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


def envoyer(cle: str, sid: str, v: int, essai: bool) -> Dict[str, Any]:
    """`essai` : dit seulement ce qui changerait. Sinon l'envoie, puis relit
    OnlyChat, qui a le dernier mot sur ce qui est enregistré."""
    m = _relier(cle)
    s = lire(cle)["scripts"].get(sid)
    if not s or int(v or 0) != int(s.get("v", 1)):
        raise Refus("Ce script a changé entre-temps : recharge la page.")
    if s.get("prive"):
        raise Refus("Ce script est gardé seulement sur YouLab.")
    if s.get("absent"):
        raise Refus("Ce script a été effacé sur OnlyChat. Fais-en une copie pour le renvoyer.")
    s = copy.deepcopy(s)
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
                d["scripts"][sid]["conflit"] = la
                _ecrire(cle, d)
            return {"conflit": True}
    manquent = _resoudre(m, s)
    if manquent:
        return {"manquent": len(manquent), "dossier": s.get("vault") or ""}
    changes = differences(la, s)
    if essai:
        return {"changes": changes, "nouveau": not s["oc_id"], "actif": bool(la and la["actif"])}
    if not changes:
        return {"envoye": True, "rien": True}
    corps = oc.pour_envoi(s, m["plateforme"])
    if s["depensiers"] != bool(la and la["depensiers"]):
        corps["hiddenBelowFirstTier"] = s["depensiers"]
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
        rep = oc.appeler("create_script", {**qui, **corps})
        oid = str(oc.objet(rep, "script").get("id") or (rep.get("scriptId") if isinstance(rep, dict) else "") or "")
        if not oid:
            raise Refus("OnlyChat a répondu sans donner le script créé. Clique sur ⟳ : il sera relié par son nom.")
        with _VERROU:
            # noté tout de suite : si la relecture échoue, le prochain envoi
            # met à jour ce script au lieu d'en créer un deuxième
            d = lire(cle)
            if sid in d["scripts"]:
                d["scripts"][sid]["oc_id"] = oid
                _ecrire(cle, d)
    r = oc.script(oc.objet(oc.appeler("get_script", {**qui, "scriptId": oid}), "script"), m["plateforme"])
    with _VERROU:
        d = lire(cle)
        x = d["scripts"].get(sid)
        if x is None:
            raise Refus("Le script est envoyé, mais il a disparu du site entre-temps : clique sur ⟳.")
        if x.get("v") == s.get("v"):
            _greffer(x, r, par_place=True)
        for k in _LIBRES:
            x[k] = r[k]
        x["base"], x["v"], x["envoye"] = r, x.get("v", 1) + 1, time.time()
        _ecrire(cle, d)
    # ce qu'OnlyChat a gardé autrement que demandé se voit, au lieu de passer
    ecarts = differences(s, r)
    if ecarts:
        print(f"[scripts] {cle} « {s['nom']} » : OnlyChat a gardé autre chose sur {len(ecarts)} point(s)", flush=True)
    return {"envoye": True, "ecarts": ecarts}


def agir(cle: str, action: str, sid: str = "", val: Any = None) -> Dict[str, Any]:
    """Les boutons de la liste. Chacun fait une chose, sur un clic."""
    if action == "synchroniser":
        return {"synchro": dict(synchroniser(cle, force=True))}
    if action in ("prive", "corbeille", "garder", "copier"):
        return _agir_ici(cle, action, sid, val)
    if action == "decrire":
        return raconter(cle, sid, bool(val))
    m = _relier(cle)
    qui = {"creatorId": m["oc"], "platform": m["plateforme"]}
    if action == "dossier_creer":
        oc.appeler("create_script_folder", {**qui, "name": _texte(val, 100).strip() or "Dossier"})
    elif action == "dossier_renommer":
        oc.appeler("update_script_folder", {**qui, "folderId": sid, "name": _texte(val, 100).strip() or "Dossier"})
    elif action == "dossier_actif":
        oc.appeler("set_script_folder_active", {**qui, "folderId": sid, "isActive": bool(val)})
    else:
        s = lire(cle)["scripts"].get(sid)
        if not s or not s.get("oc_id") or s.get("absent"):
            raise Refus("Ce script n'est pas sur OnlyChat.")
        ce = {**qui, "scriptId": s["oc_id"]}
        if action == "actif":
            oc.appeler("set_script_active", {**ce, "isActive": bool(val)})
        elif action == "premier":
            oc.appeler("set_first_script", {**ce, "firstScriptToUse": bool(val)})
        elif action == "dossier":
            oc.appeler("move_script_to_folder", {**ce, "folderId": str(val) if val else None})
        elif action == "dupliquer":
            oc.appeler("duplicate_script", {**ce, "name": s["nom"][:190] + " (copie)"})
        else:
            raise Refus("Action inconnue.")
    synchroniser(cle, attendre=True, force=True)
    return {}


def _agir_ici(cle: str, action: str, sid: str, val: Any) -> Dict[str, Any]:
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
            _jeter(d, s, "retiré")
            del d["scripts"][sid]
        elif action == "copier":
            n = copy.deepcopy(s)
            n.update(cle=uuid.uuid4().hex[:12], oc_id="", nom=s["nom"][:190] + " (copie)", actif=False, premier=False, ordre=None,
                     groupe="", maj="", vault="", v=1, cree=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            for k in ("base", "conflit", "absent", "envoye"):
                n.pop(k, None)
            for e in n["etapes"]:
                e.update(id="", cle=uuid.uuid4().hex[:8])
                for p in e["apres"]:
                    p["id"] = ""
            d["scripts"][n["cle"]] = n
            _ecrire(cle, d)
            return {"cle": n["cle"]}
        else:
            r = s.get("conflit")
            if not r:
                raise Refus("Il n'y a plus de choix à faire : recharge la page.")
            _jeter(d, s, "choix entre les deux versions")
            if val == "onlychat":
                _greffer(s, r)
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
                 "videos": int(c.get("videos") or 0), "script": bool(_EST_SCRIPT.search(str(c.get("name") or "")))}
                for c in _mp("list_media_collections", {"creator_id": i}).get("collections") or []]
    return _garde("vault-" + m["cle"], VAULT_S, faire, force)


def _retenir(m: Dict[str, Any], src: str, l: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Garde l'essentiel de chaque média vu (type, durée, adresse de la
    vignette) : l'éditeur montre ses médias sans tout relire. La description
    écrite sur le site passe devant celle du fournisseur."""
    with _VERROU:
        d = lire(m["cle"])
        avant = json.dumps(d["medias"], sort_keys=True)
        for x in l:
            d["medias"][f"{src}:{x['id']}"] = {k: x.get(k) for k in ("type", "duree", "vignette", "description", "mym") if x.get(k)}
        if json.dumps(d["medias"], sort_keys=True) != avant:
            _ecrire(m["cle"], d)
        desc = d["descriptions"]
    return [{"src": src, "id": x["id"], "type": x["type"], "duree": x["duree"],
             "description": desc.get(f"{src}:{x['id']}", x.get("description") or "")} for x in l]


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
        return [{"id": str(x["id"]), "nom": str(x.get("name") or ""), "n": x.get("mediaCount") or x.get("mediasCount") or (x.get("_count") or {}).get("medias") or 0}
                for x in l if x.get("id")]
    return _garde("ocd-" + m["cle"], VAULT_S, faire, force)


def medias_onlychat(m: Dict[str, Any], dossier: str, force: bool = False) -> List[Dict[str, Any]]:
    def faire():
        return [oc.media(x) for x in oc.pages("list_media", {"creatorId": m["oc"], "platform": m["plateforme"], "folderId": dossier}, "medias", "media")]
    l = _garde(f"ocm-{m['cle']}-{dossier}", VAULT_S, faire, force)
    _retenir(m, "oc", l)
    return l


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
                print(f"[scripts] grande photo {i} : {type(e).__name__} {e}", flush=True)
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

    def chez_mym(x: Dict[str, str]) -> str:
        """Le même média dans le vault : un script venu d'OnlyChat a ses numéros à lui."""
        return x["id"] if x["src"] == "mym" else next(iter((d["medias"].get(f"oc:{x['id']}") or {}).get("mym") or []), "")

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
    média y est (c'est ce que lit son IA). MyPuls n'est pas touché."""
    if src not in ("oc", "mym") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i):
        raise Refus("Média inconnu.")
    m, texte = model(cle), _texte(texte, 5000).strip()
    with _VERROU:
        d = lire(cle)
        d["descriptions"][f"{src}:{i}"] = texte
        connus = d["medias"]
        chez = i if src == "oc" else next((k[3:] for k, x in connus.items() if k.startswith("oc:") and i in (x.get("mym") or [])), "")
        if src == "mym" and chez:
            d["descriptions"][f"oc:{chez}"] = texte
        elif src == "oc":
            for n in (connus.get(f"oc:{i}") or {}).get("mym") or []:
                d["descriptions"][f"mym:{n}"] = texte
        _ecrire(cle, d)
    if not (chez and oc.cles() and m["oc"]):
        return {"onlychat": False}
    oc.appeler("update_media", {"creatorId": m["oc"], "platform": m["plateforme"], "mediaId": chez, "description": texte or None})
    return {"onlychat": True}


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
    for k in [k for k in _CACHE if k.startswith((f"ocd-{cle}", f"ocm-{cle}-"))]:
        _CACHE.pop(k, None)
    return {}


# ------------------------------------------------------------------ l'écran ----

def etat(cle: str, admin: bool, choisi: str = "") -> Dict[str, Any]:
    """Tout ce qu'il faut pour dessiner la page d'une model. `choisi` : le
    drapeau du haut du site ; sans model demandée (ou une inconnue), la page
    s'ouvre sur la première de ce marché, pas sur Emma sous le drapeau US."""
    souci = ""
    try:
        cs = _createurs()
    except oc.Erreur as e:
        cs, souci = [], str(e)
    ms = models(cs)
    m = next((x for x in ms if x["cle"] == cle), None) or next((x for x in ms if x["marche"] == choisi), ms[0])
    if admin and m["oc"]:
        synchroniser(m["cle"])
    if admin:
        try:                            # un envoi fini, page fermée
            remplir(m)
        except (Refus, sd.te.Refus) as e:
            print(f"[scripts] médias du Drive à ranger ({m['cle']}) : {e}", flush=True)
    d = lire(m["cle"])
    scripts = []
    for s in d["scripts"].values():
        x = {k: v for k, v in s.items() if k not in ("base", "conflit")}
        x["etat"] = etat_de(s)
        if s.get("conflit"):
            x["choix"] = differences(s, s["conflit"])
        scripts.append(x)
    scripts.sort(key=lambda x: (x["ordre"] is None, x["ordre"] or 0, x["cree"],
                                # importés ensemble : « Script 2 » avant « Script 10 »
                                [(0, int(y), "") if y.isdigit() else (1, 0, y.lower()) for y in re.findall(r"\d+|\D+", x["nom"])]))
    vus = {f"{y['src']}:{y['id']}" for s in scripts for e in s["etapes"] for l in (e["medias"], *(p["medias"] for p in e["apres"])) for y in l}
    y = _SYNCHRO.get(m["cle"]) or {}
    comptes = {}
    for x in ms:
        z = safe_json.load_cached(_fichier(x["cle"]), {})
        comptes[x["cle"]] = len(z.get("scripts") or {}) if isinstance(z, dict) else 0
    if not m["onlychat"]:
        # « Pas encore sur OnlyChat » laisserait croire qu'il reste à l'envoyer
        for x in scripts:
            x["etat"] = "prive" if x["etat"] == "site" else x["etat"]
    return {"model": m["cle"], "models": [{"cle": x["cle"], "nom": x["nom"], "plateforme": x["plateforme"], "relie": bool(x["oc"]), "marche": x["marche"],
                                           "onlychat": x["onlychat"], "drive": bool(x.get("drive")),
                                           "n": comptes[x["cle"]], "photo": photo(x["cle"]) is not None} for x in ms],
            "scripts": scripts, "dossiers": d["dossiers"], "lu": d["lu"], "admin": admin,
            # le « + » (models_vault.py), le même que celui d'Outfits
            "plus": __import__("models_vault").BOUTON_PLUS if admin else "",
            "medias": {k: {**{a: b for a, b in v.items() if a in ("type", "duree")}, "description": d["descriptions"].get(k, v.get("description") or "")}
                       for k, v in d["medias"].items() if k in vus},
            "cle": bool(oc.cles()),
            "synchro": {"en_cours": bool(y.get("en_cours")), "erreur": (y.get("erreur") or souci) if admin else ""}}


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
    Chaque ouverture de l'onglet referme : l'empreinte est redemandée."""
    css = (BOT_DIR / "scripts_app.css").read_text(encoding="utf-8")
    v = int((BOT_DIR / "scripts_app.js").stat().st_mtime)
    lg = "en" if langue == "en" else "fr"
    coquille = (f'<style>{css}</style><div class="sco" id="sco-root" data-langue="{lg}">'
                f'<div class="sco-attente"></div></div>')
    if _CLE is None:
        return coquille + f'<script src="/scripts/app.js?v={v}" defer></script>'
    if _CLE.actif():
        _CLE.fermer()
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
    from flask import session
    import scripts_cle
    if deps.get("proprietaire"):
        _CLE = scripts_cle.Verrou(lambda: scripts_cle.PROPRIETAIRE if deps["is_auth"]() and deps["proprietaire"]() else "",
                                  lambda: session, lambda: request.host)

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
            print(f"[scripts] {request.path} : {type(e).__name__} {e}", flush=True)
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
            print(f"[scripts] {request.path} : {type(e).__name__} {e}", flush=True)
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
            print(f"[scripts] vignette {cle} {src} {i} : {type(e).__name__} {e}", flush=True)
            abort(404)
        r = send_file(str(f), mimetype="image/jpeg", conditional=True, max_age=86400)
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r

    @app.route("/scripts/etat")
    def scripts_etat():
        import marche
        return _repondre(lambda: etat(_m(), bool(deps["is_admin"]()), marche.choisi()), admin=False)

    @app.route("/scripts/vault")
    def scripts_vault():
        return _repondre(lambda: {"dossiers": vault(model(_m()), request.args.get("force") == "1")})

    @app.route("/scripts/dossiers-onlychat")
    def scripts_dossiers_onlychat():
        return _repondre(lambda: {"dossiers": dossiers_medias(_relier(_m()))})

    @app.route("/scripts/medias")
    def scripts_medias():
        def faire():
            m, dos = model(_m()), str(request.args.get("dossier") or "")
            if request.args.get("src") == "oc":
                return {"medias": _retenir(m, "oc", medias_onlychat(_relier(m["cle"]), dos)), "suite": ""}
            return medias_vault(m, dos, str(request.args.get("suite") or ""))
        return _repondre(faire)

    @app.route("/scripts/grand")
    def scripts_grand():
        """L'adresse signée du média entier (48 h), pour le voir en grand."""
        def faire():
            m, i = model(_m()), str(request.args.get("id") or "")
            if request.args.get("src") != "mym":
                return {"url": ""}
            return {"url": _entier(m, i)}
        return _repondre(faire)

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
            print(f"[scripts] vignette Drive {cle} {i} : {type(e).__name__} {e}", flush=True)
            abort(404)
        r = send_file(str(f), mimetype="image/jpeg", conditional=True, max_age=86400)
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r

    @app.route("/scripts/drive/personnes")
    def scripts_drive_personnes():
        return _repondre(lambda: sd.personnes(_dk(model(_m())), str(request.args.get("g") or "")))

    @app.route("/scripts/drive/dossiers")
    def scripts_drive_dossiers():
        return _repondre(lambda: {"dossiers": sd.te.dossiers(_dk(model(_m())), _depot())})

    @app.route("/scripts/drive/envoi")
    def scripts_drive_envoi():
        def faire():
            m = model(_m())
            r = sd.te.etat(_dk(m), sd.SOURCE)
            fini = r["envoi"] and r["envoi"]["etat"] == "fini" and r["envoi"].get("suite")
            return {**r, "rempli": remplir(m) if fini else {}}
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
