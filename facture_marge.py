"""facture_marge.py — « Par model » dans la Facture : ce que chaque compte laisse.

Idée du 31/12/2026, en ESSAI : la Facture savait le revenu de chaque compte et
le % versé à chaque model, mais ne totalisait que par mois et par marché.
Personne ne pouvait dire quelle model rapporte vraiment.

Tout part du résultat de facture_web.compute_state : aucun revenu ni aucune
dépense n'est recalculé ici. Deux calculs du même mois finiraient par donner
deux chiffres, et le tableau doit retomber au centime sur le bénéfice affiché
juste au-dessus.

Ce qui est rattaché à un compte :
- une dépense en % de revenus (paie de la model, chatting, frais de
  virement…), au prorata du revenu de chacune de ses bases ;
- une dépense que le propriétaire a rattachée lui-même, une fois (les frais
  CRM, une model payée au fixe).
Le Marketing ne l'est JAMAIS : la paie des VA TRUST ne se rattache à aucun
compte, en répartir une partie seulement ferait des marges incomparables. Tout
le reste s'affiche dans « Non réparti ».

data/facture_marge.json : {"mode": "essai"|"reel", "choix": {...}}.
Essai (défaut, et si le fichier manque) : visible par le propriétaire seul.
Réel : par les accès complets. data/facture.json n'est jamais écrit d'ici.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path

import safe_json

FICHIER = Path("data") / "facture_marge.json"
BOT_DIR = Path(__file__).parent.resolve()
_LOCK = threading.Lock()

PLATEFORMES = {"rev_of": "OnlyFans", "rev_mym": "MYM"}
# Colonne du tableau où tombe chaque catégorie de dépense rattachée
COLONNES = {"model": "model", "chatter": "chatting"}
_CLE = re.compile(r"^(crm|ligne):.{1,160}$")
_CIBLE = re.compile(r"^(mp:\d{1,12}|rev:.{1,160})$")


# ---------- réglages ----------
def _reglages() -> dict:
    """LÈVE si le fichier existe mais n'est pas lisible : servir un vide à
    l'enregistrement effacerait tous les rattachements déjà faits."""
    if not FICHIER.exists():
        return {"mode": "essai", "choix": {}}
    # les choix reviennent de la copie .prev si le fichier est abîmé, jamais le mode
    d = safe_json.load_reglages(FICHIER)
    if not isinstance(d, dict):
        raise ValueError("facture_marge.json n'est pas un objet")
    choix = d.get("choix", {})
    if not isinstance(choix, dict):     # même raison : ne pas repartir de zéro
        raise ValueError("facture_marge.json : « choix » n'est pas un objet")
    return {"mode": "reel" if d.get("mode") == "reel" else "essai", "choix": choix}


def rattacher(nouveaux: dict) -> int:
    """Enregistre {clé de dépense: clé de compte}. "" = laisser en non réparti."""
    propres = {}
    for k, v in (nouveaux or {}).items():
        k, v = str(k), str(v or "")
        if not _CLE.match(k) or (v and not _CIBLE.match(v)):
            raise ValueError(f"rattachement invalide : {k[:60]}")
        propres[k] = v
    if not propres:
        raise ValueError("rien à rattacher")
    with _LOCK:
        r = _reglages()
        r["choix"].update(propres)
        if not safe_json.write(FICHIER, r):
            raise OSError("écriture refusée")
    return len(propres)


# ---------- clés stables ----------
def _net(x) -> str:
    return " ".join(str(x or "").split())


def _cle_compte(l: dict) -> str:
    """L'ID MyPuls du compte, pas l'id de la ligne : celui-ci change à chaque
    report de mois (_carry_lines), un rattachement ne tiendrait qu'un mois."""
    cid = int(l.get("mypuls_creator_id") or 0)
    return f"mp:{cid}" if cid else f"rev:{l.get('cat')}|{_net(l.get('label'))}"


def _cle_depense(l: dict) -> str:
    if l.get("crm_compte"):
        return f"crm:{_net(l['crm_compte'])}"
    return f"ligne:{l.get('cat')}|{_net(l.get('label'))}"


# ---------- calcul ----------
def _cents(x) -> int:
    return int(round(float(x or 0) * 100))


def _partager(total: int, poids: list) -> list:
    """`total` centimes au prorata de `poids`. La dernière part non nulle prend
    l'arrondi : sans ça la somme des comptes ratait le bénéfice d'un centime."""
    somme = sum(poids)
    if not somme:
        return []
    parts = [int(round(total * p / somme)) for p in poids]
    der = max(i for i, p in enumerate(poids) if p)
    parts[der] += total - sum(parts)
    return parts


