"""Un nouveau vérifié est confié à un manager, qui reçoit son ticket.

À la fin de la vérification, le membre reçoit ✅ Vérifié — et jusqu'ici rien
d'autre : il attendait dans un serveur muet que quelqu'un le remarque. Ce
module lui ouvre un salon privé, rangé dans la catégorie du manager à qui il
est confié, et les deux y sont mentionnés.

La répartition est un TOUR DE RÔLE simple, gardé sur disque : deux arrivées de
suite ne tombent pas sur le même manager.

POURQUOI UN FICHIER À PART. Le point d'accroche dans verif_discord.py tient en
quatre lignes, sous try/except : un ticket qui échoue ne doit jamais empêcher
une vérification d'aboutir. Le reste vit ici.

COMMENT ON TROUVE LES MANAGERS. Discord refuse au bot la liste des membres
(HTTP 403 « Missing Access » : l'autorisation « Server Members Intent » est
désactivée pour l'application SEVEN). La RECHERCHE de membres, elle, répond.
On balaye donc l'alphabet et les chiffres, et on garde ceux qui portent le
rôle Manager — 36 requêtes, gardées une heure en mémoire. Mesure du
23/09/2026 : 221 membres retrouvés, les 2 managers trouvés.
Le jour où l'autorisation sera activée, `_par_la_liste` répondra et le
balayage ne servira plus. Une liste posée à la main dans
data/tickets_config.json l'emporte toujours sur les deux.

LES CATÉGORIES SUIVENT LE RÔLE (13/10/2026) : toutes les 10 minutes,
suivre_partout() relit les managers en mode strict et aligne les catégories
« Manager X » sur eux — voir la section du même nom, en bas du fichier.
"""
from __future__ import annotations

import json
import re
import string
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
ETAT_FICHIER = DATA_DIR / "tickets.json"
CONFIG_FICHIER = DATA_DIR / "tickets_config.json"
# Une seule main à la fois sur tickets.json : un ticket s'ouvre (fil de la
# vérification) pendant que le suivi des managers (boucle du podium) réécrit
# des fiches. Chaque lecture-modification-écriture se fait sous ce verrou, et
# relit le fichier juste avant d'écrire — sinon le dernier écrivain efface
# l'autre sans un mot.
_VERROU = threading.RLock()

# Une heure : un manager nommé aujourd'hui doit pouvoir recevoir quelqu'un
# dans la journée, sans qu'on relance 36 requêtes à chaque arrivée.
CACHE_MANAGERS_S = 3600
_CACHE: Dict[str, Dict[str, Any]] = {}

# Droits dans le ticket (voir Discord : Permissions).
VOIR = 1 << 10            # 1024     VIEW_CHANNEL
ECRIRE = 1 << 11          # 2048     SEND_MESSAGES
LIENS = 1 << 14           # 16384    EMBED_LINKS
FICHIERS = 1 << 15        # 32768    ATTACH_FILES
HISTORIQUE = 1 << 16      # 65536    READ_MESSAGE_HISTORY
GERER_MSG = 1 << 13       # 8192     MANAGE_MESSAGES
MEMBRE = VOIR | ECRIRE | LIENS | FICHIERS | HISTORIQUE
MANAGER = MEMBRE | GERER_MSG

PREFIXE = "─│"
# Discord RETIRE l'arobase d'un nom de salon (et le point) : « va-@moan_ofm »
# revenait « va-moan_ofm ». Le sosie pleine chasse, lui, passe intact — la même
# ruse que ─ │ ┤, vérifiée en créant un salon jetable.
AROBASE = "\uff20"

# Le parcours à manager + salon perso ne vaut que pour YouLab TWITTER. Le
# serveur Entretien doit rester tel qu'il était : on n'y ouvre aucun ticket.
# Agency VA INSTAGRAM (22/10/2026), servi par Wario : ses accueils ont les
# boutons de Twitter (boutons_va). Dans le périmètre depuis le 23/10/2026
# (propriétaire : « branche les arrivées et la vérification ») : ticket à la
# vérification, suivi des managers, départs — comme Twitter.
AGENCY_IG_ID = "1488331963575177247"
#: POLE TWITTER FR (25/11/2026) : copie de TRUST TWITTER pour le marché FR,
#: branchée comme lui (pole_twitter_fr) : ticket à la vérification, menu v2,
#: pastilles, tri, outils en salons.
POLE_TWITTER_FR_ID = "1575133611311763578"
#: Rangés par model (rôle de model = catégorie), comme Va IG : pas de
#: catégorie « Manager X » (26/11/2026, « rangés comme sur IG par model »).
RANGE_PAR_MODEL = {POLE_TWITTER_FR_ID}
SERVEURS_TICKETS = {"1445108485090971710",    # YouLab TWITTER
                    "1498948161039896586",    # YouLab THREADS
                    AGENCY_IG_ID,             # Agency VA INSTAGRAM
                    POLE_TWITTER_FR_ID}

#: Les managers d'un serveur quand data/tickets_config.json n'en pose pas.
#: Vide depuis le 31/10/2026 : Agency avait Gone et Yoshiki écrits ici (23/10),
#: pour que vectorofm et septofm, qui avaient 🛡️ Manager, ne reçoivent pas de
#: VA. Gone parti, la liste ne se relisait plus et plus rien ne suivait les
#: managers d'Agency. Le rôle y fait foi comme ailleurs, BOSS exclu
#: (_sans_boss) — propriétaire : « si y a plus [de manager], tu déplaces aux
#: autres managers ».
MANAGERS_POSES: Dict[str, List[str]] = {}


def _poses(gid: str) -> List[Any]:
    """La liste fixe des managers : tickets_config.json, sinon MANAGERS_POSES."""
    return ((_config().get("managers") or {}).get(str(gid))
            or MANAGERS_POSES.get(str(gid)) or [])

# Tout nouveau arrivant est en essai, sans exception : le role est pose en
# meme temps que son salon. Ce qui le fera passer « confirme » viendra plus
# tard ; en attendant, personne n'est confirme par defaut.
ROLE_ESSAI_NOM = "🧪 Essai"
ROLE_CONFIRME_NOM = "⭐ Confirmé"      # « ─│ » : Discord retire « -| » d'un nom de salon texte
BARRE = "┤"              # « ┤ »

# Helper : « au même niveau que les managers » (propriétaire, 13/10/2026) —
# mêmes salons, mêmes boutons — mais sans être manager : aucun VA ne lui est
# confié, il n'a pas de catégorie et le suivi des managers l'ignore. Son nom
# ne doit pas contenir « manager » : role_manager() prend le premier rôle qui
# le contient, et un « Helper manager » serait devenu LE rôle Manager.
ROLE_HELPER_NOM = "🤝 Helper"
COULEUR_HELPER = 0x2DD4BF
# Le rôle est relu à chaque bouton cliqué (comme role_manager) : 10 minutes de
# cache suffisent, un helper nommé attend au pire ce délai.
CACHE_HELPER_S = 600
_CACHE_HELPER: Dict[str, Dict[str, Any]] = {}
# Droits recopiés par tour : ~200 salons de VA au premier passage, sans
# monopoliser le débit de Discord ; le reste attend le tour suivant.
MAX_HELPER_PAR_TOUR = 40
# Les salons que le Manager voit et PAS le Helper : les subs de tous les VA,
# « uniquement les boss et les managers » (propriétaire, 22/12/2026). Sans ça
# la recopie l'y ajoutait deux minutes après la création du salon.
SALONS_SANS_HELPER = {"🔒・subs-de-tous"}


def _api(methode: str, chemin: str, **kw):
    """Le client REST de verif_discord : un seul endroit qui connaît le jeton."""
    from verif_discord import api
    return api(methode, chemin, **kw)


def _etat() -> Dict[str, Any]:
    try:
        d = safe_json.load(ETAT_FICHIER, default={}) or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


_ETAT_D_ORIGINE = _etat


def _etat_lu() -> Dict[str, Any]:
    """L'état pour LECTURE SEULE : l'objet est partagé entre tous les lecteurs
    (safe_json.load_cached), ne rien y modifier — pour écrire, _etat().

    Les tests remplacent _etat par une fonction à eux : on les suit, sinon
    _fiche lirait le vrai fichier dans leur dos."""
    if _etat is not _ETAT_D_ORIGINE:
        return _etat()
    try:
        d = safe_json.load_cached(ETAT_FICHIER, default={}) or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ecrire_etat(d: Dict[str, Any]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        safe_json.write_text(ETAT_FICHIER, json.dumps(d, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"[ticket] état non écrit : {type(e).__name__}: {e}", flush=True)


def _config() -> Dict[str, Any]:
    try:
        d = safe_json.load(CONFIG_FICHIER, default={}) or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _role_manager_sur(gid: str) -> Optional[str]:
    """Comme role_manager, mais None quand Discord n'a pas répondu.

    « Ce serveur n'a pas de rôle Manager » et « je n'ai pas pu lire les rôles »
    ne mènent pas au même geste : le suivi automatique des catégories ne doit
    rien toucher sur une panne."""
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return None
    for r in rep:
        if "manager" in str(r.get("name", "")).lower():
            return str(r.get("id"))
    return ""


def role_manager(gid: str) -> str:
    """L'identifiant du rôle Manager du serveur, ou « »."""
    return _role_manager_sur(gid) or ""


def _sans_boss(gid: str, membres: Optional[List[Dict[str, Any]]],
               strict: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Les porteurs du rôle Manager, moins les BOSS : sur TRUST INSTAGRAM,
    vectorofm a 🛡️ Manager et BOSS, et ne reçoit pas de VA. Rôles illisibles :
    None en strict (on ne sait pas), la liste telle quelle sinon."""
    if not membres:
        return membres
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return None if strict else membres
    boss = {str(r.get("id")) for r in rep if "boss" in str(r.get("name", "")).lower()}
    return [m for m in membres if not boss & {str(r) for r in (m.get("roles") or [])}]


def _est_helper(r: Dict[str, Any]) -> bool:
    nom = str(r.get("name", "")).lower()
    return "helper" in nom and "manager" not in nom


def role_helper(gid: str) -> str:
    """L'identifiant du rôle Helper, ou « ». Hors des serveurs à tickets : « »
    sans rien demander à Discord (verif_discord l'appelle pour tout serveur)."""
    gid = str(gid or "")
    if gid not in set(str(s) for s in (_config().get("serveurs") or SERVEURS_TICKETS)):
        return ""
    hit = _CACHE_HELPER.get(gid)
    if hit and time.time() - hit["ts"] < CACHE_HELPER_S:
        return hit["v"]
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return hit["v"] if hit else ""
    v = next((str(r.get("id")) for r in rep if _est_helper(r)), "")
    _CACHE_HELPER[gid] = {"ts": time.time(), "v": v}
    return v


def _droits_staff(rid: str, hid: str) -> List[Dict[str, Any]]:
    """Les lignes de rôle d'un salon de VA : Manager, et Helper au même niveau."""
    return [{"id": r, "type": 0, "allow": str(MANAGER), "deny": "0"} for r in (rid, hid) if r]


def _helper_ignore(gid: str, bilan: Dict[str, Any], raison: str) -> Dict[str, Any]:
    """Rien n'a pu être fait : dit une fois (pas toutes les 10 minutes)."""
    bilan["ignore"] = raison
    _dire(f"helper-ignore:{gid}", f"{gid} : helper — {raison}, rien touché")
    return bilan


def aligner_helper(gid: str) -> Dict[str, Any]:
    """Crée le rôle Helper s'il manque, puis lui donne, salon par salon, les
    mêmes droits que le rôle Manager (catégories, tickets, salons du staff).

    N'enlève rien : un salon où le Manager n'a pas de ligne garde celle du
    Helper, posée à la main. Rend le bilan, et le dit quand il a agi ou raté."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"cree": False, "copies": 0, "deja": 0, "reportes": 0,
                             "rates": [], "ignore": ""}
    code, roles = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(roles, list):
        return _helper_ignore(gid, bilan, f"rôles illisibles (HTTP {code})")
    mgr = next((r for r in roles if "manager" in str(r.get("name", "")).lower()), None)
    if not mgr:
        return _helper_ignore(gid, bilan, "pas de rôle Manager à recopier")
    hlp = next((r for r in roles if _est_helper(r)), None)
    if not hlp:
        corps = {"name": ROLE_HELPER_NOM, "color": COULEUR_HELPER,
                 "permissions": str(mgr.get("permissions") or "0"),
                 "hoist": bool(mgr.get("hoist")), "mentionable": bool(mgr.get("mentionable"))}
        code, rep = _api("POST", f"/guilds/{gid}/roles", json=corps)
        if code in (400, 403):
            # Discord refuse de donner un droit que le bot n'a pas lui-même :
            # le rôle naît sans droits de serveur, les salons font le reste.
            corps["permissions"] = "0"
            bilan["rates"].append(f"droits de serveur du Manager non recopiés (HTTP {code})")
            code, rep = _api("POST", f"/guilds/{gid}/roles", json=corps)
        if code not in (200, 201) or not isinstance(rep, dict) or not rep.get("id"):
            return _helper_ignore(gid, bilan, f"rôle Helper non créé (HTTP {code}) {str(rep)[:80]}")
        hlp = rep
        bilan["cree"] = True
        # juste sous Manager dans la liste des membres ; un refus ne change
        # que l'affichage, les droits sont les mêmes
        c2, r2 = _api("PATCH", f"/guilds/{gid}/roles",
                      json=[{"id": str(hlp["id"]), "position": int(mgr.get("position") or 1)}])
        if c2 != 200:
            bilan["rates"].append(f"rôle non remonté sous Manager (HTTP {c2})")
    mid, hid = str(mgr["id"]), str(hlp["id"])
    _CACHE_HELPER[gid] = {"ts": time.time(), "v": hid}

    code, salons = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        return _helper_ignore(gid, bilan, f"salons illisibles (HTTP {code})")
    _dire(f"helper-ignore:{gid}", "")
    for c in salons:
        lignes = {str(o.get("id")): o for o in (c.get("permission_overwrites") or [])}
        m = lignes.get(mid)
        if not m:
            continue
        voulu = (str(m.get("allow") or "0"), str(m.get("deny") or "0"))
        h = lignes.get(hid)
        if c.get("name") in SALONS_SANS_HELPER:
            if h:
                code, rep = _api("DELETE", f"/channels/{c['id']}/permissions/{hid}")
                if code in (200, 204, 404):
                    print(f"[helper] {gid} : {c.get('name')} fermé au Helper", flush=True)
                else:
                    bilan["rates"].append(f"{c.get('name')} non fermé (HTTP {code})")
            continue
        if h and (str(h.get("allow") or "0"), str(h.get("deny") or "0")) == voulu:
            bilan["deja"] += 1
            continue
        if bilan["copies"] >= MAX_HELPER_PAR_TOUR:
            bilan["reportes"] += 1
            continue
        code, rep = _api("PUT", f"/channels/{c['id']}/permissions/{hid}",
                         json={"type": 0, "allow": voulu[0], "deny": voulu[1]})
        if code in (200, 204):
            bilan["copies"] += 1
        else:
            bilan["rates"].append(f"{c.get('name')} (HTTP {code})")
            if code == 429:
                break
    texte = (("rôle créé · " if bilan["cree"] else "")
             + f"{bilan['copies']} salon(s) alignés, {bilan['deja']} déjà bons, "
             f"{bilan['reportes']} au prochain tour"
             + (" · ratés : " + ", ".join(bilan["rates"][:6]) if bilan["rates"] else ""))
    if bilan["cree"] or bilan["copies"] or bilan["reportes"]:
        print(f"[helper] {gid} : {texte}", flush=True)
        _dire(f"helper:{gid}", "")
    else:
        # un refus qui dure (droit manquant dans un salon du staff) se dit
        # une fois, pas toutes les 10 minutes ; « » efface sans bruit
        _dire(f"helper:{gid}", f"{gid} : helper — {texte}" if bilan["rates"] else "")
    return bilan


PAGE_MEMBRES = 1000         # le maximum que Discord rend par page
PAGES_MAX = 50              # 50 000 membres : au-delà, on ne prétend plus savoir


def _par_la_liste(gid: str, rid: Optional[str], strict: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Les membres via /guilds/{id}/members. None si Discord refuse (403).

    strict=True (suivi des catégories) lit TOUTES les pages : une seule page
    de 1000, c'était un manager au-delà pris pour parti, sa catégorie vidée.
    Une page refusée, ou qui n'avance plus, rend None — la recherche prend
    alors le relais, plutôt qu'une liste tronquée qui passerait pour sûre."""
    code, rep = _api("GET", f"/guilds/{gid}/members", params={"limit": PAGE_MEMBRES})
    if code != 200 or not isinstance(rep, list):
        return None
    tous = list(rep)
    pages = 1
    while strict and len(rep) >= PAGE_MEMBRES:
        ids = [int(i) for i in (str((m.get("user") or {}).get("id") or "") for m in rep)
               if i.isdigit()]
        apres = max(ids) if ids else 0
        if pages >= PAGES_MAX or not ids:
            _dire(f"pages:{gid}", f"{gid} : liste des membres trop longue "
                                         f"({len(tous)} lus) — on passe par la recherche")
            return None
        code, rep = _api("GET", f"/guilds/{gid}/members",
                         params={"limit": PAGE_MEMBRES, "after": str(apres)})
        if code != 200 or not isinstance(rep, list):
            _dire(f"pages:{gid}", f"{gid} : page {pages + 1} des membres refusée "
                                         f"(HTTP {code}) — on passe par la recherche")
            return None
        neufs = [m for m in rep
                 if str((m.get("user") or {}).get("id") or "").isdigit()
                 and int((m.get("user") or {}).get("id")) > apres]
        if rep and not neufs:
            # Discord ignorerait « after » : la même page reviendrait sans fin
            _dire(f"pages:{gid}", f"{gid} : la liste des membres ne pagine pas "
                                         "— on passe par la recherche")
            return None
        tous.extend(neufs)
        pages += 1
    if strict:
        # « pages » n'est pas effacé par un tour réussi (la recherche qui prend
        # le relais réussit) : sinon la même phrase reviendrait toutes les 10 min
        _dire(f"pages:{gid}", "")
    if rid is None:                  # tout le serveur (salons_perso)
        return tous
    return [m for m in tous if rid in (m.get("roles") or [])]


# Pause entre deux recherches de membres (les tests la mettent à zéro).
PAUSE_RECHERCHE_S = 0.25
LIMITE_RECHERCHE = 100


def _par_la_recherche(gid: str, rid: str, strict: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Les membres via la recherche, balayée sur a-z et 0-9 (voir l'en-tête).

    strict=True sert au suivi automatique des catégories, où un manager
    MANQUÉ passerait pour un manager PARTI — et ses VA seraient redistribués.
    On y rend donc None dès qu'une requête échoue, on balaye aussi « _ » et
    « . » (un identifiant Discord peut commencer par eux), et une lettre qui
    remplit la page (100 réponses, la limite de Discord) est reprise sur deux
    lettres plutôt que tronquée en silence."""
    trouves: Dict[str, Dict[str, Any]] = {}
    lettres = string.ascii_lowercase + string.digits + ("_." if strict else "")
    file = list(lettres)
    while file:
        q = file.pop(0)
        code, rep = _api("GET", f"/guilds/{gid}/members/search",
                         params={"query": q, "limit": LIMITE_RECHERCHE})
        if code != 200 or not isinstance(rep, list):
            if strict:
                _dire(f"liste-detail:{gid}", f"{gid} : recherche « {q} » refusée "
                                             f"(HTTP {code}) — liste des managers incomplète")
                return None
            continue
        for m in rep:
            if rid in (m.get("roles") or []):
                trouves[str(((m.get("user") or {}).get("id")))] = m
        if strict and len(rep) >= LIMITE_RECHERCHE:
            if len(q) >= 3:
                _dire(f"liste-detail:{gid}", f"{gid} : plus de {LIMITE_RECHERCHE} membres "
                                             f"en « {q} » — liste des managers incomplète")
                return None
            file.extend(q + c for c in lettres)
        if PAUSE_RECHERCHE_S:
            time.sleep(PAUSE_RECHERCHE_S)
    return list(trouves.values())


def _membres_poses(gid: str, poses: List[Any], strict: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Les managers de la liste fixe (tickets_config.json), relus chez Discord.

    Sans leur surnom, _nom_court rendait l'identifiant : la catégorie devenait
    « Manager 1445… » alors que nom_manager (lien GetMySocial) disait
    « YAZID » — deux noms pour le même manager. Relu une fois, le même nom
    sert partout. Strict : un manager illisible rend None (on ne sait pas)."""
    out: List[Dict[str, Any]] = []
    for u in poses:
        code, m = _api("GET", f"/guilds/{gid}/members/{u}")
        if code == 200 and isinstance(m, dict) and (m.get("user") or {}).get("id"):
            out.append(m)
        elif strict:
            _dire(f"liste-detail:{gid}", f"{gid} : manager {u} de la liste fixe illisible "
                                         f"(HTTP {code}) — data/tickets_config.json à vérifier")
            return None
        elif code == 404:
            # Plus sur le serveur : Gone avait quitté TRUST INSTAGRAM et recevait
            # encore un nouveau VA sur deux, dans une catégorie « Manager 1392… »
            # (propriétaire, 31/10/2026 : « tout à Yoshiki »). Il reste dans la
            # liste : le suivi strict, lui, ne touche toujours à rien.
            continue
        else:
            out.append({"user": {"id": str(u)}})
    return out


def managers(gid: str, force: bool = False) -> List[Dict[str, Any]]:
    """Les membres qui portent le rôle Manager, triés pour un tour de rôle stable.

    Rend [] si on ne peut pas les déterminer — l'appelant ouvre alors le ticket
    au rôle Manager entier plutôt qu'à personne."""
    gid = str(gid)
    hit = _CACHE.get(gid)
    if hit and not force and time.time() - hit["ts"] < CACHE_MANAGERS_S:
        return hit["v"]
    poses = _poses(gid)
    if poses:
        out = _membres_poses(gid, poses) or []
    else:
        rid = role_manager(gid)
        if not rid:
            return []
        out = _par_la_liste(gid, rid)
        if out is None:                       # 403 : l'autorisation manque
            out = _par_la_recherche(gid, rid) or []
        out = _sans_boss(gid, out) or []
    # Tri par identifiant : l'ordre du tour de rôle ne dépend pas de celui,
    # arbitraire, dans lequel Discord a répondu.
    out.sort(key=lambda m: str((m.get("user") or {}).get("id")))
    if out:
        _CACHE[gid] = {"ts": time.time(), "v": out}
    return out


def _prochain(gid: str, liste: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Le manager suivant dans le tour de rôle, et avance le compteur."""
    if not liste:
        return None
    with _VERROU:
        d = _etat()
        tours = d.setdefault("tours", {})
        i = int(tours.get(str(gid)) or 0) % len(liste)
        tours[str(gid)] = (i + 1) % len(liste)
        _ecrire_etat(d)
    return liste[i]


#: Les mots de rôle qu'un surnom porte DEVANT le prénom. Constaté sur Threads
#: le 13/10/2026 : « MANAGER | Momoby » et « MANAGER | Abdoul » donnaient tous
#: deux « MANAGER » — une catégorie « Manager MANAGER », puis « deux managers
#: au même nom », et plus rien ne bougeait. Seulement en tête, et seulement
#: s'il reste un nom derrière : un surnom « Boss » tout court reste « BOSS ».
MOTS_DE_ROLE = {"MANAGER", "MANAGERS", "HELPER", "BOSS", "ADMIN", "STAFF", "MODO"}


def _nom_court(m: Dict[str, Any]) -> str:
    """Le nom porté par la catégorie, comme « Manager FANI ».

    Les surnoms Discord sont décorés : « 🎯│𝑴𝑶𝑨𝑵 » doit donner « MOAN », pas
    une catégorie illisible. NFKC ramène d'abord les lettres fantaisie
    (𝑴𝑶𝑨𝑵, ｍｏａｎ…) à des lettres normales — sans lui, il ne resterait rien à
    garder. On ne garde ensuite que lettres et chiffres, et on prend le
    premier morceau : « samuel.0314 » -> « SAMUEL »."""
    import unicodedata
    u = m.get("user") or {}
    brut = (m.get("nick") or u.get("global_name") or u.get("username") or "").strip()
    plat = unicodedata.normalize("NFKC", brut)
    morceaux = [x for x in re.split(r"[^0-9A-Za-zÀ-ÿ]+", plat) if x]
    # Un morceau purement numérique (« 0314 ») ne nomme personne.
    lettres = [x for x in morceaux if not x.isdigit()]
    # ni un mot de rôle devant le prénom (« MANAGER | Abdoul » -> ABDOUL)
    while len(lettres) > 1 and lettres[0].upper() in MOTS_DE_ROLE:
        lettres = lettres[1:]
    court = (lettres or morceaux or [""])[0]
    return (court or str(u.get("id") or "?")).upper()[:24]


def _salon_existe(cid: str) -> bool:
    return bool(cid) and _api("GET", f"/channels/{cid}")[0] == 200


#: Discord refuse un 51e salon dans une catégorie (CHANNEL_PARENT_MAX_CHANNELS).
#: Le 16/11/2026, « Manager YOSHIKI » de TRUST INSTAGRAM en tenait 50 : plus
#: aucun ticket ne s'ouvrait depuis la veille (alex02726 refusé 40 fois, puis
#: expdie et stanley010182, toutes les 10 minutes), et rien ne le disait
#: ailleurs que dans le journal. Propriétaire : « fais une catégorie 2 alors ».
#: Un manager a donc sa catégorie, puis sa « 2 », sa « 3 » : même nom suivi du
#: numéro, que _cle_categorie lit comme le même manager (un morceau purement
#: numérique ne nomme personne) — les fiches, les droits et les groupes
#: GetMySocial suivent sans rien savoir de la suite.
MAX_SALONS_CATEGORIE = 50
# deux tickets ouverts au même instant (la boucle et un clic) ne doivent pas
# créer chacun « Manager X 2 »
_VERROU_CATEGORIES = threading.Lock()


def nom_categorie(m: Dict[str, Any], suite: int = 1) -> str:
    """« 🔵┤ Manager YAZID ├🔵 » — le seul endroit qui fabrique ce nom.
    `suite` : sa 2e, sa 3e catégorie (« 🔵┤ Manager YAZID 2 ├🔵 »), ouverte
    quand les précédentes sont pleines (MAX_SALONS_CATEGORIE)."""
    return (f"🔵{BARRE} Manager {_nom_court(m)}"
            + (f" {int(suite)}" if int(suite) > 1 else "") + " ├🔵")


def _cle_categorie(nom: Any) -> str:
    """Le manager que nomme une catégorie, réduit comme _nom_court : « YAZID ».

    La lecture du nom est CELLE de liens_va (nom_dans_categorie) : deux
    lectures différentes auraient donné deux rangements, l'un pour les
    salons, l'autre pour les liens GetMySocial. On la réduit ensuite comme un
    surnom : une catégorie renommée à la main « Manager Spectrum🥷 » désigne
    bien SPECTRUM, au lieu d'en faire recréer une seconde. « » : ce n'est pas
    une catégorie de manager."""
    import liens_va
    x = liens_va.nom_dans_categorie(str(nom or ""))
    if not x:
        return ""
    court = _nom_court({"nick": x, "user": {"id": ""}})
    return "" if court == "?" else court


def _rang(c: Dict[str, Any]):
    """L'ordre d'affichage Discord : position, puis identifiant."""
    i = str(c.get("id") or "")
    return (int(c.get("position") or 0), int(i) if i.isdigit() else 0, i)


def _categories_de(salons: List[Dict[str, Any]], m: Dict[str, Any]) -> List[str]:
    """Les catégories de ce manager parmi `salons`, la sienne d'abord puis ses
    suites (« … 2 ├🔵 »), dans l'ordre de Discord. [] : il n'en a pas."""
    nom, cle = nom_categorie(m), _nom_court(m)
    debut, fin = nom[:-len(" ├🔵")] + " ", " ├🔵"

    def suite(n: Any) -> bool:
        """Au nom exact d'une de ses suites. Comparé au caractère près, comme
        la première : un surnom que _cle_categorie relit mal (« Loÿc » → LOŸC,
        relu LO) aurait une suite jamais reconnue, donc une catégorie neuve
        par ticket."""
        n = str(n or "")
        num = n[len(debut):-len(fin)]
        return n.startswith(debut) and n.endswith(fin) and num.isascii() and num.isdigit()

    cats = sorted((c for c in salons if c.get("type") == 4), key=_rang)
    exactes = [str(c["id"]) for c in cats if c.get("name") == nom]
    exactes += [str(c["id"]) for c in cats if c.get("name") != nom and suite(c.get("name"))]
    return exactes + [str(c["id"]) for c in cats
                      if str(c["id"]) not in exactes and _cle_categorie(c.get("name")) == cle]


def _categorie_de(salons: List[Dict[str, Any]], m: Dict[str, Any]) -> str:
    """La catégorie existante de ce manager parmi `salons`, ou « » — la
    première : pour y ranger un salon de plus, voir _categorie_libre."""
    siennes = _categories_de(salons, m)
    return siennes[0] if siennes else ""


def _categorie_libre(salons: List[Dict[str, Any]], m: Dict[str, Any]) -> str:
    """Celle de ses catégories où un salon de plus tient : la première qui en
    a moins de MAX_SALONS_CATEGORIE. « » : il n'en a pas, ou toutes sont
    pleines. `salons` doit porter les salons, pas les seules catégories."""
    pleins: Dict[str, int] = {}
    for c in salons:
        if c.get("type") != 4 and c.get("parent_id"):
            pleins[str(c["parent_id"])] = pleins.get(str(c["parent_id"]), 0) + 1
    for cid in _categories_de(salons, m):
        if pleins.get(cid, 0) < MAX_SALONS_CATEGORIE:
            return cid
    return ""


def _suite_libre(salons: List[Dict[str, Any]], m: Dict[str, Any]) -> int:
    """Le numéro de sa prochaine catégorie : 1 s'il n'en a aucune, sinon le
    premier (2, 3…) dont le nom n'est pas déjà pris."""
    if not _categories_de(salons, m):
        return 1
    pris = {str(c.get("name")) for c in salons if c.get("type") == 4}
    # borné : un serveur Discord ne tient que 50 catégories en tout
    return next((n for n in range(2, 60) if nom_categorie(m, n) not in pris), 60)


def _creer_categorie(gid: str, m: Dict[str, Any], rid: Optional[str] = None,
                     suite: int = 1, sous: Optional[Dict[str, Any]] = None):
    """Crée la catégorie du manager. Rend (code HTTP, identifiant ou « »).

    `suite` : voir nom_categorie. `sous` : la catégorie sous laquelle la
    ranger (sa précédente) — même position, Discord départage alors par
    l'identifiant et la plus récente vient juste après ; sans ça elle naît
    tout en bas du serveur, loin de la première."""
    if rid is None:
        rid = role_manager(gid)
    droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(VOIR)}]
    droits += _droits_staff(rid, role_helper(gid))
    corps: Dict[str, Any] = {"name": nom_categorie(m, suite), "type": 4,
                             "permission_overwrites": droits}
    try:
        if sous is not None and sous.get("position") is not None:
            corps["position"] = int(sous["position"])
    except (TypeError, ValueError):
        pass
    code, rep = _api("POST", f"/guilds/{gid}/channels", json=corps)
    if code == 400 and "position" in corps:
        # la place refusée : la catégorie d'abord, tant pis pour l'ordre
        corps.pop("position")
        code, rep = _api("POST", f"/guilds/{gid}/channels", json=corps)
    ok = code == 201 and isinstance(rep, dict) and rep.get("id")
    return code, (str(rep["id"]) if ok else "")


def _categorie_pour(gid: str, m: Dict[str, Any],
                    a_l_aveugle: bool = True) -> Tuple[str, bool]:
    """(catégorie où ranger un salon de plus, elle a de la place).

    False : toutes ses catégories sont pleines et la suite n'a pas pu être
    créée — la pleine est rendue exprès (voir plus bas), inutile de retenter.
    `a_l_aveugle` False : la liste des salons illisible rend (« », False) au
    lieu de créer sans savoir. C'est la seconde tentative d'ouvrir_ticket : là
    on SAIT que le manager a une catégorie, elle vient de refuser le salon —
    en créer une à l'aveugle faisait un second « Manager X » du même nom."""
    with _VERROU_CATEGORIES:
        code, rep = _api("GET", f"/guilds/{gid}/channels")
        if code == 200 and isinstance(rep, list):
            libre = _categorie_libre(rep, m)
            if libre:
                return libre, True
            siennes = _categories_de(rep, m)
            if siennes:
                suite = _suite_libre(rep, m)
                sous = next((c for c in rep if str(c.get("id")) == siennes[-1]), None)
                code_c, cid = _creer_categorie(gid, m, suite=suite, sous=sous)
                if cid:
                    print(f"[ticket] {gid} : catégorie(s) de {_nom_court(m)} pleine(s) "
                          f"({MAX_SALONS_CATEGORIE} salons, le maximum de Discord) — "
                          f"« {nom_categorie(m, suite)} » créée", flush=True)
                    return cid, True
                print(f"[ticket] {gid} : catégorie(s) de {_nom_court(m)} pleine(s) et "
                      f"« {nom_categorie(m, suite)} » non créée (HTTP {code_c})", flush=True)
                # La pleine, exprès : Discord refusera le salon, ouvrir_ticket
                # le dira et le tour suivant réessaiera. Sans parent, le
                # ticket naîtrait hors de toute catégorie, où plus aucun
                # suivi (managers, liens) ne le voit.
                return siennes[0], False
        elif not a_l_aveugle:
            return "", False
        return _creer_categorie(gid, m)[1], True


def categorie_du_manager(gid: str, m: Dict[str, Any]) -> str:
    """La catégorie « 🔵┤ Manager X ├🔵 » où ranger un salon de plus, créée si
    elle manque — et sa suite (« … 2 ├🔵 ») quand elle est pleine.

    Trouvée aussi quand son nom a été retapé à la main (casse, emoji) : le
    13/10 le propriétaire a renommé « Manager VECTOR » en « Manager SPECTRUM »
    lui-même ; une comparaison au caractère près en aurait recréé une."""
    return _categorie_pour(gid, m)[0]


#: Les serveurs dont les salons de VA portent le numéro du VA, comme Va IG
#: (« 🔴-21-va-… ») : « ─│🔵┤-61-va-＠momobtn ». Propriétaire, 13/10/2026,
#: devant les tickets de Threads : « faut mettre le numéro du VA ».
NUMERO_DANS_SALON = {"1498948161039896586",     # YouLab THREADS
                     # Agency VA INSTAGRAM, propriétaire 23/10/2026 : « après
                     # tu donnes des numéros aux VA » — « ─│🔵┤-12-va-＠pseudo »,
                     # le numéro de « Instagram VA 12 » (table commune)
                     "1488331963575177247"}


def numero_va(gid: str, uid: str, pseudo: str = "") -> int:
    """Le numéro du VA sur ce serveur : celui de son lien (« Threads VA 61
    @momobtn »), sinon celui que liens_va lui réserve — la même table : le
    lien créé ensuite portera le même. 0 si on ne sait pas."""
    try:
        import liens_va as lv
        n = int((lv.lien_de(gid, uid) or {}).get("numero") or 0)
        if not n and pseudo:
            n = int(lv.numero_de(pseudo) or 0)
        return n
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] numéro de {uid} : {type(e).__name__}: {e}", flush=True)
        return 0


def nom_salon_va(gid: str, uid: str, pseudo: str) -> str:
    """« ─│🔵┤-va-＠pseudo », et sur Threads « ─│🔵┤-61-va-＠pseudo »."""
    n = numero_va(gid, uid, pseudo) if str(gid) in NUMERO_DANS_SALON else 0
    return f'{PREFIXE}🔵{BARRE}' + (f"-{n}" if n else "") + f"-va-{AROBASE}{pseudo}"


#: La pastille du salon d'un VA (le rond entre « ─│ » et « ┤ ») dit si son
#: lien fait des clics. Propriétaire, 13/10/2026, pour Threads : « bleu il est
#: là, vert il fait des clics, rouge il est là mais il fait pas de clics par
#: rapport à son lien », puis, le même jour : « au pire orange avec lien mais
#: pas de visite ». Sur les JOURS_CLICS_SALON derniers jours, aujourd'hui
#: compris — la fenêtre du ⚙️ « 0 clic sur J-2..J » du récap des clics.
#:   🔵 il est là, pas encore de lien
#:   🟢 son lien a eu au moins une visite
#:   🟠 il a un lien, mais aucune visite (neuf, coupé ou inactif)
#:   🔴 pas de lien, et plus rien sur le serveur depuis JOURS_CLICS_SALON jours
#:      (ni message dans un salon, ni clic sur un bouton du bot), ticket ouvert
#:      depuis au moins autant. Propriétaire, même jour : « le VA il est là mais
#:      répond pas, inactif dans le serveur de partout, en rouge depuis 2 j »,
#:      « sans lien »
#: Twitter et TRUST INSTAGRAM (Agency) aussi depuis le 31/10/2026 —
#: propriétaire : « on avait parlé d'un côté couleur pour savoir si les mecs
#: bossent ou pas ». Les mêmes règles ; sur Twitter la pastille seule, sans
#: numéro (absent de NUMERO_DANS_SALON). Ils ne passent pas par _synchro_liens
#: mais par _couleurs_et_tri (voir là). Va IG n'est PAS ici : ses salons
#: (« 🔴-21-va-… », catégories de model) sont colorés par le bot principal,
#: cogs/vaactivity + va_link_status.py (hors git, VPS).
COULEUR_DANS_SALON = {"1498948161039896586",     # YouLab THREADS
                      "1445108485090971710",     # TRUST TWITTER
                      AGENCY_IG_ID,              # TRUST INSTAGRAM (Agency)
                      POLE_TWITTER_FR_ID}
JOURS_CLICS_SALON = 2
ROND_LA, ROND_CLICS, ROND_RIEN, ROND_ABSENT = "🔵", "🟢", "🟠", "🔴"
#: Mise en service de la pastille sur un serveur où l'activité des VA n'était
#: pas notée avant (noter_activite ignore un serveur hors COULEUR_DANS_SALON) :
#: data/activite_va.json n'avait au 31/10/2026 aucune entrée Twitter ni
#: Agency. Sans ce délai, un VA sans lien au ticket vieux de deux jours
#: passait 🔴 au premier passage même s'il avait cliqué la veille — jusqu'à 7
#: sur Agency d'après la simulation du 31/10. Le 🔴 attend donc JOURS_CLICS_SALON
#: jours d'activité réellement notée, comptés depuis cette date.
#: 1793487600 = 01/11/2026 00:00 heure de Paris (UTC+1, heure d'hiver).
COULEUR_DEPUIS: Dict[str, float] = {"1445108485090971710": 1793487600,   # TRUST TWITTER
                                    AGENCY_IG_ID: 1793487600,            # TRUST INSTAGRAM
                                    # 26/11/2026 00:00 Paris : ouvert le 25/11
                                    POLE_TWITTER_FR_ID: 1795647600}


_ACTIVITE: Dict[str, float] = {}
_ACTIVITE_LUE = [False]
_ACTIVITE_ECRITE = [0.0]


def _fichier_activite() -> Path:
    # relu à chaque appel : les tests déplacent ETAT_FICHIER
    return ETAT_FICHIER.parent / "activite_va.json"


def noter_activite(gid: str, uid: str, quand: Optional[float] = None) -> None:
    """Le VA `uid` a fait quelque chose sur ce serveur (COULEUR_DANS_SALON) :
    un clic sur un bouton du bot, ou un message relu à la synchro. Gardé sur
    disque, une écriture par minute au plus : un redémarrage ne le fait pas
    passer au rouge."""
    gid, uid = str(gid or ""), str(uid or "")
    if gid not in COULEUR_DANS_SALON or not uid.isdigit():
        return
    t = float(quand or time.time())
    with _VERROU:
        _charger_activite()
        cle = f"{gid}:{uid}"
        if t <= _ACTIVITE.get(cle, 0):
            return
        _ACTIVITE[cle] = t
        if time.time() - _ACTIVITE_ECRITE[0] >= 60:
            _ACTIVITE_ECRITE[0] = time.time()
            try:
                safe_json.write(_fichier_activite(), dict(_ACTIVITE))
            except Exception as e:                           # noqa: BLE001
                print(f"[ticket] activité non enregistrée : {type(e).__name__}: {e}", flush=True)


def noter_clic(charge: Dict[str, Any]) -> None:
    """Un clic reçu par la route des interactions (Threads, Twitter et TRUST
    INSTAGRAM y envoient tous leurs boutons)."""
    try:
        u = ((charge.get("member") or {}).get("user") or charge.get("user") or {})
        if not u.get("bot"):
            noter_activite(str(charge.get("guild_id") or ""), str(u.get("id") or ""))
    except Exception:                                        # noqa: BLE001
        pass


def _charger_activite() -> None:
    if _ACTIVITE_LUE[0]:
        return
    _ACTIVITE_LUE[0] = True
    d = safe_json.load(_fichier_activite(), default={}) or {}
    if isinstance(d, dict):
        for k, v in d.items():
            try:
                _ACTIVITE[str(k)] = max(float(v), _ACTIVITE.get(str(k), 0))
            except (TypeError, ValueError):
                pass


def derniere_activite(gid: str, uid: str) -> float:
    with _VERROU:
        _charger_activite()
        return float(_ACTIVITE.get(f"{gid}:{uid}", 0))


def _relire_messages(gid: str, salons: List[Dict[str, Any]]) -> int:
    """Note l'activité de chaque auteur des messages récents du serveur : les
    cent derniers messages de chaque salon texte que le bot lit. Rend le
    nombre de salons lus."""
    import datetime as dt
    depuis = time.time() - JOURS_CLICS_SALON * 86400
    lus = 0
    for c in salons:
        if not isinstance(c, dict) or c.get("type", 0) not in (0, 5):
            continue
        code, msgs = _api("GET", f'/channels/{c.get("id")}/messages', params={"limit": "100"})
        if code != 200 or not isinstance(msgs, list):
            continue                       # salon fermé au bot : rien à en dire
        lus += 1
        for m in msgs:
            a = (m or {}).get("author") or {}
            if a.get("bot") or not a.get("id"):
                continue
            try:
                t = dt.datetime.fromisoformat(str(m.get("timestamp"))).timestamp()
            except (TypeError, ValueError):
                continue
            if t >= depuis:
                noter_activite(gid, str(a["id"]), t)
    return lus


def _clics_recents(gid: str) -> Optional[Dict[str, int]]:
    """{identifiant du lien: visites sur les derniers jours} pour TOUS les liens
    de l'espace GetMySocial du serveur, en un appel (get_link_metrics, par
    page de cent). None si GetMySocial ne répond pas : la pastille reste alors
    ce qu'elle est, plutôt que de passer au rouge sur une panne."""
    import datetime as dt
    import gms
    import liens_va as lv
    try:
        from zoneinfo import ZoneInfo
        auj = dt.datetime.now(ZoneInfo("Europe/Paris")).date()
    except Exception:                                        # noqa: BLE001
        auj = dt.date.today()
    args: Dict[str, Any] = {"team_id": str(lv.espace(gid)["equipe"]), "limit": 100,
                            "start_date": (auj - dt.timedelta(days=JOURS_CLICS_SALON)).isoformat(),
                            "end_date": auj.isoformat(), "timezone": "Europe/Paris"}
    out: Dict[str, int] = {}
    for _page in range(20):
        r = gms._call_tool("get_link_metrics", args)
        d = r.get("data") if r.get("ok") else None
        lignes = d.get("data") if isinstance(d, dict) else None
        if not isinstance(lignes, list):
            print(f"[ticket] {gid} : visites des liens illisibles ({str(r.get('error'))[:80]}) "
                  "— pastilles laissées telles quelles", flush=True)
            return None
        for x in lignes:
            if isinstance(x, dict) and x.get("key"):
                out[str(x["key"])] = int(x.get("pageviews") or 0)
        if not d.get("has_more") or not d.get("next_cursor"):
            return out
        args["cursor"] = d["next_cursor"]
    return out


def rond_du_va(gid: str, uid: str, clics: Optional[Dict[str, int]],
               fiche: Optional[Dict[str, Any]] = None) -> str:
    """La pastille du salon de ce VA (voir COULEUR_DANS_SALON). « » : on ne sait
    pas (visites illisibles), le salon garde la sienne."""
    import liens_va as lv
    l = lv.lien_de(gid, uid) or {}
    lid = str(l.get("link_id") or "")
    if not lid:
        delai = JOURS_CLICS_SALON * 86400
        # rien n'était noté avant la mise en service (COULEUR_DEPUIS) : le
        # silence d'avant ne compte pas
        ouvert = max(float((fiche or {}).get("ouvert") or 0),
                     float(COULEUR_DEPUIS.get(str(gid), 0)))
        if (time.time() - ouvert >= delai
                and time.time() - derniere_activite(gid, uid) >= delai):
            return ROND_ABSENT
        return ROND_LA
    if l.get("actif") is False:
        return ROND_RIEN
    if clics is None:
        return ""
    try:
        import pages_va as pv
        pages = pv.liens_des_pages(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] pages de {uid} illisibles pour la pastille : {type(e).__name__}: {e}", flush=True)
        pages = []
    # les visites de sa page comptent comme celles du direct (06/11 : un VA
    # qui ne poste que sa page passait au rouge)
    if any(int(clics.get(x) or 0) > 0 for x in [lid] + pages):
        return ROND_CLICS
    return ROND_RIEN


def numeroter_salons(gid: str, max_par_tour: int = 10) -> Dict[str, Any]:
    """Le nom des salons de VA de ce serveur : le numéro du VA
    (NUMERO_DANS_SALON) et la pastille de ses clics (COULEUR_DANS_SALON),
    « ─│🟢┤-61-va-＠momobtn ». Les deux en UN renommage : Discord ne renomme un
    salon que deux fois par dix minutes. Un nom déjà juste n'est pas touché ;
    au plus `max_par_tour` renommages par passage, le reste au suivant."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"renommes": [], "rates": []}
    numeroter, colorer = gid in NUMERO_DANS_SALON, gid in COULEUR_DANS_SALON
    if not (numeroter or colorer):
        return bilan
    fiches = {k.split(":", 1)[1]: f for k, f in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(f, dict) and f.get("salon")}
    if not fiches:
        return bilan
    code, salons = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        bilan["rates"].append(f"salons illisibles (HTTP {code})")
        return bilan
    par_id = {str(c.get("id")): c for c in salons if isinstance(c, dict)}
    clics = _clics_recents(gid) if colorer else None
    if colorer:
        import liens_va as lv
        avec_lien = sum(1 for u in fiches if (lv.lien_de(gid, u) or {}).get("link_id"))
        if clics == {} and avec_lien:
            # GetMySocial a dit « ok » sans une seule ligne alors que des liens
            # existent : une réponse creuse, pas « zéro visite partout ». Relevé
            # dans le journal de Threads le 31/10/2026 : 9 salons passés 🟠
            # d'un coup, remis 🟢 au passage suivant — deux renommages pour
            # rien chacun (Discord n'en permet que deux par dix minutes) ; sur
            # Twitter, c'en serait 25. Lu comme illisible.
            print(f"[ticket] {gid} : visites des liens vides alors que {avec_lien} VA "
                  "ont un lien — lu comme illisible, pastilles laissées telles quelles",
                  flush=True)
            clics = None
        if (avec_lien < len(fiches)
                and time.time() - COULEUR_DEPUIS.get(gid, 0) >= JOURS_CLICS_SALON * 86400):
            # un VA sans lien peut passer au rouge : qui a écrit, et où. Pas
            # pendant le délai de grâce : rond_du_va ne peut rendre aucun 🔴,
            # et relire ~80 salons toutes les 30 min retardait le podium de
            # hh:00, qui tourne dans le même fil. Le premier passage après le
            # délai relit les deux derniers jours, rien n'est perdu.
            _relire_messages(gid, salons)
    for uid, f in fiches.items():
        if len(bilan["renommes"]) >= max_par_tour:
            break
        c = par_id.get(str(f["salon"]))
        nom = str((c or {}).get("name") or "")
        i = nom.find(f"-va-{AROBASE}")
        if not c or i < 0 or not nom.startswith(PREFIXE) or BARRE not in nom[:i]:
            continue                      # salon disparu, ou pas un ticket au format
        pseudo = nom[i + len(f"-va-{AROBASE}"):]
        tete = nom[:i]
        j = tete.find(BARRE)
        rond = tete[len(PREFIXE):j]
        deja = re.search(r"-(\d+)$", tete)
        n = int(deja.group(1)) if deja else (numero_va(gid, uid, pseudo) if numeroter else 0)
        if colorer:
            rond = rond_du_va(gid, uid, clics, f) or rond
        voulu = (f"{PREFIXE}{rond}{BARRE}" + (f"-{n}" if n else "")
                 + f"-va-{AROBASE}{pseudo}")
        if voulu == nom:
            continue
        code, rep = _api("PATCH", f"/channels/{c['id']}", json={"name": voulu})
        if code == 200:
            bilan["renommes"].append(voulu)
        else:
            bilan["rates"].append(f"{nom} : HTTP {code}")
            if code == 429:
                break
    if bilan["renommes"] or bilan["rates"]:
        print(f"[ticket] {gid} : noms des salons : {bilan}", flush=True)
    return bilan


#: Les serveurs dont les salons de VA sont rangés dans chaque catégorie de
#: manager. Propriétaire, 13/10/2026 : « propose-moi quelque chose pour trier
#: tout le monde » — choisi : 🟢 en haut, puis 🟠, puis 🔵, et à couleur égale
#: le numéro du VA. Puis, le 31/10/2026, sur Twitter et TRUST INSTAGRAM aussi :
#: « et mets en avant qui bosse et ceux qui font le plus de subs, tu vois comme
#: ça on les voit en premier ». À pastille égale, donc : la valeur de la
#: semaine (celle du podium : abonnés sur Twitter et Agency, clics US+UK sur
#: Threads), puis celle de la quinzaine — la semaine repart à 0 le lundi, et
#: tout le monde y serait à égalité —, puis le numéro, puis le nom (_cle_tri).
#: Va IG n'est pas ici : ses salons ne sont pas des tickets de ce module.
TRI_SALONS = {"1498948161039896586",             # YouLab THREADS
              "1445108485090971710",             # TRUST TWITTER
              AGENCY_IG_ID,                      # TRUST INSTAGRAM (Agency)
              POLE_TWITTER_FR_ID}
ORDRE_RONDS = (ROND_CLICS, ROND_RIEN, ROND_LA, ROND_ABSENT)


def _cle_tri(nom: str, semaine: int = 0, quinzaine: int = 0, numero: int = 0):
    """(rang de la pastille, -valeur de la semaine, -valeur de la quinzaine,
    numéro, nom) d'un salon de VA « ─│🟢┤-61-va-＠x ». Le numéro est celui de
    la fiche du lien, sinon celui du nom : Twitter n'en a pas dans ses noms.
    Sans valeurs (pas de relevé), l'ordre d'avant : pastille, puis numéro."""
    i = nom.find(f"-va-{AROBASE}")
    tete = nom[:i] if i >= 0 else nom
    j = tete.find(BARRE)
    rond = tete[len(PREFIXE):j] if tete.startswith(PREFIXE) and j > 0 else ""
    rang = ORDRE_RONDS.index(rond) if rond in ORDRE_RONDS else len(ORDRE_RONDS)
    m = re.search(r"-(\d+)$", tete)
    n = int(numero or 0) or (int(m.group(1)) if m else 0) or 10 ** 6
    return (rang, -int(semaine or 0), -int(quinzaine or 0), n, nom)


# Ce que _valeurs_tri a dit au journal, par serveur : redit seulement quand ça
# change, sinon une ligne toutes les 30 minutes que plus personne ne lit.
_TRI_DITS: Dict[str, str] = {}


def _valeurs_podium(garde: Any, cle: str, debut: str, quoi: str,
                    notes: List[str]) -> Dict[int, int]:
    """{numéro du VA: valeur} du dernier relevé que le podium a gardé
    (`garde` : vivants[gid] ou subs[gid] de data/podium.json). Vide si ce
    relevé est celui d'une période finie : le lundi matin, vivants[gid] porte
    encore la semaine d'avant jusqu'au podium de 09h, et pour le propriétaire
    la semaine repart à 0 le lundi. Ce qui est écarté est compté dans `notes`."""
    if not isinstance(garde, dict) or not garde:
        notes.append(f"{quoi} : aucun relevé")
        return {}
    periode = str(garde.get(cle) or "")
    if periode and periode != debut:
        notes.append(f"{quoi} : relevé du {periode}, période finie, comptée 0")
        return {}
    out: Dict[int, int] = {}
    autres, illisibles, doublons = 0, 0, []
    for x in ((garde.get("dernier") or {}).get("lignes") or []):
        if not isinstance(x, dict):
            illisibles += 1
            continue
        # comptes internes, VA de Youl4b chez Agency (« youl4b »), VA de Va IG
        # (« cle_ig ») et de Twitter (« jessye ») chez Threads : leurs numéros
        # sont ceux d'un autre registre, et tomberaient sur des VA d'ici
        if any(x.get(k) for k in ("interne", "youl4b", "cle_ig", "jessye")):
            autres += 1
            continue
        try:
            n, v = int(x.get("numero") or 0), int(x.get("clics") or 0)
        except (TypeError, ValueError):
            illisibles += 1
            continue
        if n <= 0:
            illisibles += 1
            continue
        if n in out:
            # deux lignes pour un numéro : la plus haute, et c'est dit
            doublons.append(n)
            v = max(v, out[n])
        out[n] = v
    dits = [t for n, t in ((autres, f"{autres} ligne(s) hors VA du serveur"),
                           (illisibles, f"{illisibles} ligne(s) illisible(s)"),
                           (doublons, f"numéros en double {sorted(set(doublons))[:10]}"))
            if n]
    if dits:
        notes.append(f"{quoi} : " + ", ".join(dits))
    return out


def _valeurs_tri(gid: str) -> Dict[str, Tuple[int, int, int]]:
    """{identifiant du salon: (valeur de la semaine, de la quinzaine, numéro du
    VA)} pour chaque ticket du serveur. AUCUN appel réseau : les chiffres du
    dernier relevé du podium (data/podium.json, refait chaque heure), reliés au
    salon par la fiche du ticket (uid) puis la fiche de son lien (numéro). Un
    VA sans lien, ou absent du relevé, vaut 0 ; un relevé illisible aussi —
    le numéro de la fiche reste, Twitter n'en a pas d'autre. {} si les fiches
    sont illisibles : le tri retombe alors sur pastille et numéro du nom."""
    gid = str(gid)
    notes: List[str] = []
    sem: Dict[int, int] = {}
    quin: Dict[int, int] = {}
    try:
        import podium_discord as pod
        d = pod._etat() or {}
        sem = _valeurs_podium((d.get("vivants") or {}).get(gid), "semaine",
                              pod.semaine_en_cours()[0].isoformat(), "semaine", notes)
        quin = _valeurs_podium((d.get("subs") or {}).get(gid), "saison",
                               pod.saison_en_cours()[0].isoformat(), "quinzaine", notes)
    except Exception as e:                                   # noqa: BLE001
        sem, quin = {}, {}
        notes.append(f"relevé du podium illisible ({type(e).__name__}: {e}), tout le monde à 0")
    try:
        import liens_va as lv
        out: Dict[str, Tuple[int, int, int]] = {}
        relies = set()
        for k, f in (_etat().get("tickets") or {}).items():
            if not str(k).startswith(f"{gid}:") or not isinstance(f, dict) or not f.get("salon"):
                continue
            uid = str(k).split(":", 1)[1]
            try:
                n = int((lv.lien_de(gid, uid) or {}).get("numero") or 0)
            except (TypeError, ValueError):
                n = 0
            out[str(f["salon"])] = (sem.get(n, 0), quin.get(n, 0), n)
            if n:
                relies.add(n)
        sans = sorted((set(sem) | set(quin)) - relies)
        if sans:
            # VA partis, comptes sans ticket ici : leur chiffre ne classe personne
            notes.append(f"{len(sans)} VA du relevé sans salon de ticket ici "
                         f"(VA {', '.join(map(str, sans[:10]))})")
        dit = "; ".join(notes)
        if _TRI_DITS.get(gid) != dit:
            _TRI_DITS[gid] = dit
            if dit:
                print(f"[ticket] {gid} : valeurs du tri : {dit}", flush=True)
        return out
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] {gid} : fiches du tri illisibles ({type(e).__name__}: {e}) "
              "— tri à la pastille et au numéro du nom", flush=True)
        return {}


def trier_salons(gid: str) -> Dict[str, Any]:
    """Range les salons de VA de chaque catégorie (TRI_SALONS) : pastille,
    puis valeur de la semaine, de la quinzaine, puis numéro (_cle_tri). Les
    places déjà occupées par ces salons sont redistribuées entre eux (les
    autres salons ne bougent pas), en UN appel pour tout le serveur, et
    seulement si l'ordre a changé — les positions ne comptent pas dans la
    limite des renommages."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"categories": [], "rates": []}
    if gid not in TRI_SALONS:
        return bilan
    code, salons = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        bilan["rates"].append(f"salons illisibles (HTTP {code})")
        return bilan
    cats = {str(c.get("id")): str(c.get("name") or "") for c in salons
            if isinstance(c, dict) and c.get("type") == 4}
    groupes: Dict[str, List[Dict[str, Any]]] = {}
    for c in salons:
        if (isinstance(c, dict) and c.get("type", 0) == 0
                and str(c.get("parent_id") or "") in cats
                and f"-va-{AROBASE}" in str(c.get("name") or "")
                and str(c.get("name") or "").startswith(PREFIXE)):
            groupes.setdefault(str(c["parent_id"]), []).append(c)
    vals = _valeurs_tri(gid) if groupes else {}
    changes: List[Dict[str, Any]] = []
    for cid, enfants in groupes.items():
        actuel = sorted(enfants, key=_rang)
        voulu = sorted(enfants, key=lambda c: _cle_tri(str(c.get("name") or ""),
                                                       *vals.get(str(c["id"]), (0, 0, 0))))
        if [str(c["id"]) for c in actuel] == [str(c["id"]) for c in voulu]:
            continue
        places = sorted(int(c.get("position") or 0) for c in enfants)
        if len(set(places)) < len(places):
            # des positions en double (Discord en laisse) : des places neuves,
            # à la suite de la plus basse, plutôt qu'un ordre au hasard
            places = [places[0] + k for k in range(len(places))]
        changes += [{"id": str(c["id"]), "position": pos} for c, pos in zip(voulu, places)]
        bilan["categories"].append(cats[cid])
    if not changes:
        return bilan
    code, rep = _api("PATCH", f"/guilds/{gid}/channels", json=changes)
    if code not in (200, 204):
        bilan["rates"].append(f"ordre refusé (HTTP {code}) {str(rep)[:80]}")
    print(f"[ticket] {gid} : salons triés (pastille, semaine, quinzaine, numéro) : {bilan}",
          flush=True)
    return bilan


def identifiant(gid: str, uid: str) -> str:
    """Le VRAI identifiant Discord : « abdoul_9684 », pas « Abdoul ».

    Le nom affiche se change d'un clic et n'est pas unique : deux « Abdoul »
    auraient eu le meme salon et le meme lien. L'identifiant, lui, ne bouge
    pas — c'est lui qui nomme le salon et le lien du VA.
    """
    code, rep = _api("GET", f"/guilds/{gid}/members/{uid}")
    if code == 200 and isinstance(rep, dict):
        brut = ((rep.get("user") or {}).get("username") or "").strip()
        propre = re.sub(r"[^a-z0-9._-]+", "-", brut.lower()).strip("-")
        if propre:
            return propre[:60]
    return _pseudo(gid, uid)


def _pseudo(gid: str, uid: str) -> str:
    code, rep = _api("GET", f"/guilds/{gid}/members/{uid}")
    if code == 200 and isinstance(rep, dict):
        u = rep.get("user") or {}
        brut = rep.get("nick") or u.get("global_name") or u.get("username") or ""
        propre = re.sub(r"[^a-z0-9._-]+", "-", str(brut).lower()).strip("-")
        if propre:
            return propre[:60]
    return f"membre-{uid[-6:]}"


def role_essai(gid: str) -> str:
    """L'identifiant du rôle « en essai » du serveur, ou « » s'il n'existe pas.

    On ne le CRÉE pas ici : créer un rôle au vol depuis une vérification, c'est
    risquer d'en semer un par serveur inconnu. Absent, on le dit et on continue
    — le salon vaut mieux que rien.
    """
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return ""
    voulu = str(_config().get("role_essai") or ROLE_ESSAI_NOM)
    for r in rep:
        if str(r.get("name") or "").strip() == voulu:
            return str(r["id"])
    return ""


def poser_essai(gid: str, uid: str) -> bool:
    """Met le nouveau en essai. Rend Faux si le rôle manque ou si Discord refuse."""
    rid = role_essai(gid)
    if not rid:
        print(f"[ticket] rôle « {ROLE_ESSAI_NOM} » introuvable sur {gid} : "
              f"{uid} n'est PAS marqué en essai", flush=True)
        return False
    code, rep = _api("PUT", f"/guilds/{gid}/members/{uid}/roles/{rid}")
    if code not in (200, 204):
        print(f"[ticket] essai refusé pour {uid} (HTTP {code}) {str(rep)[:120]}",
              flush=True)
        return False
    return True


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,
               gid: str = "", lien_actif: bool = True):
    """La rangée de boutons de l'accueil. Seuls les managers peuvent s'en servir.

    Un bouton dont l'action est déjà faite disparaît : laisser « Confirmer »
    sous un VA confirmé invite à un clic qui ne fera rien, et on finit par
    croire que le bouton est cassé.
    """
    rang: List[Dict[str, Any]] = []
    if not confirme:
        rang.append({"type": 2, "style": 3, "label": "Confirmer le VA",
                     "custom_id": f"essai:ok:{uid}", "emoji": {"name": "⭐"}})
    # Chaque serveur a son espace GetMySocial (liens_va.espace) : Twitter dans
    # EMY TWITTER, Threads dans EMY THREADS. Un serveur sans espace n'a pas de
    # bouton, plutot qu'un lien au mauvais endroit.
    try:
        import liens_va as _lv
        lien_possible = (not gid) or str(gid) in _lv.SERVEURS
    except Exception:
        lien_possible = False
    if not a_un_lien and lien_possible:
        rang.append({"type": 2, "style": 1, "label": "Créer son lien",
                     "custom_id": f"lien:new:{uid}", "emoji": {"name": "🔗"}})
    elif a_un_lien:
        # Couper, pas supprimer : le VA peut s'y remettre, son adresse est deja
        # postee sur Twitter, et un lien coupe garde son historique de clics.
        if lien_actif:
            rang.append({"type": 2, "style": 4, "label": "Désactiver le lien",
                         "custom_id": f"lien:off:{uid}", "emoji": {"name": "🚫"}})
        else:
            rang.append({"type": 2, "style": 3, "label": "Réactiver le lien",
                         "custom_id": f"lien:on:{uid}", "emoji": {"name": "✅"}})
    # celui-ci est pour le VA lui-meme, pas pour son manager
    rang.append({"type": 2, "style": 2, "label": "Mon adresse USDC",
                 "custom_id": f"usdc:set:{uid}", "emoji": {"name": "💳"}})
    return [{"type": 1, "components": rang}] if rang else []


# compatibilité : l'ancien nom sert encore dans les rattrapages
def bouton_confirmer(uid: str):
    return boutons_va(uid)


def _differer() -> Dict[str, Any]:
    """« Je m'en occupe » : Discord n'attend que 3 s, la chaîne en prend plus."""
    return {"type": 5, "data": {"flags": 64}}


def _suite(jeton: str, texte: str, p: Optional[Dict[str, Any]] = None) -> None:
    """Complète la réponse différée, visible du seul manager qui a cliqué.

    Sous l'application qui a REÇU le clic (p["application_id"]) : le jeton
    d'interaction est à elle. Un APP_ID en dur répondait au nom de Siri à un
    clic reçu par le bot Threads, et Discord refusait — « réfléchit… » à vie.
    """
    try:
        from verif_discord import app_de_reponse
    except Exception as e:
        print(f"[ticket] réponse différée perdue : {type(e).__name__}: {e}", flush=True)
        return
    _api("PATCH", f"/webhooks/{app_de_reponse(p)}/{jeton}/messages/@original",
         json={"content": texte[:1900]})


def _en_fond(f):
    """Le fil emporte une copie du contexte : un fil neuf part d'un contexte
    vide, et le travail d'un clic sur Threads perdait son serveur courant —
    ses appels seraient partis avec le bot par défaut (Siri)."""
    import contextvars
    import threading
    ctx = contextvars.copy_context()
    threading.Thread(target=ctx.run, args=(f,), daemon=True).start()


_EN_FOND = _en_fond


def _role_nomme(gid: str, nom: str) -> str:
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return ""
    for r in rep:
        if str(r.get("name") or "").strip() == nom:
            return str(r["id"])
    return ""


def role_confirme(gid: str) -> str:
    return _role_nomme(gid, str(_config().get("role_confirme") or ROLE_CONFIRME_NOM))


def confirmer(gid: str, uid: str, par: str = "") -> Dict[str, Any]:
    """Fait passer un VA d'essai à confirmé. Rend {ok, erreur}.

    On POSE d'abord, on RETIRE ensuite : si le retrait échoue, le VA est
    confirmé avec un badge d'essai en trop — visible, rattrapable. L'inverse
    l'aurait laissé sans rien, et personne ne s'en serait aperçu.
    """
    rc = role_confirme(gid)
    if not rc:
        return {"ok": False, "erreur": f"rôle « {ROLE_CONFIRME_NOM} » introuvable sur ce serveur"}
    code, rep = _api("PUT", f"/guilds/{gid}/members/{uid}/roles/{rc}")
    if code not in (200, 204):
        return {"ok": False, "erreur": f"Discord a refusé le rôle (HTTP {code}) "
                                       f"{str(rep.get('message') or '')[:80]}"}
    re_ = role_essai(gid)
    reste_essai = False
    if re_:
        c2, _r = _api("DELETE", f"/guilds/{gid}/members/{uid}/roles/{re_}")
        reste_essai = c2 not in (200, 204)
        if reste_essai:
            print(f"[ticket] {uid} confirmé mais l'essai n'a pas pu être retiré "
                  f"(HTTP {c2})", flush=True)
    with _VERROU:
        etat = _etat()
        fiche = (etat.setdefault("tickets", {})).setdefault(f"{gid}:{uid}", {})
        fiche["essai"] = False
        fiche["confirme"] = {"par": str(par), "quand": int(time.time())}
        _ecrire_etat(etat)
    return {"ok": True, "erreur": "", "reste_essai": reste_essai}


def _ephemere(txt: str) -> Dict[str, Any]:
    return {"type": 4, "data": {"content": txt, "flags": 64}}


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Le bouton « Confirmer le VA ». Rend None quand ce n'est pas le nôtre."""
    p = p or {}
    if p.get("type") not in (3, 5):
        return None
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if p.get("type") == 5:                      # une fenêtre de saisie renvoyée
        return _recevoir_adresse(p)
    if not (cid.startswith("essai:ok:") or cid.startswith("lien:new:")
            or cid.startswith("lien:off:") or cid.startswith("lien:on:")
            or cid.startswith("usdc:set:")):
        return None
    gid = str(p.get("guild_id") or "")
    uid = cid.split(":", 2)[2]
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")

    # L'adresse de paiement est la seule chose que le VA remplit lui-même :
    # c'est la SIENNE, et personne d'autre ne doit pouvoir la changer.
    if cid.startswith("usdc:set:"):
        if qui != uid and not _est_manager_brut(gid, membre):
            return _ephemere("Seul ce VA peut renseigner son adresse.")
        return _fenetre_adresse(gid, uid)

    if not _est_manager_brut(gid, membre):
        return _ephemere("Seuls les managers et les helpers peuvent se servir de ces boutons.")

    if cid.startswith("lien:new:"):
        return _creer_lien(gid, uid, qui, p)
    if cid.startswith("lien:off:") or cid.startswith("lien:on:"):
        return _basculer_lien(gid, uid, p, actif=cid.startswith("lien:on:"))

    fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
    if fiche.get("confirme"):
        return _ephemere("Ce VA est déjà confirmé.")

    res = confirmer(gid, uid, par=qui)
    if not res["ok"]:
        return _ephemere("✕ " + res["erreur"])

    msg = (p.get("message") or {})
    embeds = msg.get("embeds") or []
    if embeds:
        d = embeds[0].get("description") or ""
        # l'encart perd sa ligne d'essai et garde la trace de qui a tranche
        d = "\n".join(l for l in d.split("\n") if "démarres en essai" not in l)
        embeds[0]["description"] = (d.rstrip() + f"\n\n⭐ **VA confirmé** par <@{qui}>.")
        embeds[0]["color"] = 0x22C55E
    alerte = ("\n⚠️ Le badge 🧪 Essai n'a pas pu être retiré — à enlever à la main."
              if res.get("reste_essai") else "")
    # type 7 : on remplace le message cliqué, le bouton disparaît avec
    # le bouton « Créer son lien » reste : il n'a rien à voir avec l'essai
    import liens_va as _lv
    reste = boutons_va(uid, confirme=True,
                       a_un_lien=bool(_lv.lien_de(gid, uid).get("public_url")), gid=gid)
    return {"type": 7, "data": {"embeds": embeds, "components": reste,
                                "content": (msg.get("content") or "")
                                           + f"\n⭐ Confirmé par <@{qui}>." + alerte,
                                "allowed_mentions": {"parse": []}}}


def _est_manager_brut(gid: str, membre: Dict[str, Any]) -> bool:
    """Administrateur, Manager ou Helper : le Helper a les mêmes boutons."""
    perms = int(str(membre.get("permissions") or "0") or 0)
    if perms & 0x8:
        return True
    roles = membre.get("roles") or []
    rid = role_manager(gid)
    if rid and rid in roles:
        return True
    hid = role_helper(gid)
    return bool(hid and hid in roles)


def _fenetre_adresse(gid: str, uid: str) -> Dict[str, Any]:
    """La fenêtre de saisie : SEVEN ne lit aucun message, c'est sa seule prise."""
    import suivi_va
    deja = suivi_va.adresse_de(gid, uid)
    return {"type": 9, "data": {
        "custom_id": f"usdc:form:{uid}",
        "title": "Ton adresse USDC (réseau Solana)",
        "components": [{"type": 1, "components": [{
            "type": 4, "custom_id": "adresse", "style": 1,
            "label": "Adresse Solana", "min_length": 32, "max_length": 44,
            "required": True, "value": deja,
            "placeholder": "C'est là que tes primes seront envoyées"}]}]}}


def _recevoir_adresse(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """La fenêtre revient remplie."""
    import suivi_va
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith("usdc:form:"):
        return None
    gid = str(p.get("guild_id") or "")
    uid = cid.split(":", 2)[2]
    qui = str((((p.get("member") or {}).get("user")) or {}).get("id") or "")
    if qui != uid and not _est_manager_brut(gid, p.get("member") or {}):
        return _ephemere("Seul ce VA peut renseigner son adresse.")
    valeur = ""
    for rang in ((p.get("data") or {}).get("components") or []):
        for champ in (rang.get("components") or []):
            if champ.get("custom_id") == "adresse":
                valeur = str(champ.get("value") or "")
    r = suivi_va.poser_adresse(gid, uid, valeur)
    if not r.get("ok"):
        return _ephemere("✕ " + r["erreur"])
    a = r["adresse"]
    return _ephemere(f"✅ Adresse enregistrée : `{a[:6]}…{a[-4:]}`\n"
                     "Tes primes partiront là-dessus, sans avoir à la redemander.")


def _basculer_lien(gid: str, uid: str, p: Dict[str, Any], actif: bool) -> Dict[str, Any]:
    """Coupe ou remet en service le lien, et retourne le bouton en face. Un VA
    qui a ses liens OpenScale : répondu en différé, son service met quelques
    secondes et Discord n'en laisse que trois."""
    try:
        import liens_preess as lp
        lent = bool(lp.liens(gid, uid))
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] liens de {gid}:{uid} illisibles : {type(e).__name__}: {e}", flush=True)
        lent = False
    if not lent:
        return _basculer_lien_fait(gid, uid, p, actif)
    jeton = str(p.get("token") or "")

    def faire() -> None:
        try:
            texte = str((_basculer_lien_fait(gid, uid, p, actif).get("data") or {}).get("content") or "")
        except Exception as e:                               # noqa: BLE001
            print(f"[lien] bascule de {gid}:{uid} : {type(e).__name__}: {e}", flush=True)
            texte = "✕ Une erreur est survenue, reclique dans un instant."
        _suite(jeton, texte, p)
    _EN_FOND(faire)
    return _differer()


def _basculer_lien_fait(gid: str, uid: str, p: Dict[str, Any], actif: bool) -> Dict[str, Any]:
    import liens_va
    r = liens_va.basculer(gid, uid, actif)
    if not r.get("ok"):
        return _ephemere("✕ " + str(r.get("erreur") or "échec"))
    fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
    _marquer_lien_dans_accueil(gid, uid, str(p.get("channel_id") or ""), actif)
    mot = "remis en service" if actif else "coupé"
    texte = (f'{"✅" if actif else "🚫"} Lien {mot} : {r.get("url") or ""}\n'
             + ("Ses clics recomptent." if actif else
                "Il ne renvoie plus personne. Son historique de clics est gardé, "
                "tu peux le rallumer quand tu veux."))
    drapeaux = int(((p.get("message") or {}).get("flags")) or 0)
    if drapeaux & 64 and not drapeaux & V2:
        # Cliqué dans la réponse éphémère de « Créer son lien » (_lien_deja_la) :
        # elle est remplacée, son ✅ part avec elle. Resté là, un second clic
        # rallumait une deuxième fois chez GetMySocial. Pas un message en
        # blocs (V2) : Discord y refuserait un « content ».
        return {"type": 7, "data": {"content": texte, "components": [],
                                    "allowed_mentions": {"parse": []}}}
    return _ephemere(texte)


def _marquer_lien_dans_accueil(gid: str, uid: str, salon: str, actif: bool) -> None:
    """Dit dans l'accueil épinglé que le lien est coupé, et retourne le bouton.

    Le VA doit comprendre pourquoi son lien ne marche plus sans avoir à
    demander : c'est écrit là où il regarde déjà.
    """
    fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
    mid = str(fiche.get("accueil") or "")
    if not (mid and salon):
        return
    code, msg = _api("GET", f"/channels/{salon}/messages/{mid}")
    if code != 200:
        print(f"[lien] accueil illisible (HTTP {code}) : etat du lien non affiché",
              flush=True)
        return
    embeds = msg.get("embeds") or [{}]
    d = str(embeds[0].get("description") or "")
    marque = "\n🚫 _Lien coupé par ton manager — il ne renvoie plus personne._"
    d = d.replace(marque, "")
    if not actif:
        d = d.rstrip() + marque
    embeds[0]["description"] = d[:4096]
    _api("PATCH", f"/channels/{salon}/messages/{mid}",
         json={"embeds": embeds,
               "components": boutons_va(uid, confirme=bool(fiche.get("confirme")),
                                        a_un_lien=True, gid=gid, lien_actif=actif)})


# Les créations de lien en cours, par VA (« gid:uid » -> heure du clic). Le
# 17/10/2026 à 02:01, un double clic sur « Créer son lien » (VA 83 de Threads)
# a lancé deux chaînes : « déjà un lien ? » passait deux fois avant que la
# première n'écrive le registre, et GetMySocial a reçu deux liens
# (pearlkittyy, hors registre, dans l'accueil ; babebbyy au registre).
_CREATIONS: Dict[str, float] = {}
_CREATIONS_VERROU = threading.Lock()
# au-delà, une chaîne restée bloquée (réseau) ne prive plus le VA du bouton
CREATION_MAX_S = 600


def _prendre_creation(cle: str) -> float:
    """Réserve la création du lien de ce VA. 0.0 si une autre est en cours."""
    with _CREATIONS_VERROU:
        t0 = _CREATIONS.get(cle)
        if t0 and time.time() - t0 < CREATION_MAX_S:
            return 0.0
        t = time.time()
        _CREATIONS[cle] = t
        return t


def _rendre_creation(cle: str, t: float) -> None:
    # seulement la SIENNE : une réservation expirée puis reprise par un autre
    # clic ne doit pas être libérée par la première chaîne qui finit
    with _CREATIONS_VERROU:
        if _CREATIONS.get(cle) == t:
            _CREATIONS.pop(cle, None)


def _lien_deja_la(gid: str, uid: str, deja: Dict[str, Any]) -> Dict[str, Any]:
    """« Créer son lien » cliqué pour un VA qui a déjà le sien : le bouton
    affiché était faux. Rien n'est créé — MyPuls ne sait pas effacer un
    tracking — mais le manager n'est pas laissé sans issue.

    Le 24/11/2026, VA 223 de TRUST TWITTER : parti, son lien coupé
    (marquer_parti) ; revenu dans un ticket NEUF dont l'accueil portait
    « Créer son lien ». La réponse « Ce VA a déjà son lien » ne donnait aucun
    moyen de le rallumer (propriétaire : « je peux plus rien faire »). Coupé,
    la réponse porte donc ✅ Réactiver le lien : le rallumer reste la décision
    du manager (marquer_revenu), mais il a le bouton sous la main. Coupé ou
    non, l'accueil et son menu reprennent en fond le bouton que le registre
    demande — celui qui vient d'être cliqué n'avait rien à faire là."""
    import liens_va
    _EN_FOND(lambda: redessiner_accueil(gid, uid))
    url, vers = str(deja.get("public_url") or ""), deja.get("tracking") or "?"
    if liens_va.est_actif(gid, uid):
        return _ephemere(f"Ce VA a déjà son lien : {url}\n(destination : {vers})")
    # le bouton tel que boutons_va le dessine : un seul endroit le décrit
    rallumer = [b for r in boutons_va(uid, confirme=True, a_un_lien=True, gid=gid, lien_actif=False)
                for b in (r.get("components") or [])
                if str(b.get("custom_id") or "") == f"lien:on:{uid}"]
    return {"type": 4, "data": {
        "content": f"🚫 Ce VA a déjà son lien, coupé pour le moment : {url}\n(destination : {vers})",
        "components": [{"type": 1, "components": rallumer}] if rallumer else [],
        "flags": 64, "allowed_mentions": {"parse": []}}}


def _creer_lien(gid: str, uid: str, par: str, p: Dict[str, Any]) -> Dict[str, Any]:
    """Le bouton « Créer son lien » : MyPuls puis GetMySocial, en différé.

    Rien n'est créé tant que la configuration manque : MyPuls ne sait pas
    supprimer un tracking link, un lien posé chez la mauvaise modèle resterait
    là pour toujours.

    Une seule création à la fois par VA (_prendre_creation), réservée AVANT
    « déjà un lien ? » et rendue après l'écriture du registre : un second clic
    voit soit la réservation, soit le lien.
    """
    import liens_va
    if str(gid) not in liens_va.SERVEURS:
        return _ephemere("Les liens GetMySocial ne sont pas encore branchés sur ce serveur.")
    cle = f"{gid}:{uid}"
    t = _prendre_creation(cle)
    if not t:
        return _ephemere("⏳ Le lien de ce VA est déjà en cours de création — "
                         "un seul clic suffit, la réponse arrive.")
    lance = False
    try:
        deja = liens_va.lien_de(gid, uid)
        if deja.get("public_url"):
            return _lien_deja_la(gid, uid, deja)
        empeche = liens_va.manque(gid)
        if empeche:
            return _ephemere("Rien n'a été créé — " + empeche)
        plateforme = liens_va.espace(gid)["plateforme"]

        jeton = str(p.get("token") or "")
        salon = str(p.get("channel_id") or "")
        pseudo = identifiant(gid, uid)

        def travail():
            try:
                _travail_lien(gid, uid, par, p, jeton, salon, pseudo, plateforme)
            finally:
                _rendre_creation(cle, t)

        _EN_FOND(travail)
        lance = True
        return _differer()
    finally:
        if not lance:
            _rendre_creation(cle, t)


def _travail_lien(gid: str, uid: str, par: str, p: Dict[str, Any], jeton: str,
                  salon: str, pseudo: str, plateforme: str) -> None:
    """La chaîne de « Créer son lien », en fond : le lien, puis la réponse au
    manager et le message au VA."""
    import liens_va
    r = liens_va.creer_pour(gid, uid, pseudo, par=par,
                            manager=nom_manager(gid, uid))
    if r.get("ok"):
        _poser_lien_dans_accueil(gid, uid, salon, r)
        note = ("\n⚠️ Destination provisoire (celle du gabarit) : le tracking "
                "link MyPuls reste à créer et à rattacher."
                if r.get("provisoire") else "")
        rang = f' · rangé dans **{r["groupe"]}**' if r.get("groupe") else ""
        v = r.get("variante") or {}
        # Propriétaire, 15/10/2026 : « arrête de dire tracking pour elle et
        # elle » — ni Emy ni Seren dans les messages. Un 50/50 posé ne se
        # dit plus ; un 50/50 en plan se dit encore, sans nom de modèle
        # (le lien marche, tout part sur un seul tracking en attendant).
        if v and not v.get("ok"):
            ab = ("\n⚠️ Partage A/B pas encore posé : tout part sur un seul tracking "
                  "en attendant."
                  + (" Recolle le cookie GetMySocial (Settings › Intégrations) : il se "
                     "posera tout seul." if v.get("cookie") else " Il sera repris tout seul."))
        else:
            ab = ""
        if r.get("openscale"):
            # Instagram (12/12/2026) : la page preess.me est créée par le
            # service d'OpenScale, à son passage suivant (toutes les 10 min)
            note += "\n⏳ Page OpenScale : active d'ici 10 minutes."
        _suite(jeton, f'✅ VA {r.get("numero")} — lien créé pour <@{uid}> : '
                      f'{r["public_url"]}{rang}{ab}{note}', p)
        if salon:
            _api("POST", f"/channels/{salon}/messages",
                 json={"content": message_lien_va(uid, r["public_url"], plateforme),
                       "allowed_mentions": {"users": [uid]}})
    else:
        sup = f'\n⚠️ Tracking link déjà créé : {r["tracking"]}' if r.get("tracking") else ""
        _suite(jeton, "✕ " + str(r.get("erreur") or "échec") + sup, p)


def message_lien_va(uid: str, url: str, plateforme: str = "Twitter") -> str:
    """Le message qui donne son lien au VA, dans son ticket. Un seul endroit :
    la création et le nettoyage des vieux messages écrivent le même.

    Propriétaire, 15/10/2026 : « juste dire voilà ton lien avec le tracking de
    sub » — ni modèle, ni consigne en plus."""
    # Threads a ses trackings par VA depuis le 15/10/2026 : même message
    if plateforme in ("Twitter", "Threads"):
        return f"🔗 <@{uid}>, voilà ton lien avec ton tracking de subs : {url}"
    return f"🔗 <@{uid}>, voici **ton lien** : {url}\nC'est celui-là que tu mets sur {plateforme}."


def _est_message_de_lien(texte: str) -> bool:
    """Un message du bot qui donnait son lien au VA (tous les libellés qu'il a
    eus : « voici ton lien », « voilà ton lien »)."""
    t = str(texte or "").lower()
    import gms
    return gms.est_adresse_gms(t) and ("ton lien" in t or "**ton lien**" in t)


def nettoyer_messages_lien(gid: str, pages: int = 5) -> Dict[str, Any]:
    """Remet le BON lien dans les messages du bot qui en donnaient un, ticket
    par ticket. Rend {corriges, a_jour, rates}.

    Propriétaire, 15/10/2026 : « tu peux clean les liens dans les conv ». Les
    adresses ont été renommées (« emycute » → « bbyy ») : les anciens
    messages menaient à une page morte, ou chez un autre VA. Corrigés plutôt
    que supprimés : le fil du ticket garde sa forme, et rien ne se perd.
    Seuls les messages DU BOT sont touchés — Discord refuse de toute façon
    d'éditer ceux des autres."""
    import liens_va
    gid = str(gid)
    bilan: Dict[str, Any] = {"corriges": [], "a_jour": 0, "rates": []}
    code, moi = _api("GET", "/users/@me")
    bot_id = str((moi or {}).get("id") or "") if code == 200 and isinstance(moi, dict) else ""
    if not bot_id:
        bilan["rates"].append(f"identité du bot illisible (HTTP {code})")
        return bilan
    plateforme = liens_va.espace(gid)["plateforme"]
    tickets = _etat().get("tickets") or {}
    for cle, l in sorted((liens_va._etat().get("liens") or {}).items()):
        if not cle.startswith(f"{gid}:") or not l.get("public_url"):
            continue
        uid = cle.split(":", 1)[1]
        salon = str((tickets.get(cle) or {}).get("salon") or "")
        if not salon:
            bilan["rates"].append(f'{l.get("pseudo")} : pas de salon connu')
            continue
        voulu = message_lien_va(uid, l["public_url"], plateforme)
        avant = ""
        for _ in range(max(1, pages)):
            chemin = f"/channels/{salon}/messages?limit=100" + (f"&before={avant}" if avant else "")
            code, msgs = _api("GET", chemin)
            if code != 200 or not isinstance(msgs, list):
                bilan["rates"].append(f'{l.get("pseudo")} : salon illisible (HTTP {code})')
                break
            for m in msgs:
                if str((m.get("author") or {}).get("id") or "") != bot_id:
                    continue
                if not _est_message_de_lien(m.get("content")):
                    continue
                if m.get("content") == voulu:
                    bilan["a_jour"] += 1
                    continue
                c2, _r = _api("PATCH", f'/channels/{salon}/messages/{m["id"]}',
                              json={"content": voulu, "allowed_mentions": {"parse": []}})
                if c2 == 200:
                    bilan["corriges"].append(f'{l.get("pseudo")} ({m["id"]})')
                else:
                    bilan["rates"].append(f'{l.get("pseudo")} : message {m["id"]} non corrigé (HTTP {c2})')
            if len(msgs) < 100:
                break
            avant = str(msgs[-1].get("id") or "")
    return bilan


def nom_manager(gid: str, uid: str) -> str:
    """« YAZID » : le manager du VA, tel qu'il nomme sa catégorie Discord.

    Le même nom court des deux côtés — la catégorie Discord et le groupe
    GetMySocial. Deux écritures différentes auraient donné deux rangements.
    """
    fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
    mid = str(fiche.get("manager") or "")
    if not mid:
        return ""
    code, m = _api("GET", f"/guilds/{gid}/members/{mid}")
    return _nom_court(m) if code == 200 and isinstance(m, dict) else ""


def ligne_page_perso(gid: str, uid: str) -> str:
    """TRUST INSTAGRAM (stats_va.SERVEURS) : sous « 🔗 Ton lien » de l'accueil
    épinglé, le lien de sa page de stats perso — propriétaire, 03/11/2026 :
    « mets-le ici, en bas de son lien ». Refaite avec le bloc du lien, comme
    lui. "" ailleurs, ou si sa clé n'a pas pu être écrite."""
    if str(gid) in MENU_PAGE_STATS:
        return ""                    # dans le menu (_texte_menu), pas dans l'accueil
    try:
        import stats_va
        u = stats_va.lien(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien] page perso non ajoutée à l'accueil : {type(e).__name__}: {e}", flush=True)
        return ""
    return f"\n\n📊 **Ta page de stats** — rien que pour toi :\n{u}" if u else ""


def _poser_lien_dans_accueil(gid: str, uid: str, salon: str, r: Dict[str, Any]) -> None:
    """Écrit le lien DANS l'accueil épinglé, et retire le bouton devenu inutile.

    Un message de plus se serait enfoui sous la conversation en trois jours.
    L'accueil, lui, est épinglé : le VA y retrouve son lien à vie.
    """
    fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
    mid = str(fiche.get("accueil") or "")
    if not mid:
        # ticket ouvert avant qu'on garde l'identifiant : on le retrouve parmi
        # les épinglés plutôt que d'abandonner
        code, pins = _api("GET", f"/channels/{salon}/pins")
        items = pins.get("items") if isinstance(pins, dict) else pins
        for x in (items or []):
            m = x.get("message") if isinstance(x, dict) and "message" in x else x
            if str(((m.get("embeds") or [{}])[0].get("title")) or "").startswith("👋"):
                mid = str(m.get("id") or "")
                break
    if not mid:
        print(f"[lien] accueil introuvable dans {salon} : lien non épinglé", flush=True)
        return
    code, msg = _api("GET", f"/channels/{salon}/messages/{mid}")
    if code != 200:
        print(f"[lien] accueil illisible (HTTP {code}) : lien non épinglé", flush=True)
        return
    embeds = msg.get("embeds") or [{}]
    d = str(embeds[0].get("description") or "")
    # on REFAIT le bloc au lieu de l'ajouter seulement s'il manque : un lien
    # rebranché sur son propre tracking link gardait sinon la mention
    # « destination provisoire » alors qu'elle n'était plus vraie
    i = d.find("🔗 **Ton lien**")
    if i >= 0:
        d = d[:i].rstrip()
    plateforme = str(r.get("plateforme") or "Twitter")
    bas = (f'\n\n🔗 **Ton lien** — celui que tu postes sur {plateforme} :\n'
           f'{r["public_url"]}'
           + ("\n_Il compte tes subs pour le podium._" if plateforme == "Twitter" else ""))
    if r.get("provisoire"):
        bas += "\n_(destination provisoire, à rattacher côté MyPuls)_"
    bas += ligne_page_perso(gid, uid)
    embeds[0]["description"] = (d.rstrip() + bas)[:4096]
    confirme = bool(fiche.get("confirme"))
    _api("PATCH", f"/channels/{salon}/messages/{mid}",
         json={"embeds": embeds,
               "components": boutons_va(uid, confirme=confirme, a_un_lien=True, gid=gid)})


def ouvrir_ticket(uid: str, cfg: Optional[Dict[str, Any]] = None,
                  essai: bool = True, staff: bool = False) -> str:
    """Confie le nouveau à un manager et lui ouvre son salon privé.

    Rend l'identifiant du salon, ou « » si rien n'a pu être fait — jamais une
    exception : l'appelant est la fin d'une vérification réussie.

    `essai` False : le membre a déjà son niveau (⭐, 🌱), on ne lui remet pas
    🧪. `staff` (Manager, Helper — salons_perso, 31/10/2026) : pas d'essai, un
    manager reçoit son salon dans SA catégorie, et l'accueil ne dit pas « tu
    es confié à ».
    """
    try:
        if cfg is None:
            from verif_discord import serveur
            cfg = serveur()
        gid = str((cfg or {}).get("id") or "")
        uid = str(uid)
        if not gid or not uid:
            return ""
        permis = set(_config().get("serveurs") or SERVEURS_TICKETS)
        if gid not in permis:
            # on le DIT : un ticket qui ne s'ouvre pas sans un mot dans les
            # journaux passerait pour une panne le jour où on l'attend
            print(f"[ticket] {gid} hors périmètre : aucun salon ouvert pour {uid}",
                  flush=True)
            return ""

        # Déjà un ticket ouvert : on ne le double pas (une deuxième
        # vérification du même membre ne doit pas créer un second salon).
        cle = f"{gid}:{uid}"
        deja = (_etat().get("tickets") or {}).get(cle) or {}
        if deja.get("salon") and _salon_existe(deja["salon"]):
            return str(deja["salon"])

        # avant le salon : s'il rate, le membre est quand même en essai
        en_essai = poser_essai(gid, uid) if essai and not staff else False

        liste = managers(gid)
        # un manager dans sa propre catégorie, comme johnmzn chez « Manager
        # JOHN » : le tour de rôle l'aurait confié à un collègue
        lui = next((m for m in liste if _uid(m) == uid), None) if staff else None
        choisi = lui or _prochain(gid, liste)
        rid = role_manager(gid)

        parent, place = _categorie_pour(gid, choisi) if choisi else ("", True)
        if gid in RANGE_PAR_MODEL:
            # POLE TWITTER FR : rangé par model comme sur Va IG
            # (pole_twitter_fr), pas dans la catégorie du manager
            import pole_twitter_fr as _ptf
            parent, place = _ptf.categorie_pour_membre(uid), True
        droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(VOIR)},
                  {"id": uid, "type": 1, "allow": str(MEMBRE), "deny": "0"}]
        droits += _droits_staff(rid, role_helper(gid))
        if choisi and _uid(choisi) != uid:
            droits.append({"id": str((choisi.get("user") or {}).get("id")),
                           "type": 1, "allow": str(MANAGER), "deny": "0"})

        corps: Dict[str, Any] = {
            # « ─│🔵┤-va-＠pseudo », le numéro du VA devant sur Threads
            "name": nom_salon_va(gid, uid, identifiant(gid, uid)),
            "type": 0, "permission_overwrites": droits,
            "topic": "Ton espace perso : questions, preuves, bonus. "
                     "Ton manager te répond ici.",
        }
        if parent:
            corps["parent_id"] = parent
        code, rep = _api("POST", f"/guilds/{gid}/channels", json=corps)
        if code == 400 and parent and place and "CHANNEL_PARENT_MAX_CHANNELS" in str(rep):
            # La catégorie s'est remplie entre sa lecture et la création (un
            # autre ticket au même instant) : celle qui a de la place, ou la
            # suite, et une seconde tentative — pas dix minutes d'attente.
            # Pas quand la pleine a été rendue exprès (`place` faux) : la
            # suite vient d'être refusée, la redemander ne changerait rien.
            autre, place = _categorie_pour(gid, choisi, a_l_aveugle=False)
            if autre and place and autre != parent:
                corps["parent_id"] = autre
                code, rep = _api("POST", f"/guilds/{gid}/channels", json=corps)
        if code != 201 or not rep.get("id"):
            print(f"[ticket] {uid} : création refusée (HTTP {code}) "
                  f"{str(rep)[:160]}", flush=True)
            return ""
        salon = str(rep["id"])

        mid = str((choisi.get("user") or {}).get("id")) if choisi else ""
        qui = f"<@{mid}>" if mid else (f"<@&{rid}>" if rid else "un manager")
        embed = {
            "title": "👋 Bienvenue — voici ton espace perso",
            "color": 0x3B82F6,
            "description": (
                (f"<@{uid}>, voici ton salon perso.\n\n" if staff
                 else f"<@{uid}>, tu es confié à {qui}.\n\n")
                + "**C'est ici que ça se passe :**\n"
                "• tes questions,\n"
                "• tes preuves et tes captures,\n"
                "• la réclamation de tes bonus et de tes quêtes.\n\n"
                + ("🧪 **Tu démarres en essai.** Tout le monde commence là — "
                   "ton manager te dira ce qu'il attend de toi.\n\n" if en_essai else "")
                + "Personne d'autre que toi et les managers ne voit ce salon."),
            "footer": {"text": "YouLab • Ton manager te répond ici"},
        }
        mentions = {"users": [uid] + ([mid] if mid else [])}
        if not mid and rid:
            mentions["roles"] = [rid]
        if staff:                      # personne d'autre à prévenir
            mentions = {"users": [uid]}
        code_m, rep_m = _api("POST", f"/channels/{salon}/messages",
                             json={"content": f"<@{uid}>" if staff else f"<@{uid}> {qui}",
                                   "embeds": [embed],
                                   # Le lien n'est pas passé : boutons_va le lit
                                   # au registre (fin du fichier). Un VA revenu
                                   # après un départ a déjà le sien, coupé — son
                                   # ticket neuf porte ✅ Réactiver le lien, pas
                                   # « Créer son lien » (VA 223, 24/11/2026).
                                   "components": boutons_va(uid, confirme=not en_essai,
                                                            gid=gid),
                                   "allowed_mentions": mentions})
        # Épinglé : le VA doit retrouver son accueil et son bouton des semaines
        # plus tard, sans remonter la conversation. Un échec d'épinglage ne
        # doit pas faire rater le ticket — on le dit, et on continue.
        if code_m == 200 and rep_m.get("id"):
            code_p, rep_p = _api("PUT", f'/channels/{salon}/pins/{rep_m["id"]}')
            if code_p not in (200, 204):
                print(f"[ticket] accueil non épinglé dans {salon} (HTTP {code_p}) "
                      f"{str(rep_p)[:100]}", flush=True)

        # Relu ICI, pas repris de la lecture du début : entre les deux,
        # _prochain a avancé le tour de rôle et le suivi des managers a pu
        # réécrire une fiche. Réécrire la vieille copie annulait les deux —
        # le compteur ne bougeait jamais et tous les nouveaux VA tombaient sur
        # le même manager (constaté à la revue du 13/10/2026).
        with _VERROU:
            etat = _etat()
            fiches = etat.setdefault("tickets", {})
            fiches[cle] = {"salon": salon, "manager": mid, "ouvert": int(time.time()),
                           "essai": bool(en_essai),
                           # l'identifiant de l'accueil epingle : c'est LUI qu'on
                           # completera avec le lien, pour que le VA l'ait toujours
                           # sous les yeux au lieu de le chercher dans l'historique
                           "accueil": str(rep_m.get("id") or ""),
                           # ses boutons sont déjà ceux du jour (redessiner_boutons)
                           "boutons": BOUTONS_VERSION}
            _ecrire_etat(etat)
        print(f"[ticket] {uid} -> salon {salon}"
              + (f", manager {mid}" if mid else ", aucun manager trouvé"), flush=True)
        return salon
    except Exception as e:
        print(f"[ticket] {uid} : {type(e).__name__}: {e}", flush=True)
        return ""


def ticket_de(gid: str, uid: str) -> str:
    """Le salon perso d'un membre, ou « » — utilisé par les quêtes."""
    return str(((_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}).get("salon") or "")


# ─── les catégories suivent le rôle Manager ──────────────────────────────
# Une catégorie « Manager X » ne naissait qu'à l'ouverture d'un ticket, et rien
# ne réagissait à un changement de rôle. Le 13/10/2026, Vector a perdu le rôle
# Manager et Spectrum l'a reçu : il a fallu renommer « Manager VECTOR » en
# « Manager SPECTRUM » à la main, et les fiches des VA nommaient encore Vector
# (c'est lui que les alertes « ce VA dort » et la paie auraient mentionné).
# Désormais, toutes les 10 minutes (boucle du podium, web_upload.py) :
#   - un manager parti ET un arrivé : la catégorie du parti est RENOMMÉE au
#     nom de l'arrivé, ses VA restent dedans et passent à lui ;
#   - un arrivé seul : sa catégorie est créée, vide ; le tour de rôle le sert ;
#   - un parti seul : ses VA sont répartis au tour de rôle chez les autres,
#     puis sa catégorie est supprimée — SEULEMENT si elle est vide. Deux
#     exceptions : un VA dont le manager est toujours là (deux catégories
#     pour la même personne) retourne chez lui, et un arrivé qui a déjà sa
#     catégorie reçoit les VA du parti qu'il relève ;
#   - un VA dont le salon est dans la catégorie d'un manager voit sa fiche
#     (tickets.json) et ses droits suivre ce manager — comme son lien
#     GetMySocial le fait déjà (liens_va.synchroniser).
# Aucun salon n'est jamais supprimé. Dans le doute (Discord muet, liste
# incomplète, deux managers au même nom), on ne touche à rien et on le dit.

JOURNAL_FICHIER = DATA_DIR / "managers_auto.json"
# Gestes par tour (renommer, créer, déplacer, supprimer) : un rôle retiré par
# erreur ne doit pas vider une catégorie de 30 VA en une fois. Le reste attend
# le tour suivant, 10 minutes plus tard, et c'est écrit dans le journal.
MAX_CHANGEMENTS = 5
# Fiches remises au manager de leur catégorie, par tour (deux appels de droits
# chacune, sans la limite des renommages).
MAX_REALIGNES = 10
# Après un 429, on laisse Discord tranquille : un renommage de catégorie est
# limité à 2 par 10 minutes, et _http a déjà réessayé plusieurs fois.
PAUSE_LIMITE_S = 600
TOUR_MIN_S = 540
_DITS: Dict[str, str] = {}
_RATES_DITS: Dict[str, float] = {}
REDIRE_RATE_S = 6 * 3600
_PAUSE: Dict[str, float] = {}
_VU_TOUR: Dict[str, float] = {}


class _Limite(Exception):
    """Discord a répondu 429 : la suite du tour attend le suivant."""


def _dire(sujet: str, texte: str) -> None:
    """Un état qui dure se dit UNE fois (sinon toutes les 10 minutes, et plus
    personne ne lit le journal) ; « » l'efface sans bruit, pour qu'une
    rechute se redise."""
    if _DITS.get(sujet, "") != texte:
        _DITS[sujet] = texte
        if texte:
            print(f"[managers] {texte}", flush=True)


def _uid(m: Dict[str, Any]) -> str:
    return str((m.get("user") or {}).get("id") or "")


def _managers_surs(gid: str):
    """(liste_fixe, rid, managers) — managers à None quand on ne SAIT pas.

    managers() rend [] sur une panne, et un balayage à moitié raté y passe
    pour une liste : c'est assez pour confier un ticket, pas pour décider
    qu'un manager est parti. Ici, le moindre doute rend None. Une liste sûre
    remplace aussi le cache d'une heure : le tour de rôle des nouveaux tickets
    ne sert plus un manager parti au-delà du tour suivant."""
    poses = _poses(gid)
    if poses:
        out = _membres_poses(gid, poses, strict=True)
        rid = ""
    else:
        rid = _role_manager_sur(gid)
        if rid is None:
            _dire(f"liste-detail:{gid}", f"{gid} : rôles illisibles")
            return False, "", None
        if not rid:
            return False, "", []
        out = _par_la_liste(gid, rid, strict=True)
        if out is None:
            out = _par_la_recherche(gid, rid, strict=True)
        out = _sans_boss(gid, out, strict=True) if out is not None else None
    if out is None:
        return bool(poses), rid, None
    out.sort(key=lambda m: _uid(m))
    if out:
        _CACHE[gid] = {"ts": time.time(), "v": list(out)}
    return bool(poses), rid, out


def _journaliser(lignes: List[Dict[str, Any]]) -> None:
    """Chaque geste, gardé sur disque : « pourquoi mon VA a changé de
    catégorie ? » doit avoir sa réponse après un redémarrage."""
    try:
        d = safe_json.load(JOURNAL_FICHIER, default={}) or {}
        if not isinstance(d, dict):
            d = {}
        d["journal"] = ((d.get("journal") or []) + lignes)[-300:]
        safe_json.write(JOURNAL_FICHIER, d)
    except Exception as e:
        print(f"[managers] journal non écrit : {type(e).__name__}: {e}", flush=True)


def _connus(gid: str) -> Optional[set]:
    """Les managers du dernier tour où tout était rangé, ou None (premier tour).

    « Arrivé » ne veut pas dire « sans catégorie » : un VA vérifié entre le
    changement de rôle et le tour suivant (au redémarrage, la boucle dort
    90 s) crée « Manager SPECTRUM » — Spectrum n'était alors plus un arrivé, et
    les VA de Vector partaient chez tout le monde au lieu de passer à lui.
    C'est la liste d'avant, gardée sur disque, qui dit qui vient d'arriver."""
    try:
        d = safe_json.load(JOURNAL_FICHIER, default={}) or {}
        v = ((d.get("connus") or {}) if isinstance(d, dict) else {}).get(str(gid))
        return set(str(x) for x in v) if isinstance(v, list) else None
    except Exception as e:
        print(f"[managers] liste d'avant illisible : {type(e).__name__}: {e}", flush=True)
        return None


def _retenir(gid: str, liste: List[Dict[str, Any]]) -> None:
    """Retient les managers d'un tour où plus aucun VA n'attend chez un parti.

    Pas avant : tant que les VA de Vector passent à Spectrum (5 gestes par
    tour), Spectrum doit rester l'arrivé d'un tour à l'autre."""
    ids = sorted(_uid(m) for m in liste)
    try:
        d = safe_json.load(JOURNAL_FICHIER, default={}) or {}
        if not isinstance(d, dict):
            d = {}
        if (d.get("connus") or {}).get(str(gid)) == ids:
            return
        d.setdefault("connus", {})[str(gid)] = ids
        safe_json.write(JOURNAL_FICHIER, d)
    except Exception as e:
        print(f"[managers] liste des managers non retenue : {type(e).__name__}: {e}",
              flush=True)


def _donner_ticket(gid: str, salon: Dict[str, Any], cle: str, m: Dict[str, Any],
                   fiches: Dict[str, Any], confies: Optional[List[Dict[str, str]]] = None) -> str:
    """Le ticket passe au manager m. Rend « » si c'est fait, sinon pourquoi.

    Les droits redeviennent ceux d'un ticket neuf (ouvrir_ticket) : le
    manager du VA nommé dans le salon. L'ancien perd SA ligne — celle que
    ouvrir_ticket avait posée (droit de gérer les messages), jamais celle du
    VA ni une autre ; le rôle Manager, lui, garde la sienne. La fiche n'est
    écrite qu'une fois Discord d'accord : un échec se reprend au tour suivant
    au lieu de laisser une fiche qui ment."""
    cid = str(salon.get("id"))
    mid = _uid(m)
    avant = str((fiches.get(cle) or {}).get("manager") or "")
    va = cle.split(":", 1)[1]
    lignes = {str(o.get("id")): o for o in (salon.get("permission_overwrites") or [])}
    if mid not in lignes:
        code, rep = _api("PUT", f"/channels/{cid}/permissions/{mid}",
                         json={"type": 1, "allow": str(MANAGER), "deny": "0"})
        if code == 429:
            raise _Limite(f"droits du salon {cid}")
        if code not in (200, 204):
            return f"droits refusés (HTTP {code}) {str(rep)[:80]}"
        salon.setdefault("permission_overwrites", []).append(
            {"id": mid, "type": 1, "allow": str(MANAGER), "deny": "0"})
    if avant == mid:
        # même manager (VA regroupé chez lui) : sa fiche dit déjà vrai, la
        # réécrire aurait laissé un « manager_avant » qui ment
        return ""
    o = lignes.get(avant) or {}
    membre = str(o.get("type", "1")) in ("1", "member")     # pas une ligne de rôle
    try:
        gere = bool(int(str(o.get("allow") or "0")) & GERER_MSG)
    except ValueError:
        gere = False
    if avant and avant not in (mid, va) and o and membre and gere:
        code, rep = _api("DELETE", f"/channels/{cid}/permissions/{avant}")
        if code == 429:
            raise _Limite(f"droits du salon {cid}")
        if code not in (200, 204, 404):
            return f"ancien manager non retiré (HTTP {code}) {str(rep)[:80]}"
        salon["permission_overwrites"] = [x for x in salon.get("permission_overwrites") or []
                                          if str(x.get("id")) != avant]
    with _VERROU:
        d = _etat()
        f = (d.setdefault("tickets", {})).get(cle)
        if not isinstance(f, dict):
            return "fiche disparue de tickets.json"
        f["manager"] = mid
        f["manager_avant"] = avant
        f["reassigne"] = int(time.time())
        _ecrire_etat(d)
    fiches[cle] = dict(f)
    if confies is not None and va != mid:
        # le nouveau manager en est prévenu dans son salon (_prevenir_managers)
        confies.append({"manager": mid, "va": va, "salon": cid, "avant": avant})
    # l'accueil épinglé nomme le manager : sans ça il gardait l'ancien
    # (steave0454 lisait « Roucham », son manager était MOMOBY). Un échec ici
    # ne défait pas la réaffectation : entretenir_accueils le reprend
    try:
        r = corriger_manager_accueil(cid, mid, str(f.get("accueil") or ""))
        if r not in ("fait", "deja"):
            print(f"[managers] {gid} : accueil de {va} pas mis à jour ({r})", flush=True)
    except Exception as e:                                   # noqa: BLE001
        print(f"[managers] {gid} : accueil de {va} : {type(e).__name__}: {e}", flush=True)
    return ""


def suivre_managers(gid: str) -> Dict[str, Any]:
    """Un tour : aligne les catégories « Manager X » sur les managers du jour.

    Rend le bilan : renommees, creees, deplaces, supprimees, realignes,
    reportes, rates, gardees, adoptes (tickets sans fiche, fiche refaite), et
    « ignore » (pourquoi rien n'a été fait)."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"renommees": [], "creees": [], "deplaces": [],
                             "supprimees": [], "realignes": [], "reportes": [],
                             "rates": [], "gardees": [], "adoptes": [], "confies": [],
                             "ignore": ""}
    journal: List[Dict[str, Any]] = []

    def noter(quoi: str, texte: str) -> None:
        bilan[quoi].append(texte)
        if quoi == "reportes":
            return                        # dit en une ligne à la fin du tour
        if quoi == "rates":
            # un refus qui dure (droit manquant…) se redirait toutes les 10 min
            if time.time() - _RATES_DITS.get(texte, 0) < REDIRE_RATE_S:
                return
            _RATES_DITS[texte] = time.time()
        journal.append({"quand": int(time.time()), "serveur": gid,
                        "quoi": quoi, "texte": texte})
        print(f"[managers] {gid} : {texte}", flush=True)

    def ignorer(raison: str, sujet: str) -> Dict[str, Any]:
        bilan["ignore"] = raison
        _dire(f"{sujet}:{gid}", f"{gid} : {raison}")
        return bilan

    cfg = _config()
    if cfg.get("managers_auto") is False:
        return ignorer("suivi des managers coupé (tickets_config.json : managers_auto)",
                       "coupe")
    if gid not in set(str(s) for s in (cfg.get("serveurs") or SERVEURS_TICKETS)):
        bilan["ignore"] = "hors périmètre des tickets"
        return bilan
    code, salons = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        return ignorer(f"salons illisibles (HTTP {code}) : rien touché", "salons")
    _dire(f"salons:{gid}", "")
    cats = [c for c in salons if c.get("type") == 4 and _cle_categorie(c.get("name"))]
    if not cats:
        # ce serveur ne range pas ses VA par manager : rien à suivre, et pas
        # 38 recherches de membres pour rien
        bilan["ignore"] = "aucune catégorie « Manager X » sur ce serveur"
        return bilan

    fixe, rid, liste = _managers_surs(gid)
    if liste is None:
        return ignorer("managers indéterminables (Discord muet ou liste incomplète) : "
                       "rien touché", "liste")
    if not liste:
        return ignorer("aucun manager trouvé : rien touché", "liste")
    _dire(f"liste:{gid}", "")
    _dire(f"liste-detail:{gid}", "")

    try:
        return _suivre(gid, cfg, salons, cats, fixe, rid, liste, bilan, noter, ignorer)
    except _Limite as e:
        _PAUSE[gid] = time.time() + PAUSE_LIMITE_S
        noter("rates", f"Discord limite le débit ({e}) : la suite attend le prochain tour")
        return bilan
    finally:
        if bilan["reportes"]:
            print(f"[managers] {gid} : {len(bilan['reportes'])} geste(s) reporté(s) "
                  f"au prochain tour : " + " · ".join(bilan["reportes"][:8]), flush=True)
        if bilan["confies"]:
            _prevenir_managers(gid, bilan["confies"], noter)
        if journal:
            _journaliser(journal)


def _prevenir_managers(gid: str, confies: List[Dict[str, str]], noter) -> None:
    """Le manager qui reçoit des VA le lit dans son salon perso (salons_perso :
    chaque manager en a un) — lui seul est mentionné, pas les VA. Sans salon,
    c'est dit au journal. Ne lève jamais : le tour est déjà fait."""
    par: Dict[str, List[Dict[str, str]]] = {}
    for x in confies:
        par.setdefault(str(x.get("manager") or ""), []).append(x)
    for mid, xs in par.items():
        try:
            salon = ticket_de(gid, mid)
            if not mid or not salon:
                noter("rates", f"{len(xs)} VA confié(s) à {mid or '?'} : pas de salon où le prévenir")
                continue
            n = len(xs)
            lignes = [f"<@{x['va']}> · <#{x['salon']}>"
                      + (f" · avant <@{x['avant']}>" if x.get("avant") else "") for x in xs]
            code, rep = _api("POST", f"/channels/{salon}/messages", json={
                "content": f"<@{mid}>", "allowed_mentions": {"users": [mid]},
                "embeds": [{"title": f"📥 {n} VA te {'sont confiés' if n > 1 else 'est confié'}",
                            "color": 0x3B82F6, "description": "\n".join(lignes)[:4000]}]})
            if code != 200:
                noter("rates", f"{mid} pas prévenu de ses {n} VA (HTTP {code}) {str(rep)[:80]}")
        except Exception as e:                               # noqa: BLE001
            noter("rates", f"{mid} pas prévenu : {type(e).__name__}: {e}")


def _suivre(gid, cfg, salons, cats, fixe, rid, liste, bilan, noter, ignorer):
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict)}
    salon_fiche = {str(f.get("salon")): k for k, f in fiches.items() if f.get("salon")}

    def enfants(cat_id: str) -> List[Dict[str, Any]]:
        return sorted((c for c in salons if str(c.get("parent_id") or "") == str(cat_id)),
                      key=_rang)

    def suivis(cat_id: str) -> List[Dict[str, Any]]:
        return [c for c in enfants(cat_id) if str(c.get("id")) in salon_fiche]

    def candidats(cat: Dict[str, Any]) -> set:
        """Les managers que les fiches donnent aux VA de cette catégorie."""
        return {str(fiches[salon_fiche[str(c["id"])]].get("manager") or "")
                for c in suivis(str(cat["id"]))} - {""}

    def a_nous(c: Dict[str, Any]) -> bool:
        """Au format exact des tickets, ou des VA dedans. Une catégorie qui
        dit « Manager » sans être l'une des nôtres (« 🛡️┤ Manager STAFF ├🛡️ »,
        salons d'équipe) ne doit être ni renommée ni supprimée."""
        n = str(c.get("name") or "")
        return ((n.startswith(f"🔵{BARRE} Manager ") and n.endswith(" ├🔵"))
                or bool(suivis(str(c["id"]))))

    def analyser():
        noms: Dict[str, List[Dict[str, Any]]] = {}
        for m in liste:
            noms.setdefault(_nom_court(m), []).append(m)
        prises = {_cle_categorie(c.get("name")) for c in cats}
        orphelines = []
        for c in sorted(cats, key=_rang):
            if _cle_categorie(c.get("name")) in noms:
                continue
            if a_nous(c):
                orphelines.append(c)
            else:
                _dire(f"etrangere:{gid}:{c.get('id')}",
                      f"{gid} : « {c.get('name')} » ignorée — ni au format des tickets "
                      "ni de VA dedans")
        nouveaux = [m for m in liste if _nom_court(m) not in prises]
        return noms, orphelines, nouveaux

    noms, orphelines, nouveaux = analyser()

    # Un manager porte encore le rôle mais la recherche l'a manqué ? Les fiches
    # des VA de sa catégorie le nomment : on le vérifie par son identifiant
    # AVANT de le croire parti. Une liste fixe, elle, fait foi telle quelle.
    if orphelines and not fixe:
        connus = {_uid(m) for m in liste}
        retrouves = False
        for o in orphelines:
            for mid in sorted(candidats(o) - connus):
                code, m = _api("GET", f"/guilds/{gid}/members/{mid}")
                if code == 200 and isinstance(m, dict):
                    if rid in (m.get("roles") or []) and _sans_boss(gid, [m]):
                        _dire(f"manque:{gid}:{mid}", f"{gid} : {mid} porte le rôle Manager "
                                                     "mais la recherche l'avait manqué — gardé")
                        liste.append(m)
                        connus.add(mid)
                        retrouves = True
                elif code != 404:
                    return ignorer(f"manager {mid} de « {o.get('name')} » illisible "
                                   f"(HTTP {code}) : rien touché", "verif")
        if retrouves:
            liste.sort(key=lambda m: _uid(m))
            _CACHE[gid] = {"ts": time.time(), "v": list(liste)}
            noms, orphelines, nouveaux = analyser()
    _dire(f"verif:{gid}", "")

    doubles = {n: ms for n, ms in noms.items() if len(ms) > 1}
    if doubles:
        # Deux managers, un seul nom de catégorie : à qui iraient les VA ? On
        # ne devine pas — un surnom qui les distingue débloque tout.
        txt = " ; ".join(f"{n} ({', '.join(_uid(m) for m in ms)})"
                         for n, ms in sorted(doubles.items()))
        return ignorer(f"deux managers au même nom : {txt} — rien touché", "doubles")
    _dire(f"doubles:{gid}", "")
    unique = {n: ms[0] for n, ms in noms.items()}

    # Les paires parti -> arrivé. D'abord par la personne : une catégorie dont
    # les fiches nomment l'arrivé est la sienne (il a changé de surnom). Puis
    # dans l'ordre : catégories par position, managers par identifiant.
    paires = []                           # (catégorie, arrivé, suite)
    restent_o, restent_n = list(orphelines), list(nouveaux)

    def apparier(o: Dict[str, Any], n: Dict[str, Any]) -> None:
        """L'arrivé reprend la catégorie du parti ET ses suites (« … 2 ») :
        sans ça la « 2 » partait à un autre arrivé, ou ses VA un par un au
        tour de rôle pendant que la première était simplement renommée."""
        cle = _cle_categorie(o.get("name"))
        groupe = sorted((x for x in restent_o if _cle_categorie(x.get("name")) == cle),
                        key=_rang)
        restent_n.remove(n)
        for k, x in enumerate(groupe, start=1):
            restent_o.remove(x)
            paires.append((x, n, k))

    for o in list(restent_o):
        if o not in restent_o:
            continue                      # déjà partie avec la première
        c = candidats(o)
        n = next((m for m in restent_n if _uid(m) in c), None)
        if n is not None:
            apparier(o, n)
    while restent_o and restent_n:
        apparier(restent_o[0], restent_n[0])

    # Un arrivé qui a DÉJÀ sa catégorie (un ticket l'a créée avant ce tour) :
    # pas de renommage possible, mais les VA du parti passent quand même à
    # lui — déplacés dans sa catégorie — au lieu d'aller au tour de rôle.
    deja_vus = _connus(gid)
    prises = {_cle_categorie(c.get("name")) for c in cats}
    arrives = [m for m in liste if deja_vus is not None and _uid(m) not in deja_vus
               and _nom_court(m) in prises]
    releve: Dict[str, Dict[str, Any]] = {}
    releve_de: Dict[str, Dict[str, Any]] = {}     # par parti : ses suites suivent
    for o in restent_o:
        if not suivis(str(o["id"])):
            continue
        cle_o = _cle_categorie(o.get("name"))
        if cle_o not in releve_de:
            if not arrives:
                continue
            releve_de[cle_o] = arrives.pop(0)
        releve[str(o["id"])] = releve_de[cle_o]

    reste = int(cfg.get("managers_auto_max") or MAX_CHANGEMENTS)

    def ajouter_categorie(m: Dict[str, Any]) -> str:
        """Sa catégorie, ou sa suite s'il en a déjà (toutes pleines)."""
        with _VERROU_CATEGORIES:
            vue = cats
            if _categories_de(cats, m):
                # Un ticket ouvert pendant ce tour (_categorie_pour, autre
                # fil) a pu créer la suite : la liste du début du tour ne la
                # connaît pas, et le suivi en créait une seconde du même nom.
                code_l, frais = _api("GET", f"/guilds/{gid}/channels")
                if code_l == 200 and isinstance(frais, list):
                    libre = _categorie_libre(frais, m)
                    if libre:
                        if all(str(x.get("id")) != libre for x in cats):
                            c = next(x for x in frais if str(x.get("id")) == libre)
                            salons.append(c)
                            cats.append(c)
                        return libre
                    vue = frais
            siennes = _categories_de(vue, m)
            suite = _suite_libre(vue, m)
            sous = (next((c for c in vue if str(c.get("id")) == siennes[-1]), None)
                    if siennes else None)
            nom = nom_categorie(m, suite)
            code, cid = _creer_categorie(gid, m, rid if rid else None, suite=suite, sous=sous)
        if code == 429:
            raise _Limite(f"création de « {nom} »")
        if not cid:
            noter("rates", f"« {nom} » non créée (HTTP {code})")
            return ""
        c = {"id": cid, "type": 4, "name": nom,
             "position": sous.get("position", 10 ** 6) if sous else 10 ** 6}
        salons.append(c)
        cats.append(c)
        noter("creees", f"« {c['name']} » créée pour {_uid(m)}")
        return cid

    # 1. parti + arrivé : on renomme, les VA restent dedans. Les catégories
    #    d'un même parti (« X », « X 2 ») d'un bloc ou pas du tout : la
    #    première renommée seule (budget du tour épuisé, ou l'inverse : elle
    #    refusée et la « 2 » renommée), l'arrivé n'était plus « nouveau » au
    #    tour suivant, et le reste n'était jamais repris.
    #    LIMITE CONNUE : la première renommée, puis la « 2 » refusée par
    #    Discord (5xx, 429, redémarrage entre les deux) — la « 2 » reste au nom
    #    du parti et ses VA suivent le chemin d'une catégorie orpheline (la
    #    relève, sinon le moins de VA), un par un. Personne n'est perdu, mais
    #    ce peut être un autre arrivé. Une reprise déduite des fiches
    #    (manager_avant) a été essayée puis retirée : elle renommait aussi une
    #    « Manager 1392… » (surnom illisible) et la suite d'un manager
    #    toujours là. Pour la faire bien : noter {parti: arrivé} au journal
    #    AVANT le premier renommage du groupe, et ne reprendre que ces paires.
    budget = reste
    tailles: Dict[str, int] = {}
    for _o, m, _k in paires:
        tailles[_uid(m)] = tailles.get(_uid(m), 0) + 1
    attend: set = set()                   # arrivés dont le groupe attend le tour suivant
    for o, m, k in paires:
        avant, voulu = str(o.get("name")), nom_categorie(m, k)
        if k == 1 and reste < min(tailles[_uid(m)], budget):
            attend.add(_uid(m))
        if reste <= 0 or _uid(m) in attend:
            noter("reportes", f"renommer « {avant} » en « {voulu} »")
            continue
        code, rep = _api("PATCH", f"/channels/{o['id']}", json={"name": voulu})
        if code == 429:
            raise _Limite(f"renommage de « {avant} »")
        if code != 200:
            noter("rates", f"renommage de « {avant} » refusé (HTTP {code}) {str(rep)[:80]}")
            if k == 1:
                attend.add(_uid(m))       # ses suites attendent avec elle
            continue
        o["name"] = voulu
        reste -= 1
        noter("renommees", f"« {avant} » → « {voulu} » : ses {len(suivis(str(o['id'])))} "
                           f"VA passent à {_uid(m)}")

    # 2. arrivé sans catégorie à reprendre : la sienne, vide
    for m in restent_n:
        if reste <= 0:
            noter("reportes", f"créer « {nom_categorie(m)} »")
            continue
        if ajouter_categorie(m):
            reste -= 1

    # 3. parti sans catégorie à reprendre : chaque VA s'en va, puis la
    #    catégorie vide. Où il va, dans cet ordre :
    #    a. son manager (sa fiche) est toujours là, avec SA catégorie : chez
    #       lui. Sans ça (revue du 13/10) : Yazid devient « Zed », le
    #       renommage prend un 429, un ticket ouvert pendant la pause crée
    #       « Manager ZED » — et au tour suivant les VA de Yazid, toujours
    #       manager, partaient chez Moan et Spectrum ;
    #    b. un arrivé qui avait déjà sa catégorie relève ce parti : chez lui ;
    #    c. sinon le manager qui a le moins de VA sur ce serveur (propriétaire,
    #       31/10/2026 ; avant : le tour de rôle, qui laissait Zayno à 9 VA et
    #       John à 24 sur Twitter). À égalité, le plus petit identifiant.
    cibles = list(liste)
    par_uid = {_uid(m): m for m in liste}

    def charge(m: Dict[str, Any]) -> int:
        """Ses VA : les tickets suivis de SES catégories (ses suites comprises),
        son propre salon à part."""
        return len([c for cat in _categories_de(cats, m) for c in suivis(cat)
                    if salon_fiche[str(c["id"])] != f"{gid}:{_uid(m)}"])

    def nom_de(cid: str, m: Dict[str, Any]) -> str:
        return next((str(c.get("name")) for c in cats if str(c.get("id")) == str(cid)),
                    nom_categorie(m))
    for o in restent_o:
        oid = str(o["id"])
        for c in suivis(oid):
            if reste <= 0:
                noter("reportes", f"déplacer « {c.get('name')} » hors de « {o.get('name')} »")
                continue
            cle = salon_fiche[str(c["id"])]
            m = par_uid.get(str(fiches[cle].get("manager") or ""))
            if m is not None:
                siennes = _categories_de(cats, m)
                if not siennes or oid in siennes:
                    # sa catégorie est à créer (reportée, ou refusée) : on
                    # attend qu'elle existe plutôt que de le confier à un autre
                    noter("reportes", f"« {c.get('name')} » attend « {nom_categorie(m)} »")
                    continue
                pourquoi = "son manager, sous son nom du jour"
            elif oid in releve:
                m = releve[oid]
                pourquoi = "l'arrivé qui relève ce manager"
            else:
                m = min(cibles, key=lambda x: (charge(x), _uid(x)))
                pourquoi = f"le moins de VA ({charge(m)})"
            # celle de ses catégories qui a de la place ; toutes pleines (ou
            # aucune) : la suivante est créée ici
            dest = _categorie_libre(salons, m)
            if not dest:
                if reste < 2:
                    noter("reportes", f"créer « {nom_categorie(m, _suite_libre(cats, m))} » "
                                      f"puis y déplacer « {c.get('name')} »")
                    continue
                dest = ajouter_categorie(m)
                if not dest:
                    continue
                reste -= 1
            # parent seul, sans lock_permissions : le salon garde SES droits,
            # comme un ticket neuf (ouvrir_ticket ne les synchronise pas sur
            # la catégorie) ; _donner_ticket y change ensuite le manager
            code, rep = _api("PATCH", f"/channels/{c['id']}", json={"parent_id": dest})
            if code == 429:
                raise _Limite(f"déplacement de « {c.get('name')} »")
            if code != 200:
                noter("rates", f"« {c.get('name')} » non déplacé (HTTP {code}) {str(rep)[:80]}")
                continue
            c["parent_id"] = dest
            reste -= 1
            noter("deplaces", f"« {c.get('name')} » : « {o.get('name')} » → "
                              f"« {nom_de(dest, m)} » ({pourquoi})")
            pb = _donner_ticket(gid, c, cle, m, fiches, bilan["confies"])
            if pb:
                noter("rates", f"« {c.get('name')} » déplacé, mais {pb} — repris au prochain tour")

        restants = enfants(oid)
        if restants:
            if not suivis(oid):
                # des salons que tickets.json ne connaît pas : on ne devine
                # pas à qui ils vont, la catégorie reste et on le dit
                txt = ", ".join(str(c.get("name")) for c in restants[:6])
                _dire(f"gardee:{gid}:{oid}",
                      f"{gid} : « {o.get('name')} » gardée — {len(restants)} salon(s) "
                      f"hors tickets dedans ({txt}) : à ranger à la main")
                bilan["gardees"].append(str(o.get("name")))
            continue
        # Vide : gardée, jamais supprimée (31/10/2026, « on n'efface jamais
        # rien » ; avant, elle était supprimée). Le prochain manager qui
        # arrive la reprend, renommée à son nom (étape 1).
        _dire(f"gardee:{gid}:{oid}", f"{gid} : « {o.get('name')} » vide, gardée")
        bilan["gardees"].append(str(o.get("name")))

    def _gere(o: Dict[str, Any]) -> bool:
        """La ligne d'un manager : « gérer les messages » (MANAGER), pas un VA."""
        try:
            return bool(int(str(o.get("allow") or "0")) & GERER_MSG)
        except ValueError:
            return False

    # 3 bis. un ticket que tickets.json ne connaît pas, rangé chez un manager
    #    du jour : sa fiche est refaite d'après ses droits, puis l'étape 4 le
    #    traite comme les autres. Constaté le 13/10/2026 sur Va Twitter : deux
    #    des trois tickets de « Manager SPECTRUM » (repris de Vector) n'avaient
    #    pas de fiche — Vector y gardait sa ligne, Spectrum n'y avait pas la
    #    sienne, et rien ne le disait. On ne devine rien : un salon au nom d'un
    #    ticket, UN SEUL membre aux droits d'un VA (sans « gérer les
    #    messages »), et ce membre sans autre ticket connu. Sinon, dit et laissé.
    for cat in sorted(cats, key=_rang):
        if not unique.get(_cle_categorie(cat.get("name"))):
            continue
        for c in enfants(str(cat["id"])):
            cid = str(c.get("id"))
            if (cid in salon_fiche or c.get("type", 0) != 0
                    or f"-va-{AROBASE}" not in str(c.get("name") or "")):
                continue
            membres = [o for o in (c.get("permission_overwrites") or [])
                       if str(o.get("type", "1")) in ("1", "member")]
            vas = [str(o.get("id")) for o in membres if not _gere(o)]
            chefs = [str(o.get("id")) for o in membres if _gere(o)]
            if len(vas) != 1:
                _dire(f"sansfiche:{gid}:{cid}",
                      f"{gid} : « {c.get('name')} » sans fiche dans tickets.json et "
                      f"{len(vas)} membre(s) aux droits d'un VA : à ranger à la main")
                continue
            cle = f"{gid}:{vas[0]}"
            with _VERROU:
                d = _etat()
                tk = d.setdefault("tickets", {})
                f = tk.get(cle) if isinstance(tk.get(cle), dict) else {}
                if f.get("salon") and str(f.get("salon")) != cid:
                    _dire(f"sansfiche:{gid}:{cid}",
                          f"{gid} : « {c.get('name')} » sans fiche, mais {vas[0]} a déjà "
                          f"le ticket {f.get('salon')} : à ranger à la main")
                    continue
                # l'ancien manager : la ligne « gérer les messages » que
                # ouvrir_ticket avait posée, s'il n'y en a qu'une ; l'étape 4
                # la retire en donnant le ticket au manager de la catégorie
                f = dict(f, salon=cid, manager=chefs[0] if len(chefs) == 1 else "",
                         adopte=int(time.time()))
                tk[cle] = f
                _ecrire_etat(d)
            _dire(f"sansfiche:{gid}:{cid}", "")
            fiches[cle] = dict(f)
            salon_fiche[cid] = cle
            noter("adoptes", f"« {c.get('name')} » : fiche refaite pour {vas[0]} "
                             f"(manager d'avant : {f['manager'] or 'aucun'})")

    # 4. chaque VA rangé chez un manager a ce manager dans sa fiche et ses droits
    reste_r = int(cfg.get("managers_auto_realignes") or MAX_REALIGNES)
    for cat in sorted(cats, key=_rang):
        m = unique.get(_cle_categorie(cat.get("name")))
        if not m:
            continue
        for c in suivis(str(cat["id"])):
            cle = salon_fiche[str(c["id"])]
            if str(fiches[cle].get("manager") or "") == _uid(m):
                continue
            if reste_r <= 0:
                noter("reportes", f"fiche de « {c.get('name')} » → {_uid(m)}")
                continue
            avant = str(fiches[cle].get("manager") or "") or "personne"
            pb = _donner_ticket(gid, c, cle, m, fiches, bilan["confies"])
            reste_r -= 1
            if pb:
                noter("rates", f"« {c.get('name')} » : {pb}")
            else:
                noter("realignes", f"« {c.get('name')} » : manager {avant} → {_uid(m)} "
                                   f"(catégorie « {cat.get('name')} »)")

    # 5. plus un VA chez un parti : cette liste devient « celle d'avant » du
    #    prochain changement de rôle (voir _connus)
    _n, orph_fin, _a = analyser()
    if not any(suivis(str(o["id"])) for o in orph_fin):
        _retenir(gid, liste)
    return bilan


#: Au plus tant de tickets ouverts par passage pour des Vérifiés posés à la
#: main : une erreur de rôle sur cinquante membres ne doit pas ouvrir
#: cinquante salons d'un coup — le reste attend le passage suivant.
MAX_TICKETS_VERIFIES = 5


def _fichier_verifies() -> Path:
    # relu à chaque appel : les tests déplacent ETAT_FICHIER
    return ETAT_FICHIER.parent / "verifies_connus.json"


def ouvrir_tickets_verifies(gid: str) -> Dict[str, Any]:
    """Un ticket pour chaque NOUVEAU Vérifié du serveur, même posé à la main.

    Propriétaire, 13/10/2026 : « quand je mets quelqu'un en Vérifié, ça doit
    lui ouvrir un ticket automatiquement ». Jusque-là, seul le parcours de
    vérification du bot ouvrait le salon (verif_discord._ouvrir) : un rôle posé
    à la main dans Discord ne donnait rien. Bowser et Luigi ne reçoivent pas
    les événements de Discord : la liste des Vérifiés est relue à chaque tour.

    « Nouveau » : absent de la liste du passage précédent. Au tout premier
    passage, les Vérifiés déjà là sont NOTÉS, pas servis — sans ça, chaque
    ancien membre aurait reçu un ticket d'un coup. Un staff (Manager, Helper)
    n'en reçoit pas. Un Vérifié qui a déjà son ticket n'en reçoit pas un
    second (ouvrir_ticket le rend tel quel). Liste illisible : rien n'est
    touché, et c'est dit."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"ouverts": [], "deja": [], "staff": [], "rates": [], "ignore": ""}
    try:
        from verif_discord import serveur
        cfg = serveur(gid)
    except Exception:                                        # noqa: BLE001
        cfg = None
    rid = str((cfg or {}).get("role_verifie") or "")
    if not cfg or not rid:
        bilan["ignore"] = "pas de rôle Vérifié connu"
        return bilan
    membres = _par_la_liste(gid, rid, strict=True)
    if membres is None:
        bilan["ignore"] = "liste des membres illisible"
        _dire(f"verifies:{gid}", f"{gid} : liste des Vérifiés illisible — pas de ticket "
                                  "automatique ce tour-ci")
        return bilan
    _dire(f"verifies:{gid}", "")
    actuels = {str((m.get("user") or {}).get("id")): m for m in membres
               if not (m.get("user") or {}).get("bot") and (m.get("user") or {}).get("id")}
    with _VERROU:
        tout = safe_json.load(_fichier_verifies(), default={}) or {}
    if not isinstance(tout, dict):
        tout = {}
    if gid not in tout:
        tout[gid] = sorted(actuels)
        safe_json.write(_fichier_verifies(), tout)
        print(f"[ticket] {gid} : {len(actuels)} Vérifié(s) déjà là, notés — les "
              "suivants auront leur ticket tout seuls", flush=True)
        bilan["ignore"] = "premier passage : liste notée"
        return bilan
    connus = set(str(x) for x in tout.get(gid) or [])
    staff = {str(r) for r in (cfg.get("role_manager"), role_helper(gid)) if r}
    traites = set()
    for uid in sorted(set(actuels) - connus):
        m = actuels[uid]
        if staff & set(str(r) for r in (m.get("roles") or [])):
            bilan["staff"].append(uid)
            traites.add(uid)
            continue
        if len(bilan["ouverts"]) >= MAX_TICKETS_VERIFIES:
            break                          # la suite au passage suivant
        fiche = (_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}
        avait = str(fiche.get("salon") or "")
        salon = ouvrir_ticket(uid, cfg)
        if not salon:
            bilan["rates"].append(uid)     # retenté au passage suivant
            continue
        traites.add(uid)
        (bilan["deja"] if salon == avait else bilan["ouverts"]).append(uid)
    # ceux qui ne sont plus Vérifiés sortent de la liste : reposé plus tard, le
    # rôle leur rouvrira (ou leur rendra) leur salon
    tout[gid] = sorted((connus & set(actuels)) | traites)
    safe_json.write(_fichier_verifies(), tout)
    if bilan["ouverts"] or bilan["rates"]:
        print(f"[ticket] {gid} : Vérifiés posés à la main : {bilan}", flush=True)
    return bilan


def suivre_partout() -> Dict[str, Any]:
    """Un tour sur chaque serveur à tickets, chacun sous SON bot.

    Ne lève jamais : l'appelant est la boucle du podium, qu'une erreur ici ne
    doit pas arrêter."""
    out: Dict[str, Any] = {}
    try:
        from verif_discord import sur_serveur
        permis = sorted(set(str(s) for s in (_config().get("serveurs") or SERVEURS_TICKETS)))
    except Exception as e:
        _dire("partout", f"suivi des managers indisponible : {type(e).__name__}: {e}")
        return out
    for gid in permis:
        maintenant = time.time()
        if maintenant < _PAUSE.get(gid, 0):
            continue
        if maintenant - _VU_TOUR.get(gid, 0) < TOUR_MIN_S:
            continue
        _VU_TOUR[gid] = maintenant
        try:
            with sur_serveur(gid):
                # rangé par model : les catégories « Manager X » n'y existent
                # pas, et le suivi prendrait celles des models pour des
                # orphelines à vider
                out[gid] = ({"saute": "rangé par model"} if gid in RANGE_PAR_MODEL
                            else suivre_managers(gid))
        except Exception as e:
            print(f"[managers] {gid} : {type(e).__name__}: {e}", flush=True)
        # À part : un Helper sans ses salons ne doit pas attendre qu'un tour
        # des managers réussisse, ni le faire échouer.
        try:
            with sur_serveur(gid):
                aligner_helper(gid)
        except Exception as e:
            print(f"[helper] {gid} : {type(e).__name__}: {e}", flush=True)
        # Un Vérifié posé à la main reçoit son ticket, comme au bout du parcours
        try:
            with sur_serveur(gid):
                ouvrir_tickets_verifies(gid)
        except Exception as e:
            print(f"[ticket] {gid} : Vérifiés : {type(e).__name__}: {e}", flush=True)
        # Chacun son salon, staff et anciens Vérifiés compris (31/10/2026)
        try:
            import salons_perso
            with sur_serveur(gid):
                salons_perso.reparer_salons(gid)
        except Exception as e:
            print(f"[salons] {gid} : {type(e).__name__}: {e}", flush=True)
        # une fois l'heure : qui est parti, qui est revenu
        if maintenant - _DEPARTS_VU.get(gid, 0) >= DEPARTS_S:
            _DEPARTS_VU[gid] = maintenant
            try:
                with sur_serveur(gid):
                    suivre_departs(gid)
            except Exception as e:
                print(f"[ticket] {gid} : départs : {type(e).__name__}: {e}", flush=True)
        # une fois par jour : salons supprimés, manager et épingle des accueils
        if maintenant - _ENTRETIEN_VU.get(gid, 0) >= ENTRETIEN_S:
            _ENTRETIEN_VU[gid] = maintenant
            try:
                with sur_serveur(gid):
                    entretenir_accueils(gid)
            except Exception as e:
                print(f"[ticket] {gid} : accueils : {type(e).__name__}: {e}", flush=True)
        _synchro_liens(gid, sur_serveur)
        # Twitter et TRUST INSTAGRAM : pastilles et tri sans la synchro des liens
        _couleurs_et_tri(gid, sur_serveur)
        _couper_seren(gid)
        # 🧪 / 🌱 / ⭐ posés à la main dans Discord : la fiche et le menu suivent
        if gid in NIVEAUX_ICI:
            try:
                with sur_serveur(gid):
                    synchroniser_niveaux(gid)
            except Exception as e:
                print(f"[ticket] {gid} : niveaux : {type(e).__name__}: {e}", flush=True)
        # une fois l'heure, le menu en bas de chaque ticket — en fond : plus
        # de soixante tickets espacés d'une seconde arrêteraient le podium
        if gid in MENUS_HEURE_ICI and maintenant - _MENUS_VU.get(gid, 0) >= MENUS_HEURE_S:
            _MENUS_VU[gid] = maintenant
            with sur_serveur(gid):
                _en_fond(lambda g=gid: ramener_menus(g))
        # Agency VA INSTAGRAM : arrivées, départs et parrainage ne passent
        # plus ici mais par le fil d'agency_accueil, chaque minute — le
        # parrain se lit à la différence d'usage des invitations, et dix
        # minutes entre deux relevés mélangeaient les arrivées.
    # Va IG n'a pas de tickets ici (bot principal), mais ses VA partis gardaient
    # leurs liens en service : coupés une fois l'heure (liens_fr.couper_partis)
    if time.time() - _DEPARTS_VU.get("va_ig", 0) >= DEPARTS_S:
        _DEPARTS_VU["va_ig"] = time.time()
        try:
            import liens_fr
            liens_fr.couper_partis()
        except Exception as e:
            print(f"[liens_fr] VA partis de Va IG : {type(e).__name__}: {e}", flush=True)
    return out


# Les liens GetMySocial suivent les catégories (liens_va.synchroniser) : pour
# Twitter, la boucle du podium s'en charge (web_upload._sync_liens_va) ; Threads
# n'y passe pas (podium seul), alors c'est ici, juste après le rangement des VA
# qu'elle doit suivre. Pas les deux pour un même serveur : l'outil GetMySocial
# est limité en débit.
SYNCHRO_LIENS_ICI = {"1498948161039896586"}      # YouLab THREADS
SYNCHRO_LIENS_S = 1800
_SYNCHRO_VUE: Dict[str, float] = {}
_SEREN_VUE: Dict[str, float] = {}


def _couper_seren(gid: str) -> None:
    """Seren en pause (liens_va.SEREN_EN_PAUSE, 21/10/2026) : les 50/50 encore
    allumés de Twitter ET de Threads s'éteignent, toutes les 30 minutes. Pas
    dans _synchro_liens : Twitter n'y passe pas (web_upload._sync_liens_va, que
    des patchs du VPS réécrivent). En fond : une liste de liens et quelques
    appels par lien ne doivent pas retenir le tour des tickets."""
    try:
        import liens_va
        if str(gid) not in liens_va.SERVEURS:
            return
        en_pause = bool(getattr(liens_va, "SEREN_EN_PAUSE", False))
    except Exception:                                        # noqa: BLE001
        return
    if time.time() - _SEREN_VUE.get(gid, 0) < SYNCHRO_LIENS_S:
        return
    _SEREN_VUE[gid] = time.time()

    def _fond():
        if not en_pause:
            # Pause levée (24/10/2026) : les fiches coupées repassent « à
            # poser » ; reprendre_variantes (boucle du podium) refait leur
            # 50/50 vers leur tracking Seren d'avant. Rien à faire une fois
            # toutes reprises. Occupé (une reprise tourne) : au tour suivant.
            try:
                r = liens_va.remettre_seren(gid)
                if r.get("a_reposer") or r.get("occupe"):
                    _SEREN_VUE[gid] = 0 if r.get("occupe") else _SEREN_VUE[gid]
                    print(f"[lien] Seren revient {gid} : {r}", flush=True)
            except Exception as e:                           # noqa: BLE001
                print(f"[lien] Seren revient {gid} : {type(e).__name__}: {e}", flush=True)
            return
        try:
            b = liens_va.couper_seren(gid)
            if b.get("coupes") or b.get("rates"):
                print(f"[lien] Seren en pause {gid} : {len(b['coupes'])} 50/50 éteint(s) "
                      f"{b['coupes'][:40]}, ratés {b['rates'][:5]}", flush=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[lien] Seren en pause {gid} : {type(e).__name__}: {e}", flush=True)
    threading.Thread(target=_fond, daemon=True).start()


def _synchro_liens(gid: str, sur_serveur) -> None:
    if gid not in SYNCHRO_LIENS_ICI:
        return
    if time.time() - _SYNCHRO_VUE.get(gid, 0) < SYNCHRO_LIENS_S:
        return
    _SYNCHRO_VUE[gid] = time.time()
    try:
        import liens_va
        with sur_serveur(gid):
            numeroter_salons(gid)
            trier_salons(gid)
            redessiner_boutons(gid)
            b = liens_va.synchroniser(gid)
        if any(b.get(k) for k in ("groupes_crees", "deplaces", "rates", "groupes_supprimes",
                                  "sortis")):
            print(f"[lien] synchro {gid} : {b}", flush=True)
        # Threads a ses trackings par VA depuis le 15/10/2026 : les liens d'avant
        # reçoivent les leurs (Emy, puis Seren et le 50/50), en fond comme sur
        # Twitter (web_upload._sync_liens_va)
        if liens_va.espace(gid).get("variante") and liens_va.en_attente(gid):
            def _variantes():
                try:
                    bv = liens_va.reprendre_variantes(gid)
                    if bv.get("poses") or bv.get("rates") or bv.get("a_verifier"):
                        print(f"[lien] 50/50 {gid} : {len(bv['poses'])} pose(s), rates "
                              f"{bv['rates'][:5]}, a verifier {bv['a_verifier'][:5]}", flush=True)
                except Exception as e:                       # noqa: BLE001
                    print(f"[lien] 50/50 {gid} : {type(e).__name__}: {e}", flush=True)
            threading.Thread(target=_variantes, daemon=True).start()
    except Exception as e:
        print(f"[lien] synchro {gid} : {type(e).__name__}: {e}", flush=True)


# Pastilles et tri des salons sur Twitter et TRUST INSTAGRAM (31/10/2026,
# propriétaire : « on avait parlé d'un côté couleur pour savoir si les mecs
# bossent ou pas », « mets en avant qui bosse et ceux qui font le plus de
# subs »). Pas par _synchro_liens : elle refait aussi liens_va.synchroniser,
# que la boucle du podium (web_upload._sync_liens_va) fait déjà pour eux —
# deux fois l'outil GetMySocial, limité en débit. Leur chrono à eux, au même
# rythme (SYNCHRO_LIENS_S) ; une lecture GetMySocial par passage et par serveur.
_COULEURS_VUE: Dict[str, float] = {}


def _couleurs_et_tri(gid: str, sur_serveur) -> None:
    gid = str(gid)
    if gid in SYNCHRO_LIENS_ICI or gid not in (COULEUR_DANS_SALON | TRI_SALONS):
        return                         # Threads garde son chemin (_synchro_liens)
    if time.time() - _COULEURS_VUE.get(gid, 0) < SYNCHRO_LIENS_S:
        return
    _COULEURS_VUE[gid] = time.time()
    # chacun son try : dans _synchro_liens, une panne des pastilles privait
    # aussi le serveur de son tri pendant 30 minutes
    try:
        with sur_serveur(gid):
            numeroter_salons(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] {gid} : couleurs/tri : pastilles : {type(e).__name__}: {e}", flush=True)
    try:
        with sur_serveur(gid):
            trier_salons(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] {gid} : couleurs/tri : ordre : {type(e).__name__}: {e}", flush=True)


# Les accueils ouverts AVANT que Threads ait ses liens (13/10/2026) n'ont pas
# « Créer son lien » : boutons_va ne le mettait pas hors de Twitter. Sans ce
# rattrapage, ces VA restaient sans bouton pour toujours. Une fois par accueil
# (« boutons » dans la fiche), pas à chaque tour.
# 3 (15/10/2026) : « 📈 Mes subs » rejoint la rangée sur Twitter et Threads
# (bouton posé par un patch local du VPS, 99-z-tickets-subs-total) : les
# accueils déjà postés sont redessinés une fois pour le montrer.
# 4 (21/10/2026) : « 📈 Mes subs » devient « 📈 Mes stats » sur Threads
# (_avec_mes_stats) : ses accueils déjà postés sont redessinés une fois.
# 5 (21/10/2026) : sur Twitter aussi.
# 6 (23/10/2026) : « 📱 Numéro » en dernier, sur les trois serveurs
# (NUMERO_DANS_MENU).
# 7 (23/10/2026) : « 📧 Outlook » juste après, sur Twitter seulement.
# 8 (23/10/2026) : deux rangées, celle du VA puis celle des managers
# (_deux_rangees, maquette validée).
# 9 (24/10/2026) : « 🌱 Passer Débutant » à la place de « Confirmer » pour un VA
# encore en essai (NIVEAUX_ICI).
# 10 (30/10/2026) : « 📤 Spoofer » et « ⬇️ Download » dans la rangée du VA, sur
# TRUST INSTAGRAM seulement (OUTILS_DANS_MENU, outils_tickets).
# 11 (30/10/2026) : « 🎬 Contenu » sur une 2e rangée du VA, TRUST INSTAGRAM
# seulement (CONTENU_DANS_MENU, contenu_tickets).
BOUTONS_VERSION = 11


def redessiner_boutons(gid: str) -> Dict[str, Any]:
    """Remet la rangée de boutons à jour sous chaque accueil de ce serveur."""
    import liens_va as lv
    gid = str(gid)
    bilan: Dict[str, Any] = {"faits": [], "sans_accueil": [], "rates": []}
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict)}
    finis = []
    for cle, f in fiches.items():
        if int(f.get("boutons") or 0) >= BOUTONS_VERSION:
            continue
        uid = cle.split(":", 1)[1]
        salon, mid = str(f.get("salon") or ""), str(f.get("accueil") or "")
        if not (salon and mid):
            bilan["sans_accueil"].append(uid)       # dit une fois, pas à chaque tour
            finis.append(cle)
            continue
        lien = lv.lien_de(gid, uid)
        rang = boutons_va(uid, confirme=bool(f.get("confirme")),
                          a_un_lien=bool(lien.get("public_url")), gid=gid,
                          lien_actif=lv.est_actif(gid, uid))
        code, rep = _api("PATCH", f"/channels/{salon}/messages/{mid}",
                         json={"components": rang})
        if code == 200:
            bilan["faits"].append(uid)
            finis.append(cle)
        elif code == 404:
            # accueil supprimé à la main : rien à redessiner, on ne réessaie pas
            bilan["sans_accueil"].append(uid)
            finis.append(cle)
        else:
            bilan["rates"].append(f"{uid} (HTTP {code})")
            if code == 429:
                break
    if finis:
        with _VERROU:
            d = _etat()
            for cle in finis:
                f = (d.get("tickets") or {}).get(cle)
                if isinstance(f, dict):
                    f["boutons"] = BOUTONS_VERSION
            _ecrire_etat(d)
    if bilan["faits"] or bilan["sans_accueil"] or bilan["rates"]:
        print(f"[ticket] boutons {gid} : {len(bilan['faits'])} accueil(s) redessiné(s)"
              + (f", sans accueil : {bilan['sans_accueil']}" if bilan["sans_accueil"] else "")
              + (f", ratés : {bilan['rates']}" if bilan["rates"] else ""), flush=True)
    return bilan


# ─── l'entretien des accueils ───────────────────────────────────────────
# Audit du 20/10/2026 : une fiche de Twitter pointait vers un salon supprimé à
# la main (septofm, 404), quatre accueils de Threads reposés le 13/10 n'étaient
# pas épinglés (l'ancien l'était encore, ou rien), et neuf accueils nommaient
# le manager d'avant une réaffectation (steave0454 : « Roucham » au lieu de
# MOMOBY). Le VA cherche son bouton 💳 et son manager dans l'accueil épinglé :
# ce qu'il y lit doit être vrai. Une fois par jour et par serveur.
ENTRETIEN_S = 86400
_ENTRETIEN_VU: Dict[str, float] = {}
# « suivi par » : l'accueil d'un salon adopté (adopter_salon). Sans lui, six
# VA de TRUST INSTAGRAM repris par Yoshiki lisaient encore « tu es suivi par
# @Gone » le 31/10/2026, Gone parti du serveur.
_RE_CONFIE = re.compile(r"(tu es (?:confié à|suivi par) )(<@&?\d+>|un manager)")


def corriger_manager_accueil(salon: str, mid: str, accueil: str,
                             msg: Optional[Dict[str, Any]] = None) -> str:
    """« tu es confié à <@ancien> » → le manager du jour, dans l'accueil.
    Rend « fait », « deja » (rien à changer) ou ce qui a empêché."""
    if not (salon and mid and accueil):
        return "deja"
    if msg is None:
        code, msg = _api("GET", f"/channels/{salon}/messages/{accueil}")
        if code != 200 or not isinstance(msg, dict):
            return f"accueil illisible (HTTP {code})"
    embeds = msg.get("embeds") or []
    d = str((embeds[0] if embeds else {}).get("description") or "")
    m = _RE_CONFIE.search(d)
    if not m or m.group(2) == f"<@{mid}>":
        return "deja"
    embeds[0]["description"] = _RE_CONFIE.sub(rf"\g<1><@{mid}>", d, count=1)
    corps: Dict[str, Any] = {"embeds": embeds, "allowed_mentions": {"parse": []}}
    contenu = str(msg.get("content") or "")
    if m.group(2) in contenu:
        corps["content"] = contenu.replace(m.group(2), f"<@{mid}>", 1)
    code, rep = _api("PATCH", f"/channels/{salon}/messages/{accueil}", json=corps)
    return "fait" if code == 200 else f"HTTP {code} {str(rep)[:80]}"


def _epingler_accueil(salon: str, accueil: str, bot_id: str) -> str:
    """Épingle l'accueil du jour, et retire l'épingle des anciens accueils
    « 👋 Bienvenue » postés par un bot (Siri avant Bowser sur Threads), jamais
    d'un message de membre : un seul « message épinglé » à lire.
    Rend « fait » ou ce qui a empêché."""
    code, rep = _api("PUT", f"/channels/{salon}/pins/{accueil}")
    if code not in (200, 204):
        return f"épinglage refusé (HTTP {code}) {str(rep)[:80]}"
    code, pins = _api("GET", f"/channels/{salon}/pins")
    items = pins.get("items") if isinstance(pins, dict) else pins
    for x in (items if code == 200 and isinstance(items, list) else []):
        m = x.get("message") if isinstance(x, dict) and "message" in x else x
        if not isinstance(m, dict) or str(m.get("id")) == accueil:
            continue
        titre = str(((m.get("embeds") or [{}])[0].get("title")) or "")
        auteur = m.get("author") or {}
        if titre.startswith("👋 Bienvenue") and (auteur.get("bot") or str(auteur.get("id")) == bot_id):
            _api("DELETE", f"/channels/{salon}/pins/{m['id']}")
    return "fait"


def entretenir_accueils(gid: str) -> Dict[str, Any]:
    """Chaque fiche de ticket de ce serveur, face à Discord :

    - salon supprimé (404 « Unknown Channel », code 10003) : la fiche sort de
      « tickets » et passe dans « tickets_disparus », datée — jamais effacée ;
      un autre refus (403, 429, panne) ne touche à rien ;
    - accueil qui nomme l'ancien manager : corrigé ;
    - accueil pas épinglé : épinglé, l'ancien accueil 👋 désépinglé.

    Rend le bilan, dit au journal quand il y a quelque chose."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"disparus": [], "managers": [], "epingles": [],
                             "rates": [], "illisibles": []}
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict)}
    code, moi = _api("GET", "/users/@me")
    bot_id = str((moi or {}).get("id") or "") if code == 200 and isinstance(moi, dict) else ""
    disparus: Dict[str, Dict[str, Any]] = {}
    for cle, f in sorted(fiches.items()):
        uid = cle.split(":", 1)[1]
        salon, accueil = str(f.get("salon") or ""), str(f.get("accueil") or "")
        if not salon:
            continue
        code, ch = _api("GET", f"/channels/{salon}")
        if code == 404 and isinstance(ch, dict) and int(ch.get("code") or 0) == 10003:
            disparus[cle] = f
            bilan["disparus"].append(f"{uid} (salon {salon})")
            continue
        if code != 200:
            bilan["illisibles"].append(f"{uid} (HTTP {code})")
            continue
        if not accueil:
            continue
        code, msg = _api("GET", f"/channels/{salon}/messages/{accueil}")
        if code != 200 or not isinstance(msg, dict):
            bilan["illisibles"].append(f"{uid} : accueil (HTTP {code})")
            continue
        r = corriger_manager_accueil(salon, str(f.get("manager") or ""), accueil, msg)
        if r == "fait":
            bilan["managers"].append(uid)
        elif r != "deja":
            bilan["rates"].append(f"{uid} : manager, {r}")
        if not msg.get("pinned") and bot_id:
            r = _epingler_accueil(salon, accueil, bot_id)
            (bilan["epingles"].append(uid) if r == "fait"
             else bilan["rates"].append(f"{uid} : {r}"))
    if disparus:
        with _VERROU:
            d = _etat()
            fs = d.setdefault("tickets", {})
            garde = d.setdefault("tickets_disparus", {})
            for cle, f in disparus.items():
                if cle in fs:
                    garde[cle] = dict(fs.pop(cle), disparu=int(time.time()))
            _ecrire_etat(d)
    if any(bilan.values()):
        print(f"[ticket] accueils {gid} : {bilan}", flush=True)
    return bilan


# ─── le départ d'un VA ──────────────────────────────────────────────────
# Audit du 20/10/2026 : fabiano.18_ (VA 83 de Threads) avait quitté le serveur
# le 19/10 et gardait tout — ticket, fiches, deux liens GetMySocial actifs,
# sa ligne au classement. Bowser et Luigi ne reçoivent pas les événements de
# Discord : chaque fiche est relue, une fois l'heure. Propriétaire, 21/10/2026 :
# le ticket « marqué 👋 parti », le salon tel quel, le VA sorti des classements,
# « son lien est disable, si il revient je peux le renable » — désactivé,
# jamais supprimé ; le bouton ✅ Réactiver le lien de l'accueil le rallume.
DEPARTS_S = 3600
_DEPARTS_VU: Dict[str, float] = {}
MARQUE_PARTI = "\n👋 _Parti du serveur — son lien est désactivé, réactivable ici._"


def partis(gid: str) -> Dict[str, float]:
    """{uid : heure où son départ a été constaté} des VA partis de ce serveur.
    Lu par le podium (sortis des classements) et par suivi_va (ni alerte, ni
    prime)."""
    out: Dict[str, float] = {}
    for cle, f in (_etat().get("tickets") or {}).items():
        if (str(cle).startswith(f"{gid}:") and isinstance(f, dict)
                and isinstance(f.get("parti"), dict)):
            out[str(cle).split(":", 1)[1]] = float(f["parti"].get("quand") or 0)
    return out


def _couper_liens_du_va(gid: str, uid: str) -> Dict[str, Any]:
    """Son lien coupé par liens_va.basculer (c'est lui que « ✅ Réactiver le
    lien » rallume), et les autres liens actifs au MÊME nom dans l'espace
    GetMySocial du serveur — le double clic du 17/10 avait laissé pearlkittyy
    hors registre. Désactivés, jamais supprimés. Rend {coupe, doublons, erreur}."""
    import liens_va as lv
    out: Dict[str, Any] = {"coupe": False, "doublons": [], "erreur": ""}
    l = lv.lien_de(gid, uid)
    if not l.get("shortcode"):
        return out
    if lv.est_actif(gid, uid):
        r = lv.basculer(gid, uid, False)
        out["coupe"] = bool(r.get("ok"))
        if not r.get("ok"):
            out["erreur"] = str(r.get("erreur") or "refus")[:120]
    try:
        import gms
        lid = str(lv.lien_de(gid, uid).get("link_id") or l.get("link_id") or "")
        rep = gms.list_links_team(str(lv.espace(gid)["equipe"]), force_refresh=True)
        liens = rep.get("links") or [] if isinstance(rep, dict) else []
        nom = next((str(x.get("display_name") or "") for x in liens
                    if str(x.get("id")) == lid), "")
        for x in liens:
            if (nom and str(x.get("display_name") or "") == nom and str(x.get("id")) != lid
                    and str(x.get("status") or "active").lower() == "active"):
                r = gms.disable_link(str(x["id"]))
                if r.get("ok"):
                    out["doublons"].append(str(x.get("shortcode") or x["id"]))
                else:
                    out["erreur"] += f' doublon {x.get("shortcode")} : {str(r.get("error"))[:60]}'
    except Exception as e:                                   # noqa: BLE001
        out["erreur"] += f" doublons : {type(e).__name__}: {str(e)[:80]}"
    return out


def _marquer_accueil(gid: str, uid: str, f: Dict[str, Any], parti: bool) -> None:
    """La ligne « 👋 Parti » dans l'accueil, posée ou retirée, et les boutons
    du lien tel qu'il est (coupé : ✅ Réactiver)."""
    import liens_va as lv
    salon, mid = str(f.get("salon") or ""), str(f.get("accueil") or "")
    if not (salon and mid):
        return
    code, msg = _api("GET", f"/channels/{salon}/messages/{mid}")
    if code != 200 or not isinstance(msg, dict):
        return
    embeds = msg.get("embeds") or [{}]
    d = str(embeds[0].get("description") or "").replace(MARQUE_PARTI, "")
    embeds[0]["description"] = ((d.rstrip() + MARQUE_PARTI) if parti else d)[:4096]
    a_un_lien = bool(lv.lien_de(gid, uid).get("public_url"))
    _api("PATCH", f"/channels/{salon}/messages/{mid}",
         json={"embeds": embeds,
               "components": boutons_va(uid, confirme=bool(f.get("confirme")),
                                        a_un_lien=a_un_lien, gid=gid,
                                        lien_actif=lv.est_actif(gid, uid))})


def marquer_parti(gid: str, uid: str) -> Dict[str, Any]:
    """Le VA a quitté le serveur : fiche marquée, lien coupé, ticket prévenu.
    Le salon reste tel quel. Rend le bilan."""
    gid, uid = str(gid), str(uid)
    cle = f"{gid}:{uid}"
    with _VERROU:
        d = _etat()
        f = (d.get("tickets") or {}).get(cle)
        if not isinstance(f, dict) or f.get("parti"):
            return {"ok": False}
        f["parti"] = {"quand": int(time.time())}
        f.pop("revenu", None)
        _ecrire_etat(d)
        f = dict(f)
    liens = _couper_liens_du_va(gid, uid)
    jour = time.strftime("%d/%m/%Y")
    lien = ""
    if liens["coupe"] or liens["doublons"]:
        lien = ("🚫 Son lien est désactivé, pas supprimé : **✅ Réactiver le lien**, sur "
                "l'accueil, le remet en service s'il revient.\n")
    salon = str(f.get("salon") or "")
    if salon:
        _api("POST", f"/channels/{salon}/messages",
             json={"content": f"👋 <@{uid}> a quitté le serveur (constaté le **{jour}**).\n"
                              + lien + "Ce salon reste tel quel. Il ne compte plus dans les "
                              "classements.", "allowed_mentions": {"parse": []}})
        _marquer_accueil(gid, uid, f, parti=True)
    print(f"[ticket] {gid} : {uid} parti — lien coupé : {liens['coupe']}, doublons coupés : "
          f"{liens['doublons']}" + (f", souci : {liens['erreur']}" if liens["erreur"] else ""),
          flush=True)
    return {"ok": True, **liens}


def marquer_revenu(gid: str, uid: str) -> None:
    """Revenu sur le serveur : il rentre dans les classements. Son lien reste
    coupé — le rallumer est une décision (bouton ✅ Réactiver le lien)."""
    gid, uid = str(gid), str(uid)
    with _VERROU:
        d = _etat()
        f = (d.get("tickets") or {}).get(f"{gid}:{uid}")
        if not isinstance(f, dict) or not f.get("parti"):
            return
        f.pop("parti", None)
        f["revenu"] = int(time.time())
        _ecrire_etat(d)
        f = dict(f)
    salon = str(f.get("salon") or "")
    if salon:
        _api("POST", f"/channels/{salon}/messages",
             json={"content": f"👋 <@{uid}> est de retour sur le serveur. Son lien reste "
                              "désactivé : **✅ Réactiver le lien**, sur l'accueil, le remet "
                              "en service.", "allowed_mentions": {"parse": []}})
        _marquer_accueil(gid, uid, f, parti=False)
    print(f"[ticket] {gid} : {uid} revenu sur le serveur (lien toujours coupé)", flush=True)


def suivre_departs(gid: str) -> Dict[str, Any]:
    """Chaque VA à ticket de ce serveur : encore là ? Absent (404 « Unknown
    Member », code 10007) : marquer_parti. Revenu : marquer_revenu. Tout autre
    refus ne conclut rien, et c'est dit. Rend le bilan."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"partis": [], "revenus": [], "illisibles": []}
    fiches = {k: v for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict)}
    for cle, f in sorted(fiches.items()):
        uid = cle.split(":", 1)[1]
        code, m = _api("GET", f"/guilds/{gid}/members/{uid}")
        if code == 404 and isinstance(m, dict) and int(m.get("code") or 0) == 10007:
            if not f.get("parti") and marquer_parti(gid, uid).get("ok"):
                bilan["partis"].append(uid)
        elif code == 200:
            if f.get("parti"):
                marquer_revenu(gid, uid)
                bilan["revenus"].append(uid)
        else:
            bilan["illisibles"].append(f"{uid} (HTTP {code})")
    if any(bilan.values()):
        print(f"[ticket] départs {gid} : {bilan}", flush=True)
    return bilan


# ─── « 📈 Mes stats » ───────────────────────────────────────────────────
# Le bouton « 📈 Mes subs » (subs:total:) est posé par un patch local du VPS
# (99-z-tickets-subs-total) dans boutons_va ; son libellé change ici, APRÈS
# coup, sans toucher aux lignes du patch. Propriétaire, 21/10/2026 : « pour
# mes sub change et mets mes stats, ça montre les sub et click ». La réponse,
# elle, est subs_va.texte (abonnés + clics). Par serveur : clé « mes_stats »
# du profil du podium (Threads, Twitter).
_boutons_va_avant_stats = boutons_va


def _avec_mes_stats(gid: str) -> bool:
    try:
        import podium_discord as pod
        return bool(pod._profil(str(gid or "")).get("mes_stats")) if gid else False
    except Exception:                                        # noqa: BLE001
        return False


# « 📱 Numéro » (propriétaire, 23/10/2026, sur le menu épinglé d'un ticket :
# « je veux que ça soit une option dans le menu pin ») : la carte numéro du VA
# de ce ticket redescend tout en bas. Le clic est à numeros_x_discord._menu
# (traiter, plus haut, rend None pour « numx: » : la route le lui passe).
NUMERO_DANS_MENU = {"1445108485090971710",    # YouLab TWITTER
                    "1498948161039896586",    # YouLab THREADS
                    AGENCY_IG_ID, POLE_TWITTER_FR_ID}
# « 📧 Outlook » juste après (propriétaire, 23/10/2026 : « pour twitter mets ça
# aussi dans leur ticket comme sur threads ») : la carte Outlook du VA
# redescend (outlook_x_discord._menu). Twitter seulement : Agency n'a pas de
# coffre Outlook, Va IG a son propre parcours.
OUTLOOK_DANS_MENU = {"1445108485090971710",   # YouLab TWITTER
                     POLE_TWITTER_FR_ID}


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,
               gid: str = "", lien_actif: bool = True):
    """boutons_va (voir plus haut), « 📈 Mes stats » au lieu de « 📈 Mes subs »
    sur un serveur à clé « mes_stats ». Agency VA INSTAGRAM (22/10/2026) : le
    patch du VPS ne pose « Mes subs » que sur Twitter et Threads, le bouton
    est ajouté ici."""
    rangs = _boutons_va_avant_stats(uid, confirme=confirme, a_un_lien=a_un_lien,
                                    gid=gid, lien_actif=lien_actif)
    if str(gid) == AGENCY_IG_ID and rangs and not any(
            str(b.get("custom_id") or "").startswith("subs:total:")
            for r in rangs for b in r.get("components") or []):
        rangs[-1].setdefault("components", []).append(
            {"type": 2, "style": 3, "label": "Mes stats",
             "custom_id": f"subs:total:{uid}", "emoji": {"name": "📈"}})
    if _avec_mes_stats(gid):
        for r in rangs:
            for b in r.get("components") or []:
                if str(b.get("custom_id") or "").startswith("subs:total:"):
                    b["label"] = "Mes stats"
    for serveurs, bouton in ((NUMERO_DANS_MENU, {"type": 2, "style": 2, "label": "Numéro",
                                                  "emoji": {"name": "📱"}, "custom_id": "numx:menu"}),
                             (OUTLOOK_DANS_MENU, {"type": 2, "style": 2, "label": "Outlook",
                                                  "emoji": {"name": "📧"}, "custom_id": "mailx:menu"})):
        if str(gid) not in serveurs or any(b.get("custom_id") == bouton["custom_id"]
                                           for r in rangs for b in r.get("components") or []):
            continue
        if rangs and len(rangs[-1].get("components") or []) < 5:
            rangs[-1].setdefault("components", []).append(bouton)
        else:                                   # rangée pleine : Discord en refuse un 6e
            rangs.append({"type": 1, "components": [bouton]})
    if str(gid) in NUMERO_DANS_MENU:
        rangs = _deux_rangees(rangs)
    return rangs


#: Les boutons que seuls les managers peuvent utiliser (traiter les refuse au
#: VA) : leur propre rangée, sous celle du VA.
_BOUTONS_MANAGERS = ("essai:ok:", "lien:new:", "lien:off:", "lien:on:")


def _deux_rangees(rangs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """La rangée du VA (USDC, Mes stats, Numéro, Outlook), puis celle des
    managers (Confirmer, le lien). Maquette validée par le propriétaire le
    23/10/2026 (« Oui, vas-y ») : mélangés sur une rangée, le VA cliquait des
    boutons qui lui répondaient « seuls les managers ». Cinq par rangée au
    plus : Discord refuse le menu entier au sixième."""
    boutons = [b for r in rangs for b in (r.get("components") or [])]
    va = [b for b in boutons if not str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)]
    chefs = [b for b in boutons if str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)]
    return [{"type": 1, "components": groupe[i:i + 5]}
            for groupe in (va, chefs) for i in range(0, len(groupe), 5)]


# ─── Agency VA INSTAGRAM : adopter les salons faits à la main ────────────
# 22/10/2026 : 29 salons perso existaient déjà, nommés au prénom (« zaid »),
# rangés dans « 🔵┤ Manager GONE ├🔵 » et « 🔵┤ Manager YOSHIKI ├🔵 », le VA
# en membre du salon. Le propriétaire veut les adopter comme tickets, sans en
# recréer, et voir d'abord un ticket rendu. Adopter = la fiche de
# tickets.json + l'accueil épinglé avec les boutons (Créer son lien, Mon
# adresse USDC, Mes stats). NI les droits du salon NI son nom ne changent :
# ce sera son accord, à part. Sans mention : 29 notifications d'un coup pour
# un salon que le VA connaît déjà n'apprendraient rien.
def adopter_salon(gid: str, cid: str, manager_id: str = "",
                  poster: bool = False, renommer: bool = False,
                  uid_va: str = "") -> Dict[str, Any]:
    """Ce que l'adoption du salon `cid` ferait ({ok, uid, manager, essai,
    nom, corps, erreur}), et le fait si `poster`. Refuse ce qui n'est pas sûr :
    un salon hors des catégories de managers, zéro ou plusieurs VA en membres,
    un VA qui a déjà son ticket. `renommer` : le salon prend le nom d'un
    ticket, numéro du VA compris (nom_salon_va) — propriétaire, 23/10/2026,
    « tu donnes des numéros aux VA ». Un salon déjà adopté (même salon dans
    sa fiche) n'a pas de second accueil : seul le nom est refait. `uid_va` :
    le VA désigné à la main quand le salon a plusieurs membres (« israel » :
    le VA et son leader, 23/10/2026) ; il doit en être membre, et il est en
    essai s'il n'est pas confirmé (⏳ En attente compris)."""
    gid, cid = str(gid), str(cid)
    code, c = _api("GET", f"/channels/{cid}")
    if code != 200 or not isinstance(c, dict):
        return {"ok": False, "erreur": f"salon illisible (HTTP {code})"}
    code_p, cat = _api("GET", f"/channels/{c.get('parent_id')}") if c.get("parent_id") else (0, {})
    if not (code_p == 200 and _cle_categorie((cat or {}).get("name"))):
        return {"ok": False, "erreur": f"« {c.get('name')} » n'est pas dans une catégorie de manager"}
    code_r, roles = _api("GET", f"/guilds/{gid}/roles")
    noms = {str(r.get("id")): str(r.get("name") or "") for r in roles} if code_r == 200 else {}
    vas = []
    for o in c.get("permission_overwrites") or []:
        if str(o.get("type", "1")) not in ("1", "member"):
            continue
        code_m, m = _api("GET", f"/guilds/{gid}/members/{o['id']}")
        if code_m != 200:
            continue
        rs = [noms.get(str(x), "") for x in m.get("roles") or []]
        if any("manager" in r.lower() for r in rs):
            continue                          # le salon d'un manager, pas d'un VA
        vas.append((str(o["id"]), m, rs))
    if uid_va:
        vas = [v for v in vas if v[0] == str(uid_va)]
        if not vas:
            return {"ok": False, "erreur": f"« {c.get('name')} » : {uid_va} n'en est pas membre"}
    if len(vas) != 1:
        return {"ok": False, "erreur": f"« {c.get('name')} » : {len(vas)} VA en membres, "
                                       f"à voir à la main"}
    uid, membre, rs = vas[0]
    cle = f"{gid}:{uid}"
    deja = (_etat().get("tickets") or {}).get(cle) or {}
    if deja.get("salon") and str(deja["salon"]) != cid:
        return {"ok": False, "erreur": f"{uid} a déjà le ticket {deja['salon']}"}
    pseudo = re.sub(r"[^a-z0-9._-]+", "-", str((membre.get("user") or {}).get("username")
                                                  or "").lower()).strip("-")[:60] \
        or _pseudo(gid, uid)
    nom = nom_salon_va(gid, uid, pseudo)
    if deja.get("accueil") and str(deja.get("salon")) == cid:
        # déjà adopté : le nom seulement
        out = {"ok": True, "uid": uid, "pseudo": pseudo, "manager": deja.get("manager", ""),
               "essai": bool(deja.get("essai")), "salon": cid, "nom": nom, "corps": None,
               "deja": True, "erreur": ""}
        if poster and renommer and c.get("name") != nom:
            code_n, rep_n = _api("PATCH", f"/channels/{cid}", json={"name": nom})
            if code_n != 200:
                return dict(out, ok=False, erreur=f"renommage refusé (HTTP {code_n}) {str(rep_n)[:100]}")
        return out
    essai = any(r in (ROLE_ESSAI_NOM, "VA débutant") for r in rs) or (
        bool(uid_va) and ROLE_CONFIRME_NOM not in rs)
    if not manager_id:
        voulu = _cle_categorie(cat.get("name"))
        trouves = [m for m in managers(gid) if _nom_court(m) == voulu]
        manager_id = str((trouves[0].get("user") or {}).get("id")) if len(trouves) == 1 else ""
    import liens_va
    lien = liens_va.lien_de(gid, uid)
    qui = f"<@{manager_id}>" if manager_id else "ton manager"
    embed = {
        "title": "👋 Ton espace perso",
        "color": 0x3B82F6,
        "description": (
            f"<@{uid}>, tu es suivi par {qui}.\n\n"
            "**C'est ici que ça se passe :**\n"
            "• tes questions,\n"
            "• tes preuves et tes captures,\n"
            "• ton lien, tes stats et ton adresse de paiement (boutons ci-dessous).\n\n"
            "Personne d'autre que toi et les managers ne voit ce salon."),
        "footer": {"text": "YouLab • Ton manager te répond ici"},
    }
    corps = {"content": "", "embeds": [embed],
             "components": boutons_va(uid, confirme=not essai,
                                      a_un_lien=bool(lien.get("public_url")), gid=gid,
                                      lien_actif=liens_va.est_actif(gid, uid)),
             "allowed_mentions": {"parse": []}}
    out = {"ok": True, "uid": uid, "pseudo": pseudo, "manager": manager_id, "essai": essai,
           "salon": cid, "nom": nom, "corps": corps, "erreur": ""}
    if not poster:
        return out
    if renommer and c.get("name") != nom:
        code_n, rep_n = _api("PATCH", f"/channels/{cid}", json={"name": nom})
        if code_n != 200:
            return dict(out, ok=False, erreur=f"renommage refusé (HTTP {code_n}) {str(rep_n)[:100]}")
    code_m, rep_m = _api("POST", f"/channels/{cid}/messages", json=corps)
    if code_m != 200 or not rep_m.get("id"):
        return dict(out, ok=False, erreur=f"accueil refusé (HTTP {code_m}) {str(rep_m)[:120]}")
    code_e, rep_e = _api("PUT", f'/channels/{cid}/pins/{rep_m["id"]}')
    if code_e not in (200, 204):
        print(f"[ticket] accueil non épinglé dans {cid} (HTTP {code_e}) {str(rep_e)[:100]}",
              flush=True)
    with _VERROU:
        d = _etat()
        tk = d.setdefault("tickets", {})
        tk[cle] = dict(tk.get(cle) or {}, salon=cid, manager=manager_id, essai=essai,
                       accueil=str(rep_m["id"]), boutons=BOUTONS_VERSION,
                       adopte=int(time.time()), ouvert=int((tk.get(cle) or {}).get("ouvert")
                                                           or time.time()))
        _ecrire_etat(d)
    print(f"[ticket] {gid} : « {c.get('name')} » adopté pour {uid} (manager {manager_id or '?'})",
          flush=True)
    return dict(out, accueil=str(rep_m["id"]))


# ─── le menu reposé en bas du ticket ────────────────────────────────────
# Propriétaire, 23/10/2026 : « 📱・numéro-usa devient un salon menu avec un
# bouton qui active leur menu dans leur propre salon ». Dans un ticket où la
# conversation continue, le menu épinglé remonte et le VA ne le trouve plus.
# Le bouton du salon (numeros_x_discord._menu) appelle ramener_menu : une
# COPIE des boutons de l'accueil (« menu » dans la fiche) est posée en bas et
# épinglée, l'ancienne copie retirée ; l'accueil épinglé ne bouge pas. Sans
# salon perso (le staff), menu_prive : la rangée du VA, pour lui seul.
def _sans_ids(x: Any) -> Any:
    """Les composants tels que Discord les rend portent un « id » propre au
    message : reposés ailleurs, sans lui."""
    if isinstance(x, list):
        return [_sans_ids(y) for y in x]
    if isinstance(x, dict):
        return {k: _sans_ids(v) for k, v in x.items() if k != "id"}
    return x


def _rangs_du_menu(gid: str, uid: str, f: Dict[str, Any], salon: str) -> List[Dict[str, Any]]:
    """Les boutons de l'accueil tels qu'ils sont affichés (un patch du VPS y
    ajoute les siens) ; accueil illisible : refaits comme redessiner_boutons."""
    mid = str(f.get("accueil") or "")
    if mid:
        code, msg = _api("GET", f"/channels/{salon}/messages/{mid}")
        if code == 200 and isinstance(msg, dict) and msg.get("components"):
            return _sans_ids(msg["components"])
    import liens_va as lv
    return boutons_va(uid, confirme=bool(f.get("confirme")),
                      a_un_lien=bool(lv.lien_de(gid, uid).get("public_url")),
                      gid=gid, lien_actif=lv.est_actif(gid, uid))


#: Propriétaire, 04/11/2026, sur TRUST TWITTER : « tu peux pas leur envoyer
#: dans le menu, toujours ça », « pas Bienvenue, mets en mode voilà ton
#: menu » : la page de stats perso (stats_va) sous le lien, dans le menu, et
#: plus dans l'accueil (ligne_page_perso). TRUST INSTAGRAM la garde dans son
#: accueil (« mets-le ici, en bas de son lien », 03/11). TRUST THREADS le même
#: jour, devant son menu en blocs sans la page : « il manque les trucs pour
#: mes stats et tout [...] un peu comme sur Twitter ».
MENU_PAGE_STATS = {"1445108485090971710",     # YouLab TWITTER
                   "1498948161039896586"}     # YouLab THREADS


def _texte_menu(gid: str, uid: str) -> str:
    """« 📋 Menu », et le lien du VA dessous quand il en a un en service
    (propriétaire, 23/10/2026 : « mets aussi leur lien s'il a un lien »,
    comme la ligne de menu de Va IG). Coupé, ou VA parti : rien. Entre
    chevrons : sans eux, Discord poserait l'aperçu de la page sous le menu."""
    texte = "📋 **Menu**"
    try:
        import liens_va as lv
        l = lv.lien_de(gid, uid)
        url = str(l.get("public_url") or "")
        parti = ((_etat().get("tickets") or {}).get(f"{gid}:{uid}") or {}).get("parti")
        if url and not parti:
            texte += (f"\n🔗 <{url}>" if l.get("actif", True) is not False
                      else "\n🔗 🚫 Désactivé pour le moment")
            if str(gid) in MENU_PAGE_STATS:
                import stats_va
                page = stats_va.lien(gid, uid)
                if page:
                    texte += f"\n📊 Tes stats : <{page}>"
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menu : lien de {uid} illisible ({type(e).__name__}: {e})", flush=True)
    return texte


def _noter_texte_menu(cle: str, texte: str) -> None:
    with _VERROU:
        d = _etat()
        g = (d.get("tickets") or {}).get(cle)
        if isinstance(g, dict) and g.get("menu_texte") != texte:
            g["menu_texte"] = texte
            _ecrire_etat(d)


def _epingler_sans_avis(salon: str, mid: str) -> None:
    """Épingle `mid`, puis retire l'avis « … a épinglé un message » que
    Discord pose dessous : à chaque clic, il aurait poussé le menu d'un cran
    et encombré le ticket (l'avis exaspère le propriétaire)."""
    code, _r = _api("PUT", f"/channels/{salon}/pins/{mid}")
    if code not in (200, 204):
        print(f"[ticket] menu {mid} non épinglé dans {salon} (HTTP {code})", flush=True)
        return
    code, ms = _api("GET", f"/channels/{salon}/messages?limit=5")
    for m in (ms if code == 200 and isinstance(ms, list) else []):
        # type 6 : CHANNEL_PINNED_MESSAGE, qui renvoie au message épinglé
        if m.get("type") == 6 and str((m.get("message_reference") or {}).get("message_id")) == mid:
            _api("DELETE", f"/channels/{salon}/messages/{m['id']}")


def ramener_menu(gid: str, uid: str, salon: str, en_dernier: bool = False) -> str:
    """Le menu du ticket de `uid` en bas de `salon`, épinglé : « deja » (il y
    est, rien que des messages de bots dessous — la carte numéro), « ramene »,
    ou « echec ». Ne lève jamais.

    `en_dernier` (outils_tickets, après une livraison) : le menu doit être LE
    dernier message. Les fichiers livrés sont des messages de bot : sans ça,
    « rien que des bots dessous » laissait cinq versions spoofées entre le
    menu et le bas du ticket jusqu'au tour de l'heure."""
    try:
        import verif_discord as vd
        gid, uid, salon = str(gid), str(uid), str(salon)
        cle = f"{gid}:{uid}"
        f = (_etat().get("tickets") or {}).get(cle) or {}
        if not salon or str(f.get("salon") or "") != salon:
            print(f"[ticket] menu : {salon} n'est pas le ticket de {uid}", flush=True)
            return "echec"
        with vd.sur_serveur(gid):
            rangs = _rangs_du_menu(gid, uid, f, salon)
            if not rangs:
                return "echec"
            texte = _texte_menu(gid, uid)
            copie, accueil = str(f.get("menu") or ""), str(f.get("accueil") or "")
            code, ms = _api("GET", f"/channels/{salon}/messages?limit=10")
            for m in (ms if code == 200 and isinstance(ms, list) else []):
                if str(m.get("id")) in {copie, accueil} - {""}:
                    if str(m["id"]) == copie and (_sans_ids(m.get("components")) != rangs
                                                  or m.get("content") != texte):
                        _api("PATCH", f"/channels/{salon}/messages/{copie}",
                             json={"content": texte, "components": rangs})
                        _noter_texte_menu(cle, texte)
                    return "deja"
                if en_dernier or not (m.get("author") or {}).get("bot") or m.get("type") == 6:
                    break
            code, rep = _api("POST", f"/channels/{salon}/messages",
                             json={"content": texte, "components": rangs,
                                   "allowed_mentions": {"parse": []}})
            if code not in (200, 201) or not isinstance(rep, dict) or not rep.get("id"):
                print(f"[ticket] menu de {uid} non reposé (HTTP {code}) {str(rep)[:120]}", flush=True)
                return "echec"
            neuf = str(rep["id"])
            with _VERROU:
                d = _etat()
                g = (d.get("tickets") or {}).get(cle)
                if isinstance(g, dict):
                    g["menu"] = neuf
                    g["menu_texte"] = texte
                    _ecrire_etat(d)
            _epingler_sans_avis(salon, neuf)
            if copie:
                # retirée : son épingle part avec elle (404 : retirée à la main)
                _api("DELETE", f"/channels/{salon}/messages/{copie}")
        return "ramene"
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menu de {uid} : {type(e).__name__}: {e}", flush=True)
        return "echec"


def menu_prive(gid: str, uid: str) -> Dict[str, Any]:
    """Sans salon perso (le staff, ou un VA pas encore servi) : la rangée du
    VA (USDC, Mes stats, Numéro, Outlook) pour lui seul, comme la carte
    numéro privée (01eed36). Rien n'est écrit dans un ticket."""
    # _boutons_va_complets (fin du fichier) : ce menu n'est pas le ticket,
    # il garde 📈 📤 ⬇️ 📱 que TICKET_SANS retire des tickets
    siens = [b for r in _boutons_va_complets(str(uid), confirme=True, a_un_lien=False, gid=str(gid))
             for b in (r.get("components") or [])
             if not str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)]
    rangs = [{"type": 1, "components": siens[i:i + 5]} for i in range(0, len(siens), 5)]
    return {"type": 4, "data": {"content": _texte_menu(str(gid), str(uid)), "components": rangs,
                                "flags": 64,
                                "allowed_mentions": {"parse": []}}}


# La copie suit l'accueil : toute rangée de boutons posée sur un accueil (lien
# créé, coupé, VA parti, redessin…) l'est aussi sur sa copie. Un seul point de
# passage plutôt qu'un appel dans chacune des fonctions qui le font — une
# copie restée « Désactiver le lien » sous un lien déjà coupé tromperait. (La
# copie elle-même repasse par ici : aucun accueil ne porte son id, ça
# s'arrête là.)
_api_reseau = _api


def _miroir(chemin: str, rangs: Any) -> None:
    morceaux = chemin.strip("/").split("/")
    if len(morceaux) != 4 or morceaux[0] != "channels" or morceaux[2] != "messages":
        return
    salon, mid = morceaux[1], morceaux[3]
    for cle, f in (_etat().get("tickets") or {}).items():
        if (isinstance(f, dict) and str(f.get("accueil") or "") == mid and f.get("menu")
                and str(f.get("salon") or "") == salon):
            gid, _sep, uid = str(cle).partition(":")
            texte = _texte_menu(gid, uid)
            code, _r = _api("PATCH", f"/channels/{salon}/messages/{f['menu']}",
                            json={"content": texte, "components": _sans_ids(rangs)})
            if code == 200:
                _noter_texte_menu(cle, texte)
            return


def _api(methode: str, chemin: str, **kw):   # noqa: F811
    rep = _api_reseau(methode, chemin, **kw)
    corps = kw.get("json")
    if methode == "PATCH" and isinstance(corps, dict) and "components" in corps and rep[0] == 200:
        try:
            _miroir(chemin, corps["components"])
        except Exception as e:                               # noqa: BLE001
            print(f"[ticket] copie du menu non suivie : {type(e).__name__}: {e}", flush=True)
    return rep


# « Confirmer le VA » répond en réécrivant le message cliqué (type 7) : pas
# d'appel PATCH à suivre. Cliqué sur l'accueil, la copie reçoit la nouvelle
# rangée ; cliqué sur la copie, c'est l'accueil (son encart garde l'ancien
# texte d'essai : « ⭐ VA confirmé » s'écrit quand on clique l'accueil).
_traiter_sans_copie = traiter


def _jumeau(salon: str, mid: str, rangs: Any) -> None:
    for f in (_etat().get("tickets") or {}).values():
        if not isinstance(f, dict) or str(f.get("salon") or "") != salon:
            continue
        if str(f.get("accueil") or "") == mid:
            _miroir(f"/channels/{salon}/messages/{mid}", rangs)
        elif str(f.get("menu") or "") == mid and f.get("accueil"):
            _api_reseau("PATCH", f"/channels/{salon}/messages/{f['accueil']}",
                        json={"components": _sans_ids(rangs)})
        return


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    rep = _traiter_sans_copie(p)
    if isinstance(rep, dict) and rep.get("type") == 7 and "components" in (rep.get("data") or {}):
        salon = str((p or {}).get("channel_id") or "")
        mid = str(((p or {}).get("message") or {}).get("id") or "")
        rangs = rep["data"]["components"]
        _en_fond(lambda: _jumeau(salon, mid, rangs))
    return rep


# Le lien change aussi sans toucher l'accueil (nouvelle adresse,
# liens_va.changer_adresse) : à chaque passage de redessiner_boutons (le tour
# des liens, une demi-heure), le texte attendu est comparé à celui posé — sur
# place, sans appel à Discord tant que rien n'a bougé. Les menus posés avant
# le lien (23/10/2026) le reçoivent au premier passage.
_redessiner_boutons_sans_menus = redessiner_boutons


def rafraichir_menus(gid: str) -> Dict[str, Any]:
    gid = str(gid)
    bilan: Dict[str, Any] = {"faits": [], "partis": [], "rates": []}
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict) and v.get("menu")}
    for cle, f in fiches.items():
        uid = cle.split(":", 1)[1]
        texte = _texte_menu(gid, uid)
        if f.get("menu_texte") == texte:
            continue
        code, _r = _api("PATCH", f"/channels/{f.get('salon')}/messages/{f['menu']}",
                        json={"content": texte})
        if code == 200:
            _noter_texte_menu(cle, texte)
            bilan["faits"].append(uid)
        elif code == 404:
            # retiré à la main : oublié, le prochain clic en repose un
            with _VERROU:
                d = _etat()
                g = (d.get("tickets") or {}).get(cle)
                if isinstance(g, dict) and str(g.get("menu") or "") == str(f["menu"]):
                    g.pop("menu", None)
                    g.pop("menu_texte", None)
                    _ecrire_etat(d)
            bilan["partis"].append(uid)
        else:
            bilan["rates"].append(f"{uid} (HTTP {code})")
            if code == 429:
                break
    if bilan["faits"] or bilan["rates"]:
        print(f"[ticket] menus {gid} : {len(bilan['faits'])} lien(s) mis à jour"
              + (f", ratés : {bilan['rates']}" if bilan["rates"] else ""), flush=True)
    return bilan


def redessiner_boutons(gid: str) -> Dict[str, Any]:   # noqa: F811
    bilan = _redessiner_boutons_sans_menus(gid)
    try:
        bilan["menus"] = rafraichir_menus(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menus {gid} : {type(e).__name__}: {e}", flush=True)
    return bilan


# ─── trois niveaux : 🧪 Essai › 🌱 Débutant › ⭐ Confirmé ────────────────
# Propriétaire, 24/10/2026 : « de base il est en essai ; à la place de passer
# direct confirmé, passe débutant, et quand il est débutant il y a le bouton
# confirmer ». Le rôle 🌱 Débutant existe sur les trois serveurs (créé à la
# main, entre ⭐ Confirmé et 🧪 Essai). La rangée des managers porte donc
# « 🌱 Passer Débutant » pour un VA en essai, « ⭐ Confirmer le VA » pour un
# débutant, et plus rien une fois confirmé. Un vieux « Confirmer » (menu pas
# encore redessiné) cliqué sur un VA en essai le fait passer débutant : une
# étape à la fois.
ROLE_DEBUTANT_NOM = "🌱 Débutant"
NIVEAUX_ICI = NUMERO_DANS_MENU
_BOUTONS_MANAGERS = _BOUTONS_MANAGERS + ("essai:deb:",)


def role_debutant(gid: str) -> str:
    return _role_nomme(gid, str(_config().get("role_debutant") or ROLE_DEBUTANT_NOM))


def _fiche(gid: str, uid: str) -> Dict[str, Any]:
    # Une COPIE de la fiche, prise sur l'état partagé : redessiner un menu
    # appelle _fiche une dizaine de fois, et chacune redécodait tickets.json
    # en entier (865 Ko). Deux fils y passaient un tiers du temps processeur
    # du bot (20/12/2026). La copie garde l'ancien contrat : l'appelant peut
    # modifier ce qu'il reçoit sans toucher à ce que lisent les autres.
    import copy
    return copy.deepcopy((_etat_lu().get("tickets") or {}).get(f"{gid}:{uid}") or {})


def passer_debutant(gid: str, uid: str, par: str = "") -> Dict[str, Any]:
    """D'essai à débutant. Rend {ok, erreur, reste_essai}. Comme confirmer :
    on POSE d'abord, on RETIRE ensuite — un badge d'essai en trop se voit,
    un VA sans aucun rôle de niveau, non."""
    rd = role_debutant(gid)
    if not rd:
        return {"ok": False, "erreur": f"rôle « {ROLE_DEBUTANT_NOM} » introuvable sur ce serveur"}
    code, rep = _api("PUT", f"/guilds/{gid}/members/{uid}/roles/{rd}")
    if code not in (200, 204):
        return {"ok": False, "erreur": f"Discord a refusé le rôle (HTTP {code}) "
                                       f"{str((rep or {}).get('message') or '')[:80]}"}
    re_ = role_essai(gid)
    reste_essai = False
    if re_:
        c2, _r = _api("DELETE", f"/guilds/{gid}/members/{uid}/roles/{re_}")
        reste_essai = c2 not in (200, 204)
        if reste_essai:
            print(f"[ticket] {uid} débutant mais l'essai n'a pas pu être retiré (HTTP {c2})",
                  flush=True)
    with _VERROU:
        etat = _etat()
        fiche = (etat.setdefault("tickets", {})).setdefault(f"{gid}:{uid}", {})
        fiche["essai"] = False
        fiche["debutant"] = {"par": str(par), "quand": int(time.time())}
        _ecrire_etat(etat)
    return {"ok": True, "erreur": "", "reste_essai": reste_essai}


_confirmer_sans_debutant = confirmer


def confirmer(gid: str, uid: str, par: str = "") -> Dict[str, Any]:   # noqa: F811
    """confirmer (plus haut), et le 🌱 Débutant retiré : un confirmé ne garde
    pas le badge de l'étape d'avant."""
    r = _confirmer_sans_debutant(gid, uid, par)
    if r.get("ok") and str(gid) in NIVEAUX_ICI:
        rd = role_debutant(gid)
        if rd:
            c, _r = _api("DELETE", f"/guilds/{gid}/members/{uid}/roles/{rd}")
            if c not in (200, 204, 404):
                print(f"[ticket] {uid} confirmé, 🌱 Débutant non retiré (HTTP {c})", flush=True)
    return r


_boutons_va_sans_niveaux = boutons_va


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,   # noqa: F811
               gid: str = "", lien_actif: bool = True):
    """boutons_va (plus haut) ; un VA encore en essai voit « 🌱 Passer
    Débutant » à la place de « Confirmer le VA » (NIVEAUX_ICI)."""
    rangs = _boutons_va_sans_niveaux(uid, confirme=confirme, a_un_lien=a_un_lien,
                                     gid=gid, lien_actif=lien_actif)
    if str(gid) not in NIVEAUX_ICI or confirme or _fiche(str(gid), str(uid)).get("debutant"):
        return rangs
    for r in rangs:
        for i, b in enumerate(r.get("components") or []):
            if str(b.get("custom_id") or "") == f"essai:ok:{uid}":
                r["components"][i] = {"type": 2, "style": 3, "label": "Passer Débutant",
                                      "custom_id": f"essai:deb:{uid}", "emoji": {"name": "🌱"}}
    return rangs


def _clic_debutant(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """« 🌱 Passer Débutant » (ou un vieux « Confirmer » sur un VA en essai) ;
    None quand ce n'est pas ce clic-là."""
    cid = str(((p or {}).get("data") or {}).get("custom_id") or "")
    gid = str((p or {}).get("guild_id") or "")
    if (p or {}).get("type") != 3 or gid not in NIVEAUX_ICI:
        return None
    if not (cid.startswith("essai:deb:") or cid.startswith("essai:ok:")):
        return None
    uid = cid.split(":", 2)[2]
    fiche = _fiche(gid, uid)
    if cid.startswith("essai:ok:") and (fiche.get("debutant") or fiche.get("confirme")):
        return None                        # « Confirmer » d'un débutant : le chemin d'avant
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")
    if not _est_manager_brut(gid, membre):
        return _ephemere("Seuls les managers et les helpers peuvent se servir de ces boutons.")
    if fiche.get("confirme"):
        return _ephemere("Ce VA est déjà confirmé.")
    if fiche.get("debutant"):
        return _ephemere("Ce VA est déjà débutant.")
    res = passer_debutant(gid, uid, par=qui)
    if not res["ok"]:
        return _ephemere("✕ " + res["erreur"])
    import liens_va as _lv
    rangs = boutons_va(uid, confirme=False, a_un_lien=bool(_lv.lien_de(gid, uid).get("public_url")),
                       gid=gid, lien_actif=_lv.est_actif(gid, uid))
    msg = p.get("message") or {}
    alerte = ("\n⚠️ Le badge 🧪 Essai n'a pas pu être retiré — à enlever à la main."
              if res.get("reste_essai") else "")
    if str(msg.get("id") or "") == str(fiche.get("menu") or ""):
        # le menu reposé en bas du ticket : son texte reste le sien
        data = {"content": _texte_menu(gid, uid) + alerte, "components": rangs}
    else:
        embeds = msg.get("embeds") or []
        if embeds:
            d = embeds[0].get("description") or ""
            d = "\n".join(l for l in d.split("\n") if "démarres en essai" not in l)
            embeds[0]["description"] = d.rstrip() + f"\n\n🌱 **VA débutant** — par <@{qui}>."
        data = {"embeds": embeds, "components": rangs,
                "content": (msg.get("content") or "") + f"\n🌱 Débutant par <@{qui}>." + alerte}
    data["allowed_mentions"] = {"parse": []}
    return {"type": 7, "data": data}


_traiter_sans_niveaux = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    rep = _clic_debutant(p)
    if rep is None:
        return _traiter_sans_niveaux(p)
    if rep.get("type") == 7:
        salon = str((p or {}).get("channel_id") or "")
        mid = str(((p or {}).get("message") or {}).get("id") or "")
        rangs = rep["data"]["components"]
        _en_fond(lambda: _jumeau(salon, mid, rangs))
    return rep


# Le niveau posé À LA MAIN (clic droit › Rôles dans Discord) vaut le bouton :
# propriétaire, 24/10/2026, « soit par rôle, soit dans le ticket, le manager
# peut faire ça ». Luigi, Bowser et Wario ne reçoivent pas les événements de
# Discord : les rôles sont relus à chaque tour des tickets. Le plus haut niveau
# porté décide (⭐ > 🌱 > 🧪) ; ceux du dessous, posés en trop, sont retirés
# comme le ferait le bouton ; la fiche suit, et le menu (accueil, et sa copie
# par le miroir) est redessiné. Un VA sans aucun rôle de niveau : rien ne
# bouge (on ne devine pas). Audit du 20/10/2026 : « rôles, tickets.json et
# accueils désaccordés après des gestes faits à la main ».
_ORDRE_NIVEAUX = ("confirme", "debutant", "essai")


def _ids_niveaux(gid: str) -> Dict[str, str]:
    """{niveau : id du rôle} en une lecture des rôles ; {} si l'un manque."""
    code, rep = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep, list):
        return {}
    cfg = _config()
    noms = {"confirme": str(cfg.get("role_confirme") or ROLE_CONFIRME_NOM),
            "debutant": str(cfg.get("role_debutant") or ROLE_DEBUTANT_NOM),
            "essai": str(cfg.get("role_essai") or ROLE_ESSAI_NOM)}
    par_nom = {str(r.get("name") or "").strip(): str(r.get("id")) for r in rep}
    ids = {n: par_nom.get(nom, "") for n, nom in noms.items()}
    return ids if all(ids.values()) else {}


def _niveau_fiche(f: Dict[str, Any]) -> str:
    if f.get("confirme"):
        return "confirme"
    if f.get("debutant"):
        return "debutant"
    return "essai" if f.get("essai") else ""


def synchroniser_niveaux(gid: str) -> Dict[str, Any]:
    """Un passage : chaque ticket du serveur prend le niveau de ses rôles.
    Rend {suivis: [(uid, avant, après)], nettoyes: [(uid, niveau retiré)],
    rates, ignore}. Liste ou rôles illisibles : rien n'est touché, et dit."""
    import liens_va as lv
    gid = str(gid)
    bilan: Dict[str, Any] = {"suivis": [], "nettoyes": [], "rates": [], "ignore": ""}
    ids = _ids_niveaux(gid)
    if not ids:
        bilan["ignore"] = "rôles de niveau introuvables"
        _dire(f"niveaux:{gid}", f"{gid} : rôles 🧪 / 🌱 / ⭐ introuvables — niveaux non suivis")
        return bilan
    # les porteurs de chaque niveau (la liste filtre par rôle) : un VA sans
    # aucun rôle de niveau n'y est pas, et c'est voulu
    roles_de: Dict[str, set] = {}
    for n in _ORDRE_NIVEAUX:
        membres = _par_la_liste(gid, ids[n], strict=True)
        if membres is None:
            bilan["ignore"] = "liste des membres illisible"
            return bilan
        for m in membres:
            if (m.get("user") or {}).get("id"):
                roles_de[str(m["user"]["id"])] = set(str(r) for r in (m.get("roles") or []))
    _dire(f"niveaux:{gid}", "")
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict) and not v.get("parti")}
    for cle, f in sorted(fiches.items()):
        uid = cle.split(":", 1)[1]
        rs = roles_de.get(uid)
        if rs is None:
            continue                       # parti : suivre_departs s'en occupe
        niveau = next((n for n in _ORDRE_NIVEAUX if ids[n] in rs), "")
        if not niveau:
            continue
        for n in _ORDRE_NIVEAUX[_ORDRE_NIVEAUX.index(niveau) + 1:]:
            if ids[n] in rs:
                c, _r = _api("DELETE", f"/guilds/{gid}/members/{uid}/roles/{ids[n]}")
                if c in (200, 204, 404):
                    bilan["nettoyes"].append((uid, n))
                else:
                    bilan["rates"].append(f"{uid} : {n} non retiré (HTTP {c})")
        avant = _niveau_fiche(f)
        if niveau == avant:
            continue
        maintenant = int(time.time())
        with _VERROU:
            d = _etat()
            g = (d.get("tickets") or {}).get(cle)
            if not isinstance(g, dict):
                continue
            if niveau == "confirme":
                g["confirme"] = g.get("confirme") or {"par": "role", "quand": maintenant}
                g["essai"] = False
            elif niveau == "debutant":
                g.pop("confirme", None)
                g["debutant"] = g.get("debutant") or {"par": "role", "quand": maintenant}
                g["essai"] = False
            else:
                g.pop("confirme", None)
                g.pop("debutant", None)
                g["essai"] = True
            _ecrire_etat(d)
        bilan["suivis"].append((uid, avant, niveau))
        salon, mid = str(f.get("salon") or ""), str(f.get("accueil") or "")
        if salon and mid:
            rangs = boutons_va(uid, confirme=niveau == "confirme",
                               a_un_lien=bool(lv.lien_de(gid, uid).get("public_url")),
                               gid=gid, lien_actif=lv.est_actif(gid, uid))
            c, _r = _api("PATCH", f"/channels/{salon}/messages/{mid}", json={"components": rangs})
            if c not in (200, 404):
                bilan["rates"].append(f"{uid} : menu non redessiné (HTTP {c})")
    if bilan["suivis"] or bilan["nettoyes"] or bilan["rates"]:
        print(f"[ticket] niveaux {gid} : {bilan['suivis']} ; retirés {bilan['nettoyes']}"
              + (f" ; ratés {bilan['rates']}" if bilan["rates"] else ""), flush=True)
    return bilan


# ─── le menu ramené en bas, chaque heure ────────────────────────────────
# Propriétaire, 25/10/2026 : « un truc qui renvoie le menu, toujours le menu
# d'accueil, généré toutes les heures, et remove les autres ». La nuit
# d'avant, ramener_menu lancé à la main avait posé les 35 copies d'Agency ;
# Twitter (25 tickets) et Threads (12) n'en avaient presque aucune. Chaque
# heure, chaque ticket en service passe par ramener_menu : déjà en bas, rien
# n'est écrit (pas de bruit) ; sinon, copie neuve en bas, l'ancienne retirée.
# Avant lui, le ménage : les copies du menu que la fiche ne connaît pas, et
# les avis « … a épinglé un message » de NOS bots — au relevé du 25/10, un
# sous chaque accueil épinglé (25 sur Twitter, 16 sur Threads, 35 sur
# Agency), et aucune copie orpheline. L'accueil, la copie de la fiche, les
# messages des membres, la carte numéro et les avis posés par un humain ne
# sont jamais touchés.
MENUS_HEURE_ICI = NUMERO_DANS_MENU
MENUS_HEURE_S = 3600
#: une fois par jour, le ménage relit tout le ticket (les avis du 22/10 sont
#: loin au-dessus) ; les autres heures, les derniers messages suffisent
MENAGE_PROFOND_S = 86400
MENAGE_DERNIERS = 50
#: nos bots : Yoshi (principal) et Peach (admin) manquent à
#: verif_discord.bots(), qui ne tient que les bots REST ; Bowser y vient de la
#: config (absente, son id manquait). verif_discord.bots() s'y ajoute : un bot
#: remplacé est reconnu sans toucher ici.
BOTS_CONNUS = {"1505416430840189041",     # Yoshi
               "1509505792666108074",     # Peach
               "1552153790701117480",     # Luigi (Twitter)
               "1552789379574145126",     # Bowser (Threads)
               "1552785601051365516"}     # Wario (Agency)
#: ramener_menu poste PUIS écrit la fiche : une copie de moins de 5 min n'est
#: jamais prise pour une orpheline (un clic peut être en train de la poser)
COPIE_JEUNE_S = 300
_PAS_TICKET_S = 1.0
_PAS_SUPPRESSION_S = 0.5
_MENUS_VU: Dict[str, float] = {}
_PROFOND_VU: Dict[str, float] = {}
_MENUS_EN_COURS: set = set()


def _nos_bots() -> set:
    import verif_discord as vd
    return ({str(b.get("app_id") or "") for b in vd.bots()} | BOTS_CONNUS) - {""}


def _age_message_s(mid: Any, maintenant: Optional[float] = None) -> float:
    """L'âge d'un message, lu dans son id (l'heure Discord y est écrite)."""
    try:
        return (maintenant or time.time()) - ((int(mid) >> 22) + 1420070400000) / 1000
    except (TypeError, ValueError):
        return 0.0


def est_copie_du_menu(m: Dict[str, Any], bots: set) -> bool:
    """Une copie du menu : de nos bots, « 📋 Menu » en tête, des boutons. La
    carte numéro (composants v2, sans texte) et l'accueil (un encart) n'en
    sont pas."""
    return (str((m.get("author") or {}).get("id") or "") in bots
            and m.get("type") in (0, 19) and bool(m.get("components"))
            and str(m.get("content") or "").startswith("📋 **Menu**"))


def _menage_ticket(gid: str, uid: str, salon: str, bots: set,
                   profond: bool = False) -> Dict[str, int]:
    """Retire de `salon` les copies du menu que la fiche ne connaît pas et les
    avis d'épingle de nos bots. Rend {copies, avis, rates, absent}."""
    out = {"copies": 0, "avis": 0, "rates": 0, "absent": 0}
    avant, pages = "", 0
    while True:
        lim = 100 if profond else MENAGE_DERNIERS
        code, ms = _api("GET", f"/channels/{salon}/messages?limit={lim}"
                               + (f"&before={avant}" if avant else ""))
        if code != 200 or not isinstance(ms, list):
            # 404 : salon supprimé (entretenir_accueils s'en charge, une fois
            # par jour) — rien à y reposer
            out["absent" if code == 404 else "rates"] += 1
            if code != 404:
                print(f"[ticket] ménage du ticket de {uid} : lecture refusée (HTTP {code})",
                      flush=True)
            return out
        # relue à chaque page : une copie posée par un clic entre-temps
        f = _fiche(gid, uid)
        garder = {str(f.get("menu") or ""), str(f.get("accueil") or "")} - {""}
        for m in ms:
            mid = str(m.get("id") or "")
            if not mid or mid in garder or _age_message_s(mid) < COPIE_JEUNE_S:
                continue
            if m.get("type") == 6 and str((m.get("author") or {}).get("id") or "") in bots:
                quoi = "avis"
            elif est_copie_du_menu(m, bots):
                quoi = "copies"
            else:
                continue
            c, _r = _api("DELETE", f"/channels/{salon}/messages/{mid}")
            if c in (200, 204, 404):
                out[quoi] += 1
            else:
                out["rates"] += 1
                print(f"[ticket] ménage du ticket de {uid} : {mid} non retiré (HTTP {c})", flush=True)
            time.sleep(_PAS_SUPPRESSION_S)
        pages += 1
        if not profond or len(ms) < 100 or pages >= 50:
            return out
        avant = str(ms[-1].get("id") or "")
        time.sleep(_PAS_SUPPRESSION_S)


def ramener_menus(gid: str, profond: Optional[bool] = None) -> Dict[str, Any]:
    """Le tour de l'heure sur un serveur : ménage, puis ramener_menu, ticket
    par ticket. Un bilan court au journal, à chaque tour. Ne lève jamais."""
    gid = str(gid)
    bilan: Dict[str, Any] = {"tickets": 0, "ramene": 0, "deja": 0, "echec": [],
                             "sans_accueil": [], "copies": 0, "avis": 0, "rates": 0}
    if gid in _MENUS_EN_COURS:
        return bilan
    _MENUS_EN_COURS.add(gid)
    try:
        if profond is None:
            profond = time.time() - _PROFOND_VU.get(gid, 0) >= MENAGE_PROFOND_S
        if profond:
            _PROFOND_VU[gid] = time.time()
        bots = _nos_bots()
        fiches = sorted((k, dict(v)) for k, v in (_etat().get("tickets") or {}).items()
                        if str(k).startswith(f"{gid}:") and isinstance(v, dict)
                        and v.get("salon") and not v.get("parti"))
        for cle, f in fiches:
            uid = cle.split(":", 1)[1]
            if not f.get("accueil"):
                # pas d'accueil, pas de menu à recopier : dit, pas écarté
                bilan["sans_accueil"].append(uid)
                continue
            bilan["tickets"] += 1
            try:
                m = _menage_ticket(gid, uid, str(f["salon"]), bots, profond=profond)
                for k in ("copies", "avis", "rates"):
                    bilan[k] += m[k]
                if m["absent"]:
                    bilan["echec"].append(f"{uid} (salon introuvable)")
                    continue
            except Exception as e:                           # noqa: BLE001
                bilan["rates"] += 1
                print(f"[ticket] ménage du ticket de {uid} : {type(e).__name__}: {e}", flush=True)
            r = ramener_menu(gid, uid, str(f["salon"]))
            if r in ("ramene", "deja"):
                bilan[r] += 1
            else:
                bilan["echec"].append(uid)
            time.sleep(_PAS_TICKET_S)
        print(f"[ticket] menus de l'heure {gid} : {bilan['tickets']} ticket(s), "
              f"{bilan['ramene']} ramené(s) en bas, {bilan['deja']} déjà en bas"
              + (f", échecs {bilan['echec']}" if bilan["echec"] else "")
              + f" ; ménage{' complet' if profond else ''} : {bilan['copies']} copie(s) "
                f"orpheline(s), {bilan['avis']} avis d'épingle retiré(s)"
              + (f", {bilan['rates']} raté(s)" if bilan["rates"] else "")
              + (f" ; sans accueil : {bilan['sans_accueil']}" if bilan["sans_accueil"] else ""),
              flush=True)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menus de l'heure {gid} : {type(e).__name__}: {e}", flush=True)
    finally:
        _MENUS_EN_COURS.discard(gid)
    return bilan


# ─── 📤 Spoofer et ⬇️ Download (TRUST INSTAGRAM, 30/10/2026) ─────────────
# Propriétaire : les outils des salons perso de Youl4b dans le ticket, « je
# veux vraiment un ticket pour le VA comme maintenant », puis « vas-y ajoute
# dans trust agency ». Deux boutons de la rangée du VA (préfixe « outk: »,
# hors _BOUTONS_MANAGERS), juste avant « 📱 Numéro », qui reste le dernier
# (BOUTONS_VERSION 6) : 💳 · 📈 · 📤 · ⬇️ · 📱 — cinq, le plafond d'une
# rangée ; un bouton de plus déborderait sur une rangée (_deux_rangees) au
# lieu de faire refuser le menu. Enveloppe, et pas une ligne dans boutons_va :
# le patch du VPS 99-z-tickets-subs-total réécrit le corps d'origine. Le clic
# est à outils_tickets (traiter, plus haut, rend None pour « outk: »).
OUTILS_DANS_MENU = {AGENCY_IG_ID}
#: Le préfixe des clics servis par outils_tickets (il le lit ici).
OUTILS_PREFIXE = "outk:"
_boutons_va_sans_outils = boutons_va


def boutons_outils(uid: str) -> List[Dict[str, Any]]:
    """📤 Spoofer et ⬇️ Download. Décrits ICI, pas demandés à outils_tickets :
    quand la rangée venait de son import, un module absent ou cassé un instant
    (oublié d'un commit, poussé au suivant) donnait une rangée sans eux, que
    redessiner_boutons marquait pourtant à jour (BOUTONS_VERSION) — ni les
    accueils ni leurs copies ne les recevaient plus jamais. Le module ne sert
    que les clics : absent, un clic répond « réessaie », et ça remarche dès
    qu'il arrive, sans redessin."""
    return [{"type": 2, "style": 2, "label": "Spoofer", "emoji": {"name": "📤"},
             "custom_id": f"{OUTILS_PREFIXE}spf:{uid}"},
            {"type": 2, "style": 2, "label": "Download", "emoji": {"name": "⬇️"},
             "custom_id": f"{OUTILS_PREFIXE}dl:{uid}"}]


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,   # noqa: F811
               gid: str = "", lien_actif: bool = True):
    rangs = _boutons_va_sans_outils(uid, confirme=confirme, a_un_lien=a_un_lien,
                                    gid=gid, lien_actif=lien_actif)
    if str(gid) not in OUTILS_DANS_MENU:
        return rangs
    neufs = boutons_outils(str(uid))
    plats = [b for r in rangs for b in (r.get("components") or [])]
    deja = {str(b.get("custom_id") or "") for b in plats}
    neufs = [b for b in neufs if b["custom_id"] not in deja]
    if not neufs:
        return rangs
    i = next((k for k, b in enumerate(plats) if b.get("custom_id") == "numx:menu"), None)
    if i is None:                       # sans Numéro : au bout de la rangée du VA
        i = max([k + 1 for k, b in enumerate(plats)
                 if not str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)] or [0])
    plats[i:i] = neufs
    return _deux_rangees([{"type": 1, "components": plats}])


# ─── Un ramener_menu à la fois par ticket ────────────────────────────────
# Depuis les outils (30/10/2026), le menu est reposé après chaque livraison, de
# deux fils différents (le spoof dans un fil du site, le téléchargement sur la
# boucle de Yoshi), en plus du tour de l'heure et de 📱 Numéro. Deux appels
# en même temps lisaient tous deux « menu pas en bas », postaient chacun une
# copie et l'épinglaient, puis retiraient la même ancienne : la fiche ne
# gardait que la dernière, l'autre restait épinglée, orpheline, jusqu'au
# ménage — qui ne la voit plus derrière trente posts d'un « Tout ». Enveloppe
# plutôt que dans le corps : les appels du module (ramener_menus) passent par
# ce nom, donc par elle, et le corps garde ses lignes.
_VERROUS_MENU: Dict[str, threading.RLock] = {}
_ramener_menu_sans_verrou = ramener_menu


def ramener_menu(gid: str, uid: str, salon: str, en_dernier: bool = False) -> str:  # noqa: F811
    with _VERROU:
        verrou = _VERROUS_MENU.setdefault(str(salon), threading.RLock())
    with verrou:
        return _ramener_menu_sans_verrou(gid, uid, salon, en_dernier=en_dernier)


ramener_menu.__doc__ = _ramener_menu_sans_verrou.__doc__


# ─── 🎬 Contenu (TRUST INSTAGRAM, 30/10/2026) ───────────────────────────
# Propriétaire : le menu des identités US dans le ticket des VA de TRUST
# INSTAGRAM, le contenu livré « dans leur ticket de base » (« je trouve que
# c'est plutôt pas mal »). La rangée du VA est pleine (💳 · 📈 · 📤 · ⬇️ · 📱 :
# cinq, un sixième ferait refuser le menu entier) : le bouton a SA rangée,
# la 2e du VA, au-dessus de celle des managers. Toujours la sienne, même
# quand la première a de la place : le VA le retrouve au même endroit d'un
# ticket à l'autre. Enveloppe en fin de fichier, comme les outils : le patch
# du VPS 99-z-tickets-subs-total réécrit le corps d'origine. Le clic est à
# contenu_tickets (préfixes hors _BOUTONS_MANAGERS : traiter, plus haut, rend
# None pour eux). Twitter et Threads ne changent pas.
CONTENU_DANS_MENU = {AGENCY_IG_ID}
#: Les préfixes des clics servis par contenu_tickets (il les lit ici) : le
#: panneau et ses menus, puis le ✨ General.
CONTENU_PREFIXE = "cnt:"
CONTENU_GENERAL_PREFIXE = "cng:"
_boutons_va_sans_contenu = boutons_va


def bouton_contenu(uid: str) -> Dict[str, Any]:
    """« 🎬 Contenu ». Décrit ICI, comme 📤 et ⬇️ : la rangée ne dépend pas
    du module qui sert les clics (absent un instant, un clic répond
    « réessaie », et le menu, marqué à jour par BOUTONS_VERSION, garde son
    bouton)."""
    return {"type": 2, "style": 1, "label": "Contenu", "emoji": {"name": "🎬"},
            "custom_id": f"{CONTENU_PREFIXE}o:{uid}"}


#: « 📷 Mes comptes » (08/11/2026) : à côté de 🎬, sur les serveurs dont une
#: model reçoit les comptes de ses VA (comptes_tickets.MODELE, qui sert les
#: clics). Décrit ici pour la même raison que 🎬.
COMPTES_DANS_MENU = {AGENCY_IG_ID}
COMPTES_PREFIXE = "cpt:"


def bouton_comptes(uid: str) -> Dict[str, Any]:
    return {"type": 2, "style": 2, "label": "Mes comptes", "emoji": {"name": "📷"},
            "custom_id": f"{COMPTES_PREFIXE}o:{uid}"}


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,   # noqa: F811
               gid: str = "", lien_actif: bool = True):
    rangs = _boutons_va_sans_contenu(uid, confirme=confirme, a_un_lien=a_un_lien,
                                     gid=gid, lien_actif=lien_actif)
    if str(gid) not in CONTENU_DANS_MENU:
        return rangs
    bouton = bouton_contenu(str(uid))
    plats = [b for r in rangs for b in (r.get("components") or [])]
    if any(b.get("custom_id") == bouton["custom_id"] for b in plats):
        return rangs
    va = [b for b in plats if not str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)]
    chefs = [b for b in plats if str(b.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)]
    rangee = [bouton] + ([bouton_comptes(str(uid))] if str(gid) in COMPTES_DANS_MENU else [])
    # Cinq par rangée, cinq rangées au plus : Discord refuse le menu ENTIER
    # au-delà (VA, 🎬 📷, managers : trois aujourd'hui).
    lignes = ([va[i:i + 5] for i in range(0, len(va), 5)] + [rangee]
              + [chefs[i:i + 5] for i in range(0, len(chefs), 5)])
    return [{"type": 1, "components": l} for l in lignes if l]


# ─── Le menu en blocs et l'adresse USDC par réseau (04/11/2026) ──────────
# Propriétaire, devant le menu texte (« un petit bloc dégueulasse ») : « fais
# un truc plus carré », et pour l'adresse : « les virements sont en USDC,
# choisis en Solana ou en ETH », l'adresse « mais aussi le QR code si
# possible », le fichier visible « à tout moment » pour lui et pour le VA.
# Maquette validée le 04/11 (maquettes/menu_usdc_v1.png, « oui fais-la »),
# QR facultatif, « uniquement Twitter et Threads ».
#  - Le menu (la copie épinglée en bas du ticket) devient un message en
#    composants v2 : « 📋 Ton menu », son lien, sa page de stats (Twitter),
#    son paiement, puis les rangées de boutons de l'accueil. Les copies texte
#    d'avant sont reposées en v2 au premier tour (ramener_menu poste la neuve
#    puis retire l'ancienne) ; le ménage reconnaît les deux formes.
#  - 💳 : un éphémère « choisis ton réseau » (Solana / Ethereum), puis une
#    fenêtre : l'adresse, et le QR (facultatif) déposé dans la fenêtre même.
#  - Une carte « 💳 Paiement » épinglée dans le ticket : l'adresse entière,
#    son QR, Modifier et Copier l'adresse (sur téléphone, l'appui long prend
#    tout le message : le bouton rend l'adresse SEULE).
# Enveloppes en fin de fichier : les corps de boutons_va, traiter et
# _fenetre_adresse sont réécrits par des patchs du VPS (99-z-tickets-subs-
# total, zzzzz-usdc-modal) et restent tels quels. TRUST INSTAGRAM garde le
# menu texte et l'adresse Solana d'avant.
TWITTER_ID = "1445108485090971710"
THREADS_ID = "1498948161039896586"
MENU_V2 = {TWITTER_ID, THREADS_ID, POLE_TWITTER_FR_ID}
USDC_RESEAUX_ICI = {TWITTER_ID, THREADS_ID, POLE_TWITTER_FR_ID}
#: le drapeau de MESSAGE des composants v2 (FICHIERS, plus haut, est la
#: permission ATTACH_FILES, de même valeur)
V2 = 1 << 15
EPHEMERE = 64
TITRE_MENU_V2 = "## 📋 Ton menu"
TITRE_CARTE_USDC = "## 💳 Paiement"
_ACCENT_MENU = {TWITTER_ID: 0x1D9BF0, THREADS_ID: 0x5865F2, POLE_TWITTER_FR_ID: 0x1D9BF0}
_PLATEFORME = {TWITTER_ID: "Twitter", THREADS_ID: "Threads", POLE_TWITTER_FR_ID: "Twitter"}
USDC_ICONE = "usdc/usdc.png"
USDC_QR_DOSSIER = DATA_DIR / "usdc_qr"
USDC_QR_MAX = 8 * 1024 * 1024
_RESEAU_COURT = {"sol": "solana", "eth": "ethereum"}
# « Mets aussi une icône Solana et ETH » (04/11) : un bouton ne prend qu'un
# emoji. Ceux-ci sont des emojis d'APPLICATION, créés sur le bot de chaque
# serveur (un emoji d'application ne sert qu'à elle : ceux de Yoshi ne
# marchent pas pour Luigi ni Bowser), une fois, en fond ; en attendant, 🟣 / 💎.
USDC_EMOJIS = {"solana": ("usdc_solana", "usdc/solana.png", "🟣"),
               "ethereum": ("usdc_ethereum", "usdc/ethereum.png", "💎")}
USDC_EMOJIS_FICHIER = DATA_DIR / "usdc_emojis.json"
#: un essai de création par application et par heure au plus
USDC_EMOJIS_ESSAI_S = 3600
_EMOJIS_ESSAIS: Dict[str, float] = {}


def _app_du_serveur(gid: str) -> str:
    try:
        import verif_discord as vd
        return str((vd.bot_du_serveur(str(gid)) or {}).get("app_id") or "")
    except Exception:                                        # noqa: BLE001
        return ""


def _id_emoji(gid: str, reseau: str) -> str:
    app = _app_du_serveur(gid)
    nom = USDC_EMOJIS.get(reseau, ("", "", ""))[0]
    d = safe_json.load(USDC_EMOJIS_FICHIER, default={}) or {}
    return str(((d.get(app) or {}) if isinstance(d, dict) else {}).get(nom) or "")


def _creer_emojis_usdc(gid: str, app: str) -> None:
    """Les emojis Solana / Ethereum sur l'application `app` : relus s'ils y
    sont déjà (même nom), créés sinon, notés dans USDC_EMOJIS_FICHIER."""
    import base64
    import verif_discord as vd
    try:
        with vd.sur_serveur(gid):
            code, rep = vd.api("GET", f"/applications/{app}/emojis", gid=gid)
            items = rep.get("items") if isinstance(rep, dict) else rep
            if code != 200 or not isinstance(items, list):
                print(f"[usdc] emojis de l'application {app} illisibles (HTTP {code})", flush=True)
                return
            ids = {str(e.get("name")): str(e.get("id")) for e in items if isinstance(e, dict)}
            for _reseau, (nom, rel, _repli) in USDC_EMOJIS.items():
                if nom in ids:
                    continue
                b64 = base64.b64encode((Path(__file__).resolve().parent / "static" / rel).read_bytes()).decode()
                if "YouLab" in b64:
                    # verif_discord.en_trust réécrit « YouLab » dans tout le
                    # JSON envoyé sur les serveurs TRUST : l'image serait abîmée
                    print(f"[usdc] emoji {nom} pas créé : son image contient « YouLab »", flush=True)
                    continue
                c2, r2 = vd.api("POST", f"/applications/{app}/emojis", gid=gid,
                                json={"name": nom, "image": "data:image/png;base64," + b64})
                if c2 in (200, 201) and isinstance(r2, dict) and r2.get("id"):
                    ids[nom] = str(r2["id"])
                else:
                    print(f"[usdc] emoji {nom} non créé sur {app} (HTTP {c2}) {str(r2)[:120]}", flush=True)
        with _VERROU:
            d = safe_json.load(USDC_EMOJIS_FICHIER, default={}) or {}
            d = d if isinstance(d, dict) else {}
            d[app] = {n: ids[n] for n, _r, _x in USDC_EMOJIS.values() if n in ids}
            safe_json.write(USDC_EMOJIS_FICHIER, d)
    except Exception as e:                                   # noqa: BLE001
        print(f"[usdc] emojis : {type(e).__name__}: {e}", flush=True)


def _emoji_reseau(gid: str, reseau: str, app_clic: str = "") -> Dict[str, Any]:
    """L'emoji du bouton : celui de l'application s'il existe, sinon le repli
    unicode, et la création lancée en fond (une fois par heure au plus). La
    réponse à un clic part au nom de l'application qui l'a REÇU : un vieux
    message posé par une autre (Siri sur Threads) n'a droit qu'au repli, un
    emoji d'une autre application ferait refuser toute la réponse."""
    nom, _rel, repli = USDC_EMOJIS.get(reseau, ("", "", "💳"))
    eid = _id_emoji(gid, reseau)
    if eid and (not app_clic or app_clic == _app_du_serveur(gid)):
        return {"name": nom, "id": eid}
    if eid:
        return {"name": repli}
    app = _app_du_serveur(gid)
    if app and time.time() - _EMOJIS_ESSAIS.get(app, 0) >= USDC_EMOJIS_ESSAI_S:
        _EMOJIS_ESSAIS[app] = time.time()
        _EN_FOND(lambda: _creer_emojis_usdc(str(gid), app))
    return {"name": repli}


def _emoji_texte(gid: str, reseau: str) -> str:
    """« <:usdc_solana:id> » dans un texte, "" tant qu'il n'existe pas."""
    eid = _id_emoji(gid, reseau)
    return f"<:{USDC_EMOJIS[reseau][0]}:{eid}> " if eid and reseau in USDC_EMOJIS else ""


def _icone_usdc() -> str:
    """L'adresse publique de l'icône (static/, versionnée) ; "" si absente :
    les cartes partent sans icône plutôt que pas du tout."""
    try:
        import hashlib
        import verif_discord as vd
        v = hashlib.md5((Path(__file__).resolve().parent / "static" / USDC_ICONE)
                        .read_bytes()).hexdigest()[:8]
        return f"{vd.SITE.rstrip('/')}/static/{USDC_ICONE}?v={v}"
    except Exception:                                        # noqa: BLE001
        return ""


def _paiement_court(gid: str, uid: str) -> str:
    import suivi_va
    e = suivi_va.paiement_de(gid, uid)
    if not e:
        return "Pas encore d'adresse"
    a = str(e["adresse"])
    return (f"USDC · {_emoji_texte(gid, e['reseau'])}{suivi_va.RESEAUX.get(e['reseau'], 'Solana')} · `{a[:4]}…{a[-4:]}`"
            + (" · QR ✅" if e.get("qr") else ""))


def _corps_menu(gid: str, uid: str, rangs: List[Dict[str, Any]], extra: str = "",
                avec_page: Optional[bool] = None) -> List[Dict[str, Any]]:
    """Les composants v2 du menu : un conteneur, rien d'autre. `rangs` : les
    rangées de l'accueil (le 💳 y est retiré : il devient le bouton de la
    section Paiement, un custom_id ne vit qu'une fois par message). Sans appel
    réseau : le tour des liens le recalcule à chaque passage. `avec_page` : la
    section « 📊 Tes stats » (par défaut : MENU_PAGE_STATS et tout menu v2 ;
    stats_va.lien ne rend rien hors de ses serveurs)."""
    gid, uid = str(gid), str(uid)
    blocs: List[Dict[str, Any]] = []
    entete = TITRE_MENU_V2
    try:
        if gid in RANGE_PAR_MODEL:
            # POLE TWITTER FR : le lien posé à la main pour la model de son
            # rôle (pole_twitter_fr), pas un lien de liens_va
            import pole_twitter_fr as _ptf
            l = _ptf.lien_menu(uid)
        else:
            import liens_va as lv
            l = lv.lien_de(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menu v2 : lien de {uid} illisible ({type(e).__name__}: {e})", flush=True)
        l = {}
    if l.get("numero") and l.get("pseudo"):
        entete += f"\n-# {_PLATEFORME.get(gid, 'VA')} VA {l['numero']} · @{l['pseudo']}"
    blocs.append({"type": 10, "content": entete})
    blocs.append({"type": 14, "divider": True, "spacing": 1})
    url = str(l.get("public_url") or "")
    parti = (_fiche(gid, uid) or {}).get("parti")
    attente = ""
    if url:
        # TRUST INSTAGRAM et ELITE (12/12/2026) : son lien n°1 sur preess.me
        # plutôt que l'adresse GetMySocial — « pour tout ce qu'Instagram […]
        # uniquement des pages qu'on a, nous, du niveau de OpenScale »
        try:
            import liens_preess as _lp
            if gid in _lp.SERVEURS:
                url = _lp.premier(gid, uid) or url
                if l.get("sans_gms") and not _lp.premier(gid, uid):
                    attente = "\n-# ⏳ Il s'active d'ici 10 minutes."
        except Exception as e:                               # noqa: BLE001
            print(f"[ticket] menu v2 : lien preess de {uid} illisible ({type(e).__name__}: {e})", flush=True)
    if url and not parti:
        if l.get("actif", True) is not False:
            blocs.append({"type": 9, "components": [{"type": 10, "content": f"**🔗 Ton lien**\n{url}{attente}"}],
                          "accessory": {"type": 2, "style": 5, "label": "Ouvrir", "url": url}})
        else:
            # lien coupé (04/11/2026, « mets un lien mais désactivé ») : ni son
            # adresse ni « Ouvrir », mais sa page de stats reste là, dessous
            blocs.append({"type": 10, "content": "**🔗 Ton lien**\n🚫 Désactivé pour le moment"})
        if (gid in MENU_PAGE_STATS or gid in MENU_V2) if avec_page is None else avec_page:
            try:
                import stats_va
                page = stats_va.lien(gid, uid)
                if not page and gid in RANGE_PAR_MODEL:
                    import pole_twitter_fr as _ptf
                    page = _ptf.lien_stats(uid)
            except Exception as e:                           # noqa: BLE001
                print(f"[ticket] menu v2 : page de stats de {uid} ({type(e).__name__}: {e})", flush=True)
                page = ""
            if page:
                blocs.append({"type": 9, "components": [{"type": 10, "content": "**📊 Tes stats**\nClics, subs et gains"}],
                              "accessory": {"type": 2, "style": 5, "label": "Voir ma page", "url": page}})
    plats = [b for r in rangs for b in (r.get("components") or []) if isinstance(b, dict)]
    usdc = next((b for b in plats if str(b.get("custom_id") or "").startswith("usdc:set:")), None)
    if usdc:
        court = _paiement_court(gid, uid)
        a_une = not court.startswith("Pas encore")
        blocs.append({"type": 9, "components": [{"type": 10, "content": f"**💳 Paiement**\n{court}"}],
                      "accessory": {"type": 2, "style": 2 if a_une else 1,
                                    "label": "Modifier" if a_une else "Ajouter",
                                    "emoji": {"name": "💳"}, "custom_id": usdc["custom_id"]}})
    blocs.append({"type": 14, "divider": True, "spacing": 1})
    for r in rangs:
        bs = [b for b in (r.get("components") or []) if b is not usdc]
        if bs:
            blocs.append({"type": 1, "components": bs})
    if extra:
        blocs.append({"type": 10, "content": extra[:1900]})
    return [{"type": 17, "accent_color": _ACCENT_MENU.get(gid, 0x5865F2), "components": blocs}]


def _empreinte(corps: Any) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(corps, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _noter_menu_v2(cle: str, mid: str, rangs: Any, corps: Any, pose: bool = False) -> None:
    """Note le menu v2 dans la fiche. `pose` : un menu NEUF (son id devient
    celui de la fiche) ; sinon seulement si la fiche pointe encore sur lui (un
    ramener_menu a pu en reposer un autre entre-temps). `corps` None :
    empreinte vide, le prochain tour le réécrit une fois (une réponse à un
    clic peut avoir été refusée par Discord)."""
    with _VERROU:
        d = _etat()
        g = (d.get("tickets") or {}).get(cle)
        if isinstance(g, dict) and (pose or str(g.get("menu") or "") == str(mid)):
            g["menu"], g["menu_v2"] = str(mid), 1
            g["menu_rangs"] = _sans_ids(rangs)
            g["menu_empreinte"] = _empreinte(corps) if corps is not None else ""
            g.pop("menu_texte", None)
            _ecrire_etat(d)


def _premier_texte_v2(m: Dict[str, Any]) -> str:
    for c in (m.get("components") or []):
        if isinstance(c, dict) and c.get("type") == 17:
            for x in (c.get("components") or []):
                if isinstance(x, dict) and x.get("type") == 10:
                    return str(x.get("content") or "")
                if isinstance(x, dict) and x.get("type") == 9:
                    for y in (x.get("components") or []):
                        if isinstance(y, dict) and y.get("type") == 10:
                            return str(y.get("content") or "")
            return ""
    return ""


_est_copie_du_menu_texte = est_copie_du_menu


def est_copie_du_menu(m: Dict[str, Any], bots: set) -> bool:   # noqa: F811
    """Une copie du menu, texte (d'avant le 04/11/2026) ou v2 : de nos bots,
    v2, et « 📋 Ton menu » en tête. La carte 💳 Paiement, la carte numéro et
    la carte Outlook n'en sont pas."""
    if _est_copie_du_menu_texte(m, bots):
        return True
    return (str((m.get("author") or {}).get("id") or "") in bots
            and m.get("type") in (0, 19) and bool(int(m.get("flags") or 0) & V2)
            and _premier_texte_v2(m).startswith(TITRE_MENU_V2))


def _ramener_menu_v2(gid: str, uid: str, salon: str, en_dernier: bool = False) -> str:
    """ramener_menu (plus haut) pour MENU_V2 : mêmes règles (« deja » s'il est
    en bas avec seulement des messages de bots dessous, sinon reposé puis
    l'ancien retiré), mais en v2. Une copie texte trouvée est reposée en v2,
    jamais modifiée (le PATCH d'un texte en v2 serait refusé). Ne lève jamais."""
    try:
        import verif_discord as vd
        gid, uid, salon = str(gid), str(uid), str(salon)
        cle = f"{gid}:{uid}"
        f = (_etat().get("tickets") or {}).get(cle) or {}
        if not salon or str(f.get("salon") or "") != salon:
            print(f"[ticket] menu : {salon} n'est pas le ticket de {uid}", flush=True)
            return "echec"
        with vd.sur_serveur(gid):
            rangs = _rangs_du_menu(gid, uid, f, salon)
            if not rangs:
                return "echec"
            rangs = _sans_ids(rangs)
            corps = _corps_menu(gid, uid, rangs)
            copie, accueil = str(f.get("menu") or ""), str(f.get("accueil") or "")
            code, ms = _api("GET", f"/channels/{salon}/messages?limit=10")
            for m in (ms if code == 200 and isinstance(ms, list) else []):
                if str(m.get("id")) in {copie, accueil} - {""}:
                    if str(m["id"]) != copie and not (copie and f.get("menu_v2")):
                        # l'accueil en bas et pas encore de menu en blocs
                        # (04/11/2026) : il n'en tenait pas lieu — sans page
                        # de stats ni paiement, le VA n'avait pas « 📊 Tes
                        # stats » ; le menu est posé dessous
                        break
                    if str(m["id"]) == copie:
                        if not (int(m.get("flags") or 0) & V2) or not f.get("menu_v2"):
                            break            # copie texte : reposée en v2 ci-dessous
                        if f.get("menu_empreinte") != _empreinte(corps):
                            c2, _r = _api_reseau("PATCH", f"/channels/{salon}/messages/{copie}",
                                                 json={"components": corps,
                                                       "allowed_mentions": {"parse": []}})
                            if c2 == 200:
                                _noter_menu_v2(cle, copie, rangs, corps)
                    return "deja"
                if en_dernier or not (m.get("author") or {}).get("bot") or m.get("type") == 6:
                    break
            code, rep = _api("POST", f"/channels/{salon}/messages",
                             json={"flags": V2, "components": corps,
                                   "allowed_mentions": {"parse": []}})
            if code not in (200, 201) or not isinstance(rep, dict) or not rep.get("id"):
                print(f"[ticket] menu v2 de {uid} non reposé (HTTP {code}) {str(rep)[:120]}", flush=True)
                return "echec"
            neuf = str(rep["id"])
            _noter_menu_v2(cle, neuf, rangs, corps, pose=True)
            _epingler_sans_avis(salon, neuf)
            if copie:
                _api("DELETE", f"/channels/{salon}/messages/{copie}")
        return "ramene"
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] menu v2 de {uid} : {type(e).__name__}: {e}", flush=True)
        return "echec"


_ramener_menu_texte = _ramener_menu_sans_verrou


def _ramener_menu_sans_verrou(gid: str, uid: str, salon: str,   # noqa: F811
                              en_dernier: bool = False) -> str:
    if str(gid) in MENU_V2:
        return _ramener_menu_v2(gid, uid, salon, en_dernier=en_dernier)
    return _ramener_menu_texte(gid, uid, salon, en_dernier=en_dernier)


def _maj_menu_v2(gid: str, uid: str, rangs: Any = None, f: Optional[Dict[str, Any]] = None) -> int:
    """Remet le menu v2 de ce VA à jour sur place, sur ses rangées gardées (ou
    `rangs`) ; rien n'est envoyé s'il n'a pas bougé. Rend le code HTTP (0 :
    rien à faire)."""
    gid, uid = str(gid), str(uid)
    f = f if f is not None else _fiche(gid, uid)
    if gid not in MENU_V2 or not f.get("menu") or not f.get("menu_v2"):
        return 0
    rangs = _sans_ids(rangs) if rangs is not None else (f.get("menu_rangs") or [])
    if not rangs:
        return 0
    corps = _corps_menu(gid, uid, rangs)
    if f.get("menu_empreinte") == _empreinte(corps) and rangs == f.get("menu_rangs"):
        return 0
    code, _r = _api_reseau("PATCH", f"/channels/{f.get('salon')}/messages/{f['menu']}",
                           json={"components": corps, "allowed_mentions": {"parse": []}})
    if code == 200:
        _noter_menu_v2(f"{gid}:{uid}", str(f["menu"]), rangs, corps)
    elif code == 404:
        with _VERROU:
            d = _etat()
            g = (d.get("tickets") or {}).get(f"{gid}:{uid}")
            if isinstance(g, dict) and str(g.get("menu") or "") == str(f["menu"]):
                for k in ("menu", "menu_v2", "menu_rangs", "menu_empreinte", "menu_texte"):
                    g.pop(k, None)
                _ecrire_etat(d)
    return code


_miroir_texte = _miroir


def _miroir(chemin: str, rangs: Any) -> None:   # noqa: F811
    """La copie suit l'accueil (plus haut) ; une copie v2 reçoit ses blocs."""
    morceaux = chemin.strip("/").split("/")
    if len(morceaux) == 4 and morceaux[0] == "channels" and morceaux[2] == "messages":
        salon, mid = morceaux[1], morceaux[3]
        for cle, f in (_etat().get("tickets") or {}).items():
            if (isinstance(f, dict) and str(f.get("accueil") or "") == mid and f.get("menu")
                    and str(f.get("salon") or "") == salon):
                gid, _sep, uid = str(cle).partition(":")
                if gid in MENU_V2 and f.get("menu_v2"):
                    _maj_menu_v2(gid, uid, rangs, f)
                    return
                break
    return _miroir_texte(chemin, rangs)


_rafraichir_menus_texte = rafraichir_menus


def rafraichir_menus(gid: str) -> Dict[str, Any]:   # noqa: F811
    """Le tour des liens (plus haut) ; sur MENU_V2, les menus v2 recalculés
    sur leurs rangées gardées, sans appel tant que rien n'a bougé. Les copies
    texte attendent le tour de l'heure, qui les repose en v2."""
    gid = str(gid)
    if gid not in MENU_V2:
        return _rafraichir_menus_texte(gid)
    bilan: Dict[str, Any] = {"faits": [], "partis": [], "rates": []}
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict) and v.get("menu")
              and v.get("menu_v2")}
    for cle, f in fiches.items():
        uid = cle.split(":", 1)[1]
        code = _maj_menu_v2(gid, uid, None, f)
        if code == 200:
            bilan["faits"].append(uid)
        elif code == 404:
            bilan["partis"].append(uid)
        elif code:
            bilan["rates"].append(f"{uid} (HTTP {code})")
            if code == 429:
                break
    if bilan["faits"] or bilan["rates"]:
        print(f"[ticket] menus v2 {gid} : {len(bilan['faits'])} mis à jour"
              + (f", ratés : {bilan['rates']}" if bilan["rates"] else ""), flush=True)
    return bilan


# ─── 💳 : le réseau, l'adresse, le QR, la carte ──────────────────────────
def _droit_usdc(gid: str, uid: str, p: Dict[str, Any]) -> bool:
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")
    return qui == str(uid) or _est_manager_brut(gid, membre)


def _choix_reseau(gid: str, uid: str, app_clic: str = "") -> Dict[str, Any]:
    import suivi_va
    e = suivi_va.paiement_de(gid, uid)
    texte = "**Tes paiements arrivent en USDC**\nChoisis le réseau de ton portefeuille."
    if e:
        texte += f"\n-# Aujourd'hui : {_paiement_court(gid, uid)}"
    icone = _icone_usdc()
    haut = ({"type": 9, "components": [{"type": 10, "content": texte}],
             "accessory": {"type": 11, "media": {"url": icone}, "description": "USDC"}}
            if icone else {"type": 10, "content": texte})
    return {"type": 4, "data": {"flags": EPHEMERE | V2, "components": [
        {"type": 17, "accent_color": 0x2775CA, "components": [
            haut,
            {"type": 1, "components": [
                {"type": 2, "style": 1, "label": "Solana", "emoji": _emoji_reseau(gid, "solana", app_clic),
                 "custom_id": f"usdc:net:sol:{uid}"},
                {"type": 2, "style": 1, "label": "Ethereum (ERC-20)",
                 "emoji": _emoji_reseau(gid, "ethereum", app_clic),
                 "custom_id": f"usdc:net:eth:{uid}"}]}]}],
        "allowed_mentions": {"parse": []}}}


def _fenetre_usdc(gid: str, uid: str, court: str) -> Dict[str, Any]:
    import suivi_va
    reseau = _RESEAU_COURT.get(court, "solana")
    nom = suivi_va.RESEAUX[reseau]
    e = suivi_va.paiement_de(gid, uid)
    mini, maxi = (42, 42) if reseau == "ethereum" else (32, 44)
    champ = {"type": 4, "custom_id": "adresse", "style": 1, "min_length": mini,
             "max_length": maxi, "required": True,
             "placeholder": "0x… (42 caractères)" if reseau == "ethereum" else "32 à 44 caractères"}
    deja = str(e.get("adresse") or "")
    # la règle du patch zzzzz-usdc-modal : une valeur hors des longueurs fait
    # refuser la fenêtre entière par Discord
    if deja and e.get("reseau") == reseau and mini <= len(deja) <= maxi:
        champ["value"] = deja
    aide = ("USDC sur Ethereum (ERC-20) seulement, pas Base, Arbitrum, BNB ni Polygon"
            if reseau == "ethereum" else "Ton adresse Solana. Pas Tron, pas BNB")
    return {"type": 9, "data": {
        "custom_id": f"usdc:f2:{court}:{uid}",
        "title": f"USDC · réseau {nom}"[:45],
        "components": [
            {"type": 18, "label": f"Ton adresse {nom}"[:45], "description": aide[:100], "component": champ},
            {"type": 18, "label": "QR code de ton adresse (facultatif)",
             "description": "La capture de l'écran « Recevoir » de ton portefeuille",
             "component": {"type": 19, "custom_id": "qr", "min_values": 0, "max_values": 1,
                           "required": False}}]}}


def _image_qr(octets: bytes) -> bytes:
    """Le QR réencodé en PNG : plus léger, et sans l'EXIF d'une photo de
    téléphone (sa position GPS)."""
    import io
    from PIL import Image
    try:
        import pillow_heif                                   # noqa: F401
        pillow_heif.register_heif_opener()
    except Exception:                                        # noqa: BLE001
        pass
    im = Image.open(io.BytesIO(octets))
    im.load()
    if max(im.size) > 1600:
        im.thumbnail((1600, 1600))
    if im.mode not in ("RGB", "L"):
        fond = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        fond.paste(im, mask=im.split()[-1])
        im = fond
    sortie = io.BytesIO()
    im.save(sortie, "PNG", optimize=True)
    return sortie.getvalue()


def _garder_qr(gid: str, uid: str, piece: Dict[str, Any]) -> Tuple[str, str]:
    """(chemin relatif à data/, "") ou ("", raison). Téléchargé TOUT DE SUITE :
    l'adresse signée d'une pièce jointe expire. Écrit à part, jamais par-dessus
    un QR d'avant (rien n'est effacé)."""
    import os
    import requests
    if not str(piece.get("content_type") or "").startswith("image/"):
        return "", "le QR doit être une image (une capture d'écran)"
    if int(piece.get("size") or 0) > USDC_QR_MAX:
        return "", "image trop lourde (8 Mo au plus)"
    try:
        r = requests.get(str(piece.get("url") or ""), timeout=(10, 60))
        if r.status_code != 200 or not r.content:
            return "", f"image illisible chez Discord (HTTP {r.status_code}), renvoie-la"
        if len(r.content) > USDC_QR_MAX:
            return "", "image trop lourde (8 Mo au plus)"
        png = _image_qr(r.content)
    except Exception as e:                                   # noqa: BLE001
        print(f"[usdc] QR de {uid} non lu : {type(e).__name__}: {str(e)[:160]}", flush=True)
        return "", "image non lue (envoie une capture PNG ou JPG)"
    USDC_QR_DOSSIER.mkdir(parents=True, exist_ok=True)
    nom = f"{gid}_{uid}_{int(time.time())}.png"
    dest = USDC_QR_DOSSIER / nom
    tmp = dest.with_suffix(".png.part")
    tmp.write_bytes(png)
    os.replace(tmp, dest)
    return f"usdc_qr/{nom}", ""


def _corps_carte_usdc(gid: str, uid: str, nom_qr: str = "") -> List[Dict[str, Any]]:
    import suivi_va
    e = suivi_va.paiement_de(gid, uid)
    reseau = suivi_va.RESEAUX.get(e.get("reseau") or "solana", "Solana")
    try:
        import liens_va as lv
        pseudo = str(lv.lien_de(gid, uid).get("pseudo") or "")
    except Exception:                                        # noqa: BLE001
        pseudo = ""
    tete = (f"{TITRE_CARTE_USDC}\n" + (f"@{pseudo} · " if pseudo else "")
            + f"USDC · réseau {_emoji_texte(gid, e.get('reseau') or 'solana')}**{reseau}**")
    icone = _icone_usdc()
    blocs: List[Dict[str, Any]] = [
        {"type": 9, "components": [{"type": 10, "content": tete}],
         "accessory": {"type": 11, "media": {"url": icone}, "description": "USDC"}}
        if icone else {"type": 10, "content": tete},
        {"type": 14, "divider": True, "spacing": 1},
        {"type": 10, "content": f"```\n{e.get('adresse') or '—'}\n```"}]
    if nom_qr:
        blocs.append({"type": 12, "items": [{"media": {"url": f"attachment://{nom_qr}"},
                                             "description": "QR code de l'adresse"}]})
    quand = time.strftime("%d/%m à %H:%M", time.localtime(int(e.get("quand") or time.time())))
    regle = ("Envoi en USDC sur Ethereum (ERC-20) uniquement." if e.get("reseau") == "ethereum"
             else "Envoi en USDC sur Solana uniquement.")
    blocs.append({"type": 10, "content": f"-# {regle} Mis à jour le {quand}."})
    blocs.append({"type": 1, "components": [
        {"type": 2, "style": 2, "label": "Modifier", "emoji": {"name": "✏️"}, "custom_id": f"usdc:set:{uid}"},
        {"type": 2, "style": 2, "label": "Copier l'adresse", "emoji": {"name": "📋"},
         "custom_id": f"usdc:copie:{uid}"}]})
    return [{"type": 17, "accent_color": 0x23A55A, "components": blocs}]


def poser_carte_usdc(gid: str, uid: str) -> str:
    """La carte 💳 Paiement du VA dans son ticket, épinglée : refaite sur
    place, ou reposée si elle a disparu. "" si tout va bien, sinon pourquoi."""
    import verif_discord as vd
    import suivi_va
    gid, uid = str(gid), str(uid)
    f = _fiche(gid, uid)
    salon = str(f.get("salon") or "")
    if not salon:
        return "pas de ticket"
    e = suivi_va.paiement_de(gid, uid)
    if not e:
        return "pas d'adresse"
    octets, nom = b"", ""
    if e.get("qr"):
        try:
            octets = (DATA_DIR / str(e["qr"])).read_bytes()
            nom = f"qr_{uid}_{int(e.get('qr_quand') or 0)}.png"
        except OSError as ex:
            print(f"[usdc] QR de {uid} illisible ({ex}) : carte sans image", flush=True)
            octets, nom = b"", ""
    corps = _corps_carte_usdc(gid, uid, nom)
    with vd.sur_serveur(gid):
        mid = str(f.get("carte_usdc") or "")
        if mid:
            if nom:
                code, _r = _api_reseau(
                    "PATCH", f"/channels/{salon}/messages/{mid}",
                    data={"payload_json": json.dumps({"components": corps,
                                                      "attachments": [{"id": 0, "filename": nom}]},
                                                     ensure_ascii=False)},
                    files={"files[0]": (nom, octets, "image/png")})
            else:
                code, _r = _api_reseau("PATCH", f"/channels/{salon}/messages/{mid}",
                                       json={"components": corps, "attachments": []})
            if code == 200:
                return ""
            if code != 404:
                return f"carte non modifiée (HTTP {code})"
        base = {"flags": V2, "components": corps, "allowed_mentions": {"parse": []}}
        if nom:
            code, rep = _api_reseau(
                "POST", f"/channels/{salon}/messages",
                data={"payload_json": json.dumps(dict(base, attachments=[{"id": 0, "filename": nom}]),
                                                 ensure_ascii=False)},
                files={"files[0]": (nom, octets, "image/png")})
        else:
            code, rep = _api_reseau("POST", f"/channels/{salon}/messages", json=base)
        if code not in (200, 201) or not isinstance(rep, dict) or not rep.get("id"):
            return f"carte non posée (HTTP {code})"
        neuf = str(rep["id"])
        with _VERROU:
            d = _etat()
            g = (d.get("tickets") or {}).get(f"{gid}:{uid}")
            if isinstance(g, dict):
                g["carte_usdc"] = neuf
                _ecrire_etat(d)
        _epingler_sans_avis(salon, neuf)
    return ""


def _recevoir_usdc(p: Dict[str, Any], gid: str, court: str, uid: str) -> Dict[str, Any]:
    import outils_tickets as ot
    import suivi_va
    reseau = _RESEAU_COURT.get(court, "solana")
    champs = ot._champs((p.get("data") or {}).get("components"))
    qui = str((((p.get("member") or {}).get("user")) or {}).get("id") or "")
    r = suivi_va.poser_adresse(gid, uid, str(champs.get("adresse") or ""), reseau, par=qui, strict=True)
    if not r.get("ok"):
        return _ephemere("✕ " + str(r.get("erreur") or "adresse refusée"))
    ids = [str(x) for x in (champs.get("qr") or []) if x]
    pieces = ((p.get("data") or {}).get("resolved") or {}).get("attachments") or {}
    piece = pieces.get(ids[0]) if ids else None
    jeton = str(p.get("token") or "")
    a = r["adresse"]

    def travail() -> None:
        note = ""
        try:
            if piece:
                chemin, raison = _garder_qr(gid, uid, piece)
                if not chemin:
                    note += f"\n⚠️ QR non enregistré : {raison}."
                elif not suivi_va.poser_qr(gid, uid, chemin, a):
                    note += "\n⚠️ QR non rattaché : l'adresse a changé entre-temps, renvoie-le."
            souci = poser_carte_usdc(gid, uid)
            if souci and souci != "pas de ticket":
                note += f"\n⚠️ Carte du ticket : {souci}."
            _maj_menu_v2(gid, uid)
        except Exception as e:                               # noqa: BLE001
            print(f"[usdc] {gid}:{uid} : {type(e).__name__}: {e}", flush=True)
            note += "\n⚠️ La carte du ticket n'a pas pu être refaite."
        _suite(jeton, f"✅ Adresse enregistrée : USDC · {suivi_va.RESEAUX[reseau]} · "
                      f"`{a[:6]}…{a[-4:]}`" + (" · QR ✅" if piece and not note.startswith("\n⚠️ QR") else "")
                      + "\nTes primes partiront là-dessus." + note, p)
    _EN_FOND(travail)
    return _differer()


def _usdc(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Les clics 💳 de USDC_RESEAUX_ICI ; None pour tout le reste (TRUST
    INSTAGRAM garde la fenêtre Solana d'avant, plus haut)."""
    gid = str((p or {}).get("guild_id") or "")
    if gid not in USDC_RESEAUX_ICI:
        return None
    t = (p or {}).get("type")
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if t == 3 and cid.startswith("usdc:set:"):
        uid = cid.split(":", 2)[2]
        if not _droit_usdc(gid, uid, p):
            return _ephemere("Seul ce VA peut renseigner son adresse.")
        return _choix_reseau(gid, uid, str(p.get("application_id") or ""))
    if t == 3 and cid.startswith("usdc:net:"):
        _a, _b, court, uid = (cid.split(":", 3) + ["", "", "", ""])[:4]
        if court not in _RESEAU_COURT or not uid:
            return _ephemere("Choix inconnu, reclique 💳.")
        if not _droit_usdc(gid, uid, p):
            return _ephemere("Seul ce VA peut renseigner son adresse.")
        return _fenetre_usdc(gid, uid, court)
    if t == 3 and cid.startswith("usdc:copie:"):
        import suivi_va
        uid = cid.split(":", 2)[2]
        if not _droit_usdc(gid, uid, p):
            return _ephemere("Réservé à ce VA et aux managers.")
        a = suivi_va.adresse_de(gid, uid)
        return {"type": 4, "data": {"content": a or "Pas encore d'adresse.", "flags": EPHEMERE}}
    if t == 5 and cid.startswith("usdc:f2:"):
        _a, _b, court, uid = (cid.split(":", 3) + ["", "", "", ""])[:4]
        if court not in _RESEAU_COURT or not uid:
            return _ephemere("Fenêtre inconnue, reclique 💳.")
        if not _droit_usdc(gid, uid, p):
            return _ephemere("Seul ce VA peut renseigner son adresse.")
        return _recevoir_usdc(p, gid, court, uid)
    return None


def _menu_v2_clique(p: Dict[str, Any]) -> Tuple[str, str]:
    """(gid, uid) si le message cliqué est un menu v2 d'un VA de MENU_V2 :
    celui de sa fiche, ou un ancien encore là (reconnu à son titre, le VA lu
    dans ses boutons)."""
    gid = str((p or {}).get("guild_id") or "")
    msg = (p or {}).get("message") or {}
    if gid not in MENU_V2 or not (int(msg.get("flags") or 0) & V2):
        return "", ""
    mid = str(msg.get("id") or "")
    for cle, f in (_etat().get("tickets") or {}).items():
        if isinstance(f, dict) and str(f.get("menu") or "") == mid and str(cle).startswith(gid + ":"):
            return gid, str(cle).split(":", 1)[1]
    if _premier_texte_v2(msg).startswith(TITRE_MENU_V2):
        cid = str(((p.get("data") or {}).get("custom_id")) or "")
        m = re.search(r":(\d+)$", cid)
        if m:
            return gid, m.group(1)
    return "", ""


_traiter_sans_usdc = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    """💳 par réseau d'abord ; puis le reste, et une réponse « sur place »
    (type 7 : ⭐ Confirmer, 🌱 Débutant, 🚫/✅ lien…) cliquée sur un menu v2
    est remise en blocs — les corps d'avant répondent en texte + rangées,
    qu'un message v2 refuse. Les enveloppes d'avant ont déjà recopié les
    rangées sur l'accueil."""
    try:
        rep = _usdc(p)
    except Exception as e:                                   # noqa: BLE001
        print(f"[usdc] clic : {type(e).__name__}: {e}", flush=True)
        return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
    if rep is not None:
        return rep
    rep = _traiter_sans_usdc(p)
    if not (isinstance(rep, dict) and rep.get("type") == 7
            and isinstance((rep.get("data") or {}).get("components"), list)):
        return rep
    gid, uid = _menu_v2_clique(p)
    if not gid:
        return rep
    data = rep.get("data") or {}
    rangs = _sans_ids([c for c in data["components"] if isinstance(c, dict) and c.get("type") == 1])
    if not rangs:
        return rep
    contenu = str(data.get("content") or "")
    extra = "\n".join(l for l in contenu.split("\n")
                      if l.strip() and not l.startswith(("📋", "🔗", "📊")))
    corps = _corps_menu(gid, uid, rangs, extra)
    # empreinte NON notée : Discord peut refuser la réponse (ou la recevoir
    # après 3 s) alors que le rôle est déjà posé ; le prochain tour réécrit le
    # menu une fois (et retire la ligne « ⭐ Confirmé par … »)
    _noter_menu_v2(f"{gid}:{uid}", str(((p.get("message") or {}).get("id")) or ""), rangs, None)
    return {"type": 7, "data": {"components": corps, "allowed_mentions": {"parse": []}}}


# ─── 📋 Le menu du salon commun de TRUST INSTAGRAM (04/11/2026) ──────────
# Propriétaire, devant les 🧰 OUTILS de YouCham : « j'aimerais bien que ça se
# passe comme ça maintenant pour Instagram aussi », et du menu en blocs de
# Twitter : « c'est good, parfait », « pour Instagram [...] ça peut être
# intéressant d'intégrer ça ». Le salon 📋・menu (outils_tickets, PANNEAUX)
# ouvre ce menu-ci, pour le seul cliqueur : son lien, sa page de stats, son
# paiement, 📈 Mes stats et 🎬 Contenu. 📤, ⬇️ et 📱 ont leur salon ; les
# boutons des managers restent au ticket. Le ticket, lui, ne change pas
# (« tu peux garder ce qu'il y a dans le ticket ») ; le 💳 garde la fenêtre
# Solana de TRUST INSTAGRAM (USDC_RESEAUX_ICI : Twitter et Threads seuls).
_PLATEFORME[AGENCY_IG_ID] = "Instagram"
_ACCENT_MENU[AGENCY_IG_ID] = 0xE1306C
#: Les boutons de la rangée du VA que ce menu garde. Plus de « 📈 Mes stats »
#: depuis le 05/11/2026 (propriétaire, capture de ce menu : « remove ici mes
#: stat ») : la section 📊 Tes stats et son « Voir ma page » restent.
_DANS_MENU_COMMUN = ("usdc:set:", CONTENU_PREFIXE, COMPTES_PREFIXE)


def menu_ephemere(gid: str, uid: str, avec_contenu: bool = True) -> Dict[str, Any]:
    """Le menu en blocs de ce VA, en éphémère (réponse au clic). Lève si sa
    fiche est illisible : outils_tickets répond alors « réessaie ».
    `avec_contenu` False : sans 🎬 ni 📷 (le cliqueur n'a pas de ticket :
    rien où livrer, et 📷 refuserait comme tout bouton du ticket)."""
    import liens_va as lv
    gid, uid = str(gid), str(uid)
    garder = _DANS_MENU_COMMUN if avec_contenu else tuple(
        x for x in _DANS_MENU_COMMUN if x not in (CONTENU_PREFIXE, COMPTES_PREFIXE))
    f = _fiche(gid, uid) or {}
    # _boutons_va_complets (fin du fichier) : la rangée d'avant TICKET_SANS ;
    # ce menu choisit les siens (_DANS_MENU_COMMUN)
    rangs = _boutons_va_complets(uid, confirme=bool(f.get("confirme")),
                                 a_un_lien=bool(lv.lien_de(gid, uid).get("public_url")),
                                 gid=gid, lien_actif=lv.est_actif(gid, uid))
    gardes = [b for r in rangs for b in (r.get("components") or [])
              if isinstance(b, dict) and str(b.get("custom_id") or "").startswith(garder)]
    rangs = [{"type": 1, "components": gardes[i:i + 5]} for i in range(0, len(gardes), 5)]
    return {"type": 4, "data": {"flags": EPHEMERE | V2,
                                "components": _corps_menu(gid, uid, rangs, avec_page=True),
                                "allowed_mentions": {"parse": []}}}


# ─── Le menu du ticket en blocs sur TRUST INSTAGRAM aussi (04/11/2026) ───
# Propriétaire, devant la copie texte du menu d'un ticket Instagram
# (« 📋 Menu », le lien, sept boutons en vrac) à côté de celle de Twitter :
# « je trouve vraiment le menu pas très carré [...] au niveau de Twitter [...]
# c'est ton menu, voilà, tranquille [...] quelque chose de sensiblement
# pareil, même s'il y a plus d'options ». Le même menu en blocs : lien, page
# de stats, paiement, puis les rangées de l'accueil (📈 📤 ⬇️ 📱, 🎬, celle
# des managers). Le 💳 garde la fenêtre Solana d'Instagram (USDC_RESEAUX_ICI
# inchangé) ; l'accueil ne change pas. Les copies texte sont reposées en v2
# au tour de l'heure (ramener_menus), comme sur Twitter le 04/11.
MENU_V2.add(AGENCY_IG_ID)
_recevoir_adresse_sans_menu = _recevoir_adresse


def _recevoir_adresse(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    """La fenêtre Solana d'avant (TRUST INSTAGRAM) ; une adresse enregistrée
    remet la section 💳 du menu en blocs à jour aussitôt — sinon il montrait
    « Pas encore d'adresse » jusqu'au tour suivant."""
    rep = _recevoir_adresse_sans_menu(p)
    gid = str((p or {}).get("guild_id") or "")
    cid = str((((p or {}).get("data") or {}).get("custom_id")) or "")
    if (gid in MENU_V2 and cid.startswith("usdc:form:") and isinstance(rep, dict)
            and str((rep.get("data") or {}).get("content") or "").startswith("✅")):
        uid = cid.split(":", 2)[2]
        try:
            _EN_FOND(lambda: _maj_menu_v2(gid, uid))
        except Exception as e:                               # noqa: BLE001
            print(f"[usdc] menu de {uid} non remis à jour : {type(e).__name__}: {e}", flush=True)
    return rep


# ─── Le ticket de TRUST INSTAGRAM allégé (05/11/2026) ────────────────────
# Propriétaire, captures du menu d'un ticket et de sa carte numéro à
# l'appui : « ça tu peux remove ici, le spoofer, le download, le truc mes
# stats et tout, ils sont dans outils ; garde bien contenu et passer
# débutant », puis « garder 💳 Paiement ». 📈 Mes stats, 📤 Spoofer,
# ⬇️ Download et 📱 Numéro ont leur place dans 🧰 OUTILS INSTAGRAM (📋・menu
# donne 📈 Mes stats, menu_ephemere lit _boutons_va_complets) ; le ticket
# garde son lien, sa page de stats, son 💳, 🎬 Contenu et la rangée des
# managers (🌱 Passer Débutant, le lien). La carte numéro du ticket part
# aussi (numeros_x_discord.CARTES_RETIREES). Enveloppe en dernier : chaque
# enveloppe d'avant ajoute ses boutons, celle-ci retire ceux du ticket, et
# les rangées gardent leur ordre (une rangée vidée disparaît).
# BOUTONS_VERSION 12 : les accueils déjà postés sont redessinés une fois
# (_sync_liens_va du site, toutes les 30 min), leurs copies en blocs suivent
# (_miroir). POUR LES REMETTRE : retirer le serveur de TICKET_SANS.
TICKET_SANS: Dict[str, Tuple[str, ...]] = {
    AGENCY_IG_ID: ("subs:total:", OUTILS_PREFIXE, "numx:menu"),
}
BOUTONS_VERSION = 12
_boutons_va_complets = boutons_va


def boutons_va(uid: str, confirme: bool = False, a_un_lien: bool = False,   # noqa: F811
               gid: str = "", lien_actif: bool = True):
    rangs = _boutons_va_complets(uid, confirme=confirme, a_un_lien=a_un_lien,
                                 gid=gid, lien_actif=lien_actif)
    retirer = TICKET_SANS.get(str(gid))
    if not retirer:
        return rangs
    out = []
    for r in rangs or []:
        bs = [b for b in (r.get("components") or [])
              if not str((b or {}).get("custom_id") or "").startswith(retirer)]
        if bs:
            out.append(dict(r, components=bs))
    return out


# ─── TRUST INSTAGRAM : le menu reste où il est (05/11/2026) ──────────────
# Propriétaire, une fois les outils dans 🧰 OUTILS INSTAGRAM : « ne renvoie
# plus le menu à chaque fois dans leur salon du coup ». Le menu en blocs du
# ticket (épinglé) n'est plus reposé en bas : ni après une livraison (📤 ⬇️
# 🎬, outils_tickets._ramener_menu), ni au tour de l'heure (ramener_menus,
# dont le ménage des copies orphelines et des avis d'épingle continue). Il
# est remis à jour SUR PLACE (_maj_menu_v2 : aucun message neuf). Un ticket
# sans menu en blocs (jamais posé, retiré à la main, ou encore une copie
# texte d'avant) en reçoit un, une fois — ensuite il ne bouge plus.
# POUR REVENIR : retirer le serveur de MENU_FIXE.
MENU_FIXE = {AGENCY_IG_ID}
_ramener_menu_qui_descend = ramener_menu


def ramener_menu(gid: str, uid: str, salon: str, en_dernier: bool = False) -> str:  # noqa: F811
    gid, uid, salon = str(gid), str(uid), str(salon)
    if gid in MENU_FIXE:
        f = _fiche(gid, uid)
        if f.get("menu") and f.get("menu_v2") and str(f.get("salon") or "") == salon:
            code = _maj_menu_v2(gid, uid, None, f)
            if code != 404:            # 404 : retiré à la main, oublié — reposé une fois
                return "deja"
    return _ramener_menu_qui_descend(gid, uid, salon, en_dernier=en_dernier)


ramener_menu.__doc__ = _ramener_menu_qui_descend.__doc__


# ─── 📄 Ta page : la page GetMySocial du VA, qu'il modifie (06/11/2026) ──
# Propriétaire : « je veux avoir 2 liens pour les VA, un direct et un landing
# page qu'ils peuvent modifier » — photo de profil et image de fond (il dépose
# des images : « les deux quoi »), nom et bio, texte du bouton ; essai sur lui
# seul d'abord (pages_va.PILOTE). Le menu en blocs porte une section
# « 📄 Ta page » sous « 🔗 Ton lien » : l'adresse et « ✏️ Modifier », qui
# ouvre UNE fenêtre (cinq cases, le maximum de Discord ; les images
# facultatives). Tout se fait en fond, la réponse dit le
# résultat ; GetMySocial est relu. « 📄 Créer » (manager) quand le VA a un
# lien direct et pas encore de page. Rien ne change pour qui n'est pas pilote.
PAGE_PREFIXE = "page:"


def _bouton_page(action: str, n: int, uid: str) -> str:
    """custom_id d'une page : « page:o:<uid> » pour la 1re (les menus déjà
    postés), « page:o2:<uid> » pour la 2e… — toujours fini par « :<uid> »
    (_menu_v2_clique le lit là)."""
    return f"{PAGE_PREFIXE}{action}{'' if int(n) <= 1 else int(n)}:{uid}"


def _sections_page(gid: str, uid: str, compact: bool = False) -> List[Dict[str, Any]]:
    """Les sections « 📄 » du menu : chaque page créée (adresse + ✏️ Modifier,
    ou « À reprendre » + 🔁 Réessayer, ou « Désactivée »), puis la suivante à
    créer (📄 Créer), une à la fois, jusqu'à pages_va.pages_max. Sur un
    serveur à places fixes (TRUST INSTAGRAM) : _sections_pages_fixes."""
    import pages_va as pv
    ticket = _fiche(gid, uid) or {}
    if not pv.ouverte(gid, uid) or ticket.get("parti"):
        return []                       # un VA parti : ni lien ni page dans son menu
    import liens_va as lv
    direct = lv.lien_de(gid, uid)
    if not direct.get("public_url"):
        return []
    if pv.sur_demande(gid):
        return _sections_pages_fixes(gid, uid, direct, compact=compact, ticket=ticket)
    # direct coupé : ses pages restent affichées, rien de neuf à créer
    # (pages_va.creer_page le refuse aussi)
    peut_creer = direct.get("actif", True) is not False
    out: List[Dict[str, Any]] = []
    m = pv.pages_max(gid)
    for n in range(1, m + 1):
        titre = "**📄 Ta page**" if m == 1 else f"**📄 Page {n}**"
        pg = pv.page_de(gid, pv.place(uid, n))
        if not pg.get("link_id"):
            if not peut_creer:
                break
            out.append({"type": 9, "components": [{"type": 10, "content": f"{titre}\n-# Pas encore créée"}],
                        "accessory": {"type": 2, "style": 1, "label": "Créer", "emoji": {"name": "📄"},
                                      "custom_id": _bouton_page("new", n, uid)}})
            break
        if pg.get("etat", "prete") != "prete":
            # création ratée (ou interrompue) : coupée ; on la reprend
            if not peut_creer:
                out.append({"type": 10, "content": f"{titre}\n🚫 Désactivée pour le moment"})
                break
            out.append({"type": 9, "components": [{"type": 10, "content": f"{titre}\n-# À reprendre"}],
                        "accessory": {"type": 2, "style": 1, "label": "Réessayer", "emoji": {"name": "🔁"},
                                      "custom_id": _bouton_page("new", n, uid)}})
            break
        if pg.get("actif", True) is False:
            out.append({"type": 10, "content": f"{titre}\n🚫 Désactivée pour le moment"})
            continue
        out.append({"type": 9, "components": [{"type": 10, "content": f"{titre}\n{pg.get('public_url')}"}],
                    "accessory": {"type": 2, "style": 2, "label": "Modifier", "emoji": {"name": "✏️"},
                                  "custom_id": _bouton_page("o", n, uid)}})
    return out


# ─── TRUST INSTAGRAM : page 1 = le lien + des pages à la demande (06/11/2026) ─
# Propriétaire, l'après-midi : 3 pages fixes par VA ; le soir : « il n'y a
# pas 3 pages d'un coup, il y a une seule page » — la page 1 est son lien
# principal (pages_va.LIEN_PAGE_1), ✏️ Page 1 y pose un look (brune, blonde,
# général). Il en demande d'autres, sans maximum, qu'un manager accepte ou
# refuse dans son ticket ; les pages acceptées (page 2, 3…) ont le choix du
# look et se modifient comme celle de Twitter. Le menu : un bloc « 📄 Tes
# pages » (page 1 = « ton lien », puis les adresses), les ✏️, puis ➕ / ⏳.
# Le mécanisme des places fixes (pages_va.FIXES) reste, sans serveur.
#: Au-delà, les ✏️ passent en liste déroulante (une rangée tient 5 boutons).
PAGES_BOUTONS_MAX = 5
#: Une liste déroulante tient 25 choix : les pages les plus récentes.
PAGES_LISTE_MAX = 25
#: Les pages acceptées listées dans « 📄 Tes pages » (les plus récentes) : un
#: message en composants v2 tient 4000 caractères de texte en tout.
PAGES_LISTEES_MAX = 20
#: Un message en composants v2 en tient 40 (tous, à toutes les profondeurs) :
#: au-delà, Discord refuse le message ENTIER (menu figé, éphémère en échec).
COMPOSANTS_MAX_V2 = 40
DEMANDE_PREFIXE = "pgd:"
_TEXTE_ETAT_PAGE = {"en_preparation": "⏳ en préparation", "a_reprendre": "⚠️ à reprendre",
                    "coupee": "🚫 désactivée", "sans_lien": "⚠️ lien incomplet"}


def _plage(ns: List[int]) -> str:
    a, b = min(ns), max(ns)
    return f"page {a}" if a == b else f"pages {a} à {b}"


#: Au plus deux listes ✏️ (50 pages modifiables), deux composants chacune :
#: au-delà de 25 pages acceptées, les plus anciennes n'avaient ni adresse
#: visible ni ✏️, sans un mot.
PAGES_LISTES_MAX = 2


def _sections_pages_fixes(gid: str, uid: str, l: Dict[str, Any], compact: bool = False,
                          sans_modifier: bool = False,
                          ticket: Optional[Dict[str, Any]] = None,
                          une_liste: bool = False) -> List[Dict[str, Any]]:
    """« 📄 Tes pages » : les places fixes puis les pages acceptées (adresse,
    ou ⏳ en préparation, ⚠️ à reprendre, 🚫 désactivée, ⚠️ lien incomplet) ;
    les ✏️ des pages modifiables — PAGES_BOUTONS_MAX boutons au plus, sinon
    (ou `compact`) PAGES_LISTES_MAX listes déroulantes de PAGES_LISTE_MAX
    (une seule avec `une_liste`), les pages laissées hors des listes dites
    par une ligne ; puis ➕ Demander une page, ou ⏳ Demande en attente, si
    le VA est en service (pages_va.en_service). Pas de ✏️ sur une place
    fixe : refusée aussi au clic (_page) et par pages_va.modifier_page."""
    import pages_va as pv
    reg = pv._lire()                    # une lecture pour tout le bloc (menus de tous les VA à chaque tour)
    sert, raison = pv.en_service(gid, uid, fiche=l, ticket=ticket)   # ticket déjà lu : pas relu ici
    hors = "" if sert else raison
    lignes = []
    acceptees = pv.places_acceptees(gid, uid, reg)
    montrees = acceptees[-PAGES_LISTEES_MAX:]
    etats = {n: pv.etat_place(gid, uid, n, reg, hors_service=hors)
             for n in list(range(1, pv.fixes(gid) + 1)) + acceptees}
    # un lien né dans OpenScale n'a pas de page GetMySocial : « ✏️ Page 1 » n'y
    # menait à rien, son ✏️ est sous « 🔗 Tes liens » (25/12/2026)
    a_page_1 = pv.lien_page_1(gid) and not l.get("sans_gms")
    page1 = a_page_1 and bool(pv.looks(gid))
    if a_page_1:
        # TRUST INSTAGRAM (06/11 au soir) : la page 1 est le lien principal,
        # son adresse est déjà sous « 🔗 Ton lien » — pas répétée
        sc = str(l.get("shortcode") or "") or str(l.get("public_url") or "").rstrip("/").rsplit("/", 1)[-1]
        coupe = l.get("actif", True) is False
        page1 = page1 and not coupe
        lignes.append("Page 1 · 🚫 désactivée" if coupe else f"Page 1 · ton lien 🔗 ({sc})")
    for n in list(range(1, pv.fixes(gid) + 1)) + montrees:
        etat, url = etats[n]
        lignes.append(f"Page {n} · {url if etat == 'prete' else _TEXTE_ETAT_PAGE.get(etat, etat)}")
    # les ✏️ sur TOUTES les pages acceptées prêtes, pas seulement les lignes
    # montrées : au-delà de PAGES_LISTEES_MAX, les plus anciennes n'étaient
    # plus modifiables depuis aucun menu (la liste en prend 25)
    modifiables = [(n, etats[n][1]) for n in acceptees if etats[n][0] == "prete" and pv.modifiable(gid, n)]
    if page1:
        modifiables = [(1, str(l.get("public_url") or ""))] + modifiables     # ✏️ Page 1 : le choix du look
    cachees = acceptees[:len(acceptees) - len(montrees)]
    if cachees:
        lignes.append(f"-# + {len(cachees)} page(s) plus ancienne(s) : {_plage(cachees)}")
    rangees: List[Dict[str, Any]] = []
    if modifiables and not sans_modifier:
        if len(modifiables) <= PAGES_BOUTONS_MAX and not compact:
            rangees.append({"type": 1, "components": [
                {"type": 2, "style": 2, "label": f"Page {n}", "emoji": {"name": "✏️"},
                 "custom_id": _bouton_page("o", n, uid)} for n, _u in modifiables]})
        else:
            recentes = sorted(modifiables, reverse=True)
            nb = 1 if une_liste else PAGES_LISTES_MAX
            for k in range(nb):
                tranche = recentes[k * PAGES_LISTE_MAX:(k + 1) * PAGES_LISTE_MAX]
                if not tranche:
                    break
                rangees.append({"type": 1, "components": [{
                    "type": 3, "custom_id": f"{PAGE_PREFIXE}sel{'' if k == 0 else k + 1}:{uid}",
                    "placeholder": ("✏️ Modifier une page" if k == 0
                                    else f"✏️ Plus anciennes ({_plage([n for n, _u in tranche])})"),
                    "min_values": 1, "max_values": 1,
                    "options": [{"label": f"Page {n}", "value": str(n),
                                 "description": u.split("://", 1)[-1][:100]} for n, u in tranche]}]})
            hors_listes = [n for n, _u in recentes[nb * PAGES_LISTE_MAX:]]
            if hors_listes:
                lignes.append(f"-# ✏️ {_plage(hors_listes)} : hors des listes "
                              f"(les {nb * PAGES_LISTE_MAX} plus récentes seulement)")
    out: List[Dict[str, Any]] = ([{"type": 10, "content": "**📄 Tes pages**\n" + "\n".join(lignes)}]
                                 if lignes else []) + rangees
    if sert:
        if pv.demande_en_attente(gid, uid, reg):
            bouton = {"type": 2, "style": 2, "label": "Demande en attente", "emoji": {"name": "⏳"},
                      "custom_id": f"{DEMANDE_PREFIXE}att:{uid}", "disabled": True}
        else:
            bouton = {"type": 2, "style": 1, "label": "Ajouter un lien", "emoji": {"name": "➕"},
                      "custom_id": f"{DEMANDE_PREFIXE}new:{uid}"}
        out.append({"type": 1, "components": [bouton]})
    return out


def _section_page(gid: str, uid: str) -> Optional[Dict[str, Any]]:
    """La première section « 📄 » (les essais d'avant les 3 pages)."""
    s = _sections_page(gid, uid)
    return s[0] if s else None


def _pages_dans_menu_commun(gid: Any) -> bool:
    """Le 📋・menu du salon commun porte « 📄 Tes pages », ses ✏️ et ➕ là où
    le VA demande ses liens (TRUST INSTAGRAM) — propriétaire, 07/12/2026,
    capture de ce menu : « tu peux ajouter l'option ajouter un lien en bas
    […] il demande un lien, moi j'ai une requête, et puis j'accepte ». La
    demande reste postée et tranchée dans son ticket. Ailleurs (Twitter), ce
    menu reste celui du 05/11 : lien, stats, 💳, 🎬."""
    import pages_va as pv
    return pv.sur_demande(gid)


_corps_menu_sans_page = _corps_menu


def _corps_menu(gid: str, uid: str, rangs: List[Dict[str, Any]], extra: str = "",   # noqa: F811
                avec_page: Optional[bool] = None) -> List[Dict[str, Any]]:
    corps = _corps_menu_sans_page(gid, uid, rangs, extra, avec_page)
    commun = bool(_MENU_COMMUN.get())
    if commun and not _pages_dans_menu_commun(gid):
        return corps                    # le 📋・menu du salon commun : sans les pages (voir menu_ephemere)
    try:
        sections = _sections_page(str(gid), str(uid))
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] menu de {uid} : {type(e).__name__}: {e}", flush=True)
        sections = []
    if not sections or not corps or not isinstance(corps[0].get("components"), list):
        return corps
    sections = _sections_dans_la_limite(str(gid), str(uid), corps, sections)
    blocs = corps[0]["components"]
    if commun and sections:
        # « ajouter l'option ajouter un lien en bas » : dans ce menu, ➕ (ou
        # ⏳) quitte le bloc 📄 et rejoint la dernière rangée, après 🎬 et 📷
        dernier = sections[-1]
        bts = dernier.get("components") or [] if dernier.get("type") == 1 else []
        if len(bts) == 1 and str(bts[0].get("custom_id") or "").startswith(DEMANDE_PREFIXE):
            sections = sections[:-1]
            bas = blocs[-1] if blocs and isinstance(blocs[-1], dict) else {}
            if bas.get("type") == 1 and 0 < len(bas.get("components") or []) < 5 \
                    and all(x.get("type") == 2 for x in bas["components"]):
                bas["components"].append(bts[0])
            else:
                blocs.append(dernier)

    def lien(b: Dict[str, Any]) -> bool:
        textes = [b.get("content")] + [x.get("content") for x in b.get("components") or []
                                       if isinstance(x, dict)]
        return any(str(t or "").startswith("**🔗 Ton lien**") for t in textes)
    i = next((k + 1 for k, b in enumerate(blocs) if isinstance(b, dict) and lien(b)), None)
    i = i if i is not None else min(2, len(blocs))
    blocs[i:i] = sections
    return corps


def _sections_dans_la_limite(gid: str, uid: str, corps: List[Dict[str, Any]],
                             sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les sections 📄, réduites tant que le menu dépasserait COMPOSANTS_MAX_V2 :
    les ✏️ en listes déroulantes, puis une seule liste (dit au journal, la
    ligne « hors des listes » nomme les autres), puis sans ✏️ (dit), puis
    rien (dit aussi) — un menu sans ses pages vaut mieux qu'un menu refusé."""
    import contenu_tickets as ct
    base = ct.compter(corps)
    if base + ct.compter(sections) <= COMPOSANTS_MAX_V2:
        return sections
    import pages_va as pv
    if pv.sur_demande(gid):
        import liens_va as lv
        l = lv.lien_de(gid, uid)
        for reduit in ({"compact": True}, {"compact": True, "une_liste": True},
                       {"compact": True, "sans_modifier": True}):
            s = _sections_pages_fixes(gid, uid, l, **reduit)
            if base + ct.compter(s) <= COMPOSANTS_MAX_V2:
                if reduit.get("sans_modifier") or reduit.get("une_liste"):
                    print(f"[page] menu de {gid}:{uid} : "
                          + ("sans ✏️" if reduit.get("sans_modifier") else "une seule liste ✏️")
                          + f" (sinon plus de {COMPOSANTS_MAX_V2} composants)", flush=True)
                return s
    print(f"[page] menu de {gid}:{uid} : sections 📄 retirées ({base} + {ct.compter(sections)} composants, "
          f"{COMPOSANTS_MAX_V2} au plus)", flush=True)
    return []


def fenetre_page(gid: str, uid: str, n: int = 1,
                 champs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """La fenêtre « Ma page » : photo (facultative), nom, bio, texte du
    bouton, image de fond (facultative) — cinq composants, le maximum d'une
    fenêtre (la couleur du fond a laissé sa case à l'image, 06/11).
    Un texte prérempli trop long ferait refuser la fenêtre entière : il n'est
    prérempli que s'il tient."""
    import pages_va as pv
    # `champs` : ce que le VA a déjà écrit, quand ce n'est pas une page de
    # pages_va (la page 1 de TRUST INSTAGRAM, son lien principal)
    c = champs if champs is not None else (pv.page_de(gid, pv.place(uid, n)).get("champs") or {})

    def texte(cid: str, label: str, longueur: int, style: int) -> Dict[str, Any]:
        comp: Dict[str, Any] = {"type": 4, "custom_id": cid, "style": style, "max_length": longueur,
                                "required": False}
        v = str(c.get(cid) or "")
        if v and len(v) <= longueur:
            comp["value"] = v
        return {"type": 18, "label": label, "component": comp}
    # « Ma page 2 » sur TRUST INSTAGRAM, dont les pages_max (sans VA) valent 1
    titre = "Ma page" if pv.pages_max(gid) <= 1 and int(n) <= 1 and not pv.lien_page_1(gid) else f"Ma page {n}"
    return {"type": 9, "data": {"custom_id": _bouton_page("f", n, uid), "title": titre, "components": [
        {"type": 18, "label": "Photo de profil", "description": "Vide : tu gardes la tienne",
         "component": {"type": 19, "custom_id": "photo", "min_values": 0, "max_values": 1,
                       "required": False}},
        texte("nom", "Nom", pv.MAX_NOM, 1),
        texte("bio", "Bio", pv.MAX_BIO, 2),
        texte("bouton", "Texte du bouton", pv.MAX_BOUTON, 1),
        {"type": 18, "label": "Image de fond", "description": "Vide : tu gardes le tien",
         "component": {"type": 19, "custom_id": "fond", "min_values": 0, "max_values": 1,
                       "required": False}}]}}


def _telecharger_image(url: str, plafond: int) -> Tuple[Optional[bytes], str]:
    """La pièce jointe de la fenêtre, tout de suite : son adresse signée expire."""
    import requests
    try:
        with requests.get(url, stream=True, timeout=(10, 60)) as r:
            if r.status_code != 200:
                return None, f"image illisible chez Discord (HTTP {r.status_code}), renvoie-la."
            buf, n = bytearray(), 0
            for bloc in r.iter_content(1 << 16):
                n += len(bloc)
                if n > plafond:
                    return None, f"image trop lourde ({plafond // (1024 * 1024)} Mo au plus)."
                buf += bloc
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] image non téléchargée : {type(e).__name__}: {str(e)[:120]}", flush=True)
        return None, "image non récupérée, renvoie-la."
    return bytes(buf), ""


def _saisie_fenetre(p: Dict[str, Any], avant: Dict[str, Any]):
    """Ce que la fenêtre « Ma page » envoie, comparé à `avant` (ce qui était
    prérempli) : (refus, nom, bio, bouton, pièces). `refus` : la réponse à
    rendre telle quelle (image illisible, rien de changé), sinon None. Une
    seule lecture pour les pages et pour le lien principal."""
    import outils_tickets as ot
    import pages_va as pv
    data = p.get("data") or {}
    champs = ot._champs(data.get("components"))
    jointes = ((data.get("resolved") or {}).get("attachments") or {})
    pieces: Dict[str, Any] = {}
    for cle_img in ("photo", "fond"):
        ids = [str(x) for x in (champs.get(cle_img) or []) if x] if isinstance(champs.get(cle_img), list) else []
        piece = jointes.get(ids[0]) if ids else None
        if ids and not (isinstance(piece, dict) and piece.get("url")):
            return _ephemere("📎 Image non reçue, renvoie-la."), None, None, None, {}
        if piece and not str(piece.get("content_type") or "").startswith("image/"):
            return _ephemere("📎 Ce n'est pas une image."), None, None, None, {}
        if piece and int(piece.get("size") or 0) > pv.PHOTO_MAX:
            return _ephemere(f"📎 Image trop lourde ({pv.PHOTO_MAX // (1024 * 1024)} Mo au plus)."), None, None, None, {}
        if piece:
            pieces[cle_img] = piece
    nom = pv.nettoyer(champs.get("nom"), pv.MAX_NOM)
    bouton = pv.nettoyer(champs.get("bouton"), pv.MAX_BOUTON)
    bio = pv.nettoyer(champs.get("bio"), pv.MAX_BIO, lignes=4) if "bio" in champs else None
    # vide : on garde (un nom ou un bouton vide n'a pas de sens) ; la bio
    # vidée est voulue (le champ était prérempli)
    nom = nom if nom and nom != avant.get("nom") else None
    bouton = bouton if bouton and bouton != avant.get("bouton") else None
    bio = bio if bio is not None and bio != (avant.get("bio") or "") else None
    if bio == "" and len(str(avant.get("bio") or "")) > pv.MAX_BIO:
        bio = None                  # pas préremplie (trop longue) : vide ≠ effacée
    if not (pieces or nom or bouton or bio is not None):
        return _ephemere("Rien n'a changé."), None, None, None, {}
    return None, nom, bio, bouton, pieces


def _images_de_la_fenetre(pieces: Dict[str, Any]) -> Tuple[Dict[str, Optional[bytes]], str]:
    """Les images déposées, téléchargées et préparées : ({photo, fond}, erreur)."""
    import pages_va as pv
    images: Dict[str, Optional[bytes]] = {"photo": None, "fond": None}
    for cle_img, piece_img in pieces.items():
        octets, err = _telecharger_image(str(piece_img["url"]), pv.PHOTO_MAX)
        if not err:
            preparer = pv.preparer_photo if cle_img == "photo" else pv.preparer_fond
            images[cle_img], err = preparer(octets or b"")
        if err:
            return images, f"✕ {'Photo' if cle_img == 'photo' else 'Fond'} : {err}"
    return images, ""


def _choix_look(gid: str, uid: str, n: int = 1) -> Dict[str, Any]:
    """✏️ sur un serveur à looks : un look (photo + fond d'un gabarit) ou la
    fenêtre. Le look en place est en vert."""
    import pages_va as pv
    # la page 1 de TRUST INSTAGRAM est le lien principal : son look est noté
    # à part ; « Modifier moi-même » y est depuis le 07/12/2026 (propriétaire :
    # « que les liens puissent être modifiables à nouveau, complètement »)
    lien = pv.lien_page_1(gid) and int(n) <= 1
    actuel = pv.look_du_lien(gid, uid) if lien else str(pv.page_de(gid, pv.place(uid, n)).get("look") or "")
    bts = [{"type": 2, "style": 3 if cle == actuel else 2, "label": libelle, "emoji": {"name": emo},
            "custom_id": _bouton_page("l" + cle, n, uid)} for cle, emo, libelle, _ph, _fd in pv.looks(gid)][:4]
    bts.append({"type": 2, "style": 1, "label": "Modifier moi-même", "emoji": {"name": "✏️"},
                "custom_id": _bouton_page("m", n, uid)})
    texte = ("**🎨 Ta page 1 (ton lien)**\nChoisis un look (photo + fond), ou modifie-la toi-même.\n"
             "-# Ton adresse, ton tracking et ton Telegram ne bougent pas.") if lien else \
            ("**🎨 Ta page**\nChoisis un look (photo + fond), ou modifie-la toi-même.\n"
             "-# Ton lien, ton tracking et ton Telegram ne bougent pas.")
    return {"type": 4, "data": {"flags": EPHEMERE, "allowed_mentions": {"parse": []},
                                "content": texte, "components": [{"type": 1, "components": bts}]}}


def _page_lien(p: Dict[str, Any], gid: str, uid: str, action: str) -> Dict[str, Any]:
    """La page 1 d'un serveur LIEN_PAGE_1, le lien principal du VA : ✏️ ouvre
    le choix du look ; un look se pose en fond ; « Modifier moi-même » ouvre
    la fenêtre des autres pages (photo, nom, bio, bouton, fond), posée sur le
    lien lui-même (pages_va.modifier_lien). Jamais de création ici."""
    import pages_va as pv
    import liens_va as lv
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    if action in ("new", "sel"):
        return _ephemere("🔗 Ta page 1, c'est ton lien : elle se modifie par ✏️ Page 1.")
    f = lv.lien_de(gid, uid)
    if f.get("sans_gms") and p.get("type") == 3:
        # menu d'avant le 25/12 : son lien est dans OpenScale, le même choix s'ouvre
        return (_modifier_lien_preess({**p, "data": {"custom_id": f"{LIEN_PREESS_EDIT}o:1:{uid}"}})
                or _ephemere("Pas encore de lien."))
    if not (f.get("link_id") and f.get("public_url")):
        return _ephemere("Pas encore de lien.")
    if f.get("actif", True) is False:
        return _ephemere("🚫 Ton lien est désactivé pour le moment.")
    jeton = str(p.get("token") or "")
    if p.get("type") == 5:
        if action != "f":
            return _ephemere("Action inconnue.")
        refus, nom, bio, bouton, pieces = _saisie_fenetre(p, pv.champs_du_lien(gid, uid))
        if refus is not None:
            return refus

        def modifier():
            images, err = _images_de_la_fenetre(pieces)
            if err:
                _suite(jeton, err, p)
                return
            r = pv.modifier_lien(gid, uid, nom=nom, bio=bio, bouton=bouton,
                                 photo=images["photo"], fond=images["fond"])
            _suite(jeton, "✅ Ta page 1 est à jour." if r.get("ok") else f"✕ {r.get('erreur')}", p)
        _EN_FOND(modifier)
        return _differer()
    if action == "m" or (action == "o" and not pv.looks(gid)):
        return fenetre_page(gid, uid, 1, champs=pv.champs_du_lien(gid, uid))
    if action == "f" or not pv.looks(gid):
        return _ephemere("Action inconnue.")
    if action == "o":
        return _choix_look(gid, uid, 1)
    cle_look = action[1:]
    if cle_look not in {x[0] for x in pv.looks(gid)}:
        return _ephemere("Look inconnu.")

    def poser_look():
        r = pv.appliquer_look(gid, uid, cle_look, n=1)
        _suite(jeton, (f"✅ Look « {r.get('libelle')} » posé sur ta page 1 (ton lien)."
                       if r.get("ok") else f"✕ Look non posé : {r.get('erreur')}"), p)
    _EN_FOND(poser_look)
    return _differer()


def _page(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Les clics « page: » et la fenêtre, ou None si ce n'est pas le nôtre."""
    p = p or {}
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(PAGE_PREFIXE) or p.get("type") not in (3, 5):
        return None
    import pages_va as pv
    gid = str(p.get("guild_id") or "")
    morceaux = cid.split(":")
    # (\d*) et pas (\d?) : sans maximum sur TRUST INSTAGRAM, « page:o10 » doit
    # ouvrir la page 10 (pas « Action inconnue »)
    # « m » : la fenêtre (✏️ Modifier moi-même) ; « l<look> » : un look
    # (pages_va.LOOKS, TRUST TWITTER, 06/11/2026)
    m_act = re.fullmatch(r"(o|new|f|sel|m|l[a-z]+)(\d*)", morceaux[1]) if len(morceaux) == 3 else None
    # « sel2 » : la 2e liste ✏️ (au-delà de PAGES_LISTE_MAX pages acceptées)
    if not m_act or not morceaux[2].isdigit() or (m_act.group(1) == "sel" and m_act.group(2) not in ("", "2")):
        return _ephemere("Action inconnue.")
    action, n, uid = m_act.group(1), int(m_act.group(2) or 1), morceaux[2]
    if action == "sel":
        # la liste déroulante des pages (au-delà de PAGES_BOUTONS_MAX) : la
        # page choisie, puis comme ✏️
        choix = [str(v) for v in ((p.get("data") or {}).get("values") or [])]
        if p.get("type") != 3 or not choix or not choix[0].isdigit():
            return _ephemere("Action inconnue.")
        action, n = "o", int(choix[0])
        if _menu_v2_clique(p) == (gid, uid):
            # la réponse est une fenêtre (type 9), qui ne touche pas au
            # message : Discord garderait « Page 7 » choisie, et la rechoisir
            # n'enverrait plus rien. Le menu redessiné remet la liste à zéro.
            salon_m, mid_m = str(p.get("channel_id") or ""), str(((p.get("message") or {}).get("id")) or "")
            _EN_FOND(lambda: _redessiner_menu(gid, uid, salon_m, mid_m))
    if pv.lien_page_1(gid) and n <= 1 and pv.ouverte(gid, uid):
        # TRUST INSTAGRAM : la page 1 est le lien principal (pas une page notée)
        return _page_lien(p, gid, uid, action)
    if not pv.ouverte(gid, uid) or n not in pv.places(gid, uid):
        return _ephemere("Pas encore ouvert.")
    if (action in ("o", "f", "m") or action.startswith("l")) and not pv.modifiable(gid, n):
        # une place fixe ne se modifie pas depuis Discord, même par un manager :
        # refusé ici, pas seulement en ne dessinant pas le bouton
        return _ephemere("📄 Page fixe : elle ne se modifie pas.")
    if action == "new" and pv.sur_demande(gid):
        # places fixes et pages acceptées : créées d'office (reprise, ou
        # l'acceptation d'un manager) ; une nouvelle se demande (➕)
        return _ephemere("⏳ Tes pages se créent toutes seules.")
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    jeton = str(p.get("token") or "")
    if p.get("type") == 3 and (action in ("o", "m") or action.startswith("l")):
        pg = pv.page_de(gid, pv.place(uid, n))
        if not pg.get("link_id") or pg.get("etat", "prete") != "prete":
            return _ephemere("Pas encore de page.")
        if action == "o" and pv.looks(gid):
            return _choix_look(gid, uid, n)
        if action.startswith("l"):
            cle_look = action[1:]
            if cle_look not in {x[0] for x in pv.looks(gid)}:
                return _ephemere("Look inconnu.")

            def poser_look():
                r = pv.appliquer_look(gid, uid, cle_look, n=n)
                _suite(jeton, (f"✅ Look « {r.get('libelle')} » posé sur ta page. Tu peux encore la modifier toi-même."
                               if r.get("ok") else f"✕ Look non posé : {r.get('erreur')}"), p)
            _EN_FOND(poser_look)
            return _differer()
        return fenetre_page(gid, uid, n)
    if p.get("type") == 3 and action == "new":
        # le VA la crée lui-même quand il veut (06/11 : « pour tout le monde »),
        # ou son manager ; _droit_usdc l'a vérifié plus haut

        def creer():
            r = pv.creer_page(gid, uid, par=qui, n=n)
            manques = r.get("manques") or []
            _suite(jeton, (f"✅ Ta page : {r.get('url')}"
                           + (f"\n⚠️ À reprendre : {', '.join(manques)} (reprise automatique)" if manques else "")
                           if r.get("ok") else f"✕ Page non créée : {r.get('erreur')}"), p)
            _maj_menu_v2(gid, uid)
        _EN_FOND(creer)
        return _differer()
    if p.get("type") == 5 and action == "f":
        refus, nom, bio, bouton, pieces = _saisie_fenetre(
            p, pv.page_de(gid, pv.place(uid, n)).get("champs") or {})
        if refus is not None:
            return refus

        def modifier():
            images, err = _images_de_la_fenetre(pieces)
            if err:
                _suite(jeton, err, p)
                return
            r = pv.modifier_page(gid, uid, nom=nom, bio=bio, bouton=bouton,
                                 photo=images["photo"], fond=images["fond"], n=n)
            _suite(jeton, "✅ Ta page est à jour." if r.get("ok") else f"✕ {r.get('erreur')}", p)
        _EN_FOND(modifier)
        return _differer()
    return _ephemere("Action inconnue.")


_CACHE_BOSS: Dict[str, Dict[str, Any]] = {}


def roles_boss(gid: str) -> set:
    """Les rôles BOSS du serveur (« boss » dans le nom, comme _sans_boss).
    Gardés CACHE_HELPER_S ; Discord muet : ceux d'avant, sinon aucun."""
    gid = str(gid or "")
    hit = _CACHE_BOSS.get(gid)
    if hit and time.time() - hit["ts"] < CACHE_HELPER_S:
        return set(hit["v"])
    code, rep_ = _api("GET", f"/guilds/{gid}/roles")
    if code != 200 or not isinstance(rep_, list):
        return set(hit["v"]) if hit else set()
    v = {str(r.get("id")) for r in rep_ if "boss" in str(r.get("name", "")).lower()}
    _CACHE_BOSS[gid] = {"ts": time.time(), "v": v}
    return set(v)


def _manager_des_pages(gid: str, uid: str, membre: Dict[str, Any]) -> bool:
    """Accepter ou refuser une demande de lien : le STAFF — administrateur,
    Manager, Helper ou BOSS (propriétaire, 07/12/2026 : « manager peut
    accepter, ou boss ou helper » ; c'était le Manager seul). Pas
    _droit_usdc (il laisse passer le VA) ; et jamais le VA lui-même, même
    s'il a un de ces rôles."""
    qui = str(((membre.get("user") or {}).get("id")) or "")
    if not qui or qui == str(uid):
        return False
    if _est_manager_brut(gid, membre):
        return True
    return bool(roles_boss(gid) & {str(r) for r in (membre.get("roles") or [])})


# ─── Le salon du staff où tombent les demandes de lien (07/12/2026) ───────
# Propriétaire : « il faudrait un truc pour [les] demandes de lien
# additionnel » — quatre demandes attendaient depuis des jours dans des
# tickets que personne n'ouvrait. Chaque demande est posée dans le ticket du
# VA (comme avant) ET dans ce salon, avec les mêmes ✅ / ❌ : tranchée d'un
# côté, l'autre message suit. Le salon est créé au premier besoin, fermé à
# @everyone, ouvert au Manager, au Helper et aux BOSS ; retrouvé par son id
# (noté dans le registre des pages), sinon par son nom.
SALON_DEMANDES_NOM = "🔗・demandes-de-lien"
SALON_DEMANDES_CLE = "demandes-de-lien"
RATTRAPAGE_STAFF_PAR_PASSE = 10


def salon_demandes(gid: str, creer: bool = True) -> str:
    """L'id du salon des demandes de ce serveur, « » s'il n'a pu être ni
    retrouvé ni créé (dit au journal)."""
    import pages_va as pv
    gid = str(gid)
    sid = pv.salon_demandes_note(gid)
    if sid:
        return sid
    code, salons = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(salons, list):
        print(f"[page] salon des demandes de {gid} : salons illisibles (HTTP {code})", flush=True)
        return ""
    sid = next((str(c.get("id")) for c in salons if isinstance(c, dict) and c.get("type") == 0
                and SALON_DEMANDES_CLE in str(c.get("name") or "").lower()), "")
    if not sid and creer:
        droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(VOIR)}]
        droits += _droits_staff(role_manager(gid), role_helper(gid))
        droits += [{"id": r, "type": 0, "allow": str(MANAGER), "deny": "0"} for r in sorted(roles_boss(gid))]
        code, rep_ = _api("POST", f"/guilds/{gid}/channels", json={
            "name": SALON_DEMANDES_NOM, "type": 0, "permission_overwrites": droits})
        if code not in (200, 201) or not isinstance(rep_, dict) or not rep_.get("id"):
            print(f"[page] salon des demandes de {gid} non créé (HTTP {code}) {str(rep_)[:120]}", flush=True)
            return ""
        sid = str(rep_["id"])
        print(f"[page] salon des demandes de {gid} créé : {sid}", flush=True)
    if sid:
        pv.noter_salon_demandes(gid, sid)
    return sid


def _boutons_demande(uid: str, did: str) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": [
        {"type": 2, "style": 3, "label": "Accepter", "emoji": {"name": "✅"},
         "custom_id": f"{DEMANDE_PREFIXE}ok:{uid}:{did}"},
        {"type": 2, "style": 4, "label": "Refuser", "emoji": {"name": "❌"},
         "custom_id": f"{DEMANDE_PREFIXE}non:{uid}:{did}"}]}]


def poster_demande_staff(gid: str, uid: str, did: str, salon_ticket: str) -> bool:
    """La copie de la demande dans le salon du staff. Ne lève pas : la
    demande du ticket vit sans elle (rattraper_demandes_staff la refera)."""
    import pages_va as pv
    try:
        for essai in (1, 2):
            sid = salon_demandes(gid)
            if not sid:
                return False
            code, rep_ = _api_reseau("POST", f"/channels/{sid}/messages", json={
                "content": _tete_demande(uid) + (f" · <#{salon_ticket}>" if salon_ticket else ""),
                "components": _boutons_demande(uid, did), "allowed_mentions": {"parse": []}})
            if code in (200, 201) and isinstance(rep_, dict) and rep_.get("id"):
                pv.noter_message_staff(did, sid, str(rep_["id"]))
                return True
            if code == 404 and essai == 1:
                # le salon noté a été supprimé : oublié, recherché ou recréé
                pv.noter_salon_demandes(gid, "")
                continue
            print(f"[page] demande {did} : copie du staff non posée (HTTP {code}) {str(rep_)[:120]}", flush=True)
            return False
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] demande {did} : copie du staff non posée : {type(e).__name__}: {e}", flush=True)
    return False


def rattraper_demandes_staff(gid: str) -> int:
    """Les demandes en attente sans copie dans le salon du staff : posées,
    RATTRAPAGE_STAFF_PAR_PASSE au plus. Rend le nombre posé."""
    import pages_va as pv
    n = 0
    for x in pv.demandes_sans_copie_staff(gid)[:RATTRAPAGE_STAFF_PAR_PASSE]:
        if poster_demande_staff(str(gid), str(x.get("uid") or ""), str(x["id"]), str(x.get("salon") or "")):
            n += 1
    if n:
        print(f"[page] {n} demande(s) de {gid} recopiée(s) dans le salon du staff", flush=True)
    return n


def _autres_messages(did: str, salon: str, mid: str) -> List[Dict[str, str]]:
    """Les messages de cette demande AUTRES que celui cliqué (le ticket, le
    salon du staff) : à mettre au même état."""
    import pages_va as pv
    x = pv.demande(did)
    paires = [(str(x.get("salon") or ""), str(x.get("message") or "")),
              (str(x.get("staff_salon") or ""), str(x.get("staff_message") or ""))]
    return [{"salon": s_, "message": m_} for s_, m_ in paires if s_ and m_ and m_ != str(mid)]


def _clore_autres_messages(did: str, salon: str, mid: str, texte: str) -> None:
    for x in _autres_messages(did, salon, mid):
        try:
            code, _r = _api_reseau("PATCH", f"/channels/{x['salon']}/messages/{x['message']}", json={
                "content": texte, "components": [], "allowed_mentions": {"parse": []}})
            if code != 200:
                print(f"[page] demande {did} : autre message non mis à jour (HTTP {code})", flush=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[page] demande {did} : autre message non mis à jour : {type(e).__name__}: {e}", flush=True)


_ETAT_DEMANDE_DIT = {"acceptee": "acceptée", "refusee": "refusée", "annulee": "annulée"}


def _tete_demande(uid: str) -> str:
    # pas « 📋 **Menu** » ni « ## 📋 Ton menu » en tête : le ménage horaire
    # des tickets retire les copies du menu (est_copie_du_menu)
    return f"🔗 **Demande de lien** — <@{uid}> demande un lien de plus."


#: ➕ refusé, selon pages_va.en_service.
_TEXTE_HORS_SERVICE = {"sans_lien": "Il te faut d'abord ton lien.",
                       "coupe": "🚫 Ton lien est désactivé pour le moment.",
                       "parti": "Pas de ticket pour ce VA.",
                       "fiche_incomplete": "⚠️ Ton lien est incomplet (numéro ou pseudo manquant) : "
                                           "préviens ton manager."}
_RAISON_DITE = {"sans_lien": "lien incomplet", "coupe": "lien coupé", "parti": "VA parti",
                "fiche_incomplete": "numéro ou pseudo manquant"}
#: Le PATCH du message de demande attend au moins ça après le clic ✅ : la
#: réponse type 7 « en création » doit être passée avant (voir creer()).
ATTENTE_AVANT_PATCH_S = 3.5
#: Le menu redessiné après un choix dans la liste ✏️ (_page, « sel ») : la
#: fenêtre part d'abord.
REDESSIN_LISTE_S = 1.0


def maj_message_demande(uid: str, x: Dict[str, Any], n: int, url: str, erreur: str = "") -> int:
    """Le message de la demande (x : salon, message, decide_par) après la
    copie : l'adresse de la page n, ou l'erreur et la reprise automatique.
    Seul endroit qui l'écrit (le clic ✅, puis la reprise si la copie s'est
    faite après un redémarrage). Rend le code HTTP."""
    qui = str(x.get("decide_par") or "")
    acceptee = "\n✅ Acceptée" + (f" par <@{qui}>" if qui else "")
    suite = (f"{acceptee} — page {n} : {url}" if url and not erreur
             else f"{acceptee} — page {n} pas encore créée ({erreur[:120]}) : reprise automatique")
    code, _r = _api_reseau("PATCH", f"/channels/{x.get('salon')}/messages/{x.get('message')}", json={
        "content": _tete_demande(uid) + suite, "components": [], "allowed_mentions": {"parse": []}})
    return code


def _redessiner_menu(gid: str, uid: str, salon: str, mid: str) -> None:
    """Le menu du ticket renvoyé tel quel (PATCH forcé, même empreinte) : une
    liste déroulante y revient à son texte d'attente. Seulement le menu noté
    du VA. Ne lève pas."""
    try:
        time.sleep(REDESSIN_LISTE_S)
        # le verrou de _maj_menu_v2 (fin du fichier) : sans lui, ce PATCH
        # croisait un redessin du fil des pages et remettait ses rangées d'avant
        with _VERROU:
            verrou = _VERROUS_MAJ_MENU.setdefault(f"{gid}:{uid}", threading.RLock())
        with verrou:
            f = _fiche(gid, uid)
            if not (salon and mid and str(f.get("menu") or "") == str(mid) and f.get("menu_rangs")):
                return
            corps = _corps_menu(gid, uid, f["menu_rangs"])
            code, _r = _api_reseau("PATCH", f"/channels/{salon}/messages/{mid}",
                                   json={"components": corps, "allowed_mentions": {"parse": []}})
            if code == 200:
                _noter_menu_v2(f"{gid}:{uid}", str(mid), f["menu_rangs"], corps)
            else:
                print(f"[page] menu de {gid}:{uid} non redessiné (HTTP {code})", flush=True)
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] menu de {gid}:{uid} non redessiné : {type(e).__name__}: {e}", flush=True)


def _demande_page(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Les clics « pgd: » (TRUST INSTAGRAM) : ➕ du VA, puis ✅ / ❌ d'un
    manager sur le message posé dans son ticket. None si ce n'est pas le nôtre."""
    p = p or {}
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(DEMANDE_PREFIXE) or p.get("type") != 3:
        return None
    import pages_va as pv
    gid = str(p.get("guild_id") or "")
    morceaux = cid.split(":")
    action = morceaux[1] if len(morceaux) > 1 else ""
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")
    if action in ("new", "att") and len(morceaux) == 3 and morceaux[2].isdigit():
        uid = morceaux[2]
        if not (pv.sur_demande(gid) and pv.ouverte(gid, uid)):
            return _ephemere("Pas encore ouvert.")
        if not _droit_usdc(gid, uid, p):
            return _ephemere("Seul ce VA ou son manager peut s'en servir.")
        if action == "att":
            return _ephemere("⏳ Ta demande attend la réponse d'un manager.")
        f = _fiche(gid, uid)
        salon = str(f.get("salon") or "")
        if not salon:
            return _ephemere("Pas de ticket pour ce VA.")
        # la règle de la création automatique et de ✅ : un VA sans tracking
        # pouvait demander, être accepté, puis rester « ⏳ » à vie
        sert, raison = pv.en_service(gid, uid, ticket=f)
        if not sert:
            return _ephemere(_TEXTE_HORS_SERVICE.get(raison, "Pas encore ouvert."))
        # notée AVANT de répondre (disque, sous verrou) : un 2e clic, même
        # rapide, trouve la demande en attente
        r = pv.demander_page(gid, uid, par=qui)
        if r.get("deja"):
            return _ephemere("⏳ Demande déjà en attente.")
        if not r.get("ok"):
            return _ephemere("✕ " + str(r.get("erreur") or "demande non notée"))
        did, jeton = str(r["id"]), str(p.get("token") or "")

        def poster() -> None:
            try:
                code, rep = _api_reseau("POST", f"/channels/{salon}/messages", json={
                    "content": _tete_demande(uid),
                    "components": _boutons_demande(uid, did),
                    # le VA seul est mentionné : aucun rôle pingé
                    "allowed_mentions": {"parse": [], "users": [str(uid)]}})
            except Exception as e:                           # noqa: BLE001
                code, rep = 0, f"{type(e).__name__}: {e}"
            if code in (200, 201) and isinstance(rep, dict) and rep.get("id"):
                pv.noter_message_demande(did, salon, str(rep["id"]))
                poster_demande_staff(gid, uid, did, salon)
                # le salon en lien : depuis 📋・menu, il ne retrouvait pas son ticket
                # (propriétaire, 07/12 : « il faudrait mettre le lien du salon »)
                _suite(jeton, f"🔗 Demande envoyée : réponse dans <#{salon}>.", p)
            else:
                # sans message, personne ne pourrait répondre : la demande est
                # annulée (sinon « ⏳ en attente » à vie)
                pv.annuler_demande(did, f"message non posé (HTTP {code})")
                print(f"[page] demande {did} de {gid}:{uid} : message non posé (HTTP {code}) "
                      f"{str(rep)[:120]}", flush=True)
                _suite(jeton, "✕ Demande non envoyée (Discord n'a pas pris le message), reclique "
                              "dans un instant.", p)
            _maj_menu_v2(gid, uid)
        _EN_FOND(poster)
        return _differer()
    if action in ("ok", "non") and len(morceaux) == 4 and morceaux[2].isdigit() \
            and re.fullmatch(r"[0-9a-f]{4,32}", morceaux[3]):
        uid, did = morceaux[2], morceaux[3]
        if not _manager_des_pages(gid, uid, membre):
            return _ephemere("Seul le staff peut accepter ou refuser un lien.")
        if action == "ok" and pv.demande(did).get("etat") == "attente":
            # ✅ créerait une page pour un VA parti (15-20 appels GetMySocial
            # pour une page née coupée) ou sans tracking (« ⏳ » à vie) : rien
            # décidé, la demande reste là (❌ reste possible)
            sert, raison = pv.en_service(gid, uid)
            if not sert:
                return _ephemere(f"🚫 Ce VA n'a pas de lien en service ({_RAISON_DITE.get(raison, raison)}) : "
                                 "rien n'est décidé.")
        t0 = time.time()
        r = pv.decider_demande(gid, uid, did, accepte=action == "ok", par=qui)
        tete = _tete_demande(uid)
        if r.get("deja"):
            dit = _ETAT_DEMANDE_DIT.get(str(r.get("etat")), str(r.get("etat") or "tranchée"))
            return {"type": 7, "data": {
                "content": tete + f"\nDéjà {dit}" + (f" par <@{r['par']}>" if r.get("par") else "")
                + (f" — page {r['place']}" if r.get("etat") == "acceptee" and r.get("place") else "") + ".",
                "components": [], "allowed_mentions": {"parse": []}}}
        if not r.get("ok"):
            return _ephemere("✕ " + str(r.get("erreur") or "rien décidé"))
        salon_clic = str(p.get("channel_id") or "")
        mid_clic = str(((p.get("message") or {}).get("id")) or "")
        if r.get("etat") == "refusee":
            refus = tete + f"\n❌ Refusée par <@{qui}>."
            _EN_FOND(lambda: (_clore_autres_messages(did, salon_clic, mid_clic, refus), _maj_menu_v2(gid, uid)))
            return {"type": 7, "data": {"content": refus,
                                        "components": [], "allowed_mentions": {"parse": []}}}
        n = int(r["place"])
        salon = str(p.get("channel_id") or "")
        mid = str(((p.get("message") or {}).get("id")) or "")

        def creer() -> None:
            try:
                rc = pv.creer_page(gid, uid, par=qui, n=n)
            except Exception as e:                           # noqa: BLE001
                rc = {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:120]}"}
            # Un échec immédiat (quelques ms) faisait arriver ce PATCH chez
            # Discord AVANT la réponse type 7 « en création », qui l'écrasait
            # ensuite : passé ce délai, la réponse est appliquée ou perdue.
            time.sleep(max(0.0, ATTENTE_AVANT_PATCH_S - (time.time() - t0)))
            # par le salon et pas @original : le jeton d'interaction expire
            # au bout de 15 min, et une copie GetMySocial peut traîner
            try:
                # le message cliqué, puis l'autre (ticket ou salon du staff) :
                # le même texte des deux côtés. « message_maj » ne suit que
                # celui du ticket, que la reprise sait refaire.
                ticket_mid = str(pv.demande(did).get("message") or "")
                cibles = ([{"salon": salon, "message": mid}] if salon and mid else []) \
                    + _autres_messages(did, salon, mid)
                for cible in cibles:
                    x = dict(cible, decide_par=qui)
                    if rc.get("ok"):
                        code = maj_message_demande(uid, x, n, str(rc.get("url") or ""))
                        if code == 200 and str(cible["message"]) in (ticket_mid, "" if ticket_mid else mid):
                            pv.noter_message_maj(did)
                    else:
                        code = maj_message_demande(uid, x, n, "", erreur=str(rc.get("erreur") or "?"))
                    if code != 200:
                        print(f"[page] demande {did} : message non mis à jour (HTTP {code})", flush=True)
                _maj_menu_v2(gid, uid)
            except Exception as e:                           # noqa: BLE001
                print(f"[page] demande {did} : suite de l'acceptation : {type(e).__name__}: {e}", flush=True)
        _EN_FOND(creer)
        return {"type": 7, "data": {"content": tete + f"\n✅ Acceptée par <@{qui}> — page {n} en création",
                                    "components": [], "allowed_mentions": {"parse": []}}}
    return _ephemere("Action inconnue.")


# Le menu éphémère du salon commun 📋・menu garde ce que le propriétaire y a
# validé (lien, page de stats, 💳, 🎬 — « rien d'autre », 05/11) ; depuis le
# 07/12/2026, sur TRUST INSTAGRAM, il porte aussi « 📄 Tes pages », ses ✏️ et
# « ➕ Ajouter un lien » en bas (_pages_dans_menu_commun) — la demande reste
# postée et tranchée dans le TICKET. Une variable de contexte et pas un
# argument : le corps de menu_ephemere reste tel quel.
import contextvars as _contextvars  # noqa: E402
_MENU_COMMUN: _contextvars.ContextVar = _contextvars.ContextVar("menu_commun_sans_pages", default=False)
_menu_ephemere_avec_pages = menu_ephemere


def menu_ephemere(gid: str, uid: str, avec_contenu: bool = True) -> Dict[str, Any]:   # noqa: F811
    jeton = _MENU_COMMUN.set(True)
    try:
        return _menu_ephemere_avec_pages(gid, uid, avec_contenu=avec_contenu)
    finally:
        _MENU_COMMUN.reset(jeton)


menu_ephemere.__doc__ = _menu_ephemere_avec_pages.__doc__
_traiter_sans_page = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    try:
        rep = _page(p)
        if rep is None:
            rep = _demande_page(p)
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] clic : {type(e).__name__}: {e}", flush=True)
        if str((((p or {}).get("data") or {}).get("custom_id")) or "").startswith((PAGE_PREFIXE, DEMANDE_PREFIXE)):
            return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
        rep = None
    if rep is not None:
        return rep
    return _traiter_sans_page(p)


# ─── TRUST TWITTER : le ticket sans 📱 Numéro ni 📧 Outlook (06/11/2026) ──
# Le « c'est bon » du propriétaire une fois 🧰 OUTILS TWITTER en place : plus
# de cartes numéro / Outlook dans les tickets (numeros_x_discord et
# outlook_x_discord, CARTES_RETIREES) — leurs boutons du menu n'ouvrent plus
# rien, ils partent aussi (comme sur TRUST INSTAGRAM). Le menu privé du staff
# les garde (_boutons_va_complets). BOUTONS_VERSION 13 : les accueils déjà
# postés sont redessinés une fois.
TICKET_SANS[TWITTER_ID] = ("numx:menu", "mailx:menu")
TICKET_SANS[POLE_TWITTER_FR_ID] = TICKET_SANS[TWITTER_ID]
BOUTONS_VERSION = 13
# 14 (08/11/2026) : « 📷 Mes comptes » à côté de 🎬 sur TRUST INSTAGRAM ; les
# accueils et les menus déjà posés sont redessinés une fois.
BOUTONS_VERSION = 14


# ─── Un redessin du menu v2 à la fois, par ticket (06/11/2026) ───────────
# Depuis que les pages suivent un « 🚫 Désactiver » en fond (liens_va.basculer
# → pages_va.EN_FOND), deux redessins du même menu se croisaient : celui du
# clic (PATCH de l'accueil → _miroir) et celui du fil des pages. Le second
# lisait les rangées d'AVANT (le PATCH du clic encore en vol, menu_rangs pas
# encore noté) et repostait « 🚫 Désactiver le lien » sous un lien coupé, puis
# notait ces rangées-là. Lecture de la fiche, PATCH et note : sous un même
# verrou, la fiche relue une fois le verrou pris (celle des appelants est un
# instantané). Enveloppe : tous les appels passent par ce nom.
_VERROUS_MAJ_MENU: Dict[str, threading.RLock] = {}
_maj_menu_v2_sans_verrou = _maj_menu_v2


def _maj_menu_v2(gid: str, uid: str, rangs: Any = None,   # noqa: F811
                 f: Optional[Dict[str, Any]] = None) -> int:
    gid, uid = str(gid), str(uid)
    with _VERROU:
        verrou = _VERROUS_MAJ_MENU.setdefault(f"{gid}:{uid}", threading.RLock())
    with verrou:
        return _maj_menu_v2_sans_verrou(gid, uid, rangs, None)


_maj_menu_v2.__doc__ = _maj_menu_v2_sans_verrou.__doc__


# ─── Le bouton du lien suit le registre (24/11/2026) ─────────────────────
# Propriétaire, capture d'un ticket de TRUST TWITTER (VA 223) : « un va a
# quitté le serv, son lien a été désactivé, mais maintenant je peux plus rien
# faire ». Parti, son lien avait été coupé (marquer_parti) ; revenu, son
# ancien salon avait disparu et un ticket NEUF s'est ouvert. L'accueil posté
# par ouvrir_ticket ne lisait pas le registre des liens : « 🔗 Créer son
# lien ». Le menu en blocs, qui recopie les rangées de l'accueil, l'affichait
# sous « 🚫 Désactivé pour le moment » ; le clic répondait « Ce VA a déjà son
# lien » ; et ✅ Réactiver le lien n'était affiché nulle part.
#  - boutons_va : ce que l'appelant ne dit pas du lien est lu au registre
#    (liens_va), au lieu de valoir « pas de lien, en service ». ouvrir_ticket
#    ne passait rien, « Confirmer le VA », _poser_lien_dans_accueil et
#    suivi_va oubliaient `lien_actif` : un lien coupé y redevenait
#    « 🚫 Désactiver ». Ce que l'appelant dit reste ce qu'il dit.
#  - rattraper_boutons_lien, à chaque tour des liens : un ticket dont le menu
#    porte un autre bouton que celui du registre est redessiné, compté et dit
#    au journal. Sans appel à Discord tant que tout concorde.
# Enveloppes : le corps d'origine de boutons_va est réécrit par un patch du
# VPS (99-z-tickets-subs-total).
_boutons_va_dits = boutons_va


def boutons_va(uid: str, confirme: bool = False, a_un_lien: Optional[bool] = None,   # noqa: F811
               gid: str = "", lien_actif: Optional[bool] = None):
    """boutons_va (plus haut). `a_un_lien` et `lien_actif` laissés à None sont
    lus au registre des liens : ce VA a-t-il un lien, est-il en service. Sans
    serveur, ou registre illisible : comme avant (pas de lien, en service)."""
    if a_un_lien is None or lien_actif is None:
        connu, en_service = False, True
        if gid:
            try:
                import liens_va as lv
                connu = bool(lv.lien_de(str(gid), str(uid)).get("public_url"))
                en_service = bool(lv.est_actif(str(gid), str(uid)))
            except Exception as e:                           # noqa: BLE001
                print(f"[ticket] boutons : lien de {uid} illisible ({type(e).__name__}: {e})",
                      flush=True)
        a_un_lien = connu if a_un_lien is None else a_un_lien
        lien_actif = en_service if lien_actif is None else lien_actif
    return _boutons_va_dits(uid, confirme=confirme, a_un_lien=bool(a_un_lien), gid=gid,
                            lien_actif=bool(lien_actif))


def redessiner_accueil(gid: str, uid: str) -> int:
    """Les rangées de l'accueil de ce VA refaites d'après sa fiche et le
    registre des liens ; sa copie (le menu) suit par _miroir. Pas d'accueil
    (jamais noté, ou retiré à la main : 404) : le menu en blocs les reçoit
    quand même. Rend le code HTTP (0 : rien à redessiner). Ne lève jamais."""
    try:
        import verif_discord as vd
        gid, uid = str(gid), str(uid)
        f = _fiche(gid, uid)
        salon, mid = str(f.get("salon") or ""), str(f.get("accueil") or "")
        rangs = boutons_va(uid, confirme=bool(f.get("confirme")), gid=gid)
        with vd.sur_serveur(gid):
            if salon and mid:
                code, _r = _api("PATCH", f"/channels/{salon}/messages/{mid}",
                                json={"components": rangs})
                if code != 404:
                    return int(code or 0)
            return int(_maj_menu_v2(gid, uid, rangs) or 0)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] accueil de {gid}:{uid} non redessiné : {type(e).__name__}: {e}", flush=True)
        return 0


def _ids_lien(rangs: Any) -> List[str]:
    """Les custom_id « lien:… » de ces rangées : le bouton du lien, s'il y est."""
    return [str(b.get("custom_id") or "") for r in (rangs or []) if isinstance(r, dict)
            for b in (r.get("components") or [])
            if isinstance(b, dict) and str(b.get("custom_id") or "").startswith("lien:")]


def rattraper_boutons_lien(gid: str) -> Dict[str, Any]:
    """Les tickets de ce serveur dont le menu porte un autre bouton de lien
    que celui du registre (« Créer son lien » sous un lien coupé : un accueil
    posté avant le 24/11/2026) : accueil redessiné, le menu suit. Rend
    {faux, redessines, rates}, et le dit au journal — combien, et lesquels.

    Lu dans les rangées gardées du menu (« menu_rangs », la copie de celles de
    l'accueil) : aucun appel à Discord tant que tout concorde. Un ticket sans
    menu posé attend le sien (le tour de l'heure le pose depuis l'accueil).
    Seulement les VA qui ONT un lien au registre : un registre illisible un
    instant ne doit jamais remettre « Créer son lien » sous un VA qui a déjà
    le sien — un second tracking MyPuls ne s'efface pas."""
    import liens_va as lv
    gid = str(gid)
    bilan: Dict[str, Any] = {"faux": [], "redessines": [], "rates": []}
    fiches = {k: dict(v) for k, v in (_etat().get("tickets") or {}).items()
              if str(k).startswith(f"{gid}:") and isinstance(v, dict)
              and v.get("menu") and v.get("menu_v2") and v.get("menu_rangs")}
    for cle, f in sorted(fiches.items()):
        uid = cle.split(":", 1)[1]
        l = lv.lien_de(gid, uid)
        if not l.get("public_url"):
            continue
        voulu = _ids_lien(boutons_va(uid, confirme=True, gid=gid))
        montre = _ids_lien(f["menu_rangs"])
        if not voulu or montre == voulu:
            continue
        qui = f"VA {l.get('numero') or '?'} @{l.get('pseudo') or uid}"
        bilan["faux"].append(f"{qui} ({', '.join(montre) or 'aucun bouton'} au lieu de {voulu[0]})")
        code = redessiner_accueil(gid, uid)
        if code == 200:
            bilan["redessines"].append(qui)
        else:
            bilan["rates"].append(f"{qui} (HTTP {code})")
            if code == 429:
                break
    if bilan["faux"]:
        print(f"[ticket] boutons du lien {gid} : {len(bilan['faux'])} ticket(s) n'affichaient pas "
              f"le bouton du registre : {bilan['faux']} — {len(bilan['redessines'])} redessiné(s)"
              + (f", ratés : {bilan['rates']}" if bilan["rates"] else ""), flush=True)
    return bilan


_redessiner_boutons_sans_registre = redessiner_boutons


def redessiner_boutons(gid: str) -> Dict[str, Any]:   # noqa: F811
    """redessiner_boutons (plus haut), puis les boutons de lien restés faux
    (rattraper_boutons_lien) : après, pour ne compter que ce que le redessin
    d'une nouvelle version n'a pas déjà remis d'aplomb."""
    bilan = _redessiner_boutons_sans_registre(gid)
    try:
        bilan["liens"] = rattraper_boutons_lien(gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] boutons du lien {gid} : {type(e).__name__}: {e}", flush=True)
    return bilan


# ─── POLE TWITTER FR : « Créer son lien » d'après le rôle (27/11/2026) ────
# Propriétaire : « il y a toujours pas le bouton pour créer les liens ». Les
# liens de ce serveur ne sont pas dans liens_va (un VA y a un lien PAR model,
# celui de son rôle) : le bouton se lit chez pole_twitter_fr, et le clic y
# crée le lien de la model du rôle (pole_twitter_fr.creer_lien). Pas de
# « Désactiver » ici : le lien suit le rôle, il se retire sur la page admin.
import pole_twitter_fr as _ptf                               # noqa: E402

_boutons_va_sans_pole = boutons_va


def boutons_va(uid: str, confirme: bool = False, a_un_lien: Optional[bool] = None,   # noqa: F811
               gid: str = "", lien_actif: Optional[bool] = None):
    if str(gid) not in RANGE_PAR_MODEL:
        return _boutons_va_sans_pole(uid, confirme=confirme, a_un_lien=a_un_lien,
                                     gid=gid, lien_actif=lien_actif)
    rangs = _boutons_va_sans_pole(uid, confirme=confirme, a_un_lien=False, gid=gid, lien_actif=True)
    rangs = [dict(r, components=[b for b in (r.get("components") or [])
                                 if not str(b.get("custom_id") or "").startswith("lien:")])
             for r in rangs or []]
    rangs = [r for r in rangs if r.get("components")]
    try:
        manque = _ptf.a_creer(str(uid))
    except Exception as e:                                   # noqa: BLE001
        print(f"[ticket] POLE : liens de {uid} illisibles ({type(e).__name__}: {e})", flush=True)
        manque = []
    if manque:
        b = {"type": 2, "style": 1, "label": "Créer son lien",
             "custom_id": f"lien:new:{uid}", "emoji": {"name": "🔗"}}
        place = next((r for r in rangs if len(r["components"]) < 5
                      and any(str(x.get("custom_id") or "").startswith(_BOUTONS_MANAGERS)
                              for x in r["components"])), None)
        if place is not None:
            place["components"].append(b)
        elif len(rangs) < 5:
            rangs.append({"type": 1, "components": [b]})
    return rangs


_creer_lien_sans_pole = _creer_lien


def _creer_lien(gid: str, uid: str, par: str, p: Dict[str, Any]) -> Dict[str, Any]:   # noqa: F811
    if str(gid) not in RANGE_PAR_MODEL:
        return _creer_lien_sans_pole(gid, uid, par, p)
    cle = f"{gid}:{uid}"
    t = _prendre_creation(cle)
    if not t:
        return _ephemere("⏳ Le lien de ce VA est déjà en cours de création — "
                         "un seul clic suffit, la réponse arrive.")
    jeton = str(p.get("token") or "")

    def travail():
        try:
            r = _ptf.creer_lien(uid, par=par)
            _suite(jeton, _ptf.texte_creation(uid, r), p)
        except Exception as e:                               # noqa: BLE001
            _suite(jeton, f"✕ {type(e).__name__}: {str(e)[:200]}", p)
        finally:
            _rendre_creation(cle, t)
            redessiner_accueil(gid, uid)

    try:
        _EN_FOND(travail)
    except Exception:
        _rendre_creation(cle, t)
        raise
    return _differer()


# ─── POLE TWITTER FR : « ✏️ Ta page » sous « 🔗 Ton lien » (27/11/2026) ───
# La fenêtre de TRUST TWITTER (fenetre_page), sur la page de la model du rôle
# (pole_twitter_fr.modifier_ma_page) : pas de registre pages_va ici, son lien
# EST sa page. Le VA lui-même ou un manager (_droit_usdc).
PAGE_POLE = "ppg:"
_sections_page_sans_pole = _sections_page


def _sections_page(gid: str, uid: str, compact: bool = False) -> List[Dict[str, Any]]:   # noqa: F811
    if str(gid) not in RANGE_PAR_MODEL:
        return _sections_page_sans_pole(gid, uid, compact)
    if (_fiche(gid, uid) or {}).get("parti") or not _ptf.page_du_va(str(uid))[0]:
        return []
    return [{"type": 9, "components": [{"type": 10, "content": "**📄 Ta page**\n-# Photo, nom, bio, "
                                                               "texte du bouton, image de fond"}],
             "accessory": {"type": 2, "style": 2, "label": "Modifier", "emoji": {"name": "✏️"},
                           "custom_id": f"{PAGE_POLE}o:{uid}"}}]


def _page_pole(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(PAGE_POLE) or p.get("type") not in (3, 5):
        return None
    import pages_va as pv
    gid = str(p.get("guild_id") or "")
    morceaux = cid.split(":")
    if gid not in RANGE_PAR_MODEL or len(morceaux) != 3 or morceaux[1] not in ("o", "f") \
            or not morceaux[2].isdigit():
        return _ephemere("Action inconnue.")
    action, uid = morceaux[1], morceaux[2]
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    if not _ptf.page_du_va(uid)[0]:
        return _ephemere("Pas encore de page : ton lien se crée avec ton rôle de model.")
    if p.get("type") == 3 and action == "o":
        f = fenetre_page(gid, uid)
        c = _ptf.champs_de_page(uid)
        f["data"]["custom_id"] = f"{PAGE_POLE}f:{uid}"
        f["data"]["title"] = "Ma page"
        for bloc in f["data"]["components"]:
            comp = bloc.get("component") or {}
            v = str(c.get(comp.get("custom_id")) or "")
            if comp.get("type") == 4:
                comp.pop("value", None)
                if v and len(v) <= int(comp.get("max_length") or 0):
                    comp["value"] = v
        return f
    if p.get("type") != 5 or action != "f":
        return _ephemere("Action inconnue.")
    import outils_tickets as ot
    data = p.get("data") or {}
    champs = ot._champs(data.get("components"))
    jointes = ((data.get("resolved") or {}).get("attachments") or {})
    pieces: Dict[str, Any] = {}
    for cle_img in ("photo", "fond"):
        ids = [str(x) for x in (champs.get(cle_img) or []) if x] if isinstance(champs.get(cle_img), list) else []
        piece = jointes.get(ids[0]) if ids else None
        if ids and not (isinstance(piece, dict) and piece.get("url")):
            return _ephemere("📎 Image non reçue, renvoie-la.")
        if piece and not str(piece.get("content_type") or "").startswith("image/"):
            return _ephemere("📎 Ce n'est pas une image.")
        if piece and int(piece.get("size") or 0) > pv.PHOTO_MAX:
            return _ephemere(f"📎 Image trop lourde ({pv.PHOTO_MAX // (1024 * 1024)} Mo au plus).")
        if piece:
            pieces[cle_img] = piece
    avant = _ptf.champs_de_page(uid)
    nom = pv.nettoyer(champs.get("nom"), pv.MAX_NOM)
    bouton = pv.nettoyer(champs.get("bouton"), pv.MAX_BOUTON)
    bio = pv.nettoyer(champs.get("bio"), pv.MAX_BIO, lignes=4) if "bio" in champs else None
    nom = nom if nom and nom != avant.get("nom") else None
    bouton = bouton if bouton and bouton != avant.get("bouton") else None
    # une bio vide n'efface que si elle avait été remplie ici (préremplie)
    bio = bio if bio and bio != (avant.get("bio") or "") or (bio == "" and avant.get("bio")) else None
    if not (pieces or nom or bouton or bio is not None):
        return _ephemere("Rien n'a changé.")
    jeton = str(p.get("token") or "")

    def modifier():
        images: Dict[str, Optional[bytes]] = {"photo": None, "fond": None}
        for cle_img, piece_img in pieces.items():
            octets, err = _telecharger_image(str(piece_img["url"]), pv.PHOTO_MAX)
            if not err:
                preparer = pv.preparer_photo if cle_img == "photo" else pv.preparer_fond
                images[cle_img], err = preparer(octets or b"")
            if err:
                _suite(jeton, f"✕ {'Photo' if cle_img == 'photo' else 'Fond'} : {err}", p)
                return
        r = _ptf.modifier_ma_page(uid, nom=nom, bio=bio, bouton=bouton,
                                  photo=images["photo"], fond=images["fond"])
        _suite(jeton, "✅ Ta page est à jour." if r.get("ok") else f"✕ {r.get('erreur')}", p)
    _EN_FOND(modifier)
    return _differer()


_traiter_sans_page_pole = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    try:
        rep = _page_pole(p or {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] POLE : {type(e).__name__}: {e}", flush=True)
        if str((((p or {}).get("data") or {}).get("custom_id")) or "").startswith(PAGE_POLE):
            return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
        rep = None
    return rep if rep is not None else _traiter_sans_page_pole(p)


# ─── « 🐦 Tes comptes » : les comptes Twitter du VA (03/12/2026) ──────────
# Propriétaire, devant le menu d'un VA de POLE TWITTER FR : un bouton « pour
# que les VA puissent mettre directement leur lien, un peu comme pour
# Instagram, mais pour Twitter » ; « uniquement les FR actuellement ». La
# page est celle de comptes_x (stockage à part, vue du dashboard dans Twitter
# Analytics) ; ses serveurs sont lus là-bas (comptes_x.SERVEURS). Un bouton
# lien, comme « Voir ma page » : l'adresse suit l'id Discord et ne change pas.
# La section porte le nombre de comptes : le menu est redessiné au tour
# suivant un ajout (son empreinte change).
_corps_menu_sans_comptes_x = _corps_menu


def _section_comptes_x(gid: str, uid: str) -> Optional[Dict[str, Any]]:
    import comptes_x as cx
    # sans ticket (le staff qui ouvre 📋・menu) : pas de page à préparer
    fiche = _fiche(gid, uid)
    if gid not in cx.SERVEURS or not fiche or fiche.get("parti"):
        return None
    url = cx.lien(gid, uid)
    if not url:
        return None
    n = cx.nombre(gid, uid)
    etat = "Pas encore de compte" if not n else f"{n} compte{'s' if n > 1 else ''} enregistré{'s' if n > 1 else ''}"
    return {"type": 9, "components": [{"type": 10, "content": f"**🐦 Tes comptes Twitter**\n{etat}"}],
            "accessory": {"type": 2, "style": 5, "label": "Ajouter" if not n else "Voir / ajouter",
                          "url": url}}


def _corps_menu(gid: str, uid: str, rangs: List[Dict[str, Any]], extra: str = "",   # noqa: F811
                avec_page: Optional[bool] = None) -> List[Dict[str, Any]]:
    corps = _corps_menu_sans_comptes_x(gid, uid, rangs, extra, avec_page)
    try:
        section = _section_comptes_x(str(gid), str(uid))
    except Exception as e:                                   # noqa: BLE001
        print(f"[comptes-x] menu de {uid} : {type(e).__name__}: {e}", flush=True)
        section = None
    if not section or not corps or not isinstance(corps[0].get("components"), list):
        return corps
    blocs = corps[0]["components"]

    def titre(b: Dict[str, Any]) -> str:
        return str(next((x.get("content") for x in [b] + list(b.get("components") or [])
                         if isinstance(x, dict) and x.get("content")), "") or "")
    # juste avant 💳 Paiement ; sans lui, avant le trait qui précède les boutons
    i = next((k for k, b in enumerate(blocs) if isinstance(b, dict)
              and titre(b).startswith("**💳 Paiement**")), None)
    if i is None:
        i = max((k for k, b in enumerate(blocs) if isinstance(b, dict) and b.get("type") == 14),
                default=len(blocs))
        i = i if i > 1 else len(blocs)
    blocs.insert(i, section)
    return corps


# ─── ELITE INSTAGRAM : le 📋 Ton menu dans le <pseudo>-lien (05/12/2026) ──
# Propriétaire, capture du menu de TRUST TWITTER à l'appui : « mets ce menu
# sur un truc de plus […] dans le serv, mais avant menu, sync avec Lia ». Le
# salon est créé par Ryuk dans le dossier du VA (cogs/welcome), sa fiche et
# son menu par elite_ig. Servi par Nasse, le bot par défaut (verif_discord.
# bot_du_serveur) : Wario exige un « code grant » et ne s'invite pas.
# JAMAIS dans SERVEURS_TICKETS : ni ticket créé, ni manager, ni niveau, ni
# pastille, ni tri -- le dossier est celui de Youl4b. Le menu ne descend pas
# (MENU_FIXE) : rien d'autre n'est écrit dans ce salon.
ELITE_IG_ID = "1578356194911715410"
MENU_V2.add(ELITE_IG_ID)
MENU_FIXE.add(ELITE_IG_ID)
USDC_RESEAUX_ICI.add(ELITE_IG_ID)
_PLATEFORME[ELITE_IG_ID] = "Elite"
_ACCENT_MENU[ELITE_IG_ID] = 0xE1306C

_boutons_va_sans_elite = boutons_va


def boutons_va(uid: str, confirme: bool = False, a_un_lien: Optional[bool] = None,   # noqa: F811
               gid: str = "", lien_actif: Optional[bool] = None):
    rangs = _boutons_va_sans_elite(uid, confirme=confirme, a_un_lien=a_un_lien,
                                   gid=gid, lien_actif=lien_actif)
    if str(gid) == ELITE_IG_ID and not any(
            str(b.get("custom_id") or "").startswith("subs:total:")
            for r in rangs or [] for b in r.get("components") or []):
        # le patch du VPS ne pose « 📈 » que sur Twitter et Threads, et le
        # dépôt que sur TRUST INSTAGRAM (plus haut)
        b = {"type": 2, "style": 3, "label": "Mes stats",
             "custom_id": f"subs:total:{uid}", "emoji": {"name": "📈"}}
        rangs = list(rangs or [])
        if rangs and len(rangs[-1].get("components") or []) < 5:
            rangs[-1].setdefault("components", []).append(b)
        else:
            rangs.append({"type": 1, "components": [b]})
    return rangs


# Sans accueil épinglé, rien ne redessinait le menu après « Créer son lien »,
# « Désactiver » ou « Réactiver » : le lien neuf n'apparaissait qu'au tour
# suivant, et le bouton restait à l'envers.
_poser_lien_accueil_sans_elite = _poser_lien_dans_accueil
_marquer_lien_accueil_sans_elite = _marquer_lien_dans_accueil


def _poser_lien_dans_accueil(gid: str, uid: str, salon: str, r: Dict[str, Any]) -> None:   # noqa: F811
    _poser_lien_accueil_sans_elite(gid, uid, salon, r)
    if str(gid) == ELITE_IG_ID:
        redessiner_accueil(gid, uid)


def _marquer_lien_dans_accueil(gid: str, uid: str, salon: str, actif: bool) -> None:   # noqa: F811
    _marquer_lien_accueil_sans_elite(gid, uid, salon, actif)
    if str(gid) == ELITE_IG_ID:
        _EN_FOND(lambda: redessiner_accueil(gid, uid))


# ─── ELITE INSTAGRAM : « 📄 Ta page · ✏️ Modifier » (05/12/2026) ──────────
# Propriétaire, devant le menu d'un VA d'élite : « c'est où […] pour modifier
# le lien […] changer la page ? ». Son lien EST sa page : la fenêtre de TRUST
# TWITTER, posée directement dessus (elite_ig.modifier_ma_page), comme sur
# POLE TWITTER FR (_page_pole, dont ceci reprend le déroulé à un module près).
PAGE_ELITE = "epg:"
_sections_page_sans_elite = _sections_page


def _sections_page(gid: str, uid: str, compact: bool = False) -> List[Dict[str, Any]]:   # noqa: F811
    if str(gid) != ELITE_IG_ID:
        return _sections_page_sans_elite(gid, uid, compact)
    import elite_ig
    if (_fiche(gid, uid) or {}).get("parti") or not elite_ig.page_du_va(str(uid))[0]:
        return []
    return [{"type": 9, "components": [{"type": 10, "content": "**📄 Ta page**\n-# Photo, nom, bio, "
                                                               "texte du bouton, image de fond"}],
             "accessory": {"type": 2, "style": 2, "label": "Modifier", "emoji": {"name": "✏️"},
                           "custom_id": f"{PAGE_ELITE}o:{uid}"}}]


def _page_elite(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(PAGE_ELITE) or p.get("type") not in (3, 5):
        return None
    import elite_ig
    import pages_va as pv
    gid = str(p.get("guild_id") or "")
    morceaux = cid.split(":")
    if gid != ELITE_IG_ID or len(morceaux) != 3 or morceaux[1] not in ("o", "f") \
            or not morceaux[2].isdigit():
        return _ephemere("Action inconnue.")
    action, uid = morceaux[1], morceaux[2]
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    if not elite_ig.page_du_va(uid)[0]:
        return _ephemere("Pas encore de lien : 🔗 Créer son lien d'abord.")
    if p.get("type") == 3 and action == "o":
        f = fenetre_page(gid, uid)
        c = elite_ig.champs_de_page(uid)
        f["data"]["custom_id"] = f"{PAGE_ELITE}f:{uid}"
        f["data"]["title"] = "Ma page"
        for bloc in f["data"]["components"]:
            comp = bloc.get("component") or {}
            v = str(c.get(comp.get("custom_id")) or "")
            if comp.get("type") == 4:
                comp.pop("value", None)
                if v and len(v) <= int(comp.get("max_length") or 0):
                    comp["value"] = v
        return f
    if p.get("type") != 5 or action != "f":
        return _ephemere("Action inconnue.")
    import outils_tickets as ot
    data = p.get("data") or {}
    champs = ot._champs(data.get("components"))
    jointes = ((data.get("resolved") or {}).get("attachments") or {})
    pieces: Dict[str, Any] = {}
    for cle_img in ("photo", "fond"):
        ids = [str(x) for x in (champs.get(cle_img) or []) if x] if isinstance(champs.get(cle_img), list) else []
        piece = jointes.get(ids[0]) if ids else None
        if ids and not (isinstance(piece, dict) and piece.get("url")):
            return _ephemere("📎 Image non reçue, renvoie-la.")
        if piece and not str(piece.get("content_type") or "").startswith("image/"):
            return _ephemere("📎 Ce n'est pas une image.")
        if piece and int(piece.get("size") or 0) > pv.PHOTO_MAX:
            return _ephemere(f"📎 Image trop lourde ({pv.PHOTO_MAX // (1024 * 1024)} Mo au plus).")
        if piece:
            pieces[cle_img] = piece
    avant = elite_ig.champs_de_page(uid)
    nom = pv.nettoyer(champs.get("nom"), pv.MAX_NOM)
    bouton = pv.nettoyer(champs.get("bouton"), pv.MAX_BOUTON)
    bio = pv.nettoyer(champs.get("bio"), pv.MAX_BIO, lignes=4) if "bio" in champs else None
    nom = nom if nom and nom != avant.get("nom") else None
    bouton = bouton if bouton and bouton != avant.get("bouton") else None
    # une bio vide n'efface que si elle avait été remplie ici (préremplie)
    bio = bio if bio and bio != (avant.get("bio") or "") or (bio == "" and avant.get("bio")) else None
    if not (pieces or nom or bouton or bio is not None):
        return _ephemere("Rien n'a changé.")
    jeton = str(p.get("token") or "")

    def modifier():
        images: Dict[str, Optional[bytes]] = {"photo": None, "fond": None}
        for cle_img, piece_img in pieces.items():
            octets, err = _telecharger_image(str(piece_img["url"]), pv.PHOTO_MAX)
            if not err:
                preparer = pv.preparer_photo if cle_img == "photo" else pv.preparer_fond
                images[cle_img], err = preparer(octets or b"")
            if err:
                _suite(jeton, f"✕ {'Photo' if cle_img == 'photo' else 'Fond'} : {err}", p)
                return
        r = elite_ig.modifier_ma_page(uid, nom=nom, bio=bio, bouton=bouton,
                                      photo=images["photo"], fond=images["fond"])
        _suite(jeton, "✅ Ta page est à jour." if r.get("ok") else f"✕ {r.get('erreur')}", p)
    _EN_FOND(modifier)
    return _differer()


_traiter_sans_page_elite = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    try:
        rep = _page_elite(p or {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[page] ELITE : {type(e).__name__}: {e}", flush=True)
        if str((((p or {}).get("data") or {}).get("custom_id")) or "").startswith(PAGE_ELITE):
            return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
        rep = None
    return rep if rep is not None else _traiter_sans_page_elite(p)


# ─── TRUST INSTAGRAM : « 🔗 Tes liens » preess.me, ➕ sans attendre (12/12/2026) ──
# Propriétaire : « 5 liens pour chaque personne […] ils peuvent ajouter des
# liens autant qu'ils veulent […] jusqu'à 20 », puis « tu retires pas les liens
# qu'il y a déjà » et « pour Twitter, ne change rien ». Les liens preess.me
# (liens_preess, créés dans OpenScale par un service root) s'AJOUTENT sous
# « 📄 Tes pages » : rien de ce bloc ne disparaît, sauf le ➕ qui demandait un
# lien à un manager — le VA qui a ses liens preess en ajoute un tout de suite,
# sans validation. Un VA sans lien preess garde le menu d'avant, tel quel.
# Le bouton reste sous le préfixe « pgd: » : le 📋・menu du salon commun le
# range déjà en bas, à côté de 🎬 et 📷 (_corps_menu).
#
# Le même jour, après la mise en ligne : « tu leur donnes un à chacun […] le
# plus, là maintenant il est automatique, juste il est bridé à 5, et au-delà de
# 5, il faut juste une request que je peux accepter tranquillement […] Sinon ils
# vont abuser ». Un lien au départ ; ➕ « Ajouter un lien » en donne un tout de
# suite jusqu'à 5 ; à partir de 5, le bouton devient « Demander un lien » : la
# demande est posée dans le ticket ET dans le salon du staff (celui des
# demandes de lien, mêmes ✅ / ❌, même staff : _manager_des_pages), le lien
# n'est donné qu'au ✅. Registre des demandes : liens_preess.
#
# ELITE INSTAGRAM, le même jour : « tu peux refaire les liens aussi pour Elite
# Instagram ? […] chacun d'entre eux à disposition 5 liens […] quand je fais
# plus, ça fait la même chose ». Le bloc et le ➕ valent donc pour tout serveur
# de liens_preess.SERVEURS ; là-bas il se pose sous « 📄 Ta page » dans le
# <pseudo>-lien, et la demande au-delà de 5 tombe dans ce salon et dans celui
# du staff (créé au premier besoin, fermé aux VA : ils ne s'y voient pas).
# Leurs menus suivent le fichier par elite_ig.suivre (toutes les 10 minutes) :
# le tour des couleurs, plus bas, ne passe pas sur ce serveur.
LIEN_PREESS = DEMANDE_PREFIXE + "os:"
LIEN_PREESS_OUI = DEMANDE_PREFIXE + "oso:"
LIEN_PREESS_NON = DEMANDE_PREFIXE + "osn:"
LIEN_PREESS_ATTENTE = DEMANDE_PREFIXE + "osa:"
_PREFIXES_PREESS = (LIEN_PREESS, LIEN_PREESS_OUI, LIEN_PREESS_NON, LIEN_PREESS_ATTENTE)
_sections_page_sans_preess = _sections_page


def _sections_page(gid: str, uid: str, compact: bool = False) -> List[Dict[str, Any]]:   # noqa: F811
    s = _sections_page_sans_preess(gid, uid, compact)
    try:
        import liens_preess as lp
        if str(gid) not in lp.SERVEURS:
            return s
        urls = lp.liens(gid, uid)
        parti = bool((_fiche(gid, uid) or {}).get("parti"))
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] menu de {gid}:{uid} : {type(e).__name__}: {e}", flush=True)
        return s
    if not urls or parti:
        return s
    ancien = DEMANDE_PREFIXE + "new:"
    s = [b for b in s if not (b.get("type") == 1 and len(b.get("components") or []) == 1
                              and str(b["components"][0].get("custom_id") or "").startswith(ancien))]
    n = len(urls)
    s.append({"type": 10, "content": f"**🔗 Tes liens** · {n}/{lp.AUTO if n < lp.AUTO else lp.MAX}\n"
                                     + "\n".join(f"{i} · {u}" for i, u in enumerate(urls, 1))})
    if n >= lp.MAX:
        return s
    if n >= lp.AUTO and lp.demande_en_attente(gid, uid):
        bouton = {"type": 2, "style": 2, "label": "Demande en attente", "emoji": {"name": "⏳"},
                  "custom_id": f"{LIEN_PREESS_ATTENTE}{uid}", "disabled": True}
    else:
        bouton = {"type": 2, "style": 1, "label": "Ajouter un lien" if n < lp.AUTO else "Demander un lien",
                  "emoji": {"name": "➕"}, "custom_id": f"{LIEN_PREESS}{uid}"}
    s.append({"type": 1, "components": [bouton]})
    return s


def _boutons_demande_preess(uid: str, did: str) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": [
        {"type": 2, "style": 3, "label": "Accepter", "emoji": {"name": "✅"},
         "custom_id": f"{LIEN_PREESS_OUI}{uid}:{did}"},
        {"type": 2, "style": 4, "label": "Refuser", "emoji": {"name": "❌"},
         "custom_id": f"{LIEN_PREESS_NON}{uid}:{did}"}]}]


def _messages_demande_preess(x: Dict[str, Any]) -> List[Tuple[str, str]]:
    paires = [(str(x.get("salon") or ""), str(x.get("message") or "")),
              (str(x.get("staff_salon") or ""), str(x.get("staff_message") or ""))]
    return [(a, b) for a, b in paires if a and b]


def _ecrire_demande_preess(uid: str, x: Dict[str, Any], suite: str, boutons: Any = None) -> None:
    """Les deux messages de la demande (ticket, salon du staff) au même état.
    Ne lève pas."""
    for salon, mid in _messages_demande_preess(x):
        lieu = f" · <#{x.get('salon')}>" if salon == str(x.get("staff_salon") or "") and x.get("salon") else ""
        try:
            code, _r = _api_reseau("PATCH", f"/channels/{salon}/messages/{mid}", json={
                "content": _tete_demande(uid) + lieu + suite, "components": boutons or [],
                "allowed_mentions": {"parse": []}})
            if code != 200:
                print(f"[lien preess] message de demande non mis à jour (HTTP {code})", flush=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[lien preess] message de demande non mis à jour : {type(e).__name__}: {e}", flush=True)


def _demander_lien_preess(p: Dict[str, Any], gid: str, uid: str, f: Dict[str, Any], qui: str) -> Dict[str, Any]:
    """➕ à partir de AUTO liens : la demande, posée dans le ticket et chez le staff."""
    import liens_preess as lp
    salon = str(f.get("salon") or "")
    if not salon:
        return _ephemere("Pas de ticket pour ce VA.")
    r = lp.creer_demande(gid, uid, par=qui, salon=salon)
    if r.get("deja"):
        return _ephemere("⏳ Demande déjà en attente.")
    did, jeton = str(r["id"]), str(p.get("token") or "")

    def poster() -> None:
        try:
            code, rep = _api_reseau("POST", f"/channels/{salon}/messages", json={
                "content": _tete_demande(uid), "components": _boutons_demande_preess(uid, did),
                "allowed_mentions": {"parse": [], "users": [str(uid)]}})
        except Exception as e:                               # noqa: BLE001
            code, rep = 0, f"{type(e).__name__}: {e}"
        if code in (200, 201) and isinstance(rep, dict) and rep.get("id"):
            lp.noter_demande(did, message=str(rep["id"]))
            try:
                sid = salon_demandes(gid)
                if sid:
                    code2, rep2 = _api_reseau("POST", f"/channels/{sid}/messages", json={
                        "content": _tete_demande(uid) + f" · <#{salon}>",
                        "components": _boutons_demande_preess(uid, did), "allowed_mentions": {"parse": []}})
                    if code2 in (200, 201) and isinstance(rep2, dict) and rep2.get("id"):
                        lp.noter_demande(did, staff_salon=sid, staff_message=str(rep2["id"]))
                    else:
                        print(f"[lien preess] demande {did} : copie du staff non posée (HTTP {code2})", flush=True)
            except Exception as e:                           # noqa: BLE001
                print(f"[lien preess] demande {did} : copie du staff : {type(e).__name__}: {e}", flush=True)
            _suite(jeton, f"🔗 Demande envoyée : réponse dans <#{salon}>.", p)
        else:
            # sans message, personne ne pourrait répondre : « ⏳ » à vie
            lp.trancher(did, "annulee")
            print(f"[lien preess] demande {did} de {gid}:{uid} : message non posé (HTTP {code}) "
                  f"{str(rep)[:120]}", flush=True)
            _suite(jeton, "✕ Demande non envoyée, reclique dans un instant.", p)
        _maj_menu_v2(gid, uid)
    _EN_FOND(poster)
    return _differer()


def _trancher_lien_preess(p: Dict[str, Any], cid: str) -> Dict[str, Any]:
    """✅ / ❌ du staff sur une demande de lien preess."""
    import liens_preess as lp
    gid = str(p.get("guild_id") or "")
    oui = cid.startswith(LIEN_PREESS_OUI)
    morceaux = cid[len(LIEN_PREESS_OUI if oui else LIEN_PREESS_NON):].split(":")
    if gid not in lp.SERVEURS or len(morceaux) != 2 or not morceaux[0].isdigit() \
            or not re.fullmatch(r"[0-9a-f]{4,32}", morceaux[1]):
        return _ephemere("Action inconnue.")
    uid, did = morceaux
    membre = p.get("member") or {}
    qui = str(((membre.get("user") or {}).get("id")) or "")
    if not _manager_des_pages(gid, uid, membre):
        return _ephemere("Seul le staff peut accepter ou refuser un lien.")
    x = lp.demande(did)
    if not x or str(x.get("uid")) != uid or str(x.get("gid")) != gid:
        return _ephemere("Demande introuvable.")
    if not lp.trancher(did, "acceptee" if oui else "refusee", par=qui):
        return _ephemere("Demande déjà " + _ETAT_DEMANDE_DIT.get(str(lp.demande(did).get("etat")), "traitée") + ".")
    jeton = str(p.get("token") or "")

    def suite() -> None:
        if not oui:
            _ecrire_demande_preess(uid, x, f"\n❌ Refusée par <@{qui}>")
            _suite(jeton, "❌ Demande refusée.", p)
            _maj_menu_v2(gid, uid)
            return
        if len(lp.liens(gid, uid)) >= lp.MAX:
            _ecrire_demande_preess(uid, x, f"\n✅ Acceptée par <@{qui}> — déjà {lp.MAX} liens, rien créé")
            _suite(jeton, f"Ce VA a déjà ses {lp.MAX} liens.", p)
            _maj_menu_v2(gid, uid)
            return
        r = lp.attendre(lp.demander(gid, uid, par=qui))
        if r and r.get("ok") and r.get("url"):
            _ecrire_demande_preess(uid, x, f"\n✅ Acceptée par <@{qui}> — {r['url']}")
            _suite(jeton, f"✅ Lien donné : {r['url']}", p)
        else:
            # le lien n'existe pas : la demande attend de nouveau, ses boutons servent encore
            lp.rouvrir(did)
            _suite(jeton, "✕ " + str((r or {}).get("erreur") or "Lien non créé, reclique dans un instant."), p)
        _maj_menu_v2(gid, uid)
    _EN_FOND(suite)
    return _differer()


def _lien_preess(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Le clic « ➕ Ajouter un lien » d'un VA qui a ses liens preess.me : la
    demande part au service, la réponse arrive en privé, le menu est redessiné.
    None si ce n'est pas le nôtre."""
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(_PREFIXES_PREESS) or p.get("type") != 3:
        return None
    if cid.startswith((LIEN_PREESS_OUI, LIEN_PREESS_NON)):
        return _trancher_lien_preess(p, cid)
    if cid.startswith(LIEN_PREESS_ATTENTE):
        return _ephemere("⏳ Ta demande attend la réponse du staff.")
    import liens_preess as lp
    import pages_va as pv
    gid, uid = str(p.get("guild_id") or ""), cid[len(LIEN_PREESS):]
    if gid not in lp.SERVEURS or not uid.isdigit():
        return _ephemere("Action inconnue.")
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    f = _fiche(gid, uid)
    # la règle des pages : un VA parti ou au lien coupé n'en reçoit pas d'autre.
    # openscale=True : sans lui, un VA dont le lien est né dans OpenScale (pas
    # de GetMySocial) lisait « Il te faut d'abord ton lien » (VA 456, 25/12)
    sert, raison = pv.en_service(gid, uid, ticket=f, openscale=True)
    if not sert:
        return _ephemere(_TEXTE_HORS_SERVICE.get(raison, "Pas encore ouvert."))
    n = len(lp.liens(gid, uid))
    if not n:
        return _ephemere("Pas encore ouvert.")
    if n >= lp.MAX:
        return _ephemere(f"Tu as déjà tes {lp.MAX} liens.")
    if lp.en_attente(gid, uid):
        return _ephemere("⏳ Ton lien arrive.")
    qui = str((((p.get("member") or {}).get("user") or {}).get("id")) or "")
    if n >= lp.AUTO:
        return _demander_lien_preess(p, gid, uid, f, qui)
    did, jeton = lp.demander(gid, uid, par=qui), str(p.get("token") or "")

    def creer() -> None:
        r = lp.attendre(did)
        if r and r.get("ok") and r.get("url"):
            _suite(jeton, f"🔗 Ton nouveau lien : {r['url']}", p)
        else:
            _suite(jeton, "✕ " + str((r or {}).get("erreur") or "Lien non créé, reclique dans un instant."), p)
        _maj_menu_v2(gid, uid)
    _EN_FOND(creer)
    return _differer()


_traiter_sans_lien_preess = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    try:
        rep = _lien_preess(p or {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] clic : {type(e).__name__}: {e}", flush=True)
        if str((((p or {}).get("data") or {}).get("custom_id")) or "").startswith(_PREFIXES_PREESS):
            return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
        rep = None
    return rep if rep is not None else _traiter_sans_lien_preess(p)


# Les menus déjà posés ne se recalculent sur ce serveur qu'à un clic ou à un
# changement de page : après la mise en ligne, aucun des 85 tickets ne montrait
# « 🔗 Tes liens » (relevé sur Discord, 12/12). Au tour des couleurs, si le
# fichier des liens preess a changé depuis le dernier passage (premiers liens,
# lien ajouté, VA nouvellement servi), les menus sont recalculés en fond :
# rafraichir_menus n'envoie rien pour un menu qui n'a pas bougé.
_PREESS_VU: Dict[str, float] = {}
_couleurs_et_tri_sans_preess = _couleurs_et_tri


def _couleurs_et_tri(gid: str, sur_serveur) -> None:   # noqa: F811
    _couleurs_et_tri_sans_preess(gid, sur_serveur)
    gid = str(gid)
    if gid != AGENCY_IG_ID:
        return
    try:
        import liens_preess as lp
        f = lp._fichier()
        vu = f.stat().st_mtime if f.exists() else 0.0
        if vu and _PREESS_VU.get(gid) != vu:
            _PREESS_VU[gid] = vu

            def refaire(g: str = gid) -> None:
                # un passage coupé (Discord limite le débit) reprend au tour suivant
                if (rafraichir_menus(g) or {}).get("rates"):
                    _PREESS_VU.pop(g, None)
            with sur_serveur(gid):
                _en_fond(refaire)
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] menus de {gid} : {type(e).__name__}: {e}", flush=True)


# ─── TRUST INSTAGRAM : chaque lien preess.me se modifie (12/12/2026) ──────
# Propriétaire : « pour tous les VA […] sur Trust Instagram, tu peux rendre
# n'importe quelle page modifiable […] par défaut la page template générale,
# en rose. Et après, tu mets les différents templates, blonde et l'autre »,
# « changer, c'est l'image en fond et les écritures », et, l'exemple vu :
# « oui pose, mais mets que celui de base déjà sur les liens et après c'est
# eux qui changent ». Sous « 🔗 Tes liens », un ✏️ par lien (une liste au-delà
# de LIENS_PREESS_BOUTONS : cinq boutons par rangée chez Discord) ; il ouvre
# en privé les trois templates (celui du lien en vert) et « Modifier
# moi-même », la fenêtre des pages (photo, nom, bio, texte du bouton, fond).
# Rien n'est écrit ici : la demande part au service (liens_preess), qui ne
# touche que la page — adresse, tracking, 80/20, pays et Telegram restent.
# ELITE INSTAGRAM, le même jour, devant le menu d'un VA d'élite : « comment le
# VA peut modifier ces liens s'il le veut » — « oui, ajoute-le ». Le ✏️ vaut
# donc pour tout serveur de liens_preess.SERVEURS ; là-bas, « ✏️ Modifier » de
# « 📄 Ta page » reste celui de sa page GetMySocial.
# Préfixe à part (« lpe: ») : dans le 📋・menu du salon commun, le seul bouton
# « pgd: » attendu est le ➕, rangé en dernier (_corps_menu).
LIEN_PREESS_EDIT = "lpe:"
LIENS_PREESS_BOUTONS = 5
_CID_LIEN_PREESS_EDIT = re.compile(r"lpe:(o|m|f|l[a-z]{3,12}):(\d{1,2}):(\d{5,25})")
_CID_LIEN_PREESS_LISTE = re.compile(r"lpe:s:(\d{5,25})")
_sections_page_sans_modif_preess = _sections_page


def _rangee_modifier_preess(uid: str, urls: List[str]) -> Dict[str, Any]:
    if len(urls) <= LIENS_PREESS_BOUTONS:
        return {"type": 1, "components": [
            {"type": 2, "style": 2, "label": "Modifier" if len(urls) == 1 else str(i), "emoji": {"name": "✏️"},
             "custom_id": f"{LIEN_PREESS_EDIT}o:{i}:{uid}"} for i in range(1, len(urls) + 1)]}
    return {"type": 1, "components": [
        {"type": 3, "custom_id": f"{LIEN_PREESS_EDIT}s:{uid}", "placeholder": "✏️ Modifier un lien",
         "options": [{"label": f"{i} · {u.split('//', 1)[-1]}"[:100], "value": str(i)}
                     for i, u in enumerate(urls, 1)][:25]}]}


def _sections_page(gid: str, uid: str, compact: bool = False) -> List[Dict[str, Any]]:   # noqa: F811
    s = _sections_page_sans_modif_preess(gid, uid, compact)
    i = next((k for k, b in enumerate(s) if b.get("type") == 10
              and str(b.get("content") or "").startswith("**🔗 Tes liens**")), None)
    if i is None:
        return s
    try:
        import liens_preess as lp
        # liens() ne rend rien hors de liens_preess.SERVEURS
        urls = lp.liens(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] ✏️ du menu de {gid}:{uid} : {type(e).__name__}: {e}", flush=True)
        return s
    return s[:i + 1] + [_rangee_modifier_preess(str(uid), urls)] + s[i + 1:] if urls else s


def _choix_look_preess(uid: str, n: int, url: str, actuel: str) -> Dict[str, Any]:
    """✏️ d'un lien : ses trois templates (celui en place en vert) et la fenêtre."""
    import liens_preess as lp
    bts = [{"type": 2, "style": 3 if cle == actuel else 2, "label": libelle, "emoji": {"name": emo},
            "custom_id": f"{LIEN_PREESS_EDIT}l{cle}:{n}:{uid}"} for cle, emo, libelle in lp.LOOKS]
    bts.append({"type": 2, "style": 1, "label": "Modifier moi-même", "emoji": {"name": "✏️"},
                "custom_id": f"{LIEN_PREESS_EDIT}m:{n}:{uid}"})
    return {"type": 4, "data": {"flags": EPHEMERE, "allowed_mentions": {"parse": []},
                                "content": f"**🎨 Lien {n}** · {url.split('//', 1)[-1]}",
                                "components": [{"type": 1, "components": bts}]}}


def _modifier_lien_preess(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Les clics « lpe: » et la fenêtre d'un lien preess.me, ou None si ce
    n'est pas le nôtre."""
    cid = str(((p.get("data") or {}).get("custom_id")) or "")
    if not cid.startswith(LIEN_PREESS_EDIT) or p.get("type") not in (3, 5):
        return None
    gid = str(p.get("guild_id") or "")
    m, liste = _CID_LIEN_PREESS_EDIT.fullmatch(cid), _CID_LIEN_PREESS_LISTE.fullmatch(cid)
    import liens_preess as lp
    if gid not in lp.SERVEURS or not (m or liste):
        return _ephemere("Action inconnue.")
    if liste:
        uid = liste.group(1)
        choix = [str(v) for v in ((p.get("data") or {}).get("values") or [])]
        if p.get("type") != 3 or not choix or not re.fullmatch(r"\d{1,2}", choix[0]):
            return _ephemere("Action inconnue.")
        action, n = "o", int(choix[0])
        if _menu_v2_clique(p) == (gid, uid):
            # Discord garderait le lien choisi dans la liste, et le rechoisir
            # n'enverrait plus rien : le menu redessiné la remet à zéro
            salon_m, mid_m = str(p.get("channel_id") or ""), str(((p.get("message") or {}).get("id")) or "")
            _EN_FOND(lambda: _redessiner_menu(gid, uid, salon_m, mid_m))
    else:
        action, n, uid = m.group(1), int(m.group(2)), m.group(3)
    if (action == "f") != (p.get("type") == 5):
        return _ephemere("Action inconnue.")
    if not _droit_usdc(gid, uid, p):
        return _ephemere("Seul ce VA ou son manager peut s'en servir.")
    import pages_va as pv
    # la règle des pages : un VA parti ou au lien coupé ne modifie plus rien
    sert, raison = pv.en_service(gid, uid, ticket=_fiche(gid, uid), openscale=True)
    if not sert:
        return _ephemere(_TEXTE_HORS_SERVICE.get(raison, "Pas encore ouvert."))
    urls = lp.liens(gid, uid)
    if not 1 <= n <= len(urls):
        return _ephemere("Lien inconnu.")
    url, avant = urls[n - 1], lp.details(gid, uid)[n - 1]
    if action == "o":
        return _choix_look_preess(uid, n, url, str(avant.get("look") or ""))
    if action == "m":
        f = fenetre_page(gid, uid, n, champs=avant)
        f["data"].update(custom_id=f"{LIEN_PREESS_EDIT}f:{n}:{uid}", title=f"Lien {n}")
        return f
    qui = str((((p.get("member") or {}).get("user") or {}).get("id")) or "")
    jeton, court = str(p.get("token") or ""), url.split("//", 1)[-1]
    if action == "f":
        refus, nom, bio, bouton, pieces = _saisie_fenetre(p, avant)
        if refus is not None:
            return refus
        if lp.en_attente(gid, uid):
            return _ephemere("⏳ Un instant, ta demande d'avant se termine.")

        def modifier() -> None:
            images, err = _images_de_la_fenetre(pieces)
            if err:
                _suite(jeton, err, p)
                return
            r = lp.attendre(lp.demander_modif(gid, uid, n, par=qui, nom=nom, bio=bio, bouton=bouton,
                                              photo=images["photo"], fond=images["fond"]))
            _suite(jeton, f"✅ Lien {n} à jour · {court}" if r and r.get("ok")
                   else "✕ " + str((r or {}).get("erreur") or "Page non modifiée, reclique dans un instant."), p)
        _EN_FOND(modifier)
        return _differer()
    look = next((x for x in lp.LOOKS if x[0] == action[1:]), None)
    if not look:
        return _ephemere("Template inconnu.")
    if lp.en_attente(gid, uid):
        return _ephemere("⏳ Un instant, ta demande d'avant se termine.")

    # écrite tout de suite (un 2e clic la voit en attente), attendue en fond
    did = lp.demander_look(gid, uid, n, look[0], par=qui)

    def poser() -> None:
        r = lp.attendre(did)
        _suite(jeton, f"✅ {look[1]} {look[2]} · {court}" if r and r.get("ok")
               else "✕ " + str((r or {}).get("erreur") or "Page non modifiée, reclique dans un instant."), p)
    _EN_FOND(poser)
    return _differer()


_traiter_sans_modif_preess = traiter


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:   # noqa: F811
    try:
        rep = _modifier_lien_preess(p or {})
    except Exception as e:                                   # noqa: BLE001
        print(f"[lien preess] ✏️ : {type(e).__name__}: {e}", flush=True)
        if str((((p or {}).get("data") or {}).get("custom_id")) or "").startswith(LIEN_PREESS_EDIT):
            return _ephemere("✕ Une erreur est survenue, reclique dans un instant.")
        rep = None
    return rep if rep is not None else _traiter_sans_modif_preess(p)
