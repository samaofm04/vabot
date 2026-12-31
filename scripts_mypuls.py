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
#: Un refus que seul MyPuls connaît (son message, un média sans numéro) n'est pas redemandé avant.
REFUS_S = 600
#: Après une panne, le fil réessaie de lui-même : 1 min, 2, 3… puis attend la prochaine relecture.
REESSAIS = 5
_PERDU = re.compile(r"ne répond pas|illisible|HTTP 5", re.I)
_DEBIT = re.compile(r"rate limit", re.I)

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


def voulu(s: Dict[str, Any], inverse: Dict[str, str]) -> Dict[str, Any]:
    """Le script du site tel que MyPuls doit le porter : son nom, et la suite
    des messages. Une ligne qui a une `cle` est une étape ; les autres sont les
    lignes bleues du chatteur, que MyPuls est seul à lui montrer. L'inverse de
    scripts_site._de_mypuls."""
    out: List[Dict[str, Any]] = []

    def bleues(l: Any) -> None:
        out.extend({"texte": _t(x), "prix": 0, "medias": []} for x in l or [] if _t(x))
    bleues(s.get("debut"))
    for n, e in enumerate(s["etapes"], 1):
        out.append({"cle": e["cle"], "mp_id": e.get("mp_id") or "", "titre": f"Étape {n}", "texte": _t(e["message"]), "prix": prix(e["prix"]),
                    "medias": [x["id"] if x["src"] == "mym" else inverse.get(x["id"], "oc:" + x["id"]) for x in e["medias"]]})
        bleues(e.get("entre"))
    bleues(s.get("fin"))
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


def _porte_tout(s: Dict[str, Any], inverse: Dict[str, str]) -> bool:
    """MyPuls porte-t-il déjà tout ce que le site veut, lignes bleues comprises
    (etat_mp ne les regarde pas) ? D'après la version connue, sans rien relire."""
    return suivante(_connue((s.get("mp") or {}).get("base") or {}), voulu(s, inverse)) is None


def changements(s: Dict[str, Any], inverse: Dict[str, str]) -> List[Dict[str, Any]]:
    """Ce qu'une écriture changerait là-bas, dans la forme de differences()
    (`avant` : MyPuls, `apres` : le site), pour la fenêtre de confirmation."""
    la, veut, out = _connue((s.get("mp") or {}).get("base") or {}), voulu(s, inverse), []
    if la["nom"] != veut["nom"]:
        out.append({"ou": 0, "quoi": "nom", "avant": la["nom"], "apres": veut["nom"]})
    a, b = ([x for x in l if x["medias"] or "cle" in x] for l in (la["lignes"], veut["lignes"]))
    for i in range(max(len(a), len(b))):
        if i >= len(a) or i >= len(b):
            out.append({"ou": i + 1, "quoi": "ajoutee" if i >= len(a) else "retiree", "avant": a[i]["texte"] if i < len(a) else "",
                        "apres": b[i]["texte"] if i < len(b) else ""})
            continue
        for k, quoi in (("texte", "message"), ("prix", "prix"), ("medias", "medias")):
            if a[i][k] != b[i][k]:
                out.append({"ou": i + 1, "quoi": quoi, "avant": len(a[i][k]) if k == "medias" else a[i][k], "apres": len(b[i][k]) if k == "medias" else b[i][k]})
    x, y = ([z["texte"] for z in l if not (z["medias"] or "cle" in z)] for l in (la["lignes"], veut["lignes"]))
    if x != y:
        out.append({"ou": 0, "quoi": "bleues", "avant": len(x), "apres": len(y)})
    elif not out and not _porte_tout(s, inverse):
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
    ss._mp_patient(outil, {**qui, **a}, PATIENCE)


def _ou(op: Dict[str, Any]) -> str:
    return "le nom" if op["quoi"] == "nom" else "l'ordre" if op["quoi"] == "ranger" else f"« {op['titre']} »"


def _dit(e: BaseException) -> str:
    return ss._ADRESSE.sub("<adresse>", str(e))[:300]


def _raison(cle: str, sid: str, genre: str, texte: str) -> None:
    """Note dans la fiche pourquoi ce script n'est pas porté, et le dit au
    journal. `genre` : refus (il faut changer quelque chose) · allume (il faut
    confirmer) · attente · arret (il ne repart plus tout seul, seulement sur un clic)."""
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            return
        p = s.setdefault("porte", {})
        if (p.get("raison"), p.get("genre"), p.get("v")) != (texte, genre, s.get("v", 1)) or genre != "attente":
            p.update(raison=texte, genre=genre, v=s.get("v", 1), le=time.time())
            ss._ecrire(cle, d)
    ss._dire(f"mypuls-{cle}-{sid}", f"[scripts] {cle} « {s['nom']} » pas porté sur MyPuls : {texte}")


