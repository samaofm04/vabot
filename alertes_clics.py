# -*- coding: utf-8 -*-
"""alertes_clics.py — prévenir quand les clics des liens s'effondrent, ou que
leur relevé s'arrête.

POURQUOI (31/12/2026) : le dossier YOSHIKI est passé de 2 946 clics le 21/12 à
336 le 29/12 sans que personne soit prévenu. L'âge du relevé n'était lu que
pour l'affichage : service arrêté, les pages montraient de vieux chiffres.

Trois événements, du plus sûr au plus fin :
- « releve »  : data/clics_openscale.json n'a pas bougé depuis 30 min (le
  service du VPS passe toutes les 10 min). Les clics sont alors INCONNUS, pas
  en baisse : rien d'autre n'est jugé tant qu'il n'est pas revenu ;
- « silence » : le relevé passe, mais aucun clic de plus depuis 1 h, tous liens
  confondus. Sur les 14 jours d'avant le 31/12, le plus long trou entre deux
  clics était de 5 minutes, nuit comprise ;
- « chute »   : la VEILLE d'un dossier OpenScale (ou de l'ensemble) est très
  sous la médiane des 7 jours d'avant. La veille et pas le jour même : le
  fichier ne garde que des totaux par jour, et les jours sont très inégaux.

Un incident s'ouvre, est annoncé UNE fois, puis « rétabli » une fois. Même
moteur horaire et même groupe Telegram que alertes_echeances.py, appelé par
cogs/alertes.py toutes les 15 min.

MODE ESSAI par défaut : rien ne part, le message s'écrit dans
data/alertes_clics_essai.json. Pour envoyer vraiment :
data/alertes_clics_reglage.json = {"mode": "reel"}.

    python alertes_clics.py            ce qui serait dit maintenant
    python alertes_clics.py rejouer    ce qui aurait été dit, jour par jour
Ces deux commandes n'écrivent rien et n'envoient rien.
"""
from __future__ import annotations

import statistics
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import alertes_echeances as ae
import clics_openscale as co
import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER = DATA_DIR / "alertes_clics.json"
JOURNAL_ESSAI = DATA_DIR / "alertes_clics_essai.json"
REGLAGE = DATA_DIR / "alertes_clics_reglage.json"
JOURNAL_MAX = 200

DESTINATAIRE = "groupe Telegram des alertes (celui des alertes SFS)"

RELEVE_MAX_S = 30 * 60
SILENCE_S = 60 * 60
#: Sous ce volume quotidien, une heure sans clic n'a rien d'anormal.
SILENCE_VOLUME = 500

JOURS_REF = 7
#: Moins de jours que ça derrière soi : pas de « d'habitude », donc pas d'alerte.
JOURS_REF_MIN = 5
SEUIL_CHUTE = 0.35
#: Rétabli à 60 % du niveau D'AVANT la chute. Pas de la médiane du jour : elle
#: suit la baisse, et finirait par dire « rétabli » sur un dossier resté à terre.
SEUIL_RETABLI = 0.60
#: Les dossiers de 5 à 8 pages font 20 à 100 clics par jour, du simple au
#: quintuple sans raison : sous ce volume, l'alerte ne serait que du bruit.
VOLUME_MIN = 200
#: Un dossier jamais remonté est à son nouveau niveau : on ferme sans un mot,
#: sinon une chute suivante du même dossier ne serait plus jamais dite.
OUBLI_JOURS = 7

TOUT = "chute:*"


# ---- Fichiers ----------------------------------------------------------------

def mode() -> str:
    """« reel » seulement si c'est écrit tel quel ; tout le reste vaut essai."""
    d = safe_json.load(REGLAGE, None)
    return "reel" if isinstance(d, dict) and d.get("mode") == "reel" else "essai"


def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("incidents"), dict):
        d["incidents"] = {}
    return d


