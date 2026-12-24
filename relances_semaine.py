# -*- coding: utf-8 -*-
"""La semaine de messages de masse d'une model (youl4b.com/push-planning).

Demande du 23/12/2026, sur Julia seulement (« le compte il est pas très
important et je peux faire quelques testings ») :
  - voir les messages de masse du jour, lus dans MyPuls ;
  - generer une semaine d'essai, une analyse signale ce qui est bizarre ;
  - demander un changement en une phrase (« mercredi 22h, je suis pas fan »).

RIEN N'EST ENVOYE NI PROGRAMME dans MyPuls : ce fichier n'y fait que lire.
Fichier : data/relances_semaines.json.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

import relances_site as rs
import safe_json

FICHIER = Path("data") / "relances_semaines.json"
PARIS = ZoneInfo("Europe/Paris")
# Julia seule au debut ; toutes le 24/12/2026 (« pourquoi à gauche il n'y a pas
# les Emma, les Alicia, etc. »). La cle est « <photo>-<plateforme> ». Lia, sur
# le marche US, n'y est pas.
MODELES: Dict[str, Dict[str, Any]] = {
    f"{nom.lower()}-{p.lower()}": {"nom": nom, "plateforme": p, "id": i}
    for nom, p, i in (("Alicia", "MYM", 2896), ("Emma", "MYM", 1733), ("Lola", "OF", 3673), ("Lola", "MYM", 1116),
                      ("Amelia", "OF", 3106), ("Amelia", "MYM", 769), ("Julia", "OF", 3109), ("Julia", "MYM", 679),
                      ("Sarah", "MYM", 1469))
}
N_MAX = 8                       # par jour
LOT = 56                        # messages ecrits dans une seule reponse
J_MAX, LOIN = 14, 60            # jours generes d'un coup, et jusqu'ou en avance
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
_CACHE_S = 300
_cache: Dict[Any, Any] = {}


def jour_lisible(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def hm(h: int) -> str:
    return f"{h // 60 % 24:02d}:{h % 60:02d}"


def moment_de(h: int) -> str:
    h %= 1440
    return "matin" if 360 <= h < 660 else "midi" if 660 <= h < 840 else "aprem" if 840 <= h < 1080 \
        else "soir" if 1080 <= h < 1320 else "nuit"


# ───────────────────────── MyPuls, en lecture ─────────────────────────

def bornes(mois: str) -> tuple:
    """Du premier lundi au dernier dimanche que le calendrier du mois montre."""
    debut = date.fromisoformat(mois + "-01")
    fin = (debut + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return debut - timedelta(days=debut.weekday()), fin + timedelta(days=6 - fin.weekday())


def envoyes(modele: str, mcp: Callable[[str, Dict[str, Any]], Dict[str, Any]], mois: str = "") -> Dict[str, Any]:
    """Les messages de masse partis dans le mois. L'API MyPuls ne montre que ce
    qui est PARTI ; ce qui est programme se lit dans relances_equipe."""
    auj = datetime.now(PARIS).date()
    mois = mois if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(mois or "")) else auj.isoformat()[:7]
    vu = _cache.get((modele, mois))
    if vu and time.time() - vu["t"] < _CACHE_S:
        return vu["r"]
    du, au = bornes(mois)
    au = min(au, auj)
    # OnlyFans : un envoi MyPuls revient parfois aussi dans la liste native
    uniques: Dict[Any, Dict[str, Any]] = {}
    complet = True
    # Semaine par semaine : la liste native s'arrete a 50 et ignore « offset »
    # (vu le 24/12/2026, le debut du mois manquait sans un mot).
    while du <= au:
        fin = min(du + timedelta(days=6), au)
        d = mcp("list_mass_messages", {"creator_id": MODELES[modele]["id"], "limit": 50,
                                       "from": du.isoformat(), "to": fin.isoformat()})
        if d.get("erreur"):
            return {"erreur": "MyPuls ne répond pas : " + str(d["erreur"])[:150]}
        A, B = d.get("campaigns") or [], d.get("native_mass_dms") or []
        complet = complet and max(len(A), len(B)) < 50
        for e in [_envoi(c.get("sent_at"), c.get("content"), (c.get("recipients") or {}).get("delivered"), None,
                         c.get("sent_by"), c.get("price"), c.get("insights"), c.get("message_id")) for c in A] \
                + [_envoi(c.get("sent_at"), c.get("text"), c.get("sent"), c.get("viewed"), "", c.get("price")) for c in B]:
            if e:
                uniques.setdefault((e["le"][:16], rs.norme(e["texte"])[:60]), e)
        du = fin + timedelta(days=1)
    r = {"mois": mois, "complet": complet, "envois": sorted(uniques.values(), key=lambda e: e["le"], reverse=True)}
    if not complet:
        print(f"[relances-semaine] {modele} {mois} : plus d'envois que lus ({len(uniques)})", flush=True)
    _cache[(modele, mois)] = {"t": time.time(), "r": r}
    return r


# MyPuls coupe les textes longs a 280 signes et finit par « … » : le lien d'un
# SFS disparait souvent. Aucune relance n'est aussi longue (24/12/2026).
_SFS = re.compile(r"https?|onlyfans|mym\.fans|@[a-z0-9_.]{3,}|abo(nnement)?s? (est )?(100 ?% )?gratuit|"
                  r"\bma (meilleure? )?(copine|pote|bff|amie)\b|\bson of\b", re.I)


def est_sfs(t: str) -> bool:
    return bool(_SFS.search(t)) or (len(t) > 200 and t.endswith(("…", "...")))


def _reponses(i: Any) -> Dict[str, Any]:
    """Fans qui ont repondu dans l'heure. MyPuls mesure 6 h apres l'envoi, puis
    jusqu'a 72 h ; ce nombre-la ne bouge plus et se compare d'un envoi a l'autre."""
    n = (((i or {}).get("latest") or {}).get("replies") or {}).get("within_1h")
    return {"rep": n} if n is not None else {"mesure": 1} if (i or {}).get("state") == "waiting" else {}


