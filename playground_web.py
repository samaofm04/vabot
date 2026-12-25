# -*- coding: utf-8 -*-
"""Playground de Bamboula (ChatNow) : youl4b.com/playground, le propriétaire seul.

Demande du 25/12/2026 : il joue lui-même le fan (« c'est moi le personnage »), le
VRAI cerveau lui répond, il commente une réponse qu'il n'aime pas puis la rejoue,
et il revient en arrière (« comme si je changeais de multivers »). Les règles et
ce que Bamboula doit retenir se règlent ici.

Rien ne part chez les fans : le cerveau (/opt/bamboula-v2, hors git) est appelé par
/api/playground/*, sur une copie de sa config, compte « simu ». Régler le
Playground ne change donc PAS le Bamboula qui répond sur ChatNow.

Ce cerveau n'a pas d'accès par mot de passe ici : une clé partagée, créée au premier
appel dans data/playground.cle, qu'il relit à chaque demande.
"""
import copy
import os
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
    "flirt": ("Niveau de flirt", [
        ("Comme d'habitude", ""), ("Léger", "Le flirt reste très léger, tu fais surtout connaissance."),
        ("Chaud", "Tu flirtes franchement, avec des sous-entendus, sans rien décrire d'explicite.")]),
    "invite": ("Invitation Telegram", [("Comme d'habitude", "")] + [(f"Au {n}e message", "") for n in (3, 4, 5, 6, 8, 10)]),
    "photos": ("Photos", [
        ("Quand il demande", ""), ("Elle en propose aussi", "Tu peux lui proposer de toi-même de lui envoyer une photo."),
        ("Jamais", "Tu n'envoies pas de photo : s'il en demande une, tu esquives avec humour.")]),
}


def _heure():
    return datetime.now(ZoneInfo("Europe/Paris")).strftime("%H:%M")


def _vide():
    return {"actif": True, "regles": "", "retenir": [], "choix": {k: v[1][0][0] for k, v in REGLAGES.items()},
            "photos_off": [], "convs": [{"n": 1, "M": []}]}


def _lire():
    # Un fichier abîmé s'arrête sur une erreur, jamais sur une page vide qui effacerait
    # ses conversations au premier message.
    f = DATA / "playground.json"
    if not f.exists():
        return _vide()
    d = safe_json.load(f, None)
    if not isinstance(d, dict):
        raise RuntimeError("data/playground.json illisible")
    return {**_vide(), **d}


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


def reglages_cerveau(d):
    """Ses réglages, dans la forme que lit le cerveau. Désactivés : le vrai Bamboula, tel quel."""
    if not d.get("actif"):
        return {}
    ch = d["choix"]
    consignes = [dict(v[1]).get(ch.get(k), "") for k, v in REGLAGES.items()]
    r = {"consignes": [c for c in consignes if c] + list(d["retenir"]), "photosOff": d["photos_off"], "regles": d["regles"]}
    if ch.get("photos") == "Jamais":
        r["photos"] = "jamais"
    chiffres = "".join(c for c in str(ch.get("invite")) if c.isdigit())
    if chiffres:
        r["inviteAt"] = int(chiffres)
    return r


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
        return jsonify({"ok": True, **{k: d[k] for k in ("actif", "regles", "retenir", "choix", "photos_off", "convs")},
                        "en_cours": sorted(_EN_COURS), **plus})

    def _repondre(n, refus=None, refaite=False):
        """Demande la réponse à Bamboula, HORS verrou (une dizaine de secondes), puis la range."""
        with _VERROU:
            if n in _EN_COURS:
                raise ValueError("Bamboula écrit déjà dans cette conversation")
            d = _lire()
            M = copy.deepcopy(_conv(d, n)["M"])
            if not M or M[-1]["q"] != "moi":
                raise ValueError("rien à répondre")
            _EN_COURS.add(n)
        try:
            debut = time.time()
            # 90 s : au-delà, Cloudflare coupe la page et la réponse serait perdue.
            r = _cerveau("generate", {"messages": _pour_cerveau(M), "reglages": reglages_cerveau(d), "refus": refus}, 90)
            m = {"q": "photo" if r.get("type") == "image" else "elle", "x": str(r.get("content") or ""), "h": _heure(),
                 "s": round(time.time() - debut), "par": r.get("moteur") or ""}
            if refaite:
                m["r"] = 1
            if r.get("coupe"):
                m["coupe"] = 1
            with _VERROU:
                d = _lire()
                c = _conv(d, n)
                # Il est revenu en arrière pendant qu'elle écrivait : cette réponse-là n'a plus de place.
                if c["M"] != M:
                    return d
                c["M"].append(m)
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

    @app.route("/playground/api/<quoi>", methods=["POST"])
    def playground_api(quoi):
        if not _ok():
            return jsonify({"ok": False, "erreur": "réservé au propriétaire"}), 403
        j = request.get_json(silent=True) or {}
        try:
            if quoi == "lire":
                d = _lire()
                try:
                    # Ses réglages partent avec : le modèle lit déjà la bonne consigne avant son message.
                    infos, panne = _cerveau("infos", {"reglages": reglages_cerveau(d)}), ""
                except RuntimeError as e:      # la page s'ouvre quand même, et le dit
                    infos, panne = {}, str(e)
                return _vue(d, infos=infos, panne=panne, reglages={k: [v[0], [c for c, _ in v[1]]] for k, v in REGLAGES.items()})

            n = int(j.get("n") or 0)
            if quoi == "neuf":
                with _VERROU:
                    d = _lire()
                    c = next((c for c in d["convs"] if not c["M"]), None)
                    if c is None:              # une vide existe déjà : on la rouvre au lieu d'en empiler
                        c = {"n": max([c["n"] for c in d["convs"]] or [0]) + 1, "M": []}
                        d["convs"].insert(0, c)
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
                    vieux, note = M[i], str(j.get("note") or "").strip()[:600]
                    if note and note not in d["retenir"]:
                        d["retenir"].append(note)     # ce qu'il corrige sert pour toutes les suivantes
                    del M[i:]
                    _ecrire(d)
                refus = {"reponse": vieux["x"], "note": note} if vieux["q"] == "elle" else None
                return _vue(_repondre(n, refus, True))

            if quoi == "regler":
                with _VERROU:
                    d = _lire()
                    d["actif"] = bool(j.get("actif"))
                    d["regles"] = str(j.get("regles") or "").strip()[:8000]
                    d["retenir"] = [str(x).strip()[:600] for x in j.get("retenir") or [] if str(x).strip()]
                    if len(d["retenir"]) > 60:
                        raise ValueError("60 choses à retenir au maximum : retires-en une")
                    for k, v in (j.get("choix") or {}).items():
                        if k in REGLAGES and v in dict(REGLAGES[k][1]):
                            d["choix"][k] = v
                    d["photos_off"] = [str(x)[:200] for x in j.get("photos_off") or []][:500]
                    _ecrire(d)
                return _vue(d)
        except (ValueError, TypeError) as e:
            return jsonify({"ok": False, "erreur": str(e)}), 400
        except (RuntimeError, OSError) as e:
            print(f"[playground] {quoi} : {e}", flush=True)
            return jsonify({"ok": False, "erreur": str(e)}), 502
        return jsonify({"ok": False, "erreur": "opération inconnue"}), 404
