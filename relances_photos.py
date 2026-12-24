# -*- coding: utf-8 -*-
"""Push Planning : les push photo (MYM). Une photo choisie, puis son texte.

Demande du 24/12/2026 : « select des photos automatiquement », « qu'il y ait
un peu de changement », « aller chercher les meilleures photos », « ça décrit
un peu la tenue », « j'ai juste à valider ». Un push n'est pas un post : c'est
un message prive avec une photo gratuite dedans.

Il part par « Mass DM », pas par « Push (MYM officiel) » : seul Mass DM sait
exclure des listes (« Non mass DM », mineurs). Les anciens push officiels
servent quand meme : MyPuls compte leurs vues, photo par photo.
"""
import base64
import json
import random
import secrets
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import post_planning as pp
import relances_semaine as sem
import relances_site as rs
import safe_json

FICHIER = Path("data") / "push_photos.json"      # numero du media -> ce qu'on y voit
_VERROU = threading.Lock()
# dans l'ordre ou on les ajoute : 4 par jour = 8h, 13h, 20h, 1h
HEURES = [480, 1200, 780, 1500, 1260, 840, 360]
N_MAX, N_DEFAUT = len(HEURES), 4
ECART = 20                      # minutes, avec un autre message prepare
REPOS = 10                      # jours avant de revoir la meme photo
NOTES_S, HISTO = 6 * 3600, 56   # l'historique des vues : 8 semaines
LOT = 49

CONSIGNE = """Tu décris une photo d'une créatrice de contenu adulte et majeure, pour que quelqu'un d'autre écrive le petit message qui l'accompagne. Sois exact : ne dis que ce qui se voit.
- tenue : ce qu'elle porte, en 2 à 6 mots simples, avec la couleur (« nuisette noire en satin », « jogging gris et brassière blanche »). Vide si on ne voit pas sa tenue.
- lieu : où elle est, en 1 à 4 mots (« au lit », « devant le miroir », « en voiture »). Vide si rien ne le dit.
- moments : à quels moments de la journée cette photo est crédible, d'après la tenue, la lumière et le lieu.
- nu : vrai si on voit le sexe, l'anus, les tétons même en partie ou à travers un tissu, les fesses entièrement nues, ou un acte sexuel. Dans le doute, vrai.
- autre : vrai si une autre personne apparaît, même en partie.
- ecrit : vrai si un texte, un pseudo ou un logo est posé sur l'image.
- objet : vrai si on voit un sextoy, des menottes ou des liens, de l'alcool, une cigarette ou de la drogue."""
_MOMENTS = ["matin", "midi", "aprem", "soir", "nuit"]
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["tenue", "lieu", "moments", "nu", "autre", "ecrit", "objet"],
          "properties": {"tenue": {"type": "string"}, "lieu": {"type": "string"},
                         "moments": {"type": "array", "items": {"type": "string", "enum": _MOMENTS}},
                         "nu": {"type": "boolean"}, "autre": {"type": "boolean"}, "ecrit": {"type": "boolean"}, "objet": {"type": "boolean"}}}

ROLE = """Tu écris les push photo d'une créatrice de contenu pour adultes (MYM) : un message privé envoyé en son nom à tous ses abonnés, tous majeurs, avec une photo gratuite d'elle. On te dit ce que la photo montre.
La recette : ce qu'elle porte ou l'endroit où elle est, comme sur la photo ; le moment (ce matin, ce midi, cet aprem, ce soir, ou le jour) ; un seul emoji ; puis une toute petite question, facile à répondre.
Règles : 6 à 14 mots, 90 caractères au plus, tout en minuscules, sans point final, tutoiement ; mignon ou joueur, suggestif au plus, jamais cru. N'invente rien que la photo ne montre pas. Dis les choses simplement, comme une fille qui parle de ses habits, pas comme une fiche de magasin.
La tenue suffit le plus souvent : dis l'endroit une fois sur trois au plus, sinon tous les messages parlent du lit.
Change la question et l'ordre des mots d'un message à l'autre.
La nuit, c'est autre chose : le message se passe là, maintenant, et parle surtout de lui, toujours debout à cette heure-là. Chaque message de nuit dit, à sa façon, qu'il est encore réveillé : toujours debout, encore debout, toujours pas couché, tu dors toujours pas. La tenue de la photo n'est qu'une petite touche de deux ou trois mots, dans un message sur deux, jamais le sujet ; les autres n'en parlent pas. 4 à 12 mots, comme un vrai message envoyé à 1 h.
""" + rs._COMMUN
# Le style de la nuit, dicte par lui le 24/12/2026 apres avoir vu les premiers :
# a 1 h c'est « la, maintenant » : il est toujours debout ; la tenue, un petit peu.
NUIT = ["t'es toujours pas couché ?", "t'es encore debout ? 🙈", "j'arrive pas à dormir, t'es encore debout ?",
        "toujours debout toi ? moi je traîne en nuisette 🙈"]
