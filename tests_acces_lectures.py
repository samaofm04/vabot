# -*- coding: utf-8 -*-
"""tests_acces_lectures.py — lectures et actions qui etaient ouvertes a tout
compte connecte (audit du 31/12/2026).

    python tests_acces_lectures.py

Tout se passe dans un dossier temporaire : ni le vrai data/, ni le reseau.
Chaque defaut est rejoue tel que l'audit l'a ecrit, puis on verifie que le
role qui a l'ecran, et l'admin, n'ont rien perdu.
"""
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
TMP = Path(tempfile.mkdtemp(prefix="acces_"))
os.chdir(TMP)
(TMP / "data").mkdir()


def _pas_de_reseau(*a, **k):
    raise OSError("reseau coupe pendant les tests")


socket.socket.connect = _pas_de_reseau
socket.create_connection = _pas_de_reseau

import dashboard_cache                                           # noqa: E402
# Ses copies de l'accueil vont sinon dans data/ a cote du code, pas du dossier courant.
dashboard_cache._STORE = dashboard_cache.SnapshotStore(TMP / "data" / "dashboard_snapshots", "essai")
import clics_portail                                             # noqa: E402
import gdrive_sync as gd                                         # noqa: E402
import mypuls                                                    # noqa: E402
import web_upload as w                                           # noqa: E402

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("OK    " if cond else "ECHEC ") + nom + (f"  [{detail}]" if detail and not cond else ""))


# Aucun chemin ne doit sortir du dossier temporaire.
gd.OAUTH_FILE = TMP / "data" / "gdrive_oauth.json"
clics_portail.FICHIER = TMP / "data" / "clics_portail.json"
for f in (gd.OAUTH_FILE, clics_portail.FICHIER, w.WEB_USERS_FILE.resolve(), w.DATA_DIR.resolve()):
    assert str(Path(f).resolve()).startswith(str(TMP.resolve())), f

w.WEB_PASSWORD = "x" * 37
os.environ["DISCORD_ADMIN_TOKEN"] = "y" * 71

ROLES = {"chatteur": ["revenus", "chatplanning"], "sfs": ["sfs"], "drive": ["clouddrive"],
         "cookies": ["smypuls"], "jeton": ["stoken"], "live": ["mypulslive"], "parc": ["remote2"],
         "accueil": ["home"], "rien": ["veille"]}
comptes = {"admin": {"username": "admin", "role": "admin"}}
comptes.update({f"u_{r}": {"username": f"u_{r}", "role": r} for r in ROLES})
w._save_web_users(comptes)
w._save_role_definitions({r: {"permissions": {k: {"enabled": True, "perms": ["view"]} for k in cles}}
                          for r, cles in ROLES.items()})

app = w.create_app()
app.config.update(TESTING=False, SESSION_COOKIE_SECURE=False)


def client(role=None):
    c = app.test_client()
    if role:
        nom = "admin" if role == "admin" else f"u_{role}"
        with c.session_transaction() as s:
            s.update(auth=True, username=nom, role=role, ep=time.time())
    return c


C = {r: client(r) for r in ["admin", *ROLES]}
ANONYME = client()


def code(role, adresse, methode="get", **k):
    r = getattr(C[role], methode)(adresse, **k)
    return r.status_code


# ── Google Drive : rebrancher le compte ─────────────────────────────────────
echanges = []


def _faux_echange(c, redirect_uri):
    echanges.append(c)
    return ""


gd.oauth_exchange = _faux_echange
gd.oauth_save_client("client-essai", "secret-essai")


def vers_google(r):
    return "accounts.google.com" in (r.headers.get("Location") or "")


for role in ("chatteur", "rien", "drive"):
    r = C[role].get("/gdrive/oauth/start")
    check(f"Drive : le role {role} ne part pas vers Google", not vers_google(r), r.headers.get("Location"))
    C[role].get("/gdrive/oauth/callback?code=AUTRE")
    check(f"Drive : le role {role} ne fait pas enregistrer son compte", not echanges)
    echanges.clear()
