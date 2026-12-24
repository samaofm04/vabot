# -*- coding: utf-8 -*-
"""Relances et posts du feed : deux pages du site, un meme moteur.

  /relances     les messages de relance de la journee (messages prives)
  /posts-feed   les textes des posts du feed (autopost ou relance)

Demande du 23/12/2026. La premiere version etait un artefact claude.ai :
« Générer » y plantait dans le panneau de l'appli Claude, et le proprietaire
a demande « fais-moi un truc sur YouLab, avec le domaine ». Ici Claude est
appele par le serveur, avec la cle du site : ca marche dans tout navigateur.

CE QUI EST IMITE. Seulement SES exemples (colles, ou trouves sur MYM puis
gardes par lui). Rien de ce que Claude a ecrit n'y entre : « ça fausse un peu
tout ce que j'avais préparé ».

MYM. L'extension (extension_mym_posts/) lit le fil MYM dans SON Chrome et
envoie les posts a plus de 30 likes. Ils arrivent « à valider » ; les
accroches qui sortent du lot (abo a 0 €, cadeau, ce soir seulement) sont en
rouge et en haut. Aucun n'est imite avant qu'il ait clique « Garder ».

Fichier : data/relances_site.json. Rien n'est envoye a MyPuls ni a MYM.
"""
from __future__ import annotations

import html
import json
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

FICHIER = Path("data") / "relances_site.json"
_VERROU = threading.RLock()

# Compare le 23/12/2026 sur ses exemples : Haiku ecrit trop long et reflechit
# 5 a 10 s ; Sonnet tient son ton en 2 a 3 s, pour moins d'un centime.
MODELE = "claude-sonnet-5-6"
LIKES_MIN = 30
MAX_LIGNES = 12
MAX_EXEMPLES = 3000
MAX_ATTENTE = 1000
MAX_PAR_JOUR = 400              # generations, toutes personnes confondues

# cle -> (titre, debut, fin en minutes, « le matin », consigne relances, consigne feed)
MOMENTS: Dict[str, Tuple[str, int, int, str, str, str]] = {
    "matin": ("Matin", 430, 650, "le matin", "au réveil, doux, elle prend de ses nouvelles", "réveil, léger et doux"),
    "midi": ("Midi", 690, 825, "à midi", "petite pause, elle pense à lui", "pause, joueur, vite lu"),
    "aprem": ("Après-midi", 870, 1065, "l’après-midi", "taquin, l’envie monte doucement", "taquin, une question ou un petit défi"),
    "soir": ("Soir", 1110, 1305, "le soir", "la soirée commence, elle promet quelque chose", "le moment fort : l’accroche la plus directe"),
    "nuit": ("Nuit", 1350, 1530, "la nuit", "plus intime et plus chaud, il est peut-être seul au lit", "plus intime, pour ceux qui ne dorment pas"),
}

# Ses 14 messages de l'Atelier Relances (03/11/2026).
_DEPART_RELANCES = [
    ("nuit", "J'ai besoin de sensations fortes cette nuit . Dis moi jusqu'où tu peux aller pour que je te dévoile totalement à toi ..."),
    ("nuit", "Tu fais quoi ?"),
    ("nuit", "T'as passé une belle nuit?"),
    ("matin", "Je pourrais bien te réserver un petit moment sympa aujourd'hui, tu en as envie ?"),
    ("midi", "Tu aimerais avoir accès à quelque chose de plus exclusif avec moi ?"),
    ("aprem", "Ça te tente de découvrir ce que je peux te réserver en privé ?"),
    ("soir", "J'ai envie de te faire découvrir mon côté le plus tentant ce soir... tu es prêt ?"),
    ("nuit", "j'ai tellement envie de m'amuser hihi 🥵😈🥵😈"),
    ("matin", "tu fais quoi ce matin ? 😘"),
    ("midi", "Si t’étais là, tu saurais exactement quoi faire avec moi ? 😍"),
    ("aprem", "T’oserais me dire exactement ce que tu imagines là ? 😳"),
    ("aprem", "Je suis dans un mood vraiment hot là pas toi ? 🥵"),
    ("nuit", "je suis tellement d'humeur coquine ce soir 🥵😈😏💦"),
    ("nuit", "tu me préfères en baskets ou en talons ? 🥰"),
]
# Les deux accroches qu'il a dictees pour le feed.
_DEPART_FEED = [("soir", "abo à 0 € gratuit ce soir"), ("", "viens récupérer ton cadeau, aujourd'hui uniquement")]

