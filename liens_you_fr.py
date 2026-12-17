# -*- coding: utf-8 -*-
"""Pages « liens de suivi » des VA de You FR, une par model.

POURQUOI (propriétaire, 23/11/2026, devant la page JESSY LE RETOUR
/infloww/liens?c=emy) : « un lien exprès pour Alicia, … Emma, Lola, Julia,
un pour toutes les models du marché français, et un pour Lia, mais
uniquement pour les personnes qui sont dans le serveur You FR », puis
« uniquement pour eux stp vas-y », avec le logo MYM : les subs MYM comptent.

POURQUOI UN MODULE À PART, et pas une copie de infloww_liens (profil())
    infloww_liens ne sait compter que des liens OnlyFans « /c123 » d'UNE
    créatrice ; Alicia, Emma et Sarah ne sont que sur MYM, et chaque lien
    JB porte deux trackings (OF + MYM). Ici, un VA = ses liens GetMySocial
    de la model, et ses subs = ceux de SES trackings MyPuls, rattachés par
    l'adresse exacte (jamais par le nom : « Amelia_JB_1 » n'identifie rien).

QUI EST SUR LA PAGE
    Les VA de You FR = ceux du registre des liens JB (data/liens_jb_fr.json,
    liens_jb_fr : chaque membre de You FR avec un rôle de model reçoit les
    quatre). Pour Amelia, Emma, Lola, Alicia : leur lien JB. Julia et Sarah
    n'ont pas de lien JB : les liens Va IG (data/liens_va_fr.json) de ces
    mêmes VA, et eux seuls. Lia : les trackings MyPuls de Lia dont le nom
    porte le pseudo d'un VA de You FR (« Instagram FR @fahnih_37050 »).

AUCUN MONTANT : la page s'ouvre avec la clé des VA (pas de montants chez
les VA) ; ni revenu, ni gain, ni paie.

Ne lève jamais vers la route : une panne s'affiche SUR la page.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
JB_FICHIER = DATA_DIR / "liens_jb_fr.json"
FR_FICHIER = DATA_DIR / "liens_va_fr.json"
#: Les liens posés À LA MAIN sur la page (propriétaire, 23/11/2026 : « je
#: peux avoir aussi un truc où je mets les liens carrément ») : un lien
#: GetMySocial et/ou des trackings OF/MYM, pour un VA et une model. Comptés
#: rôle ou pas : celui qui les pose a choisi.
MANUELS_FICHIER = DATA_DIR / "liens_you_fr_manuels.json"
PARIS = ZoneInfo("Europe/Paris")

#: Les pages : clé de l'adresse (?c=) -> nom, créatrices MyPuls (OF, MYM),
#: d'où viennent ses VA. Ids MyPuls = liens_fr.MODELS (Lia : 3992).
PAGES: Dict[str, Dict[str, Any]] = {
    "amelia": {"nom": "Amelia", "source": "jb"},
    "emma": {"nom": "Emma", "source": "jb"},
    "lola": {"nom": "Lola", "source": "jb"},
    "alicia": {"nom": "Alicia", "source": "jb"},
    "julia": {"nom": "Julia", "source": "va_ig"},
    "sarah": {"nom": "Sarah", "source": "va_ig"},
    "lia": {"nom": "Lia", "source": "lia", "creator_ids": (3992,),
            # propriétaire, 23/11/2026 : « y a que Franky normalement qui est
            # sur Lia ». Franky n'est sur aucun serveur des bots : ses liens à
            # lui, posés ici (trackings « @francky… » créés pour lui les 06 et
            # 10/11, page liaberry vers c152). Fany et Prisca n'y sont plus.
            # Son nom d'utilisateur sur You FR (salon francky04268-content) :
            # relié à son id Discord quand le serveur est lisible.
            "fixes": [{"uid": "p:francky04268", "pseudo": "francky04268", "liens": [
                # recréée le 23/11/2026 (« recrée un lien stp et mets le bon
                # tracking francky04268 ») : SON lien, montré en premier
                {"link_id": "lnk_6b03f8a308b7021cb759e999", "url": "https://getmysocial.com/liasweetie",
                 "nom": "liasweetie", "trackings": {"of": "https://onlyfans.com/liasxcret/c152"}},
                {"link_id": "lnk_6af2c6df8c186a09f5cd6131", "url": "https://getmysocial.com/liaberry",
                 "nom": "liaberry", "trackings": {"of": "https://onlyfans.com/liasxcret/c152"}},
                {"link_id": "", "url": "", "nom": "@francky0425 (c146)",
                 "trackings": {"of": "https://onlyfans.com/liasxcret/c146"}}]}]},
}
#: La photo de chaque model : celle de son compte MyPuls (OF d'abord, sinon
#: MYM ; ids de liens_fr.MODELS), déposée dans data/mypuls_avatars/<id>.img.
#: Propriétaire, 23/11/2026 : « un truc avec les pp des models … télécharger
#: icône … style et carré ».
AVATARS = {"amelia": 3106, "emma": 1733, "lola": 3673, "alicia": 2896,
           "julia": 3109, "sarah": 1469, "lia": 3992}
AVATARS_DIR = DATA_DIR / "mypuls_avatars"


def avatar(model: str) -> str:
    """La photo de la model en adresse data: (la page s'ouvre aussi par la
    clé des VA, sans session : /mypuls/avatar leur serait refusé). "" sans
    photo : la vignette montre l'initiale."""
    import base64
    try:
        b = (AVATARS_DIR / f"{AVATARS.get(model)}.img").read_bytes()
    except OSError:
        return ""
    if len(b) > 200_000:
        return ""
    mime = ("image/webp" if b[:4] == b"RIFF" and b[8:12] == b"WEBP" else
            "image/png" if b[:8] == b"\x89PNG\r\n\x1a\n" else
            "image/jpeg" if b[:3] == b"\xff\xd8\xff" else "")
    return f"data:{mime};base64,{base64.b64encode(b).decode()}" if mime else ""


#: Préfixe de l'adresse : « fr-amelia » évite toute collision avec les
#: profils de infloww_liens (?c=emy, ?c=lia : Lia y a déjà SA page YouCham).
PREFIXE = "fr-"

#: VA comptés en plus du registre JB. Propriétaire, 23/11/2026 : « il manque
#: prisca et fanih ». Prisca travaille sur priscah0908_23400 (ses liens Va IG
#: lolacute2, emmaangel2… sont ceux qui cliquent), compte ABSENT de You FR :
#: c'est priscah0017_30005 qui y est. Ajoutée à la main, sa ligne à elle.
VA_EN_PLUS: Dict[str, str] = {"1525406324970618890": "priscah0908_23400"}

