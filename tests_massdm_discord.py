# -*- coding: utf-8 -*-
"""📣・mass-dm : les mass DM programmes, pour les chatteurs (massdm_discord).

    python tests_massdm_discord.py

Aucun appel a Discord ni a MyPuls : tout est simule, l'etat vit dans un dossier temporaire.
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import envois_discord as ed
import massdm_discord as md
import mypuls
import pointage_discord as pt
import relances_equipe as eq
import safe_json

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
md.ETAT, ed.ETAT = tmp / "massdm.json", tmp / "envois.json"
APPELS, REFUS = [], {"on": False}


def api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    if chemin == "/users/@me":
        return 200, {"id": "555"}
    if REFUS["on"] and methode == "POST":
        return 500, {}
    return (204 if methode == "DELETE" else 200), {"id": chemin.rsplit("/", 1)[1] if methode == "PATCH" else str(1000 + len(APPELS))}


pt._api, pt.guilde = api, lambda: "999"
pt._id_role = lambda n: {"CHATTER OF": "11", "CHETTER MYM": "12", "MANAGER OF": "21", "BOSS": "1"}.get(n)
T = datetime(2026, 12, 27, 17, 0, tzinfo=pt._zone())


def x(le, nom, **kw):
    return {"id": kw.pop("id", nom + str(le)), "le": le.isoformat(), "nom": nom, "texte": "Coucou toi", **kw}


LU = {"OF": [x(T + timedelta(hours=1), "Lola", sfs=True, inclus="Fans", exclus=None),
             x(T + timedelta(days=9), "Amelia", inclus="Fans", exclus=None), x(T - timedelta(hours=1), "Julia", inclus="Fans")],
      "MYM": [x(T + timedelta(days=1), "Emma", public="Actifs", inclus="", exclus="Non mass_DM, Mineur", conversations=True)]}
LUS = []


def tour(quand):
    APPELS.clear()
    return md.un_tour(lambda: LUS.append(1) or LU, maintenant=quand)


tour(T)
verifier("la categorie n'existe pas encore : on attend", not APPELS and not LUS)
safe_json.write(str(ed.ETAT), {"salons": {"categorie": "70"}})
tour(T)
salon = next(j for m, c, j in APPELS if c.endswith("/channels"))
droits = {o["id"]: o for o in salon["permission_overwrites"]}
verifier("le salon : lu par les chatteurs, personne n'ecrit", salon["name"] == md.SALON and salon["parent_id"] == "70"
         and all(int(droits[i]["allow"]) & pt.VIEW and int(droits[i]["deny"]) & pt.SEND for i in ("11", "12", "21", "1"))
         and int(droits["999"]["deny"]) & pt.VIEW)
of, mym = (next(j["embeds"][0]["description"] for m, c, j in APPELS if j and "embeds" in j and n in j["embeds"][0]["title"]) for n in ("OnlyFans", "MYM"))
verifier("OF : jour, heure, model, SFS, liste incluse", "### Dimanche 27/12\n🕐 **18h00** · **Lola** · SFS\n✅ Inclus : Fans" in of)
verifier("liste exclue inconnue : dite, jamais « personne »", "⛔ Exclus : non indiqué par OnlyFans" in of and "personne" not in of)
verifier("ni le passe, ni plus de sept jours", "Julia" not in of and "Amelia" not in of)
verifier("MYM : public, exclus, conversations", "✅ Inclus : Actifs · aucune liste\n⛔ Exclus : Non mass\\_DM, Mineur\n⚠️ « Script en cours » n’est pas exclue\n💬 Conversations en cours exclues" in mym)
verifier("« Script en cours » oubliee sur MYM : signalee ; OnlyFans ne le dit pas : rien", "« Script en cours » n’est pas exclue" in mym and "Script en cours" not in of)
verifier("« Script en cours » exclue : rien", "n’est pas" not in md._listes({"inclus": "", "exclus": "Mineur, 🎬 Script en cours"}, "MYM"))
verifier("aucune mention qui sonne", all(j["allowed_mentions"] == {"parse": []} for m, c, j in APPELS if c.endswith("/messages")))
tour(T + timedelta(minutes=1))
verifier("une minute apres : ni relecture ni message", len(LUS) == 1 and not APPELS)
b = tour(T + timedelta(minutes=49))
verifier("11 min avant : pas encore", b["alertes"] == 0)
REFUS["on"] = True
b = tour(T + timedelta(minutes=50))
verifier("Discord refuse l'alerte : pas notee", b["alertes"] == 0 and not md.etat()["alertes"])
REFUS["on"] = False
b = tour(T + timedelta(minutes=51))
a = next(j for m, c, j in APPELS if m == "POST")["embeds"][0]
verifier("alerte avant le depart, avec les listes", b["alertes"] == 1 and a["title"] == "⏰ Mass DM Lola OF dans 9 min (18h00)" and "✅ Inclus : Fans" in a["description"])
b = tour(T + timedelta(minutes=52))
verifier("une seule alerte", b["alertes"] == 0)
LU["OF"] = None
tour(T + timedelta(minutes=61))
verifier("parti : sort du tableau", any("Aucun mass DM" in j["embeds"][0]["description"] for m, c, j in APPELS if m == "PATCH"))
verifier("lecture ratee : la derniere reste", len(md.etat()["prevus"]["OF"]) == 3)
tour(T + timedelta(minutes=125))
verifier("une heure apres : l'alerte s'en va", any(m == "DELETE" for m, _, _ in APPELS) and not md.etat()["alertes"])
gros = md.tableau("OF", [x(T + timedelta(hours=i), "Lola", inclus="L" * 150, exclus="E" * 150) for i in range(1, 100)], T)
verifier("beaucoup d'envois : sous la limite, et dit", len(gros["embeds"][0]["description"]) < 4096 and "autre(s) plus tard" in gros["embeds"][0]["description"])

verifier("listes OnlyFans lisibles", mypuls.of_listes_lisibles(["fans", "following", 123]) == "Fans, Abonnements (comptes suivis), liste n° 123"
         and mypuls.of_listes_lisibles([]) is None)
page = "".join(f'<span class="text-muted small fw-semibold">{a}</span><span class="v">{b}</span>' for a, b in (
    ("Date création", "26/12/2026 02:30:21"), ("Programmé", "26/12/2026 07:30"), ("Audience", "Actifs + Anciens abonnés"),
    ("Groupes inclus", "Low Spenders"), ("Groupes exclus", "Aucun"), ("Conversations en cours exclues", "Non")))
d = eq.detail(page)
verifier("page MyPuls : inclus, exclus, public", (d["inclus"], d["exclus"], d["public"], d["conversations"]) == ("Low Spenders", "", "Actifs + Anciens abonnés", False))
verifier("page changee : inclus inconnu, pas « aucun »", eq.detail(page.replace("Groupes inclus", "Autre"))["inclus"] is None)
print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
