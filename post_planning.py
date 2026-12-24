# -*- coding: utf-8 -*-
"""Post Planning : la boucle de posts MYM d'une model (youl4b.com/post-planning).

Demande du 24/12/2026 : « un truc où j'ai pas besoin de le faire étape par
étape », « toujours les mêmes paramètres », « pas générer la semaine, généré
en boucle ». L'ecran part donc de SA campagne Auto-Post actuelle (heures,
textes, reglages, dossier) et montre tout sur une page.

RIEN N'EST ENVOYE NI MODIFIE dans MyPuls : ce fichier n'y fait que lire. Ce
qu'il prepare ici reste dans data/post_planning.json.
"""
from __future__ import annotations

import base64
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

FICHIER = Path("data") / "post_planning.json"
# MYM seulement : OnlyFans n'a ni post prive ni verification avant publication.
# « page » : l'adresse du compte dans MyPuls. L'API ne donne que l'image d'une
# video ; la video elle-meme se lit a /c/<page>/stream/<id>.m3u8, connecte.
MODELES: Dict[str, Dict[str, Any]] = {
    "alicia": {"nom": "Alicia", "id": 2896, "page": "6eoQjKua8JHd"}, "emma": {"nom": "Emma", "id": 1733, "page": "HC1Up5EGd2hn"},
    "lola": {"nom": "Lola", "id": 1116, "page": "jiqsRBar1yb7"}, "amelia": {"nom": "Amelia", "id": 769, "page": "a4moRLfAxkuE"},
    "julia": {"nom": "Julia", "id": 679, "page": "4tHmnqgaLiAZ"}, "sarah": {"nom": "Sarah", "id": 1469, "page": "Y5emay9CNkCU"},
}
Mcp = Callable[[str, Dict[str, Any]], Dict[str, Any]]
_VERROU = threading.RLock()
# « je choisis nombre de publications et nombre de trucs en privé » : 5 publics
# (le maximum de MYM) et 5 prives. MyPuls conseille des heures de 1 a 10 posts.
HEURES_MAX = 10
_CACHE_S = 1200                 # les vignettes signees tiennent 48 h
_cache: Dict[Any, Any] = {}

# Le premier qui correspond gagne. Releve sur les 118 dossiers des six models.
_GROUPES = [("copies", r"^mypuls (auto|sfs)"), ("custom", r"custom|moyle|arthur|her ab|fetish"),
            ("sextape", r"sextape|^anal\b|^pee\b"), ("stories", r"stor(y|ies)"), ("push", r"push"),
            ("feed", r"feed|unly_post|^mypulse$|^\d+/\d+$"), ("autres", r"hey you|cadeau")]
# Payes par un fan, vendus, ou deja postes : jamais dans une boucle de posts.
BLOQUES = ("custom", "sextape", "copies")

# reglage -> (mini, maxi) ; None = oui / non.
# Le maximum de posts publics de MyPuls n'y est pas : « moi je fais toujours le
# max, cinq » (24/12/2026). Regle a 3 chez Amelia, il faisait sauter 2 posts par
# jour en silence ; ici le compteur Publics decide seul.
REGLAGES: Dict[str, Any] = {
    "boucle": None, "desordre": None, "smart": None, "part": (0, 100), "ecart": (0, 365),
    "hasard": (0, 30), "avant": (0, 360), "avance": (6, 168), "texte": (1, 20), "ecrit": None, "suppr": (0, 20),
    "supprap": (1, 720), "copie": None, "garde": (0, 5), "prive": (0, 5), "priveap": (1, 720), "max": (0, 500)}


def groupe(nom: str) -> str:
    n = nom.strip()
    return next((g for g, r in _GROUPES if re.search(r, n, re.I)), "scripts")


def _lire(mcp: Mcp, outil: str, args: Dict[str, Any]) -> Dict[str, Any]:
    d = mcp(outil, args)
    if d.get("erreur"):
        raise ValueError("MyPuls ne répond pas : " + str(d["erreur"])[:150])
    return d