C["admin"].get("/gdrive/oauth/callback?code=PIEGE")
check("Drive : lien prepare, ouvert par l'admin sans demande en cours : refuse", not echanges)
echanges.clear()
r = C["admin"].get("/gdrive/oauth/start")
etat = parse_qs(urlparse(r.headers.get("Location") or "").query).get("state", [""])[0]
check("Drive : l'admin part bien vers Google", vers_google(r))
check("Drive : la demande porte un code de controle", len(etat) >= 16)
C["admin"].get("/gdrive/oauth/callback?code=PIEGE&state=autre")
check("Drive : mauvais code de controle : refuse", not echanges)
echanges.clear()
C["admin"].get("/gdrive/oauth/callback?code=PIEGE&state=%C3%A9")
check("Drive : code de controle avec un accent : refuse, sans plantage", not echanges)
echanges.clear()
r = C["admin"].get("/gdrive/oauth/start")
etat = parse_qs(urlparse(r.headers.get("Location") or "").query).get("state", [""])[0]
r = C["admin"].get(f"/gdrive/oauth/callback?code=BON&state={etat}")
check("Drive : le vrai retour de Google marche comme avant", echanges == ["BON"] and r.status_code == 302, echanges)
C["admin"].get(f"/gdrive/oauth/callback?code=ENCORE&state={etat}")
check("Drive : le meme retour ne sert pas deux fois", echanges == ["BON"], echanges)
autre = client("admin")
autre.get(f"/gdrive/oauth/callback?code=AILLEURS&state={etat}")
check("Drive : le code de controle ne vaut que dans le navigateur qui a demande", echanges == ["BON"], echanges)
check("Drive : sans compte, rien", not vers_google(ANONYME.get("/gdrive/oauth/start")))

# ── Capture de paiement d'un chatteur ───────────────────────────────────────
capture = TMP / "capture.png"
capture.write_bytes(b"\x89PNG essai")
mypuls.crypto_path_for = lambda nom: capture if nom in ("Essai", "Essai.png") else None
for role in ("rien", "sfs", "drive"):
    check(f"Capture de paiement : refusee au role {role}", code(role, "/mypuls/chatter/crypto/Essai") == 403)
check("Capture : un nom qui finit par .png ne passe pas non plus",
      code("rien", "/mypuls/chatter/crypto/Essai.png") == 403)
for role in ("chatteur", "admin"):
    r = C[role].get("/mypuls/chatter/crypto/Essai")
    check(f"Capture : toujours servie a {role} (onglet Revenus)", r.status_code == 200 and r.data == capture.read_bytes())
check("Capture : sans compte, rien", ANONYME.get("/mypuls/chatter/crypto/Essai").status_code == 302)

# ── Sondes MyPuls, messages SFS, copies de l'accueil ────────────────────────
appels = []
mypuls.decouvrir_api = lambda: (appels.append("api"), {"ok": True})[1]
mypuls.api_sfs_inbox = lambda force=False: (appels.append("inbox"), {"ok": True, "items": []})[1]
mypuls.fetch_team_stats = lambda *a, **k: (appels.append("stats"), {})[1]
mypuls.api_get = lambda *a, **k: (appels.append("get"), {})[1]
SONDES = ("/mypuls/tables_probe", "/mypuls/probe_liens?chemin=/x", "/mypuls/api_discover", "/sfssetup/sfs_inbox?refresh=1",
          "/home/snapshots")
for adresse in SONDES:
    for role in ("chatteur", "rien"):
        check(f"{adresse.split('?')[0]} : refuse au role {role}", code(role, adresse) == 403)
check("Sondes : aucun appel MyPuls parti pour ces roles", not appels, appels)
for adresse in SONDES[:4]:
    check(f"{adresse.split('?')[0]} : l'admin garde l'acces", code("admin", adresse) == 200)
check("Messages SFS : le role qui a le planning SFS garde l'acces", code("sfs", "/sfssetup/sfs_inbox") == 200)
check("« Ce que l'API sert » : le role qui a la page Cookies MyPuls garde l'acces", code("cookies", "/mypuls/api_discover") == 200)
check("tables_probe et probe_liens : aucun ecran, admin seul",
      code("cookies", "/mypuls/tables_probe") == 403 and code("cookies", "/mypuls/probe_liens") == 403)
check("Copies de l'accueil : le role qui a le Dashboard n'est pas bloque par le garde",
      code("accueil", "/home/snapshots") != 403)
check("L'accueil calcule reste ferme aux roles restreints", code("accueil", "/home/overview") == 403)
check("Les photos des models restent ouvertes", code("rien", "/mypuls/avatar/1") != 403)

# ── Liens publics du report des clics ───────────────────────────────────────
FORM = {"cle": "gms:111", "libelle": "Essai", "team_id": "111", "group_id": "222"}


def liens():
    return clics_portail.liste()


