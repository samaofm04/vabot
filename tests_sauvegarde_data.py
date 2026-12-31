# -*- coding: utf-8 -*-
"""La sauvegarde de data/ (/admin/backup_data) ne part plus par un simple lien.

    python tests_sauvegarde_data.py

Audit du 31/12/2026 (secrets-09, acces-b-15, fichiers-06) : la route répondait
à un GET. Un lien ouvert par un admin, ou l'onglet rechargé, lançait un zip de
tout data/, et deux à la fois si on insistait (vu sur le VPS le 21/07 : deux
zips de 1,48 Go à dix secondes d'écart).

Tout tourne dans une copie temporaire du code, avec un data/ fabriqué : le
vrai data/ n'est ni lu ni écrit.
"""
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from collections import namedtuple
from pathlib import Path

BOT = Path(__file__).parent.resolve()
COPIE = Path(tempfile.mkdtemp(prefix="sauvegarde_data_")).resolve()
for _p in BOT.iterdir():
    # ni .env, ni data/, ni .git, ni sauvegardes : du code, rien d'autre
    if _p.is_file() and _p.suffix in (".py", ".js", ".css", ".html", ".json", ".txt"):
        shutil.copy2(_p, COPIE / _p.name)
    elif _p.is_dir() and _p.name in ("cogs", "utils", "static", "brand", "emojis", "noctus", "mypuls_watchdog"):
        shutil.copytree(_p, COPIE / _p.name)
os.chdir(COPIE)
sys.path[:] = [str(COPIE)] + [p for p in sys.path if p and Path(p).resolve() != BOT]

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{str(detail)[:300]}]"))


import web_upload as wu          # noqa: E402

app = wu.create_app()
app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
check("le code testé est bien la copie, pas le dépôt", Path(wu.__file__).resolve().parent == COPIE, wu.__file__)

DATA, ZIPS = COPIE / "data", COPIE / "data_backups"
DATA.mkdir(exist_ok=True)
(DATA / "essai.json").write_text('{"a": 1}', encoding="utf-8")
(DATA / "film.mp4").write_bytes(b"x" * 10)
wu._save_web_users({"chat": {"role": "chatter", "password": "x"}})
URL = "/admin/backup_data"


def client(role=None, nom="admin"):
    cl = app.test_client()
    if role:
        with cl.session_transaction() as s:
            s["auth"], s["username"], s["role"] = True, nom, role
            if nom == "admin":
                s["legacy_owner"] = True
    return cl


def fichiers(motif="checkpoint_*"):
    return sorted(p.name for p in ZIPS.glob(motif)) if ZIPS.exists() else []


def vider():
    for p in (ZIPS.glob("*") if ZIPS.exists() else ()):
        p.unlink()


def fils():
    return [t for t in threading.enumerate() if "_zip_bg" in t.name]


def attendre(cond, s=10.0):
    fin = time.time() + s
    while time.time() < fin:
        if cond():
            return True
        time.sleep(0.02)
    return bool(cond())


def au_repos():
    return attendre(lambda: not fils())


ad = client("owner")

print("1. Un lien ouvert ne lance rien")
r = ad.get(URL, headers={"Referer": "https://ailleurs.exemple/"})
au_repos()
check("un admin suit un lien venu d'ailleurs : aucune sauvegarde", fichiers() == [], fichiers())
check("la page s'ouvre", r.status_code == 200, r.status_code)
html = r.get_data(as_text=True)
bouton = re.search(r'<form[^>]*method="post"[^>]*action="/admin/backup_data"[^>]*>.*?<button', html, re.S | re.I)
check("elle porte le bouton qui lance la sauvegarde", bool(bouton), html[:200])
time.sleep(1.1)
ad.get(URL)
ad.head(URL)
au_repos()
check("l'onglet rechargé n'en lance pas non plus", fichiers() == [], fichiers())
vider()

print("2. Un clic sur le bouton lance la sauvegarde")
r = ad.post(URL)
check("le clic ramène sur la page (recharger ne renvoie pas le formulaire)",
      r.status_code == 303 and r.headers.get("Location", "").endswith(URL), (r.status_code, r.headers.get("Location")))
au_repos()
faits = fichiers()
check("un zip, un seul, et plus de .part", len(faits) == 1 and faits[0].endswith(".zip"), faits)
if len(faits) == 1 and faits[0].endswith(".zip"):
    noms = zipfile.ZipFile(ZIPS / faits[0]).namelist()
    check("il contient les données, sans les vidéos, comme avant", "essai.json" in noms and "film.mp4" not in noms, noms[:8])
    check("la page le montre", faits[0] in ad.get(URL).get_data(as_text=True))
