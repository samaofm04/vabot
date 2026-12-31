# -*- coding: utf-8 -*-
"""rapport_shift_discord.py — Le rapport du shift, rempli depuis Discord.

Constat du 31/12/2026 : du 24 au 30/12, 201 lignes de chatteurs sur
/rapport-managers, 0 fiche complete, 6 lignes avec une note. La page marche, mais
il faut y aller. Ici c'est le rapport qui vient au manager.

- A la fin du shift : un message par marche, un bouton par chatteur.
- Un clic ouvre sa grille : les quatre notes en boutons 1 a 5 (enregistrees a
  chaque clic), « Les 3 lignes » en fenetre, puis « Suivant ». Pas une seule
  fenetre : Discord y accepte 5 cases, il en faut 7.
- RAPPEL_MIN plus tard, UN rappel, s'il reste quelqu'un. Les absents et les repos
  ne comptent pas : il n'y a rien a noter.

UNE SEULE SOURCE : tout s'ecrit par rapport_managers, dans le fichier que lit la
page du site. Ce qu'un manager a deja rempli la-bas se retrouve ici, et l'inverse.

MODE ESSAI PAR DEFAUT (data/rapport_shift_reglages.json, « mode » : « reel » pour
de vrai ; fichier absent, illisible ou autre valeur = essai). En essai, aucun
message ne part : il est ecrit dans data/rapport_shift_essai/journal.json, et les
notes vont dans une copie des rapports, jamais dans les vrais.

Pour l'essayer sans Discord : python3 rapport_shift_essai.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

PREFIXE = "rsh:"
DATA = Path(__file__).resolve().parent / "data"
SALON = "📋・rapport-du-shift"
RAPPEL_MIN = 30
#: Le site redemarre a chaque mise en ligne : un shift fini pendant l'arret est
#: poste au retour, mais pas des heures apres.
RATTRAPAGE_H = 2
GARDE_JOURS = 15
JOURNAL_MAX = 500
#: 5 rangees de 5 boutons par message. Le plus gros shift vu : 10 chatteurs.
BOUTONS_MAX = 25
VIOLET, VERT = 0x7C5CFF, 0x30A46C
EPHEMERE, V2 = 64, 1 << 15
PAS_A_NOTER = ("absent", "absent_j", "repos")

_VERROU = threading.RLock()          # l'etat ; jamais tenu pendant un appel a Discord (un clic a 3 s)
_VERROU_MAJ = threading.Lock()       # deux mises a jour du meme message, dans l'ordre
_DIT: Dict[str, str] = {}


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas a chaque passage."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[rapport-shift] {texte}", flush=True)


# ─── essai / reel ────────────────────────────────────────────────────────────

def reglages() -> Dict[str, Any]:
    """« capture_obligatoire » et « chatteur_recoit » : deux choix du
    proprietaire, pas encore tranches. Dans le doute : facultative, et rien ne
    part au chatteur."""
    # Lu sans le filet .prev de safe_json.load : effacer ou abimer ce fichier
    # remettait la version d'avant, donc « reel ». Un interrupteur retombe sur essai.
    try:
        d = json.loads((DATA / "rapport_shift_reglages.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"reel": d.get("mode") == "reel", "capture_obligatoire": d.get("capture_obligatoire") is True,
            "chatteur_recoit": d.get("chatteur_recoit") is True}


def _dossier_essai() -> Path:
    return DATA / "rapport_shift_essai"


def _racine() -> Optional[Path]:
    """Ou lire et ecrire les rapports : None = les vrais."""
    return None if reglages()["reel"] else _dossier_essai() / "rapports"


def _fichier_etat() -> Path:
    # Un etat par mode : sinon les shifts « postes » en essai ne le seraient
    # jamais pour de vrai le jour ou on ouvre.
    return DATA / "rapport_shift.json" if reglages()["reel"] else _dossier_essai() / "etat.json"


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(_fichier_etat()), default=None)
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("shifts"), dict):
        d["shifts"] = {}
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    p = _fichier_etat()
    p.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(str(p), d):
        raise RuntimeError("état non enregistré")


def _maj_shift(cle: str, **champs: Any) -> None:
    with _VERROU:
        d = etat()
        d["shifts"].setdefault(cle, {}).update(champs)
        _ecrire(d)


def journal() -> List[Dict[str, Any]]:
    d = safe_json.load(str(_dossier_essai() / "journal.json"), default=None)
    return list(d.get("envois") or []) if isinstance(d, dict) else []


def _envoyer(quoi: str, a: str, corps: Dict[str, Any], *, uid: str = "") -> Tuple[bool, str]:
    """LE SEUL endroit d'ou part un message : au salon, ou en prive si `uid`.
    Rend (parti, identifiant). En essai : le journal, rien d'autre."""
    import pointage_discord as pt
    if not reglages()["reel"]:
        with _VERROU:
            lot = journal()
            lot.append({"le": pt._maintenant().replace(microsecond=0).isoformat(), "quoi": quoi, "a": a, "corps": corps})
            _dossier_essai().mkdir(parents=True, exist_ok=True)
            ok = safe_json.write(str(_dossier_essai() / "journal.json"), {"envois": lot[-JOURNAL_MAX:]})
        return bool(ok), f"essai-{len(lot)}"
    salon = etat().get("salon") or ""
    if uid:
        code, canal = pt._api("POST", "/users/@me/channels", json={"recipient_id": uid})
        salon = str(canal["id"]) if code in (200, 201) and isinstance(canal, dict) else ""
    if not salon:
        return False, ""
    code, msg = pt._api("POST", f"/channels/{salon}/messages", json=corps)
    ok = code in (200, 201) and isinstance(msg, dict)
    if not ok:
        print(f"[rapport-shift] {quoi} refusé par Discord ({code})", flush=True)
    return ok, str(msg["id"]) if ok else ""


