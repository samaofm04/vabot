"""Tests hors ligne de /scripts/taux, y compris les réponses tardives."""
import json
import subprocess
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from unittest.mock import patch

import onlychat_mcp as oc
import scripts_cle
import scripts_site as site
import scripts_taux as taux

_MODELS = site.models


class Dates(unittest.TestCase):
    def test_dimanche_paris(self):
        for instant, lundi, dimanche in (
            ("2027-01-03T22:59:59+00:00", "2026-12-28", "2027-01-03"),
            ("2027-01-03T23:00:00+00:00", "2027-01-04", "2027-01-10"),
            ("2027-03-28T21:59:59+00:00", "2027-03-22", "2027-03-28"),
            ("2027-03-28T22:00:00+00:00", "2027-03-29", "2027-04-04"),
            ("2027-10-31T22:59:59+00:00", "2027-10-25", "2027-10-31"),
        ):
            with self.subTest(instant=instant):
                p, avant, semaines = taux.periodes("semaine", maintenant=datetime.fromisoformat(instant))
                self.assertEqual(tuple(map(str, p)), (lundi, dimanche))
                self.assertEqual(len(semaines), 8)
                self.assertEqual(semaines[-2:], [avant, p])
                self.assertTrue(all(a.weekday() == 0 and b.weekday() == 6 for a, b in semaines))

    def test_derniere(self):
        p, avant, semaines = taux.periodes("derniere")
        self.assertEqual(semaines[-3:-1], [avant, p])

    def test_mois(self):
        p, avant, _ = taux.periodes("mois", maintenant=datetime.fromisoformat("2028-02-29T23:01:00+00:00"))
        self.assertEqual(p, (date(2028, 3, 1), date(2028, 3, 31)))
        self.assertEqual(avant, (date(2028, 2, 1), date(2028, 2, 29)))

    def test_366_jours_inclus(self):
        p, avant, _ = taux.periodes("dates", "2024-01-01", "2024-12-31")
        self.assertEqual(p[1] - p[0], avant[1] - avant[0])
        self.assertEqual(avant[1], date(2023, 12, 31))
        for a, b in (("2024-01-01", "2025-01-01"), ("2026-01-01", "2025-01-01"), ("", "2024-10-32")):
            with self.assertRaises(ValueError):
                taux.periodes("dates", a, b)


