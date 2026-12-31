# -*- coding: utf-8 -*-
"""alertes_subs.py — « Tu viens de faire un sub ! +1 $ » : chaque nouveau sub d'un VA
de TRUST INSTAGRAM est annonce dans son salon prive.

Proprietaire, 22/12/2026 : « est-ce que tu peux essayer de faire ca au niveau
de Trust Instagram ? », puis « dans leur salon prive, vu qu'ils ont chacun un
tracking link, c'est la que tu leur envoies ».

TOUTES LES CINQ MINUTES : une lecture de MyPuls (la meme que la paie,
podium_discord._lire_mypuls) donne le cumul d'abonnes de chaque tracking. Le
cumul a monte depuis la derniere annonce : UN MESSAGE PAR SUB (« genre, tu
viens de gagner de l'argent […] un dollar, un dollar, un dollar », 22/12/2026).
Au-dela de SEPARES_MAX d'un coup, un seul message pour tous : Discord bride un
salon qui recoit trop de messages a la suite.

PAS INSTANTANE : MyPuls rattache un abonne a son lien une heure apres au mieux,
par paquets toutes les 30 a 60 min, et s'arrete parfois des heures (22/12/2026,
des 10 h). Lire plus souvent n'y changerait rien.

UN SUB N'EST ANNONCE QU'UNE FOIS. Le dernier cumul annonce de chaque tracking
est ecrit AVANT l'envoi : un redemarrage entre les deux perd au pire un
message, il n'en double jamais un. Il ne redescend jamais : un compteur corrige
a la baisse puis remonte (10, 8, 10) n'annonce rien. Tenu par tracking et non
par VA : la page Emy muette une minute aurait fait baisser puis « gagner »
tous ses anciens subs.

LE MONTANT est la paie du VA (stats_va.prix_du_sub, au palier de sa
quinzaine), jamais le revenu de l'agence.

DEUX MODES (data/alertes_subs_config.json, {"mode": …}) : « essai », le defaut,
suit les compteurs et note ce qui serait parti, sans rien envoyer ;
« en_ligne » (ou « reel ») envoie. Efface ou abime : essai. Dans un fichier a part : la boucle reecrit son etat en
continu, un mode change a cote aurait ete efface.
"""
from __future__ import annotations

import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
ETAT_FICHIER = DATA_DIR / "alertes_subs.json"
CONFIG_FICHIER = DATA_DIR / "alertes_subs_config.json"

GID = "1488331963575177247"         # TRUST INSTAGRAM
PERIODE_S = 300
PAUSE_ENVOI_S = 1.0                 # Discord : 5 messages par 5 s et par salon
SEPARES_MAX = 5                     # au-dela, un seul message pour tous
JOURNAL_MAX = 200                   # dernieres annonces gardees dans l'etat
VOIR = 1 << 10                      # VIEW_CHANNEL

_VERROU = threading.RLock()
_DEMARRE = False
_DIT: Dict[str, str] = {}


def _dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas toutes les cinq minutes."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[alertes-subs] {texte}", flush=True)


def _config() -> Dict[str, Any]:
    """Le reglage, pour TOUS ses lecteurs. Le mode ne vient jamais de la copie
    .prev : elle disait encore « en_ligne », et effacer le fichier pour couper
    rallumait les messages aux VA. Une seule lecture par safe_json.load (celle
    du fan, a chaque tour) suffisait a remettre la copie sur le disque."""
    d = safe_json.load_reglages(CONFIG_FICHIER)
    return d if isinstance(d, dict) else {}


def mode() -> str:
    """« reel » allume aussi : c'est le mot des autres fonctions en essai."""
    return "en_ligne" if _config().get("mode") in ("en_ligne", "reel") else "essai"


def ouvrir(m: str = "en_ligne") -> str:
    if m not in ("essai", "en_ligne"):
        raise ValueError(m)
    _regler(mode=m)
    return m


def _regler(**kw: Any) -> None:
    safe_json.write(CONFIG_FICHIER, {**_config(), **kw})


def fans_montres() -> bool:
    """La ligne « 👤 Fan : @… » dans le salon du VA. Allumee : « Oui, les VA
    aussi » (proprietaire, 22/12/2026) ; montrer_fans(False) l'eteint."""
    return _config().get("fans") is not False


