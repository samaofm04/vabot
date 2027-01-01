"""Numéros SMS et adresses mail temporaires (GetAText + SMSBower, HeroSMS).

  - Numéros X : SMSBower depuis le 11/12/2026 (propriétaire : « on peut
           utiliser tout simplement SMS Bower à la place de SMS Hero » sur
           TRUST TWITTER et POLE TWITTER FR) — get_number_smsbower, la même
           clé que les mails. HeroSMS reste lu pour les numéros pris chez lui.

Repris du projet test de l'user (sms_api/main.py) :
  - SMS  : GetAText, protocole « stubs handler_api » (ACCESS_NUMBER:id:phone,
           STATUS_OK:code…) ; fallback SMSBower stubs si GetAText n'a pas de
           numéro (même protocole, autre clé).
  - Mail : SMSBower, API JSON /api/mail/getActivation + getCode.
  - HeroSMS : numéros X du serveur YouLab TWITTER (numeros_x_discord), même
           protocole « stubs » (HeroSMS se dit compatible SMS-Activate). À part
           de get_number : un clic sur Instagram ne doit pas acheter chez lui,
           ni un clic X chez GetAText.

  - GetAText TRUST : un SECOND compte GetAText, pour les seuls serveurs de
           TRUST_SERVEURS (propriétaire, 04/11/2026 : « je veux use les propres
           numéros avec un autre compte GetAText [...] juste pour les serveurs
           TRUST », puis « que pour Instagram et Threads »). Fournisseur
           « getatext_trust » : chaque numéro garde le compte qui l'a vendu,
           ses codes et son rendu passent par la même clé. Sans cette clé, ces
           serveurs achètent comme avant (compte principal).

Clés : .env (GETATEXT_API_KEY / SMSBOWER_API_KEY / HEROSMS_API_KEY /
GETATEXT_TRUST_API_KEY) ou data/numgen.json (posé par `/smskey`, et par le site
pour la clé TRUST : Réglages › Générateurs SMS). Jamais de clé dans le code.
"""
import os
import pathlib
import threading
import time

import requests

import safe_json

_FILE = pathlib.Path(__file__).resolve().parent / "data" / "numgen.json"

GETATEXT_URL = "https://getatext.com/stubs/handler_api.php"
SMSBOWER_STUBS_URL = "https://smsbower.app/stubs/handler_api.php"
HEROSMS_URL = "https://hero-sms.com/stubs/handler_api.php"
MAIL_BASE = "https://smsbower.page/api/mail"
# SMSPool ne parle pas « stubs » : son API est du JSON, la cle dans
# l'URL. Seul le solde est branche ici -- voir l'en-tete du module.
SMSPOOL_BALANCE_URL = "https://api.smspool.net/request/balance"
MAIL_DOMAIN = "gmail.com"
# Quand SMSBower n'a plus de Gmail pour ce service, les domaines essayes ensuite,
# dans l'ordre. Releve le 01/01/2027 : « No mails yet » sous « 📧 Mail » du POLE IG,
# 98 $ sur le compte et le Gmail Instagram en rupture ; Outlook (0,025 $) et iCloud
# (0,04 $) y sont vendus aussi, moins cher que Gmail (0,05 $). Pas les domaines
# jetables a 0,006 $ du meme catalogue : un compte Instagram n'y tient pas.
MAIL_REPLIS = {"ig": ("outlook.com", "icloud.com")}
MAIL_RUPTURE = "plus aucun mail en stock chez le fournisseur : réessaie dans quelques minutes"

# Codes service -> nom attendu par chaque fournisseur (GetAText veut le nom long)
GETATEXT_SERVICES = {
    "ig": "instagram/threads", "fb": "facebook", "go": "google",
    "wa": "whatsapp", "tg": "telegram", "tt": "tiktok", "sc": "snapchat",
    "am": "amazon", "ms": "microsoft", "nf": "netflix",
}
SERVICE_LABELS = {
    "ig": "Instagram / Threads", "tt": "TikTok", "go": "Google",
    "fb": "Facebook", "tg": "Telegram", "wa": "WhatsApp", "sc": "Snapchat",
}

#: Sous un numéro Instagram qui attend son code (propriétaire, 08/11/2026 :
#: « attention bien choisir recevoir par SMS et pas par WhatsApp ») : envoyé
#: par WhatsApp, le code n'arrive jamais chez le fournisseur et le numéro est
#: payé pour rien. Une seule phrase pour les deux cartes (cogs/numeros, le
#: salon ; numeros_x_discord, les tickets).
CONSIGNE_SMS = "⚠️ Choisis bien **recevoir par SMS**, pas par WhatsApp."

# Pays proposés, du plus fourni au moins fourni. Une seule table : le site et
# le bot y lisaient chacun la leur, et elles divergeaient.
PAYS = (
    ("187", "🇺🇸 États-Unis"),
    ("78", "🇫🇷 France"),
    ("43", "🇩🇪 Allemagne"),
    ("16", "🇬🇧 Royaume-Uni"),
    ("12", "🇺🇸 États-Unis (2ᵉ pool)"),
    ("0", "🇷🇺 Russie (défaut d'origine — rarement dispo)"),
)

# Le défaut d'origine était « 0 » = Russie, dont le stock est tombé à zéro :
# le panneau répondait « aucun numéro dispo » alors que les clés et le solde
# étaient bons, et rien dans le message ne pointait vers le pays.
PAYS_DEFAUT = "187"


def _cfg() -> dict:
    try:
        d = safe_json.load_or_prev(_FILE)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _key(name: str) -> str:
    """Clé : data/numgen.json d'abord (posée via /smskey), sinon .env."""
    v = (_cfg().get(name) or "").strip()
    return v or (os.getenv(name.upper()) or "").strip()