def _ecrire(chemin: Path, contenu: Any) -> bool:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    return bool(safe_json.write(chemin, contenu))


def lire() -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(relevé des clics, {slug: page}), None pour ce qui manque ou ne se lit pas."""
    clics = co._etat()
    pages = None
    try:
        d = safe_json.load_or_prev(co.FICHIER_PAGES) if co.FICHIER_PAGES.exists() else None
        if isinstance(d, dict) and isinstance(d.get("pages"), dict):
            pages = d["pages"]
    except Exception as e:                                   # noqa: BLE001
        print(f"[alertes-clics] pages illisibles : {type(e).__name__}: {e}", flush=True)
    return clics, pages


# ---- Chiffres ----------------------------------------------------------------

def _total(jours: Any, jour: str) -> int:
    v = jours.get(jour) if isinstance(jours, dict) else None
    try:
        return int(v[0] or 0) if isinstance(v, list) and v else 0
    except (TypeError, ValueError):
        return 0


def _quand(clics: Optional[Dict[str, Any]]) -> Optional[int]:
    try:
        return int(clics["quand"]) if clics and clics.get("quand") else None
    except (TypeError, ValueError):
        return None


def _jours_ref(liens: Dict[str, Any], veille: str) -> List[str]:
    """Les 7 jours d'avant la veille, sans ceux qu'aucun lien ne porte : avant
    le premier relevé, ou perdus (le service ne relit que 3 jours en arrière).
    Un jour jamais mesuré n'est pas un jour à zéro."""
    mesures = {j for js in liens.values() if isinstance(js, dict) for j in js}
    d = date.fromisoformat(veille)
    jours = [(d - timedelta(days=i)).isoformat() for i in range(1, JOURS_REF + 1)]
    return [j for j in jours if j in mesures]


def _dossier(pages: Dict[str, Any], slug: str) -> str:
    p = pages.get(slug)
    return str(p.get("dossier") or "").strip() if isinstance(p, dict) else ""


def mesurer_veille(liens: Dict[str, Any], pages: Optional[Dict[str, Any]],
                   veille: str) -> Dict[str, Dict[str, Any]]:
    """{clé: {nom, veille, ref, pages}} pour l'ensemble et chaque dossier.
    `pages` = celles qui ont le plus perdu. {} sans assez de jours derrière."""
    ref = _jours_ref(liens, veille)
    if len(ref) < JOURS_REF_MIN:
        return {}
    groupes: Dict[str, List[str]] = {TOUT: list(liens)}
    for s in liens if pages is not None else ():
        d = _dossier(pages, s)
        # sans dossier (page supprimée depuis) : comptée dans l'ensemble seulement
        if d:
            groupes.setdefault("chute:" + d, []).append(s)
    out = {}
    for cle, slugs in groupes.items():
        pertes = []
        for s in slugs:
            perte = statistics.median(_total(liens[s], j) for j in ref) - _total(liens[s], veille)
            if perte > 0:
                p = (pages or {}).get(s)
                p = p if isinstance(p, dict) else {}
                pertes.append((perte, str(p.get("titre") or s).strip()[:48],
                               p.get("statut") == "paused"))
        pertes.sort(key=lambda x: (-x[0], x[1]))
        # une page à -1 clic n'explique rien : on ne nomme que celles qui pèsent
        poids = 0.05 * sum(p for p, _, _ in pertes)
        out[cle] = {"nom": "Tous les liens" if cle == TOUT else cle[6:].replace(" / ", " › "),
                    "veille": sum(_total(liens[s], veille) for s in slugs),
                    "ref": int(statistics.median(
                        sum(_total(liens[s], j) for s in slugs) for j in ref)),
                    "pages": [[n, int(p), pause] for p, n, pause in pertes[:3] if p >= poids]}
    return out


# ---- Décision ----------------------------------------------------------------

