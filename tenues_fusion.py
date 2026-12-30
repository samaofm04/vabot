# -*- coding: utf-8 -*-
"""tenues_fusion.py — recoller une tenue que le tri a coupée en plusieurs.

Propriétaire, 30/12/2026 (Lexie, clé `paloma`) : Blanc 4 (23 photos), Blanc 5
(3) et Blanc 6 (18) viennent de LA MÊME livraison du 13/12, mélangées photo
par photo, et c'est une seule tenue blanche. tenues_drive juge une photo à la
fois : la même tenue vue de dos ou de près y devient « Blanc 5 ». Il veut que
ça se règle seul, pour toutes les models.

UNE LIVRAISON = des photos arrivées à moins de ECART_S l'une de l'autre (les
dépôts Drive d'Alicia n'ont pas de vrais numéros de message : l'heure seule
décide). Dans une livraison :

- DEUX TENUES DE MÊME COULEUR, dont l'une est NÉE dans cette livraison, sont
  montrées ensemble à l'IA : « mêmes vêtements ? ». Elles fusionnent si elle
  dit OUI ; « non » ou « incertain » les laisse. La couleur seule ne suffit
  pas : une livraison d'Alicia du 08/10 porte huit tenues blanches
  différentes (pyjama, string, caraco…), celle de Lexie du 17/12 cinq noires
  (veste à boutons dorés, soutien-gorge…). Les photos presque pareilles entre
  deux tenues (tenues_proches) ou alternées photo par photo ne suffisent pas
  non plus : essayé sur le registre du 30/12, « incertain + une de ces
  preuves » fusionnait 52 paires, dont « soutien-gorge en dentelle » dans
  « caraco » chez Emma (même décor, autre tenue). Elles décident seulement
  quelles tenues comparer d'abord.
- UNE PHOTO « AUTRE » entre deux photos de la même tenue, dans le même
  dossier, rejoint cette tenue (AUTRE_SUITE_MAX d'affilée au plus).

FUSIONNER = renommer les copies du Drive à la suite des numéros de la tenue
qui reste (tenues_drive._suivant), et le noter au registre. Rien n'est
supprimé ; une copie qu'il a renommée lui-même n'est pas touchée ; une tenue
dont il a choisi le nom (« Bikini plage ») non plus. La tenue absorbée garde
sa fiche, marquée `dans`, pour que son nom ne serve plus jamais.

L'envoi au vault (tenues_envoi) suit chaque photo par l'id Drive de
l'ORIGINAL : renommer la copie ne change rien à ce qui est parti ou en route.

DEUX PORTES, UNE RÈGLE :
- le passé : `python tenues_fusion.py --essai` calcule les fusions de toutes
  les models SANS RIEN ÉCRIRE et les range dans un plan. Le bot n'applique un
  plan que posé dans data/ avec "ok": true (après son oui), et seulement les
  photos qui n'ont pas bougé depuis.
- la suite : une fois ce plan appliqué, chaque tour du tri repasse sur les
  livraisons arrivées après lui (`fusion_depuis` dans tenues_drive.json).
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

import safe_json
import tenues_drive as td

ECART_S = 1800
AUTRE_SUITE_MAX = 2
#: Tenues plus anciennes comparées à une tenue née dans la livraison.
CANDIDATS_MAX = 3
IMAGES_PAR_TENUE = 4
PLAN = td.BOT_DIR / "data" / "tenues_fusions_plan.json"
FAIT = td.BOT_DIR / "data" / "tenues_fusions_fait.json"
_NUMERO = re.compile(r"^\S+ \d+$")
#: L'appel à l'IA ; None = tenues_drive.demander (les tests en posent un faux).
APPEL: Optional[Callable] = None

CONSIGNE = """Tu compares deux groupes de photos d'une même créatrice, livrées le même jour : le groupe A, puis le groupe B.
Dis si c'est LA MÊME TENUE (les mêmes vêtements).
- « oui » : mêmes vêtements, même si l'angle, la pose, le cadrage, la lumière ou le décor changent, ou si une pièce est hors cadre, ouverte ou retirée sur certaines photos.
- « non » : seulement si tu en es SÛR : un vêtement bien visible est clairement différent (autre coupe, autre motif, autre matière, autre couleur).
- « incertain » : sinon.
raison : en 12 mots au plus, ce qui t'a décidé.
Regarde seulement les vêtements."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["meme", "raison"],
    "properties": {"meme": {"type": "string", "enum": ["oui", "non", "incertain"]},
                   "raison": {"type": "string"}}}


