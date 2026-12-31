# -*- coding: utf-8 -*-
"""tests_tenues_mypuls.py : le dépôt dans MyPuls, contre un faux MyPuls qui
répond comme le vrai le 22/12/2026. Aucun appel réseau."""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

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

# --- 31/12/2026, 5 h 25 : le script 3 d'Emma sur MYM (dossier 4694755), un fichier à la fois,
# rejoué par la file contre le faux MyPuls. Relevé du suivi ce matin-là : 004.png 80188979 ;
# 005.png 80188974, le numéro de 001.png, avec le repère 0 dans son suivi (80188979 noté dans
# la file) ; 006.png 80188980, le vrai numéro de 005.png ; 007.png 80188983.
VIDE, RETARD = (lambda l: []), (lambda l: l[1:])      # ce que MyPuls rend à la place du dossier


class Dossier(Faux):
    """Un dossier MYM : chaque dépôt y reçoit le numéro suivant, montré après un
    « Actualiser ». `fausses` : {n-ième lecture du dossier: ce que MyPuls rend alors}.
    `a_creer` : le numéro que recevra le prochain dossier créé."""
    def __init__(self, numeros):
        super().__init__()
        self.cols, self.medias, self.numeros, self.a_creer = [], [], list(numeros), "4694755"
        self.lectures, self.fausses, self.depots, self.numero = 0, {}, 0, None

    def request(self, m, url, **k):
        if url.endswith("collections/create"):
            self.appels.append((m, url, k, getattr(self, "qui", "")))
            self.cols.append({"id": self.a_creer, "name": k["data"]["name"]})
            return Rep({"ok": True}, url=url)
        if "api/collections/medias" in url:
            self.lectures += 1
            if self.lectures in self.fausses:
                self.appels.append((m, url, k, getattr(self, "qui", "")))
                return Rep({"items": self.fausses[self.lectures](list(self.medias))}, url=url)
        if url.endswith("/init"):
            self.recu = b""
        if url.endswith("/commit"):
            self.suite, self.depots = self.numeros.pop(0), self.depots + 1
        return super().request(m, url, **k)


# 001 à 007 : les numéros du relevé (celui de 002.png n'y est pas : il est entre 001 et 003)
f = Dossier([80188974, 80188976, 80188977, 80188979, 80188980, 80188982, 80188983] + list(range(80188985, 80189045)))
requests.get = lambda url, **k: Rep({"ok": True, "phase": "ready", "mediaId": f.numero}, url=url)    # sans numéro
te.FICHIER, te.comptes = Path(tempfile.mkdtemp()) / "envois.json", lambda: {"emma": 1733}
te.REGARD_S, te.VISIBLE_DEFAUT_S, te.DOUTE_S, te.DOUTE_DEFAUT_S, tm.ACTUALISER_S = 0, 3, {}, 0.05, 0
PAUSES, PAUSES_VIDE, dodo = list(getattr(te, "RELIRE_S", ())), list(getattr(te, "RELIRE_VIDE_S", ())), []
tm.time.sleep = dodo.append                           # les pauses : comptées, pas attendues
NOMS = {f"d{n:03d}": f"{n:03d}.png" for n in range(1, 41)}
mym = tm.MyPuls(lambda: f)
# le dossier du script : créé par le site, comme le fait l'écran avant de déposer l'envoi. C'est le seul
# dossier cru vide sur une lecture ; un dossier qui existait déjà est relu (plus bas)
DOS = te.creer_dossier("emma", "SCRIPT 3", mym)


def _libre():
    """Ce qu'un essai d'avant aurait laissé arrêté ne bloque pas le suivant."""
    d = te._lire()
    for e in d["envois"]:
        e["etat"] = "fini"
    te.safe_json.write(te.FICHIER, d)


def file(ids, fausses=None, par=None, dossier=DOS, entre=lambda: None):
    """Dépose ces fichiers et les laisse partir un à un. `fausses` : {nom du fichier:
    {n-ième lecture du dossier pendant ce fichier: ce que MyPuls rend alors}}. `entre` : ce
    qui arrive entre le dépôt et le premier fichier. Rend le journal."""
    _libre()
    te.deposer("emma", dossier, ids, par="essai", connues=NOMS, source="scripts", suite={"etapes": [ids]})
    entre()
    del dodo[:]
    dit = io.StringIO()
    with contextlib.redirect_stdout(dit):
        for i in ids:
            f.lectures, f.fausses = 0, (fausses or {}).get(NOMS[i], {})
            te.une(par or mym, lambda i: b"abc")
    f.fausses = {}
    return dit.getvalue()