def getatext_key() -> str:
    return _key("getatext_api_key")


def smsbower_key() -> str:
    return _key("smsbower_api_key")


def smspool_key() -> str:
    return _key("smspool_api_key")


def herosms_key() -> str:
    return _key("herosms_api_key")


#: Les serveurs TRUST qui achètent sur le compte GetAText TRUST (voir
#: l'en-tête). TRUST TWITTER n'y est pas : il garde HeroSMS (« pas TRUST
#: Twitter »). C'est aussi la liste de la vignette GetAText des panneaux
#: (cogs/numeros._icone_de). Un serveur qui prend ce compte SANS être un
#: serveur TRUST (You FR, You US) est dans guild_features.NUMEROS_COMPTE_TRUST :
#: serveurs_compte_trust() rend les deux.
TRUST_SERVEURS = {"1488331963575177247": "TRUST INSTAGRAM",
                  "1498948161039896586": "TRUST THREADS"}


def getatext_trust_key() -> str:
    return _key("getatext_trust_api_key")


#: Ce qui a déjà été dit, une fois par cause (serveurs_compte_trust).
_DITS_COMPTE: set = set()


def serveurs_compte_trust() -> dict:
    """{id: nom} de TOUS les serveurs qui achètent sur le compte TRUST : les
    serveurs TRUST (TRUST_SERVEURS), plus ceux qui n'en sont pas mais
    prennent ce compte — guild_features.NUMEROS_COMPTE_TRUST (You FR et You
    US, propriétaire, 10/11/2026 : « change juste API du fournisseur … pour
    les SMS sur You FR », puis « oui, You US aussi »). Leurs ids ne sont pas
    recopiés ici.

    Table illisible : les serveurs TRUST seuls, et c'est DIT — You FR et You
    US retomberaient sinon sur le compte principal sans que rien ne le
    montre."""
    d = dict(TRUST_SERVEURS)
    try:
        import guild_features as gf
        d.update({str(g): str(n) for g, n in gf.NUMEROS_COMPTE_TRUST.items()})
    except Exception as e:                                   # noqa: BLE001
        cause = type(e).__name__
        if cause not in _DITS_COMPTE:
            _DITS_COMPTE.add(cause)
            print(f"[numgen] serveurs du compte TRUST illisibles ({cause}: {e}) : seuls les "
                  f"serveurs TRUST achètent dessus", flush=True)
    return d


def compte(gid) -> str:
    """« trust » si ce serveur achète sur le compte GetAText TRUST (sa clé
    posée), sinon "" : le compte principal, comme avant."""
    return ("trust" if str(gid or "") in serveurs_compte_trust() and getatext_trust_key()
            else "")


def fournisseur_sms(cpt: str = "") -> str:
    """Le fournisseur GetAText de ce compte."""
    return "getatext_trust" if cpt == "trust" else "getatext"


def set_keys(getatext=None, smsbower=None, country=None, service=None,
             smspool=None, herosms=None, getatext_trust=None) -> dict:
    c = _cfg()
    if getatext_trust is not None:
        c["getatext_trust_api_key"] = str(getatext_trust).strip()
    if getatext is not None:
        c["getatext_api_key"] = str(getatext).strip()
    if smsbower is not None:
        c["smsbower_api_key"] = str(smsbower).strip()
    if country is not None:
        c["country"] = str(country).strip()
    if service is not None:
        c["service"] = str(service).strip().lower()
    if smspool is not None:
        c["smspool_api_key"] = str(smspool).strip()
    if herosms is not None:
        c["herosms_api_key"] = str(herosms).strip()
    try:
        _FILE.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write(_FILE, c, indent=2)
    except Exception:
        pass
    return status()


def status() -> dict:
    c = _cfg()

    def _m(v):
        return (v[:4] + "…" + v[-4:]) if len(v) > 10 else ("posée" if v else "")
    return {
        "getatext": _m(getatext_key()),
        "smsbower": _m(smsbower_key()),
        "smspool": _m(smspool_key()),
        "herosms": _m(herosms_key()),
        "getatext_trust": _m(getatext_trust_key()),
        "country": str(c.get("country") or PAYS_DEFAUT),
        "service": str(c.get("service") or "ig"),
        "sms_ok": bool(getatext_key() or smsbower_key()),
        "mail_ok": bool(smsbower_key()),
        # Volontairement HORS de sms_ok : celui-la allume le bouton
        # « Obtenir un numero », et SMSPool ne sait pas acheter d'ici.
        "smspool_ok": bool(smspool_key()),
        # Hors de sms_ok aussi : HeroSMS ne sert que les numéros X.
        "herosms_ok": bool(herosms_key()),
        "trust_ok": bool(getatext_trust_key()),
    }


def default_country() -> str:
    return str(_cfg().get("country") or PAYS_DEFAUT)


def stock(service="ig") -> dict:
    """{code pays: numéros disponibles} chez GetAText.

    getNumbersStatus est une LECTURE : elle n'achète rien et ne consomme
    aucun crédit. Un pays dont la réponse est illisible est absent du
    résultat — on ne prétend pas qu'il a zéro numéro.
    """
    import json as _js
    cle = GETATEXT_SERVICES.get(service, service)
    out = {}
    for code, _lib in PAYS:
        t = _stubs("getatext", "getNumbersStatus", country=code)
        if not t.startswith("{"):
            continue
        try:
            v = _js.loads(t).get(f"{cle}_0")
        except Exception:
            continue
        out[code] = int(v) if str(v).isdigit() else 0
    return out