def numerotee(reg: Dict[str, Any], t: str) -> bool:
    """Une tenue nommée par le tri (« Blanc 4 »), pas par lui, et pas absorbée."""
    x = reg.get("tenues", {}).get(t) or {}
    return bool(_NUMERO.match(t or "")) and x.get("couleur") not in (None, "", "aucune") and not x.get("dans")


def _moment(s: Dict[str, Any]) -> tuple:
    return tuple(s.get("quand") or (0, 0))


def livraisons(src: Dict[str, Dict[str, Any]]) -> List[List[str]]:
    """Les photos copiées, en paquets arrivés à moins de ECART_S l'un de
    l'autre, du plus ancien au plus récent."""
    ids = sorted((i for i, s in src.items() if s.get("nom") and s.get("quand") and s.get("tenue")),
                 key=lambda i: (_moment(src[i]), i))
    out: List[List[str]] = []
    for i in ids:
        if out and src[i]["quand"][0] - src[out[-1][-1]]["quand"][0] <= ECART_S:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def prevoir(reg: Dict[str, Any], comparer: Callable[[str, str, List[str], List[str]], Dict[str, str]],
            depuis: float = 0) -> Dict[str, Any]:
    """Ce qu'il faudrait changer, SANS RIEN ÉCRIRE : {"fusions": [...],
    "photos": {id: {"de", "nom", "vers"}}}. `comparer(a, b, photos_a,
    photos_b)` répond {"meme": oui|non|incertain, "raison"}. Seules les
    livraisons dont une photo est arrivée après `depuis` sont relues."""
    src = reg.get("sources") or {}
    dans: Dict[str, str] = {}

    def fin(t: str) -> str:
        vues = set()
        while t not in vues:
            vues.add(t)
            n = dans.get(t) or (reg.get("tenues", {}).get(t) or {}).get("dans")
            if not n:
                return t
            t = n
        return t

    paquets = livraisons(src)
    naissance: Dict[str, tuple] = {}
    for p in paquets:
        for i in p:
            naissance.setdefault(src[i]["tenue"], _moment(src[i]))
    fusions: List[Dict[str, Any]] = []
    retour: Dict[str, str] = {}
    for p in paquets:
        if src[p[-1]]["quand"][0] < depuis:
            continue
        debut = _moment(src[p[0]])
        # --- les tenues de même couleur
        couleurs: Dict[str, Dict[str, List[str]]] = {}
        for i in p:
            t = fin(src[i]["tenue"])
            if numerotee(reg, t):
                couleurs.setdefault(reg["tenues"][t]["couleur"], {}).setdefault(t, []).append(i)
        for c, ici in couleurs.items():
            for b in sorted(ici, key=lambda t: naissance.get(t, debut)):
                if naissance.get(b, debut) < debut or fin(b) != b:
                    continue
                cands = [a for a in ici if fin(a) == a and a != b and naissance.get(a, debut) < naissance.get(b, debut)]
                preuves = {a: _preuves(src, p, fin, a, b) for a in cands}
                cands.sort(key=lambda a: (-bool(preuves[a]["proches"]) - preuves[a]["melange"], -len(ici[a])))
                for a in cands[:CANDIDATS_MAX]:
                    autres = sorted((i for i, s in src.items() if s.get("nom") and fin(s.get("tenue")) == a
                                     and i not in ici[a]), key=lambda i: _moment(src[i]), reverse=True)
                    rep = comparer(a, b, ici[a], ici[b], autres)
                    if rep.get("meme") != "oui":
                        continue
                    dans[b] = a
                    ici[a] += ici.pop(b, [])
                    ici[b] = []
                    fusions.append({"de": b, "vers": a, "livraison": src[p[0]].get("recu") or "",
                                    "photos": sum(1 for s in src.values() if s.get("nom") and s.get("tenue") == b),
                                    "ia": rep.get("meme"), "raison": str(rep.get("raison") or "")[:120], **preuves[a]})
                    break
        # --- les « Autre » entre deux photos de la même tenue
        for cat in dict.fromkeys(src[i]["cat"] for i in p):
            suite = [i for i in p if src[i]["cat"] == cat]
            k = 0
            while k < len(suite):
                if src[suite[k]]["tenue"] != td.AUTRE:
                    k += 1
                    continue
                j = k
                while j < len(suite) and src[suite[j]]["tenue"] == td.AUTRE:
                    j += 1
                avant = fin(src[suite[k - 1]]["tenue"]) if k else ""
                apres = fin(src[suite[j]]["tenue"]) if j < len(suite) else ""
                if avant and avant == apres and avant not in (td.AUTRE, td.SANS_TENUE) and j - k <= AUTRE_SUITE_MAX:
                    for i in suite[k:j]:
                        retour[i] = avant
                k = j
    photos: Dict[str, Dict[str, str]] = {}
    for i, s in src.items():
        if not s.get("nom") or s.get("garde") or s.get("main"):
            continue
        vers = retour.get(i) or fin(s.get("tenue") or "")
        if retour.get(i):
            vers = fin(vers)
        if vers and vers != s.get("tenue"):
            photos[i] = {"de": s["tenue"], "nom": s["nom"], "vers": vers}
    for f in fusions:
        f["vers"] = fin(f["vers"])
    return {"fusions": fusions, "photos": photos}