# ─── ce qui est note, ce qui reste ───────────────────────────────────────────

def _kc(nom: str) -> str:
    """Le chatteur dans un bouton : un identifiant tient en 100 caracteres, un
    nom peut en faire 80."""
    return hashlib.blake2s(nom.casefold().encode(), digest_size=4).hexdigest()


def _cles(cle: str) -> Tuple[str, str, str]:
    jour, marche, shift = cle.split("|")
    return jour, marche, shift


def _entrees(cle: str) -> Dict[str, Dict[str, Any]]:
    """{identifiant court: sa ligne du rapport}."""
    import rapport_managers as rp
    return {_kc(n): c for n, c in rp.charger(*_cles(cle), racine=_racine())["chatteurs"].items()}


def _lignes(c: Dict[str, Any]) -> Dict[str, Any]:
    """La fiche ecrite d'ici : la premiere des trois du site."""
    import rapport_managers as rp
    return (c.get("fiches") or [rp.fiche_vide()])[0]


def manque(c: Dict[str, Any], capture_obligatoire: bool) -> List[str]:
    import rapport_managers as rp
    m = [] if all(c.get(k) for k, _ in rp.NOTES) else ["notes"]
    # une fiche deja faite sur le site compte, meme si c'est la 2e ou la 3e
    ecrites = [f for f in c.get("fiches") or [] if all(str(f.get(k) or "").strip() for k, _, _ in rp.CHAMPS)]
    if not ecrites:
        m.append("lignes")
    elif capture_obligatoire and not any(f.get("capture") for f in ecrites):
        m.append("capture")
    return m


