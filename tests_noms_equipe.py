# -*- coding: utf-8 -*-
"""Pseudos de l'equipe et listes. Discord est faux, rien dans data/.
    python tests_noms_equipe.py
"""
import sys
import tempfile
import threading
from pathlib import Path

import noms_equipe as ne
import planning_roles
import pointage_discord as pt

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


r = ne.racine
for nick, aff, ps, attendu in (("✅ 🃏MANAGER / Ghost", "Ghost", "ghost_45605", "Ghost"), (None, "𝓞𝓓𝓘𝓝", "manitra1502", "Odin"),
                               (None, None, "roronoa06243", "Roronoa"), ("✅ 🟠 M|ESDRAS", "x", "im_esdras2.0", "Esdras"),
                               ("✅🔴 Phanuel le possédée 12%", "", "p", "Phanuel"), ("🟠 Andy assistant du boss", "", "a", "Andy"),
                               ("✅Hér Ab  MYM", "", "h", "Hér Ab"), ("✅ Romuald 14-20 /20-02( AV )", "", "r", "Romuald"),
                               (None, "Itokiana Mickael", "i", "Itokiana Mickael"), ("🔥🔥", None, "tariq03542", "Tariq"),
                               ("229", None, "12345", "12345")):
    verifier(f"nom compris : {attendu}", r(nick, aff, ps) == attendu)
verifier("un pseudo tient toujours dans 32 signes", ne.pseudo_voulu("Itokiana Mickael", "08h-14h OF/MYM") == "Itokiana · 08h-14h OF/MYM"
         and all(len(ne.pseudo_voulu(n, "08h-14h OF/MYM")) <= 32 for n in ("Abcdefghijklmnopqrst", "Ab cdefghijklmnopqrs")))
verifier("le planning relit le nom dans le nouveau pseudo", all(planning_roles.nom_propre(ne.pseudo_voulu(n, "20h-02h MYM")) == n for n in ("Hér Ab", "Jean-Luc", "Odin")))

ROLES = {"1": "BOSS", "2": "MINI BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF", "12": "CHETTER MYM",
         "20": "14h-20h", "21": "20h-02h", "50": "Bot"}
RANG = {"1": 38, "50": 37}


def m(uid, nick, *roles, **u):
    return {"nick": nick, "roles": list(roles), "user": {"id": uid, "username": f"user{uid}", "global_name": None, **u}}


MEMBRES = [m("900", None, "50", bot=True), m("10", "✅ Odin 14-20 Emma", "12", "20"), m("11", "Ismael", "11", "12", "20"),
           m("12", "✅ MANAGER / Ghost", "5", "12", "20"), m("13", "Boya", "2", "1"), m("14", "You", "1"), m("15", "Candidat Paul"),
           m("16", "Minato", "20"), m("17", "Ancien", "12"), m("18", "✅LAMAR", "11", "21")]
APPELS, CODE = [], {}


def api(meth, c, json=None, **kw):
    APPELS.append((meth, c, json))
    if meth == "GET":
        if c == "/users/@me":
            return 200, {"id": "900"}
        if "/members" in c:
            return CODE.get("membres", 200), MEMBRES
        return 200, [{"id": k, "name": n, "position": RANG.get(k, int(k) % 30)} for k, n in ROLES.items()]
    if "/members/" in c:
        if CODE.get("nick"):
            return CODE["nick"], None
        next(x for x in MEMBRES if x["user"]["id"] == c.rsplit("/", 1)[1])["nick"] = json["nick"]
    return 200, {"id": str(1000 + len(APPELS))}


class Direct:
    def __init__(self, target, args=(), daemon=None): self.f = lambda: target(*args)
    def start(self): self.f()