def _empeche(m: Dict[str, Any], s: Dict[str, Any]) -> str:
    return ("cette model ne passe pas par OnlyChat, MyPuls y est la source" if not m.get("onlychat")
            else "gardé seulement sur le site" if s.get("prive") else "" if ss.marque(s["nom"]) else "sans ONLYCHAT dans le titre, il reste sur le site")


def _porter(m: Dict[str, Any], sid: str) -> None:
    """Porte un script, écriture par écriture, jusqu'à ce que MyPuls dise la
    même chose que le site. Chaque tour relit le script là-bas."""
    cle, compte = m["cle"], ss._compte_mypuls(m)
    if compte is None:                          # (rien à réessayer en boucle : il faut d'abord relier un compte)
        return _raison(cle, sid, "refus", f"{m['nom']} n'a pas de compte relié sur MyPuls.")
    veut: Optional[Dict[str, Any]] = None
    v0, ecritures, rates, cherche = 0, 0, 0, False
    erreur: Optional[ss.Refus] = None
    for _ in range(1000):
        s = ss.lire(cle)["scripts"].get(sid)
        if not s:
            return
        if not s.get("mp"):
            if not _creer(m, compte, sid):
                return
            continue
        mp = s["mp"]
        if mp.get("absent") or (mp.get("conflit") and not mp.get("en_vol")):
            return
        try:
            r = ss._mp_patient("get_script", {"creator_id": compte, "script_id": _natif(mp["id"])}, PATIENCE)
        except ss.Refus:
            if _efface(cle, sid, compte, mp["id"]):
                return
            raise
        if not isinstance(r.get("steps"), list) or not isinstance((r.get("script") or {}).get("active"), bool) or not r["script"].get("name"):
            raise Attendre("MyPuls n'a pas rendu le nom, les étapes ou l'interrupteur de ce script : rien n'est écrit.")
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
                    for x in s["etapes"] + (veut["lignes"] if veut else []):
                        if x.get("cle") == vol["op"]["cle"]:
                            x["mp_id"] = numero
            elif vol and not _est(vol["avant"], la):
                # Ni avant, ni après : quelqu'un d'autre écrit en même temps, ou
                # MyPuls a gardé autre chose. La version connue reste celle
                # d'avant : la relecture propose les deux. Et ça ne repart plus
                # tout seul : un texte que MyPuls garderait autrement serait
                # sinon renvoyé, et ajouté, à chaque passage.
                mp.update(lu=0, ligne="")
                for k in ("demande", "confirme"):
                    p.pop(k, None)
                ss._ecrire(cle, d)
                return _raison(cle, sid, "arret", f"quelqu'un a changé ce script sur MyPuls pendant l'écriture, ou MyPuls a gardé autrement {_ou(vol['op'])}")
            elif vol:
                rates += 1
                if rates >= 3 or (erreur and not _PERDU.search(str(erreur))):
                    ss._ecrire(cle, d)
                    return _raison(cle, sid, "refus", f"{_ou(vol['op'])} : {_dit(erreur) if erreur else 'MyPuls dit que c’est fait, et rien n’a changé là-bas'}")
            if mp.get("conflit"):
                return ss._ecrire(cle, d)       # (réuni à un autre script pendant une coupure : il choisit d'abord)
            if mp.get("neuf"):
                # Créé ALLUMÉ et vide par create_script : éteint, et relu éteint
                # et vide, avant la première étape.
                if not ss.marque(la["nom"]):
                    mp.pop("neuf")              # quelqu'un l'a renommé aussitôt : il est à lui
                    mp.update(lu=0, ligne="")
                    ss._ecrire(cle, d)
                    return _raison(cle, sid, "refus", "le script que le site vient de créer sur MyPuls a perdu ONLYCHAT dans son titre avant d'être éteint : "
                                                      "le site n'y touche plus. " + ("Éteins-le là-bas." if allume else ""))
                if allume:
                    eteindre = True
                    rates += 1
                    if rates > 5:
                        raise Attendre("créé sur MyPuls, mais pas encore éteint là-bas : aucune étape n'est ajoutée.")
                else:
                    mp.pop("neuf")
                    rates = 0
            if eteindre:
                ss._ecrire(cle, d)
            elif ss._vu(sm) != mp.get("base"):
                # Changé là-bas depuis la dernière lecture : rien n'est écrit. La
                # relecture suivante le prend (lue en entier, même si la ligne de
                # list_scripts n'a pas bougé), puis ce script repart.
                mp.update(lu=0, ligne="")
                ss._ecrire(cle, d)
                return _raison(cle, sid, "attente", "ce script a changé sur MyPuls : le site relit d'abord cette version")
            else:
                non = _empeche(m, s)
                if veut is None:
                    veut, v0 = voulu(s, {b: a for a, b in d["paires"].items()}), s.get("v", 1)
                op = None if non else suivante(la, veut)
                if non or not op:
                    fini = s.get("v", 1) == v0
                    if fini:
                        for k in ("demande", "confirme", "raison", "genre", "v"):
                            p.pop(k, None)
                        mp.pop("copie", None)
                        p["le"] = time.time()
                        if not non:
                            fin_unique(s)       # (même place à l'écran : `v` ne bouge pas)
                    ss._ecrire(cle, d)
                    if not fini:
                        veut = None             # la fiche a changé pendant l'écriture : un tour de plus
                        continue
                    ss._dire(f"mypuls-{cle}-{sid}", "")
                    if ecritures:
                        print(f"[scripts] {cle} « {s['nom']} » porté sur MyPuls : {ecritures} écriture(s), relu pareil", flush=True)
                    return
                chercher = _sans_numero(veut)
                souci = refus(s, veut) + ([_dire_sans_numero(veut)] if chercher and cherche else [])
                if not ss.marque(la["nom"]):
                    souci = ["sur MyPuls, ce script n'a plus ONLYCHAT dans son titre : le site n'y touche pas."]
                elif any(e.get("branch_id") or e.get("path_id") for e in r["steps"]) or r.get("branches") or r["script"].get("branches"):
                    souci = ["ce script a des branches sur MyPuls : le site ne sait pas les écrire."]
                genre = "refus"
                if not souci and not chercher and p.get("confirme") != v0:
                    if allume:
                        genre, souci = "allume", ["ce script est allumé sur MyPuls : regarde ce qui change, puis confirme."]
                    else:
                        x = next((x for x in (la["lignes"][j] for j in _marier(la["lignes"], veut["lignes"], veut["a_part"])[1])
                                  if x["medias"] and not _deja_eue(d, mp, x["id"])), None)
                        if x:
                            souci = [f"MyPuls a une étape que le site n'a jamais eue (« {x['texte'][:40]} ») : confirme pour la retirer là-bas."]
                if souci or chercher:
                    ss._ecrire(cle, d)
                    if souci:
                        return _raison(cle, sid, genre, " ".join(souci))
                else:
                    if not mp.get("copie") and la["lignes"]:
                        ss._jeter(d, {**sm, "cle": sid, "brut": {"script": r["script"], "steps": r["steps"]}}, "version de MyPuls avant d'y écrire")
                        mp["copie"] = time.time()
                    mp["en_vol"] = {"op": op, "avant": la, "apres": appliquer(la, op), "le": time.time()}
                    ss._ecrire(cle, d)
        if chercher:
            _retrouver(m, s, chercher)
            cherche, veut = True, None
            continue
        _ECRIT[(cle, mp["id"])] = time.time()
        try:
            if eteindre:
                ss._mp_patient("update_script", {"creator_id": compte, "script_id": _natif(mp["id"]), "active": False}, PATIENCE)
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
    intention = (s.get("porte") or {}).get("creer")
    veut = voulu(s, {b: a for a, b in d["paires"].items()})
    if not intention:
        if _empeche(m, s) or not reglage(cle)["creer"]:
            with ss._VERROU:
                d = ss.lire(cle)
                if (d["scripts"].get(sid) or {}).get("porte"):
                    d["scripts"][sid]["porte"].pop("demande", None)
                    ss._ecrire(cle, d)
            return False
        if _sans_numero(veut):
            _retrouver(m, s, _sans_numero(veut))
            veut = voulu(s, {b: a for a, b in ss.lire(cle)["paires"].items()})
        souci = refus(s, veut) + ([_dire_sans_numero(veut)] if _sans_numero(veut) else [])
        if souci:
            _raison(cle, sid, "refus", " ".join(souci))
            return False
    la = ss._mp_patient("list_scripts", {"creator_id": compte}, PATIENCE).get("scripts")
    if not isinstance(la, list):
        raise Attendre("MyPuls n'a pas rendu la liste de ses scripts : rien n'est créé.")
    suivis = {str(x) for y in ss.lire(cle)["scripts"].values() for x in ((y.get("mp") or {}).get("id"), y.get("mypuls")) if x}
    if intention:
        eux = [x for x in la if str(x.get("name") or "").strip() == intention["nom"] and str(x.get("id")) not in suivis]
        if len(eux) > 1:
            _raison(cle, sid, "refus", f"MyPuls a {len(eux)} scripts nommés « {intention['nom']} » : le site ne choisit pas. Efface celui qui est en trop là-bas.")
            return False
        if eux:
            r = ss._mp_patient("get_script", {"creator_id": compte, "script_id": eux[0]["id"]}, PATIENCE)
            if r.get("steps") == []:
                return _adopter(cle, compte, sid, str(eux[0]["id"]), intention["nom"])
        elif time.time() - float(intention.get("le") or 0) < DELAI_CREER_S:
            raise Attendre("création demandée à MyPuls, réponse perdue : le site vérifie avant de recommencer.")
        with ss._VERROU:
            d = ss.lire(cle)
            if sid in d["scripts"]:
                d["scripts"][sid].get("porte", {}).pop("creer", None)
                ss._ecrire(cle, d)
        if not eux:
            return _creer(m, compte, sid)       # vraiment pas passée : on repart du début, contrôles compris
        # rempli : ce n'est pas celui qu'on a créé. La relecture le reliera par son nom.
    deja = _deja_la(ss.lire(cle), s, la, suivis)
    if deja:
        _raison(cle, sid, "refus", deja + " Le site n'en crée pas d'autre.")
        return False
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s or s.get("mp"):
            return bool(s)
        s.setdefault("porte", {})["creer"] = {"nom": veut["nom"], "le": time.time()}
        ss._ecrire(cle, d)
    try:
        r = ss._mp_patient("create_script", {"creator_id": compte, "name": veut["nom"], "sequence": True}, PATIENCE)
    except ss.Refus as e:
        with ss._VERROU:                        # le délai compte depuis le dernier essai : le débit a pu prendre des minutes
            d = ss.lire(cle)
            c = ((d["scripts"].get(sid) or {}).get("porte") or {}).get("creer")
            if c:
                c["le"] = time.time()
                ss._ecrire(cle, d)
        raise Attendre(f"création sur MyPuls sans réponse claire ({_dit(e)}) : le site vérifie avant de recommencer.")
    i = (r.get("script") or r).get("id") or r.get("script_id")
    if not i:
        raise Attendre("MyPuls n'a pas donné le numéro du script créé : le site le retrouve par son nom.")
    return _adopter(cle, compte, sid, str(i), veut["nom"])


