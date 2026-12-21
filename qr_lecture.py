"""Lire l'adresse de paiement sur la capture d'un QR code, et la nettoyer.

Proprietaire, 21/12/2026 : « je mets la photo, le QR code. Tu scannes, tu me
donnes le truc et apres automatiquement tu mets le QR code bien carre, bien
clean ». La capture envoyee par un chatteur est souvent floue, rognee ou prise
d'un ecran ; le QR que la page dessine ensuite (qr_code.py) part de l'adresse
LUE, pas de l'image.

Mesure sur les 35 captures du serveur le 21/12/2026 : 30 lues par OpenCV
(deja installe, opencv-python-headless), 0 en desaccord avec une adresse deja
ecrite. Les 5 illisibles restent des captures : rien n'est invente.

On ne devine PAS la blockchain a partir de l'adresse : une adresse en 0x vaut
pour Ethereum, BNB Chain, Polygon, Base ou Arbitrum (proprietaire, 21/12 :
« ne mets pas ca »). Seule l'adresse est remplie.
"""
from __future__ import annotations

import re
from typing import Optional

# Espaces, retours a la ligne, espaces insecables et caracteres invisibles
# qu'un copier-coller depuis un portefeuille ou WhatsApp ajoute : une adresse
# qui en garde un est refusee par l'application d'envoi, ou pire, son QR ne
# correspond plus a ce qui est ecrit.
_INVISIBLES = re.compile(r"[\s\u00a0\u200b-\u200f\u2060\ufeff]")
_ADRESSE = re.compile(r"[A-Za-z0-9]{20,110}")


def nettoyer_adresse(adresse: str, mobile_money: bool = False) -> str:
    """L'adresse telle qu'elle doit etre ecrite.

    Crypto : sans aucun espace ni caractere invisible, sans le prefixe d'une
    adresse de paiement (« ethereum:0x…@1?value= » que certains portefeuilles
    mettent dans leur QR), « 0X » ecrit « 0x ». La casse n'est PAS touchee :
    les adresses Solana et Tron y sont sensibles, et celle d'Ethereum porte
    une somme de controle.
    Mobile money : un numero, garde lisible (espaces simples), sans les
    caracteres invisibles.
    """
    brut = str(adresse or "").strip()
    if mobile_money:
        return re.sub(r"\s+", " ", re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", brut).replace("\u00a0", " ")).strip()
    v = _INVISIBLES.sub("", brut)
    # « ethereum:0x…@56/transfer?address=… » -> on garde la partie adresse.
    if ":" in v and not v.lower().startswith("0x"):
        v = v.split(":", 1)[1]
    v = re.split(r"[?@/&#]", v, maxsplit=1)[0]
    if v[:2] == "0X":
        v = "0x" + v[2:]
    return v


def adresse_plausible(adresse: str) -> bool:
    return bool(_ADRESSE.fullmatch(adresse or ""))


def lire_qr(octets: bytes) -> str:
    """Le texte du QR code de l'image, nettoye ; "" s'il ne se lit pas.

    Plusieurs essais (taille d'origine, agrandie, en gris) : une capture
    d'ecran de telephone a souvent un QR petit au milieu de l'image, que la
    detection rate a la premiere taille.
    """
    try:
        import cv2
        import numpy as np
    except Exception as e:                                   # noqa: BLE001
        print(f"[qr] lecture impossible, OpenCV absent : {type(e).__name__}: {e}", flush=True)
        return ""
    img = cv2.imdecode(np.frombuffer(octets or b"", dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return ""
    det = cv2.QRCodeDetector()
    essais = [img]
    h, w = img.shape[:2]
    if max(h, w) < 2400:
        essais.append(cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    essais.append(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    for essai in essais:
        try:
            ok, valeurs, _pts, _ = det.detectAndDecodeMulti(essai)
            for v in valeurs or ():
                a = nettoyer_adresse(v)
                if adresse_plausible(a):
                    return a
        except Exception:                                    # noqa: BLE001
            pass
        try:
            v, _pts, _ = det.detectAndDecode(essai)
        except Exception:                                    # noqa: BLE001
            v = ""
        a = nettoyer_adresse(v)
        if adresse_plausible(a):
            return a
    return ""


def remplir_depuis_capture(nom: str, octets: bytes) -> Optional[str]:
    """Apres l'envoi d'une capture : si la fiche n'a pas encore d'adresse
    ECRITE, celle lue sur le QR y est mise (type et reseau gardes). Rend
    l'adresse lue, ou None. Une adresse deja ecrite n'est jamais remplacee :
    c'est au proprietaire de trancher entre les deux."""
    import mypuls
    meta = mypuls.get_chatter_meta(nom)
    if meta.get("crypto_type") == mypuls.MOBILE_MONEY:
        return None
    lue = lire_qr(octets)
    if not lue:
        return None
    if not str(meta.get("crypto_address") or "").strip():
        mypuls.set_crypto_address(nom, meta.get("crypto_type") or "", meta.get("crypto_network") or "", lue)
        print(f"[qr] {nom} : adresse lue sur la capture (…{lue[-6:]})", flush=True)
    return lue