def _bases(l: dict, revenus: list) -> list:
    """Les lignes de revenu dont cette dépense est un % (mêmes règles que
    facture_web._line_usd : une base absente du mois ne compte pas)."""
    if (l.get("form") or "fixed") != "pct":
        return []
    po = l.get("pct_of") or "rev_total"
    if po == "rev_total":
        return list(revenus)
    if po in PLATEFORMES:
        return [r for r in revenus if r.get("cat") == po]
    par_id = {r.get("id"): r for r in revenus if r.get("id")}
    ids = po[6:].split(",") if po.startswith("lines:") else [po[5:]]
    return [par_id[i] for i in ids if i in par_id]


def _pct(x) -> str:
    return f"{float(x or 0):g}".replace(".", ",") + " %"


def calculer(st: dict, choix: dict | None = None) -> dict:
    """Le tableau « Par model » d'un mois, depuis l'état de la Facture."""
    choix = choix or {}
    lignes = st.get("lines") or []
    revenus = [l for l in lignes if l.get("type") == "rev"]
    comptes: dict = {}
    for l in revenus:
        c = comptes.setdefault(_cle_compte(l), {
            "nom": _net(l.get("label")) or "revenu", "cat": l.get("cat"),
            "plateforme": PLATEFORMES.get(l.get("cat"), ""),
            "revenu": 0, "model": 0, "chatting": 0, "autres": 0,
            "_n": 0, "_paies": [], "_illisible": False, "_noms": set()})
        # une ligne rangée hors OF / MYM (cas d'Amelia, voir plus bas) ne doit
        # pas donner son nom au compte quand la vraie arrive après elle
        if not c["plateforme"] and l.get("cat") in PLATEFORMES:
            c.update(nom=_net(l.get("label")) or c["nom"], cat=l["cat"],
                     plateforme=PLATEFORMES[l["cat"]])
        c["revenu"] += _cents(l.get("usd"))
        c["_n"] += 1 if _cents(l.get("usd")) else 0
        c["_illisible"] |= bool((l.get("mp_src") or {}).get("error"))
        if l.get("mypuls_model") and l.get("cat") in PLATEFORMES:
            c["_noms"].add(f"{_net(l['mypuls_model'])} · {PLATEFORMES[l['cat']]}")

    # Nom MyPuls EXACT + plateforme, porté par un seul compte : proposé à
    # l'écran, jamais appliqué tout seul (son libellé n'a pas d'identifiant).
    noms: dict = {}
    for cle, c in comptes.items():
        for n in c["_noms"]:
            noms.setdefault(n, []).append(cle)

    marketing, reste = 0, []
    a_part = {"depenses": 0}
    rattaches = []
    for l in lignes:
        if l.get("type") == "rev":
            continue
        usd = _cents(l.get("usd"))
        a_part["depenses"] += usd
        if l.get("cat") == "va":
            marketing += usd
            continue
        col = COLONNES.get(l.get("cat"), "autres")
        bases = _bases(l, revenus)
        if bases and not usd:
            continue                    # base à 0 $ ce mois-ci : rien à répartir
        parts = _partager(usd, [_cents(b.get("usd")) for b in bases])
        if parts:
            for b, p in zip(bases, parts):
                comptes[_cle_compte(b)][col] += p
            if col == "model" and usd and len(bases) == 1:
                comptes[_cle_compte(bases[0])]["_paies"].append(_pct(l.get("pct")))
            continue
        x = {"cle": _cle_depense(l), "nom": _net(l.get("crm_compte") or l.get("label")),
             "cat": l.get("cat"), "crm": bool(l.get("crm_compte")), "usd": usd / 100}
        cible = choix.get(x["cle"])
        if (l.get("form") or "") == "pct":
            # un % suit sa base : si elle ne répond plus, c'est la base qu'il
            # faut réparer (badge rouge de la Facture), pas la ligne à déplacer
            x["fige"] = True
        elif cible and cible in comptes:
            comptes[cible][col] += usd
            if col == "model" and usd:
                comptes[cible]["_paies"].append("fixe")
            rattaches.append(dict(x, cible=cible))
            continue
        elif cible:
            x["absent"] = True          # rattachée à un compte sans ligne ce mois
        elif cible is None:
            c = noms.get(x["nom"]) or []
            if x["crm"] and len(c) == 1:
                x["propose"] = c[0]
        reste.append(x)

    rangs, vides = [], []
    for cle, c in comptes.items():
        couts = c["model"] + c["chatting"] + c["autres"]
        if not c["revenu"] and not couts and not c["_illisible"]:
            vides.append(c["nom"])       # nommés sous le tableau, jamais tus
            continue
        alertes = []
        # Vu dans la vraie Facture : de juillet à novembre, « Paye amelia.mrn »
        # était une ligne de REVENU sur le même compte MyPuls que « OF Amelia ».
        # Seulement par ID MyPuls : deux « Virement » du même nom sont deux virements.
        if c["_n"] > 1 and cle.startswith("mp:"):
            alertes.append(f"revenu compté {c['_n']} fois")
        if len(c["_paies"]) > 1:
            alertes.append(f"{len(c['_paies'])} paies model : " + " + ".join(c["_paies"]))
        if c["_illisible"]:
            alertes.append("revenu mal lu chez MyPuls")
        marge = c["revenu"] - couts
        rangs.append({
            "cle": cle, "nom": c["nom"], "plateforme": c["plateforme"],
            "revenu": c["revenu"] / 100, "model": c["model"] / 100,
            "chatting": c["chatting"] / 100, "autres": c["autres"] / 100,
            "marge": marge / 100,
            "pct": round(100 * marge / c["revenu"]) if c["revenu"] > 0 else None,
            # un « Autre revenu » n'a pas de model à payer
            "sans_paie": bool(c["plateforme"] and c["revenu"] and not c["model"]),
            "alertes": alertes})
    rangs.sort(key=lambda r: (-r["marge"], r["nom"]))
    reste.sort(key=lambda x: (-x["usd"], x["nom"]))

    t = {k: sum(_cents(r[k]) for r in rangs)
         for k in ("revenu", "model", "chatting", "autres", "marge")}
    non_reparti = sum(_cents(x["usd"]) for x in reste)
    net = t["marge"] - marketing - non_reparti
    # La Facture additionne les revenus fixes en EUR sans les arrondir, ici
    # chaque ligne l'est : jusqu'à un centime par revenu d'écart qui n'est pas
    # une erreur. Sans cette marge, le cadre affichait une alerte pour rien.
    ecart = net - _cents((st.get("totals") or {}).get("net"))
    if abs(ecart) <= len(revenus):
        ecart = 0
    return {
        "comptes": rangs, "vides": sorted(vides),
        "total": dict({k: v / 100 for k, v in t.items()},
                      pct=round(100 * t["marge"] / t["revenu"]) if t["revenu"] > 0 else None),
        "marketing": marketing / 100,
        "non_reparti": non_reparti / 100, "reste": reste,
        "rattaches": sorted(rattaches, key=lambda x: x["nom"]),
        "net": net / 100,
        # preuve affichée si elle casse : le tableau retombe sur la Facture
        "ecart": ecart / 100,
        "cibles": [{"cle": k, "nom": c["nom"], "plateforme": c["plateforme"]}
                   for k, c in sorted(comptes.items(), key=lambda kc: kc[1]["nom"].lower())],
    }


