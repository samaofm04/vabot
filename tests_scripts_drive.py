# -*- coding: utf-8 -*-
"""tests_scripts_drive.py — du Drive au vault MYM, avec un faux Drive et un
faux MyPuls. Rien ne sort sur le réseau, rien n'est écrit dans le vrai data/.

    python tests_scripts_drive.py
"""
import contextlib
import hashlib
import io
import re
import sys
import tempfile
from pathlib import Path

import flask

import scripts_drive as sd
import scripts_site as sc
import tenues_envoi as te

OK = KO = 0


def ok(nom, vrai):
    global OK, KO
    OK, KO = OK + bool(vrai), KO + (not vrai)
    if not vrai:
        print("  [ECHEC]", nom)


TMP = Path(tempfile.mkdtemp())
te.FICHIER, sc.DOSSIER, sd.TMP, sd.LIBRE = TMP / "envois.json", TMP / "scripts", TMP / "tmp", 0
sd.td.SEMAINES = TMP / "semaines.json"
sd.te.safe_json.write(sd.td.SEMAINES, {"root_id": "racine"})
te.REGARD_S, te.RELIRE_S, te.RELIRE_VIDE_S = 0, (0, 0), (0,) * 6

FICHIERS = {}


def pose(i, nom, parent, genre="", contenu=None):
    FICHIERS[i] = {"id": i, "name": nom, "parents": [parent], "mimeType": genre or sd.td.DOSSIER}
    if genre:
        b = contenu if contenu is not None else (i * 50).encode()
        FICHIERS[i].update(size=str(len(b)), md5Checksum=hashlib.md5(b).hexdigest(), octets=b)


for i, n in (("r1", "01 — Dossiers des modèles"), ("r3", "03 — ALL — Contenus classés")):
    pose(i, n, "racine")
pose("emma", "Emma content", "r3"); pose("emma1", "Emma", "r1"); pose("lola", "Lola content", "r3")
pose("plat", "Plataforma", "emma"); pose("sA", "☀️ SCRIPT DUCHA 🚿", "plat"); pose("sV", "SCRIPT TAROT", "plat")
pose("e10", "Etapa 10 - final", "sA"); pose("e2", "Etapa 02 - videos", "sA"); pose("e0", "Etapa 00 - fotos", "sA")
pose("p2", "img 2.jpg", "e0", "image/jpeg"); pose("p10", "img 10.jpg", "e0", "image/jpeg"); pose("v1", "clip.mov", "e2", "video/quicktime")
pose("fin", "z.jpg", "e10", "image/jpeg"); pose("note", "lisez.txt", "e10", "text/plain")
pose("scr", "Scripts", "emma"); pose("s3", "Script 3", "scr"); pose("q1", "a.png", "s3", "image/png")
# le même fichier dans deux scripts (BAIN et DOUCHE d'Emma, 31/12/2026) : chacun le garde
pose("q2", "z pareil.jpg", "s3", "image/jpeg", ("fin" * 50).encode())
pose("feed", "Feed", "emma"); pose("f1", "feed 1.jpg", "feed", "image/jpeg")
for i, s in (("w1", "2026-12-14 au 2026-12-20"), ("w2", "2026-12-21 au 2026-12-27")):
    pose(i, s, "emma"); pose(i + "R", "Reels", i); pose(i + "a", "Reel-1", i + "R"); pose(i + "b", "Reel-2", i + "R")
    pose(i + "x", "x.mp4", i + "a", "video/mp4"); pose(i + "y", "y.mp4", i + "b", "video/mp4")