#: Le serveur You FR, dont les rôles de model décident qui est sur quelle
#: page (propriétaire, 23/11/2026, en collant 🗓️・répartition-va : « ça c'est
#: les models avec les VA », puis « Oui, par rôle »).
GUILD_YOU_FR = 1569560463887442022
#: Sur chaque page où elles ont un lien, rôle ou pas : Fany n'a aucun rôle de
#: model sur You FR et Prisca travaille sur un compte qui n'y est pas, mais
#: leurs liens Va IG font des subs sur plusieurs models (même conversation :
#: « en gardant Fany et Prisca partout où elles ont des liens »).
TOUJOURS: frozenset = frozenset({"1525508553081753621",     # fahnih_37050
                                 "1525406324970618890"})    # priscah0908_23400

TTL_S = 900                      # un relevé (MyPuls ou GMS) resservi 15 min
ATTENTE_S = 8.0                  # la page n'attend pas plus : la suite au rechargement
_CACHE: Dict[Tuple, Dict[str, Any]] = {}
_FILS: Dict[Tuple, threading.Thread] = {}
_ECHECS: Dict[Tuple, Dict[str, Any]] = {}
_VERROU = threading.Lock()
ECHEC_S = 90                     # un échec n'est pas retenté avant


SECRET_FICHIER = DATA_DIR / "liens_you_fr_secret.json"
_VERROU_SECRET = threading.Lock()


def _secret() -> bytes:
    """La clé des liens « 📊 Mes stats », tirée une fois et gardée dans data/."""
    with _VERROU_SECRET:
        d = safe_json.load(SECRET_FICHIER, default={}) or {}
        cle = str(d.get("cle") or "") if isinstance(d, dict) else ""
        if len(cle) < 32:
            import secrets
            cle = secrets.token_hex(32)
            safe_json.write(SECRET_FICHIER, {"cle": cle})
        return cle.encode()


def jeton_va(uid: Any, model: str) -> str:
    """Le jeton du lien perso d'un VA pour une model : il n'ouvre que SA
    ligne de CETTE model. Propriétaire, 23/11/2026 : « ajoute une ligne …
    le truc solo … pour voir ses stats juste pour lui »."""
    import hashlib
    import hmac
    return hmac.new(_secret(), f"{uid}:{model}".encode(), hashlib.sha256).hexdigest()[:24]


def jeton_valide(uid: Any, model: str, jeton: Any) -> bool:
    import hmac
    return bool(uid) and model in PAGES and hmac.compare_digest(str(jeton or ""), jeton_va(uid, model))


def lien_stats(site: str, uid: Any, model: str) -> str:
    """https://youl4b.com/infloww/liens?c=fr-<model>&va=<uid>&t=<jeton>"""
    return (f"{site}/infloww/liens?" +
            urlencode({"c": PREFIXE + model, "va": str(uid), "t": jeton_va(uid, model)}))


def page_de(c: Any) -> str:
    """« amelia » pour « fr-amelia » (casse ignorée), "" sinon."""
    c = str(c or "").strip().lower()
    if c.startswith(PREFIXE) and c[len(PREFIXE):] in PAGES:
        return c[len(PREFIXE):]
    return ""


# ─────────────────────────────────────────────────────────── qui est qui ──

def _norm_url(u: Any) -> str:
    """Adresse de tracking comparable : OnlyFans en minuscules (pseudo et
    « c123 » insensibles), MYM tel quel (son code distingue la casse)."""
    u = str(u or "").strip().rstrip("/")
    m = re.match(r"^https?://(?:www\.)?onlyfans\.com/([^/?#]+)/c0*(\d+)", u, re.I)
    if m:
        return f"of:{m.group(1).lower()}/c{int(m.group(2))}"
    m = re.match(r"^https?://(?:www\.)?mym\.fans/app/t/([A-Za-z0-9_-]+)", u)
    if m:
        return f"mym:{m.group(1)}"
    return u


def _registre(fichier: Path) -> Dict[str, Any]:
    d = safe_json.load(fichier, default={}) or {}
    liens = d.get("liens") if isinstance(d, dict) else None
    return liens if isinstance(liens, dict) else {}


def vas_you_fr(jb: Mapping[str, Any]) -> Dict[str, str]:
    """{uid: pseudo} : les VA du registre JB, plus VA_EN_PLUS."""
    vas: Dict[str, str] = {}
    for k, e in jb.items():
        if isinstance(e, dict) and ":" in k and e.get("pseudo"):
            vas.setdefault(k.split(":", 1)[0], str(e["pseudo"]).strip())
    for uid, ps in VA_EN_PLUS.items():
        vas.setdefault(uid, ps)
    return vas


def roles(guild, model: str) -> Optional[Dict[str, str]]:
    """{uid: nom d'utilisateur} des membres de You FR qui portent le rôle de
    la model (pseudo_model, la lecture du salon de répartition), ou None si
    le serveur n'est pas lisible."""
    if guild is None or not list(getattr(guild, "members", None) or []):
        return None
    import pseudo_model as pm
    out: Dict[str, str] = {}
    for m in guild.members:
        if getattr(m, "bot", False):
            continue
        if model in pm.models_du_membre(m, (model,)):
            out[str(m.id)] = str(getattr(m, "name", "") or m.id)
    return out