def _deja_la(d: Dict[str, Any], s: Dict[str, Any], la: List[Dict[str, Any]], suivis: set) -> str:
    """Pourquoi ce script ne se crée pas : il est déjà sur MyPuls. "" sinon."""
    k = ss._cle_nom(s["nom"])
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
            s["mp"] = {"id": i, "titre": nom, "maj": "", "actif": True, "base": ss._vu(ss._vide(nom)), "ligne": "", "lu": 0, "neuf": True}
            for e in s["etapes"]:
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
            allume = (r.get("script") or {}).get("active") is not False
            if not allume or r.get("steps") != [] or not ss.marque(r["script"].get("name")):
                break
            ss._mp_patient("update_script", {**qui, "active": False}, PATIENCE)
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
    """« creer » : fabriquer sur MyPuls la copie d'un script qui n'en a pas.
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
    model, et OnlyChat a déjà cette version-là."""
    return bool(creer and ss.marque(s["nom"]) and not s.get("prive") and ss.etat_de(s) == "pareil")


def _a_faire(cle: str, d: Dict[str, Any]) -> List[str]:
    creer, inverse, out = reglage(cle)["creer"], {b: a for a, b in d["paires"].items()}, []
    for sid, s in d["scripts"].items():
        mp, p = s.get("mp") or {}, s.get("porte") or {}
        if mp.get("en_vol") or mp.get("neuf"):
            out.append(sid)                     # commencé : se finit, quoi qu'il arrive
            continue
        if mp.get("absent") or mp.get("conflit") or p.get("genre") == "arret":
            continue
        if p.get("creer"):
            out.append(sid)
            continue
        # le même refus de MyPuls, sur la même fiche, n'est pas redemandé à chaque relecture
        if p.get("genre") in ("refus", "allume") and p.get("v") == s.get("v", 1) and time.time() - float(p.get("le") or 0) < REFUS_S:
            continue
        if p.get("demande") or (_part_seul(s, creer) and not (mp and _porte_tout(s, inverse))):
            out.append(sid)
    return out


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


