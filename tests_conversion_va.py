"""Vérifications de conversion_va (colonne « Conversion » des stats TRUST).

  1. Le relevé : seuls les abonnés arrivés par un lien de suivi entrent ; le
     jour est celui de Paris ; rien n'est retiré d'un passage à l'autre.
  2. « Parle » : un seul message du fan suffit, même derrière 200 messages
     de la model ; MyPuls muet = pas de réponse, jamais « muet ».
  3. Le taux : sur la période et les liens demandés ; « — » (None) tant que
     moins de 80 % des abonnés de la période ont été relus.
  4. Un abonné qui a parlé n'est plus relu ; un muet récent l'est, un vieux non.
  5. La page du VA : colonne « Conversion », clics des pays du tracking
     (17), Threads laissé à ses pays de paie.
  6. Rien d'écrit dans le vrai data/.

Lancer depuis la racine du dépôt : python tests_conversion_va.py
"""
from __future__ import annotations

import datetime as dt
import io
import os
import pathlib
import sys
import tempfile

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
os.chdir(BOT)
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

OK, KO = [], []


def check(label, cond, detail=""):
    (OK if cond else KO).append(label)
    print(("OK   " if cond else "FAIL ") + label + ("" if cond else f"  [{str(detail)[:300]}]"))


import conversion_va as cv
import mypuls
import podium_discord as pod

VRAI = cv.FICHIER
AVANT = VRAI.stat().st_mtime if VRAI.exists() else None
TMP = pathlib.Path(tempfile.mkdtemp(prefix="conversion_va_"))
cv.FICHIER = TMP / "conversion_va.json"
cv._ETAT = None
JOUR = dt.date(2026, 12, 4)
pod._aujourdhui = lambda: JOUR

# ─── un faux MyPuls ──────────────────────────────────────────────────────
FANS = [  # (fan_id, code, abonné le, messages : liste de « from »)
    (1, "c130", "2026-12-01T10:00:00+01:00", ["creator", "fan"]),
    (2, "c130", "2026-12-02T10:00:00+01:00", ["creator"]),
    (3, "c130", "2026-12-03T23:30:00+00:00", []),                 # 00 h 30 à Paris : le 04/12
    (4, "c131", "2026-12-02T10:00:00+01:00", ["fan"]),
    (5, None, "2026-12-02T10:00:00+01:00", ["fan"]),              # sans lien de suivi
    (6, "c130", "2026-10-01T10:00:00+02:00", ["creator"] * 250 + ["fan"]),   # le fan a écrit il y a longtemps
    (7, "c040", "2026-12-02T10:00:00+01:00", ["creator"]),
]
APPELS = []
PANNE = set()


def _api_get(chemin, params=None, _essai=0):
    APPELS.append(chemin)
    params = params or {}
    if chemin in PANNE:
        return {"ok": False, "error": "panne"}
    if chemin.endswith("/fans"):
        page, pp = int(params.get("page", 1)), 3            # 3 par page : la pagination est suivie
        tranche = FANS[(page - 1) * pp: page * pp]
        return {"ok": True, "data": {"data": [{"fan_id": f, "tracking_code": c, "subscribed_at": s}
                                              for f, c, s, _m in tranche],
                                     "pagination": {"has_more": page * pp < len(FANS)}}}
    fid = int(chemin.split("/")[3])
    msgs = list(reversed(next(m for f, _c, _s, m in FANS if f == fid)))      # du plus récent au plus ancien
    debut = int(params.get("before") or 0)
    page = msgs[debut: debut + 200]
    suite = debut + 200 if debut + 200 < len(msgs) else None
    return {"ok": True, "data": {"data": [{"from": x} for x in page], "next_before": suite and str(suite)}}


mypuls.api_get = _api_get

print("1. Le relevé")
note = cv.passage(pause=0)
f = cv._fans(3992)
check("seuls les abonnés à lien de suivi entrent (6 sur 7)", sorted(f) == ["1", "2", "3", "4", "6", "7"], sorted(f))
check("le jour est celui de Paris (23 h 30 UTC le 03 = le 04)", f["3"][1] == "2026-12-04", f["3"])
check("« c040 » est le lien 40", f["7"][0] == "40", f["7"])
check("le passage dit ce qu'il a fait", "6 abonnés avec lien de suivi" in note and "0 jamais relues" in note, note)
check("écrit dans son fichier, de façon lisible", cv.safe_json.load(cv.FICHIER, {}).get("createurs", {}).get("3992"))

print("2. « Parle »")
check("un message du fan suffit", f["1"][2] == 1 and f["4"][2] == 1)
check("que des messages de la model, ou aucun : muet", f["2"][2] == 0 and f["3"][2] == 0 and f["2"][3] > 0)
check("un message du fan derrière 250 de la model est retrouvé", f["6"][2] == 1, f["6"])
PANNE.add("creators/3992/fans/2/messages")
check("MyPuls muet : pas de réponse, jamais « muet »", cv._a_parle(3992, "2", 0) is None)
PANNE.clear()

