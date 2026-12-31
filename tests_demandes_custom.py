# -*- coding: utf-8 -*-
"""Demandes de custom. Discord est faux, rien dans data/.
    python tests_demandes_custom.py
"""
import sys
import tempfile
from pathlib import Path

import demandes_custom as dc
import pointage_discord as pt
import suivi_customs as sc
import verif_discord as vd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


DOSSIER = Path(tempfile.mkdtemp())
dc.FICHIER_ETAT = DOSSIER / "customs.json"
sc.ETAT, sc.REGLAGES, sc.JOURNAL = (DOSSIER / f"suivi{i}.json" for i in range(3))
vd._EN_FOND = lambda f: None
ROLES = {"1": "BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF"}
APPELS, CODE = [], [200]


def api(m, c, json=None):
    APPELS.append((m, c, json))
    return (200, {"id": "777"}) if m == "GET" else (CODE[0], {"id": str(100 + len(APPELS))})


pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
dc.installer()
crees = [j for m, c, j in APPELS if c.endswith("/channels")]
verifier("le bouton dans OUTILS, les demandes a part", [j["name"] for j in crees] == [dc.CATEGORIE, dc.CATEGORIE_CUSTOMS, dc.SALON_OUTILS, dc.SALON_CUSTOMS]
         and [j["parent_id"] for j in crees[2:]] == [dc.etat()["salons"][k] for k in ("categorie", "cat_customs")])
verifier("vus des responsables seulement, sans ecrire", all({o["id"] for o in j["permission_overwrites"][2:]} == {"1", "3", "4", "5"}
         and all(o["deny"] == str(pt.SEND) for o in j["permission_overwrites"][2:])
         and j["permission_overwrites"][0]["deny"] == str(pt.VIEW) for j in crees))
n = len(APPELS); dc.installer()
verifier("deuxieme passage : rien", len(APPELS) == n)


def clic(type_, cid, roles=("5",), flags=64, **data):
    return dc.traiter({"type": type_, "message": {"flags": flags}, "data": {"custom_id": cid, **data},
                       "member": {"user": {"id": "9"}, "roles": list(roles), "permissions": "0"}})


def envoi(modele="Emma MYM", **ch):
    ch = {"fan": "Chris @chris_93", "prix": "400", "paye": "200", "duree": "10 minutes", "details": "Elle dit son prénom", **ch}
    APPELS.clear()
    return clic(5, f"cst:envoi:{modele}", components=[{"type": 18, "component": {"custom_id": k, "value": v}} for k, v in ch.items()])


verifier("un chatteur : refuse", "managers" in clic(3, "cst:nouveau", ("11",), 0)["data"]["content"])
verifier("un autre module : None", clic(3, "fch:ajout") is None)
r = clic(3, "cst:nouveau", flags=0)
opts = [o["value"] for o in r["data"]["components"][0]["components"][0]["options"]]
verifier("le choix du modele, en prive", r["type"] == 4 and r["data"]["flags"] == 64 and {"Emma MYM", "Lola OF", "Lola MYM"} <= set(opts))
verifier("sans doublon, 25 au plus", len(opts) == len(set(opts)) <= 25)
r = clic(3, "cst:modele", values=["Emma MYM"])
verifier("puis le formulaire : 5 cases, le modele en titre", r["type"] == 9 and len(r["data"]["components"]) == 5 and "Emma MYM" in r["data"]["title"])
verifier("limites de Discord : titres de 45 signes au plus", all(len(c["label"]) <= 45 and len(c["component"]["placeholder"]) <= 100 for c in r["data"]["components"]))

r = envoi()
j = APPELS[0][2]
verifier("arrive dans customs", APPELS[0][1] == f"/channels/{dc.etat()['salons']['customs']}/messages" and r["type"] == 7 and "✅" in r["data"]["content"])
verifier("le texte a envoyer, complet et seul", j["content"] == "Modèle : Emma MYM\nFan : Chris @chris_93\nPrix : 400 €\nDéjà payé : 200 €\n"
         "Reste à payer : 200 € à la livraison\nDurée : 10 minutes\n\nDétails :\nElle dit son prénom")
verifier("qui l'a demande est a cote, sans mention qui sonne", "<@9>" in j["embeds"][0]["description"] and j["allowed_mentions"] == {"parse": []})
envoi("Lola OF", prix="1 200$", paye="49,90")
verifier("OnlyFans : en dollars, espaces et virgules lus", "Prix : 1200 $" in APPELS[0][2]["content"] and "Reste à payer : 1150,10 $" in APPELS[0][2]["content"])
envoi(paye="400")
verifier("tout paye", "tout est payé" in APPELS[0][2]["content"])
envoi(prix="400 ou 500")
verifier("prix illisible : garde tel quel, sans calcul", "Prix : 400 ou 500" in APPELS[0][2]["content"] and "Reste" not in APPELS[0][2]["content"])
envoi(paye="500")
verifier("paye plus que le prix : pas de reste negatif", "Reste" not in APPELS[0][2]["content"])
verifier("case vide : rien n'est envoye", "manque" in envoi(details="  ")["data"]["content"] and not APPELS)
envoi(details="x" * 1500)
verifier("detail le plus long : entier", APPELS[0][2]["content"].endswith("x" * 1500))
CODE[0] = 500
verifier("Discord refuse : le texte est rendu", "Elle dit son prénom" in envoi()["data"]["content"])

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
