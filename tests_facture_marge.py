# -*- coding: utf-8 -*-
"""tests_facture_marge.py — « Par model » dans la Facture (facture_marge.py).

Sans réseau, sans lire ni écrire data/ : Facture et réglages dans un dossier
temporaire, revenus et factures CRM de MyPuls simulés.

  1. chaque coût va au bon compte, et le tableau retombe sur le bénéfice ;
  2. les frais CRM : proposés sur le nom exact, jamais appliqués seuls, et le
     rattachement tient quand le mois suivant change tous les ids ;
  3. ce qui fausse une marge se voit (revenu compté 2 fois, 2 paies model) ;
  4. le mode essai, les droits, un fichier abîmé ;
  5. la page (HTML et JavaScript rendus).

Lancement : python tests_facture_marge.py
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
OK, FAILS = 0, []


def check(nom, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print(f"  ok   {nom}")
    else:
        FAILS.append(nom)
        print(f"  FAIL {nom} : {str(detail)[:400]}")


import facture_marge as M                                  # noqa: E402
import facture_web as F                                    # noqa: E402
import safe_json                                           # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="facture_marge_"))
F.DATA_DIR = TMP
F.FACTURE_FILE = TMP / "facture.json"
F._MYPULS_CACHE_FILE = TMP / "cache.json"
F._MYPULS_MONTH_CACHE = {"__test__": 1}
F._live_eur_usd_src = lambda: (1.0, "cache")
F._cur_month = lambda: "2026-12"
M.FICHIER = TMP / "facture_marge.json"
CA = {1: 1000.0, 2: 333.33, 3: 0.0}
F._mypuls_month_amount = lambda model, month, cid=None: (
    CA[cid], "USD", True, {"api": True, "creator_id": cid, "api_configured": True})
F._mypuls_crm_detail = lambda m: [{"compte": "Lola ღ · OnlyFans", "eur": 30.0, "n": 1},
                                  {"compte": "Lola ღ · MYM", "eur": 20.0, "n": 1},
                                  {"compte": "Zoe · MYM", "eur": 5.0, "n": 1}]


def rev(i, cid, cat, nom, model="Lola ღ"):
    return {"id": i, "type": "rev", "cat": cat, "form": "mypuls", "label": nom,
            "mypuls_model": model, "mypuls_creator_id": cid, "freq": "monthly"}


def exp(i, cat, nom, **k):
    return dict({"id": i, "type": "exp", "cat": cat, "form": "fixed", "label": nom, "freq": "monthly"}, **k)


LIGNES = [
    rev("rrr1", 1, "rev_of", "OF Lola"), rev("rrr2", 2, "rev_mym", "Emma", "Emmabrn"),
    rev("rrr3", 3, "rev_mym", "Aimee", "Aimee"),
    exp("m1", "model", "Paye Lola", form="pct", pct=35, pct_of="line:rrr1"),
    exp("c1", "chatter", "Chatteurs", form="pct", pct=7.77, pct_of="lines:rrr1,rrr2,rrr3"),
    exp("c2", "chatter", "Manager", form="pct", pct=1, pct_of="rev_total"),
    exp("o1", "app", "PAXUM", form="pct", pct=2, pct_of="line:rrr2"),
    exp("m2", "model", "EMMA FIXE", amount=100),
    exp("v1", "va", "VA (Emma)", amount=50),
    exp("v2", "va", "VA au %", form="pct", pct=1, pct_of="line:rrr1"),
    exp("a1", "app", "GMS", amount=40),
    exp("x1", "chatter", "Base partie", form="pct", pct=5, pct_of="lines:zzz9"),
    exp("k0", "app", "Frais CRM MyPuls", form="mypuls_crm"),
]


def poser(lignes, mois="2026-12"):
    F._save({"settings": {}, "months": {mois: {"lines": json.loads(json.dumps(lignes))}}})


def par_nom(m):
    return {c["nom"]: c for c in m["comptes"]}


print("1. Chaque coût au bon compte")
poser(LIGNES)
st = F.compute_state("2026-12")
m = M.calculer(st)
c = par_nom(m)
check("la paie de la model va en entier à son compte", c["OF Lola"]["model"] == 350.0 and c["Emma"]["model"] == 0, c)
check("le chatting est réparti au prorata des revenus (7,77 % + 1 %)",
      c["OF Lola"]["chatting"] == 87.7 and abs(c["Emma"]["chatting"] - 29.23) < 0.011, c)
check("un frais en % d'un compte (Paxum) suit ce compte", c["Emma"]["autres"] == 6.67, c["Emma"])
check("le Marketing reste à part, même en % d'un compte", m["marketing"] == 60.0, m["marketing"])
check("le reste est dans « non réparti », nommé",
      {"GMS", "EMMA FIXE", "Base partie"} <= {x["nom"] for x in m["reste"]}, m["reste"])
check("le tableau retombe au centime sur le bénéfice de la Facture",
      m["ecart"] == 0 and m["net"] == st["totals"]["net"], (m["net"], st["totals"]["net"]))
check("un compte à 0 $ est nommé, pas effacé", m["vides"] == ["Aimee"], m["vides"])
check("une paie model manquante se voit", c["Emma"]["sans_paie"] and not c["OF Lola"]["sans_paie"])
check("une dépense en % sans base n'est pas déplaçable",
      next(x for x in m["reste"] if x["nom"] == "Base partie").get("fige"))
_faux = [(1, [1, 1, 1]), (100, [1, 1, 1]), (-7, [3, 5]), (12345, [10, 0, 7, 3]), (5, [9, 0])]
check("le partage ne perd aucun centime", all(sum(M._partager(t, p)) == t for t, p in _faux))
check("aucune part pour un compte à 0 $", M._partager(5, [9, 0]) == [5, 0])

print("2. Les frais CRM")
crm = {x["nom"]: x for x in m["reste"] if x["crm"]}
check("nom exact + plateforme : proposé, pas appliqué",
      crm["Lola ღ · OnlyFans"].get("propose") == "mp:1" and c["OF Lola"]["autres"] == 0, crm)
check("même nom sur l'autre plateforme, compte inconnu : rien de proposé",
      "propose" not in crm["Lola ღ · MYM"] and "propose" not in crm["Zoe · MYM"], crm)
M.rattacher({"crm:Lola ღ · OnlyFans": "mp:1", "ligne:model|EMMA FIXE": "mp:2"})
m2 = M.calculer(st, M._reglages()["choix"])
c2 = par_nom(m2)
check("rattaché : le CRM pèse sur Lola OF, le fixe sur Emma",
      c2["OF Lola"]["autres"] == 30.0 and c2["Emma"]["model"] == 100.0 and not c2["Emma"]["sans_paie"], c2)
check("le total ne bouge pas", m2["ecart"] == 0 and m2["net"] == m["net"])
suivant, _ = F._carry_lines(F._load()["months"]["2026-12"]["lines"], "2027-01")
poser(suivant, "2027-01")
m3 = M.calculer(F.compute_state("2027-01"), M._reglages()["choix"])
check("mois suivant, ids neufs : le rattachement tient",
      not {l["id"] for l in suivant} & {l["id"] for l in LIGNES}
      and par_nom(m3)["OF Lola"]["autres"] == 30.0 and m3["ecart"] == 0, par_nom(m3))
M.rattacher({"crm:Lola ღ · OnlyFans": ""})
r = next(x for x in M.calculer(st, M._reglages()["choix"])["reste"] if x["nom"] == "Lola ღ · OnlyFans")
check("détaché par lui : plus jamais reproposé", "propose" not in r, r)
r = next(x for x in M.calculer(st, {"crm:Zoe · MYM": "mp:99"})["reste"] if x["nom"] == "Zoe · MYM")
check("rattaché à un compte absent ce mois : non réparti, et dit", r.get("absent"), r)

print("3. Ce qui fausse une marge")
poser([dict(rev("rrr0", 1, "model", "Paye Lola (30%)"), cat="model")] + LIGNES)
st4 = F.compute_state("2026-12")
m4 = M.calculer(st4)
c4 = par_nom(m4)
check("deux lignes de revenu du même compte MyPuls : dit, sous le bon nom",
      "revenu compté 2 fois" in c4["OF Lola"]["alertes"] and m4["ecart"] == 0, m4["comptes"])
poser(LIGNES + [exp("m9", "model", "Paye bis", form="pct", pct=30, pct_of="lines:rrr1")])
c5 = par_nom(M.calculer(F.compute_state("2026-12")))
check("deux paies model sur le même compte : dit", c5["OF Lola"]["alertes"] == ["2 paies model : 35 % + 30 %"],
      c5["OF Lola"])
poser([])
check("mois vide : rien, sans planter", M.calculer(F.compute_state("2026-12"))["comptes"] == [])
poser(LIGNES)

_eur = F._live_eur_usd_src
F._live_eur_usd_src = lambda: (1.0833, "cache")
poser([{"id": f"fix{i}", "type": "rev", "cat": "rev_other", "form": "fixed", "label": f"Virement {i}",
        "amount": 10.07, "currency": "EUR", "freq": "monthly"} for i in range(7)])
_st7 = F.compute_state("2026-12")
m7 = M.calculer(_st7)
check("sept revenus en EUR : l'arrondi existe mais n'est pas une alerte",
      m7["net"] != _st7["totals"]["net"] and m7["ecart"] == 0, (m7["net"], _st7["totals"]["net"]))
check("un vrai écart reste dit", M.calculer(dict(_st7, totals={"net": _st7["totals"]["net"] - 5}))["ecart"] > 4)
check("un « Autre revenu » n'est pas dit « sans paie model »", not any(x["sans_paie"] for x in m7["comptes"]))
poser([{"id": f"v{i}", "type": "rev", "cat": "rev_other", "form": "fixed", "label": "Virement",
        "amount": 10, "currency": "USD", "freq": "monthly"} for i in range(2)])
_v = M.calculer(F.compute_state("2026-12"))["comptes"]
check("deux virements du même nom ne sont pas un doublon", _v[0]["revenu"] == 20.0 and not _v[0]["alertes"], _v)
F._live_eur_usd_src = _eur
poser(LIGNES)

print("4. Essai, droits, fichier abîmé")
from flask import Flask, session                           # noqa: E402

faux = types.ModuleType("web_upload")
faux._est_proprietaire = lambda: session.get("username") == "samaali"
faux._load_web_users = lambda: {"andy": {"role": "admin"}, "va": {"role": "compta"}}
faux._role_allowed_tabs = lambda r: None if r in ("owner", "admin") else ["facture"]
sys.modules["web_upload"] = faux
import os                                                  # noqa: E402
os.environ["VABOT_BANC_ESSAI"] = "1"
F._autofill_months = lambda *a: 0
app = Flask("t")
app.secret_key = "t"
F.register(app, lambda: bool(session.get("username")))


def client(nom):
    k = app.test_client()
    if nom:
        with k.session_transaction() as s:
            s["username"] = nom
    return k


def etat(nom):
    return client(nom).get("/facture/state?month=2026-12").get_json()


M.FICHIER.unlink()
etat("samaali")          # la première ouverture éclate la ligne CRM par compte (déjà le cas avant)
avant = F.FACTURE_FILE.read_text(encoding="utf-8")
check("sans fichier : essai, le propriétaire voit", etat("samaali")["marge"]["mode"] == "essai")
check("essai : un autre admin ne voit rien, sa Facture marche", "marge" not in etat("andy") and etat("andy")["ok"])


def post(nom, choix):
    return client(nom).post("/facture/marge/rattacher", data={"choix": json.dumps(choix)}).status_code


check("essai : un autre admin ne peut pas rattacher", post("andy", {"ligne:app|GMS": "mp:1"}) == 403)
check("sans session : refusé", post("", {"ligne:app|GMS": "mp:1"}) == 401
      and client("").get("/facture/marge.js").status_code == 401)
check("le propriétaire rattache", post("samaali", {"ligne:app|GMS": "mp:1"}) == 200
      and M._reglages()["choix"] == {"ligne:app|GMS": "mp:1"})
check("clé ou cible inventée : refusée, rien d'écrit",
      post("samaali", {"autre": "mp:1"}) == 400 and post("samaali", {"ligne:app|GMS": "x"}) == 400
      and M._reglages()["choix"] == {"ligne:app|GMS": "mp:1"})
check("la Facture elle-même n'est jamais écrite", F.FACTURE_FILE.read_text(encoding="utf-8") == avant)
M.FICHIER.write_text(json.dumps({"mode": "reel", "choix": {}}), encoding="utf-8")
check("réel : les accès complets voient, pas un rôle restreint qui a l'onglet",
      "marge" in etat("andy") and "marge" not in etat("va"))
for f in TMP.glob("facture_marge.json*"):
    f.write_text("{cassé", encoding="utf-8")
check("réglages abîmés : la Facture s'affiche et le cadre dit l'erreur",
      etat("samaali")["ok"] and etat("samaali")["marge"].get("erreur"), etat("samaali").get("marge"))
check("réglages abîmés : on n'écrit pas par-dessus", post("samaali", {"ligne:app|GMS": "mp:1"}) == 400
      and M.FICHIER.read_text(encoding="utf-8") == "{cassé")
for f in TMP.glob("facture_marge.json*"):
    f.unlink()
M.FICHIER.write_text('{"mode": "essai", "choix": ["x"]}', encoding="utf-8")
check("« choix » abîmé : dit, et pas remis à zéro", etat("samaali")["marge"].get("erreur")
      and post("samaali", {"ligne:app|GMS": "mp:1"}) == 400 and '["x"]' in M.FICHIER.read_text(encoding="utf-8"))
M.FICHIER.unlink()
check("deux fois le même rattachement : un seul", post("samaali", {"ligne:app|L'Été d'\"Éva\"": "mp:1"}) == 200
      and post("samaali", {"ligne:app|L'Été d'\"Éva\"": "mp:1"}) == 200 and len(M._reglages()["choix"]) == 1)
M.FICHIER.unlink()



def mode_vu():
    """« reel » si un autre admin que le proprietaire voit la marge : une liste
    a la place des reglages est une erreur dite au proprietaire, pas un mode."""
    return "reel" if "marge" in etat("andy") else "essai"


# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        safe_json.write(M.FICHIER, {"mode": "reel"})
    M.FICHIER.unlink() if contenu is None else M.FICHIER.write_text(contenu, encoding="utf-8")
    lus = [mode_vu() for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
safe_json.write(M.FICHIER, {"mode": "reel"})
check("fichier sain qui dit reel : reel", mode_vu() == "reel")
for f in M.FICHIER.parent.glob(M.FICHIER.name + "*"):
    f.unlink()
for _ in range(2):
    safe_json.write(M.FICHIER, {"mode": "reel", "choix": {"ligne:app|GMS": "mp:1"}})
M.FICHIER.write_text("{abime", encoding="utf-8")
check("fichier abime : les rattachements sont repris de la copie, pas le mode",
      M._reglages() == {"mode": "essai", "choix": {"ligne:app|GMS": "mp:1"}}, M._reglages())
check("... et en rattacher un autre garde les anciens, sans rallumer",
      post("samaali", {"ligne:app|X": "mp:2"}) == 200 and post("samaali", {"ligne:app|Y": "mp:2"}) == 200
      and M._reglages()["mode"] == "essai" and len(M._reglages()["choix"]) == 3, M._reglages())
for f in TMP.glob("facture_marge.json*"):
    f.unlink()

print("5. La page")
check("la page charge les deux scripts", "/facture/app.js" in F.render_page() and "/facture/marge.js" in F.render_page())
js = client("samaali").get("/facture/marge.js").get_data(as_text=True)
ajs = client("samaali").get("/facture/app.js").get_data(as_text=True)
check("la Facture réserve la place et passe ses données", 'id="fx-marge"' in ajs and "window.FxMargeAttente" in ajs)
# Le cadre est dessiné pour de vrai par node, avec un DOM réduit au nécessaire
banc = """
var zone={innerHTML:'',querySelectorAll:function(){return []}};
global.window={FxMargeAttente:[JSON.parse(process.argv[2]),function(){}]};
global.document={getElementById:function(i){return i==='fx-marge'?zone:null}};
require(process.argv[3]); console.log(zone.innerHTML);
"""
(TMP / "banc.js").write_text(banc, encoding="utf-8")


def dessiner(e):
    p = subprocess.run(["node", str(TMP / "banc.js"), json.dumps(e), str(BOT / "facture_marge.js")],
                       capture_output=True, text=True, timeout=60)
    return p.stdout if p.returncode == 0 else "ERREUR " + p.stderr


try:
    for nom in ("facture_marge.js", "facture_app.js"):
        p = subprocess.run(["node", "--check", str(BOT / nom)], capture_output=True, text=True, timeout=60)
        check(f"{nom} : JavaScript valide", p.returncode == 0, p.stderr)
    h = dessiner(etat("samaali"))
    check("le tableau sort avec ses comptes, sa mention et le bouton CRM",
          all(x in h for x in ("OF Lola", "marge avant marketing", "ESSAI", "Rattacher 1 frais CRM",
                               "Non réparti", "Bénéfice du mois", "À 0 $ : Aimee")), h)
    check("aucun trou dans le rendu", not any(x in h for x in ("undefined", "NaN", "null")), h)
    M.rattacher({"ligne:app|GMS": "mp:99"})
    h = dessiner(etat("samaali"))
    check("compte absent ce mois : dit, et on peut encore détacher",
          'disabled selected>Compte absent ce mois</option><option value="">Non réparti' in h, h)
    accents = etat("samaali")
    accents["marge"]["reste"][0].update(cle="ligne:app|L'Été d'\"Éva\"", nom="L'Été d'\"Éva\"", usd=5, fige=False)
    check("apostrophes, accents et guillemets d'un nom restent dans l'attribut",
          'data-cle="ligne:app|L\'Été d\'&quot;Éva&quot;"' in dessiner(accents), dessiner(accents))
    piege = etat("samaali")
    piege["marge"]["comptes"][0]["nom"] = "<img src=x onerror=1>"
    check("un nom de ligne ne peut pas injecter de HTML", "<img" not in dessiner(piege))
    check("pas de marge pour ce compte : zone vide", dessiner({"ok": True}).strip() == "")
except FileNotFoundError:
    print("  --   node absent : JavaScript non vérifié")

print("=" * 70)
print(f"RESULTAT : {OK} OK / {len(FAILS)} ECHEC(S)")
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
