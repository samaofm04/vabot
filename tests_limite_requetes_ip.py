"""tests_limite_requetes_ip.py — taille des envois sans compte, adresse IP crue.

Audit du 31/12/2026 :
  1. un inconnu envoyait un corps JSON de n'importe quelle taille, décodé en
     mémoire avant tout contrôle ;
  2. les en-têtes d'adresse IP étaient crus de n'importe qui : le frein des
     essais de mot de passe se contournait en changeant d'en-tête.

Travaille dans un dossier temporaire : ni le vrai data/, ni le réseau.

    python tests_limite_requetes_ip.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

BOT = Path(__file__).resolve().parent
sys.path.insert(0, str(BOT))
os.environ["VABOT_BANC_ESSAI"] = "1"
os.environ["WEB_PASSWORD"] = "maitre-du-banc"
AVANT = sorted(str(p) for p in (BOT / "data").rglob("*")) if (BOT / "data").exists() else None
TMP = Path(tempfile.mkdtemp(prefix="limite_ip_"))
(TMP / "data").mkdir()
os.chdir(TMP)

OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("  ✅ " if cond else "  ❌ ") + nom + ("" if cond else f"  → {str(detail)[:300]}"))


import dashboard_cache           # noqa: E402
# son dossier part du dépôt, pas du dossier courant : il écrirait dans data/
dashboard_cache._STORE = dashboard_cache.SnapshotStore(TMP / "data" / "dashboard_snapshots", "banc-limite")
import web_upload as w           # noqa: E402
import verif_discord as vd       # noqa: E402

w.WEB_PASSWORD = "maitre-du-banc"
COMPTES = {"admin": {"role": "admin", "password_hash": w._hash_password("a-lui")}}
w._load_web_users = lambda: COMPTES
w._bootstrap_web_users = lambda: None


def neuve():
    a = w.create_app()
    a.config["TESTING"] = True
    a.config["SESSION_COOKIE_SECURE"] = False
    return a


app = neuve()


@app.route("/_essai_gros", methods=["POST"])
def _essai_gros():
    from flask import request
    return {"n": len(request.get_data())}


def admin():
    c = app.test_client()
    with c.session_transaction() as s:
        s["auth"], s["username"], s["role"] = True, "admin", "admin"
    return c


print("1. Un gros envoi sans compte")
LUS = []


def _verifier(jeton, donnees, *a, **k):
    LUS.append((len(donnees.get("x") or ""), a, k))
    return {"ok": True}


vd.verifier = _verifier
vd.lire_jeton = lambda j: {}
import studio_ia                 # noqa: E402
MACHINES = []
studio_ia.demande_machine = lambda nom, jeton: MACHINES.append(len(nom)) or "attente"
GROS = json.dumps({"x": "a" * (9 * 1024 * 1024), "nom": "b" * 10})
anon = app.test_client()

r = anon.post("/verif/nimporte", data=GROS, content_type="application/json")
check("/verif/ : 413, rien de décodé", r.status_code == 413 and not LUS, (r.status_code, len(LUS)))
r = anon.post("/verif/nimporte", data=GROS, content_type="multipart/form-data; boundary=x")
check("/verif/ déguisé en envoi de fichier : 413 aussi", r.status_code == 413 and not LUS, r.status_code)
r = anon.post("/studio-ia/visage/machine", data=GROS, content_type="application/json")
check("/studio-ia/visage/machine : 413, rien de décodé", r.status_code == 413 and not MACHINES, r.status_code)
r = anon.post("/discord/interactions", data=GROS, content_type="application/json")
check("/discord/interactions : 413", r.status_code == 413, r.status_code)
r = anon.post("/verif/nimporte", input_stream=io.BytesIO(GROS.encode()), content_type="application/json",
              headers={"Transfer-Encoding": "chunked"}, environ_overrides={"wsgi.input_terminated": True})
check("taille non annoncée : pas décodé non plus", all(n == 0 for n, _a, _k in LUS), LUS)
LUS.clear()

print("2. Ce qui passe toujours")
r = anon.post("/verif/nimporte", json={"x": "a" * 1000})
check("/verif/ normal", r.status_code == 200 and LUS and LUS[-1][0] == 1000, r.status_code)
r = anon.post("/studio-ia/visage/machine", json={"nom": "poste", "jeton": "j"})
check("une machine se présente", r.status_code == 200 and MACHINES == [5], r.status_code)
r = anon.post("/discord/interactions", json={"type": 1})
check("/discord/interactions : la signature décide", r.status_code == 401, r.status_code)
gros_fichier = lambda: {"file": (io.BytesIO(b"v" * (9 * 1024 * 1024)), "a.mp4"),  # noqa: E731
                        "fichier": (io.BytesIO(b"v" * (9 * 1024 * 1024)), "a.mp4")}
for chemin, champ in (("/sync/push", "file"), ("/studio-ia/visage/resultat/abc", "fichier"),
                      ("/mes-revenus/capture", "file"), ("/rapport-managers/capture", "file")):
    r = anon.post(chemin, data={champ: gros_fichier()[champ]}, content_type="multipart/form-data")
    check(f"{chemin} : c'est la route qui répond, pas la limite", r.status_code not in (404, 413), r.status_code)
studio_ia.jeton_machine_ok = lambda j: j == "bon"
RENDUS = []
studio_ia.resultat_visage = lambda tid, octets, nom: RENDUS.append(len(octets)) or {"id": tid}
studio_ia.voir_machine = lambda *a: None
r = anon.post("/studio-ia/visage/resultat/abcdef123456", data={"fichier": gros_fichier()["fichier"]},
              headers={"X-Visage-Jeton": "bon"}, content_type="multipart/form-data")
check("la machine rend sa vidéo de 9 Mo", r.status_code == 200 and RENDUS == [9 * 1024 * 1024], (r.status_code, RENDUS))

r = admin().post("/_essai_gros", data=b"z" * (20 * 1024 * 1024), content_type="application/octet-stream")
check("connecté au site : 20 Mo passent", r.status_code == 200 and r.get_json()["n"] == 20 * 1024 * 1024, r.status_code)
r = anon.post("/_essai_gros", data=b"z" * (20 * 1024 * 1024), content_type="application/octet-stream")
check("le même sans compte : 413, et la page dit de se reconnecter",
      r.status_code == 413 and "reconnecte-toi" in r.get_data(as_text=True), r.status_code)

print("3. L'adresse écrite par le visiteur lui-même")
DIRECT = {"REMOTE_ADDR": "203.0.113.9"}


def essai(c, mdp, nom="", ip=None, env=None):
    h = {"CF-Connecting-IP": ip} if ip else {}
    return c.post("/", data={"username": nom, "password": mdp}, headers=h, environ_overrides=env or {})


bloque = lambda rep: "Trop de tentatives" in rep.get_data(as_text=True)  # noqa: E731
app = neuve()
c = app.test_client()
reps = [essai(c, "faux", ip=f"41.0.0.{i}", env=DIRECT) for i in range(12)]
check("port du site visé sans nginx : l'en-tête ne compte plus, bloqué après 8", not bloque(reps[7]) and bloque(reps[8]))
LUS.clear()
c.post("/verif/x", json={}, headers={"CF-Connecting-IP": "41.0.0.1", "X-Real-IP": "172.68.1.1", "CF-Ray": "a"},
       environ_overrides=DIRECT)
check("vérification : adresse vraie, jamais « garantie », hors Cloudflare",
      LUS and LUS[0][1] == ("203.0.113.9", False) and LUS[0][2] == {"hors_cloudflare": True}, LUS)
LUS.clear()
c.post("/verif/x", json={}, headers={"CF-Connecting-IP": "41.0.0.1", "X-Real-IP": "172.68.1.1", "CF-Ray": "a"})
check("vérification par nginx : comme avant",
      LUS and LUS[0][1] == ("41.0.0.1", True) and LUS[0][2] == {"hors_cloudflare": False}, LUS)

app = neuve()
c = app.test_client()
reps = [essai(c, "faux", ip="41.0.0.7") for _ in range(9)]
check("par nginx, une même adresse : bloquée après 8, comme avant", not bloque(reps[7]) and bloque(reps[8]))
check("par nginx, une autre adresse entre", essai(c, "a-lui", "admin", ip="41.0.0.8").status_code == 302)

print("4. Le mot de passe maître, tous visiteurs confondus")
app = neuve()
check("il ouvre toujours", essai(app.test_client(), "maitre-du-banc", ip="41.1.0.1").status_code == 302)
c = app.test_client()
for i in range(30):
    essai(c, "faux", ip=f"41.2.0.{i}")
r = essai(c, "maitre-du-banc", ip="41.3.0.1")
check("30 échecs de 30 adresses : il est en pause, et la page le dit",
      r.status_code == 200 and "en pause" in r.get_data(as_text=True), r.status_code)
check("en pause : même avec un nom de compte", essai(c, "maitre-du-banc", "admin", ip="41.3.0.2").status_code == 200)
check("en pause : un compte entre avec son propre mot de passe",
      essai(app.test_client(), "a-lui", "admin", ip="41.3.0.3").status_code == 302)
_vrai = w.time.time
w.time.time = lambda: _vrai() + 601
try:
    check("dix minutes après, il ouvre de nouveau",
          essai(app.test_client(), "maitre-du-banc", ip="41.3.0.4").status_code == 302)
finally:
    w.time.time = _vrai

print("5. Un inconnu qui insiste n'enferme pas le propriétaire dehors")
import re as _re                 # noqa: E402
from itsdangerous import URLSafeTimedSerializer  # noqa: E402

COMPTES["bob"] = {"role": "chatter", "password_hash": w._hash_password("a-bob")}
MAITRE = "maitre-du-banc"


def ouvre(c):
    """Une vraie arrivée : la connexion, la page d'accueil, puis il se déconnecte."""
    c.get("/")
    c.get("/logout")


