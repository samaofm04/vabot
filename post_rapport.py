# -*- coding: utf-8 -*-
"""Bilan des posts MYM d'une model, dans Post Planning.

Demande du 24/12/2026 : « des reports par rapport à tout ce qui est post. Posts
qui ont globalement bien marché, posts qui sont supprimés, proposer à les
retirer justement des campagnes ».

MYM ne supprime presque jamais un post : il le LIMITE. Prevu public, il devient
prive, donc invisible pour les nouveaux. L'API de MyPuls n'expose pas la page
« Modération MYM », mais le meme fait s'y lit : une publication faite en public
que le feed montre en prive. Compare a cette page le 24/12/2026 sur Lola, Emma
et Sarah : memes posts, a la minute pres.

Un post est supprime tout seul apres quelques jours, et sa limitation avec lui :
ce qui est vu est donc garde dans data/post_rapport.json.

UNE SEULE ECRITURE dans MyPuls : `retirer` sort des campagnes MYM les medias que
MYM a bloques. Demande du 24/12 : « de base, ca les remove automatiquement de la
campagne ». Un media qu'il a remis lui-meme n'est jamais retire.
"""
from __future__ import annotations

import datetime as dt
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

import post_planning as pp
import safe_json

FICHIER = Path("data") / "post_rapport.json"        # model -> media -> {le, fois: [posts], x: supprime}
_VERROU = threading.RLock()
JOURS = 30
PERIODE_S = 6 * 3600                                # MyPuls relit le feed toutes les 12 h
# Sous 3 posts, MyPuls dit lui-meme de ne rien conclure ; sous 5 likes de
# moyenne (Julia, Sarah), un like de plus ou de moins ferait tout basculer.
MIN_POSTS, MIN_LIKES = 3, 5
BON, FAIBLE, MAX = 1.25, 0.75, 6


def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    return d if isinstance(d, dict) else {}


def _feed(mcp: pp.Mcp, ident: int):
    out, cur, lu = [], None, None
    for _ in range(20):
        d = pp._lire(mcp, "list_feed_posts", {"creator_id": ident, "limit": 100, **({"cursor": cur} if cur else {})})
        out += d.get("posts") or []
        lu = (d.get("inventory") or {}).get("read_at") or lu
        cur = d.get("next_cursor")
        if not cur:
            return out, lu, True
    return out, lu, False


def bloques(pubs: List[Dict[str, Any]], posts: List[Dict[str, Any]], lu: Any, entier: bool) -> List[Dict[str, Any]]:
    """Les publications limitees (public devenu prive) ou disparues sans MyPuls."""
    if not lu or not posts:
        return []                        # feed jamais lu : tout semblerait supprime
    ici = {p["post_id"]: p for p in posts}
    # un post publie juste avant la lecture du feed peut ne pas y etre encore
    fin = dt.datetime.fromisoformat(lu) - dt.timedelta(minutes=30)
    out = []
    for x in pubs:
        post, m, a = x.get("platform_post_id"), x.get("media") or {}, x.get("after_publication") or {}
        if x.get("status") != "published" or not post or not m.get("media_id") or dt.datetime.fromisoformat(x["at"]) > fin:
            continue
        # MyPuls a deja agi dessus (supprime, passe en prive) : c'est son reglage
        if a.get("status"):
            continue
        prive = ici.get(post, {}).get("visibility") == "private"
        if x.get("visibility") == "public" and prive and a.get("action") in (None, "delete"):
            out.append({"media": str(m["media_id"]), "post": str(post), "le": x["at"], "x": False})
        elif post not in ici and entier:
            out.append({"media": str(m["media_id"]), "post": str(post), "le": x["at"], "x": True})
    return out


def _noter(modele: str, L: List[Dict[str, Any]]) -> Dict[str, Any]:
    with _VERROU:
        d = charger()
        M = d.setdefault(modele, {})
        neuf = False
        for b in L:
            e = M.setdefault(b["media"], {"le": "", "fois": []})
            if b["post"] in e["fois"]:
                continue
            neuf = True
            e["fois"] = (e["fois"] + [b["post"]])[-200:]
            e["le"] = max(e["le"], b["le"])
            if b["x"]:
                e["x"] = True
        if neuf and not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
        return M


