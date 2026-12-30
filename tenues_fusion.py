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
    # séparées par vêtement (verifier) : jamais recollées
    separees = {frozenset(x) for x in reg.get("separees") or [] if len(x) == 2}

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
                cands = [a for a in ici if fin(a) == a and a != b and naissance.get(a, debut) < naissance.get(b, debut)
                         and frozenset((a, b)) not in separees]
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
    # les tenues coupées par vêtement (par_vetement) : créées ou rendues
    # AVANT d'y mettre des photos ; un nom pris entre-temps → ces photos restent
    refus = set()
    for nom, fiche in (prevu.get("nouvelles") or {}).items():
        if td._cle(nom) in {td._cle(x) for x in reg["tenues"]}:
            refus.add(nom)
            bilan["tenue nouvelle déjà prise"] += 1
        else:
            reg["tenues"][nom] = dict(fiche)
    for nom in prevu.get("reprises") or []:
        if (reg["tenues"].get(nom) or {}).get("dans"):
            reg["tenues"][nom].pop("dans")
            print(f"[tenues] {nom} revient, séparée par vêtement", flush=True)
        else:
            refus.add(nom)
    if prevu.get("separees"):
        deja = reg.setdefault("separees", [])
        deja += [x for x in prevu["separees"] if x not in deja and x[1] not in refus]
    reg.setdefault("verifiees", {}).update(prevu.get("verifiees") or {})
    pris = {s.get("nom") for s in src.values()} | set(noms)
    # les anciens noms rendus sont réservés d'abord : une photo « Autre » qui
    # rejoint Blanc 6 ne prend pas « Blanc 6 - Stories 01 » à sa vraie photo
    anciens = [x["ancien"] for x in prevu["photos"].values() if x.get("ancien") and x["ancien"] not in pris]
    for i in sorted(prevu["photos"], key=lambda i: _moment(src.get(i) or {})):
        x, s = prevu["photos"][i], src.get(i)
        if not s or s.get("tenue") != x["de"] or s.get("nom") != x["nom"] or x["vers"] in refus:
            bilan["changée depuis"] += 1
            continue
        ext = s["nom"].rsplit(".", 1)[-1] if "." in s["nom"] else "jpg"
        neuf = f"{x['vers']} - {s['cat']} {td._suivant(reg, noms + anciens, x['vers'], s['cat']):02d}.{ext}"
        if x.get("ancien") and x["ancien"] not in pris:
            neuf = x["ancien"]                  # « remise exactement comme avant »
        pris.add(neuf)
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
        s.pop("rang", None)                     # sa place était dans l'autre tenue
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
        if not reg or not any(prevu.get(k) for k in ("photos", "fusions", "nouvelles", "reprises", "verifiees")):
            continue
        reg.setdefault("comparaisons", {}).update(prevu.get("comparaisons") or {})
        bilan = _sur_le_drive(sess, model, reg, tout, prevu)
        fait["models"][model] = {"fusions": [(f["de"], f["vers"], f["photos"]) for f in prevu["fusions"]],
                                 "separees": prevu.get("separees") or [], "fichiers": bilan}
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


# ------------------------------------------------------ par vêtement --
#
# Propriétaire, 30/12/2026, sur Blanc 4 de Lexie (46 photos après la fusion) :
# « pour le blanc, ça a tout pris … c'est clairement à deux. Les photos ont été
# prises le même jour, mais c'est pas la même tenue. » Le même jour ne prouve
# rien. Une livraison ENTIÈRE est montrée d'un coup à l'IA, qui la regroupe
# par vêtement du haut, DEUX FOIS : seul ce que les deux passages séparent est
# séparé. Sonnet, pas Haiku : sur les 46 photos de Blanc 4, Haiku coupait sa
# réponse. Mesuré sur les cinq livraisons de Lexie le 30/12 : les deux
# passages donnaient les mêmes groupes.
#
# Ce qu'on en fait, et rien d'autre :
# - COUPER une tenue du tri : une partie d'au moins COUPE_MIN de ses photos,
#   avec un autre haut, devient sa propre tenue. Si ce sont les photos d'une
#   tenue qu'une fusion avait absorbée, c'est elle qui revient, avec ses
#   anciens noms (Blanc 6 de Lexie : son haut smocké, pas le monokini).
# - « AUTRE » : une photo que les deux passages mettent dans un groupe
#   rejoint la tenue de ce groupe (celle de son dossier s'il y en a deux) ;
#   AUTRES_MIN « Autre » seuls dans un groupe deviennent une tenue.
# - AUCUNE fusion : elles restent à prevoir(). Le 22/12, l'IA mettait Noir 5
#   et Noir 6 de Lexie dans un même groupe ; il les a validées telles quelles.

