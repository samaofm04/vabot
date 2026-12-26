# -*- coding: utf-8 -*-
"""Ajout d'un chatteur par formulaire. Discord est faux, rien dans data/.
    python tests_fiches_chatteurs.py
"""
import json
import sys
import tempfile
from pathlib import Path

import fiches_chatteurs as fc
import pointage_discord as pt
import verif_discord as vd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


fc.FICHIER_ETAT = Path(tempfile.mkdtemp()) / "fiches.json"
ROLES = {"1": "BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF", "12": "CHETTER MYM",
         "21": "02h-08h", "22": "08h-14h", "23": "14h-20h", "24": "20h-02h", "30": "☑️・Identité vérifiée"}
MEMBRES = {"700": {"user": {"id": "700", "username": "ronel"}, "roles": ["23"]}}
APPELS, REFUS, N = [], set(), [100]


def api(m, c, **kw):
    APPELS.append((m, c, kw))
    if (m, c.split("/")[-2] if m != "PATCH" else "") in REFUS:
        return 500, None
    if c == "/users/@me":
        return 200, {"id": "777"}
    if "/members?limit" in c:
        return 200, list(MEMBRES.values())
    if m == "GET" and "/messages/" in c:
        return 200, {"attachments": [{"url": "u", "filename": "cni.jpg", "content_type": "image/jpeg"}]}
    if m == "PATCH" and "/messages/" in c and c.startswith("/channels"):
        return 200, {"id": c.rsplit("/", 1)[1]}
    if "/members/" in c:
        x = c.split("/")
        mb = MEMBRES.get(x[4])
        if mb is None:
            return 404, {"code": 10007}
        if "roles" in x:
            (mb["roles"].append if m == "PUT" else mb["roles"].remove)(x[-1])
            return 204, {}
        if m == "PATCH":
            mb["nick"] = kw["json"]["nick"]
        return 200, mb
    if m == "POST":
        N[0] += 1
        return 200, {"id": str(N[0])}
    return (204 if m == "DELETE" else 200), {}


pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
vd.api, vd._EN_FOND, vd.app_de_reponse = api, lambda f: f(), lambda p=None, gid=None: "app"
fc._telecharger = lambda p: b"image"
REEL = fc.SALONS
import noms_equipe as ne
ne.ETAT, fc.FICHIER_ARCHIVES = fc.FICHIER_ETAT.with_name("noms.json"), fc.FICHIER_ETAT.with_name("archives.json")
TOURS = []
ne.un_tour = lambda: TOURS.append(1)

# installation
fc.installer()
crees = [k["json"] for m, c, k in APPELS if m == "POST" and c.endswith("/channels")]
verifier("cree info-mym et le salon d'ajout, rien d'autre", [j["name"] for j in crees] == [fc.NOM_INFO_MYM, fc.NOM_AJOUT])
verifier("caches a tous, vus des seuls responsables", all(j["permission_overwrites"][0] == {"id": "42", "type": 0, "allow": "0", "deny": "1024"} for j in crees)
         and {o["id"] for o in crees[0]["permission_overwrites"][2:]} == {"1", "3", "5"}
         and {o["id"] for o in crees[1]["permission_overwrites"][2:]} == {"1", "3", "4", "5"})
n = len(APPELS); fc.installer()
verifier("deuxieme passage : rien", len(APPELS) == n)


def clic(type_, cid, roles=("5",), data=None):
    return fc.traiter({"type": type_, "token": "tok", "data": {"custom_id": cid, **(data or {})},
                       "member": {"user": {"id": "9"}, "roles": list(roles), "permissions": "0"}})


def envoi(uid="700", shift="MYM:20-2", choisi=True, prenom="Ronel", models="Emma", taille=1000, roles=("5",)):
    APPELS.clear()
    marche, _, shift = shift.partition(":")
    champs = ([] if choisi else [("membre", "values", [uid])]) + [("shift", "values", [shift]), ("prenom", "value", prenom), ("models", "value", models), ("docs", "values", ["d1"])]
    r = clic(5, f"fch:envoi:{marche}:{uid if choisi else ''}", roles, {"components": [{"type": 18, "component": {"custom_id": c, k: v}} for c, k, v in champs],
             "resolved": {"attachments": {"d1": {"url": "u", "filename": "cni.jpg", "size": taille, "content_type": "image/jpeg"}}}})
    dit = [k["json"]["content"] for m, c, k in APPELS if m == "PATCH" and c.startswith("/webhooks/app/tok/")]
    return r, (dit or [""])[0]


verifier("un chatteur ne peut pas ouvrir le formulaire", "managers" in clic(3, "fch:ajout", ("12",))["data"]["content"])
bouton = next(k["json"] for m, c, k in APPELS if m == "POST" and c.endswith("/messages"))
verifier("deux boutons : OF et MYM", [b["custom_id"] for b in bouton["components"][0]["components"]] == ["fch:qui:OF", "fch:qui:MYM"])
MEMBRES.update({str(i): {"user": {"id": str(i), "username": f"g{i}"}, "nick": n, "roles": r} for i, n, r in (
    (701, "Zoe", ["12", "24"]), (702, "Abel", ["12"]), (703, "Pierre", ["11"]), (704, "Paul", []))})
