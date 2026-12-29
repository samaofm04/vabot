# -*- coding: utf-8 -*-
"""L'organigramme de l'agence : qui est sous qui, combien de monde par poste.

POURQUOI (propriétaire, 03/12/2026)
    « Mettre moi à la tête, avoir les managers, le rôle de chaque personne et
    voir directement il y a combien de VA pour chaque modèle. » Il parlait
    d'une application de cartes à remplir à la main (Miro) ; ici le tableau se
    remplit seul depuis les rôles Discord. Le même jour il a donné la forme :

        lui, « You »
        ├── Andy   isolé : présence des équipes, site, comptabilité, IA
        └── Enzo   models, scripts, contenu, suivi des VA et des managers
             ├── Trafic        York et Noum, chacun ses VA (POLE IG)
             ├── Chatting MYM  mini-boss, managers, chatteurs PAR SHIFT
             └── Chatting OF   idem

D'OÙ VIENT CHAQUE CHOSE
    Trafic      les rôles de POLE IG : TEAM LEADER, rôle de model
                (pseudo_model), rôle Proxy N (proxy_plein).
    Chatting    les rôles de YouLab AGENCY, lus comme le planning les lit
                (planning_roles.lire) : CHETTER MYM / CHATTER OF + un shift.
                Les managers : le rôle MANAGEW CHETTEW du serveur ET les
                fiches de la paie (revenus_managers), qui disent leur
                plateforme et leurs shifts. Les mini-boss : les fiches de la
                paie seulement — le rôle MINI BOSS du serveur est porté par
                dix personnes dont la moitié ne supervise aucun chatteur.
    Direction   Andy et Enzo ne se lisent dans aucun rôle : DIRECTION, plus bas.

    L'équipe d'un VA : d'abord son RÔLE D'ÉQUIPE sur POLE IG — un rôle qui
    porte le nom d'un team leader (« York », « Noum », créés le 03/12/2026 :
    « comme ça, tu sais directement la différence »). York est le pseudo
    d'Emérick (york_emeric) : le rôle est reconnu s'il est un mot d'un des
    noms du leader. Sans rôle d'équipe, c'est rangé sur la
    page et gardé dans data/organigramme.json ({"equipes": {VA: leader},
    "defaut": leader}). « defaut » reçoit tout VA pas rangé (propriétaire :
    « l'équipe de Noum, c'est Prisca et les autres, tout le reste c'est du
    Emérick »).

    Personne n'est écarté en silence : chatteur sans shift, VA sans leader,
    membre sans rôle, MINI BOSS du serveur sans fiche — tous comptés et nommés.

Un VA sur deux models apparaît sous chacune ET compte pour deux (propriétaire,
03/12/2026 : « il est mis plusieurs fois, et ça compte comme plusieurs VA ») ;
le nombre de personnes est dit à côté. Un chatteur sur deux shifts apparaît
dans chacun mais compte une fois.
"""
from __future__ import annotations

import html as _h
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

import safe_json

FICHIER = Path(__file__).resolve().parent / "data" / "organigramme.json"
#: Le rôle des chefs d'équipe sur POLE IG, sans décor ni casse.
ROLE_LEADER = "team leader"
#: Le rôle des managers de chatteurs sur YouLab AGENCY (orthographe du serveur).
ROLES_MANAGER = ("managew chettew", "manager chatter", "manager chatteur")
#: Le rôle MINI BOSS du serveur : lu seulement pour dire qui le porte sans fiche.
ROLES_MINIBOSS = ("mini boss", "miniboss", "mini-boss")
CRENEAUX = ("02h-08h", "08h-14h", "14h-20h", "20h-02h")
PLATEFORMES = (("mym", "MYM"), ("of", "OnlyFans"))

#: Les deux personnes qui lui rendent compte (dit par lui le 03/12/2026).
#: « pseudos » : leurs noms sur les serveurs, pour ne pas les ranger ailleurs.
DIRECTION = (
    {"nom": "Andy", "titre": "Site, présence et comptabilité", "isole": True,
     "pseudos": ("and", "andy", "andeye7", "andy assistant du boss"),
     # détaillées par lui le 29/12/2026 (voir FICHES["andy"])
     "missions": ("Présence et travail des équipes",
                  "Site et développement",
                  "IA : ce qui peut nous aider",
                  "Nouvelles sources d'acquisition",
                  "Régler les problèmes",
                  "Comptabilité : on gagne ou on perd")},
    {"nom": "Enzo", "titre": "Models, trafic et chatting", "isole": False,
     "pseudos": ("enzo",),
     "missions": ("Communication avec les models",
                  "Scripts et demandes de contenu de la semaine",
                  # dit par lui le 29/12/2026 : « Enzo est censé retravailler sur les scripts que Boya fait »
                  "Retravailler les scripts que fait Boya : les relire et les améliorer",
                  "Suivi des VA et des managers",
                  "Stratégies à mettre en place",
                  # dit par lui le 29/12/2026 (« vas-y ») : déjà rangé ainsi dans l'arbre
                  "Manager du chatting OnlyFans, avec Esdras, sous Boya")},
)