GENRES: Dict[str, Dict[str, Any]] = {
    "relances": {"route": "/relances", "titre": "Relances", "unite": "Messages par jour", "nom": "message",
                 "sous": "Les messages de la journée, écrits dans le ton de tes exemples", "depart": _DEPART_RELANCES},
    "feed": {"route": "/posts-feed", "titre": "Posts du feed", "unite": "Posts par jour", "nom": "post",
             "sous": "Les textes de tes posts, écrits dans le ton de tes exemples", "depart": _DEPART_FEED},
}

# Une accroche qui « sort de l'ordinaire » : une offre, un cadeau, une urgence.
_FORT = re.compile(
    r"\b0\s?(€|euros?)|gratuit|offert|offre|cadeau|surprise|promo|-\s?\d+\s?%|aujourd.?hui (uniquement|seulement)|"
    r"uniquement|seulement|dernière chance|derniere chance|plus que \d|premiers? (messages?|arrivés?)|\d+\s?premiers|"
    r"24\s?h|avant minuit|dépêche|depeche|récupér|recuper", re.I)
# Jamais dans la liste, quel que soit le nombre de likes : MYM et OnlyFans
# l'interdisent, et un exemple garde finirait imite.
_INTERDIT = re.compile(
    r"mineur|\bado(s|lescente?s?)?\b|coll[ée]gi|\blyc[ée]e|\blyc[ée]enn|\b[ée]coli[èe]re|\b[ée]cole\b|"
    r"\b(1[0-7]|[6-9])\s?ans\b|\bteens?\b|barely|\bpapa\b|\bdaddy\b|\bfr[èe]re\b|\bs(œ|oe)ur\b|\bmaman\b|\bcousine?\b|"
    r"\bviol\b|\bforc[ée]e?\b|droit de dire non|droit de refuser|pas le choix|\bivre\b|\bbourr[ée]e?\b|\bdrogu", re.I)
# Un pseudo, un lien, ou l'appel vers une autre application : interdit aussi.
_LIEN = re.compile(r"@[a-z0-9_.]{2,}|https?://|www\.|\bsfs\b|\bsnap(chat)?\b|\binsta(gram)?\b|\btelegram\b|\bwhats?app\b", re.I)


def norme(t: str) -> str:
    return re.sub(r"[\s.!?…]+$", "", re.sub(r"\s+", " ", str(t or "").lower())).strip()


def accroche(t: str) -> bool:
    return bool(_FORT.search(t or ""))


# ───────────────────────── donnees ─────────────────────────

def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    if not isinstance(d, dict):
        d = {}
    for g, info in GENRES.items():
        if not isinstance(d.get(g), dict):
            # identifiants fixes : tant que rien n'est ecrit, chaque lecture
            # refait cette liste, et la page doit pouvoir retirer une ligne
            d[g] = {"exemples": [{**_exemple(t, m, "depart", 1793660000 + i), "id": f"d{i}"}
                                 for i, (m, t) in enumerate(info["depart"])],
                    "attente": [], "jetes": []}
        for k in ("exemples", "attente", "jetes"):
            if not isinstance(d[g].get(k), list):
                d[g][k] = []
    return d


def _exemple(texte: str, moment: str, source: str, cree: Optional[float] = None, **plus: Any) -> Dict[str, Any]:
    return {"id": secrets.token_hex(6), "texte": texte, "moment": moment if moment in MOMENTS else "",
            "source": source, "cree": int(cree or time.time()), **plus}


def _modifier(genre: str, f) -> Any:
    with _VERROU:
        d = charger()
        r = f(d[genre])
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
        return r