def personnes(model: str, guild: Any = None,
              items: Optional[List[Mapping[str, Any]]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """([{uid, pseudo, liens: [{link_id, url, trackings: {plate: url}}]}],
    avertissements). Jamais une entrée écartée sans le dire. `items` : les
    trackings MyPuls de la période (pour Lia, dont les VA n'ont pas de lien
    GetMySocial : ses trackings portent leur pseudo)."""
    cfg = PAGES[model]
    avert: List[str] = []
    jb = _registre(JB_FICHIER)
    if not jb:
        avert.append("registre des liens JB (data/liens_jb_fr.json) vide ou illisible : "
                     "aucun VA de You FR connu")
    vas = vas_you_fr(jb)
    porteurs = roles(guild, model)
    out: Dict[str, Dict[str, Any]] = {}

    def _ligne(uid: str, pseudo: str) -> Dict[str, Any]:
        return out.setdefault(uid, {"uid": uid, "pseudo": vas.get(uid) or pseudo, "liens": []})

    def _ajouter(uid: str, e: Mapping[str, Any]) -> None:
        tr = e.get("trackings") if isinstance(e.get("trackings"), dict) else {}
        _ligne(uid, str(e.get("pseudo") or ""))["liens"].append(
            {"link_id": str(e.get("link_id") or ""),
             "url": str(e.get("public_url") or ""),
             "nom": str(e.get("display_name") or ""),
             "trackings": {str(k): str(v) for k, v in tr.items() if v}})

    if cfg["source"] in ("jb", "va_ig"):
        # leur lien JB (You FR) ET leurs liens Va IG de la model : sans ces
        # derniers, Fany et Prisca sortaient à zéro alors que leurs liens Va
        # IG (amelialovely2, aliciababe, lolacute2…) font les clics (23/11)
        for k, e in jb.items():
            if isinstance(e, dict) and k.endswith(f":{model}"):
                _ajouter(k.split(":", 1)[0], e)
        for k, e in _registre(FR_FICHIER).items():
            if isinstance(e, dict) and ":" in k and str(e.get("model") or "") == model:
                uid = k.split(":", 1)[0]
                if uid in vas:
                    _ajouter(uid, e)
        if cfg["source"] == "va_ig":
            avert.append(f"Les VA de You FR n'ont pas de lien JB pour {cfg['nom']} : "
                         f"seuls leurs liens Va IG sont comptés.")
    elif items is not None:
        # Lia : les trackings de Lia dont le nom porte le pseudo d'un VA de
        # You FR (« Instagram FR @fahnih_37050 ») — registre JB ou rôle Lia
        # seulement les porteurs du rôle Lia : Fany et Prisca, retenues par
        # le nom de leurs trackings, n'y sont plus (« y a que Franky »)
        noms = dict(porteurs or {})
        ids = set(cfg.get("creator_ids") or ())
        for it in items:
            if _int(it.get("creator_id")) not in ids or not it.get("url"):
                continue
            nom = str(it.get("name") or "").lower()
            for uid, ps in noms.items():
                if ps and ps.lower() in nom:
                    _ligne(uid, ps)["liens"].append(
                        {"link_id": "", "url": "", "nom": str(it.get("name") or ""),
                         "trackings": {str(it.get("platform") or "of"): str(it["url"])}})
    fixes_uids: set = set()
    for f in cfg.get("fixes") or ():
        # le membre de You FR à ce nom : une seule ligne s'il a aussi le rôle
        uid = next((str(m.id) for m in list(getattr(guild, "members", None) or [])
                    if str(getattr(m, "name", "")).casefold() == f["pseudo"].casefold()), f["uid"])
        fixes_uids.add(uid)
        p = _ligne(uid, f["pseudo"])
        p["liens"].extend(dict(l, trackings=dict(l["trackings"])) for l in f["liens"])

    # les liens posés à la main : rôle ou pas, ils sont comptés
    a_la_main: set = set()
    for m in manuels(model):
        uid = m.get("uid") or ("p:" + m["pseudo"].casefold())
        p = _ligne(uid, m["pseudo"])
        p["liens"].append({"link_id": m.get("link_id") or "", "url": m.get("url") or "",
                           "nom": m.get("nom") or "lien ajouté", "trackings": dict(m.get("trackings") or {}),
                           "manuel": m["id"]})
        a_la_main.add(uid)

    if porteurs is None:
        avert.append("Rôles de You FR illisibles (bot pas encore prêt ?) : "
                     "tous les VA sont affichés.")
    else:
        gardes = (set(porteurs) | a_la_main | fixes_uids
                  | (TOUJOURS if cfg["source"] != "lia" else set()))
        # hors rôle : retiré, mais nommé (« ne jamais écarter en silence »)
        hors = sorted(p["pseudo"] for u, p in out.items()
                      if u not in gardes and any(l["trackings"] for l in p["liens"]))
        out = {u: p for u, p in out.items() if u in gardes}
        for u, nom in porteurs.items():
            # rôle sans aucun lien compté : sa ligne quand même, à zéro
            p = out.setdefault(u, {"uid": u, "pseudo": nom, "liens": []})
            # le nom Discord d'aujourd'hui (faxx103 est devenu faxx103_64638)
            p["pseudo"] = nom or p["pseudo"]
        if hors:
            avert.append(f"Sans le rôle {cfg['nom']} sur You FR, pas affichés : {', '.join(hors)}.")
    for p in out.values():
        if p["liens"] and not any(l["trackings"] for l in p["liens"]):
            avert.append(f"{p['pseudo']} : lien sans tracking MyPuls, aucun sub ne peut lui revenir")
    return sorted(out.values(), key=lambda p: p["pseudo"].casefold()), avert


# ──────────────────────────────────────────────────── liens posés à la main ──

_VERROU_MANUELS = threading.Lock()


def manuels(model: Optional[str] = None) -> List[Dict[str, Any]]:
    d = safe_json.load(MANUELS_FICHIER, default={}) or {}
    liste = d.get("liens") if isinstance(d, dict) else None
    out = [dict(x) for x in (liste or []) if isinstance(x, dict) and x.get("id") and x.get("pseudo")]
    return [x for x in out if model is None or x.get("model") == model]


def _lien_gms(url: str) -> Optional[Dict[str, Any]]:
    """L'entrée d'un lien GetMySocial collé : d'abord les registres JB et
    Va IG (avec leurs trackings), sinon le compte GetMySocial. None s'il n'y
    est nulle part."""
    def _fin(u: str) -> str:
        return str(u or "").strip().rstrip("/").split("?")[0].split("/")[-1].lower()
    voulu = _fin(url)
    if not voulu:
        return None
    for reg in (_registre(JB_FICHIER), _registre(FR_FICHIER)):
        for e in reg.values():
            if isinstance(e, dict) and e.get("public_url") and _fin(e["public_url"]) == voulu:
                return {"link_id": str(e.get("link_id") or ""), "url": str(e["public_url"]),
                        "nom": str(e.get("display_name") or ""),
                        "trackings": {k: v for k, v in (e.get("trackings") or {}).items() if v}}
    import gms
    r = gms.list_all_links()
    for l in (r.get("links") or []) if isinstance(r, Mapping) else []:
        if not isinstance(l, Mapping):
            continue
        if voulu in (_fin(l.get("public_url") or l.get("url") or ""), str(l.get("shortcode") or "").lower()):
            return {"link_id": str(l.get("id") or l.get("link_id") or ""),
                    "url": str(l.get("public_url") or url), "nom": str(l.get("display_name") or ""),
                    "trackings": {}}
    return None


def _qui(va: str, guild: Any) -> Tuple[str, str]:
    """(uid, pseudo) d'un VA tapé : un membre de You FR à ce nom d'utilisateur
    (ou ce pseudo de serveur), sinon un VA du registre, sinon le texte seul."""
    v = str(va or "").strip().lstrip("@")
    cle = v.casefold()
    for m in list(getattr(guild, "members", None) or []):
        nick = str(getattr(m, "nick", "") or "").split(" (")[0]
        if cle in (str(getattr(m, "name", "")).casefold(), nick.casefold()):
            return str(m.id), str(m.name)
    for uid, ps in vas_you_fr(_registre(JB_FICHIER)).items():
        if ps.casefold() == cle:
            return uid, ps
    return "", v


def ajouter_manuel(model: str, va: str, texte: str, par: str = "", guild: Any = None) -> Tuple[bool, str]:
    """Pose les liens collés (un par ligne ou séparés d'espaces) pour ce VA.
    Reconnus : https://onlyfans.com/<créatrice>/c123, https://mym.fans/app/t/<code>,
    toute autre adresse = une page GetMySocial (retrouvée dans les registres
    ou le compte). Rend (fait ?, message à afficher)."""
    if model not in PAGES:
        return False, "Model inconnue."
    uid, pseudo = _qui(va, guild)
    if not pseudo:
        return False, "Indique le VA (son nom Discord)."
    urls = re.findall(r"https?://\S+", str(texte or ""))
    if not urls:
        return False, "Aucune adresse reconnue (colle des liens qui commencent par https://)."
    trackings: Dict[str, str] = {}
    pages: List[Dict[str, Any]] = []
    refus: List[str] = []
    for u in urls:
        n = _norm_url(u)
        if n.startswith("of:"):
            trackings["of"] = u.strip()
        elif n.startswith("mym:"):
            trackings["mym"] = u.strip()
        else:
            try:
                g = _lien_gms(u)
            except Exception as e:                           # noqa: BLE001
                g, refus = None, refus + [f"{u} : GetMySocial illisible ({type(e).__name__})"]
                continue
            if g is None or not g.get("link_id"):
                refus.append(f"{u} : page GetMySocial introuvable dans le compte")
            else:
                pages.append(g)
    if refus:
        return False, "Rien n'est posé. " + " ; ".join(refus)
    entrees: List[Dict[str, Any]] = []
    if pages:
        for i, g in enumerate(pages):
            # les trackings collés vont sur le premier lien, avec les siens
            tr = dict(g.get("trackings") or {})
            if i == 0:
                tr.update(trackings)
            entrees.append({**g, "trackings": tr})
    else:
        entrees.append({"link_id": "", "url": "", "nom": "trackings ajoutés", "trackings": trackings})
    import secrets
    maintenant = dt.datetime.now(PARIS).isoformat(timespec="seconds")
    with _VERROU_MANUELS:
        d = safe_json.load(MANUELS_FICHIER, default={}) or {}
        liste = [x for x in (d.get("liens") or []) if isinstance(x, dict)] if isinstance(d, dict) else []
        for e in entrees:
            liste.append({"id": secrets.token_hex(6), "model": model, "uid": uid, "pseudo": pseudo,
                          **e, "ajoute_le": maintenant, "par": par})
        safe_json.write(MANUELS_FICHIER, {"liens": liste})
    plates = " + ".join(sorted({p.upper() for e in entrees for p in e["trackings"]})) or "aucun tracking"
    return True, (f"{len(entrees)} lien(s) ajouté(s) à {pseudo} sur {PAGES[model]['nom']} ({plates})"
                  + ("" if uid else " — ce nom n'est pas un membre de You FR, la ligne garde le texte tapé")
                  + ".")


def lien_public(uid: Any, nom: str, model: str) -> str:
    """La page GetMySocial que CETTE page compte pour ce VA sur cette model,
    hors registres JB et Va IG : liens fixes (Franky sur Lia : liaberry) ou
    posés à la main. "" sinon. Sert de repli aux cartes de
    🗓️・répartition-va, qui sans ça disaient « pas encore de lien » à Franky
    (propriétaire, 23/11/2026 : « normalement Franky il a déjà un tracking »)."""
    uid, cle = str(uid or ""), str(nom or "").casefold()
    for f in (PAGES.get(model) or {}).get("fixes") or ():
        if f["pseudo"].casefold() == cle:
            for l in f["liens"]:
                if l.get("url"):
                    return str(l["url"])
    for m in manuels(model):
        if m.get("url") and ((uid and m.get("uid") == uid) or str(m.get("pseudo")).casefold() == cle):
            return str(m["url"])
    return ""


def retirer_manuel(ident: str) -> Tuple[bool, str]:
    with _VERROU_MANUELS:
        d = safe_json.load(MANUELS_FICHIER, default={}) or {}
        liste = [x for x in (d.get("liens") or []) if isinstance(x, dict)] if isinstance(d, dict) else []
        reste = [x for x in liste if x.get("id") != ident]
        if len(reste) == len(liste):
            return False, "Lien déjà retiré."
        safe_json.write(MANUELS_FICHIER, {"liens": reste})
    x = next(x for x in liste if x.get("id") == ident)
    return True, f"Lien retiré de {x.get('pseudo')} ({PAGES.get(x.get('model'), {}).get('nom', '?')})."


# ─────────────────────────────────────────────────── relevés en arrière-plan ──

def _releve(cle: Tuple, fn) -> Dict[str, Any]:
    """Le résultat de fn() pour `cle`, gardé TTL_S. Un appel à la fois par
    clé, attendu au plus ATTENTE_S : au-delà {"en_cours": True} et la page
    le dit. Un échec n'est jamais gardé comme un résultat."""
    with _VERROU:
        hit = _CACHE.get(cle)
        if hit and time.time() - hit["t"] < TTL_S:
            return hit["v"]
        ech = _ECHECS.get(cle)
        if ech and time.time() - ech["t"] < ECHEC_S:
            return {"erreur": ech["raison"], **({"perime": hit["v"]} if hit else {})}
        f = _FILS.get(cle)
        if not f or not f.is_alive():
            def _run():
                try:
                    v = fn()
                    err = str(v.get("erreur") or "") if isinstance(v, dict) else "réponse vide"
                except Exception as e:                       # noqa: BLE001
                    v, err = None, f"{type(e).__name__} : {e}"[:300]
                with _VERROU:
                    if err:
                        _ECHECS[cle] = {"t": time.time(), "raison": err}
                    else:
                        _CACHE[cle] = {"t": time.time(), "v": v}
                        _ECHECS.pop(cle, None)
                    if len(_CACHE) > 60:
                        for k in sorted(_CACHE, key=lambda k: _CACHE[k]["t"])[:15]:
                            _CACHE.pop(k, None)
            f = threading.Thread(target=_run, daemon=True, name=f"liens-you-fr-{cle[0]}")
            _FILS[cle] = f
            f.start()
    f.join(ATTENTE_S)
    with _VERROU:
        neuf = _CACHE.get(cle)
        ech = _ECHECS.get(cle)
    if neuf and neuf is not hit:
        return neuf["v"]
    if f.is_alive():
        return {"en_cours": True, **({"perime": hit["v"]} if hit else {})}
    return {"erreur": (ech or {}).get("raison") or "relevé terminé sans résultat",
            **({"perime": hit["v"]} if hit else {})}


def _mypuls(du: str, au: str) -> Dict[str, Any]:
    """{par_url: {norm_url: item}, items: [...]} : UN appel tracking-links
    pour toute l'agence (bornes incluses, heure de Paris : relevé du 26/09
    dans infloww_liens)."""
    import mypuls
    r = mypuls.api_get("tracking-links", {"per_page": 500, "from": du, "to": au})
    if not isinstance(r, Mapping) or not r.get("ok"):
        return {"erreur": f"MyPuls : {(r or {}).get('error') if isinstance(r, Mapping) else r}"[:300]}
    d = r.get("data")
    items = d.get("data") if isinstance(d, Mapping) else d
    if not isinstance(items, list):
        return {"erreur": "MyPuls a rendu une réponse de forme imprévue"}
    par_url: Dict[str, Dict[str, Any]] = {}
    for it in items:
        if isinstance(it, Mapping) and it.get("url"):
            par_url[_norm_url(it["url"])] = dict(it)
    tronque = ""
    try:
        n = int((d or {}).get("count")) if isinstance(d, Mapping) and d.get("count") is not None else None
        if n is not None and n > len(items):
            tronque = f"MyPuls annonce {n} trackings, {len(items)} rendus : des subs peuvent manquer"
    except (TypeError, ValueError):
        pass
    return {"par_url": par_url, "items": [dict(i) for i in items if isinstance(i, Mapping)],
            "tronque": tronque}


def _gms(ids: Tuple[str, ...], du: str, au: str) -> Dict[str, Any]:
    """{link_id: (total, fr)} : un relevé GetMySocial par lien (cache d'une
    heure de gms). Un lien illisible est None : « — », jamais un faux 0."""
    import gms
    out: Dict[str, Any] = {}
    rates = 0
    for i in ids:
        try:
            tot, pays = gms.analytics_for_links([i], du, au)
        except Exception:                                    # noqa: BLE001
            tot, pays = None, None
        if tot is None:
            rates += 1
            out[i] = None
        else:
            out[i] = (int(tot or 0), int((pays or {}).get("FR") or 0))
    if ids and rates == len(ids):
        return {"erreur": "GetMySocial n'a rendu aucun relevé (quota ou panne)"}
    return {"clics": out, "rates": rates}


# ─────────────────────────────────────────────────── pages preess.me ──
# Propriétaire, 17/12/2026, devant la page de Lia où la colonne Clics ne
# montrait que des « — » : « fixe ça […] pour voir les clics sur preess,
# marché FR ». Depuis le 11/12 les VA postent des pages preess.me (OpenScale)
# et GetMySocial ne voit plus rien : la colonne restait vide pour Lia, et à
# zéro pour les autres. Les deux s'additionnent, comme sur le podium (15/12) :
# un passage n'est compté que d'un côté.

#: Au-delà, la page dit de quand datent les clics preess (le service du VPS
#: les relit toutes les 10 min ; arrêté, ils restaient figés sans un mot).
PREESS_VIEUX_S = 45 * 60


def _pages_preess(p: Mapping[str, Any], model: str) -> List[str]:
    """Les adresses preess.me de ce VA pour cette model. Par les REGISTRES du
    service, jamais par le nom de la page : « lolaglow » est le lien Va IG
    d'un VA sur GetMySocial et la page preess d'un AUTRE (relevé du 17/12)."""
    import liens_pole_us as lpu
    urls: List[str] = []
    uid = str(p.get("uid") or "")
    if uid.isdigit():
        try:
            urls += lpu.liens(uid) if model == "lia" else (
                lpu.liens_fr(uid, model) if model in lpu.MODELS_FR else [])
        except Exception as e:                               # noqa: BLE001
            print(f"[liens-you-fr] pages preess de {uid} illisibles : {type(e).__name__}: {e}", flush=True)
    # un lien du registre ou posé à la main dont l'adresse EST une page preess
    # (les liens JB créés depuis le 16/12 le sont tous)
    urls += [l["url"] for l in p.get("liens") or () if "preess.me/" in str(l.get("url") or "")]
    vus: set = set()
    out = []
    for u in urls:
        k = _norm_url(u)
        if k not in vus:
            vus.add(k)
            out.append(u)
    return out


# ─────────────────────────────────────────────────────────────── tableau ──

def _aujourdhui() -> dt.date:
    return dt.datetime.now(PARIS).date()


def periode(args: Mapping[str, Any]) -> Tuple[str, str]:
    """(du, au) ISO. Par défaut la quinzaine en cours (1→15, 16→fin)."""
    auj = _aujourdhui()
    defaut_du = auj.replace(day=1 if auj.day <= 15 else 16)

    def _lire(v, d):
        try:
            return dt.date.fromisoformat(str(v or "").strip()[:10])
        except ValueError:
            return d
    du, au = _lire(args.get("du"), defaut_du), _lire(args.get("au"), auj)
    du, au = min(du, auj), min(au, auj)
    if du > au:
        du, au = au, du
    return du.isoformat(), au.isoformat()


def _int(v: Any) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def tableau(model: str, du: str, au: str, guild: Any = None) -> Dict[str, Any]:
    cfg = PAGES[model]
    avert: List[str] = []
    mp = _releve(("mypuls", du, au), lambda: _mypuls(du, au))
    mpv = mp if "par_url" in mp else (mp.get("perime") or {})
    if mp.get("en_cours"):
        avert.insert(0, "MyPuls répond lentement : subs en cours de lecture, recharge dans une minute.")
    elif mp.get("erreur"):
        avert.insert(0, f"Subs non lus : {mp['erreur']}" + (" — chiffres d'une lecture précédente"
                                                           if mp.get("perime") else ""))
    if mpv.get("tronque"):
        avert.append(mpv["tronque"])
    par_url = mpv.get("par_url") or {}

    gens, av = personnes(model, guild, items=mpv.get("items") or [] if mpv else None)
    avert.extend(av)
    if cfg["source"] == "lia" and mpv and not any(p["liens"] for p in gens):
        avert.append("Aucun tracking de Lia ne porte le pseudo d'un VA de You FR.")

    ids = tuple(sorted({l["link_id"] for p in gens for l in p["liens"] if l["link_id"]}))
    gm: Dict[str, Any] = {}
    if ids:
        g = _releve(("gms", ids, du, au), lambda: _gms(ids, du, au))
        gv = g if "clics" in g else (g.get("perime") or {})
        gm = gv.get("clics") or {}
        if g.get("en_cours"):
            avert.append("Clics GetMySocial en cours de lecture : recharge dans une minute.")
        elif g.get("erreur"):
            avert.append(f"Clics GetMySocial non lus : {g['erreur']}")
        elif gv.get("rates"):
            avert.append(f"{gv['rates']} lien(s) GetMySocial non relu(s) : « — » à leur ligne "
                         "(ou ses seuls clics preess, et la ligne le dit).")

    # clics des pages preess.me : fichier du service, None s'il manque
    import clics_openscale
    d0, d1 = dt.date.fromisoformat(du), dt.date.fromisoformat(au)
    preess_de = {p["uid"]: _pages_preess(p, model) for p in gens}
    preess_lu = True
    if any(preess_de.values()):
        quand = clics_openscale.releve_a()
        if clics_openscale.clics([], [(d0, d1)], ("FR",)) is None:
            preess_lu = False
            avert.append("Clics preess non lus (fichier des clics OpenScale absent du serveur) : "
                         "« — » aux lignes des VA qui ont une page preess.")
        elif quand and time.time() - quand > PREESS_VIEUX_S:
            avert.append("Clics preess : dernier relevé il y a "
                         f"{int((time.time() - quand) // 60)} min (attendu : toutes les 10 min).")

    lignes = []
    manquants = 0
    for p in gens:
        clics = fr = 0
        pages = preess_de.get(p["uid"]) or []
        a_gms = bool(ids) and any(l["link_id"] for l in p["liens"])
        clics_ok = a_gms or bool(pages)
        gms_rate = False
        if pages:
            op = clics_openscale.clics(pages, [(d0, d1)], ("FR",)) if preess_lu else None
            if op is None:
                clics_ok = False
            else:
                fr += op[0][0]
                clics += op[0][1]
        visites = subs_of = subs_mym = 0
        # un tracking derrière deux pages (liaberry et liasweetie, tous deux
        # vers c152) ne compte qu'une fois : sinon ses subs doublaient
        vus: set = set()
        for l in p["liens"]:
            if l["link_id"]:
                v = gm.get(l["link_id"])
                if v is None:
                    # GetMySocial muet : sa page preess, lue, reste montrée
                    # (c'est elle qu'il poste), et la ligne le dit
                    gms_rate = True
                    if not pages:
                        clics_ok = False
                else:
                    clics += v[0]
                    fr += v[1]
            for plate, u in l["trackings"].items():
                if _norm_url(u) in vus:
                    continue
                vus.add(_norm_url(u))
                it = par_url.get(_norm_url(u))
                if it is None:
                    if par_url:
                        manquants += 1
                    continue
                visites += _int(it.get("visits_period"))
                s = _int(it.get("subscribers_period"))
                if str(it.get("platform") or plate) == "mym":
                    subs_mym += s
                else:
                    subs_of += s
        subs = subs_of + subs_mym
        a_page = a_gms or bool(pages)
        lignes.append({"uid": p["uid"], "pseudo": p["pseudo"], "liens": p["liens"],
                       "preess": pages, "gms_rate": gms_rate and clics_ok,
                       "clics": clics if clics_ok else None, "fr": fr if clics_ok else None,
                       "visites": visites if par_url else None,
                       "subs_of": subs_of, "subs_mym": subs_mym,
                       "subs": subs if par_url else None,
                       # sans aucune page (un tracking seul), le CVR se prend
                       # sur les clics du bouton OF/MYM, et c'est dit
                       "cvr": ((subs / clics) if clics_ok and clics else
                               (subs / visites) if not a_page and visites else None),
                       "cvr_bouton": not a_page})
    if manquants:
        avert.append(f"{manquants} tracking(s) absent(s) de la réponse MyPuls : leurs subs ne sont pas comptés.")
    return {"model": model, "nom": cfg["nom"], "du": du, "au": au, "lignes": lignes,
            "avert": avert, "en_cours": bool(mp.get("en_cours"))}


# ───────────────────────────────────────────────────────────────── rendu ──

def _nb(v: Any) -> str:
    if v is None:
        return '<span class="faible">—</span>'
    return f"{int(v):,}".replace(",", " ")


def _pct(v: Optional[float]) -> str:
    if v is None:
        return '<span class="faible">—</span>'
    cl = "v1" if v >= 0.10 else "v2" if v >= 0.05 else "o1" if v >= 0.02 else "r"
    return f'<span class="nv {cl}">{v * 100:.2f} %</span>'.replace(".", ",")


def _jc(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


TRIS = {"nom": lambda x: x["pseudo"].casefold(), "clics": lambda x: x["clics"] or 0,
        "visites": lambda x: x["visites"] or 0, "subs": lambda x: x["subs"] or 0,
        "cvr": lambda x: x["cvr"] or 0}

CSS = """
:root{--fond:#0e0e10;--carte:#18181b;--bord:#2a2a2f;--texte:#f4f4f5;--faible:#a1a1aa;--acc:#f97341;--ambre:#f59e0b}
*{box-sizing:border-box}
html,body{margin:0;background:var(--fond);color:var(--texte)}
body{font:14px/1.45 -apple-system,system-ui,"Segoe UI",sans-serif;padding:20px 16px 32px;max-width:960px;margin:0 auto}
.marque{color:var(--acc);font-weight:700;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
h1{font-size:20px;margin:4px 0 2px}
.sous{color:var(--faible);font-size:13px;margin:0 0 12px;overflow-wrap:anywhere}
.models{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.models a{display:inline-flex;align-items:center;gap:6px;padding:3px 10px 3px 3px!important;border-radius:9px!important}
.pp,.pp-grand{display:block;object-fit:cover;background:var(--bord);flex-shrink:0}
.pp{width:24px;height:24px;border-radius:6px}
.pp-grand{width:64px;height:64px;border-radius:14px;border:2px solid var(--acc)}
.initiale{display:flex;align-items:center;justify-content:center;font-weight:700;color:var(--texte)}
.pp.initiale{font-size:12px} .pp-grand.initiale{font-size:26px}
.models a.on .pp{outline:2px solid var(--acc);outline-offset:1px}
.tete{display:flex;align-items:center;gap:14px;margin:6px 0 12px}
.tete h1{margin-top:0}
.tete .sous{margin:0}
.tete-pp{display:flex;flex-direction:column;align-items:center;gap:5px;flex-shrink:0}
.dl{color:var(--faible);font-size:11px;text-decoration:none;border:1px solid var(--bord);border-radius:6px;padding:2px 6px;white-space:nowrap}
.dl:hover{color:var(--acc);border-color:var(--acc)}
.models a,.raccourcis a{color:var(--faible);text-decoration:none;border:1px solid var(--bord);border-radius:999px;padding:3px 10px;font-size:12px}
.models a.on,.raccourcis a.on{color:var(--acc);border-color:var(--acc)}
.periode{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 8px}
.periode input{background:var(--carte);color:var(--texte);border:1px solid var(--bord);border-radius:6px;padding:5px 6px;font:inherit;color-scheme:dark}
.periode button{background:var(--acc);color:#1c0a02;border:0;border-radius:6px;padding:6px 12px;font:inherit;font-weight:700;cursor:pointer}
.raccourcis{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.avert{background:#2a1d08;border:1px solid #4a3410;color:#fcd34d;border-radius:8px;padding:7px 10px;margin:0 0 8px;font-size:12.5px}
.boite{background:var(--carte);border:1px solid var(--bord);border-radius:12px;overflow-x:auto;-webkit-overflow-scrolling:touch}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:9px 10px;border-bottom:1px solid var(--bord);text-align:left;vertical-align:top}
th{font-size:12px;font-weight:600;white-space:nowrap}
th a{color:var(--faible);text-decoration:none} th.on a{color:var(--acc)}
td.nom{overflow-wrap:anywhere;min-width:120px}
.det{color:var(--faible);font-size:11px;line-height:1.35;margin-top:3px}
.det a{color:var(--faible)}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.fort{font-weight:700} .faible{color:var(--faible)}
tfoot td{font-weight:700;border-bottom:0}
.nv{display:inline-block;border-radius:6px;padding:1px 7px;font-weight:700}
.nv.v1{background:#4ade80;color:#052e16} .nv.v2{background:#16a34a;color:#fff}
.nv.o1{background:#fbbf24;color:#1c1203} .nv.r{background:#dc2626;color:#fff}
.note{color:var(--faible);font-size:12px;margin-top:10px}
.msg{background:#0b2a17;border:1px solid #14532d;color:#86efac;border-radius:8px;padding:7px 10px;margin:0 0 8px;font-size:12.5px}
.ajout{background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:10px 12px;margin:0 0 12px}
.ajout summary{cursor:pointer;font-weight:600}
.ajout form{display:grid;gap:8px;margin-top:10px}
.ajout label{display:grid;gap:4px;font-size:12.5px;color:var(--faible)}
.ajout input,.ajout textarea{background:var(--fond);color:var(--texte);border:1px solid var(--bord);border-radius:6px;padding:6px 8px;font:inherit;width:100%}
.ajout button{justify-self:start;background:var(--acc);color:#1c0a02;border:0;border-radius:6px;padding:6px 14px;font:inherit;font-weight:700;cursor:pointer}
.main{color:var(--acc);font-size:10.5px}
form.retirer{display:inline;margin:0}
form.retirer button{background:none;border:0;color:var(--faible);cursor:pointer;padding:0 2px;font:inherit}
"""


ACTION = "/infloww/liens/you-fr"


def page_html(t: Mapping[str, Any], cle: str = "", tri: str = "subs", sens: str = "desc",
              admin: bool = False, message: str = "", solo: Optional[Tuple[str, str]] = None) -> str:
    """`solo` = (uid, jeton) : la page perso d'un VA, sa seule ligne, sans
    les autres models ni les noms des autres VA."""
    e = html.escape
    model, du, au = t["model"], t["du"], t["au"]
    tri = tri if tri in TRIS else "subs"
    sens = sens if sens in ("asc", "desc") else "desc"
    if solo:
        admin, cle = False, ""

    def _url(**kw) -> str:
        base = {"c": PREFIXE + model, "du": du, "au": au, "tri": tri, "sens": sens}
        if solo:
            base["va"], base["t"] = solo
        if cle:
            base["k"] = cle
        base.update(kw)
        return "?" + urlencode({k: v for k, v in base.items() if v})

    lignes = sorted(t["lignes"], key=TRIS[tri], reverse=(sens == "desc"))
    auj = _aujourdhui()
    q_du = auj.replace(day=1 if auj.day <= 15 else 16)
    prec_au = q_du - dt.timedelta(days=1)
    prec_du = prec_au.replace(day=1 if prec_au.day <= 15 else 16)
    raccourcis = [("Aujourd'hui", auj, auj), ("Cette quinzaine", q_du, auj),
                  ("Quinzaine précédente", prec_du, prec_au),
                  ("7 derniers jours", auj - dt.timedelta(days=6), auj),
                  ("30 derniers jours", auj - dt.timedelta(days=29), auj)]
    rac = "".join(
        f'<a href="{e(_url(du=a.isoformat(), au=b.isoformat()))}"'
        f'{" class=on" if (a.isoformat(), b.isoformat()) == (du, au) else ""}>{e(lib)}</a>'
        for lib, a, b in raccourcis)
    pp = {m: avatar(m) for m in PAGES}

    def _vignette(m: str, cl: str) -> str:
        if pp.get(m):
            return f'<img class="{cl}" src="{pp[m]}" alt="" width="100" height="100">'
        return f'<span class="{cl} initiale">{e(PAGES[m]["nom"][:1])}</span>'

    models = "".join(
        f'<a href="{e(_url(c=PREFIXE + m))}"{" class=on" if m == model else ""}>'
        f'{_vignette(m, "pp")}{e(c["nom"])}</a>'
        for m, c in PAGES.items())
    ext = "webp" if pp.get(model, "").startswith("data:image/webp") else \
          "png" if pp.get(model, "").startswith("data:image/png") else "jpg"
    entete_pp = (f'<div class="tete-pp">{_vignette(model, "pp-grand")}'
                 + (f'<a class="dl" href="{pp[model]}" download="{e(model)}-pp.{ext}" '
                    f'title="Télécharger la photo">⬇ Télécharger</a>' if pp.get(model) else "")
                 + '</div>')
    caches = "".join(f'<input type="hidden" name="{k}" value="{e(v)}">'
                     for k, v in (("k", cle), ("c", PREFIXE + model), ("tri", tri), ("sens", sens),
                                  ("va", solo[0] if solo else ""), ("t", solo[1] if solo else ""))
                     if v)
    if solo:
        models = ""

    def _th(cle_tri: str, lib: str, num: bool = True, titre: str = "") -> str:
        s = "asc" if cle_tri == "nom" else "desc"
        if cle_tri == tri:
            s = "asc" if sens == "desc" else "desc"
        cl = ("n " if num else "") + ("on" if cle_tri == tri else "")
        return (f'<th class="{cl.strip()}"{f" title={chr(34)}{e(titre)}{chr(34)}" if titre else ""}>'
                f'<a href="{e(_url(tri=cle_tri, sens=s))}">{e(lib)}</a></th>')

    corps = []
    T = {"clics": 0, "fr": 0, "visites": 0, "subs": 0, "of": 0, "mym": 0}
    clics_ok = visites_ok = True
    retour = {"c": PREFIXE + model, "du": du, "au": au, "tri": tri, "sens": sens, "k": cle}
    retour_champs = "".join(f'<input type="hidden" name="{k}" value="{e(v)}">'
                            for k, v in retour.items() if v)

    def _un_lien(l: Mapping[str, Any]) -> str:
        txt = ((f'<a href="{e(l["url"])}" rel="noopener noreferrer" target="_blank">'
                f'{e(l["url"].split("/")[-1])}</a>') if l["url"] else e(l["nom"]))
        if l.get("manuel"):
            txt += ' <span class="main">à la main</span>'
            if admin:
                txt += (f'<form class="retirer" method="post" action="{ACTION}">{retour_champs}'
                        f'<input type="hidden" name="op" value="retrait">'
                        f'<input type="hidden" name="id" value="{e(l["manuel"])}">'
                        f'<button type="submit" title="Retirer ce lien">✕</button></form>')
        return txt

    for x in lignes:
        # ses pages preess d'abord (celles qu'il poste), sans redire un lien
        # du registre qui en est déjà une
        deja = {_norm_url(l["url"]) for l in x["liens"] if l["url"]}
        det_liens = (" · ".join(
            [f'<a href="{e(u)}" rel="noopener noreferrer" target="_blank">{e(u.rstrip("/").split("/")[-1])}</a>'
             for u in x.get("preess") or () if _norm_url(u) not in deja]
            + [_un_lien(l) for l in x["liens"]])
                     or '<span class="faible">aucun lien</span>')
        det_subs = ""
        if x["subs"]:
            parts = []
            if x["subs_of"]:
                parts.append(f"{x['subs_of']} OF")
            if x["subs_mym"]:
                parts.append(f"{x['subs_mym']} MYM")
            det_subs = f'<div class="det">{" + ".join(parts)}</div>'
        det_fr = (f'<div class="det">dont {_nb(x["fr"])} FR</div>'
                  if x["fr"] is not None and x["clics"] else "")
        if x.get("gms_rate"):
            det_fr += '<div class="det">preess seul, GetMySocial non relu</div>'
        corps.append(
            f'<tr><td class="nom"><b>{e(x["pseudo"])}</b><div class="det">{det_liens}</div></td>'
            f'<td class="n">{_nb(x["clics"])}{det_fr}</td>'
            f'<td class="n">{_nb(x["visites"])}</td>'
            f'<td class="n fort">{_nb(x["subs"])}{det_subs}</td>'
            f'<td class="n">{_pct(x["cvr"])}'
            f'{"<div class=det>sur clics OF/MYM</div>" if x.get("cvr_bouton") and x["cvr"] is not None else ""}'
            '</td></tr>')
        if x["clics"] is None:
            clics_ok = False
        else:
            T["clics"] += x["clics"]
            T["fr"] += x["fr"] or 0
        if x["visites"] is None:
            visites_ok = False
        else:
            T["visites"] += x["visites"]
        T["subs"] += x["subs"] or 0
        T["of"] += x["subs_of"]
        T["mym"] += x["subs_mym"]
    pied = ""
    if lignes:
        sans_page = all(x.get("cvr_bouton") for x in lignes)
        cvr_t = ((T["subs"] / T["clics"]) if clics_ok and T["clics"] and not sans_page else
                 (T["subs"] / T["visites"]) if sans_page and T["visites"] else None)
        pied = (f'<tfoot><tr><td>Total · {len(lignes)} VA</td>'
                f'<td class="n">{_nb(T["clics"] if clics_ok else None)}</td>'
                f'<td class="n">{_nb(T["visites"] if visites_ok else None)}</td>'
                f'<td class="n">{_nb(T["subs"])}'
                f'<div class="det">{T["of"]} OF + {T["mym"]} MYM</div></td>'
                f'<td class="n">{_pct(cvr_t)}</td></tr></tfoot>')
    else:
        corps.append('<tr><td colspan="5" class="faible">Aucun VA de You FR sur cette model.</td></tr>')
    avert = "".join(f'<div class="avert">{e(a)}</div>' for a in t["avert"])
    if message:
        avert = f'<div class="msg">{e(message)}</div>' + avert
    ajout = ""
    if admin:
        noms = "".join(f'<option value="{e(x["pseudo"])}">' for x in lignes)
        ajout = (
            f'<details class="ajout"{" open" if message else ""}><summary>➕ Ajouter des liens à la main</summary>'
            f'<form method="post" action="{ACTION}">{retour_champs}'
            '<input type="hidden" name="op" value="ajout">'
            f'<label>VA (nom Discord)<input name="va" list="vas" required autocomplete="off"></label>'
            f'<datalist id="vas">{noms}</datalist>'
            f'<label>Liens pour {e(t["nom"])} — un par ligne : page GetMySocial, tracking OnlyFans '
            '(onlyfans.com/…/c123), tracking MYM (mym.fans/app/t/…)'
            '<textarea name="liens" rows="4" required placeholder="https://…"></textarea></label>'
            '<button type="submit">Ajouter</button></form>'
            '<p class="note">Comptés sur cette model pour ce VA, rôle ou pas. Rien n\'est créé sur '
            'GetMySocial ni sur MyPuls : seulement relié ici. Visible des admins seulement.</p></details>')
    rafraichir = '<meta http-equiv="refresh" content="45">' if t.get("en_cours") else ""
    titre = f"Liens de suivi · {t['nom']} · You FR"
    sous_titre = "VA du serveur You FR seulement · " + f"{len(lignes)} VA"
    if solo:
        titre = f"Mes stats · {t['nom']}"
        sous_titre = e(lignes[0]["pseudo"]) if lignes else "aucune ligne"
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">'
        f'<meta name="color-scheme" content="dark">{rafraichir}<title>{e(titre)}</title>'
        f'<style>{CSS}</style></head><body>'
        '<div class="marque">MyPuls · You FR</div>'
        f'<div class="tete">{entete_pp}<div><h1>{e(titre)}</h1>'
        f'<p class="sous"><b>Du {_jc(du)} au {_jc(au)}</b> · {sous_titre}</p></div></div>'
        + (f'<nav class="models" aria-label="Models">{models}</nav>' if models else "") +
        f'<form class="periode" method="get">{caches}'
        f'<input type="date" name="du" value="{du}" max="{auj.isoformat()}" aria-label="Date de début">'
        f'<span class="faible">→</span>'
        f'<input type="date" name="au" value="{au}" max="{auj.isoformat()}" aria-label="Date de fin">'
        f'<button type="submit">OK</button></form>'
        f'<nav class="raccourcis" aria-label="Périodes">{rac}</nav>'
        f'{avert}{ajout}'
        '<div class="boite"><table><thead><tr>'
        + _th("nom", "VA", num=False)
        + _th("clics", "Clics", titre="Clics sur les pages du VA (preess.me + GetMySocial), tous pays")
        + _th("visites", "Clics OF/MYM", titre="Clics sur les boutons OnlyFans / MYM (MyPuls)")
        + _th("subs", "Subs", titre="Nouveaux abonnés des trackings du VA (MyPuls), OF + MYM")
        + _th("cvr", "CVR", titre="Subs ÷ clics des pages du VA")
        + f'</tr></thead><tbody>{"".join(corps)}</tbody>{pied}</table></div>'
        '<p class="note">Subs : MyPuls, OnlyFans et MYM, bornes incluses (heure de Paris). '
        'Clics : pages preess.me (relevées toutes les 10 min) + GetMySocial. '
        'CVR = subs ÷ clics des pages. Chiffres relus toutes les 15 min.</p>'
        '</body></html>')


def page(args: Mapping[str, Any], cle: str = "", guild: Any = None, admin: bool = False) -> str:
    """La page de ?c=fr-<model>. Ne lève jamais. `admin` : le formulaire des
    liens à la main (session admin du site, jamais la seule clé des VA)."""
    model = page_de(args.get("c"))
    solo = None
    if args.get("va"):
        # page perso « 📊 Mes stats » : sa ligne seule, jeton vérifié par la
        # route ET ici (jamais la ligne d'un autre sur un jeton faux)
        if not jeton_valide(args.get("va"), model, args.get("t")):
            return "Lien invalide."
        solo = (str(args.get("va")), str(args.get("t")))
    try:
        du, au = periode(args)
        t = dict(tableau(model, du, au, guild))
        if solo:
            t["lignes"] = [x for x in t["lignes"] if str(x.get("uid")) == solo[0]]
            # rien qui nomme les autres VA (« Sans le rôle … : a, b, c »)
            t["avert"] = [a for a in t["avert"]
                          if a.startswith(("MyPuls", "Subs non lus", "Clics GetMySocial", "Clics preess"))]
        return page_html(t, cle=cle, tri=str(args.get("tri") or "subs"),
                         sens=str(args.get("sens") or "desc"), admin=admin,
                         message=str(args.get("m") or "")[:400], solo=solo)
    except Exception as ex:                                  # noqa: BLE001
        auj = _aujourdhui().isoformat()
        return page_html({"model": model or "amelia", "nom": PAGES.get(model, {}).get("nom", "?"),
                          "du": auj, "au": auj, "lignes": [],
                          "avert": [f"La page n'a pas pu être construite : {type(ex).__name__} : {ex}"]},
                         cle=cle)