def demander(cle: str, sid: str, confirme: bool = False, vue: Any = None) -> None:
    """La personne vient d'envoyer ce script (OnlyChat l'a pris ou non), ou de
    cliquer « porter ». La demande est dans la fiche : elle survit à un
    redémarrage. `confirme` ne vaut que pour la version qu'elle a sous les yeux
    (`vue`, son numéro : une retouche faite entre la fenêtre et le clic n'a pas
    été montrée)."""
    if not ACTIF:
        return
    with ss._VERROU:
        d = ss.lire(cle)
        s = d["scripts"].get(sid)
        if not s:
            return
        if vue is not None and vue != s.get("v", 1):
            raise ss.Refus("Ce script a changé entre-temps : recharge la page.")
        p = s.setdefault("porte", {})
        for k in ("raison", "genre", "v"):
            p.pop(k, None)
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
    refus · conflit · absent · sans_copie · allume. Rien n'est relu."""
    mp, p = s.get("mp") or {}, s.get("porte") or {}

    def dire(e: str, raison: str = "") -> Dict[str, Any]:
        # `attend` : son tour vient sans rien cliquer ; l'écran suit, au lieu de demander de l'envoyer
        attend = ACTIF and e in ("a_porter", "sans_copie") and bool(p.get("demande") or (_part_seul(s, creer) and p.get("genre") != "arret"))
        return {"etat": e, "raison": raison, "le": p.get("le") or 0, "attend": attend}
    dite = str(p.get("raison") or "") if p.get("v") in (None, s.get("v", 1)) else ""
    if mp.get("absent"):
        return dire("absent", "effacé sur MyPuls : le site ne le refait pas tout seul")
    if mp.get("conflit"):
        return dire("conflit", dite or "changé ici et sur MyPuls : choisis la version à garder")
    if p.get("creer") and p.get("genre") == "refus":
        return dire("refus", dite)
    if (cle, s["cle"]) in _EN_COURS or mp.get("en_vol") or mp.get("neuf") or p.get("creer"):
        return dire("en_cours", dite)
    non = _empeche({"onlychat": onlychat}, s)
    if not mp and (non or not creer):
        return dire("sans_copie", non or "pas encore sur MyPuls (la création est éteinte pour cette model)")
    if non:                             # (sans la marque, sa copie n'est plus relue : « pareil » ne serait pas su)
        return dire("refus", non + " ; sa copie sur MyPuls n'est plus suivie")
    if mp and _porte_tout(s, inverse):
        return dire("pareil")
    veut = voulu(s, inverse)
    souci = refus(s, veut)
    if souci or (dite and p.get("genre") == "refus"):
        return dire("refus", " ".join(souci) or dite)
    if mp.get("actif") and p.get("confirme") != s.get("v", 1):
        return dire("allume", dite or "allumé sur MyPuls : rien ne part sans confirmer")
    if not mp:
        return dire("sans_copie", dite or ("création en attente" if p.get("demande") else "se crée après l'envoi à OnlyChat"))
    return dire("a_porter", dite or ("en attente" if p.get("demande") else _dire_sans_numero(veut) if _sans_numero(veut) else "changé ici, pas encore envoyé"))


