# -*- coding: utf-8 -*-
"""tests_tenues_proches.py : l'ordre de l'écran Tenues. Dates, séries, photos
presque pareilles côte à côte. Images fabriquées, rien n'est lu ailleurs."""
import random
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import safe_json
import tenues_drive as td
import tenues_proches as tp
import tenues_site as ts

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


D = Path(tempfile.mkdtemp())
td.REGISTRE = D / "registre.json"
JOUR = 86400
OCT, DEC = 1791489588, 1791489588 + 65 * JOUR


def scene(graine, teinte, decale=0):
    """Un décor plein de détails ; `decale` : le même, photographié un pas à côté."""
    r = random.Random(graine)
    im = Image.new("RGB", (480, 640), teinte)
    d = ImageDraw.Draw(im)
    for _ in range(160):
        x, y, t = r.randrange(480), r.randrange(640), r.randrange(8, 60)
        c = tuple(max(0, min(255, v + r.randrange(-70, 70))) for v in teinte)
        d.polygon([(x + decale, y), (x + t + decale, y + r.randrange(t)), (x + r.randrange(t) + decale, y + t)], fill=c)
    return im


def source(nom, tenue, quand, jour, cat="Feed", msg=0):
    return {"cat": cat, "tenue": tenue, "nom": nom, "quand": [quand, msg], "recu": jour, "md5": nom}


IMG = {"a1": scene(1, (180, 60, 60)), "b": scene(2, (60, 90, 170)), "a2": scene(1, (180, 60, 60), 14), "c": scene(3, (70, 150, 80)),
       "a3": scene(1, (180, 60, 60), 7)}
for i, im in IMG.items():
    im.save(D / f"{i}.jpg", quality=88)
SRC = {i: source(f"Rouge 1 - Feed {n:02d}.jpg", "Rouge 1", OCT + n, "2026-10-08") for n, i in enumerate(IMG, 1)}
SRC["a3"]["recu"] = "2026-10-15"
lues = []


def vignette(i):
    lues.append(i)
    return D / f"{i}.jpg"


try:
    import cv2  # noqa: F401
except ImportError:
    # le poste peut ne pas l'avoir, le serveur l'a (requirements.txt)
    print("  ⚠ OpenCV absent ici : points communs NON vérifiés, seulement l'ordre")
    tp._reperes, tp._communs = (lambda c: Path(c).stem), (lambda a, b: 20 if {a, b} <= {"a1", "a2", "a4"} else 0)

check("les cinq photos sont mesurées", tp.completer(SRC, vignette, 0) == 5)
check("la même scène un pas à côté : reconnue ; les autres décors : non",
      SRC["a1"]["proches"] == ["a2"] and SRC["a2"]["proches"] == ["a1"] and SRC["b"]["proches"] == SRC["c"]["proches"] == [])
check("un autre jour de livraison n'est jamais rapproché", SRC["a3"]["proches"] == [])
lues.clear()
check("une photo n'est mesurée qu'une fois", tp.completer(SRC, vignette, 0) == 0 and not lues)
SRC["a4"] = source("Rouge 1 - Feed 09.jpg", "Rouge 1", OCT + 90, "2026-10-08")
scene(1, (180, 60, 60), 20).save(D / "a4.jpg", quality=88)
check("une nouvelle livraison rejoint les siennes, dans les deux sens",
      tp.completer(SRC, vignette, 0) == 1 and "a1" in SRC["a4"]["proches"] and "a4" in SRC["a1"]["proches"])


def perdu(i):
    lues.append(i)
    raise OSError("Drive")


pannes = {f"x{n}": source(f"X - Feed {n:02d}.jpg", "X", OCT, "2026-10-08") for n in range(9)}
lues.clear()
check("Drive en panne : il s'arrête après trois, sans rien inventer",
      tp.completer(pannes, perdu, 0) == 0 and len(lues) == 3 and not any("proches" in s for s in pannes.values()))
del SRC["a3"]


def ecran(src, cat="Feed"):
    safe_json.write(td.REGISTRE, {"emma": {"sources": src}})
    return ts.photos("emma")[cat]


l = ecran(SRC)
check("les photos presque pareilles se suivent, le reste garde l'heure", [p["id"] for p in l] == ["a1", "a2", "a4", "b", "c"])
check("un paquet de 3, deux photos seules", [len(g) for g in ts.groupes(l)] == [3, 1, 1])

S2 = {"n1": source("Noir 1 - Feed 01.jpg", "Noir 1", DEC, "2026-12-12"),
      "z1": source("Zèbre 1 - Feed 01.jpg", "Zèbre 1", OCT, "2026-10-08"),
      "au": source("Autre - Feed 01.jpg", "Autre", OCT - 5, "2026-10-08"),
      "b2": source("Blanc 2 - Feed 02.jpg", "Blanc 2", DEC + 9, "2026-12-12"),
      "b1": source("Blanc 2 - Feed 01.jpg", "Blanc 2", OCT + 7 * JOUR, "2026-10-15"),
      "z2": source("Zèbre 1 - Feed 02.jpg", "Zèbre 1", OCT + 7 * JOUR, "2026-10-15"),
      "m1": source("Autre - Feed 02.jpg", "Autre", DEC - 5, "2026-12-12")}
l = ecran(S2)
check("les tenues de la plus ancienne à la plus récente, « Autre » après celles du même jour",
      [p["id"] for p in l] == ["z1", "z2", "au", "b1", "n1", "b2", "m1"])
titres = {p["id"]: p["titre"] for p in l}
check("une tenue relivrée deux mois après : deux séries, chacune à sa date",
      titres["b1"] == "Blanc 2 · 15 oct." and titres["b2"] == "Blanc 2 · 12 déc.")
check("une semaine d'écart : la même série", titres["z1"] == titres["z2"] == "Zèbre 1")
S2["b1"]["proches"], S2["b2"]["proches"] = ["b2"], ["b1"]
check("deux séries ne se mélangent pas, même proches", [p["id"] for p in ecran(S2)] == ["z1", "z2", "au", "b1", "n1", "b2", "m1"])
S2["pu"] = source("Zèbre 1 - Push 01.jpg", "Zèbre 1", OCT + 3, "2026-10-08", "Push")
ecran(S2)
h = "".join(ts._categories("emma", ts.T["fr"]))
perso = h[h.rindex("<div><section>"):]
check("« Personnalisé » suit la même règle", [x for x in ("z1", "pu", "z2", "b1", "n1", "b2") if x in perso] ==
      sorted(("z1", "pu", "z2", "b1", "n1", "b2"), key=lambda x: perso.index(f"/emma/{x}\"")))
check("le jour de chaque photo est dans la page, pour le filtre", 'data-j="2026-10-08"' in h and 'data-j="2026-12-12"' in h)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