# Les deux premiers, dictes par lui le 24/12/2026 ; les autres ecrits sur le meme modele.
DEPART = ["j'arrive pas à dormir 🙈 t'es encore debout ?", "mardi soir en bleu 🫣 tu fais quoi ce soir ?",
          "pull blanc et cheveux en bataille ce matin 🙈 ça me va ?", "petite robe noire ce soir 😏 tu la trouves comment ?",
          "chaussettes hautes et gros pull ce midi 🤍 t'as mangé quoi toi ?", "dentelle rouge ce vendredi 🙈 j'ai bien choisi ?",
          "en legging après ma séance cet aprem 😌 tu bouges un peu toi ?"]


# ───────────────────────── regarder les photos ─────────────────────────

def _lues() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    return d if isinstance(d, dict) else {}


def _regarder(image: bytes, cle: str) -> Dict[str, Any]:
    import anthropic
    genre = "image/webp" if image[8:12] == b"WEBP" else "image/png" if image[:4] == b"\x89PNG" else "image/jpeg"
    r = anthropic.Anthropic(api_key=cle, timeout=25, max_retries=2).messages.create(
        model=pp.MODELE_IA, max_tokens=1000, system=CONSIGNE,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [{"type": "image", "source": {
            "type": "base64", "media_type": genre, "data": base64.b64encode(image).decode()}}]}])
    if r.stop_reason == "refusal":          # l'IA refuse de regarder : jamais prise toute seule
        return {"tenue": "", "lieu": "", "moments": [], "nu": True, "autre": False, "ecrit": False, "objet": False}
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def fiches(urls: Dict[str, str], cle: str) -> Dict[str, Any]:
    """Chaque photo n'est regardee qu'une fois, puis retenue."""
    vues = _lues()
    faire = [i for i in urls if i not in vues]
    if faire and not cle:
        raise ValueError("Le site n'a pas de clé Claude.")
    neuves: Dict[str, Any] = {}
    pannes: List[str] = []

    def voir(i: str) -> None:
        try:
            image = pp._vignette(urls[i])
            if image:
                neuves[i] = _regarder(image, cle)
            else:
                pannes.append("vignette absente")
        except Exception as e:                            # noqa: BLE001
            pannes.append(f"{type(e).__name__} {str(e)[:150]}")
    if faire:
        with ThreadPoolExecutor(10) as t:
            list(t.map(voir, faire))
    if pannes:
        print(f"[push-photos] {len(pannes)} photo(s) pas regardee(s) sur {len(faire)}, {pannes[0]}", flush=True)
    if neuves:
        with _VERROU:
            if not safe_json.write(FICHIER, {**_lues(), **neuves}):
                raise OSError("fichier non écrit")
    vues.update(neuves)
    return {i: vues[i] for i in urls if i in vues}


def decrire(f: Dict[str, Any]) -> str:
    return ", ".join(x.strip() for x in (f.get("tenue") or "", f.get("lieu") or "") if x.strip())


def prenable(f: Dict[str, Any]) -> bool:
    """Choisie toute seule : ni nudite offerte, ni quelqu'un d'autre, ni texte
    pose dessus, ni objet qui n'a rien a faire dans un message gratuit. A la main, toutes restent possibles."""
    return bool(decrire(f)) and not (f["nu"] or f["autre"] or f["ecrit"] or f["objet"])


# ───────────────────────── ce qui a marche ─────────────────────────

