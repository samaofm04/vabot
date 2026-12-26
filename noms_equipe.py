# -*- coding: utf-8 -*-
"""noms_equipe.py — Les pseudos de l'equipe sur YouLab AGENCY, et leur liste.

Proprietaire, 26/12/2026 (dicte) : « comprendre automatiquement que c'est
Roronoa, et a cote son horaire, 14h-20h, OF [...] mode automatique [...] une
liste des equipes, liste MYM, liste OF, liste manager : si tu n'as pas bien
compris leur nom, moi je peux l'editer, tout en gardant le 14h-20h [...] pour
les managers, ne mets pas les horaires ».

- un chatteur (role OF ou MYM + role de shift) : « Roronoa · 20h-02h MYM » ;
- un manager : son nom seul ;
- celui qui perd son horaire redevient son nom seul : un horaire faux est pire
  que pas d'horaire ;
- les autres (candidats, anciens, boss) ne sont jamais touches.

LE NOM EST RETENU au premier passage, lu dans l'ancien pseudo, puis ne change
plus que par le crayon : relu a chaque fois, il deriverait. L'ancien pseudo est
garde (« avant »). Discord interdit au bot de renommer quelqu'un dont le role
est au-dessus du sien (BOSS) : ceux-la portent un cadenas dans la liste.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

PREFIXE = "neq:"
ETAT = Path(__file__).resolve().parent / "data" / "noms_equipe.json"
CATEGORIE_STAFF = "1508060921581277294"
MANAGERS = ("MANAGEW CHETTEW", "MANAGER OF", "MANAGER MYM", "MINI BOSS")
LISTES = {"MYM": ("📋・liste-chatteurs-mym", "Chatteurs MYM", 0x2A8CF4), "OF": ("📋・liste-chatteurs-of", "Chatteurs OnlyFans", 0x00AFE8),
          "MANAGERS": ("📋・liste-managers", "Managers", 0xF59E0B)}
PAR_MESSAGE = 12                # 3 elements par ligne, et Discord en refuse plus de 40 par message
PLATEFORMES = {"CHATTER OF": "OF", "CHETTER MYM": "MYM"}
MAXI = 32                       # Discord refuse un pseudo plus long
_TITRES = re.compile(r"\b(manage[rw]|mini[\s-]?boss|boss|candidat|chatteu[rs]e?|chatter)\b[\s/|:·-]*", re.I)

_VERROU = threading.RLock()     # le fichier
_PASSAGE = threading.Lock()     # Discord, lent : jamais sous _VERROU
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[noms-equipe] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("racines", "avant", "poses", "fermes", "salons", "messages"):
        d.setdefault(k, {})
    return d


def _changer(f) -> None:
    with _VERROU:
        d = etat()
        f(d)
        safe_json.write(str(ETAT), d)


# ─── comprendre un nom ───────────────────────────────────────────────────────

def racine(nick, affiche, pseudo) -> str:
    """« ✅ 🃏MANAGER / Ghost » -> « Ghost », « 𝓞𝓓𝓘𝓝 » -> « Odin »,
    « roronoa06243 » -> « Roronoa »."""
    import planning_roles
    for brut in (nick, affiche, re.sub(r"[\d_.]+$", "", str(pseudo or ""))):
        t = _TITRES.sub("", unicodedata.normalize("NFKC", str(brut or ""))).strip()
        if not t:
            continue
        mots = planning_roles.nom_propre(t).split()
        # « Andy assistant du boss », « Phanuel le possédée » : le prenom s'arrete
        # au premier mot sans majuscule
        n = next((i for i, m in enumerate(mots) if i and m.islower()), len(mots))
        nom = " ".join(mots[:min(n, 2)])
        if sum(c.isalpha() for c in nom) < 2 or any(c.isdigit() for c in nom):
            continue
        return nom.title() if nom.isupper() or nom.islower() else nom
    return str(pseudo or "")


def pseudo_voulu(nom: str, suite: str) -> str:
    if not suite:
        return nom[:MAXI]
    place = MAXI - len(suite) - 3
    if len(nom) > place:                                # un mot entier de moins plutot qu'un mot coupe
        court = nom.rsplit(" ", 1)[0]
        nom = court if len(court) <= place else nom[:place].rstrip()
    return f"{nom} · {suite}"


def ranger(membres: List[Dict[str, Any]], roles: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    """{uid: {liste, suite, shifts}} de ceux qui ont un nom a tenir."""
    import pointage_discord as pt
    res = {}
    for m in membres:
        u = m.get("user") or {}
        if u.get("bot"):
            continue
        noms = [roles.get(str(r), "").strip() for r in m.get("roles") or []]
        hauts = {n.upper() for n in noms}
        plats = sorted({PLATEFORMES[n] for n in hauts if n in PLATEFORMES}, reverse=True)
        shifts = sorted(n for n in noms if pt.shift_du_role(n))
        if hauts & set(MANAGERS):
            de = [p for p in ("OF", "MYM") if f"MANAGER {p}" in hauts]
            res[str(u["id"])] = {"listes": ["MANAGERS"], "suite": "", "shifts": [], "detail": " + ".join(de)}
        elif plats and shifts:
            res[str(u["id"])] = {"listes": plats, "suite": "/".join(shifts) + " " + "/".join(plats), "shifts": shifts, "detail": ""}
        elif shifts:
            res[str(u["id"])] = {"listes": [], "suite": "", "shifts": shifts, "detail": ""}
    return res


# ─── le salon et les listes ──────────────────────────────────────────────────

def installer(gid: str, moi: str) -> Dict[str, str]:
    """« Liste chatteurs MYM, liste chatteurs OF » : un salon par liste."""
    import pointage_discord as pt
    salons = dict(etat()["salons"])
    if all(salons.get(k) for k in LISTES):
        return salons
    droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
              {"id": moi, "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]
    for n in ("BOSS",) + MANAGERS:
        rid = pt._id_role(n)
        if not rid:
            raise RuntimeError(f"rôle {n} introuvable")
        droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    for k, (nom, _t, _c) in LISTES.items():
        if salons.get(k):
            continue
        c, s = pt._api("POST", f"/guilds/{gid}/channels", json={"name": nom, "type": 0, "parent_id": CATEGORIE_STAFF, "permission_overwrites": droits})
        if c not in (200, 201) or not isinstance(s, dict):
            raise RuntimeError(f"création de {nom} refusée ({c})")
        salons[k] = str(s["id"])
        _changer(lambda d: d["salons"].__setitem__(k, salons[k]))
    return salons


def _liste(cle: str, gens: List[Dict[str, Any]], sans_role: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Une ligne par personne, son crayon au bout (26/12/2026 : « directement,
    il y a un pinceau qui peut les modifier, une ligne par personne »). Rend
    autant de messages qu'il en faut."""
    _nom, titre, couleur = LISTES[cle]

    def texte(x):
        return {"type": 10, "content": x}
    pages = [gens[i:i + PAR_MESSAGE] for i in range(0, len(gens), PAR_MESSAGE)] or [[]]
    corps = []
    for n, page in enumerate(pages):
        blocs = [texte(f"## {titre} · {len(gens)}")] if n == 0 else []
        for g in page:
            suite = " · ".join(x for x in (g["shift"], g["detail"], f"<@{g['uid']}>") if x)
            blocs.append({"type": 9, "components": [texte(f"**{g['nom']}**{' 🔒' if g['ferme'] else ''} · {suite}")],
                          "accessory": {"type": 2, "style": 2, "emoji": {"name": "✏️"}, "custom_id": f"{PREFIXE}nom:{g['uid']}"}})
        if not gens:
            blocs.append(texte("Personne."))
        if n == len(pages) - 1 and cle == "MANAGERS":
            notes = []
            if any(g["ferme"] for g in gens):
                notes.append("🔒 Le bot ne peut pas le renommer : son rôle est au-dessus du sien.")
            if sans_role:
                notes.append("⚠️ **Un horaire, mais pas de rôle OF ou MYM :** " + ", ".join(f"<@{g['uid']}>" for g in sans_role[:60]))
            if notes:
                blocs.append(texte("\n".join(notes)))
        corps.append({"flags": 1 << 15, "components": [{"type": 17, "accent_color": couleur, "components": blocs}]})
    return corps


