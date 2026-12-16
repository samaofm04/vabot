# -*- coding: utf-8 -*-
"""tests_paie_equipe.py — banc d'essai de la page Paie équipes.

Lancer :  python tests_paie_equipe.py       (depuis le dossier bot/)

AUCUN accès réseau, AUCUNE écriture dans data/ : les fichiers de la page sont
redirigés vers un dossier temporaire, l'API MyPuls est bouchonnée, et
l'horloge est figée au 16/12/2026 12:00 (heure de Paris).

Ce qui est vérifié, parce que chacun de ces points porte de l'argent :
  1. les bornes des quinzaines (clôture à la minute près, février, décalage
     manuel qui décale aussi la quinzaine suivante) ;
  2. l'agrégation des ventes : `amount` et pas `net`, « Indéterminé » payé à
     personne, date illisible jamais payée, vente à 23:59:30 dans la bonne
     quinzaine et celle de 00:00:00 dans la suivante ;
  3. le calcul écrit (conversion, %, montant) ;
  4. les droits : un manager gère SES équipes sans voir montants ni %, ne
     peut ni payer ni changer un %, ni toucher l'équipe d'un autre ;
  5. un membre ne peut pas être dans deux équipes (il serait payé deux fois) ;
  6. « payé » fige le montant versé, même si le % change ensuite.
"""
import datetime as dt
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import paie_equipe_web as pe     # noqa: E402
import mypuls                    # noqa: E402

FAILS, OKS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label + (("  [%s]" % detail) if detail and not cond else ""))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="pe_test_"))
pe.PAIE_FILE = TMP / "paie_equipes.json"
pe.FIGE_FILE = TMP / "paie_equipes_figees.json"
MAINTENANT = dt.datetime(2026, 12, 16, 12, 0, 0)
pe._maintenant = lambda: MAINTENANT
pe._FIL["started"] = True          # pas de fil d'arrière-plan pendant les tests

# ── bouchons MyPuls ──────────────────────────────────────────────────────
VENTES = [
    # (chatteur, montant, net, devise, date)
    {"attributed_user": "Alice", "amount": 100, "net": 100, "currency": "EUR", "date": "2026-12-01 00:00:00"},
    {"attributed_user": "alice ", "amount": 50, "net": 40, "currency": "USD", "date": "2026-12-15 23:59:30"},
    {"attributed_user": "Alice", "amount": 999, "net": 999, "currency": "EUR", "date": "2026-12-16 00:00:00"},
    {"attributed_user": "Bob", "amount": 200, "net": 160, "currency": "USD", "date": "2026-12-10 14:00:00"},
    {"attributed_user": "Indéterminé (Créatrice)", "amount": 70, "net": 70, "currency": "EUR", "date": "2026-12-05 10:00:00"},
    {"attributed_user": "Bob", "amount": 30, "net": 30, "currency": "EUR", "date": "pas une date"},
    {"attributed_user": "Zoé", "amount": 10, "net": 10, "currency": "EUR", "date": "2026-11-30 23:59:59"},
]
APPELS = []


def _api_team_money(start, end, **kw):
    APPELS.append((start, end))
    return {"ok": True, "ventes": list(VENTES), "tronque": False}


mypuls.api_team_money = _api_team_money
mypuls.get_eur_usd_rate_for_date = lambda d: {"rate": 1.1, "date": d, "source": "cache"}
mypuls.get_eur_usd_rate = lambda force_refresh=False: {"rate": 1.1, "date": "x", "source": "test"}
mypuls.get_chatter_meta = lambda n: {"commission_pct": 14.0}
mypuls.api_users = lambda: {"ok": True, "membres": [{"name": "Alice"}, {"name": "Bob"}]}

print("=" * 70)
print("1) Bornes des quinzaines")
print("=" * 70)
d = pe._load()
deb, fin = pe.bornes(d, "2026-12-P1")
check("P1 décembre : 1er 00:00:00 -> 15 23:59:59",
      (deb, fin) == (dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59)), "%s %s" % (deb, fin))
