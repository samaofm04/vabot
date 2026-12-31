# -*- coding: utf-8 -*-
"""trous_shift.py — une model sans chatteur sur un shift : le dire avant, et pendant.

Quand personne n'est au planning sur une model, alertes_fans ne lit meme pas
ses fans (`lire(...) if equipe else []`) : le cas le plus grave etait le seul
qui ne disait rien. Deux messages, aux managers du marche :

- LA VEILLE, a partir de HEURE_VEILLE : les trous de demain. Un trou qui
  apparait apres coup (absence validee a midi pour ce soir) est dit aussi,
  tant que le shift n'a pas commence.
- PENDANT LE SHIFT, une seule fois par model : personne au planning, ou bien
  des chatteurs prevus dont AUCUN n'est la. Ce deuxieme cas ne se voit que dans
  la presence MyPuls, deja relevee toutes les 5 min dans le rapport des managers.

Qui est sur un shift ne se decide PAS ici : `lire_equipe` est la lecture du
site (_rm_chatteurs, celle des alertes fans et du rapport). Quelle model il
travaille : alertes_fans.travaille. Les models suivies : alertes_fans.SUIVIES.

PAS DE SIGNAL = PAS D'ALERTE. Un planning vide toute la journee est un planning
mal lu ; un chatteur non relie a MyPuls n'est pas un absent. Ce qui n'a pas pu
etre juge est garde dans « dernier » (etat) et montre par la commande ci-dessous.

MODE ESSAI par defaut, et quand data/trous_shift.json manque : le message est
prepare et ecrit dans le journal, rien ne part. Voir le journal :
    python3 trous_shift.py
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

DATA = Path(__file__).resolve().parent / "data"
REGLAGES = DATA / "trous_shift.json"            # ce que le proprietaire regle
ETAT = DATA / "trous_shift_etat.json"           # ce qui a ete dit, et le journal
#: « veille » et « pendant » se coupent separement : dans le Watchdog il a choisi
#: qu'une model sans personne ne sonne pas chez le manager pendant le shift.
DEFAUT = {"mode": "essai", "veille": True, "pendant": True, "heure_veille": 18, "attente_min": 30, "salons": {}}
PAS_S = 300                                     # la presence n'est relevee que toutes les 5 min
FIN_UTILE_MIN = 30                              # a la derniere demi-heure, il n'y a plus personne a trouver
FRAIS_MIN = 20                                  # au-dela, « pas encore de message » date d'une MyPuls en panne
JOURNAL_MAX, GARDE_JOURS = 300, 15
RAISONS_MAX = 2                                 # neuf repos par ligne depassaient les 2000 signes de Discord

_DIT: Dict[str, str] = {}
_DERNIER = {"ts": 0.0}
Lire = Callable[[str, str, str], List[Dict[str, Any]]]


def dire(cle: str, texte: str) -> None:
    """Une panne se dit une fois, pas toutes les 5 minutes."""
    if _DIT.get(cle, "") != texte:
        _DIT[cle] = texte
        if texte:
            print(f"[trous-shift] {texte}", flush=True)


def reglages() -> Dict[str, Any]:
    d = safe_json.load_reglages(REGLAGES)       # le mode : jamais de la copie .prev
    r = {**DEFAUT, **{k: v for k, v in (d if isinstance(d, dict) else {}).items() if k in DEFAUT}}
    # Tout ce qui n'est pas exactement « reel » reste un essai : une faute de
    # frappe ne doit pas faire partir des messages.
    dire("mode", "" if r["mode"] in ("reel", "essai") else
         f"mode {r['mode']!r} inconnu dans {REGLAGES.name} (essai ou reel) : pris pour essai")
    r["mode"] = "reel" if r["mode"] == "reel" else "essai"
    # « 18h » au lieu de 18 arretait tout le passage
    faux = []
    for k, haut in (("heure_veille", 23), ("attente_min", 300)):
        if not isinstance(r[k], int) or isinstance(r[k], bool) or not 0 <= r[k] <= haut:
            faux.append(k)
            r[k] = DEFAUT[k]
    for k in ("veille", "pendant"):
        if not isinstance(r[k], bool):
            faux.append(k)
            r[k] = DEFAUT[k]
    if not isinstance(r["salons"], dict):
        faux.append("salons")
        r["salons"] = {}
    dire("reglages", f"{REGLAGES.name} : {', '.join(faux)} mal écrit, valeur d'origine gardée" if faux else "")
    return r


def etat() -> Dict[str, Any]:
    d = safe_json.load(str(ETAT), default=None)
    d = d if isinstance(d, dict) else {}
    for k, vide in (("dits", {}), ("journal", [])):
        if not isinstance(d.get(k), type(vide)):
            d[k] = vide
    return d


# ─── les trous ───────────────────────────────────────────────────────────────

def models(marche: str) -> List[Tuple[int, str]]:
    """[(compte, « Alicia »)] des models suivies de ce marche."""
    import alertes_fans as af
    return [(cid, lib.rsplit(" ", 1)[0]) for cid, lib in af.SUIVIES.items() if lib.rsplit(" ", 1)[-1] == marche]


def journee(lire_equipe: Lire, marche: str, jour: str) -> Dict[str, List[Dict[str, Any]]]:
    """{shift: equipe, repos compris}. Leve si le planning est vide toute la
    journee : c'est une lecture ratee, pas vingt-quatre heures sans personne."""
    import rapport_managers as rp
    r = {s: list(lire_equipe(marche, jour, s) or []) for s in rp.SHIFTS}
    if not any(r.values()):
        raise RuntimeError(f"planning {marche} vide le {jour}")
    return r