def un_tour() -> Dict[str, int]:
    """Appele toutes les 5 minutes par le site, et apres chaque nom modifie."""
    import pointage_discord as pt
    import sfs_discord
    with _PASSAGE:
        gid = pt.guilde()
        roles = pt.roles()
        c, moi = pt._api("GET", "/users/@me")
        # 267 membres le 26/12/2026 ; Discord en rend 1000 au plus par appel
        c2, membres = pt._api("GET", f"/guilds/{gid}/members?limit=1000") if gid else (0, None)
        c3, details = pt._api("GET", f"/guilds/{gid}/roles") if gid else (0, None)
        if not roles or c != 200 or c2 != 200 or c3 != 200 or not isinstance(membres, list) or not membres:
            raise RuntimeError(f"serveur illisible ({c}, {c2}, {c3})")
        rang = {str(r["id"]): int(r.get("position") or 0) for r in details}

        def hauteur(m):
            return max([rang.get(str(r), 0) for r in m.get("roles") or []] or [0])
        a_moi = max([hauteur(m) for m in membres if str(m["user"]["id"]) == str(moi["id"])] or [0])
        ranges, d = ranger(membres, roles), etat()
        bilan = {"changes": 0, "refuses": 0}
        listes: Dict[str, List[Dict[str, Any]]] = {k: [] for k in LISTES}
        sans_role = []
        for m in membres:
            u, uid = m["user"], str(m["user"]["id"])
            r = ranges.get(uid)
            if r is None or (not r["listes"] and uid not in d["poses"]):
                if r is None and uid in d["poses"]:
                    r = {"listes": [], "suite": "", "shifts": [], "detail": ""}
                else:
                    if r:
                        sans_role.append({"uid": uid})
                    continue
            nom = d["racines"].get(uid)
            if not nom:
                nom = racine(m.get("nick"), u.get("global_name"), u.get("username"))
                _changer(lambda x: x["racines"].__setitem__(uid, nom))
            if not r["listes"] and r["shifts"]:
                sans_role.append({"uid": uid})
            ferme = hauteur(m) >= a_moi
            for cle in r["listes"]:
                listes[cle].append({"uid": uid, "nom": nom, "ferme": ferme, "shift": "/".join(r["shifts"]), "detail": r["detail"]})
            voulu = pseudo_voulu(nom, r["suite"])
            if ferme:
                continue
            if m.get("nick") != voulu:
                # l'ancien pseudo AVANT de l'ecraser, et une seule fois
                _changer(lambda x: x["avant"].setdefault(uid, m.get("nick")))
                code = pt._api("PATCH", f"/guilds/{gid}/members/{uid}", json={"nick": voulu})[0]
                if code not in (200, 204):
                    bilan["refuses"] += 1
                    dire(uid, f"pseudo de {nom} refusé ({code})")
                    continue
                dire(uid, "")
                bilan["changes"] += 1
                time.sleep(0.3)
            if r["listes"] and d["poses"].get(uid) != voulu:
                _changer(lambda x: x["poses"].__setitem__(uid, voulu))
            elif not r["listes"]:
                _changer(lambda x: x["poses"].pop(uid, None))
        fermes = {g["uid"]: True for l in listes.values() for g in l if g["ferme"]}
        if fermes != d["fermes"]:
            _changer(lambda x: x.__setitem__("fermes", fermes))
        salons = installer(gid, str(moi["id"]))
        for cle, gens in listes.items():
            gens.sort(key=lambda g: (g["shift"], g["nom"].lower()))
            vieux = [x for x in d["messages"].get(cle) or [] if isinstance(x, dict)]
            poses = []
            for n, corps in enumerate(_liste(cle, gens, sans_role)):
                avant = vieux[n] if n < len(vieux) else {}
                empreinte = repr(corps)
                if not (avant.get("id") and avant.get("empreinte") == empreinte):
                    avant = {"id": sfs_discord._envoyer(salons[cle], avant.get("id") or "", corps), "empreinte": empreinte}
                poses.append(avant)
                reste = poses + vieux[n + 1:]           # note a chaque message : une panne au milieu n'en double aucun
                if reste != (etat()["messages"].get(cle) or []):
                    _changer(lambda x: x["messages"].__setitem__(cle, reste))
            for trop in vieux[len(poses):]:             # la liste a raccourci
                sfs_discord._retirer(salons[cle], trop["id"])
            if len(vieux) > len(poses):
                _changer(lambda x: x["messages"].__setitem__(cle, poses))
        return bilan


