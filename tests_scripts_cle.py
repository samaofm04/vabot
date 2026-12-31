# -*- coding: utf-8 -*-
"""tests_scripts_cle.py — le verrou de l'empreinte de l'écran Scripts, contre
un faux Touch ID (une clé ES256 tirée ici, qui signe comme un Mac). Rien n'est
écrit dans le vrai data/.

    python tests_scripts_cle.py
"""
import base64
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

import flask
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

import onlychat_mcp as oc
import scripts_cle as sk
import scripts_site as sc

OK = KO = 0


def ok(nom, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    if not vrai:
        print("  [ECHEC]", nom)


TMP = Path(tempfile.mkdtemp())
sc.DOSSIER, sc.VUES, oc.FICHIER_CLE = TMP, TMP / "vues", TMP / "cle.json"
sk.FICHIER = TMP / "scripts_cle.json"
sk.FICHIER_JETONS = TMP / "scripts_jetons.json"
import models_vault as mv
mv.FICHIER, mv.PHOTOS = TMP / "models_vault.json", TMP / "models_vault"

QUI = {"auth": True, "admin": True, "proprio": True}
app = flask.Flask(__name__)
app.secret_key = "essai"
sc.register(app, {"is_auth": lambda: QUI["auth"], "is_admin": lambda: QUI["admin"], "onglets": lambda: None,
                  "utilisateur": lambda: "samaali", "proprietaire": lambda: QUI["proprio"],
                  "mypuls": lambda o, a: {"erreur": "hors ligne"}, "comptes": lambda: {},
                  "dire": lambda bon, m: flask.jsonify({"ok": bon, "dit": m})})
H = {"base_url": "https://youl4b.com"}
c = app.test_client()


def b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def cbor(x):
    """Juste ce qu'un Mac envoie : entiers, octets, textes, tables."""
    def tete(t, n):
        if n < 24:
            return bytes([t << 5 | n])
        for info, k in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * k):
                return bytes([t << 5 | info]) + n.to_bytes(k, "big")
    if isinstance(x, int):
        return tete(0, x) if x >= 0 else tete(1, -1 - x)
    if isinstance(x, bytes):
        return tete(2, len(x)) + x
    if isinstance(x, str):
        e = x.encode()
        return tete(3, len(e)) + e
    if isinstance(x, dict):
        return tete(5, len(x)) + b"".join(cbor(k) + cbor(v) for k, v in x.items())
    raise TypeError(x)


class Mac:
    """Un faux Touch ID : une clé privée qui ne sort pas d'ici."""

    def __init__(self, rp="youl4b.com", origine="https://youl4b.com"):
        self.k = ec.generate_private_key(ec.SECP256R1())
        self.id = hashlib.sha256(str(id(self)).encode()).digest()
        self.rp, self.origine, self.compteur = rp, origine, 0

    def _ad(self, drapeaux, avec_cle=False):
        ad = hashlib.sha256(self.rp.encode()).digest() + bytes([drapeaux]) + struct.pack(">I", self.compteur)
        if avec_cle:
            n = self.k.public_key().public_numbers()
            cose = cbor({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
            ad += b"\0" * 16 + struct.pack(">H", len(self.id)) + self.id + cose
        return ad

    def _cd(self, type_, defi):
        return json.dumps({"type": type_, "challenge": defi, "origin": self.origine, "crossOrigin": False}).encode()

    def creer(self, o, drapeaux=0x45):
        p = o["publicKey"]
        cd = self._cd("webauthn.create", p["challenge"])
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self._ad(drapeaux, True)})
        return {"id": b64(self.id), "clientDataJSON": b64(cd), "attestationObject": b64(att)}

    def signer(self, o, drapeaux=0x05, cd=None):
        p = o["publicKey"]
        cd = cd or self._cd("webauthn.get", p["challenge"])
        ad = self._ad(drapeaux)
        sig = self.k.sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.id), "clientDataJSON": b64(cd), "authenticatorData": b64(ad), "signature": b64(sig)}


def post(chemin, **corps):
    r = c.post(chemin, json=corps, **H)
    return r.status_code, r.get_json()


def get(chemin):
    r = c.get(chemin, **H)
    return r.status_code, (r.get_json(silent=True) or {})


def defi(quoi):
    return post("/scripts/cle/defi", quoi=quoi)


@app.route("/")
def accueil():                              # le site dessine l'onglet Scripts dans chaque page
    return sc.rendu_html()


def rendu():
    return c.get("/", **H).get_data(as_text=True)


def jeton():
    k = c.get_cookie(sk.Verrou.COOKIE, domain="youl4b.com")
    return k.value if k else ""


