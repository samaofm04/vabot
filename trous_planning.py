# -*- coding: utf-8 -*-
"""trous_planning.py — Les shifts sans personne, ou avec une seule, sur 7 jours.

Une petite grille en haut du planning des chatteurs (proprietaire seul), et un
message prepare chaque matin quand il y a un trou. Avant, « aucun chatteur sur
ce shift » ne s'ecrivait que dans le rapport, une fois le shift commence.

QUI EST SUR UN SHIFT : planning_discord.lignes, la meme lecture que l'image du
planning (roles confirmes, repos, case du jour). Rien n'est redecide ici.

- Une absence VALIDEE sur Discord n'est pas ecrite dans le planning : elle est
  retiree ici, par l'identifiant Discord. Celle qu'on ne sait pas rattacher a
  une ligne est montree, jamais oubliee.
- OnlyFans 02h-08h n'a qu'une personne TOUS les jours (31/12/2026) : un message
  pour chaque « une seule personne » sonnerait donc tous les matins. Il ne part
  que pour un shift vide dans les 48 h, ou qui vient de tomber a une personne
  ou zero.

MODE ESSAI par defaut (data/trous_planning_config.json absent ou illisible) :
le message s'ecrit dans le journal, rien ne part. L'alerte par model, la veille
et pendant le shift, n'est pas ici.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

DATA = Path(__file__).resolve().parent / "data"
CONFIG = DATA / "trous_planning_config.json"        # {"mode": "essai" | "en_ligne"} ; « reel » = « en_ligne »
ETAT = DATA / "trous_planning.json"
MARCHES = ("OF", "MYM")
NOMS = {"OF": "OnlyFans", "MYM": "MYM"}
JOURS, PROCHES_H, HEURE_MESSAGE, JOURNAL_MAX = 7, 48, 9, 60
ATTENTE_DISCORD_H, REPRISE_S, TEXTE_MAX = 12, 3600, 1900

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}
_REFUS = {"ts": 0.0}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[trous-planning] {texte}", flush=True)


def mode() -> str:
    """« en_ligne » ou « essai ». « reel » allume aussi : c'est le mot de toutes
    les autres maquettes, l'écrire ici ne faisait rien, sans le dire."""
    d = safe_json.load_reglages(CONFIG)         # le mode : jamais de la copie .prev
    return "en_ligne" if isinstance(d, dict) and d.get("mode") in ("en_ligne", "reel") else "essai"


def etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT, default=None)
    d = d if isinstance(d, dict) else {}
    for cle, vide in (("jour", ""), ("habitude", {}), ("dits", {}), ("journal", [])):
        if not isinstance(d.get(cle), type(vide)):      # absent, ou abime
            d[cle] = vide
    return d


# ─── le calcul ───────────────────────────────────────────────────────────────

def _absences(jours: List[str]) -> Dict[tuple, Dict[str, Dict[str, Any]]]:
    """{(marche, jour, shift): {id Discord: demande}}, absences validees. Deux
    demandes pour un meme shift : absences_chatteurs.du_shift tranche.
    Ces jours-la seulement : du_shift relit le fichier a chaque appel, et il
    garde 120 jours de demandes."""
    import absences_chatteurs as ac
    cles = {(x["marche"], x["jour"], x["shift"]) for x in ac.etat()["demandes"].values() if x["jour"] in jours}
    res = {}
    for m, j, s in cles:
        pris = {u: x for u, x in ac.du_shift(j, m, s).items() if x["statut"] == "ok" and x["type"] == "absent"}
        if pris:
            res[(m, j, s)] = pris
    return res


