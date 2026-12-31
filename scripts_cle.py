# -*- coding: utf-8 -*-
"""scripts_cle.py — le verrou de l'écran Scripts : l'empreinte (Touch ID) du
propriétaire, par une passkey WebAuthn liée à son appareil.

Propriétaire, 30/12/2026 (vocal) : « quand je veux ouvrir le bouton script…
il y a uniquement mon doigt qui peut le débloquer pour l'instant… je te dis si
un jour je veux retirer. Pour éviter des fuites. »

Le contrôle est côté serveur. Cacher le bouton ne servait à rien : les routes
/scripts/* répondaient à qui avait une session admin. Tant que le verrou est
mis, elles exigent ici :
  1. la session du compte propriétaire (`samaali`), et
  2. un jeton court, remis après une signature WebAuthn valide de SA clé.

Propriétaire, 30/12/2026 (vocal) : « Je veux que mon empreinte dure pendant
7 jours ». Le jeton vit donc 7 jours, et il survit aux redémarrages du bot :
avant, chaque mise en ligne refermait Scripts. Sur disque
(data/scripts_jetons.json), on ne garde que l'empreinte SHA-256 du jeton,
pas le jeton : une copie de ce fichier ne rouvre rien. Le jeton reste lié au
compte ET à la session de connexion (son « sid ») : recopié ailleurs, il ne
vaut rien. Pour tout refermer d'un coup : supprimer ce fichier sur le VPS
puis redémarrer, ou basculer l'interrupteur.

Le 31/12/2026, l'empreinte était encore redemandée à chaque page (« à chaque
fois je dois le mettre »), pour deux raisons. Dessiner l'onglet refermait le
verrou, et il se redessine après chaque rechargement de la page. Et le jeton
vivait dans la session Flask, que le site renvoie en entier à CHAQUE
réponse (« se souvenir de moi ») : une demande partie avant le doigt et
arrivée après remettait la session d'avant, sans lui (dix jetons sur disque
pour deux sessions). Il a maintenant son cookie à lui, que seuls « ouvrir » et
« fermer » écrivent.

Gardé dans data/scripts_cle.json : l'interrupteur et la clé PUBLIQUE de
chaque passkey enregistrée. Rien de secret : la clé privée ne quitte jamais
l'appareil.

Si l'appareil est perdu : sur le VPS, passer `actif` à false dans ce fichier
(le verrou tombe) ou vider `cles` (on réenregistre une empreinte).

La vérification est faite ici, sans bibliothèque WebAuthn : `cryptography`
est déjà dans le venv du VPS (49.0) et une passkey Apple ne demande qu'ES256.
RS256 est accepté aussi, pour une clé Windows Hello ou une clé USB.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

BOT_DIR = Path(__file__).resolve().parent
FICHIER = BOT_DIR / "data" / "scripts_cle.json"
#: Les jetons ouverts, par empreinte SHA-256 (jamais le jeton lui-même).
FICHIER_JETONS = BOT_DIR / "data" / "scripts_jetons.json"

#: Le compte propriétaire (web_upload._NOMS_RESERVES, _est_proprietaire).
PROPRIETAIRE = "samaali"
#: Sans un geste pendant ce temps, l'empreinte est redemandée. Il l'a voulue
#: valable 7 jours (30/12) : avant, 30 min.
INACTIF_S = 7 * 86400
#: Et au plus tard après ce temps, même s'il travaille sans arrêt (avant, 4 h).
MAX_S = 7 * 86400
#: Retirer le verrou ou ajouter une clé vaut pour toujours : le doigt de
#: maintenant, pas celui d'il y a six jours.
FRAIS_S = 300
#: Un défi non utilisé expire : il ne sert qu'à la fenêtre Touch ID ouverte.
DEFI_S = 180
#: Au-delà, les plus vieux défis en attente tombent (un onglet qui boucle ne
#: remplit pas la mémoire).
DEFIS_MAX = 20

ES256, RS256 = -7, -257


class Refus(Exception):
    """Une demande refusée, avec le mot à montrer."""


_VERROU = threading.RLock()
#: défi (b64url) -> (compte, "creer" | "ouvrir", expiration)
_DEFIS: Dict[str, Tuple[str, str, float]] = {}
#: sha256(jeton) -> {"u": compte, "sid": session, "t0": début, "vu": dernier geste}
_JETONS: Dict[str, Dict[str, Any]] = {}
_CHARGES = False


def _h(jeton: str) -> str:
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


def _charger() -> None:
    """Relit les jetons du disque au premier usage après un démarrage. Le
    dernier geste n'est pas écrit à chaque requête : relu, il vaut le début
    (INACTIF_S = MAX_S, rien n'est perdu)."""
    global _CHARGES
    with _VERROU:
        if _CHARGES:
            return
        _CHARGES = True
        # fichier supprimé = tout refermer : safe_json remettait sa copie .prev,
        # et avec elle les jetons d'avant
        d = safe_json.load(FICHIER_JETONS, {}) if FICHIER_JETONS.exists() else {}
        now = time.time()
        for k, v in (d.items() if isinstance(d, dict) else []):
            try:
                t0 = float(v["t0"])
                j = {"u": str(v["u"]), "sid": str(v["sid"]), "t0": t0, "vu": max(t0, float(v.get("vu") or t0))}
            except Exception:
                continue
            if isinstance(k, str) and len(k) == 64 and now - j["t0"] <= MAX_S and now - j["vu"] <= INACTIF_S:
                _JETONS.setdefault(k, j)


def _sauver() -> None:
    # écrit sous le verrou : deux ouvertures en même temps, la copie la plus
    # ancienne passait parfois en dernier et un jeton manquait au redémarrage
    with _VERROU:
        try:
            safe_json.write(FICHIER_JETONS, {k: dict(v) for k, v in _JETONS.items()})
        except Exception as e:
            # sans le fichier, le jeton marche encore jusqu'au prochain redémarrage
            print(f"[scripts-cle] jetons non écrits : {e!r}", flush=True)


# --- base64url, comme WebAuthn les écrit (sans « = »)

def b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def b64d(s: Any) -> bytes:
    if not isinstance(s, str) or len(s) > 20000:
        raise Refus("Réponse de l'appareil illisible.")
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except Exception:
        raise Refus("Réponse de l'appareil illisible.")


# --- CBOR, juste ce que WebAuthn envoie (attestationObject, clé COSE)

def _cbor(b: bytes, i: int = 0, prof: int = 0) -> Tuple[Any, int]:
    if prof > 8 or i >= len(b):
        raise Refus("Réponse de l'appareil illisible.")
    t, info = b[i] >> 5, b[i] & 31
    i += 1
    if info < 24:
        n = info
    elif info in (24, 25, 26, 27):
        k = 1 << (info - 24)
        if i + k > len(b):
            raise Refus("Réponse de l'appareil illisible.")
        n = int.from_bytes(b[i:i + k], "big")
        i += k
    else:
        raise Refus("Réponse de l'appareil illisible.")
    if t == 0:
        return n, i
    if t == 1:
        return -1 - n, i
    if t in (2, 3):
        if i + n > len(b):
            raise Refus("Réponse de l'appareil illisible.")
        v = b[i:i + n]
        return (v if t == 2 else v.decode("utf-8")), i + n
    if t == 4:
        l = []
        for _ in range(n):
            x, i = _cbor(b, i, prof + 1)
            l.append(x)
        return l, i
    if t == 5:
        d = {}
        for _ in range(n):
            k, i = _cbor(b, i, prof + 1)
            v, i = _cbor(b, i, prof + 1)
            d[k] = v
        return d, i
    if t == 7 and info in (20, 21, 22):
        return {20: False, 21: True, 22: None}[info], i
    raise Refus("Réponse de l'appareil illisible.")


# --- le fichier

_ABSENT = object()


def lire() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, _ABSENT)
    if d is _ABSENT or not isinstance(d, dict):
        # Fichier présent mais illisible (tronqué, écrit par root en 0600) :
        # le lire comme « aucune clé » laissait un mot de passe volé
        # enregistrer SA clé sans le doigt. Illisible = fermé, rien ne s'ajoute.
        illisible = d is not _ABSENT or FICHIER.exists() or FICHIER.with_suffix(FICHIER.suffix + ".prev").exists()
        d = {"illisible": True} if illisible else {}
    # absent = verrou mis : c'est l'état voulu dès la mise en ligne
    d["actif"] = d.get("actif") is not False or bool(d.get("illisible"))
    d["cles"] = [c for c in (d.get("cles") or []) if isinstance(c, dict) and c.get("id") and c.get("cle")]
    return d


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write(FICHIER, d)