def _preuves(src, p, fin, a: str, b: str) -> Dict[str, Any]:
    """Ce que les photos disent sans l'IA : paires presque pareilles entre a
    et b, et a / b alternées photo par photo dans un même dossier."""
    paires = set()
    for i, s in src.items():
        t = fin(s.get("tenue")) if s.get("nom") else ""
        if t in (a, b):
            paires |= {frozenset((i, j)) for j in s.get("proches") or []
                       if j in src and fin(src[j].get("tenue")) == (b if t == a else a)}
    proches = len(paires)
    melange = False
    for cat in dict.fromkeys(src[i]["cat"] for i in p):
        l = [fin(src[i]["tenue"]) for i in p if src[i]["cat"] == cat and fin(src[i]["tenue"]) in (a, b)]
        if sum(1 for x, y in zip(l, l[1:]) if x != y) >= 2:
            melange = True
    return {"proches": proches, "melange": melange}


# ------------------------------------------------------------- l'IA --

def comparateur(sess, cle: str, appel: Callable = None, decisions: Optional[Dict[str, Any]] = None,
                compter: bool = True) -> Callable:
    """comparer() pour prevoir(), par l'IA, une fois par paire : `decisions`
    garde les réponses (au registre, `comparaisons`). Les images viennent
    des miniatures de Google ; personne ne les regarde."""
    appel = appel or APPEL or (lambda contenu, k: td.demander(contenu, k, CONSIGNE, SCHEMA))
    decisions = {} if decisions is None else decisions
    vues: Dict[str, bytes] = {}

    def images(ids: List[str]) -> List[Dict[str, Any]]:
        out = []
        for i in ids:
            if len(out) >= IMAGES_PAR_TENUE:
                break
            try:
                if i not in vues:
                    vues[i] = td._miniature(sess, td._infos(sess, i), 384)
                out.append(td._image(vues[i]))
            except Exception as e:                                # noqa: BLE001
                print(f"[tenues] image de comparaison illisible : {type(e).__name__}", flush=True)
        return out

    def comparer(a: str, b: str, pa: List[str], pb: List[str], ailleurs: List[str] = ()) -> Dict[str, str]:
        cle_paire = f"{a}|{b}"
        if cle_paire in decisions:
            return decisions[cle_paire]
        # A née plus tôt : la moitié de ses images vient d'AILLEURS. Le 22/12,
        # les 4 photos « Noir 6 » de la livraison ressemblaient à Noir 10, pas
        # celles du 21/12 qui avaient fait Noir 6 : sans elles, l'IA disait oui.
        n = IMAGES_PAR_TENUE // 2 if ailleurs else IMAGES_PAR_TENUE
        ici, loin = _etales(list(pa), n), _etales(list(ailleurs), IMAGES_PAR_TENUE - n)
        ia = images(ici[:n] + loin[:IMAGES_PAR_TENUE - n] + ici[n:] + loin[IMAGES_PAR_TENUE - n:])
        ib = images(_etales(pb))
        if not ia or not ib:
            return {"meme": "incertain", "raison": "images illisibles"}
        if compter:
            td._compter_appel()
        try:
            rep = appel([{"type": "text", "text": "Groupe A :"}, *ia, {"type": "text", "text": "Groupe B :"}, *ib], cle)
            if rep.get("meme") not in ("oui", "non", "incertain"):
                raise ValueError("réponse hors sujet")
        except td.Panne:
            raise
        except Exception as e:                                    # noqa: BLE001
            print(f"[tenues] comparaison {a} / {b} : {type(e).__name__} {e}"[:200], flush=True)
            return {"meme": "incertain", "raison": "comparaison ratée"}
        decisions[cle_paire] = {"meme": rep["meme"], "raison": str(rep.get("raison") or "")[:120]}
        return decisions[cle_paire]
    comparer.decisions = decisions
    return comparer