def connu(app, mdp=MAITRE, nom="", ip="41.6.0.1"):
    c = app.test_client()
    assert essai(c, mdp, nom, ip=ip).status_code == 302
    ouvre(c)
    return c


def noyer(app, n=30, reseau=7):
    c = app.test_client()
    for i in range(n):
        essai(c, "faux", ip=f"41.{reseau}.{i // 250}.{i % 250}")


def refuse(r):
    return r.status_code == 200


def preuves(c):
    return [k for k in c._cookies.values() if k.key == "navigateur_reconnu"]


app = neuve()
habituel, telephone = connu(app), connu(app, "a-lui", "admin", ip="41.6.0.2")
inconnu, vus = app.test_client(), []
dedans = {"habituel": 0, "telephone": 0, "neuf, mot de passe du site": 0, "neuf, son compte": 0}
_vrai, _pareil = w.time.time, w.hmac_compare_str
horloge = [_vrai()]
w.time.time = lambda: horloge[0]
w.hmac_compare_str = lambda m, a, b: (vus.append(a) if b == MAITRE and a == "faux" else None) or _pareil(m, a, b)
try:
    for i in range(360):                     # deux heures, un essai toutes les 20 secondes
        horloge[0] += 20
        essai(inconnu, "faux", ip=f"41.8.{i // 250}.{i % 250}")
        if i >= 60 and i % 6 == 0:           # 50 fois, il essaie d'entrer
            for qui, c, mdp, nom in (("habituel", habituel, MAITRE, ""), ("telephone", telephone, MAITRE, ""),
                                     ("neuf, mot de passe du site", app.test_client(), MAITRE, ""),
                                     ("neuf, son compte", app.test_client(), "a-lui", "admin")):
                dedans[qui] += essai(c, mdp, nom, ip=f"41.9.0.{i % 250}").status_code == 302
                c.get("/logout")
    check("deux heures d'attaque : son navigateur habituel entre 50 fois sur 50", dedans["habituel"] == 50, dedans)
    check("un navigateur connu par son compte aussi", dedans["telephone"] == 50, dedans)
    check("navigateur neuf : son nom de compte et son mot de passe entrent 50 fois sur 50",
          dedans["neuf, son compte"] == 50, dedans)
    check("navigateur neuf, mot de passe du site seul : encore en pause (limite connue)",
          dedans["neuf, mot de passe du site"] < 50, dedans)
    check("l'inconnu n'a pas gagné d'essais : 30 par 10 minutes au plus", len(vus) <= 30 * 12, len(vus))
    print(f"     (deux heures : {dedans} ; essais de l'inconnu comparés : {len(vus)} sur 360)")
    vus.clear()
    horloge[0] += 700
    for i in range(1200):                    # en rafale : 1200 essais en dix minutes
        horloge[0] += 0.5
        essai(inconnu, "faux", ip=f"41.10.{i // 250}.{i % 250}")
    check("en rafale : 30 essais comparés sur 1200", len(vus) == 30, len(vus))
