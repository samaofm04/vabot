# -*- coding: utf-8 -*-
"""envois_discord.py — Push et mass DM, jour par jour, sur YouLab AGENCY.

Proprietaire, 26/12/2026 (dicte) : « ca serait bien de faire ca aussi pour les
push et mass DM, pour que je puisse voir tout ce qui se passe : envoyes, pas
envoyes, jour par jour. Et a la fin la journee devient une espece de resume. »

📣・envois-of et 📣・envois-mym : UN message par jour, modifie sur place. Pendant
la journee : chaque envoi de chaque model (parti, prevu, pas parti). Une fois la
journee finie, le meme message devient son resume.

« PAS PARTI » : prevu, l'heure est passee depuis PAS_PARTI_MIN et rien n'est
sorti. Il faut donc se souvenir de ce qui etait prevu (la file de MyPuls ne rend
que l'avenir) : `prevus`, garde par jour. Les releves passent toutes les 30 min,
d'ou l'attente avant de l'affirmer.

UN RELEVE RATE N'EST PAS « RIEN ENVOYE » : le compte garde sa derniere lecture.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "envois_discord.json"
CATEGORIE = "📣 PUSH ET MASS DM"
SALONS = {"OF": "📣・envois-of", "MYM": "📣・envois-mym"}
LECTEURS = {"OF": ("MANAGER OF", "MANAGEW CHETTEW", "BOSS"), "MYM": ("MANAGER MYM", "MANAGEW CHETTEW", "BOSS")}
COULEURS = {"OF": 0x00AFE8, "MYM": 0x2A8CF4}
PAS_PARTI_MIN = 75
MEME_ENVOI_MIN = 30             # 19h00 prevu part a 19h03
RESUME_JUSQU_A_H = 12           # les vues montent encore le lendemain matin

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[envois-discord] {texte}", flush=True)


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("salons", "jours"):
        d.setdefault(k, {})
    return d


def _plat(t: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(t or "").lower())[:40]


def _min(t: str) -> int:
    h, m = (int(x) for x in t.split(":")[:2])
    return h * 60 + m


def meme(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Le prevu `a` et le parti `b` : meme genre, meme texte, meme heure a peu pres."""
    x, y = _plat(a["texte"]), _plat(b["texte"])
    pareil = x == y or bool(x and y and (x.startswith(y) or y.startswith(x)))
    return a["genre"] == b["genre"] and abs(_min(a["t"]) - _min(b["t"])) <= MEME_ENVOI_MIN and pareil


def retenir(compte: Dict[str, Any], partis: Optional[List[Dict[str, Any]]], prevus: Optional[List[Dict[str, Any]]],
            minute: int, illisible: str = "") -> None:
    """Range une lecture. None = lecture ratee : on garde la precedente.
    `illisible` : debut des identifiants d'une source qui n'a pas repondu.
    `minute` : l'heure qu'il est ce jour-la (1440 et plus : journee finie)."""
    if partis is not None:
        compte["partis"] = partis
    if prevus is None:
        return
    neufs = {str(p["id"]): p for p in prevus}
    for i, vieux in list(compte["prevus"].items()):
        # sorti de la file AVANT son heure : retire par l'equipe, pas un rate
        if i not in neufs and _min(vieux["t"]) > minute + 2 and not (illisible and i.startswith(illisible)):
            compte["prevus"].pop(i)
    compte["prevus"].update(neufs)


def lignes(compte: Dict[str, Any], minute: int) -> List[Dict[str, Any]]:
    """Les envois du compte, dans l'ordre, chacun avec son etat."""
    libres = list(compte["partis"])
    out = [dict(p, etat="retire" if p.get("retire") else "parti") for p in compte["partis"]]
    for p in compte["prevus"].values():
        double = next((x for x in libres if meme(p, x)), None)
        if double is not None:
            libres.remove(double)
        elif _min(p["t"]) + PAS_PARTI_MIN <= minute:
            out.append(dict(p, etat="rate"))
        else:
            out.append(dict(p, etat="prevu"))
    return sorted(out, key=lambda x: x["t"])


def _nb(n: Any) -> str:
    return f"{int(n or 0):,}".replace(",", "\u202f")


def _titre(jour: str) -> str:
    import suivi_shifts as sv
    j = datetime.fromisoformat(jour)
    return f"## {sv.JOURS[j.weekday()].capitalize()} {j.day} {sv.MOIS[j.month - 1]}"


ICONES = {"parti": "✅", "prevu": "⏳", "rate": "🔴", "retire": "🗑️"}


