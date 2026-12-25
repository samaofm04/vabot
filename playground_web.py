# -*- coding: utf-8 -*-
"""Playground de Bamboula (ChatNow) : youl4b.com/playground, le propriétaire seul.

Demande du 25/12/2026 : il joue lui-même le fan (« c'est moi le personnage »), le
VRAI cerveau lui répond, il commente une réponse qu'il n'aime pas puis la rejoue,
et il revient en arrière (« comme si je changeais de multivers »). Plusieurs
personnages, chacun avec ses règles, ses photos et sa plateforme (Telegram ou autre).

Ses essais ne partent chez personne. Mais depuis le 25/12 (« brancher l'entraînement
directement sur ChatNow »), /opt/convs-chatnow/serveur.py lit les réglages du PREMIER
personnage par reglages_cerveau() : les changer ici change ce que reçoivent les vrais fans.

Ce cerveau n'a pas d'accès par mot de passe ici : une clé partagée, créée au premier
appel dans data/playground.cle, qu'il relit à chaque demande.
"""
import base64
import copy
import io
import os
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import safe_json

CERVEAU = os.environ.get("BAMBOULA_URL", "http://127.0.0.1:8790")
DATA = Path("data")
_VERROU = threading.RLock()
_EN_COURS = set()          # numéros des conversations où Bamboula est en train d'écrire

# nom -> (titre, [(choix, consigne donnée au cerveau)], choix de départ). Une consigne
# vide = Bamboula comme d'habitude : par défaut, le Playground répond comme le vrai.
REGLAGES = {
    "ton": ("Façon de parler", [
        ("Comme d'habitude", ""), ("Timide", "Tu es plutôt timide et douce, tu oses à moitié."),
        ("Très taquine", "Tu es très taquine et joueuse, tu le provoques gentiment."),
        ("Plus posée", "Tu es posée et calme, tu prends ton temps.")]),
    "longueur": ("Longueur des messages", [
        ("Comme d'habitude", ""), ("Très courte", "Tes messages font 8 mots au maximum."),
        ("Courte", "Tes messages font une seule phrase courte."), ("Moyenne", "Tes messages font deux phrases.")]),
    "emojis": ("Emojis", [
        ("Comme d'habitude", ""), ("Aucun", "N'écris aucun emoji."), ("Peu", "Un emoji de temps en temps, pas à chaque message."),
        ("Beaucoup", "Mets un ou deux emojis dans chaque message.")]),
    # Fait par le code du cerveau, pas demandé au modèle : il n'obéissait qu'une fois sur deux.
    "ecriture": ("Ponctuation", [
        ("Comme d'habitude", ""), ("Comme un SMS", "Écris comme un SMS : pas de virgule, pas de point, pas de « ! », pas de « … ».")]),
    "flirt": ("Niveau de flirt", [
        ("Comme d'habitude", ""), ("Léger", "Le flirt reste très léger, tu fais surtout connaissance."),
        ("Chaud", "Tu flirtes franchement, avec des sous-entendus, sans rien décrire d'explicite.")]),
    "invite": ("Moment de l'invitation", [("Comme d'habitude", "")] + [("Au 1er message" if n == 1 else f"Au {n}e message", "") for n in (1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15)]),
    "photos": ("Photos", [
        ("Quand il demande", ""), ("Elle en propose aussi", "Tu peux lui proposer de toi-même de lui envoyer une photo."),
        ("Jamais", "Tu n'envoies pas de photo : s'il en demande une, tu esquives avec humour.")]),
}


PLATEFORMES = ["Telegram", "Snapchat", "Instagram", "WhatsApp", "OnlyFans", "MYM"]
TYPES_PHOTOS = ("default", "visage", "corps", "pieds")


def _heure():
    return datetime.now(ZoneInfo("Europe/Paris")).strftime("%H:%M")


def _perso(i, **k):
    """Un personnage et tous ses réglages. Champs vides = comme le vrai Bamboula."""
    return {"id": i, "nom": "", "age": "", "ville": "", "bio": "", "actif": True, "regles": "", "retenir": [],
            "moment": "", "exemples": [], "interdits": [], "accroches": [], "relances": [], "cerveau": "",
            "choix": {c: v[1][0][0] for c, v in REGLAGES.items()}, "ajouts": {}, "photos_off": [], "photos": {},
            "plateforme": "Telegram", "pseudos": {}, **k}