fc.FICHIER_ARCHIVES.write_text(json.dumps({"702": "5/6"}))
APPELS.clear(); r = clic(3, "fch:qui:MYM")
vu = APPELS[-1][2]["json"]
verifier("MYM : seulement ceux qui ont le role, sans documents d'abord", r["type"] == 5 and [(o["label"], o["emoji"]["name"]) for o in vu["components"][0]["components"][0]["options"]] == [("Zoe", "🆕"), ("Abel", "✅")])
verifier("et une sortie pour qui n'a pas le role", vu["components"][-1]["components"][0]["custom_id"] == "fch:autre:MYM")
for i in range(60):
    MEMBRES[f"8{i:02d}"] = {"user": {"id": f"8{i:02d}", "username": f"h{i}"}, "nick": f"Nom{i}", "roles": ["11"]}
APPELS.clear(); clic(3, "fch:qui:OF"); vu = APPELS[-1][2]["json"]["components"]
verifier("61 personnes : trois menus", [len(x["components"][0].get("options") or []) for x in vu] == [25, 25, 11, 0] and len({x["components"][0]["custom_id"] for x in vu}) == 4)
for k in [k for k in MEMBRES if k != "700"]:
    MEMBRES.pop(k)
ne._changer(lambda x: x["racines"].__setitem__("701", "Zoe"))
f = clic(3, "fch:choix:MYM:0", data={"values": ["701"]})
verifier("choisi : plus que shift, prenom, models, documents", [c["component"]["type"] for c in f["data"]["components"]] == [3, 4, 4, 19] and len(f["data"]["components"][0]["component"]["options"]) == 4)
verifier("son prenom deja ecrit", f["data"]["components"][1]["component"]["value"] == "Zoe" and f["data"]["custom_id"] == "fch:envoi:MYM:701")
f = clic(3, "fch:autre:OF")
verifier("pas encore le role : la liste du serveur en plus", [c["component"]["type"] for c in f["data"]["components"]] == [5, 3, 4, 4, 19] and all(len(c["label"]) <= 45 and len(c.get("description") or "") <= 100 for c in f["data"]["components"]))
verifier("clic d'un autre module : None", clic(3, "ptg:arrivee:OF") is None)

r, dit = envoi(uid="999", choisi=False)
verifier("pas sur le serveur : refuse, rien de poste", "pas sur le serveur" in dit and not any(m == "POST" for m, _c, _k in APPELS) and not fc.etat()["fiches"])
r, dit = envoi(taille=20_000_000)
verifier("document trop lourd : refuse, rien de poste", "trop lourd" in dit and not any(m == "POST" for m, _c, _k in APPELS))

r, dit = envoi()
posts = [(c, k) for m, c, k in APPELS if m == "POST"]
verifier("reponse differee privee", r == {"type": 5, "data": {"flags": 64}} and "est ajouté" in dit)
verifier("historique : la fiche AVEC les documents", posts[0][0] == f"/channels/{REEL['histo_MYM']}/messages" and posts[0][1]["files"]["files[0]"][0] == "cni.jpg")
info = fc.etat()["salons"]["info_MYM"]
carte = json.loads(posts[1][1]["data"]["payload_json"])
verifier("actifs MYM : la fiche AVEC les documents, sans bouton", posts[1][0] == f"/channels/{info}/messages" and posts[1][1]["files"]["files[0]"][0] == "cni.jpg"
         and carte["attachments"] == [{"id": 0, "filename": "cni.jpg"}] and not carte["components"])
verifier("roles : equipe, shift, verifie ; l'ancien shift retire", sorted(MEMBRES["700"]["roles"]) == ["12", "24", "30"])
verifier("son nom : retenu, et pose tout de suite", ne.etat()["racines"]["700"] == "Ronel" and TOURS)
verifier("ses models sur sa fiche", "Emma" in str(carte["embeds"]))
verifier("aucune mention qui sonne", json.loads(posts[0][1]["data"]["payload_json"])["allowed_mentions"] == {"parse": []})
verifier("les documents ne restent pas sur le site", "image" not in fc.FICHIER_ETAT.read_text() and "cni" not in fc.FICHIER_ETAT.read_text())

vieille = fc.etat()["presents"]["700:MYM"]["id"]
envoi(shift="MYM:8-14")
verifier("change de shift : une seule fiche presente", fc.etat()["presents"]["700:MYM"]["id"] == vieille
         and sorted(MEMBRES["700"]["roles"]) == ["12", "22", "30"])
envoi(shift="OF:20-2")
verifier("deux equipes : le shift de l'autre est garde", sorted(MEMBRES["700"]["roles"]) == ["11", "12", "22", "24", "30"])