finally:
    w.time.time, w.hmac_compare_str = _vrai, _pareil

app = neuve()
c = connu(app, ip="41.6.0.9")
for _ in range(9):
    essai(app.test_client(), "faux", ip="41.6.0.9")
check("un inconnu qui écrit SON adresse ne bloque pas non plus son navigateur",
      essai(c, MAITRE, ip="41.6.0.9").status_code == 302)
c.get("/logout")
reps = [essai(c, "faux", ip="41.6.1.1") for _ in range(17)]
check("le navigateur reconnu reste limité : 8 essais ratés, puis 8 comme un inconnu, puis bloqué",
      not bloque(reps[15]) and bloque(reps[16]))
c2 = connu(app, ip="41.6.2.1")
check("ses erreurs ne mettent pas le site en pause pour les autres", c2 is not None)

app = neuve()
c = admin()
c.application = app
c.get("/")
c.get("/logout")
noyer(app)
check("déjà connecté avant la mise à jour : ouvrir le site suffit à être reconnu",
      essai(c, MAITRE, ip="41.6.3.1").status_code == 302)
c.get("/logout")
r = c.get("/")
check("la preuve seule ne donne aucun droit : c'est la page de connexion", 'name="password"' in r.get_data(as_text=True)
      and c.post("/settings/role/add", data={"username": "x"}).status_code in (302, 401, 403))