def _personnes(rangs: List[Dict[str, Any]], creneau: str, i: int) -> List[Dict[str, Any]]:
    """Les gens de ce shift ce jour-la, une fois chacun : deux lignes pour deux
    models ne font qu'une personne. `la` : True, False (absent) ou None (repos)."""
    vus: Dict[str, Dict[str, Any]] = {}
    for r in rangs:
        if r["creneau"] != creneau or (r["nom"] == "?" and not r["discord"]):
            continue                            # une ligne vide du tableau n'est personne
        case = set(r["jours"][i])               # « Absent+Absent » est un absent
        la = None if case == {"OFF"} else case != {"Absent"}
        p = vus.setdefault(r["discord"] or r["nom"].casefold(), {"nom": r["nom"], "discord": r["discord"], "la": la})
        if la or p["la"] is None:
            p["la"] = la if la is not None else p["la"]
    return list(vus.values())


def calculer(uid_de: Optional[Callable[[str], Any]] = None, maintenant: Optional[datetime] = None) -> Dict[str, Any]:
    """{jours, marches: {marche: [case]}, vides: [marche], perdues: [demande],
    muet: Discord n'a reconnu personne}.

    Une case : jour, creneau, n (attendus, absents retires), prevus (sans les
    retirer), noms, absents, etat (passe / zero / une / ok). `uid_de` donne
    l'identifiant d'un pseudo Discord ; appele seulement s'il y a une absence."""
    import chatting
    import planning_discord as pl
    import planning_roles
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    jours = [now.date() + timedelta(days=k) for k in range(JOURS)]
    absences, perdues, marches = _absences([j.isoformat() for j in jours]), [], {}
    lus: Dict[str, str] = {}
    pseudos = set()

    def _uid(pseudo: str) -> str:
        if pseudo and pseudo not in lus:
            lus[pseudo] = str((uid_de(pseudo) if uid_de else "") or "")
        return lus.get(pseudo, "")

    for edt in chatting.list_edts():
        m = planning_roles._plateforme_edt(edt).upper()
        if m not in MARCHES:
            continue
        if m in marches:
            dire("double", f"deux plannings {m} : « {edt.get('name')} » n'est pas compte")
            continue
        semaines = {l: pl.lignes(edt, l, avec_discord=True) for l in {chatting.week_start_for(j).isoformat() for j in jours}}
        pseudos |= {r["discord"] for rangs in semaines.values() for r in rangs if r["discord"]}
        cases = []
        for creneau, (a, b) in chatting.CRENEAUX_HORAIRES.items():
            for j in jours:
                gens = _personnes(semaines[chatting.week_start_for(j).isoformat()], creneau, j.weekday())
                bornes = chatting.fenetre_shift(creneau, j)
                passe = bornes["fin"] <= now
                for uid, x in absences.get((m, j.isoformat(), f"{a}-{b}"), {}).items():
                    p = next((p for p in gens if _uid(p["discord"]) == uid), None)
                    if p:
                        p["la"] = False if p["la"] is not None else None
                    elif not passe:
                        perdues.append({"marche": m, "jour": j.isoformat(), "creneau": creneau, "nom": str(x.get("nom") or "?")})
                noms = [p["nom"] for p in gens if p["la"]]
                cases.append({"marche": m, "jour": j.isoformat(), "creneau": creneau, "n": len(noms), "noms": noms,
                              "prevus": sum(p["la"] is not None for p in gens),
                              "absents": [p["nom"] for p in gens if p["la"] is False],
                              "proche": bornes["debut"].timestamp() <= now.timestamp() + PROCHES_H * 3600,
                              "etat": "passe" if passe else "zero" if not noms else "une" if len(noms) == 1 else "ok"})
        if any(c["prevus"] for c in cases):
            marches[m] = cases
    # Une absence introuvable ne dit pas que Discord est muet : on demande tout le planning.
    muet = bool(lus) and not any(map(_uid, sorted(pseudos)))
    # Un planning illisible ou pas encore rempli n'est pas une semaine de trous.
    return {"jours": [j.isoformat() for j in jours], "marches": marches,
            "vides": [m for m in MARCHES if m not in marches], "perdues": perdues,
            "muet": muet}


# ─── le message du matin ─────────────────────────────────────────────────────

