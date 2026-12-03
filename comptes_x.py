"""comptes_x.py — « 🐦 Tes comptes » : les comptes Twitter (X) des VA.

Propriétaire, 03/12/2026, devant le menu d'un VA de POLE TWITTER FR : « un
bouton […] pour que les VA puissent mettre directement leur lien, un peu
comme pour Instagram, mais pour Twitter », « exactement le plagiat de
l'autre », et « dès qu'un VA rajoute des comptes, je puisse le voir sur
Virtual Assistant » de Twitter Analytics ; marché FR = POLE TWITTER FR,
marché US = le pôle US, « mais pas pour l'instant pour les US ».

- La page du VA est la copie de celle d'Instagram (va_portal) : ajouter un
  compte en détail ou plusieurs pseudos, modifier, retirer. Mot de passe et
  2FA s'écrivent par cette porte et ne s'y relisent jamais.
- STOCKAGE À PART (data/comptes_x.json). Rien ne lit ni n'écrit
  jailbreak.json : le 11/10, brancher Twitter sur les écrans d'Instagram
  avait cassé le dashboard (« ta tout casse »). va_portal.py n'est pas
  touché non plus : le VPS le réécrit par des patchs locaux.
- Le lien suit l'ID Discord, pas le pseudo (leçon de comptes_tickets : un
  pseudo se libère et un autre VA recevait la page).
- Rien n'est effacé : un compte retiré passe dans « retires », avec sa date.
- Un autre marché : ajouter son serveur à SERVEURS. Le bouton du menu
  (tickets_discord) et l'écran du dashboard le lisent ici.
"""
from __future__ import annotations

import datetime as _dt
import re
import secrets
import threading
import time
from html import escape as _esc
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import safe_json

POLE_TWITTER_FR_ID = "1575133611311763578"

#: Serveur Discord → marché du dashboard (« fr » / « us »). Le pôle US
#: s'ajoute ici le jour venu.
SERVEURS: Dict[str, str] = {POLE_TWITTER_FR_ID: "fr"}
NOMS_POLES = {"fr": "POLE TWITTER FR", "us": "POLE TWITTER US"}

FICHIER = Path("data") / "comptes_x.json"

# Sous /mes-comptes/ : le garde des écritures du dashboard laisse déjà passer
# ce préfixe (l'autorisation est dans le jeton). Une autre racine renvoyait
# 403 au manager qui ouvre la page là où il est connecté. Aucun jeton
# d'Instagram ne vaut « x », et aucun des nôtres « ajouter » ou « pp ».
RACINE = "/mes-comptes/x"

# Un lien qui fuit doit rester embêtant, pas destructeur (mêmes plafonds que
# va_portal). Tenus dans un compteur du jour, réservé sous le même verrou que
# l'écriture : jamais déduits du journal, qui est tronqué.
PLAFONDS = {"ajout": 120, "retrait": 30, "modif": 60}
MAX_LIGNES_COLLAGE = 100
JOURNAL_MAX = 80
CHAMP_MAX = 300

_VERROU = threading.RLock()
_PSEUDO = re.compile(r"^[A-Za-z0-9_]{1,15}$")
#: Chemins de x.com qui ne sont pas un profil.
_PAS_UN_PROFIL = {"home", "i", "intent", "search", "explore", "settings", "share",
                  "hashtag", "messages", "notifications", "compose", "login", "signup"}
_MORT = "Ce lien n'est plus valable — demande-en un nouveau à ton manager."


# ─── Stockage ────────────────────────────────────────────────────────────
def _charger() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, default={})
    d = d if isinstance(d, dict) else {}
    d.setdefault("vas", {})
    d.setdefault("jetons", {})
    d.setdefault("seq", 0)
    return d


def _ecrire(d: Dict[str, Any]) -> bool:
    return bool(safe_json.write(FICHIER, d))


def _maintenant() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def _cle(gid: Any, uid: Any) -> str:
    return f"{gid}:{uid}"


