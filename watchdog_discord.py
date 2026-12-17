"""Watchdog et Discord : la signature des interactions, la commande /rapport, ses boutons.

POURQUOI UNE ROUTE ET PAS UN BOT CONNECTE. Le bot dedie de Watchdog n'ouvre
aucune connexion permanente : il envoie par l'API REST. Pour qu'un manager
puisse DEMANDER un rapport (commande /rapport ou bouton), Discord appelle une
adresse du site a chaque interaction. Rien a faire tourner de plus dans le bot
de l'agence, donc rien a gener.

CETTE ROUTE EST PUBLIQUE, sa seule serrure est la signature. Discord signe
chaque appel (Ed25519) avec la cle de l'application ; un appel non signe ou mal
signe est refuse en 401 — Discord le verifie d'ailleurs lui-meme en envoyant un
faux appel quand on enregistre l'adresse.
"""
import hashlib

COMMANDE = {
    "name": "rapport", "type": 1,
    "description": "Rapport Watchdog : les réponses au-delà de 7 minutes, par chatteur et par modèle",
    "options": [{"type": 4, "name": "heures", "required": False, "min_value": 1, "max_value": 72,
                 "description": "Période en heures (8 par défaut)"}],
}

EFFACER = {
    "name": "effacer", "type": 1,
    "description": "Efface les données du rapport une fois relevées : le compteur repart de zéro",
}
COMMANDES = [COMMANDE, EFFACER]

#: Les boutons du panneau : (heures, libelle). L'identifiant porte la periode.
BOUTONS = ((1, "Rapport 1 h"), (8, "Rapport 8 h"), (24, "Rapport 24 h"))
PREFIXE = "wd:rapport:"
ID_EFFACER, ID_CONFIRMER = "wd:effacer", "wd:effacer:oui"


def panneau():
    """Le message a boutons poste dans le salon du manager."""
    return {
        "content": "**Rapport Watchdog** — choisir la période. Le rapport n'est visible que de la personne "
                   "qui le demande. Une fois les informations relevées, « Effacer les données » remet le "
                   "compteur à zéro. Les commandes `/rapport` et `/effacer` font la même chose.",
        "components": [{"type": 1, "components": [
            {"type": 2, "style": 1 if heures == 8 else 2, "label": libelle, "custom_id": PREFIXE + str(heures)}
            for heures, libelle in BOUTONS] + [
            {"type": 2, "style": 4, "label": "Effacer les données", "custom_id": ID_EFFACER}]}],
        "allowed_mentions": {"parse": []},
    }


def confirmation(section):
    """La question posee avant d'effacer : on n'efface jamais sur un seul clic."""
    return {"flags": 64, "allowed_mentions": {"parse": []},
            "content": "Effacer **définitivement** les données du rapport%s ? Les discussions closes, leurs "
                       "dépassements et les compteurs par chatteur seront supprimés. Les attentes en cours "
                       "restent suivies. Rien ne pourra être récupéré." % section,
            "components": [{"type": 1, "components": [
                {"type": 2, "style": 4, "label": "Oui, effacer", "custom_id": ID_CONFIRMER}]}]}


def effacement_demande(interaction):
    """'demande' (commande ou bouton), 'confirme' (le second clic), ou None."""
    donnees = interaction.get("data") if isinstance(interaction.get("data"), dict) else {}
    if interaction.get("type") == 2 and donnees.get("name") == EFFACER["name"]:
        return "demande"
    if interaction.get("type") == 3:
        return {ID_EFFACER: "demande", ID_CONFIRMER: "confirme"}.get(str(donnees.get("custom_id") or ""))
    return None


def heures_demandees(interaction):
    """La periode voulue par une interaction, ou None si elle ne nous concerne pas."""
    donnees = interaction.get("data") if isinstance(interaction.get("data"), dict) else {}
    if interaction.get("type") == 2 and donnees.get("name") == COMMANDE["name"]:
        for option in donnees.get("options") or []:
            if isinstance(option, dict) and option.get("name") == "heures":
                try:
                    return max(1, min(72, int(option.get("value"))))
                except (TypeError, ValueError):
                    return 8
        return 8
    if interaction.get("type") == 3 and str(donnees.get("custom_id") or "").startswith(PREFIXE):
        try:
            return max(1, min(72, int(str(donnees["custom_id"])[len(PREFIXE):])))
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------------------
# Signature Ed25519
# ---------------------------------------------------------------------------

def signature_valide(cle_hex, signature_hex, horodatage, corps):
    """Vrai si Discord a bien signe ce corps. Toute anomalie vaut refus.

    PyNaCl si le serveur l'a, sinon `cryptography`, sinon le calcul ci-dessous
    (RFC 8032) : aucune des deux bibliotheques n'est garantie par les
    dependances du bot, et sans verification la route ne doit pas repondre.
    """
    try:
        cle, signature = bytes.fromhex(str(cle_hex)), bytes.fromhex(str(signature_hex))
    except ValueError:
        return False
    if len(cle) != 32 or len(signature) != 64:
        return False
    message = str(horodatage or "").encode("utf-8") + corps
    try:
        from nacl.exceptions import BadSignatureError
        from nacl.signing import VerifyKey
        try:
            VerifyKey(cle).verify(message, signature)
            return True
        except BadSignatureError:
            return False
    except ImportError:
        pass
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        try:
            Ed25519PublicKey.from_public_bytes(cle).verify(signature, message)
            return True
        except InvalidSignature:
            return False
    except ImportError:
        pass
    return verifier_pur(cle, message, signature)


_P = 2 ** 255 - 19
_D = -121665 * pow(121666, _P - 2, _P) % _P
_Q = 2 ** 252 + 27742317777372353535851937790883648493
_RACINE = pow(2, (_P - 1) // 4, _P)


def _addition(a, b):
    aa, bb = (a[1] - a[0]) * (b[1] - b[0]) % _P, (a[1] + a[0]) * (b[1] + b[0]) % _P
    cc, dd = 2 * a[3] * b[3] * _D % _P, 2 * a[2] * b[2] % _P
    e, f, g, h = bb - aa, dd - cc, dd + cc, bb + aa
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _multiple(n, point):
    resultat = (0, 1, 1, 0)
    while n > 0:
        if n & 1:
            resultat = _addition(resultat, point)
        point = _addition(point, point)
        n >>= 1
    return resultat


def _x(y, signe):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if signe else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _RACINE % _P
    if (x * x - x2) % _P != 0:
        return None
    return _P - x if (x & 1) != signe else x


def _point(octets):
    y = int.from_bytes(octets, "little")
    signe, y = y >> 255, y & ((1 << 255) - 1)
    x = _x(y, signe)
    return None if x is None else (x, y, 1, x * y % _P)


_BASE_Y = 4 * pow(5, _P - 2, _P) % _P
_BASE = (_x(_BASE_Y, 0), _BASE_Y, 1, _x(_BASE_Y, 0) * _BASE_Y % _P)


def verifier_pur(cle, message, signature):
    """Verification Ed25519 sans bibliotheque (RFC 8032, section 5.1.7). Lente (quelques dizaines de ms), exacte."""
    if len(cle) != 32 or len(signature) != 64:
        return False
    a, r = _point(cle), _point(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= _Q:
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + cle + message).digest(), "little") % _Q
    gauche, droite = _multiple(s, _BASE), _addition(r, _multiple(h, a))
    return ((gauche[0] * droite[2] - droite[0] * gauche[2]) % _P == 0
            and (gauche[1] * droite[2] - droite[1] * gauche[2]) % _P == 0)
