# -*- coding: utf-8 -*-
"""planning_discord.py — Le planning des chatteurs du site, dans les salons
planning-chatteur OF et MYM de YouLab AGENCY.

Proprietaire, 26/12/2026 (dicte) : « le planning OF et le planning MYM, est-ce
que tu peux drop le planning pour chacun directement ? Le meme qu'il y a sur le
site, avec chaque semaine ».

Une image par semaine : celle en cours et la suivante, tenues a jour SUR PLACE
quand le site change. Une semaine finie reste dans le salon, telle quelle.

Les memes lignes que le site (planning_roles.visibles). UNE difference voulue :
le site dit « Present » le jour de repos, le repos etant dans une autre colonne ;
ici la case dit « Repos », sinon un chatteur se croirait attendu ce jour-la.
"""
from __future__ import annotations

import io
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "planning_discord.json"
# Les deux salons portent le meme nom, chacun dans sa categorie : l'identifiant
# seul les distingue. Crees par ses equipes, avec les bons lecteurs.
SALONS = {"OF": "1506583687641436200", "MYM": "1514641843399426179"}
NOMS = {"OF": "OnlyFans", "MYM": "MYM"}
COULEURS = {"OF": 0x00AFE8, "MYM": 0x2A8CF4}
CRENEAUX = {"02h-08h": (29, 78, 216), "08h-14h": (14, 116, 144), "14h-20h": (194, 65, 12), "20h-02h": (126, 34, 206)}
CASES = {"Present": ("Présent", (134, 239, 172), (20, 83, 45)), "Absent": ("Absent", (252, 165, 165), (127, 29, 29)),
         "Retard": ("Retard", (254, 215, 170), (124, 45, 18)), "Coupure": ("Coupure", (254, 240, 138), (113, 63, 18)),
         "OFF": ("Repos", (63, 63, 70), (212, 212, 220))}
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[planning-discord] {texte}", flush=True)


def lignes(edt: Dict[str, Any], lundi: str, avec_discord: bool = False) -> List[Dict[str, Any]]:
    # avec_discord (trous_planning) : a part, sinon l'empreinte des images
    # changerait et les deux salons seraient redessines pour rien.
    import chatting
    import planning_roles
    ordre = {"Ancien": 0, "Nouveau": 1, "Support": 2}
    res = []
    for r in planning_roles.visibles(edt)[0]:
        creneau = r.get("creneau") if r.get("creneau") in CRENEAUX else chatting.CRENEAUX[0]     # comme le site
        presence = chatting.row_presence(r, lundi)
        jours = []
        for j in chatting.DAYS:
            v = [p for p in str(presence.get(j) or "").split("+") if p in CASES] or ["Present"]
            jours.append(["OFF"] if chatting.en_repos(r, lundi, j) else v[:2])
        res.append({"creneau": creneau, "nom": str(r.get("pseudo") or "").strip() or "?", "jours": jours,
                    "modele": str(r.get("modele") or "").replace("+", " + "), "rang": ordre.get(str(r.get("statut") or ""), 9),
                    **({"discord": chatting._norm_discord(r.get("discord_username"))} if avec_discord else {})})
    return sorted(res, key=lambda x: (chatting.CRENEAUX.index(x["creneau"]), x["rang"]))


def titre(lundi: str) -> str:
    import chatting
    j = chatting.week_dates(lundi)
    debut = f"{j[0].day}" + ("" if j[0].month == j[6].month else f" {MOIS[j[0].month - 1]}")
    return f"semaine du {debut} au {j[6].day} {MOIS[j[6].month - 1]}"