# --- qui est là

def _rp(hote: str) -> str:
    """L'identifiant de site de la passkey : l'hôte sans port ni « www. ».
    youl4b.com et www.youl4b.com ouvrent ainsi avec la même empreinte."""
    h = (hote or "").split(":")[0].strip().lower()
    return h[4:] if h.startswith("www.") else h


def _origine_ok(origine: str, rp: str) -> bool:
    o = (origine or "").lower()
    if o.startswith("https://"):
        h = o[8:].split("/")[0].split(":")[0]
    elif o.startswith("http://"):
        h = o[7:].split("/")[0].split(":")[0]
        if h not in ("localhost", "127.0.0.1"):   # en clair : seulement sur ce Mac
            return False
    else:
        return False
    return h == rp or h == "www." + rp


def _jeton_valide(jeton: Any, compte: str, sid: str, toucher: bool = True) -> bool:
    if not isinstance(jeton, str) or not jeton:
        return False
    _charger()
    now, k = time.time(), _h(jeton)
    with _VERROU:
        j = _JETONS.get(k)
        # lié au compte ET à la session de connexion : recopié dans une autre
        # session du même compte, il ne vaut rien
        if not j or j["u"] != compte or j["sid"] != sid or now - j["vu"] > INACTIF_S or now - j["t0"] > MAX_S:
            if _JETONS.pop(k, None) is not None:
                _sauver()
            return False
        if toucher:
            j["vu"] = now
    return True


