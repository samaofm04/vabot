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
noms = [j["name"] for me, c, j in APPELS if c.endswith("/channels")]
verifier("un salon par liste, dans STAFF", noms == ["📋・liste-chatteurs-mym", "📋・liste-chatteurs-of", "📋・liste-managers"] and cree["parent_id"] == "1508060921581277294")


def blocs(j): return j["components"][0]["components"]
def lignes(j): return [(b["components"][0]["content"], b["accessory"]["custom_id"]) for b in blocs(j) if b["type"] == 9]


msgs = {blocs(j)[0]["content"]: j for me, c, j in APPELS if c.endswith("/messages")}
verifier("trois listes", set(msgs) == {"## Chatteurs MYM · 2", "## Chatteurs OnlyFans · 2", "## Managers · 2"} and all(j["flags"] == 32768 and "embeds" not in j for j in msgs.values()))
verifier("une ligne par personne, un crayon chacune", lignes(msgs["## Chatteurs MYM · 2"]) == [("**Ismael** · 14h-20h · <@11>", "neq:nom:11"), ("**Odin** · 14h-20h · <@10>", "neq:nom:10")])
verifier("les deux equipes montrent celui qui fait les deux", any("Ismael" in l for l, _ in lignes(msgs["## Chatteurs OnlyFans · 2"])))
verifier("celui que le bot ne peut pas renommer, et l'horaire sans equipe, sont dits", ("**Boya** 🔒 · <@13>", "neq:nom:13") in lignes(msgs["## Managers · 2"]) and "<@16>" in blocs(msgs["## Managers · 2"])[-1]["content"])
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
verifier("les managers voient, seuls les boss changent", all("boss" in clic(3, "neq:nom:18", (x,))["data"]["content"] for x in ("2", "3", "4", "5", "11")))
f = clic(3, "neq:nom:18")
verifier("le crayon ouvre le nom actuel", f["type"] == 9 and f["data"]["custom_id"] == "neq:envoi:18" and f["data"]["components"][0]["component"]["value"] == "Lamar" and all(len(c["label"]) <= 45 and len(c["description"]) <= 100 for c in f["data"]["components"]))
verifier("quelqu'un de parti : dit", "trouve plus" in clic(3, "neq:nom:777")["data"]["content"])


def envoi(uid, nom):
    return clic(5, f"neq:envoi:{uid}", components=[{"type": 18, "component": {"custom_id": "nom", "value": nom}}])


envoi("18", "  Lamar  K ")
verifier("nom change, horaire garde", MEMBRES[-1]["nick"] == "Lamar K · 20h-02h OF")
verifier("vide : rien", "vide" in envoi("18", "  ")["data"]["content"] and ne.etat()["racines"]["18"] == "Lamar K")
verifier("role au-dessus du bot : note, et dit", "ne bouge pas" in envoi("13", "Boya B")["data"]["content"] and MEMBRES[4]["nick"] == "Boya" and ne.etat()["racines"]["13"] == "Boya B")
CODE["nick"] = 403; envoi("18", "Autre"); CODE.clear(); ne.un_tour()
verifier("refus de Discord : refait au passage suivant", MEMBRES[-1]["nick"] == "Autre · 20h-02h OF")
def taille(j): return 1 + sum(3 if b["type"] == 9 else 1 for b in blocs(j))


gens = [{"uid": str(i), "nom": f"N{i}", "shift": "14h-20h", "detail": "", "ferme": True} for i in range(30)]
pages = ne._liste("MANAGERS", gens, gens)
verifier("30 personnes : trois messages, tous sous la limite", [len(lignes(p)) for p in pages] == [12, 12, 6] and max(map(taille, pages)) <= 40)
garde = list(MEMBRES)
MEMBRES.extend(m(str(200 + i), None, "12", "20", username=f"zoe{chr(97 + i)}") for i in range(14)); ne.un_tour()
verifier("plus de 12 : un deuxieme message", len(ne.etat()["messages"]["MYM"]) == 2)
MEMBRES[:] = garde; APPELS.clear(); ne.un_tour()
verifier("la liste raccourcit : le message en trop part", len(ne.etat()["messages"]["MYM"]) == 1 and len([a for a in APPELS if a[0] == "DELETE"]) == 1)
APPELS.clear(); ne.un_tour()
verifier("puis plus rien ne bouge", not [a for a in APPELS if a[0] != "GET"])
threading.Thread = vrai

# ─── POLE IG FR : 📋・liste-va-fr (27/12/2026) ────────────────────────────────
import types
import pseudo_model as pmod

ne._changer(lambda x: x["racines"].__setitem__("505", "Andy"))     # deja nomme sur YouLab AGENCY


def va(uid, user, glob, *roles, bot=False):
    return {"uid": uid, "username": user, "global_name": glob, "roles": list(roles), "bot": bot}


POLE = [va("501", "nourdine229_08534", "Dine", "Amelia", "Proxy 1", "Emérick"),
        va("502", "victoire0523_77898", "Victoire", "Amelia", "Emma", "Lola", "Alicia"),
        va("503", "yous1m", "You", "Amelia", "Julia"),                      # proprietaire du serveur
        va("504", "ozen2.8", "Enzo", "TEAM LEADER", "Amelia"),
        va("505", "andeye7", "AND", "TEAM LEADER"),
        va("506", "septofm", ".", "Lia"),                                  # marche US
        va("507", "Ryuk.exe", None, "Ryuk", bot=True),
        va("508", "fenoainir", "Feno ainir", "🩷 Amélia", "Noum")]