def suivi(i, dossier=DOS):
    return te._lire()["envoyes"].get("emma", {}).get(dossier["id"], {}).get(i) or {}


def note(i):
    """Le repère noté dans la file pour ce fichier, à son dernier envoi."""
    return next(p for e in reversed(te._lire()["envois"]) for p in e["photos"] if p["id"] == i).get("repere")


def du_suivi(i, dossier=DOS):
    """Le repère que porte le suivi du fichier : ce qui suit le dernier « | »."""
    return int(str(suivi(i, dossier).get("media") or "|-1").rsplit("|", 1)[1])


def vrai():
    """Le plus récent média vraiment dans le dossier, montré ou pas encore."""
    return max([x["id"] for x in f.cloud + f.medias] or [0])


def pauses():
    return [s for s in dodo if s]


SEPT = [f"d{n:03d}" for n in range(1, 8)]
rejoue = file(SEPT, {"005.png": {2: VIDE}})
num = [suivi(i).get("numero") for i in SEPT]
check("31/12 rejoué (2e lecture du dossier rendue vide pendant 005.png, pas de numéro du service d'envoi) : "
      "005 reçoit 80188980 et 006 80188982", num[3:] == [80188979, 80188980, 80188982, 80188983])
check("… aucun numéro noté deux fois : 005 ne reçoit plus celui de 001", len(set(num)) == 7 and num[0] == 80188974)
check("… le repère du suivi est celui que la file a noté, pour chaque fichier : 80188979 pour 005, plus 0",
      [du_suivi(i) for i in SEPT] == [note(i) for i in SEPT] and du_suivi("d005") == 80188979)
check("… le script recevra ses 7 numéros", len(set(te.arrives("emma", "scripts")[-1]["numeros"].values()) - {""}) == 7)
check("… sans une pause : la lecture de la file était juste", pauses() == [])

# Le suivi tel que le code d'avant l'a écrit ce matin-là, et qui est toujours sur le serveur : 005.png porte
# le numéro de 001.png, 006.png le vrai numéro de 005.png. L'écran Scripts sautait alors un média sans le
# dire (rejoué : 6 posés sur 7, « manquent : 0 »).
juste = te.FICHIER.read_text()
d = te._lire()
la = d["envoyes"]["emma"][DOS["id"]]
la["d005"]["numero"], la["d006"]["numero"] = la["d001"]["numero"], la["d005"]["numero"]
# 005.png a été noté APRÈS 001.png : c'est l'heure notée qui dit le premier, pas la place dans le fichier
la["d001"]["quand"] = int(la["d005"]["quand"]) - 60
d["envoyes"]["emma"][DOS["id"]] = {"d005": la["d005"], **{i: v for i, v in la.items() if i != "d005"}}
te.safe_json.write(te.FICHIER, d)
dit = io.StringIO()
with contextlib.redirect_stdout(dit):
    rendus = [te.arrives("emma", "scripts")[-1]["numeros"] for _ in (1, 2)][-1]
del d["envoyes"]["emma"][DOS["id"]]["d007"]              # … et 007.png oublié depuis : retiré du dossier dans MyPuls
te.safe_json.write(te.FICHIER, d)
oublie = te.arrives("emma", "scripts")[-1]["numeros"].get("d007")
te.FICHIER.write_text(juste)
check("un numéro noté pour deux fichiers du dossier (le suivi du 31/12) : rendu à l'écran pour le premier qui l'a reçu, "
      "inconnu pour l'autre, qui sera compté manquant",
      rendus["d001"] == "80188974" and rendus["d005"] == "" and [rendus[i] for i in ("d004", "d006", "d007")] == ["80188979", "80188980", "80188983"])
check("… un fichier arrivé puis oublié du suivi (retiré du dossier) est rendu inconnu lui aussi, sans erreur", oublie == "")
check("… dit au journal, une seule fois même si l'écran redemande",
      dit.getvalue().count("005.png : le numero 80188974 est deja celui de 001.png dans le dossier 4694755 de emma ; rendu inconnu") == 1)