VERIF_MODELE = "claude-sonnet-5-6"
VERIF_COTE = 384
#: Au-delà, la livraison n'est pas relue (dit au journal) : un appel de plus
#: de 90 images devient lent et cher pour un gain incertain.
VERIF_MAX = 90
COUPE_MIN = 3
AUTRES_MIN = 2

VERIF_CONSIGNE = """Tu ranges les photos d'une créatrice livrées ensemble (souvent le même jour). Elle a pu porter plusieurs tenues, parfois de même couleur.
Regroupe les photos par VÊTEMENT DU HAUT (ou robe) identique : même couleur, même coupe, même encolure, mêmes bretelles ou manches, même matière, mêmes détails (volants, smocks, anneau, lacets, nœuds, motif), et même façon de le porter. Le bas, la pose, le lieu et les bijoux ne comptent pas.
Deux hauts de même couleur mais de coupe différente (dos nu / épaules dénudées, bandeau / bretelles, crop / long) sont deux groupes.
Si le haut ne se voit pas assez pour le reconnaître (hors cadre, caché, flou, gros plan sur autre chose, pas de vêtement), mets la photo dans « incertaines ».
Chaque photo apparaît une seule fois. Décris chaque groupe en 4 à 10 mots, couleur comprise."""

VERIF_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["groupes", "incertaines"],
    "properties": {
        "groupes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["haut", "photos"],
            "properties": {"haut": {"type": "string"}, "photos": {"type": "array", "items": {"type": "integer"}}}}},
        "incertaines": {"type": "array", "items": {"type": "integer"}}}}


def accord(reps: List[Dict[str, Any]], n: int) -> List[Dict[str, Any]]:
    """Les groupes sur lesquels les passages s'accordent : deux photos mises
    ensemble par UN passage restent ensemble ; une photo incertaine (ou
    oubliée) dans un passage reste hors groupe. [{"photos": [k…], "haut"}],
    k comptés depuis 0."""
    par = list(range(n))

    def f(x: int) -> int:
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    hors, haut = set(), {}
    for r in reps:
        vues = set()
        for g in r.get("groupes") or []:
            ks = [k - 1 for k in g.get("photos") or [] if isinstance(k, int) and 0 < k <= n]
            vues |= set(ks)
            for k in ks:
                haut.setdefault(k, str(g.get("haut") or "")[:80])
            for k in ks[1:]:
                par[f(k)] = f(ks[0])
        hors |= {k - 1 for k in r.get("incertaines") or [] if isinstance(k, int) and 0 < k <= n}
        hors |= set(range(n)) - vues
    groupes: Dict[int, List[int]] = {}
    for k in range(n):
        if k not in hors:
            groupes.setdefault(f(k), []).append(k)
    return [{"photos": g, "haut": haut.get(g[0], "")} for g in groupes.values()]


def _couleur_dite(haut: str) -> str:
    mots = set(re.findall(r"[a-z]+", td._cle(haut)))
    return next((c for c in td.COULEURS if c != "aucune" and c in mots), "")