def _ligne(x: Dict[str, Any], extrait: int) -> str:
    dit = {"prevu": " · prévu", "rate": " · **pas parti**", "retire": " · retiré après envoi"}.get(x["etat"], "")
    chiffres = f" · {_nb(x['recus'])} reçus" if x.get("recus") else ""
    if x.get("recus") and x.get("vus") is not None:
        chiffres += f", {_nb(x['vus'])} vus"
    t = " ".join(str(x["texte"]).split()).replace("`", "").replace("*", "").replace("_", "\\_")
    t = f"\n-# {t[:extrait]}{'…' if len(t) > extrait else ''}" if extrait and t else ""
    return f"{ICONES[x['etat']]} **{x['t'].replace(':', 'h')}** {x['genre']}{' SFS' if x.get('sfs') else ''}{dit}{chiffres}{t}"


def composer(plat: str, jour: str, fiche: Dict[str, Any], minute: int) -> Dict[str, Any]:
    """Le message du jour : un encadre par model."""
    for extrait in (60, 30, 0):             # Discord : 6000 signes par message, tous encadres compris
        encadres, total = [], 0
        for c in list(fiche["comptes"].values())[:10]:
            L = lignes(c, minute)
            partis = sum(1 for x in L if x["etat"] in ("parti", "retire"))
            prevus, rates = (sum(1 for x in L if x["etat"] == e) for e in ("prevu", "rate"))
            texte = "\n".join(_ligne(x, extrait) for x in L) or "Rien envoyé, rien de prévu."
            if len(texte) > 4000:
                texte = texte[:4000].rsplit("\n", 1)[0] + "\n…"
            pied = f"{partis} envoyé(s) · {prevus} à venir" + (f" · {rates} pas parti(s)" if rates else "")
            encadres.append({"title": c["nom"], "description": texte, "footer": {"text": pied},
                             "color": 0xE5484D if rates else COULEURS[plat] if L else 0x6B7280})
            total += len(c["nom"]) + len(texte) + len(pied)
        if total <= 5900:
            break
    else:
        place = 5500 // max(1, len(encadres))
        for e in encadres:                  # journee hors norme : on coupe, et ca se voit
            if len(e["description"]) > place:
                e["description"] = e["description"][:place].rsplit("\n", 1)[0] + "\n…"
    return {"content": _titre(jour), "embeds": encadres, "allowed_mentions": {"parse": []}}


def resumer(plat: str, jour: str, fiche: Dict[str, Any]) -> Dict[str, Any]:
    """La journee finie : une ligne par model."""
    out, tous = [], 0
    for c in fiche["comptes"].values():
        L = lignes(c, 10 ** 6)
        partis = [x for x in L if x["etat"] in ("parti", "retire")]
        rates = [x for x in L if x["etat"] == "rate"]
        tous += len(partis)
        genres = [f"{n} {g}" for g in ("Mass DM", "Push") if (n := sum(1 for x in partis if x["genre"] == g))]
        sfs = sum(1 for x in partis if x.get("sfs"))
        recus = sum(int(x.get("recus") or 0) for x in partis)
        lus = [x for x in partis if x.get("recus") and x.get("vus") is not None]
        base = sum(int(x["recus"]) for x in lus)
        txt = f"✅ **{c['nom']}** · {', '.join(genres)}" if partis else f"⚠️ **{c['nom']}** · rien envoyé"
        det = [f"dont {sfs} SFS"] if sfs else []
        det += [f"{_nb(recus)} reçus"] if recus else []
        det += [f"{100 * sum(int(x['vus']) for x in lus) / base:.0f} % de vus"] if base else []
        if partis and det:
            txt += "\n-# " + " · ".join(det)
        if rates:
            txt += f"\n🔴 {len(rates)} pas parti(s) : " + ", ".join(f"{x['t'].replace(':', 'h')} {x['genre']}" for x in rates[:6])
        out.append(txt)
    return {"content": _titre(jour), "embeds": [{"title": f"Résumé de la journée · {tous} envois", "color": COULEURS[plat],
                                                "description": "\n".join(out)[:4000] or "Rien envoyé."}],
            "allowed_mentions": {"parse": []}}


