# -*- coding: utf-8 -*-
"""Programmer les relances validees dans « Mass DM » de MyPuls (MYM).

L'API MyPuls ne sait pas creer un message de masse (24/12/2026). Le site passe
donc par la page elle-meme, avec la session MyPuls qu'il a deja (« et si on
passe par les cookies ? », 24/12/2026) : /c/<page>/message/group donne les
groupes et le jeton, puis create, puis campaign/send avec une date.

relances_semaine decide QUOI partir et retient ce qui est parti. Ici, un
message a la fois : reserve, cree, programme, note. Quand MyPuls ne repond pas,
on ne renvoie JAMAIS tout seul : le message reste « a verifier ».
"""
import json
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import relances_semaine as sem

BASE = "https://mypuls.app"
AUDIENCES = ["active", "inactive"]      # « toujours les abonnés, les anciens abonnés »
PAUSE_S = 1.5                           # MyPuls repond 429 quand on va trop vite
PAUSE_429_S = 20
_VERROU = threading.Lock()
_travaux: Dict[str, Dict[str, Any]] = {}

# Des groupes « Mineur » existent chez trois models (24/12/2026). Aucune relance
# ne leur part, quel que soit le reglage : ce n'est pas un choix a cocher.
_MINEURS = re.compile(r"mineur|minor|underage|moins de 18|-\s*18\b", re.I)

# La liste ou les chatteurs rangent un fan en plein script (proprietaire,
# 26/12/2026) : aucune relance du site ne doit le couper.
_SCRIPT = re.compile(r"script\s+en\s+cours", re.I)

RELIER = "MyPuls ne reconnaît plus le site. Clique ton extension Cookies, puis réessaie."


class Refus(Exception):
    """MyPuls a dit non : rien n'a ete pris, on peut reessayer."""


class Doute(Exception):
    """Pas de reponse claire : MyPuls a peut-etre pris la demande."""


def _page(modele: str) -> str:
    import post_planning as pp
    m = sem.MODELES[modele]
    if m["plateforme"] != "MYM":
        raise ValueError("Seulement sur MYM : sur OnlyFans, MyPuls enverrait tout de suite.")
    return f"/c/{pp.MODELES[modele.split('-')[0]]['page']}/message/"


_JETON_JS = re.compile(r'"(?:[^"\\]|\\.)*"|([A-Za-z_]\w*)\s*:|[\[\]{}]|,\s*(?=[\]}])')


def _valeur(t: str, i: int) -> Any:
    """Une valeur ecrite en JavaScript : MyPuls pose ses groupes en
    `{ id: 2634, name: "Fann" }`, sans guillemets aux cles (24/12/2026)."""
    prof, out, fin = 0, [], i
    for m in _JETON_JS.finditer(t, i):
        out.append(t[fin:m.start()])
        fin, x = m.end(), m[0]
        out.append('"' + m[1] + '":' if m[1] else "" if x[0] == "," else x)
        prof += (x in ("[", "{")) - (x in ("]", "}"))
        if prof <= 0:
            break
    try:
        return json.loads("".join(out))
    except ValueError:
        return None


def lire_studio(texte: str) -> Optional[Dict[str, Any]]:
    """Les reglages « Mass DM » poses dans la page. None = page inconnue."""
    i = texte.find("window.MESSAGE_STUDIO")
    if i < 0:
        return None
    bloc = texte[i:]

    def lire(cle: str) -> Any:
        # en debut de ligne : les textes des anciens messages sont dans la
        # meme page, et un JSON n'a jamais de vrai retour a la ligne dedans
        m = re.search(r"^\s*(?:window\.MESSAGE_STUDIO\s*=\s*\{\s*)?" + cle + r":\s*(?=[\[\"])", bloc, re.M)
        return _valeur(bloc, m.end()) if m else None
    jeton, groupes, aud = lire("csrf"), lire("groups"), lire("audiences")
    if not isinstance(jeton, str) or not isinstance(groupes, list) or not isinstance(aud, list):
        return None
    return {"jeton": jeton, "plateforme": lire("platform"), "audiences": aud,
            "dates": bool(re.search(r"^\s*schedule:\s*true", bloc, re.M)),
            "groupes": [{"id": int(g["id"]), "name": str(g.get("name") or "")} for g in groupes if isinstance(g, dict) and g.get("id")]}