def _envoi(le: Any, texte: Any, recus: Any, vus: Any, par: Any, prix: Any, mesures: Any = None, mid: Any = 0) -> Optional[Dict[str, Any]]:
    try:
        d = datetime.fromisoformat(str(le)).astimezone(PARIS)
    except ValueError:
        print(f"[relances-semaine] date MyPuls illisible : {str(le)[:40]}", flush=True)
        return None
    t = re.sub(r"\s+", " ", html.unescape(str(texte or "")).replace("\ufffd", "")).strip()
    return {"le": d.isoformat(), "texte": t, "recus": int(recus or 0), "vus": vus, "par": str(par or ""),
            "prix": prix or 0, "sfs": est_sfs(t), "mid": mid or 0, **_reponses(mesures)}


# ───────────────────────── les photos (OnlyFans) ─────────────────────────
# « sur OF, en dehors de ces messages-là, mettre aussi deux photos : une vers
# 20h, 21h et une la nuit à 1h, 2h » (24/12/2026). En plus des messages du
# jour, prises dans le dossier PUSH du compte.
PHOTOS = {"soir": ("Le soir, 20h-22h", 1200, 1310), "nuit": ("La nuit, 1h-2h", 1500, 1565)}


def photos_voulues(modele: str) -> List[str]:
    if MODELES[modele]["plateforme"] != "OF":
        return []
    L = (charger().get("_photos") or {}).get(modele)
    return [k for k in PHOTOS if not isinstance(L, list) or k in L]


def regler_photos(modele: str, L: Any) -> Dict[str, Any]:
    if MODELES[modele]["plateforme"] != "OF" or not isinstance(L, list) or any(k not in PHOTOS for k in L):
        raise ValueError("Réglage illisible.")
    with rs._VERROU:
        d = charger()
        d["_photos"] = {**(d.get("_photos") or {}), modele: L}
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
    return {"ok": True}


def photos(modele: str, mcp: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    """[id, vignette] du dossier PUSH. Les scripts, payants, n'y sont jamais.

    Sur MYM, une relance part par le « Mass DM » de MyPuls : toujours gratuite,
    « on peut mettre une photo si on veut » (24/12/2026). Quatre comptes MYM
    n'ont pas de dossier PUSH : leurs photos du feed, deja publiques."""
    import post_planning as pp
    i = MODELES[modele]["id"]
    cols = pp._garder((i, "dossiers"), lambda: pp._lire(mcp, "list_media_collections", {"creator_id": i}).get("collections") or [])
    for g in ("push", "feed") if MODELES[modele]["plateforme"] == "MYM" else ("push",):
        D = [c for c in cols if pp.groupe(str(c.get("name") or "")) == g]
        L = {m[0]: m[2] for c in D for m in pp.medias(i, str(c["id"]), mcp) if not m[1]}
        if L:
            return {"photos": [list(x) for x in L.items()], "dossier": g}
    raise ValueError("Pas de photo dans le dossier PUSH de MyPuls pour ce compte.")


# ───────────────────────── la semaine ─────────────────────────

def charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, None)
    return d if isinstance(d, dict) else {}


def semaine(modele: str) -> Optional[Dict[str, Any]]:
    s = charger().get(modele)
    return s if isinstance(s, dict) and isinstance(s.get("lignes"), list) else None


def _modifier(modele: str, f: Callable[[Optional[Dict[str, Any]]], Any], libre: bool = False) -> Any:
    with rs._VERROU:
        d = charger()
        avant = {x["id"]: dict(x) for x in (d.get(modele) or {}).get("lignes", [])}
        s = _suivre(avant, f(d.get(modele)), libre)
        d[modele] = s
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
        return s


DEJA = "Ce message est déjà programmé dans MyPuls. Change-le là-bas, ou retire-le de MyPuls puis clique « Il n'y est plus » ici."


