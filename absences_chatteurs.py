# -*- coding: utf-8 -*-
"""absences_chatteurs.py — « Prévenir une absence ou un retard ».

Proprietaire, 28/12/2026 (dicte) : « un truc pour les chatteurs, qui demande
les absences et les retards avec le motif [...] il previent, et motif plus
preuve [...] c'est un bouton, et moi derriere je peux valider ou pas valider.
Si je valide et qu'il est en retard ou absent, la ca me dit : la raison c'est
ca. »

- 📝・prévenir-absence-retard : un bouton, puis un formulaire (absence ou
  retard, quel shift, arrivee prevue, motif, preuve). Vu des chatteurs.
- 📝・absences-à-valider : la demande et sa preuve, avec Valider / Refuser.
  « La preuve, c'est uniquement pour les managers et moi [...] eux ils font la
  demande, et nous, de l'autre cote, on valide. » Refuser demande pourquoi.
- Une fois decide, les deux boutons laissent la place a « Modifier la décision »,
  pour les BOSS seulement (28/12/2026) : a son premier essai la demande a ete
  validee, refusee puis revalidee, et il n'a pas compris qui avait fait quoi.
- La reponse part en message prive ; un refus « dit pourquoi ca a ete refuse ».
- Valide : 📡・suivi-of / -mym ecrit la raison a cote du nom, et le rapport des
  managers passe de « non justifie » a « justifie » (appliquer). Le choix d'un
  manager dans le rapport reste devant, comme pour tout le pointage automatique.

LA PREUVE N'EST JAMAIS ECRITE SUR LE SERVEUR DU SITE : elle passe en memoire du
formulaire au salon, comme les documents de fiches_chatteurs. Aucun programme
branche sur Discord : les clics arrivent par /discord/interactions.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

PREFIXE = "abs:"
FICHIER_ETAT = Path(__file__).resolve().parent / "data" / "absences_chatteurs.json"
SALON_BOUTON, SALON_DEMANDES = "📝・prévenir-absence-retard", "📝・absences-à-valider"
TYPES = {"absent": "Absence", "retard": "Retard"}
PREUVES_MAX = 3
GARDE_JOURS = 120
SEP = " · validé : "             # dans le motif du rapport : ce qu'a vu MyPuls, puis la raison
AMBRE, VERT, ROUGE = 0xF59E0B, 0x30A46C, 0xE5484D

_VERROU = threading.RLock()
_DIT = {"installation": ""}


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(FICHIER_ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k in ("salons", "messages", "demandes"):
        d.setdefault(k, {})
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(str(FICHIER_ETAT), d)


def _propre(t: Any, maxi: int) -> str:
    return " ".join(re.sub(r"[`*_~|<>@#\[\]()\\]", " ", str(t or "")).split())[:maxi]


# ─── ce que lisent le suivi et le rapport ────────────────────────────────────

def du_shift(jour: str, marche: str, shift: str) -> Dict[str, Dict[str, Any]]:
    """{id Discord: sa demande} pour ce shift. Deux demandes : la validee
    compte, sinon la derniere."""
    res: Dict[str, Dict[str, Any]] = {}
    for x in sorted(etat()["demandes"].values(), key=lambda x: (x["statut"] == "ok", x["ts"])):
        if (x["jour"], x["marche"], x["shift"]) == (jour, marche, shift):
            res[x["uid"]] = x
    return res


def traduire(vu: str, motif: str, final: bool, x: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Le verdict automatique, une fois la demande prise en compte. Se rejoue
    sans se tromper, et se defait si la validation est retiree."""
    origine = motif.split(SEP)[0]
    base = "" if origine.startswith("non vérifiable") else vu[:-2] if vu.endswith("_j") else vu
    if x and x["statut"] == "ok" and base != "present":
        raison = origine + SEP + x["motif"]
        if x["type"] == "absent":
            # venu quand meme, mais tard : c'est un retard, et il est justifie
            return {"etat": "retard_j" if base == "retard" and final else "absent_j", "motif": raison, "final": final}
        if base == "retard":
            return {"etat": "retard_j", "motif": raison, "final": final}
        # Il avait prevenu d'un retard et n'est jamais venu : pas justifie.
    return {"etat": base, "motif": origine, "final": final}


