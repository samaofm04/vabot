# -*- coding: utf-8 -*-
"""presence_mypuls.py — A-t-il commence a chatter a l'heure ? Lu dans MyPuls.

LA REGLE DU PROPRIETAIRE (22/12/2026)

« Quand un chatteur ne commence pas a chatter apres 10 minutes alors qu'il est
cense etre sur un shift, tu le mets en retard ; et si la moitie de son shift il
n'est pas present, tu le mets absent. »

  - un message envoye entre debut - 15 min et debut + 10 min  -> Present ;
  - le premier message plus tard, avant la moitie du shift    -> Retard ;
  - aucun message a la moitie du shift                        -> Absent.

POURQUOI MYPULS ET PAS LE VOCAL

Le pointage par le vocal (presence_shift.py) est arrete depuis le 01/11 : le
bot principal n'est plus sur le serveur des chatteurs, et Siri, qui y est, n'y
voit aucun salon vocal (invite sans permission). MyPuls, lui, date chaque
message envoye, comptes OnlyFans compris.

PAS DE SIGNAL = PAS DE VERDICT

Un chatteur qu'on ne sait pas relier a un compte MyPuls n'est ni present ni
absent : il est « non verifiable », et le motif le dit. Sans ca, un chatteur
qui travaille sur un compte Infloww serait accuse d'absence. De meme, une
lecture MyPuls en echec ne produit aucun verdict.

Le verdict automatique ne remplace JAMAIS un choix du manager : il est range a
part (etat_auto) et le choix du manager passe devant (rapport_managers).
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER_IDS = DATA_DIR / "presence_mypuls_ids.json"
FUSEAU = "Europe/Paris"

AVANCE_MIN = 15          # ecrire un peu avant le debut, c'est etre a l'heure
GRACE_MIN = 10           # « apres 10 minutes » : retard
IDS_AGE_MAX = 6 * 3600   # la table nom -> identifiant MyPuls est relue toutes les 6 h
IDS_JOURS = 7            # relue dans les ventes de la derniere semaine...
IDS_JOURS_PREMIERE = 75  # ...apres une premiere lecture de deux mois et demi

_VERROU = threading.RLock()
_CACHE_COMPTES: Dict[Any, Any] = {}


def _zone():
    from zoneinfo import ZoneInfo
    return ZoneInfo(FUSEAU)


def _norm(t) -> str:
    """Pour comparer deux noms : minuscules, lettres et chiffres seulement."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def bornes(jour: str, shift: str) -> Optional[Dict[str, datetime]]:
    """{debut, grace, moitie, fin} du shift « 20-2 » commence le `jour`."""
    try:
        h1, h2 = [int(x) for x in str(shift).split("-")]
        d = datetime.fromisoformat(str(jour)[:10])
    except Exception:
        return None
    debut = d.replace(hour=h1, tzinfo=_zone())
    duree = (h2 - h1) % 24 or 24
    fin = debut + timedelta(hours=duree)
    return {"debut": debut, "avance": debut - timedelta(minutes=AVANCE_MIN),
            "grace": debut + timedelta(minutes=GRACE_MIN),
            "moitie": debut + timedelta(hours=duree / 2.0), "fin": fin}


def _iso(dt: datetime) -> str:
    return dt.astimezone(_zone()).strftime("%Y-%m-%dT%H:%M:%S")


def _hm(dt: datetime) -> str:
    return dt.astimezone(_zone()).strftime("%Hh%M")


# ─── nom du chatteur -> identifiant MyPuls ───────────────────────────────────
# L'API ne donne le NOM d'un membre que dans les ventes (attributed_user) ; la
# liste des membres et les messages n'ont que l'identifiant. La table est donc
# tiree des ventes recentes. Un chatteur sans vente recente n'y est pas : il
# est « non verifiable », pas absent.