def jeton_de(gid: Any, uid: Any, creer: bool = True) -> str:
    """Le jeton de la page de ce VA ; créé au premier appel, le même ensuite
    (le lien posé dans son menu ne change jamais). "" hors de SERVEURS, sans
    id Discord, ou si l'écriture a raté."""
    gid, uid = str(gid or ""), str(uid or "")
    if gid not in SERVEURS or not uid.isdigit():
        return ""
    with _VERROU:
        d = _charger()
        f = d["vas"].get(_cle(gid, uid))
        if isinstance(f, dict) and f.get("jeton"):
            return str(f["jeton"])
        if not creer:
            return ""
        jeton = secrets.token_urlsafe(18)
        d["vas"][_cle(gid, uid)] = {"jeton": jeton, "cree": _maintenant(), "comptes": [],
                                    "retires": [], "journal": [], "quota": {}}
        d["jetons"][jeton] = _cle(gid, uid)
        if not _ecrire(d):
            print(f"[comptes-x] jeton de {uid} non écrit", flush=True)
            return ""
        return jeton


def lien(gid: Any, uid: Any) -> str:
    """L'adresse de la page du VA, "" si elle n'a pas pu être préparée."""
    jeton = jeton_de(gid, uid)
    if not jeton:
        return ""
    import domaines
    return f"{domaines.site(gid)}{RACINE}/{jeton}"


def nombre(gid: Any, uid: Any) -> int:
    f = _charger()["vas"].get(_cle(gid, uid))
    return len(f.get("comptes") or []) if isinstance(f, dict) else 0