def _libre(reg: Dict[str, Any], couleur: str, reserves: set) -> str:
    k = 1
    while td._cle(f"{couleur} {k}") in reserves | {td._cle(x) for x in reg["tenues"]}:
        k += 1
    return f"{couleur.capitalize()} {k}"


def decider(reg: Dict[str, Any], ids: List[str], groupes: List[Dict[str, Any]],
            reserves: Optional[set] = None) -> Dict[str, Any]:
    """Pur : ce qu'il faut changer dans une livraison d'après ses groupes
    (accord()). {"photos", "nouvelles", "reprises", "separees"}."""
    src, fiches = reg["sources"], reg["tenues"]
    reserves = set() if reserves is None else reserves
    tenue = lambda i: td.tenue_finale(reg, src[i].get("tenue") or td.AUTRE)
    libre = lambda i: src[i].get("nom") and not (src[i].get("garde") or src[i].get("main"))
    vers: Dict[str, str] = {}
    nouvelles: Dict[str, Dict[str, str]] = {}
    reprises: List[str] = []
    separees: List[List[str]] = []

    def ancienne(T: str, ks: List[int]) -> str:
        """La tenue absorbée par T dont ces photos sont la plupart des photos."""
        mieux, n_mieux = "", 0
        for x, fx in fiches.items():
            if not fx.get("dans") or x == T or td.tenue_finale(reg, x) != T or x in reprises:
                continue
            a = lambda i: any(str(v).startswith(f"{x} - ") for v in src[i].get("avant") or [])
            ici = sum(1 for k in ks if a(ids[k]))
            tout = sum(1 for i in src if a(i))
            if ici * 2 > tout and ici > n_mieux:
                mieux, n_mieux = x, ici
        return mieux

    def nouvelle(couleur: str, haut: str) -> str:
        nom = _libre(reg, couleur, reserves)
        reserves.add(td._cle(nom))
        nouvelles[nom] = {"couleur": couleur, "nom": haut or "séparée par vêtement"}
        return nom

    # 1. couper
    for T in dict.fromkeys(tenue(ids[k]) for g in groupes for k in g["photos"]):
        if not numerotee(reg, T):
            continue
        parts = [(g, [k for k in g["photos"] if tenue(ids[k]) == T]) for g in groupes]
        parts = sorted((x for x in parts if x[1]), key=lambda x: -len(x[1]))
        for g, ks in parts[1:]:
            if len(ks) < COUPE_MIN:
                continue
            nom = ancienne(T, ks)
            if nom:
                reprises.append(nom)
            else:
                nom = nouvelle(fiches[T].get("couleur") or "multicolore", g["haut"])
            separees.append([T, nom])
            for k in ks:
                if libre(ids[k]):
                    vers[ids[k]] = nom
    # 2. les « Autre »
    apres = lambda i: vers.get(i) or tenue(i)
    for g in groupes:
        autres = [ids[k] for k in g["photos"] if tenue(ids[k]) == td.AUTRE and libre(ids[k])]
        if not autres:
            continue
        connues = [ids[k] for k in g["photos"] if apres(ids[k]) not in (td.AUTRE, td.SANS_TENUE)]
        if not connues:
            c = _couleur_dite(g["haut"])
            if len(autres) >= AUTRES_MIN and c:
                nom = nouvelle(c, g["haut"])
                for i in autres:
                    vers[i] = nom
            continue
        tout = Counter(apres(i) for i in connues).most_common()
        for i in autres:
            meme = Counter(apres(j) for j in connues if src[j].get("cat") == src[i].get("cat")).most_common()
            for l in (meme, tout):
                if l and (len(l) == 1 or l[0][1] > l[1][1]):
                    vers[i] = l[0][0]
                    break
    # 3. les photos hors groupe (incertaines) suivent leur dossier. Lexie, 13/12 :
    # une Stories du haut smocké restait seule dans Blanc 4 quand toutes les
    # autres Stories de Blanc 4 partaient dans Blanc 6 ; le 22/12, un « Autre »
    # au milieu des Push de Noir 5 restait « Autre ».
    groupees = {ids[k] for g in groupes for k in g["photos"]}
    for cat in dict.fromkeys(src[i].get("cat") for i in ids):
        suite = [i for i in ids if src[i].get("cat") == cat]
        for i in suite:
            if i in groupees or i in vers or not libre(i):
                continue
            T = tenue(i)
            if numerotee(reg, T):
                ou = {vers.get(j, T) for j in suite if j != i and tenue(j) == T}
                if len(ou) == 1 and T not in ou:
                    vers[i] = ou.pop()
        k = 0
        while k < len(suite):           # « Autre » entre deux photos de la même tenue, comme prevoir()
            if apres(suite[k]) != td.AUTRE:
                k += 1
                continue
            j = k
            while j < len(suite) and apres(suite[j]) == td.AUTRE:
                j += 1
            a = apres(suite[k - 1]) if k else ""
            b = apres(suite[j]) if j < len(suite) else ""
            if a and a == b and a not in (td.AUTRE, td.SANS_TENUE) and j - k <= AUTRE_SUITE_MAX:
                for i in suite[k:j]:
                    if libre(i):
                        vers[i] = a
            k = j
    photos = {i: {"de": src[i]["tenue"], "nom": src[i]["nom"], "vers": v} for i, v in vers.items()
              if v != src[i].get("tenue")}
    for i, x in photos.items():
        if x["vers"] in reprises:            # son ancien nom, s'il était à elle
            vieux = [v for v in src[i].get("avant") or [] if str(v).startswith(f"{x['vers']} - ")]
            if vieux:
                x["ancien"] = vieux[-1]
    return {"fusions": [], "photos": photos, "nouvelles": nouvelles, "reprises": reprises, "separees": separees}