pose("vs", "SCRIPT DU 01", "emma1"); pose("v01", "que dans le 01.heic", "vs", "image/heic")
pose("cl", "Classé", "emma"); pose("copie", "z copie.jpg", "cl", "image/jpeg", ("f1" * 50).encode())
pose("l1", "lola.jpg", "lola", "image/jpeg")
# un script rangé par lui dans ALL PHOTOS / ALL VIDEOS : seuls ces deux-là comptent
pose("sD", "☀️ SCRIPT DEBERES 📚", "plat"); pose("aP", "ALL PHOTOS", "sD"); pose("aV", "ALL VIDEOS", "sD")
pose("dE", "Etapa 00 - Algunas fotos", "sD"); pose("dX", "Duplicados (reserva)", "sD")
pose("ap2", "02.jpg", "aP", "image/jpeg"); pose("ap1", "01.jpg", "aP", "image/jpeg"); pose("av1", "01.mp4", "aV", "video/mp4")
pose("de1", "00.jpg", "dE", "image/jpeg"); pose("dx1", "00.jpg", "dX", "image/jpeg")


class Rep:
    def __init__(self, j=None, b=b""):
        self.j, self.b, self.status_code, self.headers = j, b, 200, {"Content-Length": str(len(b))}

    def json(self):
        return self.j

    def iter_content(self, n):
        for k in range(0, len(self.b), n):
            yield self.b[k:k + n]

    def close(self):
        pass


class Drive:
    lus = 0

    def get(self, url, params=None, **k):
        if (params or {}).get("alt") == "media":
            return Rep(b=FICHIERS[url.rsplit("/", 1)[1]]["octets"])
        Drive.lus += 1
        ps, dos = re.findall(r"'([^']+)' in parents", params["q"]), "mimeType =" in params["q"]
        return Rep({"files": [{a: b for a, b in f.items() if a != "octets"} for f in FICHIERS.values()
                              if f["parents"][0] in ps and (f["mimeType"] == sd.td.DOSSIER) == dos]})

    def __getattr__(self, n):
        raise AssertionError(f"le Drive est seulement lu ({n})")


sd.td.gdrive_sync._session_thread = lambda: Drive()


class Vault:
    """La médiathèque : garde ce qui arrive, dans l'ordre."""

    def __init__(self):
        self.d, self.n, self.rate = {"10": ["SCRIPT ROSE", []]}, 100, ""
        self.reperes, self.fige = [], 0         # (repère reçu de la file, vrai repère) ; numéro rendu de force

    def dossiers(self, compte):
        assert compte == 1733
        return [{"id": i, "nom": x[0]} for i, x in self.d.items()]

    def creer(self, compte, nom):
        i = str(10 + len(self.d))
        self.d[i] = [nom, []]
        return i

    def contenu(self, compte, dossier, n=48):
        return [{"id": x[0]} for x in self.d[dossier][1]]

    def repere(self, compte, dossier):
        return max([x[0] for x in self.d[dossier][1]] or [0])

    def envoyer(self, compte, dossier, nom, octets, repere=None):
        if nom == self.rate:
            raise te.Refus("panne")
        self.reperes.append((repere, self.repere(compte, dossier)))
        self.n += 1
        self.d[dossier][1].append((self.n, nom, bytes(octets[0:len(octets)])))
        return f"k|{self.n - 1}"

    def visible(self, compte, dossier, suivi):
        self.numero = self.fige or self.n
        return True


MP = Vault()
QUI = {"admin": True, "auth": True}
app = flask.Flask(__name__)
app.config["TESTING"] = True
CODE, CACHES = [], set()
sc.register(app, {"is_auth": lambda: QUI["auth"], "is_admin": lambda: QUI["admin"], "utilisateur": lambda: "essai", "depot": MP, "depot_code": lambda: bool(CODE),
                  "comptes": lambda: {1733: {"nom": "Emmabrn", "plateforme": "MYM"}, 1116: {"nom": "Lolatacrush", "plateforme": "MYM"}},
                  "mypuls": lambda o, a: {"media": [{"id": str(x[0]), "type": "photo"} for x in MP.d[a["collection_id"]][1] if x[0] not in CACHES]} if o == "list_media" else {"collections": [{"id": i, "name": x[0], "photos": len(x[1]), "videos": 0} for i, x in MP.d.items()]}})
c = app.test_client()


def post(x, **k):
    r = c.post("/scripts/" + x, json=k)
    return r.status_code, r.get_json()