def _jour_lisible(jour: str) -> str:
    import chatting
    j = datetime.fromisoformat(jour)
    return f"{chatting.DAYS_SHORT[j.weekday()].lower()} {j:%d/%m}"


def _phrases(cases: List[Dict[str, Any]]) -> List[str]:
    """Une ligne par shift : un depart touche sept jours, pas sept lignes."""
    groupes: Dict[tuple, List[str]] = {}
    for c in cases:
        qui = (f" : reste {c['noms'][0]}" if c["noms"] else "") + (f" ({', '.join(c['absents'])} absent{'s' if len(c['absents']) > 1 else ''})" if c["absents"] else "")
        groupes.setdefault((c["marche"], c["creneau"], qui), []).append(c["jour"])
    return [f"• {NOMS[m]} {cr}, " + ("tous les jours" if len(js) == JOURS else ", ".join(map(_jour_lisible, js))) + qui
            for (m, cr, qui), js in groupes.items()]


def preparer(vue: Dict[str, Any], d: Dict[str, Any]) -> Dict[str, Any]:
    """{texte ("" : rien a dire), habitude, dits} ; n'ecrit rien."""
    habitude = dict(d["habitude"])
    dits = {k: n for k, n in d["dits"].items() if k.count("|") >= 2 and k.split("|")[1] >= vue["jours"][0]}
    zeros, baisses = [], []
    for m, cases in vue["marches"].items():
        for c in cases:
            if c["etat"] == "passe":
                continue
            cle, hab = f"{m}|{c['jour']}|{c['creneau']}", f"{m}|{datetime.fromisoformat(c['jour']).weekday()}|{c['creneau']}"
            # Moins de monde que prevu (absence), ou que le meme jour d'avant (depart).
            baisse = c["n"] < max(c["prevus"], habitude.get(hab, 0))
            habitude[hab] = c["prevus"]
            if c["n"] > 1:
                dits.pop(cle, None)             # comble : si ca retombe, on le redira
            elif c["n"] == 0 and c["proche"]:
                zeros.append(c)                 # redit chaque matin tant que c'est vide
                dits[cle] = 0
            elif baisse and dits.get(cle, 99) > c["n"]:
                (baisses if c["n"] else zeros).append(c)
                dits[cle] = c["n"]
    perdues = []
    for x in vue["perdues"]:
        cle = f"{x['marche']}|{x['jour']}|{x['creneau']}|{x['nom']}"
        if cle not in dits:
            dits[cle] = 0
            perdues.append(f"• {x['nom']}, {NOMS[x['marche']]} {x['creneau']}, {_jour_lisible(x['jour'])}")
    blocs = [("🔴 Personne", _phrases(zeros)), ("🟠 Plus qu’une personne", _phrases(baisses)),
             ("❔ Absence validée, " + ("Discord illisible" if vue["muet"] else "introuvable au planning"), perdues)]
    texte = "\n\n".join(f"**{t}**\n" + "\n".join(p) for t, p in blocs if p)
    return {"texte": _tenir(f"📅 **Trous du planning**\n\n{texte}") if texte else "", "habitude": habitude, "dits": dits}


def _tenir(texte: str) -> str:
    """Discord refuse au-dela de 2000 signes : on coupe a la ligne, en le disant."""
    lignes, coupees = texte.split("\n"), 0
    while len("\n".join(lignes)) > TEXTE_MAX:
        coupees += lignes.pop().startswith("•")
    return "\n".join(lignes) + (f"\n… et {coupees} de plus, sur le planning du site" if coupees else "")