def relire_livraison(sess, cle: str, reg: Dict[str, Any], ids: List[str], appel: Callable = None,
                     compter: bool = True) -> List[Dict[str, Any]]:
    """Les deux passages de l'IA sur une livraison ; [] si elle n'a pas pu être lue."""
    appel = appel or APPEL or (lambda contenu, k: td.demander(contenu, k, VERIF_CONSIGNE, VERIF_SCHEMA,
                                                               VERIF_MODELE, 4000))
    contenu: List[Dict[str, Any]] = []
    for n, i in enumerate(ids, 1):
        try:
            contenu += [{"type": "text", "text": f"Photo {n} :"},
                        td._image(td._miniature(sess, td._infos(sess, i), VERIF_COTE))]
        except Exception as e:                                    # noqa: BLE001
            print(f"[tenues] relecture : photo illisible, livraison laissée ({type(e).__name__})", flush=True)
            return []
    reps = []
    for _ in range(2):
        if compter:
            td._compter_appel()
        try:
            reps.append(appel(contenu, cle))
        except td.Panne:
            raise
        except Exception as e:                                    # noqa: BLE001
            print(f"[tenues] relecture : {type(e).__name__} {e}"[:200], flush=True)
            return []
    return reps


def _a_relire(src: Dict[str, Dict[str, Any]], p: List[str]) -> List[str]:
    return [i for i in p if src[i].get("tenue") != td.SANS_TENUE]


def _cle_livraison(p: List[str]) -> str:
    return f"{p[0]}:{len(p)}"


