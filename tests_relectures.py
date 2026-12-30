# -*- coding: utf-8 -*-
"""Les relectures inutiles (panne du 30/12/2026) : une fiche de lien ne relit
plus tout data/liens_va.json, et un verrou deja cree ne passe plus par le
verrou commun."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import liens_va
import safe_json


class Relectures(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.f = Path(self.d.name) / "liens_va.json"
        self.p = mock.patch.object(liens_va, "ETAT_FICHIER", self.f)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def poser(self, numero):
        safe_json.write(self.f, {"liens": {"g:u": {"numero": numero, "variante": {"essais": 1}}}})

    def test_une_seule_lecture_pour_cent_fiches(self):
        self.poser(7)
        with mock.patch.object(safe_json, "load", wraps=safe_json.load) as lu:
            for _ in range(100):
                self.assertEqual(liens_va.lien_de("g", "u")["numero"], 7)
        self.assertEqual(lu.call_count, 1)

    def test_une_ecriture_se_voit_tout_de_suite(self):
        self.poser(7)
        self.assertEqual(liens_va.lien_de("g", "u")["numero"], 7)
        self.poser(8)
        self.assertEqual(liens_va.lien_de("g", "u")["numero"], 8)

    def test_modifier_la_fiche_rendue_ne_touche_pas_la_memoire(self):
        self.poser(7)
        f = liens_va.lien_de("g", "u")
        f["numero"] = 99
        f["variante"]["essais"] = 99
        self.assertEqual(liens_va.lien_de("g", "u"), {"numero": 7, "variante": {"essais": 1}})
        self.assertEqual(json.loads(self.f.read_text(encoding="utf-8"))["liens"]["g:u"]["numero"], 7)

    def test_absents(self):
        self.assertEqual(liens_va.lien_de("g", "u"), {})
        self.poser(7)
        self.assertEqual(liens_va.lien_de("g", "autre"), {})

    def test_verrou_connu_sans_le_verrou_commun(self):
        lk = safe_json._lock_for(self.f)
        rendu = []
        with safe_json._LOCKS_GUARD:            # tenu par un autre fil
            t = threading.Thread(target=lambda: rendu.append(safe_json._lock_for(self.f)))
            t.start()
            t.join(2)
        self.assertEqual(rendu, [lk])

    def test_un_seul_verrou_par_fichier(self):
        vus, depart = [], threading.Barrier(16)

        def un():
            depart.wait()
            vus.append(safe_json._lock_for(self.f))
        fils = [threading.Thread(target=un) for _ in range(16)]
        [t.start() for t in fils]
        [t.join() for t in fils]
        self.assertEqual(len({id(v) for v in vus}), 1)

    def test_un_etat_remplace_reste_la_source(self):
        self.poser(7)
        with mock.patch.object(liens_va, "_etat", lambda: {"liens": {"g:u": {"numero": 3}}}):
            self.assertEqual(liens_va.lien_de("g", "u"), {"numero": 3})


class EcrituresUtiles(unittest.TestCase):
    def setUp(self):
        import suspensions_discord
        self.d = tempfile.TemporaryDirectory()
        self.f = Path(self.d.name) / "membres.json"
        self.sj = suspensions_discord._EcrituresUtiles(safe_json)

    def tearDown(self):
        self.d.cleanup()

    def test_rien_de_change_rien_d_ecrit(self):
        self.assertTrue(self.sj.write(self.f, {"g": {"members": {"1": {"roles": ["a"]}}}}))
        avant = self.f.stat().st_mtime_ns, self.f.stat().st_ino
        for _ in range(5):
            d = self.sj.load(self.f, default={})
            self.assertTrue(self.sj.write(self.f, d))
        self.assertEqual((self.f.stat().st_mtime_ns, self.f.stat().st_ino), avant)

    def test_un_changement_profond_est_ecrit(self):
        self.sj.write(self.f, {"g": {"members": {"1": {"roles": ["a"]}}}})
        self.sj.write(self.f, self.sj.load(self.f))         # la memoire est chaude
        d = self.sj.load(self.f)
        d["g"]["members"]["1"]["roles"].append("b")
        self.assertTrue(self.sj.write(self.f, d))
        self.assertEqual(json.loads(self.f.read_text(encoding="utf-8")), d)
        d["g"]["members"].pop("1")                          # le MEME objet, remodifie
        self.assertTrue(self.sj.write(self.f, d))
        self.assertEqual(json.loads(self.f.read_text(encoding="utf-8")), {"g": {"members": {}}})

    def test_l_echec_d_ecriture_se_voit(self):
        with mock.patch.object(safe_json, "write", return_value=False):
            self.assertFalse(self.sj.write(self.f, {"a": 1}))

    def test_branche_une_seule_fois(self):
        import sys
        import types
        import suspensions_discord
        me = types.ModuleType("membres_evenements")
        me.__spec__ = __import__("importlib.machinery").machinery.ModuleSpec("membres_evenements", None)
        me.safe_json, me.api = safe_json, lambda *a, **k: (200, {})
        with mock.patch.dict(sys.modules, {"membres_evenements": me}):
            self.assertTrue(suspensions_discord.brancher())
            un = me.safe_json
            self.assertTrue(suspensions_discord.brancher())
        self.assertIs(me.safe_json, un)
        self.assertIsInstance(un, suspensions_discord._EcrituresUtiles)


if __name__ == "__main__":
    unittest.main()