def bilan(cle: str) -> List[Dict[str, Any]]:
    """Chaque chatteur du shift : {"nom", "did", "kc", "etat", "manque", "a_noter"}."""
    import rapport_managers as rp
    oblige, lues, res = reglages()["capture_obligatoire"], _entrees(cle), []
    for p in (etat()["shifts"].get(cle) or {}).get("equipe") or []:
        c = lues.get(_kc(p["nom"])) or {}
        e, m = rp.etat_effectif(c), manque(c, oblige)
        res.append({**p, "kc": _kc(p["nom"]), "etat": e, "manque": m,
                    "a_noter": bool(m) and e not in PAS_A_NOTER})
    return res


# ─── les messages ────────────────────────────────────────────────────────────

def _titre(cle: str) -> str:
    import absences_chatteurs as ab
    jour, marche, shift = _cles(cle)
    return f"{marche} · {ab._quand(jour, shift)}"


def _bouton(style: int, texte: str, cid: str, emoji: str = "") -> Dict[str, Any]:
    return {"type": 2, "style": style, "label": texte[:80], "custom_id": PREFIXE + cid, **({"emoji": {"name": emoji}} if emoji else {})}


def message(cle: str) -> Dict[str, Any]:
    """Le message du shift : un bouton par chatteur, aucun mode d'emploi."""
    lot = bilan(cle)
    comptes = [b for b in lot if b["etat"] not in PAS_A_NOTER]
    faits = sum(1 for b in comptes if not b["manque"])
    boutons = []
    for b in lot[:BOUTONS_MAX]:
        fait, off = not b["manque"], b["etat"] in PAS_A_NOTER
        boutons.append(_bouton(3 if fait else 2, b["nom"], f"n:{cle}:{b['kc']}",
                               "✅" if fait else "😴" if b["etat"] == "repos" else "❌" if off else "📝"))
    pied = [f"{len(lot) - BOUTONS_MAX} de plus sur le site"] if len(lot) > BOUTONS_MAX else []
    dedans = {b["kc"] for b in lot}
    a_la_main = sum(1 for k, c in _entrees(cle).items() if c.get("ajoute_par") and k not in dedans)
    if a_la_main:                                       # un remplacant ajoute sur la page du site
        pied.append(f"{a_la_main} ajouté{'s' if a_la_main > 1 else ''} sur le site")
    sans = [b["nom"] for b in lot if not b["did"]] if reglages()["chatteur_recoit"] else []
    if sans:
        pied.append("Discord pas relié : " + ", ".join(sans))
    fermes = (etat()["shifts"].get(cle) or {}).get("mp_fermes") or []
    if fermes:
        pied.append("messages privés fermés : " + ", ".join(fermes))
    return {"embeds": [{"title": f"📋 {_titre(cle)}", "description": f"**{faits}/{len(comptes)}** notés",
                        "color": VERT if faits == len(comptes) else VIOLET,
                        **({"footer": {"text": " · ".join(pied)[:2048]}} if pied else {})}],
            "components": [{"type": 1, "components": boutons[i:i + 5]} for i in range(0, len(boutons), 5)],
            "allowed_mentions": {"parse": []}}


def message_rappel(cle: str, uids: List[str]) -> Dict[str, Any]:
    reste = [b["nom"] for b in bilan(cle) if b["a_noter"]]
    if not reste:
        return {"content": f"✅ {_titre(cle)} : tout est noté.", "components": [], "allowed_mentions": {"parse": []}}
    s = "s" if len(reste) > 1 else ""
    return {"content": (" ".join(f"<@{u}>" for u in uids) + f" il reste **{len(reste)}** chatteur{s} à noter : {', '.join(reste)}").strip()[:2000],
            "components": [{"type": 1, "components": [_bouton(1, "Noter", f"s:{cle}", "📝")]}],
            "allowed_mentions": {"users": uids[:100]}}


def texte_chatteur(cle: str, f: Dict[str, Any], corrige: bool = False) -> str:
    import rapport_managers as rp
    return "\n".join([f"📋 Ton shift · {_titre(cle)}" + (" (corrigé)" if corrige else "")]
                     + [f"**{lib}** : {f.get(k)}" for k, lib, _ in rp.CHAMPS])[:2000]


