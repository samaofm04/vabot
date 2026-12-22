# -*- coding: utf-8 -*-
"""subs_prives.py — le salon prive ou le proprietaire voit les subs de tous les
VA de TRUST INSTAGRAM.

Proprietaire, 22/12/2026 : « est-ce que tu peux aussi faire un truc en prive ?
[…] Ou je vois les subs de tout le monde, moi. »

Appele par alertes_subs.tour() avec SA lecture de MyPuls (pas une de plus,
sauf une par jour, voir _ouvrir_le_jour) :
- UN message par sub (« une espece d'alerte un par un. Genre, plus un pour
  lui, plus un pour lui », 22/12/2026) : le VA, la model, son total du jour.
  MyPuls en apporte des dizaines d'un coup : ils entrent dans une file ecrite
  sur disque, vidée un par un (_vider) ;
- un tableau du jour epingle, modifie sur place.

Independant du mode de alertes_subs : rien ici n'arrive chez un VA. Lu des
roles BOSS et 🛡️ Manager (« uniquement les boss et les managers ont acces a
ca », 22/12/2026) ; ni les VA, ni 🤝 Helper. Un sub sans VA (tracking « Instagram VA … » d'aucune fiche, de
plusieurs, ou au nom d'un autre) est montre a part. Les trackings Twitter,
Threads et Elite de Lia ne sont pas des subs de ce serveur : pas comptes.
"""
from __future__ import annotations

import datetime as dt
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
ETAT_FICHIER = DATA_DIR / "subs_prives.json"
NOM_SALON = "🔒・subs-de-tous"
#: Les roles qui le lisent : leur nom entier, sans emoji (« 🛡️ Manager »).
ROLES = ("boss", "manager")
VOIR, ECRIRE, GERER, LIENS, HISTORIQUE = 1 << 10, 1 << 11, 1 << 13, 1 << 14, 1 << 16
SILENCIEUX = 1 << 12                # SUPPRESS_NOTIFICATIONS : ni son ni bulle
TEXTE_MAX = 3900                    # un encart Discord : 4096
#: Discord admet 5 messages par 5 s dans un salon. 100 par passage : au plus
#: deux minutes et demie, le reste attend le passage suivant dans la file.
PAUSE_S, PAR_PASSAGE = 1.5, 100
_PREFIXE = re.compile(r"^\s*instagram va\b", re.I)


def _dire(cle: str, texte: str) -> None:
    import alertes_subs
    alertes_subs._dire("prive:" + cle, f"salon privé : {texte}" if texte else "")


def _api(methode: str, chemin: str, **kw) -> Tuple[int, Any]:
    import alertes_subs
    from verif_discord import api
    return api(methode, chemin, gid=alertes_subs.GID, **kw)


def _etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT_FICHIER, default=None)
    d = d if isinstance(d, dict) else {}
    for k, v in (("salon", ""), ("tableau", ""), ("jour", ""), ("base", {}), ("vus", {}), ("file", [])):
        d.setdefault(k, v)
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    if not safe_json.write(ETAT_FICHIER, d):
        raise RuntimeError(f"{ETAT_FICHIER.name} non ecrit")


# ─── le salon ────────────────────────────────────────────────────────────
def _creer_salon(d: Dict[str, Any], salons: Dict[str, Dict[str, Any]]) -> None:
    """Cree le salon, une seule fois. Supprime a la main, il n'est pas refait."""
    import alertes_subs
    if any(str(c.get("name")) == NOM_SALON for c in salons.values()):
        raise RuntimeError(f"un salon {NOM_SALON} existe déjà, pas doublé")
    code, roles = _api("GET", f"/guilds/{alertes_subs.GID}/roles")
    import salons_perso
    ids = [[str(x["id"]) for x in roles if salons_perso._mots(x.get("name")) == {nom}] for nom in ROLES] \
        if code == 200 and isinstance(roles, list) else []
    code, moi = _api("GET", "/users/@me")
    if not ids or any(len(x) != 1 for x in ids) or code != 200 or not str((moi or {}).get("id") or "").isdigit():
        raise RuntimeError("rôle BOSS ou Manager absent ou en double, ou bot introuvable : salon non créé")
    categorie = next((i for i, c in salons.items()
                      if c.get("type") == 4 and "STAFF" in str(c.get("name")).upper()), None)
    corps = {"name": NOM_SALON, "type": 0, "permission_overwrites": [
        {"id": alertes_subs.GID, "type": 0, "allow": "0", "deny": str(VOIR)},
        *({"id": x[0], "type": 0, "allow": str(VOIR | HISTORIQUE), "deny": str(ECRIRE)} for x in ids),
        {"id": str(moi["id"]), "type": 1, "allow": str(VOIR | ECRIRE | GERER | LIENS | HISTORIQUE), "deny": "0"}]}
    if categorie:
        corps["parent_id"] = categorie
    code, s = _api("POST", f"/guilds/{alertes_subs.GID}/channels", json=corps)
    if code not in (200, 201) or not isinstance(s, dict) or not s.get("id"):
        raise RuntimeError(f"création refusée par Discord ({code})")
    d["salon"] = str(s["id"])
    _ecrire(d)
    voient = {str(o.get("id")) for o in s.get("permission_overwrites") or [] if int(str(o.get("allow") or 0)) & VOIR}
    ferme = any(str(o.get("id")) == alertes_subs.GID and int(str(o.get("deny") or 0)) & VOIR
                for o in s.get("permission_overwrites") or [])
    if not ferme or voient != {x[0] for x in ids} | {str(moi["id"])}:
        raise RuntimeError(f"droits du salon {d['salon']} différents de ceux demandés : à vérifier à la main")
    print(f"[alertes-subs] salon privé {NOM_SALON} créé ({d['salon']}), lu des rôles BOSS et Manager", flush=True)


