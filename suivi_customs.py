# -*- coding: utf-8 -*-
"""suivi_customs.py — Suivre chaque custom, de la demande a la livraison au fan.

Constate le 31/12/2026 : demandes_custom poste la demande et ne garde rien. En
cinq jours, 4 demandes : trois portent un ✅ mis a la main, la plus vieille n'a
rien, et rien ne dit ou elles en sont. Un custom oublie, c'est un fan qui attend.

- Sous la demande : « Envoyé à la model », « Reçu », « Livré au fan », plus un
  retour en arriere (un clic de travers) et « Annuler » (sinon un custom
  abandonne reviendrait en rappel pour toujours). Le texte qui se copie vers
  la model ne bouge pas : tout le suivi est dans l'encadre.
- 📋・customs-en-cours : un seul message, tenu a jour, le plus vieux en haut.
  PAS EPINGLE : il a deja refuse les epingles ailleurs.
- « Reçu » previent celui qui a demande. Apres N jours sans mouvement, un
  rappel au ROLE des managers du marche : presque personne ne pointe, viser
  « le manager en poste » n'atteindrait personne.
- Aucun montant dans ce module : seulement « déjà payé », oui ou non.

DEUX MODES (data/suivi_customs_reglages.json, {"mode": …, "jours": 3}) :
« essai », le defaut et sans fichier : les demandes sont retenues, mais rien ne
part ni ne change sur Discord ; ce qui serait parti est ecrit dans
data/suivi_customs_essai.json. « reel » : les boutons, le tableau, les messages.

Voir le resultat sans Discord : python suivi_customs_apercu.py
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA = Path(__file__).resolve().parent / "data"
ETAT, REGLAGES, JOURNAL = (DATA / f"suivi_customs{x}.json" for x in ("", "_reglages", "_essai"))
SALON = "📋・customs-en-cours"
JOURS_DEFAUT, JOURNAL_MAX = 3, 300
HEURES_RAPPEL = range(10, 22)       # un rappel sonne chez toute une equipe : pas la nuit

#: etat -> (icone, ce qui est fait, bouton)
ETAPES: Dict[str, Tuple[str, str, str]] = {
    "demande": ("🟠", "Demandé", ""),
    "envoye": ("📤", "Envoyé à la model", "Envoyé à la model"),
    "recu": ("📥", "Reçu", "Reçu"),
    "livre": ("✅", "Livré au fan", "Livré au fan"),
    "annule": ("✖️", "Annulé", "Annuler"),
}
SUITE = ("demande", "envoye", "recu", "livre")
FINIS = ("livre", "annule")
COULEURS = {"livre": 0x22C55E, "annule": 0x6B7280}

_VERROU = threading.RLock()         # le fichier ; jamais tenu pendant un appel a Discord, un clic n'a que 3 s
_VERROU_TOUR = threading.Lock()     # un seul passage a la fois, sinon deux tableaux
_RELIRE = {"a_faire": True}         # relire le salon au demarrage, et apres une demande mal enregistree
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas toutes les 5 minutes."""
    if texte and _DIT.get(cle) != texte:
        print(f"[suivi-customs] {texte}", flush=True)
    _DIT[cle] = texte


def _reglages() -> Dict[str, Any]:
    d = safe_json.load_reglages(REGLAGES)       # le mode : jamais de la copie .prev
    return d if isinstance(d, dict) else {}


def mode() -> str:
    return "reel" if _reglages().get("mode") == "reel" else "essai"


