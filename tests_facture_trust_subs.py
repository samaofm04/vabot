# -*- coding: utf-8 -*-
"""tests_facture_trust_subs.py — la paie au sub des VA TRUST dans les comptes.

Propriétaire, 19/12/2026, en faisant les comptes : « c'est possible que le
paiement des VA je puisse le mettre ici, c'est un paiement au sub », puis
devant la liste « Forme » : « ici tu rajoutes un trust twitter et trust
instagram ».

Ce que ce fichier prouve, sans réseau et sans rien écrire dans data/ (seules
les réponses de stats_va.paie_au_sub et la liste des VA sont simulées) :
  1. une ligne « TRUST TWITTER » vaut la somme du Gagné de SES VA, quinzaine
     par quinzaine ; « TRUST INSTAGRAM » ne compte pas les VA de Twitter ;
  2. un VA illisible est dénombré, pas compté à 0 en silence ; un VA sans
     tracking n'est pas une panne ;
  3. MyPuls muet : le dernier total connu reste (jamais un faux 0), et la
     boucle des VA n'est pas lancée ;
  4. un mois clos entièrement lu est figé ; un mois futur vaut 0 ;
  5. les deux formes passent la validation, forcées en dépense, et la page les
     propose (JavaScript valide).

Lancement : python tests_facture_trust_subs.py
"""
from __future__ import annotations

import datetime as dt
import io
import pathlib
import subprocess
import sys
import tempfile

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

FAILS = []
OK = 0


def check(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print(f"  ok   {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} : {str(detail)[:300]}")


import facture_web as F                                    # noqa: E402
import podium_discord as pod                               # noqa: E402
import stats_trust                                         # noqa: E402
import stats_va as sv                                      # noqa: E402

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="facture_trust_"))
F.FACTURE_FILE = _TMP / "facture.json"
F._MYPULS_CACHE_FILE = _TMP / "facture_mypuls_cache.json"
F._MYPULS_MONTH_CACHE = {"__test__": 1}     # non vide : le vrai fichier n'est pas relu
F._live_eur_usd = lambda: 1.1

JOUR = dt.date(2026, 12, 19)
F._cur_month = lambda: JOUR.strftime("%Y-%m")
pod._aujourdhui = lambda: JOUR
TW, IG = sv.TWITTER_ID, sv.AGENCY_IG_ID
GENS = [{"gid": TW, "uid": "1", "code": "tw", "plateforme": "Twitter", "numero": 1, "pseudo": "a"},
        {"gid": TW, "uid": "2", "code": "tw", "plateforme": "Twitter", "numero": 2, "pseudo": "b"},
        {"gid": TW, "uid": "3", "code": "tw", "plateforme": "Twitter", "numero": 3, "pseudo": "c"},
        {"gid": IG, "uid": "9", "code": "ig", "plateforme": "Instagram", "numero": 9, "pseudo": "z"}]
stats_trust.personnes = lambda: (list(GENS), [])
#   (serveur, VA, premier jour de la quinzaine) -> (subs, gagné)
PAIE = {(TW, "1", "2026-12-01"): (100, 100.0), (TW, "1", "2026-12-16"): (40, 40.0),
        (TW, "2", "2026-12-01"): (7, 7.0), (TW, "2", "2026-12-16"): (0, 0.0),
        (IG, "9", "2026-12-01"): (30, 30.0), (IG, "9", "2026-12-16"): (5, 5.5)}
ILLISIBLES = set()
MYPULS = {"muet": False}
APPELS = {"paie": 0, "bornes": []}


def _paie(gid, uid, d0, d1):
    APPELS["paie"] += 1
    APPELS["bornes"].append((d0, d1))
    if (gid, uid) in ILLISIBLES:
        return {"subs": None, "gagne": None, "sans_tracking": False}
    if (gid, uid, d0) not in PAIE:
        return {"subs": None, "gagne": None, "sans_tracking": True}     # le VA 3 : pas de tracking
    n, g = PAIE[(gid, uid, d0)]
    return {"subs": n, "gagne": g, "sans_tracking": False}


sv.paie_au_sub = _paie
pod._lire_mypuls = lambda du, au, forcer=False: (None, "HTTP 503") if MYPULS["muet"] else ({}, "")


def vider():
    F._TRUST_SUBS_CACHE.clear()


print("1. Le total d'un serveur")
tw = F._trust_subs_month("trust_tw", "2026-12")
check("TRUST TWITTER : la somme du Gagné de ses VA sur le mois (100 + 40 + 7)",
      tw["usd"] == 147.0 and tw["subs"] == 147, tw)
check("une rangée par quinzaine, la seconde arrêtée à aujourd'hui",
      [(q["du"], q["au"], q["subs"], q["usd"]) for q in tw["quinzaines"]]
      == [("2026-12-01", "2026-12-15", 107, 107.0), ("2026-12-16", "2026-12-19", 40, 40.0)], tw["quinzaines"])
check("VA à payer : ceux qui ont gagné quelque chose (2), le VA sans tracking à part",
      tw["va"] == 2 and tw["sans_tracking"] == 1 and tw["illisibles"] == 0, tw)
