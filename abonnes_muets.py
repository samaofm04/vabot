"""Pastille « à vérifier » de la page de la direction (/trust/liens) : les VA
dont presque aucun abonné n'écrit à la model.

La colonne « Conversion » donne un pourcentage seul : 0 % sur 3 abonnés et 4 %
sur 49 s'y ressemblent, et le tri « muets d'abord » met en tête les VA à 0 %
avec trois abonnés. Au 31/12/2026, quinzaine en cours : 24 VA à 0 % avec moins
de 20 abonnés, qui cachaient les 6 vrais cas (212 abonnés).

- Les nombres viennent de conversion_va.detail (abonnés, relus, qui parlent),
  posés par stats_va.chiffres dans chaque lecture. Rien n'est relu ici.
- Seuls les liens de Lia sont mesurés : un VA hors de ces liens est « non
  mesuré », jamais « bon ».
- Rien n'est retiré d'une paie : la pastille dit où regarder, c'est tout.
- Jamais sur la page du VA : il ne doit pas savoir ce qui est surveillé.

Réglages : data/abonnes_muets.json {"mode", "seuil", "minimum"}. Mode
« essai » par défaut, et sans fichier : seul le compte du propriétaire voit la
pastille, ni les autres admins, ni les managers entrés par leur clé. Pour ouvrir :
    python -c "import abonnes_muets as a; a.ouvrir('reel')"
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

import safe_json

FICHIER = Path(__file__).resolve().parent / "data" / "abonnes_muets.json"
MODES = ("essai", "reel")

#: En dessous de cette part d'abonnés qui parlent (en %) : à vérifier. La
#: moyenne des liens de Lia est de 21 % sur la quinzaine du 16/12/2026.
SEUIL = 10.0
#: Abonnés relus qu'il faut pour juger : à 21 % de moyenne, 0 sur 5 arrive
#: tout seul une fois sur trois.
MINIMUM = 20


def reglages() -> Dict[str, Any]:
    """{mode, seuil, minimum} ; une valeur absente ou absurde rend celle par
    défaut, un mode inconnu rend « essai ». Ne lève pas."""
    try:
        # fichier absent ou abîmé = essai : safe_json.load irait sinon reprendre
        # un .prev, et un fichier effacé pour couper resterait en « reel »
        d = safe_json.load_reglages(FICHIER, {}) if FICHIER.exists() else {}
    except Exception as e:                                   # noqa: BLE001
        print(f"[abonnes-muets] réglages illisibles : {type(e).__name__}: {e}", flush=True)
        d = {}
    d = d if isinstance(d, dict) else {}

    def nombre(v: Any, defaut: float, haut: float) -> float:
        bon = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= haut
        return v if bon else defaut
    return {"mode": d.get("mode") if d.get("mode") in MODES else "essai",
            "seuil": float(nombre(d.get("seuil"), SEUIL, 100)),
            "minimum": int(max(1, nombre(d.get("minimum"), MINIMUM, 10**6)))}


def ouvrir(mode: str) -> None:
    """Passe en « reel » (les managers voient aussi la pastille) ou revient en
    « essai ». Garde le seuil et le minimum déjà réglés."""
    if mode not in MODES:
        raise ValueError(f"mode inconnu : {mode!r}")
    if not safe_json.write(FICHIER, {**reglages(), "mode": mode}, backup=False):
        raise OSError(f"réglages non écrits ({FICHIER})")


def visible(proprietaire: bool, r: Mapping[str, Any]) -> bool:
    """La pastille se montre-t-elle ? En essai, au propriétaire seul : un autre
    admin la voyait (31/12/2026) alors que rien n'était encore ouvert."""
    return bool(proprietaire) or r.get("mode") == "reel"


def compter(codes: Iterable[Any], du: str, au: str) -> Optional[Dict[str, int]]:
    """{total, relus, parlent} de ces liens de Lia sur la période ; None sans
    lien de Lia (rien à mesurer, à ne pas confondre avec zéro abonné)."""
    codes = list(codes)
    if not codes:
        return None
    import conversion_va
    return conversion_va.detail(codes, du, au)