def ids_par_nom(force: bool = False) -> Dict[str, Any]:
    """{"ids": {nom normalise: user_id}, "noms": {nom normalise: nom},
    "pseudos": {pseudo d'equipe normalise: user_id}, "maj"}."""
    with _VERROU:
        d = safe_json.load(str(FICHIER_IDS), default=None)
        # une table d'avant les pseudos d'equipe (27/12/2026) se relit tout de suite
        if (not force and isinstance(d, dict) and isinstance(d.get("ids"), dict)
                and "pseudos" in d and time.time() - float(d.get("maj") or 0) < IDS_AGE_MAX):
            return d
    import mypuls
    fin = datetime.now(_zone()).date()
    # La table se CUMULE : l'identifiant d'un chatteur ne change pas, et un
    # chatteur sans vente ces dernieres semaines (Ivane : derniere vente le
    # 29/11) doit rester reconnu. La premiere lecture remonte plus loin.
    anciens = d if isinstance(d, dict) and isinstance(d.get("ids"), dict) else {}
    jours = IDS_JOURS if anciens.get("ids") else IDS_JOURS_PREMIERE
    r = mypuls.api_team_money((fin - timedelta(days=jours)).isoformat(), fin.isoformat())
    if not r.get("ok"):
        if anciens.get("ids"):
            return anciens               # l'ancienne table vaut mieux que rien
        raise RuntimeError("ventes MyPuls illisibles : %s" % r.get("error"))
    ids, noms = dict(anciens.get("ids") or {}), dict(anciens.get("noms") or {})
    for v in r.get("ventes") or []:
        # brutes de l'API : attributed_user ; deja traduites : chatter
        nom = str(v.get("attributed_user") or v.get("chatter") or "").strip()
        uid = v.get("attributed_user_id")
        if not nom or uid in (None, "") or re.match(r"^\s*ind[ée]termin[ée]", nom, re.I):
            continue
        ids[_norm(nom)] = uid
        noms[_norm(nom)] = nom
    # Les membres de l'equipe, eux, n'ont qu'une adresse : certains chatteurs
    # sont ranges sous leur adresse sur la page des revenus.
    # Et le PSEUDO d'equipe de chacun (« Anjara », « Moyle », « Fréjus »...),
    # celui que l'agence lui a donne sur chaque compte : c'est le nom presque
    # pareil a celui du planning. Sans lui, un chatteur vendu sous son adresse
    # restait « pas relie » (27/12/2026 : 7 des 30 lignes du planning). Un
    # pseudo porte par deux membres ne relie personne.
    pseudos: Dict[str, Any] = {}
    try:
        u = mypuls.api_users()
        for m in (u.get("membres") or []) if u.get("ok") else []:
            mail, uid = str((m or {}).get("email") or "").strip(), (m or {}).get("user_id")
            if mail and uid not in (None, "") and _norm(mail) not in ids:
                ids[_norm(mail)] = uid
            if uid in (None, ""):
                continue
            for c in (m or {}).get("creators") or []:
                ps = _norm((c or {}).get("pseudo") if isinstance(c, dict) else "")
                if ps:
                    pseudos.setdefault(ps, set()).add(uid)
    except Exception:                                   # noqa: BLE001
        pseudos = {}
    if pseudos:
        uniques = {k: next(iter(v)) for k, v in pseudos.items() if len(v) == 1}
    else:                                # /users illisible : l'ancienne table vaut mieux
        uniques = dict(anciens.get("pseudos") or {})
    d = {"ids": ids, "noms": noms, "pseudos": uniques, "maj": time.time()}
    with _VERROU:
        safe_json.write(str(FICHIER_IDS), d)
    return d


