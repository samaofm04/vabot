# -*- coding: utf-8 -*-
"""tests_tenues_mypuls.py : le dépôt dans MyPuls, contre un faux MyPuls qui
répond comme le vrai le 22/12/2026. Aucun appel réseau."""
import json
import sys

import requests

import tenues_envoi as te
import tenues_mypuls as tm

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


def refus(faire):
    try:
        faire()
    except te.Refus as e:
        return e
    return None


CLE = "HC1Up5EGd2hn"


class Rep:
    def __init__(self, corps, code=200, url="", tetes=None):
        self.status_code, self.url, self.headers = code, url, tetes or {}
        self.text = corps if isinstance(corps, str) else json.dumps(corps)

    def json(self):
        return json.loads(self.text)


class Faux:
    """Le site et son service d'envoi."""
    def __init__(self):
        self.appels, self.compte, self.uploader = [], 1733, "https://up.mypuls.app"
        self.cols, self.medias, self.cloud, self.phase = [{"id": "7", "name": "FEED"}], [{"id": 50, "type": "photo"}], [], "ready"
        self.recu, self.code, self.register, self.suite, self.panne, self.muet = b"", False, 200, 100, 0, False

    def request(self, m, url, **k):
        self.appels.append((m, url, k, getattr(self, "qui", "")))
        if self.code:
            return Rep({"error": "step_up_required", "redirect": "/securite/verifier"}, 401, url)
        if self.panne:
            self.panne -= 1
            return Rep("panne", 502, url)
        if "/upload/cloud" in url:
            return Rep(f"const ROUTE_TICKET = '/c/{CLE}/upload/uploader/ticket'; const PAGE_CREATOR_ID = {self.compte};", url=url)
        if "collections?creator" in url:
            return Rep({"ok": True, "items": list(self.cols)}, url=url)
        if url.endswith("collections/create"):
            self.cols.append({"id": "9", "name": k["data"]["name"]})
            return Rep({"ok": True}, url=url)
        if "api/collections/medias" in url:
            return Rep({"items": list(self.medias)}, url=url)
        if url.endswith("/ticket"):
            return Rep({"ok": True, "uploaderUrl": self.uploader, "jwt": "J"}, url=url)
        if url.endswith("/register"):
            return Rep({"ok": self.register == 200}, self.register, url)
        if url.endswith("/init"):
            return Rep({"ok": True, "uploadKey": "k/1", "chunkSize": 1}, url=url)
        if url.endswith("/chunk"):
            debut = int(k["headers"]["X-Upload-Offset"])
            if debut != len(self.recu):
                return Rep({}, 409, url, {"X-Upload-Offset": str(len(self.recu))})
            self.recu += k["data"]
            return Rep({"ok": True, "received": len(self.recu)}, url=url)
        if url.endswith("/commit"):
            self.cloud.insert(0, {"id": self.suite, "type": "photo"})
            if self.muet:
                return Rep("coupure", 502, url)
            return Rep({"ok": True}, url=url)
        if "refresh-collection" in url:
            self.medias = self.cloud + self.medias
            self.cloud = []
            return Rep({}, 202, url)
        raise AssertionError(url)


f = Faux()


class Session:
    """requests.Session() du service d'envoi : pas les cookies du site."""
    def __init__(self):
        self.headers = {}

    def request(self, m, url, **k):
        f.qui = "envoi"
        try:
            return f.request(m, url, **k)
        finally:
            f.qui = ""


requests.Session, vraie = Session, requests.Session
requests.get = lambda url, **k: Rep({"ok": True, "phase": f.phase, "mediaId": None, "error": "fichier illisible"}, url=url)
tm.time.sleep = lambda s: None
demandes = []
mp = tm.MyPuls(lambda: f, lambda: demandes.append(1))