def _etales(ids: List[str], n: int = IMAGES_PAR_TENUE) -> List[str]:
    """n photos prises dans toute la série, pas les n premières ; les autres
    suivent, au cas où une image serait illisible."""
    if len(ids) <= n:
        return list(ids)
    pas = len(ids) / n
    choix = [ids[int(k * pas)] for k in range(n)]
    return choix + [i for i in ids if i not in choix]


# --------------------------------------------------------- appliquer --

def appliquer(sess, reg: Dict[str, Any], prevu: Dict[str, Any], noms: List[str],
              ecrire: Callable[[], None]) -> Dict[str, Any]:
    """Renomme les copies, dans l'ordre de livraison, et tient le registre.
    Une photo qui n'est plus comme le plan l'a vue (il l'a renommée, le tri
    l'a reprise) est laissée. `ecrire` est appelé après chaque copie : une
    coupure ne perd rien, _relire reprend un nom déjà changé dans le Drive."""
    src = reg["sources"]
    bilan: Counter = Counter()
    for i in sorted(prevu["photos"], key=lambda i: _moment(src.get(i) or {})):
        x, s = prevu["photos"][i], src.get(i)
        if not s or s.get("tenue") != x["de"] or s.get("nom") != x["nom"]:
            bilan["changée depuis"] += 1
            continue
        ext = s["nom"].rsplit(".", 1)[-1] if "." in s["nom"] else "jpg"
        neuf = f"{x['vers']} - {s['cat']} {td._suivant(reg, noms, x['vers'], s['cat']):02d}.{ext}"
        if s.get("copie"):
            r = sess.get(f"{td.API}/{s['copie']}", params={"fields": "id,name"}, timeout=60)
            if r.status_code == 404:
                bilan["copie absente du Drive"] += 1
            else:
                td.gdrive_sync._ok(r, "lecture d'une copie")
                if r.json().get("name") != s["nom"]:
                    s["garde"] = True               # son nom à lui : on n'y revient plus
                    bilan["renommée par lui, laissée"] += 1
                    ecrire()
                    continue

                def _faire(c=s["copie"], n=neuf):
                    q = sess.patch(f"{td.API}/{c}", params={"fields": "id"}, json={"name": n}, timeout=60)
                    td.gdrive_sync._ok(q, f"renommage en « {n} »")
                td.gdrive_sync._avec_reprise(_faire)
                bilan["renommées"] += 1
        s.setdefault("avant", []).append(s["nom"])
        s["tenue"], s["nom"] = x["vers"], neuf
        noms.append(neuf)
        ecrire()
    journal = reg.setdefault("fusions", [])
    for f in prevu["fusions"]:
        fiche = reg["tenues"].get(f["de"])
        if fiche is not None and not fiche.get("dans"):
            fiche["dans"] = f["vers"]
            journal.append({"quand": int(time.time()), **f})
            print(f"[tenues] fusion : {f['de']} dans {f['vers']} ({f['photos']} photos, IA {f['ia']})", flush=True)
    ecrire()
    return dict(bilan)