avant, attendu = vrai(), f.numeros[0]
dit = file(["d008"], {"008.png": {1: VIDE}})
check("la lecture de la file rendue vide une fois, puis juste : relue après une pause, le repère noté est le bon, pas 0",
      note("d008") == du_suivi("d008") == avant and suivi("d008").get("numero") == attendu
      and pauses() == PAUSES[:1] != [] and "rendu vide" in dit)
avant, attendu = vrai(), f.numeros[0]
dit = file(["d009"], {"009.png": {1: VIDE, 2: VIDE, 3: VIDE}})
check("… rendue vide à chaque relecture : le repère reste le plus grand numéro noté, le fichier reçoit son numéro, pas celui du plus vieux média",
      note("d009") == du_suivi("d009") == avant and suivi("d009").get("numero") == attendu)
check("… 5 secondes de pause au plus pour ce fichier, et le journal le dit",
      pauses() == PAUSES and 0 < sum(PAUSES) <= 5 and "toujours vide" in dit)
avant, attendu = vrai(), f.numeros[0]
dit = file(["d010"], {"010.png": {1: RETARD, 2: RETARD}})
check("liste en retard d'un média : le repère ne descend pas sous le numéro du précédent, le fichier reçoit le sien, sans pause",
      note("d010") == du_suivi("d010") == avant and suivi("d010").get("numero") == attendu
      and pauses() == [] and "sous le plus grand numero" in dit)


def coupe(i, arrive=False, **k):
    """Le site s'arrête pendant ce fichier, noté ainsi dans la file, puis redémarre : le service
    d'envoi ne connaît plus le suivi. `arrive` : MyPuls l'avait reçu, sans le montrer encore.
    Rend le nombre de dépôts faits à la reprise, le numéro attendu et le journal."""
    _libre()
    te.deposer("emma", DOS, [i], par="essai", connues=NOMS, source="scripts")
    d = te._lire()
    d["envois"][-1]["photos"][0].update(etat="envoi", **k)
    te.safe_json.write(te.FICHIER, d)
    attendu = f.numeros[0]
    if arrive:
        f.cloud.insert(0, {"id": f.numeros.pop(0), "type": "photo"})
    f.lectures, f.fausses, n, dit, neuf = 0, {}, f.depots, io.StringIO(), tm.MyPuls(lambda: f)
    with contextlib.redirect_stdout(dit):
        te.au_demarrage()
        while te.une(neuf, lambda i: b"abc"):
            pass
    return f.depots - n, attendu, dit.getvalue()


partis, attendu, dit = coupe("d011", repere=0)
check("site coupé pendant un dépôt au repère noté 0 (dossier lu vide), fichier pas arrivé : il repart, il n'est pas cru arrivé",
      partis == 1 and suivi("d011").get("numero") == attendu and "repris" in dit)
partis, attendu, dit = coupe("d012", arrive=True, repere=0)
check("… fichier arrivé : pas renvoyé, et il reçoit son numéro, pas celui du plus vieux média",
      partis == 0 and suivi("d012").get("numero") == attendu and "deja arrivee" in dit)
check("… et le journal dit quel média a été pris pour lui, au-dessus de quel repère (ici le numéro de 011.png, le repère 0 "
      "ayant été remonté) : de quoi le retrouver dans MyPuls",
      f"012.png etait deja arrivee : pas renvoyee (media {attendu} vu au-dessus du repere {suivi('d011').get('numero')})" in dit)
partis, attendu, dit = coupe("d013", arrive=True, repere=vrai(), media="k/1|0")
check("site coupé après la réception, suivi au repère 0 : il attend le vrai média et note son numéro, sans renvoyer",
      partis == 0 and suivi("d013").get("numero") == attendu and "repris" in dit)
# jusqu'au 31/12/2026 : « Coupure pendant « 021.png ». Regarde dans MyPuls si elle y est. », et l'envoi attendait sa réponse
partis, attendu, dit = coupe("d021")
check("site coupé avant le dépôt (aucun repère noté : rien n'était parti) : le fichier repart seul, une fois, avec son numéro, sans arrêt",
      partis == 1 and suivi("d021").get("numero") == attendu and te._lire()["envois"][-1]["etat"] == "fini"
      and "coupure avant le depot de 021.png" in dit)