def _ouvrir(incidents: Dict[str, Any], cle: str, maintenant: float, **infos) -> None:
    i = incidents.get(cle)
    if i is None:
        incidents[cle] = {"ouvert": int(maintenant), "annonce": "", **infos}
        print(f"[alertes-clics] incident ouvert : {cle}", flush=True)
    else:
        i.pop("retabli", None)              # retombé avant qu'on ait dit « rétabli »


def _fermer(incidents: Dict[str, Any], cle: str, maintenant: float, **infos) -> None:
    i = incidents.get(cle)
    if i is not None and not i.get("retabli"):
        i.update(infos, retabli=int(maintenant))
        print(f"[alertes-clics] rétabli : {cle}", flush=True)


def evaluer(clics: Optional[Dict[str, Any]], pages: Optional[Dict[str, Any]],
            etat: Dict[str, Any], maintenant: float) -> List[str]:
    """Met à jour etat["incidents"] ; rend les avertissements. N'envoie rien."""
    inc = etat["incidents"]
    quand = _quand(clics)
    if quand is None or maintenant - quand > RELEVE_MAX_S:
        _ouvrir(inc, "releve", maintenant, dernier=quand)
        return []
    _fermer(inc, "releve", maintenant)

    avert: List[str] = []
    liens = clics["liens"]
    aujourdhui = ae._jour(quand)
    veille = (date.fromisoformat(aujourdhui) - timedelta(days=1)).isoformat()
    mesures = mesurer_veille(liens, pages, veille)

    # Silence : daté par les relevés, pas par l'horloge. Un service resté
    # arrêté 3 h ne doit pas laisser croire à 3 h sans clic en revenant.
    cumul = [aujourdhui, sum(_total(js, aujourdhui) for js in liens.values())]
    vu = etat.get("cumul")
    if not isinstance(vu, dict) or vu.get("valeur") != cumul:
        etat["cumul"] = {"valeur": cumul, "quand": quand}
        _fermer(inc, "silence", maintenant)
    elif (quand - vu["quand"] >= SILENCE_S
          and mesures.get(TOUT, {}).get("ref", 0) >= SILENCE_VOLUME):
        _ouvrir(inc, "silence", maintenant, dernier=vu["quand"])

    if not mesures:
        avert.append("moins de 5 jours de clics : chutes non jugées")
        return avert
    if pages is None:
        # leurs incidents restent ouverts : « je ne vois plus les dossiers »
        # n'est pas « ils sont remontés »
        avert.append("liste des pages absente : chutes par dossier non jugées")
    for cle, m in mesures.items():
        if cle in inc:
            if m["veille"] >= SEUIL_RETABLI * inc[cle]["ref"]:
                _fermer(inc, cle, maintenant, retour=m["veille"])
            else:
                inc[cle].pop("retabli", None)
        elif m["ref"] >= VOLUME_MIN and m["veille"] <= SEUIL_CHUTE * m["ref"]:
            _ouvrir(inc, cle, maintenant, jour=veille, **m)
    for cle in [k for k in inc if k.startswith("chute:")]:
        disparu = pages is not None and cle not in mesures
        age = (date.fromisoformat(veille) - date.fromisoformat(inc[cle]["jour"])).days
        if disparu or (age >= OUBLI_JOURS and not inc[cle].get("retabli")):
            print(f"[alertes-clics] fermé sans message : {cle} "
                  f"({'dossier disparu' if disparu else 'nouveau niveau'})", flush=True)
            del inc[cle]
    return avert


# ---- Textes ------------------------------------------------------------------

def _n(n: int) -> str:
    return f"{int(n):,}".replace(",", " ")


def _heure(ts: Optional[float]) -> str:
    return ae._paris(ts).strftime("%d/%m à %H:%M") if ts else ""


def _date(jour: str) -> str:
    return date.fromisoformat(jour).strftime("%d/%m")