class Compteurs(unittest.TestCase):
    def test_echec_garde_une_minute(self):
        maintenant = time.monotonic()
        with patch.object(taux, "_CACHE", {"rate": (maintenant - 61, None), "recent": (maintenant - 30, None),
                                           "zero": (maintenant - 61, 0.0), "lu": (maintenant - 61, {"offres": 1})}), \
             patch.object(taux, "_EN_COURS", set()), patch.object(taux._FILS, "submit") as relu:
            lus = taux._demander(["rate", "recent", "zero", "lu"])
        self.assertEqual(lus, {"recent": None, "zero": 0.0, "lu": {"offres": 1}})
        relu.assert_called_once_with(taux._charger, "rate")

    def test_gratuites_payees(self):
        etapes = [{"price": 0, "messagesSent": n, "paidCount": n} for n in (27, 23, 19, 16)]
        etapes.append({"price": 500, "messagesSent": 14, "paidCount": 0})
        r = taux._scripts({"data": {"scripts": [{"scriptId": "s", "steps": etapes}]}})
        self.assertEqual(r["s"], {"achats": 0, "offres": 14, "taux": 0})

    def test_forme_reelle_du_01_01(self):
        # Relevée sur le compte d'Emma : ni scriptId ni id.
        r = taux._scripts({"units": "cents", "filters": {"creatorIds": ["c"]}, "scripts": [
            {"scriptGroupId": "g", "canonicalScriptId": "s", "scriptName": "Lit", "creatorId": "c", "revenueUsd": 0,
             "steps": [{"stepId": "1", "order": 0, "price": 0, "messagesSent": 27, "paidCount": 27},
                       {"stepId": "2", "order": 1, "price": 500, "discountedPrice": 0, "messagesSent": 16, "paidCount": 0}]}]})
        self.assertEqual(r, {"s": {"achats": 0, "offres": 16, "taux": 0}})

    def test_on_additionne_les_compteurs(self):
        r = taux._scripts([{"id": 3, "steps": [{"price": 500, "messagesSent": 14, "paidCount": 2},
                                              {"price": "800", "messagesSent": "6", "paidCount": 1}]}])
        self.assertEqual(r["3"]["taux"], 15)

    def test_gratuit_seul(self):
        self.assertIsNone(taux._scripts([{"id": "s", "steps": [{"price": 0}]}])["s"]["taux"])

    def test_etape_incomplete(self):
        bonne = {"price": 900, "messagesSent": 14, "paidCount": 2}
        for mauvaise in (None, {}, {"price": 800}, {"price": 800, "messagesSent": 5},
                         dict(bonne, price=None), dict(bonne, paidCount=15), dict(bonne, messagesSent=False)):
            with self.assertLogs("scripts_taux"):
                r = taux._scripts([{"id": "a", "steps": [bonne, mauvaise]}, {"id": "b", "steps": [bonne]}])
            self.assertIsNone(r["a"])
            self.assertEqual(r["b"]["offres"], 14)

    def test_schema_inconnu(self):
        with self.assertRaises(ValueError):
            taux._scripts({"autres": []})
        with self.assertLogs("scripts_taux"):
            self.assertEqual(taux._scripts([{}, {"id": "a"}, {"id": "b", "steps": []}]), {"a": None, "b": None})

    def test_ratio_incertain(self):
        for r in (None, "?", False, 68):
            with self.assertRaisesRegex(ValueError, "unlockRatio"):
                taux._global({"aiOffersSent": 14, "aiOffersPaid": 1, "unlockRatio": r})

    def test_ratio_onlyfans(self):
        for r in (None, False, -0.1, 1.01, float("nan"), float("inf")):
            with self.subTest(r=r), self.assertRaisesRegex(ValueError, "unlockRatio"):
                taux._global({"unlockRatio": r, "aiSalesCount": 17}, onlyfans=True)

    def test_prix_et_compteurs(self):
        e = dict(price=9.86, discountedPrice=7.89, order=0, messagesSent=18, paidCount=3)
        self.assertEqual(taux._etapes([e], onlyfans=True)[0]["prix"], 9.86)
        with self.assertRaisesRegex(ValueError, "price"):
            taux._etapes([e])  # MYM, en centimes entiers
        for prix in (-1, float("inf"), float("nan"), True, None, "9.86"):
            with self.subTest(prix=prix), self.assertRaisesRegex(ValueError, "price"):
                taux._etapes([dict(e, price=prix)], onlyfans=True)
        for champ in ("order", "messagesSent", "paidCount"):
            with self.assertRaisesRegex(ValueError, champ):
                taux._etapes([{**e, champ: 1.5}], onlyfans=True)

    def test_organisation(self):
        # La sélection locale doit tenir compte de creatorIds sans ajouter de
        # champ inconnu au corps de l'appel.
        args = {"creatorIds": ["deux"]}
        with patch.object(oc, "_cle_de", return_value="factice") as choisir, patch.object(oc, "_attendre"), \
                patch.object(oc, "_poster", return_value=(200, '{"result":{"structuredContent":{}}}')) as faux:
            oc.appeler("get_stats", args)
            choisir.assert_called_once_with("deux")
            self.assertEqual(faux.call_args.args[1]["params"]["arguments"], {"creatorIds": ["deux"]})


def mesures(*lignes):
    return [{"stepId": str(i), "order": i, "price": prix, "discountedPrice": 0,
             "messagesSent": n, "paidCount": p if prix else n}
            for i, (prix, n, p) in enumerate(lignes)]