def un_tour(uid_de: Optional[Callable[[str], Any]] = None, envoyer: Optional[Callable[[str], str]] = None,
            maintenant: Optional[datetime] = None) -> str:
    """Appele toutes les 5 minutes par le site ; agit une fois par jour, a
    partir de 9 h. `envoyer(texte)` rend "" ou la raison du refus, et n'est
    appele qu'en mode « en_ligne »."""
    import pointage_discord as pt
    now = pt._maintenant(maintenant)
    jour = now.date().isoformat()
    with _VERROU:
        d = etat()
        if now.hour < HEURE_MESSAGE or d["jour"] == jour:
            return "pas l’heure"
        vue = calculer(uid_de, now)
        dire("vides", f"planning vide ou illisible : {', '.join(vue['vides'])}" if vue["vides"] else "")
        if not vue["marches"]:
            return "planning vide, rien fait"
        # Discord muet : chaque absence validee passerait pour introuvable, et le
        # message du jour serait faux. On repasse, jusqu'a midi.
        if vue["muet"] and now.hour < ATTENTE_DISCORD_H:
            dire("muet", "Discord ne reconnaît personne, message remis au prochain passage")
            return "Discord muet, on réessaie"
        dire("muet", "")
        p = preparer(vue, d)
        neuf = {**d, "jour": jour, "habitude": p["habitude"], "dits": p["dits"]}
        reel = mode() == "en_ligne"
        # Messages prives fermes : une fois par heure, pas toutes les 5 minutes.
        if reel and p["texte"] and 0 <= now.timestamp() - _REFUS["ts"] < REPRISE_S:
            return "refusé, on réessaie plus tard"
        if p["texte"]:
            neuf["journal"] = (d["journal"] + [{"le": now.isoformat(timespec="minutes"), "mode": "en_ligne" if reel else "essai",
                                                "pour": "propriétaire, message privé", "texte": p["texte"]}])[-JOURNAL_MAX:]
        # Range AVANT d'envoyer : sinon une ecriture refusee le renverrait toutes les 5 minutes.
        if not safe_json.write(ETAT, neuf):
            return "état non écrit, rien envoyé"
        if not p["texte"]:
            return "aucun trou"
        if not reel:
            return "préparé (essai)"
        try:
            refus = envoyer(p["texte"]) if envoyer else "aucun envoi branché"
        except Exception as e:                          # noqa: BLE001
            refus = f"{type(e).__name__}: {e}"
        dire("envoi", f"message refusé : {refus}" if refus else "")
        if refus:
            _REFUS["ts"] = now.timestamp()
            safe_json.write(ETAT, d)            # pas parti : on reessaie dans une heure
            return "refusé"
        return "envoyé"


# ─── la grille du site ───────────────────────────────────────────────────────

# Les couleurs des cases du planning : texte fonce sur fond clair, lisibles dans
# les deux themes (la regle du theme clair assombrit tout blanc en style inline).
_TEINTES = {"zero": "background:#fca5a5;color:#7f1d1d;font-weight:800", "une": "background:#fed7aa;color:#7c2d12;font-weight:800",
            "ok": "color:#888", "passe": "color:#888;opacity:.35"}