# --- lire
d = c.get("/scripts/drive?m=emma").get_json()
g = {x["nom"]: x for x in d["groupes"]}
ok("les scripts d'abord", [x["script"] for x in d["groupes"]] == sorted([x["script"] for x in d["groupes"]], reverse=True))
ok("étapes et fichiers dans l'ordre des numéros", [(p["nom"][:8], [m["id"] for m in p["medias"]]) for p in g["☀️ SCRIPT DUCHA 🚿"]["parts"]] == [("Etapa 00", ["p2", "p10"]), ("Etapa 02", ["v1"]), ("Etapa 10", ["fin"])])
ok("« Scripts / Script 3 » : le script est Script 3", "Script 3" in g and "Scripts" not in g and g["Script 3"]["ou"].endswith("Scripts"))
ok("script vide compté, pas montré", d["vides"] >= 1 and "SCRIPT TAROT" not in g)
ok("copie cachée et comptée, l'original gardé", d["copies"] == 1 and "Feed" in g and "Classé" not in g)
ok("un média qu'un autre script a aussi reste dans le sien", "q2" in [m["id"] for p in g["Script 3"]["parts"] for m in p["medias"]]
   and "fin" in [m["id"] for p in g["☀️ SCRIPT DUCHA 🚿"]["parts"] for m in p["medias"]])
ok("le dossier 03 seul : rien du 01", "v01" not in str(d) and "SCRIPT DU 01" not in g)
ok("fichier ni photo ni vidéo compté", d["autres"] == 1)
reels = [x for x in d["groupes"] if x["nom"] == "Reels"]
ok("reels ensemble par semaine, la plus récente en haut", [(x["ou"][:10], x["videos"], len(x["parts"])) for x in reels] == [("2026-12-21", 2, 2), ("2026-12-14", 2, 2)])
ok("rien d'une autre model", "l1" not in str(d))
ok("un script avec des ALL : seuls ALL PHOTOS puis ALL VIDEOS, dans l'ordre",
   [(p["nom"], [m["id"] for m in p["medias"]]) for p in g["☀️ SCRIPT DEBERES 📚"]["parts"]] == [("ALL PHOTOS", ["ap1", "ap2"]), ("ALL VIDEOS", ["av1"])])
ok("ses Etapas et Duplicados ne sont pas lus", "de1" not in str(d) and "dx1" not in str(d))
ok("un script sans ALL garde ses étapes", len(g["☀️ SCRIPT DUCHA 🚿"]["parts"]) == 3)
n = Drive.lus
c.get("/scripts/drive?m=emma")
ok("pas relu à chaque ouverture", Drive.lus == n)
c.get("/scripts/drive?m=emma&force=1")
ok("relu sur demande", Drive.lus > n)

FICHIERS["r3"]["name"] = "Contenus"
r = c.get("/scripts/drive?m=emma&force=1")
ok("dossier 03 disparu : dit, jamais une liste vide", r.status_code == 400 and "03 —" in r.get_json()["erreur"])
FICHIERS["r3"]["name"] = "03 — ALL — Contenus classés"
c.get("/scripts/drive?m=emma&force=1")

# --- envoyer
ok("média d'une autre model refusé, sans créer de dossier", post("drive/envoyer", m="emma", medias=["l1"], nouveau="X")[0] == 400 and list(MP.d) == ["10"])
ok("rien de coché : refusé, sans créer de dossier", post("drive/envoyer", m="emma", medias=[], nouveau="X")[0] == 400 and list(MP.d) == ["10"])
ok("dossier inconnu refusé", post("drive/envoyer", m="emma", medias=["p2"], dossier="99")[0] == 400)
r = post("drive/envoyer", m="emma", medias=["p2", "p10", "v1", "fin"], nouveau="SCRIPT DUCHA")
ok("dossier créé, envoi dans la file", r[1]["ok"] and r[1]["dossier"]["id"] == "11")
# 31/12/2026 : un envoi pendant un autre n'est plus refusé, il attend son tour
r = post("drive/envoyer", m="emma", medias=["fin"], dossier="10")
ok("un deuxième envoi attend son tour", r[1].get("ok") and te._lire()["envois"][-1]["etat"] == "file")
d0 = te._lire(); d0["envois"].pop(); te.safe_json.write(te.FICHIER, d0)     # la suite du test ne le suit pas
MP.rate = "clip.mov"
while te.une(MP, lambda i: (_ for _ in ()).throw(AssertionError("lecture de Tenues"))):
    pass