def dessiner(plat: str, lundi: str, rangs: List[Dict[str, Any]], aujourdhui: str) -> bytes:
    from PIL import Image, ImageDraw
    import chatting
    import sessions_image as si
    M, W_CRE, W_NOM, W_MOD, W_J, H_L, HAUT = 24, 150, 290, 190, 122, 50, 142
    groupes = [(c, [r for r in rangs if r["creneau"] == c]) for c in CRENEAUX]
    larg = 2 * M + W_CRE + W_NOM + W_MOD + 7 * W_J
    img = Image.new("RGB", (larg, HAUT + sum(max(1, len(g)) * H_L + 10 for _, g in groupes) + M - 10), (15, 15, 18))
    d = ImageDraw.Draw(img)
    f_t, f_b, f_n, f_c = si.police("bold", 36), si.police("bold", 22), si.police("bold", 23), si.police("bold", 20)
    accent = tuple((COULEURS[plat] >> x) & 255 for x in (16, 8, 0))
    t = f"Planning {NOMS[plat]}"
    d.text((M, 24), t, font=f_t, fill=accent)
    d.text((M + d.textlength(t, font=f_t) + 16, 24), titre(lundi), font=f_t, fill=(255, 255, 255))
    x_nom, x_mod = M + W_CRE + 14, M + W_CRE + W_NOM
    x_j = x_mod + W_MOD
    for x, mot in ((M, "Heure Paris"), (x_nom, "Chatteur"), (x_mod, "Modèle")):
        d.text((x, 98), mot, font=f_b, fill=(150, 150, 160))
    for i, j in enumerate(chatting.week_dates(lundi)):
        auj = j.isoformat() == aujourdhui
        d.text((x_j + i * W_J + W_J / 2, 98), f"{chatting.DAYS_SHORT[i]} {j.day}", font=f_b, anchor="ma",
               fill=accent if auj else (212, 212, 220))
    y = HAUT
    for creneau, g in groupes:
        h = max(1, len(g)) * H_L
        d.rectangle((M + W_CRE, y, larg - M, y + h), fill=(24, 24, 28))
        d.rectangle((M, y, M + W_CRE, y + h), fill=CRENEAUX[creneau])
        d.text((M + W_CRE / 2, y + h / 2), chatting.creneau_lisible(creneau), font=f_b, fill=(255, 255, 255), anchor="mm")
        if not g:
            d.text((x_nom, y + H_L / 2), "personne", font=f_b, fill=(120, 120, 130), anchor="lm")
        for k, r in enumerate(g):
            yy = y + k * H_L
            if k:
                d.line((M + W_CRE, yy, larg - M, yy), fill=(40, 40, 46))
            d.text((x_nom, yy + H_L / 2), si.ajuster(d, si.nettoyer(r["nom"], f_n) or "?", f_n, W_NOM - 28), font=f_n, fill=(255, 255, 255), anchor="lm")
            d.text((x_mod, yy + H_L / 2), si.ajuster(d, r["modele"] or "—", f_b, W_MOD - 14), font=f_b, fill=(190, 190, 200), anchor="lm")
            for i, v in enumerate(r["jours"]):
                x = x_j + i * W_J
                part = (H_L - 10) / len(v)              # journee partagee : deux demi-cases
                for n, p in enumerate(v):
                    mot, fond, encre = CASES[p]
                    y0 = yy + 5 + n * part
                    d.rectangle((x + 4, y0, x + W_J - 4, y0 + part - 1), fill=fond)
                    d.text((x + W_J / 2, y0 + part / 2), mot, font=f_c if len(v) == 1 else si.police("bold", 15), fill=encre, anchor="mm")
        y += h + 10
    b = io.BytesIO()
    img.save(b, "PNG", optimize=True)
    return b.getvalue()


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    return d if isinstance(d, dict) else {}


def un_tour(maintenant: Optional[datetime] = None) -> Dict[str, str]:
    """Appele toutes les 5 minutes par le site."""
    import chatting
    import planning_roles
    import pointage_discord as pt
    import sfs_discord
    jour = pt._maintenant(maintenant).date()
    lundi = chatting.week_start_for(jour).isoformat()
    bilan: Dict[str, str] = {}
    with _VERROU:
        for edt in chatting.list_edts():
            plat = planning_roles._plateforme_edt(edt).upper()
            if plat not in SALONS or edt.get("kind") == "manager":
                continue
            for sem in (lundi, chatting.shift_week(lundi, 1)):
                cle = f"{plat}|{sem}"
                rangs = lignes(edt, sem)
                if not rangs:                           # planning illisible : le dernier reste
                    bilan[cle] = "planning vide, rien touché"
                    continue
                d = etat()
                vieux = d.get(cle) or {}
                empreinte = repr((rangs, jour.isoformat() if sem == lundi else ""))
                if vieux.get("id") and vieux.get("empreinte") == empreinte:
                    bilan[cle] = "inchangé"
                    continue
                try:
                    corps = {"embeds": [{"title": f"Planning {NOMS[plat]} · {titre(sem)}", "color": COULEURS[plat],
                                         "image": {"url": "attachment://planning.png"}}]}
                    mid = sfs_discord._envoyer(SALONS[plat], vieux.get("id") or "", corps, dessiner(plat, sem, rangs, jour.isoformat()))
                    d[cle] = {"id": mid, "empreinte": empreinte}
                    safe_json.write(str(ETAT), d)       # tout de suite : un redemarrage doublerait le message
                    bilan[cle] = "posé"
                    dire(cle, "")
                except Exception as e:                  # noqa: BLE001
                    bilan[cle] = "erreur"
                    dire(cle, f"{cle} : {type(e).__name__}: {e}")
    return bilan