def oublie():                               # le navigateur n'a plus le jeton
    if jeton():
        c.delete_cookie(sk.Verrou.COOKIE, domain="youl4b.com")


# --- 1. mis en ligne : verrou mis, aucune empreinte
ok("sans fichier : verrou mis", sk.lire()["actif"] and not sk.lire()["cles"])
st, d = get("/scripts/etat?m=emma")
ok("données fermées sans empreinte", st == 403 and d.get("erreur") == "verrou")
ok("vignettes fermées", c.get("/scripts/vignette/emma/mym/1", **H).status_code == 404)
ok("Drive fermé", get("/scripts/drive?m=emma")[0] == 403)
ok("photo fermée", c.get("/scripts/photo/emma", **H).status_code == 404)
h = rendu()
ok("la page ne charge pas l'écran, seulement le verrou", "/scripts/cle.js" in h and "<script src=\"/scripts/app.js" not in h and 'id="sco-cle"' in h)
ok("ouvrir sans empreinte enregistrée : refusé", defi("ouvrir")[0] == 400)

# --- 2. un autre compte (même admin) : fermé, ne peut rien enregistrer
QUI["proprio"] = False
ok("autre compte : défi refusé", defi("creer")[0] == 400)
ok("autre compte : interrupteur refusé", post("/scripts/cle/interrupteur", actif=False)[0] == 400)
ok("autre compte : état sans le nombre de clés", get("/scripts/cle/etat")[1]["etat"]["proprio"] is False)
QUI["proprio"] = True

# --- 3. enregistrer l'empreinte
mac = Mac()
st, o = defi("creer")
p = o["publicKey"]
ok("défi d'enregistrement : appareil intégré, doigt exigé",
   p["authenticatorSelection"]["authenticatorAttachment"] == "platform" and p["authenticatorSelection"]["userVerification"] == "required"
   and p["rp"]["id"] == "youl4b.com" and p["user"]["name"] == "samaali")
st, o2 = defi("creer")
st, d = post("/scripts/cle/enregistrer", **mac.creer(o2, drapeaux=0x41))
ok("sans vérification du doigt (UV) : refusé", st == 400 and "empreinte" in d["erreur"])
st, d = post("/scripts/cle/enregistrer", **mac.creer(o))
ok("enregistrée", st == 200 and d["etat"]["cles"] == 1 and d["etat"]["ouvert"])
ok("le défi ne sert qu'une fois", post("/scripts/cle/enregistrer", **mac.creer(o))[0] == 400)
f = json.loads(sk.FICHIER.read_text())
ok("le fichier : la clé publique seulement", f["cles"][0]["cle"].startswith("-----BEGIN PUBLIC KEY") and "PRIVATE" not in sk.FICHIER.read_text())
ok("ouvert juste après l'enregistrement", get("/scripts/etat?m=emma")[0] != 403)

# --- 4. recharger la page ne redemande pas le doigt (« je veux que mon empreinte dure pendant 7 jours », 30/12 ;
#        « à chaque fois je dois le mettre », 31/12) ; ouvert ou fermé, la page le dit au verrou
h = rendu()
ok("page rechargée, trois fois : toujours ouvert, et la page le sait", '&quot;ouvert&quot;: true' in h and '&quot;ouvert&quot;: true' in rendu() and '&quot;ouvert&quot;: true' in rendu()
   and get("/scripts/etat?m=emma")[1].get("erreur") != "verrou")