def _sur_le_drive(sess, model: str, reg: Dict[str, Any], tout: Dict[str, Any], prevu: Dict[str, Any]) -> Dict[str, Any]:
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    _d, noms = td.dossiers_de(sess, cfg["dossier"], model, reg)
    return appliquer(sess, reg, prevu, noms, lambda: td._ecrire_registre(tout))


def plan_valide(sess) -> Optional[Dict[str, Any]]:
    """Applique le plan qu'il a validé (PLAN avec "ok": true), une seule fois.
    Appelé par le fil du tri : personne d'autre n'écrit le registre."""
    plan = safe_json.load(PLAN, default=None)
    if not isinstance(plan, dict) or plan.get("ok") is not True:
        return None
    tout = td._lire_registre()
    fait: Dict[str, Any] = {"quand": int(time.time()), "models": {}}
    for model, prevu in (plan.get("models") or {}).items():
        reg = tout.get(model)
        if not reg or not (prevu.get("photos") or prevu.get("fusions")):
            continue
        reg.setdefault("comparaisons", {}).update(prevu.get("comparaisons") or {})
        bilan = _sur_le_drive(sess, model, reg, tout, prevu)
        fait["models"][model] = {"fusions": [(f["de"], f["vers"], f["photos"]) for f in prevu["fusions"]], "fichiers": bilan}
        print(f"[tenues] plan de fusion {model} : {bilan}", flush=True)
    td._ecrire_registre(tout)
    safe_json.write(FAIT, fait)
    PLAN.rename(PLAN.with_name(f"{PLAN.stem}.fait-{time.strftime('%Y%m%d-%H%M%S')}.json"))
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    cfg["fusion_depuis"] = int(plan.get("cree") or time.time())
    # la suite automatique, pour les models de ce plan seulement : le 30/12 il
    # veut voir Lexie d'abord (« si ça marche pour elle, on checkera les autres »)
    cfg["fusion_models"] = sorted(set(cfg.get("fusion_models") or []) | set(plan.get("models") or {}))
    safe_json.write(td.CONFIG, cfg)
    return fait


def revoir(sess, model: str, cle: str, appel: Callable = None) -> Dict[str, Any]:
    """Après un tour du tri : les livraisons arrivées depuis le plan validé.
    Sans `fusion_depuis`, rien : la première fois passe par son oui ; une
    model absente de `fusion_models` (aucun plan validé pour elle) non plus."""
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    depuis = cfg.get("fusion_depuis")
    if not depuis or not cfg.get("dossier") or model not in (cfg.get("fusion_models") or []):
        return {}
    tout = td._lire_registre()
    reg = tout.get(model)
    if not reg:
        return {}
    deja = len(reg.setdefault("comparaisons", {}))
    prevu = prevoir(reg, comparateur(sess, cle, appel, reg["comparaisons"]), depuis)
    if not prevu["photos"] and not prevu["fusions"]:
        if len(reg["comparaisons"]) != deja:
            td._ecrire_registre(tout)      # les réponses de l'IA, pour ne pas reposer la question
        return {}
    return _sur_le_drive(sess, model, reg, tout, prevu)


# ---------------------------------------------------- à la main, du site --
#
# Propriétaire, 30/12/2026 : « il peut pas y avoir une espèce de toggle, je
# peux déplacer les photos » : ce que le tri ou la fusion ont mal rangé, il le
# corrige depuis l'écran Tenues. Même renommage que la fusion, rien de jeté.
#
# LE SITE N'ÉCRIT PAS LE REGISTRE : le fil du tri le garde en main pendant tout
# un tour, il effacerait ce qu'une page aurait écrit entre-temps. La page pose
# sa demande dans DEPLACEMENTS et réveille le fil (REVEIL), qui l'applique
# avant son tour.