def _rapports(L: List[Dict[str, Any]]) -> None:
    """Un push compare a ses voisins dans le temps : MyPuls additionne les vues
    pendant 7 jours, un push d'hier en a toujours moins qu'un d'avant-hier."""
    L.sort(key=lambda x: x["le"])
    for i, x in enumerate(L):
        v = [y["taux"] for y in L[max(0, i - 6):i] + L[i + 1:i + 7]]
        m = statistics.median(v) if len(v) >= 5 else 0
        x["r"] = min(3.0, x["taux"] / m) if m else 0


def notes(modele: str, mcp, session, garder) -> Dict[str, Any]:
    """{photo: {n: note (1 = normale), le: derniere fois}}. Sans reponse de
    MyPuls, on choisit quand meme : seulement au hasard des moments."""
    def lire():
        import relances_bilan as rb
        import relances_equipe as eq
        out: Dict[str, Dict[str, Any]] = {}
        R: Dict[str, List[float]] = {}
        try:
            P = eq._Lecture(modele, session, garder)
            u = P.get("media-usage").json()
            P.fin()
            U = u["uses"]
            photo: Dict[str, List[str]] = {}
            for m, L in u["media"].items():
                for x in L:
                    a = U.get(x["use"]) or {}
                    photo.setdefault(x["use"], []).append(str(m))
                    if a.get("at") and a["at"] > out.setdefault(str(m), {"le": ""})["le"]:
                        out[str(m)]["le"] = a["at"]
            auj, V = datetime.now(sem.PARIS).date(), []
            for s in range(0, HISTO, 7):
                d = mcp("list_pushes", {"creator_id": sem.MODELES[modele]["id"], "limit": 50, "from": (auj - timedelta(days=s + 6)).isoformat(),
                                        "to": (auj - timedelta(days=s)).isoformat()})
                if d.get("erreur"):
                    raise ValueError(str(d["erreur"])[:100])
                for x in d.get("pushes") or []:
                    t = max([b.get("view_rate") or 0 for b in x.get("by_target") or [] if b.get("target") == "subscribers"], default=0)
                    if t and not x.get("price") and not sem.est_sfs(str(x.get("description") or "")):
                        V.append({"le": x["sent_at"], "taux": t, "ph": photo.get(f"p{x['push_id']}") or []})
            _rapports(V)
            for x in V:
                for m in x["ph"] if x["r"] else []:
                    R.setdefault(m, []).append(x["r"])
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"[push-photos] {modele} : historique pas lu, {type(e).__name__} {str(e)[:120]}", flush=True)
        # les notres : MyPuls y compte les reponses
        miens = (sem.charger().get("_phs") or {}).get(modele) or {}
        E = [e for (m, _), v in list(sem._cache.items()) if m == modele for e in v["r"]["envois"]]
        for e in rb.compares(E):
            if str(e.get("mid")) in miens:
                R.setdefault(miens[str(e["mid"])], []).append(min(3.0, (e["rep"] + rb.FREIN) / (e["attendu"] + rb.FREIN)))
        for m, L in R.items():
            out.setdefault(m, {"le": ""})["n"] = round((sum(L) + 2) / (len(L) + 2), 2)     # un seul bon jour ne suffit pas
        return out
    vu = pp._cache.get((modele, "notes"))
    if not vu or time.time() - vu[0] > NOTES_S:
        vu = pp._cache[(modele, "notes")] = (time.time(), lire())
    return vu[1]


# ───────────────────────── choisir ─────────────────────────

def _cle(f: Dict[str, Any]) -> str:
    return rs.norme(f.get("tenue") or f.get("lieu") or "")


def choisir(L: List[Dict[str, Any]], F: Dict[str, Any], N: Dict[str, Any], prises: Dict[str, List[str]]) -> List[str]:
    """Une photo par ligne. `prises` : photo -> jours ou elle sert deja. Une
    bonne photo sort plus souvent, une nouvelle a toujours sa chance."""
    # {photo: tous les jours ou elle a servi ou servira}
    jours = {i: [d for d in [(N.get(i) or {}).get("le", "")[:10], *prises.get(i, [])] if d] for i in F}
    suite: List[str] = []
    out = []
    for x in L:
        j = date.fromisoformat(x["jour"])

        def poids(i: str) -> float:
            f = F[i]
            ecart = min((abs((j - date.fromisoformat(d)).days) for d in jours[i]), default=99)
            p = (N.get(i) or {}).get("n", 1.0) ** 2
            p *= 1 if x["k"] in f["moments"] else .08
            p *= .001 if ecart < REPOS else .5 if ecart < 30 else 1
            p *= .05 if _cle(f) in suite[-4:] else .4 if _cle(f) in suite[-12:] else 1
            return p
        ids = list(F)
        i = random.choices(ids, [poids(i) for i in ids])[0]
        jours[i].append(x["jour"])
        suite.append(_cle(F[i]))
        out.append(i)
    return out


