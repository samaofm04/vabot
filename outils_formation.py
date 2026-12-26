# -*- coding: utf-8 -*-
"""outils_formation.py — Ajouter une formation ou un cas pratique, sur YouLab AGENCY.

Proprietaire, 26/12/2026 (dicte) : « les cas pratiques, je mets une video et je
detaille ce qui se passe dans la video pour aider les chatteurs : pourquoi ce
mec n'a pas vendu, qu'est-ce qui fait que ca marche bien [...] mets-moi un truc
pour rajouter les trucs moi-meme, dans les outils, mais un outil juste pour moi
[...] outils formation, outils cas pratiques ».

Deux salons dans 🧰 OUTILS, un bouton chacun, pour LUI seul. Le formulaire
prend une video ou un lien, et son explication ; le bot publie dans
【🎓】-formations ou 🎯・cas-pratiques.

Un bot n'envoie pas plus de 10 Mo : au-dela, l'explication part quand meme (il
l'a deja ecrite) et la reponse lui dit de glisser la video lui-meme.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

PREFIXE = "ofo:"
ETAT = Path(__file__).resolve().parent / "data" / "outils_formation.json"
PROPRIETAIRE = "479005370438778891"                     # yous1m
OCTETS = 9 * 1024 * 1024
VIOLET = 0x8B5CF6
TYPES = {
    "formation": {"outil": "🎓・outil-formation", "bouton": "Ajouter une formation", "emoji": "🎓", "vers": "1506792296035913909",
                  "titre": "Ex : Bien démarrer une conversation",
                  "textes": [("texte", "La formation", "Ce que les chatteurs doivent retenir", True)]},
    "cas": {"outil": "🎯・outil-cas-pratiques", "bouton": "Ajouter un cas pratique", "emoji": "🎯", "vers": "1586460829039988912",
            "titre": "Ex : Pourquoi il n’a pas vendu",
            "textes": [("situation", "Ce qui se passe dans la vidéo", "Le fan dit…, le chatteur répond…", True),
                       ("conseil", "Pourquoi ça marche, ou pas", "Ce qu’il fallait faire, le conseil à retenir", False)]},
}

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[outils-formation] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("salons", {})
    d.setdefault("boutons", {})
    return d


def installer() -> None:
    """Les deux salons et leur bouton. Ne cree que ce qui manque."""
    import demandes_custom
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if all(d["boutons"].get(k) for k in TYPES):
            return
        gid, categorie = pt.guilde(), demandes_custom.etat()["salons"].get("categorie")
        c, moi = pt._api("GET", "/users/@me")
        if not gid or not categorie or c != 200 or not isinstance(moi, dict):
            raise RuntimeError(f"serveur, dossier OUTILS ou bot introuvable ({c})")
        lire = str(pt.VIEW | pt.HISTORY)
        droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
                  {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"},
                  {"id": PROPRIETAIRE, "type": 1, "allow": lire, "deny": "0"}]
        for k, t in TYPES.items():
            if not d["salons"].get(k):
                c, s = pt._api("POST", f"/guilds/{gid}/channels", json={"name": t["outil"], "type": 0, "parent_id": categorie,
                                                                        "permission_overwrites": droits})
                if c not in (200, 201) or not isinstance(s, dict):
                    raise RuntimeError(f"création de {t['outil']} refusée ({c})")
                d["salons"][k] = str(s["id"])
                safe_json.write(str(ETAT), d)
            if not d["boutons"].get(k):
                c, m = pt._api("POST", f"/channels/{d['salons'][k]}/messages", json={"components": [{"type": 1, "components": [
                    {"type": 2, "style": 1, "label": t["bouton"], "emoji": {"name": t["emoji"]}, "custom_id": f"{PREFIXE}ajout:{k}"}]}]})
                if c not in (200, 201) or not isinstance(m, dict):
                    raise RuntimeError(f"bouton refusé ({c})")
                d["boutons"][k] = str(m["id"])
                safe_json.write(str(ETAT), d)


def un_tour() -> None:
    try:
        installer()
        dire("installation", "")
    except Exception as e:                              # noqa: BLE001
        dire("installation", f"installation : {type(e).__name__}: {e}")


def formulaire(k: str) -> Dict[str, Any]:
    t = TYPES[k]
    cases = [{"type": 18, "label": "Titre", "component": {"type": 4, "custom_id": "titre", "style": 1, "required": True,
                                                          "max_length": 100, "placeholder": t["titre"]}},
             {"type": 18, "label": "Vidéo", "description": "9 Mo au plus. Plus lourd : mets un lien, ou glisse-la toi-même dans le salon.",
              "component": {"type": 19, "custom_id": "video", "min_values": 0, "max_values": 1, "required": False}},
             {"type": 18, "label": "Ou un lien", "component": {"type": 4, "custom_id": "lien", "style": 1, "required": False,
                                                               "max_length": 400, "placeholder": "https://…"}}]
    for cid, titre, exemple, requis in t["textes"]:
        cases.append({"type": 18, "label": titre, "component": {"type": 4, "custom_id": cid, "style": 2, "required": requis,
                                                                "max_length": 3500 if len(t["textes"]) == 1 else 1900, "placeholder": exemple}})
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi:{k}", "title": t["bouton"], "components": cases}}


def publier(k: str, champs: Dict[str, str], video: Optional[Dict[str, Any]]) -> str:
    """Pose le message ; rend ce que le proprietaire lit."""
    import fiches_chatteurs
    import pointage_discord as pt
    t, souci = TYPES[k], ""
    if len(t["textes"]) == 1:
        texte = champs.get("texte") or ""
    else:
        texte = "\n\n".join(f"**{titre}**\n{champs[cid]}" for cid, titre, _e, _r in t["textes"] if champs.get(cid))
    corps: Dict[str, Any] = {"embeds": [{"title": f"{t['emoji']} {champs['titre']}", "description": texte, "color": VIOLET}],
                             "allowed_mentions": {"parse": []}}
    if champs.get("lien"):
        corps["content"] = champs["lien"]               # hors de l'encadre : Discord en montre l'apercu
    kw: Dict[str, Any] = {"json": corps}
    if video:
        nom = str(video.get("filename") or "video.mp4")
        poids = int(video.get("size") or 0)
        if poids > OCTETS:
            souci = f"\n⚠️ La vidéo fait {poids / 1048576:.0f} Mo, trop lourd pour le bot : glisse-la toi-même dans <#{t['vers']}>."
        else:
            try:
                octets = fiches_chatteurs._telecharger(video)
                kw = {"data": {"payload_json": json.dumps({**corps, "attachments": [{"id": 0, "filename": nom}]})},
                      "files": {"files[0]": (nom, octets, str(video.get("content_type") or "application/octet-stream"))}}
            except Exception as e:                      # noqa: BLE001
                print(f"[outils-formation] vidéo illisible : {type(e).__name__}", flush=True)
                souci = f"\n⚠️ Je n’ai pas pu lire la vidéo : glisse-la toi-même dans <#{t['vers']}>."
    code, m = pt._api("POST", f"/channels/{t['vers']}/messages", **kw)
    if code == 413 and "files" in kw:
        souci = f"\n⚠️ Vidéo trop lourde pour le bot : glisse-la toi-même dans <#{t['vers']}>."
        code, m = pt._api("POST", f"/channels/{t['vers']}/messages", json=corps)
    if code not in (200, 201):
        # il recopie son texte au lieu de tout retaper
        return f"❌ Discord a refusé ({code}). Ton texte, pour ne rien perdre :\n\n{texte}"[:2000]
    return f"✅ Publié dans <#{t['vers']}>.{souci}"


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None

    def rep(t):
        return {"type": 4, "data": {"content": t, "flags": 64}}

    if str(((charge.get("member") or {}).get("user") or {}).get("id") or "") != PROPRIETAIRE:
        return rep("Cet outil est réservé à You.")
    action, _, k = cid[len(PREFIXE):].partition(":")
    if k not in TYPES:
        return rep("Bouton inconnu.")
    if action == "ajout" and charge["type"] == 3:
        return formulaire(k)
    if action != "envoi" or charge["type"] != 5:
        return rep("Bouton inconnu.")
    champs, fichiers = {}, []                           # type: Dict[str, str], List[str]
    for c in data.get("components") or []:
        x = c.get("component") or {}
        if x.get("custom_id") == "video":
            fichiers = [str(i) for i in x.get("values") or []]
        else:
            champs[str(x.get("custom_id"))] = str(x.get("value") or "").strip()
    if not champs.get("titre") or not champs.get(TYPES[k]["textes"][0][0]):
        return rep("❌ Il manque le titre ou l’explication, recommence.")
    if champs.get("lien") and not champs["lien"].startswith(("https://", "http://")):
        champs["lien"] = "https://" + champs["lien"]
    pieces = ((data.get("resolved") or {}).get("attachments") or {})
    video = next((pieces[i] for i in fichiers if isinstance(pieces.get(i), dict)), None)
    import verif_discord as vd

    def travail():
        try:
            texte = publier(k, champs, video)
        except Exception as e:                          # noqa: BLE001
            print(f"[outils-formation] envoi : {type(e).__name__}: {e}", flush=True)
            texte = "❌ Erreur pendant l’envoi. Regarde dans le salon avant de recommencer."
        for _ in range(4):
            code, _r = vd.api("PATCH", f"/webhooks/{vd.app_de_reponse(charge)}/{charge.get('token')}/messages/@original",
                              json={"content": texte, "allowed_mentions": {"parse": []}})
            if code != 404:                             # 404 : plus rapide que l'accuse de reception
                break
            time.sleep(1)
    vd._EN_FOND(travail)
    return {"type": 5, "data": {"flags": 64}}
