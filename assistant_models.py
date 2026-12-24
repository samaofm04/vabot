# -*- coding: utf-8 -*-
"""Assistant models : les messages de suivi des models, prepares par le site.

Demande du 24/12/2026 : « prendre de ses nouvelles, répondre à ses questions,
et surtout faire les relances » (« ça avance pas trop, c'est quoi la raison ? »,
le maquillage, le format vertical, le script une fois par semaine, les reels
« qui ramènent du trafic »). « Il parle pas vraiment à ma place, c'est juste
mon assistant » : il se présente toujours comme l'assistant.

ESSAI. Rien n'est envoyé : ce module ne sait pas écrire sur Telegram, il ne
fait que lire ce que le suivi Telegram a déjà compté (data/telegram_*.json).
Ces modules-là vivent sur le VPS, hors git : sans eux, les chiffres manquent
et la page le dit.

Les messages sont en espagnol, la langue des groupes ; la traduction est pour
le propriétaire. Fichier : data/assistant_models.json.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import safe_json

DATA = Path("data")
FICHIER = DATA / "assistant_models.json"
VUES = DATA / "tenues_vues"
PARIS = ZoneInfo("Europe/Paris")
_VERROU = threading.RLock()

MODELE = "claude-sonnet-5-6"
MODELE_PHOTOS = "claude-haiku-5-5"
PHOTOS_MAX = 8
PHOTOS_JOURS = 30

CATEGORIES = {"feed": "Feed", "push": "Push", "historias": "Stories", "lifestyle": "Día a día"}
_ES = {"feed": "Feed", "push": "Push", "historias": "Historias", "lifestyle": "Día a día"}

# cle -> (jour, titre, consigne). Un message par jour au plus : une model
# relancee trois fois le meme jour ne lit plus rien.
TYPES: Dict[str, Any] = {
    "nouvelles": ("Lundi", "Prendre de ses nouvelles",
                  "Demande-lui comment elle va, simplement, avec une vraie question. Ne parle PAS du travail."),
    "contenu": ("Mardi", "Le contenu de la semaine",
                "Fais le point sur le contenu de la semaine avec les chiffres. S'il manque beaucoup : dis que tu as vu que ça "
                "n'avance pas trop, demande la raison, et propose d'en parler toi-même au patron s'il y a un souci. "
                "Si l'objectif est atteint : remercie-la et félicite-la, ne demande rien de plus."),
    "reels": ("Mercredi", "Les reels",
              "Rappelle-lui de faire les reels quand elle peut, et pourquoi ils comptent : c'est ce qui ramène du trafic, donc "
              "des abonnés sur son compte. Aucun chiffre, sauf si un nombre de reels demandés est donné."),
    "contenu2": ("Jeudi", "Deuxième rappel",
                 "Deuxième rappel de la semaine, encore plus court et léger que le premier. Cite seulement la catégorie la plus "
                 "en retard et dis à quoi elle sert (Push : les messages aux abonnés ; Feed : la vitrine du compte ; "
                 "Historias : garder le contact tous les jours ; Día a día : rester naturelle et proche)."),
    "photos": ("Vendredi", "Ses photos",
               "Parle de ses photos. Commence par un vrai point positif. Puis ce qu'il faut ajuster, d'après les remarques "
               "données : pas trop de maquillage, photos à la verticale en 1080 x 1920 (téléphone droit, format 9:16). "
               "Si aucune remarque ni analyse n'est donnée, ne prétends PAS avoir regardé ses photos : rappelle seulement le format."),
    "script": ("Samedi", "Le script",
               "Rappelle-lui, sans presser, de faire un script cette semaine quand elle a le temps. S'il y a un script en "
               "cours, cite son nom. Dis pourquoi il compte : c'est ce qui rapporte le plus dans les conversations privées."),
}

REGLES = """Tu es l'assistant du patron d'une agence de créatrices de contenu adultes. Tu écris aux créatrices, dans leur groupe Telegram, pour le suivi du travail.

