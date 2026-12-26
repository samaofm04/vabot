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


def envoi(uid="700", shift="MYM:20-2", prenom="Ronel", models="Emma", taille=1000, roles=("5",)):
    APPELS.clear()
    champs = [("membre", "values", [uid]), ("shift", "values", [shift]), ("prenom", "value", prenom), ("models", "value", models), ("docs", "values", ["d1"])]
    r = clic(5, "fch:envoi", roles, {"components": [{"type": 18, "component": {"custom_id": c, k: v}} for c, k, v in champs],
             "resolved": {"attachments": {"d1": {"url": "u", "filename": "cni.jpg", "size": taille, "content_type": "image/jpeg"}}}})
    dit = [k["json"]["content"] for m, c, k in APPELS if m == "PATCH" and c.startswith("/webhooks/app/tok/")]
    return r, (dit or [""])[0]


verifier("un chatteur ne peut pas ouvrir le formulaire", "managers" in clic(3, "fch:ajout", ("12",))["data"]["content"])
f = clic(3, "fch:ajout")
types = [c["component"]["type"] for c in f["data"]["components"]]
verifier("formulaire : membre, shift, prenom, models, documents", f["type"] == 9 and types == [5, 3, 4, 4, 19])
verifier("8 choix : 2 equipes, 4 shifts", len(f["data"]["components"][1]["component"]["options"]) == 8)
verifier("clic d'un autre module : None", clic(3, "ptg:arrivee:OF") is None)

r, dit = envoi(uid="999")
verifier("pas sur le serveur : refuse, rien de poste", "pas sur le serveur" in dit and not any(m == "POST" for m, _c, _k in APPELS) and not fc.etat()["fiches"])
r, dit = envoi(taille=20_000_000)
verifier("document trop lourd : refuse, rien de poste", "trop lourd" in dit and not any(m == "POST" for m, _c, _k in APPELS))

r, dit = envoi()
posts = [(c, k) for m, c, k in APPELS if m == "POST"]
verifier("reponse differee privee", r == {"type": 5, "data": {"flags": 64}} and "est ajouté" in dit)
verifier("historique : la fiche AVEC les documents", posts[0][0] == f"/channels/{REEL['histo_MYM']}/messages" and posts[0][1]["files"]["files[0]"][0] == "cni.jpg")
info = fc.etat()["salons"]["info_MYM"]
verifier("info-mym : la fiche, et un lien vers les documents, sans copie", posts[1][0] == f"/channels/{info}/messages" and "files" not in posts[1][1]
         and posts[1][1]["json"]["components"][0]["components"][0]["url"].endswith(fc.etat()["fiches"]["700:MYM"]["histo"]))
verifier("roles : equipe, shift, verifie ; l'ancien shift retire", sorted(MEMBRES["700"]["roles"]) == ["12", "24", "30"])
verifier("renomme avec le ✅", MEMBRES["700"]["nick"] == "✅ Ronel MYM 20h-02h Emma")
verifier("aucune mention qui sonne", json.loads(posts[0][1]["data"]["payload_json"])["allowed_mentions"] == {"parse": []})
verifier("les documents ne restent pas sur le site", "image" not in fc.FICHIER_ETAT.read_text() and "cni" not in fc.FICHIER_ETAT.read_text())

vieille = fc.etat()["fiches"]["700:MYM"]["info"]
envoi(shift="MYM:8-14")
verifier("change de shift : une seule fiche presente", any(m == "DELETE" and c.endswith("/" + vieille) for m, c, _k in APPELS)
         and sorted(MEMBRES["700"]["roles"]) == ["12", "22", "30"])
envoi(shift="OF:20-2")
verifier("deux equipes : le shift de l'autre est garde", sorted(MEMBRES["700"]["roles"]) == ["11", "12", "22", "24", "30"])

# departs
APPELS.clear()
verifier("present : rien ne bouge", fc.relever_departs() == [] and not any(m != "GET" for m, _c, _k in APPELS))
garde = MEMBRES["700"]
REFUS.add(("GET", "members")); verifier("Discord en panne : personne n'est parti", fc.relever_departs() == []); REFUS.clear()
garde["roles"].remove("11"); APPELS.clear()
verifier("role OF retire : parti d'OF seulement", fc.relever_departs() == ["ronel"] and fc.etat()["fiches"]["700:OF"]["parti"]
         and not fc.etat()["fiches"]["700:MYM"].get("parti"))
verifier("sort de info-of, l'historique le dit", [m for m, _c, _k in APPELS if m != "GET"] == ["DELETE", "PATCH"]
         and any(x["name"] == "Parti" for x in APPELS[-1][2]["json"]["embeds"][0]["fields"] ) if APPELS[-1][0] == "PATCH" else
         any(m == "DELETE" for m, _c, _k in APPELS) and any(m == "PATCH" and k["json"]["embeds"][0]["title"].startswith("🔴") for m, _c, k in APPELS))
MEMBRES.pop("700")
verifier("quitte le serveur : parti", fc.relever_departs() == ["ronel"] and fc.etat()["fiches"]["700:MYM"]["parti"])
verifier("deja parti : plus releve", fc.relever_departs() == [])

long = fc.pseudo("Jean-Christophe-Marie", "MYM", "14-20", "Emma / Lola")
verifier("32 signes au plus, equipe et shift gardes", len(long) <= 32 and "MYM 14h-20h" in long)
verifier("trop long : la premiere model reste", fc.pseudo("Charbel", "MYM", "20-2", "Emma / Lola") == "✅ Charbel MYM 20h-02h Emma"
         and fc.pseudo("Ronel", "OF", "20-2", "") == "✅ Ronel OF 20h-02h")

# ─── info-of / info-mym suivent les roles ───
import noms_equipe as ne
ne.ETAT, fc.FICHIER_ARCHIVES = fc.FICHIER_ETAT.with_name("noms.json"), fc.FICHIER_ETAT.with_name("archives.json")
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
_c = {k["json"]["embeds"][0]["title"]: k["json"] for m, c, k in APPELS if m == "POST"}
verifier("le lien vers ses documents, ou « aucun retrouvé »", _c["✅ Odin"]["components"][0]["components"][0]["url"].endswith("/55/66") and "Aucun" in str(_c["✅ Ismael"]["embeds"]) and not _c["✅ Ismael"]["components"])
APPELS.clear(); fc.presents()
verifier("deuxieme passage : rien", not any(m != "GET" for m, _x, _k in APPELS))
LUS["code"] = 500
try:
    fc.presents(); _leve = False
except RuntimeError:
    _leve = True
verifier("membres illisibles : personne ne sort", _leve and set(fc.etat()["presents"]) == cles)
LUS["code"] = 200; LUS["membres"][0]["roles"] = ["12", "24"]; APPELS.clear(); fc.presents()
verifier("change de shift : la meme fiche est modifiee", [m for m, _x, _k in APPELS if m != "GET"] == ["PATCH"])
LUS["membres"][0]["roles"] = ["24"]; APPELS.clear(); fc.presents()
verifier("perd le role : sort", [m for m, _x, _k in APPELS if m != "GET"] == ["DELETE"] and "31:MYM" not in fc.etat()["presents"])
_d = fc.etat(); _d["fiches"]["32:OF"] = {"uid": "32", "marche": "OF", "info": "9", "histo": "8", "compte": "i"}; fc._ecrire(_d); fc.presents()
verifier("ajoute par le formulaire : pas de doublon", "32:OF" not in fc.etat()["presents"] and "32:MYM" in fc.etat()["presents"])

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