#: Le rôle de chacun en détail, ce qu'il doit faire (propriétaire, 29/12/2026 :
#: « savoir le rôle de Boya, le rôle de Andy et de tout le monde, ce qu'ils
#: sont censés faire » ; « détaille le rôle, comme ça je sais exactement tout
#: ce qu'ils ont à faire »). Clé : le nom en minuscules, tel que l'arbre
#: l'affiche. Chaque mission : (titre court montré dans l'arbre, détail montré
#: dans « Rôle de chacun »). Une personne sans fiche n'a rien de plus.
FICHES = {
    "boya": {"nom": "Boya", "poste": "Gérant du chatting, OnlyFans et MYM", "missions": (
        ("Formation",
         "Forme lui-même les chatteurs, nouveaux comme anciens : regarde leurs "
         "réactions et leur fait apprendre."),
        ("Suivi après la formation",
         "Suit chaque chatteur formé : qui reste, qui part, comment il avance."),
        ("Tournée des shifts",
         "Passe au début, au milieu et à la fin du shift, sur au moins 3 shifts "
         "sur 4, en MYM comme en OF. Montre qu'il est le boss : quand il passe, "
         "tout le monde doit être nickel."),
        ("Présence",
         "À chaque tournée, note qui est là et qui ne l'est pas, chatteurs et managers."),
        ("Pointage, absences et remplacements",
         "Vérifie que chacun pointe son début, ses pauses, ses reprises et sa fin, "
         "suit les absences et s'assure que les remplacements sont faits. "
         "Un trou dans un shift ou un problème non réglé, c'est sa responsabilité."),
        ("Scripts",
         "Un script KYC pour toutes les models, et les nouveaux scripts, "
         "du lundi au jeudi. Enzo les retravaille ensuite."),
    )},
}
FICHES["andy"] = {"nom": "Andy", "poste": "Responsable : site, IA, acquisition", "missions": (
    ("Présence et travail des équipes",
     "Vérifie derrière que tout le monde est présent, chatteurs, managers et "
     "mini-boss, et que les managers font leur travail."),
    ("Site et développement",
     "Développe et optimise le site et les outils de l'agence."),
    ("IA : ce qui peut nous aider",
     "Cherche et met en place tout ce que l'IA peut faire pour l'agence, "
     "vidéos et outils compris."),
    ("Nouvelles sources d'acquisition",
     "En propose de nouvelles et les teste, lui-même ou avec un type de VA. "
     "Ensuite, les équipes prennent le relais et font les vérifications."),
    ("Régler les problèmes",
     "Les problèmes qui remontent, c'est à lui de les régler."),
    ("Comptabilité", "Savoir si on gagne ou si on perd."),
)}
for _p in DIRECTION:
    # Andy et Enzo : leurs missions du 03/12, sans détail de plus pour l'instant
    FICHES.setdefault(_p["nom"].casefold(), {
        "nom": _p["nom"], "poste": _p["titre"],
        "missions": tuple((m, "") for m in _p["missions"])})


def _cle(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return " ".join(t.casefold().split())


def etat() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, default={})
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("equipes"), dict):
        d["equipes"] = {}
    return d


def ranger(va: Any, leader: Any) -> bool:
    """Range un VA sous un leader (leader vide : le sortir de toute équipe).
    va == "defaut" : le leader qui reçoit tout VA pas rangé."""
    va, leader = str(va or "").strip(), str(leader or "").strip()
    if (va != "defaut" and not va.isdigit()) or (leader and not leader.isdigit()):
        return False
    d = etat()
    if va == "defaut":
        d["defaut"] = leader
    elif leader:
        d["equipes"][va] = leader
    else:
        d["equipes"].pop(va, None)
    return bool(safe_json.write(FICHIER, d))


def _nom(m: Any) -> str:
    return str(getattr(m, "global_name", None) or getattr(m, "name", None) or "?")


#: Rôle « x2 » de POLE IG : le VA tient 2 téléphones (propriétaire, 04/12/2026 :
#: « un rôle par téléphone, x1, x2, comme ça je sais si leur paiement est
#: multiplié »). Rôles x1, x2, x3 créés ce jour-là ; c'est lui qui les pose.
import re as _re
_RE_TEL = _re.compile(r"^\s*[x×]\s*(\d{1,2})\s*$", _re.I)


def _telephones(noms_roles: Iterable[str]) -> List[int]:
    """Les nombres de téléphones que disent les rôles d'un membre (0, 1 ou
    plusieurs rôles « xN »)."""
    return sorted({int(m.group(1)) for m in (_RE_TEL.match(n) for n in noms_roles) if m and int(m.group(1)) > 0})


def _mots(m: Any) -> set:
    """Les mots des noms d'un membre (pseudo, nom affiché, surnom du serveur)."""
    import re
    mots: set = set()
    for n in (getattr(m, "name", None), getattr(m, "global_name", None), getattr(m, "nick", None)):
        mots |= {x for x in re.split(r"[^a-z0-9]+", _cle(n)) if len(x) >= 3}
    return mots


def _direction(noms: Iterable[Any]) -> bool:
    cles = {_cle(n) for n in noms if n}
    return any(cles & set(p["pseudos"]) for p in DIRECTION)


def relever(guild: Any) -> Optional[Dict[str, Any]]:
    """Ce que les rôles de POLE IG disent, ou None sans serveur (bot pas prêt)."""
    if guild is None:
        return None
    import pseudo_model as pm
    import proxy_plein
    models = list(pm.models_du_serveur(guild))
    proxy_de: Dict[int, int] = {}
    for n, vas in proxy_plein.porteurs(guild).items():
        for uid, _nom_va in vas:
            proxy_de[uid] = n
    proprio = getattr(guild, "owner_id", None)
    leaders: List[Dict[str, Any]] = []
    vas: List[Dict[str, Any]] = []
    sans: List[str] = []
    tete = ""
    for m in sorted(list(getattr(guild, "members", None) or []), key=lambda x: _nom(x).casefold()):
        if getattr(m, "bot", False):
            continue
        uid = int(getattr(m, "id", 0) or 0)
        noms_roles = {str(getattr(r, "name", "") or "").strip().casefold()
                      for r in (getattr(m, "roles", None) or [])}
        mo = pm.models_du_membre(m, models)
        tels = _telephones(noms_roles)
        # deux rôles « xN » : on garde le plus grand, et la page le signale
        fiche = {"id": str(uid), "nom": _nom(m), "models": mo, "proxy": proxy_de.get(uid),
                 "tel": tels[-1] if tels else None, "tel_double": len(tels) > 1,
                 "_mots": _mots(m), "_roles": noms_roles}
        if uid == proprio:
            tete = fiche["nom"]
        elif _direction((getattr(m, "name", None), getattr(m, "global_name", None))):
            continue                      # Andy, Enzo : déjà posés au-dessus
        elif ROLE_LEADER in noms_roles:
            leaders.append(fiche)
        elif mo:
            vas.append(fiche)
        else:
            sans.append(fiche["nom"])
    # Les rôles d'équipe : un rôle du serveur dont le nom est un mot du nom
    # d'UN SEUL team leader. Les rôles de model, de proxy et TEAM LEADER n'en
    # sont jamais, même si un leader s'appelait comme une model.
    roles_equipe: Dict[str, Dict[str, str]] = {}
    for ro in list(getattr(guild, "roles", None) or []):
        nom_role = str(getattr(ro, "name", "") or "").strip()
        k = _cle(nom_role)
        if not k or k in models or k == ROLE_LEADER or proxy_plein._RE.match(nom_role):
            continue
        chefs = [l for l in leaders if k in l["_mots"]]
        if len(chefs) == 1:
            roles_equipe[nom_role.casefold()] = {"role": nom_role, "leader": chefs[0]["id"]}
    deux_equipes: List[str] = []
    for v in vas:
        portes = [x for k, x in roles_equipe.items() if k in v["_roles"]]
        if len({x["leader"] for x in portes}) == 1:
            v["chef"], v["chef_role"] = portes[0]["leader"], portes[0]["role"]
        elif portes:
            # deux rôles d'équipe : on ne choisit pas à sa place, c'est dit
            deux_equipes.append(v["nom"])
    for f in leaders + vas:
        f.pop("_mots", None)
        f.pop("_roles", None)
    return {"serveur": str(getattr(guild, "name", "") or ""), "tete": tete, "models": models,
            "leaders": leaders, "vas": vas, "sans": sans,
            "roles_equipe": sorted(x["role"] for x in roles_equipe.values()),
            "deux_equipes": deux_equipes,
            "proxys": len(proxy_plein.porteurs(guild))}