f.numero, n = suivi("d001").get("numero"), f.depots    # le service d'envoi rend, pour d'autres fichiers, le numéro de 001.png
dit = file(["d016", "d017"])
f.numero = None
check("un numéro déjà noté pour un autre fichier du dossier n'est pas noté une deuxième fois : inconnu (0), dit au journal",
      [suivi(i).get("numero") for i in ("d016", "d017")] == [0, 0] and dit.count("est deja celui de 001.png") == 2)
check("… et la file continue : les deux fichiers sont partis, l'envoi est fini",
      f.depots == n + 2 and te._lire()["envois"][-1]["etat"] == "fini")


def essai(faire):
    try:
        return faire()
    except Exception as x:                            # le code d'avant ne connaît pas `repere`
        return x


f.appels = []
s = essai(lambda: mym.envoyer(1733, "4694755", "x.png", b"abc", repere=123))
check("le dépôt à qui la file donne le repère ne relit pas le dossier, et le met tel quel dans le suivi",
      str(s).endswith("|123") and not any("api/collections/medias" in u for _, u, _, _ in f.appels))
f.appels = []
s = mym.envoyer(1733, "4694755", "y.png", b"abc")
check("sans repère donné, le dépôt le lit lui-même, comme avant",
      sum("api/collections/medias" in u for _, u, _, _ in f.appels) == 1 and s.endswith(f"|{max(x['id'] for x in f.medias)}"))

f.a_creer = "4694999"
NEUF = te.creer_dossier("emma", "SCRIPT 4", mym)
f.medias, f.cloud = [], []                            # un dossier neuf : MyPuls n'y montre rien
attendu = f.numeros[0]
file(["d014"], dossier=NEUF)
check("dossier que le site vient de créer, vraiment vide : repère 0, aucune pause, le premier fichier reçoit son numéro",
      note("d014") == du_suivi("d014", NEUF) == 0 and suivi("d014", NEUF).get("numero") == attendu and pauses() == [])
of31, n = tm.MyPuls(lambda: f, collections=lambda c: [{"id": NEUF["id"], "name": "SCRIPT 4"}], est_of=lambda c: True), f.depots
file(["d015"], {"015.png": {1: VIDE}}, par=of31, dossier=NEUF)
check("OnlyFans : un dossier rendu vide y est l'état normal, ni pause ni plancher, le fichier part comme avant",
      note("d015") == 0 and pauses() == [] and f.depots == n + 1 and suivi("d015", NEUF).get("numero") == 0)
# un dossier qui existait déjà, vraiment vide, où le site ne connaît rien : « vide » est tout ce qu'on a
VIEUX = {"id": "4694998", "nom": "SCRIPT 5"}
f.cols.append({"id": "4694998", "name": "SCRIPT 5"})
f.medias, f.cloud = [], []
attendu, n = f.numeros[0], f.depots
dit = file(["d022"], dossier=VIEUX)
check("dossier qui existait, vraiment vide, sans numéro connu : relu 30 secondes au plus, puis le fichier part avec le repère 0 "
      "et reçoit son numéro, sans arrêt de plus",
      note("d022") == du_suivi("d022", VIEUX) == 0 and suivi("d022", VIEUX).get("numero") == attendu and f.depots == n + 1
      and pauses() == PAUSES_VIDE and sum(PAUSES_VIDE) == 30 and te._lire()["envois"][-1]["etat"] == "fini")
check("… et le journal dit que ce repère n'a pas pu être recoupé", "toujours vide" in dit and "aucun numero connu du site" in dit)

# un dossier rempli à la main : le site n'y a noté aucun numéro, mais l'écran le lit (relire)
# juste avant de déposer l'envoi, et l'envoi garde ce que MyPuls y montrait
MAIN = {"id": "4695000", "nom": "FEED"}
f.cols.append({"id": "4695000", "name": "FEED"})
f.medias, f.cloud = [{"id": n, "type": "photo"} for n in (80100003, 80100002, 80100001)], []
te.relire("emma", MAIN["id"], mym)
attendu = f.numeros[0]
dit = file(["d018"], {"018.png": {1: VIDE, 2: VIDE, 3: VIDE}}, dossier=MAIN,
           entre=lambda: getattr(te, "_VUS", {}).clear())     # le site redémarre : seul l'envoi s'en souvient
