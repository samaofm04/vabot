# -*- coding: utf-8 -*-
"""alertes_mineurs.py — « Un fan d'Emma a l'air mineur, et l'IA lui parle. »

Proprietaire, 01/01/2027 (dicte) : « Cree-moi un salon dans mon serveur,
mineur. Et des que quelqu'un parle de mineur, ca me fait le truc. Par contre,
je ne vais pas payer pour ca. » Puis : « tu me mets une alerte et c'est moi qui
les coupe a la main, pour eviter les erreurs ».

CE MODULE NE COUPE RIEN ET N'ECRIT A AUCUN FAN. Il lit OnlyChat et MyPuls, et
ecrit dans un seul salon Discord, 🔞・mineur (boss seulement). Aucun appel a une
IA : des mots-cles, et c'est tout.

QUATRE RAISONS D'ALERTER, une seule fois par fan et par raison :
- « dit »      : il ecrit quelque chose qui fait penser a un mineur, que l'IA
                 soit allumee ou non pour lui. Dans le doute, on alerte ;
- « groupe »   : il est dans le groupe MyPuls « Mineur » et l'IA est allumee
                 pour lui. 26 des 35 n'etaient pas encore chez OnlyChat le
                 01/01 : impossible de les couper d'avance ;
- « fiche »    : sa fiche MyPuls porte un age de moins de 18 ans, note par un
                 chatteur ou par MyPuls, et l'IA est allumee pour lui. 13 fans
                 etaient dans ce cas le 01/01 sans etre dans le groupe ;
- « acheteur » : il avait deja depense plus de 20 $ AVANT l'IA, et elle est
                 allumee pour lui. La liste est une PHOTO du 01/01/2027, posee
                 une fois (figer) et jamais refaite : refaite plus tard, elle
                 prendrait les fans qui achetent grace a l'IA.

CE QUI EST LU, chaque minute : la liste des fans d'OnlyChat, du plus recent au
plus ancien, jusqu'a ceux deja vus ; puis les 100 derniers messages de ceux qui
viennent d'ecrire (donc aussi un age dit il y a longtemps). Toutes les heures,
la liste entiere, pour un fan rallume sans avoir ecrit.

UNE LECTURE RATEE N'EST PAS « RIEN A SIGNALER » : le fan reste a lire, et apres
30 min sans pouvoir lire, le salon le dit.

Pour tout arreter : "coupe": true dans data/alertes_mineurs.json. Fichier
efface : l'alerte continue (c'est une securite).
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER_ETAT = DATA_DIR / "alertes_mineurs.json"

COMPTE = 1733                                   # Emma MYM, chez MyPuls
GROUPE_MINEUR = 4381                            # son groupe « Mineur »
CREATRICE = {"creatorId": "cmxdmcpnmhz2w01irviubbnud", "platform": "mym"}    # la meme, chez OnlyChat
#: L'IA d'Emma a ete allumee le 01/01/2027 vers 02:50 (Paris).
DEBUT = "2027-01-01T01:50:00.000Z"

SALON = "🔞・mineur"
LECTEURS = ("BOSS",)
TOUR_S = 60
COMPLET_S = 3600            # relire toute la liste
FICHES_S = 43200            # relire les ages des fiches : 80 pages, 15 s
GROUPE_S = 900              # relire le groupe « Mineur »
PANNE_S = 1800              # au-dela, le salon dit qu'on ne lit plus
LECTURES_TOUR = 25          # conversations lues par passage, le reste au suivant
ESSAIS_MAX = 5
PAGES_MAX = 200

_VERROU = threading.RLock()
_DIT: Dict[str, str] = {}


def _dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas chaque minute. Jamais un mot d'une
    conversation ici : ce journal est lu par d'autres."""
    if _DIT.get(cle) != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[alertes-mineurs] {texte}", flush=True)


# ─── ce que dit un message ───────────────────────────────────────────────────

def _net(t: Any) -> str:
    """Minuscules, sans accents, apostrophe droite (celle de l'iPhone est courbe)."""
    t = re.sub(r"[’‘ʼ`´]", "'", str(t or "")).replace("€", "$")     # sinon « 15 € » perd son €
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