# departs
APPELS.clear()
fc.presents(); APPELS.clear()
verifier("present : rien ne bouge", fc.relever_departs() == [] and not any(m != "GET" for m, _c, _k in APPELS))
garde = MEMBRES["700"]
REFUS.add(("GET", "members")); verifier("Discord en panne : personne n'est parti", fc.relever_departs() == []); REFUS.clear()
garde["roles"].remove("11"); APPELS.clear()
verifier("role OF retire : parti d'OF seulement", fc.relever_departs() == ["ronel"] and fc.etat()["fiches"]["700:OF"]["parti"]
         and not fc.etat()["fiches"]["700:MYM"].get("parti"))
verifier("l'historique le dit", [m for m, _c, _k in APPELS if m != "GET"] == ["PATCH"] and APPELS[-1][2]["json"]["embeds"][0]["title"].startswith("🔴"))
fc.presents()
verifier("et il sort des actifs OF, pas de MYM", set(fc.etat()["presents"]) == {"700:MYM"})
MEMBRES.pop("700")
verifier("quitte le serveur : parti", fc.relever_departs() == ["ronel"] and fc.etat()["fiches"]["700:MYM"]["parti"])
verifier("deja parti : plus releve", fc.relever_departs() == [])

_d = fc.etat(); _d["presents"] = {}; _d["fiches"] = {}; fc._ecrire(_d)

# ─── info-of / info-mym suivent les roles ───
fc.FICHIER_ARCHIVES.write_text(json.dumps({"31": "55/66"}))
LUS = {"code": 200, "membres": []}
_ancien = pt._api


def _api2(m, c, **k):
    if "/members?limit" in c:
        return LUS["code"], LUS["membres"]
    if m == "PATCH" and "/messages/" in c:
        _ancien(m, c, **k)
        return 200, {"id": c.rsplit("/", 1)[1]}
    return _ancien(m, c, **k)


pt._api = _api2
M = lambda uid, nom, *roles: {"nick": nom, "roles": list(roles), "user": {"id": uid, "username": nom.lower() + "1"}}  # noqa: E731
LUS["membres"] = [M("31", "Odin", "12", "23"), M("32", "Ismael", "11", "12", "22"), M("33", "Sansrole", "23"), M("34", "Ancien", "12"), M("35", "Chef", "5", "12", "23")]
APPELS.clear()
b = fc.presents()
cles = set(fc.etat()["presents"])
verifier("les actifs seulement : equipe et shift", cles == {"31:MYM", "32:MYM", "32:OF"} and b == {"poses": 3, "retires": 0})
verifier("chacun dans le salon de son equipe", fc.etat()["presents"]["32:OF"]["salon"] == fc.SALONS["info_OF"] and fc.etat()["presents"]["31:MYM"]["salon"] == fc.etat()["salons"]["info_MYM"])
_c = {(k.get("json") or json.loads(k["data"]["payload_json"]))["embeds"][0]["title"]: k for m, c, k in APPELS if m == "POST"}
verifier("ses documents joints, ou « aucun retrouvé »", "files" in _c["✅ Odin"] and "Aucun" in str(_c["✅ Ismael"]["json"]) and "files" not in _c["✅ Ismael"])
APPELS.clear(); fc.presents()
verifier("deuxieme passage : rien", not any(m != "GET" for m, _x, _k in APPELS))
LUS["code"] = 500
try:
    fc.presents(); _leve = False
except RuntimeError:
    _leve = True
verifier("membres illisibles : personne ne sort", _leve and set(fc.etat()["presents"]) == cles)
LUS["code"] = 200; LUS["membres"][0]["roles"] = ["12", "24"]; APPELS.clear(); fc.presents()
verifier("change de shift : la meme fiche est modifiee, ses documents restent", [(m, "files" in k, "attachments" in k.get("json", {})) for m, _x, k in APPELS if m != "GET"] == [("PATCH", False, False)])
_t = fc._telecharger
fc._telecharger = lambda p: (_ for _ in ()).throw(RuntimeError("HTTP 500"))
fc.FICHIER_ARCHIVES.write_text(json.dumps({"31": "55/67"})); APPELS.clear(); fc.presents()
_k = [k for m, _x, k in APPELS if m == "PATCH"][0]["json"]
verifier("documents illisibles : le lien en attendant", _k["components"][0]["components"][0]["url"].endswith("/55/67") and fc.etat()["presents"]["31:MYM"]["docs"] == "")
fc._telecharger = _t; APPELS.clear(); fc.presents()
verifier("puis joints au passage suivant", ["files" in k for m, _x, k in APPELS if m == "PATCH"] == [True] and fc.etat()["presents"]["31:MYM"]["docs"] == "55/67")
LUS["membres"][0]["roles"] = ["24"]; APPELS.clear(); fc.presents()
verifier("perd le role : sort", [m for m, _x, _k in APPELS if m != "GET"] == ["DELETE"] and "31:MYM" not in fc.etat()["presents"])
_d = fc.etat(); _d["fiches"]["32:OF"] = {"uid": "32", "marche": "OF", "histo": "8", "compte": "i"}; fc._ecrire(_d); fc.presents()
verifier("ajoute par le formulaire : la meme fiche recoit les documents", fc.etat()["presents"]["32:OF"]["docs"] == fc.SALONS["histo_OF"] + "/8" and len(fc.etat()["presents"]) == 2)

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