def _vide():
    return {"persos": [_perso(1)], "convs": [{"n": 1, "p": 1, "M": []}]}


def _lire():
    # Un fichier abîmé s'arrête sur une erreur, jamais sur une page vide qui effacerait
    # ses conversations au premier message.
    f = DATA / "playground.json"
    if not f.exists():
        return _vide()
    d = safe_json.load(f, None)
    if not isinstance(d, dict):
        raise RuntimeError("data/playground.json illisible")
    if "persos" not in d:          # premier format (25/12, 2 h) : un seul jeu de réglages
        d = {"persos": [_perso(1, **{k: d[k] for k in ("actif", "regles", "retenir", "choix", "photos_off") if k in d})],
             "convs": d.get("convs") or _vide()["convs"]}
    d["persos"] = [{**_perso(p["id"]), **p} for p in d["persos"]]
    for p in d["persos"]:          # un menu ajouté depuis part sur son premier choix
        p["choix"] = {**_perso(0)["choix"], **p["choix"]}
    return d


def _perso_de(d, i):
    return next((p for p in d["persos"] if p["id"] == i), d["persos"][0])


def _coffre(p):
    # Le premier garde les photos du vrai coffre ; un autre personnage n'a que les siennes.
    return "" if p["id"] == 1 else f"playground-{p['id']}"


def _ecrire(d):
    if safe_json.write(DATA / "playground.json", d) is False:
        raise RuntimeError("enregistrement impossible")


def _cle():
    f = DATA / "playground.cle"
    try:
        c = f.read_text().strip()
        if len(c) >= 32:
            return c
    except OSError:
        pass
    c = secrets.token_hex(32)
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as s:
        s.write(c)
    return c


def _lab():
    """Son IA Lab (Qwen sur son PC) : {url, cle, modele}, ou {} tant qu'il ne l'a pas branchée."""
    return safe_json.load(DATA / "playground_lab.json", {}) or {}


def _brancher_lab(url, cle):
    """Garde l'adresse et la clé, sans contacter son IA (« c'est privé ») : une erreur se verra
    au premier message, en clair. La clé ne ressort jamais d'ici."""
    from urllib.parse import urlsplit
    vieux = _lab()
    u = urlsplit(str(url or "").strip() or vieux.get("url") or "")
    if u.scheme != "https" or not u.hostname or "." not in u.hostname or re.fullmatch(r"[\d.]+", u.hostname) or u.port or u.username:
        raise ValueError("colle l'adresse https de ton IA Lab (bouton « Copier l'URL de base »)")
    base = f"https://{u.hostname}"
    # La clé gardée ne part jamais vers une adresse d'un autre site sans qu'il la recolle.
    cle = str(cle or "").strip() or (vieux.get("cle") or "" if vieux.get("url") == base else "")
    if not cle:
        raise ValueError("colle aussi ta clé invité")
    if not re.fullmatch(r"[\w.\-]{8,200}", cle, re.ASCII):
        raise ValueError("cette clé n'a pas la bonne forme")
    f = DATA / "playground_lab.json"
    if safe_json.write(f, {"url": base, "cle": cle, "modele": "qwen-chat"}) is False:
        raise RuntimeError("enregistrement impossible")
    os.chmod(f, 0o600)


def _cerveau(quoi, corps=None, delai=20):
    import requests
    try:
        r = requests.request("POST" if corps is not None else "GET", f"{CERVEAU}/api/playground/{quoi}",
                             json=corps, headers={"X-Playground-Cle": _cle()}, timeout=delai)
        d = r.json()
    except requests.Timeout:
        raise RuntimeError("Bamboula met trop de temps à répondre") from None
    except (requests.RequestException, ValueError):
        raise RuntimeError("Bamboula ne répond pas") from None
    if not r.ok:
        raise RuntimeError("Bamboula : " + str(d.get("error") or r.status_code)[:200])
    return d