DEPLACEMENTS = td.BOT_DIR / "data" / "tenues_deplacements.json"
NOUVELLE = "+"
_FILE = threading.Lock()
REVEIL = threading.Event()
FAITS_GARDES = 50


def cibles(reg: Dict[str, Any]) -> List[str]:
    """Où une photo peut aller : les tenues qui ont des photos, pas les
    absorbées, puis « Autre » et « Sans tenue »."""
    fiches = reg.get("tenues") or {}
    l = {s.get("tenue") for s in (reg.get("sources") or {}).values() if s.get("nom") and s.get("tenue")}
    l = [t for t in l if not (fiches.get(t) or {}).get("dans") and t not in (td.AUTRE, td.SANS_TENUE)]
    cle = lambda x: [int(k) if k.isdigit() else k.lower() for k in re.split(r"(\d+)", x)]
    return sorted(l, key=cle) + [td.AUTRE, td.SANS_TENUE]


def demander_deplacement(model: str, photos: List[str], vers: str, par: str = "") -> str:
    """Côté site : met la demande en file, réveille le tri. Refuse (ValueError,
    dite telle quelle) ce qui ne peut pas marcher."""
    reg = td._lire_registre().get(model) or {}
    src = reg.get("sources") or {}
    photos = list(dict.fromkeys(str(i) for i in photos))
    if not photos:
        raise ValueError("Aucune photo cochée.")
    if len(photos) > 500:
        raise ValueError("500 photos au plus d'un coup.")
    if any(not (src.get(i) or {}).get("nom") for i in photos):
        raise ValueError("Une des photos n'est plus dans l'écran. Recharge la page.")
    if vers != NOUVELLE and vers not in cibles(reg):
        raise ValueError("Cette tenue n'existe plus. Recharge la page.")
    if vers != NOUVELLE and all(src[i].get("tenue") == vers for i in photos):
        raise ValueError(f"Elles sont déjà dans « {vers} ».")
    import uuid
    d = {"id": uuid.uuid4().hex[:12], "model": model, "photos": photos, "vers": vers, "par": par, "quand": int(time.time())}
    with _FILE:
        f = safe_json.load(DEPLACEMENTS, default={}) or {}
        f.setdefault("file", []).append(d)
        f.setdefault("faits", {})
        if not safe_json.write(DEPLACEMENTS, f):
            raise ValueError("Demande impossible à enregistrer.")
    REVEIL.set()
    return d["id"]


def resultat(demande: str) -> Optional[Dict[str, Any]]:
    """Ce que le tri a fait d'une demande ; None tant qu'elle attend."""
    return ((safe_json.load(DEPLACEMENTS, default={}) or {}).get("faits") or {}).get(demande)


def _nouvelle_tenue(reg: Dict[str, Any], photos: List[str]) -> str:
    """« Couleur N » libre, de la couleur de la tenue d'où viennent les photos."""
    src = reg["sources"]
    couleur = next((reg["tenues"].get(src[i].get("tenue"), {}).get("couleur") for i in photos
                    if reg["tenues"].get(src[i].get("tenue"), {}).get("couleur") not in (None, "", "aucune")), "") or "multicolore"
    pris, k = {td._cle(t) for t in reg["tenues"]}, 1
    while td._cle(f"{couleur} {k}") in pris:
        k += 1
    nom = f"{couleur.capitalize()} {k}"
    reg["tenues"][nom] = {"couleur": couleur, "nom": "séparée à la main"}
    return nom


