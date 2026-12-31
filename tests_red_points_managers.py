# -*- coding: utf-8 -*-
"""Red points des managers. MyPuls et Discord sont faux, l'etat est ecrit dans
un dossier temporaire.
    python tests_red_points_managers.py
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import red_points_managers as rp

rp.FICHIER_ETAT = Path(tempfile.mkdtemp()) / "red_points_managers.json"
OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


PARIS = ZoneInfo("Europe/Paris")
T0 = datetime(2026, 12, 31, 10, 0, tzinfo=PARIS)          # shift 8-14
COMPTE = {"id": 1733, "pseudo": "Emmabrn", "platform": "mym"}
MANAGERS = {"ghost_45605": {"affiche": "Ghost", "did": "500", "marches": ["MYM"], "shifts": ["8-14"]},
            "skurt": {"affiche": "Skurt", "did": "600", "marches": ["MYM"], "shifts": ["2-8", "8-14", "14-20", "20-2"]},
            "ozen2.8": {"affiche": "Enzo", "did": "700", "marches": ["OF"], "shifts": ["8-14"]},
            "nuit": {"affiche": "Nuit", "did": "800", "marches": ["MYM"], "shifts": ["20-2"]}}
APPELS = []


def api(m, c, json=None):
    APPELS.append((m, c, json))
    return (200, {"id": "1"})


def mgrs(m, shift="8-14"):
    return lambda marche: rp.managers_du_shift(MANAGERS, marche, shift)


def tour(minutes, fans, managers=None, t_lecture=None):
    APPELS.clear()
    t = T0 + timedelta(minutes=minutes)
    lect = {1733: {"t": t_lecture or t, "fans": fans, "compte": COMPTE, "marche": "MYM"}}
    return rp.passage(api, lect, managers or mgrs("MYM"), t, pris={})


def fan(n, at):
    return {"fan": str(n), "nom": f"Fan{n}", "at": at.isoformat(), "age": 0}


# le shift
j, s, debut = rp.shift_et_debut(datetime(2026, 12, 31, 1, 30, tzinfo=PARIS))
verifier("1 h 30 = le 20-2 commence la veille a 20 h", (j, s, debut.hour, debut.day) == ("2026-12-30", "20-2", 20, 30))
verifier("managers du shift : par marche et par shift, sans shift = tous",
         [m["nom"] for m in rp.managers_du_shift(MANAGERS, "MYM", "8-14")] == ["Ghost", "Skurt"])

d = rp.etat()
d["salons"] = {"1733": {"id": "S1", "marche": "MYM", "nom": "🟥・emma-mym"}}
d["report"] = {"id": "R1", "nom": rp.REPORT}
rp._ecrire(d)

# un fan ecrit a 10 h : 14 min, rien
f1 = fan(1, T0)
verifier("14 min : rien", tour(14, [f1]) == {"avertis": 0, "points": 0} and not APPELS)
b = tour(15, [f1])
verifier("15 min : avertissement", b["avertis"] == 1 and APPELS and APPELS[0][1] == "/channels/S1/messages")
corps = APPELS[0][2]
verifier("avertissement : les deux managers, sans notifier en essai",
         "<@500>" in corps["content"] and "<@600>" in corps["content"] and "<@700>" not in corps["content"]
         and corps["allowed_mentions"] == {"parse": []} and "red point" in corps["content"])
verifier("16 min : pas redit", tour(16, [f1]) == {"avertis": 0, "points": 0} and not APPELS)
b = tour(20, [f1])
verifier("20 min : un red point au salon de la model + le report", b["points"] == 1
         and [a[1] for a in APPELS] == ["/channels/S1/messages", "/channels/R1/messages"])
verifier("report sans mention", APPELS[1][2]["allowed_mentions"] == {"parse": []} and "Ghost" in APPELS[1][2]["embeds"][0]["description"])
verifier("un red point par manager en shift", sorted(p["manager_nom"] for p in rp.etat()["points"]) == ["Ghost", "Skurt"])
verifier("21 min : pas redonne", tour(21, [f1]) == {"avertis": 0, "points": 0} and not APPELS)

# le fan ecrit de nouveau plus tard : nouveau message, nouvelle chance
f1b = fan(1, T0 + timedelta(minutes=40))
tour(60, [f1b])
verifier("nouveau message du meme fan, 20 min plus tard : nouveau red point", len(rp.etat()["points"]) == 4)

# avant le shift : 20 min tombees a 7 h 50
f2 = fan(2, T0 - timedelta(minutes=150))
verifier("20 min tombees avant le shift : pas de red point", tour(1, [f2])["points"] == 0 and len(rp.etat()["points"]) == 4)

# lecture trop vieille
f3 = fan(3, T0)
verifier("lecture trop vieille : rien", tour(25, [f3], t_lecture=T0) == {"avertis": 0, "points": 0})

# personne en shift
f4 = fan(4, T0 + timedelta(minutes=100))
tour(125, [f4], managers=lambda m: [])
dern = rp.etat()["points"][-1]
verifier("sans manager : note, pas jete", dern["manager"] == "" and dern["fan"] == "4")
verifier("sans manager : dit dans le message", "Aucun manager" in APPELS[0][2]["embeds"][0]["description"])

# totaux
t = dict(rp.totaux_du_jour(rp.etat(), "2026-12-31"))
verifier("totaux du jour", t == {"Ghost": 2, "Skurt": 2, "sans manager": 1})

# en ligne : les mentions notifient ; les points d'essai ne comptent plus
d = rp.etat(); d["mode"] = "en_ligne"; rp._ecrire(d)
verifier("en ligne : les points d'essai ne comptent plus", rp.totaux_du_jour(rp.etat(), "2026-12-31") == [])
tour(135, [fan(5, T0 + timedelta(minutes=120))])
verifier("en ligne : les managers sont notifies", APPELS[0][2]["allowed_mentions"]["users"] == ["500", "600"])

# fichier efface ou abime : essai
rp.FICHIER_ETAT.write_text("{abime")
verifier("fichier abime : essai", rp.etat()["mode"] == "essai")
rp.FICHIER_ETAT.unlink()
for p in rp.FICHIER_ETAT.parent.glob("*"):
    p.unlink()
verifier("fichier efface : essai", rp.etat()["mode"] == "essai")

print(f"{OK} OK, {len(KO)} échec(s)")
for k in KO:
    print("  ✗", k)
sys.exit(1 if KO else 0)
