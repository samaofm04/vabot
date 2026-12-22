# -*- coding: utf-8 -*-
"""tenues_proches.py — quelles photos d'une model sont presque les mêmes, pour
que l'écran Tenues les montre côte à côte.

Propriétaire, 22/12/2026 : « il y a des photos sensiblement pareilles, on
dirait qu'elles ont été faites en même temps : essaie de les mettre à côté ».

CALCUL LOCAL ET GRATUIT, sur les vignettes : contours (dHash), couleurs, et
points communs (SIFT) que retrouvent deux photos du même décor malgré un pas
de côté. Rien n'est retiré ni fusionné : ce module n'écrit que deux champs du
registre, `empreinte` et `proches`, et l'écran en tire un ORDRE.

LES SEUILS viennent des 85 photos d'Emma. Seules des photos livrées le même
jour sont comparées : hors de là, le visage et les tatouages suffisent à faire
se « ressembler » deux photos de décors différents.
"""
from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Tuple

VERSION = 1
POINTS = 700
ESSAIS_MAX = 3
#: Vignettes illisibles depuis le démarrage : après ESSAIS_MAX, on n'insiste plus.
_RATES: Dict[str, int] = {}


def _gris_hash(im) -> str:
    from PIL import Image
    g = im.convert("L")
    a, b = g.resize((17, 16), Image.LANCZOS).tobytes(), g.resize((16, 17), Image.LANCZOS).tobytes()
    bits = [a[y * 17 + x + 1] > a[y * 17 + x] for y in range(16) for x in range(16)]
    bits += [b[(y + 1) * 16 + x] > b[y * 16 + x] for y in range(16) for x in range(16)]
    return f"{int(''.join('01'[v] for v in bits), 2):0128x}"


def _couleurs(im) -> str:
    """Part de chaque couleur (12 teintes, 4 saturations, 4 clartés), un octet chacune."""
    p = im.resize((96, 128)).convert("HSV").tobytes()
    n = [0] * 192
    for k in range(0, len(p), 3):
        n[(p[k] * 12 // 256) * 16 + p[k + 1] // 64 * 4 + p[k + 2] // 64] += 1
    return bytes(min(255, round(x * 255 * 3 / len(p))) for x in n).hex()


def _reperes(chemin):
    import cv2
    import numpy as np
    g = cv2.imread(str(chemin), cv2.IMREAD_GRAYSCALE)
    k, d = cv2.SIFT_create(nfeatures=POINTS).detectAndCompute(g, None)
    if d is None or len(k) < 8:
        return None
    return np.float32([x.pt for x in k]), np.sqrt(d / (d.sum(1, keepdims=True) + 1e-6)).astype(np.float32)


def _communs(a, b) -> int:
    """Points retrouvés dans les deux photos, au même endroit à un cadrage près."""
    import cv2
    import numpy as np
    if a is None or b is None:
        return 0
    s = a[1] @ b[1].T
    deux = np.sort(np.partition(s, -2, axis=1)[:, -2:], axis=1)
    j = s.argmax(1)
    ok = ((1 - deux[:, 1]) < .64 * (1 - deux[:, 0])) & (s.argmax(0)[j] == np.arange(len(j)))
    if ok.sum() < 6:
        return 0
    m, garde = cv2.estimateAffinePartial2D(a[0][ok], b[0][j[ok]], method=cv2.RANSAC, ransacReprojThreshold=8, maxIters=1000)
    return int(garde.sum()) if m is not None and .4 < float(np.hypot(m[0, 0], m[0, 1])) < 2.5 else 0


def ecarts(a: Dict[str, Any], b: Dict[str, Any]) -> Tuple[float, float]:
    """(contours, couleurs) : 0 = pareil, 1 = rien à voir."""
    c = sum(map(min, bytes.fromhex(a["c"]), bytes.fromhex(b["c"]))) / 255
    return bin(int(a["h"], 16) ^ int(b["h"], 16)).count("1") / 512, 1 - c


def pareilles(contours: float, couleurs: float, communs: int) -> bool:
    return ((communs >= 8 and couleurs < .32) or (communs >= 10 and couleurs < .40)
            or (contours < .33 and couleurs < .25))


def completer(sources: Dict[str, Dict[str, Any]], vignette: Callable[[str], Any], pause: float = 0.1) -> int:
    """Mesure les photos qui ne l'ont pas encore été et note leurs voisines.
    Rend le nombre de photos mesurées."""
    from PIL import Image
    neuves = [i for i, s in sources.items() if s.get("nom") and (s.get("empreinte") or {}).get("v") != VERSION
              and _RATES.get(i, 0) < ESSAIS_MAX]
    if not neuves:
        return 0
    reperes: Dict[str, Any] = {}

    def points(i: str):
        if i not in reperes:
            reperes[i] = _reperes(vignette(i))
        return reperes[i]
    n, suite = 0, 0
    for i in neuves:
        s = sources[i]
        try:
            with Image.open(vignette(i)) as im:
                im = im.convert("RGB")
                e = {"v": VERSION, "h": _gris_hash(im), "c": _couleurs(im)}
            liens: List[str] = []
            for j, t in sources.items():
                if j == i or not t.get("nom") or t.get("recu") != s.get("recu") or (t.get("empreinte") or {}).get("v") != VERSION:
                    continue
                h, c = ecarts(e, t["empreinte"])
                if c < .40 and pareilles(h, c, _communs(points(i), points(j))):
                    liens.append(j)
        except Exception as x:                                    # noqa: BLE001
            # une photo illisible reste à sa place, à sa date ; reprise au passage suivant
            print(f"[tenues] empreinte de {s['nom']} : {type(x).__name__} {x}"[:200], flush=True)
            _RATES[i] = _RATES.get(i, 0) + 1
            suite += 1
            if suite >= 3:              # c'est le Drive, pas la photo
                break
            continue
        s["empreinte"], s["proches"] = e, liens
        for j in liens:
            sources[j]["proches"] = sorted(set(sources[j].get("proches") or []) | {i})
        n += 1
        suite = 0
        time.sleep(pause)               # le site tourne dans le même processus
    return n