def _ligne_chute(i: Dict[str, Any]) -> str:
    t = f"• {i['nom']} : {_n(i['veille'])} clics, d'habitude {_n(i['ref'])}"
    if i.get("pages"):
        t += "\n   Surtout : " + ", ".join(
            f"{nom} (-{_n(perte)}{', en pause' if pause else ''})"
            for nom, perte, pause in i["pages"])
    return t


def _ordre(cles: List[str], inc: Dict[str, Any]) -> List[str]:
    """L'ensemble d'abord, puis les plus grosses pertes."""
    return sorted(cles, key=lambda k: (k != TOUT, inc[k]["veille"] - inc[k]["ref"]))


def messages(inc: Dict[str, Any], m: str) -> List[Tuple[List[str], str, bool]]:
    """[(clés, texte, retour ?)] de ce qui reste à dire. Les chutes d'un même
    jour tiennent dans UN message : une panne générale en ouvre dix d'un coup."""
    out: List[Tuple[List[str], str, bool]] = []
    # dit en essai seulement = personne ne l'a lu : au passage en réel, un
    # incident encore ouvert est annoncé pour de bon
    dit = {k: bool(i["annonce"]) and i["annonce"] in ("reel", m) for k, i in inc.items()}
    neufs = [k for k, i in inc.items() if not i.get("retabli") and not dit[k]]
    finis = [k for k, i in inc.items() if i.get("retabli") and dit[k]]

    if "releve" in neufs:
        d = inc["releve"].get("dernier")
        out.append((["releve"],
                    "⏸️ Relevé des clics arrêté\n"
                    + (f"Dernier relevé : {_heure(d)}.\n" if d else "Le fichier des clics est introuvable.\n")
                    + "Les clics affichés sur le site ne bougent plus. Les liens, eux, marchent peut-être.\n"
                    "À faire : relancer openscale-clics sur le VPS.", False))
    if "silence" in neufs:
        out.append((["silence"],
                    "🚨 Plus aucun clic sur les liens\n"
                    f"Rien depuis le {_heure(inc['silence'].get('dernier'))}, tous dossiers confondus.\n"
                    "À faire : ouvrir une page preess.me et cliquer sur le bouton.", False))
    par_jour: Dict[str, List[str]] = {}
    for k in neufs:
        if k.startswith("chute:"):
            par_jour.setdefault(inc[k]["jour"], []).append(k)
    for jour, cles in sorted(par_jour.items()):
        cles = _ordre(cles, inc)
        out.append((cles, f"📉 Clics en chute le {_date(jour)}\n"
                    + "\n".join(_ligne_chute(inc[k]) for k in cles), False))

    if "releve" in finis:
        out.append((["releve"], "✅ Le relevé des clics est reparti", True))
    if "silence" in finis:
        out.append((["silence"], "✅ Les clics sont revenus sur les liens", True))
    cles = _ordre([k for k in finis if k.startswith("chute:")], inc)
    if cles:
        out.append((cles, "✅ Clics remontés\n" + "\n".join(
            f"• {inc[k]['nom']} : {_n(inc[k]['retour'])} clics" for k in cles), True))
    return out


# ---- Envoi -------------------------------------------------------------------

def _noter_essai(texte: str, maintenant: float) -> Dict[str, Any]:
    j = safe_json.load(JOURNAL_ESSAI, None)
    j = j if isinstance(j, list) else []
    j.append({"quand": _iso(maintenant), "destinataire": DESTINATAIRE, "texte": texte})
    ok = _ecrire(JOURNAL_ESSAI, j[-JOURNAL_MAX:])
    return {"ok": ok, "error": "" if ok else "journal d'essai non écrit"}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


_DERNIERE_ERREUR = {"texte": ""}