def panneau(cle: str, kc: str, erreur: str = "") -> Dict[str, Any]:
    """La grille d'un chatteur, vue du seul manager qui a clique."""
    import rapport_managers as rp
    lot = bilan(cle)
    b = next(x for x in lot if x["kc"] == kc)
    c = _entrees(cle).get(kc) or {}
    f = _lignes(c)

    def t(x):
        return {"type": 10, "content": x}

    tete = [dict(rp.ETATS).get(b["etat"], ""), f"dernier message {c['dernier_msg']}" if c.get("dernier_msg") else ""]
    bloc: List[Dict[str, Any]] = [t(f"### {b['nom']}" + "".join(f"\n{x}" for x in [" · ".join(x for x in tete if x)] if x))]
    for k, lib in rp.NOTES:
        bloc += [t(f"**{lib}**"), {"type": 1, "components": [
            _bouton((4 if n < 3 else 1 if n == 3 else 3) if c.get(k) == n else 2, str(n), f"v:{cle}:{kc}:{k}{n}") for n in range(1, 6)]}]
    ecrites = [f"**{lib}** : {f[k]}" for k, lib, _ in rp.CHAMPS if f.get(k)]
    if f.get("capture"):
        ecrites.append("🖼️ Capture jointe")
    if ecrites:
        bloc.append(t("\n".join(ecrites)))
    if erreur:
        bloc.append(t(f"❌ {erreur}"))
    bas = [_bouton(2 if f.get("erreur") else 1, "Les 3 lignes", f"l:{cle}:{kc}", "✍️")]
    # le prochain APRES lui, puis on reboucle : l'ordre du message
    i = lot.index(b)
    suivant = next((x for x in lot[i + 1:] + lot[:i] if x["a_noter"]), None)
    if suivant:
        bas.append(_bouton(2, f"Suivant : {suivant['nom']}", f"n:{cle}:{suivant['kc']}", "➡️"))
    elif not b["manque"]:
        bloc.append(t("✅ Tout le shift est noté."))
    return {"flags": EPHEMERE | V2, "allowed_mentions": {"parse": []},
            "components": [{"type": 17, "accent_color": VIOLET if b["manque"] else VERT, "components": bloc + [{"type": 1, "components": bas}]}]}


def fenetre(cle: str, kc: str, nom: str) -> Dict[str, Any]:
    import rapport_managers as rp
    f = _lignes(_entrees(cle).get(kc) or {})
    cases = [{"type": 18, "label": lib, "component": {
        "type": 4, "custom_id": k, "style": 2, "required": True, "max_length": rp.TEXTE_MAX, "placeholder": aide,
        **({"value": f[k]} if f.get(k) else {})}} for k, lib, aide in rp.CHAMPS]
    exige = reglages()["capture_obligatoire"] and not f.get("capture")
    cases.append({"type": 18, "label": "Capture de la vente", "component": {
        "type": 19, "custom_id": "capture", "required": exige, "min_values": 1 if exige else 0, "max_values": 1}})
    return {"type": 9, "data": {"custom_id": f"{PREFIXE}e:{cle}:{kc}", "title": nom[:45], "components": cases}}


# ─── ecrire ──────────────────────────────────────────────────────────────────

def noter(cle: str, nom: str, critere: str, note: int, auteur: str) -> None:
    """Une note de plus. enregistrer_statut remplace TOUTE la ligne (presence,
    partage, motif, notes) : on relit et on ecrit sous le meme verrou, sinon
    noter effacait la presence posee sur le site, et deux clics rapides se
    perdaient l'un l'autre."""
    import rapport_managers as rp
    with rp._VERROU:
        c = _entrees(cle).get(_kc(nom)) or {}
        rp.enregistrer_statut(*_cles(cle), nom, c.get("etat"), c.get("partage"), c.get("pourquoi"), auteur,
                              notes={**{k: c.get(k) for k, _ in rp.NOTES}, critere: note}, racine=_racine())