def reglages_cerveau(p):
    """Un personnage, dans la forme que lit le cerveau. Désactivé : le vrai Bamboula, tel quel."""
    lab = _lab() if p.get("cerveau") == "lab" else {}
    if not p.get("actif"):
        return {"lab": lab} if lab else {}
    ch = p["choix"]
    consignes = []
    for k, (titre, options) in REGLAGES.items():
        c = ch.get(k)
        if c in (p["ajouts"].get(k) or []):
            consignes.append(f"{titre} : {c}")
        elif dict(options).get(c):
            consignes.append(dict(options)[c])
    # Ses remarques partent à part : collées à la dernière consigne, « dis en mode je suis dans
    # mon lit » était récité à chaque réponse, quoi que dise le fan (25/12).
    r = {"consignes": consignes, "retenir": list(p["retenir"]), "moment": p["moment"], "exemples": p["exemples"], "interdits": p["interdits"], "accroches": p["accroches"],
         "relances": p["relances"],
         "forme": {"emojis": {"Aucun": "aucun", "Peu": "peu"}.get(ch.get("emojis"), ""), "sms": ch.get("ecriture") == "Comme un SMS"},
         "photosOff": p["photos_off"], "regles": p["regles"],
         "perso": {**{k: p[k] for k in ("nom", "age", "ville", "bio")}, "coffre": _coffre(p)}}
    if ch.get("photos") == "Jamais":
        r["photos"] = "jamais"
    chiffres = "".join(c for c in str(ch.get("invite")) if c.isdigit())
    if chiffres:
        r["inviteAt"] = int(chiffres)
    nom = p["plateforme"]
    pseudo = p["pseudos"].get(nom) or ""
    if pseudo:
        r["plateforme"] = {"nom": nom, "pseudo": pseudo}

    def a_lui(cle):
        return [f"/playground/photo/{f}" for f in p["photos"].get(cle) or [] if f not in p["photos_off"]]
    r["photosPlus"] = {t: a_lui(t) for t in TYPES_PHOTOS}
    r["photosInvite"] = a_lui("invite:" + nom)
    r["photosAide"] = a_lui("invite2:" + nom)   # « la deuxième, pour qu'ils comprennent » (25/12)
    if lab:
        r["lab"] = lab
    return r


def _ranger_photo(donnees):
    """Réécrit l'image en JPEG : un fichier déguisé ne passe pas, et la position GPS du téléphone s'en va."""
    from PIL import Image, ImageOps
    try:
        brut = base64.b64decode(str(donnees or "").split(",", 1)[-1], validate=True)
        if len(brut) > 12_000_000:
            raise ValueError("photo trop lourde (12 Mo au maximum)")
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(brut), formats=("JPEG", "PNG", "WEBP")))
        im.thumbnail((1600, 1600))
        im = im.convert("RGB")
    except ValueError as e:
        raise ValueError(str(e) if "lourde" in str(e) else "photo illisible") from None
    except (OSError, Image.DecompressionBombError):
        raise ValueError("photo illisible : envoie un JPEG, un PNG ou un WebP") from None
    (DATA / "playground_photos").mkdir(exist_ok=True)
    nom = secrets.token_hex(16) + ".jpg"
    im.save(DATA / "playground_photos" / nom, "JPEG", quality=88)
    return nom


def _pour_cerveau(M):
    # Une photo n'a pas de texte : comme sur ChatNow, elle n'est pas donnée au cerveau.
    return [{"role": "user" if m["q"] == "moi" else "assistant", "content": m["x"]} for m in M if m["q"] in ("moi", "elle")]


