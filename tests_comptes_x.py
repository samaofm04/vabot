"""« 🐦 Tes comptes » Twitter des VA (comptes_x) : page par jeton, stockage à
part, section du menu, écran du dashboard.

    python tests_comptes_x.py
"""
import json
import pathlib
import sys
import tempfile

BOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(BOT))
import comptes_x as cx    # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="comptes_x_"))
cx.FICHIER = TMP / "comptes_x.json"
cx.identite = lambda gid, uid: {"pseudo": "lumiere0562", "numero": 11, "models": ["emma"]} \
    if uid == "111111111111111111" else {"pseudo": "", "numero": None, "models": []}

ECHECS = []


def check(nom, ok, detail=""):
    print(("  ok  " if ok else "ECHEC ") + nom + ("" if ok else f"  → {detail!r}"))
    if not ok:
        ECHECS.append(nom)


G, U1, U2 = cx.POLE_TWITTER_FR_ID, "111111111111111111", "222222222222222222"

# ── pseudos ──
for brut, attendu in [("monpseudo", "monpseudo"), ("@Mon_Pseudo", "Mon_Pseudo"),
                      ("https://x.com/emmacutie?s=21&t=abc", "emmacutie"),
                      ("https://twitter.com/@emma_c/status/12", "emma_c"),
                      ("x.com/emma", "emma"), ("https://x.com/home", ""),
                      ("https://instagram.com/emma", ""), ("un pseudo trop long pour x", "un"),
                      ("abcdefghijklmnopq", ""), ("", ""), ("emma:motdepasse", "emma")]:
    check(f"pseudo_x({brut!r})", cx.pseudo_x(brut) == attendu, cx.pseudo_x(brut))

# ── jeton ──
check("hors serveur : pas de lien", cx.lien("123", U1) == "")
j1 = cx.jeton_de(G, U1)
check("jeton créé, stable", j1 and cx.jeton_de(G, U1) == j1)
check("lien sous /mes-comptes/x/", cx.lien(G, U1).endswith("/mes-comptes/x/" + j1), cx.lien(G, U1))
j2 = cx.jeton_de(G, U2)
check("un jeton par VA", j2 and j2 != j1)

# ── la page et ses routes ──
from flask import Flask    # noqa: E402
app = Flask(__name__)
ACCES = {"ok": False}
cx.register(app, {"acces_complet": lambda: ACCES["ok"]})
c = app.test_client()
r = c.get(f"/mes-comptes/x/{j1}")
h = r.get_data(as_text=True)
check("page 200", r.status_code == 200)
check("page : nom, numéro, model", "@lumiere0562" in h and "Twitter VA 11" in h and "Emma" in h)
check("page : no-store, noindex", "no-store" in r.headers.get("Cache-Control", "")
      and "noindex" in r.headers.get("X-Robots-Tag", ""))
check("jeton faux : 404", c.get("/mes-comptes/x/nimportequoi").status_code == 404)
check("POST jeton faux : 404", c.post("/mes-comptes/x/nimportequoi/ajouter_un",
                                      data={"pseudo": "a"}).status_code == 404)

r = c.post(f"/mes-comptes/x/{j1}/ajouter_un", data={
    "pseudo": "https://x.com/emmacutie?s=21", "mdp": "S3cret!", "deuxfa": "ABCD EFGH", "mail": "e@x.fr"})
j = r.get_json()
check("ajout par lien", j["ok"] and j["total"] == 1 and "@emmacutie" in j["liste"], j)
check("le secret ne ressort pas", "S3cret!" not in r.get_data(as_text=True)
      and "ABCD EFGH" not in c.get(f"/mes-comptes/x/{j1}").get_data(as_text=True))
j = c.post(f"/mes-comptes/x/{j1}/ajouter_un", data={"pseudo": "EmmaCutie"}).get_json()
check("doublon refusé et dit", not j["ok"] and "déjà dans ta liste" in j["error"], j)
j = c.post(f"/mes-comptes/x/{j2}/ajouter_un", data={"pseudo": "emmacutie"}).get_json()
check("pseudo d'un autre VA refusé et dit", not j["ok"] and "autre VA" in j["error"], j)
j = c.post(f"/mes-comptes/x/{j1}/ajouter_un", data={"pseudo": "https://x.com/home"}).get_json()
check("pseudo illisible refusé", not j["ok"] and j["total"] == 1, j)
j = c.post(f"/mes-comptes/x/{j1}/ajouter", data={
    "comptes": "deux\n@trois\nhttps://x.com/quatre\nemmacutie\n!!!\ncinq:mdp\n"}).get_json()