def _nettoyer() -> None:
    now = time.time()
    with _VERROU:
        for k in [k for k, v in _DEFIS.items() if v[2] < now]:
            _DEFIS.pop(k, None)
        for k in sorted(_DEFIS, key=lambda k: _DEFIS[k][2])[:max(0, len(_DEFIS) - DEFIS_MAX + 1)]:
            _DEFIS.pop(k, None)
        vieux = [k for k, v in _JETONS.items() if now - v["vu"] > INACTIF_S or now - v["t0"] > MAX_S]
        for k in vieux:
            _JETONS.pop(k, None)
    if vieux:
        _sauver()


class Verrou:
    """Branché sur Flask par register() de scripts_site. `compte` rend le nom du
    compte connecté si c'est le propriétaire, sinon "". `jeton()` rend celui du
    navigateur, `jeton(j)` le lui remet, `jeton("")` le lui reprend."""

    #: Le cookie du jeton : à lui seul, pas dans la session (voir en tête).
    COOKIE = "scripts_jeton"

    def __init__(self, compte, session, hote, jeton):
        self._compte, self._session, self._hote, self._jeton = compte, session, hote, jeton

    # -- l'état

    def proprio(self) -> str:
        try:
            return self._compte() or ""
        except Exception:
            return ""

    def actif(self) -> bool:
        return lire()["actif"]

    def _sid(self) -> str:
        s = self._session()
        return str(s.get("sid") or s.get("session_id") or "")

    def ouvert(self, toucher: bool = True) -> bool:
        """Vrai si les routes /scripts/* peuvent répondre à cette session."""
        if not self.actif():
            return True
        u = self.proprio()
        return bool(u) and _jeton_valide(self._jeton(), u, self._sid(), toucher)

    def _frais(self) -> bool:
        """Le doigt vient d'être posé dans ce navigateur, verrou mis ou retiré."""
        u, j = self.proprio(), self._jeton()
        return bool(u) and _jeton_valide(j, u, self._sid(), False) and time.time() - _JETONS.get(_h(j), {"t0": 0})["t0"] <= FRAIS_S

    def etat(self) -> Dict[str, Any]:
        d, u = lire(), self.proprio()
        return {"actif": d["actif"], "proprio": bool(u), "cles": len(d["cles"]) if u else 0,
                "ouvert": self.ouvert(toucher=False), "inactif_min": INACTIF_S // 60}

    def fermer(self) -> None:
        j = self._jeton()
        if j:
            self._jeton("")
            _charger()
            with _VERROU:
                parti = _JETONS.pop(_h(j), None) is not None
            if parti:
                _sauver()

    def _ouvrir(self, u: str) -> None:
        self.fermer()
        j = secrets.token_urlsafe(32)
        now = time.time()
        _charger()
        with _VERROU:
            _JETONS[_h(j)] = {"u": u, "sid": self._sid(), "t0": now, "vu": now}
        _sauver()
        self._jeton(j)

    def _exiger(self) -> str:
        u = self.proprio()
        if not u:
            raise Refus("Scripts est réservé au propriétaire.")
        if lire().get("illisible"):
            raise Refus("Le fichier du verrou est illisible sur le serveur : Scripts reste fermé.")
        return u

    # -- le défi : ce que navigator.credentials reçoit

    def defi(self, quoi: str) -> Dict[str, Any]:
        u = self._exiger()
        _nettoyer()
        d, rp = lire(), _rp(self._hote())
        if quoi == "creer":
            # une deuxième clé ne s'ajoute qu'avec la première : sinon un mot
            # de passe volé suffirait à enregistrer SON empreinte à lui
            if d["cles"] and not self._frais():
                raise Refus("Une empreinte est déjà enregistrée. Ouvre d'abord avec elle.")
        elif quoi == "ouvrir":
            if not [c for c in d["cles"] if c.get("rp") == rp]:
                raise Refus("Aucune empreinte enregistrée pour ce site.")
        else:
            raise Refus("Demande inconnue.")
        c = b64e(secrets.token_bytes(32))
        with _VERROU:
            _DEFIS[c] = (u, quoi, time.time() + DEFI_S)
        mes = [{"type": "public-key", "id": x["id"]} for x in d["cles"] if x.get("rp") == rp]
        if quoi == "creer":
            return {"publicKey": {
                "challenge": c, "rp": {"id": rp, "name": "YouL4b"},
                "user": {"id": b64e(hashlib.sha256(("youl4b-scripts:" + u).encode()).digest()[:16]), "name": u, "displayName": u},
                "pubKeyCredParams": [{"type": "public-key", "alg": ES256}, {"type": "public-key", "alg": RS256}],
                "authenticatorSelection": {"authenticatorAttachment": "platform", "userVerification": "required",
                                           "residentKey": "preferred", "requireResidentKey": False},
                "attestation": "none", "timeout": DEFI_S * 1000, "excludeCredentials": mes}}
        return {"publicKey": {"challenge": c, "rpId": rp, "allowCredentials": mes,
                              "userVerification": "required", "timeout": DEFI_S * 1000}}

    def _client(self, cdj: bytes, type_: str, quoi: str, u: str) -> None:
        try:
            cd = json.loads(cdj.decode("utf-8"))
        except Exception:
            raise Refus("Réponse de l'appareil illisible.")
        if not isinstance(cd, dict) or cd.get("type") != type_:
            raise Refus("Réponse de l'appareil illisible.")
        c = str(cd.get("challenge") or "")
        with _VERROU:
            x = _DEFIS.pop(c, None)            # un défi ne sert qu'une fois
        if not x or x[0] != u or x[1] != quoi or x[2] < time.time():
            raise Refus("Demande expirée. Recommence.")
        if not _origine_ok(str(cd.get("origin") or ""), _rp(self._hote())) or cd.get("crossOrigin") is True:
            # crossOrigin : la fenêtre Touch ID ouverte depuis un cadre posé
            # sur une autre page
            raise Refus("Cette empreinte vient d'un autre site.")

    @staticmethod
    def _donnees(ad: bytes, rp: str) -> Tuple[int, int]:
        if len(ad) < 37:
            raise Refus("Réponse de l'appareil illisible.")
        if ad[:32] != hashlib.sha256(rp.encode()).digest():
            raise Refus("Cette empreinte vient d'un autre site.")
        drapeaux, compteur = ad[32], struct.unpack(">I", ad[33:37])[0]
        if not drapeaux & 0x01:
            raise Refus("L'appareil n'a pas confirmé ta présence.")
        if not drapeaux & 0x04:
            # userVerification « required » : sans ça, un simple toucher de
            # clé USB, sans doigt ni code, aurait suffi
            raise Refus("L'appareil n'a pas vérifié ton empreinte.")
        return drapeaux, compteur

    # -- enregistrer l'empreinte (une fois)

    def enregistrer(self, r: Dict[str, Any]) -> Dict[str, Any]:
        u = self._exiger()
        d, rp = lire(), _rp(self._hote())
        if d["cles"] and not self._frais():
            raise Refus("Une empreinte est déjà enregistrée. Ouvre d'abord avec elle.")
        self._client(b64d(r.get("clientDataJSON")), "webauthn.create", "creer", u)
        att, _ = _cbor(b64d(r.get("attestationObject")))
        if not isinstance(att, dict) or not isinstance(att.get("authData"), bytes):
            raise Refus("Réponse de l'appareil illisible.")
        ad = att["authData"]
        drapeaux, compteur = self._donnees(ad, rp)
        if not drapeaux & 0x40 or len(ad) < 55:
            raise Refus("L'appareil n'a pas donné de clé.")
        n = struct.unpack(">H", ad[53:55])[0]
        cid = ad[55:55 + n]
        if len(cid) != n or not n:
            raise Refus("Réponse de l'appareil illisible.")
        cose, _ = _cbor(ad, 55 + n)
        pem, alg = _cle_publique(cose)
        if b64e(cid) != str(r.get("id") or ""):
            raise Refus("Réponse de l'appareil illisible.")
        if any(c["id"] == b64e(cid) for c in d["cles"]):
            raise Refus("Cette empreinte est déjà enregistrée.")
        d["cles"].append({"id": b64e(cid), "cle": pem, "alg": alg, "rp": rp, "compteur": compteur,
                          "cree": int(time.time()), "par": u, "appareil": str(r.get("appareil") or "")[:80]})
        _ecrire(d)
        self._ouvrir(u)
        return {"cles": len(d["cles"])}

    # -- ouvrir avec l'empreinte

    def ouvrir(self, r: Dict[str, Any]) -> Dict[str, Any]:
        u = self._exiger()
        d, rp = lire(), _rp(self._hote())
        cid = str(r.get("id") or "")
        cle = next((c for c in d["cles"] if c["id"] == cid and c.get("rp") == rp), None)
        if not cle:
            raise Refus("Cette empreinte n'est pas celle enregistrée.")
        cdj = b64d(r.get("clientDataJSON"))
        self._client(cdj, "webauthn.get", "ouvrir", u)
        ad = b64d(r.get("authenticatorData"))
        _, compteur = self._donnees(ad, rp)
        if not _signature_ok(cle, ad + hashlib.sha256(cdj).digest(), b64d(r.get("signature"))):
            raise Refus("Empreinte refusée.")
        # Les passkeys Apple disent toujours 0. Un compteur qui recule chez une
        # clé qui compte, c'est une clé copiée.
        if compteur or cle.get("compteur"):
            if compteur <= int(cle.get("compteur") or 0):
                raise Refus("Empreinte refusée (compteur).")
            cle["compteur"] = compteur
            _ecrire(d)
        self._ouvrir(u)
        return {}

    # -- l'interrupteur

    def basculer(self, actif: bool) -> Dict[str, Any]:
        u = self._exiger()
        d = lire()
        if not actif and d["actif"] and not self._frais():
            # retirer le verrou demande le doigt : sinon le mot de passe seul
            # le retirait, et le verrou ne protégeait de rien
            raise Refus("Ouvre d'abord avec ton empreinte.")
        d["actif"] = bool(actif)
        d["change"] = {"par": u, "le": int(time.time()), "actif": d["actif"]}
        _ecrire(d)
        if actif:
            # tous les navigateurs, pas seulement celui-ci : l'iPhone a la même
            # passkey, il restait ouvert jusqu'à 7 jours
            self.fermer()
            _charger()
            with _VERROU:
                _JETONS.clear()
            _sauver()
        return {"actif": d["actif"]}


def _cle_publique(cose: Any) -> Tuple[str, int]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    if not isinstance(cose, dict):
        raise Refus("Clé de l'appareil illisible.")
    kty, alg = cose.get(1), cose.get(3)
    try:
        if kty == 2 and alg == ES256 and cose.get(-1) == 1:
            x, y = cose.get(-2), cose.get(-3)
            if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == len(y) == 32):
                raise Refus("Clé de l'appareil illisible.")
            k = ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key()
        elif kty == 3 and alg == RS256:
            n, e = cose.get(-1), cose.get(-2)
            if not (isinstance(n, bytes) and isinstance(e, bytes)):
                raise Refus("Clé de l'appareil illisible.")
            k = rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
        else:
            raise Refus("Ce type de clé n'est pas pris en charge.")
    except Refus:
        raise
    except Exception:
        raise Refus("Clé de l'appareil illisible.")
    pem = k.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    return pem, alg


def _signature_ok(cle: Dict[str, Any], donnees: bytes, sig: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    try:
        k = serialization.load_pem_public_key(cle["cle"].encode("ascii"))
        if cle.get("alg") == ES256 and isinstance(k, ec.EllipticCurvePublicKey):
            k.verify(sig, donnees, ec.ECDSA(hashes.SHA256()))
        elif cle.get("alg") == RS256:
            k.verify(sig, donnees, padding.PKCS1v15(), hashes.SHA256())
        else:
            return False
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