print("3. Le taux")
check("liens 130, du 01 au 04/12 : 1 sur 3", abs(cv.taux(["130"], "2026-12-01", "2026-12-04") - 100 / 3) < 1e-9,
      cv.taux(["130"], "2026-12-01", "2026-12-04"))
check("la période est respectée (le 01/12 seul : 100 %)", cv.taux(["c130"], "2026-12-01", "2026-12-01") == 100.0)
check("plusieurs liens s'additionnent (130 + 131 : 2 sur 4)", cv.taux(["130", "131"], "2026-12-01", "2026-12-04") == 50.0)
check("aucun abonné sur la période, lien inconnu ou autre model : None",
      cv.taux(["130"], "2026-11-01", "2026-11-05") is None and cv.taux(["999"], "2026-12-01", "2026-12-04") is None
      and cv.taux([], "2026-12-01", "2026-12-04") is None
      and cv.taux(["130"], "2026-12-01", "2026-12-04", createur="emy.brw") is None)
for i in range(10, 20):                                     # 10 abonnés neufs, pas encore relus
    f[str(i)] = ["131", "2026-12-03", 0, 0]
check("moins de 80 % relus : None, pas un taux sur un échantillon",
      cv.taux(["131"], "2026-12-01", "2026-12-04") is None, cv.detail(["131"], "2026-12-01", "2026-12-04"))
for i in range(10, 20):
    f.pop(str(i))

print("4. Qui est relu")
APPELS.clear()
cv.passage(pause=0)
check("juste après : personne n'est relu (les muets attendent 6 h, ceux qui parlent sont acquis)",
      not [a for a in APPELS if a.endswith("/messages")], APPELS)
f["2"][3] -= 7 * 3600
f["7"][3] -= 7 * 3600
f["6"][2], f["6"][1], f["6"][3] = 0, "2026-10-01", f["6"][3] - 7 * 3600     # vieux muet déjà relu
APPELS.clear()
cv.passage(pause=0)
relus = sorted(a.split("/")[3] for a in APPELS if a.endswith("/messages"))
check("6 h après : les muets récents sont relus, pas le vieux ni ceux qui parlent", relus == ["2", "7"], relus)
PANNE.add("creators/3992/fans")
note = cv.passage(pause=0)
check("liste des abonnés illisible : dit, et rien n'est perdu",
      "illisible" in note and len(cv._fans(3992)) == 6, note)
PANNE.clear()

print("5. La page du VA")
import liens_va
import stats_va as sv
check("Instagram et Twitter : les pays qui gardent le tracking (17, dont US, GB, FR)",
      set(sv._pays_comptes(sv.AGENCY_IG_ID)) == set(liens_va.PAYS_OF_OUVERTS) == set(sv._pays_comptes(sv.TWITTER_ID))
      and len(sv._pays_comptes(sv.AGENCY_IG_ID)) == 17, sv._pays_comptes(sv.AGENCY_IG_ID))
check("Threads : ses pays de paie, inchangés", sv._pays_comptes(sv.THREADS_ID) is None)
check("la conversion d'un VA : ses liens de Lia sur la période",
      abs(sv._conversion(["https://onlyfans.com/liasxcret/c130"], "2026-12-01", "2026-12-04") - 100 / 3) < 1e-9)
check("un lien d'une autre model n'est pas compté",
      sv._conversion(["https://onlyfans.com/autre/c130"], "2026-12-01", "2026-12-04") is None)
d = {"numero": 108, "pseudo": "x", "du": "2026-12-01", "au": "2026-12-04", "us": 5, "glob": 9, "infloww": 3,
     "subs": 3, "cvr": 10.0, "par_sub": 1.0, "gagne": 2.1, "communs": [], "gid": sv.AGENCY_IG_ID, "paiement": {},
     "conversion": 100 / 3}
h = sv.page_html(d, "t", JOUR)
check("colonnes : « Clics comptés GMS » et « Conversion », plus de « Clics US »",
      "<th>Clics comptés GMS</th>" in h and "<th>Conversion</th>" in h and "Clics US" not in h)
check("le pourcentage seul, sans explication", "<td>33,33 %</td>" in h and "message" not in h.lower()
      and "parle" not in h.lower(), h[h.find("<tbody"):][:600])
check("pas encore lisible : —", "<td>—</td>" in sv.page_html(dict(d, conversion=None), "t", JOUR))
check("Threads garde « Clics US·UK·CA GMS »", "Clics US·UK·CA GMS" in sv.page_html(dict(d, gid=sv.THREADS_ID), "t", JOUR))

print("6. Isolation")
check("rien écrit dans le vrai data/", (VRAI.stat().st_mtime if VRAI.exists() else None) == AVANT)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
if KO:
    print("ECHECS :")
    for k in KO:
        print("  - " + k)
print("=" * 70)
sys.exit(1 if KO else 0)