check("dossier rempli à la main, lu au dépôt puis rendu vide à la file, même après un redémarrage : "
      "le repère est le plus récent média qu'il montrait, le fichier reçoit son numéro, pas celui du plus vieux",
      note("d018") == du_suivi("d018", MAIN) == 80100003 and suivi("d018", MAIN).get("numero") == attendu and pauses() == PAUSES)
avant = vrai()
file(["d019"], dossier=MAIN)
check("… et lu juste : rien ne change, aucune pause", note("d019") == du_suivi("d019", MAIN) == avant and pauses() == [])


# … et dans l'ordre défavorable : la lecture du dépôt rendue vide elle aussi (l'envoi ne garde alors rien),
# puis la première lecture de la file. Le fichier partait avec le repère 0, sans relecture ni journal, et
# recevait le numéro du plus vieux média du dossier ; le suivant, celui de ce fichier.
MAIN2 = {"id": "4695001", "nom": "FEED 2"}
f.cols.append({"id": "4695001", "name": "FEED 2"})
f.medias, f.cloud = [{"id": n, "type": "photo"} for n in (80100013, 80100012, 80100011)], []
f.lectures, f.fausses = 0, {1: VIDE}
te.relire("emma", MAIN2["id"], mym)
attendu = f.numeros[0]
dit = file(["d023"], {"023.png": {1: VIDE}}, dossier=MAIN2)
check("dossier rempli à la main, rendu vide au dépôt PUIS à la première lecture de la file : relu, le repère est son plus "
      "récent média, le fichier reçoit son numéro, pas celui du plus vieux",
      te._lire()["envois"][-1].get("vu") is None and note("d023") == du_suivi("d023", MAIN2) == 80100013
      and suivi("d023", MAIN2).get("numero") == attendu and pauses() == PAUSES_VIDE[:1] != [])
check("… et le journal le dit", "rendu vide sans qu'un media y soit connu du site : relu 1 fois, il en montre" in dit)

# Le fichier est lu AVANT son repère. Dans l'autre ordre, un média apparu dans le dossier pendant la lecture
# du fichier (des minutes pour une vidéo du Drive) restait au-dessus du repère : ce fichier prenait son
# numéro, et le suivant celui de ce fichier.
_libre()
te.deposer("emma", MAIN2, ["d024"], par="essai", connues=NOMS, source="scripts", suite={"etapes": [["d024"]]})
tard = f.numeros.pop(0)                               # un média reçu avant, que MyPuls ne montrait pas encore


def _lent(i):
    f.medias.insert(0, {"id": tard, "type": "photo"})     # … et qu'il montre pendant que le fichier est lu
    return b"abc"


attendu, f.lectures, f.fausses = f.numeros[0], 0, {}
with contextlib.redirect_stdout(io.StringIO()):
    te.une(mym, _lent)
check("un média apparu dans le dossier pendant la lecture du fichier reste sous le repère : le fichier reçoit son numéro, pas celui-là",
      note("d024") == du_suivi("d024", MAIN2) == tard and suivi("d024", MAIN2).get("numero") == attendu)

# Un seul fichier part à la fois : un seul média devrait dépasser son repère. Plusieurs : le numéro pris
# peut être celui d'un autre. Rien ne s'arrête, mais ce n'est plus muet.
seul, dit = tm.MyPuls(lambda: f), io.StringIO()
with contextlib.redirect_stdout(dit):
    vu = seul.visible(1733, MAIN2["id"], "|80100013")
check("plusieurs médias au-dessus du repère pour un seul fichier parti : le plus ancien est pris, comme avant, et le journal le dit",
      vu is True and seul.numero == suivi("d023", MAIN2).get("numero") and "3 medias au-dessus du repere 80100013" in dit.getvalue())
check("… jamais quand un seul le dépasse : rien au journal pendant les sept fichiers du 31/12", "au-dessus du repere" not in rejoue)
haut = max(x["id"] for x in f.medias)
f.medias.insert(0, {"id": haut, "type": "photo"})     # le même média rendu deux fois dans la liste
seul, dit = tm.MyPuls(lambda: f), io.StringIO()
with contextlib.redirect_stdout(dit):
    vu = seul.visible(1733, MAIN2["id"], f"|{haut - 1}")
check("… ni pour un même média rendu deux fois dans la liste : il ne compte qu'une fois",
      vu is True and seul.numero == haut and "au-dessus du repere" not in dit.getvalue())

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
