# -*- coding: utf-8 -*-
"""Noms de fichiers, identités et adresses reçus : rien ne sort du dossier prévu,
et le serveur ne va jamais lire une adresse interne.

    python tests_chemins_non_controles.py

Tout se passe dans un dossier temporaire ; aucune requête ne part sur internet
(yt-dlp, requests et la source payante sont remplacés).
"""
import asyncio
import io
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
tmp = Path(tempfile.mkdtemp())
os.chdir(tmp)          # web_upload et cogs/welcome lisent « data/ » depuis ici

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom + ("" if cond or detail == "" else f"  [{detail}]"))


data = tmp / "data"
ids = data / "identities"
LONG = "v2_" + "a" * 35        # un dossier renommé peut dépasser les 26 lettres
for chemin in ("identities/lea/posts/privee.jpg", "identities/lea/brutes/rush.mp4",
               "identities/v2_x/posts/pro.jpg", f"identities/{LONG}/posts/longue.jpg",
               "_corbeille_test/lea/brutes/secret.mp4"):
    f = data / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"octets de " + chemin.encode())
(data / "sync_token.txt").write_text("jeton-de-test")

import dashboard_cache as dc

# rangé d'office à côté du code : ici, dans le dossier temporaire
dc._STORE = dc.SnapshotStore(data / "dashboard_snapshots", "test")
import web_upload as w

w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}}
app = w.create_app()
adm = app.test_client()
with adm.session_transaction() as se:
    se["auth"] = True
    se["username"] = "admin"

# ------------------------------------------------ 1. le jeton de synchro
print("Synchro du Vault PRO")
c = app.test_client()      # l'agent n'a que le jeton, pas de session
H = {"X-Sync-Token": "jeton-de-test"}


def lire(route, **q):
    return c.get(route, query_string=q, headers=H)


def pousser(ident, nom="n.jpg"):
    return c.post("/sync/push", headers=H, content_type="multipart/form-data",
                  data={"identity": ident, "kind": "posts", "file": (io.BytesIO(b"x"), nom)})


def fichiers():
    return {str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.suffix in (".jpg", ".mp4")}


for piege in ("v2_x/../lea", "v2_/../lea", "v2_x/../../identities/lea", "v2_x\\..\\lea"):
    check(f"liste : « {piege} » ne montre pas les photos de lea",
          "privee.jpg" not in (lire("/sync/list", identity=piege, kind="posts").json.get("files") or []))
    r = lire("/sync/get", identity=piege, kind="posts", file="privee.jpg")
    check(f"lecture : « {piege} » ne rend pas la photo de lea", r.status_code == 404, r.status_code)
check("textes : le nom piégé est nettoyé",
      "/" not in lire("/sync/text", identity="v2_x/../lea", kind="bios").json["identity"])
avant = fichiers()
pousser("v2_x/../lea")
pousser("v2_x/../../../dehors")
neufs = fichiers() - avant
check("dépôt : rien n'arrive chez lea ni hors de la bibliothèque", neufs and all(
    n.startswith("data/identities/v2_") for n in neufs), neufs)
check("dépôt : aucun dossier créé à côté", not (tmp / "dehors").exists() and not (data / "dehors").exists())

for nom in ("x", "v2_x", " V2_X "):
    check(f"normal : « {nom} » liste le Vault PRO de x",
          lire("/sync/list", identity=nom, kind="posts").json["files"] == ["pro.jpg"])
check("normal : la photo se lit", lire("/sync/get", identity="x", kind="posts", file="pro.jpg").data.endswith(b"pro.jpg"))
check("normal : un dossier au nom long, déjà là, répond toujours",
      lire("/sync/list", identity=LONG, kind="posts").json["files"] == ["longue.jpg"])
r = pousser("v2_neuve")
check("normal : un dépôt crée le nouveau dossier", r.json["ok"] and (ids / "v2_neuve/posts/n.jpg").is_file())
check("normal : l'ancien agent (jeton dans l'adresse) lit toujours",
      c.get("/sync/list?identity=x&kind=posts&t=jeton-de-test").json["files"] == ["pro.jpg"])