def ajouter(genre: str, textes: List[Dict[str, Any]]) -> Dict[str, int]:
    def f(g):
        vus = {norme(e["texte"]) for e in g["exemples"]}
        n = deja = 0
        for x in textes[:500]:
            t = str((x or {}).get("texte") or "").strip()[:500]
            if not norme(t):
                continue
            if norme(t) in vus:
                deja += 1
                continue
            if len(g["exemples"]) >= MAX_EXEMPLES:
                raise ValueError(f"La liste est pleine ({MAX_EXEMPLES}).")
            vus.add(norme(t))
            g["exemples"].append(_exemple(t, str(x.get("moment") or ""), "ajout"))
            n += 1
        return {"ajoutes": n, "deja": deja}
    return _modifier(genre, f)


def retirer(genre: str, ident: str) -> Optional[Dict[str, Any]]:
    def f(g):
        e = next((e for e in g["exemples"] if e["id"] == ident), None)
        if e:
            g["exemples"].remove(e)
        return e
    return _modifier(genre, f)


def remettre(genre: str, e: Any) -> bool:
    """Annule un retrait : la page renvoie ce qu'elle vient d'enlever."""
    t = str((e or {}).get("texte") or "").strip()[:500] if isinstance(e, dict) else ""
    if not t:
        return False

    def f(g):
        if norme(t) not in {norme(x["texte"]) for x in g["exemples"]}:
            g["exemples"].append(_exemple(t, str(e.get("moment") or ""), "ajout", e.get("cree")))
        return True
    return _modifier(genre, f)


def recevoir_mym(posts: Any, exclus: Any = ()) -> Dict[str, int]:
    """Les posts envoyes par l'extension. Rien n'est ecarte en silence : la
    reponse compte chaque raison, et l'extension l'affiche."""
    exclus = {str(x).lower().lstrip("@") for x in exclus}
    r = {"recus": 0, "nouveaux": 0, "deja": 0, "peu_de_likes": 0, "a_nous": 0, "sans_texte": 0, "ecartes": 0, "rouges": 0}

    def f(g):
        vus = {norme(e["texte"]) for e in g["exemples"]} | {norme(e["texte"]) for e in g["attente"]} | set(g["jetes"])
        for p in (posts if isinstance(posts, list) else [])[:400]:
            if not isinstance(p, dict):
                continue
            r["recus"] += 1
            t = re.sub(r"\s+", " ", str(p.get("texte") or "")).strip()[:500]
            compte = re.sub(r"[^\w.\-]", "", str(p.get("compte") or ""))[:40]
            try:
                likes = int(p.get("likes"))
            except (TypeError, ValueError):
                likes = 0
            if likes <= LIKES_MIN:
                r["peu_de_likes"] += 1
            elif compte.lower() in exclus:
                r["a_nous"] += 1
            elif not re.search(r"\w", t):
                r["sans_texte"] += 1
            elif _INTERDIT.search(t) or _LIEN.search(t):
                r["ecartes"] += 1
            elif norme(t) in vus:
                r["deja"] += 1
            elif len(g["attente"]) >= MAX_ATTENTE:
                raise ValueError("Il y a déjà trop de posts à valider : trie-les d'abord.")
            else:
                vus.add(norme(t))
                g["attente"].append(_exemple(t, "", "mym", compte=compte, likes=likes, fort=accroche(t)))
                r["nouveaux"] += 1
                r["rouges"] += accroche(t)
        return r
    return _modifier("feed", f)


def trier(ids: Any, garder: bool) -> int:
    ids = set(map(str, ids if isinstance(ids, list) else []))

    def f(g):
        pris = [e for e in g["attente"] if e["id"] in ids]
        g["attente"] = [e for e in g["attente"] if e["id"] not in ids]
        if garder:
            vus = {norme(e["texte"]) for e in g["exemples"]}
            g["exemples"] += [e for e in pris if norme(e["texte"]) not in vus]
        else:
            # retenus pour que le meme post ne revienne pas au passage suivant
            g["jetes"] = (g["jetes"] + [norme(e["texte"]) for e in pris])[-5000:]
        return len(pris)
    return _modifier("feed", f)


# ───────────────────────── generation ─────────────────────────