oublie()
ok("navigateur sans le jeton : l'empreinte est demandée", '&quot;ouvert&quot;: false' in rendu() and get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
ok("deuxième clé sans la première : refusée", defi("creer")[0] == 400)
voleur = Mac()
st, o = defi("ouvrir")
ok("défi d'ouverture : doigt exigé, la clé enregistrée seule", o["publicKey"]["userVerification"] == "required"
   and [x["id"] for x in o["publicKey"]["allowCredentials"]] == [b64(mac.id)])
st, d = post("/scripts/cle/ouvrir", **voleur.signer(o))
ok("une autre clé : refusée", st == 400)

# --- 5. ouvrir avec l'empreinte
st, o = defi("ouvrir")
r = mac.signer(o)
ok("signature valide : ouvert", post("/scripts/cle/ouvrir", **r)[0] == 200 and get("/scripts/etat?m=emma")[0] != 403)
ok("rejouer la même signature : refusé", post("/scripts/cle/ouvrir", **r)[0] == 400)
ancien = jeton()
st, d = post("/scripts/cle/fermer")
ok("« fermer » referme, et reprend le jeton au navigateur", st == 200 and not d["etat"]["ouvert"] and ancien and not jeton()
   and get("/scripts/etat?m=emma")[1].get("erreur") == "verrou" and sk._h(ancien) not in sk.FICHIER_JETONS.read_text())
c.set_cookie(sk.Verrou.COOKIE, ancien, domain="youl4b.com")
ok("… et l'ancien jeton, recopié après, ne rouvre rien", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
oublie()

# --- 5 bis. une réponse en retard n'efface pas le jeton : le site renvoie la session entière à chaque réponse
#            (« se souvenir de moi »), donc celle d'une demande partie avant le doigt remet la session d'avant
with c.session_transaction(**H) as s:
    s["sid"], s.permanent = "session-R", True
avant = c.get_cookie("session", domain="youl4b.com").value
st, o = defi("ouvrir")
r = c.post("/scripts/cle/ouvrir", json=mac.signer(o), **H)
pose = [x for x in r.headers.getlist("Set-Cookie") if x.startswith(sk.Verrou.COOKIE + "=")]
ok("le jeton a son cookie : 7 jours, illisible par la page, https seulement", len(pose) == 1 and "HttpOnly" in pose[0] and "Secure" in pose[0]
   and "SameSite=Lax" in pose[0] and "Path=/" in pose[0] and f"Max-Age={7 * 86400}" in pose[0])
ok("… et il ne part pas aux sous-domaines", "domain" not in pose[0].lower())
with c.session_transaction(**H) as s:
    ok("… et rien dans la session", jeton() and jeton() not in json.dumps(dict(s)))
c.set_cookie("session", avant, domain="youl4b.com")
ok("session d'avant remise par une réponse en retard : toujours ouvert", get("/scripts/etat?m=emma")[1].get("erreur") != "verrou")
r = c.get("/", **H)
ok("une page ordinaire renvoie la session, jamais le jeton", any(x.startswith("session=") for x in r.headers.getlist("Set-Cookie"))
   and not any(x.startswith(sk.Verrou.COOKIE) for x in r.headers.getlist("Set-Cookie")))
st, o = defi("ouvrir")
ancien = jeton()
post("/scripts/cle/ouvrir", **mac.signer(o))
ok("rouvert : l'ancien jeton ne vaut plus rien", jeton() != ancien and sk._h(jeton()) in sk.FICHIER_JETONS.read_text() and sk._h(ancien) not in sk.FICHIER_JETONS.read_text())
with c.session_transaction(**H) as s:
    s.pop("sid", None)
oublie()

st, o = defi("ouvrir")
faux = dict(mac.signer(o))
faux["signature"] = mac.signer(o)["signature"][:-6] + "AAAAAA"
ok("signature abîmée : refusée", post("/scripts/cle/ouvrir", **faux)[0] == 400 and get("/scripts/etat?m=emma")[0] == 403)

st, o = defi("ouvrir")
ok("sans le doigt (UV) : refusé", post("/scripts/cle/ouvrir", **mac.signer(o, drapeaux=0x01))[0] == 400)

st, o = defi("ouvrir")
ailleurs = Mac.__new__(Mac)
ailleurs.__dict__.update(mac.__dict__, origine="https://youl4b.com.pirate.net")
ok("autre site (origin) : refusé", post("/scripts/cle/ouvrir", **ailleurs.signer(o))[0] == 400)

st, o = defi("ouvrir")
autre_rp = Mac.__new__(Mac)
autre_rp.__dict__.update(mac.__dict__, rp="pirate.net")
ok("autre site (rpId) : refusé", post("/scripts/cle/ouvrir", **autre_rp.signer(o))[0] == 400)

st, o = defi("ouvrir")
cd = json.dumps({"type": "webauthn.get", "challenge": b64(b"x" * 32), "origin": "https://youl4b.com"}).encode()
ok("défi inventé : refusé", post("/scripts/cle/ouvrir", **mac.signer(o, cd=cd))[0] == 400)

QUI["proprio"] = False
st, o = defi("ouvrir")
ok("même la bonne clé, depuis un autre compte : refusé", st == 400)
QUI["proprio"] = True

# --- 6. le jeton est court
st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
for j in sk._JETONS.values():
    j["vu"] -= sk.INACTIF_S + 1
ok("7 jours sans geste : refermé", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
for j in sk._JETONS.values():
    j["t0"] -= sk.MAX_S + 1
ok("7 jours au plus, même en travaillant : refermé", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
sk._JETONS.clear()
sk._CHARGES = False
ok("site redémarré : reste ouvert (7 jours voulus, 30/12)", get("/scripts/etat?m=emma")[0] == 200
   and get("/scripts/etat?m=emma")[1].get("erreur") != "verrou")
ok("sur disque : l'empreinte du jeton, jamais le jeton", jeton() and jeton() not in sk.FICHIER_JETONS.read_text()
   and sk._h(jeton()) in sk.FICHIER_JETONS.read_text())
ok("7 jours, pas 30 min", sk.INACTIF_S == sk.MAX_S == 7 * 86400)
sk.FICHIER_JETONS.write_text("{}")
sk._JETONS.clear()
sk._CHARGES = False
ok("fichier des jetons vidé puis redémarrage : refermé", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
c.set_cookie(sk.Verrou.COOKIE, "un-jeton-invente", domain="youl4b.com")
ok("jeton inventé dans le cookie : refusé", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")

# --- 7. l'interrupteur
ok("retirer le verrou sans le doigt : refusé", post("/scripts/cle/interrupteur", actif=False)[0] == 400 and sk.lire()["actif"])
st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
st, d = post("/scripts/cle/interrupteur", actif=False)
ok("retiré avec le doigt", st == 200 and not sk.lire()["actif"])
rendu()
ok("verrou retiré : l'écran s'ouvre comme avant", get("/scripts/etat?m=emma")[0] != 403 and "/scripts/app.js" in rendu())
QUI["proprio"] = False
ok("verrou retiré : un autre admin rouvre Scripts", get("/scripts/etat?m=emma")[0] != 403)
ok("autre compte : ne remet pas le verrou", post("/scripts/cle/interrupteur", actif=True)[0] == 400 and not sk.lire()["actif"])
QUI["proprio"] = True
st, d = post("/scripts/cle/interrupteur", actif=True)
ok("remis : l'empreinte est redemandée tout de suite", st == 200 and sk.lire()["actif"] and get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
ok("la clé est gardée", len(sk.lire()["cles"]) == 1)

# --- 8. une autre page ne déclenche rien
st, o = defi("ouvrir")
r = c.post("/scripts/cle/ouvrir", json=mac.signer(o), headers={"Sec-Fetch-Site": "cross-site"}, **H)
ok("depuis un autre site : refusé", r.status_code == 403)

# --- 9. www.youl4b.com : même empreinte
st, o = c.post("/scripts/cle/defi", json={"quoi": "ouvrir"}, base_url="https://www.youl4b.com").status_code, None
r = c.post("/scripts/cle/defi", json={"quoi": "ouvrir"}, base_url="https://www.youl4b.com").get_json()
www = Mac.__new__(Mac)
www.__dict__.update(mac.__dict__, origine="https://www.youl4b.com")
r = c.post("/scripts/cle/ouvrir", json=www.signer(r), base_url="https://www.youl4b.com")
ok("www.youl4b.com : la même clé ouvre", r.status_code == 200)

# --- 9 bis. audit : aucune route /scripts/* ne sert sans le doigt
post("/scripts/cle/fermer")
oublie()
fuites = []
for r_ in app.url_map.iter_rules():
    ch = r_.rule
    if not ch.startswith("/scripts/") or ch in ("/scripts/app.js", "/scripts/cle.js") or ch.startswith("/scripts/cle/"):
        continue
    url = ch
    for a_ in r_.arguments:
        url = url.replace(f"<{a_}>", "emma" if a_ == "cle" else "mym" if a_ == "src" else "1")
    for meth in sorted(r_.methods - {"HEAD", "OPTIONS"}):
        st_ = (c.post(url, json={"m": "emma"}, **H) if meth == "POST" else c.get(url + "?m=emma", **H)).status_code
        if st_ not in (401, 403, 404):
            fuites.append((meth, url, st_))
ok("aucune route /scripts/* sans le doigt (%d routes)" % sum(1 for r_ in app.url_map.iter_rules() if r_.rule.startswith("/scripts/")), not fuites)
if fuites:
    print("   ", fuites)
for proprio in (True, False):
    QUI["proprio"] = proprio
    fuites = [r_.rule for r_ in app.url_map.iter_rules() if r_.rule in ("/scripts/etat", "/scripts/medias", "/scripts/drive")
              and get(r_.rule + "?m=emma")[0] != 403]
    ok("compte %s : fermé" % ("propriétaire" if proprio else "autre"), not fuites)
QUI["proprio"] = True

st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
r_ = c.get("/scripts/etat?m=emma", **H)
ok("rien en cache : no-store", "no-store" in r_.headers.get("Cache-Control", "") and "public" not in r_.headers.get("Cache-Control", ""))
r_ = c.get("/scripts/photo/emma", **H)
ok("photo, même refusée : no-store", "no-store" in r_.headers.get("Cache-Control", ""))
ok("le code (app.js) reste en cache normal", "no-store" not in c.get("/scripts/app.js", **H).headers.get("Cache-Control", ""))

with c.session_transaction(**H) as s_:
    s_["sid"] = "session-A"
st, o = defi("ouvrir")
post("/scripts/cle/ouvrir", **mac.signer(o))
ok("ouvert dans la session A", get("/scripts/etat?m=emma")[0] != 403)
with c.session_transaction(**H) as s_:
    s_["sid"] = "session-B"                 # le même jeton, recopié ailleurs
ok("jeton recopié dans une autre session : refusé", get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
with c.session_transaction(**H) as s_:
    s_.pop("sid", None)

st, o = defi("ouvrir")
cd = json.dumps({"type": "webauthn.get", "challenge": o["publicKey"]["challenge"], "origin": "https://youl4b.com", "crossOrigin": True}).encode()
ok("ouvert depuis un cadre posé sur une autre page : refusé", post("/scripts/cle/ouvrir", **mac.signer(o, cd=cd))[0] == 400)

ok("hôte inventé (Host: localhost) : aucune clé, rien ne s'ouvre",
   c.post("/scripts/cle/defi", json={"quoi": "ouvrir"}, base_url="http://localhost").status_code == 400
   and c.post("/scripts/cle/defi", json={"quoi": "creer"}, base_url="http://localhost").status_code == 400)

# --- 9 ter. pendant les 7 jours : ce qui dure au-delà veut le doigt de maintenant, et tout se referme d'un coup
def chez(n, f, *a, **k):                    # la même chose dans un autre navigateur
    global c
    moi, c = c, n
    try:
        return f(*a, **k)
    finally:
        c = moi


def ouvre():
    return post("/scripts/cle/ouvrir", **mac.signer(defi("ouvrir")[1]))[0]


def ferme():
    return get("/scripts/etat?m=emma")[1].get("erreur") == "verrou"


iphone = app.test_client()
with iphone.session_transaction(**H) as s_:
    s_["sid"] = "session-iphone"
ouvre()
QUI["proprio"] = False
ok("autre compte dans ce navigateur, le jeton encore là : fermé", jeton() and ferme())
QUI["proprio"] = True
ok("… et chez lui, toujours ouvert", not ferme())
for j in sk._JETONS.values():
    j["t0"] -= 6 * 86400
ok("doigt d'il y a 6 jours : ouvert, mais ni verrou retiré ni 2e clé", not ferme() and post("/scripts/cle/interrupteur", actif=False)[0] == 400
   and defi("creer")[0] == 400 and sk.lire()["actif"])
ouvre()
chez(iphone, ouvre)
post("/scripts/cle/interrupteur", actif=False)
ok("verrou retiré : pas de 2e clé avec le mot de passe seul", chez(app.test_client(), defi, "creer")[0] == 400)
post("/scripts/cle/interrupteur", actif=True)
ok("verrou remis : tous les navigateurs redemandent le doigt", ferme() and chez(iphone, ferme))
ouvre()
chez(iphone, ouvre)
sk.FICHIER_JETONS.unlink()
sk._JETONS.clear()
sk._CHARGES = False
ok("fichier des jetons supprimé puis redémarrage : tout est refermé", ferme() and chez(iphone, ferme))

bon = sk.FICHIER.read_bytes()
sk.FICHIER.write_text("{tronqu")
sk.FICHIER.with_suffix(".json.prev").unlink(missing_ok=True)
ok("fichier illisible : verrou mis", sk.lire()["actif"] and get("/scripts/etat?m=emma")[1].get("erreur") == "verrou")
ok("fichier illisible : aucune clé ne s'enregistre", defi("creer")[0] == 400 and post("/scripts/cle/interrupteur", actif=False)[0] == 400)
sk.FICHIER.write_bytes(bon)

for _ in range(60):
    defi("ouvrir")
ok("les défis en attente restent bornés", len(sk._DEFIS) <= sk.DEFIS_MAX)

# --- 10. sans `proprietaire` (copie, autres tests) : pas de verrou
app2 = flask.Flask("sans")
_cle = sc._CLE
sc.register(app2, {"is_auth": lambda: True, "is_admin": lambda: True, "onglets": lambda: None,
                   "mypuls": lambda o, a: {}, "comptes": lambda: {}, "dire": lambda b, m: ""})
ok("sans propriétaire passé : la page charge l'écran directement", sc._CLE is _cle)
sc._CLE = None
ok("sans verrou : rendu d'avant", "/scripts/app.js" in sc.rendu_html() and 'id="sco-cle"' not in sc.rendu_html())
sc._CLE = _cle

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