def connus(modele: str) -> Dict[str, List[Any]]:
    """Les medias deja bloques par MYM : numero -> [combien de fois, supprime ?]."""
    return {k: [len(v["fois"]), bool(v.get("x"))] for k, v in charger().get(modele, {}).items()}


def _publies(modele: str, mcp: pp.Mcp) -> List[Dict[str, Any]]:
    jour = dt.date.today()
    return pp._lire(mcp, "get_publication_calendar", {
        "creator_id": pp.MODELES[modele]["id"], "from": str(jour - dt.timedelta(days=JOURS)), "to": str(jour),
        "type": "feed", "status": "all"}).get("publications") or []


def relever(mcp: pp.Mcp) -> int:
    """Note les blocages de toutes les models. Un post s'efface apres trois
    jours et son blocage avec lui : lu seulement a l'ouverture de l'ecran, un
    media bloque pendant une absence serait revenu dans la boucle."""
    n = 0
    for m in pp.MODELES:
        try:
            pubs, (posts, lu, entier) = _publies(m, mcp), _feed(mcp, pp.MODELES[m]["id"])
            avant = len(connus(m))
            n += len(_noter(m, bloques(pubs, posts, lu, entier))) - avant
        except Exception as e:                               # noqa: BLE001
            print(f"[post-rapport] {m} : blocages pas relus ({type(e).__name__}: {e})", flush=True)
    if n:
        print(f"[post-rapport] {n} nouveau(x) média(s) bloqué(s) par MYM", flush=True)
    return n


# En dessous, une campagne n'aurait presque plus rien a publier : on previent, on ne vide pas.
MIN_BOUCLE = 6


def _reprendre(mcp: pp.Mcp) -> None:
    """Relance les campagnes mises en pause par `retirer`. La pause est notee
    AVANT d'etre demandee : un redemarrage du site au milieu laissait sinon la
    model sans aucun post, sans que personne le voie."""
    for cle, ident in list((charger().get("_pause") or {}).items()):
        pp._lire(mcp, "set_publication_campaign_active", {"creator_id": ident, "campaign_id": int(cle), "active": True})
        _pause(cle, None)


def _pause(cle: str, ident: Any) -> None:
    with _VERROU:
        d = charger()
        P = d.setdefault("_pause", {})
        if ident is None:
            P.pop(cle, None)
        else:
            P[cle] = ident
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")


def retirer(mcp: pp.Mcp) -> int:
    """Sort des campagnes actives (feed et stories) les medias bloques par MYM."""
    n = 0
    try:
        _reprendre(mcp)
    except Exception as e:                                   # noqa: BLE001
        print(f"[post-rapport] campagne pas relancée, je réessaie au prochain tour ({e})", flush=True)
        return 0
    for m, x in pp.MODELES.items():
        try:
            vises = set(connus(m)) - set((pp.charger().get(m) or {}).get("remis") or [])
            if not vises:
                continue
            i = x["id"]
            for genre in ("feed", "story"):
                for c in pp._lire(mcp, "list_publication_campaigns", {"creator_id": i, "type": genre}).get("campaigns") or []:
                    if c.get("active"):
                        n += _nettoyer(mcp, m, i, genre, c["id"], vises)
        except Exception as e:                               # noqa: BLE001
            print(f"[post-rapport] {m} : médias bloqués pas retirés ({type(e).__name__}: {e})", flush=True)
    return n


def _nettoyer(mcp: pp.Mcp, m: str, i: int, genre: str, camp: int, vises: set) -> int:
    d = pp._lire(mcp, "get_publication_campaign", {"creator_id": i, "campaign_id": camp, "rotation_limit": 500})
    la = [str(z["media_id"]) for z in ((d.get("campaign") or d).get("rotation") or {}).get("items") or [] if not z.get("retired")]
    L = [z for z in la if z in vises]
    if not L:
        return 0
    if len(la) - len(L) < MIN_BOUCLE:
        print(f"[post-rapport] {m} campagne {camp} : {len(L)} bloqué(s) laissé(s), il ne resterait que {len(la) - len(L)} média(s)", flush=True)
        return 0
    jour = dt.date.today()
    prevus = pp._lire(mcp, "get_publication_calendar", {"creator_id": i, "from": str(jour), "to": str(jour + dt.timedelta(days=8)),
                                                        "type": genre, "status": "scheduled"}).get("publications") or []
    # Les posts deja prevus gardent leur media : seule une pause puis une reprise les reecrit.
    pause = any((p.get("campaign") or {}).get("id") == camp and str((p.get("media") or {}).get("media_id")) in vises for p in prevus)
    if pause:
        _pause(str(camp), i)
    try:
        if pause:
            pp._lire(mcp, "set_publication_campaign_active", {"creator_id": i, "campaign_id": camp, "active": False})
        pp._lire(mcp, "update_publication_campaign_media", {"creator_id": i, "campaign_id": camp, "remove": [int(z) for z in L]})
    finally:
        if pause:
            _reprendre(mcp)
    pp._cache.pop(m, None)
    print(f"[post-rapport] {m} campagne {camp} : {len(L)} média(s) bloqué(s) retiré(s) de MyPuls", flush=True)
    return len(L)