# ─── qui a fait quoi ─────────────────────────────────────────────────────
def _model(t: str) -> str:
    import podium_discord as pod
    import revenus_segments
    page = t.split("/", 1)[0]
    return next((nom for nom, p in revenus_segments.COMPTES_OF.values() if pod.pseudo_of(p) == page), page)


def groupes(vus_mp: Dict[str, Dict[str, Any]], r: Dict[str, Any]) -> List[Dict[str, Any]]:
    """[{cle, nom, trackings, quand, orphelin}] : chaque VA, puis chaque
    tracking de TRUST INSTAGRAM qui n'est a personne."""
    out = [{"nom": f"VA {v['numero']} · {v['pseudo']}", "trackings": v["trackings"],
            "quand": v["quand"], "orphelin": False} for v in r["vas"] if v["trackings"]]
    pris = {t for g in out for t in g["trackings"]}
    seuls = {t for v in r["vas"] for t in v["autres"]}
    seuls |= {t for t, x in vus_mp.items() if _PREFIXE.match(str(x.get("nom") or ""))}
    out += [{"nom": str(vus_mp[t].get("nom") or t), "trackings": [t], "quand": 0.0, "orphelin": True}
            for t in sorted(seuls - pris)]
    return out


def _ouvrir_le_jour(d: Dict[str, Any], jour: str) -> bool:
    """La base du jour : le cumul de chaque tracking a minuit, tel que MyPuls le
    compte (cumul - subs du jour). La seule lecture en plus, une fois par jour :
    partir du cumul au premier passage aurait oublie tout ce qui precede un
    redemarrage, et montre 0 le jour de l'installation."""
    import podium_discord as pod
    vus, raison = pod._lire_mypuls(jour, jour)
    if not vus:
        _dire("jour", f"subs du jour illisibles ({raison}), repris au prochain passage")
        return False
    _dire("jour", "")
    d["base"] = {t: int(x["subs_total"]) - int(x.get("subs") or 0)
                 for t, x in vus.items() if x.get("subs_total") is not None}
    d["jour"] = jour
    return True


# ─── les textes ──────────────────────────────────────────────────────────
def _echappe(t: str) -> str:
    return re.sub(r"([\\*_~`|\[\]()<>#@])", r"\\\1", t)[:70]


def _tenir(lignes: List[str], reste) -> str:
    """Les lignes qui tiennent dans l'encart, puis `reste(nombre non montre)`."""
    out, n = [], 0
    for i, l in enumerate(lignes):
        if n + len(l) + 1 > TEXTE_MAX:
            return "\n".join(out + [reste(i)])
        out.append(l)
        n += len(l) + 1
    return "\n".join(out)


def _s(n: int) -> str:
    return f"{n} sub{'s' if n > 1 else ''}"


def message(x: Dict[str, Any], jour: str) -> Dict[str, Any]:
    # l'arobase du fan : « est-ce que tu peux aussi mettre l'arobase des fans »
    fan = f" · @{_echappe(x['fan'])}" if x.get("fan") else ""
    quand = "aujourd’hui" if x["date"] == jour else f"le {x['date'][8:10]}/{x['date'][5:7]}"
    tete = "⚠️ +1 · sans VA" if x["orphelin"] else "💸 +1"
    return {"flags": SILENCIEUX, "allowed_mentions": {"parse": []},
            "content": f"{tete} · {_echappe(x['nom'])}{fan} · {x['model']} · {x['n']} {quand}"}


def tableau(gs: List[Dict[str, Any]], jour: str, heure: str) -> Dict[str, Any]:
    vas = sorted((g for g in gs if g["jour"] and not g["orphelin"]), key=lambda g: (-g["jour"], g["nom"]))
    seuls = sum(g["jour"] for g in gs if g["orphelin"])
    total = sum(g["jour"] for g in vas) + seuls
    corps = _tenir([f"**{g['jour']}** · {_echappe(g['nom'])}" for g in vas],
                   lambda i: f"… et {len(vas) - i} autres VA : {_s(sum(g['jour'] for g in vas[i:]))}")
    return {"allowed_mentions": {"parse": []}, "embeds": [{
        "color": 0xF1C40F, "title": f"📊 {jour[8:10]}/{jour[5:7]} · {_s(total)} · {len(vas)} VA",
        "description": (corps or "Aucun sub pour l’instant") + f"\n\n⚠️ Sans VA : **{seuls}**",
        "footer": {"text": f"À jour à {heure}"}}]}


