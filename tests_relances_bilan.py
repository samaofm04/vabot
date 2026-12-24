# -*- coding: utf-8 -*-
"""Quels messages font repondre : compares a la meme heure (faux MyPuls).

    python tests_relances_bilan.py
"""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import relances_bilan as rb
import relances_semaine as sem
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
rs.FICHIER, sem.FICHIER = T / "r.json", T / "s.json"


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


HIER = datetime.now(sem.PARIS).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)


def camp(jours, heure, texte, rep, recus=14000, prix=0, etat="done"):
    i = {"state": etat, "latest": {"replies": {"fans": 600, "within_1h": rep}}} if rep is not None else \
        {"state": etat, "latest": None} if etat else None
    return {"sent_at": (HIER - timedelta(days=jours) + timedelta(hours=heure, minutes=jours % 7)).isoformat(), "content": texte,
            "recipients": {"delivered": recus}, "sent_by": "x", "price": prix, "insights": i}


C = [camp(d, 23, f"soir {d}", 50) for d in range(8)] + [camp(d, 4, f"tard {d}", 16) for d in range(8)]
C += [camp(1, 23, "Le bon du soir ?", 90), camp(2, 4, "le bon de la nuit", 34), camp(9, 23, "le bon du soir", 80),
      camp(3, 23, "payant", 200, prix=5), camp(3, 23, "va voir @copine", 200), camp(3, 23, "essai", 4, recus=8),
      camp(4, 23, "sur snap ce soir", 200), camp(0, 13, "tout seul a midi", 90),
      camp(0, 23, "tout frais", None, etat="waiting"), camp(0, 23, "pas suivi", None, etat=None),
      camp(40, 23, "trop vieux", 300)]
appels = []


def mcp(outil, a):
    appels.append(outil)
    return {"campaigns": [c for c in C if a["from"] <= c["sent_at"][:10] <= a["to"]][:50]}


r = rb.lire("lola-mym", mcp)
t = [x["texte"] for x in r["textes"]]
ok(r["ok"] and t[0] == "le bon de la nuit", "34 reponses a 4 h battent 90 a 23 h : on compare a la meme heure")
ok(t == ["le bon de la nuit", "Le bon du soir ?"], "SFS, payant, essai a 8 fans, mot interdit, trop vieux : rien d'autre")
b = r["textes"][1]
ok(b["fois"] == 2 and b["rep"] == 85, "un texte envoye deux fois est juge sur les deux")
ok(60 <= b["plus"] <= 80 and b["moment"] == "nuit" and b["heure"].startswith("23:"), "l'ecart et l'heure sont donnes")
ok("tout seul a midi" not in t, "sans voisin a la meme heure, pas de classement")
ok(set(appels) == {"list_mass_messages"}, "lecture seule")
n = len(appels)
rb.lire("lola-mym", mcp)
ok(len(appels) == n, "deja lu pour le calendrier : MyPuls n'est pas redemande")
E = {e["texte"]: e for m in {k[1] for k in sem._cache} for e in sem.envoyes("lola-mym", mcp, m)["envois"]}
ok(E["Le bon du soir ?"]["rep"] == 90, "le calendrier recoit les reponses en 1 h")
ok(E["tout frais"].get("mesure") == 1 and "rep" not in E["tout frais"], "pas encore mesure : dit, sans zero invente")
ok("rep" not in E["pas suivi"] and "mesure" not in E["pas suivi"], "MyPuls ne mesure pas : rien d'affiche")
ok("OnlyFans" in rb.lire("lola-of", mcp)["erreur"], "OnlyFans : pas de reponses comptees")
C = C[:3]
ok(rb.lire("emma-mym", mcp) == {"ok": True, "jours": 30, "compares": 0, "textes": []}, "trop peu de messages : liste vide")
ok("erreur" in rb.lire("alicia-mym", lambda o, a: {"erreur": "panne"}), "MyPuls en panne : c'est dit")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