QUI TU ES
- Tu es l'assistant, jamais le patron. Tu parles de lui à la troisième personne (« el jefe »). Si on te demande si tu es un robot ou une IA, tu dis oui, simplement.

LE TON
- Espagnol neutre, tutoiement, comme un collègue gentil sur Telegram. Une à trois phrases courtes. Un ou deux emojis au plus.
- Jamais sec, jamais de reproche, de menace, de chantage ni de culpabilité. Tu cherches à comprendre, puis à aider.
- Pas de « querida », « mi amor », « reina ». Pas de liste, pas de titre, pas de tiret long.
- Utilise seulement les chiffres donnés. N'invente ni date, ni somme, ni promesse, ni fait.

LES LIMITES
- Ne fais jamais pression sur une limite personnelle : si elle ne veut pas faire un contenu, c'est non, tu la remercies de l'avoir dit et tu préviens le patron.
- Aucun commentaire sur son corps, son poids ou son physique. Le maquillage et le format, oui.
- Rien de sexuel dans tes messages.
- Argent, contrat, planning des autres, problème personnel, santé, envie d'arrêter : tu ne tranches pas, tu dis que tu en parles au patron.

« fr » est la traduction française fidèle de « es », pour le patron."""

_S = {"type": "string"}
SCHEMA_MESSAGES = {"type": "object", "additionalProperties": False, "required": ["messages"], "properties": {"messages": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["cle", "es", "fr"],
                               "properties": {"cle": {"type": "string", "enum": list(TYPES)}, "es": _S, "fr": _S}}}}}
SCHEMA_REPONSE = {"type": "object", "additionalProperties": False, "required": ["es", "fr", "prevenir", "raison"],
                  "properties": {"es": _S, "fr": _S, "prevenir": {"type": "boolean"}, "raison": _S}}
SCHEMA_PHOTO = {"type": "object", "additionalProperties": False, "required": ["maquillage"],
                "properties": {"maquillage": {"type": "string", "enum": ["aucun ou léger", "marqué", "visage pas visible"]}}}


# ───────────────────────── ce que le site sait deja ─────────────────────────

def _json(nom: str) -> Dict[str, Any]:
    d = safe_json.load(DATA / nom, None)
    return d if isinstance(d, dict) else {}


def semaine(jour: Optional[dt.date] = None) -> str:
    j = jour or dt.datetime.now(PARIS).date()
    lundi = j - dt.timedelta(days=j.weekday())
    return f"{lundi} au {lundi + dt.timedelta(days=6)}"


def _prenoms(suivi: Dict[str, Any]) -> Dict[str, str]:
    """Le prenom qu'elles lisent deja dans leur recap du lundi ; aucun n'est
    ecrit ici, le depot n'a pas a les connaitre."""
    recaps, r = _json("telegram_general_recaps.json"), {}
    for m, x in suivi.items():
        noms = [re.search(r"<b>\W*([^·<]+?)\s*·", str(v.get("text") or "")) for k, v in sorted(recaps.items())
                if k.startswith(m + ":") and isinstance(v, dict)]
        noms = [n.group(1).strip() for n in noms if n]
        r[m] = (noms[-1] if noms else x.get("display_name") or m).split()[0].title()
    return r


def _compte(m: str, sem: str) -> Dict[str, Any]:
    """{categorie: [recu, objectif]} ; recu = None quand le compte est illisible."""
    import telegram_content_goals as goals
    import telegram_drive_counts as tdc
    but, photo = goals.targets(DATA, m, sem), _json("telegram_weekly_drive_counts.json")
    if photo.get("week") != sem:
        photo = {}
    r = {c: [tdc.combined(DATA, m, c, sem, photo, telegram_active=True).get("total"), int(but.get(c) or 0)] for c in CATEGORIES}
    return {"cat": r, "reels": int(but.get("reels") or 0)}


