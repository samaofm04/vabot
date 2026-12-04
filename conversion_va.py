"""« Conversion » des pages de stats TRUST : la part des abonnés d'un lien de
suivi qui ont écrit au moins un message à la model.

Propriétaire, 04/12/2026 : un de ses comptes ramenait des abonnés « qui n'ont
aucune conversation, qui ne parlent pas. Potentiellement, c'est que des fake
subs » — vérifié à la main ce jour-là : 121 abonnés muets sur 134. Il veut
le chiffre sur la page de chaque VA, « un pourcentage et c'est pas écrit
exactement ce que c'est. Juste comme ça, moi je peux savoir ».

D'où viennent les chiffres (API officielle MyPuls, clé du site) :
  - GET creators/{id}/fans : chaque abonné, le code du lien de suivi par
    lequel il est arrivé (`tracking_code`) et la date de son abonnement ;
  - GET creators/{id}/fans/{fan}/messages : ses messages, `from` = fan ou
    creator. Un seul message du fan suffit : il « parle ».

Rien n'est lu pendant l'affichage d'une page : une boucle de fond
(web_upload._start_conversion_va_daemon) tient data/conversion_va.json et la
page lit ce fichier. MyPuls donne 60 requêtes par minute et par clé, celles
du podium et de la paie : la boucle en prend une toutes les PAUSE_S secondes
et s'arrête à VERIFS_PAR_PASSAGE conversations par passage.

Un abonné qui a parlé n'est plus jamais relu. Un muet est relu tant que son
abonnement a moins de REVOIR_JOURS jours (il peut encore écrire), puis il
reste muet. Les plus récents passent d'abord : la quinzaine en cours est
prête dès le premier passage, l'historique se remplit ensuite.

Jamais de faux zéro : une période dont trop d'abonnés n'ont pas encore été
relus rend None, et la page écrit « — ».
"""
from __future__ import annotations

import datetime as dt
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
FICHIER = DATA_DIR / "conversion_va.json"

#: pseudo OnlyFans → id du compte chez MyPuls (revenus_segments.COMPTES_OF).
#: Lia seule : tous les liens des VA TRUST mènent chez elle.
CREATEURS = {"liasxcret": 3992}

PAUSE_S = 3.0                    # entre deux appels : 20 par minute sur 60
PAR_PAGE = 200
VERIFS_PAR_PASSAGE = 400
PASSAGE_S = 3600                 # un passage par heure
REVOIR_JOURS = 14                # un muet est relu pendant 14 jours…
REVOIR_APRES_S = 6 * 3600        # …au plus toutes les 6 heures
PAGES_MESSAGES_MAX = 5           # 1 000 messages : au-delà, sans un seul du fan, il est muet
#: part des abonnés d'une période qui doivent avoir été relus pour que le
#: pourcentage soit montré (sinon « — » : un taux sur trois abonnés mentirait)
PART_RELUE_MIN = 0.8

_VERROU = threading.RLock()
_ETAT: Optional[Dict[str, Any]] = None


def _paris_jour(iso: Any) -> str:
    """Le jour de Paris (AAAA-MM-JJ) d'une date ISO de MyPuls ; "" si illisible."""
    try:
        from zoneinfo import ZoneInfo
        d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(ZoneInfo("Europe/Paris")).date().isoformat()
    except Exception:                                        # noqa: BLE001
        return ""


def _code(c: Any) -> str:
    """« c040 », « 40 » → « 40 » ; "" sans code."""
    s = str(c or "").strip().lower().lstrip("c")
    return str(int(s)) if s.isdigit() else ""


def _etat() -> Dict[str, Any]:
    """{createurs: {id: {fans: {fan_id: [code, jour, parle, relu_a]}, scan}}}."""
    global _ETAT
    with _VERROU:
        if _ETAT is None:
            v = safe_json.load(FICHIER, None)
            _ETAT = v if isinstance(v, dict) and isinstance(v.get("createurs"), dict) else {"createurs": {}}
        return _ETAT


def _ecrire() -> None:
    with _VERROU:
        safe_json.write(FICHIER, _etat(), indent=None, backup=False)


def _fans(cid: int) -> Dict[str, List[Any]]:
    with _VERROU:
        return _etat()["createurs"].setdefault(str(cid), {"fans": {}, "scan": 0}).setdefault("fans", {})


# ─── la lecture, pour les pages ──────────────────────────────────────────
def taux(codes: Iterable[Any], du: str, au: str, createur: str = "liasxcret") -> Optional[float]:
    """Le pourcentage des abonnés arrivés par ces liens de suivi entre `du` et
    `au` (jours de Paris, bornes incluses) qui ont écrit à la model. None :
    aucun abonné connu sur la période, ou pas assez d'entre eux relus."""
    d = detail(codes, du, au, createur)
    if not d["total"] or d["relus"] < d["total"] * PART_RELUE_MIN or not d["relus"]:
        return None
    return d["parlent"] * 100.0 / d["relus"]