ig = F._trust_subs_month("trust_ig", "2026-12")
check("TRUST INSTAGRAM : seulement ses VA (30 + 5,50)", ig["usd"] == 35.5 and ig["subs"] == 35 and ig["va"] == 1, ig)
_n = APPELS["paie"]
F._trust_subs_month("trust_tw", "2026-12")
check("gardé dix minutes : pas de relecture à chaque ouverture de la page", APPELS["paie"] == _n)

print("2. Rien d'écarté en silence")
vider()
ILLISIBLES.add((TW, "2"))
tw2 = F._trust_subs_month("trust_tw", "2026-12")
check("un VA illisible : dénombré, le reste compté (140 $)", tw2["usd"] == 140.0 and tw2["illisibles"] == 1
      and not tw2["erreur"], tw2)
ILLISIBLES.clear()

print("3. MyPuls muet")
vider()
bon = F._trust_subs_month("trust_tw", "2026-12")
F._TRUST_SUBS_CACHE[("trust_tw", "2026-12")] = (0.0, bon)        # lecture périmée
MYPULS["muet"] = True
_n = APPELS["paie"]
muet = F._trust_subs_month("trust_tw", "2026-12")
check("le dernier total connu reste, marqué « ancien », avec la raison",
      muet["usd"] == 147.0 and muet["ancien"] and "MyPuls" in muet["erreur"], muet)
check("la boucle des VA n'est pas lancée sur une source muette", APPELS["paie"] == _n)
vider()
neuf = F._trust_subs_month("trust_ig", "2026-12")
check("sans lecture d'avant : 0 $ AVEC l'erreur, pas un 0 muet", neuf["usd"] == 0.0 and neuf["erreur"]
      and not neuf["ancien"], neuf)
MYPULS["muet"] = False

print("4. Mois clos, mois futur")
vider()
PAIE[(TW, "1", "2026-11-01")] = (50, 50.0)
PAIE[(TW, "1", "2026-11-16")] = (20, 20.0)
nov = F._trust_subs_month("trust_tw", "2026-11")
check("novembre : deux quinzaines entières (01→15, 16→30)",
      nov["usd"] == 70.0 and [(q["du"], q["au"]) for q in nov["quinzaines"]]
      == [("2026-11-01", "2026-11-15"), ("2026-11-16", "2026-11-30")], nov)
vider()
PAIE[(TW, "1", "2026-11-01")] = (999, 999.0)                    # la source change après coup
fige = F._trust_subs_month("trust_tw", "2026-11")
check("mois clos entièrement lu : figé sur disque (70 $ malgré la source qui bouge)",
      fige["usd"] == 70.0 and fige["fige"], fige)
vider()
ILLISIBLES.add((TW, "1"))
PAIE[(TW, "2", "2026-10-01")] = (3, 2.1)
PAIE[(TW, "2", "2026-10-16")] = (0, 0.0)
octo = F._trust_subs_month("trust_tw", "2026-10")
ILLISIBLES.clear()
check("mois clos avec un VA illisible : PAS figé (il sera relu)",
      octo["illisibles"] == 1 and F._pcache_get("2026-10|__trust_tw__") is None, octo)
vider()
jan = F._trust_subs_month("trust_tw", "2027-01")
check("mois futur : 0 $, aucune lecture", jan["usd"] == 0.0 and not jan["quinzaines"] and not jan["erreur"], jan)

print("5. La ligne dans les comptes")
vider()
l = F._sanitize_line({"label": "VA TRUST TWITTER", "type": "rev", "cat": "va", "form": "trust_tw"})
check("forme acceptée, forcée en dépense", l["form"] == "trust_tw" and l["type"] == "exp", l)
check("une forme inconnue retombe sur « fixe »", F._sanitize_line({"form": "trust_xx"})["form"] == "fixed")
l2 = F._sanitize_line({"label": "VA TRUST INSTAGRAM", "cat": "va", "form": "trust_ig"})
F._save({"settings": {}, "months": {"2026-12": {"lines": [l, l2]}}})
st = F.compute_state("2026-12")
lignes = {x["form"]: x for x in st["lines"]}
check("le mois compte les deux lignes en dépenses (147 + 35,50)",
      lignes["trust_tw"]["usd"] == 147.0 and lignes["trust_ig"]["usd"] == 35.5
      and abs(st["totals"]["exp"] - 182.5) < 0.005, (st["totals"], {k: v["usd"] for k, v in lignes.items()}))
check("le détail part vers la page (serveur, quinzaines)",
      lignes["trust_tw"]["trust_subs"]["serveur"] == "TRUST TWITTER"
      and len(lignes["trust_tw"]["trust_subs"]["quinzaines"]) == 2, lignes["trust_tw"].get("trust_subs"))
js = (BOT / "facture_app.js").read_text(encoding="utf-8")
check("la liste « Forme » propose les deux serveurs",
      'value="trust_tw"' in js and 'value="trust_ig"' in js and "TRUST TWITTER · paie au sub" in js)
try:
    r = subprocess.run(["node", "--check", str(BOT / "facture_app.js")], capture_output=True, text=True, timeout=60)
    check("facture_app.js : JavaScript valide", r.returncode == 0, r.stderr)
except FileNotFoundError:
    print("  --   node absent : JavaScript non vérifié")

print("=" * 70)
print(f"RESULTAT : {OK} OK / {len(FAILS)} ECHEC(S)")
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