deb, fin = pe.bornes(d, "2026-12-P2")
check("P2 décembre : 16 00:00:00 -> 31 23:59:59",
      (deb, fin) == (dt.datetime(2026, 12, 16), dt.datetime(2026, 12, 31, 23, 59, 59)), "%s %s" % (deb, fin))
deb, fin = pe.bornes(d, "2027-02-P2")
check("février : dernier jour = 28", fin == dt.datetime(2027, 2, 28, 23, 59, 59), str(fin))
deb, fin = pe.bornes(d, "2027-01-P1")
check("janvier P1 commence juste après le 31 décembre", deb == dt.datetime(2027, 1, 1), str(deb))
check("quinzaine courante au 16/12 12:00 = 2026-12-P2", pe.periode_de(d, MAINTENANT) == "2026-12-P2")
d["period_ends"]["2026-12-P1"] = "2026-12-16T10:00"
check("décalage manuel : P1 finit le 16 à 10:00:59",
      pe.bornes(d, "2026-12-P1")[1] == dt.datetime(2026, 12, 16, 10, 0, 59))
check("décalage manuel : P2 commence à 10:01:00",
      pe.bornes(d, "2026-12-P2")[0] == dt.datetime(2026, 12, 16, 10, 1, 0))
d["period_ends"].clear()
d["settings"]["cutoffs"] = [{"day": 10, "time": "18:00"}, {"day": 20, "time": "18:00"}, {"day": "last", "time": "12:00"}]
check("3 clôtures : P2 = 10 18:00:59 -> 20 18:00:59",
      pe.bornes(d, "2026-12-P2") == (dt.datetime(2026, 12, 10, 18, 1, 0), dt.datetime(2026, 12, 20, 18, 0, 59)))
check("clôtures invalides -> défaut",
      pe.cutoffs({"cutoffs": [{"day": 40}, "x"]}) == pe.DEFAULT_CUTOFFS)

print()
print("=" * 70)
print("2) Agrégation des ventes")
print("=" * 70)
a = pe.agreger_ventes(VENTES, dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59))
al = a["chatters"].get("alice") or {}
check("Alice : casse et espaces regroupés", al.get("n") == 2, str(al))
check("Alice : vente de 23:59:30 incluse (50 $)", al.get("usd") == 50.0, str(al))
check("Alice : vente du 16 à 00:00:00 exclue", al.get("eur") == 100.0, str(al))
check("amount et pas net (Bob 200 $, pas 160)", a["chatters"]["bob"]["usd"] == 200.0)
check("net après frais gardé à part (Bob 160)", a["chatters"]["bob"]["usd_af"] == 160.0)
check("Indéterminé : payé à personne", "indéterminé (créatrice)" not in a["chatters"]
      and a["non_attribue"]["eur"] == 70.0)
check("date illisible comptée à part, pas payée", a["illisibles"]["n"] == 1 and a["illisibles"]["eur"] == 30.0)
check("vente du 30/11 hors période", "zoé" not in a["chatters"])

print()
print("=" * 70)
print("3) Calcul écrit")
print("=" * 70)
c = pe.calcul_membre({"n": 2, "eur": 100, "usd": 50}, 12, 1.1, "amount")
check("100 € × 1,1 + 50 $ = 160 $", c["net_usd"] == 160.0, str(c))
check("160 $ × 12 % = 19,20 $", c["pay"] == 19.2, str(c))
check("l'explication montre chaque étape", len(c["calc"]) == 4 and "12 %" in c["calc"][-1], str(c["calc"]))
c2 = pe.calcul_membre({"eur": 100, "usd": 50, "eur_af": 100, "usd_af": 40}, 10, 1.1, "after_fees")
check("base après frais : 150 $ × 10 % = 15 $", c2["pay"] == 15.0, str(c2))
check("% décimal (7,5 %)", pe.calcul_membre({"usd": 100}, 7.5, 1.1, "amount")["pay"] == 7.5)
check("aucune vente -> 0", pe.calcul_membre(None, 12, 1.1, "amount")["pay"] == 0)

print()
print("=" * 70)
print("4) Droits par le vrai serveur")
print("=" * 70)
import web_upload as w   # noqa: E402