def register(app, h):
    from flask import Response, jsonify, redirect, request

    def _ok():
        return h["is_auth"]() and h["is_proprio"]()

    def _conv(d, n):
        c = next((c for c in d["convs"] if c["n"] == n), None)
        if c is None:
            raise ValueError("conversation introuvable")
        return c

    def _vue(d, **plus):
        lab = _lab()
        return jsonify({"ok": True, "persos": d["persos"], "convs": d["convs"],
                        "lab": {"url": lab.get("url") or "", "modele": lab.get("modele") or ""},
                        "en_cours": sorted(_EN_COURS), **plus})

    def _repondre(n, refus=None, refaite=False, relance=False):
        """Demande la réponse à Bamboula, HORS verrou (une dizaine de secondes), puis la range."""
        with _VERROU:
            if n in _EN_COURS:
                raise ValueError("Bamboula écrit déjà dans cette conversation")
            d = _lire()
            c = _conv(d, n)
            M = copy.deepcopy(c["M"])
            if relance and (not M or M[-1]["q"] == "moi" or M[-1].get("coupe")):
                raise ValueError("rien à relancer : elle doit avoir parlé en dernier")
            if not relance and (not M or M[-1]["q"] != "moi"):
                raise ValueError("rien à répondre")
            _EN_COURS.add(n)
        try:
            debut = time.time()
            # 90 s : au-delà, Cloudflare coupe la page et la réponse serait perdue.
            r = _cerveau("generate", {"messages": _pour_cerveau(M), "reglages": reglages_cerveau(_perso_de(d, c.get("p"))),
                                       "refus": refus, "relance": relance}, 90)
            m = {"q": "photo" if r.get("type") == "image" else "elle", "x": str(r.get("content") or ""), "h": _heure(),
                 "s": round(time.time() - debut), "par": r.get("moteur") or ""}
            if refaite:
                m["r"] = 1
            if r.get("coupe"):
                m["coupe"] = 1
            if relance and not r.get("coupe"):
                m["rel"] = 1
            nouveaux = [m] + ([{"q": "photo", "x": r["photo"], "h": m["h"]}] if r.get("photo") else [])
            with _VERROU:
                d = _lire()
                c = _conv(d, n)
                # Il est revenu en arrière pendant qu'elle écrivait : cette réponse-là n'a plus de place.
                if c["M"] != M:
                    return d
                c["M"].extend(nouveaux)
                _ecrire(d)
                return d
        finally:
            with _VERROU:
                _EN_COURS.discard(n)

    @app.route("/playground")
    def playground_page():
        if not _ok():
            return redirect("/")
        r = Response((Path(__file__).parent / "playground.html").read_text(encoding="utf-8"), mimetype="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "SAMEORIGIN"
        return r

    @app.route("/playground/photo/<nom>")
    def playground_photo(nom):
        if not _ok():
            return "", 403
        f = DATA / "playground_photos" / nom
        if not re.fullmatch(r"[0-9a-f]{32}\.jpg", nom) or not f.is_file():
            return "", 404
        r = Response(f.read_bytes(), mimetype="image/jpeg")
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r

    @app.route("/playground/api/<quoi>", methods=["POST"])
    def playground_api(quoi):
        if not _ok():
            return jsonify({"ok": False, "erreur": "réservé au propriétaire"}), 403
        j = request.get_json(silent=True) or {}
        try:
            if quoi == "lire":
                d = _lire()
                p = _perso_de(d, int(j.get("p") or 0) or d["convs"][0].get("p"))
                try:
                    # Ses réglages partent avec : le modèle lit déjà la bonne consigne avant son message.
                    infos, panne = _cerveau("infos", {"reglages": reglages_cerveau(p), "coffre": _coffre(p)}), ""
                except RuntimeError as e:      # la page s'ouvre quand même, et le dit
                    infos, panne = {}, str(e)
                return _vue(d, infos=infos, panne=panne, plateformes=PLATEFORMES,
                            # Une liste : jsonify trie les clés d'un dict, et les menus sortaient dans le désordre.
                            reglages=[[k, v[0], [c for c, _ in v[1]]] for k, v in REGLAGES.items()])

            n = int(j.get("n") or 0)
            if quoi == "neuf":
                with _VERROU:
                    d = _lire()
                    c = next((c for c in d["convs"] if not c["M"]), None)
                    if c is None:              # une vide existe déjà : on la rouvre au lieu d'en empiler
                        c = {"n": max([c["n"] for c in d["convs"]] or [0]) + 1, "M": []}
                        d["convs"].insert(0, c)
                    c["p"] = _perso_de(d, int(j.get("p") or 0))["id"]
                    _ecrire(d)
                return _vue(d, n=c["n"])

            if quoi == "envoyer":
                x = str(j.get("x") or "").strip()[:2000]
                if not x:
                    raise ValueError("message vide")
                with _VERROU:
                    if n in _EN_COURS:
                        raise ValueError("Bamboula écrit déjà dans cette conversation")
                    d = _lire()
                    _conv(d, n)["M"].append({"q": "moi", "x": x, "h": _heure()})
                    _ecrire(d)                 # avant l'appel : une panne ne perd pas son message
                return _vue(_repondre(n))

            if quoi == "reessayer":
                return _vue(_repondre(n))

            if quoi == "relancer":
                return _vue(_repondre(n, relance=True))

            if quoi in ("rejouer", "revenir"):
                i = int(j.get("i"))
                with _VERROU:
                    if n in _EN_COURS:
                        raise ValueError("Bamboula écrit déjà dans cette conversation")
                    d = _lire()
                    M = _conv(d, n)["M"]
                    if not 0 <= i < len(M):
                        raise ValueError("message introuvable")
                    if quoi == "revenir":
                        while i > 0 and M[i]["q"] != "moi":
                            i -= 1
                        texte = M[i]["x"] if M[i]["q"] == "moi" else ""
                        del M[i:]
                        _ecrire(d)
                        return _vue(d, texte=texte)
                    if M[i]["q"] == "moi":
                        raise ValueError("on rejoue une réponse de Bamboula, pas la tienne")
                    # Une réponse peut être en deux morceaux (texte puis photo) : on refait les deux.
                    while i > 0 and not M[i].get("rel") and M[i - 1]["q"] != "moi":
                        i -= 1
                    vieux, note = M[i], str(j.get("note") or "").strip()[:600]
                    p = _perso_de(d, _conv(d, n).get("p"))
                    if note and note not in p["retenir"]:
                        p["retenir"].append(note)     # ce qu'il corrige sert pour toutes les suivantes
                    del M[i:]
                    _ecrire(d)
                refus = {"reponse": vieux["x"], "note": note} if vieux["q"] == "elle" else None
                return _vue(_repondre(n, refus, True, bool(vieux.get("rel"))))

            if quoi == "lab":                  # il branche son IA Lab, ce personnage s'en sert
                _brancher_lab(j.get("url"), j.get("cle"))
                with _VERROU:
                    d = _lire()
                    _perso_de(d, int(j.get("p") or 0))["cerveau"] = "lab"
                    _ecrire(d)
                return _vue(d)

            if quoi == "corriger":             # il écrit lui-même la bonne réponse : elle devient un exemple
                i, x = int(j.get("i")), str(j.get("x") or "").strip()[:300]
                if not x:
                    raise ValueError("écris ce qu'elle aurait dû dire")
                with _VERROU:
                    if n in _EN_COURS:
                        raise ValueError("Bamboula écrit déjà dans cette conversation")
                    d = _lire()
                    c = _conv(d, n)
                    M = c["M"]
                    if not 0 <= i < len(M) or M[i]["q"] != "elle":
                        raise ValueError("on corrige une réponse de Bamboula")
                    lui = next((m["x"] for m in reversed(M[:i]) if m["q"] == "moi"), "")[:200]
                    M[i].update(x=x, corr=1)
                    if lui and not M[i].get("rel"):
                        e = _perso_de(d, c.get("p"))["exemples"]
                        e[:] = ([k for k in e if k[0] != lui] + [[lui, x]])[-40:]
                    _ecrire(d)
                return _vue(d)

            if quoi == "choisir":              # cette conversation change de personnage
                with _VERROU:
                    d = _lire()
                    _conv(d, n)["p"] = _perso_de(d, int(j.get("p") or 0))["id"]
                    _ecrire(d)
                return _vue(d)

            if quoi == "perso":                # un nouveau, qui part des réglages d'un autre
                nom = str(j.get("nom") or "").strip()[:40]
                if not nom:
                    raise ValueError("donne-lui un prénom")
                with _VERROU:
                    d = _lire()
                    p = copy.deepcopy(_perso_de(d, int(j.get("p") or 0)))
                    p.update(id=max(q["id"] for q in d["persos"]) + 1, nom=nom, bio="", photos={}, photos_off=[])
                    d["persos"].append(p)
                    _conv(d, n)["p"] = p["id"]
                    _ecrire(d)
                return _vue(d, p=p["id"])

            if quoi == "photo":
                t = str(j.get("type") or "")
                if t not in TYPES_PHOTOS and not re.fullmatch(r"invite2?:.{1,40}", t):
                    raise ValueError("type de photo inconnu")
                nom = _ranger_photo(j.get("img"))
                with _VERROU:
                    d = _lire()
                    _perso_de(d, int(j.get("p") or 0))["photos"].setdefault(t, []).append(nom)
                    _ecrire(d)
                return _vue(d)

            if quoi == "regler":
                with _VERROU:
                    d = _lire()
                    p = _perso_de(d, int(j.get("p") or 0))
                    age = str(j.get("age") or "").strip()
                    if age and not (age.isdigit() and 18 <= int(age) <= 99):
                        raise ValueError("l'âge doit être entre 18 et 99 ans")
                    if p["id"] != 1 and not str(j.get("nom") or "").strip():
                        raise ValueError("donne-lui un prénom")
                    # Un onglet resté ouvert sur l'ancienne page n'envoie pas les réglages ajoutés
                    # depuis : ceux-là gardent leur valeur au lieu de repartir à vide.
                    p.update(actif=bool(j.get("actif")), age=age, nom=str(j.get("nom") or "").strip()[:40],
                             ville=str(j.get("ville") or "").strip()[:60], bio=str(j.get("bio") or "").strip()[:3000],
                             regles=str(j.get("regles") or "").strip()[:8000],
                             retenir=[str(x).strip()[:600] for x in j.get("retenir") or [] if str(x).strip()],
                             cerveau="lab" if j.get("cerveau", p["cerveau"]) == "lab" and _lab() else "",
                             interdits=list(dict.fromkeys(str(x).strip()[:60] for x in j.get("interdits", p["interdits"]) or [] if str(x).strip()))[:200],
                             accroches=list(dict.fromkeys(str(x).strip()[:200] for x in j.get("accroches", p["accroches"]) or [] if str(x).strip()))[:30],
                             relances=list(dict.fromkeys(str(x).strip()[:300] for x in j.get("relances", p["relances"]) or [] if str(x).strip()))[:30],
                             moment=str(j.get("moment", p["moment"]) or "").strip()[:300],
                             exemples=[[str(e[0]).strip()[:200], str(e[1]).strip()[:300]] for e in j.get("exemples", p["exemples"]) or []
                                       if isinstance(e, list) and len(e) == 2 and str(e[0]).strip() and str(e[1]).strip()][-40:],
                             photos_off=[str(x)[:200] for x in j.get("photos_off") or []][:500],
                             ajouts={k: list(dict.fromkeys(str(x).strip()[:200] for x in v if str(x).strip()))[:30]
                                     for k, v in (j.get("ajouts") or {}).items() if k in REGLAGES or k == "plateforme"},
                             pseudos={str(k)[:40]: str(v).strip().lstrip("@")[:120] for k, v in (j.get("pseudos") or {}).items() if str(v).strip()})
                    if len(p["retenir"]) > 60:
                        raise ValueError("60 choses à retenir au maximum : retires-en une")
                    for k, (_, options) in REGLAGES.items():
                        v = (j.get("choix") or {}).get(k, p["choix"].get(k))
                        # Un choix qu'il vient de retirer retombe sur le premier.
                        p["choix"][k] = v if v in dict(options) or v in p["ajouts"].get(k, []) else options[0][0]
                    v = str(j.get("plateforme") or "Telegram")[:40]
                    p["plateforme"] = v if v in PLATEFORMES or v in p["ajouts"].get("plateforme", []) else "Telegram"
                    if p["plateforme"] != "Telegram" and not p["pseudos"].get(p["plateforme"]):
                        raise ValueError(f"il manque ton pseudo {p['plateforme']}")
                    _ecrire(d)
                return _vue(d)
        except (ValueError, TypeError) as e:
            return jsonify({"ok": False, "erreur": str(e)}), 400
        except (RuntimeError, OSError) as e:
            print(f"[playground] {quoi} : {e}", flush=True)
            return jsonify({"ok": False, "erreur": str(e)}), 502
        return jsonify({"ok": False, "erreur": "opération inconnue"}), 404