def agir(cle: str, action: str, sid: str, val: Any) -> Dict[str, Any]:
    """« reglage_mypuls » (val : true, false, ou rien pour lire) ; « porter »
    (val : {essai: true} dit ce qui changerait et rend `v`, la version montrée ;
    {confirme: true, v: …} l'envoie même si le script est allumé là-bas)."""
    if action == "reglage_mypuls":
        r = reglage(cle, None if val is None else bool(val))
        passage(cle)
        return {"mypuls": r}
    val = val if isinstance(val, dict) else {}
    if not val.get("essai"):
        if not ACTIF:
            raise ss.Refus("La copie vers MyPuls marche seulement sur le site en ligne.")
        demander(cle, sid, val.get("confirme") is True, val.get("v"))
    d = ss.lire(cle)
    s = d["scripts"].get(sid)
    if not s:
        raise ss.Refus("Ce script n'existe plus : recharge la page.")
    inverse = {b: a for a, b in d["paires"].items()}
    return {"porte": etat(cle, s, inverse, reglage(cle)["creer"], ss.model(cle)["onlychat"]), "changes": changements(s, inverse), "v": s.get("v", 1)}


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
            dit.append("connu" if ss._vu(sm) == mp.get("base") else "A BOUGÉ LÀ-BAS depuis la dernière lecture")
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