def _noms(jour: str, marche: str, shift: str) -> Dict[str, str]:
    """{nom du planning: id Discord}, deja releve par suivi_shifts."""
    import suivi_shifts as sv
    f = sv.etat()["shifts"].get(f"{jour}|{marche}|{shift}") or {}
    return {str(a["nom"]).casefold(): a["did"] for a in f.get("attendus") or [] if a.get("did")}


def justifier(jour: str, marche: str, shift: str, verdicts: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Les verdicts du pointage automatique, avant qu'ils soient ranges."""
    demandes = du_shift(jour, marche, shift)
    if not demandes:
        return verdicts
    noms = _noms(jour, marche, shift)
    return {n: traduire(v.get("etat") or "", v.get("motif") or "", bool(v.get("final")), demandes.get(noms.get(n.casefold(), "")))
            for n, v in verdicts.items()}


def appliquer(jour: str, marche: str, shift: str, racine=None) -> int:
    """Le rapport deja ecrit : une validation arrive souvent apres coup, quand
    le verdict est definitif et n'est plus relu."""
    import rapport_managers as rp
    rangees = rp.charger(jour, marche, shift, racine=racine).get("chatteurs") or {}
    vus = {n: {"etat": c.get("etat_auto") or "", "motif": c.get("auto_motif") or "", "final": c.get("auto_final")}
           for n, c in rangees.items() if c.get("etat_auto") or c.get("auto_motif")}
    return rp.poser_auto(jour, marche, shift, justifier(jour, marche, shift, vus), racine=racine)


# ─── le formulaire ───────────────────────────────────────────────────────────

def _membre(charge: Dict[str, Any]) -> Dict[str, Any]:
    import fiches_chatteurs as fc
    import pointage_discord as pt
    m = charge.get("member") or {}
    u = m.get("user") or {}
    roles = [pt.roles().get(str(r), "").strip() for r in m.get("roles") or []]
    hauts = {r.upper() for r in roles}
    try:
        admin = bool(int(m.get("permissions") or 0) & pt.ADMIN)
    except (TypeError, ValueError):
        admin = False
    marches = [k for k, c in pt.MARCHES.items() if hauts & {c["role"], c["manager"]}]
    return {"uid": str(u.get("id") or ""), "nom": str(m.get("nick") or u.get("global_name") or u.get("username") or "?"),
            "boss": admin or "BOSS" in hauts, "decide": fc._autorise(charge), "marches": marches or (list(pt.MARCHES) if admin else []),
            "shifts": [s for s in pt.SHIFTS if any(pt.shift_du_role(r) == s for r in roles)]}


def _quand(jour: str, shift: str) -> str:
    import suivi_shifts as sv
    j = datetime.fromisoformat(jour)
    a, b = (int(x) for x in shift.split("-"))
    return f"{sv.JOURS[j.weekday()]} {j:%d/%m} · {a:02d}h-{b:02d}h"


def shifts_possibles(marches: List[str], shifts: List[str], maintenant: Optional[datetime] = None) -> List[Dict[str, str]]:
    """Ses prochains shifts, celui en cours compris (il previent souvent au
    dernier moment). Un menu tient 25 lignes."""
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    lot = []
    for k in range(-1, 14):
        jour = (now.date() + timedelta(days=k)).isoformat()
        for s in shifts or pt.SHIFTS:
            debut, fin = pt.bornes(jour, s)
            if now < fin:
                lot += [(debut, m, jour, s) for m in marches]
    lot.sort(key=lambda x: x[0])
    return [{"label": _quand(j, s).capitalize() + (f" · {m}" if len(marches) > 1 else ""), "value": f"{m}|{j}|{s}"}
            for _, m, j, s in lot[:25]]


def formulaire(qui: Dict[str, Any], maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    def case(titre, composant, aide=""):
        return {"type": 18, "label": titre, "component": {"required": True, **composant}, **({"description": aide} if aide else {})}
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}envoi", "title": "Prévenir une absence ou un retard", "components": [
        case("Absence ou retard ?", {"type": 3, "custom_id": "type", "options": [
            {"label": "Absence", "value": "absent", "emoji": {"name": "❌"}}, {"label": "Retard", "value": "retard", "emoji": {"name": "⏰"}}]}),
        case("Pour quel shift ?", {"type": 3, "custom_id": "shift", "options": shifts_possibles(qui["marches"], qui["shifts"], maintenant)}),
        case("Si retard : tu arrives à quelle heure ?", {"type": 4, "custom_id": "arrivee", "style": 1, "max_length": 20,
                                                          "required": False, "placeholder": "21h15"}),
        case("Motif", {"type": 4, "custom_id": "motif", "style": 2, "min_length": 5, "max_length": 300}),
        case("Preuve", {"type": 19, "custom_id": "preuve", "min_values": 1, "max_values": PREUVES_MAX}, "Photo, capture ou document.")]}}