_DEMARRE: List[bool] = []


def demarrer(mcp: pp.Mcp) -> bool:
    """La boucle de lecture, sur la machine de production seulement."""
    with _VERROU:
        if _DEMARRE:
            return False
        _DEMARRE.append(True)

    def boucle():
        time.sleep(420)                 # laisser le site et les autres releves se lever
        while True:
            relever(mcp)
            retirer(mcp)
            time.sleep(PERIODE_S)

    threading.Thread(target=boucle, daemon=True, name="post-rapport").start()
    print("[post-rapport] blocages MYM : armé (toutes les 6 h)", flush=True)
    return True


def classer(mesures: Dict[str, List[int]]) -> Dict[str, Any]:
    """Ce qui marche et ce qui ne marche pas, en likes par post."""
    M = {k: v for k, v in mesures.items() if v[0] >= MIN_POSTS}
    n = sum(v[0] for v in M.values())
    moy = sum(v[0] * v[1] for v in M.values()) / n if n else 0
    r = {"moyenne": round(moy), "mesures": len(M), "peu": moy < MIN_LIKES, "bons": [], "faibles": []}
    if not r["peu"]:
        L = sorted(M, key=lambda k: -M[k][1])
        r["bons"] = [k for k in L if M[k][1] >= BON * moy][:MAX]
        r["faibles"] = [k for k in reversed(L) if M[k][1] <= FAIBLE * moy][:MAX]
    return r


def rapport(modele: str, mcp: pp.Mcp) -> Dict[str, Any]:
    i = pp.MODELES[modele]["id"]

    def lire():
        with ThreadPoolExecutor(3) as t:
            fp = t.submit(_publies, modele, mcp)
            ff, fb = t.submit(_feed, mcp, i), t.submit(pp.base, modele, mcp)
            pubs, (posts, lu, entier), b = fp.result(), ff.result(), fb.result()
        M = _noter(modele, bloques(pubs, posts, lu, entier))
        c = classer({k: v for k, v in b["mesures"].items() if k not in M})
        L = sorted(M, key=lambda k: (-len(M[k]["fois"]), k))
        ids = list(dict.fromkeys(L + c["bons"] + c["faibles"]))

        def image(k):
            try:
                m = pp._lire(mcp, "get_media", {"creator_id": i, "media_id": k}).get("media") or {}
                return k, [m.get("type") == "video", m.get("thumb_url") or ""]
            except ValueError as e:                    # media efface de MyPuls : la ligne reste, sans image
                print(f"[post-rapport] {modele} media {k} : {e}", flush=True)
                return k, [False, ""]
        with ThreadPoolExecutor(8) as t:
            images = dict(t.map(image, ids))
        refus: Dict[str, int] = {}
        for x in pubs:
            if x.get("status") == "error":
                e = str(x.get("error") or "raison inconnue")
                e = "limite de 5 posts publics par jour atteinte" if "limit of 5 public" in e else e[:140]
                refus[e] = refus.get(e, 0) + 1
        boucle = set(b["rotation"]) - set(b["repos"])
        return {**c, "limites": [{"id": k, "n": len(M[k]["fois"]), "le": M[k]["le"], "x": bool(M[k].get("x")), "la": k in boucle} for k in L],
                "likes": {k: b["mesures"][k][:2] for k in c["bons"] + c["faibles"]}, "medias": images,
                "refus": sorted(refus.items(), key=lambda z: -z[1]), "posts": sum(x.get("status") == "published" for x in pubs),
                "jours": JOURS, "lu": lu, "active": b["campagne"]["active"]}
    return pp._garder((modele, "rapport"), lire)
