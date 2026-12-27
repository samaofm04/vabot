"""Page « Rapport journalier » des managers de chatting.

Demande du proprietaire (21/12/2026) : « trois captures écran par chatter
durant son shift, avec trois ventes et avec une ligne des explications : c'est
quoi l'erreur, une deuxième comment s'améliorer, une troisième des trucs à
rajouter … pour chaque chatter, chaque jour, pour chaque shift, bien
organisé … le manager peut importer des photos. Tout le monde a les mêmes
accès. Un truc par shift … un pour OF et un pour MYM. Même design que le
site. »

UNE FICHE = une capture d'ecran (une vente du chatteur) + trois lignes :
« L'erreur », « Comment s'améliorer », « À rajouter ». Trois fiches par
chatteur, par shift, par marche (OF / MYM), par jour.

LE STOCKAGE. Un JSON par (jour, marche, shift) :
    <racine>/AAAA-MM-JJ/<marche>_<shift>.json
et les images a cote :
    <racine>/AAAA-MM-JJ/captures/<nom genere>
Le nom d'une image est TOUJOURS fabrique ici, jamais celui envoye par le
navigateur : un nom envoye peut contenir « ../ ». Les cles (jour, marche,
shift) passent par une liste fermee pour la meme raison.

ON N'EFFACE JAMAIS UNE IMAGE (regle du site : « le site n'efface jamais un
média »). Remplacer une capture deplace l'ancienne dans
<racine>/AAAA-MM-JJ/corbeille/, et la fiche garde la trace du remplacement.

Ce module ne fait que le stockage et le HTML ; les routes (web_upload.py)
font la session, les droits et les reponses.
"""
from __future__ import annotations

import html
import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

import safe_json

# ─── Les cles ────────────────────────────────────────────────────────────────
MARCHES: Tuple[str, ...] = ("OF", "MYM")
LIBELLES_MARCHES = {"OF": "OnlyFans", "MYM": "MYM"}
#: Heures de Paris. « 20-2 » deborde sur le lendemain : il appartient au jour
#: ou il COMMENCE (voir shift_courant).
SHIFTS: Tuple[str, ...] = ("2-8", "8-14", "14-20", "20-2")
NB_FICHES = 3
#: Presence du chatteur sur le shift, et son partage d'ecran (proprietaire,
#: 21/12/2026 : « absent, en retard, panne de courant, repos » ; « partage
#: ecran, partage partiel, pas de partage, pourquoi »). Vide = pas renseigne.
#: Proprietaire, 27/12/2026 (appel) : « absence justifiee et absence pas
#: justifiee [...] pour faire vraiment la difference », « et retard justifie
#: et retard injustifie ». Les cles d'avant, « absent » et « retard », restent
#: les NON justifies : c'est aussi ce que pose le pointage automatique.
ETATS: Tuple[Tuple[str, str], ...] = (("present", "✅ Présent"),
                                      ("retard_j", "⏱️ Retard justifié"), ("retard", "⏰ Retard non justifié"),
                                      ("absent_j", "📝 Absence justifiée"), ("absent", "❌ Absence non justifiée"),
                                      ("panne", "🔌 Panne de courant"), ("repos", "😴 Repos"))
#: Une absence (justifiee ou non) et un retard justifie demandent le motif.
MOTIF_OBLIGATOIRE = ("absent", "absent_j", "retard_j")
PARTAGES: Tuple[Tuple[str, str], ...] = (("ecran", "🖥️ Partage écran"), ("partiel", "◐ Partage partiel"),
                                         ("aucun", "🚫 Pas de partage"))
#: Proprietaire, 27/12/2026 (dicte) : « il peut etre present et il peut avoir
#: une panne de courant en meme temps ». La panne n'est plus un choix de
#: presence mais une case EN PLUS ; « panne » reste dans ETATS pour relire les
#: rapports d'avant, ou elle remplacait la presence.
ETATS_CHOIX: Tuple[Tuple[str, str], ...] = tuple(x for x in ETATS if x[0] != "panne")
#: Les notes de 1 a 5 du shift (meme dictee : « comportement, qualite de
#: chatting », puis un report global de comment ils vont).
#: « Ajoute un truc, c'est temps de reponse » (meme jour) : note a la main
#: pour l'instant, comme les autres. « Application des consignes » : le
#: chatteur suit-il la remarque qu'on lui a faite.
NOTES: Tuple[Tuple[str, str], ...] = (("comportement", "Comportement"), ("chatting", "Qualité du chatting"),
                                      ("reponse", "Temps de réponse"), ("consignes", "Application des consignes"))
#: La grille des MANAGERS (proprietaire, 27/12/2026, en appel : « une grille
#: de notation aussi pour les managers [...] le temps de reprise des
#: reponses, la qualite de chatting de ses chatteurs, son comportement, pour
#: le partage d'ecran c'est pareil, pour la presence c'est pareil, et
#: l'application des consignes »). Pas de grille pour les mini-boss : « peut-
#: etre pas pour les mini-boss ». Une note par manager et par jour.
NOTES_MANAGERS: Tuple[Tuple[str, str], ...] = (("reprise", "Temps de reprise des réponses"),
                                               ("chatting", "Qualité de chatting de ses chatteurs"),
                                               ("comportement", "Comportement"),
                                               ("consignes", "Application des consignes"))
NOTES_MANAGERS_COURT = {"reprise": "Reprise", "chatting": "Chatting", "comportement": "Comportement", "consignes": "Consignes"}
FICHIER_MANAGERS = "managers.json"
NOTE_LIBS = {1: "Très mauvais", 2: "Mauvais", 3: "Moyen", 4: "Bien", 5: "Excellent"}
GENERAL_MAX = 3000
#: Le commentaire du manager sur le chatteur pendant le shift (proprietaire,
#: 21/12/2026 : « est-ce qu'il a bien travaille, s'il vient en retard, s'il
#: sort, s'il ne fait pas de partage d'ecran »).
COMMENTAIRE_MAX = 1500
CHAMPS: Tuple[Tuple[str, str, str], ...] = (
    ("erreur", "L'erreur", "Ce qui n'allait pas dans la vente"),
    ("ameliorer", "Comment s'améliorer", "Ce qu'il aurait fallu faire"),
    ("ajouter", "À rajouter", "Les trucs à ajouter la prochaine fois"),
)
TEXTE_MAX = 500
NOM_MAX = 80
IMAGE_MAX = 8 * 1024 * 1024
FUSEAU = "Europe/Paris"

#: MyPuls ecrit litteralement ce libelle quand une vente n'est rattachee a
#: personne : ce n'est pas un chatteur, il n'a pas de fiche.
_PAS_UN_CHATTEUR = re.compile(r"^\s*ind[ée]termin[ée]", re.IGNORECASE)

_JOUR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FICHIER_RE = re.compile(r"^(?:OF|MYM)_[0-9]{1,2}-[0-9]{1,2}_[0-2]_[0-9a-f]{16}\.(?:png|jpg|webp)$")
_CONTROLE_RE = re.compile(r"[\x00-\x1f\x7f]")

#: Si None : mypuls.DATA_DIR / "rapports_managers" (importe a la demande, pour
#: que les tests n'aient pas a charger mypuls et ses dependances reseau).
RACINE: Optional[Path] = None

# Deux managers sur le meme shift ecrivent le meme JSON : lecture-modification-
# ecriture sous un verrou, sinon le second efface la fiche du premier.
_VERROU = threading.RLock()


def _e(t) -> str:
    return html.escape(str(t if t is not None else ""), quote=True)


def _racine(racine=None) -> Path:
    if racine is not None:
        return Path(racine)
    if RACINE is not None:
        return Path(RACINE)
    import mypuls  # paresseux : voir RACINE
    return Path(mypuls.DATA_DIR) / "rapports_managers"


def _maintenant(maintenant: Optional[datetime] = None) -> datetime:
    if maintenant is not None:
        return maintenant
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(FUSEAU))
    except Exception:  # noqa: BLE001 — pas de base des fuseaux : heure locale
        return datetime.now()


def _horodatage(maintenant: Optional[datetime] = None) -> str:
    return _maintenant(maintenant).replace(microsecond=0).isoformat()


# ─── Validation ──────────────────────────────────────────────────────────────
def jour_valide(jour) -> bool:
    """Une date ISO AAAA-MM-JJ qui existe vraiment, rien d'autre."""
    if not isinstance(jour, str) or not _JOUR_RE.match(jour):
        return False
    try:
        date.fromisoformat(jour)
    except ValueError:
        return False
    return True


def cles_valides(jour, marche, shift) -> bool:
    """True seulement pour un jour ISO, un marche de MARCHES et un shift de
    SHIFTS. Tout le reste (« ../ », « OF/../x », « 2-8.json »…) est refuse :
    ces trois valeurs fabriquent un chemin de fichier."""
    return jour_valide(jour) and marche in MARCHES and shift in SHIFTS


def _verifier_cles(jour, marche, shift) -> None:
    if not jour_valide(jour):
        raise ValueError("Date invalide : attendu AAAA-MM-JJ.")
    if marche not in MARCHES:
        raise ValueError("Marché inconnu : OF ou MYM.")
    if shift not in SHIFTS:
        raise ValueError("Shift inconnu : " + ", ".join(SHIFTS) + ".")


def _index(index) -> int:
    try:
        i = int(str(index).strip())
    except (TypeError, ValueError):
        raise ValueError("Numéro de fiche invalide.") from None
    if not 0 <= i < NB_FICHES:
        raise ValueError("Numéro de fiche invalide (1 à 3).")
    return i


def nettoyer_nom(nom) -> str:
    """Le nom d'un chatteur tel qu'on le range : espaces resserres, sans
    caractere de controle, coupe a NOM_MAX. ValueError s'il est vide ou si
    c'est le libelle « Indéterminé » de MyPuls."""
    n = " ".join(_CONTROLE_RE.sub(" ", str(nom or "")).split())[:NOM_MAX].strip()
    if not n:
        raise ValueError("Nom du chatteur manquant.")
    if _PAS_UN_CHATTEUR.match(n):
        raise ValueError("« Indéterminé » est un libellé de MyPuls, pas un chatteur.")
    return n


