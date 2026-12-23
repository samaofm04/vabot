# -*- coding: utf-8 -*-
"""Verifications de relances_site, sans reseau ni vraies donnees.

python tests_relances_site.py
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from flask import Flask

import relances_site as rs

ECHECS = []
rs.FICHIER = Path(tempfile.mkdtemp()) / "r.json"


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


qui = {"auth": True, "admin": True}
nous = ["Lolapcx"]


def comptes():
    if nous is None:
        raise RuntimeError("panne")
    return nous


app = Flask(__name__)
rs.register(app, {"is_auth": lambda: qui["auth"], "is_admin": lambda: qui["admin"], "cle": lambda: "x", "comptes_mym": comptes, "is_proprio": lambda: True})
c = app.test_client()


def poster(url, corps, **h):
    r = c.post(url, json=corps, headers=h)
    return r.status_code, r.get_json()


# --- acces
qui["auth"] = False
ok(c.get("/relances").status_code == 302, "page sans connexion : renvoyee a l'accueil")
ok(poster("/relances/api/generer", {})[0] == 401, "generer sans connexion : 401")
qui.update(auth=True, admin=False)
ok(c.get("/posts-feed").status_code == 403 and poster("/posts-feed/api/trier", {})[0] == 403, "pas admin : 403")
qui["admin"] = True
ok(poster("/relances/api/ajouter", {"textes": []}, **{"Sec-Fetch-Site": "cross-site"})[0] == 403, "autre site : refuse")
EXT = {"Origin": "chrome-extension://abc", "Sec-Fetch-Site": "cross-site"}
ok(poster("/posts-feed/api/ajouter", {"textes": []}, **EXT)[0] == 403, "l'extension ne peut que deposer des posts")

# --- pages
for u, n in (("/relances", 14), ("/posts-feed", 2)):
    t = c.get(u).get_data(as_text=True)
    cfg = json.loads(re.search(r"const CFG=(.*?);\n", t).group(1))
    ok(len(cfg["exemples"]) == n and "{{" not in t, f"{u} : {n} exemples de depart, gabarit rempli")
    js = Path(tempfile.mkdtemp()) / "p.js"
    js.write_text(re.search(r"<script>(.*)</script>", t, re.S).group(1), encoding="utf-8")
    if shutil.which("node"):
        ok(subprocess.run(["node", "--check", str(js)], capture_output=True).returncode == 0, f"{u} : script valide")

# --- exemples
i0 = rs.etat("relances")["exemples"][0]["id"]
s, j = poster("/relances/api/retirer", {"id": i0})
ok(len(j["exemples"]) == 13 and j["retire"]["id"] == i0, "retirer une ligne de depart avant toute ecriture")
s, j = poster("/relances/api/remettre", {"exemple": j["retire"]})
ok(len(j["exemples"]) == 14, "annuler le retrait")
s, j = poster("/relances/api/ajouter", {"textes": [{"texte": "Coucou toi </script>", "moment": "soir"}, {"texte": "coucou toi </script> !"}, {"texte": "  "}]})
ok((j["ajoutes"], j["deja"]) == (1, 1), "ajout : doublon compte, vide ignore")
ok("</script> " not in c.get("/relances").get_data(as_text=True).split("const CFG=")[1].split(";\n")[0], "un exemple ne ferme pas le script")
ok(len(rs.etat("feed")["exemples"]) == 2, "les deux pages ne partagent pas leurs exemples")

# --- posts MYM
P = [{"compte": "Marion", "likes": 41, "texte": "Premier message = petit cadeau 🥰 | ABO GRATUIT"},
     {"compte": "Anna", "likes": 72, "texte": "je rentre à peine et j'ai déjà envie de te lire"},
     {"compte": "Bob", "likes": 30, "texte": "pile trente"}, {"compte": "lolapcx", "likes": 90, "texte": "à nous"},
     {"compte": "X", "likes": 50, "texte": "🥰"}, {"compte": "X", "likes": 50, "texte": "ceux qui likent auront mon snap 🤍"},
     {"compte": "X", "likes": 50, "texte": "j'ai 17 ans"}, {"compte": "Y", "likes": 55, "texte": "premier message = petit cadeau 🥰 | abo gratuit"}, "?"]
s, j = poster("/posts-feed/api/mym", {"posts": P}, **EXT)
ok(j["ok"] and [j[k] for k in ("nouveaux", "rouges", "peu_de_likes", "a_nous", "sans_texte", "ecartes", "deja")] == [2, 1, 1, 1, 1, 2, 1],
   "tri des posts : chaque raison est comptee")
a = {e["compte"]: e for e in rs.etat("feed")["attente"]}
ok(a["Marion"]["fort"] and not a["Anna"]["fort"], "l'offre est rouge, l'ordinaire non")
ok("Premier message" not in rs.demande("feed", rs.charger()["feed"]["exemples"], [("soir", 1200)], []), "rien n'est imite avant « Garder »")
s, j = poster("/posts-feed/api/trier", {"ids": [a["Marion"]["id"]], "garder": True})
ok(len(j["exemples"]) == 3 and len(j["attente"]) == 1, "garder : passe dans les exemples")
s, j = poster("/posts-feed/api/trier", {"ids": [a["Anna"]["id"]], "garder": False})
ok(len(j["exemples"]) == 3 and not j["attente"], "jeter : sort de la liste")
s, j = poster("/posts-feed/api/mym", {"posts": P[:2]}, **EXT)
ok(j["nouveaux"] == 0 and j["deja"] == 2, "un post garde ou jete ne revient pas")
nous = None
ok(poster("/posts-feed/api/mym", {"posts": P}, **EXT)[0] == 503, "comptes illisibles : refuse, pas de melange")
for t, v in (("abo à 0 € gratuit ce soir", 1), ("viens récupérer ton cadeau aujourd'hui uniquement", 1), ("Like si tu veux | Abo 0€", 1),
             ("tu veux pas me déshabiller ?", 0), ("tu préfères une fille qui écrit vite ?", 0)):
    ok(rs.accroche(t) == bool(v), f"accroche {bool(v)} : {t}")

# --- generation
vu = {}


def faux(cle, systeme, message):
    vu.update(s=systeme, m=message)
    return vu["rep"], vu.get("err", "")


rs._appeler = faux
L = {"lignes": [{"k": "matin", "h": 500}, {"k": "nuit", "h": 1490}], "evite": ["déjà dit"]}
vu["rep"] = "1|coucou 😘\n2. « tu dors ? »"
s, j = poster("/relances/api/generer", L)
ok(j.get("textes") == ["coucou 😘", "tu dors ?"], "lecture des deux formats de ligne")
ok("déjà dit" in vu["m"] and "00:50, la nuit" in vu["m"] and "baskets ou en talons" in vu["m"], "la demande porte exemples, heures et deja ecrits")
ok("seulement parmi 😈 🥵" in vu["m"] or "seulement parmi 🥵 😈" in vu["m"], "les emojis permis sont ceux de ses exemples")
s, j = poster("/relances/api/ajouter", {"textes": [{"texte": "tu dors toujours pas", "moment": "nuit"}]})
ok(j["exemples"][-1]["moment"] == "nuit", "un exemple colle « pour la nuit » est range dans la nuit")
poster("/posts-feed/api/generer", {**L, "gratuit": False})
ok("n'écris jamais « gratuit »" in vu["m"] and "feed" in vu["s"], "abo payant : interdit d'annoncer du gratuit")
vu["rep"] = "1|rejoins moi @snap\n2|ok toi ?"
ok(poster("/relances/api/generer", L)[1]["textes"] == ["", "ok toi ?"], "une ligne avec un pseudo est ecartee")
vu["rep"] = "1|là, t'as pas le droit de dire non 😉\n2|ok toi ?"
ok(poster("/relances/api/generer", L)[1]["textes"] == ["", "ok toi ?"], "un message pressant est ecarte")
vu["rep"] = "désolé"
ok("erreur" in poster("/relances/api/generer", L)[1], "reponse inutilisable : erreur claire")
vu.update(rep="", err="Claude est saturé")
ok(poster("/relances/api/generer", L)[1]["erreur"] == "Claude est saturé", "l'erreur de Claude arrive a la page")
ok("erreur" in poster("/relances/api/generer", {"lignes": [{"k": "zz", "h": 1}]})[1], "moment inconnu refuse")
rs._COMPTE["n"] = rs.MAX_PAR_JOUR
ok("demain" in poster("/relances/api/generer", L)[1]["erreur"], "plafond du jour")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