def _suivre(avant: Dict[str, Dict[str, Any]], s: Any, libre: bool) -> Any:
    """Passage oblige de toute modification : un message change perd son
    accord, et un message deja programme dans MyPuls ne bouge plus ici. Sans
    ca, la page montrerait autre chose que ce que les fans recoivent."""
    if not s:
        return s
    par = {x["id"]: x for x in s["lignes"]}
    for i, a in avant.items():
        x = par.get(i)
        meme = x is not None and all(a.get(c) == x.get(c) for c in ("t", "h", "jour", "ph"))
        if a.get("mp") and not meme and moment(a).timestamp() > time.time():
            raise ValueError(DEJA)
        if a.get("mp") and meme and not libre:
            x["mp"] = a["mp"]       # programme pendant que Claude ecrivait
        if x is not None and (not meme or x.get("avis")):
            x.pop("ok", None)
        if x is not None and not meme:
            x.pop("mid", None)
    return s


def _trier(L: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(L, key=lambda x: (x["jour"], x["h"]))


def _photo(s: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """L'etat d'avant, pour « Annuler ». Un seul pas en arriere."""
    return {k: v for k, v in s.items() if k != "avant"} if s else None


def _numerotes(L: List[Dict[str, Any]]) -> str:
    def photo(x):
        return "" if not x.get("ph") else f" (avec une photo : {x['ds']})" if x.get("ds") else " (avec une photo)"
    return "\n".join(f"{i}. {jour_lisible(x['jour'])}{' (nuit, après minuit)' if x['h'] >= 1440 else ''} {hm(x['h'])}{photo(x)} : {x['t'] or '(vide)'}" for i, x in enumerate(L, 1))


def _deja_partis(modele: str) -> List[str]:
    """Les relances des 7 derniers jours que la page a deja lues dans MyPuls,
    sans attendre un nouvel appel."""
    depuis = (datetime.now(PARIS) - timedelta(days=7)).isoformat()
    return list({e["texte"]: 1 for (m, _), v in list(_cache.items()) if m == modele
                 for e in v["r"]["envois"] if not e["sfs"] and e["le"] >= depuis})


def nombre(modele: str) -> int:
    """Messages par jour, regles dans la petite fenetre."""
    n = (charger().get("_nombre") or {}).get(modele)
    return n if isinstance(n, int) and 1 <= n <= N_MAX else 5


def regler_nombre(modele: str, n: Any) -> Dict[str, Any]:
    if not isinstance(n, int) or not 1 <= n <= N_MAX:
        raise ValueError("Nombre illisible.")
    with rs._VERROU:
        d = charger()
        d["_nombre"] = {**(d.get("_nombre") or {}), modele: n}
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
    return {"ok": True, "nombre": n}


def generer(modele: str, corps: Dict[str, Any], cle: str) -> Dict[str, Any]:
    """Ecrit les jours demandes, de 1 a 14 (« choisir pour combien de jours je
    veux générer », 24/12/2026). Les autres jours prepares ne bougent pas."""
    demain = datetime.now(PARIS).date() + timedelta(days=1)
    permis = {(demain + timedelta(days=i)).isoformat() for i in range(LOIN)}
    L = []
    for x in (corps.get("lignes") or [])[:J_MAX * (N_MAX + len(PHOTOS))] if isinstance(corps.get("lignes"), list) else []:
        try:
            j, k, h, ph = str(x["jour"]), str(x["k"]), int(x["h"]), int(x.get("ph") or 0)
        except (TypeError, KeyError, ValueError):
            return {"erreur": "Demande illisible."}
        if j not in permis or k not in rs.MOMENTS or not 0 <= h < 2880:
            return {"erreur": "La page date d'hier : recharge-la."}
        L.append({"id": secrets.token_hex(5), "jour": j, "k": k, "h": h, "t": "", "avis": "", **({"ph": str(ph)} if ph else {})})
    L = _trier(L)
    faits = {x["jour"] for x in L}
    if not L or len(faits) > J_MAX:
        return {"erreur": "Demande illisible."}
    # ce qui reste prepare autour compte aussi : sinon les memes idees reviennent
    evite = _deja_partis(modele) + [x["t"] for x in (semaine(modele) or {}).get("lignes", []) if x["t"] and x["jour"] not in faits]

    def ecrire(G):
        """Par lots, l'un apres l'autre : le suivant evite ce que le premier a dit."""
        deja = list(evite)
        for i in range(0, len(G), LOT):
            r = _ecrire(modele, G[i:i + LOT], deja[-120:], cle)
            if r.get("erreur"):
                return r
            deja += [x["t"] for x in G[i:i + LOT] if x["t"]]
        return {}
    # les photos a part et en meme temps : la reponse reste assez courte
    with ThreadPoolExecutor(2) as t:
        for r in list(t.map(ecrire, [g for g in ([x for x in L if not x.get("ph")], [x for x in L if x.get("ph")]) if g])):
            if r.get("erreur"):
                return r

    def f(s):
        # Un jour deja programme dans MyPuls reste comme il est, comme ceux
        # qu'on n'a pas demandes. Les jours passes sortent : ils sont dans les
        # envoyes.
        V = [x for x in (s or {}).get("lignes", []) if x["jour"] >= datetime.now(PARIS).date().isoformat() or moment(x).timestamp() > time.time()]
        # les push photo ont leur propre bouton : ils ne bougent pas ici
        pris = {x["jour"] for x in V if x.get("mp") and not x.get("dp")}
        if faits <= pris:
            raise ValueError("Ce jour est déjà programmé dans MyPuls." if len(faits) == 1 else "Ces jours sont déjà programmés dans MyPuls.")
        return {"genere": int(time.time()), "lignes": _trier([x for x in V if x.get("dp") or x["jour"] in pris or x["jour"] not in faits]
                                                             + [x for x in L if x["jour"] not in pris]), "avant": _photo(s)}
    return {"ok": True, "semaine": _modifier(modele, f)}


_travaux: Dict[str, Dict[str, Any]] = {}
ATTENTE_S = 25


def lancer_semaine(modele: str, travail: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Une generation, a part : une semaine a deja pris 52 s en ligne (24/12/2026),
    et nginx coupe a 60. La page redemande « suite » jusqu'au resultat."""
    with rs._VERROU:
        w = _travaux.get(modele)
        if not (w and w["fil"].is_alive()):
            w = {"r": None}

            def faire(w=w):
                try:
                    w["r"] = travail()
                except ValueError as e:
                    w["r"] = {"erreur": str(e)}
                except Exception as e:                    # noqa: BLE001
                    print(f"[relances-semaine] {modele} : {type(e).__name__}: {e}", flush=True)
                    w["r"] = {"erreur": "Les messages n'ont pas pu être enregistrés. Réessaie."}
            w["fil"] = threading.Thread(target=faire, daemon=True)
            _travaux[modele] = w
            w["fil"].start()
    return suite(modele)


def suite(modele: str) -> Dict[str, Any]:
    w = _travaux.get(modele)
    if not w:
        return {"erreur": "Le site a redémarré pendant l'écriture. Clique encore."}
    w["fil"].join(ATTENTE_S)
    return w["r"] or {"en_cours": True}


_VARIER = """
C'est une suite de plusieurs jours pour les mêmes abonnés. Varie vraiment les idées : pas deux fois le même jeu (sage ou pas, deviner, surprise, tenue, au lit, pas sommeil) à moins de deux jours d'écart, et ne commence pas chaque matin par « coucou » ou « bien dormi ». Le jour compte (week-end, Noël, nouvel an) mais n'en parle que rarement.
"""


_PHOTO = """
Chaque message part avec une photo d'elle, gratuite et déjà visible. Parle-lui en te servant de la photo (elle te plaît, je viens de la prendre, dis-moi ce que t'en penses), mais ne décris jamais la tenue ni le lieu : tu ne vois pas la photo.
"""


def _ecrire(modele: str, L: List[Dict[str, Any]], evite: List[str], cle: str) -> Dict[str, Any]:
    """Ecrit le texte des lignes donnees. Rien n'est change si ca echoue."""
    if all(x.get("ds") for x in L):
        import relances_photos as rp
        return rp.ecrire(L, evite[-100:], cle)
    r = rs.lancer("relances", [(x["k"], x["h"]) for x in L], evite, cle,
                  jours=[jour_lisible(x["jour"]) for x in L], plus=(_VARIER if len(L) > 12 else "") + (_PHOTO if all(x.get("ph") for x in L) else ""))
    if r.get("erreur"):
        return r
    for x, t in zip(L, r["textes"]):
        x.update(t=t, avis="", vu=False, tp=bool(x.get("ph")))      # tp : ecrit pour une photo
    return r


# ───────────────────────── l'analyse ─────────────────────────

SANS_PHOTO = "écrit pour une photo qui n'y est plus"
_MATIN = re.compile(r"\bce matin\b|bien dormi|bonjour", re.I)
_REVEIL = re.compile(r"r[ée]veill[ée]e?\b", re.I)          # la nuit, « encore réveillé ? » est normal
_MIDI = re.compile(r"\bmidi\b|d[ée]jeuner|pause d[ée]j", re.I)


def _nu(t: str) -> str:
    return re.sub(r"[^\w ]", "", rs.norme(t)).strip()


def controles(L: List[Dict[str, Any]], partis: List[str]) -> Dict[str, str]:
    """Ce qui se verifie sans Claude : vide, trop long, mauvais moment, doublon."""
    out: Dict[str, str] = {}
    nus = [_nu(p) for p in partis if len(_nu(p)) > 8]
    for i, x in enumerate(L):
        t, n = x["t"], _nu(x["t"])
        # un push photo peut reprendre sa petite phrase au bout de trois jours
        double = next((y for y in L[:i] if n and not (x.get("dp") and y.get("dp") and abs((moment(x) - moment(y)).days) >= 3) and difflib.SequenceMatcher(None, n, _nu(y["t"])).ratio() > .82), None)
        if not t.strip():
            out[x["id"]] = "pas écrit"
        elif x.get("tp") and not x.get("ph"):
            out[x["id"]] = SANS_PHOTO
        elif len(t) > 180:
            out[x["id"]] = "trop long"
        elif x["k"] in ("aprem", "soir", "nuit") and (_MATIN.search(t) or x["k"] != "nuit" and _REVEIL.search(t)):
            out[x["id"]] = "parle du matin"
        elif x["k"] != "midi" and _MIDI.search(t):
            out[x["id"]] = "parle de midi"
        elif double:
            out[x["id"]] = f"presque pareil que {jour_lisible(double['jour'])} {hm(double['h'])}"
        elif any(difflib.SequenceMatcher(None, n, p).ratio() > .85 for p in nus):
            out[x["id"]] = "déjà envoyé cette semaine sur MyPuls"
    return out


_RELECTEUR = """Tu relis des messages privés de relance avant leur envoi à tous les abonnés d'une créatrice de contenu pour adultes (tous majeurs). Tu signales seulement ce qu'un responsable trouverait vraiment bizarre :
- une phrase qui sonne faux en français parlé, ou qu'on ne comprend pas ;
- un message qui ne colle pas à son heure ou à son jour ;
- un message qui suppose un échange passé, une rencontre, un appel ou une promesse impossible à tenir pour des milliers de gens ;
- un message trop cru, insistant ou désagréable ;
- la même idée, presque dans les mêmes mots, qu'un autre message à moins de deux jours.
Un message avec une photo est fait pour elle : il dit sa tenue ou son lieu, puis pose une toute petite question ; la nuit, il dit surtout au fan qu'il est encore debout, avec ou sans la tenue. C'est voulu, même si la question revient souvent ; signale-le seulement s'il ne colle pas à sa photo ou à son heure.
Le ton normal est court, joueur, sans majuscule ni ponctuation soignée : ce n'est pas un défaut. La plupart des messages sont bons, n'en signale aucun pour remplir."""


def analyser(modele: str, cle: str) -> Dict[str, Any]:
    s = semaine(modele)
    if not s or not s["lignes"]:
        return {"erreur": "Génère d'abord des messages."}
    L = s["lignes"]
    avis = controles(L, _deja_partis(modele))
    rep, err = rs.appel_compte(cle, _RELECTEUR, f"""Les messages préparés :
<messages>
{_numerotes(L)}
</messages>

Réponds avec une ligne par message bizarre, au format : numéro|raison en huit mots au plus, simple et précise. Dans la raison, désigne un autre message par son jour et son heure, jamais par son numéro. Si tout est bon, réponds seulement : RIEN""")
    for m in re.finditer(r"^\s*(\d+)\s*\|\s*(.+?)\s*$", rep, re.M):
        if 1 <= int(m[1]) <= len(L):
            avis.setdefault(L[int(m[1]) - 1]["id"], m[2][:120])
    textes = {x["id"]: x["t"] for x in L}

    def f(s):
        for x in s["lignes"]:
            # une ligne changee pendant l'analyse garde son etat
            if x["t"] == textes.get(x["id"]):
                x["avis"] = "" if (x.get("vu") or x.get("ok") or x.get("mp")) and x["t"].strip() else avis.get(x["id"], "")
        s["analyse"] = int(time.time())
        return s
    s = _modifier(modele, f)
    # Claude en panne : les verifications simples sont quand meme posees
    return {"ok": True, "semaine": s, **({"note": err + " Seules les vérifications simples sont faites."} if err else {})}


# ───────────────────────── les changements ─────────────────────────

def refaire(modele: str, ident: str, cle: str) -> Dict[str, Any]:
    s = semaine(modele)
    x = next((dict(x) for x in s["lignes"] if x["id"] == ident), None) if s else None
    if not x:
        return {"erreur": "Ce message n'existe plus : recharge la page."}
    evite = [y["t"] for y in s["lignes"] if y["t"]]
    r = _ecrire(modele, [x], evite, cle)
    if r.get("erreur"):
        return r

    def f(s):
        return {**s, "avant": _photo(s), "lignes": [x if y["id"] == ident else y for y in s["lignes"]]}
    return {"ok": True, "semaine": _modifier(modele, f)}


AUTRE_PHOTO = "le texte parle de l'ancienne photo"


def changer_photo(modele: str, ident: str, ph: Any, ds: str = "") -> Dict[str, Any]:
    """Mettre, changer ou retirer (vide) la photo d'un message. `ds` : ce
    qu'on y voit, pour ecrire un texte qui lui va."""
    ph = str(ph or "")
    if ph and not (ph.isdigit() and len(ph) < 20):
        raise ValueError("Photo illisible.")

    def f(s):
        x = next((x for x in (s or {}).get("lignes", []) if x["id"] == ident), None)
        if not x:
            raise ValueError("Ce message n'existe plus : recharge la page.")
        x.pop("ds", None)
        if ph:
            if ds and x.get("tp") and x.get("ph") not in (None, ph):
                x.update(avis=AUTRE_PHOTO, vu=False)
            elif x.get("avis") == SANS_PHOTO:
                x["avis"] = ""
            x.update(ph=ph, **({"ds": ds} if ds else {}))
        else:
            for c in ("ph", "dp"):
                x.pop(c, None)
            if x.get("tp"):
                x.update(avis=SANS_PHOTO, vu=False)
        return s
    return {"ok": True, "semaine": _modifier(modele, f)}


def ecrire_texte(modele: str, ident: str, t: Any) -> Dict[str, Any]:
    def f(s):
        if not s:
            raise ValueError("Génère d'abord des messages.")
        for x in s["lignes"]:
            if x["id"] == ident:
                x.update(t=str(t or "").strip()[:500], avis="", vu=True, tp=False)
        return s
    return {"ok": True, "semaine": _modifier(modele, f)}


def valider(modele: str, ident: str) -> Dict[str, Any]:
    def f(s):
        for x in (s or {}).get("lignes", []):
            if x["id"] == ident:
                x.update(avis="", vu=True)
        return s
    return {"ok": True, "semaine": _modifier(modele, f)}


def annuler(modele: str) -> Dict[str, Any]:
    def f(s):
        if not s or not s.get("avant"):
            raise ValueError("Rien à annuler.")
        return s["avant"]           # refuse par _suivre si un message est programme
    return {"ok": True, "semaine": _modifier(modele, f)}


def demander(modele: str, texte: Any, cle: str, jour: str = "") -> Dict[str, Any]:
    """Une phrase du responsable -> les messages concernes, et eux seuls."""
    s = semaine(modele)
    q = re.sub(r"\s+", " ", str(texte or "")).strip()[:500]
    if not s or not s["lignes"]:
        return {"erreur": "Génère d'abord des messages."}
    if not q:
        return {"erreur": "Écris ce que tu veux changer."}
    L = s["lignes"]
    auj = datetime.now(PARIS)
    jours = sorted({x["jour"] for x in L})
    vise = f"Le responsable regarde {jour_lisible(jour)} : une demande sans jour vise ce jour-là. " if jour in jours else ""
    rep, err = rs.appel_compte(cle, rs._ROLES["relances"], f"""Exemples donnés par l'agence, pour le ton :
<exemples>
{rs.blocs_exemples(rs.charger()["relances"]["exemples"])}
</exemples>
Emojis : seulement parmi {rs.emojis_connus(rs.charger()["relances"]["exemples"])}.

La semaine préparée ({", ".join(f"{jour_lisible(j)} = {j}" for j in jours)}) :
<messages>
{_numerotes(L)}
</messages>

On est {jour_lisible(auj.date().isoformat())}, {auj:%H:%M}. Demande du responsable :
<demande>
{q}
</demande>

Change seulement les messages que la demande vise. {vise}Une heure donnée à peu près vise le message le plus proche ce jour-là. S'il n'aime pas un message sans dire pourquoi, écris-en un avec une autre idée. Réponds seulement avec des lignes à ce format :
- pour changer le texte ou l'heure : numéro|HH:MM|message complet
- pour enlever : numéro|-|-
- pour ajouter : +|AAAA-MM-JJ|HH:MM|message
- si tu ne sais pas quel message est visé : ?|une question courte""")
    if err:
        return {"erreur": err}
    question = re.search(r"^\s*\?\s*\|\s*(.+)$", rep, re.M)
    neuf = {x["id"]: dict(x) for x in L}
    ids, touches, refuses = [x["id"] for x in L], [], 0
    for ligne in rep.splitlines():
        m = re.match(r"\s*(\d+)\s*\|\s*(-|\d{1,2}:\d{2})\s*\|\s*(.+?)\s*$", ligne)
        p = re.match(r"\s*\+\s*\|\s*(\d{4}-\d\d-\d\d)\s*\|\s*(\d{1,2}:\d{2})\s*\|\s*(.+?)\s*$", ligne)
        if m and 1 <= int(m[1]) <= len(L):
            i = ids[int(m[1]) - 1]
            if m[2] == "-":
                neuf.pop(i, None)
            elif i in neuf and rs.permis(m[3]):
                if (t := m[3][:500]) != neuf[i]["t"] or hm(neuf[i]["h"]) != m[2].zfill(5):
                    neuf[i].update(t=t, avis="", vu=False, **_heure(m[2], neuf[i]))
                else:
                    continue
            else:
                refuses += 1
                continue
            touches.append(i)
        elif p and p[1] in jours and len(neuf) < LOIN * (N_MAX + len(PHOTOS)):
            if not rs.permis(p[3]):
                refuses += 1
                continue
            x = {"id": secrets.token_hex(5), "jour": p[1], "t": p[3][:500], "avis": "", **_heure(p[2], {})}
            neuf[x["id"]] = x
            touches.append(x["id"])
    if not touches:
        return {"erreur": question[1][:200] if question else "Le nouveau message n'était pas permis, rien n'a changé." if refuses
                else "Je n'ai pas compris quel message changer. Donne le jour et l'heure."}
    avant = {x["id"]: x["t"] for x in L}

    def f(s):
        if {x["id"]: x["t"] for x in s["lignes"]} != avant:
            raise ValueError("Les messages ont changé entre-temps : redemande.")
        return {**s, "avant": _photo(s), "lignes": _trier(list(neuf.values()))}
    return {"ok": True, "semaine": _modifier(modele, f), "touches": touches}


def _heure(txt: str, x: Dict[str, Any]) -> Dict[str, Any]:
    h, m = (int(v) for v in txt.split(":"))
    h = min(h, 23) * 60 + min(m, 59)
    if x and h == x["h"] % 1440:
        return {"h": x["h"], "k": x["k"]}
    # la nuit deborde sur le lendemain : 01:15 se range apres 23:00
    return {"h": h + 1440 if h < 360 else h, "k": moment_de(h)}


# ───────────────────────── programmer dans MyPuls ─────────────────────────
# Ici : QUOI partir, et ce qui est parti. relances_mypuls parle a MyPuls : il
# demande un message a la fois (prendre), puis dit ce qu'il est devenu
# (fait / rate).
# MYM seulement : sur OnlyFans, MyPuls envoie tout de suite, sans date.
MARGE_S = 600                   # MyPuls refuse une date a moins d'une minute
_PAS_DE_MASSE = re.compile(r"\b(pas|non|no)\b.{0,6}\bmass", re.I)


def moment(x: Dict[str, Any]) -> datetime:
    """L'instant reel : 25:20 le 24, c'est 01:20 le 25, heure de Paris."""
    j = date.fromisoformat(x["jour"]) + timedelta(days=x["h"] // 1440)
    return datetime(j.year, j.month, j.day, x["h"] % 1440 // 60, x["h"] % 60, tzinfo=PARIS)


def titres(L: List[Dict[str, Any]]) -> Dict[str, str]:
    """« Relance 24 décembre · 2h46 · 1 sur 7 », comme demande : le rang est
    celui du vrai jour d'envoi."""
    jours: Dict[Any, List[Any]] = {}
    for x in L:
        jours.setdefault((moment(x).date(), "Push photo" if x.get("dp") else "Relance"), []).append(x)
    return {x["id"]: f"{q} {j.day} {MOIS[j.month - 1]} · {moment(x).hour}h{moment(x):%M} · {n} sur {len(X)}"
            for (j, q), X in jours.items() for n, x in enumerate(sorted(X, key=moment), 1)}


def _bloque(modele: str, x: Dict[str, Any]) -> str:
    """Pourquoi ce message ne peut pas etre programme ; vide = il peut."""
    if MODELES[modele]["plateforme"] != "MYM":
        return "sur OnlyFans, MyPuls ne programme pas"
    if x.get("mp"):
        return "déjà programmé"
    if moment(x).timestamp() < time.time() + MARGE_S:
        return "heure passée"
    if not x["t"].strip() or x.get("avis"):
        return "à revoir"
    if not rs.permis(x["t"]):
        return "texte pas permis"
    return ""


def _vue(x: Dict[str, Any]) -> str:
    """Ce que la fenetre montrait : le texte, l'heure et la photo."""
    return hashlib.sha1(f"{x['jour']}|{x['h']}|{x['t']}|{x.get('ph') or ''}".encode()).hexdigest()[:12]


def accorder(modele: str, vus: Dict[str, str]) -> None:
    """Valider et programmer, un seul geste (« si je valide ici, ça vienne aussi
    sur MyPuls », 24/12/2026). `vus` : ce que la fenetre montrait. Un message
    change depuis, dans un autre onglet, n'est pas valide : il n'a pas ete lu."""
    if MODELES[modele]["plateforme"] != "MYM":
        raise ValueError("Sur OnlyFans, MyPuls ne sait pas programmer un message : il partirait tout de suite.")

    def f(s):
        for x in (s or {}).get("lignes", []):
            if x["id"] in vus and not x.get("mp"):
                x.pop("ok", None)
                if vus[x["id"]] == _vue(x) and not _bloque(modele, x):
                    x["ok"] = True
        return s or {}
    _modifier(modele, f)


def groupes(modele: str) -> Dict[str, Any]:
    g = (charger().get("_groupes") or {}).get(modele)
    return g if isinstance(g, dict) else {}


def regler_groupes(modele: str, j: Dict[str, Any]) -> Dict[str, Any]:
    """« Affiner » : a qui se limiter, qui exclure. Retenu pour chaque compte."""
    L = {}
    for c in ("limiter", "exclure"):
        v = j.get(c)
        if not isinstance(v, list) or len(v) > 200 or any(not isinstance(i, int) or i <= 0 for i in v):
            raise ValueError("Groupes illisibles.")
        L[c] = sorted(set(v))
    if set(L["limiter"]) & set(L["exclure"]):
        raise ValueError("Un groupe ne peut pas être à la fois gardé et exclu.")
    with rs._VERROU:
        d = charger()
        d["_groupes"] = {**(d.get("_groupes") or {}), modele: L}
        if not safe_json.write(FICHIER, d):
            raise OSError("fichier non écrit")
    return {"ok": True, **L}


def a_programmer(modele: str, noms: Any = None, jour: str = "") -> Dict[str, Any]:
    """Ce que la fenetre montre avant de programmer : tout, ou une journee."""
    L = (semaine(modele) or {}).get("lignes", [])
    T = titres(L)
    L = [x for x in L if not jour or x["jour"] == jour]
    prets = sorted((x for x in L if not _bloque(modele, x)), key=moment)
    cotes: Dict[str, int] = {}
    for x in L:
        if x not in prets and not x.get("mp"):
            p = _bloque(modele, x)
            cotes[p] = cotes.get(p, 0) + 1
    g = groupes(modele)
    if not g:
        # Premiere fois : ses groupes « Non Masse DM » disent deja non.
        g = {"limiter": [], "exclure": [n["id"] for n in noms if isinstance(n, dict) and isinstance(n.get("id"), int)
                                        and _PAS_DE_MASSE.search(str(n.get("name") or ""))] if isinstance(noms, list) else []}
    return {"ok": True, "nom": MODELES[modele]["nom"], "groupes": g, "cotes": cotes,
            "programmes": sum((x.get("mp") or {}).get("etat") == "programme" for x in L),
            "incertains": sum((x.get("mp") or {}).get("etat") == "encours" for x in L),
            "messages": [{"id": x["id"], "titre": T[x["id"]], "texte": x["t"], "ts": int(moment(x).timestamp()), "vu": _vue(x), "ph": x.get("ph") or ""} for x in prets]}


def prendre(modele: str, ident: str) -> Dict[str, Any]:
    """Reserve UN message, juste avant de l'ecrire dans MyPuls. Deux onglets,
    ou deux clics, ne peuvent pas programmer deux fois le meme."""
    vu: Dict[str, Any] = {}

    def f(s):
        x = next((x for x in (s or {}).get("lignes", []) if x["id"] == ident), None)
        if not x:
            raise ValueError("Ce message n'existe plus.")
        p = _bloque(modele, x) or ("" if x.get("ok") else "changé depuis que tu l'as lu")
        if p:
            raise ValueError("Message laissé de côté : " + p + ".")
        x["mp"] = {"etat": "encours", "le": int(time.time())}
        vu.update(titre=titres(s["lignes"])[ident], texte=x["t"], ts=int(moment(x).timestamp()), mid=x.get("mid") or 0, ph=x.get("ph") or "")
        s.pop("avant", None)
        return s
    _modifier(modele, f)
    return {"ok": True, **vu}


def resultat(modele: str, ident: str, etat: str, mid: Any = 0) -> Dict[str, Any]:
    """« fait » : programme. « rate » : MyPuls a dit non, on peut reessayer.
    Sans reponse, rien n'est dit : le message reste « encours », a verifier."""
    mid = mid if isinstance(mid, int) and mid > 0 else 0
    ph = ""

    def f(s):
        nonlocal ph
        x = next((x for x in (s or {}).get("lignes", []) if x["id"] == ident), None)
        if not x or not x.get("mp"):
            raise ValueError("Ce message n'était pas en cours.")
        if etat == "fait":
            x["mp"] = {"etat": "programme", "le": int(time.time()), "mid": mid}
            ph = x.get("ph") or ""
        elif x["mp"]["etat"] == "encours":
            x.pop("mp")
            if mid:
                x["mid"] = mid      # deja cree dans MyPuls : le reprendre, pas en refaire un
        return s
    _modifier(modele, f, libre=True)
    if mid:
        _retenir(modele, mid, ph)
    return {"ok": True}


def _retenir(modele: str, mid: int, ph: str = "") -> None:
    """Les numeros de nos messages dans MyPuls : une ligne passee sort de la
    semaine, et il faut encore savoir qu'elle n'etait pas de l'equipe."""
    with rs._VERROU:
        d = charger()
        M = d.setdefault("_mids", {})
        M[modele] = ([i for i in M.get(modele) or [] if i != mid] + [mid])[-600:]
        if ph:                      # pour savoir plus tard quelles photos font repondre
            P = d.setdefault("_phs", {})
            P[modele] = dict([*(P.get(modele) or {}).items(), (str(mid), ph)][-600:])
        if not safe_json.write(FICHIER, d):
            print(f"[relances-semaine] {modele} : numero de message pas garde", flush=True)


def mes_envois(modele: str) -> set:
    d = charger()
    return set((d.get("_mids") or {}).get(modele) or []) \
        | {i for x in (d.get(modele) or {}).get("lignes", []) for i in (x.get("mid"), (x.get("mp") or {}).get("mid")) if i}


def liberer(modele: str, ident: str) -> Dict[str, Any]:
    """« Il n'y est plus » : retire de MyPuls a la main, on reprend la main ici."""
    def f(s):
        for x in (s or {}).get("lignes", []):
            if x["id"] == ident:
                for c in ("mp", "mid", "ok"):
                    x.pop(c, None)
        return s
    return {"ok": True, "semaine": _modifier(modele, f, libre=True)}