check("sans jeton : refusé", c.get("/sync/list?identity=x&kind=posts").status_code == 403)

# ------------------------------------------------ 2. l'examen de texte
print("Repérer le texte")
lances = []
vrai_lancer = w._lancer_scan_texte
w._lancer_scan_texte = lambda i, r=False: (lances.append(i) or True, "lancé")
for piege in ("../_corbeille_test/lea", "lea/../../_corbeille_test/lea", str(data / "_corbeille_test/lea"), "inconnue"):
    j = adm.get("/cloud/scan_texte_etat", query_string={"identity": piege}).json
    check(f"état : « {piege[-32:]} » refusé, aucune vidéo comptée",
          j["ok"] is False and "rapport" not in j and j.get("error"), j)
    j = adm.post("/cloud/scan_texte", data={"identity": piege}).json
    check(f"lancement : « {piege[-32:]} » refusé", j["ok"] is False and j.get("error"), j)
check("aucun examen lancé hors des identités", lances == [], lances)
j = adm.get("/cloud/scan_texte_etat?identity=LEA").json
check("normal : le rapport de lea arrive", j["ok"] and j["rapport"]["total_brutes"] == 1, j)
check("normal : l'état seul, sans identité", adm.get("/cloud/scan_texte_etat").json["ok"] is True)
check("normal : l'examen de lea se lance",
      adm.post("/cloud/scan_texte", data={"identity": "lea"}).json["ok"] and lances[-1:] == ["lea"])
w._lancer_scan_texte = vrai_lancer

# ------------------------------------------------ 3. les adresses de reels
print("Vidéo et texte d'un reel")
import requests
import reels_source
import veille_telegram as vt
import yt_dlp

vues = []              # toute adresse que le serveur va chercher


class FauxYdl:
    def __init__(self, o):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, u, download=False):
        vues.append(u)
        return {"description": "la légende du reel"}


def faux_dl(u, **k):
    vues.append(u)
    return b"v" * 2000


yt_dlp.YoutubeDL = FauxYdl
vt.download_via_ytdlp = faux_dl
vt._find_ig_cookies = lambda: "cookies-de-test"
reels_source.configured = lambda: True
reels_source.fetch_video_urls = lambda us, **k: vues.extend(us) or {}
w._scrape_ig_page_for_video = lambda sc: ""


def refuse(*a, **k):
    raise RuntimeError("pas de réseau pendant les tests")


requests.get = refuse


def essai(route, url):
    """Les adresses que le serveur est allé chercher pour cette demande."""
    vues.clear()
    r = adm.get(route, query_string={"url": url})
    for _ in range(100):
        if not any(s.get("running") for s in list(w._ENSURE_VIDEO_STATE.values())):
            break
        time.sleep(0.02)
    return r.json, list(vues)


PIEGES = ("http://127.0.0.1:8795/convs#/p/abc{}", "http://localhost/etat.json?x=/reel/abd{}",
          "http://192.168.1.1/p/abe{}", "http://169.254.169.254\\.instagram.com/p/abf{}",
          "file:///etc/passwd#/p/abg{}")
for n, route in enumerate(("/insta/ensure_video", "/insta/fetch_caption")):
    for p in PIEGES:
        _, allees = essai(route, p.format(n))
        check(f"{route} : « {p[:34]} » n'est jamais ouverte",
              all(a.startswith("https://www.instagram.com/") for a in allees), allees)
j, allees = essai("/insta/ensure_video", "https://www.instagram.com/someone/reel/NORMAL_1/?igsh=x")
check("normal : le reel est téléchargé sur Instagram",
      j.get("downloading") and set(allees) == {"https://www.instagram.com/reel/NORMAL_1/"}, (j, allees))