class MyPuls:
    """Une session ouverte sur la page Mass DM d'UN compte."""

    def __init__(self, modele: str, session: Callable[[], Any], garder: Callable[[Any], Any]):
        import requests
        self._rq, self.p, self._garder = requests, _page(modele), garder
        self.s = session()
        if not self.s:
            raise ValueError(RELIER)
        try:
            r = self.s.get(BASE + self.p + "group", timeout=30, allow_redirects=False)
        except requests.RequestException:
            raise ValueError("MyPuls ne répond pas. Réessaie dans une minute.")
        self.garder()
        if r.status_code in (301, 302, 303, 401, 403):
            raise ValueError(RELIER)
        st = lire_studio(r.text) if r.status_code == 200 else None
        if r.status_code >= 500 or r.status_code == 429:
            raise ValueError("MyPuls ne répond pas. Réessaie dans une minute.")
        if not st or st["plateforme"] != "mym" or not st["dates"] or not set(AUDIENCES) <= set(st["audiences"]):
            print(f"[relances-mypuls] page Mass DM inattendue ({r.status_code}, {'lue' if st else 'illisible'})", flush=True)
            raise ValueError("MyPuls a changé sa page Mass DM : rien n'a été programmé. Dis-le-moi, je corrige.")
        self.jeton, self.groupes = st["jeton"], st["groupes"]
        for g in self.groupes:
            g["interdit"] = bool(_MINEURS.search(g["name"]) or _SCRIPT.search(g["name"]))

    def garder(self) -> None:
        try:
            self._garder(self.s)
        except Exception as e:                            # noqa: BLE001
            print(f"[relances-mypuls] session pas gardee : {type(e).__name__}", flush=True)

    def _poster(self, quoi: str, **k) -> Dict[str, Any]:
        for essai in range(4):
            try:
                r = self.s.post(BASE + self.p + quoi, timeout=60, allow_redirects=False, **k)
            except self._rq.RequestException as e:
                raise Doute(f"MyPuls n'a pas répondu ({type(e).__name__}).")
            self.garder()
            if r.status_code != 429 or essai == 3:
                break
            time.sleep(PAUSE_429_S)                      # refuse, donc pas pris : on peut renvoyer
        if 300 <= r.status_code < 400 or r.status_code == 401:
            raise Refus(RELIER)
        try:
            j = r.json()
        except ValueError:
            j = None
        if r.status_code >= 500 or r.status_code < 300 and not isinstance(j, dict):
            raise Doute(f"MyPuls a mal répondu ({r.status_code}).")
        if r.status_code >= 300 or j.get("error"):
            if isinstance(j, dict) and "step_up" in str(j.get("error")):
                raise Refus("MyPuls demande de confirmer la connexion du site, avec un code par e-mail : Réglages, Cookies MyPuls.")
            raise Refus(str(isinstance(j, dict) and j.get("error") or f"MyPuls a refusé ({r.status_code}).")[:200])
        return j

    def _campagne(self, quoi: str, corps: Dict[str, Any]) -> Dict[str, Any]:
        return self._poster("campaign/" + quoi, json=corps, headers={
            "Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "X-CSRF-Token": self.jeton,
            "Origin": BASE, "Referer": BASE + self.p + "group"})

    def compter(self, g: Dict[str, List[int]]) -> int:
        n = self._campagne("count", demande(0, g)).get("count")
        if not isinstance(n, int):
            raise Refus("Nombre de fans illisible.")
        return n

    def creer(self, titre: str, texte: str, photo: str = "") -> int:
        j = self._poster("create", data={"type": "groupe", "title": titre, "content": texte, "price": "",
                                         **({"media[]": photo} if photo else {})}, headers={
            "Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "Origin": BASE, "Referer": BASE + self.p + "group"})
        try:
            mid = int(j["id"])
        except (KeyError, TypeError, ValueError):
            raise Refus("MyPuls n'a pas créé le message.")
        if photo and self._medias(mid) != 1:
            raise Refus("MyPuls n'a pas gardé la photo, je n'envoie pas le texte seul.")
        return mid

    def _medias(self, mid: int) -> int:
        """Combien de medias MyPuls a vraiment mis dans ce message."""
        try:
            t = self.s.get(BASE + self.p + "group", timeout=30, allow_redirects=False).text
        except self._rq.RequestException as e:
            raise Doute(f"MyPuls n'a pas répondu ({type(e).__name__}).")
        self.garder()
        m = re.search(rf'\bid"?: {mid},.*?\bmediaCount"?: (\d+)', t[t.find("templates:"):], re.S)
        return int(m[1]) if m else -1

    def programmer(self, mid: int, ts: int, g: Dict[str, List[int]]) -> None:
        self._campagne("send", {**demande(mid, g), "schedule_at": ts})


def demande(mid: int, g: Dict[str, List[int]]) -> Dict[str, Any]:
    """Ce que la page envoie elle-meme, sans aucun autre filtre."""
    return {"message_id": mid, "audiences": list(AUDIENCES), "ai": False, "ai_include_unprofiled": False,
            "interested_paid_only": False, "group_ids": list(g["limiter"]), "excluded_group_ids": list(g["exclure"]),
            "new_subs_hours": 0, "recent_chat_hours": 0, "min_spent": "", "max_spent": "",
            "pricing": "fixed", "price_min": "", "price_max": ""}


def _regles(L: Dict[str, Any], mp: MyPuls) -> Dict[str, List[int]]:
    """Les groupes qui existent encore, les mineurs et les scripts en
    cours toujours exclus."""
    la, non = {g["id"] for g in mp.groupes}, {g["id"] for g in mp.groupes if g["interdit"]}
    return {"limiter": [i for i in L["limiter"] if i in la - non],
            "exclure": sorted({i for i in L["exclure"] if i in la} | non)}


def _choix(L: Dict[str, Any], mp: MyPuls) -> Dict[str, List[int]]:
    """Un groupe supprime dans MyPuls : si on s'y limitait, tous les fans
    recevraient. On s'arrete au lieu de l'oublier."""
    r = _regles(L, mp)
    if len(r["limiter"]) != len(set(L["limiter"])):
        raise ValueError("Une liste choisie dans « Envoyer seulement à » n'existe plus dans MyPuls. Vérifie tes listes.")
    return r


def ouvrir(modele: str, session, garder, jour: str = "") -> Dict[str, Any]:
    """La fenetre « Programmer » : messages prets, groupes de MyPuls, fans."""
    mp = MyPuls(modele, session, garder)
    r = sem.a_programmer(modele, mp.groupes, jour)
    g, r["groupes"] = r["groupes"], _regles(r["groupes"], mp)
    if len(r["groupes"]["limiter"]) != len(g["limiter"]):
        r["attention"] = "Une liste de « Envoyer seulement à » n'existe plus dans MyPuls. Vérifie tes listes."
    r["listes"] = mp.groupes
    try:
        r["fans"] = mp.compter(r["groupes"])
    except (Refus, Doute) as e:
        r["erreur_fans"] = str(e)
    return r


def compter(modele: str, j: Dict[str, Any], session, garder) -> Dict[str, Any]:
    g = sem.regler_groupes(modele, j)
    mp = MyPuls(modele, session, garder)
    try:
        return {"ok": True, "fans": mp.compter(_choix(g, mp))}
    except (Refus, Doute) as e:
        return {"erreur": str(e)}


def lancer(modele: str, j: Dict[str, Any], session, garder) -> Dict[str, Any]:
    """« Valider ». Les messages et les groupes sont ceux que la fenetre
    montrait : ce qui a change depuis est laisse de cote par sem.prendre."""
    vus = j.get("vus")                      # {numero: ce que la fenetre montrait}
    if not isinstance(vus, dict) or not 0 < len(vus) <= 112 or any(not isinstance(v, str) for v in vus.values()):
        raise ValueError("Demande illisible : recharge la page.")
    ids = list(vus)
    g = sem.regler_groupes(modele, j)
    with _VERROU:
        w = _travaux.get(modele)
        if w and w["fil"].is_alive():
            return etat(modele)
        sem.accorder(modele, vus)
        w = {"total": len(ids), "faits": 0, "titre": "", "stop": False, "fin": "", "cotes": []}
        w["fil"] = threading.Thread(target=_faire, args=(modele, ids, g, w, session, garder), daemon=True)
        _travaux[modele] = w
        w["fil"].start()
    return etat(modele)


def etat(modele: str) -> Dict[str, Any]:
    w = _travaux.get(modele)
    if not w:
        # la page demande la suite, mais le site a redemarre au milieu
        return {"ok": True, "en_cours": False, "faits": None, "fin": "Le site a redémarré : regarde ce qui est programmé, puis relance le reste."}
    return {"ok": True, "en_cours": w["fil"].is_alive(), **{c: w[c] for c in ("total", "faits", "titre", "fin", "cotes")}}


def arreter(modele: str) -> Dict[str, Any]:
    if modele in _travaux:
        _travaux[modele]["stop"] = True
    return etat(modele)


def _faire(modele: str, ids: List[str], g: Dict[str, Any], w: Dict[str, Any], session, garder) -> None:
    try:
        mp = MyPuls(modele, session, garder)
        g = _choix(g, mp)
        for n, i in enumerate(ids):
            if w["stop"]:
                w["fin"] = "Arrêté."
                break
            if n:
                time.sleep(PAUSE_S)
            try:
                x = sem.prendre(modele, i)
            except ValueError as e:
                w["cotes"].append(str(e))
                continue
            w["titre"] = x["titre"]
            if not _un(modele, i, x, g, mp, w):
                break
    except ValueError as e:
        w["fin"] = str(e)
    except Exception as e:                                # noqa: BLE001
        print(f"[relances-mypuls] {modele} : {type(e).__name__}: {e}", flush=True)
        w["fin"] = "Ça a bloqué. Regarde ce qui est programmé, puis relance le reste."
    print(f"[relances-mypuls] {modele} : {w['faits']}/{w['total']} programmes. {w['fin']}", flush=True)


def _un(modele: str, i: str, x: Dict[str, Any], g: Dict[str, Any], mp: MyPuls, w: Dict[str, Any]) -> bool:
    mid = x["mid"]
    try:
        if not mid:
            mid = mp.creer(x["titre"], x["texte"], x["ph"])
    except (Refus, Doute) as e:
        # un message cree sans campagne n'envoie rien : on peut recommencer
        sem.resultat(modele, i, "rate")
        w["fin"] = f"Je m'arrête : {e}"
        return False
    try:
        mp.programmer(mid, x["ts"], g)
    except Refus as e:
        sem.resultat(modele, i, "rate", mid)
        w["fin"] = f"Je m'arrête : {e}"
        return False
    except Doute as e:
        w["fin"] = f"Je m'arrête : « {x['titre']} » est à vérifier dans MyPuls. {e}"
        return False
    sem.resultat(modele, i, "fait", mid)
    w["faits"] += 1
    return True
