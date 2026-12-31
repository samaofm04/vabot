# -*- coding: utf-8 -*-
"""Les vignettes de Tenues et de Scripts > Drive ne bloquent plus le site
(audit du 31/12/2026). Un faux Drive lent, 16 fils comme le vrai serveur, des
carrés de couleur : rien ne sort sur le réseau, rien dans le vrai data/.

    python tests_tenues_vignettes.py
"""
import io
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import safe_json
import tenues_drive as td
import tenues_site as ts

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


tmp = Path(tempfile.mkdtemp())
td.REGISTRE, ts.CACHE, ts.DESACTIVEES = tmp / "r.json", tmp / "vues", tmp / "desactivees.json"
import models_vault as mv
mv.FICHIER, mv.PHOTOS = tmp / "models_vault.json", tmp / "models_vault"
safe_json.write(mv.FICHIER, {"models": mv.BASE})
import scripts_drive as sd
import scripts_site as sc
import web_upload as w
from PIL import Image

sc.DOSSIER, sc._CLE = tmp / "scripts", None


def _jpg(couleur):
    b = io.BytesIO()
    Image.new("RGB", (900, 900), couleur).save(b, "JPEG")
    return b.getvalue()


ROUGE, ouvert, lus = _jpg("red"), threading.Event(), []


class Lent:
    """Un Drive qui ne répond pas tant que `ouvert` est fermé."""

    def get(self, url, params=None, timeout=0):
        lus.append(url.rsplit("/", 1)[1])
        ouvert.wait(20)
        r = type("R", (), {})()
        r.status_code, r.content, r.text = 200, ROUGE, ""
        r.json = lambda: {"id": "x", "name": "x.jpg", "mimeType": "image/jpeg", "size": "9"}
        return r


td.gdrive_sync._session_thread = lambda: Lent()
w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}, "chat1": {"role": "chatter", "password": "x"}}
w._load_role_definitions = lambda: {}
app = w.create_app()
sc._CLE = None                              # le verrou de l'empreinte n'est pas le sujet
sd._parcourir = lambda cle: (ouvert.wait(20), {"groupes": [{"parts": [{"medias": [{"id": f"s{n}"} for n in range(60)]}]}]})[1]
ouvert.set()
sd.index("emma")
safe_json.write(td.REGISTRE, {"emma": {"tenues": {}, "sources": {
    f"t{n}": {"cat": "Feed", "recu": "2026-10-01", "nom": f"Rouge 1 - Feed {n:02}.jpg", "tenue": "Rouge 1", "copie": f"c{n}"}
    for n in range(60)}}})


def client(nom="admin", role="admin", patiente=True):
    c = app.test_client()
    if nom:
        with c.session_transaction() as se:
            se.update(auth=True, username=nom, role=role)
    if patiente:
        c.set_cookie("vignettes", "1")
    return c


def galerie(adresse, ids):
    """Une galerie entière d'un coup, sur 16 fils, puis une page légère.
    -> (la page a répondu pendant que Google traîne, les réponses)"""
    ouvert.clear()
    with ThreadPoolExecutor(16) as fils:
        l = [fils.submit(lambda i=i: client().get(adresse.format(i))) for i in ids]
        page = fils.submit(lambda: client().get("/tenues/app.js").status_code)
        try:
            vite = page.result(timeout=8) == 200
        except Exception:                                         # noqa: BLE001
            vite = False
        ouvert.set()
        return vite, [f.result() for f in l]