# ───────────────────────── ecrire ─────────────────────────

def ecrire(L: List[Dict[str, Any]], evite: List[str], cle: str) -> Dict[str, Any]:
    """Le texte de chaque ligne, d'apres sa photo (`ds`) ; la nuit, surtout d'apres l'heure."""
    ex = [e["texte"] for e in rs.charger()["relances"]["exemples"] if e.get("moment") == "photo"][-40:] + DEPART
    quoi = "\n".join(f"{i}. {sem.jour_lisible(x['jour'])}{' (nuit, après minuit)' if x['h'] >= 1440 else ''}, {sem.hm(x['h'])}, {rs.MOMENTS[x['k']][3]} — " + ("il est toujours debout ; " if x["k"] == "nuit" else "") + f"la photo : {x['ds']}"
                     for i, x in enumerate(L, 1))
    deja = "\nDéjà écrits, à ne pas refaire :\n" + "\n".join("- " + t for t in evite) + "\n" if evite else ""
    rep, err = rs.appel_compte(cle, ROLE, f"""Exemples, pour le style seulement. Imite leur ton et leur longueur sans jamais les recopier :
<exemples>
{chr(10).join("- " + t for t in ex)}
</exemples>
<exemples_de_nuit>
{chr(10).join("- " + t for t in NUIT)}
</exemples_de_nuit>
Emojis : seulement parmi {rs.emojis_connus([{"texte": t} for t in ex] + [{"texte": "🙈🫣😴🤍😏😌"}])}.

Écris {len(L)} push, un par numéro :
{quoi}
{deja}
Réponds seulement avec {len(L)} ligne(s) au format : numéro|message""")
    if err:
        return {"erreur": err}
    T = rs.lire_reponse(rep, len(L))
    if not any(T):
        print(f"[push-photos] réponse illisible ({len(rep)} caractères)", flush=True)
        return {"erreur": "Claude n'a rien écrit d'utilisable. Clique encore."}
    for x, t in zip(L, T):
        x.update(t=t, avis="", vu=False, tp=True)
    return {}


def nombre(modele: str) -> int:
    n = (sem.charger().get("_pushs") or {}).get(modele)
    return n if isinstance(n, int) and 1 <= n <= N_MAX else N_DEFAUT


def regler_nombre(modele: str, n: Any) -> Dict[str, Any]:
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= N_MAX:
        raise ValueError("Nombre illisible.")
    with rs._VERROU:
        d = sem.charger()
        d["_pushs"] = {**(d.get("_pushs") or {}), modele: n}
        if not safe_json.write(sem.FICHIER, d):
            raise OSError("fichier non écrit")
    return {"ok": True}