class Blocages(unittest.TestCase):
    def calcul(self, *lignes, objectif=15):
        etapes = mesures(*lignes)
        s = dict(cle="a", oc_id="s", actif=True, etapes=[{"id": e["stepId"]} for e in etapes])
        d, ecarts = taux.blocages([s], {"s": taux._etapes(reversed(etapes), objectif is None)}, objectif)
        self.assertFalse(ecarts)
        return d

    def test_ordre_prix_et_premier_payant(self):
        d = self.calcul((0, 27, 0), (0, 23, 0), (0, 19, 0), (0, 16, 0),
                        (500, 14, 0), (800, 10, 1), (501, 10, 0))
        p = d["priorites"]
        self.assertEqual([x["code"] for x in p], ["message", "prix", "prix", "chute"])
        self.assertEqual([x["numero"] for x in p], [5, 7, 6, 5])
        self.assertEqual([x["premiere"] for x in p[:-1]], [True, False, False])
        self.assertEqual((p[0]["achats"], p[0]["offres"]), (0, 14))
        self.assertEqual((p[-1]["perdus"], p[-1]["suite"]), (13, [27, 23, 19, 16, 14]))
        self.assertFalse(d["marche"] or d["attendre"])

    def test_chute_seuils(self):
        for debut, fin in [(19, 10), (20, 12), (20, 13)]:
            self.assertFalse(self.calcul((0, debut, 0), (600, fin, 2))["priorites"])
        chute, = self.calcul((0, 20, 0), (600, 11, 2))["priorites"]
        self.assertEqual(chute["perdus"], 9)

    def test_objectif_et_hausse(self):
        d = self.calcul((800, 20, 3), (800, 10, 4), (800, 20, 7), (800, 9, 5))
        self.assertFalse(d["priorites"])
        self.assertEqual([l["numero"] for l in d["marche"]], [2])
        self.assertEqual([l["numero"] for l in d["attendre"]], [4])

    def test_priorite_entre_scripts(self):
        scripts = [dict(cle=k, oc_id=k, actif=True, etapes=[{"id": "0"}]) for k in ("a", "b", "c")]
        details = {k: taux._etapes(mesures((400, n, p))) for k, n, p in (("a", 16, 1), ("b", 10, 0), ("c", 16, 0))}
        d, _ = taux.blocages(scripts, details, 15)
        self.assertEqual([l["cle"] for l in d["priorites"]], ["c", "b", "a"])
        self.assertTrue(all(l["code"] == "message" for l in d["priorites"]))

    def test_onlyfans(self):
        d = self.calcul((900, 20, 1), (800, 10, 4), (800, 10, 0), objectif=None)
        self.assertEqual([l["numero"] for l in d["priorites"]], [3])
        self.assertEqual(d["priorites"][0]["code"], "prix")
        self.assertFalse(d["marche"])

    def test_pas_assez(self):
        for lignes, code in [([(500, 0, 0)], "jamais"), ([(0, 6, 6)], "sans_offre"),
                             ([(0, 6, 6), (800, 0, 0)], "peu"), ([(500, 9, 0)], "peu")]:
            d = self.calcul(*lignes)
            self.assertEqual([l["code"] for l in d["attendre"]], [code])
            self.assertFalse(d["priorites"] or d["marche"])


class _Lecture(unittest.TestCase):
    def remplacer(self, obj, nom, valeur):
        p = patch.object(obj, nom, valeur)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.auth, self.onglets, self.ferme = True, ["scripts"], False
        self.model = dict(cle="emma", oc="oc1", plateforme="mym", onlychat=True)
        self.appels = []
        self.ici = threading.get_ident()
        self.reponse = {"aiOffersSent": 29, "aiOffersPaid": 1, "unlockRatio": 3.4}
        self.scripts = [{"canonicalScriptId": k, "steps": mesures((600, 14, 0))} for k in ("s", "efface", "autre")]
        self.fiche = {"scripts": {"a": dict(cle="a", oc_id="s", actif=True, etapes=[{"id": "0"}]),
                                  "b": dict(cle="b", oc_id="", actif=True),
                                  "c": dict(cle="c", oc_id="efface", actif=True, absent=True),
                                  "d": dict(cle="d", oc_id="autre", actif=True, prive=True)}}
        self.remplacer(site, "_CLE", None)
        self.remplacer(site, "models", lambda cs: [self.model])
        self.remplacer(site, "lire", lambda cle: self.fiche)
        self.remplacer(site, "_ecrire", lambda *a: self.fail("écriture de la fiche"))
        self.remplacer(site.sd, "demarrer", lambda: None)
        self.remplacer(oc, "cles", lambda: [True])
        self.remplacer(oc, "appeler", self.faux)
        self.remplacer(taux, "_CACHE", {})
        self.remplacer(taux, "_EN_COURS", set())
        fils = ThreadPoolExecutor(max_workers=3)
        self.remplacer(taux, "_FILS", fils)
        self.addCleanup(fils.shutdown)
        self.remplacer(scripts_cle.Verrou, "actif", lambda verrou: self.ferme)

    def faux(self, outil, args):
        self.appels.append((outil, args, threading.get_ident()))
        if outil == "get_script_stats":
            return {"scripts": self.scripts}
        return {"data": self.reponse}

    def fin(self, **args):
        for _ in range(150):
            d = taux.lire("emma", args)
            if not d["en_cours"]:
                return d
            time.sleep(.01)
        self.fail("la lecture ne finit pas")