check("normal : puis il est prêt", essai("/insta/ensure_video", "https://www.instagram.com/reel/NORMAL_1/")[0] == {"ready": True})
j, allees = essai("/insta/fetch_caption", "https://www.instagram.com/p/NORMAL-2/")
check("normal : le texte d'un post arrive",
      j == {"ok": True, "caption": "la légende du reel"} and allees == ["https://www.instagram.com/p/NORMAL-2/"], (j, allees))
check("une adresse sans reel reste refusée", essai("/insta/ensure_video", "https://www.instagram.com/x/")[0].get("dead") is True)

# ------------------------------------------------ 4. /intropics remove
print("/intropics remove")
import doublons_vault as dv
import cogs.welcome as cw

for attr in ("DATA", "CORBEILLE", "CORBEILLE_SUPPRESSIONS", "SUPPRIMES", "JOURNAL", "EXCEPTIONS", "DOSSIER_MD5"):
    setattr(dv, attr, data / getattr(dv, attr).name if attr != "DATA" else data)
photos = cw.INTRO_IMAGES_DIR
photos.mkdir(parents=True)
(photos / "01_a.jpg").write_bytes(b"photo a")
(photos / "02_b.png").write_bytes(b"photo b")
(data / "users.json").write_text("{}")
(tmp / ".env").write_text("X=1")
(ids / "lea/posts/autre.jpg").write_bytes(b"autre")
check("les photos du test sont dans le dossier temporaire", tmp.resolve() in photos.resolve().parents)


class Rep:
    def __init__(self):
        self.dits = []

    async def send_message(self, t, **k):
        self.dits.append(t)

    async def defer(self, **k):
        pass


class Moi:
    async def require_admin(self, i):
        return True


def retirer(nom):
    it = type("I", (), {})()
    it.response = Rep()
    it.followup = type("F", (), {"send": it.response.send_message})()
    act = type("A", (), {"value": "remove"})()
    asyncio.run(cw_remove(Moi(), it, act, None, nom))
    return " ".join(it.response.dits)


cw_remove = next(v for v in vars(cw).values() if isinstance(v, type) and hasattr(v, "intropics")).intropics.callback
for nom, cible in (("../users.json", data / "users.json"), ("../../.env", tmp / ".env"),
                   ("../identities/lea/posts/autre.jpg", ids / "lea/posts/autre.jpg"),
                   (str((data / "users.json").resolve()), data / "users.json")):
    # remis à chaque fois : sur l'ancien code, le fichier vient de partir
    cible.write_bytes(b"{}")
    dit = retirer(nom)
    check(f"« {nom[-34:]} » : introuvable, le fichier reste", cible.is_file() and "introuvable" in dit, dit)
dit = retirer("01_a.jpg")
check("normal : la photo quitte la liste", "supprimee" in dit and [p.name for p in cw.list_intro_images()] == ["02_b.png"], dit)
restes = list((data / "_corbeille_suppressions").rglob("01_a.jpg"))
check("normal : elle est à la corbeille, intacte", len(restes) == 1 and restes[0].read_bytes() == b"photo a")


async def pendant_un_rangement():
    """Le rangement des doublons tient le verrou : le bot doit continuer à tourner."""
    it = type("I", (), {})()
    it.response = Rep()
    it.followup = type("F", (), {"send": it.response.send_message})()
    act = type("A", (), {"value": "remove"})()
    dv._VERROU.acquire()
    secours = threading.Timer(1.5, dv._VERROU.release)   # sans correctif, tout attend ici
    secours.start()
    debut = time.monotonic()
    tache = asyncio.ensure_future(cw_remove(Moi(), it, act, None, "02_b.png"))
    await asyncio.sleep(0.05)
    attente = time.monotonic() - debut
    await tache
    return attente, " ".join(it.response.dits)


attente, dit = asyncio.run(pendant_un_rangement())
check("pendant un rangement des doublons, le bot ne se fige pas", attente < 1, round(attente, 2))
check("puis la photo part bien", "supprimee" in dit and cw.list_intro_images() == [], dit)
check("un nom absent : introuvable", "introuvable" in retirer("99_z.jpg"))

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)