def balances() -> dict:
    """Soldes des fournisseurs, prêts à afficher ('12.34 $' ou '—')."""
    out = {"sms": "—", "mail": "—", "smspool": "—", "herosms": "—", "sms_trust": "—"}
    if getatext_trust_key():
        t = _stubs("getatext_trust", "getBalance")
        out["sms_trust"] = (t.split(":", 1)[1].strip() + " $"
                            if t.startswith("ACCESS_BALANCE:") else _human(t))
    if getatext_key():
        t = _get(GETATEXT_URL, {"api_key": getatext_key(), "action": "getBalance"})
        if t.startswith("ACCESS_BALANCE:"):
            out["sms"] = t.split(":", 1)[1].strip() + " $"
        else:
            out["sms"] = _human(t)
    if smsbower_key():
        t = _get(SMSBOWER_STUBS_URL, {"api_key": smsbower_key(), "action": "getBalance"})
        if t.startswith("ACCESS_BALANCE:"):
            out["mail"] = t.split(":", 1)[1].strip() + " $"
        else:
            out["mail"] = _human(t)
    if smspool_key():
        out["smspool"] = _solde_smspool(
            _get(SMSPOOL_BALANCE_URL, {"key": smspool_key()}))
    if herosms_key():
        t = _stubs("herosms", "getBalance")
        out["herosms"] = (t.split(":", 1)[1].strip() + " $"
                          if t.startswith("ACCESS_BALANCE:") else _human(t))
    return out


def _solde_smspool(txt: str) -> str:
    """Le solde SMSPool, ou la raison du refus.

    DEUX PIEGES, tous les deux releves en production par le Parc :
    un refus arrive avec un code HTTP 200 -- on lit donc le CORPS, et
    pas le statut ; et « errors » est un TABLEAU d'objets, qui affiche
    « [object Object] » si on le passe tel quel.
    """
    import json as _js
    try:
        j = _js.loads(txt)
    except Exception:
        return _human(txt)
    if not isinstance(j, dict):
        return "réponse illisible"
    try:
        return "%.2f $" % float(j.get("balance"))
    except (TypeError, ValueError):
        pass
    e = j.get("errors")
    if isinstance(e, list) and e and isinstance(e[0], dict):
        e = e[0].get("message") or e[0].get("description")
    return str(j.get("message") or e or j.get("error") or "clé refusée")[:60]


def _get(url, params, timeout=20):
    try:
        r = requests.get(url, params=params, timeout=timeout)
        return r.text.strip()
    except Exception as e:
        # L'exception de requests porte l'adresse ENTIÈRE, clé comprise
        # (« ...?api_key=… ») : relevé à la relecture du 04/11/2026, elle
        # finissait dans les cartes des VA, le journal et l'onglet Réglages.
        texte = str(e)
        for k in ("api_key", "key"):
            v = str((params or {}).get(k) or "")
            if len(v) >= 6:
                texte = texte.replace(v, "***")
        return f"ERR:{type(e).__name__}: {texte[:160]}"


# ---------------------------------------------------------------- SMS (stubs)

def _stubs(provider, action, **params):
    if provider == "smsbower":
        key, url = smsbower_key(), SMSBOWER_STUBS_URL
    elif provider == "herosms":
        key, url = herosms_key(), HEROSMS_URL
    elif provider == "getatext_trust":
        key, url = getatext_trust_key(), GETATEXT_URL
    else:
        key, url = getatext_key(), GETATEXT_URL
    if provider == "getatext_trust" and action in ("getStatus", "setStatus"):
        return _stubs_trust_suivi(key, action, **params)
    if not key:
        return "NO_KEY"
    txt = _get(url, {"api_key": key, "action": action, **params})
    if provider == "herosms":
        return _texte_herosms(txt)
    return txt


#: Réponses qui disent « pas sur ce compte » : un numéro pris avec l'ancienne
#: clé TRUST (remplacée ou retirée pendant qu'il vivait) se lit sur elle.
_PAS_ICI = ("NO_ACTIVATION", "WRONG_ACTIVATION_ID", "BAD_KEY")


def _stubs_trust_suivi(key, action, **params):
    """Code, rendu, fin d'un numéro TRUST : la clé TRUST, puis l'ancienne
    (getatext_trust_api_key_precedente) si celle-ci n'a pas ce numéro. Sans
    ça, changer la clé pendant qu'un numéro vivait le rendait illisible et
    impossible à rendre (relecture du 04/11/2026) : payé pour rien."""
    precedente = _key("getatext_trust_api_key_precedente")
    txt = "NO_KEY"
    if key:
        txt = _get(GETATEXT_URL, {"api_key": key, "action": action, **params})
        if not any(m in txt for m in _PAS_ICI):
            return txt
    if precedente and precedente != key:
        t2 = _get(GETATEXT_URL, {"api_key": precedente, "action": action, **params})
        if not key or not any(m in t2 for m in _PAS_ICI):
            return t2
    return txt


def _texte_herosms(txt):
    """HeroSMS répond « ACCESS_NUMBER:… » quand tout va bien, mais ses refus
    arrivent en JSON : {"title":"BAD_KEY","details":"Unauthorized"}, relevé le
    17/10/2026. Lu tel quel, ce JSON n'était reconnu par rien (ni _human, ni
    get_code) : on le ramène au mot du protocole, le détail derrière."""
    t = (txt or "").strip()
    if not t.startswith("{"):
        return t
    import json as _js
    try:
        j = _js.loads(t)
    except Exception:
        return t
    if isinstance(j, dict) and j.get("title"):
        d = str(j.get("details") or "").strip()
        return str(j["title"]).strip() + (":" + d if d else "")
    return t