def nom_mypuls(pseudo: str, discord: str, chatters: Dict[str, Any], discord_id: str = "") -> str:
    """Le nom MyPuls d'une ligne du planning : par son Discord relie sur la page
    des revenus, sinon par le meme nom. "" si rien ne correspond.

    La page des revenus garde le Discord en pseudo OU en identifiant (les
    chiffres de « Copier l'identifiant ») ; le planning, en pseudo. Angelio
    (« ba_doo ») etait relie par son identifiant et passait pour « pas
    relie » (27/12/2026) : `discord_id` est l'identifiant de la ligne."""
    dc = _norm(str(discord or "").lstrip("@"))
    di = str(discord_id or "").strip()
    if dc or di:
        for nom, meta in (chatters or {}).items():
            if not isinstance(meta, dict):
                continue
            lie = str(meta.get("discord") or "").strip().lstrip("@")
            if (dc and _norm(lie) == dc) or (di and lie == di):
                return nom
    p = _norm(pseudo)
    if p:
        for nom in (chatters or {}):
            if _norm(nom) == p:
                return nom
    return ""


def _uid_de(nom: str, discord: str, chatters: Dict[str, Any], ids: Dict[str, Any],
            pseudos: Optional[Dict[str, Any]] = None, discord_id: str = ""):
    """L'identifiant MyPuls d'une ligne du planning, ou None.

    Dans l'ordre : le Discord relie sur la page des revenus ; le meme nom ;
    le meme pseudo d'equipe MyPuls (« Fréjus » pour « Frejus ») ; enfin UN mot
    du nom ou du Discord egal au pseudo d'un seul membre (« Itokiana
    Mickael » -> « Mickael »). Proprietaire, 27/12/2026 : « normalement, ils
    ont quasiment le meme blaze »."""
    nm = nom_mypuls(nom, discord, chatters, discord_id)
    uid = ids.get(_norm(nm)) if nm else None
    if uid is None:
        uid = ids.get(_norm(nom))
    pseudos = pseudos or {}
    if uid is None:
        uid = pseudos.get(_norm(nom))
    if uid is None:
        mots = {_norm(m) for m in re.split(r"[\s_.\-]+", f"{nom} {str(discord or '').lstrip('@')}")}
        trouves = {pseudos[m] for m in mots if len(m) >= 4 and not m.isdigit() and m in pseudos}
        if len(trouves) == 1:
            uid = next(iter(trouves))
    return uid


def relies(lignes: List[Dict[str, str]]) -> Dict[str, bool]:
    """{id de ligne: reliee a un compte MyPuls ?}, d'apres la table deja relevee
    par le pointage : aucun appel, le planning ne doit pas attendre MyPuls.
    {} si elle n'existe pas encore."""
    d = safe_json.load(str(FICHIER_IDS), default=None)
    if not isinstance(d, dict) or not isinstance(d.get("ids"), dict):
        return {}
    import mypuls
    chatters = mypuls._load_chatters()
    return {l["id"]: _uid_de(l["nom"], l["discord"], chatters, d["ids"], d.get("pseudos") or {},
                             l.get("discord_id") or "") is not None for l in lignes}


# ─── messages ────────────────────────────────────────────────────────────────

def compter(debut: datetime, fin: datetime) -> Dict[str, int]:
    """{user_id (texte): messages envoyes} entre debut et fin. Leve si MyPuls
    ne repond pas : une lecture ratee ne doit pas se lire « zero message »."""
    cle = (_iso(debut), _iso(fin))
    with _VERROU:
        c = _CACHE_COMPTES.get(cle)
        if c and time.time() - c[0] < 90:
            return c[1]
    import mypuls
    r = mypuls.api_get("team/messages/stats", {"start": cle[0], "end": cle[1], "creator": "all",
                                               "chatter": "all", "type": "all"})
    if not r.get("ok"):
        raise RuntimeError("messages MyPuls illisibles : %s" % r.get("error"))
    d = r.get("data") or {}
    lignes = d.get("data") if isinstance(d, dict) else None
    if not isinstance(lignes, list):
        raise RuntimeError("messages MyPuls : reponse sans liste")
    res: Dict[str, int] = {}
    for x in lignes:
        uid = (x or {}).get("user_id")
        if uid in (None, ""):
            continue
        try:
            res[str(uid)] = res.get(str(uid), 0) + int(x.get("total_messages") or 0)
        except (TypeError, ValueError):
            pass
    with _VERROU:
        _CACHE_COMPTES[cle] = (time.time(), res)
        if len(_CACHE_COMPTES) > 200:
            for k in sorted(_CACHE_COMPTES, key=lambda k: _CACHE_COMPTES[k][0])[:100]:
                _CACHE_COMPTES.pop(k, None)
    return res