def _campagne(mcp: Mcp, ident: int) -> Dict[str, Any]:
    """Sa campagne de tous les jours : active d'abord, puis celle qui a le plus
    d'heures. Les autres (un seul horaire, un seul jour) sont des essais."""
    L = [c for c in _lire(mcp, "list_publication_campaigns", {"creator_id": ident, "type": "feed"}).get("campaigns") or []
         if c.get("slots")]
    if not L:
        return {}
    c = max(L, key=lambda c: (len(c["slots"]) > 1, bool(c.get("active")), len(c["slots"]), c["id"]))
    d = _lire(mcp, "get_publication_campaign", {"creator_id": ident, "campaign_id": c["id"], "rotation_limit": 500})
    return d.get("campaign") or d


def _reglages(c: Dict[str, Any]) -> Dict[str, Any]:
    a, t = c.get("settings") or {}, c.get("after_publication") or {}
    s, o = a.get("smart_repost") or {}, a.get("overlay") or {}
    return {"boucle": bool(c.get("recycling", True)), "desordre": bool(a.get("shuffle_first_rotation")),
            "smart": bool(s.get("enabled")), "part": s.get("max_percent", 30), "ecart": s.get("min_interval_days", 14),
            "hasard": a.get("randomize_minutes", 7),
            "avant": a.get("moderation_lead_minutes", 60), "avance": a.get("planning_horizon_hours", 48),
            "texte": a.get("caption_every_n_posts", 1), "ecrit": bool(o.get("enabled")),
            "suppr": t.get("delete_per_day", 0), "supprap": round(t.get("delete_after_minutes", 4320) / 60),
            "copie": bool(t.get("delete_copies")), "garde": t.get("keep_public_live", 0),
            "prive": t.get("make_private_per_day", 0), "priveap": round(t.get("make_private_after_minutes", 4320) / 60),
            "max": t.get("max_kept_posts", 0)}


def _garder(cle: Any, f: Callable[[], Any]) -> Any:
    vu = _cache.get(cle)
    if not vu or time.time() - vu[0] > _CACHE_S:
        vu = _cache[cle] = (time.time(), f())
    return vu[1]


def base(modele: str, mcp: Mcp) -> Dict[str, Any]:
    """Ce que MyPuls dit de la model : campagne, dossiers, heures conseillees."""
    i = MODELES[modele]["id"]

    def lire():
        with ThreadPoolExecutor(6) as t:
            fc = t.submit(_campagne, mcp, i)
            fd = t.submit(_lire, mcp, "list_media_collections", {"creator_id": i})
            fh = [t.submit(_lire, mcp, "get_posting_time_advice", {"creator_id": i, "slots": n}) for n in range(1, HEURES_MAX + 1)]
            c, cols, H = fc.result(), fd.result().get("collections") or [], [f.result() for f in fh]
        ventes = [0] * 24
        for h in H[0].get("sales_by_hour") or []:
            ventes[int(h["hour"])] = h["share_percent"]
        rot = (c.get("rotation") or {}).get("items") or []
        return {"campagne": {"id": c.get("id"), "active": bool(c.get("active"))},
                "dossiers": [{"id": str(x["id"]), "n": str(x.get("name") or "").strip(), "g": groupe(str(x.get("name") or "")),
                              "p": x.get("photos") or 0, "v": x.get("videos") or 0} for x in cols],
                "rotation": [str(x["media_id"]) for x in rot], "repos": [str(x["media_id"]) for x in rot if x.get("retired")],
                "mesures": {str(x["media_id"]): [x["measured"].get("posts") or 0, x["measured"].get("avg_likes") or 0] for x in rot if x.get("measured")},
                "prop": [list(h.get("suggested_hours") or []) for h in H], "ventes": ventes,
                "heures": [[s["time"][:5], s.get("visibility") == "private"] for s in c.get("slots") or [] if s.get("active", True)],
                "textes": list(dict.fromkeys(str(x.get("text") or "").strip() for x in c.get("caption_list") or [] if x.get("text"))),
                "r": _reglages(c)}
    return _garder(modele, lire)


def medias(createur: int, ident: str, mcp: Mcp) -> List[List[Any]]:
    """Les medias d'un dossier, dans l'ordre de MyPuls : [id, video ?, vignette]."""
    def lire():
        out, cur = [], None
        for _ in range(40):
            d = _lire(mcp, "list_media", {"creator_id": createur, "collection_id": ident, "limit": 50,
                                          **({"cursor": cur} if cur else {})})
            out += [[str(m["id"]), m.get("type") == "video", m.get("thumb_url") or ""] for m in d.get("media") or []
                    if m.get("type") in ("photo", "video")]
            cur = d.get("next_cursor")
            if not cur:
                return out
        print(f"[post-planning] {createur} dossier {ident} : plus de 2000 medias, la suite n'est pas lue", flush=True)
        return out
    return _garder((createur, ident), lire)


