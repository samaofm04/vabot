# -*- coding: utf-8 -*-
"""Verifications de relances_mypuls avec un faux MyPuls, sans reseau.

python tests_relances_mypuls.py
"""
import json
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from flask import Flask

import relances_mypuls as rm
import relances_semaine as sem
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
rs.FICHIER, sem.FICHIER = T / "r.json", T / "s.json"
rm.PAUSE_S = rm.PAUSE_429_S = 0


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


GROUPES = [{"id": 5502, "name": "SPENDER"}, {"id": 2760, "name": "Non Masse DM"}, {"id": 7, "name": "\u00e9t\u00e9 \"x\" ]"}]


def page(groupes=GROUPES, plateforme="mym", dates="true"):
    """La forme exacte de la vraie page, relevee le 24/12/2026."""
    g = "".join(f'            {{ id: {x["id"]}, name: {json.dumps(x["name"])}, color: "#364574", size: null }},' for x in groupes)
    return f'''<script>window.MESSAGE_STUDIO = {{
        platform: "{plateforme}",
        locale: "fr",
        csrf: "csrf-token",
        urls: {{
            count: "\\/c\\/x\\/message\\/campaign\\/count",
        }},
                audiences: ["active","inactive","interested"],
        features: {{
            massDm: true,
                        schedule: {dates}
        }},
        templates: [{{"id":1,"title":"groups: [] csrf: \\"non\\" schedule: true"}}],
        groups: [{g}        ],
        t: {{
            "groups.include": "Limiter",
        }} }};</script>'''


class Rep:
    def __init__(self, code, corps):
        self.status_code, self.text = code, corps if isinstance(corps, str) else json.dumps(corps)

    def json(self):
        return json.loads(self.text)


class Faux:
    """Un MyPuls en memoire. `suite` : les prochaines reponses a l'envoi."""
    def __init__(self):
        self.page, self.recu, self.suite, self.n = Rep(200, page()), [], [], 900

    def get(self, url, **k):
        assert k["allow_redirects"] is False
        self.recu.append(("GET", url, None))
        return self.page

    def post(self, url, **k):
        quoi = url.rsplit("/", 1)[1]
        self.recu.append((quoi, url, k.get("json") or k.get("data")))
        if quoi == "count":
            return Rep(200, {"count": 100 - len(k["json"]["excluded_group_ids"])})
        if quoi == "create":
            self.n += 1
            return Rep(200, {"id": self.n})
        r = self.suite.pop(0) if self.suite else Rep(200, {"success": True})
        if isinstance(r, Exception):
            raise r
        return r

    def envois(self, quoi="send"):
        return [x[2] for x in self.recu if x[0] == quoi]


F = Faux()
app = Flask(__name__)
PROPRIO = [True]
rs.register(app, {"is_auth": lambda: True, "is_admin": lambda: True, "cle": lambda: "x", "comptes_mym": lambda: [], "mypuls": lambda o, a: {},
                  "is_proprio": lambda: PROPRIO[0], "session_mypuls": (lambda: F, lambda s: None)})
c = app.test_client()


def api(quoi, corps=None, m="lola-mym"):
    return c.post(f"/push-planning/api/{m}/{quoi}", json=corps or {}).get_json()


def finir(corps):
    ids = corps.pop("ids")
    vus = {x["id"]: sem._vue(x) for x in sem.semaine("lola-mym")["lignes"]}
    r = api("programmer", {**corps, "vus": {i: vus[i] for i in ids}})
    while r.get("en_cours"):
        time.sleep(.01)
        r = api("avancer")
    return r


def semaine():
    d = datetime.now(sem.PARIS).date() + timedelta(days=1)
    sem._modifier("lola-mym", lambda s: {"genere": 1, "lignes": [
        {"id": f"l{i}", "jour": d.isoformat(), "k": "soir", "h": 600 + 61 * i, "t": f"coucou {i}", "avis": ""} for i in range(5)]}, libre=True)


def etats():
    return {x["id"]: (x.get("mp") or {}).get("etat") for x in sem.semaine("lola-mym")["lignes"]}


s = rm.lire_studio(page())
ok(s["jeton"] == "csrf-token" and s["groupes"] == GROUPES and s["dates"] and s["plateforme"] == "mym", "la page Mass DM est lue, groupes compris")
ok(rm.lire_studio(page([]))["groupes"] == [] and rm.lire_studio(page().replace("groups: [", "groups: [oups")) is None, "aucun groupe, ou une liste illisible : pas confondus")
ok(rm.lire_studio("<html>autre</html>") is None, "une page inconnue n'est pas devinee")
semaine()
j = api("ouvrir")
ok(len(j["messages"]) == 5 and j["groupes"] == {"limiter": [], "exclure": [2760]} and j["fans"] == 99 and [{"id": x["id"], "name": x["name"]} for x in j["listes"]] == GROUPES, "la fenetre : messages, groupes, fans")
ok(not F.envois() and not F.envois("create"), "ouvrir ne cree et n'envoie rien")
ok(api("compter", {"limiter": [], "exclure": [2760, 5502]})["fans"] == 98 and api("ouvrir")["groupes"]["exclure"] == [2760, 5502], "les groupes sont comptes et retenus")
G = {"limiter": [], "exclure": [5502]}
r = finir({**G, "ids": ["l0"]})
L = {x["id"]: x for x in sem.semaine("lola-mym")["lignes"]}
e = F.envois()[0]
ok(r["faits"] == 1 and not r["fin"] and etats()["l0"] == "programme" and etats()["l1"] is None, "essayer avec 1 : un seul programme")
ok(e["audiences"] == ["active", "inactive"] and e["excluded_group_ids"] == [5502] and e["group_ids"] == [] and e["schedule_at"] == int(sem.moment(L["l0"]).timestamp())
   and e["message_id"] == 901 and e["pricing"] == "fixed", "abonnes et anciens abonnes, a la bonne heure")
