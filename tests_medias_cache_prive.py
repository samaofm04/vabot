# -*- coding: utf-8 -*-
"""Un média qui demande une session ne part jamais « Cache-Control: public »
(audit du 31/12/2026, acces-b-03 et fichiers-05).

    python tests_medias_cache_prive.py

« public » autorise Cloudflare, devant le site, à garder le fichier et à le
resservir sans repasser par la connexion. Le navigateur de la personne
connectée, lui, doit garder l'image aussi longtemps qu'avant.

Le test se recopie avec les seuls fichiers suivis par git dans un dossier
temporaire : beaucoup de modules lisent data/ à côté de leur propre fichier,
changer de dossier courant ne suffirait pas à épargner le vrai data/.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
if os.environ.get("_MEDIAS_CACHE_COPIE") != str(ICI):
    copie = Path(tempfile.mkdtemp(prefix="medias_cache_")).resolve()
    try:
        noms = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                              cwd=ICI, capture_output=True, check=True).stdout.decode().split("\0")
        for nom in noms:
            if not nom or nom.split("/")[0] in ("data", ".claude") or nom.startswith(".env") or not (ICI / nom).is_file():
                continue
            (copie / nom).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ICI / nom, copie / nom)
        code = subprocess.run([sys.executable, str(copie / Path(__file__).name)], cwd=copie,
                              env={**os.environ, "_MEDIAS_CACHE_COPIE": str(copie)}).returncode
    finally:
        shutil.rmtree(copie, ignore_errors=True)
    sys.exit(code)

import io                                                          # noqa: E402

from PIL import Image                                              # noqa: E402

import web_upload as w                                             # noqa: E402
import insta_scraper                                               # noqa: E402
import models_vault as mv                                          # noqa: E402
import mypuls                                                      # noqa: E402
import photos_profil as pfp                                        # noqa: E402
import veille                                                      # noqa: E402

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom + ("" if cond else f"  → {detail}"))


def image(fmt="JPEG"):
    b = io.BytesIO()
    # du bruit : la Veille ignore une miniature de moins de 512 octets
    Image.effect_noise((200, 200), 60).convert("RGB").save(b, fmt)
    return b.getvalue()


def poser(p, octets):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(octets)


JPG, PNG = image(), image("PNG")
ident = w.IDENTITIES_DIR / "essai"
poser(ident / "posts" / "photo.jpg", JPG)
poser(ident / "posts" / "casse.jpg", b"pas une image")        # vignette impossible : l'original est servi
poser(ident / "videos" / "clip.mp4", b"\0" * 4000)
poser(ident / "avatar.png", PNG)
poser(w.PROFILE_PICS_DIR / "pp.jpg", JPG)
poser(w.PROFILE_PICS_DIR / "casse.jpg", b"pas une image")
poser(w.DATA_DIR / "profile_pic.png", PNG)
poser(w.DATA_DIR / "sfs_proofs" / "preuve.png", PNG)
poser(veille.chemin_thumb("abcdef123456"), JPG)
poser(mv.PHOTOS / "emma.jpg", JPG)
poser(ICI / "essai_pp.jpg", JPG)
insta_scraper.local_pp_path = lambda h: ICI / "essai_pp.jpg" if h == "connu" else None
mypuls.get_avatar_bytes = lambda *_a, **_k: {"ok": True, "content": JPG, "content_type": "image/jpeg"}
pfp.chemin_fichier = lambda *_a: ICI / "essai_pp.jpg"
os.environ["RIG_API_TOKEN"] = "jeton-essai"
w._load_web_users = lambda *_a, **_k: {"admin": {"role": "admin"}}

app = w.create_app()
adm = app.test_client()
with adm.session_transaction() as s:
    s.update(auth=True, username="admin", role="admin")           # sans « Se souvenir de moi »
anonyme = app.test_client()


def entete(r):
    return r.headers.get("Cache-Control") or ""


def duree(r):
    m = re.search(r"max-age=(\d+)", entete(r))
    return int(m.group(1)) if m else None


print("CONNECTÉ : LE NAVIGATEUR GARDE, LE CACHE PARTAGÉ NON")
JOUR, HEURE = 86400, 3600
for adresse, attendu in (
        ("/cloud/file/essai/posts/photo.jpg", JOUR),
        ("/cloud/file/essai/videos/clip.mp4", JOUR),
        ("/cloud/thumb/essai/posts/photo.jpg", JOUR),
        ("/cloud/thumb/essai/posts/casse.jpg", HEURE),
        ("/cloud/thumb/pp/pp.jpg", JOUR),
        ("/cloud/thumb/pp/casse.jpg", HEURE),
        ("/cloud/pp/pp.jpg", JOUR),
        ("/identity/avatar/essai", HEURE),
        ("/account/profile_pic", JOUR),
        ("/mypuls/avatar/1733", JOUR),
        ("/veille/thumb/abcdef123456", 7 * JOUR),
        ("/insta/pp/connu", JOUR),
        ("/vault/models/photo/emma", HEURE),
        ("/pfp/fichier/style/a.jpg", HEURE)):
    r = adm.get(adresse)
    check(f"{adresse} : servi, « private », {attendu} s",
          r.status_code == 200 and len(r.data) > 0 and "private" in entete(r) and "public" not in entete(r)
          and duree(r) == attendu, (r.status_code, entete(r)))
r = adm.get("/sfs_proof/preuve.png")
check("/sfs_proof : servi, jamais « public »", r.status_code == 200 and "public" not in entete(r), (r.status_code, entete(r)))
r = adm.get("/insta/pp/inconnu")
check("un compte sans photo : le 404 reste gardé une heure, dans le navigateur seul",
      r.status_code == 404 and "private" in entete(r) and duree(r) == HEURE, (r.status_code, entete(r)))

print("CE QUI MARCHAIT MARCHE ENCORE")
r = adm.get("/cloud/file/essai/videos/clip.mp4", headers={"Range": "bytes=0-99"})
check("lecture d'une vidéo par morceaux : 206", r.status_code == 206 and len(r.data) == 100 and "private" in entete(r),
      (r.status_code, entete(r)))
r = adm.get("/cloud/file/essai/posts/photo.jpg")
r2 = adm.get("/cloud/file/essai/posts/photo.jpg", headers={"If-None-Match": r.headers.get("ETag", "")})
check("image déjà vue : 304, rien n'est retéléchargé, durée gardée",
      r2.status_code == 304 and "private" in entete(r2) and duree(r2) == JOUR, (r2.status_code, entete(r2)))
r = adm.get("/noctus/fonts.css")
check("les polices, visibles de tous, restent « public »", r.status_code == 200 and "public" in entete(r), (r.status_code, entete(r)))

print("SANS COMPTE")
for adresse in ("/cloud/file/essai/posts/photo.jpg", "/cloud/file/essai/videos/clip.mp4", "/cloud/thumb/essai/posts/photo.jpg",
                "/cloud/thumb/pp/pp.jpg", "/cloud/pp/pp.jpg", "/identity/avatar/essai", "/sfs_proof/preuve.png",
                "/pfp/fichier/style/a.jpg", "/insta/proxy_video"):
    r = anonyme.get(adresse)
    check(f"{adresse} : refusé, et le refus ne se garde nulle part",
          r.status_code in (302, 401) and "no-store" in entete(r) and "public" not in entete(r), (r.status_code, entete(r)))

print("LE POSTE DU PARC")
jeton = {"X-Rig-Token": "jeton-essai"}
r = anonyme.get("/api/rig/avatar/essai", headers=jeton)
check("/api/rig/avatar (jeton) : servi, « private », 3600 s",
      r.status_code == 200 and "private" in entete(r) and duree(r) == HEURE, (r.status_code, entete(r)))

print("AUCUN AUTRE")
source = (ICI / "web_upload.py").read_text(encoding="utf-8")
blocs = re.split(r"\n    @app\.route\(", source)
fautifs = [b.split("\n")[0] for b in blocs[1:] if '"public, max-age' in b and ("is_auth()" in b or "_rig_ok()" in b)]
check("aucune route à session n'écrit « public »", not fautifs, fautifs)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)                       # les boucles de fond du site ne retiennent pas la sortie