def _tour_dit() -> None:
    try:
        un_tour()
        dire("tour", "")
    except Exception as e:                              # noqa: BLE001
        dire("tour", f"passage en erreur : {type(e).__name__}: {e}")


# ─── le crayon ───────────────────────────────────────────────────────────────

def _boss(membre: Dict[str, Any]) -> bool:
    """« Moi, je peux l'editer » : les BOSS seulement."""
    import pointage_discord as pt
    noms = pt.roles()
    return any(noms.get(str(r), "").strip().upper() == "BOSS" for r in membre.get("roles") or [])


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None

    def rep(t):
        return {"type": 4, "data": {"content": t, "flags": 64}}

    if not _boss(charge.get("member") or {}):
        return rep("Réservé aux boss.")
    action, _, cible = cid[len(PREFIXE):].partition(":")
    d = etat()
    if action == "nom" and charge["type"] == 3:
        uid = cible
        nom = d["racines"].get(uid)
        if not nom:
            return rep("Je ne trouve plus cette personne, recommence.")
        return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi:{uid}", "title": "Modifier un nom", "components": [
            {"type": 18, "label": "Son nom, sans l’horaire", "description": "L’horaire et OF / MYM s’ajoutent tout seuls.",
             "component": {"type": 4, "custom_id": "nom", "style": 1, "required": True, "min_length": 1, "max_length": 20, "value": nom[:20]}}]}}
    if action != "envoi" or charge["type"] != 5 or cible not in d["racines"]:
        return rep("Bouton inconnu.")
    nouveau = " ".join(next((str(c["component"].get("value") or "") for c in data.get("components") or [] if c.get("component")), "").split())
    if not nouveau:
        return rep("❌ Le nom est vide, rien n’a changé.")
    _changer(lambda x: x["racines"].__setitem__(cible, nouveau))
    # renommer et refaire les listes prend plus que les 3 s d'un clic
    threading.Thread(target=_tour_dit, daemon=True).start()
    if d["fermes"].get(cible):
        return rep(f"✅ **{nouveau}** est noté dans la liste. Son pseudo Discord ne bouge pas : son rôle est au-dessus de celui du bot.")
    return rep(f"✅ **{nouveau}** : son pseudo change dans quelques secondes.")