def tour(maintenant: Optional[float] = None,
         envoyer: Optional[Callable[[str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Un passage : lire, juger, dire ce qui est neuf, noter."""
    maintenant = time.time() if maintenant is None else maintenant
    m = mode()
    etat = charger()
    inc = etat["incidents"]
    clics, pages = lire()
    avert = evaluer(clics, pages, etat, maintenant)

    # fini sans que personne l'ait su (la nuit, ou en essai) : rien à dire
    for k in [k for k, i in inc.items()
              if i.get("retabli") and not (i["annonce"] and i["annonce"] in ("reel", m))]:
        del inc[k]

    bilan: Dict[str, Any] = {"mode": m, "dits": [], "gardes": [], "erreurs": []}
    a_dire = messages(inc, m)
    if a_dire and not ae.dans_les_heures(maintenant):
        bilan["gardes"], a_dire = [k for c, _, _ in a_dire for k in c], []
    # l'état doit pouvoir s'écrire AVANT d'envoyer : sinon « déjà dit » se perd
    # et le même message repart toutes les 15 min
    if a_dire and not _ecrire(FICHIER, etat):
        bilan["erreurs"], a_dire = ["état non écrit, rien envoyé"], []
    for cles, texte, retour in a_dire:
        try:
            r = (_noter_essai(texte, maintenant) if m != "reel"
                 else (envoyer or ae.envoyer_telegram)(texte)) or {}
        except Exception as e:                               # noqa: BLE001
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        if not r.get("ok"):
            bilan["erreurs"].append(f"{cles[0]} : {r.get('error') or 'envoi refusé'}"[:300])
            continue
        for k in cles:
            if retour:
                inc.pop(k, None)
            else:
                inc[k]["annonce"] = m
        _ecrire(FICHIER, etat)
        bilan["dits"] += cles
        print(f"[alertes-clics] {'envoyé' if m == 'reel' else 'essai, noté au journal'} : "
              + ", ".join(cles), flush=True)

    erreur = " | ".join(bilan["erreurs"])
    if erreur and erreur != _DERNIERE_ERREUR["texte"]:       # pas une ligne par tour
        print(f"[alertes-clics] réessai au prochain tour : {erreur}", flush=True)
    _DERNIERE_ERREUR["texte"] = erreur
    etat["dernier_tour"] = {"quand": _iso(maintenant), "avertissements": avert, **bilan}
    _ecrire(FICHIER, etat)
    return bilan


# ---- À la main ---------------------------------------------------------------

def rejouer(clics: Dict[str, Any], pages: Optional[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """[(jour du message, texte)] : ce que les chutes auraient fait dire chaque
    matin, avec les seuils d'aujourd'hui. Sert à les régler. Le relevé arrêté
    et le silence ne se rejouent pas : le fichier n'en garde pas la trace."""
    jours = sorted({j for js in clics["liens"].values() for j in js})
    etat: Dict[str, Any] = {"incidents": {}}
    dits = []
    for j in jours[1:]:
        t = datetime.fromisoformat(j + "T09:05:00+00:00").timestamp()
        vus = {s: {k: v for k, v in js.items() if k <= j} for s, js in clics["liens"].items()}
        evaluer({"quand": int(t), "liens": vus}, pages, etat, t)
        for cles, texte, retour in messages(etat["incidents"], "essai"):
            dits.append((j, texte))
            for k in cles:
                if retour:
                    del etat["incidents"][k]
                else:
                    etat["incidents"][k]["annonce"] = "essai"
    return dits


def main(args: List[str]) -> int:
    clics, pages = lire()
    if args[:1] == ["rejouer"]:
        if clics is None:
            print("Pas de fichier de clics ici.")
            return 1
        for jour, texte in rejouer(clics, pages):
            print(f"--- {_date(jour)} au matin\n{texte}")
        return 0
    etat = charger()
    avert = evaluer(clics, pages, etat, time.time())
    print(f"Mode : {mode()}")
    for a in avert:
        print(f"({a})")
    for _, texte, _ in messages(etat["incidents"], mode()) or [([], "Rien à dire.", False)]:
        print(f"---\n{texte}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
