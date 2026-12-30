# -*- coding: utf-8 -*-
"""tests_personnes_photos.py : le comptage des personnes avant l'envoi au
vault. Images fabriquées, rien n'est lu dans data/ ni sur le Drive.

    python tests_personnes_photos.py

Le détecteur lui-même n'est essayé que si cv2 et le fichier du modèle sont là
(PERSONNES_MODELE=chemin, sinon data/modeles/) : il n'est jamais téléchargé
par un test.
"""
import io
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

import personnes_photos as pp
import safe_json

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


D = Path(tempfile.mkdtemp())
pp.FICHIER = D / "personnes.json"
VRAI = Path(os.environ.get("PERSONNES_MODELE") or pp.MODELE)
pp.MODELE = D / "absent.onnx"


def jpg(n, cote=200):
    """Une image dont le rouge dit combien de « personnes » le faux détecteur y voit."""
    b = io.BytesIO()
    Image.new("RGB", (cote, cote), (n * 40, 10, 10)).save(b, "JPEG", quality=95)
    return b.getvalue()


def faux(image):
    im = Image.open(io.BytesIO(image)).convert("RGB")
    n = round(im.getpixel((5, 5))[0] / 40)
    return n, [0.9] * n


VRAI_COMPTER = pp.compter_image
pp.compter_image = faux
pp._reseau = lambda: None
lus = []


def lire(*images):
    def f():
        lus.append(images)
        return [jpg(n) for n in images]
    return f


def vide():
    while pp.traiter_un():
        pass


print("— éteint (copie du site, test)")
check("éteint par défaut : rien ne tourne en fond", pp._ACTIF is False)
pp.demander([("a", "m1", lire(1))])
check("un fichier demandé sur une copie éteinte est dit non analysé, jamais compté", pp.valeur("a", "m1") == pp.ETEINT)
check("aucun fil lancé", pp._FIL is None)
pp._FILE.clear()
pp._ACTIF, pp._lancer = True, lambda: None       # allumé, mais traité ici, pas en fond

print("— comptage")
pp.demander([("a", "m1", lire(1)), ("b", "m2", lire(2)), ("c", "m3", lire(3))])
vide()
check("une, deux, trois personnes", [pp.valeur(x) for x in "abc"] == [1, 2, 3])
check("le résultat est écrit sur le disque", safe_json.load(pp.FICHIER)["b"]["n"] == 2)
check("vidéo : le maximum des images", pp.compter([jpg(1), jpg(3), jpg(0)])["n"] == 3)
check("vidéo : le nombre d'images vues est noté", pp.compter([jpg(1), jpg(2)])["i"] == 2)

print("— cache")
lus.clear()
pp.demander([("a", "m1", lire(5))])
check("déjà compté : pas relu", not pp._FILE and not lus)
pp.demander([("a", "m1-bis", lire(2))])
check("fichier remplacé (autre md5) : en attente", pp.valeur("a", "m1-bis") is None and "a" in pp._FILE)
vide()
check("…puis recompté", pp.valeur("a", "m1-bis") == 2)
pp._CACHE = None
check("relu depuis le disque après un redémarrage", pp.valeur("b", "m2") == 2)

print("— ordre de la file")
pp.demander([("x1", "", lire(1)), ("x2", "", lire(1))])
pp.demander([("x3", "", lire(1))], devant=True)
check("la page ouverte passe devant", list(pp._FILE)[0] == "x3")
vide()

print("— jamais écarté en silence")


def casse():
    raise OSError("Drive coupé")


pp.demander([("z", "mz", casse)])
pp.traiter_un()
check("un échec : en attente, repris plus tard", pp.valeur("z", "mz") is None and "z" in pp._FILE)
while pp.traiter_un():
    pass
check(f"après {pp.ESSAIS_MAX} essais : « non analysée » avec la raison", str(pp.valeur("z", "mz")).startswith("illisible (OSError)"))
check("un fichier illisible n'est jamais compté comme une personne", not isinstance(pp.valeur("z", "mz"), int))
pp.demander([("z", "mz", lire(2))])
check("non analysée : pas redemandée en boucle", "z" not in pp._FILE)
pp.demander([("z", "mz2", lire(2))])
vide()
check("…sauf si le fichier change", pp.valeur("z", "mz2") == 2)

pp._reseau = lambda: (_ for _ in ()).throw(ImportError("cv2"))
pp.demander([("w", "mw", lire(1))])
check("détecteur en panne : rien n'est noté contre la photo", pp.traiter_un() is False and "w" not in pp._lire_cache())
check("…et l'écran dit pourquoi", "détecteur indisponible" in str(pp.valeur("w", "mw")))
pp._FILE.clear()
pp._PANNE = ""

print("— le vrai détecteur")
pp.compter_image = VRAI_COMPTER
try:
    import cv2  # noqa: F401
    if VRAI.is_file():
        import importlib
        importlib.reload(pp)
        pp.MODELE, pp.FICHIER = VRAI, D / "vrai.json"
        check("image unie : personne", pp.compter_image(jpg(0, 640))[0] == 0)
        bruit = Image.effect_noise((640, 480), 60).convert("RGB")
        b = io.BytesIO()
        bruit.save(b, "JPEG")
        check("bruit : personne", pp.compter_image(b.getvalue())[0] == 0)
        try:
            pp.compter_image(b"pas une image")
            check("octets illisibles : refusés", False)
        except ValueError:
            check("octets illisibles : refusés", True)
    else:
        print("  (modèle absent : détecteur non essayé)")
except ImportError:
    print("  (cv2 absent : détecteur non essayé)")

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