def couverture(marche: str, jour: str, shift: str, equipe: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Par model suivie : {cid, model, prevus: [noms], retires: [(nom, raison)]}.
    Un trou = aucun prevu."""
    import absences_chatteurs as ab
    import alertes_fans as af
    demandes = ab.du_shift(jour, marche, shift)
    res = []
    for cid, model in models(marche):
        prevus, retires = [], []
        for c in equipe:
            if not af.travaille(c.get("modele"), model, marche):
                continue
            nom = str(c.get("nom") or "?")
            x = demandes.get(str(c.get("did") or "-")) or {}
            if c.get("repos"):
                retires.append((nom, "en repos"))
            elif x.get("statut") == "ok" and x.get("type") == "absent":
                retires.append((nom, "absence validée"))
            elif nom not in prevus:
                prevus.append(nom)
        res.append({"cid": cid, "model": model, "prevus": prevus, "retires": retires})
    return res


def a_verifier(marche: str, jour: str, shift: str, equipe: List[Dict[str, Any]]) -> List[str]:
    """Ce que couverture() ne peut pas voir, en clair : une model ecrite d'une
    facon inconnue ne couvre personne, et une absence validee ne se retire que
    si la ligne du planning est reliee a son Discord."""
    import absences_chatteurs as ab
    import alertes_fans as af
    import chatting
    ou = f"{marche} {jour} {_heures(shift)}"
    connues = chatting.MODELES_OF if marche == "OF" else chatting.MODELES_MYM
    res = [f"{ou} : model « {c['modele']} » inconnue pour {c.get('nom') or '?'}" for c in equipe
           if c.get("modele") and not any(af.travaille(c["modele"], m, marche) for m in connues)]
    sans = [str(c.get("nom") or "?") for c in equipe if not c.get("did") and not c.get("repos")]
    dids = {str(c.get("did")) for c in equipe if c.get("did")}
    for uid, x in ab.du_shift(jour, marche, shift).items():
        if sans and uid not in dids and x.get("statut") == "ok" and x.get("type") == "absent":
            res.append(f"{ou} : absence validée d'un chatteur introuvable au planning, "
                       f"lignes sans Discord : {', '.join(sans)}")
    return res


def presence(entree: Optional[Dict[str, Any]], maintenant: datetime) -> str:
    """« la », « absent », « attendu » (rien ecrit pour l'instant) ou « ? »."""
    e = entree or {}
    if e.get("etat"):                           # le choix du manager passe devant, comme partout
        return "absent" if str(e["etat"]).startswith(("absent", "repos")) else "la"
    auto = str(e.get("etat_auto") or "")
    if auto and e.get("dernier_msg"):           # donne absent a mi-shift, puis arrive : il est la
        return "la"
    if auto.startswith("absent"):
        return "absent"
    if auto.startswith("retard") and not e.get("auto_final"):
        try:
            age = maintenant - datetime.fromisoformat(str(e.get("auto_maj")))
        except (TypeError, ValueError):
            return "?"
        return "attendu" if age <= timedelta(minutes=FRAIS_MIN) else "?"
    return "la" if auto else "?"


# ─── les textes ──────────────────────────────────────────────────────────────

def _heures(shift: str) -> str:
    a, b = shift.split("-")
    return f"{int(a):02d}h-{int(b):02d}h"


def _nom(t: Any) -> str:
    import absences_chatteurs as ab
    return ab._propre(t, 40)


def _raisons(retires: List[Tuple[str, str]]) -> str:
    reste = len(retires) - RAISONS_MAX
    return (", ".join(f"{_nom(a)} {b}" for a, b in retires[:RAISONS_MAX])
            + (f" et {reste} autre{'s' if reste > 1 else ''}" if reste > 0 else "")) or "personne au planning"


def texte_avant(marche: str, jour: str, trous: List[Dict[str, Any]], maintenant: datetime) -> str:
    import suivi_shifts as sv
    j = datetime.fromisoformat(jour)
    quand = "Aujourd’hui" if jour == maintenant.date().isoformat() else "Demain"
    n = len(trous)
    lignes = [f"🕳️ **{marche} · {quand} {sv.JOURS[j.weekday()]} {j:%d/%m}** : "
              f"{n} shift{'s' if n > 1 else ''} sans chatteur"]
    for t in trous:
        lignes.append(f"• {_heures(t['shift'])} · **{t['model']}** : {_raisons(t['retires'])}")
    return "\n".join(lignes)


def texte_pendant(marche: str, shift: str, trous: List[Dict[str, Any]]) -> str:
    debut = f"{int(shift.split('-')[0]):02d}h"
    lignes = [f"🚨 **{marche} · {_heures(shift)}, en ce moment** : personne sur "
              + ", ".join(f"**{t['model']}**" for t in trous)]
    for t in trous:
        if t["prevus"]:
            qui = ", ".join(f"{_nom(n)} " + ("absent" if t["etats"][n] == "absent" else f"n’a rien écrit depuis {debut}")
                            for n in t["prevus"])
        else:
            qui = _raisons(t["retires"])
        f = t.get("fans")
        lignes.append(f"• **{t['model']}** : {qui}" + (
            f" · {f} fan{'s' if f > 1 else ''} attend{'ent' if f > 1 else ''} une réponse" if f else ""))
    return "\n".join(lignes)


# ─── preparer, envoyer ───────────────────────────────────────────────────────

def _envoyer(marche: str, texte: str, r: Dict[str, Any], api) -> str:
    """Le vrai envoi, seulement en mode « reel ». "" si c'est parti, sinon l'erreur."""
    import pointage_discord as pt
    # suivi-of / suivi-mym : deja lu par les managers du marche et eux seuls
    salon = str((r["salons"] or {}).get(marche) or pt.etat()["salons"].get(f"suivi_{marche}") or "")
    role = pt._id_role(pt.MARCHES[marche]["manager"])
    if not salon or not role:
        return "salon ou rôle introuvable"
    code, _ = (api or pt._api)("POST", f"/channels/{salon}/messages", json={
        "content": f"<@&{role}>\n{texte}"[:1900], "allowed_mentions": {"parse": [], "roles": [role]}})
    return "" if code in (200, 201) else f"Discord refuse ({code})"


def _passer(genre: str, marche: str, cles: List[str], texte: str, r: Dict[str, Any],
            maintenant: datetime, api) -> bool:
    import pointage_discord as pt
    avant = etat()
    limite = (maintenant.date() - timedelta(days=GARDE_JOURS)).isoformat()
    dits = {k: v for k, v in avant["dits"].items() if str(v)[:10] >= limite}
    dits.update({c: maintenant.isoformat(timespec="minutes") for c in cles})
    ligne = {"quand": maintenant.isoformat(timespec="minutes"), "mode": r["mode"], "genre": genre,
             "destinataire": f"rôle {pt.MARCHES[marche]['manager']}", "texte": texte, "envoye": r["mode"] == "reel"}
    # Note AVANT d'envoyer : si le disque refuse l'ecriture, un envoi non note
    # repartirait toutes les 5 minutes.
    if not safe_json.write(str(ETAT), {**avant, "dits": dits, "journal": (avant["journal"] + [ligne])[-JOURNAL_MAX:]}):
        dire(f"envoi{marche}", "journal impossible à écrire : rien n'est envoyé")
        return False
    erreur = ""
    if r["mode"] == "reel":
        try:
            erreur = _envoyer(marche, texte, r, api)
        except Exception as e:                          # noqa: BLE001
            erreur = f"{type(e).__name__}: {e}"
    dire(f"envoi{marche}", f"{marche} : {erreur}" if erreur else "")
    if erreur:
        safe_json.write(str(ETAT), avant)               # pas parti : retente au passage suivant
        return False
    return True


# ─── un passage ──────────────────────────────────────────────────────────────

def un_tour(lire_equipe: Lire, maintenant: Optional[datetime] = None, api=None,
            lire_fans: Optional[Callable[[int, datetime], List[Any]]] = None) -> Dict[str, Any]:
    """lire_equipe("MYM", jour, "8-14") -> [{nom, modele, did, repos?}]."""
    import pointage_discord as pt
    import rapport_managers as rp
    now = pt._maintenant(maintenant)
    r = reglages()
    bilan: Dict[str, Any] = {"mode": r["mode"], "avant": 0, "pendant": 0, "non_verifiables": 0, "erreurs": [], "a_savoir": []}
    auj, demain = now.date().isoformat(), (now.date() + timedelta(days=1)).isoformat()
    jour_c, shift_c = rp.shift_courant(now)
    lus: Dict[Tuple[str, str], Dict[str, List[Dict[str, Any]]]] = {}

    def equipes(marche, jour):
        if (marche, jour) not in lus:
            lus[(marche, jour)] = journee(lire_equipe, marche, jour)
        return lus[(marche, jour)]

    def cle(genre, marche, jour, shift, cid):
        # le mode est dans la cle : ce qui a ete « dit » en essai n'est parti
        # chez personne, le passage en reel doit le redire
        return f"{r['mode']}|{genre}|{jour}|{marche}|{shift}|{cid}"

    for marche in rp.MARCHES:
        # 1. avant : le reste d'aujourd'hui, et demain a partir du soir
        for jour in [auj] + ([demain] if now.hour >= int(r["heure_veille"]) else []):
            if not r["veille"]:
                break
            try:
                dits, trous = etat()["dits"], []
                for shift, equipe in equipes(marche, jour).items():
                    if pt.bornes(jour, shift)[0] <= now:
                        continue
                    bilan["a_savoir"] += a_verifier(marche, jour, shift, equipe)
                    trous += [{**t, "shift": shift} for t in couverture(marche, jour, shift, equipe)
                              if not t["prevus"] and cle("avant", marche, jour, shift, t["cid"]) not in dits]
                if trous and _passer("avant", marche, [cle("avant", marche, jour, t["shift"], t["cid"]) for t in trous],
                                     texte_avant(marche, jour, trous, now), r, now, api):
                    bilan["avant"] += len(trous)
            except Exception as e:                      # noqa: BLE001
                bilan["erreurs"].append(f"{marche} {jour} : {e}")

        # 2. pendant : le shift en cours
        debut, fin = pt.bornes(jour_c, shift_c)
        if not r["pendant"] or now >= fin - timedelta(minutes=FIN_UTILE_MIN):
            continue
        try:
            dits, trous = etat()["dits"], []
            rapport = rp.charger(jour_c, marche, shift_c).get("chatteurs") or {}
            equipe = equipes(marche, jour_c)[shift_c]
            bilan["a_savoir"] += a_verifier(marche, jour_c, shift_c, equipe)
            for t in couverture(marche, jour_c, shift_c, equipe):
                if cle("pendant", marche, jour_c, shift_c, t["cid"]) in dits:
                    continue
                t["etats"] = {n: presence(rapport.get(rp._cle_chatteur(rapport, rp.nettoyer_nom(n))), now) for n in t["prevus"]}
                if t["prevus"]:
                    # la presence se juge un peu apres le debut : un retard de
                    # dix minutes n'est pas une model abandonnee
                    if now < debut + timedelta(minutes=int(r["attente_min"])) or "la" in t["etats"].values():
                        continue
                    if "?" in t["etats"].values():
                        bilan["non_verifiables"] += 1
                        bilan["a_savoir"].append(f"{marche} {jour_c} {_heures(shift_c)} · {t['model']} : présence inconnue de "
                                                 + ", ".join(n for n, e in t["etats"].items() if e == "?"))
                        continue
                trous.append(t)
            if not trous:
                continue
            for t in trous:
                try:
                    import alertes_fans as af
                    t["fans"] = len((lire_fans or af.en_attente)(t["cid"], now))
                except Exception as e:                  # noqa: BLE001
                    dire(f"fans{t['cid']}", f"fans de {t['model']} illisibles : {type(e).__name__}: {e}")
            if _passer("pendant", marche, [cle("pendant", marche, jour_c, shift_c, t["cid"]) for t in trous],
                       texte_pendant(marche, shift_c, trous), r, now, api):
                bilan["pendant"] += len(trous)
        except Exception as e:                          # noqa: BLE001
            bilan["erreurs"].append(f"{marche} {jour_c} {shift_c} : {e}")
    dire("tour", " ; ".join(bilan["erreurs"]))
    dire("a_savoir", " ; ".join(bilan["a_savoir"]))
    d = etat()
    dernier = {k: bilan[k] for k in ("erreurs", "a_savoir")}
    if {k: (d.get("dernier") or {}).get(k) for k in dernier} != dernier:
        safe_json.write(str(ETAT), {**d, "dernier": {"depuis": now.isoformat(timespec="minutes"), **dernier}})
    return bilan


def tour_du_site(lire_equipe: Lire) -> None:
    """Appele chaque minute par suivi_shifts, qui recoit deja la bonne lecture
    du planning. Ne leve jamais : le suivi ne doit pas s'arreter pour ca."""
    if time.time() - _DERNIER["ts"] < PAS_S:
        return
    _DERNIER["ts"] = time.time()
    try:
        un_tour(lire_equipe)
        dire("passage", "")
    except Exception as e:                              # noqa: BLE001
        dire("passage", f"passage en erreur : {type(e).__name__}: {e}")


if __name__ == "__main__":
    print(f"Mode : {reglages()['mode']}")
    for t in [t for k in ("erreurs", "a_savoir") for t in (etat().get("dernier") or {}).get(k) or []]:
        print(f"Pas pu être jugé : {t}")
    for x in etat()["journal"][-20:]:
        print(f"\n{x['quand']} · {x['destinataire']} · {'envoyé' if x['envoye'] else 'préparé, pas envoyé'}\n{x['texte']}")
