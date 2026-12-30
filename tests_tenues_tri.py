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


if __name__=="__main__":
    unittest.main()