def premier_message(uid, debut: datetime, fin: datetime) -> Optional[datetime]:
    """L'heure du premier message de ce chatteur dans la fenetre (la liste
    arrive du plus recent au plus ancien : on lit la derniere page)."""
    import mypuls
    prm = {"start": _iso(debut), "end": _iso(fin), "creator": "all", "chatter": uid, "type": "all"}
    r = mypuls.api_get("team/messages", prm)
    if not r.get("ok"):
        return None
    d = r.get("data") or {}
    pages = int(((d.get("pagination") or {}).get("total_pages")) or 1)
    if pages > 1:
        r = mypuls.api_get("team/messages", dict(prm, page=pages))
        if not r.get("ok"):
            return None
        d = r.get("data") or {}
    quand = []
    for m in d.get("data") or []:
        if str((m or {}).get("sender_user_id")) != str(uid):
            continue
        try:
            quand.append(datetime.fromisoformat(str(m.get("sent_at")).replace("Z", "+00:00")))
        except Exception:
            pass
    return min(quand) if quand else None


def dernier_message(uid, debut: datetime, fin: datetime) -> Optional[datetime]:
    """L'heure du dernier message de ce chatteur dans la fenetre (premiere page,
    la liste arrive du plus recent au plus ancien). Leve si MyPuls est
    illisible : « pas lu » n'est pas « rien envoye »."""
    import mypuls
    r = mypuls.api_get("team/messages", {"start": _iso(debut), "end": _iso(fin), "creator": "all",
                                         "chatter": uid, "type": "all"})
    if not r.get("ok"):
        raise RuntimeError("messages MyPuls illisibles : %s" % r.get("error"))
    quand = []
    for m in (r.get("data") or {}).get("data") or []:
        if str((m or {}).get("sender_user_id")) != str(uid):
            continue
        try:
            quand.append(datetime.fromisoformat(str(m.get("sent_at")).replace("Z", "+00:00")))
        except Exception:
            pass
    return max(quand) if quand else None


def derniers(jour: str, shift: str, lignes: List[Dict[str, str]],
             maintenant: Optional[datetime] = None, deja: Optional[Dict[str, int]] = None,
             pause_s: float = 0.4) -> Dict[str, Dict[str, Any]]:
    """{nom: {"heure": "01h42", "total": n}} : le dernier message envoye PENDANT
    le shift (« ecris aussi le dernier message envoye, a quelle heure »,
    proprietaire, 22/12/2026).

    `deja` : {nom: total deja lu}. Un seul appel compte les messages de tout le
    monde ; on ne relit l'heure que de ceux qui ont ecrit depuis (MyPuls repond
    429 si on l'appelle trop vite). Une lecture ratee pour un chatteur le laisse
    a relire au passage suivant, sans bloquer les autres."""
    b = bornes(jour, shift)
    maintenant = maintenant or datetime.now(_zone())
    if not b or maintenant < b["avance"]:
        return {}
    import mypuls
    chatters = mypuls._load_chatters()
    _table = ids_par_nom()
    ids = _table.get("ids") or {}
    pseudos = _table.get("pseudos") or {}
    fin = min(maintenant, b["fin"])
    totaux = compter(b["avance"], fin)
    sortie: Dict[str, Dict[str, Any]] = {}
    for l in lignes:
        nom = str(l.get("nom") or "")
        uid = _uid_de(nom, l.get("discord") or "", chatters, ids, pseudos, l.get("discord_id") or "") if nom else None
        n = totaux.get(str(uid), 0) if uid is not None else 0
        if not n or (deja or {}).get(nom) == n:
            continue
        if sortie and pause_s:
            time.sleep(pause_s)
        try:
            q = dernier_message(uid, b["avance"], fin)
        except Exception as e:                          # noqa: BLE001
            print(f"[pointage] dernier message de {nom} illisible : {type(e).__name__}: {e}", flush=True)
            continue
        if q:
            sortie[nom] = {"heure": _hm(q), "total": n}
    return sortie