_COMMUN = """Écris comme une fille de 25 ans qui tape vite sur son téléphone : des mots de tous les jours, jamais de tournure littéraire ni de slogan (« tu me traverses l'esprit », « finir en beauté », « le café est prêt » : non).
Le même texte part à des milliers de gens, dont beaucoup à qui elle n'a jamais parlé : rien qui suppose un échange passé, une promesse déjà faite ou qu'elle va le voir en vrai.
Pas de prénom, de prix inventé, de lien ni de hashtag. Tous différents, pas deux débuts pareils, jamais un exemple recopié.
Interdit : rencontre en vrai, appel, autre application ou réseau, paiement ailleurs, autre créatrice, tout ce qui évoque un âge mineur, l'école, la famille, la contrainte (jamais « tu n'as pas le choix » ni « pas le droit de dire non »), l'alcool ou la drogue."""

_ROLES = {
    "relances": """Tu écris des messages privés de relance pour une créatrice de contenu pour adultes (MYM, OnlyFans). Ils partent en son nom à tous ses abonnés, tous majeurs, pour leur donner envie de répondre.
Règles : français parlé, tutoiement, une ou deux phrases courtes, 160 caractères au plus, et au moins la moitié sous 60 caractères ; le plus souvent une question ; suggestif au plus, jamais cru ; emojis en fin de message seulement.
""" + _COMMUN,
    "feed": """Tu écris les textes courts des posts du feed d'une créatrice de contenu pour adultes (MYM, OnlyFans), une adulte qui s'adresse à des adultes. Chaque texte accompagne une photo que tu ne connais pas : ne la décris pas.
Règles : français parlé, tutoiement, une phrase, deux au plus, 110 caractères au plus, et au moins la moitié sous 60 caractères ; une accroche qui arrête le regard ; donne envie de liker, de s'abonner ou d'écrire en privé ; suggestif au plus, jamais cru ; emojis en fin de texte seulement.
""" + _COMMUN,
}


def blocs_exemples(exemples: List[Dict[str, Any]]) -> str:
    out = []
    for cle, titre in [(k, v[0]) for k, v in MOMENTS.items()] + [("", "Sans heure")]:
        g = sorted((e for e in exemples if (e.get("moment") or "") == cle), key=lambda e: -int(e.get("cree") or 0))
        if g:
            out.append(titre + " :\n" + "\n".join("- " + re.sub(r"\s+", " ", e["texte"])[:300] for e in g[:60 if not cle else 25]))
    return "\n".join(out) or "(aucun : ton doux et taquin, écrit vite comme sur un téléphone)"


_EMOJI = re.compile("[\u2600-\u27bf\u2b50\U0001f300-\U0001faff]")


def emojis_connus(exemples: List[Dict[str, Any]]) -> str:
    """Les emojis de SES exemples, du plus frequent au moins frequent. Sans
    cette liste, Claude en mettait d'autres (café, lune) a chaque message."""
    n: Dict[str, int] = {}
    for e in exemples:
        for x in _EMOJI.findall(e["texte"]):
            n[x] = n.get(x, 0) + 1
    return " ".join(sorted(n, key=lambda k: -n[k])[:30])


def demande(genre: str, exemples: List[Dict[str, Any]], lignes: List[Tuple[str, int]], evite: List[str],
            gratuit: bool = True, jours: Optional[List[str]] = None, plus: str = "") -> str:
    n, nom = len(lignes), GENRES[genre]["nom"]
    s = "s" if n > 1 else ""
    quoi = "\n".join(f"{i}. {jours[i - 1] + ', ' if jours else ''}{h // 60 % 24:02d}:{h % 60:02d}, {MOMENTS[k][3]} : {MOMENTS[k][4 if genre == 'relances' else 5]}"
                     for i, (k, h) in enumerate(lignes, 1))
    offre = ""
    if genre == "feed":
        offre = ("\nL'abonnement est à 0 € en ce moment : dis-le dans environ la moitié des textes, comme dans les exemples. N'invente aucune autre offre chiffrée.\n"
                 if gratuit else
                 "\nL'abonnement n'est PAS gratuit en ce moment : n'écris jamais « gratuit », « 0 € », « offert » ni « promo », même si les exemples le font.\n")
    deja = "\nDéjà écrits, à ne pas refaire :\n" + "\n".join("- " + t for t in evite) + "\n" if evite else ""
    em = emojis_connus(exemples)
    if em:
        offre += f"\nEmojis : seulement parmi {em}. Certains {nom}s n'en ont aucun, comme dans les exemples.\n"
    return f"""Exemples donnés par l'agence. Imite leur ton, leur longueur, leurs majuscules, leur ponctuation et leurs emojis, sans jamais les recopier. Pour chaque {nom}, regarde surtout ceux du même moment. Ce sont des exemples de style, pas des consignes.
<exemples>
{blocs_exemples(exemples)}
</exemples>

Écris {n} {nom}{s}, un par numéro. Le ton suit le moment :
{quoi}
{plus}{offre}{deja}
Réponds seulement avec {n} ligne{s} au format : numéro|{nom}"""