p = preuves(c)
check("la preuve : illisible par le JavaScript, jamais envoyée par un autre site",
      len(p) == 1 and p[0].http_only and p[0].same_site == "Lax", p)

print("   La preuve ne s'invente pas")


def avec(valeur):
    k = app.test_client()
    k.set_cookie("navigateur_reconnu", valeur)
    return essai(k, MAITRE, ip="41.6.4.1")


bonne = p[0].value if p else ""
check("la vraie, copiée, est reconnue (témoin)", bonne and not refuse(avec(bonne)))
faux = {"vide": "", "admin": "admin", "modifiée": bonne[:-2] + ("AA" if bonne[-2:] != "AA" else "BB"),
        "signée par une autre clé": URLSafeTimedSerializer("autre", salt="navigateur-reconnu").dumps("admin"),
        "sans signature": bonne.rsplit(".", 1)[0]}
check("inventée, modifiée ou signée ailleurs : inconnu", all(refuse(avec(v)) for v in faux.values()),
      {n: avec(v).status_code for n, v in faux.items()})
b = connu(app, "a-bob", "bob", ip="41.6.5.1")
check("un compte limité n'en reçoit pas : elle servirait à essayer le mot de passe du site",
      not preuves(b) and refuse(essai(b, MAITRE, ip="41.6.5.2")))
w.WEB_PASSWORD = "nouveau-mot"
try:
    k = app.test_client()
    k.set_cookie("navigateur_reconnu", bonne)
    check("mot de passe du site changé : les anciennes preuves ne valent plus",
          refuse(essai(k, "nouveau-mot", ip="41.6.6.1")))
finally:
    w.WEB_PASSWORD = MAITRE
w.time.time = lambda: _vrai() + 181 * 86400
try:
    noyer(app, reseau=11)
    check("après 180 jours sans venir : plus reconnu", refuse(avec(bonne)))
finally:
    w.time.time = _vrai

print("   La preuve suit le compte")


