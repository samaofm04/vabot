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

print("5. La liste des sessions")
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

print("6. Isolation")
check("rien écrit dans le vrai data/",
      (sorted(str(p) for p in (BOT / "data").rglob("*")) if (BOT / "data").exists() else None) == AVANT)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  - " + k)
sys.stdout.flush()
os._exit(1 if KO else 0)