def grille(vue: Dict[str, Any]) -> str:
    """Le contenu du bloc, refait apres chaque case changee (/chatting/trous)."""
    import chatting
    a_venir = [c for cases in vue["marches"].values() for c in cases]
    nb = {e: sum(c["etat"] == e for c in a_venir) for e in ("zero", "une")}
    bout = []
    for m in MARCHES:
        if m in vue["vides"]:
            bout.append(f"<div style='color:#888;font-size:12px'>{NOMS[m]} : planning vide</div>")
            continue
        tete = "".join(f"<th style='padding:3px 6px;color:#888;font-size:11px;font-weight:600'>{chatting.DAYS_SHORT[j.weekday()]} {j.day}</th>"
                       for j in map(datetime.fromisoformat, vue["jours"]))
        rangs = ""
        for cr in chatting.CRENEAUX_HORAIRES:
            rangs += f"<tr><td style='padding:3px 8px 3px 0;color:#888;white-space:nowrap'>{chatting.creneau_lisible(cr)}</td>"
            for c in vue["marches"][m]:
                if c["creneau"] == cr:
                    qui = f"{NOMS[m]} {cr}, {_jour_lisible(c['jour'])} : {', '.join(c['noms']) or 'personne'}" \
                          + (f" · absent : {', '.join(c['absents'])}" if c["absents"] else "")
                    rangs += (f"<td class='chat-trou' data-etat='{c['etat']}' data-qui='{escape(qui, quote=True)}' title='{escape(qui, quote=True)}' "
                              f"onclick='chatTrouQui(this)' style='padding:4px 6px;text-align:center;cursor:pointer;min-width:38px;{_TEINTES[c['etat']]}'>{c['n']}</td>")
            rangs += "</tr>"
        bout.append(f"<div style='overflow-x:auto'><table style='border-collapse:separate;border-spacing:2px;font-size:12px'><thead><tr>"
                    f"<th style='text-align:left;font-size:12px;padding-right:8px'>{NOMS[m]}</th>{tete}</tr></thead><tbody>{rangs}</tbody></table></div>")
    pourquoi = "Discord illisible pour l’instant" if vue["muet"] else "introuvable au planning"
    perdues = "".join(f"<div style='color:#f97341;font-size:12px;margin-top:6px'>Absence validée, {pourquoi} : "
                      f"{escape(x['nom'])}, {NOMS[x['marche']]} {x['creneau']}, {_jour_lisible(x['jour'])}</div>" for x in vue["perdues"])
    s = lambda n: "s" if n > 1 else ""                  # noqa: E731
    return ("<div style='display:flex;gap:14px;align-items:baseline;flex-wrap:wrap;margin-bottom:8px;font-size:12px'>"
            "<b style='font-size:13px'>Trous sur 7 jours</b>"
            f"<span style='color:{'#ef4444' if nb['zero'] else '#888'}'><b>{nb['zero']}</b> <span>shift{s(nb['zero'])} sans personne</span></span>"
            f"<span style='color:{'#f97341' if nb['une'] else '#888'}'><b>{nb['une']}</b> <span>shift{s(nb['une'])} à une seule personne</span></span></div>"
            f"<div style='display:flex;gap:28px;flex-wrap:wrap'>{''.join(bout)}</div>{perdues}"
            "<div id='chat-trou-qui' style='color:#888;font-size:12px;min-height:16px;margin-top:6px'></div>")


_JS = """<script>
window.chatTrouQui = function(td){
  var l = document.getElementById('chat-trou-qui'); if(l) l.textContent = td.dataset.qui;
};
// Appele par le planning apres chaque case enregistree. Le numero : une reponse
// lente ne doit pas remettre la grille d avant par-dessus la nouvelle.
window.chatTrous = function(){
  var n = window._chatTrousN = (window._chatTrousN || 0) + 1;
  setTimeout(async function(){
    if(n !== window._chatTrousN) return;
    try{
      var r = await fetch('/chatting/trous', {credentials:'same-origin'});
      if(!r.ok) throw new Error('HTTP ' + r.status);
      var h = await r.text(), b = document.getElementById('chat-trous');
      if(b && n === window._chatTrousN) b.innerHTML = h;
    }catch(e){
      console.error('chatTrous:', e);
      var l = document.getElementById('chat-trou-qui'); if(l) l.textContent = 'Grille pas à jour : recharge la page.';
    }
  }, 300);
};
</script>"""


def bloc(uid_de: Optional[Callable[[str], Any]] = None, maintenant: Optional[datetime] = None) -> str:
    """Le bloc du haut du planning. Une panne ici ne doit pas emporter le planning."""
    try:
        contenu = grille(calculer(uid_de, maintenant))
        dire("grille", "")
    except Exception as e:                              # noqa: BLE001
        dire("grille", f"grille impossible : {type(e).__name__}: {e}")
        contenu = "<span style='color:#f97341;font-size:12px'>Trous sur 7 jours : lecture impossible</span>"
    return f"<div id='chat-trous' style='border:1px solid #2a2a2f;padding:12px 14px;margin-bottom:14px'>{contenu}</div>{_JS}"