def heure(t: str) -> str:
    """« 21h15 », « 21:15 », « vers 21h » -> « 21h15 » ; "" si ce n'est pas une
    heure : « 25h » est passe au premier essai (28/12/2026)."""
    m = re.search(r"(?<!\d)(\d{1,2})\s*[h:]\s*(\d{2})?(?!\d)", t, re.I) or re.fullmatch(r"\s*(\d{1,2})()\s*", t)
    if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
        return ""
    return f"{int(m[1]):02d}h{m[2] or '00'}"


def modifier(x: Dict[str, Any], cle: str) -> Dict[str, Any]:
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}change:{cle}", "title": "Modifier la décision", "components": [
        {"type": 18, "label": "Ta décision", "component": {"type": 3, "custom_id": "decision", "required": True, "options": [
            {"label": lib, "value": v, "emoji": {"name": e}, "default": x["statut"] == v} for v, lib, e in (("ok", "Valider", "✅"), ("non", "Refuser", "❌"))]}},
        {"type": 18, "label": "Pourquoi, si c’est refusé", "description": "Le chatteur le reçoit en message privé.",
         "component": {"type": 4, "custom_id": "pourquoi", "style": 2, "max_length": 300, "required": False, **({"value": x["refus"]} if x.get("refus") else {})}}]}}


def _message(x: Dict[str, Any], cle: str) -> Dict[str, Any]:
    titre = {"attente": "🟠 À valider", "ok": "✅ Validé", "non": "❌ Refusé"}[x["statut"]]
    champs = [("Chatteur", f"<@{x['uid']}>"), ("Shift", f"{_quand(x['jour'], x['shift'])} · {x['marche']}")]
    if x["type"] == "retard" and x["arrivee"]:
        champs.append(("Arrivée prévue", x["arrivee"]))
    if x["statut"] == "non" and x.get("refus"):
        champs.append(("Pourquoi", x["refus"]))
    if x.get("par"):
        champs.append(("Décidé par", f"<@{x['par']}>"))
    if x.get("modif"):
        champs.append(("Modifié par", f"<@{x['modif']}>"))
    boutons = [{"type": 2, "style": s, "label": lib, "custom_id": f"{PREFIXE}{a}:{cle}"} for a, s, lib in (
        (("ok", 3, "Valider"), ("non", 4, "Refuser")) if x["statut"] == "attente" else (("modif", 2, "Modifier la décision"),))]
    return {"embeds": [{"title": f"{titre} · {TYPES[x['type']]} · {_propre(x['nom'], 60)}", "description": x["motif"],
                        "color": {"attente": AMBRE, "ok": VERT, "non": ROUGE}[x["statut"]],
                        "fields": [{"name": n, "value": v, "inline": True} for n, v in champs],
                        "footer": {"text": x.get("note") or f"Prévenu le {x['le']}"}}],
            "components": [{"type": 1, "components": boutons}], "allowed_mentions": {"parse": []}}