def detail(codes: Iterable[Any], du: str, au: str, createur: str = "liasxcret") -> Dict[str, int]:
    """{total, relus, parlent} des abonnés de ces liens sur la période."""
    voulus = {_code(c) for c in codes} - {""}
    cid = CREATEURS.get(str(createur))
    total = relus = parlent = 0
    if voulus and cid:
        with _VERROU:
            for code, jour, parle, relu_a in list(_fans(cid).values()):
                if code in voulus and jour and du <= jour <= au:
                    total += 1
                    if parle or relu_a:
                        relus += 1
                        parlent += 1 if parle else 0
    return {"total": total, "relus": relus, "parlent": parlent}


# ─── le relevé, pour la boucle de fond ───────────────────────────────────
def _lire_fans(cid: int, pause: float) -> str:
    """Tous les abonnés du compte, page par page ; ceux qui ont un lien de
    suivi entrent dans l'état. Rien n'est jamais retiré : un abonné parti a
    quand même été amené par le lien. Rend "" ou ce qui a manqué."""
    import mypuls
    fans = _fans(cid)
    page, vus = 1, 0
    while True:
        r = mypuls.api_get(f"creators/{cid}/fans", {"page": page, "per_page": PAR_PAGE})
        if not r.get("ok"):
            return f"page {page} des abonnés illisible : {str(r.get('error'))[:120]}"
        d = r.get("data") or {}
        for x in d.get("data") or []:
            code, fid = _code(x.get("tracking_code")), str(x.get("fan_id") or "")
            if not code or not fid:
                continue
            jour = _paris_jour(x.get("subscribed_at") or x.get("first_subscribed_at"))
            with _VERROU:
                v = fans.get(fid)
                if v is None:
                    fans[fid] = [code, jour, 0, 0]
                else:
                    v[0], v[1] = code, jour or v[1]
            vus += 1
        if not (d.get("pagination") or {}).get("has_more"):
            break
        page += 1
        time.sleep(pause)
    with _VERROU:
        _etat()["createurs"][str(cid)]["scan"] = int(time.time())
    return ""


def _a_parle(cid: int, fid: str, pause: float) -> Optional[bool]:
    """Ce fan a-t-il écrit au moins un message ? None si MyPuls ne répond pas."""
    import mypuls
    avant = None
    for _i in range(PAGES_MESSAGES_MAX):
        p: Dict[str, Any] = {"limit": 200}
        if avant:
            p["before"] = avant
        r = mypuls.api_get(f"creators/{cid}/fans/{fid}/messages", p)
        if not r.get("ok"):
            return None
        d = r.get("data") or {}
        if any(str(m.get("from")) == "fan" for m in d.get("data") or []):
            return True
        avant = d.get("next_before")
        if not avant:
            return False
        time.sleep(pause)
    return False


def _a_relire(cid: int, maintenant: float, aujourdhui: dt.date) -> List[str]:
    """Les abonnés muets à relire, les plus récents d'abord : jamais relus, ou
    abonnés depuis moins de REVOIR_JOURS et relus il y a plus de REVOIR_APRES_S."""
    limite = (aujourdhui - dt.timedelta(days=REVOIR_JOURS)).isoformat()
    with _VERROU:
        cand = [(jour, fid) for fid, (_c, jour, parle, relu_a) in _fans(cid).items()
                if not parle and (not relu_a or (jour >= limite and maintenant - relu_a > REVOIR_APRES_S))]
    return [fid for _j, fid in sorted(cand, reverse=True)]


def passage(pause: float = PAUSE_S, verifs: int = VERIFS_PAR_PASSAGE) -> str:
    """Un passage de la boucle : la liste des abonnés, puis les conversations
    des muets. Rend une phrase pour le journal ; ne lève pas."""
    import podium_discord as pod
    notes = []
    for cid in CREATEURS.values():
        manque = _lire_fans(cid, pause)
        if manque:
            notes.append(manque)
        faits = parlent = rates = 0
        for fid in _a_relire(cid, time.time(), pod._aujourdhui())[:verifs]:
            time.sleep(pause)
            v = _a_parle(cid, fid, pause)
            if v is None:
                rates += 1
                if rates >= 5:              # MyPuls ne répond plus : au prochain passage
                    notes.append("conversations illisibles, passage arrêté")
                    break
                continue
            with _VERROU:
                f = _fans(cid)[fid]
                f[2], f[3] = (1 if v else 0), int(time.time())
            faits += 1
            parlent += 1 if v else 0
            if faits % 50 == 0:
                _ecrire()
        _ecrire()
        with _VERROU:
            n = len(_fans(cid))
            reste = sum(1 for _c, _j, p, r in _fans(cid).values() if not p and not r)
        notes.append(f"{n} abonnés avec lien de suivi, {faits} conversations relues "
                     f"({parlent} parlent), {reste} jamais relues")
    return " ; ".join(notes)