# ─── le verdict ──────────────────────────────────────────────────────────────

def verdicts(jour: str, shift: str, lignes: List[Dict[str, str]],
             maintenant: Optional[datetime] = None, deja: Optional[Dict[str, Any]] = None
             ) -> Dict[str, Dict[str, Any]]:
    """{nom: {"etat": present|retard|absent|"", "motif", "final"}} pour les
    lignes [{nom, discord}] du shift. `deja` : les verdicts finals deja poses,
    qu'on ne relit pas. Leve si MyPuls est illisible."""
    b = bornes(jour, shift)
    maintenant = maintenant or datetime.now(_zone())
    if not b or maintenant < b["grace"]:
        return {}
    import mypuls
    chatters = mypuls._load_chatters()
    table = ids_par_nom()
    ids = table.get("ids") or {}
    pseudos = table.get("pseudos") or {}
    sortie: Dict[str, Dict[str, Any]] = {}
    a_juger = []
    for l in lignes:
        nom = str(l.get("nom") or "")
        if not nom:
            continue
        if (deja or {}).get(nom, {}).get("final"):
            continue
        uid = _uid_de(nom, l.get("discord") or "", chatters, ids, pseudos, l.get("discord_id") or "")
        if uid is None:
            sortie[nom] = {"etat": "", "final": False,
                           "motif": "non vérifiable : pas relié à un compte MyPuls"}
            continue
        a_juger.append((nom, uid))
    if not a_juger:
        return sortie

    a_lheure = compter(b["avance"], b["grace"])
    for nom, uid in a_juger:
        if a_lheure.get(str(uid), 0) > 0:
            sortie[nom] = {"etat": "present", "final": True,
                           "motif": "a écrit sur MyPuls avant %s" % _hm(b["grace"])}
    reste = [(n, u) for n, u in a_juger if n not in sortie]
    if not reste:
        return sortie
    borne = min(maintenant, b["moitie"])
    tard = compter(b["avance"], borne)
    # Ne pas ecrire n'accuse que celui qui travaille VRAIMENT sur MyPuls. Ivane
    # chatte sur un compte Infloww depuis fin novembre : sans cette garde, il
    # etait « absent » chaque soir alors qu'il etait a son poste.
    habitue = compter(b["debut"] - timedelta(days=7), b["avance"])
    for nom, uid in reste:
        if tard.get(str(uid), 0) == 0 and habitue.get(str(uid), 0) == 0:
            sortie[nom] = {"etat": "", "final": False,
                           "motif": "non vérifiable : aucun message MyPuls ces 7 derniers jours (compte Infloww ?)"}
            continue
        if tard.get(str(uid), 0) > 0:
            p = premier_message(uid, b["grace"], borne)
            if p:
                minutes = int((p - b["debut"]).total_seconds() // 60)
                motif = "1er message MyPuls à %s (%d min de retard)" % (_hm(p), minutes)
            else:
                motif = "1er message MyPuls après %s" % _hm(b["grace"])
            sortie[nom] = {"etat": "retard", "final": True, "motif": motif}
        elif maintenant >= b["moitie"]:
            sortie[nom] = {"etat": "absent", "final": True,
                           "motif": "aucun message MyPuls avant %s (moitié du shift)" % _hm(b["moitie"])}
        else:
            sortie[nom] = {"etat": "retard", "final": False,
                           "motif": "pas encore de message MyPuls à %s" % _hm(maintenant)}
    return sortie