e = c.get("/scripts/drive/envoi?m=emma").get_json()["envoi"]
ok("un raté arrête tout : le suivant ne double pas", e["etat"] == "arrete" and [x[1] for x in MP.d["11"][1]] == ["img 2.jpg", "img 10.jpg"])
ok("Tenues ne voit pas cet envoi", te.etat("emma")["envoi"] is None)
MP.rate = ""
ok("réessayer", post("drive/agir", m="emma", envoi=e["id"], action="reprendre")[0] == 200)
while te.une(MP, None):
    pass
ok("tout arrivé, dans l'ordre, octets intacts", [x[1] for x in MP.d["11"][1]] == ["img 2.jpg", "img 10.jpg", "clip.mov", "z.jpg"] and MP.d["11"][1][2][2] == FICHIERS["v1"]["octets"])
ok("rien ne reste sur le disque", not list(sd.TMP.iterdir()))
e = c.get("/scripts/drive/envoi?m=emma").get_json()
ok("fini, et noté comme déjà là", e["envoi"]["etat"] == "fini" and set(e["envoyes"]["11"]) == {"p2", "p10", "v1", "fin"})
post("drive/envoyer", m="emma", medias=["p2", "q1"], dossier="11")
while te.une(MP, None):
    pass
ok("jamais deux fois le même dans un dossier", [x[1] for x in MP.d["11"][1]].count("img 2.jpg") == 1 and MP.d["11"][1][-1][1] == "a.png")
s = list(sc.lire("emma")["scripts"].values())
nums = lambda e: [x["id"] for x in e["medias"]]
arr = {x[1]: str(x[0]) for x in MP.d["11"][1]}
ok("script rempli tout seul, une étape par Etapa, dans l'ordre", len(s) == 1 and s[0]["nom"] == "SCRIPT DUCHA" and s[0]["vault"] == "11" and
   [nums(e) for e in s[0]["etapes"][:3]] == [[arr["img 2.jpg"], arr["img 10.jpg"]], [arr["clip.mov"]], [arr["z.jpg"]]])
r = c.get("/scripts/drive/envoi?m=emma").get_json()["rempli"]
s = sc.lire("emma")["scripts"][r["cle"]]
ok("script rempli hors de la liste (pas d'ONLYCHAT dans le titre du dossier) : la carte de l'envoi le sait", r.get("hors_liste") is True)
ok("2e envoi : à la suite du même script, sans doublon", r["places"] == 1 and r["manquent"] == 0 and len(s["etapes"]) == 4 and nums(s["etapes"][3]) == [arr["a.png"]])
c.get("/scripts/drive/envoi?m=emma"); c.get("/scripts/etat?m=emma")
ok("relu : rien en double", len(sc.lire("emma")["scripts"][r["cle"]]["etapes"]) == 4)
CACHES.add(MP.n + 1)
post("drive/envoyer", m="emma", medias=["fin", "p2"], nouveau="Autre")
while te.une(MP, None):
    pass
ok("média pas encore montré : on attend", c.get("/scripts/drive/envoi?m=emma").get_json()["rempli"] == {"attend": True} and len(sc.lire("emma")["scripts"]) == 1)
sc.CHERCHE_S = -1
r = c.get("/scripts/etat?m=emma") and c.get("/scripts/drive/envoi?m=emma").get_json()["rempli"]
ok("jamais montré : compté, le reste placé", r["manquent"] == 1 and r["places"] == 1)
post("drive/envoyer", m="emma", medias=["p10"], nouveau="Sans script", script=False)
while te.une(MP, None):
    pass