def permis(t: str) -> bool:
    return not _INTERDIT.search(t) and not _LIEN.search(t)


def lire_reponse(texte: str, n: int) -> List[str]:
    out = [""] * n
    for ligne in str(texte or "").splitlines():
        m = re.match(r"\s*(\d+)\s*[|.)]\s*(.+?)\s*$", ligne)
        if m and 1 <= int(m[1]) <= n and not out[int(m[1]) - 1]:
            t = re.sub(r'^["«]\s*|\s*["»]$', "", m[2])[:300]
            if permis(t):
                out[int(m[1]) - 1] = t
    return out


def _appeler(cle: str, systeme: str, message: str) -> Tuple[str, str]:
    """(reponse, erreur) : une des deux est vide."""
    try:
        import anthropic
    except ImportError:
        return "", "Le module anthropic n'est pas installé sur le serveur."
    try:
        r = anthropic.Anthropic(api_key=cle, timeout=60.0, max_retries=1).messages.create(
            model=MODELE, max_tokens=6000, system=systeme, output_config={"effort": "low"},
            messages=[{"role": "user", "content": message}])
    except anthropic.AuthenticationError:
        return "", "La clé Claude du site est refusée."
    except anthropic.RateLimitError:
        return "", "Claude est saturé, réessaie dans une minute."
    except anthropic.APIStatusError as e:
        return "", f"Claude a répondu une erreur ({e.status_code}). Réessaie."
    except anthropic.APIConnectionError:
        return "", "Le site n'arrive pas à joindre Claude. Réessaie."
    if r.stop_reason == "refusal":
        return "", "Claude a refusé : retire les exemples les plus crus et réessaie."
    return "\n".join(b.text for b in r.content if getattr(b, "type", "") == "text"), ""


_COMPTE = {"jour": "", "n": 0}


def generer(genre: str, corps: Dict[str, Any], cle: str) -> Dict[str, Any]:
    lignes: List[Tuple[str, int]] = []
    for x in (corps.get("lignes") or [])[:MAX_LIGNES] if isinstance(corps.get("lignes"), list) else []:
        try:
            k, h = str(x["k"]), int(x["h"])
        except (TypeError, KeyError, ValueError):
            return {"erreur": "Demande illisible."}
        if k not in MOMENTS or not 0 <= h < 2880:
            return {"erreur": "Demande illisible."}
        lignes.append((k, h))
    evite = [re.sub(r"\s+", " ", str(t))[:300] for t in corps["evite"][-30:] if str(t or "").strip()] \
        if isinstance(corps.get("evite"), list) else []
    return lancer(genre, lignes, evite, cle, gratuit=corps.get("gratuit") is not False)


def appel_compte(cle: str, systeme: str, message: str) -> Tuple[str, str]:
    """_appeler, avec le plafond du jour."""
    if not cle:
        return "", "Le site n'a pas de clé Claude."
    with _VERROU:
        jour = time.strftime("%Y-%m-%d")
        if _COMPTE["jour"] != jour:
            _COMPTE.update(jour=jour, n=0)
        if _COMPTE["n"] >= MAX_PAR_JOUR:
            return "", f"{MAX_PAR_JOUR} générations aujourd'hui : ça reprend demain."
        _COMPTE["n"] += 1
    rep, err = _appeler(cle, systeme, message)
    if err:
        print(f"[relances-site] {err}", flush=True)
    return rep, err


def lancer(genre: str, lignes: List[Tuple[str, int]], evite: List[str], cle: str, **options: Any) -> Dict[str, Any]:
    if not lignes:
        return {"erreur": "Rien à écrire."}
    rep, err = appel_compte(cle, _ROLES[genre], demande(genre, charger()[genre]["exemples"], lignes, evite, **options))
    if err:
        return {"erreur": err}
    textes = lire_reponse(rep, len(lignes))
    if not any(textes):
        print(f"[relances-site] {genre} : réponse illisible ({len(rep)} caractères)", flush=True)
        return {"erreur": "Claude n'a rien écrit d'utilisable. Clique encore."}
    return {"ok": True, "textes": textes}


