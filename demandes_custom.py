# -*- coding: utf-8 -*-
"""demandes_custom.py — Les demandes de contenu personnalise, sur YouLab AGENCY.

Proprietaire, 26/12/2026 : « un bot pour les demandes de contenu, que le
manager remplisse les informations pour que moi je puisse directement envoyer
au modele [...] le modele, le fan avec son arrobase, le prix, ce qu'il a deja
paye, combien ca dure, et le detail. Les managers font plus custom et ca vient
au niveau des customs. Cree un truc qui s'appelle outils. »

- ‼️・ajouter-custom : le bouton « ‼️ Customs ». Il demande le modele, puis ouvre le
  formulaire. EN DEUX TEMPS parce que Discord limite un formulaire a 5 cases et
  qu'il en faut 6 ; et par un bouton, pas un menu pose dans le salon : un menu
  garde le dernier choix, et rechoisir le meme modele n'envoie rien.
- ‼️・customs, A PART des outils (« c'est dans un truc separe, ca c'est juste
  pour le generer ») : la demande, en texte simple. Le message ne contient QUE ce qui
  part au modele (il se copie d'un geste) ; qui l'a demandee est a cote, dans
  l'encadre.

Meme montage que fiches_chatteurs : les clics arrivent par
/discord/interactions, et les salons se creent au passage des 5 minutes.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

PREFIXE = "cst:"
FICHIER_ETAT = Path(__file__).resolve().parent / "data" / "demandes_custom.json"
CATEGORIE, CATEGORIE_CUSTOMS = "🧰 OUTILS", "‼️ CUSTOMS"
SALON_OUTILS, SALON_CUSTOMS = "‼️・ajouter-custom", "‼️・customs"
DEVISE = {"OF": "$", "MYM": "€"}
ROSE = 0xEC4899

_VERROU = threading.RLock()
_DIT = {"installation": ""}


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(FICHIER_ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("salons", {})
    d.setdefault("messages", {})
    return d


def modeles() -> List[str]:
    """« Emma MYM »… : ceux du planning, les six suivis d'abord."""
    import alertes_fans
    import chatting
    tous = [f"{n} OF" for n in chatting.MODELES_OF] + [f"{n} MYM" for n in chatting.MODELES_MYM]
    suivis = [m for m in alertes_fans.SUIVIES.values() if m in tous]
    return (suivis + [m for m in tous if m not in suivis])[:25]


def _montant(t: str) -> Optional[float]:
    """« 400 », « 1 200 € », « 49,90$ » ; None si ce n'est pas un montant seul."""
    m = re.fullmatch(r"[$€]?\s*(\d[\d\s]*(?:[.,]\d{1,2})?)\s*(?:[$€]|euros?|dollars?)?", t.strip(), re.I)
    return float(re.sub(r"\s", "", m.group(1)).replace(",", ".")) if m else None


def _ecrit(x: float, devise: str) -> str:
    return (f"{x:.0f}" if x == int(x) else f"{x:.2f}".replace(".", ",")) + f" {devise}"


def texte(modele: str, f: Dict[str, str]) -> str:
    """Ce qui part au modele. Un prix illisible est garde tel qu'il a ete
    ecrit, sans calcul : la fenetre est deja fermee, le refuser ferait tout
    retaper."""
    devise = DEVISE[modele.rsplit(" ", 1)[1]]
    prix, paye = _montant(f["prix"]), _montant(f["paye"])
    lignes = [f"Modèle : {modele}", f"Fan : {f['fan']}",
              f"Prix : {f['prix'] if prix is None else _ecrit(prix, devise)}",
              f"Déjà payé : {f['paye'] if paye is None else _ecrit(paye, devise)}"]
    if prix is not None and paye is not None and paye <= prix:
        lignes.append("Reste à payer : " + (_ecrit(prix - paye, devise) + " à la livraison" if paye < prix else "rien, tout est payé"))
    return "\n".join(lignes + [f"Durée : {f['duree']}", "", "Détails :", f["details"]])[:2000]


