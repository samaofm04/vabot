# -*- coding: utf-8 -*-
"""Push Planning : ce que l'equipe a deja programme dans « Mass DM » (MYM).

L'API MyPuls ne montre que ce qui est PARTI, et la page « Planification » que
les stories et les posts (verifie le 24/12/2026). Un envoi programme existe
pourtant des sa creation dans l'historique de la page Mass DM : on y lit les
envois sans livraison, puis la date sur leur page. Lecture seule.

L'equipe programme peu (une a deux heures avant) et envoie surtout sur le
moment : `habitude` dit donc aussi combien de relances partent par jour.
"""
import html
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

import relances_mypuls as rm
import relances_semaine as sem

CACHE_S = 120
JOURS, PAGES = 15, 15           # l'historique est range par date de CREATION
PAUSE_S = .2
_VERROUS: Dict[str, Any] = {}
_GARDE = threading.Lock()
_etat: Dict[str, Dict[str, Any]] = {}

_CHAMP = re.compile(r'<span class="text-muted small fw-semibold">(.*?)</span>\s*<span[^>]*>(.*?)</span>', re.S)


def _net(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _date(t: Any) -> Optional[datetime]:
    m = re.search(r"\d\d/\d\d/\d{4} \d\d:\d\d", str(t or ""))
    return datetime.strptime(m[0], "%d/%m/%Y %H:%M").replace(tzinfo=sem.PARIS) if m else None


def lignes(h: str) -> List[Dict[str, Any]]:
    """Les envois d'une page de l'historique. `parti` : au moins un fan servi."""
    out = []
    for x in re.findall(r"<tr.*?</tr>", h, re.S):
        lot, mid = re.search(r"/message/batch/(\d+)\"", x), re.search(r"/message/trace/(\d+)\"", x)
        n = re.search(r'text-success">\s*(\d[\d\s]*)', x)
        out.append({"lot": lot[1] if lot else "", "mid": int(mid[1]) if mid else 0, "cree": _date(x),
                    "parti": bool(n and int(re.sub(r"\s", "", n[1])))})
    return out


def detail(p: str) -> Dict[str, Any]:
    f = {_net(a): _net(b) for a, b in _CHAMP.findall(p)}
    t = re.search(r"<strong>Contenu:</strong>\s*(?:<br\s*/?>)?\s*<span[^>]*>(.*?)</span>", p, re.S)
    d = _date(f.get("Programmé"))
    return {"lu": "Date création" in f, "le": d.isoformat() if d else "", "texte": _net(t[1]) if t else "",
            "par": f.get("Lancé par", ""), "exclus": "" if f.get("Groupes exclus", "Aucun") == "Aucun" else f["Groupes exclus"],
            # pour 📣・mass-dm (massdm_discord) ; None = MyPuls ne l'a pas dit
            "inclus": None if "Groupes inclus" not in f else "" if f["Groupes inclus"] == "Aucun" else f["Groupes inclus"],
            "public": f.get("Audience", ""), "conversations": f.get("Conversations en cours exclues", "Non") != "Non"}


class _Lecture:
    def __init__(self, modele: str, session: Callable[[], Any], garder: Callable[[Any], Any]):
        self.base, self._garder, self.s = rm.BASE + rm._page(modele), garder, session()
        if not self.s:
            raise ValueError(rm.RELIER)

    def get(self, quoi: str) -> Any:
        import requests
        try:
            r = self.s.get(self.base + quoi, timeout=30, allow_redirects=False)
        except requests.RequestException:
            raise ValueError("MyPuls ne répond pas. Réessaie dans une minute.")
        if r.status_code in (301, 302, 303, 401, 403):
            raise ValueError(rm.RELIER)
        if r.status_code == 429 or r.status_code >= 500:
            raise ValueError("MyPuls ne répond pas. Réessaie dans une minute.")
        time.sleep(PAUSE_S)
        return r

    def page(self, debut: int) -> Dict[str, Any]:
        r = self.get(f"api/recent-sends?offset={debut}")
        try:
            j = r.json()
            return {"lignes": lignes(j["html"]), "suite": bool(j.get("has_more"))}
        except (KeyError, TypeError, ValueError):
            raise ValueError("MyPuls a changé son historique Mass DM. Dis-le-moi, je corrige.")

    def fin(self) -> None:
        try:
            self._garder(self.s)
        except Exception as e:                            # noqa: BLE001
            print(f"[relances-equipe] session pas gardee : {type(e).__name__}", flush=True)


def _attente(modele: str, partis: set, avant: List[Dict[str, Any]], session, garder) -> Dict[str, Any]:
    """Les envois pas encore partis. `partis` grandit a chaque lecture reussie :
    la suivante s'arrete a la premiere page ou tout est deja connu."""
    partis = set(partis)                    # une lecture coupee en route ne compte pas
    L, limite = _Lecture(modele, session, garder), datetime.now(sem.PARIS) - timedelta(days=JOURS)
    a_voir: Dict[str, Dict[str, Any]] = {}
    illisibles = 0
    try:
        for n in range(PAGES):
            p = L.page(n * 10)
            connus = [x for x in p["lignes"] if x["lot"] in partis]
            for x in p["lignes"]:
                if x["parti"]:
                    partis.add(x["lot"])
                elif x["lot"]:
                    a_voir[x["lot"]] = x
                elif x["mid"] and (m := re.search(r"/message/batch/(\d+)\"", L.get(f"trace/{x['mid']}").text)):
                    a_voir[m[1]] = x
                else:
                    illisibles += 1
            if not p["suite"] or p["lignes"] and len(connus) == len(p["lignes"]) \
                    or any(x["cree"] and x["cree"] < limite for x in p["lignes"]):
                break
        for x in avant:                     # deja vus en attente, plus loin que cette lecture
            a_voir.setdefault(x["lot"], x)
        out = []
        for lot, x in a_voir.items():
            r = L.get("batch/" + lot)
            if r.status_code == 404:
                continue                    # retire de MyPuls
            d = detail(r.text)
            if not d["lu"]:
                illisibles += 1
            elif d["le"] and datetime.fromisoformat(d["le"]) > datetime.now(sem.PARIS):
                out.append({"lot": lot, "mid": x.get("mid") or 0, 
                            **{c: d[c] for c in ("le", "texte", "par", "exclus", "inclus", "public", "conversations")}})
            elif x.get("cree") and x["cree"] < datetime.now(sem.PARIS) - timedelta(days=1):
                partis.add(lot)             # parti sans livrer personne : ne plus le rouvrir
    finally:
        L.fin()
    if illisibles:
        print(f"[relances-equipe] {modele} : {illisibles} envoi(s) illisible(s)", flush=True)
    return {"attente": out, "illisibles": illisibles, "partis": partis}


def habitude(modele: str, mcp: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> int:
    """Relances de l'equipe par jour, en moyenne sur les trois derniers jours
    pleins : sans les SFS, ni ce que ce site a programme."""
    auj = datetime.now(sem.PARIS).date()
    d = mcp("list_mass_messages", {"creator_id": sem.MODELES[modele]["id"], "limit": 50,
                                   "from": (auj - timedelta(days=3)).isoformat(), "to": (auj - timedelta(days=1)).isoformat()})
    if d.get("erreur"):
        raise ValueError("MyPuls ne répond pas : " + str(d["erreur"])[:150])
    miens = sem.mes_envois(modele)
    return round(sum(1 for c in d.get("campaigns") or [] if c.get("message_id") not in miens and not sem.est_sfs(str(c.get("content") or ""))) / 3)


def lire(modele: str, mcp, session, garder) -> Dict[str, Any]:
    if sem.MODELES[modele]["plateforme"] != "MYM":
        return {"ok": True, "programmes": [], "habitude": 0, "illisibles": 0}
    with _GARDE:
        v = _VERROUS.setdefault(modele, threading.Lock())
    with v:
        e = _etat.setdefault(modele, {"t": 0, "partis": set(), "attente": [], "habitude": 0, "illisibles": 0})
        if time.time() - e["t"] > CACHE_S:
            r = _attente(modele, e["partis"], e["attente"], session, garder)
            e.update(r, habitude=habitude(modele, mcp), t=time.time())
        miens, auj = sem.mes_envois(modele), datetime.now(sem.PARIS)
        L = [x for x in e["attente"] if x["mid"] not in miens and datetime.fromisoformat(x["le"]) > auj]
        return {"ok": True, "habitude": e["habitude"], "illisibles": e["illisibles"],
                "programmes": [{c: x[c] for c in ("le", "texte", "par", "exclus")} for x in sorted(L, key=lambda x: x["le"])]}
