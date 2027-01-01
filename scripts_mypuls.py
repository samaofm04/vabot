# -*- coding: utf-8 -*-
"""scripts_mypuls.py — porte chez MyPuls un script ONLYCHAT écrit sur le site.

Propriétaire, 31/12/2026 : « les actions que tu fais sur le site à partir de
script, c'est censé se retranscrire au niveau de OnlyChat et au niveau de
MyPuls », « le but, c'est que ça se fait automatiquement ». scripts_site.py
LIT MyPuls ; ce module est le seul à y ÉCRIRE.

Un seul mécanisme : une boucle « relire là-bas, comparer, faire UNE écriture ».
Chaque tour repart de ce que MyPuls porte vraiment ; une coupure n'importe où
se reprend donc toute seule. Trois versions se comparent :
  · ce que le site veut (voulu) ;
  · ce que MyPuls porte, relu à l'instant (_la_bas) ;
  · la dernière version connue, `mp.base`. Si ce que MyPuls porte n'est pas
    elle, quelqu'un y a touché : rien n'est écrit, scripts_site range ce
    changement d'abord (il suit, ou propose le choix entre deux versions).
L'écriture en route est notée dans la fiche AVANT de partir (`mp.en_vol` : la
version d'avant, la version attendue) : à la reprise, la version relue est
l'une, l'autre, ou la preuve que quelqu'un d'autre a touché.

Ce qu'il porte est toujours une version ENVOYÉE par la personne (« Envoyer
partout », « Envoyer sur MyPuls », « Réessayer », la confirmation, la copie
automatique qu'elle a allumée), jamais un brouillon : « Enregistrer ici
seulement » pose `brouillon` sur la fiche, et rien d'elle ne part avant le
prochain envoi. Sans `brouillon`, la fiche EST la version envoyée. Enregistrée
par-dessus un envoi en route, la version envoyée reste dans `porte.envoi` : le
moteur finit celle-là, puis s'arrête (voir garde_ici).

Ne touche qu'un script relié par son numéro ET dont le nom, relu juste avant
chaque écriture, porte la marque. N'envoie jamais active:true, ne supprime
jamais un script.

    python scripts_mypuls.py voir emma      # lecture seule : ce qui changerait
"""
from __future__ import annotations

import collections
import copy
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json
import scripts_site as ss

#: Posé par demarrer(), sur le serveur seulement : une copie du projet, avec un
#: data/ recopié, écrirait les mêmes scripts une deuxième fois.
ACTIF = False
#: Les limites de MyPuls (relevées sur ses outils, 31/12/2026).
MAX_NOM, MAX_AVEC, MAX_SANS, MAX_MEDIAS = 160, 500, 1500, 50
#: « Rate limit reached » : 4 s, 8, 12… plus de quatre minutes en tout.
PATIENCE = 12
#: Une création dont la réponse s'est perdue a pu passer en retard : MyPuls
#: n'est recru « sans ce script » qu'après ce délai et une nouvelle liste.
DELAI_CREER_S = 180
#: Un refus que seul MyPuls connaît (son message, un média sans numéro) n'est pas
#: redemandé avant ; le même, encore : deux fois plus tard, jusqu'à une heure.
#: Sans ça, une page laissée ouverte relisait les mêmes dossiers toutes les dix
#: minutes, tout l'après-midi, pour le même refus.
REFUS_S, REFUS_MAX_S = 600, 3600
#: Après une panne, le fil réessaie de lui-même : 1 min, 2, 3… puis attend la prochaine relecture.
REESSAIS = 5
_PERDU = re.compile(r"ne répond pas|illisible|HTTP 5", re.I)
_DEBIT = re.compile(r"rate limit|HTTP 429", re.I)

_FILS: set = set()                              # les models dont un fil écrit
_ENCORE: set = set()                            # … et à qui une demande est arrivée entre-temps
_EN_COURS: set = set()                          # (model, script) en cours d'écriture
_ECRIT: Dict[Tuple[str, str], float] = {}       # (model, numéro MyPuls) -> dernière écriture
#: Remplaçable par les essais.
_lancer: Callable[[Callable[[], None], str], None] = lambda f, nom: threading.Thread(target=f, daemon=True, name=nom).start()


class Attendre(RuntimeError):
    """Pas maintenant, et ce n'est la faute de personne : à reprendre plus tard."""


# ------------------------------------------------------------- comparer ----

def prix(v: Any) -> int:
    """Le prix tel que MyPuls le prend : un entier, au plus proche, jamais 0
    pour une étape payante (elle partirait gratuite)."""
    v = float(v or 0)
    return max(1, int(v + .5)) if v > 0 else 0


def _t(v: Any) -> str:
    return ss._texte(v, 3000).strip()


#: Le nom de chaque case, dans le titre de ses lignes là-bas.
CASES = {"debut": "Préchauffe", "apres": "Après le média", "nego": "Négociation", "chauffe": "Chauffe", "entre": "Transition", "fin": "Après le script"}


def voulu(s: Dict[str, Any], inverse: Dict[str, str]) -> Dict[str, Any]:
    """Le script du site tel que MyPuls doit le porter : son nom, et la suite
    des messages. Une ligne qui a une `cle` est une étape ; les autres sont les
    lignes bleues du chatteur, que MyPuls est seul à lui montrer. L'inverse de
    scripts_site._de_mypuls."""
    out: List[Dict[str, Any]] = []

    def bleues(l: Any) -> None:
        # le titre n'est lu que par l'équipe : la case d'abord, pour savoir quand s'en servir
        out.extend({"texte": _t(x), "prix": 0, "medias": [], "titre": CASES[c] + " · " + " ".join(_t(x)[:40].split())} for x, c in l if _t(x))
    bleues((x, "debut") for x in s.get("debut") or [])
    for n, e in enumerate(s["etapes"], 1):
        out.append({"cle": e["cle"], "mp_id": e.get("mp_id") or "", "titre": f"Étape {n}", "texte": _t(e["message"]), "prix": prix(e["prix"]),
                    "medias": [x["id"] if x["src"] == "mym" else inverse.get(x["id"], "oc:" + x["id"]) for x in e["medias"]]})
        bleues(ss._lignes_de(e))
    bleues((x, "fin") for x in s.get("fin") or [])
    return {"nom": s["nom"].strip(), "lignes": out, "a_part": [_t(x) for x in s.get("orphelins") or []]}


def _la_bas(r: Dict[str, Any]) -> Dict[str, Any]:
    """Ce que get_script rend, dans la même forme."""
    return {"nom": str((r.get("script") or {}).get("name") or "").strip(),
            "lignes": [{"id": str(e.get("id")), "texte": _t(e.get("text")), "prix": prix(e.get("price")),
                        "medias": [str(i) for i in e.get("media_ids") or []]} for e in r["steps"]]}


def _connue(base: Dict[str, Any]) -> Dict[str, Any]:
    """La version connue (`mp.base`), dans la même forme. Ses lignes bleues
    n'y ont pas de numéro : un faux, pour compter sans rien relire."""
    out: List[Dict[str, Any]] = []

    def bleues(l: Any) -> None:
        out.extend({"id": f"?{len(out)}.{k}", "texte": _t(x), "prix": 0, "medias": []} for k, x in enumerate(l or []))
    bleues(base.get("debut"))
    for e in base.get("etapes") or []:
        out.append({"id": e.get("mp_id") or f"?e{len(out)}", "texte": _t(e["message"]), "prix": prix(e["prix"]), "medias": list(e["medias"])})
        bleues(e.get("entre"))
    bleues(base.get("fin"))
    return {"nom": str(base.get("nom") or "").strip(), "lignes": out}


def _marier(la: List[Dict[str, Any]], veut: List[Dict[str, Any]], a_part: List[str]) -> Tuple[Dict[int, int], List[int]]:
    """Qui est qui : (place voulue -> place là-bas, places là-bas à retirer).
    Une étape se retrouve par son numéro, sinon par son contenu exact. Une ligne
    bleue n'a pas de numéro sur le site : par son texte, exemplaire par
    exemplaire, à sa place (après la même étape) d'abord."""
    pris: Dict[int, int] = {}
    libres = list(range(len(la)))
    numeros = {w["mp_id"] for w in veut if w.get("mp_id")}

    def prendre(i: int, bons: Callable[[int], bool]) -> None:
        j = next((j for j in libres if bons(j)), None)
        if j is not None:
            pris[i] = j
            libres.remove(j)
    etapes = [i for i, w in enumerate(veut) if "cle" in w]
    for i in etapes:
        prendre(i, lambda j: bool(veut[i]["mp_id"]) and la[j]["id"] == veut[i]["mp_id"])
    for i in etapes:
        if i not in pris:
            prendre(i, lambda j: bool(la[j]["medias"]) and la[j]["id"] not in numeros and all(la[j][k] == veut[i][k] for k in ("texte", "prix", "medias")))
    tenues = set(pris.values())
    apres_la, apres_ici = [], []                # l'étape que suit chaque ligne, de chaque côté
    k = -1
    for j, x in enumerate(la):
        k = j if x["medias"] or j in tenues else k
        apres_la.append(k)
    k = -1
    for i, w in enumerate(veut):
        k = pris.get(i, -2) if "cle" in w else k
        apres_ici.append(k)
    for a_sa_place in (True, False):
        for i, w in enumerate(veut):
            if i not in pris and "cle" not in w:
                prendre(i, lambda j: not la[j]["medias"] and la[j]["texte"] == w["texte"] and (not a_sa_place or apres_la[j] == apres_ici[i]))
    # Ce qui reste là-bas : le site le connaissait (la version relue est la
    # version connue) et ne l'a plus. Sauf une ligne rangée dans « à replacer » :
    # personne n'a encore dit si elle part. Et une étape vide n'est pas à nous.
    attente, a_oter = collections.Counter(a_part), []
    for j in libres:
        if not la[j]["medias"] and attente[la[j]["texte"]] > 0:
            attente[la[j]["texte"]] -= 1
        elif la[j]["medias"] or la[j]["texte"]:
            a_oter.append(j)
    return pris, a_oter