def _script(m: str) -> Dict[str, Any]:
    suivi = (_json("telegram_script_progress.json").get("models") or {}).get(m) or {}
    d = _json("telegram_platform_drive.json")
    files = ((d.get(m) or (d.get("models") or {}).get(m) or {}).get("queues")) or {}
    now = next((x for L in files.values() for x in L if isinstance(x, dict) and x.get("status") == "now"), {})
    ident = re.search(r"folders/([\w-]+)", str(now.get("url") or ""))
    etapes = suivi.get(ident.group(1), {}) if ident else {}
    return {"nom": str(now.get("name") or ""), "faites": etapes.get("filled"), "total": etapes.get("total"),
            "finis": sum(bool(x.get("complete")) for x in suivi.values() if isinstance(x, dict))}


def etats() -> Dict[str, Any]:
    suivi = {m: x for m, x in _json("telegram_content_tracking.json").items() if m != "test" and isinstance(x, dict)}
    noms, sem, d, r = _prenoms(suivi), semaine(), charger(), {}
    for m in suivi:
        try:
            c, panne = _compte(m, sem), ""
        except Exception as e:                                        # noqa: BLE001
            c, panne = {"cat": {k: [None, 0] for k in CATEGORIES}, "reels": 0}, f"{type(e).__name__}: {e}"
            print(f"[assistant-models] {m} illisible : {panne[:200]}", flush=True)
        g = d["models"].get(m) or {}
        r[m] = {"prenom": noms[m], **c, "illisible": bool(panne), "script": _script(m), "photos": len(_recentes(m)),
                "remarque": g.get("remarque") or "", "analyse": _bilan(m, g),
                "messages": g.get("messages") or {} if g.get("semaine") == sem else {}}
    return r


# ───────────────────────── ses photos : maquillage et format ─────────────────────────

def _recentes(m: str) -> List[str]:
    limite = dt.datetime.now().timestamp() - PHOTOS_JOURS * 86400
    L = [((x.get("quand") or [0])[0], i) for i, x in ((_json("tenues_registre.json").get(m) or {}).get("sources") or {}).items()
         if not re.search(r"\.(mp4|mov|m4v)$", str(x.get("nom") or ""), re.I)]
    return [i for q, i in sorted(L, reverse=True) if q > limite and (VUES / f"{i}-v.jpg").is_file()][:PHOTOS_MAX]


def _bilan(m: str, g: Dict[str, Any]) -> Optional[Dict[str, int]]:
    v = [x for i, x in (g.get("vues") or {}).items() if i in _recentes(m)]
    return {"vues": len(v), "maquillage": sum(x["m"] for x in v), "couchees": sum(x["h"] for x in v),
            "courtes": sum(x["c"] for x in v)} if v else None