def etat(n: Any, r: Mapping[str, Any]) -> str:
    """Ce que disent les trois nombres d'un VA :
      "non_mesure"  aucun nombre (hors liens de Lia, ou lecture d'avant) ;
      "aucun"       aucun abonné sur la période ;
      "en_cours"    trop d'abonnés pas encore relus par la boucle horaire ;
      "peu"         moins de `minimum` abonnés relus : trop peu pour juger ;
      "verifier"    la part qui parle est sous le seuil ;
      "ok"          le reste.
    La page y ajoute "non_lu" : le VA n'a aucune ligne dans la lecture."""
    if not isinstance(n, Mapping):
        return "non_mesure"
    import conversion_va
    total, relus, parlent = (int(n.get(k) or 0) for k in ("total", "relus", "parlent"))
    if not total:
        return "aucun"
    # la même limite que le pourcentage affiché : jamais une pastille à côté
    # d'un « — »
    if relus < total * conversion_va.PART_RELUE_MIN:
        return "en_cours"
    if relus < r["minimum"]:
        return "peu"
    return "verifier" if parlent * 100.0 < r["seuil"] * relus else "ok"


# ─── ce que la page affiche ──────────────────────────────────────────────
_PETIT = {"non_mesure": "non mesuré", "en_cours": "lecture en cours", "peu": "trop peu pour juger"}


def cellule(pct: str, n: Any, e: str) -> str:
    """La case « Conversion » : le pourcentage déjà écrit, la pastille ou la
    raison de son absence, et les trois nombres au survol."""
    titre = ""
    if isinstance(n, Mapping) and n.get("total"):
        titre = (f' title="{int(n["parlent"])} qui parlent sur {int(n["relus"])} relus, '
                 f'{int(n["total"])} abonnés"')
    if e == "verifier":
        muets = int(n["relus"]) - int(n["parlent"])
        # sur deux lignes : côte à côte, la colonne poussait l'adresse USDC hors de l'écran
        bas = ('<span class="det"><span class="nv o2">à vérifier</span></span>'
               f'<span class="det">{muets} muets sur {int(n["relus"])}</span>')
    else:
        bas = f'<span class="det">{_PETIT[e]}</span>' if e in _PETIT else ""
    if e == "non_mesure":
        if pct == "—":
            pct = ""                     # « — » puis « non mesuré » : deux fois la même chose
        else:
            bas = ""                     # lecture d'avant ce module : le taux est là, pas ses nombres
    return f"<td{titre}>{pct}{bas}</td>"


def compte(lignes: Iterable[Mapping[str, Any]], lien: str, actif: bool, r: Mapping[str, Any],
           fini: bool = True) -> str:
    """Le compte en haut de la page, qui est aussi le filtre. `lien` : adresse
    déjà échappée, qui met le filtre ou l'enlève. `fini` : faux tant que la première
    lecture de la période tourne ; sans ça, « Aucun VA à vérifier » s'affichait
    quand 3 VA sur 380 étaient lus."""
    lignes = list(lignes)
    v = [x["muets"] for x in lignes if x["muets_etat"] == "verifier"]
    if v:
        muets = sum(int(n["relus"]) - int(n["parlent"]) for n in v)
        texte = f"{len(v)} VA à vérifier · {muets} abonnés muets"
    elif not fini:
        texte = "Abonnés muets : lecture en cours"
    elif any(x["muets_etat"] in ("ok", "peu") for x in lignes):
        texte = "Aucun VA à vérifier"
    else:
        # lectures d'avant ce module, ou rien que des VA hors liens de Lia :
        # « aucun à vérifier » passerait pour un feu vert
        texte = "Abonnés muets : pas encore mesurés"
    attente = sum(1 for x in lignes if x["muets_etat"] == "en_cours")
    if attente:
        texte += f" · {attente} VA en cours de lecture"
    # une lecture arrêtée en route compte comme finie : 1 VA lu sur 6 donnait
    # « Aucun VA à vérifier » tout court, un faux feu vert avant la paie
    non_lus = sum(1 for x in lignes if x["muets_etat"] == "non_lu") if fini else 0
    if non_lus:
        texte += f" · {non_lus} VA non lu{'s' if non_lus > 1 else ''}"
    # ... et un VA hors liens de Lia n'est pas un bon VA (« pas encore
    # mesurés » le dit déjà pour tous)
    hors = sum(1 for x in lignes if x["muets_etat"] == "non_mesure")
    if hors and not texte.startswith("Abonnés muets"):
        texte += f" · {hors} VA non mesuré{'s' if hors > 1 else ''}"
    if v or actif:
        on = ' class="on" aria-current="true"' if actif else ""
        texte = f'<a href="{lien}"{on}>{texte}{" ✕" if actif else ""}</a>'
    else:
        texte = f'<span class="fl">{texte}</span>'
    essai = '<span class="fl">Essai : toi seul le vois</span>' if r.get("mode") != "reel" else ""
    return f'<nav class="tris muets" aria-label="Abonnés muets">{texte}{essai}</nav>'
