# -*- coding: utf-8 -*-
"""Push Planning : quels messages font repondre (MYM). Lecture seule.

Vu le 24/12/2026 sur 15 jours d'envois de Lola, Emma et Alicia : le TOTAL des
fans qui repondent est presque le meme pour tous les messages (ils auraient
ecrit de toute facon). Seules les reponses de la premiere heure changent, et
d'abord avec l'heure d'envoi : 60 a 23 h, 15 a 4 h du matin. Chaque message
est donc compare a ceux de la meme model partis vers la meme heure.
"""
import statistics
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List

import relances_semaine as sem
import relances_site as rs

JOURS = 30
PROCHE = 90                     # minutes : « a la meme heure »
VOISINS = 5                     # en dessous, pas de quoi comparer
RECUS_MIN = 200                 # un essai envoye a 8 fans ne dit rien
REP_MIN = 15
N = 10
FREIN = 10                      # un petit nombre de reponses ne fait pas un record


def _minute(le: str) -> int:
    return int(le[11:13]) * 60 + int(le[14:16])


def compares(envois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les envois mesures, chacun avec ce qu'on attendait a son heure."""
    E = [{**e, "m": _minute(e["le"]), "taux": e["rep"] / e["recus"]} for e in envois
         if e.get("rep") is not None and not e["sfs"] and not e["prix"] and e["recus"] >= RECUS_MIN and e["texte"]]
    out = []
    for e in E:
        v = [x["taux"] for x in E if x is not e and min(abs(x["m"] - e["m"]), 1440 - abs(x["m"] - e["m"])) <= PROCHE]
        if len(v) >= VOISINS:
            out.append({**e, "attendu": statistics.median(v) * e["recus"]})
    return out


def classer(envois: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Les textes qui font mieux que d'habitude a leur heure, le meilleur en
    premier. Un texte envoye plusieurs fois est juge sur tous ses envois."""
    E = compares(envois)
    groupes: Dict[str, List[Dict[str, Any]]] = {}
    for e in E:
        groupes.setdefault(rs.norme(e["texte"]), []).append(e)
    out = []
    for G in groupes.values():
        rep, att = sum(e["rep"] for e in G), sum(e["attendu"] for e in G)
        note = (rep + FREIN) / (att + FREIN)
        top = max(G, key=lambda e: e["taux"])
        if rep >= REP_MIN and note >= 1.15 and rs.permis(top["texte"]):
            out.append({"texte": top["texte"], "fois": len(G), "rep": round(rep / len(G)), "plus": round(100 * (rep / max(att, 1) - 1)),
                        "heure": top["le"][11:16], "moment": sem.moment_de(top["m"]), "note": note})
    out.sort(key=lambda x: -x["note"])
    return {"compares": len(E), "textes": [{k: v for k, v in x.items() if k != "note"} for x in sorted(out[:N], key=lambda x: -x["plus"])]}


def lire(modele: str, mcp: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    if sem.MODELES[modele]["plateforme"] != "MYM":
        return {"erreur": "MyPuls ne compte pas les réponses sur OnlyFans."}
    auj = datetime.now(sem.PARIS).date()
    depuis = (auj - timedelta(days=JOURS)).isoformat()
    vus: Dict[Any, Dict[str, Any]] = {}
    for mois in dict.fromkeys((auj.isoformat()[:7], depuis[:7])):
        r = sem.envoyes(modele, mcp, mois)              # deja lu pour le calendrier, le plus souvent
        if r.get("erreur"):
            return r
        for e in r["envois"]:
            if e["le"][:10] >= depuis:
                vus[(e["le"], e["texte"])] = e
    return {"ok": True, "jours": JOURS, **classer(list(vus.values()))}