def _commander(service, country, cpt=""):
    """Un achat, dans un pays. -> (ok, message|infos, réponses brutes).
    `cpt` « trust » : le compte GetAText TRUST seul, sans repli SMSBower (le
    repli dépenserait le compte principal)."""
    errs, brut = [], []
    if cpt == "trust":
        if not getatext_trust_key():
            return False, "clé GetAText TRUST absente (Réglages › Générateurs SMS)", brut
        txt = _stubs("getatext_trust", "getNumber",
                     service=GETATEXT_SERVICES.get(service, service), country=country)
        brut.append(txt)
        if txt.startswith("ACCESS_NUMBER"):
            p = txt.split(":")
            if len(p) >= 3:
                return True, {"id": p[1], "phone": "+" + p[2].lstrip("+"),
                              "provider": "getatext_trust", "country": country}, brut
        return False, f"GetAText TRUST : {_human(txt)}", brut
    if getatext_key():
        txt = _stubs("getatext", "getNumber",
                     service=GETATEXT_SERVICES.get(service, service), country=country)
        brut.append(txt)
        if txt.startswith("ACCESS_NUMBER"):
            p = txt.split(":")
            if len(p) >= 3:
                return True, {"id": p[1], "phone": "+" + p[2].lstrip("+"),
                              "provider": "getatext", "country": country}, brut
        errs.append(f"GetAText : {_human(txt)}")
    if smsbower_key():
        txt2 = _stubs("smsbower", "getNumber", service=service, country=country)
        brut.append(txt2)
        if txt2.startswith("ACCESS_NUMBER"):
            p2 = txt2.split(":")
            if len(p2) >= 3:
                return True, {"id": p2[1], "phone": "+" + p2[2].lstrip("+"),
                              "provider": "smsbower", "country": country}, brut
        errs.append(f"SMSBower : {_human(txt2)}")
    return False, " | ".join(errs) or "aucune clé SMS configurée (`/smskey`)", brut


def get_number(service="ig", country=None, cpt=""):
    """Commande un numéro (GetAText, fallback SMSBower ; « trust » : le
    compte GetAText TRUST seul, voir compte()).
    -> (True, {id, phone, provider, country}) ou (False, message)."""
    demande = str(country if country is not None else default_country())
    ok, res, brut = _commander(service, demande, cpt)
    if ok or country is not None:
        return ok, res

    # Le pays réglé est à sec. Répondre « aucun numéro dispo » n'aide
    # personne : il faut connaître les codes pays pour s'en sortir, et le
    # message ne dit même pas que le pays est en cause. On demande donc au
    # fournisseur où il lui en reste — c'est une lecture gratuite — et on y
    # va. Uniquement sur un manque de stock : une clé refusée ou un solde
    # vide se reproduiraient à l'identique dans tous les pays.
    if not any("NO_NUMBERS" in (t or "") for t in brut):
        return False, res

    # On ESSAIE les pays dans l'ordre de PAYS, du plus fourni au moins fourni,
    # au lieu de demander d'abord l'inventaire complet. stock() coûte SIX
    # appels HTTP a 20 s de delai chacun, tous faits avant meme de retenter :
    # depuis que le pays reglé est a sec, chaque demande de numero passait par
    # la, et l'attente se comptait en minutes. Un getNumber qui echoue est
    # gratuit et ne coute qu'un aller-retour — le premier pays fourni repond
    # donc tout de suite.
    essayes = {str(demande)}
    for code, _lib in PAYS:
        if code in essayes:
            continue
        essayes.add(code)
        ok2, res2, brut2 = _commander(service, code, cpt)
        if ok2:
            return True, res2
        # Une cle refusee ou un solde vide se reproduiraient a l'identique
        # partout : inutile de faire le tour du monde pour s'en convaincre.
        if not any("NO_NUMBERS" in (t or "") for t in brut2):
            return False, res2
    return False, f"{res} — aucun pays n'a de numéro pour ce service"


def get_number_herosms(service="tw", country="187"):
    """Un numéro HeroSMS, dans CE pays seulement : le propriétaire a choisi
    les États-Unis pour X (17/10/2026), et un repli silencieux vers un autre
    pays donnerait un numéro qu'il n'a pas voulu.
    -> (True, {id, phone, provider, country}) ou (False, message)."""
    txt = _stubs("herosms", "getNumber", service=service, country=str(country))
    if txt.startswith("ACCESS_NUMBER"):
        p = txt.split(":")
        if len(p) >= 3 and p[1] and p[2]:
            return True, {"id": p[1], "phone": "+" + p[2].lstrip("+"),
                          "provider": "herosms", "country": str(country)}
    return False, _human(txt)


def get_number_smsbower(service="tw", country="187", prix_max=None):
    """Un numéro SMSBower, dans CE pays seulement et SANS GetAText devant :
    les numéros X de TRUST TWITTER et POLE TWITTER FR (propriétaire,
    11/12/2026 : « SMS Bower à la place de SMS Hero »).

    `prix_max` (dollars) : SMSBower est une place de marché — relevé le
    11/12/2026 pour X aux États-Unis, de 0,05 $ à 0,50 $ le numéro selon le
    vendeur. Sans plafond, rien ne dit lequel est pris. Vérifié le même jour :
    `maxPrice` sous le prix le plus bas rend NO_NUMBERS, au-dessus il achète.

    `country` peut être une LISTE, dans l'ordre voulu (POLE TWITTER FR,
    propriétaire, 11/12/2026 : « des numéros FR si possible, sinon des numéros
    US ou UK ») : le pays suivant n'est essayé que sur un manque de stock —
    une clé refusée ou un solde vide se répéteraient partout. Le pays du
    numéro rendu est dans « country » : c'est lui que la carte affiche.
    -> (True, {id, phone, provider, country}) ou (False, message)."""
    pays = [str(c) for c in (country if isinstance(country, (list, tuple)) else [country]) if str(c)]
    txt = "NO_NUMBERS"
    for code in pays:
        params = {"service": service, "country": code}
        if prix_max:
            params["maxPrice"] = str(prix_max)
        txt = _stubs("smsbower", "getNumber", **params)
        if txt.startswith("ACCESS_NUMBER"):
            p = txt.split(":")
            if len(p) >= 3 and p[1] and p[2]:
                return True, {"id": p[1], "phone": "+" + p[2].lstrip("+"),
                              "provider": "smsbower", "country": code}
        if not txt.startswith("NO_NUMBERS"):
            break
    if prix_max and txt.startswith("NO_NUMBERS"):
        # « change de pays » serait faux : c'est le plafond qui ferme la porte.
        return False, f"aucun numéro à {prix_max} $ ou moins en ce moment (réessaie)"
    return False, _human(txt)