class MYM(_Lecture):
    def test_centimes_et_compteurs(self):
        self.reponse = {"aiOffersSent": 29, "aiOffersPaid": 1, "unlockRatio": 0.034}
        self.scripts = [{"canonicalScriptId": "s", "steps": mesures((0, 27, 27), (500, 16, 0), (986, 10, 0))}]
        self.fiche["scripts"]["a"]["etapes"] = [{"id": str(i)} for i in range(3)]
        d = self.fin()
        self.assertEqual(d["periode"]["bilan"], taux._bilan(29, 1))
        self.assertEqual(d["scripts"]["a"], taux._bilan(26, 0))
        self.assertEqual([x["code"] for x in d["blocages"]["priorites"]], ["message", "prix", "chute"])
        self.assertEqual(len(self.appels), 9)


class OnlyFans(_Lecture):
    def setUp(self):
        super().setUp()
        self.model["plateforme"] = "onlyfans"
        self.reponse = {"unlockRatio": 0.222, "aiSalesCount": 12}
        self.scripts = [{"canonicalScriptId": "s", "steps": mesures((9.86, 18, 3))}]
        self.scripts[0]["steps"][0]["discountedPrice"] = 7.89

    def test_releves_et_cache(self):
        periode, avant, semaines = taux.periodes("mois")

        def releve(outil, args):
            reponse = self.faux(outil, args)
            if (args["startDate"], args["endDate"]) != (str(avant[0]), str(avant[1])):
                return reponse
            if outil == "get_stats":
                return {"unlockRatio": 0.095, "aiSalesCount": 21}
            return {"scripts": [
                {"canonicalScriptId": "s", "steps": mesures((9.86, 60, 3))},
                {"canonicalScriptId": "autre", "steps": mesures((0, 100, 100), (6.25, 35, 2))}]}

        with patch.object(oc, "appeler", releve), patch.object(taux._LOG, "warning") as alerte:
            d = self.fin(periode="mois")
            self.fin(periode="derniere")
            alerte.assert_not_called()
        self.assertEqual(d["periode"]["bilan"], {"offres": 18, "achats": 4, "taux": 22.2})
        self.assertEqual(d["precedente"]["bilan"], {"offres": 95, "achats": 9, "taux": 9.5})
        self.assertAlmostEqual(d["evolution"], 12.7)
        self.assertEqual(d["scripts"]["a"], taux._bilan(18, 3))
        self.assertFalse(any(d["blocages"].values()))
        self.assertTrue(all(c["bilan"] == d["periode"]["bilan"] for c in d["semaines"]))
        self.assertCountEqual([(o, a["platform"], a["startDate"], a["endDate"]) for o, a, _ in self.appels],
                              [(o, "onlyfans", str(a), str(b)) for a, b in (periode, avant, *semaines)
                               for o in ("get_stats", "get_script_stats")])
        fils = {ident for _, _, ident in self.appels}
        self.assertNotIn(self.ici, fils)
        self.assertLessEqual(len(fils), 3)

    def test_sans_offre(self):
        self.scripts[0]["steps"] = mesures((0, 27, 27))
        d = self.fin()
        self.assertEqual(d["periode"]["bilan"], taux._bilan(0, 0))
        self.assertIsNone(d["evolution"])
        self.assertEqual(len(self.appels), 16)

    def test_zero_achat(self):
        self.reponse = {"unlockRatio": 0, "aiSalesCount": 5}
        self.scripts[0]["steps"] = mesures((9.86, 18, 0))
        d = self.fin()
        self.assertEqual(d["periode"]["bilan"], taux._bilan(18, 0))
        self.assertEqual(d["blocages"]["priorites"][0]["code"], "prix")

    def test_seuil_en_unites(self):
        # 49 et 5 sont des dollars ici, pas des centimes comme sur MYM.
        for prix, code in ((49, "prix"), (5.5, "prix"), (5, "message")):
            self.assertEqual(Blocages.calcul(self, (prix, 12, 0), objectif=None)["priorites"][0]["code"], code)

    def test_pas_de_total_partiel(self):
        self.scripts.append({"canonicalScriptId": "autre", "steps": mesures((-1, 10, 0))})
        with self.assertLogs("scripts_taux"):
            d = self.fin()
        self.assertIsNone(d["periode"]["bilan"])
        self.assertEqual(d["scripts"]["a"], taux._bilan(18, 3))

    def test_reponse_manquante_puis_panne(self):
        # Retenir un appel différent sur chacune des deux dernières semaines.
        p, avant, _ = taux.periodes("semaine")
        retard = {("get_stats", str(p[0])), ("get_script_stats", str(avant[0]))}
        libre = threading.Event()

        def lent(outil, args):
            if (outil, args["startDate"]) in retard:
                libre.wait(3)
                raise oc.Erreur("panne")
            return self.faux(outil, args)

        with patch.object(oc, "appeler", lent), self.assertLogs("scripts_taux"):
            try:
                for _ in range(150):
                    d = taux.lire("emma", {})
                    if not d["attente_scripts"] and not any(c["attente"] for c in d["semaines"][:-2]):
                        break
                    time.sleep(.01)
                self.assertTrue(d["en_cours"])
                self.assertEqual(len(self.appels), 14)
                for c in [d["periode"], d["precedente"], *d["semaines"][-2:]]:
                    self.assertTrue(c["attente"])
                    self.assertIsNone(c["bilan"])
            finally:
                libre.set()
            d = self.fin()
        for c in [d["periode"], d["precedente"], *d["semaines"][-2:]]:
            self.assertFalse(c["attente"])
            self.assertIsNone(c["bilan"])
        self.assertIsNone(d["evolution"])
        self.assertEqual(d["scripts"]["a"]["achats"], 3)