def enregistrer(x: Dict[str, Any], cle: str, pieces: List[Dict[str, Any]]) -> str:
    """Apres l'envoi du formulaire, en fond ; rend ce que le chatteur lit."""
    import fiches_chatteurs as fc
    import pointage_discord as pt
    fichiers = {}
    for i, p in enumerate(pieces):
        nom = str(p.get("filename") or f"preuve-{i + 1}")
        if int(p.get("size") or 0) > fc.DOC_OCTETS:
            return f"❌ {nom} est trop lourd (9 Mo au plus). Rien n’est envoyé, recommence."
        try:
            fichiers[f"files[{i}]"] = (nom, fc._telecharger(p), str(p.get("content_type") or "application/octet-stream"))
        except Exception as e:                          # noqa: BLE001
            print(f"[absences] preuve illisible : {type(e).__name__}", flush=True)
            return f"❌ Je n’ai pas pu lire {nom}. Rien n’est envoyé, recommence."
    if not fichiers:
        return "❌ Aucune preuve reçue. Rien n’est envoyé, recommence."
    with _VERROU:
        d = etat()
        limite = (pt._maintenant() - timedelta(days=GARDE_JOURS)).date().isoformat()
        d["demandes"] = {k: v for k, v in d["demandes"].items() if v["jour"] >= limite}
        code, msg = pt._api("POST", f"/channels/{d['salons'].get('demandes')}/messages", files=fichiers,
                            data={"payload_json": json.dumps(_message(x, cle))})
        if code not in (200, 201) or not isinstance(msg, dict):
            print(f"[absences] demande refusée par Discord ({code})", flush=True)
            return f"❌ L’envoi n’est pas passé ({code}). Réessaie, ou préviens ton manager directement."
        d["demandes"][cle] = {**x, "message": str(msg["id"])}
        _ecrire(d)
    _repercuter(x)
    return f"✅ C’est envoyé : **{TYPES[x['type']].lower()}**, {_quand(x['jour'], x['shift'])}. Tu reçois la réponse en message privé."


def _repercuter(x: Dict[str, Any]) -> None:
    """Le tableau du shift et le rapport des managers, tout de suite."""
    import suivi_shifts as sv
    for quoi, faire in (("suivi", lambda: sv.au_clic(x)), ("rapport", lambda: appliquer(x["jour"], x["marche"], x["shift"]))):
        try:
            faire()
        except Exception as e:                          # noqa: BLE001
            print(f"[absences] {quoi} : {type(e).__name__}: {e}", flush=True)


def _prevenir(x: Dict[str, Any], cle: str) -> None:
    """La reponse au chatteur, en message prive. Messages fermes : c'est ecrit
    sur la demande, sinon le manager croirait qu'il est au courant."""
    import pointage_discord as pt
    mot = TYPES[x["type"]].lower()
    e = "e" if x["type"] == "absent" else ""
    texte = (f"✅ Ton {mot} du {_quand(x['jour'], x['shift'])} est validé{e}." if x["statut"] == "ok" else
             f"❌ Ton {mot} du {_quand(x['jour'], x['shift'])} est refusé{e}.\nPourquoi : {x['refus']}")
    if x.get("modif"):
        texte = f"✏️ La décision a changé.\n{texte}"
    code, canal = pt._api("POST", "/users/@me/channels", json={"recipient_id": x["uid"]})
    if code in (200, 201) and isinstance(canal, dict):
        code, _ = pt._api("POST", f"/channels/{canal['id']}/messages", json={"content": texte})
    if code in (200, 201):
        return
    print(f"[absences] message privé refusé ({code})", flush=True)
    with _VERROU:
        d = etat()
        y = d["demandes"].get(cle)
        if y and y["statut"] == x["statut"]:
            y["note"] = "⚠️ Ses messages privés sont fermés : il n’a pas reçu la réponse"
            _ecrire(d)
            pt._api("PATCH", f"/channels/{d['salons']['demandes']}/messages/{y['message']}", json=_message(y, cle))