def _au_chatteur(cle: str, b: Dict[str, Any]) -> None:
    """Ses trois lignes en message prive. En essai on les prepare toujours,
    pour qu'il voie ce que le chatteur recevrait ; en reel, seulement si le
    proprietaire l'a decide."""
    regl = reglages()
    if regl["reel"] and not regl["chatteur_recoit"]:
        return
    if not b["did"]:                                    # pas « messages privés fermés » : personne a qui ecrire
        dire(f"mp-{b['kc']}", f"{b['nom']} : Discord pas relié, ses 3 lignes ne partent pas")
        return
    f = _lignes(_entrees(cle).get(b["kc"]) or {})
    neuf = texte_chatteur(cle, f)
    recus = (etat()["shifts"].get(cle) or {}).get("recus") or {}
    if recus.get(b["kc"]) == neuf:                      # rouvert puis renvoye tel quel
        return
    ok, _ = _envoyer("au chatteur", b["nom"], {"content": texte_chatteur(cle, f, b["kc"] in recus), "allowed_mentions": {"parse": []}},
                     uid=b["did"])
    with _VERROU:
        d = etat()
        x = d["shifts"][cle]
        fermes = [n for n in x.get("mp_fermes") or [] if n != b["nom"]]
        if ok:
            x.setdefault("recus", {})[b["kc"]] = neuf
        x["mp_fermes"] = fermes if ok else fermes + [b["nom"]]
        _ecrire(d)


def rafraichir(cle: str) -> None:
    """Le message du shift et son rappel suivent les notes. Rien si l'affichage
    n'a pas bouge : quatre notes d'affilee feraient quatre appels pour rien."""
    import pointage_discord as pt
    if not reglages()["reel"]:
        return                                          # rien n'est affiche dans Discord
    with _VERROU_MAJ:
        d = etat()
        x = d["shifts"].get(cle) or {}
        for champ, corps in (("message", message(cle)), ("rappel", message_rappel(cle, x.get("uids") or []))):
            vu = json.dumps(corps, sort_keys=True)
            if not x.get(champ) or x[champ] == "inutile" or x.get(f"vu_{champ}") == vu:
                continue
            code, _ = pt._api("PATCH", f"/channels/{d.get('salon')}/messages/{x[champ]}", json=corps)
            if code == 200:
                _maj_shift(cle, **{f"vu_{champ}": vu})
            dire(f"maj-{champ}-{cle}", "" if code == 200 else f"{cle} : {champ} pas mis à jour ({code})")


# ─── un clic ─────────────────────────────────────────────────────────────────

