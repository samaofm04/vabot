"""Contrôle local des tenues. Aucune écriture dans le registre ni dans le Drive.

Le processus du site garde la file des demandes et le planning de chaque
profil. Un seul calcul à la fois, dans un sous-processus CPU basse priorité.
Les propositions passent par le bouton de déplacement manuel après relecture.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT = DATA / "tenues_tri_local.json"
REGISTRE = DATA / "tenues_registre.json"
RESEAU = DATA / "pfp" / "modele" / "clip-vit-b32-vision.onnx"
PARIS = ZoneInfo("Europe/Paris")
DEFAUT = {"actif": False, "jour": 0, "heure": "08:00"}
VERROU = threading.RLock()
REVEIL = threading.Event()
_FIL = None
_EN_COURS = None
_SUIVI = None


def periode(debut, fin):
    if debut is None and fin is None:
        return None
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) for v in (debut, fin)):
        raise ValueError("dates")
    if date.fromisoformat(debut) > date.fromisoformat(fin):
        raise ValueError("dates")
    return [debut, fin]


def _selection(photos, plage):
    if not plage:
        return photos
    return {i: p for i, p in photos.items() if plage[0] <= (p.get("recu") or "") <= plage[1]}


def verifier_cible(cible):
    if cible is None:
        return
    if (not isinstance(cible, dict) or set(cible) - {"tenue", "cats", "titre"} or
            not isinstance(cible.get("tenue"), str) or not cible["tenue"].strip() or
            ("titre" in cible and (not isinstance(cible["titre"], str) or not cible["titre"])) or
            ("cats" in cible and (not isinstance(cible["cats"], list) or not cible["cats"]
                                  or not all(isinstance(c, str) and c for c in cible["cats"])))):
        raise ValueError("cible")


def _lot(sources, photos, plage, cible):
    selection = _selection(photos, plage)
    if cible is None:
        return selection
    verifier_cible(cible)
    import tenues_site
    return {p["id"]: selection[p["id"]] for cat, serie in tenues_site.classement(sources).items()
            if "cats" not in cible or cat in cible["cats"]
            for p in serie if p["id"] in selection and p["tenue"] == cible["tenue"]
            and ("titre" not in cible or p["titre"] == cible["titre"])}


def ordres(model):
    with VERROU:
        return (_lire().get(model) or {}).get("ordres", [])


def annuler(model):
    with VERROU:
        d = _lire()
        p = d.get(model, {})
        if p.get("demande") or "avant_tri" not in p:
            return False
        p["ordres"] = p.pop("avant_tri")
        p["annule"] = True
        p.pop("erreur", None)
        _sauver(d)
        return True


def _lire():
    return safe_json.load_or_prev(ETAT) if ETAT.exists() else {}


def _sauver(d):
    if not safe_json.write(ETAT, d):
        raise RuntimeError("Écriture du suivi impossible")


def _prochaine(cfg, apres):
    # Le jour local reste fixe aux passages à l'heure d'été et d'hiver.
    debut = datetime.fromtimestamp(apres, PARIS)
    h, m = map(int, cfg["heure"].split(":"))
    date = debut.date() + timedelta(days=(cfg["jour"] - debut.weekday()) % 7)
    cible = datetime(date.year, date.month, date.day, h, m, tzinfo=PARIS)
    if cible.timestamp() <= apres:
        cible += timedelta(days=7)
    return int(cible.timestamp())


def regler(model, cfg):
    if (not isinstance(cfg, dict) or type(cfg.get("actif")) is not bool
            or type(cfg.get("conserver", False)) is not bool
            or type(cfg.get("jour")) is not int or cfg["jour"] not in range(7)
            or not isinstance(cfg.get("heure"), str)
            or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", cfg["heure"])):
        raise ValueError("horaire")
    with VERROU:
        d = _lire()
        p = d.setdefault(model, {})
        p["planning"] = {k: cfg[k] for k in DEFAUT}
        if cfg.get("conserver"):
            p["planning"]["conserver"] = True
        p["prochaine"] = _prochaine(cfg, time.time()) if cfg["actif"] else None
        _sauver(d)
    REVEIL.set()


def demander(model, plage=None, conserver=False, cible=None):
    verifier_cible(cible)
    with VERROU:
        d = _lire()
        p = d.setdefault(model, {})
        if p.get("demande") and (p.get("plage") != plage or p.get("cible") != cible or p.get("conserver", False) != conserver):
            return False
        if not p.get("demande"):
            p["plage"] = plage
            p["cible"] = cible
            p["conserver"] = conserver
            p["demande"] = time.time()
            p.pop("erreur", None)
            _sauver(d)
    REVEIL.set()
    return True


def etat(model):
    with VERROU:
        p = _lire().get(model, {})
        progression = 0
        if model == _EN_COURS and _SUIVI:
            try:
                progression = min(99, max(0, int(_SUIVI.read_text())))
            except (OSError, ValueError):
                pass
        return {"planning": p.get("planning", DEFAUT), "prochaine": p.get("prochaine"),
                "progression": progression, "conserver": p.get("conserver", False), "annulable": "avant_tri" in p,
                "annule": p.get("annule", False), "plage": p.get("plage"), "cible": p.get("cible"),
                "statut": ("analyse" if model == _EN_COURS else "file" if p.get("demande")
                           else "erreur" if p.get("erreur") else "pret"),
                "resultat": p.get("resultat"), "derniere": p.get("derniere"),
                "disponible": bool(_FIL and _FIL.is_alive() and RESEAU.is_file())}


def _tour():
    global _EN_COURS, _SUIVI
    now = time.time()
    with VERROU:
        d = _lire()
        attente = []
        modif = False
        for model, p in d.items():
            if p.get("prochaine") and p["prochaine"] <= now:
                if not p.get("demande"):
                    p.update(demande=now, plage=None, cible=None, conserver=p["planning"].get("conserver", False))
                p["prochaine"] = _prochaine(p["planning"], now)
                modif = True
            if p.get("demande"):
                attente.append((p["demande"], model))
        if not attente:
            return False
        if modif:
            _sauver(d)
        _, model = min(attente)
        plage = d[model].get("plage")
        cible = d[model].get("cible")
        conserver = d[model].get("conserver", False)
        _EN_COURS = model
    resultat = None
    try:
        import tenues_site
        if model not in tenues_site.models_montrees():
            raise ValueError("Profil retiré")
        with tempfile.TemporaryDirectory(prefix="tri-vault-") as tmp:
            _SUIVI = Path(tmp) / "avancement"
            proc = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), model],
                                  env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
                                       "TRI_PLAGE": json.dumps(plage), "TRI_SUIVI": str(_SUIVI),
                                       "TRI_CIBLE": json.dumps(cible),
                                       "TRI_CONSERVER": "1" if conserver else "0"},
                                  capture_output=True, timeout=1800, check=True)
            calcul = json.loads(proc.stdout.splitlines()[-1])
            if calcul.get("empreinte") != _signature(_photos(model)):
                raise ValueError("Registre en mouvement")
            resultat = calcul
    except Exception as exc:
        print(f"[tri local] échec ({type(exc).__name__})", flush=True)
    finally:
        with VERROU:
            _EN_COURS = _SUIVI = None
            d = _lire()
            p = d[model]
            p.pop("demande", None)
            p["erreur"] = resultat is None
            if resultat is not None:
                nouveau = resultat.pop("ordres", None)
                if nouveau is not None and nouveau != p.get("ordres", []):
                    p["avant_tri"] = p.get("ordres", [])
                    p["ordres"] = nouveau
                p.update(resultat=resultat, derniere=int(time.time()), annule=False)
            _sauver(d)
    return True


def _boucle():
    while True:
        REVEIL.clear()
        try:
            if _tour():
                continue
        except Exception as exc:
            print(f"[tri local] suivi indisponible ({type(exc).__name__})", flush=True)
        REVEIL.wait(15)


def demarrer():
    global _FIL
    with VERROU:
        if not _FIL or not _FIL.is_alive():
            _FIL = threading.Thread(target=_boucle, name="tenues-local", daemon=True)
            _FIL.start()


def _sources(model):
    if not REGISTRE.exists():
        return {}
    return (json.loads(REGISTRE.read_bytes()).get(model) or {}).get("sources") or {}


def _photos(model, src=None):
    if src is None:
        src = _sources(model)
    return {i: p for i, p in src.items()
            if (p.get("nom") or "").lower().endswith((".jpg", ".jpeg", ".heic", ".png", ".webp", ".avif", ".heif"))}


def _vecteurs(lots, avancement=None):
    # Le réseau est déjà installé sur le VPS. Pas de téléchargement de poids ni de médias.
    import numpy as np
    import onnxruntime as rt
    from PIL import Image, ImageOps
    options = rt.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = rt.InferenceSession(str(RESEAU), options, providers=["CPUExecutionProvider"])
    mean = np.array([.48145466, .4578275, .40821073], dtype=np.float32)
    std = np.array([.26862954, .26130258, .27577711], dtype=np.float32)
    vecteurs, batch = {}, {}

    def inferer():
        if batch:
            v = session.run(None, {"pixel_values": np.stack(list(batch.values()))})[0]
            v /= np.maximum(1e-8, np.linalg.norm(v, axis=1, keepdims=True))
            vecteurs.update(zip(batch, v))
            batch.clear()

    for k, (cle, ids) in enumerate(lots.items()):
        if avancement and k % 4 == 0:
            avancement(4 + int(50 * k / len(lots)))
        for i in ids:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", i):
                continue
            try:
                with Image.open(DATA / "tenues_vues" / (i + "-v.jpg")) as image:
                    image = ImageOps.exif_transpose(image).convert("RGB")
                    image = ImageOps.fit(image, (224, 224), method=Image.Resampling.BICUBIC)
                    pic = np.asarray(image, dtype=np.float32) / 255
                    batch[cle] = ((pic - mean) / std).transpose(2, 0, 1)
                break
            except (OSError, ValueError):
                continue
        if len(batch) == 4:
            inferer()
    inferer()
    return vecteurs


def _signature(photos):
    items = [(i, p.get("nom"), p.get("tenue"), p.get("md5"), p.get("cat"), p.get("copie"),
              bool(p.get("garde") or p.get("main")), p.get("rang"), p.get("recu"), p.get("quand"))
             for i, p in photos.items()]
    return hashlib.sha256(json.dumps(sorted(items)).encode()).hexdigest()


def comparer(photos, vecteurs=None, avancement=None):
    import numpy as np

    def tenue(i):
        return photos[i].get("tenue") or "Autre"

    def couleur(i):
        return re.sub(r"\s+\d+$", "", tenue(i)).casefold()

    def protege(i):
        return bool(photos[i].get("main") or photos[i].get("garde"))

    lots = defaultdict(list)
    for i, p in photos.items():
        lots[p.get("md5") or i].append(i)
    v = _vecteurs(lots, avancement) if lots else {}
    if vecteurs is not None:
        vecteurs.update({i: v[h] for h, ids in lots.items() if h in v for i in ids})
    groupes = Counter(map(tenue, photos))
    conflits = [ids for ids in lots.values() if len(set(map(tenue, ids))) > 1]
    copies = Counter(p.get("copie") for p in photos.values())
    noms = Counter(p["nom"] for p in photos.values())
    anomalies = [p["nom"] for i, p in photos.items() if not p.get("copie") or copies[p["copie"]] > 1
                 or noms[p["nom"]] > 1 or not p["nom"].startswith(f"{tenue(i)} - {p.get('cat')} ")]
    refs = {h: ids[0] for h, ids in lots.items() if h in v and len(set(map(tenue, ids))) == 1
            and tenue(ids[0]) not in ("Autre", "Sans tenue")}
    voisines = list(refs.values())
    if refs:
        matrice = np.stack([v[h] for h in refs])
        couleurs = np.array(list(map(couleur, voisines)))
        index = {h: n for n, h in enumerate(refs)}
    propositions = []
    for h, ids in lots.items():
        i = ids[0]
        if (not refs or h not in v or any(map(protege, ids)) or tenue(i) == "Sans tenue"
                or len(set(map(tenue, ids))) != 1):
            continue
        sim = matrice @ v[h]
        if h in index:
            sim[index[h]] = -np.inf
        if tenue(i) != "Autre":
            sim[couleurs != couleur(i)] = -np.inf
        proches = [voisines[n] for n in np.argsort(-sim)[:3] if np.isfinite(sim[n])]
        if not proches or tenue(proches[0]) == tenue(i):
            continue
        cible = tenue(proches[0])
        accord = sum(tenue(j) == cible for j in proches)
        # Pour une photo sans groupe, ne proposer qu'un accord unanime.
        if (tenue(i) == "Autre" or groupes[tenue(i)] == 1) and accord < 3:
            continue
        for j in ids:
            propositions.append({"id": j, "nom": photos[j]["nom"], "de": tenue(j), "vers": cible,
                                  "exemple": proches[0], "accord": accord, "sur": len(proches)})
    propositions.sort(key=lambda x: (-x["accord"], x["nom"]))
    return {"photos": len(photos), "distinctes": len(lots), "analysees": len(v), "groupes": groupes,
            "a_trier": [p["nom"] for i, p in photos.items() if tenue(i) == "Autre"],
            "manquantes": [photos[i]["nom"] for h, ids in lots.items() if h not in v for i in ids],
            "conflits": [[photos[i]["nom"] for i in ids] for ids in conflits],
            "anomalies": anomalies, "propositions": propositions, "empreinte": _signature(photos)}


def analyser(profil, plage, avancement, conserver=False, cible=None):
    import tenues_site
    import tenues_visuel as vis
    avancement(1)
    sources = _sources(profil)
    toutes = _photos(profil, sources)
    selection = _lot(sources, toutes, plage, cible)
    if not selection:
        raise ValueError("vide")
    vecteurs = {}
    rapport = comparer(selection, vecteurs, avancement)
    avancement(55)
    eligibles, mesure = vis._mesures(selection, vecteurs, DATA / "tenues_vues", conserver)
    if not vecteurs:
        raise ValueError("Pas de miniature")
    base, ancien = tenues_site.classement(sources), ordres(profil)
    ordre, bilan = vis.calculer(base, ancien, eligibles, mesure, avancement)
    for liste in base.values():
        avant, apres = vis.appliquer(liste, ancien), vis.appliquer(liste, ordre)
        for a, b in zip(avant, apres):
            if a["id"] != b["id"] and (a["id"] not in eligibles or b["id"] not in eligibles):
                raise ValueError("Tri hors sélection")
    bilan["manuelles"] = sum(p.get("rang") is not None for p in selection.values()) if conserver else 0
    bilan["conserver"] = conserver
    bilan["sans_repere"] = len(selection) - len(eligibles) - bilan["manuelles"]
    rapport.update(ordres=ordre, visuel=bilan, empreinte=_signature(toutes), plage=plage, cible=cible)
    return rapport


if __name__ == "__main__":
    os.nice(15)
    profil = sys.argv[1]
    suivi = os.environ.get("TRI_SUIVI")

    def avancer(n):
        if suivi:
            tmp = Path(suivi).with_suffix(".tmp")
            tmp.write_text(str(n))
            tmp.replace(suivi)

    for _ in range(2):
        rapport = analyser(profil, json.loads(os.environ.get("TRI_PLAGE", "null")), avancer,
                           conserver=os.environ.get("TRI_CONSERVER") == "1",
                           cible=json.loads(os.environ.get("TRI_CIBLE", "null")))
        if _signature(_photos(profil)) == rapport["empreinte"]:
            print(json.dumps(rapport))
            break
    else:
        raise SystemExit("Registre en mouvement")