def _fiche(d: Dict[str, Any], jeton: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    cle = str(d["jetons"].get(str(jeton or "")) or "")
    f = d["vas"].get(cle) if cle else None
    if not isinstance(f, dict) or f.get("jeton") != jeton or cle.split(":")[0] not in SERVEURS:
        return "", None
    for k in ("comptes", "retires", "journal"):
        if not isinstance(f.get(k), list):
            f[k] = []
    if not isinstance(f.get("quota"), dict):
        f["quota"] = {}
    return cle, f


# ─── Lire un pseudo ──────────────────────────────────────────────────────
def pseudo_x(texte: Any) -> str:
    """Le pseudo tiré de « pseudo », « @pseudo » ou d'un lien x.com /
    twitter.com (ce qui suit « ? » ignoré) ; "" si rien de lisible."""
    s = str(texte or "").strip()
    if not s:
        return ""
    m = re.search(r"(?:^|[/.])(?:x|twitter)\.com/(?:#!/)?@?([A-Za-z0-9_]+)", s, re.I)
    if m:
        h = m.group(1)
        return h if _PSEUDO.match(h) and h.lower() not in _PAS_UN_PROFIL else ""
    if "/" in s:
        return ""                       # un lien d'un autre site : « https » n'est pas un pseudo
    h = re.split(r"[\s:;,|]", s, maxsplit=1)[0].lstrip("@")
    return h if _PSEUDO.match(h) else ""


def _porte_plus_que_le_pseudo(ligne: str) -> bool:
    s = str(ligne or "").strip()
    return not re.search(r"(?:x|twitter)\.com/", s, re.I) and bool(re.search(r"[\s:;,|]\S", s))


def _champ(v: Any) -> str:
    return str(v or "").strip()[:CHAMP_MAX]


# ─── Écrire ──────────────────────────────────────────────────────────────
def _reserver(f: Dict[str, Any], action: str, demande: int) -> int:
    """Ce qu'il reste à ce lien aujourd'hui pour `action`, au plus `demande` ;
    réservé tout de suite (l'appelant écrit sous le même verrou)."""
    jour = _dt.date.today().isoformat()
    q = f["quota"]
    if q.get("jour") != jour:
        q.clear()
        q["jour"] = jour
    accorde = max(0, min(int(demande), PLAFONDS[action] - int(q.get(action) or 0)))
    q[action] = int(q.get(action) or 0) + accorde
    return accorde


def _journal(f: Dict[str, Any], action: str, cibles: List[str], ip: str) -> None:
    f["journal"].append({"quand": _maintenant(), "action": action,
                         "cibles": [str(c)[:40] for c in cibles][:20], "ip": str(ip or "")[:60]})
    del f["journal"][:-JOURNAL_MAX]


def _pris(d: Dict[str, Any]) -> Dict[str, str]:
    """{pseudo en minuscules: clé du VA qui le porte}, tous serveurs."""
    out: Dict[str, str] = {}
    for cle, f in (d.get("vas") or {}).items():
        for a in (f.get("comptes") or []) if isinstance(f, dict) else []:
            out[str(a.get("username") or "").lower()] = cle
    return out


def ajouter(jeton: str, lignes: List[Dict[str, Any]], ip: str = "") -> Dict[str, Any]:
    """Ajoute des comptes ({"username", "password", "two_fa", "email",
    "notes"}). Rien n'est écarté sans être compté : doublons, pseudos portés
    par un autre VA, lignes illisibles et plafond du jour sont rendus."""
    with _VERROU:
        d = _charger()
        cle, f = _fiche(d, jeton)
        if f is None:
            return {"ok": False, "error": _MORT, "code": 404}
        pris = _pris(d)
        bons, doublons, ailleurs, illisibles = [], [], [], 0
        for l in lignes:
            h = pseudo_x(l.get("username"))
            if not h:
                illisibles += 1
            elif pris.get(h.lower()) == cle or h.lower() in {b["username"].lower() for b in bons}:
                doublons.append(h)
            elif h.lower() in pris:
                ailleurs.append(h)
            else:
                bons.append({"username": h, "password": _champ(l.get("password")),
                             "two_fa": _champ(l.get("two_fa")), "email": _champ(l.get("email")),
                             "notes": _champ(l.get("notes"))})
        accorde = _reserver(f, "ajout", len(bons)) if bons else 0
        refuses = len(bons) - accorde
        for a in bons[:accorde]:
            d["seq"] = int(d.get("seq") or 0) + 1
            a.update(id=d["seq"], ajoute=_maintenant())
            f["comptes"].append(a)
        if accorde:
            _journal(f, "ajout", [a["username"] for a in bons[:accorde]], ip)
        if (accorde or bons) and not _ecrire(d):
            return {"ok": False, "error": "Enregistrement impossible — réessaie dans un instant.",
                    "code": 503}
        morceaux = []
        if accorde:
            morceaux.append(f"{accorde} compte{'s' if accorde > 1 else ''} ajouté{'s' if accorde > 1 else ''}")
        if doublons:
            morceaux.append(f"déjà dans ta liste : {', '.join('@' + h for h in doublons[:5])}"
                            + ("…" if len(doublons) > 5 else ""))
        if ailleurs:
            morceaux.append(f"déjà chez un autre VA (préviens ton manager) : "
                            f"{', '.join('@' + h for h in ailleurs[:5])}" + ("…" if len(ailleurs) > 5 else ""))
        if illisibles:
            morceaux.append(f"{illisibles} ligne{'s' if illisibles > 1 else ''} illisible"
                            f"{'s' if illisibles > 1 else ''}")
        if refuses:
            morceaux.append(f"{refuses} en trop pour aujourd'hui (maximum {PLAFONDS['ajout']} par jour)")
        return {"ok": bool(accorde), "msg": " · ".join(morceaux) or "Rien à ajouter",
                "error": "" if accorde else (" · ".join(morceaux) or "Rien à ajouter"),
                "ajoutes": accorde}


def modifier(jeton: str, compte_id: Any, champs: Dict[str, Any], ip: str = "") -> Dict[str, Any]:
    """Remplace les champs NON VIDES (vide = ne change pas : la page ne
    préremplit jamais un secret)."""
    with _VERROU:
        d = _charger()
        cle, f = _fiche(d, jeton)
        if f is None:
            return {"ok": False, "error": _MORT, "code": 404}
        a = next((c for c in f["comptes"] if str(c.get("id")) == str(compte_id)), None)
        if a is None:
            return {"ok": False, "error": "Compte introuvable — recharge la page."}
        neuf = dict(a)
        brut = str(champs.get("username") or "").strip()
        if brut:
            h = pseudo_x(brut)
            if not h:
                return {"ok": False, "error": "Pseudo illisible."}
            if h.lower() != str(a.get("username") or "").lower():
                chez = _pris(d).get(h.lower())
                if chez == cle:
                    return {"ok": False, "error": f"@{h} est déjà dans ta liste."}
                if chez:
                    return {"ok": False, "error": f"@{h} est déjà chez un autre VA — préviens ton manager."}
            neuf["username"] = h
        for k in ("password", "two_fa", "email", "notes"):
            if _champ(champs.get(k)):
                neuf[k] = _champ(champs.get(k))
        if neuf == a:
            return {"ok": True, "msg": "Rien à changer"}
        if not _reserver(f, "modif", 1):
            return {"ok": False, "error": f"Maximum {PLAFONDS['modif']} modifications par jour."}
        neuf["modifie"] = _maintenant()
        a.clear()
        a.update(neuf)
        _journal(f, "modif", [a["username"]], ip)
        if not _ecrire(d):
            return {"ok": False, "error": "Enregistrement impossible — réessaie dans un instant.",
                    "code": 503}
        return {"ok": True, "msg": f"@{a['username']} mis à jour"}


def retirer(jeton: str, compte_id: Any, ip: str = "") -> Dict[str, Any]:
    """Sort le compte de la liste. Il n'est pas effacé : gardé dans
    « retires » avec sa date (le site ne supprime jamais)."""
    with _VERROU:
        d = _charger()
        _cle_va, f = _fiche(d, jeton)
        if f is None:
            return {"ok": False, "error": _MORT, "code": 404}
        a = next((c for c in f["comptes"] if str(c.get("id")) == str(compte_id)), None)
        if a is None:
            return {"ok": False, "error": "Compte introuvable — recharge la page."}
        if not _reserver(f, "retrait", 1):
            return {"ok": False, "error": f"Maximum {PLAFONDS['retrait']} retraits par jour."}
        f["comptes"].remove(a)
        f["retires"].append(dict(a, retire=_maintenant()))
        _journal(f, "retrait", [str(a.get("username"))], ip)
        if not _ecrire(d):
            return {"ok": False, "error": "Enregistrement impossible — réessaie dans un instant.",
                    "code": 503}
        return {"ok": True, "msg": f"@{a.get('username')} retiré"}


# ─── Qui est ce VA ───────────────────────────────────────────────────────
def identite(gid: str, uid: str) -> Dict[str, Any]:
    """{"pseudo", "numero", "models"} d'après l'état du serveur (fichier lu,
    aucun appel réseau). Un VA inconnu de l'état garde sa page : son id."""
    out: Dict[str, Any] = {"pseudo": "", "numero": None, "models": []}
    try:
        if str(gid) == POLE_TWITTER_FR_ID:
            import pole_twitter_fr as ptf
            d = ptf.etat()
            info = (d.get("membres") or {}).get(str(uid)) or {}
            out.update(pseudo=str(info.get("pseudo") or ""),
                       numero=(d.get("numeros") or {}).get(str(uid)),
                       models=[str(m) for m in info.get("models") or []])
    except Exception as e:                                   # noqa: BLE001
        print(f"[comptes-x] identité de {uid} : {type(e).__name__}: {e}", flush=True)
    return out


def _nom(ident: Dict[str, Any], uid: str) -> str:
    return ("@" + ident["pseudo"]) if ident.get("pseudo") else f"VA {uid}"


# ─── La page du VA ───────────────────────────────────────────────────────
def _fichier_voisin(nom: str) -> str:
    return Path(__file__).with_name(nom).read_text(encoding="utf-8")


_GABARIT = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta name="referrer" content="no-referrer">
<title>__TITRE__</title>
<style>__CSS__</style>
</head>
<body>
<div class="wrap">__CORPS__</div>
<div id="msg"></div>
<script>window.__vpBase = "__BASE__";</script>
<script>__JS__</script>
</body>
</html>"""


def _page(titre: str, corps: str, base: str) -> str:
    # UNE passe (comme va_portal) : des replace en chaîne relisaient ce
    # qu'ils venaient d'écrire, et un nom contenant « __CORPS__ » recopiait
    # la page dans le titre.
    valeurs = {"__CSS__": _fichier_voisin("comptes_x.css"), "__JS__": _fichier_voisin("comptes_x.js"),
               "__TITRE__": _esc(titre), "__BASE__": _esc(base), "__CORPS__": corps}
    return re.sub(r"__(?:CSS|JS|TITRE|BASE|CORPS)__", lambda m: valeurs[m.group(0)], _GABARIT)


def _jour(quand: Any) -> str:
    try:
        return _dt.datetime.strptime(str(quand)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return ""


def _liste_html(comptes: List[Dict[str, Any]]) -> str:
    if not comptes:
        return "<div class='vide'>Aucun compte pour l'instant. Ajoute ton premier compte au-dessus.</div>"
    lignes = ["<div class='thead'><span></span><span>COMPTE</span><span></span><span></span></div>"]
    for a in sorted(comptes, key=lambda c: str(c.get("username") or "").lower()):
        h = _esc(str(a.get("username") or ""))
        garde = [nom for nom, k in (("mot de passe", "password"), ("2FA", "two_fa"),
                                    ("e-mail", "email"), ("note", "notes")) if a.get(k)]
        sous = "ajouté le " + _jour(a.get("ajoute")) if _jour(a.get("ajoute")) else ""
        sous += (" · " if sous else "") + ("enregistré : " + ", ".join(garde) if garde
                                           else "ni mot de passe ni 2FA enregistrés")
        drapeaux = "".join(f" data-a-{nom}='1'" for nom, k in (("mdp", "password"), ("2fa", "two_fa"),
                                                               ("mail", "email"), ("note", "notes"))
                           if a.get(k))
        lignes.append(
            "<div class='ligne'>"
            f"<div class='pp'>{h[:1].upper()}</div>"
            f"<div class='nom'><a href='https://x.com/{h}' target='_blank' rel='noopener noreferrer'>@{h}</a>"
            f"<div class='sous'>{_esc(sous)}</div></div>"
            "<div></div>"
            "<div class='actes'>"
            f"<button type='button' class='mod' title='Modifier' data-id='{int(a.get('id') or 0)}' "
            f"data-compte='{h}'{drapeaux}>✎</button>"
            f"<button type='button' class='sup' title='Retirer' data-id='{int(a.get('id') or 0)}' "
            f"data-compte='{h}'>✕</button>"
            "</div></div>")
    return "".join(lignes)


def _pastilles_html(gid: str, ident: Dict[str, Any]) -> str:
    p = ["<span class='pill id'>Twitter"
         + (f" VA {_esc(str(ident['numero']))}" if ident.get("numero") else "") + "</span>"]
    p += [f"<span class='pill'>{_esc(m.capitalize())}</span>" for m in ident.get("models") or []]
    p.append(f"<span class='pill'>{_esc(NOMS_POLES.get(SERVEURS.get(gid, ''), ''))}</span>")
    return "".join(p)


def _champ_html(ident: str, libelle: str, precision: str, exemple: str = "") -> str:
    return (f"<label class='champ'><span>{libelle}" + (f" <i{precision}</i>" if precision else "")
            + f"</span><input type='text' id='{ident}' autocomplete='off' autocapitalize='off' "
              f"autocorrect='off' spellcheck='false' placeholder='{_esc(exemple)}'></label>")


def page_html(jeton: str) -> Tuple[int, str]:
    d = _charger()
    cle, f = _fiche(d, jeton)
    if f is None:
        corps = (f"<div class='carte'><div class='vide'>{_esc(_MORT)}</div></div>")
        return 404, _page("Lien invalide", corps, "")
    gid, uid = cle.split(":", 1)
    ident = identite(gid, uid)
    nom = _nom(ident, uid)
    comptes = f["comptes"]
    corps = (
        "<div class='carte'>"
        "<div class='tete'>"
        f"<div class='pp'>{_esc(nom.lstrip('@')[:1].upper())}</div>"
        f"<div><h1>{_esc(nom)}</h1><div class='meta' id='meta'>{_pastilles_html(gid, ident)}</div></div>"
        f"<div class='compteur'><b id='total'>{len(comptes)}</b><span>COMPTES</span></div>"
        "</div>"
        "<div class='bloc'>"
        "<h2>+ Ajouter des comptes Twitter</h2>"
        "<div class='onglets' role='tablist'>"
        "<button type='button' class='onglet' role='tab' data-vue='un' aria-selected='true'>"
        "+ Un compte en détail</button>"
        "<button type='button' class='onglet' role='tab' data-vue='bulk' aria-selected='false'>"
        "⌗ Plusieurs pseudos</button>"
        "</div>"
        "<div data-vue='un'><div class='champs'>"
        + _champ_html("u-pseudo", "Pseudo Twitter (X)", "", "monpseudo")
        + _champ_html("u-mdp", "Mot de passe", ">(optionnel)", "le mot de passe du compte")
        + _champ_html("u-2fa", "2FA", ">(clé ou codes de secours)", "XXXX XXXX XXXX XXXX")
        + _champ_html("u-mail", "E-mail", ">(optionnel)", "adresse du compte")
        + _champ_html("u-note", "Note", ">(optionnel)", "ce qu'il faut savoir sur ce compte")
        + "</div>"
        "<div style='margin-top:11px'><button type='button' class='btn' onclick='vpAjouterUn(this)'>"
        "+ Ajouter ce compte</button></div>"
        "<p class='secret'>🔒 Le mot de passe et le 2FA sont enregistrés pour ton manager. Ils ne "
        "réapparaissent nulle part sur cette page, même pour toi — si quelqu'un d'autre ouvre ce "
        "lien, il ne peut rien en lire.</p>"
        "</div>"
        "<div data-vue='bulk' hidden>"
        "<p class='aide'>Un par ligne. Le pseudo, le @pseudo ou le lien x.com — ce qui suit le "
        "« ? » est ignoré tout seul.</p>"
        "<textarea id='ajout' placeholder='monpseudo&#10;@autre_pseudo&#10;https://x.com/troisieme'>"
        "</textarea>"
        "<div style='margin-top:9px'><button type='button' class='btn' onclick='vpAjouter(this)'>"
        "+ Ajouter</button></div>"
        "</div>"
        "</div>"
        f"<div id='liste'>{_liste_html(comptes)}</div>"
        "</div>"
        "<div class='voile' id='mod-voile'><div class='fenetre'>"
        "<h2>✎ Modifier <span id='mod-qui'></span></h2>"
        "<p class='aide'>Laisse un champ vide pour ne rien changer.</p>"
        "<div class='champs'>"
        + _champ_html("m-pseudo", "Pseudo Twitter (X)", "")
        + _champ_html("m-mdp", "Mot de passe", " id='m-etat-mdp'>", "nouveau mot de passe")
        + _champ_html("m-2fa", "2FA", " id='m-etat-2fa'>", "nouvelle clé ou codes")
        + _champ_html("m-mail", "E-mail", " id='m-etat-mail'>", "nouvelle adresse")
        + _champ_html("m-note", "Note", " id='m-etat-note'>", "remplace la note")
        + "</div>"
        "<p class='secret'>🔒 Ce qui est déjà enregistré ne s'affiche pas, même ici — on peut le "
        "remplacer, pas le relire. Pour effacer un champ, demande à ton manager.</p>"
        "<div style='display:flex;gap:8px;margin-top:14px'>"
        "<button type='button' class='btn gris' onclick='vpFermeMod()'>Annuler</button>"
        "<button type='button' class='btn' onclick='vpEnregistrerMod(this)'>Enregistrer</button>"
        "</div></div></div>"
        "<p class='note'>Cette page ne montre que tes comptes Twitter.<br>"
        "Ne partage pas ce lien : il ouvre ta liste sans mot de passe.</p>"
    )
    return 200, _page(nom + " — mes comptes Twitter", corps, RACINE + "/" + jeton)


def _reponse(jeton: str, r: Dict[str, Any]) -> Dict[str, Any]:
    """Le résultat d'une action, avec la liste refaite (la page la repose)."""
    d = _charger()
    _cle_va, f = _fiche(d, jeton)
    if f is not None:
        r.update(liste=_liste_html(f["comptes"]), total=len(f["comptes"]))
    return r


# ─── L'écran du dashboard (Twitter Analytics → Virtual Assistants) ───────
TEXTES = {
    "fr": {"titre": "Comptes Twitter des VA", "va": "VA", "comptes": "Comptes", "compte": "Compte",
           "mdp": "Mot de passe", "mail": "E-mail", "note": "Note", "ajoute": "Ajouté le",
           "aucun": "Aucun compte Twitter pour l'instant", "page": "Sa page",
           "maj": "Mis à jour à"},
    "en": {"titre": "VA Twitter accounts", "va": "VAs", "comptes": "Accounts", "compte": "Account",
           "mdp": "Password", "mail": "Email", "note": "Note", "ajoute": "Added",
           "aucun": "No Twitter accounts yet", "page": "Their page",
           "maj": "Updated at"},
}

CSS_ECRAN = (
    "<style>"
    ".twx-va{border:1px solid rgba(127,127,127,.25);border-radius:12px;margin-bottom:14px;overflow:hidden}"
    ".twx-tete{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:12px 16px;"
    "border-bottom:1px solid rgba(127,127,127,.25)}"
    ".twx-tete b{font-size:15px}"
    ".twx-pill{font-size:11px;padding:3px 8px;border-radius:6px;background:rgba(127,127,127,.16)}"
    ".twx-tete a{margin-left:auto;font-size:12px;opacity:.75}"
    ".twx-tbl{width:100%;border-collapse:collapse;font-size:13px}"
    ".twx-tbl th{text-align:left;font-size:11px;font-weight:600;opacity:.65;padding:9px 16px}"
    ".twx-tbl td{padding:9px 16px;border-top:1px solid rgba(127,127,127,.18);"
    "overflow-wrap:anywhere;vertical-align:top}"
    ".twx-tbl td.s{font-family:ui-monospace,Menlo,monospace;font-size:12px;user-select:all}"
    ".twx-maj{font-size:11px;opacity:.55;margin:2px 2px 12px}"
    "</style>"
)


def ecran_html(langue: str = "fr") -> str:
    """Les comptes ajoutés par les VA, un bloc par VA, marqué de son marché
    (data-twm) : le sélecteur FR / US du dashboard les filtre. Avec les mots
    de passe : à ne rendre QU'À un accès complet (l'appelant le vérifie)."""
    tx = TEXTES.get(langue, TEXTES["en"])
    e = lambda k: _esc(tx[k])
    d = _charger()
    blocs, n_va, n_comptes = [], 0, 0
    import domaines
    fiches = []
    for cle, f in d["vas"].items():
        gid, _, uid = cle.partition(":")
        if gid not in SERVEURS or not isinstance(f, dict) or not f.get("comptes"):
            continue
        ident = identite(gid, uid)
        fiches.append((_nom(ident, uid).lower(), gid, uid, ident, f))
    for _tri, gid, uid, ident, f in sorted(fiches, key=lambda x: x[0]):
        marche = SERVEURS[gid]
        comptes = sorted(f["comptes"], key=lambda c: str(c.get("username") or "").lower())
        n_va += 1
        n_comptes += len(comptes)
        lignes = "".join(
            "<tr>"
            f"<td><a href='https://x.com/{_esc(str(a.get('username') or ''))}' target='_blank' "
            f"rel='noopener noreferrer'>@{_esc(str(a.get('username') or ''))}</a></td>"
            f"<td class='s'>{_esc(str(a.get('password') or '')) or '—'}</td>"
            f"<td class='s'>{_esc(str(a.get('two_fa') or '')) or '—'}</td>"
            f"<td class='s'>{_esc(str(a.get('email') or '')) or '—'}</td>"
            f"<td>{_esc(str(a.get('notes') or '')) or '—'}</td>"
            f"<td>{_jour(a.get('ajoute')) or '—'}</td>"
            "</tr>" for a in comptes)
        pills = (f"<span class='twx-pill'>Twitter VA {_esc(str(ident['numero']))}</span>"
                 if ident.get("numero") else "")
        pills += "".join(f"<span class='twx-pill'>{_esc(m.capitalize())}</span>"
                         for m in ident.get("models") or [])
        pills += f"<span class='twx-pill'>{_esc(NOMS_POLES.get(marche, marche))}</span>"
        pills += f"<span class='twx-pill'>{len(comptes)} {e('comptes').lower()}</span>"
        blocs.append(
            f"<div class='twx-va' data-twm='{_esc(marche)}' data-twn='{len(comptes)}'>"
            f"<div class='twx-tete'><b>{_esc(_nom(ident, uid))}</b>{pills}"
            f"<a href='{_esc(domaines.site(gid) + RACINE + '/' + str(f.get('jeton') or ''))}' "
            f"target='_blank' rel='noopener noreferrer'>{e('page')} ↗</a></div>"
            "<table class='twx-tbl'><thead><tr>"
            + "".join(f"<th>{c}</th>" for c in (e("compte"), e("mdp"), "2FA", e("mail"), e("note"), e("ajoute")))
            + f"</tr></thead><tbody>{lignes}</tbody></table></div>")
    return (
        "<div class='twv-tuiles'>"
        f"<div class='twv-tuile'><div class='k'>{e('va')}</div><div class='v' id='twx-nva'>{n_va}</div></div>"
        f"<div class='twv-tuile'><div class='k'>{e('comptes')}</div>"
        f"<div class='v' id='twx-ncomptes'>{n_comptes}</div></div></div>"
        f"<div class='twx-maj'>{e('maj')} {_dt.datetime.now().strftime('%H:%M:%S')}</div>"
        + "".join(blocs)
        + f"<div class='twv-tbl' id='twx-vide'{' hidden' if blocs else ''}>"
          f"<div class='twv-vide'>{e('aucun')}</div></div>")


def ecran_complet(vide: str) -> str:
    """Ce que la page du dashboard porte : la coquille seule (aucun compte,
    aucun secret : elle est servie à tous les rôles) et le script qui demande
    les comptes à /twitter/comptes et les filtre au marché."""
    return (CSS_ECRAN + "<div id='twx-zone'><div class='twv-tbl' id='twx-vide'>"
            f"<div class='twv-vide'>{_esc(vide)}</div></div></div>"
            "<script>" + _fichier_voisin("comptes_x_dash.js") + "</script>")


# ─── Routes ──────────────────────────────────────────────────────────────
def register(app, deps: Dict[str, Callable[..., Any]]) -> None:
    """Branche la page des VA (par jeton, sans compte) et /twitter/comptes
    (le dashboard). `deps` : acces_complet() -> bool (propriétaire / admin
    connecté) et langue() -> "fr" | "en"."""
    from flask import jsonify, make_response, request

    acces_complet = deps["acces_complet"]
    langue = deps.get("langue") or (lambda: "fr")

    def _prive(rep):
        # le jeton est dans l'adresse : ni cache, ni moteur, ni Referer
        rep.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        rep.headers["Referrer-Policy"] = "no-referrer"
        rep.headers["Cache-Control"] = "no-store, private"
        return rep

    def _ip() -> str:
        return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()

    def _json(jeton: str, r: Dict[str, Any]):
        code = int(r.pop("code", 0) or 200)
        return _prive(make_response(jsonify(_reponse(jeton, r)), code))

    @app.route(RACINE + "/<jeton>", methods=["GET"])
    def comptes_x_page(jeton):
        code, html = page_html(jeton)
        rep = make_response(html, code)
        rep.headers["Content-Type"] = "text/html; charset=utf-8"
        return _prive(rep)

    @app.route(RACINE + "/<jeton>/ajouter", methods=["POST"])
    def comptes_x_ajouter(jeton):
        brutes = [l for l in (request.form.get("comptes") or "").splitlines() if l.strip()]
        coupees = max(0, len(brutes) - MAX_LIGNES_COLLAGE)
        brutes = brutes[:MAX_LIGNES_COLLAGE]
        r = ajouter(jeton, [{"username": l} for l in brutes], _ip())
        plus = sum(1 for l in brutes if _porte_plus_que_le_pseudo(l))
        notes = []
        if coupees:
            notes.append(f"{coupees} ligne{'s' if coupees > 1 else ''} au-delà de "
                         f"{MAX_LIGNES_COLLAGE} non lue{'s' if coupees > 1 else ''}")
        if plus and r.get("ajoutes"):
            notes.append("seul le pseudo est gardé ici : mets le mot de passe avec ✎")
        if notes and "msg" in r:
            r["msg"] = " · ".join([r["msg"]] + notes)
            if not r.get("ok"):
                r["error"] = r["msg"]
        return _json(jeton, r)

    @app.route(RACINE + "/<jeton>/ajouter_un", methods=["POST"])
    def comptes_x_ajouter_un(jeton):
        g = request.form.get
        if not pseudo_x(g("pseudo")):
            return _json(jeton, {"ok": False, "error": "Pseudo illisible — le pseudo, le @pseudo ou le lien x.com."})
        return _json(jeton, ajouter(jeton, [{"username": g("pseudo"), "password": g("mdp"),
                                             "two_fa": g("deuxfa"), "email": g("mail"),
                                             "notes": g("note")}], _ip()))

    @app.route(RACINE + "/<jeton>/modifier", methods=["POST"])
    def comptes_x_modifier(jeton):
        g = request.form.get
        return _json(jeton, modifier(jeton, g("compte_id"), {
            "username": g("pseudo"), "password": g("mdp"), "two_fa": g("deuxfa"),
            "email": g("mail"), "notes": g("note")}, _ip()))

    @app.route(RACINE + "/<jeton>/retirer", methods=["POST"])
    def comptes_x_retirer(jeton):
        return _json(jeton, retirer(jeton, request.form.get("compte_id"), _ip()))

    @app.route("/twitter/comptes", methods=["GET"])
    def comptes_x_dashboard():
        # avec les mots de passe : accès complet seulement
        if not acces_complet():
            return _prive(make_response(jsonify({"ok": False}), 403))
        return _prive(make_response(jsonify({"ok": True, "html": ecran_html(langue())})))