def suivante(la: Dict[str, Any], veut: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """La prochaine écriture qui rapproche MyPuls du site, None quand tout y
    est : le nom, les changements, les ajouts à leur place, les retraits, puis
    l'ordre. Les ajouts avant les retraits : coupé au milieu, le script a une
    étape en trop, jamais une en moins."""
    L, W = la["lignes"], veut["lignes"]
    pris, a_oter = _marier(L, W, veut["a_part"])
    if la["nom"] != veut["nom"]:
        return {"quoi": "nom", "nom": veut["nom"]}
    for i, w in enumerate(W):
        if "cle" in w and i in pris:
            change = {k: w[k] for k in ("texte", "prix", "medias") if w[k] != L[pris[i]][k]}
            if change:
                return {"quoi": "changer", "id": L[pris[i]]["id"], "titre": w["titre"], "champs": change}
    for i, w in enumerate(W):
        if i not in pris:
            return {"quoi": "ajouter", "place": pris[i - 1] + 1 if i else 0, "titre": w.get("titre") or " ".join(w["texte"][:40].split()),
                    "cle": w.get("cle") or "", "ligne": {k: w[k] for k in ("texte", "prix", "medias")}}
    if a_oter:
        x = L[a_oter[0]]
        return {"quoi": "oter", "id": x["id"], "titre": x["texte"][:40]}
    ordre = [pris[i] for i in range(len(W))]
    for j in range(len(L)):
        if j not in ordre:                      # ce qui n'est pas à nous reste derrière ce qu'il suit
            ordre.insert(ordre.index(j - 1) + 1 if j else 0, j)
    return None if ordre == list(range(len(L))) else {"quoi": "ranger", "ids": [L[j]["id"] for j in ordre]}


def appliquer(la: Dict[str, Any], op: Dict[str, Any]) -> Dict[str, Any]:
    """Ce que MyPuls doit porter une fois `op` faite. Le numéro d'une étape
    neuve n'est pas encore connu : None."""
    la = copy.deepcopy(la)
    L = la["lignes"]
    if op["quoi"] == "nom":
        la["nom"] = op["nom"]
    elif op["quoi"] == "changer":
        next(x for x in L if x["id"] == op["id"]).update(op["champs"])
    elif op["quoi"] == "ajouter":
        L.insert(op["place"], {"id": None, **op["ligne"]})
    elif op["quoi"] == "oter":
        la["lignes"] = [x for x in L if x["id"] != op["id"]]
    else:
        la["lignes"] = sorted(L, key=lambda x: op["ids"].index(x["id"]))
    return la


def _est(attendu: Dict[str, Any], la: Dict[str, Any]) -> bool:
    return (attendu["nom"] == la["nom"] and len(attendu["lignes"]) == len(la["lignes"])
            and all(a["id"] in (None, b["id"]) and all(a[k] == b[k] for k in ("texte", "prix", "medias")) for a, b in zip(attendu["lignes"], la["lignes"])))


def compter(la: Dict[str, Any], veut: Dict[str, Any]) -> Dict[str, int]:
    """Combien d'écritures il faudrait, par sorte, sans rien écrire."""
    n: collections.Counter = collections.Counter()
    for k in range(500):
        op = suivante(la, veut)
        if not op:
            break
        n[op["quoi"]] += 1
        la = appliquer(la, op)
        for x in la["lignes"]:
            if x["id"] is None:
                x["id"] = f"+{k}"
                for w in veut["lignes"]:        # (comme en vrai : l'étape retient son numéro neuf)
                    if op.get("cle") and w.get("cle") == op["cle"]:
                        veut = {**veut, "lignes": [{**y, "mp_id": x["id"]} if y.get("cle") == op["cle"] else y for y in veut["lignes"]]}
                        break
    return dict(n)


# ------------------------------------------------------------- la version envoyée ----

def extrait(s: Dict[str, Any]) -> Dict[str, Any]:
    """Ce que MyPuls connaît d'une fiche, et le numéro de cette version : de
    quoi la porter encore quand la fiche, elle, a changé."""
    return copy.deepcopy({"v": s.get("v", 1), "nom": s["nom"], **{k: s.get(k) or [] for k in ("debut", "fin", "orphelins")},
                          "etapes": [{"mp_id": "", "entre": [], **{k: e[k] for k in ("cle", "mp_id", "message", "prix", "medias", "apres", "nego", "entre", "chauffe") if k in e}} for e in s["etapes"]]})


def _source(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """La version à porter : la fiche, sauf si c'est un brouillon ; alors celle
    envoyée avant lui, quand elle n'a pas fini de partir, sinon rien."""
    return (s.get("porte") or {}).get("envoi") if s.get("brouillon") else s


def _porte_tout(s: Dict[str, Any], inverse: Dict[str, str], src: Optional[Dict[str, Any]] = None) -> bool:
    """MyPuls porte-t-il déjà tout ce que le site veut, lignes bleues comprises
    (etat_mp ne les regarde pas) ? D'après la version connue, sans rien relire.
    `src` : une version envoyée, au lieu de la fiche."""
    return suivante(_connue((s.get("mp") or {}).get("base") or {}), voulu(src or s, inverse)) is None


def oublier(s: Dict[str, Any]) -> None:
    """Plus rien de demandé pour ce script : ni la version envoyée, ni sa confirmation."""
    for k in ("demande", "confirme", "envoi", "raison", "genre", "v", "essais"):
        (s.get("porte") or {}).pop(k, None)
    (s.get("mp") or {}).pop("copie", None)


def perimer(s: Dict[str, Any]) -> None:
    """MyPuls vient de donner à cette fiche une version qu'elle n'avait pas
    (changée là-bas, ou fiche tout juste reliée) : une version envoyée avant ne
    la connaît pas, et la déferait. Gardée sous un brouillon, elle retirait les
    lignes bleues qu'une collègue avait écrites là-bas (relecture du 01/01/2027)."""
    (s.get("porte") or {}).pop("confirme", None)    # (elle ne montrait pas cette version-là)
    s.pop("part", None)
    if (s.get("porte") or {}).get("envoi"):
        oublier(s)


def _se_cree(p: Dict[str, Any]) -> bool:
    """Une création demandée à MyPuls, et pas refusée : le script arrive."""
    return bool(p.get("creer") and not p["creer"].get("refus"))


def _commence(cle: str, s: Dict[str, Any]) -> bool:
    mp = s.get("mp") or {}
    return bool(mp.get("en_vol") or mp.get("neuf") or _se_cree(s.get("porte") or {}) or (cle, s["cle"]) in _EN_COURS)


def _dit_mp(s: Dict[str, Any], inverse: Dict[str, str]) -> Any:
    """Ce que MyPuls connaît de cette version, sans les numéros : deux versions
    qui disent la même chose ici s'écrivent pareil là-bas. Ni le titre d'une
    ligne bleue : il nomme sa case, et n'est posé qu'en l'ajoutant là-bas. Une
    ligne passée de « Transition » à « Chauffe » n'est pas un changement à envoyer."""
    w = voulu(s, inverse)
    return [w["nom"], w["a_part"], [{k: v for k, v in y.items() if k != "mp_id" and ("cle" in y or k != "titre")} for y in w["lignes"]]]


def garde_ici(cle: str, vieux: Dict[str, Any], s: Dict[str, Any], inverse: Dict[str, str]) -> None:
    """La fiche `s` vient d'être enregistrée ici, sans être envoyée (`vieux` :
    comme elle était juste avant ; sous le verrou). Si MyPuls y verrait une
    différence, c'est un brouillon. Avant : la file relisait la fiche telle
    quelle, et « Enregistrer ici seulement » partait chez MyPuls dès que la
    copie automatique était allumée, qu'un envoi durait encore ou qu'un refus
    attendait d'être corrigé (relecture du 31/12/2026).

    La version envoyée juste avant, si elle est en route ou dans la file, reste
    à finir : coupée là, MyPuls gardait un script à moitié écrit. Refusée, ou
    qui attendait une confirmation, elle est remplacée : elle est oubliée."""
    if _dit_mp(vieux, inverse) == _dit_mp(s, inverse):
        # Seulement un champ que MyPuls ne connaît pas (la description) : ce qu'il a
        # confirmé est toujours ce qu'il a vu, sous un nouveau numéro. Sans ça un
        # script allumé, coupé au milieu, servait à moitié changé jusqu'au clic.
        if (s.get("porte") or {}).get("confirme") == vieux.get("v", 1):
            s["porte"]["confirme"] = s.get("v", 1)
        return
    mp, p = s.get("mp") or {}, s.setdefault("porte", {})
    if not s.get("brouillon"):
        arrete = p.get("genre") in ("refus", "allume", "confirmer", "arret")
        if _commence(cle, s) or (p.get("genre") != "arret" and mp.get("copie")) or (not arrete and _a_porter(vieux, reglage(cle)["creer"], inverse)):
            p["envoi"] = extrait(vieux)
        else:
            oublier(s)
    s["brouillon"] = time.time()
    if (cle, s["cle"]) not in ss._ENVOIS:
        plus_brouillon(s, inverse)


def plus_brouillon(s: Dict[str, Any], inverse: Dict[str, str]) -> None:
    """Revenue à ce que MyPuls porte déjà (retapée, ou suivie de là-bas), la
    fiche n'a plus rien à envoyer : elle ne reste pas « pas encore envoyée ».
    Une version envoyée avant elle, et arrêtée (refusée, ou à confirmer), est
    alors oubliée : elle gardait « pas encore envoyé » sur une fiche pareille."""
    mp, p = s.get("mp") or {}, s.get("porte") or {}
    arrete = p.get("genre") in ("refus", "allume", "confirmer") and not mp.get("en_vol") and not mp.get("neuf")
    # Pendant l'envoi à OnlyChat, revenir à la copie actuelle est aussi
    # un brouillon : la version qui arrive va justement remplacer cette copie.
    if s.get("brouillon") and not s.get("part") and mp and (not p.get("envoi") or arrete) and _porte_tout(s, inverse):
        if p.get("envoi"):
            oublier(s)
        s.pop("brouillon")


# ------------------------------------------------------------- ce qui change ----

def ecart_medias(a: List[str], b: List[str]) -> Dict[str, int]:
    """Deux suites de médias, en nombres. `neufs` : combien, dans la deuxième, ne
    sont pas dans la première (0 : les mêmes, dans un autre ordre ; -1 : pas
    comparables, un numéro manque). Sans lui, une photo remplacée par une autre
    se lisait « 1 médias → 1 médias »."""
    sources = {str(x).split(":")[0] if ":" in str(x) else "" for x in a + b}
    return {"avant": len(a), "apres": len(b), "neufs": -1 if a and b and len(sources) > 1 else sum((collections.Counter(b) - collections.Counter(a)).values())}


def changements(s: Dict[str, Any], inverse: Dict[str, str]) -> List[Dict[str, Any]]:
    """Ce qu'une écriture changerait là-bas, dans la forme de differences()
    (`avant` : MyPuls, `apres` : le site), pour la fenêtre de confirmation.
    D'après _marier, comme l'écriture elle-même : la fenêtre ne comparait que
    les places et le nombre de lignes bleues, et disait « 3 messages → 3
    messages » quand l'une d'elles changeait. Les lignes bleues : `bleue` (`ou` :
    l'étape qu'elle suit, 0 au début ; un seul côté rempli : ajoutée ou retirée)
    et `bleue_place` (de quelle étape à quelle étape)."""
    la, veut = _connue((s.get("mp") or {}).get("base") or {}), voulu(s, inverse)
    out = [{"ou": 0, "quoi": "nom", "avant": la["nom"], "apres": veut["nom"]}] if la["nom"] != veut["nom"] else []
    L, W = la["lignes"], veut["lignes"]
    pris, a_oter = _marier(L, W, veut["a_part"])
    ici = {j: i for i, j in pris.items()}
    rang_ici, suit_ici, rang_la, suit_la, n, k = {}, {}, {}, {}, 0, -1
    for i, w in enumerate(W):
        if "cle" in w:
            n += 1
            rang_ici[i], k = n, i
        suit_ici[i] = k                         # l'étape (sa place ici) que cette ligne suit
    n, k = 0, -1
    for j, x in enumerate(L):
        if x["medias"] or (j in ici and "cle" in W[ici[j]]):
            n += 1
            rang_la[j], k = n, j
        suit_la[j] = k

    def numero(j: int) -> int:                  # l'étape `j` de là-bas, sous son numéro d'ici quand elle y est encore
        return 0 if j < 0 else rang_ici[ici[j]] if j in ici else rang_la[j]
    for i, w in enumerate(W):
        if "cle" not in w:
            continue
        if i not in pris:
            out.append({"ou": rang_ici[i], "quoi": "ajoutee", "avant": "", "apres": w["texte"]})
            continue
        x = L[pris[i]]
        for c, quoi in (("texte", "message"), ("prix", "prix"), ("medias", "medias")):
            if x[c] != w[c]:
                out.append({"ou": rang_ici[i], "quoi": quoi, **(ecart_medias(x[c], w[c]) if c == "medias" else {"avant": x[c], "apres": w[c]})})
    out += [{"ou": rang_la[j], "quoi": "retiree", "avant": L[j]["texte"], "apres": ""} for j in a_oter if j in rang_la]
    otees, bougees = [j for j in a_oter if j not in rang_la], set()
    for i, w in enumerate(W):
        if "cle" in w:
            continue
        apres = rang_ici.get(suit_ici[i], 0)
        la_ou = pris.get(suit_ici[i], -2) if suit_ici[i] >= 0 else -1
        if i not in pris:                       # réécrite, si une autre part de la même place
            j = next((j for j in otees if suit_la[j] == la_ou), None)
            if j is not None:
                otees.remove(j)
            out.append({"ou": apres, "quoi": "bleue", "avant": L[j]["texte"] if j is not None else "", "apres": w["texte"]})
        elif suit_la[pris[i]] != la_ou:
            bougees.add(i)
            out.append({"ou": apres, "quoi": "bleue_place", "avant": numero(suit_la[pris[i]]), "apres": apres, "texte": w["texte"]})
    out += [{"ou": numero(suit_la[j]), "quoi": "bleue", "avant": L[j]["texte"], "apres": ""} for j in otees]
    suite = [pris[i] for i in range(len(W)) if i in pris and i not in bougees]
    if suite != sorted(suite) or (not out and suivante(la, veut) is not None):
        out.append({"ou": 0, "quoi": "ordre", "avant": "", "apres": ""})
    return out


# ------------------------------------------------------------- les refus ----

def refus(s: Dict[str, Any], veut: Dict[str, Any]) -> List[str]:
    """Ce que MyPuls refuserait, dit avant d'écrire quoi que ce soit."""
    out, n = [], 0
    if len(veut["nom"]) > MAX_NOM:
        out.append(f"Le nom fait {len(veut['nom'])} caractères, MyPuls en prend {MAX_NOM} au plus.")
    if not s["etapes"]:
        out.append("Il n'y a encore aucune étape.")
    for w in veut["lignes"]:
        long = len(w["texte"])
        if "cle" not in w:
            if long > MAX_SANS:
                out.append(f"Message bleu {f'après l’étape {n}' if n else 'du début'} : {long} caractères, MyPuls en prend {MAX_SANS} au plus.")
            continue
        n += 1
        if not w["medias"]:
            out.append(f"Étape {n} : " + ("payante, mais sans média." if w["prix"] else "sans média."))
        if not w["texte"]:
            out.append(f"Étape {n} : sans message.")
        limite = MAX_AVEC if w["medias"] else MAX_SANS
        if long > limite:
            out.append(f"Étape {n} : {long} caractères, MyPuls en prend {limite} au plus{' avec un média' if w['medias'] else ''}.")
        if len(w["medias"]) > MAX_MEDIAS:
            out.append(f"Étape {n} : {len(w['medias'])} médias, MyPuls en prend {MAX_MEDIAS} au plus.")
        if len(set(w["medias"])) < len(w["medias"]):
            out.append(f"Étape {n} : le même média y est deux fois.")
    return out


def fin_unique(s: Dict[str, Any]) -> None:
    """MyPuls ne sait pas où finit la dernière étape : les lignes qui la suivent
    y sont « la fin ». Rangées pareil sur le site, sinon une ligne retirée
    là-bas restait dans l'étape d'ici, et repartait."""
    if s["etapes"] and s["etapes"][-1].get("entre"):
        s["fin"], s["etapes"][-1]["entre"] = s["etapes"][-1]["entre"] + (s.get("fin") or []), []


def _deja_eue(d: Dict[str, Any], mp: Dict[str, Any], numero: str) -> bool:
    """Le site a-t-il déjà eu cette étape de MyPuls ? Écrite par lui, ou vue
    dans une version de la corbeille (chaque enregistrement et chaque choix y
    passe). Sinon elle a été ajoutée là-bas sans être jamais venue ici (un
    script relié alors qu'il était déjà différent) : la retirer la perdrait."""
    def ids(s: Any) -> List[str]:
        return [e.get("mp_id") for e in (s or {}).get("etapes") or []]
    return numero in (mp.get("ecrites") or []) or any(
        numero in ids(c["script"]) + ids((c["script"].get("mp") or {}).get("conflit")) for c in d["corbeille"] if not c["script"].get("brut"))


def _jamais_eue(d: Dict[str, Any], mp: Dict[str, Any], la: Dict[str, Any], veut: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """La première étape que MyPuls porte, que le site n'a jamais eue, et que
    cette version en retirerait. None : rien à confirmer pour ça."""
    return next((x for x in (la["lignes"][j] for j in _marier(la["lignes"], veut["lignes"], veut["a_part"])[1])
                 if x["medias"] and not _deja_eue(d, mp, x["id"])), None)


def a_comparer(s: Dict[str, Any], base: Dict[str, Any], inverse: Dict[str, str]) -> None:
    """À la liaison : les médias tenus pour pareils sans avoir pu l'être (leur
    numéro sur MyPuls n'est pas connu), face à ceux de là-bas. Gardés : le jour
    où le numéro se sait, on saura si c'était vrai (voir contredit)."""
    l = [[i[3:], j] for a, b in zip(ss._ici(s, inverse)[1], ss._la(base)[1]) for i, j in zip(a[2], b[2]) if i.startswith("oc:")]
    s["mp"].pop("a_comparer", None)
    if l:
        s["mp"]["a_comparer"] = l


def contredit(s: Dict[str, Any], paires: Dict[str, str]) -> bool:
    """Une photo tenue pour pareille à la liaison ne l'était pas : son numéro,
    connu depuis, n'est pas celui que MyPuls porte. Les deux versions attendent
    un choix. Avant : relié « pareil », puis la photo de MyPuls remplacée sans un
    mot au premier envoi (relecture du 31/12/2026)."""
    mp = s["mp"]
    l = mp.get("a_comparer")
    if not l or mp.get("conflit"):
        return False
    inverse = {b: a for a, b in paires.items()}
    la = {j for e in (mp.get("base") or {}).get("etapes") or [] for j in e["medias"]}
    ici = {x["id"] for e in s["etapes"] for x in e["medias"] if x["src"] == "oc"}
    reste = [[o, j] for o, j in l if o in ici and j in la and inverse.get(o) != j]      # (changée depuis, ici ou là-bas : ce n'est plus la question)
    mp.pop("a_comparer")
    if any(o in inverse or j in paires for o, j in reste):
        mp["conflit"] = {**ss._du_connu(mp["base"]), "reuni": True}
        return True
    if reste:
        mp["a_comparer"] = reste
    return False


def _sans_numero(veut: Dict[str, Any]) -> List[str]:
    return [i[3:] for w in veut["lignes"] for i in w["medias"] if i.startswith("oc:")]


def _dire_sans_numero(veut: Dict[str, Any]) -> str:
    n = [w["titre"].split()[-1] for w in veut["lignes"] if any(i.startswith("oc:") for i in w["medias"])]
    return (f"Étape{'s' if len(n) > 1 else ''} {', '.join(n)} : média choisi chez OnlyChat, son numéro sur MyPuls n'est pas connu "
            "(son dossier doit porter le même nom des deux côtés, avec le même nombre de médias).")


def _retrouver(m: Dict[str, Any], s: Dict[str, Any], manquent: List[str]) -> None:
    """Cherche dans le vault MYM des médias choisis chez OnlyChat, avec les
    garde-fous de scripts_site._jumelles_du_dossier : listes relues, un seul
    dossier de ce nom de chaque côté, autant de médias. Trouvées, les paires
    vont dans la fiche, comme à un envoi. Une panne ne casse rien : ils restent
    sans numéro, et l'étape est dite."""
    if m["plateforme"] != "mym" or not m.get("oc"):
        return
    try:
        ici, la, d = ss.vault(m, True), ss.dossiers_medias(m, True), ss.lire(m["cle"])
        n_ici, n_la = (collections.Counter(ss._norme(x["nom"]) for x in l) for l in (ici, la))
        par_nom, sien = {ss._norme(c["nom"]): c for c in ici}, ss._norme(ss.sans_marque(s["nom"]))
        reste = set(manquent)
        # le dossier du script d'abord : lire un dossier coûte
        for f in sorted(la, key=lambda f: (par_nom.get(ss._norme(f["nom"])) or {}).get("id") != s.get("vault") and ss._norme(f["nom"]) != sien):
            k = ss._norme(f["nom"])
            c = par_nom.get(k)
            if not reste:
                break
            if not (k and c and f["mym"] and n_ici[k] == 1 and n_la[k] == 1 and c["n"] == f["n"]):
                continue
            if any(ss._chez_oc(v) == f["id"] for i, v in d["apparies"].items() if i != c["id"]):
                continue                        # relié à un autre dossier du vault, renommé depuis
            if reste & {x["id"] for x in ss.medias_onlychat(m, f["id"])}:
                ss._apparier_dossier(m, c, f, frais=True)
                ss._departager(m, c["id"])      # (déposées à la même seconde : par leur image)
                reste -= set(ss.lire(m["cle"])["paires"].values())
    except (ss.Refus, ss.oc.Erreur) as e:
        print(f"[scripts] {m['cle']} « {s['nom']} » : médias d'OnlyChat pas cherchés dans le vault MYM ({ss._sans_adresse(e)})", flush=True)


# ------------------------------------------------------------- écrire là-bas ----

def _natif(i: Any) -> Any:
    return int(i) if str(i).isdigit() else i


def _ecrire_la_bas(compte: int, mp_id: str, op: Dict[str, Any]) -> None:
    """Une seule écriture. MyPuls ne prend que les champs envoyés ; `active`
    n'est jamais dedans."""
    qui = {"creator_id": compte, "script_id": _natif(mp_id)}
    noms = {"texte": "text", "prix": "price", "medias": "media_ids"}
    outil, a = {
        "nom": lambda: ("update_script", {"name": op["nom"]}),
        "changer": lambda: ("update_script_step", {"step_id": _natif(op["id"]), **{noms[k]: v for k, v in op["champs"].items()}}),
        "ajouter": lambda: ("add_script_step", {"title": op["titre"], "position": op["place"] + 1, **{noms[k]: v for k, v in op["ligne"].items()}}),
        "oter": lambda: ("delete_script_step", {"step_id": _natif(op["id"])}),
        "ranger": lambda: ("reorder_script_steps", {"step_ids": [_natif(i) for i in op["ids"]]})}[op["quoi"]]()
    # Après une limite de débit, repartir de la lecture : une collègue a pu
    # corriger précisément cette ligne pendant la pause.
    ss._mp(outil, {**qui, **a})


def _ou(op: Dict[str, Any]) -> str:
    return "le nom" if op["quoi"] == "nom" else "l'ordre" if op["quoi"] == "ranger" else f"« {op['titre']} »"


def _dit(e: BaseException) -> str:
    return ss._ADRESSE.sub("<adresse>", str(e))[:300]


def _raison(cle: str, sid: str, genre: str, texte: str) -> None:
    """Note dans la fiche pourquoi ce script n'est pas porté, et le dit au
    journal. `genre` : refus (il faut changer quelque chose) · allume, confirmer
    (il faut confirmer) · attente · arret (il ne repart plus tout seul, seulement
    sur un clic). `essais` : combien de fois de suite le même refus."""
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            return
        p, v = s.setdefault("porte", {}), (_source(s) or s).get("v", 1)
        encore = (p.get("raison"), p.get("genre"), p.get("v")) == (texte, genre, v)
        if not encore or genre != "attente":
            p.update(raison=texte, genre=genre, v=v, le=time.time(), essais=int(p.get("essais") or 1) + 1 if encore else 1)
            ss._ecrire(cle, d)
    ss._dire(f"mypuls-{cle}-{sid}", f"[scripts] {cle} « {s['nom']} » pas porté sur MyPuls : {texte}")


def _empeche(m: Dict[str, Any], s: Dict[str, Any]) -> str:
    return ("cette model ne passe pas par OnlyChat, MyPuls y est la source" if not m.get("onlychat")
            else "gardé seulement sur le site" if s.get("prive") else "" if ss.marque(s["nom"]) else "sans ONLYCHAT dans le titre, il reste sur le site")


def _a_eteindre(s: Dict[str, Any]) -> bool:
    """Même copie coupée, retrouver et éteindre le script né allumé."""
    return bool(s["mp"].get("neuf") if s.get("mp") else (s.get("porte") or {}).get("creer"))


def _porter(m: Dict[str, Any], sid: str) -> None:
    """Porte un script, écriture par écriture, jusqu'à ce que MyPuls dise la
    même chose que le site. Chaque tour relit le script là-bas."""
    cle, compte = m["cle"], ss._compte_mypuls(m)
    if compte is None:                          # (rien à réessayer en boucle : il faut d'abord relier un compte)
        return _raison(cle, sid, "refus", f"{m['nom']} n'a pas de compte relié sur MyPuls.")
    veut: Optional[Dict[str, Any]] = None       # la version portée, la même jusqu'au bout : la fiche peut changer pendant ce temps
    src: Optional[Dict[str, Any]] = None
    v0, ecritures, rates, cherche = 0, 0, 0, False
    erreur: Optional[ss.Refus] = None
    for _ in range(1000):
        s = ss.lire(cle)["scripts"].get(sid)
        if not s or (not reglage(cle)["creer"] and not _a_eteindre(s)):
            return
        if not s.get("mp"):
            if not _creer(m, compte, sid):
                return
            continue
        mp = s["mp"]
        if mp.get("absent") or (mp.get("conflit") and not mp.get("en_vol")):
            return
        # Vérifier le nom avant le détail : la liste peut prendre plusieurs
        # minutes et une collègue peut renommer le script pendant ce temps.
        liste = None
        if (_source(s) or s)["nom"].strip() != mp.get("titre"):
            liste = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
            if not isinstance(liste, list):
                raise Attendre("MyPuls n’a pas rendu la liste de ses scripts. Le nom reste inchangé.")
        try:
            r = ss._mp_patient("get_script", {"creator_id": compte, "script_id": _natif(mp["id"])}, PATIENCE)
        except ss.Refus as e:
            if not (_PERDU.search(str(e)) or _DEBIT.search(str(e))) and _efface(cle, sid, compte, mp["id"]):
                return
            raise
        if not isinstance(r.get("steps"), list) or not isinstance((r.get("script") or {}).get("active"), bool) or not r["script"].get("name"):
            raise Attendre("MyPuls n'a pas rendu le nom, les étapes ou l'interrupteur de ce script : rien n'est écrit.")
        if str(r["script"].get("id")) != mp["id"]:
            raise Attendre("MyPuls n’a pas confirmé le numéro du script. Rien n’est écrit.")
        ids = [str(x.get("id") or "") for x in r["steps"]]
        if not all(ids) or len(set(ids)) != len(ids):
            raise Attendre("MyPuls a rendu des numéros d’étapes manquants ou en double. Rien n’est écrit.")
        la, allume = _la_bas(r), r["script"]["active"]
        sm = ss._de_mypuls({"id": mp["id"], "name": la["nom"]}, r) or ss._vide(la["nom"])
        op, chercher, eteindre = None, [], False
        with ss._VERROU:
            d = ss.lire(cle)
            s = d["scripts"].get(sid)
            if not s or (s.get("mp") or {}).get("id") != mp["id"]:
                return
            mp, p = s["mp"], s.setdefault("porte", {})
            mp["actif"] = allume
            vol = mp.pop("en_vol", None)
            if vol and _est(vol["apres"], la):
                # l'écriture est passée (réponse reçue, perdue, ou site coupé juste après)
                mp["base"], mp["titre"], erreur, rates = ss._vu(sm), la["nom"], None, 0
                ecritures += 1
                if vol["op"].get("cle"):
                    numero = la["lignes"][vol["op"]["place"]]["id"]
                    mp["ecrites"] = [*(mp.get("ecrites") or []), numero][-200:]
                    for x in s["etapes"] + ((p.get("envoi") or {}).get("etapes") or []) + (veut["lignes"] if veut else []):
                        if x.get("cle") == vol["op"]["cle"]:
                            x["mp_id"] = numero
            elif vol and not _est(vol["avant"], la):
                # Ni avant, ni après : quelqu'un d'autre écrit en même temps, ou
                # MyPuls a gardé autre chose. La version connue reste celle
                # d'avant : la relecture propose les deux. Et ça ne repart plus
                # tout seul : un texte que MyPuls garderait autrement serait
                # sinon renvoyé, et ajouté, à chaque passage.
                mp.update(lu=0, ligne="")
                for k in ("demande", "confirme", "envoi"):
                    p.pop(k, None)
                mp.pop("copie", None)
                ss._ecrire(cle, d)
                return _raison(cle, sid, "arret", f"quelqu'un a changé ce script sur MyPuls pendant l'écriture, ou MyPuls a gardé autrement {_ou(vol['op'])}")
            elif vol:
                rates += 1
                if rates >= 3 and erreur and _PERDU.search(str(erreur)):
                    raise Attendre(_dit(erreur))
                if rates >= 3 or (erreur and not _PERDU.search(str(erreur))):
                    ss._ecrire(cle, d)
                    return _raison(cle, sid, "refus", f"{_ou(vol['op'])} : {_dit(erreur) if erreur else 'MyPuls dit que c’est fait, et rien n’a changé là-bas'}")
            if mp.get("conflit"):
                return ss._ecrire(cle, d)       # (réuni à un autre script pendant une coupure : il choisit d'abord)
            if mp.get("neuf"):
                # Créé ALLUMÉ et vide par create_script : éteint, et relu éteint
                # et vide, avant la première étape.
                if not mp.get("cree_ici") or not mp["id"] or s.get("mypuls") != mp["id"]:
                    return _raison(cle, sid, "refus", "Vérifie le numéro du script sur MyPuls. Le site ne sait pas si c'est le sien et ne l'éteint pas.")
                if r["script"]["name"] != mp["titre"] or not ss.marque(la["nom"]) or la["lignes"]:
                    mp.pop("neuf")              # quelqu'un y a touché aussitôt : il est à lui
                    mp.update(lu=0, ligne="")
                    ss._ecrire(cle, d)
                    changement = "rempli" if la["lignes"] else "renommé"
                    return _raison(cle, sid, "refus", f"Le script créé sur MyPuls a été {changement} avant d'être éteint. "
                                                      "Le site n'y touche plus. " + ("Éteins-le là-bas." if allume and not la["lignes"] else "Vérifie-le là-bas."))
                if allume:
                    eteindre = True
                    rates += 1
                    if rates > 5:
                        raise Attendre("créé sur MyPuls, mais pas encore éteint là-bas : aucune étape n'est ajoutée.")
                else:
                    mp.pop("neuf")
                    rates = 0
                    if not reglage(cle)["creer"]:
                        return ss._ecrire(cle, d)
            if eteindre:
                ss._ecrire(cle, d)
            elif not ss._meme_vue(mp.get("base"), ss._vu(sm)):
                # Changé là-bas depuis la dernière lecture : rien n'est écrit. La
                # relecture suivante le prend (lue en entier, même si la ligne de
                # list_scripts n'a pas bougé), puis ce script repart.
                mp.update(lu=0, ligne="")
                ss._ecrire(cle, d)
                return _raison(cle, sid, "attente", "ce script a changé sur MyPuls : le site relit d'abord cette version")
            else:
                inverse = {b: a for a, b in d["paires"].items()}
                if contredit(s, d["paires"]):
                    ss._ecrire(cle, d)
                    return _raison(cle, sid, "attente", "un média n'est pas le même ici et sur MyPuls : choisis la version à garder")
                if _source(s) is None and (veut is None or not mp.get("copie")):
                    oublier(s)                  # un brouillon, et rien d'envoyé à finir (ou annulé avant la première écriture)
                    return ss._ecrire(cle, d)
                if veut is None:
                    src = _source(s) or s
                    veut, v0 = voulu(src, inverse), src.get("v", 1)
                elif p.get("confirme") == s.get("v", 1) != v0 and _source(s) is s and _dit_mp(s, inverse) == _dit_mp(src or s, inverse):
                    v0 = s.get("v", 1)          # enregistrée pendant ce temps sans rien changer pour MyPuls : la confirmation a suivi (voir garde_ici)
                non = _empeche(m, {**s, "nom": veut["nom"]})
                op = None if non else suivante(la, veut)
                if non or not op:
                    fini = (_source(s) or {"v": v0}).get("v", 1) == v0
                    if fini:
                        oublier(s)
                        p["le"] = time.time()
                        if not non and not s.get("brouillon"):
                            fin_unique(s)       # (même place à l'écran : `v` ne bouge pas)
                        plus_brouillon(s, inverse)
                    ss._ecrire(cle, d)
                    if not fini:
                        veut = None             # une autre version a été envoyée pendant l'écriture : un tour de plus
                        continue
                    ss._dire(f"mypuls-{cle}-{sid}", "")
                    if ecritures:
                        print(f"[scripts] {cle} « {s['nom']} » porté sur MyPuls : {ecritures} écriture(s), relu pareil", flush=True)
                    return
                chercher = _sans_numero(veut)
                souci = refus(src or s, veut) + ([_dire_sans_numero(veut)] if chercher and cherche else [])
                if not ss.marque(la["nom"]):
                    souci = ["sur MyPuls, ce script n'a plus ONLYCHAT dans son titre : le site n'y touche pas."]
                elif any(e.get("branch_id") or e.get("path_id") for e in r["steps"]) or r.get("branches") or r["script"].get("branches"):
                    souci = ["ce script a des branches sur MyPuls : le site ne sait pas les écrire."]
                if not souci and op["quoi"] == "nom":
                    if liste is None:           # une nouvelle demande pendant la lecture
                        ss._ecrire(cle, d)
                        veut = None
                        continue
                    if any(str(x.get("id")) != mp["id"] and ss.marque(x.get("name")) and ss._cle_nom(x["name"]) == ss._cle_nom(op["nom"]) for x in liste):
                        souci = ["Un autre script porte déjà ce nom sur MyPuls."]
                genre = "refus"
                if not souci and not chercher and p.get("confirme") != v0:
                    if allume:
                        genre, souci = "allume", ["ce script est allumé sur MyPuls : regarde ce qui change, puis confirme."]
                    else:
                        x = _jamais_eue(d, mp, la, veut)
                        if x:
                            genre, souci = "confirmer", [f"MyPuls a une étape que le site n'a jamais eue (« {x['texte'][:40]} ») : regarde ce qui change, puis confirme pour la retirer là-bas."]
                if souci or chercher:
                    ss._ecrire(cle, d)
                    if souci:
                        return _raison(cle, sid, genre, " ".join(souci))
                else:
                    if not mp.get("copie"):
                        if la["lignes"]:        # (rien à garder d'un script que le site vient de créer)
                            ss._jeter(d, {**sm, "cle": sid, "brut": {"script": r["script"], "steps": r["steps"]}}, "version de MyPuls avant d'y écrire")
                        # noté dès la première écriture, même dans un script vide : arrêté
                        # juste après, il restait à moitié écrit (voir garde_ici)
                        mp["copie"] = time.time()
                    mp["en_vol"] = {"op": op, "avant": la, "apres": appliquer(la, op), "le": time.time()}
                    ss._ecrire(cle, d)
        if chercher:
            _retrouver(m, s, chercher)
            cherche, veut = True, None
            continue
        if not eteindre and not reglage(cle)["creer"]:
            return
        _ECRIT[(cle, mp["id"])] = time.time()
        try:
            if eteindre:
                ss._mp("update_script", {"creator_id": compte, "script_id": _natif(mp["id"]), "active": False})
            elif op:
                _ecrire_la_bas(compte, mp["id"], op)
        except ss.Refus as e:
            # Peut-être passée quand même : le tour suivant le lit. Réponse
            # perdue : un peu d'attente d'abord, elle peut passer en retard.
            if _DEBIT.search(str(e)):
                # rien à changer dans la fiche : `en_vol` y reste, le fil reprend là
                raise Attendre("MyPuls limite le nombre d'écritures : le site attend, puis reprend où il en était.")
            erreur = e
            if _PERDU.search(str(e)):
                ss._pause(20)
    raise Attendre("trop d'écritures d'affilée pour ce script : le site s'arrête et reprendra.")


def _efface(cle: str, sid: str, compte: int, mp_id: str) -> bool:
    """MyPuls refuse de rendre ce script : n'y est-il plus ? Sans ce contrôle,
    une fiche avec une écriture en route restait « en cours » pour toujours (la
    relecture, elle, ne la touche pas). La liste seule le dit."""
    l = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
    if not isinstance(l, list) or any(str(x.get("id")) == mp_id for x in l):
        return False
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if s and (s.get("mp") or {}).get("id") == mp_id:
            for k in ("en_vol", "neuf", "copie"):
                s["mp"].pop(k, None)
            s["mp"]["absent"] = time.time()
            s.pop("porte", None)
            ss._ecrire(cle, d)
    return True


# ------------------------------------------------------------- créer là-bas ----

def _creer(m: Dict[str, Any], compte: int, sid: str) -> bool:
    """Le script n'a pas de copie sur MyPuls. True quand il en a une (vide,
    à éteindre puis à remplir : _porter continue). L'intention est notée AVANT
    create_script : sans réponse, c'est la liste de MyPuls qui dit s'il existe,
    et jamais un deuxième create à l'aveugle."""
    cle, d = m["cle"], ss.lire(m["cle"])
    s = d["scripts"][sid]
    intention, src = (s.get("porte") or {}).get("creer"), _source(s)
    if src is None and intention:               # (un brouillon, l'envoi oublié : le script demandé à MyPuls reste à retrouver et à éteindre)
        src = {**extrait(s), "nom": intention["nom"]}
    veut = voulu(src or s, {b: a for a, b in d["paires"].items()})
    if not intention:
        if src is None or _empeche(m, {**s, "nom": src["nom"]}) or not reglage(cle)["creer"]:
            with ss._VERROU:
                d = ss.lire(cle)
                if (d["scripts"].get(sid) or {}).get("porte"):
                    oublier(d["scripts"][sid])
                    ss._ecrire(cle, d)
            return False
        if _sans_numero(veut):
            _retrouver(m, s, _sans_numero(veut))
            veut = voulu(src, {b: a for a, b in ss.lire(cle)["paires"].items()})
        souci = refus(src, veut) + ([_dire_sans_numero(veut)] if _sans_numero(veut) else [])
        if souci:
            _raison(cle, sid, "refus", " ".join(souci))
            return False
    la = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
    if not isinstance(la, list):
        raise Attendre("MyPuls n'a pas rendu la liste de ses scripts : rien n'est créé.")
    suivis = {str(x) for y in ss.lire(cle)["scripts"].values() for x in ((y.get("mp") or {}).get("id"), y.get("mypuls")) if x}
    if intention:
        # Un numéro apparu sous un autre nom peut être notre création renommée
        # pendant la coupure. La refaire après trois minutes la doublait.
        autres = {y["mp"]["id"] for y in ss.lire(cle)["scripts"].values() if (y.get("mp") or {}).get("cree_ici")}
        eux = [x for x in la if str(x.get("name") or "").strip() == intention["nom"] and str(x.get("id")) not in suivis]
        delai = float(intention.get("le") or 0) + DELAI_CREER_S
        nouveau = "avant" in intention and any(str(x["id"]) not in autres and str(x["id"]) not in intention["avant"] for x in la)
        if not eux and (intention.get("verifier") or nouveau):
            # Un autre script du lot peut encore recevoir son numéro. Après le
            # délai, seul un nouvel envoi lève le doute, même si le titre disparaît.
            if time.time() < delai:
                raise Attendre("Un autre titre est apparu sur MyPuls pendant la création. Vérifie si le script a été renommé.")
            if not reglage(cle)["creer"] or any(float(s["porte"].get(k) or 0) < delai for k in ("dernier", "demande")):
                if not intention.get("verifier"):
                    with ss._VERROU:
                        d = ss.lire(cle)
                        d["scripts"][sid]["porte"]["creer"]["verifier"] = True
                        ss._ecrire(cle, d)
                _raison(cle, sid, "refus", f"Vérifie sur MyPuls si « {intention['nom']} » a été renommé. S'il existe, rends-lui son nom. Sinon, renvoie-le ici.")
                return False
        if len(eux) > 1:
            _raison(cle, sid, "refus", f"MyPuls a {len(eux)} scripts nommés « {intention['nom']} » : le site ne choisit pas. Efface celui qui est en trop là-bas.")
            return False
        if eux and ("avant" not in intention or not eux[0].get("id") or str(eux[0]["id"]) in intention["avant"]):
            _raison(cle, sid, "refus", "Le site ne peut pas confirmer que ce numéro est nouveau. Vérifie le titre sur MyPuls.")
            return False
        if eux:
            r = ss._mp_patient("get_script", {"creator_id": compte, "script_id": eux[0]["id"]}, PATIENCE)
            script = r.get("script") or {}
            if str(script.get("id")) != str(eux[0]["id"]) or script.get("name") != intention["nom"] or not isinstance(r.get("steps"), list):
                raise Attendre("Vérifie le numéro, le nom et les étapes sur MyPuls. Le site ne peut pas identifier le script à éteindre.")
            if r.get("steps") == []:
                return _adopter(cle, compte, sid, str(eux[0]["id"]), intention["nom"])
            if not reglage(cle)["creer"]:
                _raison(cle, sid, "refus", "Un script de ce nom est déjà rempli sur MyPuls. Le site ne l'éteint pas. Vérifie-le là-bas.")
                return False
        elif time.time() < delai:
            if not intention.get("refus"):
                raise Attendre("création demandée à MyPuls, réponse perdue : le site vérifie avant de recommencer.")
            if float((s.get("porte") or {}).get("demande") or 0) > float(intention["le"]):
                raise Attendre("MyPuls vient de refuser de créer ce script : le site vérifie qu'il n'y est pas, puis redemande.")
            return False                        # refusée, et le refus est à l'écran : rien d'autre à faire que regarder
        if not reglage(cle)["creer"]:
            _raison(cle, sid, "refus", "Vérifie sur MyPuls si le script a été créé. Le site n'a pas retrouvé de script à éteindre.")
            return False
        with ss._VERROU:
            d = ss.lire(cle)
            if sid in d["scripts"]:
                d["scripts"][sid].get("porte", {}).pop("creer", None)
                ss._ecrire(cle, d)
        if not eux and intention.get("refus") and not (
                sid in d["scripts"] and _a_porter(d["scripts"][sid], reglage(cle)["creer"], {b: a for a, b in d["paires"].items()})):
            return False                        # vraiment refusée : redemandée à son heure, comme tout refus
        if not eux:
            return _creer(m, compte, sid)       # vraiment pas passée : on repart du début, contrôles compris
        # rempli : ce n'est pas celui qu'on a créé. La relecture le reliera par son nom.
    deja = _deja_la(ss.lire(cle), {**s, "nom": veut["nom"]}, la, suivis)
    if deja:
        _raison(cle, sid, "refus", deja + " Le site n'en crée pas d'autre.")
        return False
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s or s.get("mp"):
            return bool(s)
        s.setdefault("porte", {})["creer"] = {"nom": veut["nom"], "le": time.time(), "avant": [str(x["id"]) for x in la]}
        ss._ecrire(cle, d)
    try:
        for k in range(PATIENCE):
            if k:
                ss._pause(4 * k)
                liste = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
                if not isinstance(liste, list):
                    raise Attendre("MyPuls a limité le débit. Le site vérifie le nom avant de créer le script.")
                if _deja_la(d, {**s, "nom": veut["nom"]}, liste, suivis):
                    # Débit refusé, pas une réponse perdue : l'homonyme, même vide,
                    # n'est pas à nous. Il sera relié par la lecture normale.
                    with ss._VERROU:
                        d = ss.lire(cle)
                        d["scripts"][sid]["porte"].pop("creer", None)
                        ss._ecrire(cle, d)
                    _raison(cle, sid, "refus", "Un script de ce nom est apparu pendant la pause de débit.")
                    return False
            if not reglage(cle)["creer"]:
                return False
            try:
                r = ss._mp("create_script", {"creator_id": compte, "name": veut["nom"], "sequence": True})
                break
            except ss.Refus as e:
                if not _DEBIT.search(str(e)) or k == PATIENCE - 1:
                    raise
    except ss.Refus as e:
        with ss._VERROU:                        # le délai compte depuis le dernier essai : le débit a pu prendre des minutes
            d = ss.lire(cle)
            c = ((d["scripts"].get(sid) or {}).get("porte") or {}).get("creer")
            if c:
                c["le"] = time.time()
                ss._ecrire(cle, d)
        if _PERDU.search(str(e)) or _DEBIT.search(str(e)):
            raise Attendre(f"création sur MyPuls sans réponse claire ({_dit(e)}) : le site vérifie avant de recommencer.")
        # MyPuls a répondu non (trop de scripts, compte sans ce droit) : attendre
        # n'y changera rien. Compté comme « sans réponse », ce refus passait pour
        # « Part sur MyPuls… » pendant des heures, redemandé en boucle. La liste
        # d'abord : s'il l'a créé quand même, le tour suivant le retrouve.
        la = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
        if not isinstance(la, list) or any(str(x.get("name") or "").strip() == veut["nom"] and str(x.get("id")) not in suivis for x in la):
            raise Attendre("création refusée par MyPuls, mais un script de ce nom vient d'y apparaître : le site vérifie.")
        # Et l'intention reste, marquée `refus`, le temps d'un retard : oubliée tout de
        # suite, un script apparu ensuite restait là-bas vide et ALLUMÉ.
        with ss._VERROU:
            d = ss.lire(cle)
            c = ((d["scripts"].get(sid) or {}).get("porte") or {}).get("creer")
            if c:
                c["refus"] = True
                ss._ecrire(cle, d)
        _raison(cle, sid, "refus", f"MyPuls a refusé de le créer : {_dit(e)}")
        return False
    i = (r.get("script") or r).get("id") or r.get("script_id")
    if i and any(str(x["id"]) == str(i) for x in la):
        _raison(cle, sid, "refus", "MyPuls a rendu le numéro d’un script déjà existant. Vérifie le titre sur MyPuls.")
        return False
    if not i:
        raise Attendre("MyPuls n'a pas donné le numéro du script créé : le site le retrouve par son nom.")
    return _adopter(cle, compte, sid, str(i), veut["nom"])


def _deja_la(d: Dict[str, Any], s: Dict[str, Any], la: List[Dict[str, Any]], suivis: set) -> str:
    """Pourquoi ce script ne se crée pas : il est déjà sur MyPuls. "" sinon."""
    k = ss._cle_nom(s["nom"])
    # Une autre fiche attend encore sa réponse. La liste peut ne pas
    # montrer sa création avant plusieurs minutes.
    for y in d["scripts"].values():
        demande = (y.get("porte") or {}).get("creer")
        if demande and y["cle"] != s["cle"] and ss._cle_nom(demande["nom"]) == k:
            return "Une autre fiche de ce nom est en cours de création sur MyPuls."
    eux = [x for x in la if ss.marque(x.get("name")) and ss._cle_nom(x["name"]) == k]
    if len(eux) > 1:
        return f"MyPuls a {len(eux)} scripts de ce nom : renomme ou efface là-bas celui qui est en trop."
    if eux and str(eux[0].get("id")) in suivis - {str(s.get("mypuls"))}:
        return "Le script de ce nom sur MyPuls suit déjà une autre fiche du site : renomme l'une des deux."
    if eux and sum(1 for y in d["scripts"].values() if ss.marque(y["nom"]) and ss._cle_nom(y["nom"]) == k) > 1:
        return "MyPuls a déjà un script de ce nom, et plusieurs fiches du site le portent : renomme celle qui est en trop."
    if eux:
        return "MyPuls a déjà un script de ce nom : le site le relie à la prochaine lecture."
    origine = next((x for x in la if s.get("mypuls") and str(x.get("id")) == str(s["mypuls"])), None)
    return "" if not origine else (f"Cette fiche vient de « {origine.get('name')} », toujours sur MyPuls : " + (
        "le site le relie à la prochaine lecture." if ss.marque(origine.get("name")) else "ajoute ONLYCHAT à son titre là-bas pour que le site le suive."))


def _adopter(cle: str, compte: int, sid: str, i: str, nom: str) -> bool:
    """Le numéro du script créé, noté tout de suite. `neuf` : allumé et vide,
    aucune étape avant de l'avoir relu éteint."""
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if s:
            s["mypuls"], s["porte"] = i, {k: v for k, v in (s.get("porte") or {}).items() if k != "creer"}
            s["mp"] = {"id": i, "titre": nom, "maj": "", "actif": True, "base": ss._vu(ss._vide(nom)), "ligne": "", "lu": 0, "neuf": True, "cree_ici": True}
            for e in s["etapes"] + ((s["porte"].get("envoi") or {}).get("etapes") or []):
                e["mp_id"] = ""                 # les numéros d'une copie d'avant, effacée là-bas
            # sinon « Tout importer » le reprenait comme un script de plus
            d["importes"] = sorted({*(d.get("importes") or []), f"mypuls:{i}"})
            ss._ecrire(cle, d)
    if not s:
        _eteindre_perdu(cle, compte, i, nom)
        return False
    _ECRIT[(cle, i)] = time.time()
    return True


def _eteindre_perdu(cle: str, compte: int, i: str, nom: str) -> None:
    """La fiche a disparu du site pendant la création : personne d'autre ne sait
    que ce script vient d'être créé allumé. Éteint s'il est encore vide et porte
    la marque, et dit dans tous les cas."""
    qui, allume = {"creator_id": compte, "script_id": _natif(i)}, True
    for _ in range(4):
        try:
            r = ss._mp_patient("get_script", qui, PATIENCE)
            script = r.get("script") or {}
            allume = script.get("active") is not False
            if script.get("active") is not True or str(script.get("id")) != i or r.get("steps") != [] or script.get("name") != nom or not ss.marque(nom):
                break
            ss._mp("update_script", {**qui, "active": False})
        except ss.Refus:
            ss._pause(20)
    print(f"[scripts] {cle} « {nom} » : la fiche a disparu du site pendant sa création sur MyPuls ; le script vide y reste, "
          + ("ALLUMÉ : éteins-le là-bas." if allume else "éteint."), flush=True)


# ------------------------------------------------------------- la file ----

def _reglages() -> Dict[str, Any]:
    # le fichier abîmé ne rallume jamais la création par sa copie .prev
    d = safe_json.load_reglages(ss.DOSSIER / "_mypuls.json", {}, tuple(f"{f.stem}.creer" for f in ss.DOSSIER.glob("*.json")))
    return d if isinstance(d, dict) else {}


def reglage(cle: str, creer: Optional[bool] = None) -> Dict[str, Any]:
    """« creer » commande les créations et les mises à jour sur MyPuls.
    Éteint par défaut, model par model. Avec `creer`, le change."""
    with ss._VERROU:
        d = _reglages()
        if creer is not None:
            d[cle] = {**(d.get(cle) or {}), "creer": bool(creer)}
            ss.DOSSIER.mkdir(parents=True, exist_ok=True)
            if not safe_json.write(ss.DOSSIER / "_mypuls.json", d):
                raise ss.Refus("Écriture impossible sur le serveur : le réglage n'a pas changé.")
        return {"creer": (d.get(cle) or {}).get("creer") is True, "ici": ACTIF}


def _part_seul(s: Dict[str, Any], creer: bool) -> bool:
    """Ce script se copie sans qu'on le demande : le réglage est allumé pour la
    model, et OnlyChat a déjà cette version-là. Pas un brouillon : OnlyChat ne
    connaît pas les lignes bleues, « pareil » là-bas ne dit rien d'elles."""
    return bool(creer and ss.marque(s["nom"]) and not s.get("prive") and not s.get("brouillon") and ss.etat_de(s) == "pareil")


def _attente(p: Dict[str, Any]) -> float:
    """Combien attendre avant de redemander le même refus. (Une confirmation
    attendue, elle, ne s'espace pas : le script peut s'éteindre là-bas.)"""
    return REFUS_S if p.get("genre") == "allume" else min(REFUS_S * 2 ** min(max(int(p.get("essais") or 1), 1) - 1, 5), REFUS_MAX_S)


def _a_porter(s: Dict[str, Any], creer: bool, inverse: Dict[str, str]) -> bool:
    """Ce script est-il dans la file ?"""
    mp, p, src = s.get("mp") or {}, s.get("porte") or {}, _source(s)
    if mp.get("en_vol") or mp.get("neuf"):
        return True                             # commencé : se finit, quoi qu'il arrive
    if mp.get("absent") or mp.get("conflit") or p.get("genre") == "arret":
        return False
    if p.get("creer"):
        return True
    if src is None:
        return False                            # un brouillon : il attend d'être envoyé
    # le même refus de MyPuls, sur la même version, n'est pas redemandé à chaque relecture
    if p.get("genre") in ("refus", "allume", "confirmer") and p.get("v") == src.get("v", 1) and time.time() - float(p.get("le") or 0) < _attente(p):
        return False
    return bool(p.get("demande") or src is not s or (_part_seul(s, creer) and not (mp and _porte_tout(s, inverse))))


def _a_faire(cle: str, d: Dict[str, Any]) -> List[str]:
    creer, inverse = reglage(cle)["creer"], {b: a for a, b in d["paires"].items()}
    return [sid for sid, s in d["scripts"].items() if (_a_porter(s, creer, inverse) if creer else _a_eteindre(s))]


def _tourner(cle: str) -> None:
    """Le fil d'une model : un script après l'autre, une écriture à la fois."""
    essais = 0
    try:
        while True:
            _ENCORE.discard(cle)
            panne = False
            for sid in _a_faire(cle, ss.lire(cle)):
                _EN_COURS.add((cle, sid))
                try:
                    _porter(ss.model(cle), sid)
                except (Attendre, ss.Refus, ss.oc.Erreur) as e:
                    panne = True
                    _raison(cle, sid, "attente", _dit(e))
                except Exception as e:                             # noqa: BLE001
                    panne = True
                    print(f"[scripts] {cle} écriture sur MyPuls : {ss._sans_adresse(e)}", flush=True)
                    _raison(cle, sid, "attente", f"le site n'y arrive pas ({type(e).__name__})")
                finally:
                    i = ((ss.lire(cle)["scripts"].get(sid) or {}).get("mp") or {}).get("id")
                    if i:
                        _ECRIT[(cle, i)] = time.time()
                    _EN_COURS.discard((cle, sid))
            essais += 1
            if panne and essais <= REESSAIS:
                for _ in range(6 * essais):
                    if cle not in _ENCORE:      # (une demande de la personne n'attend pas la fin de la pause)
                        ss._pause(10)
                continue
            with ss._VERROU:
                if cle not in _ENCORE:
                    _FILS.discard(cle)
                    return
    except BaseException:                       # (pas `finally` : le verrou rendu, un nouveau fil a pu prendre la place)
        _FILS.discard(cle)
        raise


def passage(cle: str) -> None:
    """Après chaque relecture, et après chaque demande : ce qui est à porter
    part, en fond. Ne fait rien s'il n'y a rien."""
    if not ACTIF:
        return
    with ss._VERROU:
        if cle in _FILS:
            _ENCORE.add(cle)
            return
        try:
            if not _a_faire(cle, ss.lire(cle)):
                return
        except Exception as e:                                     # noqa: BLE001
            # (appelé à la fin d'une relecture : elle a réussi, elle ne doit pas passer pour ratée)
            print(f"[scripts] {cle} : file MyPuls pas lue ({ss._sans_adresse(e)})", flush=True)
            return
        _FILS.add(cle)
    _lancer(lambda: _tourner(cle), f"scripts-mypuls-{cle}")


def demander(cle: str, sid: str, confirme: bool = False, vue: Any = None, parti: Optional[Tuple[float, Dict[str, Any]]] = None) -> None:
    """La personne vient d'envoyer ce script (OnlyChat l'a pris), ou de cliquer
    « porter » : la fiche telle qu'elle est devient la version envoyée, ce n'est
    plus un brouillon. La demande est dans la fiche : elle survit à un
    redémarrage. `confirme` ne vaut que pour la version qu'elle a sous les yeux
    (`vue`, son numéro : une retouche faite entre la fenêtre et le clic n'a pas
    été montrée). `parti` : quand l'envoi à OnlyChat a commencé, et la version
    partie. Une version gardée ici pendant ce temps n'est pas celle-là."""
    if not ACTIF:
        return
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            return
        if (confirme or vue is not None) and vue != s.get("v", 1):
            raise ss.Refus("Ce script a changé entre-temps : recharge la page.")
        active = reglage(cle)["creer"]
        if not active and not parti:
            return
        p = s.setdefault("porte", {})
        # La réponse d’OnlyChat peut arriver après un envoi direct plus récent.
        # Même terminé (demande effacée), celui-ci ne doit jamais être défait.
        if parti and float(p.get("dernier") or 0) > parti[0]:
            s.pop("part", None)
            return ss._ecrire(cle, d)
        p["dernier"] = parti[0] if parti else time.time()
        for k in ("raison", "genre", "v", "essais"):
            p.pop(k, None)
        s.pop("part", None)                     # (OnlyChat l'a prise, et c'est su : voir scripts_site._envoyer)
        if parti and float(s.get("brouillon") or 0) >= parti[0]:
            numeros = {e["cle"]: e.get("mp_id") or "" for e in ((p.get("envoi") or {}).get("etapes") or []) + s["etapes"]}
            p["envoi"] = {**parti[1], "etapes": [{**e, "mp_id": numeros.get(e["cle"]) or e["mp_id"]} for e in parti[1]["etapes"]]}
        else:
            s.pop("brouillon", None)
            p.pop("envoi", None)
        if active:
            p["demande"] = time.time()
        if confirme:
            p["confirme"] = s.get("v", 1)
        try:
            ss._ecrire(cle, d)
        except ss.Refus as e:
            # (l'envoi à OnlyChat, lui, est fait : le dire raté ferait recliquer)
            print(f"[scripts] {cle} « {s['nom']} » : copie MyPuls pas mise en file ({e})", flush=True)
            return
    passage(cle)


def annuler(cle: str, sid: str, vue: Any) -> None:
    """« Annuler » dans la fenêtre de confirmation : la version montrée n'est plus
    demandée. Elle le restait, et partait d'elle-même le jour où quelqu'un
    éteignait le script là-bas. Déjà en route, ou plus la même : rien à annuler.
    La fiche redevient un brouillon, sinon la copie automatique la renverrait."""
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        mp = (s or {}).get("mp") or {}
        # (en cours de lecture seulement : le moteur le voit avant sa première écriture)
        if not s or vue != s.get("v", 1) or not mp or any(mp.get(k) for k in ("en_vol", "neuf", "copie")):
            return
        if s.get("brouillon"):
            return                              # (rien n'était demandé pour elle ; une version envoyée avant se finit)
        oublier(s)
        s.pop("part", None)
        s["brouillon"] = time.time()
        plus_brouillon(s, {b: a for a, b in d["paires"].items()})
        ss._ecrire(cle, d)


def demarrer() -> None:
    """Au démarrage du site, sur le serveur : reprend ce qu'une coupure a laissé."""
    global ACTIF
    ACTIF = True
    for f in ss.DOSSIER.glob("*.json"):
        x = safe_json.load(f, None) if not f.stem.startswith("_") else None
        if isinstance(x, dict) and isinstance(x.get("scripts"), dict):
            passage(f.stem)


def laisses(cle: str, d: Dict[str, Any], tous: List[Dict[str, Any]], depuis: Optional[float]) -> set:
    """Les scripts de MyPuls que la relecture ne doit pas toucher : ceux qu'on
    écrit, et ceux écrits depuis que cette relecture a commencé (`depuis`) — ce
    qu'elle en a lu est une version d'avant, le site la « suivrait » en défaisant
    le travail. Un script qu'on vient de créer sans en connaître encore le numéro
    se reconnaît à son nom : sinon il devenait une deuxième fiche."""
    ids, noms = set(), set()
    for sid, s in d["scripts"].items():
        mp = s.get("mp") or {}
        if mp and (mp.get("en_vol") or mp.get("neuf") or (cle, sid) in _EN_COURS or _ECRIT.get((cle, mp["id"]), 0) >= (depuis or time.time())):
            ids.add(mp["id"])
        noms.add(((s.get("porte") or {}).get("creer") or {}).get("nom"))
    return ids | {str(x["id"]) for x in tous if str(x.get("name") or "").strip() in noms}


def homonyme(d: Dict[str, Any], x: Dict[str, Any], tous: List[Dict[str, Any]], sauf: Any = None) -> Optional[Dict[str, Any]]:
    """La fiche du site qui porte déjà, avec la marque, le nom de ce script de
    MyPuls, sans lui être reliée (`sauf` : à part sa copie brute). Seulement si ce nom est unique de chaque
    côté : sinon le site ne choisit pas."""
    k = ss._cle_nom(x.get("name"))
    eux = [y for y in d["scripts"].values() if y is not sauf and ss.marque(y["nom"]) and ss._cle_nom(y["nom"]) == k]
    seul = sum(1 for y in tous if ss.marque(y.get("name")) and ss._cle_nom(y["name"]) == k) == 1
    return eux[0] if seul and len(eux) == 1 and not eux[0].get("mp") and not eux[0].get("prive") else None


# ------------------------------------------------------------- l'écran ----

def etat(cle: str, s: Dict[str, Any], inverse: Dict[str, str], creer: bool, onlychat: bool = True) -> Dict[str, Any]:
    """Où en est la copie MyPuls d'un script : pareil · a_porter · en_cours ·
    refus · conflit · absent · sans_copie · allume · brouillon (gardé ici, pas
    encore envoyé). `confirmer` : ce refus-là attend seulement qu'on confirme.
    Rien n'est relu."""
    mp, p = s.get("mp") or {}, s.get("porte") or {}
    envoi, arrete = p.get("envoi") if s.get("brouillon") else None, p.get("genre") in ("refus", "allume", "confirmer", "arret")

    def dire(e: str, raison: str = "") -> Dict[str, Any]:
        # `attend` : son tour vient sans rien cliquer ; l'écran suit, au lieu de demander de l'envoyer
        attend = ACTIF and creer and (bool(envoi) and not arrete if e == "brouillon" else e in ("a_porter", "sans_copie") and not s.get("brouillon")
                            and bool(p.get("demande") or (_part_seul(s, creer) and p.get("genre") != "arret")))
        return {"etat": e, "coupee": not creer, "panne": bool(dite and p.get("genre") == "attente"), "raison": raison, "le": p.get("le") or 0, "attend": attend, "brouillon": bool(s.get("brouillon")),
                "confirmer": e == "refus" and p.get("genre") == "confirmer" and raison == dite}
    dite = str(p.get("raison") or "") if p.get("v") in (None, (envoi or s).get("v", 1)) else ""
    if mp.get("absent"):
        return dire("absent", "effacé sur MyPuls : le site ne le refait pas tout seul")
    if mp.get("conflit"):
        return dire("conflit", dite or "changé ici et sur MyPuls : choisis la version à garder")
    if not creer and _a_eteindre(s):
        return dire("refus", dite or "Vérifie sur MyPuls si le script vide est encore allumé.")
    if not creer and mp.get("en_vol"):
        return dire("a_porter", "La copie MyPuls est éteinte pour cette model.")
    if p.get("creer") and p.get("genre") == "refus":
        return dire("refus", dite)
    if creer and ((cle, s["cle"]) in _EN_COURS or mp.get("en_vol") or mp.get("neuf") or _se_cree(p)):
        return dire("en_cours", dite)
    non = _empeche({"onlychat": onlychat}, s)
    if not mp and (non or not creer):
        return dire("sans_copie", non or "pas encore sur MyPuls (la création est éteinte pour cette model)")
    if non:                             # (sans la marque, sa copie n'est plus relue : « pareil » ne serait pas su)
        return dire("refus", non + " ; sa copie sur MyPuls n'est plus suivie")
    if mp and not envoi and _porte_tout(s, inverse):
        return dire("pareil", "MyPuls ne reçoit que le prix normal. Le prix réduit reste sur OnlyChat." if any(e.get("promo") for e in s["etapes"]) else "")
    if s.get("brouillon") and (mp or envoi or ss.etat_de(s) == "pareil"):
        return dire("brouillon", dite or ("la version envoyée finit de partir ; celle-ci attend d'être envoyée" if envoi else "changé ici, pas encore envoyé"))
    veut = voulu(s, inverse)
    souci = refus(s, veut)
    if souci or (dite and p.get("genre") in ("refus", "confirmer")):
        return dire("refus", " ".join(souci) or dite)
    if mp.get("actif") and p.get("confirme") != s.get("v", 1):
        return dire("allume", dite or "allumé sur MyPuls : rien ne part sans confirmer")
    if not mp:
        return dire("sans_copie", dite or ("création en attente" if p.get("demande") else "se crée après l'envoi à OnlyChat"))
    return dire("a_porter", dite or ("en attente" if p.get("demande") else _dire_sans_numero(veut) if _sans_numero(veut) else "changé ici, pas encore envoyé"))


def agir(cle: str, action: str, sid: str, val: Any) -> Dict[str, Any]:
    """« reglage_mypuls » (val : true, false, ou rien pour lire) ; « porter »
    (val : {essai: true} dit ce qui changerait et rend `v`, la version montrée,
    et `confirmer` s'il faut la montrer avant d'envoyer ; {confirme: true, v: …}
    l'envoie même si le script est allumé là-bas ; {annule: true, v: …} l'oublie)."""
    if action == "reglage_mypuls":
        r = reglage(cle, val if isinstance(val, bool) else None)
        passage(cle)
        return {"mypuls": r}
    val = val if isinstance(val, dict) else {}
    if val.get("annule"):
        annuler(cle, sid, val.get("v"))
    elif not val.get("essai"):
        if not ACTIF:
            raise ss.Refus("La copie vers MyPuls marche seulement sur le site en ligne.")
        demander(cle, sid, val.get("confirme") is True, val.get("v"))
    d = ss.lire(cle)
    s = d["scripts"].get(sid)
    if not s:
        raise ss.Refus("Ce script n'existe plus : recharge la page.")
    inverse = {b: a for a, b in d["paires"].items()}
    mp, porte = s.get("mp") or {}, etat(cle, s, inverse, reglage(cle)["creer"], ss.model(cle)["onlychat"])
    demande = mp and porte["etat"] not in ("pareil", "conflit", "absent") and (s.get("porte") or {}).get("confirme") != s.get("v", 1)
    return {"porte": porte, "changes": changements(s, inverse), "v": s.get("v", 1),
            "confirmer": bool(demande and _jamais_eue(d, mp, _connue(mp.get("base") or {}), voulu(s, inverse)))}


# ------------------------------------------------------------- voir (lecture seule) ----

def voir(cle: str) -> None:
    """Pour contrôler sur de vraies données avant la mise en ligne. N'écrit
    nulle part : toute écriture de fichier lève, et seuls les deux outils de
    lecture de MyPuls peuvent partir."""
    import json
    import acces_mypuls as am

    def interdit(*a: Any, **k: Any) -> None:
        raise RuntimeError("voir : lecture seule")
    for nom in ("write", "write_text"):
        setattr(safe_json, nom, interdit)
    ss._ecrire = interdit

    def nu(p: Any, default: Any = None, **_k: Any) -> Any:      # (safe_json.load répare un fichier abîmé : il écrirait)
        try:
            return json.loads(open(p, encoding="utf-8").read())
        except (OSError, ValueError):
            return default
    safe_json.load = safe_json.load_cached = nu

    def lit(outil: str, a: Dict[str, Any]) -> Dict[str, Any]:
        if outil not in ("list_scripts", "get_script"):
            interdit()
        return am.mcp(outil, a)
    ss._MYPULS, ss._COMPTES = lit, am.comptes
    m = next((x for x in ss.models([]) if x["cle"] == cle), None)
    if not m:
        raise SystemExit(f"model inconnue : {cle}")
    compte, d = ss._mypuls_id(m), ss.lire(cle)
    inverse, creer = {b: a for a, b in d["paires"].items()}, reglage(cle)["creer"]
    la = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE)["scripts"]
    print(f"{m['nom']} ({m['plateforme']}) : {len(la)} scripts sur MyPuls, {len(d['scripts'])} fiches ici, création {'allumée' if creer else 'éteinte'}")
    totaux: collections.Counter = collections.Counter()
    for s in sorted((s for s in d["scripts"].values() if ss.marque(s["nom"])), key=lambda s: s["nom"]):
        mp, veut = s.get("mp") or {}, voulu(s, inverse)
        e = etat(cle, s, inverse, creer, m["onlychat"])
        totaux[e["etat"]] += 1
        dit = [f"copie {mp.get('id') or 'aucune'}", e["etat"] + (f" ({e['raison']})" if e["raison"] else "")]
        x = next((x for x in la if str(x["id"]) == mp.get("id")), None)
        if x:
            r = ss._mp_patient("get_script", {"creator_id": compte, "script_id": x["id"]}, PATIENCE)
            sm = ss._de_mypuls(x, r) or ss._vide(str(x["name"]).strip())
            dit.append("allumé" if r["script"].get("active") else "éteint")
            if not isinstance(r["script"].get("active"), bool) or r["script"].get("name") != x["name"] or not all(str(e.get("id") or "") for e in r["steps"]):
                dit.append("ATTENTION : get_script ne rend pas le nom, l'interrupteur ou les numéros, le site refuserait d'écrire")
            dit.append("connu" if ss._meme_vue(mp.get("base"), ss._vu(sm)) else "A BOUGÉ LÀ-BAS depuis la dernière lecture")
            dit.append("là-bas : " + (", ".join(f"{n} {k}" for k, n in compter(_la_bas(r), veut).items()) or "rien à changer"))
        elif not mp:
            eux = [y for y in la if ss.marque(y["name"]) and ss._cle_nom(y["name"]) == ss._cle_nom(s["nom"])]
            double = {str(y["id"]) for y in eux} & {(z.get("mp") or {}).get("id") for z in d["scripts"].values()}
            dit.append(f"{len(eux)} script(s) de ce nom là-bas, " + ("DOUBLE : suivi par une autre fiche" if double else "pas relié(s)") if eux else f"à créer : {len(veut['lignes'])} lignes")
        souci = refus(s, veut) + ([_dire_sans_numero(veut)] if _sans_numero(veut) else [])
        print(f"- {s['nom']}\n    " + " | ".join(dit) + "".join("\n    REFUS " + t for t in souci))
    print("en tout :", dict(totaux))


def main(argv: List[str]) -> None:
    if len(argv) != 2 or argv[0] != "voir":
        raise SystemExit("python scripts_mypuls.py voir <model>")
    voir(argv[1])


if __name__ == "__main__":
    import sys
    import scripts_mypuls       # le module que scripts_site connaît, pas cette copie-ci (« __main__ »)
    scripts_mypuls.main(sys.argv[1:])