check("collage : 4 ajoutés, 1 doublon, 1 illisible, tout dit",
      j["ok"] and j["total"] == 5 and "4 comptes ajoutés" in j["msg"] and "déjà dans ta liste" in j["msg"]
      and "1 ligne illisible" in j["msg"] and "seul le pseudo" in j["msg"], j)

d = json.loads(cx.FICHIER.read_text())
a = next(x for x in d["vas"][f"{G}:{U1}"]["comptes"] if x["username"] == "emmacutie")
j = c.post(f"/mes-comptes/x/{j1}/modifier", data={"compte_id": a["id"], "pseudo": "emmacutie",
                                                 "mdp": "", "note": "neuf"}).get_json()
d = json.loads(cx.FICHIER.read_text())
a = next(x for x in d["vas"][f"{G}:{U1}"]["comptes"] if x["username"] == "emmacutie")
check("modifier : champ vide = inchangé", j["ok"] and a["password"] == "S3cret!" and a["notes"] == "neuf", a)
j = c.post(f"/mes-comptes/x/{j2}/modifier", data={"compte_id": a["id"], "mdp": "vol"}).get_json()
check("un autre jeton ne modifie pas ce compte", not j["ok"])
j = c.post(f"/mes-comptes/x/{j2}/retirer", data={"compte_id": a["id"]}).get_json()
check("un autre jeton ne retire pas ce compte", not j["ok"])
j = c.post(f"/mes-comptes/x/{j1}/retirer", data={"compte_id": a["id"]}).get_json()
d = json.loads(cx.FICHIER.read_text())
f = d["vas"][f"{G}:{U1}"]
check("retirer : sorti de la liste, gardé dans retires",
      j["ok"] and j["total"] == 4 and [x["username"] for x in f["retires"]] == ["emmacutie"]
      and f["retires"][0]["password"] == "S3cret!", f["retires"])
check("journal tenu", [x["action"] for x in f["journal"]] == ["ajout", "ajout", "modif", "retrait"], f["journal"])
check("nombre()", cx.nombre(G, U1) == 4 and cx.nombre(G, U2) == 0)

# plafond du jour
cx.PLAFONDS["ajout"] = 6
j = c.post(f"/mes-comptes/x/{j1}/ajouter", data={"comptes": "p1\np2\np3"}).get_json()
check("plafond : 1 ajouté, 2 refusés, dit", j["ajoutes"] == 1 and "2 en trop" in j["msg"], j)
cx.PLAFONDS["ajout"] = 120

# ── dashboard ──
check("dashboard refusé sans accès complet", c.get("/twitter/comptes").status_code == 403)
ACCES["ok"] = True
c.post(f"/mes-comptes/x/{j1}/ajouter_un", data={"pseudo": "avecmdp", "mdp": "<b>&'x"})
j = c.get("/twitter/comptes").get_json()
h = j["html"]
check("dashboard : le VA, son marché, ses comptes", j["ok"] and "@lumiere0562" in h
      and "data-twm='fr'" in h and "https://x.com/deux" in h and "POLE TWITTER FR" in h, h[:300])
check("dashboard : VA sans compte absent", f"VA {U2}" not in h)
check("dashboard : mot de passe échappé", "&lt;b&gt;&amp;&#x27;x" in h and "<b>&'x" not in h)
check("coquille sans secret", "avecmdp" not in cx.ecran_complet("Aucun") and "twx-zone" in cx.ecran_complet("Aucun"))

# ── menu Discord ──
import tickets_discord as td    # noqa: E402
td._fiche = lambda gid, uid: {"salon": "1"}
s = td._section_comptes_x(G, U1)
check("menu : section avec le nombre et un bouton lien",
      s and "6 comptes enregistrés" in s["components"][0]["content"]
      and s["accessory"]["style"] == 5 and s["accessory"]["url"].endswith(j1), s)
s2 = td._section_comptes_x(G, U2)
check("menu : « Ajouter » sans compte", s2 and s2["accessory"]["label"] == "Ajouter"
      and "Pas encore de compte" in s2["components"][0]["content"], s2)
check("menu : rien sur TRUST TWITTER", td._section_comptes_x(td.TWITTER_ID, U1) is None)
td._fiche = lambda gid, uid: {"parti": True}
check("menu : rien pour un VA parti", td._section_comptes_x(G, U1) is None)

print()
print("TOUT EST BON" if not ECHECS else f"{len(ECHECS)} ECHEC(S) : {ECHECS}")
sys.exit(1 if ECHECS else 0)