L = ne.lignes_pole(POLE, "503", {("amelia", "nourdine229_08534"): 30})
par = {mo: [g["uid"] for g in gens] for mo, gens in L["models"]}
verifier("pole : un VA sous chacune de ses models", par["amelia"] == ["501", "502", "508"] and par["emma"] == ["502"] and par["sarah"] == [])
verifier("pole : ni proprietaire, ni bot, ni marche US, team leaders a part", set(L["proposes"]) == {"501", "502", "504", "505", "508"}
         and [g["uid"] for g in L["tl"]] == ["504", "505"] and "503" not in par["julia"])
verifier("pole : noms proposes, celui d'AGENCY garde", (L["proposes"]["501"], L["proposes"]["508"], L["proposes"]["505"]) == ("Dine", "Feno", "Andy"))
verifier("pole : equipe et comptes du suivi posting", L["models"][0][1][0]["equipe"] == "Emérick" and L["models"][0][1][0]["comptes"] == 30
         and L["models"][0][1][1]["comptes"] is None and L["models"][0][1][2]["equipe"] == "Noum")
ne.noter_proposes(L["proposes"])
verifier("pole : aucun nom tant qu'il n'a pas dit oui", ne.nom_pole("501") is None and ne.nom_affiche_pole("501") == "Dine")
C = ne.corps_pole(L, {"amelia": 0xE91E63})


def tout(j): return blocs(j)


verifier("pole : recap, six models, team leaders", len(C) == 8 and "**Amelia** — 3 VA" in tout(C[0])[1]["content"] and "3 VA différents, dont 1 sur plusieurs" in tout(C[0])[2]["content"])
verifier("pole : une ligne, un crayon, aucune notification", lignes(C[1])[0] == ("**Dine** · équipe Emérick · 30 comptes · <@501>", "neq:nom:501")
         and all(j["allowed_mentions"] == {"parse": []} and j["flags"] == 32768 for j in C) and C[1]["components"][0]["accent_color"] == 0xE91E63)
verifier("pole : model vide dite", tout(C[3])[-1]["content"] == "Personne.")


def clic_pole(type_, cid, perms="0", **data):
    return ne.traiter({"type": type_, "guild_id": ne.POLE_IG, "data": {"custom_id": cid, **data},
                       "member": {"user": {"id": "9"}, "permissions": perms, "roles": []}})


verifier("pole : sans etre admin, refuse", "boss" in clic_pole(3, "neq:nom:501")["data"]["content"])
f = clic_pole(3, "neq:nom:501", perms=str(1 << 3))
verifier("pole : le crayon ouvre le nom propose, sans parler d'horaire", f["type"] == 9 and f["data"]["components"][0]["component"]["value"] == "Dine"
         and "models" in f["data"]["components"][0]["label"])
r = clic_pole(5, "neq:envoi:501", perms=str(1 << 3), components=[{"type": 18, "component": {"custom_id": "nom", "value": " Nour  Dine "}}])
verifier("pole : le nom valide entre dans le pseudo du POLE seulement", r["data"]["content"].startswith("✅") and ne.nom_pole("501") == "Nour Dine"
         and ne.etat()["racines"]["501"] == "Nour Dine")
verifier("pole : son oui, les autres noms ; AGENCY et crayon gardes", ne.valider_proposes() == 4 and ne.nom_pole("501") == "Nour Dine"
         and ne.nom_pole("505") == "Andy" and ne.nom_pole("508") == "Feno")


def membre(uid, name, gid, *roles, nick=None):
    return types.SimpleNamespace(id=int(uid), name=name, nick=nick, guild=types.SimpleNamespace(id=int(gid)),
                                 roles=[types.SimpleNamespace(name=r) for r in roles])


MODS = ("amelia", "emma", "sarah", "julia", "lola", "alicia", "lia")
verifier("pseudo : le nom devant, les models a cote", pmod.pseudo_voulu(membre("502", "victoire0523_77898", ne.POLE_IG, "Amelia", "Emma", "Lola", "Alicia"), MODS)[1]
         == "Victoire (AMELIA/EMMA/LOLA+1)")
verifier("pseudo : sans nom valide, le nom d'utilisateur ; ailleurs, rien ne change",
         pmod.pseudo_voulu(membre("599", "inconnu", ne.POLE_IG, "Emma"), MODS)[1] == "inconnu (EMMA)"
         and pmod.pseudo_voulu(membre("502", "victoire0523_77898", "1", "Emma"), MODS)[1] == "victoire0523_77898 (EMMA)")
ne.noter_avant_pole("502", "victoire052 (AMELIA/EMMA/LOLA+1)"); ne.noter_avant_pole("502", "autre")
verifier("pole : l'ancien pseudo garde une fois", ne.etat()["pole"]["avant"]["502"] == "victoire052 (AMELIA/EMMA/LOLA+1)")

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