def par_vetement(sess, cle: str, reg: Dict[str, Any], depuis: float = 0, appel: Callable = None,
                 compter: bool = True, avant: float = 0) -> Dict[str, Any]:
    """Toutes les livraisons pas encore relues (arrivées après `depuis`,
    finies avant `avant`) : un seul prevu pour appliquer()."""
    src = reg.get("sources") or {}
    deja = reg.get("verifiees") or {}
    out = {"fusions": [], "photos": {}, "nouvelles": {}, "reprises": [], "separees": [], "verifiees": {}}
    reserves: set = set()
    for p in livraisons(src):
        fin_p = src[p[-1]]["quand"][0]
        if fin_p < depuis or (avant and fin_p > avant) or _cle_livraison(p) in deja:
            continue
        ids = _a_relire(src, p)
        if len(ids) < 3:
            out["verifiees"][_cle_livraison(p)] = "trop petite"
            continue
        if len(ids) > VERIF_MAX:
            print(f"[tenues] relecture : livraison de {len(ids)} photos, laissée (plus de {VERIF_MAX})", flush=True)
            out["verifiees"][_cle_livraison(p)] = "trop grande"
            continue
        reps = relire_livraison(sess, cle, reg, ids, appel, compter)
        if not reps:
            continue                      # au prochain tour
        d = decider(reg, ids, accord(reps, len(ids)), reserves)
        out["photos"].update(d["photos"])
        out["nouvelles"].update(d["nouvelles"])
        out["reprises"] += d["reprises"]
        out["separees"] += d["separees"]
        out["verifiees"][_cle_livraison(p)] = int(time.time())
    return out


def suite_vetements(sess, model: str, cle: str, appel: Callable = None) -> Dict[str, Any]:
    """Après un tour du tri, comme revoir() : les livraisons finies arrivées
    depuis le plan validé, models de `fusion_models` seulement."""
    cfg = safe_json.load(td.CONFIG, default={}) or {}
    depuis = cfg.get("fusion_depuis")
    if not depuis or not cfg.get("dossier") or model not in (cfg.get("fusion_models") or []):
        return {}
    tout = td._lire_registre()
    reg = tout.get(model)
    if not reg:
        return {}
    prevu = par_vetement(sess, cle, reg, depuis, appel, avant=time.time() - ECART_S)
    if not prevu["verifiees"]:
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


def demander_ordre(model: str, photos: List[str], par: str = "") -> str:
    """Côté site : l'ordre qu'il a choisi pour les photos d'UNE tenue (glisser
    dans la tenue), mis en file pour le tri. Rien n'est réordonné d'office :
    seulement quand il déplace une photo (propriétaire, 30/12/2026)."""
    reg = td._lire_registre().get(model) or {}
    src = reg.get("sources") or {}
    photos = list(dict.fromkeys(str(i) for i in photos))
    if len(photos) < 2:
        raise ValueError("Il faut au moins deux photos pour changer l'ordre.")
    if len(photos) > 500:
        raise ValueError("500 photos au plus d'un coup.")
    if any(not (src.get(i) or {}).get("nom") for i in photos):
        raise ValueError("Une des photos n'est plus dans l'écran. Recharge la page.")
    if len({src[i].get("tenue") or td.AUTRE for i in photos}) > 1:
        raise ValueError("Ces photos ne sont plus dans la même tenue. Recharge la page.")
    import uuid
    d = {"id": uuid.uuid4().hex[:12], "model": model, "photos": photos, "ordre": True, "par": par, "quand": int(time.time())}
    with _FILE:
        f = safe_json.load(DEPLACEMENTS, default={}) or {}
        f.setdefault("file", []).append(d)
        f.setdefault("faits", {})
        if not safe_json.write(DEPLACEMENTS, f):
            raise ValueError("Demande impossible à enregistrer.")
    REVEIL.set()
    return d["id"]