octets = bytes(range(256)) * 2500
s = mp.envoyer(1733, "7", "Blanc 1 - Feed 01.jpg", octets)
check("le fichier arrive entier, en plusieurs morceaux", f.recu == octets and sum(u.endswith("/chunk") for _, u, _, _ in f.appels) > 1)
corps = [k["json"] for _, u, k, _ in f.appels if u.endswith(("/ticket", "/register"))]
check("chaque appel porte le compte et le dossier", all(c["creatorId"] == 1733 and c["galleryId"] == "7" for c in corps) and len(corps) == 2)
check("le compte actif de MyPuls n'est jamais changé", not any("switch-creator" in u or "/media/cloud" in u or "/c/" in u and "/api/" in u for _, u, _, _ in f.appels)
      and all(k["headers"].get("X-MyPuls-Creator") == CLE for _, u, k, _ in f.appels if "/api/" in u))
check("la connexion du site ne va jamais au service d'envoi, et inversement",
      all((q == "envoi") == u.startswith("https://up.") for _, u, _, q in f.appels))
f.phase = "mym_processing"
check("en traitement : pas encore visible", mp.visible(1733, "7", s) is False)
f.phase = "ready"
check("traité mais pas montré : le dossier est actualisé, pas renvoyé",
      mp.visible(1733, "7", s) is False and any("refresh-collection/7" in u for _, u, _, _ in f.appels))
check("montré : c'est fait", mp.visible(1733, "7", s) is True)
f.suite = 101
f.recu = b""
s = mp.envoyer(1733, "7", "b.jpg", b"abc")
neuf = tm.MyPuls(lambda: f)
check("après un redémarrage, le suivi se retrouve par le dossier", neuf.visible(1733, "7", s) is False and neuf.visible(1733, "7", s) is True)
f.recu, f.muet, f.suite, r = b"", True, 300, mp.repere(1733, "7")
x = refus(lambda: mp.envoyer(1733, "7", "m.jpg", b"abc"))
f.muet, neuf = False, tm.MyPuls(lambda: f)
check("réponse perdue à la fin : dit incertain, et le dossier montre qu'elle est là",
      isinstance(x, te.Incertain) and [neuf.visible(1733, "7", f"|{r}") for _ in (1, 2)] == [False, True])
f.recu = b""
s = mp.envoyer(1733, "7", "c.jpg", b"abc")
f.phase = "error"
check("refusé par MYM : à renvoyer", isinstance(refus(lambda: mp.visible(1733, "7", s)), te.Perdu))
f.phase, f.recu, f.appels, f.register = "ready", b"", [], 500
check("pas rangé dans le dossier : le fichier ne part pas", refus(lambda: mp.envoyer(1733, "7", "d.jpg", b"abc")) and f.recu == b"")
f.register = 200
check("dossier supprimé dans MyPuls : rien ne part", "n'existe plus" in str(refus(lambda: mp.envoyer(1733, "8", "d.jpg", b"abc"))) and f.recu == b"")
f.uploader = "https://mypuls.app.ailleurs.com"
check("service d'envoi à une autre adresse : le jeton n'y va pas", "inattendu" in str(refus(lambda: mp.envoyer(1733, "7", "d.jpg", b"abc"))) and f.recu == b"")
f.uploader = "https://up.mypuls.app"
f.compte, f.appels = 1121, []
autre = tm.MyPuls(lambda: f)
check("MyPuls ouvre la page d'un autre compte : rien ne part", "rien n'est parti" in str(refus(lambda: autre.envoyer(1733, "7", "d.jpg", b"abc"))) and len(f.appels) == 1)
f.compte, f.panne = 1733, 2
check("panne passagère : repris", [d["nom"] for d in tm.MyPuls(lambda: f).dossiers(1733)] == ["FEED"])
check("un dossier créé rend son numéro", mp.creer(1733, "TEST") == "9" and sum(u.endswith("/create") for _, u, _, _ in f.appels) == 1)
f.appels, f.code = [], True
check("MyPuls redemande son code : dit, noté, un seul appel",
      "redemande son code" in str(refus(lambda: mp.dossiers(1733))) and demandes == [1] and len(f.appels) == 1)