def dossier(modele: str, ident: str, mcp: Mcp) -> List[List[Any]]:
    return medias(MODELES[modele]["id"], ident, mcp)


def _source(modele: str, b: Dict[str, Any], mcp: Mcp) -> List[str]:
    """Le dossier d'ou sort sa boucle actuelle : MyPuls ne le dit pas, on le
    retrouve a ses medias. Chaque model a le sien (Julia PUSH, Lola Hey you!)."""
    rot = set(b["rotation"])
    if not rot:
        return [d["id"] for d in b["dossiers"] if d["g"] == "feed" and d["p"] + d["v"]][:1]
    L = [d for d in b["dossiers"] if d["g"] not in BLOQUES and d["p"] + d["v"]]
    with ThreadPoolExecutor(5) as t:
        vus = list(t.map(lambda d: rot & {m[0] for m in dossier(modele, d["id"], mcp)}, L))
    out, reste = [], set(rot)
    while reste:
        k = max(range(len(L)), key=lambda k: len(vus[k] & reste), default=None)
        if k is None or not vus[k] & reste:
            print(f"[post-planning] {modele} : {len(reste)} medias de la boucle dans aucun dossier permis", flush=True)
            break
        out.append(L[k]["id"])
        reste -= vus[k]
    return out


def lire(modele: str, mcp: Mcp) -> Dict[str, Any]:
    b = base(modele, mcp)
    return {**b, "source": _garder((modele, "source"), lambda: _source(modele, b, mcp)), "garde": charger().get(modele),
            "nu": [k for k, v in _vus().items() if v]}


def lire_dossier(modele: str, ident: Any, mcp: Mcp) -> Dict[str, Any]:
    d = next((d for d in base(modele, mcp)["dossiers"] if d["id"] == str(ident)), None)
    if not d or d["g"] in BLOQUES:
        raise ValueError("Ce dossier ne peut pas servir pour les posts.")
    return {"medias": dossier(modele, d["id"], mcp)}


# ───────────────────────── reperer la nudite ─────────────────────────
# « ça ne désactive pas tout directement, mais ça me montre les trucs en
# rouge, comme ça je peux juste cliquer dessus » : ce qui suit SIGNALE, rien
# n'est desactive ici.

NUDITE = Path("data") / "post_planning_nudite.json"      # id du media -> vrai = a revoir
MODELE_IA = "claude-haiku-5-5"
MAX_DEMANDE = 30
CONSIGNE = """Tu modères le feed public d'une créatrice adulte sur une plateforme pour adultes. Dis si cette photo est trop explicite pour un post public.
Explicite (true) : sexe, anus ou tétons visibles, même en partie, même à travers un tissu transparent ; fesses entièrement nues ; acte sexuel, masturbation ou objet sexuel ; sous-vêtement écarté ou main posée sur le sexe.
Acceptable (false) : tenue de ville, maillot, lingerie, string, décolleté, dos nu, pose suggestive, corps nu mais entièrement caché par les bras, un drap ou le cadrage.
Dans le doute, réponds true : quelqu'un regarde ensuite chaque photo signalée."""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["explicite"],
          "properties": {"explicite": {"type": "boolean"}}}


def _vus() -> Dict[str, bool]:
    d = safe_json.load(NUDITE, None)
    return d if isinstance(d, dict) else {}


def _vignette(url: str) -> Optional[bytes]:
    import requests
    try:
        r = requests.get(url, timeout=15)
        return r.content if r.status_code == 200 and r.content else None
    except requests.RequestException:
        return None