def montrer_fans(oui: bool = True) -> bool:
    _regler(fans=bool(oui))
    return bool(oui)


def _etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT_FICHIER, default=None)
    d = d if isinstance(d, dict) else {}
    d.setdefault("depuis", 0)       # 0 : aucun passage reussi
    d.setdefault("vus", {})         # {tracking : dernier cumul annonce}
    d.setdefault("journal", [])
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    # sans ecriture, pas d'envoi : le meme sub repartirait toutes les 5 minutes
    if not safe_json.write(ETAT_FICHIER, d):
        raise RuntimeError(f"{ETAT_FICHIER.name} non ecrit")


# ─── le message ──────────────────────────────────────────────────────────
def montant(x: float) -> str:
    """1.0 -> « 1 $ » ; 1.1 -> « 1,10 $ »."""
    x = round(float(x), 2)
    return (str(int(x)) if x == int(x) else f"{x:.2f}".replace(".", ",")) + " $"


def composer(uid: str, k: int, prix: float, subs: Optional[int] = None, solde: Optional[float] = None,
             fan: str = "") -> Dict[str, Any]:
    """k subs dans ce message (1, sauf quand ils sont groupes) ; `subs` et
    `solde` : sa paie apres ce message. « Tu viens de faire un sub, plus
    1 dollar, nombre total de subs pour cette paye, la totale » (22/12/2026).
    Un chiffre illisible : sa ligne manque, jamais un 0."""
    import subs_prives
    lignes = [f"💸 <@{uid}> Tu viens de faire {'un sub' if k == 1 else f'{k} subs'} ! **+{montant(k * prix)}**"]
    if fan:
        lignes.append(f"👤 Fan : **@{subs_prives._echappe(fan)}**")
    if subs:
        lignes.append(f"👥 **{subs} sub{'s' if subs > 1 else ''}** sur cette paie")
    if subs and solde is not None:
        lignes.append(f"💰 Solde : **{montant(solde)}**")
    return {"content": "\n".join(lignes), "allowed_mentions": {"parse": [], "users": [str(uid)]}}


def _paie(uid: str) -> Tuple[Optional[int], Optional[float]]:
    """(subs, gagne) de sa quinzaine, comme sur sa page et dans les comptes :
    stats_va.paie_au_sub, sur la lecture MyPuls de ce tour."""
    import stats_va
    import subs_va
    try:
        _c, a, b = next(p for p in subs_va.periodes() if p[0] == "periode")
        d = stats_va.paie_au_sub(GID, uid, a.isoformat(), b.isoformat())
        return d["subs"], d["gagne"]
    except Exception as e:                                   # noqa: BLE001
        _dire(f"paie:{uid}", f"paie du VA {uid} illisible ({type(e).__name__}) : annoncé sans total ni solde")
        return None, None


def etape(subs: Optional[int], gagne: Optional[float], reste: int, q0: str) -> Tuple[Optional[int], Optional[float]]:
    """(subs, solde) quand il reste `reste` subs a annoncer apres ce message :
    12, 13, 14. Le dernier rend les chiffres de sa page tels quels ; avant, le
    solde est celui que sa page aurait montre a ce nombre de subs. Au passage
    d'un palier il saute donc : le nouveau prix vaut pour toute la quinzaine."""
    import stats_va
    if subs is None or subs - reste < 1:        # des subs de la quinzaine d'avant
        return None, None
    if not reste:
        return subs, gagne
    n = subs - reste
    if gagne is None or abs(subs * stats_va.prix_du_sub(subs, GID, q0) - gagne) > 0.005:
        return n, None
    return n, round(n * stats_va.prix_du_sub(n, GID, q0), 2)


def lots(k: int) -> List[int]:
    return [1] * k if k <= SEPARES_MAX else [k]


def _avancer(vus: Dict[str, int], restes: Dict[str, int], n: int) -> Dict[str, int]:
    """Avance les compteurs de n subs, pris dans `restes`. Rend ce qui a ete
    pris par tracking, pour pouvoir le rendre."""
    pris: Dict[str, int] = {}
    for t in restes:
        x = min(n, restes[t])
        if x:
            vus[t] += x
            restes[t] -= x
            pris[t] = x
            n -= x
    return pris