def installer() -> Dict[str, str]:
    """La categorie et ses deux salons : managers de l'equipe et boss, en lecture."""
    import pointage_discord as pt
    d = etat()
    if d["salons"].get("categorie") and all(d["salons"].get(m) for m in SALONS):
        return d["salons"]
    gid = pt.guilde()
    if not gid:
        raise RuntimeError("serveur YouLab AGENCY introuvable")
    c, moi = pt._api("GET", "/users/@me")
    if c != 200 or not str((moi or {}).get("id") or "").isdigit():
        raise RuntimeError(f"identité du bot illisible ({c})")

    def droits(noms):
        ids = [i for i in dict.fromkeys(pt._id_role(n) for n in noms) if i]
        if not ids:
            raise RuntimeError("rôles du serveur illisibles")
        return ([{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
                + [{"id": i, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)} for i in ids]
                + [{"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}])

    for cle, corps in (("categorie", {"name": CATEGORIE, "type": 4, "permission_overwrites": droits(LECTEURS["OF"] + LECTEURS["MYM"])}),
                       *((m, {"name": SALONS[m], "type": 0, "permission_overwrites": droits(LECTEURS[m])}) for m in SALONS)):
        if d["salons"].get(cle):
            continue
        if corps["type"] == 0:
            corps["parent_id"] = d["salons"]["categorie"]
        c, s = pt._api("POST", f"/guilds/{gid}/channels", json=corps)
        if c not in (200, 201) or not isinstance(s, dict):
            raise RuntimeError(f"création de {corps['name']} refusée ({c})")
        d["salons"][cle] = str(s["id"])
        safe_json.write(str(ETAT), d)
    return d["salons"]


def un_tour(lire: Callable[[str], Dict[str, Any]], maintenant: Optional[datetime] = None) -> Dict[str, str]:
    """Appele toutes les 10 minutes par le site.

    lire(jour) -> {"comptes": [{cle, nom, plat}], "partis": {cle: [...] | None},
                   "prevus": {cle: [...] | None}, "illisible": {cle: "lot"}} ; un envoi : {id, t, genre, texte, sfs, recus, vus, retire}"""
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    bilan: Dict[str, str] = {}
    with _VERROU:
        installer()
    for decal in (1, 0):                            # hier d'abord : son resume, puis aujourd'hui
        jour = (now.date() - timedelta(days=decal)).isoformat()
        vus = etat()["jours"]
        if decal and not any(vus.get(f"{jour}|{m}") and not vus[f"{jour}|{m}"].get("clos") for m in SALONS):
            continue
        lu = lire(jour)
        minute = now.hour * 60 + now.minute + 1440 * decal
        with _VERROU:
            d = etat()
            for plat in SALONS:
                comptes = [c for c in lu["comptes"] if c["plat"] == plat]
                fiche = d["jours"].get(f"{jour}|{plat}")
                if fiche is None:
                    if not comptes:                 # liste des comptes illisible : pas de journee vide
                        continue
                    fiche = d["jours"][f"{jour}|{plat}"] = {"comptes": {}}
                if fiche.get("clos"):
                    continue
                for c in comptes:
                    k = fiche["comptes"].setdefault(c["cle"], {"nom": c["nom"], "partis": [], "prevus": {}})
                    retenir(k, lu["partis"].get(c["cle"]), lu["prevus"].get(c["cle"]), minute, lu.get("illisible", {}).get(c["cle"], ""))
                corps = resumer(plat, jour, fiche) if decal else composer(plat, jour, fiche, minute)
                cle, empreinte = f"{jour}|{plat}", repr(corps)
                try:
                    if not fiche.get("id") or fiche.get("empreinte") != empreinte:
                        salon, code, r = d["salons"][plat], 404, None
                        if fiche.get("id"):
                            code, r = pt._api("PATCH", f"/channels/{salon}/messages/{fiche['id']}", json=corps)
                        if code == 404:
                            code, r = pt._api("POST", f"/channels/{salon}/messages", json=corps)
                        if code not in (200, 201) or not isinstance(r, dict):
                            raise RuntimeError(f"Discord refuse le message ({code})")
                        fiche.update(id=str(r["id"]), empreinte=empreinte)
                        bilan[cle] = "posé"
                    else:
                        bilan[cle] = "inchangé"
                    if decal and now.hour >= RESUME_JUSQU_A_H:
                        fiche["clos"] = True
                    dire(cle, "")
                except Exception as e:              # noqa: BLE001
                    bilan[cle] = "erreur"
                    dire(cle, f"{cle} : {type(e).__name__}: {e}")
            limite = (now.date() - timedelta(days=60)).isoformat()
            d["jours"] = {k: v for k, v in d["jours"].items() if k[:10] >= limite}
            safe_json.write(str(ETAT), d)
    return bilan