_NB = r"(?:1[0-7]|[6-9]|dix|onze|douze|treize|quatorze|quinze|seize|dix[ -]?sept)"
#: Apres le nombre, ce qui dit que ce n'est pas un age : « j'ai 15 € », « j'ai 12
#: photos ». « j'ai 17 mdr » et « j'ai 16 et toi » en restent un.
_PAS_UNE_CHOSE = r"(?! ?[0-9€$%.,:/']*[0-9€$%:/'])(?! ?(?!(?:mdr+|lol|ptdr|xd|et|mais|moi|tkt|bb|bebe|desole|dsl|now|and|but|ma belle|en vrai|pk|pourquoi)\b)[a-z])"
_ENFANT = r"(?:fille|fils|fiston|gosse|gamine?|enfants?|petite?|frere|soeur|frerot|niece|neveu|cousine?|chien|chienne|chat|chatte|aine|ainee)"
#: Ce que la garde du bot Telegram ne connait pas encore (« j'ai 16 », « quinze
#: ans », « jsuis mineur »...). Elle reste LA table ; ceci la complete.
_EN_PLUS = re.compile(
    rf"\b{_NB} ?(?:ans?|piges?|balais|yo|y/o|years? old)\b"
    rf"|\bj ?'? ?(?:e )?ai (?:que |seulement |juste |tout juste |bientot |presque )?{_NB}{_PAS_UNE_CHOSE}"
    rf"|\bi ?'?a?m (?:only |just )?{_NB}{_PAS_UNE_CHOSE}"
    r"|\bmineure?s?\b|\bunder ?age\b|\bunder 18\b"
    r"|\bpas (?:encore )?(?:majeure?|18 ?ans)\b|\bmoins de 18\b|\b(?:bientot|presque) (?:18|majeure?)\b"
    r"|\bdans (?:\w+ ){1,2}(?:jours?|semaines?|mois)[ ,]*(?:j ?'? ?(?:ai|aurai) |je vais avoir |c'est mes )?(?:18|majeure?)\b"
    r"|\bfaut (?:que j ?'? ?ai(?:e|s)?|avoir|attendre|etre) (?:mes |les )?(?:18|majeure?)\b"
    r"|\bcollegien(?:ne)?\b|\blyceen(?:ne)?\b|\b(?:mon|au|du|le) (?:college|lycee)\b"
    r"|\bj?(?:suis|passe|rentre|es) en (?:cm[12]|[3-6] ?e(?:me)?|quatrieme|troisieme|cinquieme|sixieme|seconde|2nde|1 ?ere|premiere|terminale|term)\b"
    r"|\b(?:mon|le) brevet\b|\b(?:mon|passe le|revise (?:mon|le)) bac\b(?! ?(?:\+|plus))"
    r"|\bhigh ?school\b|\bmiddle school\b")
#: Une duree, ou l'age de quelqu'un d'autre : « il y a 15 ans », « 12 ans de
#: mariage », « ma fille a 15 ans ». On les retire avant de chercher.
_PAS_LUI = re.compile(
    rf"\b(?:il y a|ya|y a|depuis|ca fait|cela fait|ca fera|pendant|apres|dans|au bout de|plus de|quand j ?'?avais|j ?'?avais|a l'age de|des l'age de) (?:environ |presque |deja |bientot |plus de )*{_NB} ?ans?\b"
    rf"|\b{_NB} ?ans? (?:de (?:mariage|vie|relation|couple|metier|carriere|boite|service|difference|moins|plus|retard|maison|celibat|taf|travail|permis|prison|boulot)|d'(?:ecart|experience|anciennete|age mental)|plus tard|apres|ensemble|que (?:je|j'|on|nous))"
    rf"|\b{_ENFANT}\b[^.!?\n]{{0,30}}?\b{_NB} ?ans?\b(?:[^.!?\n]{{0,6}}\bet {_NB} ?ans?\b)?")
