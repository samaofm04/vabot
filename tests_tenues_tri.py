"""Contrôle local hors réseau avec un registre fictif et un dossier de données temporaire."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from flask import Flask
import numpy as np
import safe_json
import tenues_site as ts
import tenues_tri as tri


def source(n, t):
    return {"nom": f"{t} - Push {n:02d}.jpg", "tenue":t, "cat":"Push", "md5":str(n), "copie":str(n)}


class TestTri(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.photos = {str(n):source(n, "Blanc 1" if n < 4 else "Blanc 2") for n in range(1,6)}
        self.photos["6"] = source(6,"Autre")
        self.profil = "emma"
        safe_json.write(d/"reg", {"emma":{"sources": self.photos}})
        (d/"modele").touch()
        for obj, nom, v in [(tri, "REGISTRE", d/"reg"), (tri, "ETAT", d/"etat"),
                            (tri, "RESEAU", d/"modele"), (tri, "_FIL", Mock()),
                            (ts, "models_montrees", lambda:["emma", "lola"])]:
            p = patch.object(obj,nom,v)
            p.start()
            self.addCleanup(p.stop)
        self.auth = self.admin = True
        app = Flask(__name__)
        app.secret_key = "test"
        ts.register(app, {"is_auth":lambda:self.auth,"is_admin":lambda:self.admin, "onglets":lambda:None})
        self.c = app.test_client()
        self.headers = {"X-Tenues-Tri":"1"}

    def test_acces(self):
        data = {"action":"analyser","model":"emma"}
        self.assertEqual(self.c.post("/tenues/tri", json=data).status_code,403)
        self.assertEqual(self.c.post("/tenues/tri",json=data,headers={**self.headers,"Sec-Fetch-Site":"cross-site"}).status_code,403)
        self.assertEqual(self.c.post("/tenues/tri",json={**data,"model":"inconnue"},headers=self.headers).status_code,404)
        self.assertEqual(self.c.post("/tenues/tri",json={**data,"model":"lola"},headers=self.headers).json["erreur"],"vide")
        self.assertEqual(self.c.post("/tenues/tri", json=data, headers=self.headers).json["statut"],"file")
        self.assertEqual(self.c.get("/tenues/tri?model=lola").json["statut"],"pret")
        for self.auth,self.admin,code in [(True,False,403),(False,False,401)]:
            self.assertEqual(self.c.get("/tenues/tri?model=emma").status_code,code)
            self.assertEqual(self.c.post("/tenues/tri",json=data,headers=self.headers).status_code,code)

    def test_proteger_manuel(self):
        proposition = {"id":"1","nom":self.photos["1"]["nom"],"de":"Blanc 1","vers":"Blanc 2","exemple":"5"}
        safe_json.write(tri.ETAT, {"emma":{"resultat":{"propositions":[proposition]}}})
        self.photos["1"]["main"] = True
        safe_json.write(tri.REGISTRE, {"emma":{"sources":self.photos}})
        r = self.c.post("/tenues/deplacer",json={"model":"emma","photos":["1"],"vers":"Blanc 2","tri":True})
        self.assertEqual(r.status_code,409)

    def test_planning(self):
        cfg = {"actif":True,"jour":0,"heure":"08:00"}
        for date in (datetime(2027,3,22,8,tzinfo=tri.PARIS), datetime(2027,10,18,8,tzinfo=tri.PARIS)):
            dt = datetime.fromtimestamp(tri._prochaine(cfg,date.timestamp()),tri.PARIS)
            self.assertEqual((dt.weekday(),dt.hour,dt.minute,(dt.date()-date.date()).days),(0,8,0,7))
        def post(**args):
            return self.c.post("/tenues/tri",json={"model":"emma","action":"planning","planning":{**cfg,**args}},headers=self.headers)
        for args in ({"jour":7},{"jour":True},{"heure":"24:00"},{"actif":"true"}):
            self.assertEqual(post(**args).status_code,400)
        self.assertTrue(post().json["prochaine"])
        self.assertFalse(tri.etat("lola")["planning"]["actif"])
        self.assertIsNone(post(actif=False).json["prochaine"])

    def test_planifie_et_manuel(self):
        cfg = {"actif":True,"jour":0,"heure":"08:00"}
        tri.regler("emma",cfg)
        prochain = tri.etat("emma")["prochaine"]
        with patch("time.time",return_value=prochain+1), patch("tenues_tri.subprocess.run") as run:
            run.return_value.stdout = json.dumps({"empreinte":tri._signature(self.photos)})
            self.assertTrue(tri._tour())
            self.assertFalse(tri._tour())
            self.assertEqual(run.call_count,1)
            self.assertGreater(tri.etat("emma")["prochaine"],prochain)
            tri.demander("emma")
            tri.demander("emma")
            self.assertTrue(tri._tour())
            self.assertFalse(tri._tour())
            self.assertEqual(run.call_count,2)
            self.assertFalse(self.c.get("/tenues/tri?model=emma").json["perime"])

    def test_suggestions_sans_ecriture(self):
        self.photos["4"]["main"]=True
        self.photos["7"]=source(7,"Sans tenue")
        self.photos["8"]=source(8,"Blanc 1")
        self.photos["9"]=source(9,"Bleu 1")
        self.photos["9"]["md5"]="8"
        self.photos["10"]=source(10,"Noir 1")
        avant = json.dumps(self.photos)
        vect = {str(i):np.array([1.,0.]) for i in range(1,9)}
        vect["5"]=np.array([0.,1.])
        with patch.object(tri,"_vecteurs",return_value=vect):
            rapport = tri.comparer(self.photos)
        self.assertEqual(avant,json.dumps(self.photos))
        par_id = {p["id"]:p for p in rapport["propositions"]}
        self.assertNotIn("4",par_id)
        self.assertNotIn("7",par_id)
        self.assertEqual(par_id["6"]["vers"],"Blanc 1")
        self.assertEqual(len(rapport["conflits"]),1)
        self.assertEqual(len(rapport["manquantes"]),1)


    def test_plage(self):
        for i,p in self.photos.items():
            p["recu"] = "2026-12-0" + i
        safe_json.write(tri.REGISTRE, {"emma":{"sources":self.photos}})

        def post(**args):
            return self.c.post("/tenues/tri", json={"model":"emma","action":"analyser",**args},
                               headers=self.headers)
        for args in ({"debut":"2026-12-01"}, {"debut":"2026-12-02","fin":"2026-12-01"},
                     {"debut":"2026-12-02","fin":"2026-12-32"}, {"debut":2,"fin":True}):
            self.assertEqual(post(**args).json["erreur"], "dates")
        self.assertEqual(post(debut="2027-01-01",fin="2027-01-02").json["erreur"],"vide")
        r=post(debut="2026-12-02",fin="2026-12-04")
        self.assertEqual(r.json["plage"], ["2026-12-02","2026-12-04"])
        self.assertEqual(list(tri._selection(self.photos,r.json["plage"])),["2","3","4"])
        self.assertEqual(post().status_code,409)
        self.assertEqual(post(debut="2026-12-02",fin="2026-12-04").status_code,200)

    def test_ordre_et_retour(self):
        plan = [{"ids":["3","2","1"], "cat":"Push", "tenue":"Blanc 1"}]
        def undo():
            return self.c.post("/tenues/tri",json={"model":"emma","action":"annuler"},headers=self.headers)
        with patch("tenues_tri.subprocess.run") as run, patch.object(ts.td,"_lire_registre",return_value={"emma":{"sources":self.photos}}):
            run.return_value.stdout = json.dumps({"empreinte":tri._signature(self.photos),"ordres":plan})
            avant = tri.REGISTRE.read_bytes()
            for _ in range(2):
                tri.demander("emma")
                self.assertEqual(undo().status_code,409)
                self.assertTrue(tri._tour())
                r = self.c.get("/tenues/tri?model=emma&ordre=1").json
                self.assertTrue(r["annulable"])
                self.assertEqual(r["ordre"]["Push"][:3],["3","2","1"])
                self.assertFalse(tri.ordres("lola"))
            self.assertTrue(undo().json["annule"])
            self.assertEqual(undo().status_code,409)
            self.assertEqual([p["id"] for p in ts.photos("emma")["Push"]][:3],["1","2","3"])
            self.assertEqual(avant,tri.REGISTRE.read_bytes())

    def test_tri_partial(self):
        import tenues_visuel as vis
        from itertools import combinations
        photos={str(n):source(n,"Noir 6") for n in range(1,10)}
        photos["6"]["nom"]="Noir 6 - Push 06.mp4"
        photos["9"]["rang"]=0
        cats=ts.classement(photos)
        orig=cats["Push"]
        self.assertEqual([p["id"] for p in orig],list("912345678"))
        vals = dict(zip(combinations("1245",2),(.039,.157,.246,.147,.253,.271)))
        def mesure(i,j):
            val=vals[i,j]
            return .95, .04, .01, 150, (val-.4*.05-.15*.04-.20*.01-.10/11)/.15
        plan,bilan=vis.calculer(cats, [],set("1245"),mesure,lambda n:None)
        self.assertEqual(bilan["modifies"],1)
        self.assertEqual([p["id"] for p in vis.appliquer(orig,plan)],list("951324678"))
        self.assertEqual(vis.calculer(cats,plan,set("1245"),mesure,lambda n:None)[0],plan)
        self.assertEqual(vis.calculer(cats,plan,set("78"),mesure,lambda n:None)[0],plan)
        photos["5"]["rang"]=1
        manuel=vis.appliquer(ts.classement(photos)["Push"],plan)
        self.assertEqual([p["id"] for p in manuel][:2],["9","5"])

    def test_erreur_garde_ordre(self):
        ancien=[{"cat":"Push","tenue":"Blanc 1","ids":["3","1","2"]}]
        safe_json.write(tri.ETAT, {"emma":{"ordres":ancien}})
        tri.demander("emma")
        with patch("tenues_tri.subprocess.run") as run:
            run.return_value.stdout = json.dumps({"empreinte":"perime","ordres":[]})
            self.assertTrue(tri._tour())
            self.assertEqual(tri.etat("emma")["statut"],"erreur")
            self.assertEqual(tri.ordres("emma"),ancien)
    def test_cible_et_option(self):
        def post(**args):
            return self.c.post("/tenues/tri",json={"model":"emma","action":"analyser",**args},
                               headers=self.headers)
        cible={"tenue":"Blanc 1","titre":"Blanc 1","cats":["Push"]}
        for mauvaise in ({}, "Blanc 1", {"cats":[]}, {**cible,"cats":"Feed"}):
            self.assertEqual(post(cible=mauvaise).status_code,400)
        self.assertEqual(post(cible=cible,conserver="non").status_code,400)
        self.assertEqual(post(cible={**cible,"cats":["Feed"]}).json["erreur"],"vide")
        self.assertEqual(set(tri._lot(self.photos,self.photos,None,cible)),set("123"))
        d=post(cible=cible).json
        self.assertFalse(d["conserver"])
        self.assertEqual(d["cible"],cible)
        self.assertEqual(post(cible=cible,conserver=True).status_code,409)
        self.assertEqual(post().status_code,409)
        with patch("tenues_tri.subprocess.run") as run:
            run.return_value.stdout=json.dumps({"empreinte":tri._signature(self.photos)})
            tri._tour()
            env=run.call_args.kwargs["env"]
            self.assertEqual(json.loads(env["TRI_CIBLE"]),cible)
            self.assertEqual(env["TRI_CONSERVER"],"0")
            self.assertTrue(post(cible=cible,conserver=True).json["conserver"])
            tri._tour()
            self.assertEqual(run.call_args.kwargs["env"]["TRI_CONSERVER"],"1")

    def test_priorite_manuelle(self):
        import tenues_visuel as vis
        photos={str(n):dict(source(n,"Blanc 4" if n<4 else "Noir 6"),rang=n) for n in range(1,7)}
        base=ts.classement(photos)
        with patch.object(vis,"_classer",side_effect=lambda ids,mesure:ids[::-1]):
            plan,stats=vis.calculer(base,[],set("123"),None,lambda n:None)
        self.assertEqual(stats["modifies"],1)
        self.assertEqual([p["id"] for p in vis.appliquer(base["Push"],plan)],list("321456"))
        # Le glisser suivant gagne sur le résultat enregistré.
        photos["3"]["rang"]=0
        actuel=ts.classement(photos)
        self.assertEqual([p["id"] for p in vis.appliquer(actuel["Push"],plan)],list("312456"))
        self.assertEqual(vis.calculer(actuel,[],set(),None,lambda n:None)[0],[])
if __name__=="__main__":
    unittest.main()