def traiter(charge: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    data = charge.get("data") or {}
    cid = str(data.get("custom_id") or "")
    if charge.get("type") not in (3, 5) or not cid.startswith(PREFIXE):
        return None
    import fiches_chatteurs as fc
    import rapport_managers as rp
    import verif_discord as vd
    # la grille se remplace elle-meme ; depuis le salon elle s'ouvre en prive
    prive = bool(int((charge.get("message") or {}).get("flags") or 0) & EPHEMERE)

    def rep(t):
        return {"type": 4, "data": {"content": t, "flags": EPHEMERE}}

    def montrer(kc, erreur=""):
        return {"type": 7 if prive else 4, "data": panneau(cle, kc, erreur)}

    if not fc._autorise(charge):
        return rep("Réservé aux managers.")
    action, cle, kc, plus = (cid[len(PREFIXE):].split(":") + ["", "", ""])[:4]
    lot = bilan(cle) if cle in etat()["shifts"] else []
    if not lot:
        return rep("Ce shift n’est plus ouvert ici : remplis-le sur le site.")
    if action == "s":
        reste = next((x for x in lot if x["a_noter"]), None)
        return montrer(reste["kc"]) if reste else rep("✅ Tout est noté.")
    b = next((x for x in lot if x["kc"] == kc), None)
    if not b:
        return rep("Chatteur introuvable dans ce shift.")
    u = (charge.get("member") or {}).get("user") or {}
    auteur = "@" + str(u.get("username") or u.get("id") or "?")          # comme la page du site
    if action == "n":
        return montrer(kc)
    if action == "l" and charge["type"] == 3:
        return fenetre(cle, kc, b["nom"])
    if action == "v" and plus[:-1] in dict(rp.NOTES) and plus[-1:] in "12345":
        try:
            noter(cle, b["nom"], plus[:-1], int(plus[-1]), auteur)
        except ValueError as e:                         # une absence ancienne, sans motif
            return montrer(kc, f"{e} (sur le site)")
        vd._EN_FOND(lambda: rafraichir(cle))
        return montrer(kc)
    if action != "e" or charge["type"] != 5:
        return rep("Bouton inconnu.")
    champs: Dict[str, Any] = {}
    for c in data.get("components") or []:
        y = c.get("component") or {}
        champs[str(y.get("custom_id"))] = y.get("values") if y.get("values") is not None else y.get("value")
    if any(not str(champs.get(k) or "").strip() for k, _, _ in rp.CHAMPS):
        return montrer(kc, "Il manque une ligne.")
    try:
        # les lignes d'abord : une capture illisible ne fait pas tout retaper
        rp.enregistrer_fiche(*_cles(cle), b["nom"], 0, *(champs[k] for k, _, _ in rp.CHAMPS), auteur, racine=_racine())
    except ValueError as e:
        return montrer(kc, str(e))

    def apres():
        _au_chatteur(cle, b)
        rafraichir(cle)

    pieces = (data.get("resolved") or {}).get("attachments") or {}
    piece = next((pieces[str(i)] for i in champs.get("capture") or [] if isinstance(pieces.get(str(i)), dict)), None)
    if piece is None:
        vd._EN_FOND(apres)
        return montrer(kc)

    def avec_capture():
        erreur = ""
        try:
            if int(piece.get("size") or 0) > rp.IMAGE_MAX:
                raise ValueError("Image trop lourde : 8 Mo au plus.")
            rp.enregistrer_capture(*_cles(cle), b["nom"], 0, fc._telecharger(piece), auteur, racine=_racine())
        except ValueError as e:
            erreur = f"{e} Les 3 lignes sont gardées."
        except Exception as e:                          # noqa: BLE001
            print(f"[rapport-shift] capture : {type(e).__name__}: {e}", flush=True)
            erreur = "Capture pas reçue, renvoie-la. Les 3 lignes sont gardées."
        vd._EN_FOND(apres)
        return en_place(erreur)

    def en_place(erreur):
        # modifier une reponse n'accepte pas « ephemere » : elle l'est deja
        return {**panneau(cle, kc, erreur), "flags": V2}

    # Telecharger prend plus que les 3 s d'un clic : type 6 garde la grille en
    # place (la fenetre ne s'ouvre que depuis elle), remplacee en fond.
    fc._apres(charge, avec_capture, en_place("Capture pas reçue, renvoie-la."))
    return {"type": 6}


# ─── a l'heure ───────────────────────────────────────────────────────────────

def destinataires(marche: str, shift: str) -> List[str]:
    """Qui rappeler. Le pointage des managers d'abord, s'il sert (un seul avait
    pointe en 7 jours, le 31/12/2026) ; sinon ceux du marche qui ont le role de
    ce shift ; sinon tous ceux du marche."""
    import pointage_discord as pt
    import pointage_managers as pm
    noms, voulu = pt.roles(), pt.MARCHES[marche]["manager"]
    code, membres = pt._api("GET", f"/guilds/{pt.guilde()}/members?limit=1000")
    if code != 200 or not isinstance(membres, list):
        raise RuntimeError(f"membres illisibles ({code})")
    lot = {}
    for m in membres:
        roles = [noms.get(str(r), "").strip() for r in m.get("roles") or []]
        if voulu in {r.upper() for r in roles}:
            lot[str(m["user"]["id"])] = {pt.shift_du_role(r) for r in roles} - {None}
    poste = {u for u, p in pm.etat()["presences"].items() if p.get("statut") not in (None, "", "parti")}
    return ([u for u in lot if u in poste] or [u for u, s in lot.items() if shift in s]
            or [u for u, s in lot.items() if not s] or list(lot))


def _poser(cle: str, equipe: List[Dict[str, Any]], now: datetime) -> bool:
    import rapport_managers as rp
    jour, marche, shift = _cles(cle)
    if not reglages()["reel"]:
        # la presence automatique est deja dans le vrai rapport : on part d'une copie
        vrai, copie = rp.chemin_json(jour, marche, shift), rp.chemin_json(jour, marche, shift, _racine())
        if vrai.is_file() and not copie.exists():
            copie.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(vrai, copie)
    _maj_shift(cle, equipe=equipe)
    corps = message(cle)
    ok, mid = _envoyer("rapport", SALON, corps)
    if ok:
        _maj_shift(cle, message=mid, ts=now.timestamp(), vu_message=json.dumps(corps, sort_keys=True))
    return ok


def _rappeler(cle: str) -> str:
    if not any(b["a_noter"] for b in bilan(cle)):
        _maj_shift(cle, rappel="inutile")
        return "inutile"
    _, marche, shift = _cles(cle)
    uids = destinataires(marche, shift)
    dire(f"sans-{marche}", "" if uids else f"{marche} : aucun manager trouvé, le rappel ne mentionne personne")
    corps = message_rappel(cle, uids)
    mid = etat()["shifts"][cle]["message"]
    ok, rid = _envoyer("rappel", SALON, {**corps, "message_reference": {"message_id": mid, "fail_if_not_exists": False}})
    if ok:
        _maj_shift(cle, rappel=rid, uids=uids, vu_rappel=json.dumps(corps, sort_keys=True))
    return "rappel" if ok else "refusé"


def installer() -> None:
    """Le salon, dans POINTAGE, vu des seuls responsables. En reel seulement."""
    import fiches_chatteurs as fc
    import pointage_discord as pt
    if etat().get("salon"):
        return
    gid = pt.guilde()
    # L'etat perdu ne doit pas faire un deuxieme salon : on reprend le notre.
    c, salons = pt._api("GET", f"/guilds/{gid}/channels")
    if c != 200 or not isinstance(salons, list):
        raise RuntimeError(f"salons illisibles ({c})")
    deja = next((x for x in salons if x.get("name") == SALON), None)
    if deja:
        if not any(str(o.get("id")) == str(gid) and int(o.get("deny") or 0) & pt.VIEW for o in deja.get("permission_overwrites") or []):
            raise RuntimeError(f"{SALON} existe déjà, mais il est ouvert à tous")
        with _VERROU:
            d = etat()
            d["salon"] = str(deja["id"])
            _ecrire(d)
        return
    c, moi = pt._api("GET", "/users/@me")
    parent = pt.etat()["salons"].get("categorie")
    if not gid or c != 200 or not isinstance(moi, dict) or not parent:
        raise RuntimeError(f"serveur, bot ou catégorie introuvable ({c})")
    droits = [{"id": gid, "type": 0, "allow": "0", "deny": str(pt.VIEW)},
              {"id": str(moi["id"]), "type": 1, "allow": str(pt.VIEW | pt.SEND | pt.EMBED | pt.HISTORY), "deny": "0"}]
    for n in fc.RESPONSABLES:
        rid = pt._id_role(n)
        if not rid:
            raise RuntimeError(f"rôle {n} introuvable")
        droits.append({"id": rid, "type": 0, "allow": str(pt.VIEW | pt.HISTORY), "deny": str(pt.SEND)})
    c, s = pt._api("POST", f"/guilds/{gid}/channels", json={"name": SALON, "type": 0, "parent_id": parent, "permission_overwrites": droits})
    if c not in (200, 201) or not isinstance(s, dict):
        raise RuntimeError(f"création de {SALON} refusée ({c})")
    with _VERROU:
        d = etat()
        d["salon"] = str(s["id"])
        _ecrire(d)


def _equipe(cle: str, attendus: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ceux a noter, sous le nom que le rapport range (sinon sa ligne ne se
    retrouve pas). Deux lignes du meme nom n'ont qu'une ligne dans le rapport :
    un seul bouton, car Discord refuse TOUT le message si deux boutons ont le
    meme identifiant. Une ligne sans vrai nom ne bloque pas les autres."""
    import rapport_managers as rp
    lot, mal = {}, []
    for a in attendus:
        if a.get("repos"):
            continue
        try:
            nom = rp.nettoyer_nom(a.get("nom"))
        except ValueError as e:
            mal.append(str(e))
            continue
        did = str(a.get("did") or "")
        if _kc(nom) in lot:
            mal.append(f"{nom} est deux fois au planning, un seul bouton")
            lot[_kc(nom)]["did"] = lot[_kc(nom)]["did"] or did
        else:
            lot[_kc(nom)] = {"nom": nom, "did": did}
    dire(f"equipe-{cle}", f"{cle} : " + " ; ".join(mal) if mal else "")
    return list(lot.values())


def un_tour(maintenant: Optional[datetime] = None) -> Dict[str, str]:
    """Appele toutes les 5 minutes. L'equipe vient de suivi_shifts : le
    planning, fige a la fin du shift, deja sans doublon."""
    import pointage_discord as pt
    import suivi_shifts as sv
    now, fait = pt._maintenant(maintenant), {}
    if reglages()["reel"]:
        try:
            installer()
            dire("installation", "")
        except Exception as e:                          # noqa: BLE001
            dire("installation", f"installation : {type(e).__name__}: {e}")
            return fait
    suivis, miens = sv.etat()["shifts"], etat()["shifts"]
    for cle in {**suivis, **miens}:
        try:                                            # une cle abimee n'arrete pas les autres shifts
            jour, _marche, shift = _cles(cle)
            x, fin = miens.get(cle) or {}, pt.bornes(jour, shift)[1]
            if not x.get("message"):
                if not fin <= now < fin + timedelta(days=1):
                    continue
                equipe = _equipe(cle, (suivis.get(cle) or {}).get("attendus") or [])
                if not equipe:
                    dire(f"vide-{cle}", f"{cle} : personne au planning, rien à noter")
                    continue
                if now >= fin + timedelta(hours=RATTRAPAGE_H):
                    dire(f"tard-{cle}", f"{cle} : fini depuis plus de {RATTRAPAGE_H} h, pas posté")
                    continue
                fait[cle] = "posé" if _poser(cle, equipe, now) else "refusé"
            elif now.timestamp() - x["ts"] < (RATTRAPAGE_H + 1) * 3600:
                if not x.get("rappel") and now.timestamp() - x["ts"] >= RAPPEL_MIN * 60:
                    fait[cle] = _rappeler(cle)
                rafraichir(cle)                         # ce qui a ete rempli sur le site entre-temps
            dire(cle, "")
        except Exception as e:                          # noqa: BLE001
            fait[cle] = "erreur"
            dire(cle, f"{cle} : {type(e).__name__}: {e}")
    limite = (now.date() - timedelta(days=GARDE_JOURS)).isoformat()
    if any(k[:10] < limite for k in miens):
        with _VERROU:
            d = etat()
            d["shifts"] = {k: v for k, v in d["shifts"].items() if k[:10] >= limite}
            _ecrire(d)
    return fait