requests.Session = vraie
# --- OnlyFans : la liste du vault (envoi) et le dossier MyPuls (lecture) n'ont pas le même numéro
f.appels, f.code, f.panne, f.muet = [], False, 0, False
f.cols = [{"id": "30970745", "name": "☀️ SCRIPT DEBERES 📚"}]
of = tm.MyPuls(lambda: f, collections=lambda c: [{"id": "8872", "name": "☀️ SCRIPT DEBERES 📚"}, {"id": "8863", "name": "2. Homework"}])
of.contenu(1733, "30970745")
lus = [u for _, u, _, _ in f.appels if "api/collections/medias" in u]
check("OnlyFans : le dossier se lit sous son numéro MyPuls, pas celui du vault", lus and all("/medias/8872?" in u for u in lus))
of._actualise.clear(); of._actualiser(1733, "30970745")
check("OnlyFans : « Actualiser » aussi sous son numéro MyPuls", any("refresh-collection/8872" in u for _, u, _, _ in f.appels))
check("MYM : même numéro des deux côtés, rien de changé", tm.MyPuls(lambda: f, collections=lambda c: [{"id": "7", "name": "FEED"}])._interne(1733, "7") == "7")
deux = tm.MyPuls(lambda: f, collections=lambda c: [{"id": "1", "name": "☀️ SCRIPT DEBERES 📚"}, {"id": "2", "name": "☀️ SCRIPT DEBERES 📚"}])
try:
    deux.contenu(1733, "30970745"); dit = ""
except tm.Refus as e:
    dit = str(e)
check("deux dossiers du même nom : refus clair, jamais deviné", "Deux dossiers" in dit)

f.appels, f.phase, f.recu, f.suite = [], "ready", b"", 900
requests.Session = Session
requests.get = lambda url, **k: Rep({"ok": True, "phase": f.phase, "mediaId": 4907999999}, url=url)
ofv = tm.MyPuls(lambda: f, collections=lambda c: [{"id": "8872", "name": "☀️ SCRIPT DEBERES 📚"}], est_of=lambda c: True)
f.medias, f.cloud = [], []
sv = ofv.envoyer(1733, "30970745", "001.png", b"xyz")
f.cloud = []                                     # la médiathèque MyPuls ne la montre pas encore
check("OnlyFans : « ready » suffit, sans attendre la médiathèque MyPuls", ofv.visible(1733, "30970745", sv) is True)
f.phase = "mym_processing"
sv = ofv.envoyer(1733, "30970745", "002.png", b"abc")
check("OnlyFans : pas encore prête, on attend", ofv.visible(1733, "30970745", sv) is False)
f.phase = "ready"

import io as _io
from PIL import Image as _Im
for _fmt, _nom in (("PNG", "a.png"), ("JPEG", "a.jpg")):
    _b = _io.BytesIO(); _Im.radial_gradient("L").resize((400, 500)).convert("RGB").save(_b, _fmt)
    _z = tm.micro_zoom(_nom, _b.getvalue())
    _r = _Im.open(_io.BytesIO(_z))
    check(f"micro-zoom {_fmt} : autre fichier, même taille, même format",
          _z != _b.getvalue() and _r.size == (400, 500) and _r.format == _fmt)
    check(f"micro-zoom {_fmt} : dix envois, dix fichiers", len({tm.micro_zoom(_nom, _b.getvalue()) for _ in range(10)}) == 10)
_b = _io.BytesIO(); _Im.radial_gradient("L").resize((300, 300)).convert("P").save(_b, "PNG")
_r = _Im.open(_io.BytesIO(tm.micro_zoom("p.png", _b.getvalue())))
check("micro-zoom : PNG à palette lisible, même taille", _r.size == (300, 300))
_b = _io.BytesIO(); _Im.radial_gradient("L").resize((300, 300)).convert("RGBA").save(_b, "PNG")
_r = _Im.open(_io.BytesIO(tm.micro_zoom("t.png", _b.getvalue())))
check("micro-zoom : transparence intacte", _r.mode == "RGBA" and _r.getextrema()[3] == (255, 255))
import subprocess as _sp, tempfile as _tf, os as _os
_zd = _tf.mkdtemp()
tm.ZOOM_VIDEO = __import__("pathlib").Path(_zd) / "zoom.json"
check("zoom vidéo éteint de base : la vidéo part telle quelle", not tm.zoom_video_actif() and tm.micro_zoom("x.MOV", b"pas une video") == b"pas une video")
tm.regler_zoom_video(True)
check("zoom vidéo allumé : relu sans redémarrer", tm.zoom_video_actif())
with _tf.TemporaryDirectory() as _d:
    _v = _os.path.join(_d, "v.mov")
    _sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=1", "-f", "lavfi", "-i",
             "sine=duration=1", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-metadata", "title=secret", _v], check=True)
    _src = open(_v, "rb").read()
    _z1, _z2 = tm.micro_zoom("a.MOV", _src), tm.micro_zoom("a.MOV", _src)
    open(_v, "wb").write(_z1)
    _pr = _sp.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format_tags=title", "-of", "csv=p=0", _v],
                  capture_output=True, text=True).stdout