app = w.create_app()
app.config["TESTING"] = True
USERS = {"boss": {"role": "owner", "password": "x"},
         "manu": {"role": "manager_test", "password": "x"},
         "autre": {"role": "manager_test", "password": "x"}}
w._load_web_users = lambda: USERS
_orig_defs = w._load_role_definitions
w._load_role_definitions = lambda: {"manager_test": {"permissions": {"paieequipe": {"enabled": True}}}}


def client(u):
    cl = app.test_client()
    with cl.session_transaction() as s:
        s["auth"] = True
        s["username"] = u
        s["role"] = USERS[u]["role"]
    return cl


boss, manu, autre = client("boss"), client("manu"), client("autre")

r = manu.post("/paieequipe/team/save", data={"name": "Équipe Manu"})
check("manager : crée son équipe", r.status_code == 200 and r.get_json().get("ok"), "%s %s" % (r.status_code, r.data[:120]))
tid = (r.get_json() or {}).get("id")
r = manu.post("/paieequipe/team/member_add", data={"team": tid, "name": "Alice", "pct": "60"})
check("manager : ajoute un membre", r.get_json().get("ok"), r.data[:120])
st = pe._load()
check("manager : le % qu'il envoie est ignoré (14 % par défaut)",
      st["teams"][tid]["members"][0]["pct"] == 14.0, str(st["teams"][tid]["members"]))
r = manu.post("/paieequipe/team/member_add", data={"team": tid, "name": "Indéterminé (Créatrice)"})
check("« Indéterminé » refusé comme membre", not r.get_json().get("ok"))
r = manu.get("/paieequipe/state")
j = r.get_json() or {}
check("manager : lit son équipe", r.status_code == 200 and len(j.get("teams") or []) == 1, "%s" % r.status_code)
check("manager : ni montants ni %",
      "pay" not in j and "pct" not in (j.get("teams") or [{}])[0].get("members", [{}])[0], str(j)[:200])
r = manu.post("/paieequipe/pay/pct", data={"team": tid, "name": "Alice", "pct": "50"})
check("manager : changer un % refusé", r.status_code == 403, str(r.status_code))
r = manu.post("/paieequipe/pay/paid", data={"team": tid, "period": "2026-12-P1", "paid": "1"})
check("manager : marquer payé refusé", r.status_code == 403, str(r.status_code))
r = autre.post("/paieequipe/team/member_add", data={"team": tid, "name": "Bob"})
check("autre manager : ne touche pas l'équipe de Manu", r.status_code == 404, str(r.status_code))
check("autre manager : ne la voit pas", len(autre.get("/paieequipe/state").get_json().get("teams") or []) == 0)
r = boss.post("/paieequipe/team/save", data={"name": "Équipe B", "manager": "autre"})
tid2 = r.get_json().get("id")
r = boss.post("/paieequipe/team/member_add", data={"team": tid2, "name": "alice"})
check("un membre dans deux équipes : refusé", not r.get_json().get("ok"), r.data[:120])
boss.post("/paieequipe/team/member_add", data={"team": tid2, "name": "Bob", "pct": "10"})
r = boss.post("/paieequipe/pay/pct", data={"team": tid, "name": "Alice", "pct": "12"})
check("admin : % libre accepté", r.get_json().get("ok"), r.data[:120])
r = boss.post("/paieequipe/pay/pct", data={"team": tid, "name": "Alice", "pct": "250"})
check("admin : % > 100 refusé", not r.get_json().get("ok"))

print()
print("=" * 70)
print("5) Paye d'une quinzaine close")
print("=" * 70)
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
pay = j.get("pay") or {}
tm = {t["id"]: t for t in pay.get("teams") or []}
ra = (tm.get(tid) or {}).get("rows", [{}])[0]
check("Alice : 160 $ net, 12 %, 19,20 $", ra.get("net_usd") == 160.0 and ra.get("pay") == 19.2, str(ra))
rb = (tm.get(tid2) or {}).get("rows", [{}])[0]
check("Bob : 200 $ × 10 % = 20 $", rb.get("pay") == 20.0, str(rb))
check("total à verser = 39,20 $", pay.get("totals", {}).get("pay") == 39.2, str(pay.get("totals")))
check("quinzaine close figée sur disque", "2026-12-P1" in pe._load_figees())
check("l'API est interrogée en jours entiers",
      APPELS and APPELS[-1] == ("2026-12-01", "2026-12-15"), str(APPELS[-1:]))