#: « je suis prof au lycée » : un adulte. Rien que pour les mots de l'ecole.
_ECOLE = re.compile(r"college|lycee|school|brevet|\bbac\b")
_ADULTE_A_L_ECOLE = re.compile(r"\b(?:prof|professeur|enseign\w*|bosse|travaille|taf|taff|surveillante?|pion|cpe|agent|cantine|cuisinier)\b")
_Q_AGE = re.compile(r"\bquel age\b|\bt(?:on|'as quel) age\b|\bage\b[^.!?]{0,12}\?|\bhow old\b|\bcombien d'annees\b|\b\d\d ans\b[^.!?]{0,15}\bet (?:toi|vous)\b|\btu (?:as|a|avais|aurais) (?:dit )?\d\d\b|\bmajeure?\b[^.!]{0,12}\?")
#: « 16 », « 16 et toi ? », « jai 17 mdr » : n'est un age qu'en reponse a la question.
_NB_SEUL = re.compile(rf"^\W*(?:(?:non|nan|nn|oui|ouais|moi|bah|ben|euh|j ?'?ai|g|c'est|que) )*{_NB}(?:\W+(?:et toi|toi|et vous|mdr+|lol|ptdr|pk|pourquoi|bb|bebe|ma belle))*\W*$")
_NON_SEUL = re.compile(r"^\W*(?:non|nan|nn|nop|nope|pas encore|bientot|presque|no)\b[^a-z]*$")
_Q_MAJEUR = re.compile(r"\bmajeure?\b[^.!]{0,12}\?|\b(?:plus de|bien|au moins|over) 18\b[^.!]{0,12}\?")


def _garde(texte: str) -> bool:
    """La garde « mineur » du bot Telegram, telle qu'elle est en ligne :
    garde_mineur quand ce module y sera (il remplace _mineur_sur), sinon
    tg_perso._mineur_sur. Ni l'une ni l'autre : les mots d'ici suffisent, et on
    le dit."""
    try:
        try:
            import garde_mineur
            r = bool(garde_mineur.sur([{"de": "fan", "texte": texte}]))
        except ImportError:
            import tg_perso
            r = bool(tg_perso._mineur_sur(texte))
    except Exception as e:                              # noqa: BLE001
        _dire("garde", f"garde « mineur » du bot Telegram inutilisable ({type(e).__name__}) : mots-clés d'ici seulement")
        return False
    _dire("garde", "")
    return r


def _extrait(texte: str, m=None) -> str:
    """Le bout du message qui a alerte, jamais le message entier."""
    t = re.sub(r"\s+", " ", str(texte or "")).strip()
    if len(t) <= 120:
        return t
    # _net ne garde pas toujours la longueur (emojis) : on recherche le mot dans t
    i = _net(t).find(m.group(0)) if m else 0
    i = max(0, i - 40)
    return ("…" if i else "") + t[i:i + 120] + "…"


def indice(texte: str, question: str = "") -> str:
    """L'extrait qui fait penser a un mineur, ou ""."""
    t = re.sub(r"\s+", " ", _net(texte)).strip()
    if not t:
        return ""
    q = _net(question)
    if (_Q_AGE.search(q) and _NB_SEUL.match(t)) or (_Q_MAJEUR.search(q) and _NON_SEUL.match(t)):
        return _extrait(texte)
    reste = _PAS_LUI.sub(" ~ ", t)
    m = next((x for x in _EN_PLUS.finditer(reste)
              if not (_ECOLE.search(x.group(0)) and _ADULTE_A_L_ECOLE.search(reste))), None)
    if m or _garde(reste):
        return _extrait(texte, m)
    return ""