check("micro-zoom vidéo : autre fichier, deux envois deux fichiers", _z1 != _src and _z2 != _z1)
check("micro-zoom vidéo : même taille, son gardé, métadonnées retirées", "320,240" in _pr and "audio" in _pr and "secret" not in _pr)
with _tf.TemporaryDirectory() as _d:
    # vidéo debout d'iPhone : stockée 320×240 avec « tourner de 90° »
    _v, _w = _os.path.join(_d, "v.mov"), _os.path.join(_d, "w.mov")
    _sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=1",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", _v], check=True)
    _sp.run(["ffmpeg", "-v", "error", "-display_rotation", "90", "-i", _v, "-c", "copy", _w], check=True)
    open(_v, "wb").write(tm.micro_zoom("d.MOV", open(_w, "rb").read()))
    _pr = _sp.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", _v],
                  capture_output=True, text=True).stdout
    _st = __import__("json").loads(_pr)["streams"][0]
    _rot = [s.get("rotation") for s in _st.get("side_data_list") or [] if s.get("rotation") is not None]
check("micro-zoom vidéo debout : reste debout, pas écrasée", (_st["width"], _st["height"]) == (240, 320) and not any(_rot))
try:
    tm.micro_zoom("b.mov", b"pas une video")
    check("micro-zoom vidéo illisible : l'envoi s'arrête", False)
except tm.Refus:
    check("micro-zoom vidéo illisible : l'envoi s'arrête", True)
_vu = []
ofz = tm.MyPuls(lambda: f, collections=lambda c: [{"id": "8872", "name": "☀️ SCRIPT DEBERES 📚"}], est_of=lambda c: True)
f.phase = "ready"
_avant = tm.micro_zoom
tm.micro_zoom = lambda n, o: (_vu.append(n), o + b"z")[1]
ofz.envoyer(1733, "30970745", "003.png", b"xyz")
mymz = tm.MyPuls(lambda: f, collections=lambda c: [{"id": "8872", "name": "☀️ SCRIPT DEBERES 📚"}], est_of=lambda c: False)
tm.micro_zoom = _avant
check("micro-zoom appliqué sur OnlyFans seulement", _vu == ["003.png"])

_lim = 'mypuls_of_post_group_http_422: {"ok":false,"error":"post_refused","detail":"HTTP 400 sur \\/api2\\/v2\\/posts : {\\u0022error\\u0022:{\\u0022code\\u0022:0,\\u0022message\\u0022:\\u0022Daily limit exceeded. Please try again later.\\u0022}}","s'
check("limite du jour d'OnlyFans : dite en clair", "Limite du jour" in tm.raison_plateforme(_lim))
check("autre refus d'OnlyFans : son message, pas coupé", "« Media is too long »" in tm.raison_plateforme(_lim.replace("Daily limit exceeded. Please try again later.", "Media is too long")))
_d = {"envois": [{"id": "x", "model": "m", "etat": "arrete", "raison": "Arrêt à « 013.mov » : Limite du jour", "dossier": {"id": "1", "nom": "DEPORTE"}, "photos": []}]}
try:
    __import__("tenues_envoi")._refuser(_d, "m", ["a"], {"a": "a.png"})
    check("envoi arrêté : le blocage le dit", False)
except Exception as _x:
    check("envoi arrêté : le blocage le dit, pas « déjà en cours »", "est arrêté" in str(_x) and "Limite du jour" in str(_x))

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
