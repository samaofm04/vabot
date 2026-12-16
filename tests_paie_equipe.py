# -*- coding: utf-8 -*-
"""tests_paie_equipe.py — banc d'essai de la page Paie équipes.

Lancer :  python tests_paie_equipe.py       (depuis le dossier bot/)

AUCUN accès réseau, AUCUNE écriture dans data/ : les fichiers de la page sont
redirigés vers un dossier temporaire, l'API MyPuls est bouchonnée AVEC LA FORME
RÉELLE de ses réponses (relevée le 16/12/2026 sur /api/doc.json et sur des
ventes réelles), et l'horloge est figée au 16/12/2026 12:00 (heure de Paris).

    /users      -> user_id, email, is_owner, creators[].pseudo
    /team/money -> attributed_user_id, attributed_user (= l'E-MAIL),
                   date « 2026-12-16T11:14:11+01:00 »

Ce qui est vérifié, parce que chacun de ces points porte de l'argent :
  1. les bornes des quinzaines et des périodes libres, à la minute ;
  2. les membres viennent de /users et leurs ventes se rattachent par
     user_id — la première version comparait un nom tapé à la main à un
     e-mail : tout le monde sortait « introuvable » ;
  3. `amount` et pas `net`, vente non attribuée payée à personne, date
     illisible jamais payée, 23:59:30 dans la quinzaine et 00:00:00 dans la
     suivante ;
  4. le calcul écrit (conversion, %, montant) ;
  5. les droits : un manager range des membres dans SES équipes sans voir ni
     montant ni %, et ne peut ni payer ni changer un % ;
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
pe.ANNUAIRE_CACHE = TMP / "annuaire_cache.json"
MAINTENANT = dt.datetime(2026, 12, 16, 12, 0, 0)
pe._maintenant = lambda: MAINTENANT
pe._FIL["started"] = True          # pas de fil d'arrière-plan pendant les tests

# ── bouchons MyPuls, à la forme réelle ───────────────────────────────────
USERS_API = [
    {"user_id": 101, "email": "alice@gmail.com", "is_owner": False,
     "creators": [{"creator_id": 1, "pseudo": "Alice"}, {"creator_id": 2, "pseudo": "Alice"},
                  {"creator_id": 3, "pseudo": "Lili"}]},
    {"user_id": 102, "email": "bob.k@gmail.com", "is_owner": False,
     "creators": [{"creator_id": 1, "pseudo": "Bobby"}]},
    {"user_id": 103, "email": "eudes@gmail.com", "is_owner": False,
     "creators": [{"creator_id": 1, "pseudo": "Eudes"}]},      # aucune vente
    {"user_id": 1, "email": "patron@gmail.com", "is_owner": True,
     "creators": [{"creator_id": 1, "pseudo": ""}]},           # propriétaire
]


def _v(uid, mail, amount, net, cur, date):
    return {"attributed_user_id": uid, "attributed_user": mail, "amount": amount,
            "net": net, "currency": cur, "date": date, "kind": "ppv"}


VENTES = [
    _v(101, "alice@gmail.com", 100, 100, "EUR", "2026-12-01T00:00:00+01:00"),
    _v(101, "alice@gmail.com", 50, 40, "USD", "2026-12-15T23:59:30+01:00"),
    _v(101, "alice@gmail.com", 999, 999, "EUR", "2026-12-16T00:00:00+01:00"),
    _v(102, "bob.k@gmail.com", 200, 160, "USD", "2026-12-10T14:00:00+01:00"),
    _v(None, None, 70, 70, "EUR", "2026-12-05T10:00:00+01:00"),            # non attribuée
    _v(102, "bob.k@gmail.com", 30, 30, "EUR", "pas une date"),
    _v(999, "ancien@gmail.com", 10, 10, "EUR", "2026-12-08T09:00:00+01:00"),  # parti de MyPuls
    _v(101, "alice@gmail.com", 5, 5, "EUR", "2026-11-30T23:59:59+01:00"),
]
APPELS = []


def _api_team_money(start, end, **kw):
    APPELS.append((start, end))
    return {"ok": True, "ventes": list(VENTES), "tronque": False}


mypuls.api_team_money = _api_team_money
mypuls.api_users = lambda: {"ok": True, "membres": list(USERS_API)}
mypuls.get_eur_usd_rate_for_date = lambda d: {"rate": 1.1, "date": d, "source": "cache"}
mypuls.get_eur_usd_rate = lambda force_refresh=False: {"rate": 1.2, "date": "2026-12-16", "source": "test"}
mypuls._load_chatters = lambda: {"bob.k@gmail.com": {"commission_pct": 9.0}}

print("=" * 70)
print("1) Bornes des quinzaines et des périodes libres")
print("=" * 70)
d = pe._load()
deb, fin = pe.bornes(d, "2026-12-P1")
check("P1 décembre : 1er 00:00:00 -> 15 23:59:59",
      (deb, fin) == (dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59)), "%s %s" % (deb, fin))
deb, fin = pe.bornes(d, "2026-12-P2")
check("P2 décembre : 16 00:00:00 -> 31 23:59:59",
      (deb, fin) == (dt.datetime(2026, 12, 16), dt.datetime(2026, 12, 31, 23, 59, 59)), "%s %s" % (deb, fin))
check("février : dernier jour = 28", pe.bornes(d, "2027-02-P2")[1] == dt.datetime(2027, 2, 28, 23, 59, 59))
check("janvier P1 commence juste après le 31 décembre", pe.bornes(d, "2027-01-P1")[0] == dt.datetime(2027, 1, 1))
check("quinzaine courante au 16/12 12:00 = 2026-12-P2", pe.periode_de(d, MAINTENANT) == "2026-12-P2")
d["period_ends"]["2026-12-P1"] = "2026-12-16T10:00"
check("décalage manuel : P1 finit le 16 à 10:00:59",
      pe.bornes(d, "2026-12-P1")[1] == dt.datetime(2026, 12, 16, 10, 0, 59))
check("décalage manuel : P2 commence à 10:01:00",
      pe.bornes(d, "2026-12-P2")[0] == dt.datetime(2026, 12, 16, 10, 1, 0))
d["period_ends"].clear()
check("clôtures invalides -> défaut", pe.cutoffs({"cutoffs": [{"day": 40}, "x"]}) == pe.DEFAULT_CUTOFFS)
pl = pe.plage(d, "", "2026-12-03T08:30", "2026-12-10T18:45")
check("période libre : bornes à la minute, fin incluse",
      pl.get("ok") and pl["custom"] and pl["start"] == dt.datetime(2026, 12, 3, 8, 30)
      and pl["end"] == dt.datetime(2026, 12, 10, 18, 45, 59), str(pl))
check("période libre : fin avant début refusée", not pe.plage(d, "", "2026-12-10T10:00", "2026-12-03T10:00").get("ok"))
check("période libre : plus de 90 jours refusée", not pe.plage(d, "", "2026-01-01T00:00", "2026-12-01T00:00").get("ok"))

print()
print("=" * 70)
print("2) Membres lus dans /users")
print("=" * 70)
ann = pe._lire_annuaire(USERS_API)
check("4 personnes lues", len(ann) == 4, str(list(ann)))
check("pseudo principal = le plus fréquent (Alice, pas Lili)", ann["101"]["pseudo"] == "Alice", str(ann["101"]))
check("les autres pseudos restent cherchables", "Lili" in ann["101"]["pseudos"])
check("e-mail gardé", ann["102"]["email"] == "bob.k@gmail.com")
check("propriétaire repéré", ann["1"]["is_owner"] is True)
check("date ISO avec décalage lue à l'heure de Paris",
      pe._quand("2026-12-16T11:14:11+01:00") == dt.datetime(2026, 12, 16, 11, 14, 11))

print()
print("=" * 70)
print("3) Agrégation des ventes par user_id")
print("=" * 70)
a = pe.agreger_ventes(VENTES, dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59))
al = a["chatters"].get("101") or {}
check("Alice (101) : 2 ventes rattachées par identifiant", al.get("n") == 2, str(al))
check("Alice : vente de 23:59:30 incluse (50 $)", al.get("usd") == 50.0, str(al))
check("Alice : ventes du 16 à 00:00:00 et du 30/11 exclues", al.get("eur") == 100.0, str(al))
check("amount et pas net (Bob 200 $, pas 160)", a["chatters"]["102"]["usd"] == 200.0)
check("net après frais gardé à part (Bob 160)", a["chatters"]["102"]["usd_af"] == 160.0)
check("vente non attribuée : payée à personne",
      a["non_attribue"]["n"] == 1 and a["non_attribue"]["eur"] == 70.0 and len(a["chatters"]) == 3)
check("date illisible comptée à part, pas payée", a["illisibles"]["n"] == 1 and a["illisibles"]["eur"] == 30.0)
check("membre parti de MyPuls : ses ventes restent", a["chatters"].get("999", {}).get("eur") == 10.0)

print()
print("=" * 70)
print("4) Calcul écrit")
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
print("5) La page, par le vrai serveur")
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


def rows(j):
    return {r["uid"]: r for r in (j.get("pay") or {}).get("rows") or []}


j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
R = rows(j)
check("SANS RIEN SAISIR : Alice, Bob, Eudes et l'ancien sont listés",
      set(R) == {"101", "102", "103", "999"}, str(sorted(R)))
check("le propriétaire sans vente n'est pas listé comme chatteur", "1" not in R)
check("pseudo et e-mail affichés (Alice / alice@gmail.com)",
      R["101"]["pseudo"] == "Alice" and R["101"]["email"] == "alice@gmail.com", str(R.get("101")))
check("Eudes : trouvé par son pseudo, 0 vente", R["103"]["pseudo"] == "Eudes" and R["103"]["n"] == 0)
check("membre parti : affiché par son e-mail, signalé",
      R["999"]["email"] == "ancien@gmail.com" and R["999"]["connu"] is False, str(R.get("999")))
check("quinzaine close : cours du jour de clôture (1,1)", j["releve"]["rate"]["rate"] == 1.1, str(j["releve"]["rate"]))
check("Alice : 100 € × 1,1 + 50 $ = 160 $", R["101"]["net_usd"] == 160.0, str(R["101"]))
check("% de départ repris de la page Revenus (Bob 9 %)", R["102"]["pct"] == 9.0 and R["102"]["pct_defaut"], str(R["102"]))
check("l'API est interrogée avec un jour de marge",
      APPELS and APPELS[-1] == ("2026-11-30", "2026-12-16"), str(APPELS[-1:]))
check("signalements : 1 illisible, 1 non attribuée",
      j["releve"]["illisibles"]["n"] == 1 and j["releve"]["non_attribue"]["n"] == 1)
check("quinzaine close figée sur disque", "2026-12-P1" in pe._load_figees())
n_appels = len(APPELS)
boss.get("/paieequipe/state?period=2026-12-P1")
check("quinzaine figée : plus aucun appel MyPuls", len(APPELS) == n_appels)

r = boss.post("/paieequipe/pay/pct", data={"uid": "101", "pct": "12"})
check("% d'Alice réglé à 12", r.get_json().get("ok"), r.data[:120])
r = boss.post("/paieequipe/pay/pct", data={"uid": "101", "pct": "250"})
check("% > 100 refusé", not r.get_json().get("ok"))
r = boss.post("/paieequipe/pay/pct", data={"uids": "102,103", "pct": "7,5"})
check("% appliqué à plusieurs membres d'un coup", r.get_json().get("n") == 2, r.data[:120])
R = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
check("Alice : 160 $ × 12 % = 19,20 $", R["101"]["pay"] == 19.2 and not R["101"]["pct_defaut"], str(R["101"]))
check("Bob : 200 $ × 7,5 % = 15 $", R["102"]["pay"] == 15.0, str(R["102"]))

# Période libre : cours du jour, bornes à la minute
j = boss.get("/paieequipe/state?start=2026-12-09T00:00&end=2026-12-15T23:59").get_json()
R = rows(j)
check("période libre : seules les ventes de la plage (Alice 50 $, Bob 200 $)",
      R["101"]["net_usd"] == 50.0 and R["102"]["net_usd"] == 200.0 and "999" not in R, str({k: v["net_usd"] for k, v in R.items()}))
check("période libre : cours du marché du jour (1,2)", j["releve"]["rate"]["rate"] == 1.2 and j["custom"], str(j["releve"]["rate"]))
r = boss.post("/paieequipe/pay/rate", data={"start": "2026-12-01T00:00", "end": "2026-12-08T23:59", "rate": "1,5"})
check("taux saisi à la main sur une période libre", r.get_json().get("ok"), r.data[:120])
j = boss.get("/paieequipe/state?start=2026-12-01T00:00&end=2026-12-08T23:59").get_json()
check("taux manuel appliqué : Alice 100 € × 1,5 = 150 $",
      rows(j)["101"]["net_usd"] == 150.0 and j["releve"]["rate"].get("manual"), str(rows(j)["101"]))
r = boss.post("/paieequipe/pay/paid", data={"period": "libre|x", "uid": "101", "paid": "1"})
check("« payé » refusé sur une période libre", not r.get_json().get("ok"))

# Équipes : un simple rangement, par recherche
r = manu.post("/paieequipe/team/save", data={"name": "Équipe Manu"})
check("manager : crée son équipe", r.status_code == 200 and r.get_json().get("ok"), "%s %s" % (r.status_code, r.data[:120]))
tid = (r.get_json() or {}).get("id")
j = manu.get("/paieequipe/state").get_json()
check("manager : voit les membres MyPuls à ranger (pseudo + e-mail)",
      {m["pseudo"] for m in j.get("directory") or []} == {"Alice", "Bobby", "Eudes"}, str(j.get("directory")))
check("manager : ni montants ni % ni propriétaire",
      "pay" not in j and "releve" not in j and all("pct" not in m for m in j["directory"]), str(j)[:200])
r = manu.post("/paieequipe/team/member_add", data={"team": tid, "uid": "103"})
check("manager : range Eudes dans son équipe", r.get_json().get("ok"), r.data[:120])
r = manu.post("/paieequipe/team/member_add", data={"team": tid, "uid": "424242"})
check("membre inconnu de MyPuls refusé", not r.get_json().get("ok"))
r = manu.post("/paieequipe/pay/pct", data={"uid": "103", "pct": "50"})
check("manager : changer un % refusé", r.status_code == 403, str(r.status_code))
r = manu.post("/paieequipe/pay/paid", data={"uid": "103", "period": "2026-12-P1", "paid": "1"})
check("manager : marquer payé refusé", r.status_code == 403, str(r.status_code))
r = autre.post("/paieequipe/team/member_add", data={"team": tid, "uid": "102"})
check("autre manager : ne touche pas l'équipe de Manu", r.status_code == 404, str(r.status_code))
r = autre.post("/paieequipe/team/save", data={"name": "Équipe Autre"})
tid2 = r.get_json().get("id")
r = autre.post("/paieequipe/team/member_add", data={"team": tid2, "uid": "103"})
check("autre manager : ne prend pas un membre déjà rangé ailleurs", not r.get_json().get("ok"), r.data[:160])
j = autre.get("/paieequipe/state").get_json()
check("autre manager : voit qu'Eudes est déjà pris, sans savoir où",
      [m["team"] for m in j["directory"] if m["uid"] == "103"] == ["autre"], str(j["directory"]))
r = boss.post("/paieequipe/team/member_add", data={"team": tid2, "uid": "103"})
check("admin : peut déplacer un membre d'équipe", r.get_json().get("ok"), r.data[:120])
R = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
check("un membre n'a qu'UNE équipe, et garde son %", R["103"]["team"] == tid2 and R["103"]["pct"] == 7.5, str(R["103"]))
boss.post("/paieequipe/team/delete", data={"id": tid2})
R = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
check("équipe supprimée : le membre reste, sans équipe", R["103"]["team"] == "" and R["103"]["pct"] == 7.5, str(R["103"]))

# Payé
r = boss.post("/paieequipe/pay/paid", data={"uids": "101,102", "period": "2026-12-P1", "paid": "1"})
check("marquer Alice et Bob payés", r.get_json().get("ok"), r.data[:120])
boss.post("/paieequipe/pay/pct", data={"uid": "101", "pct": "20"})
R = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
check("payée : le montant versé reste 19,20 $", R["101"]["pay"] == 19.2 and R["101"]["paid"], str(R["101"]))
check("payée : l'écart avec le nouveau % est signalé (+12,80 $)", R["101"].get("ecart") == 12.8, str(R["101"]))
r = boss.post("/paieequipe/pay/paid", data={"uid": "101", "period": "2026-12-P2", "paid": "1"})
check("quinzaine en cours : paiement refusé", not r.get_json().get("ok"))
r = boss.post("/paieequipe/pay/period_end", data={"period": "2026-12-P1", "end": "2027-01-05T10:00"})
check("décalage au-delà de la quinzaine suivante refusé", not r.get_json().get("ok"))

# Anciennes équipes (noms tapés à la main) : rattachées, jamais jetées
with pe._LOCK:
    dd = pe._load()
    dd["teams"]["old1"] = {"name": "Manager mym", "manager": "",
                           "members": [{"name": "bobby", "pct": 14}, {"name": "Inconnu Total", "pct": 10}]}
    dd["members"].pop("102", None)
    pe._save(dd)
j = boss.get("/paieequipe/state?period=2026-12-P2").get_json()
dd = pe._load()
check("ancien nom « bobby » rattaché au membre 102 par son pseudo",
      dd["members"].get("102", {}).get("team") == "old1", str(dd["members"].get("102")))
check("ancien nom introuvable : gardé et signalé",
      [x["name"] for x in j.get("legacy") or []] == ["Inconnu Total"], str(j.get("legacy")))

# Pannes MyPuls
mypuls.api_users = lambda: {"ok": False, "error": "403"}
pe._ANNUAIRE.update(ts=0.0)
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
check("/users en panne : les pseudos du dernier relevé sont gardés",
      rows(j)["101"]["pseudo"] == "Alice" and not j["annuaire"]["ok"], str(j["annuaire"]))
mypuls.api_team_money = lambda *a, **k: {"ok": False, "error": "429"}
pe._CACHE.clear()
j = boss.get("/paieequipe/state?period=2026-12-P2").get_json()
check("ventes en panne : erreur affichée, aucun montant", j.get("error_releve") and "pay" not in j, str(j)[:160])

r = manu.get("/paieequipe/app.js")
check("le script de la page est servi", r.status_code == 200 and b"pe-root" in r.data, str(r.status_code))

w._load_role_definitions = _orig_defs
print()
print("RESULTAT : %d OK / %d ECHEC(S)" % (len(OKS), len(FAILS)))
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