def noms_dans_l_ordre(reg: Dict[str, Any], ids: List[str], noms: List[str] = ()) -> Dict[str, str]:
    """{photo: nouveau nom} pour que les numéros suivent l'ordre `ids`, dossier
    par dossier. Les photos échangent LEURS numéros (01, 02, 03, 07, 04, 05 →
    01, 02, 03, 04, 05, 07) : un numéro libéré n'est jamais redonné, comme
    td._suivant, sinon une photo déjà téléchargée sous ce nom serait écrasée
    dans ses téléchargements. Celles qu'il a renommées lui-même (garde) ne
    bougent pas. Une photo sans numéro lisible en prend un neuf."""
    src = reg["sources"]
    t = src[ids[0]].get("tenue") or td.AUTRE
    out: Dict[str, str] = {}
    for cat in dict.fromkeys(src[i]["cat"] for i in ids):
        l = [i for i in ids if src[i]["cat"] == cat and not src[i].get("garde")]
        nums = []
        for i in l:
            m = td._NOM.match(src[i]["nom"])
            if m and m.group(1).strip() == t and m.group(2) == cat:
                nums.append(int(m.group(3)))
        # les noms déjà pris ailleurs : ceux du dossier (Drive) et du registre,
        # moins ceux que ces photos portent maintenant, qu'elles s'échangent
        pris = Counter(list(noms) + [s.get("nom") or "" for k, s in src.items() if k not in l])
        pris.subtract(Counter(src[i]["nom"] for i in l if src[i]["nom"] in noms))
        suite = td._suivant(reg, list(noms), t, cat)
        while len(nums) < len(l):
            nums.append(suite)
            suite += 1
        for i, n in zip(l, sorted(nums)):
            ext = src[i]["nom"].rsplit(".", 1)[-1] if "." in src[i]["nom"] else "jpg"
            neuf = f"{t} - {cat} {n:02d}.{ext}"
            if neuf != src[i]["nom"]:
                if pris[neuf] > 0:
                    raise ValueError(f"« {neuf} » est déjà pris par un autre fichier : rien n'est renommé.")
                out[i] = neuf
    return out