def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None
    import fiches_chatteurs as fc
    import pointage_discord as pt
    import verif_discord as vd

    def rep(t):
        return {"type": 4, "data": {"content": t, "flags": 64}}

    qui = _membre(charge)
    action, _, cle = cid[len(PREFIXE):].partition(":")
    if (action, charge["type"]) in (("ok", 3), ("non", 3), ("refus", 5), ("modif", 3), ("change", 5)):
        if not qui["decide"]:
            return rep("Réservé aux managers.")
        change = action in ("modif", "change")
        if change and not qui["boss"]:
            return rep("Seul un BOSS peut modifier une décision.")
        recu = {}
        for c in data.get("components") or []:
            y = c.get("component") or {}
            recu[y.get("custom_id")] = (y.get("values") or [""])[0] if "values" in y else y.get("value")
        statut = {"ok": "ok", "refus": "non", "change": recu.get("decision")}.get(action)
        refus = _propre(recu.get("pourquoi"), 300) if statut == "non" else ""
        if action in ("refus", "change") and (statut not in ("ok", "non") or (statut == "non" and not refus)):
            return rep("❌ Écris pourquoi c’est refusé.")
        with _VERROU:
            d = etat()
            x = d["demandes"].get(cle)
            if not x:
                return rep("Demande introuvable.")
            if x["uid"] == qui["uid"] and not qui["boss"]:
                return rep("Tu ne peux pas décider de ta propre demande.")
            if not change and x["statut"] != "attente":
                # deux managers en meme temps, ou un message d'avant le bouton
                # « Modifier » : la demande se remet a jour, rien ne change
                if action == "refus":
                    return rep("Déjà décidé entre-temps : ton refus n’est pas pris. Seul un BOSS peut modifier.")
                return {"type": 7, "data": _message(x, cle)}
            if action == "modif":
                return modifier(x, cle)
            if action == "non":                         # pourquoi, avant de refuser
                return {"type": 9, "data": {"custom_id": f"{PREFIXE}refus:{cle}", "title": "Refuser la demande", "components": [
                    {"type": 18, "label": "Pourquoi c’est refusé ?", "description": "Le chatteur le reçoit en message privé.",
                     "component": {"type": 4, "custom_id": "pourquoi", "style": 2, "min_length": 3, "max_length": 300, "required": True}}]}}
            pareil = (x["statut"], x.get("refus") or "") == (statut, refus)
            if not pareil:
                x.update({"statut": statut, "refus": refus, "modif" if change else "par": qui["uid"]})
                x.pop("note", None)
                _ecrire(d)
        if not pareil:
            vd._EN_FOND(lambda: (_repercuter(x), _prevenir(x, cle)))
        return {"type": 7, "data": _message(x, cle)}
    if not qui["uid"] or not qui["marches"]:
        return rep("C’est pour les chatteurs : il te manque le rôle **CHATTER OF** ou **CHETTER MYM**. Demande-le à ton manager.")
    if action == "nouveau" and charge["type"] == 3:
        return formulaire(qui)
    if action != "envoi" or charge["type"] != 5:
        return rep("Bouton inconnu.")
    champs: Dict[str, Any] = {}
    for c in data.get("components") or []:
        y = c.get("component") or {}
        champs[str(y.get("custom_id"))] = y.get("values") if y.get("values") is not None else y.get("value")
    type_ = str((champs.get("type") or [""])[0])
    choix = str((champs.get("shift") or [""])[0]).split("|")
    motif = _propre(champs.get("motif"), 300)
    if type_ not in TYPES or len(choix) != 3 or choix[0] not in qui["marches"] or choix[2] not in pt.SHIFTS or not motif:
        return rep("❌ Formulaire incomplet, recommence.")
    arrivee = _propre(champs.get("arrivee"), 20)
    if type_ == "retard" and arrivee and not heure(arrivee):
        return rep(f"❌ « {arrivee} » n’est pas une heure. Écris-la comme 21h15, puis recommence.")
    now = pt._maintenant()
    x = {"uid": qui["uid"], "nom": qui["nom"], "type": type_, "marche": choix[0], "jour": choix[1], "shift": choix[2],
         "arrivee": heure(arrivee), "motif": motif, "statut": "attente", "ts": now.timestamp(),
         "le": f"{now:%d/%m} à {pt._hm(now)}"}
    pieces = (data.get("resolved") or {}).get("attachments") or {}
    preuves = [pieces[str(i)] for i in champs.get("preuve") or [] if isinstance(pieces.get(str(i)), dict)]
    fc._apres(charge, lambda: {"content": enregistrer(x, str(charge.get("id") or int(x["ts"])), preuves)},
              {"content": "❌ Erreur pendant l’envoi. Préviens ton manager directement."})
    return {"type": 5, "data": {"flags": 64}}           # « réfléchit… », remplace par la reponse