def get_code(activation_id, provider="getatext"):
    """-> ('code', '1234') | ('wait', '') | ('cancel', '') | ('error', msg)."""
    txt = _stubs(provider, "getStatus", id=str(activation_id))
    if txt.startswith("STATUS_OK"):
        code = txt.split(":", 1)[1] if ":" in txt else ""
        return "code", code.replace(" ", "").strip()
    # Avec ou sans « :<code> » : apres un « Nouveau code » (statut 3), le
    # fournisseur repond STATUS_WAIT_RETRY:<ancien code> en attendant le
    # suivant. L'egalite stricte classait cette attente en erreur : au bout
    # de 5 tours, l'ecoute s'arretait sur « ❌ STATUS_WAIT_RETRY:… ».
    if txt.startswith(("STATUS_WAIT_CODE", "STATUS_WAIT_RETRY", "STATUS_WAIT_RESEND")):
        return "wait", ""
    if txt == "STATUS_CANCEL":
        return "cancel", ""
    return "error", _human(txt)


def retry(activation_id, provider="getatext"):
    """Redemande un NOUVEAU code sur le MÊME numéro (status 3)."""
    txt = _stubs(provider, "setStatus", id=str(activation_id), status="3")
    return (txt in ("ACCESS_RETRY_GET", "STATUS_WAIT_CODE")), _human(txt)


def finish(activation_id, provider="getatext"):
    return _stubs(provider, "setStatus", id=str(activation_id), status="6")


def cancel(activation_id, provider="getatext"):
    txt = _stubs(provider, "setStatus", id=str(activation_id), status="8")
    return (txt == "ACCESS_CANCEL"), _human(txt)


# ------------------------------------------------------------- MAIL (SMSBower)

def _mail(endpoint, **params):
    key = smsbower_key()
    if not key:
        return {"status": 0, "error": "aucune clé SMSBower (`/smskey`)"}
    import json as _js
    txt = _get(f"{MAIL_BASE}/{endpoint}", {"api_key": key, **params})
    try:
        return _js.loads(txt)
    except Exception:
        return {"status": 0, "error": txt[:180]}


def _rupture_mail(erreur) -> bool:
    """SMSBower n'a plus d'adresse de ce domaine. Rien d'autre : apres un delai
    depasse, l'achat a pu partir, en demander un deuxieme le paierait deux fois ;
    un solde vide ou une cle refusee vaut pour tous les domaines."""
    t = str(erreur or "").lower()
    return not t.startswith("err:") and any(k in t for k in (
        "no mails yet", "no mails", "no mail available", "out of stock", "pas de mail dispo"))


def get_mail(service="ig", domain=None):
    """Commande une adresse mail. -> (True, {id, mail, stale}) ou (False, msg).
    `stale` = code déjà présent dans la boîte AVANT l'inscription : il doit être
    ignoré au polling (SMSBower recycle des adresses).
    Sans `domain` : Gmail, puis MAIL_REPLIS si Gmail est en rupture."""
    domaines = (domain,) if domain else (MAIL_DOMAIN, *MAIL_REPLIS.get(service, ()))
    d, pris = {}, ""
    for pris in domaines:
        d = _mail("getActivation", service=service, domain=pris) or {}
        if d.get("status") != 0 and d.get("mailId"):
            break
        erreur = str(d.get("error") or d.get("message") or "pas de mail dispo")
        if domain or not _rupture_mail(erreur):
            return False, erreur
        print(f"[numgen] mail {service} : plus de {pris} chez SMSBower ({erreur[:80]})", flush=True)
    else:
        return False, MAIL_RUPTURE
    stale = ""
    chk = _mail("getCode", mailId=str(d["mailId"]))
    if isinstance(chk, dict):
        stale = str(chk.get("code") or "").strip()
    return True, {"id": str(d["mailId"]), "mail": str(d.get("mail") or ""),
                  "stale": stale}


def get_mail_code(mail_id, stale=""):
    """-> ('code', '1234') | ('wait', '') | ('error', msg)."""
    d = _mail("getCode", mailId=str(mail_id))
    if isinstance(d, dict) and d.get("status") != 0:
        code = str(d.get("code") or "").replace(" ", "").strip()
        if code and code != (stale or ""):
            return "code", code
        return "wait", ""
    msg = str((d or {}).get("error") or "").lower()
    if any(k in msg for k in ("not been received", "not received", "no code",
                              "wait", "try again", "no mails yet")):
        return "wait", ""
    return "error", str((d or {}).get("error") or "erreur inconnue")


def mail_finish(mail_id):
    return _mail("setStatus", mailId=str(mail_id), status="6")


def mail_cancel(mail_id):
    return _mail("setStatus", mailId=str(mail_id), status="8")