def _creneau(plage: Any) -> str:
    try:
        a, b = int(plage[0]), int(plage[1])
    except Exception:                                        # noqa: BLE001
        return ""
    c = f"{a:02d}h-{b:02d}h"
    return c if c in CRENEAUX else ""


def relever_chatting(membres: Optional[List[Mapping[str, Any]]],
                     roles: Optional[List[Mapping[str, Any]]],
                     fiches: Optional[List[Mapping[str, Any]]] = None,
                     segments: Optional[Mapping[str, str]] = None) -> Optional[Dict[str, Any]]:
    """Le chatting, par plateforme puis par shift, ou None si le serveur des
    chatteurs n'a pas pu être lu.

    membres / roles : ceux de YouLab AGENCY ({username, affiche, roles: [id]},
    {id, name}). fiches : revenus_managers.personnes(). segments : {identifiant
    du compte MyPuls: "mym" | "of_fr" | …}, pour savoir de quelle plateforme
    sont les cases d'un manager."""
    if membres is None or roles is None:
        return None
    import planning_roles as pr
    lus = pr.lire(membres, roles)
    nom_role = {str(r.get("id")): _cle(r.get("name")) for r in roles}
    segments = {str(k): str(v) for k, v in (segments or {}).items()}

    def plateforme_seg(seg: str) -> str:
        return "mym" if seg == "mym" else "of"

    staff: Dict[str, Dict[str, Any]] = {}          # pseudo -> fiche de manager / mini-boss
    for f in (fiches or []):
        pseudo = _cle(f.get("discord")) or "fiche:" + str(f.get("id"))
        pfs, shifts = set(), set()
        for cid, plages in (f.get("cases") or {}).items():
            if plages:
                pfs.add(plateforme_seg(segments.get(str(cid), "")))
                shifts |= {_creneau(p) for p in plages}
        if f.get("role") == "miniboss":
            portee = f.get("portee") or "tout"
            pfs = ({"mym", "of"} if portee == "tout" else {portee} if portee in ("mym", "of")
                   else {plateforme_seg(segments.get(str(c), "")) for c in (f.get("models") or [])})
        staff[pseudo] = {"nom": str(f.get("nom") or pseudo), "role": f.get("role") or "manager",
                         "plateformes": sorted(pfs), "shifts": [c for c in CRENEAUX if c in shifts],
                         "source": "paie"}
    sans_fiche: List[str] = []
    for m in membres:
        pseudo = _cle(m.get("username"))
        portes = {nom_role.get(str(r), "") for r in (m.get("roles") or [])}
        lu = lus.get(pseudo) or {}
        if portes & set(ROLES_MANAGER):
            s = staff.setdefault(pseudo, {"nom": pr.nom_propre(m.get("affiche")) or pseudo, "role": "manager",
                                          "affiche": str(m.get("affiche") or pseudo),
                                          "plateformes": [], "shifts": [], "source": "Discord"})
            if s["role"] == "manager":
                # plateforme : les cases de la paie, sinon ses rôles MYM / OF.
                # shifts : ceux de la paie ET ceux de ses rôles Discord — Ghost
                # a 08h-14h + 14h-20h dans la paie et 14h-20h + 20h-02h en
                # rôles (03/12/2026) : on montre les trois plutôt que d'en
                # écarter un sans savoir lequel est périmé.
                s["plateformes"] = s["plateformes"] or list(lu.get("plateformes") or [])
                tous = set(s["shifts"]) | set(lu.get("shifts") or [])
                s["shifts"] = [c for c in CRENEAUX if c in tous]
        elif (portes & set(ROLES_MINIBOSS)) and pseudo not in staff and not _direction(
                [m.get("username"), m.get("affiche")]):
            sans_fiche.append(str(m.get("affiche") or pseudo))
    out: Dict[str, Any] = {"plateformes": {}, "miniboss_sans_fiche": sorted(sans_fiche, key=_cle),
                           "staff_sans_plateforme": sorted(
                               (s.get("affiche") or s["nom"] for s in staff.values() if not s["plateformes"]), key=_cle)}
    for pf, _titre in PLATEFORMES:
        chatteurs = {p: v for p, v in lus.items() if pf in v["plateformes"] and p not in staff}
        par_shift = {c: sorted((pr.nom_propre(v["affiche"]) or p for p, v in chatteurs.items()
                                if c in v["shifts"]), key=_cle) for c in CRENEAUX}
        sans_shift = sorted((pr.nom_propre(v["affiche"]) or p for p, v in chatteurs.items()
                             if not v["shifts"]), key=_cle)
        managers = [s for s in staff.values() if s["role"] == "manager" and pf in s["plateformes"]]
        out["plateformes"][pf] = {
            "miniboss": sorted((s["nom"] for s in staff.values()
                                if s["role"] == "miniboss" and pf in s["plateformes"]), key=_cle),
            "managers": {c: sorted((s["nom"] for s in managers if c in s["shifts"]), key=_cle)
                         for c in CRENEAUX},
            "managers_sans_shift": sorted((s["nom"] for s in managers if not s["shifts"]), key=_cle),
            # dans l'ordre de leurs shifts : le tableau les pose entre le
            # mini-boss et les shifts qu'ils tiennent
            "liste_managers": sorted(({"nom": s["nom"], "shifts": list(s["shifts"])} for s in managers),
                                     key=lambda x: (not x["shifts"],
                                                    CRENEAUX.index(x["shifts"][0]) if x["shifts"] else 0,
                                                    _cle(x["nom"]))),
            "nb_managers": len(managers),
            "shifts": par_shift, "sans_shift": sans_shift, "total": len(chatteurs)}
    return out


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f0f0f;color:#f2f2f3;-webkit-font-smoothing:antialiased;letter-spacing:-.01em;
font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;font-weight:650;margin:0}
.sous{color:#9d9d9f;font-size:13px;margin:4px 0 22px}
a.retour{color:#60a5fa;font-size:13px;text-decoration:none}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:26px}
.carte{background:#252525;border:1px solid #2a2a2a;border-radius:16px;padding:16px 18px}
.kpis .lab{font-size:13px;font-weight:500;color:#9d9d9f}
.kpis .val{font-size:26px;font-weight:650;margin-top:2px}
.tete{width:240px;margin:0 auto;text-align:center;border-color:#3b82f6}
.tete b,.leader b{display:block;font-size:15px;font-weight:650}
.role{font-size:12px;color:#9d9d9f}
.trait{width:1px;height:22px;background:#3a3a3a;margin:0 auto}
.rang{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.leader{text-align:center}
.puces{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px;justify-content:center}
.model .puces{justify-content:flex-start}
.puce{background:#191b20;border:1px solid #2b2e35;border-radius:999px;padding:4px 10px;font-size:12px;color:#d6d6d8}
.puce i{font-style:normal;color:#9d9d9f;margin-left:5px}
.vide{font-size:12px;color:#9d9d9f}
.model .haut{display:flex;justify-content:space-between;align-items:baseline}
.model b{font-size:15px;font-weight:650}
.model .nb{font-size:13px;color:#60a5fa;font-weight:600}
h2{font-size:15px;font-weight:650;margin:30px 0 10px}
table{width:100%;border-collapse:collapse;font-size:13px}
td,th{padding:9px 10px;border-bottom:1px solid #2a2a2a;text-align:left}
th{color:#9d9d9f;font-weight:500}
select{background:#141414;color:#f2f2f3;border:1px solid #2a2a2a;border-radius:8px;padding:6px 8px;font-size:13px}
.note{font-size:12px;color:#9d9d9f;margin-top:14px}
.alerte{color:#fbbf24}

.tableau{position:relative;height:72vh;min-height:460px;border:1px solid #2a2a2a;border-radius:16px;overflow:hidden;
background-color:#161616;background-image:radial-gradient(#333 1px,transparent 1px);background-size:22px 22px;
cursor:grab;touch-action:none;user-select:none}
.tableau.prise{cursor:grabbing}
.tableau:fullscreen{height:100vh;border:0;border-radius:0}
.tableau:-webkit-full-screen{height:100vh;border:0;border-radius:0}
body.cadre main{padding:0 0 30px;max-width:none}
body.cadre{background:transparent}
.plan{position:absolute;left:0;top:0;transform-origin:0 0;padding:40px;white-space:nowrap}
.outils{position:absolute;right:12px;bottom:12px;display:flex;gap:6px;z-index:2}
.outils button{background:#252525;color:#f2f2f3;border:1px solid #2a2a2a;border-radius:10px;min-width:36px;height:36px;
font-size:15px;cursor:pointer;padding:0 10px}
.outils button:hover{background:#363636}
.tag.tel{background:#2b2e35;color:#d6d6d8}
.tag.tel.plus{background:#fbbf24;color:#1c1c1e}
.outils.synchro{right:auto;bottom:auto;left:12px;top:12px;align-items:center}
.setat{background:#252525;border:1px solid #2a2a2a;border-radius:10px;height:36px;line-height:34px;padding:0 12px;
font-size:13px;color:#9d9d9f;font-variant-numeric:tabular-nums}
.setat.ok{color:#34d399;border-color:#34d399}
.setat.rate{color:#fbbf24;border-color:#fbbf24}
.noeud{display:inline-block;background:#252525;border:1px solid #3a3a3a;border-radius:12px;padding:10px 14px;
min-width:150px;text-align:center;white-space:normal}
.noeud b{display:block;font-size:14px;font-weight:650}
.noeud.boss{border-color:#3b82f6;border-width:2px;min-width:190px}
.noeud.chef,.noeud.range{min-width:214px}
.noeud.chef{border-color:#60a5fa}
.noeud.chef.fiche{max-width:270px;text-align:left}
.noeud.chef.fiche b,.noeud.chef.fiche .role{text-align:center;display:block}
.fiches{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.fiches .carte>b{font-size:15px;font-weight:650}
.fiches ol{margin:10px 0 0;padding-left:20px}
.fiches li{font-size:13px;color:#d6d6d8;margin-top:8px;line-height:1.45}
.fiches li strong{color:#f2f2f3;font-weight:600}
.noeud.range{border-style:dashed;border-color:#fbbf24}
.noeud.va{min-width:170px;text-align:left;padding:8px 12px}
.tag{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:600;margin:4px 4px 0 0;color:#111}
.tag.px{background:#191b20;color:#9d9d9f;border:1px solid #2b2e35}
.arbre,.arbre ul{list-style:none;margin:0;padding:0}
.arbre{display:flex;justify-content:center}
.arbre li{position:relative;text-align:center}
.arbre>li{display:flex;flex-direction:column;align-items:center}
.arbre ul.rangee{display:flex;justify-content:center;padding-top:26px;position:relative}
.arbre ul.rangee::before{content:"";position:absolute;top:0;left:50%;width:1px;height:26px;background:#555}
.arbre ul.rangee>li{padding:26px 14px 0;display:flex;flex-direction:column;align-items:center}
.arbre ul.rangee>li::before{content:"";position:absolute;top:0;left:0;right:0;height:1px;background:#555}
.arbre ul.rangee>li:first-child::before{left:50%}
.arbre ul.rangee>li:last-child::before{right:50%}
.arbre ul.rangee>li:only-child::before{display:none}
.arbre ul.rangee>li::after{content:"";position:absolute;top:0;left:50%;width:1px;height:26px;background:#555}
.arbre ul.pile{text-align:left;padding:14px 0 0 0;border-left:1px solid #555;align-self:center;min-width:150px}
.arbre ul.pile>li{padding:0 0 10px 18px;text-align:left}
.arbre ul.pile>li::before{content:"";position:absolute;left:0;top:20px;width:18px;height:1px;background:#555}
.arbre ul.pile>li:last-child{padding-bottom:0}
.noeud.dir{min-width:250px;max-width:270px;border-color:#60a5fa;text-align:left}
.noeud.dir b,.noeud.dir .role{text-align:center;display:block}
.mission{display:block;font-size:11.5px;color:#b9b9bc;margin-top:5px;padding-left:10px;position:relative}
.mission::before{content:"";position:absolute;left:0;top:7px;width:4px;height:4px;border-radius:50%;background:#60a5fa}
.noeud.model{min-width:150px;background:#191b20}
.noeud.groupe{min-width:214px;background:#191b20;border-color:#3b82f6}
.noeud.shift{min-width:150px;background:#191b20}
.noeud.mini{min-width:120px;padding:5px 10px;font-size:12px;text-align:left;border-radius:9px}
.noeud.mgr{min-width:200px;border-color:#3b82f6}
.noeud.mgr b{color:#60a5fa}
.noeud.range{max-width:240px}
.arbre ul.pile>li:has(>.mini){padding-bottom:6px}
.arbre ul.pile>li:has(>.mini)::before{top:14px}
form.defaut{font-size:13px;color:#9d9d9f;margin-bottom:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
"""

JS = """
(function(){
  var t=document.getElementById("tableau"),p=document.getElementById("plan");
  if(!t||!p)return;
  var x=0,y=0,z=1,prise=null;
  function poser(){p.style.transform="translate("+x+"px,"+y+"px) scale("+z+")";}
  function centrer(){
    var lt=t.clientWidth,ht=t.clientHeight,lp=p.offsetWidth,hp=p.offsetHeight;
    z=Math.min(1,lt/lp,ht/hp);if(z<0.25)z=0.25;
    x=(lt-lp*z)/2;y=Math.max(0,(ht-hp*z)/2);poser();
  }
  function zoomer(f,cx,cy){
    var n=Math.min(2.5,Math.max(0.25,z*f));
    x=cx-(cx-x)*(n/z);y=cy-(cy-y)*(n/z);z=n;poser();
  }
  t.addEventListener("pointerdown",function(e){
    if(e.target.closest(".outils"))return;
    prise={x:e.clientX-x,y:e.clientY-y};t.classList.add("prise");t.setPointerCapture(e.pointerId);
  });
  t.addEventListener("pointermove",function(e){if(!prise)return;x=e.clientX-prise.x;y=e.clientY-prise.y;poser();});
  function lacher(){prise=null;t.classList.remove("prise");}
  t.addEventListener("pointerup",lacher);t.addEventListener("pointercancel",lacher);
  t.addEventListener("wheel",function(e){
    e.preventDefault();var r=t.getBoundingClientRect();
    zoomer(e.deltaY<0?1.1:1/1.1,e.clientX-r.left,e.clientY-r.top);
  },{passive:false});
  document.getElementById("zplus").onclick=function(){zoomer(1.2,t.clientWidth/2,t.clientHeight/2);};
  document.getElementById("zmoins").onclick=function(){zoomer(1/1.2,t.clientWidth/2,t.clientHeight/2);};
  document.getElementById("zcentre").onclick=centrer;
  // Plein ecran : le tableau seul remplit l ecran (Echap pour sortir). Sans
  // l API (vieux Safari iPhone), le bouton disparait plutot que de ne rien faire.
  var bp=document.getElementById("zplein"),demander=t.requestFullscreen||t.webkitRequestFullscreen;
  function enPlein(){return (document.fullscreenElement||document.webkitFullscreenElement)===t;}
  if(!demander){bp.style.display="none";}
  else{
    bp.onclick=function(){
      if(enPlein()){(document.exitFullscreen||document.webkitExitFullscreen).call(document);}
      else{demander.call(t);}
    };
    var change=function(){bp.textContent=enPlein()?"Quitter le plein écran":"Plein écran";setTimeout(centrer,60);};
    document.addEventListener("fullscreenchange",change);document.addEventListener("webkitfullscreenchange",change);
  }
  window.addEventListener("resize",centrer);
  centrer();
  // RESYNCHRO (proprietaire, 03/12/2026 : il change un role sur Discord et
  // veut le voir ici sans recharger, avec un compte a rebours). La page se
  // redemande elle-meme et ne remplace que le contenu : la position et le
  // zoom du tableau ne bougent pas, le plein ecran non plus.
  var PAS=30,reste=PAS,occupe=false,flash=0,se=document.getElementById("setat"),sb=document.getElementById("sbouton");
  function heure(){var d=new Date();function n(v){return (v<10?"0":"")+v;}return n(d.getHours())+":"+n(d.getMinutes())+":"+n(d.getSeconds());}
  function dire(txt,cl){se.textContent=txt;se.className="setat"+(cl?" "+cl:"");}
  function synchro(force){
    if(occupe)return;occupe=true;dire("Synchronisation…");
    var u=location.pathname+location.search;
    if(force)u+=(u.indexOf("?")<0?"?":"&")+"frais=1";
    fetch(u,{credentials:"same-origin",cache:"no-store"}).then(function(r){
      if(!r.ok||r.redirected)throw new Error("HTTP "+r.status);return r.text();
    }).then(function(html){
      var d=new DOMParser().parseFromString(html,"text/html"),np=d.getElementById("plan");
      if(!np)throw new Error("page inattendue");
      p.innerHTML=np.innerHTML;
      ["kpis","bas"].forEach(function(id){
        var a=document.getElementById(id),b=d.getElementById(id);
        // une liste de choix ouverte ne se fait pas remplacer sous le doigt
        if(a&&b&&!a.contains(document.activeElement))a.innerHTML=b.innerHTML;
      });
      dire("✓ Resynchronisé à "+heure(),"ok");flash=4;
    }).catch(function(){
      // session finie ou serveur qui redemarre : on le dit, on reessaie
      dire("Synchro ratée, nouvel essai…","rate");flash=4;
    }).then(function(){occupe=false;reste=PAS;});
  }
  sb.onclick=function(){synchro(true);};
  setInterval(function(){
    if(document.hidden||occupe)return;
    if(flash>0){flash--;reste--;return;}
    reste--;
    if(reste<=0){synchro(false);return;}
    dire("Synchro dans "+reste+" s");
  },1000);
  document.addEventListener("visibilitychange",function(){if(!document.hidden&&reste<=0)synchro(false);});
  dire("Synchro dans "+PAS+" s");
})();
"""

#: Une couleur par model, pour les etiquettes des VA sur le tableau.
COULEURS = {"amelia": "#f472b6", "emma": "#a78bfa", "lola": "#f87171", "alicia": "#34d399",
            "lia": "#fbbf24", "sarah": "#60a5fa", "julia": "#fb923c"}


def page_html(r: Optional[Mapping[str, Any]], d: Mapping[str, Any],
              c: Optional[Mapping[str, Any]] = None, cadre: bool = False) -> str:
    """r : relever() (trafic), c : relever_chatting(), d : etat().
    cadre : la page est montrée dans l'onglet du site (pas de titre ni de
    lien de retour, et les formulaires y reviennent)."""
    e = _h.escape
    out = ['<!doctype html><html lang="fr"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>Organigramme</title><style>' + CSS + '</style></head><body'
           + (' class="cadre"' if cadre else '') + '><main>'
           + ('' if cadre else '<a class="retour" href="/">← Dashboard</a><h1>Organigramme</h1>')
           + '<p class="sous">Rôles Discord lus en direct : POLE IG pour le trafic, YouLab AGENCY pour le chatting</p>']
    champ_cadre = '<input type="hidden" name="embed" value="1">' if cadre else ''
    equipes = d.get("equipes") or {}
    leaders = list((r or {}).get("leaders") or [])
    vas = list((r or {}).get("vas") or [])
    ids_leaders = {l["id"] for l in leaders}
    nom_leader = {l["id"]: l["nom"] for l in leaders}
    defaut = str(d.get("defaut") or "")
    sous: Dict[str, List[Dict[str, Any]]] = {l["id"]: [] for l in leaders}
    orphelins: List[Dict[str, Any]] = []
    for v in vas:
        # le rôle d'équipe de Discord passe avant le rangement fait sur la page
        lid = str(v.get("chef") or equipes.get(v["id"]) or "")
        if lid not in ids_leaders:
            lid = defaut
        (sous[lid] if lid in ids_leaders else orphelins).append(v)
    pfs = (c or {}).get("plateformes") or {}

    # un VA sur deux models = deux VA (voir l'en-tête)
    def postes(liste) -> int:
        return sum(len(v["models"]) for v in liste)

    kpis = [("VA", postes(vas) if r else "—"),
            # un VA sans rôle « xN » compte pour un téléphone
            ("Téléphones", sum(v.get("tel") or 1 for v in vas) if r else "—"),
            ("Team leaders trafic", len(leaders) if r else "—")]
    for pf, titre in PLATEFORMES:
        kpis.append((f"Chatteurs {titre}", pfs[pf]["total"] if pf in pfs else "—"))
    kpis.append(("Managers chatting", sum(p["nb_managers"] for p in pfs.values()) if c else "—"))
    out.append('<div class="kpis" id="kpis">' + "".join(
        f'<div class="carte"><div class="lab">{e(k)}</div><div class="val">{v}</div></div>' for k, v in kpis)
        + '</div>')

    def noeud_va(v: Mapping[str, Any], colonne: str = "") -> str:
        # dans la colonne d'une model, on ne répète pas son étiquette :
        # il ne reste que l'autre model du VA, s'il en a une
        tags = "".join(f'<span class="tag" style="background:{COULEURS.get(m, "#d6d6d8")}">'
                       f'{"+ " if colonne else ""}{e(m.capitalize())}</span>'
                       for m in v["models"] if m != colonne)
        if v.get("proxy"):
            tags += f'<span class="tag px">Proxy {v["proxy"]}</span>'
        if v.get("tel"):
            tags += f'<span class="tag tel{" plus" if v["tel"] > 1 else ""}">×{v["tel"]}</span>'
        return f'<li><div class="noeud va"><b>{e(v["nom"])}</b>{tags}</div></li>'

    def pile(items: List[str]) -> str:
        return ('<ul class="pile">' + "".join(items) + '</ul>') if items else ""

    def petit(nom: str, classe: str = "") -> str:
        return f'<li><div class="noeud mini {classe}">{e(nom)}</div></li>'

    def par_model(eq: List[Dict[str, Any]]) -> str:
        """Les VA d'un leader en mini-équipes, une colonne par model
        (propriétaire, 03/12/2026 : « il y a 2 VA sur Lola, tu les mets les
        deux à côté, par colonne, par mini-équipe »). Un VA sur deux models
        est dans les deux colonnes et compte pour deux."""
        cols = []
        for m in (r or {}).get("models") or []:
            groupe = [v for v in eq if m in v["models"]]
            if groupe:
                cols.append(f'<li><div class="noeud model" style="border-color:{COULEURS.get(m, "#3a3a3a")}">'
                            f'<b style="color:{COULEURS.get(m, "#f2f2f3")}">{e(m.capitalize())}</b>'
                            f'<span class="role">{len(groupe)} VA</span></div>'
                            + pile([noeud_va(v, m) for v in groupe]) + '</li>')
        return ('<ul class="rangee">' + "".join(cols) + '</ul>') if cols else ""

    def branche_trafic() -> str:
        if not r:
            return ('<li><div class="noeud groupe"><b>Trafic</b><span class="role">POLE IG pas encore chargé '
                    'par le bot</span></div></li>')
        b = [f'<li><div class="noeud groupe"><b>Trafic</b><span class="role">{postes(vas)} VA ({len(vas)} personnes) · '
             f'{len(leaders)} team leaders</span></div><ul class="rangee">']
        for l in leaders:
            eq = sous[l["id"]]
            b.append(f'<li><div class="noeud chef"><b>{e(l["nom"])}</b><span class="role">Team leader · '
                     f'{postes(eq)} VA</span></div>{par_model(eq)}</li>')
        if orphelins or not leaders:
            b.append(f'<li><div class="noeud range"><b>À ranger</b><span class="role">{len(orphelins)} VA sans '
                     f'team leader</span></div>{par_model(orphelins)}</li>')
        return "".join(b) + '</ul></li>'

    def noeud_miniboss(noms: List[str], titre: str) -> str:
        """Le mini-boss, avec les titres de sa fiche quand il est seul et en a une."""
        fiche = FICHES.get(noms[0].casefold()) if len(noms) == 1 else None
        if not fiche:
            mb = " · ".join(noms) or "aucun mini-boss"
            return f'<div class="noeud chef"><b>{e(mb)}</b><span class="role">Mini-boss {e(titre)}</span></div>'
        return (f'<div class="noeud chef fiche"><b>{e(noms[0])}</b><span class="role">Mini-boss {e(titre)}</span>'
                + "".join(f'<span class="mission">{e(t)}</span>' for t, _d in fiche["missions"]) + '</div>')

    def branche_chatting(pf: str, titre: str) -> str:
        if pf not in pfs:
            return (f'<li><div class="noeud groupe"><b>Chatting {e(titre)}</b><span class="role">serveur des '
                    'chatteurs illisible pour l’instant</span></div></li>')
        p = pfs[pf]
        b = [f'<li><div class="noeud groupe"><b>Chatting {e(titre)}</b><span class="role">{p["total"]} chatteurs · '
             f'{p["nb_managers"]} managers</span></div><ul class="rangee"><li>'
             + noeud_miniboss(p["miniboss"], titre)
             + '<ul class="rangee">']
        def shift(cr: str) -> str:
            noms = p["shifts"][cr]
            return (f'<li><div class="noeud shift"><b>{e(cr)}</b><span class="role">{len(noms)} chatteurs</span>'
                    '</div>' + pile([petit(n) for n in noms]) + '</li>')

        # mini-boss -> managers -> les shifts que chacun tient (propriétaire,
        # 03/12/2026 : « 8h-14h et 14h-20h se rejoignent au niveau d'Esdras,
        # de l'autre côté au niveau d'Enzo, et après au niveau de Boya »)
        tenus = set()
        for mg in p["liste_managers"]:
            tenus |= set(mg["shifts"])
            sous_titre = " · ".join(mg["shifts"]) or "aucun shift connu"
            b.append(f'<li><div class="noeud mgr"><b>{e(mg["nom"])}</b><span class="role">Manager · '
                     f'{e(sous_titre)}</span></div>'
                     + ('<ul class="rangee">' + "".join(shift(cr) for cr in mg["shifts"]) + '</ul>'
                        if mg["shifts"] else "") + '</li>')
        libres = [cr for cr in CRENEAUX if cr not in tenus]
        if libres:
            b.append('<li><div class="noeud range"><b>Sans manager</b><span class="role">'
                     f'{len(libres)} shift(s) que personne ne tient</span></div><ul class="rangee">'
                     + "".join(shift(cr) for cr in libres) + '</ul></li>')
        if p["sans_shift"]:
            # à droite, à part : ce rôle a pu rester sur quelqu'un qui ne chatte plus
            b.append(f'<li><div class="noeud range"><b>Shift pas assigné</b><span class="role">'
                     f'{len(p["sans_shift"])} avec le rôle {e(titre)} sans shift : chatteur, ou rôle oublié ?'
                     '</span></div>' + pile([petit(n) for n in p["sans_shift"]]) + '</li>')
        return "".join(b) + '</ul></li></ul></li>'

    out.append('<div class="tableau" id="tableau"><div class="outils">'
               '<button type="button" id="zmoins" aria-label="Dézoomer">−</button>'
               '<button type="button" id="zplus" aria-label="Zoomer">+</button>'
               '<button type="button" id="zcentre">Recentrer</button>'
               '<button type="button" id="zplein">Plein écran</button></div>'
               '<div class="outils synchro"><span id="setat" class="setat">Synchronisé</span>'
               '<button type="button" id="sbouton">Synchroniser</button></div>'
               '<div class="plan" id="plan"><ul class="arbre"><li>'
               f'<div class="noeud boss"><b>{e((r or {}).get("tete") or "You")}</b><span class="role">Boss</span></div>'
               '<ul class="rangee">')
    for p in DIRECTION:
        missions = "".join(f'<span class="mission">{e(x)}</span>' for x in p["missions"])
        out.append(f'<li><div class="noeud dir"><b>{e(p["nom"])}</b><span class="role">{e(p["titre"])}</span>'
                   f'{missions}</div>')
        if not p["isole"]:
            out.append('<ul class="rangee">' + branche_trafic()
                       + "".join(branche_chatting(pf, t) for pf, t in PLATEFORMES) + '</ul>')
        out.append('</li>')
    out.append('</ul></li></ul></div></div><div id="bas">')
    out.append('<p class="note">Glisse pour te déplacer, molette pour zoomer. '
               'Les équipes de VA se rangent dans le tableau « Équipes » plus bas.</p>')

    # le rôle de chacun en détail, juste sous l'arbre
    out.append('<h2>Rôle de chacun</h2><div class="fiches">')
    for f in FICHES.values():
        items = "".join(f'<li><strong>{e(t)}</strong>' + (f' : {e(dt)}' if dt else '') + '</li>'
                        for t, dt in f["missions"])
        out.append(f'<div class="carte"><b>{e(f["nom"])}</b> <span class="role">· {e(f["poste"])}</span>'
                   f'<ol>{items}</ol></div>')
    out.append('</div>')

    if c:
        out.append('<h2>Chatteurs par shift</h2><div class="carte"><table><tr><th>Plateforme</th>'
                   + "".join(f'<th>{e(cr)}</th>' for cr in CRENEAUX) + '<th>Shift pas assigné</th><th>Total</th></tr>')
        for pf, titre in PLATEFORMES:
            if pf in pfs:
                p = pfs[pf]
                out.append(f'<tr><td>{e(titre)}</td>' + "".join(f'<td>{len(p["shifts"][cr])}</td>' for cr in CRENEAUX)
                           + f'<td class="{"alerte" if p["sans_shift"] else ""}">{len(p["sans_shift"])}</td>'
                           f'<td>{p["total"]}</td></tr>')
        out.append('</table>')
        if c.get("staff_sans_plateforme"):
            out.append(f'<p class="note alerte">Managers sans plateforme connue (ni case de paie, ni rôle MYM / OF), '
                       f'hors du tableau : {e(", ".join(c["staff_sans_plateforme"]))}.</p>')
        if c.get("miniboss_sans_fiche"):
            out.append(f'<p class="note">{len(c["miniboss_sans_fiche"])} membre(s) portent le rôle MINI BOSS du '
                       'serveur sans fiche de mini-boss dans la paie, hors du tableau : '
                       f'{e(", ".join(c["miniboss_sans_fiche"]))}.</p>')
        out.append('<p class="note">Un chatteur sur deux shifts apparaît dans chacun et compte une fois au total.</p>'
                   '</div>')
    else:
        out.append('<h2>Chatteurs par shift</h2><div class="carte vide">Le serveur des chatteurs n’a pas pu être lu. '
                   'Recharge la page dans une minute.</div>')

    if not r:
        out.append('<h2>VA par model</h2><div class="carte vide">Le bot n’a pas encore chargé le serveur POLE IG. '
                   'Recharge la page dans une minute.</div>')
    else:
        out.append('<h2>VA par model</h2><div class="rang">')
        for m in r["models"]:
            eq = [v for v in vas if m in v["models"]]
            puces = "".join(f'<span class="puce">{e(v["nom"])}'
                            + (f'<i>P{v["proxy"]}</i>' if v.get("proxy") else "") + '</span>' for v in eq)
            out.append(f'<div class="carte model"><div class="haut"><b>{e(m.capitalize())}</b>'
                       f'<span class="nb">{len(eq)} VA</span></div>'
                       f'<div class="puces">{puces or "<span class=vide>Personne</span>"}</div></div>')

        def choix(valeur: str, vide: str) -> str:
            return f'<option value="">{e(vide)}</option>' + "".join(
                f'<option value="{e(l["id"])}"{" selected" if l["id"] == valeur else ""}>{e(l["nom"])}</option>'
                for l in leaders)

        out.append('</div><h2>Équipes de VA</h2><div class="carte">'
                   '<form method="post" action="/organigramme/equipe" class="defaut">Un VA pas rangé va chez '
                   '' + champ_cadre + '<input type="hidden" name="va" value="defaut"><select name="leader" '
                   f'onchange="this.form.submit()">{choix(defaut, "— personne (case « À ranger ») —")}</select></form>'
                   '<table><tr><th>VA</th><th>Models</th><th>Proxy</th><th>Téléphones</th><th>Team leader</th></tr>')
        for v in vas:
            choisi = str(equipes.get(v["id"]) or "")
            choisi = choisi if choisi in ids_leaders else ""
            out.append(f'<tr><td>{e(v["nom"])}</td><td>{e(", ".join(x.capitalize() for x in v["models"]))}</td>'
                       f'<td>{("Proxy " + str(v["proxy"])) if v.get("proxy") else "<span class=alerte>aucun</span>"}</td>'
                       f'<td>{("×" + str(v["tel"])) if v.get("tel") else "<span class=vide>× 1 (pas de rôle)</span>"}</td>'
                       + (f'<td>{e(nom_leader.get(v["chef"], "?"))} <span class="vide">· rôle {e(v["chef_role"])}</span></td></tr>'
                          if v.get("chef") in ids_leaders else
                          f'<td><form method="post" action="/organigramme/equipe">' + champ_cadre + '<input type="hidden" name="va" '
                          f'value="{e(v["id"])}"><select name="leader" onchange="this.form.submit()">'
                          f'{choix(choisi, "— par défaut —")}</select></form></td></tr>'))
        out.append('</table>')
        if r.get("roles_equipe"):
            out.append(f'<p class="note">Rôles d’équipe lus sur POLE IG : {e(", ".join(r["roles_equipe"]))}. '
                       'Un VA qui en porte un est rangé d’après lui ; les autres se rangent ici.</p>')
        if r.get("deux_equipes"):
            out.append(f'<p class="note alerte">{len(r["deux_equipes"])} VA portent deux rôles d’équipe, '
                       f'rangés comme s’ils n’en avaient pas : {e(", ".join(r["deux_equipes"]))}.</p>')
        _sans_tel = [v["nom"] for v in vas if not v.get("tel")]
        if _sans_tel:
            out.append(f'<p class="note">{len(_sans_tel)} VA sans rôle de téléphone (x1, x2, x3), comptés pour un : '
                       f'{e(", ".join(_sans_tel))}.</p>')
        _deux_tel = [v["nom"] for v in vas if v.get("tel_double")]
        if _deux_tel:
            out.append(f'<p class="note alerte">{len(_deux_tel)} VA portent deux rôles de téléphone, le plus grand '
                       f'est retenu : {e(", ".join(_deux_tel))}.</p>')
        if orphelins:
            out.append(f'<p class="note alerte">{len(orphelins)} VA sans team leader : '
                       f'{e(", ".join(v["nom"] for v in orphelins))}.</p>')
        if r["sans"]:
            out.append(f'<p class="note">{len(r["sans"])} membre(s) de POLE IG sans rôle de model ni de leader, '
                       f'hors du tableau : {e(", ".join(r["sans"]))}.</p>')
        out.append('<p class="note">Un VA sur deux models apparaît sous chacune et compte pour deux. '
                   'P3 = Proxy 3. ×2 = deux téléphones (rôle x2 de POLE IG) : sa paie se multiplie.</p></div>')
    out.append('</div></main><script>' + JS + '</script></body></html>')
    return "".join(out)