def _places(modele: str, jours: List[str], autour: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les heures, jamais collees a un autre message deja prepare."""
    pris = [sem.moment(x) for x in autour]
    out = []
    for j in jours:
        for base in sorted(HEURES[:nombre(modele)]):
            x = {"id": secrets.token_hex(5), "jour": j, "h": base + random.randint(0, 6), "t": "", "avis": ""}
            for _ in range(12):
                t = sem.moment(x)
                if all(abs((t - p).total_seconds()) >= ECART * 60 for p in pris):
                    break
                x["h"] += 7
            pris.append(sem.moment(x))
            out.append({**x, "k": sem.moment_de(x["h"])})
    return out


def _stock(modele: str, mcp, cle: str) -> Dict[str, Any]:
    if sem.MODELES[modele]["plateforme"] != "MYM":
        raise ValueError("Les push photo sont pour MYM.")
    F = {i: f for i, f in fiches(dict(sem.photos(modele, mcp)["photos"]), cle).items() if prenable(f)}
    if not F:
        raise ValueError("Aucune photo utilisable dans le dossier PUSH de MyPuls.")
    return F


def _prises(modele: str, sauf: Any = ()) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for x in (sem.semaine(modele) or {}).get("lignes", []):
        if x.get("ph") and x["id"] not in sauf:
            out.setdefault(x["ph"], []).append(x["jour"])
    return out


def generer(modele: str, corps: Dict[str, Any], cle: str, mcp, session, garder) -> Dict[str, Any]:
    """Les push photo de 1 a 14 jours. Les messages ecrits ne bougent pas, ni
    les push deja programmes."""
    demain = datetime.now(sem.PARIS).date() + timedelta(days=1)
    try:
        debut, n = date.fromisoformat(str(corps.get("jour"))), int(corps.get("jours"))
    except (TypeError, ValueError):
        return {"erreur": "Demande illisible."}
    if not 1 <= n <= sem.J_MAX or debut < demain or debut + timedelta(days=n) > demain + timedelta(days=sem.LOIN):
        return {"erreur": "La page date d'hier : recharge-la."}
    jours = [(debut + timedelta(days=i)).isoformat() for i in range(n)]
    tous = (sem.semaine(modele) or {}).get("lignes", [])
    jours = [j for j in jours if not any(x["jour"] == j and x.get("dp") and x.get("mp") for x in tous)]
    if not jours:
        return {"erreur": "Les push photo de ces jours sont déjà programmés dans MyPuls." if n > 1 else "Les push photo de ce jour sont déjà programmés dans MyPuls."}
    partent = {x["id"] for x in tous if x["jour"] in jours and x.get("dp")}
    reste = [x for x in tous if x["id"] not in partent]
    F = _stock(modele, mcp, cle)
    L = _places(modele, jours, reste)
    for x, i in zip(L, choisir(L, F, notes(modele, mcp, session, garder), _prises(modele, partent))):
        x.update(ph=i, dp=1, ds=decrire(F[i]))
    deja = [x["t"] for x in reste if x.get("dp") and x["t"]] + [x["t"] for x in tous if x["id"] in partent and x["t"]]
    for i in range(0, len(L), LOT):
        r = ecrire(L[i:i + LOT], deja[-100:], cle)
        if r.get("erreur"):
            return r
        deja += [x["t"] for x in L[i:i + LOT] if x["t"]]

    def f(s):
        V = [x for x in (s or {}).get("lignes", []) if x["jour"] >= datetime.now(sem.PARIS).date().isoformat() or sem.moment(x).timestamp() > time.time()]
        fixes = {x["jour"] for x in V if x.get("dp") and x.get("mp")}       # programmes pendant l'ecriture
        return {**(s or {}), "genere": int(time.time()), "avant": sem._photo(s),
                "lignes": sem._trier([x for x in V if not (x.get("dp") and x["jour"] in jours and x["jour"] not in fixes)]
                                     + [x for x in L if x["jour"] not in fixes])}
    return {"ok": True, "semaine": sem._modifier(modele, f), "stock": len(F)}


def changer(modele: str, ident: str, ph: Any, cle: str, mcp, session, garder) -> Dict[str, Any]:
    """« Autre photo » (auto) ou une photo choisie. Un texte qui decrivait
    l'ancienne est reecrit ; un message ecrit garde le sien."""
    if sem.MODELES[modele]["plateforme"] != "MYM" or not ph:
        return sem.changer_photo(modele, ident, ph)
    x = next((x for x in (sem.semaine(modele) or {}).get("lignes", []) if x["id"] == ident), None)
    if not x:
        raise ValueError("Ce message n'existe plus : recharge la page.")
    if ph == "auto":
        F = _stock(modele, mcp, cle)
        F = {i: f for i, f in F.items() if i != x.get("ph")} or F
        ph = choisir([x], F, notes(modele, mcp, session, garder), _prises(modele, {ident}))[0]
        f = F[ph]
    else:
        ph = str(ph)
        f = fiches({ph: dict(sem.photos(modele, mcp)["photos"]).get(ph, "")}, cle).get(ph) or {}
    r = sem.changer_photo(modele, ident, ph, decrire(f))
    if x.get("tp") and x.get("ph") and x["ph"] != ph:
        r = sem.refaire(modele, ident, cle)
        if r.get("erreur"):
            r = {"ok": True, "semaine": sem.semaine(modele), "note": "La photo est changée, pas le texte. " + r["erreur"]}
    return r