for role in ("chatteur", "rien"):
    c1 = code(role, "/clics/lien/creer", "post", data=FORM)
    check(f"Lien public : le role {role} ne peut pas en creer", c1 == 403 and not liens(), c1)
r = C["admin"].post("/clics/lien/creer", data=FORM)
check("Lien public : l'admin en cree toujours un", r.status_code == 302 and len(liens()) == 1)
if not liens():
    clics_portail.creer("gms:111", "Essai")
jeton = liens()[0]["jeton"]
c1 = code("chatteur", "/clics/lien/revoquer", "post", data={"jeton": jeton})
check("Lien public : le role chatteur ne peut pas en couper", c1 == 403 and len(liens()) == 1, c1)
regle = [str(x) for x in app.url_map.iter_rules() if str(x).startswith("/clics/<")]
check("La page publique existe toujours", bool(regle), regle)
check("La page publique ne depend pas du role", C["chatteur"].get("/clics/inconnu").status_code
      == ANONYME.get("/clics/inconnu").status_code != 403)
r = C["cookies"].post("/clics/lien/creer", data=dict(FORM, cle="gms:9"))
check("Lien public : le role qui a la page Cookies MyPuls garde le bouton", r.status_code == 302 and len(liens()) == 2)
r = C["admin"].post("/clics/lien/revoquer", data={"jeton": jeton})
check("Lien public : l'admin en coupe toujours un", len(liens()) == 1)
check("Lien public : sans compte, rien", ANONYME.post("/clics/lien/creer", data=dict(FORM, cle="z")).status_code == 302
      and len(liens()) == 1)

# ── « .js » au bout de l'adresse ────────────────────────────────────────────
check("Reglages MyPuls Live : refuses sans l'onglet", code("chatteur", "/mypulslive/settings/abc") == 403)
for fin in (".js", ".css", ".png", ".svg", ".ico", ".map", ".woff", ".woff2"):
    check(f"Reglages MyPuls Live : « {fin} » ne fait plus sauter le garde",
          code("chatteur", "/mypulslive/settings/abc" + fin) == 403)
check("Reglages MyPuls Live : le role qui a l'onglet les lit", code("live", "/mypulslive/settings/abc") == 200)
for asset in ("/parc/app.js", "/facture/app.js", "/paieequipe/app.js"):
    r = C["chatteur"].get(asset)
    check(f"{asset} : le code des pages reste servi", r.status_code == 200 and "javascript" in r.content_type, r.status_code)
for asset in ("/favicon.svg", "/favicon.ico"):
    check(f"{asset} : pas de refus", code("chatteur", asset) != 403)
check("/parc/state reste reserve", code("chatteur", "/parc/state") == 403 and code("parc", "/parc/state") != 403)

# ── La longueur du mot de passe dans la page ────────────────────────────────
pages = {r: C[r].get("/").get_data(as_text=True) for r in ("admin", "chatteur", "jeton")}
for r, p in pages.items():
    check(f"Page de {r} : rendue", len(p) > 100_000, len(p))
    check(f"Page de {r} : pas la longueur du mot de passe ni du jeton",
          "37 caract" not in p and "71 caract" not in p and "37 charac" not in p and "71 charac" not in p)


def statut(p, champ):
    bloc = p.split(f'id="form-{champ}"', 1)[1].split("</form>", 1)[0]
    return bloc.split("<b>", 1)[1].split("</b>", 1)[0].strip()


check("Admin : les deux statuts restent affiches",
      "✓" in statut(pages["admin"], "spwd") and "✓" in statut(pages["admin"], "stoken"))
check("Role sans ces ecrans : aucun statut dans la page",
      statut(pages["chatteur"], "spwd") == "" and statut(pages["chatteur"], "stoken") == "")
check("Role qui a « Token bot admin » : son statut reste",
      "✓" in statut(pages["jeton"], "stoken") and statut(pages["jeton"], "spwd") == "")
w.WEB_PASSWORD = "changeme"
check("Mot de passe par defaut : jamais dit a un role restreint", "DÉFAUT (changeme)" not in
      C["chatteur"].get("/").get_data(as_text=True))
check("Mot de passe par defaut : l'admin est toujours prevenu", "(changeme)" in
      statut(C["admin"].get("/").get_data(as_text=True), "spwd"))

if "--pages" in sys.argv:            # les pages rendues, pour node --check
    for r, p in pages.items():
        Path(sys.argv[-1], f"page_{r}.html").write_text(p, encoding="utf-8")

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)