def _texte(v) -> str:
    # \n et \t gardes (un manager peut aller a la ligne), le reste des
    # caracteres de controle retire.
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(v or "")).replace("\r\n", "\n").replace("\r", "\n")
    return t.strip()[:TEXTE_MAX]


# ─── Chemins ─────────────────────────────────────────────────────────────────
def _dossier_jour(jour: str, racine=None) -> Path:
    return _racine(racine) / jour


def chemin_json(jour, marche, shift, racine=None) -> Path:
    _verifier_cles(jour, marche, shift)
    return _dossier_jour(jour, racine) / f"{marche}_{shift}.json"


def chemin_capture(jour, nom_fichier, racine=None) -> Optional[Path]:
    """Le chemin d'une capture a servir, ou None si `jour` ou `nom_fichier` ne
    sont pas de la forme fabriquee ici (donc aucune remontee possible), ou si
    le fichier n'existe pas."""
    if not jour_valide(jour) or not isinstance(nom_fichier, str) or not _FICHIER_RE.match(nom_fichier):
        return None
    dossier = (_dossier_jour(jour, racine) / "captures").resolve()
    p = (dossier / nom_fichier).resolve()
    if p.parent != dossier or not p.is_file():
        return None
    return p


def type_mime(nom_fichier: str) -> str:
    ext = str(nom_fichier).rsplit(".", 1)[-1].lower()
    return {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}.get(ext, "application/octet-stream")


# ─── Donnees ─────────────────────────────────────────────────────────────────
def fiche_vide() -> Dict[str, Any]:
    return {"erreur": "", "ameliorer": "", "ajouter": "", "capture": "",
            "auteur": "", "maj": "", "capture_auteur": "", "capture_maj": "", "remplacees": []}


def _normaliser_fiche(f: Any) -> Dict[str, Any]:
    base = fiche_vide()
    if isinstance(f, dict):
        for k in base:
            if k in f and isinstance(f[k], type(base[k])):
                base[k] = f[k]
    return base


def _normaliser(d: Any, jour: str, marche: str, shift: str) -> Dict[str, Any]:
    d = d if isinstance(d, dict) else {}
    chatteurs: Dict[str, Any] = {}
    brut = d.get("chatteurs") if isinstance(d.get("chatteurs"), dict) else {}
    for nom, c in brut.items():
        fiches = (c or {}).get("fiches") if isinstance(c, dict) else None
        fiches = list(fiches) if isinstance(fiches, list) else []
        fiches = [_normaliser_fiche(f) for f in fiches[:NB_FICHES]]
        fiches += [fiche_vide() for _ in range(NB_FICHES - len(fiches))]
        entree = {"fiches": fiches}
        if isinstance(c, dict) and c.get("ajoute_par"):
            entree["ajoute_par"] = str(c["ajoute_par"])
        if isinstance(c, dict):
            if c.get("etat") in dict(ETATS):
                entree["etat"] = c["etat"]
            if c.get("partage") in dict(PARTAGES):
                entree["partage"] = c["partage"]
            if c.get("panne") is True:
                entree["panne"] = True
            for k, _ in NOTES:
                if isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and 1 <= c[k] <= 5:
                    entree[k] = c[k]
            for k in ("pourquoi", "commentaire", "statut_auteur", "statut_maj"):
                if c.get(k):
                    entree[k] = str(c[k])
            # Le pointage automatique (presence_mypuls) : A PART du choix du
            # manager, qui passe toujours devant.
            if c.get("etat_auto") in dict(ETATS):
                entree["etat_auto"] = c["etat_auto"]
            for k in ("auto_motif", "auto_maj"):
                if c.get(k):
                    entree[k] = str(c[k])
            if c.get("auto_final"):
                entree["auto_final"] = True
            # Le dernier message MyPuls du shift : l'heure, et le nombre de
            # messages deja comptes (sert a ne pas relire MyPuls pour rien).
            if c.get("dernier_msg"):
                entree["dernier_msg"] = str(c["dernier_msg"])
                if isinstance(c.get("dernier_total"), int):
                    entree["dernier_total"] = c["dernier_total"]
        chatteurs[str(nom)] = entree
    g = d.get("general") if isinstance(d.get("general"), dict) else {}
    general = {"texte": str(g.get("texte") or ""), "auteur": str(g.get("auteur") or ""), "maj": str(g.get("maj") or "")}
    return {"jour": jour, "marche": marche, "shift": shift, "general": general,
            "chatteurs": chatteurs, "maj": str(d.get("maj") or "")}


def charger(jour, marche, shift, *, racine=None) -> Dict[str, Any]:
    """Le rapport d'un (jour, marche, shift) :
    {"jour", "marche", "shift", "maj",
     "chatteurs": {nom: {"fiches": [fiche ×3]}}}
    Chaque fiche : erreur, ameliorer, ajouter, capture (nom de fichier ou ""),
    auteur, maj, capture_auteur, capture_maj, remplacees. Vide si rien n'est
    encore ecrit. ValueError si les cles sont invalides."""
    p = chemin_json(jour, marche, shift, racine)
    return _normaliser(safe_json.load(p, {}), jour, marche, shift)


def _cle_chatteur(chatteurs: Dict[str, Any], nom: str) -> str:
    """La cle deja utilisee pour ce chatteur, casse ignoree (« kiah » tape a la
    main et « Kiah » du planning sont la meme personne), sinon `nom`."""
    cf = nom.casefold()
    for k in chatteurs:
        if k.casefold() == cf:
            return k
    return nom


def _ecrire(p: Path, d: Dict[str, Any], maintenant=None) -> None:
    d["maj"] = _horodatage(maintenant)
    if not safe_json.write(p, d):
        raise ValueError("Enregistrement impossible sur le serveur (disque ?) : réessaie, et préviens si ça recommence.")


