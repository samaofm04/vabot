"""Ordre visuel de Vault. Uniquement des permutations dans une même série.
Aucun appel réseau, aucune modification du registre, des noms ou des envois.
"""
from functools import lru_cache
from itertools import combinations, groupby
import re


def appliquer(liste, ordres):
    """Réutiliser les places des seuls membres de la série toujours présents.
    Une dérogation ne vaut que pour les rangs connus au moment du tri.
    Un nouveau glisser rend immédiatement la main à l'utilisateur.
    Fonctionne aussi sur le mélange de catégories de Personnalisé.
    """
    if not ordres:
        return liste
    presents = {p["id"]: p for p in liste}
    index = {}
    for n, ordre in enumerate(ordres):
        rangs = ordre.get("rangs", {})
        if any(i in presents and presents[i].get("rang") != rangs.get(i) for i in ordre["ids"]):
            continue
        for rang, i in enumerate(ordre["ids"]):
            index[i] = (n, ordre["cat"], ordre["tenue"], rang)
    resultat = list(liste)
    slots = {}
    for k, p in enumerate(liste):
        rep = index.get(p["id"])
        if (rep and (p["cat"], p["tenue"]) == rep[1:3]
                and not p["nom"].lower().endswith((".mp4", ".mov"))):
            slots.setdefault((rep[0], p["serie"]), []).append(k)
    for positions in slots.values():
        for k, j in zip(positions, sorted(positions, key=lambda x: index[liste[x]["id"]][3])):
            resultat[k] = liste[j]
    return resultat


def _chemin(a, dist):
    """Au sein d'une scène, conserver les paires réciproques les plus nettes.
    En cas d'égalité, garder le sens d'origine pour limiter les permutations.
    """
    if len(a) < 3:
        return a
    nearest = {i: min((j for j in a if j != i), key=lambda j: dist[i, j]) for i in a}
    fixed = {(i, j) for i, j in nearest.items() if nearest[j] == i and i < j and dist[i, j] < .18}

    @lru_cache(None)
    def cost(i, j):
        bonus = .0015 if abs(i - j) == 1 else 0
        if i + 1 == j:
            bonus += .0002
        if (min(i, j), max(i, j)) in fixed:
            bonus += 3
        return dist[i, j] - bonus

    def score(p):
        return sum(cost(i, j) for i, j in zip(p, p[1:]))

    def cle(p):
        return (round(score(p), 7), -sum(i + 1 == j for i, j in zip(p, p[1:])),
                sum(abs(a.index(x) - k) for k, x in enumerate(p)), tuple(p))

    def affiner(p):
        for _ in range(len(p)):
            meilleur, cout = p, score(p)
            for i in range(len(p)):
                for j in range(i + 1, len(p)):
                    q = p[:i] + p[i:j+1][::-1] + p[j+1:]
                    v = score(q)
                    if v < cout - 1e-7:
                        meilleur, cout = q, v
                for j in range(len(p)):
                    if j == i:
                        continue
                    q = p.copy()
                    q.insert(j, q.pop(i))
                    v = score(q)
                    if v < cout - 1e-7:
                        meilleur, cout = q, v
            if meilleur is p:
                break
            p = meilleur
        return p

    candidats = [a]
    for i in a:
        p = [i]
        libres = [j for j in a if j != i]
        while libres:
            nxt = min(libres, key=lambda j: cost(p[-1], j))
            p.append(nxt)
            libres.remove(nxt)
        candidats.append(p)
    options = [a]
    for p in candidats:
        q = affiner(p)
        options.extend([q, q[::-1]])
    return min(options, key=cle)