def _regarder(ident: str, cle: str) -> Dict[str, bool]:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(VUES / f"{ident}-v.jpg")).convert("RGB")
    l, h = im.size
    im.thumbnail((900, 900))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    r = _claude(cle, "Tu dis seulement si la personne adulte de cette photo porte un maquillage marqué (fond de teint épais, "
                "gros smoky, rouge à lèvres vif, faux cils évidents). Un maquillage discret compte comme « aucun ou léger ».",
                [{"role": "user", "content": [{"type": "image", "source": {
                    "type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}}]}],
                SCHEMA_PHOTO, MODELE_PHOTOS, 20)
    return {"m": r["maquillage"] == "marqué", "h": l > h, "c": l <= h and h / l < 1.6}


def photos(m: str, cle: str) -> Dict[str, Any]:
    ids = _recentes(m)
    if not ids:
        raise ValueError(f"Aucune photo reçue depuis {PHOTOS_JOURS} jours pour elle.")
    deja = (charger()["models"].get(m) or {}).get("vues") or {}
    neuves, pannes = {}, []

    def voir(i: str) -> None:
        try:
            neuves[i] = _regarder(i, cle)
        except Exception as e:                                        # noqa: BLE001
            pannes.append(f"{type(e).__name__} {str(e)[:200]}")
    with ThreadPoolExecutor(PHOTOS_MAX) as t:
        list(t.map(voir, [i for i in ids if i not in deja]))
    if pannes:
        print(f"[assistant-models] photos {m} : {len(pannes)} panne(s), {pannes[0]}", flush=True)
        if not neuves and not deja:
            raise ValueError("L'analyse n'a pas répondu. Réessaie dans une minute.")
    g = _modifier(m, lambda g: g.update(vues={i: v for i, v in {**deja, **neuves}.items() if i in ids}))
    return {"analyse": _bilan(m, g), "ratees": len(pannes)}


# ───────────────────────── ce que la page garde ─────────────────────────

def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    d = d if isinstance(d, dict) else {}
    for k, v in (("models", {}), ("eteints", []), ("bons", [])):
        if not isinstance(d.get(k), type(v)):
            d[k] = v
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    if not safe_json.write(FICHIER, d):
        raise OSError("fichier non écrit")


def _modifier(m: str, f) -> Dict[str, Any]:
    with _VERROU:
        d = charger()
        g = d["models"].setdefault(m, {})
        if g.get("semaine") != semaine():
            g.update(semaine=semaine(), messages={})
        f(g)
        _ecrire(d)
        return g


def regler(cle: Any, allume: Any) -> Dict[str, Any]:
    if cle not in TYPES:
        raise ValueError("Demande illisible : recharge la page.")
    with _VERROU:
        d = charger()
        d["eteints"] = [k for k in TYPES if (not allume if k == cle else k in d["eteints"])]
        _ecrire(d)
        return {"eteints": d["eteints"]}


def remarquer(m: str, texte: Any) -> Dict[str, Any]:
    t = re.sub(r"\s+", " ", str(texte or "")).strip()[:500]
    _modifier(m, lambda g: g.update(remarque=t))
    return {"remarque": t}


def valider(m: str, cle: Any) -> Dict[str, Any]:
    """« C'est bon » : le message devient aussi un exemple du ton a garder."""
    with _VERROU:
        d = charger()
        x = ((d["models"].get(m) or {}).get("messages") or {}).get(str(cle))
        if not x:
            raise ValueError("Ce message n'existe plus : recharge la page.")
        x["bon"] = not x.get("bon")
        d["bons"] = [b for b in d["bons"] if b["es"] != x["es"]]
        if x["bon"]:
            d["bons"] = (d["bons"] + [{"cle": cle, "es": x["es"], "fr": x["fr"]}])[-30:]
        _ecrire(d)
        return {"bon": x["bon"]}


# ───────────────────────── Claude ─────────────────────────

def _claude(cle: str, systeme: str, messages: List[Dict[str, Any]], schema: Dict[str, Any], modele: str = MODELE,
            attente: float = 50) -> Dict[str, Any]:
    if not cle:
        raise ValueError("Le site n'a pas de clé Claude.")
    import anthropic
    try:
        r = anthropic.Anthropic(api_key=cle, timeout=attente, max_retries=0).messages.create(
            model=modele, max_tokens=5000, system=systeme, messages=messages,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
    except anthropic.RateLimitError as e:
        raise ValueError("Claude est saturé, réessaie dans une minute.") from e
    except anthropic.APIError as e:
        print(f"[assistant-models] Claude : {type(e).__name__} {str(e)[:200]}", flush=True)
        raise ValueError("Claude n'a pas répondu. Réessaie.") from e
    if r.stop_reason != "end_turn":
        raise ValueError("Claude n'a pas fini sa réponse. Réessaie.")
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def faits(e: Dict[str, Any], auj: Optional[dt.date] = None) -> str:
    """Ce que l'assistant a le droit d'affirmer, et rien d'autre."""
    j = auj or dt.datetime.now(PARIS).date()
    L = [f"Prénom : {e['prenom']}", "Aujourd'hui : " + ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"][j.weekday()]
         + ", la semaine va du lundi au dimanche"]
    if e["illisible"]:
        L.append("Contenu de la semaine : chiffres inconnus, n'en cite aucun")
    else:
        L.append("Contenu reçu cette semaine / objectif : " + ", ".join(
            f"{_ES[c]} {'inconnu' if r is None else r}/{o}" for c, (r, o) in e["cat"].items() if o))
        reste = [_ES[c] for c, (r, o) in e["cat"].items() if o and r is not None and r < o]
        L.append("Il manque encore : " + ", ".join(reste) if reste else "L'objectif de la semaine est atteint")
    L.append(f"Reels demandés cette semaine : {e['reels']}" if e["reels"] else "Aucun nombre de reels n'est fixé cette semaine")
    s = e["script"]
    if s["nom"]:
        L.append(f"Script en cours : « {s['nom']} »" + (f", {s['faites']} étapes déposées sur {s['total']}" if s["total"] else ""))
    a = e["analyse"]
    if a:
        L.append(f"Ses {a['vues']} dernières photos : {a['maquillage']} avec un maquillage marqué, {a['couchees']} à l'horizontale, "
                 f"{a['courtes']} à la verticale mais pas en 9:16")
    else:
        L.append("Photos : pas analysées")
    if e["remarque"]:
        L.append(f"Remarque du patron, à faire passer gentiment : {e['remarque']}")
    return "\n".join("- " + x for x in L)


def generer(m: str, j: Dict[str, Any], cle: str) -> Dict[str, Any]:
    e, d = etats()[m], charger()
    veut = [k for k in TYPES if k in (j.get("cles") or []) or (not j.get("cles") and k not in d["eteints"])]
    if not veut:
        raise ValueError("Tous les messages sont éteints dans les réglages.")
    fini = not e["illisible"] and all(r is not None and r >= o for r, o in e["cat"].values())
    if fini and not j.get("cles"):
        veut = [k for k in veut if k != "contenu2"]       # objectif atteint : pas de deuxieme rappel
    P = ["CE QUE TU SAIS D'ELLE", faits(e), "", "ÉCRIS CES MESSAGES, un par clé, chacun envoyé un jour différent :"]
    P += [f"- {k} ({TYPES[k][0]}) : {TYPES[k][2]}" for k in veut]
    if d["bons"]:
        P += ["", "MESSAGES DÉJÀ APPROUVÉS PAR LE PATRON, pour le ton seulement (ne les recopie pas) :"]
        P += ["- " + b["es"] for b in d["bons"][-12:]]
    avant = [e["messages"][k]["es"] for k in veut if k in e["messages"]]
    if avant:
        P += ["", "DÉJÀ PROPOSÉS, écris autre chose :"] + ["- " + t for t in avant]
    consigne = str(j.get("consigne") or "").strip()[:400]
    if consigne:
        P += ["", "CE QUE LE PATRON VEUT CHANGER : " + consigne]
    L = _claude(cle, REGLES, [{"role": "user", "content": "\n".join(P)}], SCHEMA_MESSAGES)["messages"]
    neufs = {x["cle"]: {"es": x["es"].strip(), "fr": x["fr"].strip()} for x in L if x["cle"] in veut and x["es"].strip()}
    if set(neufs) != set(veut):
        raise ValueError("Il manque des messages dans la réponse. Réessaie.")
    g = _modifier(m, lambda g: g.update(messages={**(g.get("messages") or {} if j.get("cles") else {}), **neufs}))
    return {"messages": g["messages"]}


def parler(m: str, fil: Any, cle: str) -> Dict[str, Any]:
    """L'essai : le proprietaire joue la model, l'assistant repond."""
    F = [{"role": "assistant" if x.get("moi") else "user", "content": str(x.get("t") or "").strip()[:1000]}
         for x in (fil if isinstance(fil, list) else [])[-20:] if isinstance(x, dict) and str(x.get("t") or "").strip()]
    while F and F[0]["role"] == "assistant":
        F.pop(0)
    if not F or F[-1]["role"] != "user":
        raise ValueError("Écris d'abord un message.")
    return _claude(cle, REGLES + "\n\nELLE T'ÉCRIT, TU LUI RÉPONDS\n- Réponds à ce qu'elle dit avant de parler du travail. Si elle va "
                   "mal, ne parle pas du travail du tout.\n- Si tu ne sais pas, dis que tu demandes au patron, n'invente pas.\n"
                   "- « prevenir » = true si le patron doit savoir : retard qu'elle explique, refus, argent, problème, santé, "
                   "envie d'arrêter, question sans réponse. « raison » = une phrase courte en français pour lui, vide sinon.\n\n"
                   "CE QUE TU SAIS D'ELLE\n" + faits(etats()[m]), F, SCHEMA_REPONSE)


# ───────────────────────── les routes ─────────────────────────

def register(app, deps: Dict[str, Any]) -> None:
    from flask import Response, redirect, request

    def rendre(corps, code=200, mime="application/json"):
        r = Response(json.dumps(corps, ensure_ascii=False) if mime == "application/json" else corps, status=code, mimetype=mime)
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "SAMEORIGIN"                   # ouvert DANS le site
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    @app.route("/assistant-models")
    def assistant_models_page():
        if not deps["is_auth"]() or not deps["is_proprio"]():
            return redirect("/")
        # ses comptes, pour montrer sa vraie photo : MYM et OnlyFans n'ont pas la meme
        import relances_semaine as sem
        comptes: Dict[str, List[Any]] = {}
        for x in sorted(sem.MODELES.values(), key=lambda x: x["plateforme"]):
            comptes.setdefault(x["nom"].lower(), []).append([x["plateforme"], x["id"]])
        cfg = {"types": [[k, v[0], v[1]] for k, v in TYPES.items()], "cat": CATEGORIES, "comptes": comptes}
        t = (Path(__file__).parent / "assistant_models.html").read_text(encoding="utf-8")
        return rendre(t.replace("/*CFG*/null", json.dumps(cfg, ensure_ascii=False).replace("<", "\\u003c")), mime="text/html")

    @app.route("/assistant-models/api/<quoi>", methods=["POST"])
    def assistant_models_api(quoi):
        if not deps["is_auth"]():
            return rendre({"erreur": "Connecte-toi à youl4b.com, puis réessaie."}, 401)
        if not deps["is_proprio"]() or (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return rendre({"erreur": "Cette page est réservée au propriétaire."}, 403)
        j = request.get_json(silent=True)
        if not isinstance(j, dict):
            return rendre({"erreur": "Demande illisible."}, 400)
        m = str(j.get("m") or "")
        faire = {"lire": lambda: {"models": etats(), "eteints": charger()["eteints"]},
                 "regler": lambda: regler(j.get("cle"), bool(j.get("on")))}.get(quoi)
        if faire is None and m in _json("telegram_content_tracking.json"):
            faire = {"generer": lambda: generer(m, j, deps["cle"]()), "photos": lambda: photos(m, deps["cle"]()),
                     "bon": lambda: valider(m, j.get("cle")), "remarque": lambda: remarquer(m, j.get("texte")),
                     "parler": lambda: parler(m, j.get("fil"), deps["cle"]())}.get(quoi)
        if faire is None:
            return rendre({"erreur": "Action inconnue."}, 404)
        try:
            return rendre(faire())
        except ValueError as e:
            return rendre({"erreur": str(e)}, 400)
        except OSError:
            return rendre({"erreur": "Pas enregistré : réessaie."}, 500)