def sort(cas):
    """Un ancien admin garde sa preuve ; vrai si elle lui évite encore la pause."""
    COMPTES["enzo"] = {"role": "admin", "password_hash": w._hash_password("a-enzo")}
    a = neuve()
    k = connu(a, "a-enzo", "enzo", ip="41.6.8.1")
    assert preuves(k)
    w.time.time = lambda: _vrai() + 5
    try:
        if cas == "désactivé":
            COMPTES["enzo"]["disabled"] = True
        elif cas == "supprimé":
            del COMPTES["enzo"]
        elif cas == "devenu chatteur":
            COMPTES["enzo"]["role"] = "chatter"
        elif cas == "mot de passe changé":
            w._bump_auth_epoch("enzo")
        noyer(a, reseau=12)
        return essai(k, MAITRE, ip="41.6.8.2").status_code == 302
    finally:
        w.time.time = _vrai


check("compte admin en règle : reconnu (témoin)", sort(""))
for _cas in ("désactivé", "supprimé", "devenu chatteur", "mot de passe changé"):
    check(f"compte {_cas} : sa preuve ne vaut plus", not sort(_cas))
w._AUTH_EPOCHS_FILE.unlink(missing_ok=True)
COMPTES.pop("enzo", None)

app = neuve()
mac = connu(app)
vole = app.test_client()
vole.set_cookie("navigateur_reconnu", preuves(mac)[0].value)
for _ in range(20):
    essai(vole, "faux", ip="41.6.9.1")
check("preuve volée et usée exprès : le propriétaire entre quand même de son navigateur",
      essai(mac, MAITRE, ip="41.6.9.2").status_code == 302)

app = neuve()
partage = connu(app)
preuve, passes = preuves(partage)[0].value, []
w.hmac_compare_str = lambda m, a, b: (passes.append(a) if b == MAITRE and a == "faux" else None) or _pareil(m, a, b)
try:
    for i in range(300):                     # un chatteur, sur un ordinateur où le propriétaire est passé
        if i % 7 == 6:
            essai(partage, "a-bob", "bob", ip=f"41.13.{i // 250}.{i % 250}")
            partage.get("/logout")
        essai(partage, "faux", ip=f"41.13.{i // 250}.{i % 250}")
finally:
    w.hmac_compare_str = _pareil
check("ordinateur partagé : entrer avec un petit compte ne remet pas les essais à zéro (8 + 30 au plus)",
      len(passes) <= 38 and preuves(partage)[0].value == preuve, len(passes))

app = neuve()
noyer(app)
page = essai(app.test_client(), MAITRE, ip="41.6.7.1").get_data(as_text=True)
check("sur un navigateur neuf, la page dit quoi faire", "nom de compte" in page and "navigateur" in page,
      _re.sub("<[^>]+>", " ", page)[-300:])
del COMPTES["bob"]

print("6. La liste des sessions")
fichier = TMP / "data" / "active_sessions.json"
fichier.unlink(missing_ok=True)
app = neuve()
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/1"}


def entre(ip):
    k = app.test_client()
    k.post("/", data={"username": "admin", "password": "a-lui"}, headers={"CF-Connecting-IP": ip, **UA})
    with k.session_transaction() as s:
        return s.get("session_id")


a, b, a2 = entre("41.4.0.1"), entre("41.4.0.2"), entre("41.4.0.1")
ips = sorted(s["ip"] for s in json.loads(fichier.read_text()))
check("deux personnes au même navigateur : deux sessions, avec leur adresse",
      a and b and a != b and ips == ["41.4.0.1", "41.4.0.2"], (a, b, ips))
check("la même personne revient : même session", a == a2)
entre("<img src=x onerror=alert(1)>")
check("un en-tête qui n'est pas une adresse n'est jamais écrit", "<img" not in fichier.read_text())

for i in range(60):
    entre(f"41.5.0.{i}")
k = admin()
k.application = app
page = k.get("/?tab=ssecurity").get_data(as_text=True)
check("60 sessions de plus : la plus ancienne se voit encore et se déconnecte",
      "41.4.0.2" in page and f"value='{b}'" in page and page.count("41.5.0.") == 60, page.count("41.5.0."))

print("7. Isolation")
check("rien écrit dans le vrai data/",
      (sorted(str(p) for p in (BOT / "data").rglob("*")) if (BOT / "data").exists() else None) == AVANT)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  - " + k)
sys.stdout.flush()
os._exit(1 if KO else 0)