_MSG = {
    "NO_KEY": "aucune clé API configurée (`/smskey`)",
    "BAD_KEY": "clé API refusée",
    "NO_BALANCE": "solde insuffisant",
    "NO_NUMBERS": "aucun numéro dispo (réessaie ou change de pays)",
    "NO_ACTIVATION": "activation inconnue (déjà terminée ?)",
    "WRONG_SERVICE": "service inconnu chez ce fournisseur",
    "BANNED": "compte bloqué par le fournisseur",
    "EARLY_CANCEL_DENIED": "annulation trop tôt — attends ~2 min",
    # Les mots de HeroSMS (relevés le 17/10/2026)
    "BAD_API_KEY": "clé API refusée",
    "NOT_FOUND": "activation inconnue (déjà terminée ?)",
    "SERVICE_NOT_AVAILABLE": "service indisponible chez ce fournisseur",
}


def _human(txt):
    t = (txt or "").strip()
    return _MSG.get(t.split(":")[0], t or "réponse vide")


#: « Redemander un code » refuse par le fournisseur. Un nouveau SMS (statut 3)
#: ne se demande qu'APRES un premier code : avant, GetAText repond
#: NO_ACTIVATION et SMSBower BAD_STATUS, a chaque fois (396 refus sur 414
#: clics du 05 au 11/11/2026). Le panneau ecrivait alors « ❌ activation
#: inconnue (déjà terminée ?) » sous un numero bien vivant : sur 181 refus
#: suivis au journal, 94 numeros ont ete jetes dans les 30 s, alors que 28
#: des 50 gardes ont recu leur code dans la minute.
SOUCI_PAS_ENCORE = ("⏳ Pas encore de SMS. Redemande le code dans l'appli "
                    "(par SMS) : il s'affichera ici.")
#: Le meme refus sur un numero qui a deja son code, ou qui a depasse sa duree :
#: il est clos chez le fournisseur (un « Nouveau code » sur quatre, cliques
#: 31 min apres la prise en mediane). « activation inconnue » ne disait pas
#: au VA qu'il fallait en prendre un autre.
SOUCI_FERME = "⌛ Ce numéro ne reçoit plus de code (expiré). Prends-en un autre."


def souci_redemander(msg, attend) -> str:
    """La ligne du panneau quand le fournisseur refuse un nouveau code.

    `attend` : le numero vit et son premier code n'est pas encore arrive --
    le refus ne dit alors rien de lui. Un refus d'une autre nature (cle,
    reseau, solde) reste montre tel quel."""
    brut = " ".join(str(msg or "").split())
    tete = brut.split(":")[0]
    inconnue = (brut == _MSG["NO_ACTIVATION"]
                or tete in ("NO_ACTIVATION", "NOT_FOUND", "WRONG_ACTIVATION_ID"))
    if attend and (inconnue or tete == "BAD_STATUS"):
        return SOUCI_PAS_ENCORE
    if inconnue:
        return SOUCI_FERME
    return "❌ %s" % (brut or "réponse vide")


# ------------------------------------------------------- ALERTE AU STAFF
# Un service à sec ne se lisait que dans le panneau du VA : du 16 au 20/10/2026,
# huit VA du serveur Spam ont reçu « Insufficient balance » de SMSBower, et
# aucun mail n'est parti depuis le 13/10 sans que personne ne le sache. Le
# staff est désormais prévenu UNE fois par panne, dans le 📊・debrief-day du
# serveur Spam -- là où part déjà le récap des numéros (choix du propriétaire,
# 21/10/2026). Recharger ou remplir reste à lui.
# Une fois, c'était trop peu : le 11/11/2026, HeroSMS était à sec et le coffre
# Outlook vide depuis plus de huit jours, 55 VA refusés, et l'unique message
# du premier jour était loin dans le salon. Une panne qui DURE est donc redite,
# une fois par jour au plus (propriétaire, 11/11/2026), au refus suivant : le
# rappel dit depuis quand, et combien de VA ont été refusés entre-temps.

ALERTES_FICHIER = pathlib.Path(__file__).resolve().parent / "data" / "numgen_alertes.json"
#: Serveur Spam > 📊・debrief-day, posté par le bot admin (le même que le récap).
#: Youl4b SEUL, même quand la panne touche un VA de YouCham : le solde est
#: commun, l'alerte au staff part une fois, d'un seul endroit.
ALERTES_SALON = "1553627411680338153"
_VERROU_ALERTES = threading.Lock()
#: Une panne déjà dite est redite au plus une fois par ce délai.
RAPPEL_ALERTE_S = 24 * 3600
#: {clé: heure du dernier message parti} — la mémoire du processus, en plus
#: du fichier : si le fichier ne peut pas être écrit (disque plein le
#: 06/11/2026, fichier rendu illisible par root), le message ne repart pas à
#: chaque refus mais au plus une fois par RAPPEL_ALERTE_S.
_DERNIER_MESSAGE: dict = {}
#: Les clés dont un message est en train de partir. Il part HORS du verrou :
#: le POST peut durer 20 s, et fin_alerte est appelée sur la boucle du bot
#: (cogs/numeros) — tenir le verrou pendant l'envoi la gelait.
_EN_COURS: set = set()
#: {clé: nombre de levées} : une panne levée (fin_alerte) PENDANT l'envoi
#: n'est pas réinscrite après coup.
_LEVEES: dict = {}

#: Les mots d'un solde vide : SMSBower (mail, en JSON) écrit « Insufficient
#: balance », le protocole stubs NO_BALANCE, que _human traduit.
_MOTS_CREDIT = ("insufficient balance", "no_balance", "solde insuffisant",
                "not enough balance", "low balance")