class Route(_Lecture):
    def setUp(self):
        import flask

        super().setUp()
        app = flask.Flask(__name__)
        site.register(app, {"is_auth": lambda: self.auth, "is_admin": lambda: False,
                            "onglets": lambda: self.onglets, "proprietaire": lambda: False})
        self.c = app.test_client()
        self.url = "/scripts/taux?m=emma"

    def fin(self, suite=""):
        for _ in range(150):
            r = self.c.get(self.url + suite)
            self.assertEqual(r.status_code, 200)
            d = r.get_json()
            if not d["en_cours"]:
                return d
            time.sleep(.01)
        self.fail("la lecture ne finit pas")

    def test_droits(self):
        self.auth = False
        self.assertEqual(self.c.get(self.url).status_code, 401)
        self.auth, self.onglets = True, []
        self.assertEqual(self.c.get(self.url).status_code, 403)
        self.onglets, self.ferme = ["scripts"], True
        for chemin in (self.url, "/scripts/etat?m=emma"):
            r = self.c.get(chemin)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.get_json()["erreur"], "verrou")
        self.assertEqual(self.c.post(self.url).status_code, 405)
        self.assertFalse(self.appels)
        self.ferme = False
        self.assertEqual(self.fin()["objectif"], 15)
        self.ferme = True
        self.assertEqual(self.c.get(self.url).status_code, 403)

    def test_dates_refusees(self):
        for suite in ("&periode=inconnue", "&periode=dates", "&periode=dates&debut=2024-01-01&fin=2025-01-01"):
            self.assertEqual(self.c.get(self.url + suite).status_code, 400)
        self.assertFalse(self.appels)

    def test_lecture(self):
        d = self.fin()
        self.assertEqual([l["cle"] for l in d["blocages"]["priorites"]], ["a"])
        self.assertEqual(d["scripts"], {"a": {"offres": 14, "achats": 0, "taux": 0}})
        self.assertEqual(d["periode"]["bilan"]["taux"], 100 / 29)
        self.assertEqual(d["evolution"], 0)
        self.assertEqual(len(d["semaines"]), 8)
        self.assertEqual(len(self.appels), 9)
        for outil, a, ident in self.appels:
            self.assertNotEqual(ident, self.ici)
            self.assertIn(outil, ("get_stats", "get_script_stats"))
            self.assertEqual(set(a), {"creatorIds", "platform", "startDate", "endDate", "timezone"})
            self.assertEqual((a["creatorIds"], a["platform"], a["timezone"]), (["oc1"], "mym", "Europe/Paris"))
        self.assertIn("no-store", self.c.get(self.url).headers["Cache-Control"])

    def test_cache_etat_et_numero_onlychat(self):
        s = self.fiche["scripts"]["a"]
        s["actif"] = False
        self.assertFalse(any(self.fin()["blocages"].values()))
        s["actif"] = True
        ligne, = self.fin()["blocages"]["priorites"]
        self.assertFalse(ligne["onlychat"])
        s["etapes"].insert(0, {"id": "nouvelle"})
        with self.assertLogs("scripts_taux") as journal:
            ligne, = self.fin()["blocages"]["priorites"]
        self.assertTrue(ligne["onlychat"])
        self.assertEqual(ligne["numero"], 1)
        self.assertIn("numéros OnlyChat", str(journal.output))
        self.assertEqual(len(self.appels), 9)

    def test_periode_sans_envoi(self):
        self.assertTrue(self.fin()["blocages"]["priorites"])
        self.scripts = []
        with self.assertLogs("scripts_taux"):
            d = self.fin("&periode=derniere")
        self.assertEqual(d["blocages"]["attendre"], [{"cle": "a", "code": "jamais"}])
        self.assertEqual(len(self.appels), 10)

    def test_etapes_incompletes(self):
        self.scripts[0]["steps"] = [{"price": 0, "order": 0}, *mesures((500, 10, 0))]
        with self.assertLogs("scripts_taux"):
            d = self.fin()
        self.assertEqual(d["scripts"]["a"]["offres"], 10)
        self.assertEqual(d["blocages"]["inconnus"], [{"cle": "a"}])
        self.assertFalse(d["blocages"]["attendre"])

    def test_separation_etat(self):
        import marche
        import models_vault

        model = {"cle": "emma", "livraisons": "emma", "nom": "Emma",
                 "comptes": [{"plateforme": "mym", "pseudo": "Em", "mypuls": 0}]}
        connus = [{"id": "oc1", "plateforme": "mym", "nom": "Em"}]
        self.remplacer(site, "_CACHE", {"createurs": (time.time(), connus)})
        self.remplacer(site, "models", _MODELS)
        self.remplacer(models_vault, "toutes", lambda: [model])
        self.remplacer(marche, "de", lambda cle: "fr")
        self.remplacer(site, "photo", lambda cle: None)
        self.remplacer(site, "lire", lambda cle: {"scripts": {}, "paires": {}, "medias": {}, "dossiers": [], "lu": 0})
        self.remplacer(oc, "createurs", lambda: self.fail("lecture supplémentaire"))
        d = self.c.get("/scripts/etat?m=emma").get_json()
        self.assertTrue(d["ok"] and d["models"][0]["relie"])
        self.assertFalse(self.appels)
        self.assertNotIn("taux", d)
        self.assertEqual(self.fin()["periode"]["bilan"]["offres"], 29)
        self.assertTrue(all(a["creatorIds"] == ["oc1"] for _, a, _ in self.appels))

    def test_semaine_sans_offre(self):
        self.reponse = {"aiOffersSent": 0, "aiOffersPaid": 0, "unlockRatio": 0}
        d = self.fin()
        self.assertIsNone(d["evolution"])
        self.assertIsNone(d["periode"]["bilan"]["taux"])
        self.assertTrue(all(c["bilan"]["taux"] is None for c in d["semaines"]))

    def test_cache_et_plateforme(self):
        self.fin()
        self.fin()
        self.assertEqual(len(self.appels), 9)
        self.fin("&periode=derniere")
        self.assertEqual(len(self.appels), 10)
        self.model["plateforme"] = "onlyfans"
        self.reponse = {"unlockRatio": 0.222, "aiSalesCount": 12}
        self.scripts = [{"canonicalScriptId": "s", "steps": mesures((9.86, 18, 3))}]
        d = self.fin()
        self.assertIsNone(d["objectif"])
        self.assertEqual(d["periode"]["bilan"], {"offres": 18, "achats": 4, "taux": 22.2})
        self.assertEqual(len(self.appels), 26)
        with taux._VERROU:
            for k, (t, v) in taux._CACHE.items():
                taux._CACHE[k] = t - 601, v
        self.fin()
        self.assertEqual(len(self.appels), 42)

    def test_non_reliee(self):
        self.model["oc"] = ""
        self.assertFalse(self.fin()["scripts"])
        self.assertFalse(self.appels)

    def test_panne(self):
        def panne(*args):
            raise oc.Erreur("détail confidentiel")
        with patch.object(oc, "appeler", panne), self.assertLogs("scripts_taux") as journal:
            d = self.fin()
        self.assertNotIn("confidentiel", str(d) + str(journal.output))
        self.assertIsNone(d["blocages"])
        self.assertFalse(d["attente_scripts"])
        self.assertIsNone(d["periode"]["bilan"])
        self.assertIsNone(d["evolution"])
        self.assertFalse(d["scripts"])
        self.assertTrue(all(c["bilan"] is None for c in d["semaines"]))

    def test_compteur_manquant(self):
        del self.reponse["aiOffersPaid"]
        with self.assertLogs("scripts_taux") as journal:
            d = self.fin()
        self.assertIn("aiOffersPaid", str(journal.output))
        self.assertIsNone(d["periode"]["bilan"])
        self.assertEqual(d["scripts"]["a"]["taux"], 0)

    def test_appel_lent_sans_verrou(self):
        entre, libre = threading.Event(), threading.Event()

        def lent(*args):
            entre.set()
            libre.wait(3)
            return self.faux(*args)

        with patch.object(oc, "appeler", lent):
            try:
                d = self.c.get(self.url).get_json()
                self.assertTrue(d["en_cours"] and d["attente_scripts"])
                self.assertIsNone(d["blocages"])
                self.assertTrue(entre.wait(1))
                self.assertFalse(taux._VERROU.locked())
                self.assertTrue(self.c.get(self.url).get_json()["en_cours"])
                self.assertFalse(self.appels)
            finally:
                libre.set()
            self.fin()
        self.assertEqual(len(self.appels), 9)

    def test_points_et_dates(self):
        def mesures(outil, args):
            if outil == "get_stats" and args["startDate"] == "2026-02-01":
                return {"aiOffersPaid": 3, "aiOffersSent": 20, "unlockRatio": .15}
            return self.faux(outil, args)
        with patch.object(oc, "appeler", mesures):
            d = self.fin("&periode=dates&debut=2026-02-01&fin=2026-02-03")
        self.assertAlmostEqual(d["evolution"], 15 - 100 / 29)
        self.assertEqual(d["precedente"]["debut"], "2026-01-29")
        self.assertEqual(d["precedente"]["fin"], "2026-01-31")

    def test_rendu(self):
        # Exécuter le vrai fichier avec un écran en mémoire : ni navigateur,
        # ni requête. Une semaine vide entre deux mesures coupe les deux traits.
        self.scripts[0]["steps"] = mesures((0, 27, 0), (0, 20, 0), (500, 14, 0), (600, 10, 4), (600, 3, 0))
        self.fiche["scripts"]["a"]["etapes"] = [{"id": str(i)} for i in range(5)]
        d = self.fin()
        d["semaines"][3]["bilan"] = taux._bilan(0, 0)
        d["semaines"][6]["bilan"] = None
        d["scripts"]["ok"] = taux._bilan(20, 3)
        d["scripts"]["peu"] = taux._bilan(9, 3)
        for langue in ("fr", "en"):
            with self.subTest(langue=langue):
                html = site.rendu_html(langue)
                self.assertIn('data-langue="' + langue + '"', html)
                self.assertIn(".sco .tx-axe svg", html)
                self.assertIn("body.light .sco", html)
                self.assertIn("@container(max-width:620px)", html)
                self.assertIn(".sco .tx-ligne .bt", html)
                node = subprocess.run(["node", "-e", _RENDU, langue], input=json.dumps(d), text=True,
                                      capture_output=True, cwd=site.BOT_DIR, timeout=10)
                self.assertEqual(node.returncode, 0, node.stderr)
                self.assertEqual(node.stdout.strip(), "OK")


