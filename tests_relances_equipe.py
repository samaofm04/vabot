# -*- coding: utf-8 -*-
"""Les messages programmes par l'equipe, lus dans l'historique Mass DM (faux MyPuls).

    python tests_relances_equipe.py
"""
import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import requests
from flask import Flask

import relances_equipe as eq
import relances_semaine as sem
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
rs.FICHIER, sem.FICHIER = T / "r.json", T / "s.json"
eq.PAUSE_S = 0


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


NOW = datetime.now(sem.PARIS)


def j(d, s=""):
    return d.strftime("%d/%m/%Y %H:%M" + s)


def rang(e):
    """Une ligne de l'historique, comme MyPuls l'ecrit (24/12/2026)."""
    liv = f'<span class="fw-semibold text-success">{e["servis"]}</span>' if e["servis"] else '<span class="text-muted">—</span>'
    lien = f'<a href="/c/x/message/batch/{e["lot"]}" class="btn">Analyser </a>' if e.get("bouton", True) else ""
    return f'''<tr> <td class="ps-4"> <span class="fw-medium text-body d-block">{j(e["cree"])}</span> <small> par Skurt </small> </td>
 <td> <a href="/c/x/message/trace/{e["mid"]}" title="Relance "> Relance </a> </td> <td class="text-center"> <span class="fw-semibold">17474</span></td>
 <td class="text-center"> {liv} </td> <td>{lien}</td> </tr>'''


def fiche(e):
    def c(a, b):
        return f'<div class="d-flex"> <span class="text-muted small fw-semibold">{a}</span> <span class="text-end fw-medium ms-3">{b}</span> </div>'
    return ('<p class="mb-2"> <strong>Contenu:</strong> <br> <span class="text-muted"> J&#039;ai envie <b>de</b> toi </span> </p>'
            + c("Lancé par", "Skurt") + c("Date création", j(e["cree"], ":07")) + c("Groupes exclus", e.get("exclus", "Aucun"))
            + (c("Programmé", j(e["le"])) if e.get("le") else ""))


class Rep:
    def __init__(self, code, corps):
        self.status_code, self.text = code, corps if isinstance(corps, str) else json.dumps(corps)

    def json(self):
        return json.loads(self.text)


class Faux:
    def __init__(self):
        self.E, self.lus, self.panne, self.casse = [], [], None, set()

    def get(self, url, **k):
        assert k["allow_redirects"] is False
        quoi = url.split("/message/")[1]
        self.lus.append(quoi)
        if self.panne and self.panne[0] in quoi:
            if isinstance(self.panne[1], Exception):
                raise self.panne[1]
            return self.panne[1]
        if quoi.startswith("api/recent-sends?offset="):
            n = int(quoi.split("=")[1])
            return Rep(200, {"html": "".join(map(rang, self.E[n:n + 10])), "has_more": n + 10 < len(self.E), "next_offset": n + 10})
        e = next((e for e in self.E if quoi in (f"batch/{e['lot']}", f"trace/{e['mid']}")), None)
        if not e:
            return Rep(404, "")
        return Rep(200, f'<a href="/c/x/message/batch/{e["lot"]}">Analyser</a>' if quoi[0] == "t" else "autre page" if e["lot"] in self.casse else fiche(e))

    def post(self, *a, **k):
        raise AssertionError("lecture seule")


F = Faux()
MCP = {"campaigns": []}
app = Flask(__name__)
rs.register(app, {"is_auth": lambda: True, "is_admin": lambda: True, "cle": lambda: "x", "comptes_mym": lambda: [], "mypuls": lambda o, a: MCP,
                  "is_proprio": lambda: True, "session_mypuls": (lambda: F, lambda s: None)})
c = app.test_client()


def api(m="lola-mym", neuf=True):
    if neuf and m in eq._etat:
        eq._etat[m]["t"] = 0
    F.lus.clear()
    return c.post(f"/push-planning/api/{m}/equipe", json={}).get_json()


F.E = [{"lot": 1000 - i, "mid": 5000 - i, "cree": NOW - timedelta(hours=3 * i), "servis": 17365} for i in range(35)]
F.E[2] = {**F.E[2], "servis": 0, "le": NOW + timedelta(hours=2)}
F.E[24] = {**F.E[24], "servis": 0, "le": NOW + timedelta(days=3), "exclus": "Mineur"}
F.E[5] = {**F.E[5], "servis": 0}                                    # part en ce moment, ou n'a servi personne
MCP["campaigns"] = [{"message_id": i, "content": "coucou"} for i in range(24)] + [{"message_id": 99, "content": "va voir ma copine @lili.x"}]
r = api()
P = r["programmes"]
ok([x["le"][:16] for x in P] == [F.E[i]["le"].isoformat()[:16] for i in (2, 24)], "deux programmes, dans l'ordre, a la bonne heure")
ok(P[0]["texte"] == "J'ai envie de toi" and P[0]["par"] == "Skurt" and P[0]["exclus"] == "" and P[1]["exclus"] == "Mineur", "texte, auteur, groupes exclus")
ok(r["habitude"] == 8, "habitude : 24 relances en trois jours, le SFS ne compte pas")
ok(sum(x.startswith("api") for x in F.lus) == 4, "premiere fois : tout l'historique")
ok(api(neuf=False)["programmes"] == P and not F.lus, "garde deux minutes")
r = api()
ok(len(r["programmes"]) == 2 and "api/recent-sends?offset=30" not in F.lus, "ensuite : seulement le neuf, et le programme lointain reste")
F.E[24]["le"] = NOW - timedelta(minutes=5)
ok(len(api()["programmes"]) == 1, "parti : il sort")
F.E.pop(2)
ok(api()["programmes"] == [], "retire de MyPuls : il sort")

F.E.insert(0, {"lot": 2000, "mid": 7000, "cree": NOW, "servis": 0, "le": NOW + timedelta(hours=1), "bouton": False})
ok(len(api()["programmes"]) == 1 and "trace/7000" in F.lus, "sans bouton Analyser : retrouve par le message")
sem._retenir("lola-mym", 7000)
ok(api()["programmes"] == [], "les notres ne sont pas ceux de l'equipe")
MCP["campaigns"][0]["message_id"] = 7000
MCP["campaigns"][1]["message_id"] = 7000
ok(api()["habitude"] == 7, "ni dans l'habitude")
F.casse.add(2000)
ok(api()["illisibles"] == 1, "page inconnue : comptee et dite")
F.casse.clear()

eq._etat.clear()
F.panne = ("offset=20", requests.ConnectionError())
ok("ne répond pas" in api()["erreur"], "panne au milieu : dite")
F.panne = None
F.E[27] = {**F.E[27], "servis": 0, "le": NOW + timedelta(days=1)}
ok(len(api()["programmes"]) == 1, "apres une panne, tout l'historique est relu")
F.panne = ("offset=0", Rep(302, ""))
ok("extension Cookies" in api()["erreur"], "session refusee : dite")
F.panne = ("offset=0", Rep(200, "<html>"))
ok("changé" in api()["erreur"], "page inconnue : dite")
F.panne = None
ok(api("lola-of") == {"ok": True, "programmes": [], "habitude": 0, "illisibles": 0} and not F.lus, "OnlyFans : rien a lire")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