c.get("/scripts/etat?m=emma")
ok("case décochée : pas de script", len(sc.lire("emma")["scripts"]) == 2)
# 31/12/2026, script 3 d'Emma : MyPuls a rendu un dossier vide entre deux lectures,
# 005.png a reçu le numéro de 001.png, et le script en aurait sauté un sans le dire
ok("le dépôt reçoit de la file le repère qu'elle a lu et noté", MP.reperes and all(a == b for a, b in MP.reperes))
post("drive/envoyer", m="emma", medias=["ap1", "ap2"], nouveau="Numero double")
te.une(MP, None)
MP.fige = MP.n                                  # le numéro du premier, rendu aussi pour le deuxième
while te.une(MP, None):
    pass
MP.fige = 0
r = c.get("/scripts/drive/envoi?m=emma").get_json()
ok("un numéro rendu pour deux médias : noté une seule fois, l'autre est inconnu",
   sorted(x["numero"] for x in te._lire()["envoyes"]["emma"][r["envoi"]["dossier"]["id"]].values()) == [0, MP.n - 1])
ok("… et le script le compte manquant au lieu de le sauter en silence", r["rempli"].get("places") == 1 and r["rempli"].get("manquent") == 1)
# Le suivi que le code d'avant a écrit ce matin-là est resté sur le serveur : le 5e fichier y porte le numéro
# du 1er, le 6e le vrai numéro du 5e. Donné tel quel à l'écran, le script prenait 6 médias sur 7 et
# répondait « manquent : 0 ».
ids = ["p2", "p10", "v1", "fin", "q1", "q2", "f1"]
r = post("drive/envoyer", m="emma", medias=ids, nouveau="Suivi du 31")
while te.une(MP, None):
    pass
d0 = te._lire()
la = d0["envoyes"]["emma"][r[1]["dossier"]["id"]]
vrais = [la[i]["numero"] for i in ids]
la["q1"]["numero"], la["q2"]["numero"] = vrais[0], vrais[4]
te.safe_json.write(te.FICHIER, d0)
dit = io.StringIO()
with contextlib.redirect_stdout(dit):
    r = [c.get("/scripts/drive/envoi?m=emma").get_json()["rempli"] for _ in (1, 2)][-1]
poses = [x["id"] for e in sc.lire("emma")["scripts"].get(r.get("cle"), {}).get("etapes", []) for x in e["medias"]]
ok("le suivi resté du 31/12, un numéro noté pour deux fichiers : le script compte un média manquant au lieu d'en sauter un sans le dire",
   len(set(vrais)) == 7 and r.get("places") == 6 and r.get("manquent") == 1 and sorted(poses) == sorted(str(n) for n in vrais if n != vrais[5]))
ok("… et le journal le dit, une seule fois, même si l'écran redemande",
   dit.getvalue().count(f"a.png : le numero {vrais[0]} est deja celui de img 2.jpg") == 1)

# --- garde-fous
sd.LIBRE = 1 << 60
try:
    sd.octets("p2"); plein = False
except te.Refus:
    plein = True
ok("disque presque plein : refusé", plein)
CODE.append(1)
ok("code MyPuls attendu : dit", "code" in c.get("/scripts/drive/dossiers?m=emma").get_json()["erreur"])
ok("vignette : seulement un média de la model", c.get("/scripts/drive/vignette/emma/l1").status_code == 404)
QUI["admin"] = False
ok("chatteur : rien du Drive", all(c.get("/scripts/" + x).status_code in (403, 404) for x in ("drive?m=emma", "drive/dossiers?m=emma", "drive/envoi?m=emma", "drive/vignette/emma/p2")) and
   all(post(x, m="emma")[0] == 403 for x in ("drive/envoyer", "drive/agir")))
QUI["auth"] = False
ok("sans session : rien", c.get("/scripts/drive?m=emma").status_code == 401 and post("drive/envoyer", m="emma")[0] == 401)

print(f"\n{OK} OK, {KO} ECHEC")
sys.exit(1 if KO else 0)