# ─── qui, ou, combien ────────────────────────────────────────────────────
def _probleme_salon(salon: str, uid: str, salons: Dict[str, Dict[str, Any]]) -> str:
    if not salon:
        return "pas de salon privé"
    c = salons.get(salon)
    if c is None:
        return "salon privé supprimé"
    for o in c.get("permission_overwrites") or []:
        if str(o.get("id")) == uid and int(str(o.get("allow") or 0)) & VOIR:
            return ""
    # il ne le verrait pas, et ceux qui voient le salon liraient sa paie
    # (VA 338, 22/12/2026 : sur le serveur, mais seul son manager y a acces)
    return "le VA n'a pas accès à son salon"


def releve(vus_mp: Dict[str, Dict[str, Any]], salons: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """{"vas": [une ligne par fiche de lien], "sans_lien": [uid des tickets sans
    lien]}. Une ligne : uid, numero, pseudo, salon, salon_nom, parti, actif,
    quand, trackings (les siens, lus chez MyPuls), autres (ceux de sa fiche qui
    ne sont pas a lui), actuel (celui de son lien), subs (cumul), quinzaine, probleme (« » : relie)."""
    import liens_va
    import podium_discord as pod
    import subs_va
    import tickets_discord as tk
    pre = GID + ":"
    fiches = {k[len(pre):]: f for k, f in (liens_va._etat().get("liens") or {}).items()
              if str(k).startswith(pre) and isinstance(f, dict)}
    tickets = {k[len(pre):]: t for k, t in (tk._etat().get("tickets") or {}).items()
               if str(k).startswith(pre) and isinstance(t, dict)}
    codes = {u: [t for t in map(pod.tracking_de, liens_va.trackings_de_fiche(f)) if t]
             for u, f in fiches.items()}
    porteurs = Counter(t for ts in codes.values() for t in set(ts))
    vas: List[Dict[str, Any]] = []
    for uid, f in fiches.items():
        ticket = tickets.get(uid) or {}
        salon, pseudo = str(ticket.get("salon") or ""), str(f.get("pseudo") or "")
        # les siens : connus de MyPuls, a son nom (la regle de la paie,
        # subs_va._communs), et d'une seule fiche
        siens = [t for t in codes[uid] if t in vus_mp and porteurs[t] == 1
                 and subs_va._a_lui(str(vus_mp[t].get("nom") or ""), pseudo)]
        actuel = pod.tracking_de(f.get("tracking"))
        pb = _probleme_salon(salon, uid, salons)
        if not pb and actuel not in siens:
            pb = ("pas de tracking" if not actuel
                  else "tracking inconnu de MyPuls" if actuel not in vus_mp
                  else "tracking partagé entre plusieurs VA" if porteurs[actuel] > 1
                  else "tracking au nom de quelqu'un d'autre")
        vas.append({"uid": uid, "numero": f.get("numero"), "pseudo": pseudo, "salon": salon,
                    "salon_nom": str((salons.get(salon) or {}).get("name") or ""),
                    "parti": bool(ticket.get("parti")), "actif": f.get("actif") is not False,
                    "quand": float(f.get("quand") or 0), "trackings": siens, "actuel": actuel,
                    "autres": [t for t in codes[uid] if t in vus_mp and t not in siens],
                    "subs": sum(int(vus_mp[t].get("subs_total") or 0) for t in siens),
                    "quinzaine": sum(int(vus_mp[t].get("subs") or 0) for t in siens),
                    "probleme": pb})
    vas.sort(key=lambda v: (int(v["numero"] or 0), v["uid"]))
    return {"vas": vas, "sans_lien": sorted(u for u, t in tickets.items()
                                            if u not in fiches and not t.get("parti"))}


def non_relies(r: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Les VA en service a qui on ne peut rien annoncer. Un VA parti ou au lien
    coupe n'en est pas : c'est voulu."""
    return [v for v in r["vas"] if v["probleme"] and v["actif"] and not v["parti"]]


# ─── un passage ──────────────────────────────────────────────────────────
def _lire_salons() -> Optional[Dict[str, Dict[str, Any]]]:
    from verif_discord import api
    code, s = api("GET", f"/guilds/{GID}/channels", gid=GID)
    if code != 200 or not isinstance(s, list):
        _dire("salons", f"salons illisibles (HTTP {code}) : rien d'annoncé, repris au prochain passage")
        return None
    _dire("salons", "")
    return {str(c.get("id")): c for c in s if isinstance(c, dict)}


def _envoyer(salon: str, corps: Dict[str, Any]) -> Tuple[int, Any]:
    from verif_discord import api
    return api("POST", f"/channels/{salon}/messages", gid=GID, json=corps)


def tour() -> Dict[str, Any]:
    """Un passage, sur UNE lecture MyPuls : gardee tout le tour, la paie des
    derniers VA servis ne la redemande pas (sinon relue toutes les 90 s)."""
    import podium_discord as pod
    with pod.mypuls_du_lot({}, 1800):
        return _tour()


def _tour() -> Dict[str, Any]:
    """{ok, premier, annonces, subs, perdus, non_relies}. Une lecture ratee
    (MyPuls ou Discord) ne change rien : ni envoi, ni compteur."""
    import podium_discord as pod
    import stats_va
    bilan: Dict[str, Any] = {"ok": False, "premier": False, "annonces": 0, "subs": 0,
                             "perdus": 0, "non_relies": 0}
    q0 = pod.saison_en_cours()[0].isoformat()
    vus_mp, raison = pod._lire_mypuls(q0, pod._aujourdhui().isoformat())
    if not vus_mp:
        _dire("mypuls", f"MyPuls illisible ({raison or 'aucun tracking'}) : rien d'annoncé")
        return bilan
    _dire("mypuls", "")
    salons = _lire_salons()
    if salons is None:
        return bilan
    r = releve(vus_mp, salons)
    import fans_subs
    try:
        fans = fans_subs.lire()
    except Exception as e:                                   # noqa: BLE001
        _dire("fans", f"abonnés illisibles ({type(e).__name__}: {e}) : subs annoncés sans le fan")
        fans = None
    try:
        # le salon prive du proprietaire : la meme lecture, quel que soit le mode
        import subs_prives
        subs_prives.passage(vus_mp, r, salons, fans=fans)
        _dire("prive", "")
    except Exception as e:                                   # noqa: BLE001
        _dire("prive", f"salon privé : {type(e).__name__}: {e}")
    with _VERROU:
        d, m, avec_fan = _etat(), mode(), fans_montres()
        bilan["ok"], bilan["premier"] = True, not d["depuis"]
        # ecrit meme sans rien de neuf : refait au passage suivant, le repere
        # aurait saute les fans arrives entre les deux
        vus, change = d["vus"], fans is not None and "rangs" not in d
        if change:
            fans_subs.ouvrir_rangs(d, fans)
        fans = fans or {}
        for va in r["vas"]:
            for t in va["autres"]:
                # suivi sans etre annonce : renomme a son nom demain, il ne
                # doit pas annoncer d'un coup les subs d'avant
                total = int(vus_mp[t].get("subs_total") or 0)
                if total > int(vus.get(t, -1)):
                    vus[t], change = total, True
                    fans_subs.au_bout(d, fans, t)
            restes: Dict[str, int] = {}
            for t in va["trackings"]:
                total = vus_mp[t].get("subs_total")
                if total is None:
                    continue
                total = int(total)
                if t not in vus:
                    # premier passage, ou tracking jamais vu : son passe n'est
                    # pas une nouvelle. Sauf le tracking d'un lien cree depuis :
                    # il part de zero, et le tout premier sub d'un VA compte.
                    neuf = bool(d["depuis"]) and t == va["actuel"] and va["quand"] >= d["depuis"]
                    vus[t] = 0 if neuf else total
                    change = True
                    if not neuf:
                        fans_subs.au_bout(d, fans, t)
                if total > int(vus[t]):
                    restes[t] = total - int(vus[t])
            k = sum(restes.values())
            if not k:
                continue
            if va["parti"] or va["probleme"]:
                # compte et dit, pas garde : relie dans dix jours, il
                # recevrait « +40 subs » d'un coup
                bilan["perdus"] += k
                for t, x in _avancer(vus, restes, k).items():
                    if "rangs" in d:
                        fans_subs.prendre(d, fans, t, x)
                change = True
                continue
            subs, gagne = _paie(va["uid"])
            dits, texte, gain = 0, {}, 0.0
            for n in lots(k):
                pris = _avancer(vus, restes, n)
                rangs = {t: list(x) for t, x in (d.get("rangs") or {}).items() if t in pris}
                noms = [x for t in pris for x in (fans_subs.prendre(d, fans, t, pris[t]) if "rangs" in d else [])]
                reste = sum(restes.values())
                total, solde = etape(subs, gagne, reste, q0)
                prix = stats_va.prix_du_sub(total or max(va["quinzaine"], k), GID, q0)
                texte = composer(va["uid"], n, prix, total, solde, noms[0] if avec_fan and n == 1 and noms else "")
                change = True
                if m != "en_ligne":
                    dits += n
                    gain += n * prix
                    continue
                _ecrire(d)                      # un message a la fois : coupe au 2e, seul le 3e reste a dire
                change = False
                code, _ = _envoyer(va["salon"], texte)
                if code == 429:                 # refuse a coup sur : au prochain passage
                    for t, x in pris.items():
                        vus[t] -= x
                        if t in rangs:
                            d["rangs"][t] = rangs[t]
                        elif "rangs" in d:
                            d["rangs"].pop(t, None)
                    change = True
                    _dire(f"envoi:{va['uid']}", f"{va['pseudo']} : Discord limite les envois, repris plus tard")
                    break
                if code not in (200, 201):
                    # peut-etre parti (delai depasse) : pas renvoye
                    bilan["perdus"] += n
                    _dire(f"envoi:{va['uid']}", f"{va['pseudo']} : message non confirmé par Discord ({code})")
                    continue
                _dire(f"envoi:{va['uid']}", "")
                dits += n
                gain += n * prix
                time.sleep(PAUSE_ENVOI_S)
            if not dits:
                continue
            bilan["annonces"] += 1
            bilan["subs"] += dits
            d["journal"] = (d["journal"] + [{"t": int(time.time()), "mode": m, "va": va["numero"],
                                             "pseudo": va["pseudo"], "subs": dits,
                                             "gagne": round(gain, 2), "texte": texte["content"]}])[-JOURNAL_MAX:]
            change = True
        casses = [{"va": v["numero"], "pseudo": v["pseudo"], "pourquoi": v["probleme"]} for v in non_relies(r)]
        bilan["non_relies"] = len(casses)
        if casses != d.get("non_relies") or len(r["sans_lien"]) != d.get("sans_lien"):
            d["non_relies"], d["sans_lien"] = casses, len(r["sans_lien"])
            change = True
        if not d["depuis"]:
            d["depuis"], change = int(time.time()), True
        if change:
            _ecrire(d)
    par = Counter(c["pourquoi"] for c in casses)
    _dire("relies", f"{len(casses)} VA non relié(s) : " + ", ".join(f"{n} {p}" for p, n in par.most_common())
          if casses else "")
    if bilan["premier"]:
        print(f"[alertes-subs] premier passage : {len(vus)} compteurs enregistrés, rien d'envoyé", flush=True)
    elif bilan["annonces"] or bilan["perdus"]:
        print(f"[alertes-subs] {'annoncé' if m == 'en_ligne' else 'essai, rien envoyé'} : "
              f"{bilan['subs']} sub(s) à {bilan['annonces']} VA"
              + (f", {bilan['perdus']} sub(s) sans annonce (VA parti, non relié ou envoi raté)"
                 if bilan["perdus"] else ""), flush=True)
    return bilan


def demarrer() -> bool:
    """La boucle, dans son fil (web_upload, sur la machine de production
    seulement). Une fois par processus."""
    global _DEMARRE
    with _VERROU:
        if _DEMARRE:
            return False
        _DEMARRE = True

    def boucle():
        time.sleep(150)                 # laisser le site et les autres releves se lever
        while True:
            try:
                tour()
                _dire("tour", "")
            except Exception as e:                           # noqa: BLE001
                _dire("tour", f"passage en erreur : {type(e).__name__}: {e}")
            time.sleep(PERIODE_S)

    threading.Thread(target=boucle, daemon=True, name="alertes-subs").start()
    print(f"[alertes-subs] nouveaux subs de TRUST INSTAGRAM : armé (mode {mode()}, toutes les 5 min)", flush=True)
    return True