cr = F.envois("create")[0]
ok(cr["type"] == "groupe" and cr["content"] == "coucou 0" and cr["price"] == "" and cr["title"].startswith("Relance ") and cr["title"].endswith("· 10h00 · 1 sur 5"), "message gratuit, avec son titre")
r = finir({**G, "ids": ["l0", "l1", "l1"]})
ok(r["faits"] == 1 and len(r["cotes"]) == 1 and len(F.envois()) == 2, "deja programme : jamais une deuxieme fois")
F.suite = [Rep(422, {"error": "Message refusé"})]
r = finir({**G, "ids": ["l2", "l3"]})
ok("refusé" in r["fin"] and etats()["l2"] is None and etats()["l3"] is None, "refus : on s'arrete, le message reste a programmer")
n = len(F.envois("create"))
F.suite = [Rep(429, {"error": "vite"}), Rep(429, {"error": "vite"})]
r = finir({**G, "ids": ["l2"]})
ok(r["faits"] == 1 and len(F.envois("create")) == n, "trop vite : renvoye, sans recreer le message")
for panne in (Rep(502, "oups"), requests.Timeout(), Rep(200, "<html>")):
    semaine()
    F.suite, n = [panne], len(F.envois())
    r = finir({**G, "ids": ["l3", "l4"]})
    ok("à vérifier" in r["fin"] and etats()["l3"] == "encours" and etats()["l4"] is None and len(F.envois()) == n + 1, "pas de reponse claire : a verifier, jamais renvoye")
r = finir({**G, "ids": ["l3"]})
ok(r["faits"] == 0 and len(F.envois()) == n + 1, "un message a verifier ne repart pas")
semaine()
r = finir({"limiter": [999], "exclure": [], "ids": ["l1"]})
ok("n'existe plus" in r["fin"] and etats()["l1"] is None, "groupe disparu : on n'envoie pas a tout le monde")
n = len(F.recu)
for p, mot in ((Rep(302, ""), "Cookies"), (Rep(200, "autre"), "changé"), (Rep(200, page(dates="false")), "changé"), (Rep(503, ""), "répond pas")):
    F.page = p
    ok(mot in api("ouvrir")["erreur"] and mot in finir({**G, "ids": ["l1"]})["fin"], f"page {p.status_code} : rien ne part, la raison est dite")
ok(all(x[0] == "GET" for x in F.recu[n:]), "sans la bonne page, aucune ecriture")
F.page = Rep(200, page())
ok("OnlyFans" in api("ouvrir", m="lola-of")["erreur"] and "erreur" in api("programmer", {**G, "vus": {}}), "OnlyFans ou liste vide : refuse")
F.page = Rep(200, page(GROUPES + [{"id": 66, "name": "MINEUR"}, {"id": 67, "name": "Pas de masse mineur"}, {"id": 68, "name": "🎬 Script en cours"}]))
semaine()
ok({66, 67, 68} <= set(api("ouvrir")["groupes"]["exclure"]) and api("compter", {"limiter": [], "exclure": []})["fans"] == 97, "groupes « mineur » et « script en cours » : exclus d'office")
r = finir({"limiter": [], "exclure": [], "ids": ["l0"]})
ok(r["faits"] == 1 and F.envois()[-1]["excluded_group_ids"] == [66, 67, 68], "meme si la page ne les envoie pas")
n = len(F.envois())
r = finir({"limiter": [66], "exclure": [], "ids": ["l1"]})
ok(r["faits"] == 0 and len(F.envois()) == n, "impossible de s'y limiter")
semaine()
D1 = sem.semaine("lola-mym")["lignes"][0]["jour"]
D2 = (datetime.fromisoformat(D1) + timedelta(days=1)).date().isoformat()
sem._modifier("lola-mym", lambda s: {**s, "lignes": s["lignes"] + [{"id": "z", "jour": D2, "k": "soir", "h": 1200, "t": "demain", "avis": ""}]})
ok([x["id"] for x in api("ouvrir", {"jour": D2})["messages"]] == ["z"] and len(api("ouvrir")["messages"]) == 6, "une journee, ou tout")
ok(not any(x.get("ok") or x.get("mp") for x in sem.semaine("lola-mym")["lignes"]), "ouvrir la fenetre ne valide rien")
vieux = {x["id"]: x["vu"] for x in api("ouvrir", {"jour": D2})["messages"]}
api("texte", {"id": "z", "t": "autre chose"})
n = len(F.envois())
r = api("programmer", {**G, "vus": vieux})
while r.get("en_cours"):
    r = api("avancer")
ok(r["faits"] == 0 and len(F.envois()) == n and "changé" in r["cotes"][0], "change dans un autre onglet : pas lu, donc pas programme")
r = finir({**G, "ids": ["z"]})
ok(r["faits"] == 1 and F.envois("create")[-1]["content"] == "autre chose" and sum(bool(x.get("mp")) for x in sem.semaine("lola-mym")["lignes"]) == 1, "valider une journee programme la sienne, pas les autres")
ok("erreur" in api("programmer", {**G, "ids": ["l1"]}), "une page ouverte avant la mise a jour : refuse, rien ne part")
PROPRIO[0] = False
ok(c.post("/push-planning/api/lola-mym/programmer", json={**G, "vus": {"l1": "x"}}).status_code == 403, "le proprietaire seul")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