def jours() -> int:
    n = _reglages().get("jours")
    return n if type(n) is int and 1 <= n <= 30 else JOURS_DEFAUT


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    # « tableau » et « rappels » par mode : le passage en reel repart de zero,
    # sinon le tableau « posé » en essai ne serait jamais cree
    for k in ("customs", "tableau", "rappels"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    # une seule fiche abimee arretait le tableau et les rappels de toutes les
    # autres : elle est dite, et relue dans son message
    abimees = [k for k, c in d["customs"].items() if not _lisible(c)]
    for k in abimees:
        del d["customs"][k]
    if abimees:
        _RELIRE["a_faire"] = True
        dire("abimees", f"{len(abimees)} demande(s) illisible(s) dans le fichier, relues sur Discord : {', '.join(abimees)}")
    return d


def _lisible(c: Any) -> bool:
    try:
        return bool(c["histo"]) and all(h["etat"] in ETAPES and h["ts"] + 0 >= 0 and isinstance(h["par"], str) for h in c["histo"]) \
            and isinstance(c["modele"], str) and isinstance(c["fan"], str) and c["bouge"] + 0 >= 0 and "paye" in c
    except (KeyError, TypeError):
        return False


def _changer(faire: Callable[[Dict[str, Any]], Any]) -> Any:
    with _VERROU:
        d = etat()
        r = faire(d)
        if not safe_json.write(str(ETAT), d):           # sinon le clic dirait « Reçu » sans que rien soit garde
            raise RuntimeError(f"{ETAT.name} pas enregistré")
        return r


def _envoyer(quoi: str, methode: str, chemin: str, corps: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
    """LA SEULE PORTE DE SORTIE du module : en essai, au journal et nulle part ailleurs."""
    if mode() == "reel":
        import pointage_discord as pt
        return pt._api(methode, chemin, **({"json": corps} if corps is not None else {}))
    with _VERROU:
        j = safe_json.load(str(JOURNAL), default=None)
        j = j if isinstance(j, list) else []
        j.append({"le": datetime.now().isoformat(timespec="seconds"), "quoi": quoi, "vers": f"{methode} {chemin}", "corps": corps})
        safe_json.write(str(JOURNAL), j[-JOURNAL_MAX:])
    return 200, {"id": "essai"}


# ─── une demande ─────────────────────────────────────────────────────────────

def ou_en_est(c: Dict[str, Any]) -> str:
    return c["histo"][-1]["etat"]


def _paye(t: str) -> bool:
    """Un « déjà payé » illisible mais chiffre (« 200 en tips ») compte comme paye."""
    import demandes_custom as dc
    x = dc._montant(t)
    return x > 0 if x is not None else bool(re.search(r"[1-9]", t))


def depuis_message(msg: Dict[str, Any], par: str = "") -> Optional[Dict[str, Any]]:
    """Une demande relue dans son message ; None si ce n'en est pas une. C'est
    ce qui reprend les demandes d'avant ce suivi."""
    m = re.match(r"Modèle : (.+ (?:OF|MYM))\nFan : (.*)\n", str(msg.get("content") or ""))
    if not m:
        return None
    paye = re.search(r"^Déjà payé : (.*)$", msg["content"], re.M)
    qui = re.search(r"Demandé par <@(\d+)>", str(((msg.get("embeds") or [{}])[0]).get("description") or ""))
    try:
        quand = datetime.fromisoformat(str(msg["timestamp"]).replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError):
        quand = time.time()
    return {"modele": m.group(1), "fan": m.group(2), "paye": _paye(paye.group(1)) if paye else False, "bouge": quand,
            "histo": [{"etat": "demande", "ts": quand, "par": par or (qui.group(1) if qui else "")}]}


def message(c: Dict[str, Any]) -> Dict[str, Any]:
    """L'encadre et les boutons. Jamais « content » : c'est le texte pour la model."""
    import demandes_custom as dc
    import pointage_discord as pt
    la = ou_en_est(c)
    lignes = [f"Demandé par <@{c['histo'][0]['par']}>" if c["histo"][0]["par"] else "Demandé"]
    for h in c["histo"][1:]:
        ic, fait, _ = ETAPES[h["etat"]]
        quand = datetime.fromtimestamp(h["ts"], pt._zone())
        lignes.append(f"{ic} {fait} le {quand:%d/%m} à {pt._hm(quand)}" + (f" par <@{h['par']}>" if h["par"] else ""))
    if c.get("note"):
        lignes.append(f"⚠️ {c['note']}")
    b = []
    if la not in FINIS:
        for i, e in enumerate(SUITE[SUITE.index(la) + 1:]):         # on peut sauter une etape oubliee
            b.append((e, 1 if i == 0 else 2, {"label": ETAPES[e][2]}))
    if len(c["histo"]) > 1:
        b.append(("retour", 2, {"emoji": {"name": "↩️"}}))
    if la not in FINIS:
        b.append(("annule", 2, {"label": ETAPES["annule"][2]}))
    return {"embeds": [{"title": f"{ETAPES[la][0]} {ETAPES[la][1]}", "description": "\n".join(lignes), "color": COULEURS.get(la, dc.ROSE)}],
            "components": [{"type": 1, "components": [{"type": 2, "style": s, "custom_id": f"{dc.PREFIXE}suivi:{a}", **x} for a, s, x in b]}],
            "allowed_mentions": {"parse": []}}


def habiller(corps: Dict[str, Any], par: str) -> Dict[str, Any]:
    """La demande avant son envoi. En essai elle part exactement comme avant."""
    if mode() != "reel":
        return corps
    try:
        return {**corps, **message(depuis_message(corps, par))}
    except Exception as e:                              # noqa: BLE001
        # la demande passe avant son suivi : les boutons viendront au prochain passage
        print(f"[suivi-customs] demande sans boutons : {type(e).__name__}: {e}", flush=True)
        return corps


def noter(msg: Dict[str, Any], corps: Dict[str, Any], par: str) -> None:
    """Une demande vient de partir. Un rate ici ne doit pas faire croire au
    manager qu'elle n'est pas passee : elle sera relue au prochain passage."""
    try:
        c = depuis_message({**msg, "content": corps["content"]}, par)
        if not c:
            raise ValueError("texte de la demande non reconnu")
        if corps.get("components"):
            c["reel"] = {"boutons": time.time()}
        _changer(lambda d: d["customs"].setdefault(str(msg["id"]), c))
        _en_fond(tableau)
    except Exception as e:                              # noqa: BLE001
        _RELIRE["a_faire"] = True
        print(f"[suivi-customs] demande pas encore suivie : {type(e).__name__}: {e}", flush=True)


def _en_fond(faire: Callable[[], Any]) -> None:
    def travail():
        try:
            with _VERROU_TOUR:
                faire()
        except Exception as e:                          # noqa: BLE001
            print(f"[suivi-customs] {type(e).__name__}: {e}", flush=True)
    import verif_discord as vd
    vd._EN_FOND(travail)


def traiter(charge: Dict[str, Any], action: str) -> Dict[str, Any]:
    """Un clic sous une demande ; demandes_custom a deja verifie le droit."""
    msg = charge.get("message") or {}
    mid = str(msg.get("id") or "")
    par = str(((charge.get("member") or {}).get("user") or {}).get("id") or "")

    def faire(d):
        # inconnue (clic avant l'enregistrement, fichier perdu) : elle se relit
        c = d["customs"].get(mid) or depuis_message(msg)
        if not mid or not c:
            return None, False
        d["customs"][mid] = c
        la = ou_en_est(c)
        if action == "retour":
            change = len(c["histo"]) > 1
            if change:
                c["histo"].pop()
        else:
            # deux managers sur le meme bouton : le deuxieme voit l'etat, rien ne double
            change = la not in FINIS and (action == "annule" or SUITE.index(action) > SUITE.index(la))
            if change:
                c["histo"].append({"etat": action, "ts": time.time(), "par": par})
        if change:
            c["bouge"] = time.time()
            c.pop("note", None)
        return c, change

    if action != "retour" and action not in ETAPES or action == "demande":
        return {"type": 4, "data": {"content": "Bouton inconnu.", "flags": 64}}
    c, change = _changer(faire)
    if not c:
        return {"type": 4, "data": {"content": "Demande introuvable.", "flags": 64}}
    if change:
        if action == "recu" and c["histo"][0]["par"] not in ("", par):
            _en_fond(lambda: prevenir(mid))
        _en_fond(tableau)
    return {"type": 7, "data": message(c)}


def _lien(mid: str) -> str:
    import demandes_custom as dc
    import pointage_discord as pt
    return f"https://discord.com/channels/{pt.guilde()}/{dc.etat()['salons'].get('customs')}/{mid}"


def _qui(c: Dict[str, Any]) -> str:
    import connexions_discord as cnx
    return f"**{c['modele']}** · {cnx._propre(c['fan'])[:80]}"


def prevenir(mid: str) -> None:
    """« Reçu » : celui qui a demande, en message prive. Prives fermes : c'est
    ecrit sur la demande, sinon on le croirait au courant."""
    c = etat()["customs"][mid]
    uid = c["histo"][0]["par"]
    code, canal = _envoyer(f"ouvrir un message privé avec {uid}", "POST", "/users/@me/channels", {"recipient_id": uid})
    if code in (200, 201) and isinstance(canal, dict):
        code, _ = _envoyer(f"« Reçu » à {uid}", "POST", f"/channels/{canal['id']}/messages", {
            "content": f"📥 Custom reçu, à livrer au fan : {_qui(c)}\n{_lien(mid)}"})
    if code in (200, 201):
        return
    print(f"[suivi-customs] message privé refusé ({code})", flush=True)

    def noter_refus(d):
        d["customs"][mid]["note"] = "Celui qui a demandé n’a pas reçu le message privé"
        return d["customs"][mid]
    _maj_message(mid, _changer(noter_refus))


def _maj_message(mid: str, c: Dict[str, Any]) -> int:
    import demandes_custom as dc
    return _envoyer("mettre à jour la demande", "PATCH", f"/channels/{dc.etat()['salons'].get('customs')}/messages/{mid}", message(c))[0]


# ─── le tableau et les rappels ───────────────────────────────────────────────

def _en_cours(d: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    return sorted(((k, c) for k, c in d["customs"].items() if ou_en_est(c) not in FINIS), key=lambda x: x[1]["histo"][0]["ts"])


def _age(ts: float, now: float) -> str:
    n = int((now - ts) // 86400)
    return "moins d’un jour" if n < 1 else f"{n} jour{'s' if n > 1 else ''}"


def _lignes(lot: List[Tuple[str, Dict[str, Any]]], now: float, maxi: int) -> str:
    texte = ""
    for i, (mid, c) in enumerate(lot):
        ic, fait, _ = ETAPES[ou_en_est(c)]
        x = f"{ic} {_qui(c)}" + (" · 💰 déjà payé" if c["paye"] else "") + f"\n-# {fait} depuis {_age(c['histo'][-1]['ts'], now)}"
        if ou_en_est(c) != "demande":
            x += f" · demandé il y a {_age(c['histo'][0]['ts'], now)}"
        x += f" · [ouvrir]({_lien(mid)})\n"
        if len(texte) + len(x) > maxi:
            return texte + f"… et {len(lot) - i} autre(s)"
        texte += x
    return texte.rstrip()


def composer(d: Dict[str, Any], now: float) -> Dict[str, Any]:
    import demandes_custom as dc
    import pointage_discord as pt
    lot = _en_cours(d)
    mois = lambda ts: datetime.fromtimestamp(ts, pt._zone()).strftime("%Y-%m")       # noqa: E731
    n = sum(1 for c in d["customs"].values() if ou_en_est(c) == "livre" and mois(c["histo"][-1]["ts"]) == mois(now))
    return {"embeds": [{"title": f"‼️ Customs en cours · {len(lot)}", "description": _lignes(lot, now, 3800) or "Rien en attente.",
                        "color": dc.ROSE if lot else COULEURS["livre"], "footer": {"text": f"{n} livré{'s' if n > 1 else ''} ce mois-ci"}}],
            "allowed_mentions": {"parse": []}}


def _salon() -> Optional[str]:
    """Le salon du tableau, cree en reel seulement ; None tant que celui des customs n'existe pas."""
    import demandes_custom as dc
    import pointage_discord as pt
    parent = dc.etat()["salons"].get("cat_customs")
    if not parent:
        return None
    if mode() != "reel":
        return "tableau"
    s = etat().get("salon")
    if s:
        return s
    gid = pt.guilde()
    code, r = _envoyer("créer le salon", "POST", f"/guilds/{gid}/channels", {
        "name": SALON, "type": 0, "parent_id": parent, "permission_overwrites": dc.droits(gid)})
    if code not in (200, 201) or not isinstance(r, dict):
        raise RuntimeError(f"création de {SALON} refusée ({code})")
    _changer(lambda d: d.update(salon=str(r["id"])))
    return str(r["id"])


def tableau(now: Optional[float] = None) -> str:
    salon, m = _salon(), mode()
    if not salon:
        return "salon absent"
    d = etat()
    corps, vieux = composer(d, now or time.time()), d["tableau"].get(m) or {}
    if vieux.get("empreinte") == repr(corps):
        return "inchangé"
    code, r = 404, None
    if vieux.get("id"):
        code, r = _envoyer("tableau", "PATCH", f"/channels/{salon}/messages/{vieux['id']}", corps)
    if code == 404:                                     # jamais pose, ou efface a la main
        code, r = _envoyer("tableau", "POST", f"/channels/{salon}/messages", corps)
    if code not in (200, 201) or not isinstance(r, dict):
        raise RuntimeError(f"tableau refusé ({code})")
    _changer(lambda x: x["tableau"].update({m: {"id": str(r["id"]), "empreinte": repr(corps)}}))
    return "posé"


def relire() -> int:
    """Les demandes que le fichier ne connait pas : celles d'avant ce suivi."""
    import demandes_custom as dc
    import pointage_discord as pt
    salon = dc.etat()["salons"].get("customs")
    if not salon:
        return 0
    code, lot = pt._api("GET", f"/channels/{salon}/messages?limit=100")     # une lecture : permise en essai
    if code != 200 or not isinstance(lot, list):
        raise RuntimeError(f"lecture des customs refusée ({code})")
    trouves = {str(x["id"]): depuis_message(x) for x in lot if (x.get("author") or {}).get("bot")}

    def ajouter(d):
        neufs = {k: c for k, c in trouves.items() if c and k not in d["customs"]}
        for c in neufs.values():
            c["bouge"] = time.time()                    # sinon tout l'ancien sonnerait d'un coup
        d["customs"].update(neufs)
        return len(neufs)
    _RELIRE["a_faire"] = False                          # avant : une fiche abimee trouvee ici le redemande
    try:
        n = _changer(ajouter)
    except Exception:
        _RELIRE["a_faire"] = True
        raise
    autres = sum(1 for c in trouves.values() if not c)
    dire("relus", " ; ".join(([f"{autres} message(s) du salon qui ne sont pas une demande"] if autres else [])
                             + (["seuls les 100 derniers messages sont relus"] if len(lot) >= 100 else [])))
    return n


def _disparue(mid: str) -> None:
    """Son message a ete efface : personne ne pourrait plus la clore."""
    print(f"[suivi-customs] demande {mid} effacée de Discord : annulée", flush=True)
    _changer(lambda d: d["customs"][mid]["histo"].append({"etat": "annule", "ts": time.time(), "par": ""}))


def poser_boutons() -> None:
    m, refus = mode(), []
    for mid, c in _en_cours(etat()):
        if (c.get(m) or {}).get("boutons"):
            continue
        code = _maj_message(mid, c)
        if code == 404:
            _disparue(mid)
        elif code in (200, 201):
            _changer(lambda d: d["customs"][mid].setdefault(m, {}).update(boutons=time.time()))
        else:
            refus.append(f"{mid} ({code})")             # les suivantes passent quand meme
    if refus:
        raise RuntimeError(f"boutons refusés sur {len(refus)} demande(s) : {', '.join(refus)}")


def rappeler(maintenant: Optional[datetime] = None) -> List[str]:
    """Un message par marche, qui remplace le precedent. Rend les demandes rappelees."""
    import demandes_custom as dc
    import pointage_discord as pt
    now, m = pt._maintenant(maintenant), mode()
    salon = _salon()
    if not salon or now.hour not in HEURES_RAPPEL:
        return []
    ts, n, faits = now.timestamp(), jours(), []

    def en_retard(c, depuis_rappel=False):
        x = c.get(m) or {}
        # le passage en reel ne fait pas sonner tout ce que l'essai a laisse
        # vieillir : personne n'avait encore de bouton
        return ts - max(c["bouge"], x.get("boutons") or 0, (x.get("rappel") or 0) if depuis_rappel else 0) >= n * 86400

    for marche, fiche in pt.MARCHES.items():
        lot = [(k, c) for k, c in _en_cours(etat()) if c["modele"].endswith(f" {marche}") and en_retard(c)]
        # le nouveau rappel efface l'ancien : il reprend donc TOUT ce qui
        # traine, sinon une demande rappelee la veille disparaissait avec lui
        if not any(en_retard(c, True) for _, c in lot):
            continue
        if lot and m == "reel":
            for k, _ in list(lot):
                if pt._api("GET", f"/channels/{dc.etat()['salons'].get('customs')}/messages/{k}")[0] == 404:
                    _disparue(k)
                    lot = [x for x in lot if x[0] != k]
        if not lot:
            continue
        rid = pt._id_role(fiche["manager"])
        dire(f"role-{marche}", "" if rid else f"rôle {fiche['manager']} introuvable : rappel sans mention")
        code, r = _envoyer(f"rappel {marche}", "POST", f"/channels/{salon}/messages", {
            "content": (f"<@&{rid}> " if rid else "") + f"⏳ Sans nouvelle depuis {n} jour{'s' if n > 1 else ''}\n" + _lignes(lot, ts, 1700),
            "flags": 4, "allowed_mentions": {"roles": [rid] if rid else [], "parse": []}})
        if code not in (200, 201) or not isinstance(r, dict):
            raise RuntimeError(f"rappel {marche} refusé ({code})")
        cles = [k for k, _ in lot]

        def retenir(d):
            for k in cles:
                d["customs"][k].setdefault(m, {})["rappel"] = ts
            vieux = (d["rappels"].setdefault(m, {})).get(marche)
            d["rappels"][m][marche] = str(r["id"])
            return vieux
        vieux = _changer(retenir)
        if vieux:
            _envoyer(f"retirer l’ancien rappel {marche}", "DELETE", f"/channels/{salon}/messages/{vieux}")
        faits += cles
    return faits


def un_tour(maintenant: Optional[datetime] = None) -> None:
    """Appele toutes les 5 minutes par demandes_custom. Chaque etape a part :
    un rappel refuse n'arrete pas le tableau."""
    with _VERROU_TOUR:
        try:
            _changer(lambda d: None)
            dire("fichier", "")
        except Exception as e:                          # noqa: BLE001
            # sans pouvoir retenir ce qui est pose, chaque passage recreerait
            # un salon et un tableau, toutes les 5 minutes
            dire("fichier", f"passage arrêté : {type(e).__name__}: {e}")
            return
        for nom, faire in (("relecture", lambda: relire() if _RELIRE["a_faire"] else 0), ("boutons", poser_boutons),
                           ("rappels", lambda: rappeler(maintenant)),
                           ("tableau", lambda: tableau(maintenant.timestamp() if maintenant else None))):
            try:
                faire()
                dire(nom, "")
            except Exception as e:                      # noqa: BLE001
                dire(nom, f"{nom} : {type(e).__name__}: {e}")