client().get("/tenues/app.js")               # le premier appel, plus long, hors mesure
for nom, adresse, pre in (("Tenues", "/tenues/photo/emma/{}?vignette=1", "t"), ("Scripts > Drive", "/scripts/drive/vignette/emma/{}", "s")):
    vite, l = galerie(adresse, [f"{pre}{n}" for n in range(40)])
    codes = [r.status_code for r in l]
    check(f"{nom} : 40 vignettes neuves, Google traîne, une autre page répond quand même", vite)
    check(f"{nom} : quatre se font, les autres repartent aussitôt ({codes.count(200)} / {codes.count(503)})",
          codes.count(200) == 4 and codes.count(503) == 36)
    check(f"{nom} : le refus dit quand revenir et n'est jamais gardé",
          all(r.headers.get("Retry-After") == "1" and "no-store" in r.headers["Cache-Control"] for r in l if r.status_code == 503))
    ouvert.set()
    for tour in range(20):                   # la page redemande ce qui manque
        for n in range(40):
            client().get(adresse.format(f"{pre}{n}"))
    r = [client().get(adresse.format(f"{pre}{n}")) for n in range(40)]
    im = Image.open(io.BytesIO(r[0].data))
    check(f"{nom} : redemandées, toutes arrivent, la même vignette qu'avant",
          [x.status_code for x in r] == [200] * 40 and im.size == (ts.COTE, ts.COTE)
          and all(x.data == td._petite(ROUGE, ts.COTE) for x in r) and r[0].headers["Cache-Control"] == "private, max-age=86400")
    n = len(lus)
    client().get(adresse.format(f"{pre}0"))
    check(f"{nom} : une vignette faite ne retourne pas chez Google", len(lus) == n)

# toutes les 10 minutes la liste des dossiers est relue : les vignettes déjà faites l'attendent aussi
sd._CACHE["emma"] = (time.time() - sd.FRAIS_S - 1, sd._CACHE["emma"][1])
vite, l = galerie("/scripts/drive/vignette/emma/{}", [f"s{n}" for n in range(40)])
codes = [r.status_code for r in l]
check("Scripts > Drive : la liste des dossiers se relit, une autre page répond quand même", vite)
check(f"Scripts > Drive : quatre attendent cette lecture, les autres repartent ({codes.count(200)} / {codes.count(503)})",
      codes.count(200) == 4 and codes.count(503) == 36)
check("Scripts > Drive : liste relue, les vignettes déjà faites reviennent toutes",
      [client().get(f"/scripts/drive/vignette/emma/s{n}").status_code for n in range(40)] == [200] * 40)

# les places se rendent, même quand Google échoue
vrai, td._miniature = td._miniature, lambda *a: 1 / 0
codes = [client().get(f"/tenues/photo/emma/t{n}?vignette=1").status_code for n in range(45, 55)]
td._miniature = vrai
check("dix pannes de Google de suite : 502 à chaque fois, aucune place perdue", codes == [502] * 10)

# une page ouverte avant la mise en ligne ne sait pas réessayer : elle attend comme avant
ouvert.clear()
with ThreadPoolExecutor(8) as fils:
    l = [fils.submit(lambda i=i: client(patiente=False).get(f"/tenues/photo/emma/t{i}?vignette=1").status_code) for i in range(45, 53)]
    time.sleep(.5)
    ouvert.set()
    check("page d'avant la mise en ligne : aucune vignette cassée", [f.result() for f in l] == [200] * 8)

# le registre : décodé une fois, relu dès qu'il change
fois, vraie = [], safe_json.json.loads
taille = td.REGISTRE.stat().st_size
safe_json.json.loads = lambda t, *a, **k: (fois.append(1) if len(t) >= taille - 9 else None, vraie(t, *a, **k))[1]
for n in range(30):
    client().get(f"/tenues/photo/emma/t{n}?vignette=1")
safe_json.json.loads = vraie
check(f"30 vignettes : le registre est décodé une fois au plus ({len(fois)})", len(fois) <= 1)
d = safe_json.load(td.REGISTRE)
del d["emma"]["sources"]["t0"]
safe_json.write(td.REGISTRE, d)
check("photo retirée du registre : refusée tout de suite, les autres restent",
      client().get("/tenues/photo/emma/t0?vignette=1").status_code == 404 and client().get("/tenues/photo/emma/t1?vignette=1").status_code == 200)

# qui peut voir quoi : inchangé, même quand les quatre places sont prises
pris = [ts._GUICHETS.acquire(blocking=False) for _ in range(4)] if hasattr(ts, "_GUICHETS") else []
check("sans session, ou sans l'onglet : toujours refusé",
      client(None).get("/tenues/photo/emma/t58?vignette=1").status_code in (302, 401, 403)
      and client(None).get("/scripts/drive/vignette/emma/s58").status_code in (302, 401, 404)
      and client("chat1", "chatter").get("/tenues/photo/emma/t1?vignette=1").status_code == 403)