# ---------- accès ----------
def _proprietaire() -> bool:
    """La règle du site (web_upload._est_proprietaire), pas une copie du nom.
    Module absent : personne, le doute ne montre pas les marges."""
    w = sys.modules.get("web_upload")
    f = getattr(w, "_est_proprietaire", None)
    return bool(f and f())


def _acces_complet() -> bool:
    """/facture/ est lisible par un rôle restreint à qui on a donné l'onglet :
    en réel, la marge reste aux accès complets."""
    w = sys.modules.get("web_upload")
    if w is None:
        return False
    from flask import session
    try:
        u = w._load_web_users().get(str(session.get("username") or "").lower())
        role = str((u or {}).get("role") or session.get("role") or "").lower()
        return w._role_allowed_tabs(role) is None
    except Exception:                                        # noqa: BLE001
        return False


def visible(mode: str) -> bool:
    return _proprietaire() or (mode == "reel" and _acces_complet())


def joindre(st: dict) -> dict:
    """Ajoute « marge » à l'état envoyé à la page. Une panne ici ne doit jamais
    emporter la Facture : elle se dit dans le cadre."""
    try:
        r = _reglages()
        if visible(r["mode"]):
            st["marge"] = dict(calculer(st, r["choix"]), mode=r["mode"])
    except Exception as e:                                   # noqa: BLE001
        print(f"[facture] marge par model : {type(e).__name__}: {e}", flush=True)
        if _proprietaire():
            st["marge"] = {"erreur": f"{type(e).__name__}: {str(e)[:120]}"}
    return st


def register(app, is_auth):
    from flask import jsonify, request, send_file

    @app.route("/facture/marge.js")
    def facture_marge_js():
        if not is_auth():
            return "", 401
        return send_file(str(BOT_DIR / "facture_marge.js"), mimetype="text/javascript",
                         conditional=True)

    # Sous /facture/ : déjà réservé aux accès complets par _ADMIN_ONLY_WRITE,
    # donc rien à ajouter à _RESTRICTED_WRITE_ALLOW.
    @app.route("/facture/marge/rattacher", methods=["POST"])
    def facture_marge_rattacher():
        if not is_auth():
            return jsonify({"ok": False, "error": "unauth"}), 401
        try:
            if not visible(_reglages()["mode"]):
                return jsonify({"ok": False, "error": "forbidden"}), 403
            choix = json.loads(request.form.get("choix") or "{}")
            if not isinstance(choix, dict):
                raise ValueError("rattachement invalide")
            return jsonify({"ok": True, "n": rattacher(choix)})
        except Exception as e:                               # noqa: BLE001
            return jsonify({"ok": False, "error": str(e)[:160]}), 400