def sans_credit(msg) -> bool:
    """Le refus vient-il d'un solde vide ? Avec deux fournisseurs essayés
    (« GetAText : … | SMSBower : … »), TOUS doivent l'être : l'un à sec et
    l'autre en rupture de stock, recharger ne suffirait pas."""
    parts = [p for p in str(msg or "").lower().split("|") if p.strip()]
    return bool(parts) and all(any(k in p for k in _MOTS_CREDIT) for p in parts)


def _alertes() -> dict:
    d = safe_json.load(ALERTES_FICHIER, default={}) or {}
    return d if isinstance(d, dict) else {}


def _poster_alerte(texte: str):
    """Un message texte dans ALERTES_SALON, par REST : appelable depuis les
    fils du site (Twitter) comme depuis le bot. -> (ok, raison)."""
    tok = (os.getenv("DISCORD_ADMIN_TOKEN") or "").strip()
    if not tok:
        return False, "DISCORD_ADMIN_TOKEN absent"
    try:
        r = requests.post(
            f"https://discord.com/api/v10/channels/{ALERTES_SALON}/messages",
            headers={"Authorization": "Bot " + tok, "User-Agent": "DiscordBot (youl4b, 1.0)"},
            json={"content": texte[:1900], "allowed_mentions": {"parse": []}}, timeout=20)
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:160]}"
    if r.status_code in (200, 201):
        return True, ""
    return False, f"HTTP {r.status_code} {r.text[:160]}"


def _en_production() -> bool:
    """La machine qui poste sur Discord : VA_MACHINE_PROD n'est posé que dans
    le .env du VPS. Remplacé dans les tests."""
    return os.environ.get("VA_MACHINE_PROD") == "1"