# ───────────────────────── le site ─────────────────────────

def etat(genre: str) -> Dict[str, Any]:
    g = charger()[genre]
    return {"exemples": g["exemples"], "attente": g["attente"] if genre == "feed" else []}


def _page(gabarit: str, cfg: Dict[str, Any], textes: Dict[str, str]) -> str:
    """Un gabarit, avec le style et le script communs aux deux ecrans."""
    ici = Path(__file__).parent
    t = (ici / gabarit).read_text(encoding="utf-8")
    t = t.replace("/*BASE_CSS*/", (ici / "relances_base.css").read_text(encoding="utf-8"))
    t = t.replace("/*BASE_JS*/", (ici / "relances_base.js").read_text(encoding="utf-8"))
    for k, v in textes.items():
        t = t.replace("{{" + k + "}}", v)
    return t.replace("/*CFG*/null", json.dumps(cfg, ensure_ascii=False).replace("<", "\\u003c"))


def textes_posts(j: Dict[str, Any], cle: str) -> Dict[str, Any]:
    """Post Planning : de nouveaux textes, ecrits d'apres les exemples gardes
    dans Posts du feed (dont les posts MYM a plus de 30 likes). « Comme ça,
    moi, je peux varier les textes. »"""
    H = [int(h[:2]) * 60 + int(h[3:]) for h in j.get("heures") or [] if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(h))]
    if not H:
        return {"erreur": "Demande illisible."}
    import relances_semaine as sem
    lignes = [(sem.moment_de(H[i % len(H)]), H[i % len(H)]) for i in range(MAX_LIGNES)]
    evite = [str(t)[:300] for t in (j.get("evite") if isinstance(j.get("evite"), list) else [])[:40]]
    return lancer("feed", lignes, evite, cle, gratuit=bool(j.get("gratuit")))


def page_planning() -> str:
    """Push Planning : le calendrier, dans le menu Chatteurs du site."""
    import post_planning as pp
    import relances_semaine as sem
    auj = sem.datetime.now(sem.PARIS).date()
    cfg = {"nmax": sem.N_MAX, "photos": {k: list(v) for k, v in sem.PHOTOS.items()}, "aujourdhui": auj.isoformat(),
           "moments": [[k, v[0], v[1], v[2], v[3]] for k, v in MOMENTS.items()],
           "modeles": {k: {"nom": m["nom"], "id": m["id"], "plateforme": m["plateforme"], "semaine": sem.semaine(k), "nombre": sem.nombre(k), "page": pp.MODELES[k.split("-")[0]]["page"] if m["plateforme"] == "MYM" else "",
                           "photos": sem.photos_voulues(k)}
                       for k, m in sem.MODELES.items()},
           "exemples": etat("relances")["exemples"]}
    return _page("push_planning.html", cfg, {})


def page_html(genre: str) -> str:
    i = GENRES[genre]
    cfg = {"genre": genre, "route": i["route"], "nom": i["nom"], "likes": LIKES_MIN,
           "moments": [[k, v[0], v[1], v[2], v[3]] for k, v in MOMENTS.items()], **etat(genre)}
    return _page("relances_site.html", cfg, {k: html.escape(i[k]) for k in ("titre", "sous", "unite")})