# ─── les salons ──────────────────────────────────────────────────────────────

def installer() -> None:
    """Le bouton dans OUTILS, les demandes dans POINTAGE. Ne cree que ce qui manque."""
    import demandes_custom
    import fiches_chatteurs as fc
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if d["salons"].get("bouton") and d["salons"].get("demandes") and d["messages"].get("bouton"):
            return
        gid = pt.guilde()
        c, moi = pt._api("GET", "/users/@me")
        outils, pointage = demandes_custom.etat()["salons"].get("categorie"), pt.etat()["salons"].get("categorie")
        if not gid or c != 200 or not isinstance(moi, dict) or not outils or not pointage:
            raise RuntimeError(f"serveur, bot ou catégories introuvables ({c})")
        chatteurs = [n for m in pt.MARCHES.values() for n in (m["role"], m["manager"])]
        # les demandes d'abord : un bouton qui n'envoie nulle part ne doit pas exister
        for cle, nom, parent, noms, sujet in (
                ("demandes", SALON_DEMANDES, pointage, fc.RESPONSABLES, "Les absences et retards annoncés, à valider ou refuser."),
                ("bouton", SALON_BOUTON, outils, chatteurs + ["BOSS"], "Préviens ici d’une absence ou d’un retard.")):
            if d["salons"].get(cle):
                continue
            droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
                      {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]
            for n in noms:
                rid = pt._id_role(n)
                if not rid:
                    raise RuntimeError(f"rôle {n} introuvable")
                droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
            c, s = pt._api("POST", f"/guilds/{gid}/channels", json={
                "name": nom, "type": 0, "parent_id": parent, "topic": sujet, "permission_overwrites": droits})
            if c not in (200, 201) or not isinstance(s, dict):
                raise RuntimeError(f"création de {nom} refusée ({c})")
            d["salons"][cle] = str(s["id"])
            _ecrire(d)
        c, msg = pt._api("POST", f"/channels/{d['salons']['bouton']}/messages", json={
            "embeds": [{"title": "📝 Absence ou retard", "color": AMBRE}],
            "components": [{"type": 1, "components": [{"type": 2, "style": 1, "label": "Prévenir une absence ou un retard",
                                                       "custom_id": f"{PREFIXE}nouveau"}]}]})
        if c not in (200, 201) or not isinstance(msg, dict):
            raise RuntimeError(f"bouton refusé ({c})")
        d["messages"]["bouton"] = str(msg["id"])
        _ecrire(d)


def un_tour() -> None:
    try:
        installer()
        dit = ""
    except Exception as e:                              # noqa: BLE001
        dit = f"installation : {type(e).__name__}: {e}"
    if dit and dit != _DIT["installation"]:             # une panne se dit une fois
        print(f"[absences] {dit}", flush=True)
    _DIT["installation"] = dit