def _texte_rappel(texte: str, depuis: int, refus) -> str:
    """Le rappel d'une panne qui dure : depuis quand (date de Paris), combien
    de refus depuis le dernier message, puis le texte de la panne. `refus`
    None : la panne a été dite avant qu'on compte les refus."""
    tete = "⏰ **Rappel — toujours en panne**"
    if depuis:
        try:
            import datetime as _dt
            from zoneinfo import ZoneInfo
            quand = _dt.datetime.fromtimestamp(depuis, ZoneInfo("Europe/Paris")).strftime("%d/%m")
        except Exception:                                    # noqa: BLE001
            quand = time.strftime("%d/%m", time.localtime(depuis))
        jours = max(1, int((time.time() - depuis) // 86400))
        tete += f" depuis le {quand} ({jours} jour{'s' if jours > 1 else ''})"
    tete += (" : des VA sont encore refusés." if refus is None
             else f" : {refus} refus depuis le dernier message.")
    return (tete + "\n" + texte)[:1900]


def alerter_staff(cle: str, texte: str) -> str:
    """Prévient le staff d'une panne (`cle` : « credit:mail », « outlook:vide »…)
    au premier refus, puis la REDIT une fois par jour au plus tant qu'elle
    dure (RAPPEL_ALERTE_S), au refus suivant. Retenu dans
    data/numgen_alertes.json (un redémarrage ne le redit pas) et dans la
    mémoire du processus (une écriture ratée ne le fait pas redire à chaque
    refus). Rend « envoye » (premier message ou rappel parti), « deja » (dit il
    y a moins d'un jour, ou en train de partir), ou la raison de l'échec du
    PREMIER message -- rien n'est alors retenu, le refus suivant réessaie. Un
    rappel qui ne part pas rend « deja » : le staff a bien été prévenu, et le
    rappel repart au refus suivant.

    Hors de la machine de production (VA_MACHINE_PROD absent), rien ne part
    et rien n'est écrit : les suites de tests passent par ici avec le vrai
    data/."""
    with _VERROU_ALERTES:
        if cle in _EN_COURS:
            return "deja"
        dernier = float(_DERNIER_MESSAGE.get(cle) or 0)
        d = _alertes()
        rappel = cle in d
        if rappel:
            if not _en_production():
                return "deja"
            f = d[cle] if isinstance(d[cle], dict) else {}
            depuis = int(f.get("le") or 0)
            # une fiche d'avant le 11/11/2026 n'a pas de compteur : ses refus
            # passés ne sont pas connus, le premier rappel ne donne pas de nombre
            compte = "refus" in f
            refus = int(f.get("refus") or 0) + 1
            f["refus"] = refus
            d[cle] = f
            safe_json.write(ALERTES_FICHIER, d)              # le refus est compté, quoi qu'il arrive
            if time.time() - max(int(f.get("rappel") or depuis), dernier) < RAPPEL_ALERTE_S:
                return "deja"
            message = _texte_rappel(texte, depuis, refus if compte else None)
        else:
            if not _en_production():
                return "hors production"
            if time.time() - dernier < RAPPEL_ALERTE_S:
                return "deja"                                # parti, mais le fichier ne l'a pas gardé
            message = texte
        _EN_COURS.add(cle)
        levees = _LEVEES.get(cle, 0)
    try:
        ok, pourquoi = _poster_alerte(message)
    except Exception as e:                                   # noqa: BLE001
        ok, pourquoi = False, f"{type(e).__name__}: {str(e)[:160]}"
    with _VERROU_ALERTES:
        _EN_COURS.discard(cle)
        if not ok:
            if rappel:
                print(f"[numgen] rappel de l'alerte « {cle} » NON envoyé : {pourquoi}", flush=True)
                return "deja"
            print(f"[numgen] alerte staff « {cle} » NON envoyée : {pourquoi}", flush=True)
            return pourquoi or "refus"
        if _LEVEES.get(cle, 0) != levees:
            # le service est revenu pendant l'envoi : rien à inscrire
            return "envoye"
        maintenant = int(time.time())
        _DERNIER_MESSAGE[cle] = maintenant
        d = _alertes()                                       # relu : un autre fil a pu l'écrire
        if rappel:
            f = d[cle] if isinstance(d.get(cle), dict) else {}
            f.update(rappel=maintenant, rappels=int(f.get("rappels") or 0) + 1, refus=0, texte=texte[:300])
            if not f.get("le"):
                f["le"] = maintenant
            d[cle] = f
        else:
            d[cle] = {"le": maintenant, "texte": texte[:300]}
        if not safe_json.write(ALERTES_FICHIER, d):
            print(f"[numgen] alerte staff « {cle} » {'redite' if rappel else 'envoyée'} mais NON retenue "
                  f"dans {ALERTES_FICHIER.name} : ce processus ne la redira pas avant demain, un "
                  f"redémarrage la redirait au prochain refus", flush=True)
        elif rappel:
            print(f"[numgen] alerte staff « {cle} » redite ({refus} refus depuis le dernier message)",
                  flush=True)
        else:
            print(f"[numgen] alerte staff « {cle} » envoyée", flush=True)
        return "envoye"


def fin_alerte(cle: str) -> bool:
    """Le service est revenu (un mail livré, une adresse donnée) : la
    prochaine panne sera redite. Rend True si une alerte était en cours."""
    with _VERROU_ALERTES:
        _LEVEES[cle] = _LEVEES.get(cle, 0) + 1
        _DERNIER_MESSAGE.pop(cle, None)
        d = _alertes()
        if cle not in d:
            return False
        d.pop(cle, None)
        safe_json.write(ALERTES_FICHIER, d)
    print(f"[numgen] « {cle} » : service revenu, la prochaine panne sera redite", flush=True)
    return True


def enregistrer_cle_trust(valeur: str) -> tuple:
    """La clé du compte GetAText TRUST, testée AVANT d'être gardée (une clé
    refusée remplacerait une clé peut-être encore bonne). GetAText injoignable
    n'empêche pas de la garder. "" la retire : les serveurs TRUST repartent
    sur le compte principal. -> (ok, message), jamais la clé en clair."""
    v = (valeur or "").strip()
    avant = getatext_trust_key()
    if not v:
        _garder_precedente(avant)
        set_keys(getatext_trust="")
        if getatext_trust_key():
            return False, ("Une clé TRUST reste posée dans .env (GETATEXT_TRUST_API_KEY) : "
                           "c'est là qu'il faut la retirer.")
        return True, ("Clé GetAText TRUST retirée : TRUST INSTAGRAM et THREADS achètent sur le "
                      "compte principal. Les numéros déjà pris sur l'ancien compte restent lus et rendus.")
    if len(v) < 16 or len(v) > 120 or any(c.isspace() for c in v):
        return False, "Clé vide ou mal copiée : colle-la en entier, sans espace."
    if v == getatext_key():
        return False, "C'est la clé du compte principal : il faut celle du NOUVEAU compte GetAText."
    t = _get(GETATEXT_URL, {"api_key": v, "action": "getBalance"})
    if t.startswith("BAD_KEY") or "BAD_KEY" in t:
        return False, "GetAText refuse cette clé (BAD_KEY)."
    if avant and avant != v:
        _garder_precedente(avant)
    set_keys(getatext_trust=v)
    if getatext_trust_key() != v:
        return False, ("Clé non enregistrée (écriture impossible dans data/, ou une autre clé dans "
                       ".env : GETATEXT_TRUST_API_KEY) : l'ancienne reste en service.")
    fin = v[-4:]
    if t.startswith("ACCESS_BALANCE:"):
        return True, f"Clé GetAText TRUST enregistrée (…{fin}), solde {t.split(':', 1)[1].strip()} $."
    return True, f"Clé enregistrée (…{fin}), mais GetAText n'a pas répondu au test : {_human(t)}"


def enregistrer_cle_smsbower(valeur: str) -> tuple:
    """La clé SMSBower posée depuis le site (Réglages › Générateurs SMS).
    Propriétaire, 05/11/2026 : « donne-moi juste un lien à mettre » plutôt que
    /smskey. Testée AVANT d'être gardée (getBalance) : une clé refusée
    remplacerait une clé peut-être encore bonne. SMSBower injoignable
    n'empêche pas de la garder. -> (ok, message), jamais la clé en clair."""
    v = (valeur or "").strip()
    if len(v) < 16 or len(v) > 120 or any(c.isspace() for c in v):
        return False, "Clé vide ou mal copiée : colle-la en entier, sans espace."
    t = _get(SMSBOWER_STUBS_URL, {"api_key": v, "action": "getBalance"})
    if "BAD_KEY" in t:
        return False, "SMSBower refuse cette clé (BAD_KEY)."
    set_keys(smsbower=v)
    if smsbower_key() != v:
        return False, ("Clé non enregistrée (écriture impossible dans data/) : "
                       "l'ancienne reste en service.")
    fin = v[-4:]
    if t.startswith("ACCESS_BALANCE:"):
        return True, f"Clé SMSBower enregistrée (…{fin}), solde {t.split(':', 1)[1].strip()} $."
    return True, f"Clé SMSBower enregistrée (…{fin}), mais SMSBower n'a pas répondu au test : {_human(t)}"


def _garder_precedente(cle: str) -> None:
    """L'ancienne clé TRUST, gardée pour lire et rendre les numéros pris avec
    elle (_stubs_trust_suivi) ; jamais montrée."""
    if not cle:
        return
    c = _cfg()
    c["getatext_trust_api_key_precedente"] = cle
    try:
        safe_json.write(_FILE, c, indent=2)
    except Exception:
        pass