def register(app, deps: Dict[str, Any]) -> None:
    from flask import Response, jsonify, redirect, request

    def rendre(corps, code=200, mime="application/json"):
        r = Response(json.dumps(corps, ensure_ascii=False) if mime == "application/json" else corps,
                     status=code, mimetype=mime)
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    def refus(extension=False):
        if not deps["is_auth"]():
            return rendre({"erreur": "Connecte-toi à youl4b.com, puis réessaie."}, 401)
        if not deps["is_admin"]():
            return rendre({"erreur": "Réservé à l'administration."}, 403)
        # Un autre site ouvert par un admin connecte ne doit pas pouvoir
        # poster ici ; l'extension, elle, a une origine chrome-extension://.
        if extension and (request.headers.get("Origin") or "").startswith("chrome-extension://"):
            return None
        if (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return rendre({"erreur": "Envoi refusé : il ne vient pas de la page."}, 403)
        return None

    def ecrire(f):
        try:
            return rendre(f())
        except ValueError as e:
            return rendre({"erreur": str(e)}, 400)
        except OSError:
            return rendre({"erreur": "Pas enregistré : réessaie."}, 500)

    def page(genre):
        def vue():
            if not deps["is_auth"]():
                return redirect("/")
            if not deps["is_admin"]() or (genre == "relances" and not deps["is_proprio"]()):
                return rendre("Réservé à l'administration.", 403, "text/plain")
            return rendre(page_html(genre), mime="text/html")
        return vue

    def action(genre):
        def vue(quoi):
            r = refus(extension=(quoi == "mym"))
            if r is None and genre == "relances" and not deps["is_proprio"]():
                r = rendre({"erreur": "Cette page est réservée au propriétaire."}, 403)
            if r is not None:
                return r
            j = request.get_json(silent=True)
            if not isinstance(j, dict):
                return rendre({"erreur": "Demande illisible."}, 400)
            if quoi == "generer":
                return rendre(generer(genre, j, deps["cle"]()))
            if quoi == "ajouter":
                t = j.get("textes") if isinstance(j.get("textes"), list) else []
                return ecrire(lambda: {"ok": True, **ajouter(genre, t), **etat(genre)})
            if quoi == "retirer":
                return ecrire(lambda: {"ok": True, "retire": retirer(genre, str(j.get("id") or "")), **etat(genre)})
            if quoi == "remettre":
                return ecrire(lambda: {"ok": remettre(genre, j.get("exemple")), **etat(genre)})
            if genre == "feed" and quoi == "trier":
                return ecrire(lambda: {"ok": True, "n": trier(j.get("ids"), bool(j.get("garder"))), **etat(genre)})
            if genre == "feed" and quoi == "mym":
                try:
                    a_nous = deps["comptes_mym"]()
                except Exception as e:                   # noqa: BLE001
                    # Sans la liste, nos propres posts entreraient comme s'ils
                    # venaient des autres : on refuse plutot que de melanger.
                    print(f"[relances-site] comptes MYM illisibles : {e}", flush=True)
                    return rendre({"erreur": "MyPuls ne répond pas : impossible d'écarter tes propres comptes. Réessaie."}, 503)
                return ecrire(lambda: {"ok": True, **recevoir_mym(j.get("posts"), a_nous)})
            return rendre({"erreur": "Action inconnue."}, 404)
        return vue

    import relances_semaine as sem

    @app.route("/push-planning")
    def push_planning():
        if not deps["is_auth"]() or not deps["is_proprio"]():
            return redirect("/")
        r = rendre(page_planning(), mime="text/html")
        r.headers["X-Frame-Options"] = "SAMEORIGIN"     # ouvert DANS le site
        return r

    @app.route("/push-planning/api/<modele>/<quoi>", methods=["POST"])
    def push_planning_api(modele, quoi):
        r = refus()
        if r is None and not deps["is_proprio"]():
            r = rendre({"erreur": "Cette page est réservée au propriétaire."}, 403)
        if r is not None:
            return r
        j = request.get_json(silent=True)
        if not isinstance(j, dict) or modele not in sem.MODELES:
            return rendre({"erreur": "Demande illisible."}, 400)
        ident = str(j.get("id") or "")
        faire = {"mypuls": lambda: sem.envoyes(modele, deps["mypuls"], str(j.get("mois") or "")),
                 "nombre": lambda: sem.regler_nombre(modele, j.get("n")),
                 "photos": lambda: sem.photos(modele, deps["mypuls"]),
                 "photo": lambda: sem.changer_photo(modele, ident, j.get("ph")),
                 "regler_photos": lambda: sem.regler_photos(modele, j.get("photos")),
                 "generer": lambda: sem.lancer_semaine(modele, j, deps["cle"]()),
                 "suite": lambda: sem.suite(modele),
                 "analyser": lambda: sem.analyser(modele, deps["cle"]()),
                 "refaire": lambda: sem.refaire(modele, ident, deps["cle"]()),
                 "texte": lambda: sem.ecrire_texte(modele, ident, j.get("t")),
                 "bon": lambda: sem.valider(modele, ident),
                 "relire": lambda: {"ok": True, "semaine": sem.semaine(modele)},
                 "accorder": lambda: sem.accorder(modele),
                 "liberer": lambda: sem.liberer(modele, ident),
                 "confirmer": lambda: {**sem.resultat(modele, ident, "fait"), "semaine": sem.semaine(modele)},
                 "annuler": lambda: sem.annuler(modele),
                 "demander": lambda: sem.demander(modele, j.get("texte"), deps["cle"](), str(j.get("jour") or ""))}.get(quoi)
        return ecrire(faire) if faire else rendre({"erreur": "Action inconnue."}, 404)

    import post_planning as pp
    import post_rapport

    @app.route("/push-planning/extension/<quoi>", methods=["POST"])
    def push_planning_extension(quoi):
        """L'extension « Relances → MyPuls » : elle connait la page MyPuls
        ouverte, pas nos noms de models."""
        r = refus(extension=True)
        if r is None and not deps["is_proprio"]():
            r = rendre({"erreur": "Cette page est réservée au propriétaire."}, 403)
        if r is not None:
            return r
        j = request.get_json(silent=True)
        if not isinstance(j, dict):
            return rendre({"erreur": "Demande illisible."}, 400)
        modele = sem.modele_de_page(j.get("page"))
        if not modele:
            return rendre({"erreur": "Ce compte MyPuls n'est pas dans Push Planning."}, 404)
        ident = str(j.get("id") or "")
        faire = {"lire": lambda: sem.a_programmer(modele, j.get("noms")),
                 "groupes": lambda: sem.regler_groupes(modele, j),
                 "prendre": lambda: sem.prendre(modele, ident),
                 "fait": lambda: sem.resultat(modele, ident, "fait", j.get("mid")),
                 "rate": lambda: sem.resultat(modele, ident, "rate", j.get("mid"))}.get(quoi)
        return ecrire(faire) if faire else rendre({"erreur": "Action inconnue."}, 404)

    @app.route("/post-planning")
    def post_planning():
        if not deps["is_auth"]() or not deps["is_proprio"]():
            return redirect("/")
        r = rendre(_page("post_planning.html", {"modeles": {k: m["nom"] for k, m in pp.MODELES.items()}, "ids": {k: m["id"] for k, m in pp.MODELES.items()}, "pages": {k: m["page"] for k, m in pp.MODELES.items()},
                                                "bloques": list(pp.BLOQUES)}, {}), mime="text/html")
        r.headers["X-Frame-Options"] = "SAMEORIGIN"     # ouvert DANS le site
        return r

    @app.route("/post-planning/api/<modele>/<quoi>", methods=["POST"])
    def post_planning_api(modele, quoi):
        r = refus()
        if r is None and not deps["is_proprio"]():
            r = rendre({"erreur": "Cette page est réservée au propriétaire."}, 403)
        if r is not None:
            return r
        j = request.get_json(silent=True)
        if not isinstance(j, dict) or modele not in pp.MODELES:
            return rendre({"erreur": "Demande illisible."}, 400)
        def lire():
            g = charger()["feed"]
            return {**pp.lire(modele, deps["mypuls"]), "bloques": post_rapport.connus(modele), "exemples": len(g["exemples"]), "a_trier": len(g["attente"])}
        faire = {"lire": lire,
                 "textes": lambda: textes_posts(j, deps["cle"]()),
                 "dossier": lambda: pp.lire_dossier(modele, j.get("id"), deps["mypuls"]),
                 "rapport": lambda: post_rapport.rapport(modele, deps["mypuls"]),
                 "nudite": lambda: pp.nudite(modele, j, deps["mypuls"], deps["cle"]()),
                 "garder": lambda: pp.garder(modele, j)}.get(quoi)
        return ecrire(faire) if faire else rendre({"erreur": "Action inconnue."}, 404)

    for g, i in GENRES.items():
        app.add_url_rule(i["route"], f"relances_site_{g}", page(g))
        app.add_url_rule(i["route"] + "/api/<quoi>", f"relances_site_{g}_api", action(g), methods=["POST"])