# ─── un passage ──────────────────────────────────────────────────────────
def _poser_tableau(d: Dict[str, Any], corps: Dict[str, Any]) -> None:
    chemin = f"/channels/{d['salon']}/messages"
    if d["tableau"]:
        code, _ = _api("PATCH", f"{chemin}/{d['tableau']}", json=corps)
        if code == 200:
            _dire("tableau", "")
            return
        if code != 404:                         # panne : le tableau d'avant reste, pas de second
            _dire("tableau", f"tableau non modifié ({code})")
            return
    code, m = _api("POST", chemin, json={**corps, "flags": SILENCIEUX})
    if code not in (200, 201) or not isinstance(m, dict) or not m.get("id"):
        _dire("tableau", f"tableau non posé ({code})")
        return
    d["tableau"] = str(m["id"])
    _ecrire(d)
    import tickets_discord as tk
    tk._epingler_sans_avis(d["salon"], d["tableau"])
    _dire("tableau", "")


def _vider(d: Dict[str, Any], jour: str) -> int:
    """Envoie la file, un sub par message. Retire de la file AVANT l'envoi :
    coupe au milieu, un sub manque plutot que d'etre dit deux fois."""
    dits = 0
    while d["file"] and dits < PAR_PASSAGE:
        if dits:
            time.sleep(PAUSE_S)
        x = d["file"].pop(0)
        _ecrire(d)
        code, _ = _api("POST", f"/channels/{d['salon']}/messages", json=message(x, jour))
        if code == 429:                         # refuse a coup sur : il reste en tete de file
            d["file"].insert(0, x)
            _ecrire(d)
            _dire("envoi", f"Discord limite les envois, {len(d['file'])} en attente")
            return dits
        dits += 1
        _dire("envoi", "" if code in (200, 201) else f"message non confirmé par Discord ({code})")
    return dits


def passage(vus_mp: Dict[str, Dict[str, Any]], r: Dict[str, Any], salons: Dict[str, Dict[str, Any]],
            maintenant: Optional[dt.datetime] = None, fans: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """{neufs, sans_va, total}. Leve sur une panne : l'appelant la dit."""
    import fans_subs
    import podium_discord as pod
    now = maintenant or pod._maintenant()
    jour, heure = now.date().isoformat(), f"{now:%H} h {now:%M}"
    minuit = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    d = _etat()
    if not d["salon"]:
        _creer_salon(d, salons)
    elif d["salon"] not in salons:
        _dire("salon", "supprimé à la main, pas refait")
        return {}
    _dire("salon", "")
    if d["jour"] != jour and not _ouvrir_le_jour(d, jour):
        return {}
    premier, base, vus = not d["vus"], d["base"], d["vus"]
    gs = groupes(vus_mp, r)
    if fans is not None:
        fans_subs.ouvrir_rangs(d, fans)
    fans = fans or {}
    for g in gs:
        g["neufs"], g["jour"], neufs = 0, 0, []
        for t in g["trackings"]:
            if vus_mp[t].get("subs_total") is None:
                continue
            total = int(vus_mp[t]["subs_total"])
            # un tracking jamais vu : son passe n'est pas une nouvelle, sauf
            # celui d'un lien cree aujourd'hui
            depart = 0 if g["quand"] >= minuit else total
            base.setdefault(t, depart)
            if t not in vus:
                vus[t] = total if premier else depart
                if vus[t]:
                    fans_subs.au_bout(d, fans, t)
            g["jour"] += max(0, total - int(base[t]))
            if total > int(vus[t]):
                k = total - int(vus[t])
                g["neufs"] += k
                vus[t] = total
                noms = fans_subs.prendre(d, fans, t, k) if "rangs" in d else [""] * k
                neufs += [{"model": _model(t), "fan": nom} for nom in noms]
        d["file"] += [{"nom": g["nom"], "orphelin": g["orphelin"], "date": jour,
                       "n": max(1, g["jour"] - g["neufs"] + i), **x} for i, x in enumerate(neufs, 1)]
    _ecrire(d)                                  # compteurs et file ensemble : jamais deux fois le meme sub
    _poser_tableau(d, tableau(gs, jour, heure))
    dits = _vider(d, jour)
    return {"neufs": sum(g["neufs"] for g in gs), "dits": dits, "attente": len(d["file"]),
            "total": sum(g["jour"] for g in gs),
            "sans_va": sum(g["jour"] for g in gs if g["orphelin"])}