def formulaire(modele: str) -> Dict[str, Any]:
    def case(cid, titre, exemple, style=1, maxi=80):
        return {"type": 18, "label": titre, "component": {"type": 4, "custom_id": cid, "style": style, "required": True,
                                                          "max_length": maxi, "placeholder": exemple}}
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi:{modele}", "title": f"Custom · {modele}", "components": [
        case("fan", "Le fan, avec son arobase", "Chris @chris93"),
        case("prix", "Prix total", "400", maxi=20),
        case("paye", "Déjà payé", "200 (0 si rien)", maxi=20),
        case("duree", "Durée", "10 minutes", maxi=40),
        case("details", "Détails", "Ce qui doit se passer dans la vidéo", style=2, maxi=1500)]}}


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None
    import fiches_chatteurs as fc
    prive = bool(int((charge.get("message") or {}).get("flags") or 0) & 64)

    def rep(t, composants=None):
        # sur le message prive du choix : le remplacer, sinon son menu reste
        d = {"content": t, "components": composants or []}
        return {"type": 7, "data": d} if prive else {"type": 4, "data": {**d, "flags": 64}}

    if not fc._autorise(charge):
        return rep("Réservé aux managers.")
    action, _, modele = cid[len(PREFIXE):].partition(":")
    if action == "suivi" and charge["type"] == 3:       # les boutons sous une demande
        import suivi_customs
        return suivi_customs.traiter(charge, modele)
    if action == "nouveau":
        return rep("💋 Pour quel modèle ?", [{"type": 1, "components": [{
            "type": 3, "custom_id": f"{PREFIXE}modele", "placeholder": "Choisis le modèle",
            "options": [{"label": m, "value": m} for m in modeles()]}]}])
    if action == "modele":
        modele = str((data.get("values") or [""])[0])
        return formulaire(modele) if modele in modeles() else rep("Modèle inconnu, recommence.")
    if action != "envoi" or charge["type"] != 5 or modele not in modeles():
        return rep("Bouton inconnu.")
    champs = {}
    for c in data.get("components") or []:
        x = c.get("component") or {}
        champs[str(x.get("custom_id"))] = str(x.get("value") or "").strip()
    if any(not champs.get(k) for k in ("fan", "prix", "paye", "duree", "details")):
        return rep("❌ Il manque une information, recommence.")
    t = texte(modele, champs)
    salon = etat()["salons"].get("customs")
    par = str(((charge.get("member") or {}).get("user") or {}).get("id") or "")
    import pointage_discord as pt
    import suivi_customs
    corps = suivi_customs.habiller({"content": t, "embeds": [{"description": f"Demandé par <@{par}>", "color": ROSE}],
                                    "allowed_mentions": {"parse": []}}, par)
    code, msg = pt._api("POST", f"/channels/{salon}/messages", json=corps) if salon else (0, None)
    if code not in (200, 201):
        print(f"[demandes-custom] envoi refusé ({code})", flush=True)
        # il recopie son texte au lieu de tout retaper
        return rep(f"❌ L’envoi n’est pas passé ({code}). Ton texte, pour ne rien perdre :\n\n{t}"[:2000])
    suivi_customs.noter(msg, corps, par)
    return rep(f"✅ Demande envoyée dans <#{salon}>.")


def droits(gid: str) -> List[Dict[str, Any]]:
    """Vu des responsables seulement, qui n'y ecrivent pas (suivi_customs s'en sert aussi)."""
    import fiches_chatteurs as fc
    import pointage_discord as pt
    c, moi = pt._api("GET", "/users/@me")
    if not gid or c != 200 or not isinstance(moi, dict):
        raise RuntimeError(f"serveur ou bot introuvable ({c})")
    res = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
           {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]
    for n in fc.RESPONSABLES:
        rid = pt._id_role(n)
        if not rid:
            raise RuntimeError(f"rôle {n} introuvable")
        res.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    return res


def installer() -> None:
    """Les outils d'un cote, les customs recus de l'autre, et le bouton. Ne cree que ce qui manque."""
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if d["salons"].get("customs") and d["messages"].get("bouton"):
            return
        gid = pt.guilde()
        acces = droits(gid)
        for cle, corps in (("categorie", {"name": CATEGORIE, "type": 4}), ("cat_customs", {"name": CATEGORIE_CUSTOMS, "type": 4}),
                           ("outils", {"name": SALON_OUTILS, "type": 0, "topic": "Clique sur l’outil dont tu as besoin."}),
                           ("customs", {"name": SALON_CUSTOMS, "type": 0, "topic": "Les demandes de contenu personnalisé, prêtes à envoyer au modèle."})):
            if d["salons"].get(cle):
                continue
            if corps["type"] == 0:
                corps["parent_id"] = d["salons"]["categorie" if cle == "outils" else "cat_customs"]
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json={**corps, "permission_overwrites": acces})
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {corps['name']} refusée ({c})")
            d["salons"][cle] = str(s["id"])
            safe_json.write(str(FICHIER_ETAT), d)
        # ‼️ rouge et « Customs » sur fond sombre (sa capture du 26/12) : sur un
        # bouton rouge, l'emoji disparaitrait
        c, msg = pt._api("POST", f"/channels/{d['salons']['outils']}/messages", json={
            "embeds": [{"title": "‼️ Demande de custom", "color": ROSE}],
            "components": [{"type": 1, "components": [{"type": 2, "style": 2, "label": "Customs", "emoji": {"name": "‼️"},
                                                       "custom_id": f"{PREFIXE}nouveau"}]}]})
        if c not in (200, 201) or not isinstance(msg, dict):
            raise RuntimeError(f"bouton refusé ({c})")
        d["messages"]["bouton"] = str(msg["id"])
        safe_json.write(str(FICHIER_ETAT), d)


def un_tour() -> None:
    try:
        installer()
        dit = ""
    except Exception as e:                              # noqa: BLE001
        dit = f"installation : {type(e).__name__}: {e}"
    if dit and dit != _DIT["installation"]:             # une panne se dit une fois
        print(f"[demandes-custom] {dit}", flush=True)
    _DIT["installation"] = dit
    import suivi_customs
    suivi_customs.un_tour()