_RENDU = r"""
const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const langue = process.argv[1], fr = langue === 'fr', d = JSON.parse(fs.readFileSync(0,'utf8'));
const model = {cle:'emma', nom:'Emma', relie:true, onlychat:true, plateforme:'mym'};
const etat = {ok:true, model:'emma', models:[model], cle:true, synchro:{}, dossiers:[],
  scripts:['a','ok','peu','local'].map(cle=>({cle, nom:'<Lit> '+cle, actif:true, marque:true, oc_id:cle==='local'?'':cle, etapes:[]}))};
const table = {}, cartes = {}, cases = Object.keys(d.scripts).map(taux=>({dataset:{taux}}));
const root = {dataset:{langue}, addEventListener:(n,f)=>{if(n==='click')root.clic=f;},
  querySelector:s=>s==='.sco-c'?table:s==='[data-bilans]'?cartes:null,
  querySelectorAll:s=>s==='[data-taux]'?cases:[]};
const appels = [];
const fetch = async url=>{
  appels.push(url);
  if(url.startsWith('/scripts/etat?'))return {json:()=>etat};
  if(url.endsWith('periode=derniere'))return {json:()=>({...d, objectif:null, blocages:{priorites:[],marche:[],attendre:[],inconnus:[]}})};
  if(url.endsWith('periode=mois'))throw Error();
  return {json:()=>d};
};
const document = {getElementById:()=>root, contains:()=>true, addEventListener:()=>{}};
const window = {scrollTo:()=>{},addEventListener:()=>{}};
vm.runInNewContext(fs.readFileSync('scripts_app.js','utf8'), {window, document, fetch, setTimeout:()=>0, clearTimeout:()=>{}});
function clic(k,a='periode'){root.clic({target:{closest:s=>s==='[data-a]'?{dataset:{a,k}}:null}});}
const apres = ()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  await apres();
  assert.equal(appels.length,2);
  assert(appels[0].startsWith('/scripts/etat?'));
  assert.equal(appels[1],'/scripts/taux?m=emma&periode=semaine');
  assert(table.innerHTML.includes(fr?'chatteurs':'chatters'));
  assert(table.innerHTML.includes(fr?'Taux d’achat':'Purchase rate'));
  const titre = fr?'Où les fans bloquent':'Where fans drop off', rien = fr?'Aucun blocage':'No issues detected';
  assert(table.innerHTML.indexOf('tx-graphe') < table.innerHTML.indexOf(titre));
  assert(table.innerHTML.indexOf(titre) < table.innerHTML.indexOf('data-filtre'));
  assert(table.innerHTML.includes(fr?'Lecture en cours…':'Loading…'));
  assert(!table.innerHTML.includes('data-taux="local"'));
  assert(cartes.innerHTML.includes(fr?'1 achat sur 29 offres':'1 purchase out of 29 offers'));
  assert(cartes.innerHTML.includes(fr?'3,4 %':'3.4%'));
  assert(cartes.innerHTML.includes(fr?'Aucune offre':'No offers'));
  assert(cartes.innerHTML.includes(fr?'Pas de chiffre':'No data'));
  assert(cartes.innerHTML.includes('tx-cible'));
  assert.equal((cartes.innerHTML.match(/class="tx-point"/g)||[]).length,6);
  assert.equal((cartes.innerHTML.match(/<line /g)||[]).length,3);
  assert(cases[0].innerHTML.includes('tx-bas') && cases[0].innerHTML.includes(fr?'4 achats sur 27':'4 purchases out of 27'));
  assert(cases[1].innerHTML.includes('tx-haut'));
  assert(!/tx-haut|tx-bas/.test(cases[2].innerHTML));
  const zone = cartes.innerHTML.split(titre)[1];
  assert(zone.includes(fr?'0 achat sur 14 envois':'0 purchases out of 14 messages sent'));
  assert(zone.includes(fr?'Étape 3 · 1er envoi payant':'Step 3 · First paid message'));
  assert(zone.includes(fr?'Refaire le message':'Rewrite the message'));
  assert(zone.includes(fr?'13 sur 27 n’y arrivent pas':'13 out of 27 drop off'));
  assert(zone.includes('27 → 20 → 14') && zone.includes('&lt;Lit&gt; a'));
  assert(zone.includes(fr?'Pas assez d’envois pour juger':'Too few messages sent to judge'));
  assert(zone.includes(fr?'Ça marche':'What’s working'));
  assert(zone.includes(fr?'après 2 semaines':'after 2 weeks'));
  assert(!zone.includes(rien) && !zone.includes('fans') && !zone.includes('undefined'));
  assert.equal(zone.split(fr?'Voir le script':'View script').length-1,4);
  assert.equal(zone.split('data-a="lire" data-k="a"').length-1,4);
  clic('blocages','pli');
  assert(table.innerHTML.includes('data-k="blocages" aria-expanded="false"'));
  assert(!table.innerHTML.includes('tx-conseil'));
  etat.admin = true;
  d.blocages.priorites[0].onlychat = true;
  clic('blocages','pli');
  const admin = table.innerHTML.split(titre)[1].split('data-filtre')[0];
  assert(admin.includes(fr?'Étape 3 sur OnlyChat':'Step 3 on OnlyChat'));
  assert.equal(admin.split('data-a="ouvrir" data-k="a"').length-1,4);
  assert.equal(appels.length,2);
  clic('blocages','pli');
  clic('derniere'); await apres();
  assert(cartes.innerHTML.includes('data-k="blocages" aria-expanded="false"'));
  clic('blocages','pli');
  assert(table.innerHTML.includes(rien));
  assert(!/tx-cible|Target|Objectif/.test(cartes.innerHTML));
  assert(!/tx-haut|tx-bas/.test(cases[0].innerHTML));
  clic('mois'); await apres();
  assert(!cartes.innerHTML.includes(rien));
  assert(cartes.innerHTML.split(titre)[1].includes(fr?'Pas de chiffre':'No data'));
  assert(cartes.innerHTML.includes(fr?'Pas de chiffre':'No data'));
  assert(!cartes.innerHTML.includes('%') && !cases[0].innerHTML.includes('%'));
  console.log('OK');
})();
"""

if __name__ == "__main__":
    unittest.main()