for _ in pris:
    ts._GUICHETS.release()

# la page : une image refusée est redemandée, sans que l'écran voie l'erreur
ajax = {"X-Tab-Ajax": "1"}
scripts = {}
for x in ("tenues", "scripts"):
    h = client().get(f"/?lazy={x}", headers=ajax).get_data(as_text=True)
    m = [(k.start(), k.group(1)) for k in re.finditer(r"<script>(.*?)</script>", h, re.S) if "__vignettes" in k.group(1)]
    scripts[x] = m[0][1] if m else ""
    check(f"l'écran {x} reçoit le script, une fois, avant ses images", len(m) == 1 and m[0][0] == 0)
autre = client().get("/?lazy=schedule", headers=ajax).get_data(as_text=True)
check("les autres onglets ne le reçoivent pas", "__vignettes" not in autre)

ESSAI = r"""
const doc = {cookie: ''}; let ecoute, vol = 0, pic = 0, coups = {};
global.window = {addEventListener: (t, f, c) => { if (t === 'error' && c === true) ecoute = f; }}; global.document = doc;
global.Event = class { constructor(t) { this.type = t; } };
const vrai = setTimeout; global.setTimeout = f => vrai(f, 5);
class Img { constructor(s) { this.tagName = 'IMG'; this.isConnected = true; this.style = {}; this._s = s; this.etat = ''; this.retiree = false; }
  get src() { return 'https://x' + this._s.replace('https://x', ''); } set src(v) { this._s = v; this.etat = 'ok'; }
  getAttribute() { return this._s; }
  dispatchEvent(e) { e.target = this; let stop = false; e.stopImmediatePropagation = () => { stop = true; };
    if (ecoute) ecoute(e); if (!stop) this.retiree = true; } }
global.fetch = async u => { vol++; pic = Math.max(pic, vol); coups[u] = (coups[u] || 0) + 1; await new Promise(r => vrai(r, 2)); vol--;
  const s = u.includes('/mort') ? 404 : coups[u] < 3 ? 503 : 200; return {status: s, ok: s === 200, blob: async () => 1}; };
SCRIPT
const l = []; for (let n = 0; n < 40; n++) l.push(new Img(n % 2 ? '/scripts/drive/vignette/emma/s' + n : '/tenues/photo/emma/t' + n + '?vignette=1'));
const mort = new Img('/scripts/drive/vignette/emma/mort'), ailleurs = new Img('/identity/avatar/emma'), entiere = new Img('/tenues/photo/emma/t1');
[...l, mort, ailleurs, entiere].forEach(i => i.dispatchEvent(new Event('error')));
const calme = l.every(i => !i.retiree);
vrai(() => { console.log(JSON.stringify([calme, l.every(i => i.etat === 'ok' && !i.retiree && i.style.opacity === ''), mort.retiree && coups[mort.src] === 1,
  ailleurs.retiree && entiere.retiree, pic <= 4, doc.cookie.startsWith('vignettes=1')])); }, 1500);
"""
node = shutil.which("node")
if node and scripts["tenues"]:
    f = tmp / "s.js"
    f.write_text(scripts["tenues"], encoding="utf-8")
    check("node --check", subprocess.run([node, "--check", str(f)]).returncode == 0 and scripts["tenues"] == scripts["scripts"])
    f.write_text(ESSAI.replace("SCRIPT", scripts["tenues"]), encoding="utf-8")
    p = subprocess.run([node, str(f)], capture_output=True, text=True, timeout=30)
    r = safe_json.json.loads(p.stdout or "[]") or [False] * 6
    print(p.stderr[:500])
else:
    r = [False] * 6
for nom, v in zip(("une vignette refusée n'est pas retirée de l'écran", "les 40 finissent toutes par s'afficher",
                   "une vraie erreur passe à l'écran comme avant, sans insister", "les autres images ne sont pas touchées",
                   "jamais plus de quatre demandes à la fois", "la page dit au serveur qu'elle sait réessayer"), r):
    check("page : " + nom, v)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