def enregistrer_fiche(jour, marche, shift, chatteur, index, erreur, ameliorer, ajouter, auteur,
                      *, racine=None, maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """Ecrit les trois lignes de la fiche `index` (0, 1, 2) du chatteur.
    Textes coupes a TEXTE_MAX caracteres ; auteur et date-heure (Paris) notes.
    Trois textes vides creent seulement la place du chatteur (ajout a la main).
    Rend la fiche enregistree ; ValueError (message lisible) si une cle est
    invalide."""
    _verifier_cles(jour, marche, shift)
    nom = nettoyer_nom(chatteur)
    i = _index(index)
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        cle = _cle_chatteur(d["chatteurs"], nom)
        nouveau = cle not in d["chatteurs"]
        c = d["chatteurs"].setdefault(cle, {"fiches": [fiche_vide() for _ in range(NB_FICHES)]})
        if nouveau:
            c["ajoute_par"] = str(auteur or "")[:NOM_MAX]
        f = c["fiches"][i]
        textes = {"erreur": _texte(erreur), "ameliorer": _texte(ameliorer), "ajouter": _texte(ajouter)}
        if any(textes.values()) or any(f[k] for k in textes):
            f.update(textes)
            f["auteur"] = str(auteur or "")[:NOM_MAX]
            f["maj"] = _horodatage(maintenant)
        _ecrire(p, d, maintenant)
        return dict(f)


def enregistrer_statut(jour, marche, shift, chatteur, etat, partage, pourquoi, auteur,
                       *, commentaire=None, panne=None, notes=None, racine=None,
                       maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """Presence (ETATS) et partage d'ecran (PARTAGES) d'un chatteur sur le
    shift, avec le « pourquoi ». Une valeur vide efface le choix.
    `panne` (case en plus de la presence) et `notes` ({comportement, chatting}
    : 1 a 5, vide = efface) : None = absents du formulaire, on n'y touche pas."""
    _verifier_cles(jour, marche, shift)
    nom = nettoyer_nom(chatteur)
    etat = str(etat or "").strip()
    partage = str(partage or "").strip()
    if etat and etat not in dict(ETATS):
        raise ValueError("État inconnu.")
    if partage and partage not in dict(PARTAGES):
        raise ValueError("Partage d’écran inconnu.")
    # « Il peut etre absent et pour motif » : une absence sans motif ne dit
    # rien au bilan de la semaine ; un retard justifie non plus.
    if etat in MOTIF_OBLIGATOIRE and not _texte(pourquoi):
        raise ValueError("Écris le motif de l’absence." if etat.startswith("absent") else "Écris le motif du retard.")
    notes_lues: Dict[str, int] = {}
    for k, _ in NOTES:
        v = (notes or {}).get(k)
        if v in (None, ""):
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ValueError("Une note va de 1 à 5.")
        if not 1 <= n <= 5:
            raise ValueError("Une note va de 1 à 5.")
        notes_lues[k] = n
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        cle = _cle_chatteur(d["chatteurs"], nom)
        nouveau = cle not in d["chatteurs"]
        c = d["chatteurs"].setdefault(cle, {"fiches": [fiche_vide() for _ in range(NB_FICHES)]})
        if nouveau:
            c["ajoute_par"] = str(auteur or "")[:NOM_MAX]
        champs = [("etat", etat), ("partage", partage), ("pourquoi", _texte(pourquoi))]
        if commentaire is not None:         # absent du formulaire : on n'y touche pas
            champs.append(("commentaire", re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", str(commentaire).replace("\r\n", "\n").replace("\r", "\n")).strip()[:COMMENTAIRE_MAX]))
        if panne is not None:
            champs.append(("panne", True if panne else ""))
            # l'ancienne « panne » qui tenait lieu de presence devient la case
            if c.get("etat") == "panne" and not etat:
                c.pop("etat", None)
        if notes is not None:
            champs += [(k, notes_lues.get(k, "")) for k, _ in NOTES]
        for k, v in champs:
            if v:
                c[k] = v
            else:
                c.pop(k, None)
        c["statut_auteur"] = str(auteur or "")[:NOM_MAX]
        c["statut_maj"] = _horodatage(maintenant)
        _ecrire(p, d, maintenant)
        return {k: c.get(k, "") for k in ("etat", "partage", "pourquoi", "commentaire", "panne", "statut_auteur",
                                          "statut_maj") + tuple(k for k, _ in NOTES)}


def enregistrer_general(jour, marche, shift, texte, auteur,
                        *, racine=None, maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """Le rapport general du shift (texte libre, GENERAL_MAX caracteres)."""
    _verifier_cles(jour, marche, shift)
    # les retours a la ligne restent ; les autres caracteres de controle non
    t = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", str(texte or "").replace("\r\n", "\n").replace("\r", "\n")).strip()[:GENERAL_MAX]
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        d["general"] = {"texte": t, "auteur": str(auteur or "")[:NOM_MAX], "maj": _horodatage(maintenant)}
        _ecrire(p, d, maintenant)
        return dict(d["general"])


def chemin_managers(jour, racine=None) -> Path:
    if not jour_valide(jour):
        raise ValueError("Jour invalide.")
    return _dossier_jour(jour, racine) / FICHIER_MANAGERS


def _normaliser_managers(d: Any) -> Dict[str, Dict[str, Any]]:
    brut = (d or {}).get("managers") if isinstance(d, dict) else None
    out: Dict[str, Dict[str, Any]] = {}
    for nom, c in (brut if isinstance(brut, dict) else {}).items():
        if not isinstance(c, dict):
            continue
        e: Dict[str, Any] = {}
        if c.get("etat") in dict(ETATS_CHOIX):
            e["etat"] = c["etat"]
        if c.get("partage") in dict(PARTAGES):
            e["partage"] = c["partage"]
        if c.get("panne") is True:
            e["panne"] = True
        for k, _ in NOTES_MANAGERS:
            if isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and 1 <= c[k] <= 5:
                e[k] = c[k]
        for k in ("pourquoi", "commentaire", "statut_auteur", "statut_maj"):
            if c.get(k):
                e[k] = str(c[k])
        out[str(nom)] = e
    return out


def charger_managers(jour, *, racine=None) -> Dict[str, Dict[str, Any]]:
    """Les notes des managers d'un jour : {nom: {etat, partage, panne,
    reprise, chatting, comportement, consignes, pourquoi, commentaire,
    statut_auteur, statut_maj}}. Vide si rien n'est ecrit."""
    return _normaliser_managers(safe_json.load(chemin_managers(jour, racine), {}))


def enregistrer_manager(jour, manager, etat, partage, pourquoi, auteur, *, commentaire=None,
                        panne=None, notes=None, racine=None,
                        maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """La grille d'un manager pour la journee : memes regles que celle d'un
    chatteur (absent = motif obligatoire, notes de 1 a 5, vide = efface ;
    `panne`, `notes`, `commentaire` a None : on n'y touche pas)."""
    nom = nettoyer_nom(manager)
    p = chemin_managers(jour, racine)
    etat = str(etat or "").strip()
    partage = str(partage or "").strip()
    if etat and etat not in dict(ETATS_CHOIX):
        raise ValueError("État inconnu.")
    if partage and partage not in dict(PARTAGES):
        raise ValueError("Partage d’écran inconnu.")
    if etat in MOTIF_OBLIGATOIRE and not _texte(pourquoi):
        raise ValueError("Écris le motif de l’absence." if etat.startswith("absent") else "Écris le motif du retard.")
    notes_lues: Dict[str, int] = {}
    for k, _ in NOTES_MANAGERS:
        v = (notes or {}).get(k)
        if v in (None, ""):
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ValueError("Une note va de 1 à 5.")
        if not 1 <= n <= 5:
            raise ValueError("Une note va de 1 à 5.")
        notes_lues[k] = n
    with _VERROU:
        tous = _normaliser_managers(safe_json.load(p, {}))
        cle = _cle_chatteur(tous, nom)
        c = tous.setdefault(cle, {})
        champs = [("etat", etat), ("partage", partage), ("pourquoi", _texte(pourquoi))]
        if commentaire is not None:
            champs.append(("commentaire", re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", str(commentaire).replace("\r\n", "\n").replace("\r", "\n")).strip()[:COMMENTAIRE_MAX]))
        if panne is not None:
            champs.append(("panne", True if panne else ""))
        if notes is not None:
            champs += [(k, notes_lues.get(k, "")) for k, _ in NOTES_MANAGERS]
        for k, v in champs:
            if v:
                c[k] = v
            else:
                c.pop(k, None)
        c["statut_auteur"] = str(auteur or "")[:NOM_MAX]
        c["statut_maj"] = _horodatage(maintenant)
        _ecrire(p, {"jour": jour, "managers": tous}, maintenant)
        return {k: c.get(k, "") for k in ("etat", "partage", "pourquoi", "commentaire", "panne", "statut_auteur",
                                          "statut_maj") + tuple(k for k, _ in NOTES_MANAGERS)}


def grille_manager_html(jour: str, nom: str, st: Optional[Dict[str, Any]]) -> str:
    """La grille d'un manager, dans le Bilan par manager. Meme dessin et meme
    script (_JS, envoi a chaque clic) que la carte d'un chatteur : la page
    doit porter `id='rm'`, _CSS et _JS."""
    st = st or {}

    def groupe(champ, choix, actuel):
        return "".join(
            f"<label class='rm-choix c-{k}'><input type='radio' name='{champ}' value='{k}'"
            + (" checked" if actuel == k else "") + f"><span>{_e(lib)}</span></label>" for k, lib in choix)

    def notes(k, lib):
        actuel = st.get(k) if isinstance(st.get(k), int) else 0
        return (f"<div class='rm-ligne-choix'><span class='lib'>{_e(lib)}</span>"
                + "".join(f"<label class='rm-choix rm-note n{i}' title='{i} · {_e(NOTE_LIBS[i])}'>"
                          f"<input type='radio' name='{k}' value='{i}' data-lib='{_e(NOTE_LIBS[i])}'" + (" checked" if actuel == i else "")
                          + f"><span>{i}</span></label>" for i in range(1, 6))
                + f"<span class='rm-note-lib' data-note-lib='{k}'>{_e(NOTE_LIBS.get(actuel, ''))}</span></div>")
    return ("<form class='rm-statuts rm-simple rm-manager' method='POST' action='/rapport-managers/manager'>"
            f"<input type='hidden' name='jour' value='{_e(jour)}'><input type='hidden' name='manager' value='{_e(nom)}'>"
            "<input type='hidden' name='panne_vu' value='1'><input type='hidden' name='notes_vu' value='1'>"
            "<div class='rm-ligne-choix'><span class='lib'>Présence</span>" + groupe("etat", ETATS_CHOIX, st.get("etat")) + "</div>"
            "<div class='rm-ligne-choix'><span class='lib'>En plus</span><label class='rm-choix c-panne' title='Se coche en plus de la présence'>"
            "<input type='checkbox' name='panne' value='1'" + (" checked" if st.get("panne") else "") + "><span>🔌 Panne de courant</span></label></div>"
            "<div class='rm-ligne-choix'><span class='lib'>Partage d’écran</span>" + groupe("partage", PARTAGES, st.get("partage")) + "</div>"
            + "".join(notes(k, lib) for k, lib in NOTES_MANAGERS)
            + "<div class='rm-ligne-choix'><span class='lib'>Motif / pourquoi</span>"
            f"<input class='rm-pourquoi' name='pourquoi' maxlength='{TEXTE_MAX}' value='{_e(st.get('pourquoi') or '')}' placeholder='Obligatoire pour une absence ou un retard justifié · panne, pas de partage…'>"
            "</div><div class='rm-ligne-choix' style='align-items:flex-start'><span class='lib' style='padding-top:7px'>Commentaire</span>"
            f"<textarea class='rm-pourquoi' name='commentaire' maxlength='{COMMENTAIRE_MAX}' rows='2' placeholder='Comment il a tenu sa journée : réactivité, suivi de ses chatteurs, consignes…'>"
            f"{_e(st.get('commentaire') or '')}</textarea></div>"
            "<div class='rm-pied'><span class='faible'>" + (f"Par {_e(st.get('statut_auteur'))}" if st.get("statut_auteur") else "")
            + "</span><span><noscript><button class='btn' type='submit'>Enregistrer</button></noscript>"
            "<span class='rm-msg faible'></span></span></div></form>")


def css_grille() -> str:
    """Les seules regles de la carte de notation (.rm-*), pour une page qui
    a deja son propre habillage (le Bilan par manager) : _CSS entier y
    changeait le fond et la largeur de la page."""
    lignes = _CSS.splitlines()
    # les variables de couleur de .mr{...}, posees sur #rm seulement
    bloc = _CSS[_CSS.index("\n.mr{"):]
    vars_ = "#rm{" + "".join(re.findall(r"--[\w-]+:[^;}]+;?", bloc[:bloc.index("}")])) + "}"
    return (vars_ + "\n" + "\n".join(l for l in lignes if l.startswith(".mr .rm"))
            + "\n.mr .rm-grille-mgr{margin:8px 0 4px}"
            "\n.mr .rm-grille-mgr>summary{cursor:pointer;font-weight:700;font-size:13px;padding:6px 0;color:#f5c542}"
            "\n.mr .rm-mini{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;background:#0e0e10;border:1px solid #2a2a2f;color:#d4d4d8;font-weight:600;font-size:11.5px}"
            "\n.mr .rm-grille-mgr .rm-statuts{margin:6px 0 10px}")


def etat_effectif(entree: Optional[Dict[str, Any]]) -> str:
    """Le choix du manager s'il y en a un, sinon le pointage automatique."""
    e = entree or {}
    return str(e.get("etat") or e.get("etat_auto") or "")


def poser_auto(jour, marche, shift, verdicts: Dict[str, Dict[str, Any]],
               *, racine=None, maintenant: Optional[datetime] = None) -> int:
    """Range les verdicts {nom: {etat, motif, final}} du pointage automatique.
    Ne touche JAMAIS a « etat » (le choix du manager). Rend le nombre de
    chatteurs changes ; n'ecrit rien si rien ne change."""
    _verifier_cles(jour, marche, shift)
    if not verdicts:
        return 0
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        changes = 0
        for nom, v in verdicts.items():
            nom = nettoyer_nom(nom)
            if not nom:
                continue
            etat = str((v or {}).get("etat") or "")
            if etat and etat not in dict(ETATS):
                continue
            motif = _texte((v or {}).get("motif"))
            cle = _cle_chatteur(d["chatteurs"], nom)
            c = d["chatteurs"].get(cle)
            if c is None:
                c = d["chatteurs"][cle] = {"fiches": [fiche_vide() for _ in range(NB_FICHES)]}
            avant = (c.get("etat_auto", ""), c.get("auto_motif", ""), bool(c.get("auto_final")))
            apres = (etat, motif, bool((v or {}).get("final")))
            if avant == apres:
                continue
            for k, val in (("etat_auto", etat), ("auto_motif", motif)):
                if val:
                    c[k] = val
                else:
                    c.pop(k, None)
            if apres[2]:
                c["auto_final"] = True
            else:
                c.pop("auto_final", None)
            c["auto_maj"] = _horodatage(maintenant)
            changes += 1
        if changes:
            _ecrire(p, d, maintenant)
        return changes


def poser_derniers(jour, marche, shift, derniers: Dict[str, Dict[str, Any]],
                   *, racine=None, maintenant: Optional[datetime] = None) -> int:
    """Range {nom: {"heure": "01h42", "total": n}} : le dernier message MyPuls
    du shift. N'ecrit que si quelque chose a change."""
    _verifier_cles(jour, marche, shift)
    if not derniers:
        return 0
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        changes = 0
        for nom, v in derniers.items():
            nom = nettoyer_nom(nom)
            heure = _texte((v or {}).get("heure"))
            if not nom or not heure:
                continue
            cle = _cle_chatteur(d["chatteurs"], nom)
            c = d["chatteurs"].get(cle)
            if c is None:
                c = d["chatteurs"][cle] = {"fiches": [fiche_vide() for _ in range(NB_FICHES)]}
            total = int((v or {}).get("total") or 0)
            if (c.get("dernier_msg"), c.get("dernier_total")) == (heure, total):
                continue
            c["dernier_msg"], c["dernier_total"] = heure, total
            changes += 1
        if changes:
            _ecrire(p, d, maintenant)
        return changes


def resume_statuts(donnees: Optional[Dict[str, Any]], chatteurs) -> Dict[str, List[str]]:
    """{etat ou partage: [noms]} pour les chatteurs du shift, plus "non_renseigne"."""
    res: Dict[str, List[str]] = {k: [] for k, _ in ETATS + PARTAGES}
    res["non_renseigne"] = []
    rangees = (donnees or {}).get("chatteurs") or {}
    for c in liste_chatteurs(chatteurs, donnees):
        e = rangees.get(_cle_chatteur(rangees, c["nom"])) or {}
        if etat_effectif(e) in res:
            res[etat_effectif(e)].append(c["nom"])
        else:
            res["non_renseigne"].append(c["nom"])
        if e.get("panne") and etat_effectif(e) != "panne":
            res["panne"].append(c["nom"])
        if e.get("partage") in res:
            res[e["partage"]].append(c["nom"])
    return res


def _format_image(octets: bytes) -> Optional[str]:
    if octets[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if octets[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(octets) >= 12 and octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "webp"
    return None


def _ecrire_octets(p: Path, octets: bytes) -> None:
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(octets)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(str(tmp), str(p))


def enregistrer_capture(jour, marche, shift, chatteur, index, octets, auteur,
                        *, racine=None, maintenant: Optional[datetime] = None) -> str:
    """Range l'image `octets` comme capture de la fiche `index` du chatteur et
    rend le nom du fichier fabrique. L'ancienne capture, s'il y en avait une,
    part dans AAAA-MM-JJ/corbeille/ (jamais effacee). ValueError avec un
    message lisible : pas une image PNG/JPEG/WEBP, plus de 8 Mo, cle invalide."""
    _verifier_cles(jour, marche, shift)
    nom = nettoyer_nom(chatteur)
    i = _index(index)
    if not isinstance(octets, (bytes, bytearray)) or not octets:
        raise ValueError("Aucune image reçue.")
    if len(octets) > IMAGE_MAX:
        raise ValueError(f"Image trop lourde ({len(octets) / 1024 / 1024:.1f} Mo) : 8 Mo au plus.")
    ext = _format_image(bytes(octets[:16]))
    if ext is None:
        raise ValueError("Ce fichier n'est pas une image PNG, JPEG ou WEBP.")
    dossier = _dossier_jour(jour, racine)
    captures = dossier / "captures"
    p = chemin_json(jour, marche, shift, racine)
    with _VERROU:
        captures.mkdir(parents=True, exist_ok=True)
        fichier = f"{marche}_{shift}_{i}_{secrets.token_hex(8)}.{ext}"
        _ecrire_octets(captures / fichier, bytes(octets))
        d = _normaliser(safe_json.load(p, {}), jour, marche, shift)
        cle = _cle_chatteur(d["chatteurs"], nom)
        c = d["chatteurs"].setdefault(cle, {"fiches": [fiche_vide() for _ in range(NB_FICHES)],
                                            "ajoute_par": str(auteur or "")[:NOM_MAX]})
        f = c["fiches"][i]
        ancienne = f.get("capture") or ""
        f["capture"] = fichier
        f["capture_auteur"] = str(auteur or "")[:NOM_MAX]
        f["capture_maj"] = _horodatage(maintenant)
        # La fiche d'abord, la corbeille ensuite : si le JSON ne s'ecrit pas,
        # l'ancienne capture reste en place et la page continue de la montrer
        # (la nouvelle reste sur le disque, orpheline mais pas perdue).
        if ancienne:
            f["remplacees"] = list(f.get("remplacees") or []) + [
                {"fichier": ancienne, "par": f["capture_auteur"], "le": f["capture_maj"]}]
        _ecrire(p, d, maintenant)
        if ancienne and _FICHIER_RE.match(ancienne):
            vieux = captures / ancienne
            if vieux.is_file():
                corbeille = dossier / "corbeille"
                corbeille.mkdir(parents=True, exist_ok=True)
                cible = corbeille / ancienne
                if cible.exists():  # nom aleatoire : n'arrive pas, mais jamais d'ecrasement
                    cible = corbeille / f"{_maintenant(maintenant).strftime('%H%M%S')}_{secrets.token_hex(3)}_{ancienne}"
                os.replace(str(vieux), str(cible))
        return fichier


# ─── Calculs ─────────────────────────────────────────────────────────────────
def fiche_complete(f: Optional[Dict[str, Any]]) -> bool:
    """Une capture ET les trois lignes remplies."""
    if not isinstance(f, dict):
        return False
    return bool(f.get("capture")) and all(str(f.get(k) or "").strip() for k, _, _ in CHAMPS)


def _noms_planning(chatteurs) -> Tuple[List[Dict[str, str]], int]:
    """La liste du planning, nettoyee, et le nombre de lignes ECARTEES (sans
    nom, ou « Indéterminé ») : page() le dit, jamais d'ecart en silence. Un
    doublon (meme nom, casse ignoree) n'est pas un ecart : c'est la meme
    personne, une seule carte."""
    vus, res, ecartes = set(), [], 0
    for c in chatteurs or []:
        if isinstance(c, str):
            c = {"nom": c}
        if not isinstance(c, dict):
            ecartes += 1
            continue
        try:
            nom = nettoyer_nom(c.get("nom"))
        except ValueError:
            ecartes += 1
            continue
        if nom.casefold() in vus:
            continue
        vus.add(nom.casefold())
        res.append({"nom": nom, "photo": str(c.get("photo") or "")})
    return res, ecartes


_CLES_STATUT = ("etat", "partage", "pourquoi", "commentaire", "statut_auteur", "etat_auto", "auto_motif", "dernier_msg",
                "panne") + tuple(k for k, _ in NOTES)


def liste_chatteurs(chatteurs, donnees: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ceux du planning, puis ceux ajoutes a la main (presents dans les donnees
    seulement). Chacun : {"nom", "photo", "fiches", "a_la_main"}."""
    rangees = (donnees or {}).get("chatteurs") or {}
    res, pris = [], set()
    for c in _noms_planning(chatteurs)[0]:
        cle = _cle_chatteur(rangees, c["nom"])
        entree = rangees.get(cle) or {}
        pris.add(cle)
        res.append({"nom": c["nom"], "photo": c["photo"], "a_la_main": False,
                    "statut": {k: entree.get(k, "") for k in _CLES_STATUT},
                    "fiches": [_normaliser_fiche(f) for f in (entree.get("fiches") or [])][:NB_FICHES]})
    for cle, entree in rangees.items():
        if cle in pris:
            continue
        res.append({"nom": cle, "photo": "", "a_la_main": True,
                    "statut": {k: (entree or {}).get(k, "") for k in _CLES_STATUT},
                    "fiches": [_normaliser_fiche(f) for f in ((entree or {}).get("fiches") or [])][:NB_FICHES]})
    for c in res:
        c["fiches"] += [fiche_vide() for _ in range(NB_FICHES - len(c["fiches"]))]
    return res


def avancement(donnees: Optional[Dict[str, Any]], chatteurs) -> Dict[str, int]:
    """{"faites", "total", "pct"} : fiches completes (capture + 3 lignes) sur
    3 × nombre de chatteurs (planning + ajoutes a la main)."""
    liste = liste_chatteurs(chatteurs, donnees)
    total = NB_FICHES * len(liste)
    faites = sum(1 for c in liste for f in c["fiches"] if fiche_complete(f))
    return {"faites": faites, "total": total, "pct": int(round(100 * faites / total)) if total else 0}


def shift_courant(maintenant: Optional[datetime] = None) -> Tuple[str, str]:
    """(jour ISO, shift) en cours a Paris. Entre minuit et 2 h, c'est encore
    le « 20-2 » de la VEILLE : un manager qui remplit a 1 h du matin parle du
    shift commence la veille au soir."""
    m = _maintenant(maintenant)
    h = m.hour
    if h < 2:
        return (m.date() - timedelta(days=1)).isoformat(), "20-2"
    if h < 8:
        return m.date().isoformat(), "2-8"
    if h < 14:
        return m.date().isoformat(), "8-14"
    if h < 20:
        return m.date().isoformat(), "14-20"
    return m.date().isoformat(), "20-2"


# ─── HTML ────────────────────────────────────────────────────────────────────
# LE MEME THEME QUE « Mes revenus » (mes_revenus._CSS) : meme fond, memes
# variables --mpt-*, memes classes (mypuls-section, btn, btn-p, msg ok/ko,
# faible, mr-titre, periodes). Recopie plutot qu'importee : mes_revenus._CSS
# s'appuie sur les variables --mpr-* de revenus_ui.css, qu'on n'a pas ici.
_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f0f11;color:#f4f4f5;font:14px/1.5 -apple-system,system-ui,Segoe UI,Roboto,sans-serif}
.mr{max-width:1280px;margin:0 auto;padding:22px 16px 60px;
 --mpt-carte:#18181b;--mpt-detail:#1f1f23;--mpt-bord:#2a2a2f;--mpt-texte:#f4f4f5;--mpt-faible:#a1a1aa;--mpt-acc:#ff6b35;--mpt-vert:#4ade80;--mpt-ambre:#f59e0b;--mpt-rouge:#f87171;--mpt-champ:#0e0e10;
 --mpr-surface:#1c1e20;--mpr-border:#373a3f;--mpr-text:#eef0f3}
.mr-titre{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:6px}
.mr h1{font-size:22px;margin:0}.mr .sous{color:var(--mpt-faible);font-size:13px;margin:2px 0 0}
.mr .mypuls-section{background:var(--mpr-surface);border:1px solid var(--mpr-border);border-radius:14px;padding:18px 20px;margin-bottom:18px;color:var(--mpr-text)}
.mr .periodes{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px}
.mr .periodes a,.mr .btn{display:inline-flex;align-items:center;gap:6px;background:transparent;border:1px solid var(--mpt-bord);color:#c9c9cf;padding:6px 12px;border-radius:7px;font-size:12.5px;font-weight:600;text-decoration:none;cursor:pointer;font-family:inherit;line-height:1.4}
.mr .periodes a[aria-current]{background:var(--mpt-acc);border-color:var(--mpt-acc);color:#1c0a02}
.mr .periodes .lib{color:var(--mpt-faible);font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;margin-right:4px;min-width:54px}
.mr .btn-p{background:var(--mpt-acc);border-color:var(--mpt-acc);color:#1c0a02}
.mr .btn:hover{border-color:#4a4a52}.mr .btn-p:hover{filter:brightness(1.08)}
.mr input,.mr select,.mr textarea{background:var(--mpt-champ);border:1px solid var(--mpt-bord);color:var(--mpt-texte);border-radius:7px;padding:7px 10px;font-size:13px;font-family:inherit}
.mr textarea{width:100%;resize:vertical;min-height:52px;line-height:1.4}
.mr input:focus,.mr textarea:focus{outline:none;border-color:var(--mpt-acc)}
.mr .faible{color:var(--mpt-faible);font-size:11.5px}
.mr .vert{color:var(--mpt-vert)}.mr .orange{color:var(--mpt-acc)}.mr .ambre{color:var(--mpt-ambre)}.mr .rouge{color:var(--mpt-rouge)}
.mr .msg{margin:0 0 14px;padding:10px 14px;border-radius:9px;font-size:13px}
.mr .msg.ok{background:#0f2a1f;border:1px solid #1f6b4a;color:#6ee7b7}.mr .msg.ko{background:#2a1212;border:1px solid #7a2a2a;color:#fca5a5}
.mr .photo{flex:none;width:40px;height:40px;border-radius:50%;background:#2a2a30;display:inline-flex;align-items:center;justify-content:center;overflow:hidden;font-size:13px;font-weight:700;color:#c9c9cf}
.mr .photo img{width:100%;height:100%;object-fit:cover;display:block}
.mr .rm-jour{display:inline-flex;gap:6px;align-items:center;margin:0}
.mr .rm-avance{display:flex;align-items:center;gap:12px;margin-top:4px}
.mr .rm-barre{flex:1;height:10px;border-radius:99px;background:var(--mpt-champ);border:1px solid var(--mpt-bord);overflow:hidden}
.mr .rm-barre span{display:block;height:100%;background:var(--mpt-acc);border-radius:99px;transition:width .3s}
.mr .rm-barre.fini span{background:var(--mpt-vert)}
.mr .rm-avance b{font-variant-numeric:tabular-nums;white-space:nowrap}
.mr .rm-carte{background:var(--mpt-carte);border:1px solid var(--mpt-bord);border-radius:14px;padding:16px;margin-bottom:16px}
.mr .rm-tete{display:flex;align-items:center;gap:12px;margin-bottom:12px}
.mr .rm-nom{font-weight:700;font-size:15px}
.mr .rm-compte{margin-left:auto;font-size:12px;font-weight:700;padding:3px 10px;border-radius:99px;border:1px solid var(--mpt-bord);color:var(--mpt-faible);font-variant-numeric:tabular-nums}
.mr .rm-carte.fini .rm-compte{border-color:#1f6b4a;color:var(--mpt-vert);background:#0f2a1f}
.mr .rm-fiches{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.mr .rm-fiche{background:var(--mpt-detail);border:1px solid var(--mpt-bord);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px;min-width:0}
.mr .rm-fiche.complete{border-color:#1f6b4a}
.mr .rm-fiche-tete{display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:13px}
.mr .rm-ok{display:none;color:var(--mpt-vert);font-size:11.5px}.mr .rm-fiche.complete .rm-ok{display:inline}
.mr .rm-zone{position:relative;border:1.5px dashed #3a3a42;border-radius:10px;min-height:170px;display:flex;align-items:center;justify-content:center;background:var(--mpt-champ);overflow:hidden;outline:none}
.mr .rm-zone:focus,.mr .rm-zone.actif{border-color:var(--mpt-acc)}
.mr .rm-zone.survol{border-color:var(--mpt-acc);background:rgba(255,107,53,.08)}
.mr .rm-zone.a-capture{border-style:solid;border-color:var(--mpt-bord)}
.mr .rm-apercu{display:none;width:100%}.mr .rm-zone.a-capture .rm-apercu{display:block}
.mr .rm-apercu img{display:block;width:100%;max-height:300px;object-fit:contain;background:#000}
.mr .rm-vide{text-align:center;padding:14px;display:flex;flex-direction:column;align-items:center;gap:8px}
.mr .rm-zone.a-capture .rm-vide{display:none}
.mr .rm-remplacer{display:none;position:absolute;right:8px;bottom:8px;background:rgba(15,15,17,.85);color:#f4f4f5;border-color:#4a4a52}
.mr .rm-zone.a-capture .rm-remplacer{display:inline-flex}
.mr.js .rm-fichier{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
.mr .rm-champ label{display:block;font-size:11px;color:var(--mpt-faible);font-weight:700;margin-bottom:3px;text-transform:uppercase;letter-spacing:.03em}
.mr .rm-pied{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.mr .rm-statut{font-size:11.5px;min-height:1em}
.mr .rm-ajout{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0}
.mr .rm-ajout input{flex:1;min-width:200px;max-width:340px}
.mr .rm-statuts{display:flex;flex-direction:column;gap:8px;margin:0 0 14px;padding:12px;border:1px solid var(--mpt-bord);border-radius:12px;background:var(--mpt-detail)}
.mr .rm-ligne-choix{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.mr .rm-ligne-choix .lib{width:152px;flex:none;line-height:1.25;font-size:11px;font-weight:700;color:var(--mpt-faible);text-transform:uppercase;letter-spacing:.03em}
.mr .rm-choix{position:relative;cursor:pointer;margin:0}
.mr .rm-choix input{position:absolute;opacity:0;pointer-events:none}
.mr .rm-choix span{display:inline-block;padding:5px 11px;border-radius:999px;border:1px solid var(--mpt-bord);font-size:12.5px;font-weight:600;color:#c9c9cf;background:transparent}
.mr .rm-choix:hover span{border-color:#4a4a52}
.mr .rm-choix input:focus-visible+span{outline:2px solid var(--mpt-acc);outline-offset:1px}
.mr .rm-choix input:checked+span{color:#0b0b0d;border-color:transparent}
.mr .rm-choix.c-present input:checked+span,.mr .rm-choix.c-ecran input:checked+span{background:#4ade80}
.mr .rm-choix.c-absent input:checked+span,.mr .rm-choix.c-aucun input:checked+span{background:#f87171}
.mr .rm-choix.c-retard input:checked+span,.mr .rm-choix.c-partiel input:checked+span{background:#f59e0b}
.mr .rm-choix.c-panne input:checked+span{background:#fb923c}
.mr .rm-choix.c-repos input:checked+span{background:#93c5fd}
.mr .rm-choix.c-absent_j input:checked+span{background:#fb923c}
.mr .rm-choix.c-retard_j input:checked+span{background:#fcd34d}
.mr .rm-pourquoi{flex:1;min-width:220px}
.mr .rm-note span{min-width:34px;text-align:center;padding:5px 0}
.mr .rm-note.n1 input:checked+span{background:#f87171}
.mr .rm-note.n2 input:checked+span{background:#fb923c}
.mr .rm-note.n3 input:checked+span{background:#f5c542}
.mr .rm-note.n4 input:checked+span{background:#a3e635}
.mr .rm-note.n5 input:checked+span{background:#4ade80}
.mr .rm-note-lib{font-size:12px;color:var(--mpt-faible);margin-left:4px}
.mr .rm-requis{border-color:#f87171!important}
.mr .rm-general textarea{min-height:90px}
.mr .rm-choix.auto span{outline:1px dashed currentColor;outline-offset:1px}
.mr .rm-auto>span:last-child{font-size:12.5px}
.mr .rm-resume{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0}
.mr .rm-resume span{font-size:12px;padding:3px 10px;border-radius:999px;background:var(--mpt-champ);border:1px solid var(--mpt-bord)}
@media (max-width:980px){.mr .rm-fiches{grid-template-columns:1fr}}
"""

# Le JavaScript de la page. Une chaine BRUTE, sans aucune interpolation
# Python : tout ce qui vient du serveur passe par des attributs data-* (deja
# echappes par html.escape). Une apostrophe mal placee dans un script
# assemble par concatenation tue la page entiere sans une erreur : ici,
# apostrophes typographiques (’) dans les textes, et `node --check` aux tests.
_JS = r"""
(function () {
  'use strict';
  var racine = document.getElementById('rm');
  if (!racine) { return; }
  // Presence / partage d’ecran / rapport general : envoi sans recharger.
  function envoyerSimple(form) {
    var fd = new FormData(form); fd.append('ajax', '1');
    var msg = form.querySelector('.rm-msg');
    if (msg) { msg.textContent = 'Envoi…'; msg.className = 'rm-msg faible'; }
    fetch(form.getAttribute('action'), { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json().catch(function () { return { ok: false, error: 'Réponse inattendue (' + r.status + ')' }; }); })
      .then(function (j) {
        if (msg) { msg.textContent = j && j.ok ? '✓ Enregistré' : '✗ ' + ((j && j.error) || 'Échec'); msg.className = 'rm-msg ' + (j && j.ok ? 'vert' : 'rouge'); }
        if (j && j.ok) { majResume(); }
      })
      .catch(function (e) { if (msg) { msg.textContent = '✗ ' + e; msg.className = 'rm-msg rouge'; } });
  }
  function majResume() {
    var bloc = document.getElementById('rm-resume');
    if (!bloc) { return; }
    var noms = {}, cartes = racine.querySelectorAll('.rm-statuts');
    for (var i = 0; i < cartes.length; i++) {
      var choisis = cartes[i].querySelectorAll('input[type=radio]:checked');
      var aEtat = false;
      for (var k = 0; k < choisis.length; k++) {
        noms[choisis[k].value] = (noms[choisis[k].value] || 0) + 1;
        if (choisis[k].name === 'etat') { aEtat = true; }
      }
      // sans choix du manager, le pointage automatique compte (data-auto)
      var auto = cartes[i].getAttribute('data-auto') || '';
      if (!aEtat && auto) { noms[auto] = (noms[auto] || 0) + 1; }
      else if (!aEtat) { noms.non_renseigne = (noms.non_renseigne || 0) + 1; }
      if (cartes[i].querySelector('input[name=panne]:checked')) { noms.panne = (noms.panne || 0) + 1; }
    }
    var puces = bloc.querySelectorAll('[data-cle]');
    for (var p = 0; p < puces.length; p++) {
      var n = noms[puces[p].getAttribute('data-cle')] || 0;
      puces[p].querySelector('b').textContent = n;
      puces[p].style.display = n ? '' : 'none';
    }
  }
  var formes = racine.querySelectorAll('form.rm-simple');
  for (var fi = 0; fi < formes.length; fi++) {
    (function (form) {
      form.addEventListener('submit', function (ev) { ev.preventDefault(); envoyerSimple(form); });
      if (form.classList.contains('rm-statuts')) {
        form.addEventListener('change', function (ev) {
          // une note : son libelle (Moyen, Bien…) suit tout de suite
          if (ev.target && ev.target.hasAttribute('data-lib')) {
            var l = form.querySelector('[data-note-lib=' + ev.target.name + ']');
            if (l) { l.textContent = ev.target.getAttribute('data-lib'); }
          }
          // absence (justifiee ou non) ou retard justifie sans motif : rien
          // ne part, le motif est demande
          var choisi = form.querySelector('input[name=etat]:checked');
          var v = choisi ? choisi.value : '';
          var motif = form.querySelector('input[name=pourquoi]');
          if (motif) { motif.classList.remove('rm-requis'); }
          if ((v === 'absent' || v === 'absent_j' || v === 'retard_j') && motif && !motif.value.trim()) {
            motif.classList.add('rm-requis');
            motif.focus();
            var m = form.querySelector('.rm-msg');
            if (m) { m.textContent = 'Écris le motif ' + (v === 'retard_j' ? 'du retard' : 'de l’absence') + ' : ça s’enregistre ensuite.'; m.className = 'rm-msg rouge'; }
            return;
          }
          envoyerSimple(form);
        });
      }
    })(formes[fi]);
  }
  racine.classList.add('js');
  var modele = racine.getAttribute('data-url-capture') || '';
  var info = document.getElementById('rm-info');
  var zoneActive = null;
  var nonEnregistres = 0;
  var TYPES = ['image/png', 'image/jpeg', 'image/webp'];
  var MAX = 8 * 1024 * 1024;

  function dire(texte, ok) {
    if (!info) { return; }
    info.textContent = texte;
    info.className = 'msg ' + (ok ? 'ok' : 'ko');
    info.style.display = texte ? '' : 'none';
  }

  function statut(fiche, texte, classe) {
    var s = fiche.querySelector('.rm-statut');
    if (!s) { return; }
    s.textContent = texte;
    s.className = 'rm-statut ' + (classe || 'faible');
  }

  function majAvancement() {
    var cartes = racine.querySelectorAll('.rm-carte');
    var faites = 0, total = 0;
    for (var c = 0; c < cartes.length; c++) {
      var fiches = cartes[c].querySelectorAll('.rm-fiche');
      var n = 0;
      for (var i = 0; i < fiches.length; i++) {
        var ok = fiches[i].getAttribute('data-capture') === '1' && fiches[i].getAttribute('data-textes') === '1';
        fiches[i].classList.toggle('complete', ok);
        if (ok) { n++; }
      }
      var compte = cartes[c].querySelector('.rm-compte');
      if (compte) { compte.textContent = n + ' / ' + fiches.length; }
      cartes[c].classList.toggle('fini', fiches.length > 0 && n === fiches.length);
      faites += n;
      total += fiches.length;
    }
    var barre = document.getElementById('rm-barre');
    var texte = document.getElementById('rm-avance-texte');
    var pct = total ? Math.round(100 * faites / total) : 0;
    if (barre) {
      barre.querySelector('span').style.width = pct + '%';
      barre.classList.toggle('fini', total > 0 && faites === total);
    }
    if (texte) { texte.textContent = faites + ' / ' + total + ' fiches complètes'; }
  }

  function envoyer(action, fd, fiche, surOk) {
    fd.append('ajax', '1');
    statut(fiche, 'Envoi…', 'faible');
    fetch(action, { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) {
        return r.json().catch(function () {
          return { ok: false, error: 'Réponse inattendue du serveur (' + r.status + ')' };
        });
      })
      .then(function (j) {
        if (j && j.ok) { surOk(j); } else { statut(fiche, '✗ ' + ((j && j.error) || 'Échec de l’enregistrement'), 'rouge'); }
      })
      .catch(function () { statut(fiche, '✗ Réseau indisponible : rien n’a été enregistré', 'rouge'); });
  }

  function cles(fiche) {
    var fd = new FormData();
    var champs = fiche.querySelectorAll('form.rm-form-capture input[type=hidden]');
    for (var i = 0; i < champs.length; i++) { fd.append(champs[i].name, champs[i].value); }
    return fd;
  }

  function envoyerCapture(fiche, fichier) {
    if (!fichier) { return; }
    if (TYPES.indexOf(fichier.type) < 0) { statut(fiche, '✗ Il faut une image PNG, JPEG ou WEBP', 'rouge'); return; }
    if (fichier.size > MAX) { statut(fiche, '✗ Image trop lourde : 8 Mo au plus', 'rouge'); return; }
    var fd = cles(fiche);
    fd.append('file', fichier, fichier.name || 'capture.png');
    var form = fiche.querySelector('form.rm-form-capture');
    envoyer(form.getAttribute('action'), fd, fiche, function (j) {
      var url = j.url || modele.replace('__FICHIER__', encodeURIComponent(j.fichier || ''));
      var zone = fiche.querySelector('.rm-zone');
      var lien = zone.querySelector('.rm-apercu');
      lien.setAttribute('href', url);
      var img = lien.querySelector('img');
      if (!img) { img = document.createElement('img'); img.alt = 'Capture de la vente'; lien.appendChild(img); }
      img.src = url;
      zone.classList.add('a-capture');
      fiche.setAttribute('data-capture', '1');
      statut(fiche, '✓ Capture enregistrée', 'vert');
      majAvancement();
    });
  }

  function textesRemplis(form) {
    var t = form.querySelectorAll('textarea');
    for (var i = 0; i < t.length; i++) { if (!t[i].value.trim()) { return false; } }
    return t.length > 0;
  }

  function imageDuPressePapiers(e) {
    var items = (e.clipboardData && e.clipboardData.items) || [];
    for (var i = 0; i < items.length; i++) {
      if (items[i].kind === 'file' && TYPES.indexOf(items[i].type) >= 0) { return items[i].getAsFile(); }
    }
    return null;
  }

  var fiches = racine.querySelectorAll('.rm-fiche');
  for (var k = 0; k < fiches.length; k++) {
    (function (fiche) {
      var zone = fiche.querySelector('.rm-zone');
      var entree = fiche.querySelector('.rm-fichier');
      var formTextes = fiche.querySelector('form.rm-form-textes');
      var formCapture = fiche.querySelector('form.rm-form-capture');
      var modifie = false;

      function activer() {
        if (zoneActive && zoneActive !== zone) { zoneActive.classList.remove('actif'); }
        zoneActive = zone;
        zone.classList.add('actif');
      }
      zone.addEventListener('click', function (e) {
        activer();
        if (e.target.closest('a.rm-apercu')) { return; }
        if (!zone.classList.contains('a-capture') && !e.target.closest('label')) { entree.click(); }
      });
      zone.addEventListener('focus', activer);
      fiche.addEventListener('focusin', activer);
      zone.addEventListener('dragover', function (e) { e.preventDefault(); zone.classList.add('survol'); });
      zone.addEventListener('dragleave', function () { zone.classList.remove('survol'); });
      zone.addEventListener('drop', function (e) {
        e.preventDefault();
        zone.classList.remove('survol');
        activer();
        var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        envoyerCapture(fiche, f);
      });
      entree.addEventListener('change', function () {
        envoyerCapture(fiche, entree.files && entree.files[0]);
        entree.value = '';
      });
      formCapture.addEventListener('submit', function (e) {
        e.preventDefault();
        envoyerCapture(fiche, entree.files && entree.files[0]);
      });
      formTextes.addEventListener('input', function () {
        if (!modifie) { modifie = true; nonEnregistres++; }
        statut(fiche, 'Non enregistré', 'ambre');
      });
      formTextes.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); formTextes.requestSubmit ? formTextes.requestSubmit() : formTextes.submit(); }
      });
      formTextes.addEventListener('submit', function (e) {
        e.preventDefault();
        var plein = textesRemplis(formTextes);
        envoyer(formTextes.getAttribute('action'), new FormData(formTextes), fiche, function () {
          if (modifie) { modifie = false; nonEnregistres--; }
          fiche.setAttribute('data-textes', plein ? '1' : '0');
          statut(fiche, '✓ Enregistré', 'vert');
          majAvancement();
        });
      });
    })(fiches[k]);
  }

  document.addEventListener('paste', function (e) {
    var image = imageDuPressePapiers(e);
    if (!image) { return; }
    var actif = document.activeElement;
    var fiche = (actif && actif.closest && actif.closest('.rm-fiche')) || (zoneActive && zoneActive.closest('.rm-fiche'));
    if (!fiche) { dire('Clique d’abord sur la fiche à remplir, puis colle la capture (Cmd+V).', false); return; }
    e.preventDefault();
    dire('', true);
    envoyerCapture(fiche, image);
  });

  window.addEventListener('beforeunload', function (e) {
    if (nonEnregistres > 0) { e.preventDefault(); e.returnValue = ''; }
  });

  majAvancement();
})();
"""


def _photo(url: str, nom: str) -> str:
    u = str(url or "")
    # https:// ou chemin du site (« /… » mais pas « //hote ») : rien d'autre
    # (ni javascript:, ni data:).
    if u.startswith("https://") or (u.startswith("/") and not u.startswith("//")):
        return f"<span class='photo'><img src='{_e(u)}' alt='' loading='lazy' referrerpolicy='no-referrer'></span>"
    initiales = "".join(m[0] for m in str(nom).split()[:2]).upper() or "?"
    return f"<span class='photo'>{_e(initiales)}</span>"


def _url_page(jour: str, marche: str, shift: str) -> str:
    return f"/rapport-managers?jour={quote(jour)}&marche={quote(marche)}&shift={quote(shift)}"


def _date_fr(iso: str) -> str:
    """« 2026-12-21T14:32:05+01:00 » → « 21/12 14:32 »."""
    m = re.match(r"^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})", str(iso or ""))
    return f"{m.group(2)}/{m.group(1)} {m.group(3)}:{m.group(4)}" if m else ""


def _jour_long(jour: str) -> str:
    try:
        d = date.fromisoformat(jour)
    except ValueError:
        return jour
    noms = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    mois = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
            "septembre", "octobre", "novembre", "décembre")
    return f"{noms[d.weekday()]} {d.day} {mois[d.month - 1]} {d.year}"


def _cles_cachees(jour: str, marche: str, shift: str, nom: str, i: int) -> str:
    return (f"<input type='hidden' name='jour' value='{_e(jour)}'>"
            f"<input type='hidden' name='marche' value='{_e(marche)}'>"
            f"<input type='hidden' name='shift' value='{_e(shift)}'>"
            f"<input type='hidden' name='chatteur' value='{_e(nom)}'>"
            f"<input type='hidden' name='index' value='{i}'>")


def _fiche_html(jour: str, marche: str, shift: str, nom: str, i: int, f: Dict[str, Any],
                ident: str, url_capture: Callable[[str, str], str]) -> str:
    cles = _cles_cachees(jour, marche, shift, nom, i)
    a_capture = bool(f.get("capture"))
    textes_ok = all(str(f.get(k) or "").strip() for k, _, _ in CHAMPS)
    url = url_capture(jour, f["capture"]) if a_capture else ""
    apercu = (f"<a class='rm-apercu' href='{_e(url)}' target='_blank' rel='noopener'>"
              + (f"<img src='{_e(url)}' alt='Capture de la vente {i + 1}' loading='lazy'>" if a_capture else "")
              + "</a>")
    trace_capture = (f"<div class='faible'>Capture : {_e(f.get('capture_auteur') or '—')} · {_e(_date_fr(f.get('capture_maj')))}</div>"
                     if a_capture else "")
    zone = (f"<form class='rm-form-capture' method='POST' action='/rapport-managers/capture' enctype='multipart/form-data'>"
            + cles
            + f"<div class='rm-zone{' a-capture' if a_capture else ''}' tabindex='0' "
              f"aria-label='Capture de la vente {i + 1} de {_e(nom)}'>"
            + apercu
            + "<div class='rm-vide'>"
              f"<label class='btn btn-p' for='{ident}-f'>📎 Importer la capture</label>"
              "<span class='faible'>ou colle-la (Cmd+V) · ou glisse-la ici</span>"
              "<noscript><button class='btn' type='submit'>Envoyer la capture</button></noscript>"
              "</div>"
            + f"<label class='btn rm-remplacer' for='{ident}-f'>Remplacer</label>"
            + f"<input class='rm-fichier' id='{ident}-f' type='file' name='file' accept='image/png,image/jpeg,image/webp'>"
            + "</div></form>")
    champs = "".join(
        f"<div class='rm-champ'><label for='{ident}-{k}'>{_e(lib)}</label>"
        f"<textarea id='{ident}-{k}' name='{k}' rows='2' maxlength='{TEXTE_MAX}' placeholder='{_e(aide)}'>{_e(f.get(k) or '')}</textarea></div>"
        for k, lib, aide in CHAMPS)
    trace = (f"par {_e(f.get('auteur') or '—')} · {_e(_date_fr(f.get('maj')))}" if f.get("maj") else "")
    textes = ("<form class='rm-form-textes' method='POST' action='/rapport-managers/fiche'>" + cles + champs
              + "<div class='rm-pied'>"
              f"<span class='rm-statut faible'>{trace}</span>"
              "<button class='btn btn-p' type='submit'>Enregistrer</button></div></form>")
    classe = " complete" if (a_capture and textes_ok) else ""
    return (f"<div class='rm-fiche{classe}' data-capture='{1 if a_capture else 0}' data-textes='{1 if textes_ok else 0}'>"
            f"<div class='rm-fiche-tete'><span>Vente {i + 1}</span><span class='rm-ok'>✓ complète</span></div>"
            + zone + trace_capture + textes + "</div>")


def _url_capture_defaut(jour: str, fichier: str) -> str:
    return f"/rapport-managers/capture/{quote(jour)}/{quote(fichier)}"


def page(*, jour: str, marche: str, shift: str, chatteurs, donnees: Optional[Dict[str, Any]],
         css_site: str = "", css_page: str = "", message: str = "", message_ok: bool = True,
         auteur: str = "",
         url_capture: Callable[[str, str], str] = _url_capture_defaut,
         marches: Optional[Tuple[str, ...]] = None, shifts: Optional[Tuple[str, ...]] = None,
         bandeau: str = "") -> str:
    """La page complete. `chatteurs` : [{"nom", "photo"}] du planning pour ce
    shift ; `donnees` : charger(jour, marche, shift). `css_site` puis
    `css_page` sont poses avant la feuille de la page (le theme du site
    l'emporte sur rien : la page reste sombre). `url_capture(jour, fichier)`
    rend l'adresse GET d'une capture. `marches` / `shifts` : les onglets
    montres (la page d'UN manager : ceux que disent ses roles Discord) ;
    `bandeau` : HTML deja echappe pose sous le titre."""
    marches = tuple(marches or MARCHES)
    shifts = tuple(shifts or SHIFTS)
    donnees = donnees or {}
    liste = liste_chatteurs(chatteurs, donnees)
    av = avancement(donnees, chatteurs)
    ecartes = _noms_planning(chatteurs)[1]

    tete = ("<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='robots' content='noindex'><meta name='referrer' content='same-origin'>"
            f"<title>Rapport journalier · {_e(marche)} {_e(shift)} · {_e(jour)}</title>"
            f"<style>{css_site}</style><style>{css_page}</style><style>{_CSS}</style></head><body>"
            f"<div class='mr' id='rm' data-url-capture='{_e(url_capture(jour, '__FICHIER__'))}'>")
    pied = f"</div><script>{_JS}</script></body></html>"

    # Jour : saisie + veille / lendemain
    try:
        d = date.fromisoformat(jour)
        veille, lendemain = (d - timedelta(days=1)).isoformat(), (d + timedelta(days=1)).isoformat()
    except ValueError:
        veille = lendemain = jour
    choix_jour = ("<form class='rm-jour' method='GET' action='/rapport-managers'>"
                  f"<a class='btn' href='{_e(_url_page(veille, marche, shift))}' title='Veille'>‹</a>"
                  f"<input type='date' name='jour' value='{_e(jour)}' onchange='this.form.submit()'>"
                  f"<a class='btn' href='{_e(_url_page(lendemain, marche, shift))}' title='Lendemain'>›</a>"
                  f"<input type='hidden' name='marche' value='{_e(marche)}'>"
                  f"<input type='hidden' name='shift' value='{_e(shift)}'>"
                  "<noscript><button class='btn' type='submit'>Afficher</button></noscript></form>")
    entete = ("<div class='mr-titre'><div><h1>📝 Rapport journalier</h1>"
              f"<p class='sous'>{_e(_jour_long(jour))} · {_e(LIBELLES_MARCHES.get(marche, marche))} · shift {_e(shift)} (heure de Paris)"
              + (f" · connecté : <b>{_e(auteur)}</b>" if auteur else "") + "</p></div>"
              + choix_jour + "</div>")

    def _onglet(lib: str, href: str, actif: bool) -> str:
        courant = " aria-current='page'" if actif else ""
        return f"<a href='{_e(href)}'{courant}>{_e(lib)}</a>"

    onglets = ("<div class='periodes'><span class='lib'>Marché</span>"
               + "".join(_onglet(LIBELLES_MARCHES[m], _url_page(jour, m, shift), m == marche) for m in marches)
               + "</div><div class='periodes'><span class='lib'>Shift</span>"
               + "".join(_onglet(s.replace("-", "h – ") + "h", _url_page(jour, marche, s), s == shift) for s in shifts)
               + "</div>")
    barre = ("<div class='rm-avance'>"
             f"<div class='rm-barre{' fini' if av['total'] and av['faites'] == av['total'] else ''}' id='rm-barre'>"
             f"<span style='width:{av['pct']}%'></span></div>"
             f"<b id='rm-avance-texte'>{av['faites']} / {av['total']} fiches complètes</b></div>"
             "<p class='faible' style='margin:8px 0 0'>Une fiche est complète avec sa capture et ses trois lignes. "
             "Trois ventes par chatteur.</p>")
    haut = "<div class='mypuls-section'>" + onglets + barre + "</div>"

    msg = f"<div class='msg {'ok' if message_ok else 'ko'}'>{_e(message)}</div>" if message else ""
    info = "<div id='rm-info' class='msg ok' style='display:none'></div>"
    note_ecartes = (f"<p class='faible'>{ecartes} ligne{'s' if ecartes > 1 else ''} du planning sans nom "
                    "ou « Indéterminé » (pas un chatteur) : sans fiche.</p>") if ecartes > 0 else ""

    caches = (f"<input type='hidden' name='jour' value='{_e(jour)}'>"
              f"<input type='hidden' name='marche' value='{_e(marche)}'>"
              f"<input type='hidden' name='shift' value='{_e(shift)}'>")
    g = donnees.get("general") or {}
    rs = resume_statuts(donnees, chatteurs)
    libelles = dict(ETATS + PARTAGES)
    libelles["non_renseigne"] = "❔ Présence non renseignée"
    resume = "<div class='rm-resume' id='rm-resume'>" + "".join(
        f"<span data-cle='{k}'" + ("" if rs.get(k) else " style='display:none'") + f">{_e(libelles[k])} : <b>{len(rs.get(k) or [])}</b></span>"
        for k in [x for x, _ in ETATS] + ["non_renseigne"] + [x for x, _ in PARTAGES]) + "</div>"
    general = ("<form class='mypuls-section rm-general rm-simple' method='POST' action='/rapport-managers/general'>"
               "<h3 style='margin:0 0 4px'>🗒️ Rapport général du shift</h3>"
               "<p class='faible' style='margin:0 0 10px'>Le bilan du shift : ce qui s’est passé, les absents, les retards, les pannes, les repos.</p>"
               + caches
               + f"<textarea name='texte' maxlength='{GENERAL_MAX}' placeholder='Bilan du shift…'>{_e(g.get('texte') or '')}</textarea>"
               "<div class='rm-pied' style='margin-top:8px'><span class='rm-msg faible'>"
               + (f"Écrit par {_e(g.get('auteur'))} · {_e(g.get('maj'))}" if g.get("texte") else "")
               + "</span><button class='btn btn-p' type='submit'>Enregistrer le rapport</button></div>"
               + resume + "</form>")

    def _auto_html(st) -> str:
        """Ce que le pointage automatique a vu (MyPuls), sous la presence."""
        if not st.get("etat_auto") and not st.get("auto_motif"):
            return ""
        lib = dict(ETATS).get(st.get("etat_auto") or "", "")
        prime = (" <span class='faible'>— ton choix passe devant</span>"
                 if st.get("etat") and st.get("etat") != st.get("etat_auto") and lib else "")
        return ("<div class='rm-ligne-choix rm-auto'><span class='lib'>Automatique</span><span>🤖 "
                + (f"<b>{_e(lib)}</b> · " if lib else "")
                + f"{_e(st.get('auto_motif') or '')}{prime}</span></div>")

    def _dernier_html(st) -> str:
        if not st.get("dernier_msg"):
            return ""
        return ("<div class='rm-ligne-choix rm-auto'><span class='lib'>Dernier message</span>"
                f"<span>💬 <b>{_e(st['dernier_msg'])}</b> · sur MyPuls</span></div>")

    def _statuts_html(c) -> str:
        st = c.get("statut") or {}
        def groupe(nom_champ, choix, actuel, auto=""):
            return "".join(
                f"<label class='rm-choix c-{k}" + (" auto" if auto == k and not actuel else "") + f"'><input type='radio' name='{nom_champ}' value='{k}'"
                + (" checked" if actuel == k else "") + f"><span>{_e(lib)}</span></label>"
                for k, lib in choix)
        def notes(k, lib):
            actuel = st.get(k) if isinstance(st.get(k), int) else 0
            return (f"<div class='rm-ligne-choix'><span class='lib'>{_e(lib)}</span>"
                    + "".join(f"<label class='rm-choix rm-note n{i}' title='{i} · {_e(NOTE_LIBS[i])}'>"
                              f"<input type='radio' name='{k}' value='{i}' data-lib='{_e(NOTE_LIBS[i])}'" + (" checked" if actuel == i else "")
                              + f"><span>{i}</span></label>" for i in range(1, 6))
                    + f"<span class='rm-note-lib' data-note-lib='{k}'>{_e(NOTE_LIBS.get(actuel, ''))}</span></div>")
        auto_k = _e(st.get("etat_auto") or "")
        return (f"<form class='rm-statuts rm-simple' method='POST' action='/rapport-managers/statut' data-auto='{auto_k}'>"
                + caches + f"<input type='hidden' name='chatteur' value='{_e(c['nom'])}'>"
                "<input type='hidden' name='panne_vu' value='1'><input type='hidden' name='notes_vu' value='1'>"
                "<div class='rm-ligne-choix'><span class='lib'>Présence</span>"
                + groupe("etat", ETATS_CHOIX, "" if st.get("etat") == "panne" else st.get("etat"), st.get("etat_auto") or "")
                + "</div><div class='rm-ligne-choix'><span class='lib'>En plus</span><label class='rm-choix c-panne' title='Se coche en plus de la présence'><input type='checkbox' name='panne' value='1'"
                + (" checked" if st.get("panne") or st.get("etat") == "panne" else "") + "><span>🔌 Panne de courant</span></label></div>"
                + _auto_html(st) + _dernier_html(st)
                + "<div class='rm-ligne-choix'><span class='lib'>Partage d’écran</span>" + groupe("partage", PARTAGES, st.get("partage")) + "</div>"
                + "".join(notes(k, lib) for k, lib in NOTES)
                + "<div class='rm-ligne-choix'><span class='lib'>Motif / pourquoi</span>"
                f"<input class='rm-pourquoi' name='pourquoi' maxlength='{TEXTE_MAX}' value='{_e(st.get('pourquoi') or '')}' placeholder='Obligatoire pour une absence ou un retard justifié · panne, pas de partage…'>"
                "</div>"
                "<div class='rm-ligne-choix' style='align-items:flex-start'><span class='lib' style='padding-top:7px'>Commentaire</span>"
                f"<textarea class='rm-pourquoi' name='commentaire' maxlength='{COMMENTAIRE_MAX}' rows='2' "
                "placeholder='Comment s’est passé son shift : bon travail ou non, retards, coupures, sorties, partage d’écran…'>"
                f"{_e(st.get('commentaire') or '')}</textarea></div>"
                "<div class='rm-pied'><span class='faible'>"
                + (f"Par {_e(st.get('statut_auteur'))}" if st.get("statut_auteur") else "")
                + "</span><span><noscript><button class='btn' type='submit'>Enregistrer</button></noscript>"
                "<span class='rm-msg faible'></span></span></div></form>")

    cartes = []
    for n, c in enumerate(liste):
        faites = sum(1 for f in c["fiches"] if fiche_complete(f))
        fiches = "".join(_fiche_html(jour, marche, shift, c["nom"], i, f, f"rm{n}-{i}", url_capture)
                         for i, f in enumerate(c["fiches"]))
        cartes.append(f"<div class='rm-carte{' fini' if faites == NB_FICHES else ''}'>"
                      f"<div class='rm-tete'>{_photo(c['photo'], c['nom'])}<div><div class='rm-nom'>{_e(c['nom'])}</div>"
                      + ("<div class='faible'>ajouté à la main</div>" if c["a_la_main"] else "")
                      + f"</div><span class='rm-compte'>{faites} / {NB_FICHES}</span></div>"
                      + _statuts_html(c)
                      + f"<div class='rm-fiches'>{fiches}</div></div>")

    ajout = ("<form class='rm-ajout' method='POST' action='/rapport-managers/fiche'>"
             f"<input type='hidden' name='jour' value='{_e(jour)}'>"
             f"<input type='hidden' name='marche' value='{_e(marche)}'>"
             f"<input type='hidden' name='shift' value='{_e(shift)}'>"
             "<input type='hidden' name='index' value='0'>"
             "<input type='hidden' name='erreur' value=''><input type='hidden' name='ameliorer' value=''>"
             "<input type='hidden' name='ajouter' value=''>"
             f"<input name='chatteur' placeholder='Nom du chatteur' required maxlength='{NOM_MAX}' autocomplete='off'>"
             "<button class='btn btn-p' type='submit'>Ajouter le chatteur</button></form>")
    if not liste:
        corps = ("<div class='mypuls-section'><p style='margin:0 0 10px'><b>Aucun chatteur sur ce shift dans le planning.</b></p>"
                 "<p class='faible' style='margin:0 0 12px'>Ajoute son nom à la main pour remplir ses fiches.</p>"
                 + ajout + note_ecartes + "</div>")
    else:
        corps = ("".join(cartes)
                 + "<div class='mypuls-section'><p class='faible' style='margin:0 0 10px'>"
                   "Un chatteur a travaillé sur ce shift sans être au planning ? Ajoute-le :</p>"
                 + ajout + note_ecartes + "</div>")
    return tete + entete + msg + info + haut + general + corps + pied