def _trop_nu(image: bytes, cle: str) -> bool:
    """Une photo par appel : par paquets de dix, la meme photo etait signalee
    une fois sur deux ; seule, l avis ne change plus que sur les cas limites
    (mesure le 24/12/2026)."""
    import anthropic
    genre = "image/webp" if image[8:12] == b"WEBP" else "image/png" if image[:4] == b"\x89PNG" else "image/jpeg"
    r = anthropic.Anthropic(api_key=cle, timeout=20, max_retries=1).messages.create(
        model=MODELE_IA, max_tokens=1000, system=CONSIGNE,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [{"type": "image", "source": {
            "type": "base64", "media_type": genre, "data": base64.b64encode(image).decode()}}]}])
    if r.stop_reason == "refusal":
        return True                        # l'IA refuse de regarder : a revoir
    return bool(json.loads(next(b.text for b in r.content if b.type == "text"))["explicite"])


def nudite(modele: str, j: Dict[str, Any], mcp: Mcp, cle: str) -> Dict[str, Any]:
    if not cle:
        raise ValueError("Le site n'a pas de clé Claude.")
    urls = {m[0]: m[2] for m in lire_dossier(modele, j.get("id"), mcp)["medias"]}
    ids = [i for i in dict.fromkeys(map(str, (j.get("medias") or [])[:MAX_DEMANDE])) if i in urls]
    vus = _vus()
    faire = [i for i in ids if i not in vus]
    neufs: Dict[str, bool] = {}
    pannes: List[str] = []

    def voir(i: str) -> None:
        try:
            image = _vignette(urls[i])
            if image:
                neufs[i] = _trop_nu(image, cle)
        except Exception as e:                                    # noqa: BLE001
            pannes.append(f"{type(e).__name__} {str(e)[:200]}")

    if faire:
        with ThreadPoolExecutor(10) as t:
            list(t.map(voir, faire))
        if pannes:
            print(f"[post-planning] nudite {modele} : {len(pannes)} panne(s), {pannes[0]}", flush=True)
            if not neufs:
                raise ValueError("L'analyse n'a pas répondu. Réessaie dans une minute.")
        if neufs:
            with _VERROU:
                if not safe_json.write(NUDITE, {**_vus(), **neufs}):
                    raise OSError("fichier non écrit")
    vus.update(neufs)
    return {"nu": [i for i in ids if vus.get(i)], "vus": [i for i in ids if i in vus],
            "pas_vus": [i for i in ids if i not in vus]}


# ───────────────────────── ce qu'il a prepare ─────────────────────────

def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    return d if isinstance(d, dict) else {}


def _entier(v: Any, a: int, b: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not a <= v <= b:
        raise ValueError("Réglage illisible : recharge la page.")
    return v


def garder(modele: str, j: Dict[str, Any]) -> Dict[str, Any]:
    """Enregistre son choix pour une model. None : revenir a sa campagne."""
    if j.get("effacer"):
        propre = None
    else:
        try:
            heures = [[str(h), bool(p)] for h, p in j["heures"]]
            textes = [str(t).strip()[:1500] for t in j["textes"] if str(t).strip()]
            propre = {"dossiers": [str(int(x)) for x in j["dossiers"]][:60], "heures": heures, "textes": textes[:100],
                      "mode": "proposees" if j.get("mode") == "proposees" else "miennes",
                      "r": {k: bool(j["r"][k]) if v is None else _entier(j["r"][k], *v) for k, v in REGLAGES.items()},
                      "boucle": [[str(int(m)), _entier(t, 0, 10 ** 6)] for m, t in j["boucle"]][:3000],
                      # « des fois il y a des médias que je dois retirer parce
                      # qu'ils sont explicites » : ils ne reviennent jamais seuls
                      "exclus": sorted({str(int(m)) for m in j.get("exclus") or []})[:10000],
                      # bloques par MYM, mais remis par lui : on ne les retire pas une seconde fois
                      "remis": sorted({str(int(m)) for m in j.get("remis") or []})[:10000]}
        except (KeyError, TypeError, AttributeError) as e:
            raise ValueError("Demande illisible : recharge la page.") from e
        if not 1 <= len(heures) <= HEURES_MAX or any(not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h) for h, _ in heures):
            raise ValueError(f"Il faut entre 1 et {HEURES_MAX} heures valides.")
        if sum(not p for _, p in heures) > 5:
            raise ValueError("5 posts publics par jour, c'est le maximum de MYM.")
    with _VERROU:
        d = charger()
        d.pop(modele, None)
        if propre:
            d[modele] = propre
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
    return {"ok": True}