def _ordonner(sess, reg: Dict[str, Any], ids: List[str], noms: List[str], ecrire: Callable[[], None],
              vus: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Applique un ordre choisi : la place (rang) de chaque photo dans sa
    tenue, puis les copies du Drive renommées pour suivre. Les noms du Drive
    sont relus AVANT tout renommage : une copie qu'il a renommée est gardée et
    ne prend part à rien, sinon l'échange des numéros laisserait deux fichiers
    au même nom."""
    src = reg["sources"]
    bilan: Counter = Counter()
    for i in ids:
        s = src[i]
        if s.get("copie") and not s.get("garde"):
            # la liste des dossiers, lue une fois (vus) : une lecture par copie
            # faisait attendre 27 allers-retours au Drive pour une seule photo
            # glissée ; seule une copie sortie des dossiers est relue
            if vus is not None and s["copie"] in vus:
                nom = vus[s["copie"]]
            else:
                r = sess.get(f"{td.API}/{s['copie']}", params={"fields": "id,name"}, timeout=60)
                if r.status_code == 404:
                    bilan["copie absente du Drive"] += 1
                    s["_absente"] = True
                    continue
                td.gdrive_sync._ok(r, "lecture d'une copie")
                nom = r.json().get("name")
            if nom != s["nom"]:
                s["garde"] = True
                bilan["renommée par lui, laissée"] += 1
    for k, i in enumerate(ids):
        src[i]["rang"] = k
    ecrire()
    try:
        neufs = noms_dans_l_ordre(reg, [i for i in ids if not src[i].get("_absente")], noms)
    finally:
        for i in ids:
            src[i].pop("_absente", None)
    for i, neuf in neufs.items():
        s = src[i]
        if s.get("copie"):
            def _faire(c=s["copie"], n=neuf):
                q = sess.patch(f"{td.API}/{c}", params={"fields": "id"}, json={"name": n}, timeout=60)
                td.gdrive_sync._ok(q, f"renommage en « {n} »")
            td.gdrive_sync._avec_reprise(_faire)
        s["nom"] = neuf
        bilan["renommées"] += 1
        ecrire()
    return dict(bilan)


def _deplacer(sess, cfg, d, tout, reg, src, ids) -> Dict[str, Any]:
    """Une demande « vers une autre tenue » (le menu ou le glisser)."""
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
    print(f"[tenues] {d['model']} : {len(prevu['photos'])} photos déplacées vers {vers} par {d.get('par') or '?'} ({bilan})", flush=True)
    # les noms qu'elles portent maintenant : l'écran les montre sans se relire
    return {"ok": True, "vers": vers, **bilan, "noms": {i: src[i]["nom"] for i in prevu["photos"]}}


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
            if d.get("ordre"):
                if len({src[i].get("tenue") for i in ids}) > 1:
                    raise ValueError("plus dans la même tenue")
                vus: Dict[str, str] = {}
                _d, noms = td.dossiers_de(sess, cfg["dossier"], d["model"], reg, vus)
                bilan = _ordonner(sess, reg, ids, noms, lambda: td._ecrire_registre(tout), vus)
                reg.setdefault("deplacements", []).append({"quand": int(time.time()), "par": d.get("par", ""), "ordre": src[ids[0]].get("tenue"),
                                                           "photos": len(ids), **bilan})
                td._ecrire_registre(tout)
                r = {"ok": True, "ordre": True, "vers": src[ids[0]].get("tenue"), **bilan, "noms": {i: src[i]["nom"] for i in ids}}
                print(f"[tenues] {d['model']} : ordre de {src[ids[0]].get('tenue')} choisi par {d.get('par') or '?'} ({bilan})", flush=True)
            else:
                r = _deplacer(sess, cfg, d, tout, reg, src, ids)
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
        coupes = p.get("separees") or []
        if not fus and not autres and not coupes:
            lignes.append(f"{model} : rien")
            continue
        lignes.append(f"{model} : {len(fus)} fusions, {len(coupes)} tenues coupées, {autres} « Autre » repris")
        for a, b in coupes:
            n = sum(1 for x in ph.values() if x["vers"] == b and x["de"] == a)
            quoi = "revient" if b in (p.get("reprises") or []) else "nouvelle : " + (p.get("nouvelles", {}).get(b, {}).get("nom") or "")
            lignes.append(f"  {a} coupée : {n} photos → {b} ({quoi})")
        for v, n in Counter(x["vers"] for x in ph.values() if x["de"] == td.AUTRE).most_common():
            lignes.append(f"  Autre → {v} : {n}")
        for f in fus:
            pr = "photos presque pareilles" if f["proches"] else ("alternées" if f["melange"] else "")
            qui = "confirmé par lui" if "propriétaire" in f.get("raison", "") else f"IA {f['ia']}"
            lignes.append(f"  {f['de']} ({f['photos']}) → {f['vers']} · livraison {f['livraison']} · {qui}"
                          + (f" + {pr}" if pr else ""))
        refus = [k for k, v in (p.get("comparaisons") or {}).items() if v["meme"] != "oui"]
        if refus:
            lignes.append(f"  laissées séparées : {len(refus)} paires")
    return "\n".join(lignes)


def essai_vetements(sortie: str, models: List[str]) -> Dict[str, Any]:
    """Les livraisons passées relues par vêtement, SANS RIEN ÉCRIRE dans data/
    ni le Drive : le plan va dans `sortie`, pour plan_valide() après son oui."""
    import os
    cle = os.environ.get("ANTHROPIC_API_KEY", "")
    sess = td.gdrive_sync._session()
    tout = td._lire_registre()
    plan = {"cree": int(time.time()), "ok": False, "models": {}}
    for model in models:
        reg = tout.get(model) or {"sources": {}, "tenues": {}}
        prevu = par_vetement(sess, cle, reg, compter=False)
        plan["models"][model] = {**prevu, "comparaisons": {}}
        print(f"[essai] {model} : {len(prevu['separees'])} tenues coupées, {len(prevu['photos'])} fichiers", flush=True)
    with open(sortie, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    return plan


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
    if len(sys.argv) >= 4 and sys.argv[1] == "--vetements":
        print(resume(essai_vetements(sys.argv[2], sys.argv[3:])))
    elif len(sys.argv) >= 3 and sys.argv[1] == "--essai":
        print(resume(essai(sys.argv[2], sys.argv[3:] or None)))
    else:
        print("usage : python tenues_fusion.py --essai <plan.json> [model…]")