def _classer(ids, mesure):
    # Coût borné quand toute une saison est dans une seule tenue.
    if len(ids) > 24:
        return [i for k in range(0, len(ids), 24) for i in _classer(ids[k:k+24], mesure)]
    if len(ids) < 3:
        return ids
    dist, liens = {}, set()
    indices = list(range(len(ids)))
    for i, j in combinations(indices, 2):
        sim, h, b, n, mae = mesure(ids[i], ids[j])
        val = round(.4*(1-sim) + .15*h + .20*b + .15*mae + .10/(1+n/15), 6)
        dist[i, j] = dist[j, i] = val
        if val < .205 or (val < .278 and (sim >= .84 or n >= 10 or (h < .33 and b < .25))):
            liens.add((i, j))
    scenes = []
    for i in indices:
        voisins = [s for s in scenes if any((j, i) in liens for j in s)]
        scenes = [s for s in scenes if s not in voisins]
        scenes.append(sorted([i] + [j for s in voisins for j in s]))
    ordre = [i for scene in sorted(scenes) for i in _chemin(scene, dist)]
    def total(l):
        return sum(min(.32, dist[i, j]) for i, j in zip(l, l[1:]))
    if total(indices) - total(ordre) < .014:
        return ids
    return [ids[i] for i in ordre]


def _mesures(photos, vecteurs, cache, conserver=False):
    import cv2
    import numpy as np
    import tenues_proches as tp
    from PIL import Image, ImageOps

    cv2.setNumThreads(1)
    points, pixels = {}, {}
    for i, p in photos.items():
        if (i not in vecteurs or (conserver and p.get("rang") is not None)
                or not re.fullmatch(r"[a-zA-Z0-9_-]+", i)
                or (p.get("empreinte") or {}).get("v") != tp.VERSION):
            continue
        fichier = cache / (i + "-v.jpg")
        try:
            with Image.open(fichier) as im:
                tableau = np.float32(ImageOps.exif_transpose(im).convert("RGB").resize((14, 18))) / 255
            points[i] = tp._reperes(fichier)
            pixels[i] = tableau
        except (OSError, ValueError, cv2.error):
            continue

    def mesure(i, j):
        a, b = tp.ecarts(photos[i]["empreinte"], photos[j]["empreinte"])
        n = tp._communs(points[i], points[j])
        sim = float(vecteurs[i] @ vecteurs[j])
        mae = float(abs(pixels[i] - pixels[j]).mean())
        return round(sim, 5), round(a, 5), round(b, 5), n, round(mae, 5)
    return pixels.keys(), mesure


def calculer(categories, precedents, eligibles, mesure, avancement):
    """Les dates limitent les places modifiables. Les vidéos bornent les séries.
    Repartir de la source pour qu'un deuxième clic donne le même résultat.
    """
    ordres, groupes, changes, places = [], 0, 0, 0
    series = [list(g) for l in categories.values() for _, g in groupby(l, key=lambda p:p["serie"])]
    for index, serie in enumerate(series):
        avancement(63 + int(35 * index / len(series)))
        vu = appliquer(serie, precedents)
        ancien = [p["id"] for p in vu]
        resultat = ancien.copy()
        for libre, bloc in groupby(range(len(serie)), key=lambda k:
                                   not serie[k]["nom"].lower().endswith((".mp4", ".mov"))):
            if not libre:
                continue
            indices = list(bloc)
            positions = [k for k in indices if ancien[k] in eligibles]
            sources = [serie[k]["id"] for k in indices if serie[k]["id"] in eligibles]
            if positions:
                groupes += 1
            if set(sources) == {ancien[k] for k in positions}:
                for k, i in zip(positions, _classer(sources, mesure)):
                    resultat[k] = i
            ids = [resultat[k] for k in indices]
            if sorted(ids) != sorted(serie[k]["id"] for k in indices):
                raise ValueError("Série incohérente")
            if ids != [serie[k]["id"] for k in indices]:
                plan = {"cat": serie[0]["cat"], "tenue": serie[0]["tenue"], "ids": ids}
                rangs = {serie[k]["id"]: serie[k]["rang"] for k in indices if serie[k]["rang"] is not None}
                if rangs:
                    plan["rangs"] = rangs
                ordres.append(plan)
        if ancien != resultat:
            changes += 1
            places += sum(i != j for i, j in zip(ancien, resultat))
    avancement(98)
    return ordres, {"groupes": groupes, "modifies": changes, "places": places, "comparables": len(eligibles)}