n_appels = len(APPELS)
boss.get("/paieequipe/state?period=2026-12-P1")
check("quinzaine figée : plus aucun appel MyPuls", len(APPELS) == n_appels)
check("signalements : 1 illisible, 1 non attribuée",
      j["releve"]["illisibles"]["n"] == 1 and j["releve"]["non_attribue"]["n"] == 1)

r = boss.post("/paieequipe/pay/paid", data={"team": tid, "name": "Alice", "period": "2026-12-P1", "paid": "1"})
check("marquer Alice payée", r.get_json().get("ok"), r.data[:120])
boss.post("/paieequipe/pay/pct", data={"team": tid, "name": "Alice", "pct": "20"})
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
ra = {t["id"]: t for t in j["pay"]["teams"]}[tid]["rows"][0]
check("payée : le montant versé reste 19,20 $", ra["pay"] == 19.2 and ra["paid"], str(ra))
check("payée : l'écart avec le nouveau % est signalé (+12,80 $)", ra.get("ecart") == 12.8, str(ra))
r = boss.post("/paieequipe/pay/paid", data={"team": tid, "period": "2026-12-P2", "paid": "1"})
check("quinzaine en cours : paiement refusé", not r.get_json().get("ok"))

r = boss.post("/paieequipe/pay/period_end", data={"period": "2026-12-P1", "end": "2027-01-05T10:00"})
check("décalage au-delà de la quinzaine suivante refusé", not r.get_json().get("ok"))
r = boss.post("/paieequipe/pay/rate", data={"period": "2026-12-P1", "rate": "1,2"})
check("taux manuel accepté", r.get_json().get("ok"), r.data[:120])
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
rb = {t["id"]: t for t in j["pay"]["teams"]}[tid2]["rows"][0]
check("Bob (USD) insensible au taux", rb["pay"] == 20.0, str(rb))
check("taux manuel affiché", j["releve"]["rate"]["rate"] == 1.2 and j["releve"].get("rate_manual"))

# Détection des noms : /users ne donne que des identifiants, les noms
# viennent des ventes des 3 dernières quinzaines + de la page Revenus.
mypuls._load_chatters = lambda: {"carla": {"original_name": "Carla"},
                                 "indéterminé (créatrice)": {}}
mypuls.api_users = lambda: {"ok": True, "membres": [{"user_id": 7, "is_active_now": True}]}
j = manu.get("/paieequipe/chatters").get_json()
noms = j.get("names") or []
check("noms détectés par les ventes (Alice, Bob, Zoé)",
      all(n in noms for n in ("Alice", "Bob", "Zoé")), str(noms))
check("noms connus de la page Revenus (Carla)", "Carla" in noms, str(noms))
check("« Indéterminé » jamais proposé", not any("ndétermin" in n for n in noms), str(noms))
check("pas de doublon de casse (alice / Alice)",
      len([n for n in noms if n.lower() == "alice"]) == 1, str(noms))

# Panne MyPuls : jamais de faux zéro sur la quinzaine en cours
mypuls.api_team_money = lambda *a, **k: {"ok": False, "error": "429"}
pe._CACHE.clear()
j = boss.get("/paieequipe/state?period=2026-12-P2").get_json()
check("panne MyPuls : erreur affichée, aucun montant", j.get("error_releve") and "pay" not in j, str(j)[:160])

r = manu.get("/paieequipe/app.js")
check("le script de la page est servi", r.status_code == 200 and b"pe-root" in r.data, str(r.status_code))

w._load_role_definitions = _orig_defs
print()
print("RESULTAT : %d OK / %d ECHEC(S)" % (len(OKS), len(FAILS)))
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