j = ad.get(URL + "?list=1").get_json(silent=True) or {}
check("?list=1 rend toujours la liste", [x["fichier"] for x in j.get("sauvegardes", [])] == faits, j)
vider()

print("3. Jamais deux à la fois")
feu, vrai_write = threading.Event(), zipfile.ZipFile.write


def write_lent(self, *a, **k):
    feu.wait(10)
    return vrai_write(self, *a, **k)


zipfile.ZipFile.write = write_lent
ad.post(URL)
attendre(lambda: fichiers("*.part"))
time.sleep(1.1)                      # une autre seconde : un autre nom de fichier
r = ad.post(URL)
time.sleep(0.2)
check("deuxième clic pendant la première : une seule tourne", len(fils()) == 1 and len(fichiers()) == 1, (len(fils()), fichiers()))
page = ad.get(URL).get_data(as_text=True)
check("la page dit qu'elle est en cours, sans bouton", "en cours" in page and "<button" not in page, page[:300])
feu.set()
au_repos()
zipfile.ZipFile.write = vrai_write
check("à la fin : un seul zip", len(fichiers()) == 1 and fichiers()[0].endswith(".zip"), fichiers())
vider()
b = threading.Barrier(6)


def ensemble():
    c = client("owner")
    b.wait()
    c.post(URL)


feu.clear()
zipfile.ZipFile.write = write_lent
ts = [threading.Thread(target=ensemble) for _ in range(6)]
[t.start() for t in ts]
[t.join() for t in ts]
n = len(fils())
feu.set()
au_repos()
zipfile.ZipFile.write = vrai_write
check("six clics au même instant : une seule sauvegarde", n == 1 and len(fichiers()) == 1, (n, fichiers()))
vider()

print("4. Une sauvegarde coupée ne bloque pas la suivante")
ZIPS.mkdir(exist_ok=True)
(ZIPS / "checkpoint_20260101_000000.part").write_bytes(b"coupe")
(ZIPS / "checkpoint_20260101_000000.zip").write_bytes(b"ancien")
page = ad.get(URL).get_data(as_text=True)
check("la page dit qu'elle a été coupée, avec le bouton", "coupée" in page and "<button" in page, page[-400:])
ad.post(URL)
au_repos()
check("le morceau laissé par un redémarrage est retiré, le bouton remarche",
      not fichiers("*.part") and len(fichiers("*.zip")) == 2, fichiers())
check("et le message s'en va", "coupée" not in ad.get(URL).get_data(as_text=True))
check("les anciennes sauvegardes ne sont pas touchées", (ZIPS / "checkpoint_20260101_000000.zip").read_bytes() == b"ancien")
vider()

print("5. Le disque ne se remplit plus jusqu'au bout")
vrai_usage = shutil.disk_usage
U = namedtuple("usage", "total used free")
shutil.disk_usage = lambda p: U(193 * 10**9, 192 * 10**9, 10**9)
ad.post(URL)
au_repos()
shutil.disk_usage = vrai_usage
check("plus assez de place : arrêt, rien ne reste", fichiers() == [], fichiers())
check("et la page le dit", "place" in ad.get(URL).get_data(as_text=True))
ad.post(URL)
au_repos()
check("la place revenue, un clic suffit", len(fichiers("*.zip")) == 1, fichiers())
check("l'ancien message a disparu", "place" not in ad.get(URL).get_data(as_text=True))
vider()

print("6. Qui peut")
# Le POST ne protège du lien piégé que si le cookie ne suit pas un formulaire
# envoyé depuis un autre site : c'est SameSite=Lax qui le garantit.
check("le cookie ne suit pas un formulaire venu d'ailleurs", app.config["SESSION_COOKIE_SAMESITE"] in ("Lax", "Strict"))
wu._save_web_users({"chat": {"role": "chatter", "password": "x"}, "bras": {"role": "admin", "password": "x"}})
second = client("admin", "bras")
check("un compte admin autre que le propriétaire : la page", second.get(URL).status_code == 200)
r = second.post(URL)
au_repos()
check("un compte admin autre que le propriétaire : le clic marche", r.status_code == 303 and len(fichiers("*.zip")) == 1, (r.status_code, fichiers()))
vider()
for nom, cl, code in (("sans compte", client(), 401), ("rôle restreint", client("chatter", "chat"), 403)):
    for verbe in ("get", "post"):
        r = getattr(cl, verbe)(URL)
        au_repos()
        check(f"{nom}, {verbe.upper()} : {code}, rien de lancé", r.status_code == code and fichiers() == [], (r.status_code, fichiers()))
        vider()

os.chdir(BOT)
shutil.rmtree(COPIE, ignore_errors=True)
print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)