def deplacements(sess) -> List[Dict[str, Any]]:
    """Côté tri : applique les demandes en file, dans l'ordre."""
    with _FILE:
        f = safe_json.load(DEPLACEMENTS, default={}) or {}
        file = list(f.get("file") or [])
    if not file:
        return []
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    out = []
    for d in file:
        try:
            tout = td._lire_registre()
            reg = tout.get(d["model"]) or {}
            src = reg.get("sources") or {}
            ids = [i for i in d["photos"] if (src.get(i) or {}).get("nom")]
            vers = _nouvelle_tenue(reg, ids) if d["vers"] == NOUVELLE else d["vers"]
            prevu = {"fusions": [], "photos": {i: {"de": src[i]["tenue"], "nom": src[i]["nom"], "vers": vers}
                                                for i in ids if src[i].get("tenue") != vers}}
            _d, noms = td.dossiers_de(sess, cfg["dossier"], d["model"], reg)
            bilan = appliquer(sess, reg, prevu, noms, lambda: td._ecrire_registre(tout))
            for i in prevu["photos"]:
                if src[i].get("tenue") == vers:
                    src[i]["main"] = True       # la fusion automatique ne la reprend plus
            reg.setdefault("deplacements", []).append({"quand": int(time.time()), "par": d.get("par", ""),
                                                       "vers": vers, "photos": len(prevu["photos"]), **bilan})
            td._ecrire_registre(tout)
            r = {"ok": True, "vers": vers, **bilan}
            print(f"[tenues] {d['model']} : {len(prevu['photos'])} photos déplacées vers {vers} par {d.get('par') or '?'} ({bilan})", flush=True)
        except Exception as e:                                    # noqa: BLE001
            print(f"[tenues] déplacement {d.get('id')} : {type(e).__name__} {e}"[:200], flush=True)
            r = {"ok": False, "erreur": f"Le Drive n'a pas suivi ({type(e).__name__})."}
        with _FILE:
            f = safe_json.load(DEPLACEMENTS, default={}) or {}
            f["file"] = [x for x in f.get("file") or [] if x.get("id") != d["id"]]
            f.setdefault("faits", {})[d["id"]] = r
            f["faits"] = dict(list(f["faits"].items())[-FAITS_GARDES:])
            safe_json.write(DEPLACEMENTS, f)
        out.append(r)
    return out


# ------------------------------------------------------------ l'essai --

def resume(plan: Dict[str, Any]) -> str:
    """Les fusions prévues, noms et nombres seulement."""
    lignes = []
    for model, p in plan["models"].items():
        fus, ph = p["fusions"], p["photos"]
        autres = sum(1 for x in ph.values() if x["de"] == td.AUTRE)
        if not fus and not autres:
            lignes.append(f"{model} : rien")
            continue
        lignes.append(f"{model} : {len(fus)} fusions, {autres} « Autre » repris")
        for f in fus:
            pr = "photos presque pareilles" if f["proches"] else ("alternées" if f["melange"] else "")
            qui = "confirmé par lui" if "propriétaire" in f.get("raison", "") else f"IA {f['ia']}"
            lignes.append(f"  {f['de']} ({f['photos']}) → {f['vers']} · livraison {f['livraison']} · {qui}"
                          + (f" + {pr}" if pr else ""))
        refus = [k for k, v in p["comparaisons"].items() if v["meme"] != "oui"]
        if refus:
            lignes.append(f"  laissées séparées : {len(refus)} paires")
    return "\n".join(lignes)


def essai(sortie: str, models: Optional[List[str]] = None) -> Dict[str, Any]:
    """Toutes les fusions du passé, SANS RIEN ÉCRIRE dans data/ ni le Drive :
    le plan va dans `sortie`."""
    import os
    cle = os.environ.get("ANTHROPIC_API_KEY", "")
    sess = td.gdrive_sync._session()
    tout = td._lire_registre()
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    plan = {"cree": int(time.time()), "ok": False, "models": {}}
    for model in models or cfg.get("models") or list(tout):
        reg = tout.get(model) or {"sources": {}, "tenues": {}}
        comp = comparateur(sess, cle, decisions=dict(reg.get("comparaisons") or {}), compter=False)
        prevu = prevoir(reg, comp)
        plan["models"][model] = {**prevu, "comparaisons": comp.decisions}
        print(f"[essai] {model} : {len(prevu['fusions'])} fusions, {len(prevu['photos'])} fichiers", flush=True)
    with open(sortie, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    return plan


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--essai":
        print(resume(essai(sys.argv[2], sys.argv[3:] or None)))
    else:
        print("usage : python tenues_fusion.py --essai <plan.json> [model…]")