ne.ETAT = Path(tempfile.mkdtemp()) / "n.json"
ne.time.sleep = lambda s: None
pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
b = ne.un_tour()
nicks = {x["user"]["id"]: x["nick"] for x in MEMBRES}
verifier("chatteurs : nom, horaire, equipe", (nicks["10"], nicks["11"], nicks["18"]) == ("Odin · 14h-20h MYM", "Ismael · 14h-20h OF/MYM", "Lamar · 20h-02h OF"))
verifier("manager : son nom seul", nicks["12"] == "Ghost")
verifier("boss, candidats, anciens, sans equipe : jamais touches", (nicks["13"], nicks["14"], nicks["15"], nicks["16"], nicks["17"]) == ("Boya", "You", "Candidat Paul", "Minato", "Ancien"))
verifier("l'ancien pseudo est garde", ne.etat()["avant"]["10"] == "✅ Odin 14-20 Emma" and b == {"changes": 4, "refuses": 0})
cree = next(j for me, c, j in APPELS if c.endswith("/channels"))
verifier("le salon : boss et managers, personne n'ecrit", {o["id"] for o in cree["permission_overwrites"][2:]} == {"1", "2", "3", "4", "5"} and all(o["deny"] == str(pt.SEND) for o in cree["permission_overwrites"][2:]))
msgs = {j["embeds"][0]["title"]: j["embeds"][0]["description"] for me, c, j in APPELS if c.endswith("/messages")}
verifier("trois listes", set(msgs) == {"Équipe MYM · 2", "Équipe OnlyFans · 2", "Managers · 2"})
verifier("les deux equipes montrent celui qui fait les deux", "Ismael" in msgs["Équipe MYM · 2"] and "Ismael" in msgs["Équipe OnlyFans · 2"])
verifier("celui que le bot ne peut pas renommer, et l'horaire sans equipe, sont dits", "Boya · <@13> 🔒" in msgs["Managers · 2"] and "<@16>" in msgs["Managers · 2"])
APPELS.clear(); ne.un_tour()
verifier("deuxieme passage : rien ne bouge", not [a for a in APPELS if a[0] != "GET"])
MEMBRES[1]["nick"] = "n'importe quoi"; ne.un_tour()
verifier("un pseudo change a la main revient", MEMBRES[1]["nick"] == "Odin · 14h-20h MYM" and ne.etat()["avant"]["10"] == "✅ Odin 14-20 Emma")
MEMBRES[1]["roles"] = ["12", "21"]; ne.un_tour()
verifier("changer de shift change le pseudo", MEMBRES[1]["nick"] == "Odin · 20h-02h MYM")
MEMBRES[1]["roles"] = []; ne.un_tour()
verifier("parti : son nom seul, puis plus rien", MEMBRES[1]["nick"] == "Odin" and "10" not in ne.etat()["poses"])
MEMBRES[1]["nick"] = "libre"; ne.un_tour()
verifier("ensuite il choisit", MEMBRES[1]["nick"] == "libre")
CODE["membres"] = 500; APPELS.clear(); ne._tour_dit(); CODE.clear()
verifier("serveur illisible : rien n'est touche", not [a for a in APPELS if a[0] != "GET"])


def clic(type_, cid, roles=("1",), flags=64, **data):
    return ne.traiter({"type": type_, "message": {"flags": flags}, "data": {"custom_id": cid, **data}, "member": {"user": {"id": "9"}, "roles": list(roles)}})


vrai, threading.Thread = threading.Thread, Direct
verifier("les managers voient, seuls les boss changent", all("boss" in clic(3, "neq:liste:MYM", (x,))["data"]["content"] for x in ("2", "3", "4", "5", "11")))
o = clic(3, "neq:liste:OF", flags=0)
verifier("le choix, en prive", o["type"] == 4 and o["data"]["flags"] == 64 and {x["value"] for x in o["data"]["components"][0]["components"][0]["options"]} == {"11", "18"})
f = clic(3, "neq:choix:0", values=["18"])
verifier("le nom actuel dans la case", f["type"] == 9 and f["data"]["components"][0]["component"]["value"] == "Lamar" and all(len(c["label"]) <= 45 and len(c["description"]) <= 100 for c in f["data"]["components"]))


def envoi(uid, nom):
    return clic(5, f"neq:envoi:{uid}", components=[{"type": 18, "component": {"custom_id": "nom", "value": nom}}])


envoi("18", "  Lamar  K ")
verifier("nom change, horaire garde", MEMBRES[-1]["nick"] == "Lamar K · 20h-02h OF")
verifier("vide : rien", "vide" in envoi("18", "  ")["data"]["content"] and ne.etat()["racines"]["18"] == "Lamar K")
verifier("role au-dessus du bot : note, et dit", "ne bouge pas" in envoi("13", "Boya B")["data"]["content"] and MEMBRES[4]["nick"] == "Boya" and ne.etat()["racines"]["13"] == "Boya B")
CODE["nick"] = 403; envoi("18", "Autre"); CODE.clear(); ne.un_tour()
verifier("refus de Discord : refait au passage suivant", MEMBRES[-1]["nick"] == "Autre · 20h-02h OF")
with ne._VERROU:
    ne._changer(lambda d: d["listes"].__setitem__("OF", [[str(i), f"N{i}", "", False] for i in range(60)]))
menus = clic(3, "neq:liste:OF", flags=0)["data"]["components"]
verifier("plus de 25 personnes : plusieurs menus, aux noms differents", [len(x["components"][0]["options"]) for x in menus] == [25, 25, 10] and len({x["components"][0]["custom_id"] for x in menus}) == 3)
threading.Thread = vrai

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
