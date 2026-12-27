"""Tests de rapport_managers.py — sur un dossier temporaire, jamais data/.

    /Users/sama/vabot/venv/bin/python tests_rapport_managers.py
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import rapport_managers as rm

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 64

_ok = _ko = 0


def verifier(cond, libelle):
    global _ok, _ko
    if cond:
        _ok += 1
    else:
        _ko += 1
        print("ÉCHEC :", libelle)


def leve(fn, *a, **k):
    try:
        fn(*a, **k)
    except ValueError as e:
        return str(e)
    return None


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="rapport_managers_"))
    # Garde-fou : la racine par defaut ne doit jamais servir ici.
    rm.RACINE = tmp / "jamais"
    R = tmp / "r"
    J, M, S = "2026-12-21", "OF", "8-14"
    try:
        # ── Clés et chemins refusés ──
        verifier(rm.cles_valides(J, "OF", "8-14"), "clés valides acceptées")
        verifier(rm.cles_valides(J, "MYM", "20-2"), "MYM 20-2 accepté")
        for jour, marche, shift in [("../etc", "OF", "8-14"), ("2026-12-21/..", "OF", "8-14"),
                                    ("2026-02-30", "OF", "8-14"), ("21/12/2026", "OF", "8-14"),
                                    ("2026-12-21", "of", "8-14"), ("2026-12-21", "OF/../x", "8-14"),
                                    ("2026-12-21", "OF", "8-14.json"), ("2026-12-21", "OF", "../8-14"),
                                    ("2026-12-21", "OF", "9-15"), (None, "OF", "8-14"), ("2026-12-21\n", "OF", "8-14")]:
            verifier(not rm.cles_valides(jour, marche, shift), f"clés refusées : {jour!r} {marche!r} {shift!r}")
        verifier(leve(rm.charger, "../x", M, S, racine=R) is not None, "charger refuse un jour invalide")
        verifier(leve(rm.enregistrer_fiche, J, "XX", S, "Kiah", 0, "a", "b", "c", "admin", racine=R) is not None,
                 "enregistrer_fiche refuse un marché inconnu")
        verifier(leve(rm.enregistrer_fiche, J, M, S, "Kiah", 3, "a", "b", "c", "admin", racine=R) is not None,
                 "index 3 refusé")
        verifier(leve(rm.enregistrer_fiche, J, M, S, "  ", 0, "a", "b", "c", "admin", racine=R) is not None,
                 "nom vide refusé")
        verifier(leve(rm.enregistrer_fiche, J, M, S, "Indéterminé (Créatrice)", 0, "a", "b", "c", "admin",
                      racine=R) is not None, "« Indéterminé » n'est pas un chatteur")
        verifier(rm.chemin_capture("../..", "x.png", racine=R) is None, "chemin_capture : jour invalide")
        verifier(rm.chemin_capture(J, "../../etc/passwd", racine=R) is None, "chemin_capture : remontée refusée")
        verifier(rm.chemin_capture(J, "OF_8-14_0_0123456789abcdef.png/..", racine=R) is None,
                 "chemin_capture : suffixe refusé")
        verifier(rm.chemin_capture(J, "OF_8-14_0_0123456789abcdef.png", racine=R) is None,
                 "chemin_capture : fichier absent → None")

        # ── Image refusée si ce n'est pas une image ──
        e = leve(rm.enregistrer_capture, J, M, S, "Kiah", 0, b"<html>coucou</html>", "admin", racine=R)
        verifier(e and "PNG" in e, f"texte refusé comme image ({e})")
        e = leve(rm.enregistrer_capture, J, M, S, "Kiah", 0, b"", "admin", racine=R)
        verifier(e is not None, "image vide refusée")
        e = leve(rm.enregistrer_capture, J, M, S, "Kiah", 0, PNG + b"\x00" * (8 * 1024 * 1024), "admin", racine=R)
        verifier(e and "8 Mo" in e, f"image > 8 Mo refusée ({e})")
        verifier(not (R / J / "captures").exists() or not any((R / J / "captures").iterdir()),
                 "rien écrit pour une image refusée")

        # ── Fiche enregistrée et relue ──
        t = datetime(2026, 12, 21, 10, 5)
        f = rm.enregistrer_fiche(J, M, S, "Kiah", 1, "  trop direct  ", "x" * 900, "un teasing", "manager1",
                                 racine=R, maintenant=t)
        verifier(f["erreur"] == "trop direct", "texte nettoyé des espaces")
        verifier(len(f["ameliorer"]) == rm.TEXTE_MAX, "texte coupé à 500")
        d = rm.charger(J, M, S, racine=R)
        fiche = d["chatteurs"]["Kiah"]["fiches"][1]
        verifier(fiche["ajouter"] == "un teasing" and fiche["auteur"] == "manager1", "fiche relue avec l'auteur")
        verifier(fiche["maj"].startswith("2026-12-21T10:05"), "date-heure notée")
        verifier(len(d["chatteurs"]["Kiah"]["fiches"]) == 3, "toujours trois fiches")
        verifier((R / J / "OF_8-14.json").is_file(), "un JSON par (jour, marché, shift)")
        verifier(rm.charger(J, "MYM", S, racine=R)["chatteurs"] == {}, "MYM séparé d'OF")
        rm.enregistrer_fiche(J, M, S, "kiah", 2, "a", "b", "c", "manager2", racine=R)
        verifier(list(rm.charger(J, M, S, racine=R)["chatteurs"]) == ["Kiah"], "même chatteur, casse ignorée")

        # ── Capture, puis remplacement → l'ancienne dans la corbeille ──
        n1 = rm.enregistrer_capture(J, M, S, "Kiah", 1, PNG, "manager1", racine=R)
        verifier(n1.endswith(".png") and n1.startswith("OF_8-14_1_"), f"nom généré ({n1})")
        p1 = rm.chemin_capture(J, n1, racine=R)
        verifier(p1 is not None and p1.read_bytes() == PNG, "capture écrite et retrouvée")
        n2 = rm.enregistrer_capture(J, M, S, "Kiah", 1, JPG, "manager2", racine=R)
        verifier(n2.endswith(".jpg") and n2 != n1, "nouveau nom pour la nouvelle capture")
        verifier(rm.chemin_capture(J, n1, racine=R) is None, "ancienne capture plus servie")
        verifier((R / J / "corbeille" / n1).is_file(), "ancienne capture dans la corbeille")
        verifier((R / J / "corbeille" / n1).read_bytes() == PNG, "corbeille : contenu intact")
        fiche = rm.charger(J, M, S, racine=R)["chatteurs"]["Kiah"]["fiches"][1]
        verifier(fiche["capture"] == n2 and fiche["capture_auteur"] == "manager2", "fiche pointe la nouvelle")
        verifier(fiche["remplacees"] and fiche["remplacees"][0]["fichier"] == n1, "trace du remplacement")
        n3 = rm.enregistrer_capture(J, M, S, "Kiah", 0, WEBP, "manager1", racine=R)
        verifier(n3.endswith(".webp"), "WEBP accepté")
        verifier(not list((R / J / "captures").glob("*.tmp")), "pas de fichier temporaire laissé")
        verifier(not (tmp / "jamais").exists(), "la racine par défaut n'a pas servi")

        # ── Avancement ──
        d = rm.charger(J, M, S, racine=R)
        planning = [{"nom": "Kiah", "photo": ""}, {"nom": "Boya", "photo": "https://exemple.test/b.jpg"}]
        av = rm.avancement(d, planning)
        verifier(av == {"faites": 1, "total": 6, "pct": 17}, f"avancement 1/6 ({av})")
        rm.enregistrer_fiche(J, M, S, "Kiah", 0, "e", "a", "r", "m", racine=R)
        av = rm.avancement(rm.charger(J, M, S, racine=R), planning)
        verifier(av["faites"] == 2, f"fiche 0 complète après ses lignes ({av})")
        verifier(rm.avancement({}, [])["total"] == 0, "avancement vide")
        rm.enregistrer_fiche(J, M, S, "Andy <b>", 0, "", "", "", "m", racine=R)  # ajout à la main
        d = rm.charger(J, M, S, racine=R)
        verifier(rm.avancement(d, planning)["total"] == 9, "chatteur ajouté à la main compté")

        # ── Shift courant ──
        verifier(rm.shift_courant(datetime(2026, 12, 21, 1, 30)) == ("2026-12-20", "20-2"), "1 h 30 = 20-2 de la veille")
        verifier(rm.shift_courant(datetime(2026, 12, 21, 2, 0)) == ("2026-12-21", "2-8"), "2 h = 2-8")
        verifier(rm.shift_courant(datetime(2026, 12, 21, 19, 59)) == ("2026-12-21", "14-20"), "19 h 59 = 14-20")

        # ── Page ──
        rm.enregistrer_fiche(J, M, S, "Boya", 0, "<script>alert(1)</script>", "a'b\"c", "&", "m", racine=R)
        d = rm.charger(J, M, S, racine=R)
        planning2 = planning + [{"nom": "Indéterminé (Créatrice)"}, {"nom": "<img src=x onerror=alert(1)>"}]
        h = rm.page(jour=J, marche=M, shift=S, chatteurs=planning2, donnees=d, message="<b>ok</b>",
                    auteur="<i>moi</i>", url_capture=lambda j, f: f"/rapport-managers/capture/{j}/{f}")
        nb_chatteurs = len(re.findall(r"class='rm-carte(?: fini)?'", h))
        verifier(nb_chatteurs == 4, f"4 cartes (Kiah, Boya, <img…>, Andy à la main) : {nb_chatteurs}")
        verifier(len(re.findall(r"class='rm-fiche(?: complete)?'", h)) == 3 * nb_chatteurs, "3 fiches par chatteur")
        verifier(h.count("action='/rapport-managers/fiche'") == 3 * nb_chatteurs + 1, "un formulaire de lignes par fiche + ajout")
        verifier(h.count("action='/rapport-managers/capture'") == 3 * nb_chatteurs, "un formulaire de capture par fiche")
        verifier("📝 Rapport journalier" in h and "type='date'" in h, "titre et choix du jour")
        verifier("?jour=2026-12-21&amp;marche=MYM&amp;shift=8-14" in h, "onglet MYM")
        verifier("aria-current='page'>OnlyFans" in h, "onglet OF courant")
        verifier("aria-current='page'>8h – 14h" in h, "onglet shift courant")
        verifier(h.count("&amp;shift=") >= 6, "liens des 4 shifts + marchés")
        verifier("2 / 12 fiches complètes" in h, "barre d'avancement")
        verifier("<script>alert(1)</script>" not in h and "&lt;script&gt;alert(1)&lt;/script&gt;" in h, "texte de fiche échappé")
        verifier("<img src=x onerror" not in h, "nom échappé")
        verifier("<b>ok</b>" not in h and "<i>moi</i>" not in h, "message et auteur échappés")
        verifier("a&#x27;b&quot;c" in h, "apostrophe et guillemet échappés")
        verifier(f"/rapport-managers/capture/{J}/{n2}" in h, "aperçu de la capture")
        verifier("Importer la capture" in h and "Cmd+V" in h, "bouton import + coller")
        verifier("ajouté à la main" in h, "chatteur ajouté à la main signalé")
        verifier("1 ligne du planning sans nom" in h, "ligne « Indéterminé » comptée, pas ignorée en silence")
        verifier("https://exemple.test/b.jpg" in h, "photo du chatteur")
        verifier(not re.search(r"[$€]\s?\d|\d\s?[$€]", h), "aucun montant sur la page")
        h0 = rm.page(jour=J, marche="MYM", shift="2-8", chatteurs=[], donnees=rm.charger(J, "MYM", "2-8", racine=R))
        verifier("Aucun chatteur sur ce shift dans le planning" in h0, "message sans chatteur")
        verifier("name='chatteur' placeholder='Nom du chatteur'" in h0, "champ d'ajout à la main")
        verifier("0 / 0 fiches complètes" in h0, "avancement vide affiché")

        # ── Le dernier message MyPuls du shift ──
        verifier(rm.poser_derniers(J, "MYM", "8-14", {"Zed": {"heure": "01h42", "total": 3}}, racine=R) == 1, "dernier message rangé")
        verifier(rm.poser_derniers(J, "MYM", "8-14", {"Zed": {"heure": "01h42", "total": 3}}, racine=R) == 0, "rien réécrit si rien ne change")
        dz = rm.charger(J, "MYM", "8-14", racine=R)
        hz = rm.page(jour=J, marche="MYM", shift="8-14", chatteurs=[{"nom": "Zed"}], donnees=dz)
        verifier("Dernier message</span>" in hz and "01h42" in hz, "dernier message affiché")

        # ── Le JS de la page passe node --check ──
        scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
        verifier(len(scripts) == 1, "un seul script")
        node = shutil.which("node")
        if node:
            js = tmp / "page.js"
            js.write_text(scripts[0], encoding="utf-8")
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
            verifier(r.returncode == 0, f"node --check : {r.stderr.strip()}")
        else:
            verifier(False, "node introuvable : JS non vérifié")
        # ── 27/12/2026 : panne en plus, motif d'absence, notes 1 a 5, report ──
        R2 = tmp / "notes"
        J2 = "2026-12-22"
        verifier(leve(rm.enregistrer_statut, J2, "OF", "8-14", "Ismael", "absent", "", "", "moi", racine=R2)
                 == "Écris le motif de l’absence.", "absent sans motif refusé")
        v = rm.enregistrer_statut(J2, "OF", "8-14", "Ismael", "present", "ecran", "coupure", "moi", racine=R2,
                                  panne=True, notes={"comportement": "4", "chatting": "5", "reponse": "", "consignes": "3"})
        verifier(v["etat"] == "present" and v["panne"] is True, "présent ET panne de courant")
        verifier((v["comportement"], v["chatting"], v["reponse"], v["consignes"]) == (4, 5, "", 3), "notes rangées, vide = rien")
        verifier(leve(rm.enregistrer_statut, J2, "OF", "8-14", "Ismael", "present", "", "", "moi", racine=R2,
                      notes={"chatting": "6"}) == "Une note va de 1 à 5.", "note hors 1-5 refusée")
        rm.enregistrer_statut(J2, "OF", "8-14", "Ismael", "retard", "", "x", "moi", racine=R2)
        c = rm.charger(J2, "OF", "8-14", racine=R2)["chatteurs"]["Ismael"]
        verifier(c.get("panne") is True and c.get("comportement") == 4, "formulaire sans panne/notes : gardées")
        rm.enregistrer_statut(J2, "OF", "8-14", "Ismael", "", "", "", "moi", racine=R2, panne=False, notes={})
        c = rm.charger(J2, "OF", "8-14", racine=R2)["chatteurs"]["Ismael"]
        verifier("panne" not in c and "comportement" not in c, "panne décochée et notes effacées")
        # une ancienne « panne » de présence devient la case
        import safe_json
        ancien = rm.chemin_json("2026-12-23", "MYM", "20-2", R2)
        ancien.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write(ancien, {"chatteurs": {"Eudes": {"etat": "panne"}, "Indéterminé (Créatrice)": {"etat": "present"}}})
        page2 = rm.page(jour="2026-12-23", marche="MYM", shift="20-2", chatteurs=[{"nom": "Eudes", "photo": ""}],
                        donnees=rm.charger("2026-12-23", "MYM", "20-2", racine=R2))
        verifier("name='panne' value='1' checked" in page2, "ancienne panne : case cochée")
        verifier("value='panne'" not in page2, "la panne n'est plus un choix de présence")
        import report_chatteurs as rc
        from datetime import date as _d
        per = rc.periode("semaine", "2026-12-23", aujourdhui=_d(2026, 12, 27))
        verifier(per["jours"][0] == "2026-12-21" and per["apres"] is None, "semaine du lundi, pas de suivante")
        verifier(len(rc.periode("mois", "2026-02-10", aujourdhui=_d(2026, 12, 27))["jours"]) == 28, "mois de février : 28 jours")
        rm.enregistrer_statut(J2, "OF", "8-14", "Ismael", "present", "ecran", "", "moi", racine=R2, panne=True,
                              notes={"comportement": "5", "chatting": "5", "reponse": "5", "consignes": "5"})
        don = rc.lire(per["jours"], {("OF", "8-14"): ["Ismael", "Gedonos"]}, racine=R2, aujourdhui=_d(2026, 12, 27))
        noms = {(l["marche"], l["nom"]): l for l in don["lignes"]}
        verifier(("OF", "Gedonos") in noms and not noms[("OF", "Gedonos")]["jours"], "attendu sans rien : sa ligne, vide")
        verifier(not any("Indéterminé" in n for _, n in noms), "« Indéterminé (Créatrice) » n'est pas un chatteur")
        verifier(noms[("MYM", "Eudes")]["resume"]["compte"]["panne"] == 1, "ancienne panne comptée")
        isma = noms[("OF", "Ismael")]["resume"]
        verifier(isma["generale"] == 5 and isma["estimation"]["pct"] == 16, "tout à 5 : 16 % en essai")
        verifier(rc.resume({})["estimation"]["vide"], "rien de rempli : pas d'estimation")
        h = rc.page(per=per, donnees=don, proprio=False)
        verifier("Ismael" in h and "≈" not in h, "le % essai caché hors propriétaire")
        verifier("≈ 16 %" in rc.page(per=per, donnees=don, proprio=True), "le % essai montré au propriétaire")
        f = rc.page(per=per, donnees=don, chatteur="OF|8-14|Ismael", proprio=False)
        verifier("Jour par jour" in f and "Gedonos" not in f, "fiche d'un chatteur : lui seul")

        # --- grille des managers (27/12/2026) : une par manager et par jour
        try:
            rm.enregistrer_manager(J2, "Enzo", "absent", "", "", "moi", racine=R2)
            verifier(False, "manager absent sans motif refusé")
        except ValueError:
            verifier(True, "manager absent sans motif refusé")
        try:
            rm.enregistrer_manager(J2, "Enzo", "present", "", "", "moi", racine=R2, notes={"reprise": "6"})
            verifier(False, "note de manager hors 1-5 refusée")
        except ValueError:
            verifier(True, "note de manager hors 1-5 refusée")
        rm.enregistrer_manager(J2, "Ghost", "retard", "partiel", "réveil", "moi", racine=R2, panne=True,
                               notes={"reprise": "2", "chatting": "4", "comportement": "", "consignes": "5"})
        rm.enregistrer_manager(J2, "ghost", "retard", "partiel", "réveil", "moi", racine=R2)
        g = rm.charger_managers(J2, racine=R2)
        verifier(list(g) == ["Ghost"] and g["Ghost"]["reprise"] == 2 and g["Ghost"]["panne"] is True
                 and "comportement" not in g["Ghost"], "manager : notes, panne, casse ignorée, ancien formulaire gardé")
        verifier(rm.charger(J2, "OF", "8-14", racine=R2)["chatteurs"].get("Ghost") is None,
                 "les notes d'un manager ne vont pas dans le rapport d'un shift")
        hg = rm.grille_manager_html(J2, "Ghost", g["Ghost"])
        verifier("Temps de reprise des réponses" in hg and "value='2' data-lib='Mauvais' checked" in hg,
                 "grille du manager : critères et note cochée")
        # --- justifie / non justifie (27/12/2026)
        for e in ("absent_j", "retard_j"):
            try:
                rm.enregistrer_statut(J2, "OF", "8-14", "Jojo", e, "", "", "moi", racine=R2)
                verifier(False, f"{e} sans motif refusé")
            except ValueError:
                verifier(True, f"{e} sans motif refusé")
        rm.enregistrer_statut(J2, "OF", "8-14", "Jojo", "retard", "", "", "moi", racine=R2)
        verifier(rm.charger(J2, "OF", "8-14", racine=R2)["chatteurs"]["Jojo"]["etat"] == "retard",
                 "retard non justifié sans motif accepté")
        rm.enregistrer_manager(J2, "Ghost", "absent_j", "", "malade", "moi", racine=R2)
        verifier(rm.charger_managers(J2, racine=R2)["Ghost"]["etat"] == "absent_j", "manager : absence justifiée")
        just = rc.estimation({"present": 3, "retard_j": 2, "retard": 0, "absent_j": 2, "absent": 0, "repos": 0, "panne": 0},
                             [], {}, 1)
        pasj = rc.estimation({"present": 3, "retard_j": 0, "retard": 0, "absent_j": 0, "absent": 2, "repos": 0, "panne": 0},
                             [], {}, 1)
        verifier(just["lignes"][0][1] == 2 and pasj["lignes"][0][1] == 0,
                 "seules les absences non justifiées coûtent des points")
        verifier("#rm{--mpt-" in rm.css_grille() and "body{" not in rm.css_grille(), "CSS de la grille sans habillage de page")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        rm.RACINE = None
    print(f"{_ok} réussites, {_ko} échecs")
    return 1 if _ko else 0


if __name__ == "__main__":
    sys.exit(main())