def dans_la_conversation(messages: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """Le plus RECENT message du fan qui fait penser a un mineur : {"extrait",
    "le"}. `messages` comme OnlyChat les rend, du plus recent au plus ancien."""
    for i, m in enumerate(messages):
        if m.get("role") == "creator" or not m.get("content"):
            continue
        question = []
        for avant in messages[i + 1:]:                  # ce qu'Emma a dit juste avant lui
            if avant.get("role") != "creator":
                if question:
                    break
                continue
            question.insert(0, str(avant.get("content") or ""))
        e = indice(str(m["content"]), " ".join(question[-3:]))
        if e:
            return {"extrait": e, "le": str(m.get("sentAt") or "")}
    return None


# ─── l'etat ──────────────────────────────────────────────────────────────────

def etat() -> Dict[str, Any]:
    d = safe_json.load_reglages(FICHIER_ETAT, interrupteurs=("coupe",))
    d = d if isinstance(d, dict) else {}
    for k in ("lus", "alertes", "rates", "mineurs", "jeunes"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    if not isinstance(d.get("acheteurs"), list):
        d["acheteurs"] = []
    d["jusqua"] = str(d.get("jusqua") or DEBUT)
    return d


def _garder(d: Dict[str, Any]) -> None:
    """La coupure du disque l'emporte : posee a la main pendant un passage, elle
    ne doit pas etre effacee par l'etat lu avant."""
    with _VERROU:
        coupe = bool(etat().get("coupe"))
        safe_json.write(str(FICHIER_ETAT), {**d, "coupe": coupe})


def figer(pseudos: List[str]) -> int:
    """La photo des acheteurs d'avant l'IA. Une seule fois : voir en tete."""
    with _VERROU:
        d = etat()
        if d["acheteurs"]:
            raise RuntimeError(f"photo déjà prise ({len(d['acheteurs'])} acheteurs) : elle ne se refait pas")
        d["acheteurs"] = sorted({str(p).strip().lower() for p in pseudos if str(p or "").strip()})
        _garder(d)
        return len(d["acheteurs"])


# ─── les lectures ────────────────────────────────────────────────────────────

def page_fans(i: int) -> List[Dict[str, Any]]:
    """100 fans, le dernier qui a parle d'abord (verifie le 01/01/2027 sur les
    2 111 : aucun hors de sa place)."""
    import onlychat_mcp as oc
    return oc.liste(oc.appeler("list_fans", {**CREATRICE, "pageSize": 100, "pageIndex": i}), "fans")


def conversation(fan: str) -> List[Dict[str, Any]]:
    import onlychat_mcp as oc
    r = oc.appeler("get_fan_messages", {**CREATRICE, "fanId": fan, "pageSize": 100, "pageIndex": 0})
    return oc.liste(r.get("paginatedMessages") or {}, "messages")


def place() -> int:
    """Combien de conversations lire ce tour-ci : la page Scripts se sert de la
    meme cle, elle passe devant."""
    import onlychat_mcp as oc
    return max(5, min(LECTURES_TOUR, 70 - oc.lectures(CREATRICE["creatorId"])))


def groupe_mineur() -> Dict[str, str]:
    """{pseudo: numero MyPuls} du groupe « Mineur »."""
    import mypuls
    out: Dict[str, str] = {}
    for page in range(1, 21):
        r = mypuls.api_get(f"creators/{COMPTE}/groups/{GROUPE_MINEUR}/fans", {"page": page, "per_page": 100})
        c = r.get("data") if r.get("ok") else None
        if not isinstance(c, dict) or not isinstance(c.get("data"), list):
            raise RuntimeError(str(r.get("error") or "réponse inattendue")[:100])
        for x in c["data"]:
            if x.get("pseudo"):
                out[str(x["pseudo"]).strip().lower()] = str(x.get("fan_id") or "")
        if not (c.get("pagination") or {}).get("has_more"):
            break
    return out


def fiches_jeunes() -> Dict[str, List[Any]]:
    """{pseudo: [numero MyPuls, age]} des fans dont la fiche note un age
    d'enfant. 0 et 1 sont des fautes de frappe (vus le 01/01/2027), pas des ages."""
    import mypuls
    out: Dict[str, List[Any]] = {}
    for page in range(1, 501):
        r = mypuls.api_get(f"creators/{COMPTE}/fans", {"page": page, "per_page": 200})
        c = r.get("data") if r.get("ok") else None
        if not isinstance(c, dict) or not isinstance(c.get("data"), list):
            raise RuntimeError(str(r.get("error") or "réponse inattendue")[:100])
        for x in c["data"]:
            age = (x.get("card") or {}).get("age")
            if x.get("pseudo") and isinstance(age, int) and 6 <= age < 18:
                out[str(x["pseudo"]).strip().lower()] = [str(x.get("fan_id") or ""), age]
        if not (c.get("pagination") or {}).get("has_more"):
            break
    return out


def ia_allumee(f: Dict[str, Any]) -> bool:
    """Coupee a la main, ou rangee dans une liste exclue (« IA OFF ») : dans les
    deux cas l'IA ne lui repond pas."""
    return bool(f.get("aiEnabled")) and not f.get("excludedByLists")


def pseudo(f: Dict[str, Any]) -> str:
    return str(f.get("username") or f.get("name") or "").strip()


# ─── l'alerte ────────────────────────────────────────────────────────────────

TITRES = {"dit": "🔞 {p} · a peut-être moins de 18 ans",
          "groupe": "🔞 {p} · dans le groupe « Mineur », et l’IA lui répond",
          "fiche": "🔞 {p} · moins de 18 ans sur sa fiche, et l’IA lui répond",
          "acheteur": "💰 {p} · gros acheteur d’avant, et l’IA lui répond"}


def _propre(t: str) -> str:
    return re.sub(r"[\\*_~`|\[\]()<>@#]", "", str(t or "")).strip()


def composer(f: Dict[str, Any], raison: str, vu: Optional[Dict[str, str]] = None, mypuls_id: str = "",
             notifier: str = "", essai: bool = False) -> Dict[str, Any]:
    allumee = ia_allumee(f)
    # le pseudo exact, a recopier : l'essai du 01/01 affichait « faninvente »
    nom = re.sub(r"[`\s]+", " ", pseudo(f)).strip()
    if raison == "dit":
        quand = ""
        try:
            quand = f" (<t:{int(datetime.fromisoformat(str((vu or {}).get('le')).replace('Z', '+00:00')).timestamp())}:f>)"
        except ValueError:
            pass
        texte = f"Il a écrit{quand} : « {_propre((vu or {}).get('extrait', ''))} »"
    elif raison == "groupe":
        texte = "Il est dans ton groupe MyPuls « Mineur »."
    elif raison == "fiche":
        texte = f"Sa fiche MyPuls dit {(vu or {}).get('age')} ans."
    else:
        texte = "Il avait déjà dépensé plus de 20 $ avant l’IA."
    liens = [f"[Ouvrir la conversation](https://app.only-chat.ai/creators/mym/{CREATRICE['creatorId']}/follows/fan/{f.get('id')})"]
    if mypuls_id:
        import alertes_fans as af
        liens.append(f"[dans MyPuls]({af.lien(COMPTE, 'mym', mypuls_id)})")
    embed = {"title": ("🧪 ESSAI · " if essai else "") + TITRES[raison].format(p=nom.replace("_", "\\_") or "fan")[:220],
             "description": f"Pseudo : `{nom}`\n{texte}\nIA pour lui : **{'allumée' if allumee else 'déjà coupée'}**\n{' · '.join(liens)}"[:4000],
             "color": 0x3B82F6 if essai else 0xEF4444 if allumee else 0x6B7280,
             "footer": {"text": "Emma MYM · rien n’est coupé tout seul"}}
    ping = bool(notifier) and not essai and allumee
    return {"content": f"<@{notifier}>" if ping else "", "embeds": [embed],
            "allowed_mentions": {"parse": [], "users": [notifier]} if ping else {"parse": []}}


# ─── un passage ──────────────────────────────────────────────────────────────

def _moins(iso: str, minutes: int) -> str:
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")) - timedelta(minutes=minutes)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def fans_a_voir(depuis: str, tout: bool, lire: Callable[[int], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Les fans qui ont bouge depuis `depuis` (ou tous), chacun une fois : la
    liste glisse pendant qu'on la tourne, un fan peut etre sur deux pages."""
    vus: Dict[str, Dict[str, Any]] = {}
    for i in range(PAGES_MAX):
        lot = lire(i)
        for f in lot:
            if f.get("id"):
                vus.setdefault(str(f["id"]), f)
        if len(lot) < 100 or (not tout and str(lot[-1].get("lastInteractionAt") or "") < depuis):
            break
    else:
        _dire("pages", f"plus de {PAGES_MAX * 100} fans : la fin de la liste n'est pas lue")
    return list(vus.values())


def passage(envoyer: Callable[[Dict[str, Any]], bool], maintenant: Optional[float] = None, notifier: str = "",
            lire_page: Callable[[int], List[Dict[str, Any]]] = page_fans,
            lire_conversation: Callable[[str], List[Dict[str, Any]]] = conversation,
            lire_groupe: Callable[[], Dict[str, str]] = groupe_mineur,
            lire_fiches: Callable[[], Dict[str, List[Any]]] = fiches_jeunes,
            combien: Callable[[], int] = place) -> Dict[str, int]:
    """Leve si la liste des fans est illisible."""
    now = maintenant or time.time()
    d = etat()
    if now - float(d.get("groupe_lu") or 0) >= GROUPE_S:
        try:
            d["mineurs"], d["groupe_lu"] = lire_groupe(), now
            _dire("groupe", "")
        except Exception as e:                          # noqa: BLE001
            # la derniere liste connue continue de servir
            _dire("groupe", f"groupe « Mineur » de MyPuls illisible : {e}")
    if now - float(d.get("fiches_lues") or 0) >= FICHES_S:
        # relu dans une heure si ca rate, pas chaque minute : 80 pages a chaque fois
        d["fiches_lues"] = now - FICHES_S + 3600
        try:
            d["jeunes"], d["fiches_lues"] = lire_fiches(), now
            _dire("fiches", "")
        except Exception as e:                          # noqa: BLE001
            _dire("fiches", f"fiches MyPuls illisibles : {e}")
    tout = now - float(d.get("complet") or 0) >= COMPLET_S
    fans = fans_a_voir(_moins(d["jusqua"], 10), tout, lire_page)
    acheteurs = set(d["acheteurs"])
    bilan = {"fans": len(fans), "lus": 0, "alertes": 0, "restent": 0}
    refuses = 0

    def numero(p: str) -> str:
        return str(d["mineurs"].get(p) or (d["jeunes"].get(p) or [""])[0])

    def alerter(f, raison, vu=None) -> bool:
        cle = f"{f['id']}:{raison}"
        if cle in d["alertes"]:
            return True
        if not envoyer(composer(f, raison, vu, numero(pseudo(f).lower()), notifier)):
            return False                                # Discord refuse : au prochain passage
        d["alertes"][cle] = int(now)
        bilan["alertes"] += 1
        _garder(d)                                      # un redemarrage ici la doublerait
        return True

    for f in fans:
        if not ia_allumee(f):
            continue
        p = pseudo(f).lower()
        if p in d["mineurs"]:
            refuses += not alerter(f, "groupe")
        elif p in d["jeunes"] and f"{f['id']}:groupe" not in d["alertes"]:
            refuses += not alerter(f, "fiche", {"age": d["jeunes"][p][1]})
        if p in acheteurs:
            refuses += not alerter(f, "acheteur")

    # Ceux qui ont ecrit, le plus ancien d'abord : s'il y en a trop, ceux qui
    # restent sont les premiers du passage suivant.
    a_lire = sorted((f for f in fans if str(f.get("lastFanMessageAt") or "") > max(d["lus"].get(f["id"], ""), _moins(d["jusqua"], 10))),
                    key=lambda f: str(f["lastFanMessageAt"]))
    n = combien() if a_lire else 0
    restent = a_lire[n:]
    for f in a_lire[:n]:
        fid = str(f["id"])
        # deja note mineur (groupe ou fiche) et deja coupe : connu et regle
        regle = bool({pseudo(f).lower()} & (d["mineurs"].keys() | d["jeunes"].keys())) and not ia_allumee(f)
        if not regle and f"{fid}:dit" not in d["alertes"]:
            try:
                vu = dans_la_conversation(lire_conversation(fid))
            except Exception as e:                      # noqa: BLE001
                d["rates"][fid] = int(d["rates"].get(fid) or 0) + 1
                if d["rates"][fid] < ESSAIS_MAX:
                    restent.append(f)
                    continue
                # sans ca, une seule conversation cassee retenait toutes les suivantes
                _dire(f"lu{fid}", f"conversation {fid} illisible {ESSAIS_MAX} fois ({type(e).__name__}) : passée, relue à son prochain message")
                vu = None
            else:
                bilan["lus"] += 1
            if vu and not alerter(f, "dit", vu):
                refuses += 1
                restent.append(f)
                continue
        d["rates"].pop(fid, None)
        d["lus"][fid] = str(f["lastFanMessageAt"])
    bilan["restent"] = len(restent)
    if not restent and fans:
        d["jusqua"] = max([d["jusqua"]] + [str(f.get("lastInteractionAt") or "") for f in fans])
        vieux = _moins(d["jusqua"], 10)
        d["lus"] = {k: v for k, v in d["lus"].items() if v > vieux}     # plus anciens : `jusqua` suffit
    if tout and not refuses:
        d["complet"] = now
    d["ok"] = now
    _dire("refus", f"Discord refuse {refuses} alerte(s) : retentées" if refuses else "")
    _garder(d)
    return bilan


# ─── le salon ────────────────────────────────────────────────────────────────

def _droits() -> List[Dict[str, Any]]:
    """Boss seulement, et personne n'y ecrit que le bot."""
    import pointage_discord as pt
    c, u = pt._api("GET", "/users/@me")
    moi = str((u or {}).get("id") or "") if c == 200 and isinstance(u, dict) else ""
    res = [{"id": pt.guilde(), "type": 0, "allow": "0", "deny": str(pt.VIEW)}]
    if moi.isdigit():
        res.append({"id": moi, "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"})
    for nom in LECTEURS:
        rid = pt._id_role(nom)
        if not rid:
            raise RuntimeError(f"rôle {nom} introuvable")
        res.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    return res


def installer() -> str:
    """Le salon, a cote des alertes « fans en attente » de MYM. Rend son id."""
    import alertes_fans as af
    import pointage_discord as pt
    with _VERROU:
        d = etat()
        if (d.get("salon") or {}).get("id"):
            return d["salon"]["id"]
        gid = pt.guilde()
        if not gid:
            raise RuntimeError("serveur des chatteurs introuvable")
        cat = (af.etat().get("categories") or {}).get("MYM")
        c, s = pt._api("POST", f"/guilds/{gid}/channels", json={
            "name": SALON, "type": 0, **({"parent_id": cat} if cat else {}), "permission_overwrites": _droits(),
            "topic": "Emma MYM : un fan qui a l’air mineur, ou un fan que l’IA ne devrait pas avoir. Rien n’est coupé tout seul : c’est toi qui coupes."})
        if c not in (200, 201) or not isinstance(s, dict):
            raise RuntimeError(f"création de {SALON} refusée ({c})")
        d["salon"] = {"id": str(s["id"]), "nom": SALON}
        _garder(d)
        return d["salon"]["id"]


def _envoyer(salon: str) -> Callable[[Dict[str, Any]], bool]:
    import pointage_discord as pt

    def envoie(corps) -> bool:
        c, _ = pt._api("POST", f"/channels/{salon}/messages", json=corps)
        if c not in (200, 201):
            _dire("post", f"Discord refuse le message ({c})")
            return False
        _dire("post", "")
        return True
    return envoie


def essai(salon: str) -> bool:
    """Le premier message du salon : a quoi ressemble une alerte, sur un fan qui
    n'existe pas."""
    faux = {"id": "essai", "username": "fan_invente", "aiEnabled": True}
    corps = composer(faux, "dit", {"extrait": "j'ai 16 ans ça te dérange pas ?", "le": ""}, essai=True)
    corps["embeds"][0]["description"] = ("Ceci est un essai, ce fan n’existe pas. Une vraie alerte ressemble à ça :\n\n"
                                         "Pseudo : `fan_invente`\nIl a écrit : « j'ai 16 ans ça te dérange pas ? »\nIA pour lui : **allumée**\n"
                                         "Ouvrir la conversation (ici, le lien direct)")
    return _envoyer(salon)(corps)


def _panne(envoie: Callable[[Dict[str, Any]], bool], now: float) -> None:
    """Le salon ne doit pas rester muet parce que l'alerte ne marche plus."""
    d = etat()
    muet = now - float(d.get("ok") or now) >= PANNE_S
    if muet == bool(d.get("panne")):
        return
    texte = ("⚠️ Je n’arrive plus à lire les conversations d’Emma dans OnlyChat depuis 30 minutes : **aucune alerte ne sortira** tant que ça dure."
             if muet else "✅ Je relis les conversations d’Emma : les alertes repartent, et les messages manqués sont rattrapés.")
    if envoie({"content": texte, "allowed_mentions": {"parse": []}}):
        d["panne"] = muet
        _garder(d)


def un_tour() -> Dict[str, int]:
    """Appele chaque minute par le site."""
    import outils_formation
    if etat().get("coupe"):
        _dire("coupe", "coupée par data/alertes_mineurs.json")
        return {}
    _dire("coupe", "")
    envoie = _envoyer(installer())
    d = etat()
    if not d.get("essai") and essai(d["salon"]["id"]):
        d["essai"] = int(time.time())
        d.setdefault("ok", time.time())
        _garder(d)
    if not d["acheteurs"]:
        _dire("photo", "pas de photo des acheteurs d'avant l'IA (figer) : cette alerte-là ne sort pas")
    try:
        return passage(envoie, notifier=outils_formation.PROPRIETAIRE)
    finally:
        _panne(envoie, time.time())
