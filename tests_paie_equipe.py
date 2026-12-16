# -*- coding: utf-8 -*-
"""tests_paie_equipe.py — banc d'essai de la page Paie équipes.

Lancer :  python tests_paie_equipe.py       (depuis le dossier bot/)

AUCUN accès réseau, AUCUNE écriture dans data/ : les fichiers de la page sont
redirigés vers un dossier temporaire, l'API MyPuls est bouchonnée AVEC LA FORME
RÉELLE de ses réponses (relevée le 16/12/2026 sur /api/doc.json et sur des
ventes réelles), et l'horloge est figée au 16/12/2026 12:00 (heure de Paris).

    /users      -> user_id, email, is_owner, creators[].creator_id / pseudo
    /creators   -> id, platform (« mym » / « onlyfans »), currency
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
  6. « payé » fige le montant versé, même si le % change ensuite ;
  7. OnlyFans et MyM : une vente va à la plateforme de SA créatrice, la paie
     se fait sur le net (OnlyFans −20 %), et la section d'une plateforme ne
     montre que ceux qui y travaillent, avec leurs seules ventes de là ;
  8. Infloww : un compte que MyPuls n'attribue à personne est lu dans Infloww,
     un compte que MyPuls attribue ne l'est JAMAIS (pas deux payes pour une
     vente), et une panne d'Infloww se dit au lieu de faire un faux zéro.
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
     "creators": [{"creator_id": 2, "pseudo": "Bobby"}]},       # OnlyFans seulement
    {"user_id": 103, "email": "eudes@gmail.com", "is_owner": False,
     "creators": [{"creator_id": 1, "pseudo": "Eudes"}]},      # aucune vente
    {"user_id": 1, "email": "patron@gmail.com", "is_owner": True,
     "creators": [{"creator_id": 1, "pseudo": ""}]},           # propriétaire
]


# Créatrices : 1 et 3 sur MyM, 2 sur OnlyFans. La 77 n'est pas dans /creators.
CREATORS = [{"id": 1, "pseudo": "Lena", "platform": "mym", "currency": "EUR", "active": True},
            {"id": 2, "pseudo": "Kim", "platform": "onlyfans", "currency": "USD", "active": True},
            {"id": 3, "pseudo": "Mia", "platform": "mym", "currency": "EUR", "active": True}]
PLATS = {"1": "mym", "2": "of", "3": "mym"}


def _v(uid, mail, amount, net, cur, date, creator=1):
    return {"attributed_user_id": uid, "attributed_user": mail, "amount": amount,
            "net": net, "currency": cur, "date": date, "kind": "ppv", "creator_id": creator,
            "creator": {1: "Lena", 2: "Kim", 3: "Mia"}.get(creator, ""),
            "attribution_method": "last_message" if uid else None}


VENTES = [
    _v(101, "alice@gmail.com", 100, 100, "EUR", "2026-12-01T00:00:00+01:00"),
    _v(101, "alice@gmail.com", 50, 40, "USD", "2026-12-15T23:59:30+01:00", 2),
    _v(101, "alice@gmail.com", 999, 999, "EUR", "2026-12-16T00:00:00+01:00"),
    _v(102, "bob.k@gmail.com", 200, 160, "USD", "2026-12-10T14:00:00+01:00", 2),
    dict(_v(None, None, 70, 70, "EUR", "2026-12-05T10:00:00+01:00"), kind="tip", message_id="m1"),  # non attribuée
    _v(102, "bob.k@gmail.com", 30, 30, "EUR", "pas une date"),
    _v(999, "ancien@gmail.com", 10, 10, "EUR", "2026-12-08T09:00:00+01:00", 77),  # parti de MyPuls
    _v(101, "alice@gmail.com", 5, 5, "EUR", "2026-11-30T23:59:59+01:00"),
]
APPELS = []


def _api_team_money(start, end, **kw):
    APPELS.append((start, end))
    return {"ok": True, "ventes": list(VENTES), "tronque": False}


mypuls.api_team_money = _api_team_money
mypuls.api_users = lambda: {"ok": True, "membres": list(USERS_API)}
mypuls.api_creators_cached = lambda force=False: list(CREATORS)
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
check("ses créatrices sont gardées (pour savoir s'il est sur OnlyFans)", ann["101"]["creators"] == ["1", "2", "3"], str(ann["101"]))
check("/creators -> plateforme par créatrice", pe.plateformes() == PLATS, str(pe.plateformes()))
check("date ISO avec décalage lue à l'heure de Paris",
      pe._quand("2026-12-16T11:14:11+01:00") == dt.datetime(2026, 12, 16, 11, 14, 11))

print()
print("=" * 70)
print("3) Agrégation des ventes par user_id")
print("=" * 70)
a = pe.agreger_ventes(VENTES, dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59), PLATS)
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
check("Alice : sa part OnlyFans (50 $) et sa part MyM (100 €) séparées",
      al["of"]["usd"] == 50.0 and al["of"]["n"] == 1 and al["mym"]["eur"] == 100.0 and al["mym"]["n"] == 1, str(al))
check("les deux parts font le total", al["of"]["n"] + al["mym"]["n"] == al["n"])
check("non attribuée : rangée dans sa plateforme (MyM)",
      a["non_attribue"]["mym"]["n"] == 1 and a["non_attribue"]["of"]["n"] == 0, str(a["non_attribue"]))
check("créatrice inconnue de /creators : classée par devise, et comptée",
      a["plat_devinee"] == 1 and a["chatters"]["999"]["mym"]["eur"] == 10.0, str(a["plat_devinee"]))
check("ventes par plateforme : 2 OnlyFans, 3 MyM", a["n_plat"] == {"of": 2, "mym": 3}, str(a["n_plat"]))
dm = a["detail"]["mym"]
check("détail : Lena (MyM) a 2 ventes dont 1 sans membre (70 €)",
      dm["creatrices"]["1"]["name"] == "Lena" and dm["creatrices"]["1"]["n"] == 2
      and dm["creatrices"]["1"]["na_n"] == 1 and dm["creatrices"]["1"]["na_eur"] == 70.0, str(dm["creatrices"].get("1")))
check("détail : la vente sans membre est un pourboire venu d'un message",
      dm["creatrices"]["1"]["na_types"] == {"tip": {"n": 1, "eur": 70.0, "usd": 0.0}}
      and dm["creatrices"]["1"]["na_msg"] == 1, str(dm["creatrices"]["1"]))
check("détail par type : 1 pourboire, tous sans membre ; 2 médias payants, tous attribués",
      dm["types"]["tip"]["n"] == 1 and dm["types"]["tip"]["na_n"] == 1
      and dm["types"]["ppv"]["n"] == 2 and dm["types"]["ppv"]["na_n"] == 0, str(dm["types"]))
check("détail OnlyFans : Kim, 2 ventes, aucune sans membre",
      a["detail"]["of"]["creatrices"]["2"]["n"] == 2 and a["detail"]["of"]["creatrices"]["2"]["na_n"] == 0)
check("détail : la somme des non attribuées par créatrice = le total affiché",
      sum(c["na_n"] for pf in a["detail"].values() for c in pf["creatrices"].values()) == a["non_attribue"]["n"])
check("détail : comment MyPuls a attribué les autres", dm["methodes"] == {"last_message": 2}, str(dm["methodes"]))
sans = pe.agreger_ventes(VENTES, dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 15, 23, 59, 59))
check("/creators en panne : dollars = OnlyFans, euros = MyM",
      sans["chatters"]["102"]["of"]["usd"] == 200.0 and sans["plat_devinee"] == 5, str(sans["plat_devinee"]))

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
check("payé sur le net : le brut reste écrit dans l'explication", any("brut" in x for x in c2["calc"]), str(c2["calc"]))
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
check("base par défaut = le NET : Alice 100 € × 1,1 + 40 $ (50 $ −20 %) = 150 $",
      R["101"]["net_usd"] == 150.0 and j["pay"]["base"] == "after_fees", str(R["101"]))
check("Alice travaille sur OnlyFans ET MyM, Bob sur OnlyFans, Eudes sur MyM",
      R["101"]["plats"] == ["mym", "of"] and R["102"]["plats"] == ["of"] and R["103"]["plats"] == ["mym"],
      str([R[k]["plats"] for k in ("101", "102", "103")]))
check("totaux par plateforme : OnlyFans 200 $, MyM 121 $",
      j["pay"]["totals"]["of_usd"] == 200.0 and j["pay"]["totals"]["mym_usd"] == 121.0, str(j["pay"]["totals"]))
check("% de départ repris de la page Revenus (Bob 9 %)", R["102"]["pct"] == 9.0 and R["102"]["pct_defaut"], str(R["102"]))
check("l'API est interrogée avec un jour de marge",
      APPELS and APPELS[-1] == ("2026-11-30", "2026-12-16"), str(APPELS[-1:]))
check("le détail des non attribuées arrive jusqu'à la page",
      j["releve"]["detail"]["mym"]["creatrices"]["1"]["na_n"] == 1, str(j["releve"].get("detail"))[:200])
check("signalements : 1 illisible, 1 non attribuée",
      j["releve"]["illisibles"]["n"] == 1 and j["releve"]["non_attribue"]["n"] == 1)
check("quinzaine close figée sur disque", "2026-12-P1" in pe._load_figees())
n_appels = len(APPELS)
boss.get("/paieequipe/state?period=2026-12-P1")
check("quinzaine close : pas de nouvel appel MyPuls dans les dix minutes", len(APPELS) == n_appels)

r = boss.post("/paieequipe/pay/pct", data={"uid": "101", "pct": "12"})
check("% d'Alice réglé à 12", r.get_json().get("ok"), r.data[:120])
r = boss.post("/paieequipe/pay/pct", data={"uid": "101", "pct": "250"})
check("% > 100 refusé", not r.get_json().get("ok"))
r = boss.post("/paieequipe/pay/pct", data={"uids": "102,103", "pct": "7,5"})
check("% appliqué à plusieurs membres d'un coup", r.get_json().get("n") == 2, r.data[:120])
R = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
check("Alice : 150 $ × 12 % = 18 $", R["101"]["pay"] == 18.0 and not R["101"]["pct_defaut"], str(R["101"]))
check("Bob : 160 $ net × 7,5 % = 12 $", R["102"]["pay"] == 12.0, str(R["102"]))

# Section OnlyFans / section MyM
j = boss.get("/paieequipe/state?period=2026-12-P1&plat=of").get_json()
R = rows(j)
check("section OnlyFans : Alice et Bob, pas Eudes ni l'ancien", set(R) == {"101", "102"}, str(sorted(R)))
check("section OnlyFans : Alice n'y a que ses 40 $ net -> 4,80 $",
      R["101"]["net_usd"] == 40.0 and R["101"]["n"] == 1 and R["101"]["pay"] == 4.8, str(R["101"]))
check("section OnlyFans : total 200 $", j["pay"]["totals"]["net_usd"] == 200.0, str(j["pay"]["totals"]))
check("section OnlyFans : l'onglet MyM garde le total de TOUS (121 $), pas celui des seuls membres OnlyFans",
      j["pay"]["totals"]["mym_usd"] == 121.0 and j["pay"]["totals"]["of_usd"] == 200.0, str(j["pay"]["totals"]))
j = boss.get("/paieequipe/state?period=2026-12-P1&plat=mym").get_json()
R = rows(j)
check("section MyM : Alice, Eudes (y travaille, 0 vente) et l'ancien (y a vendu), pas Bob",
      set(R) == {"101", "103", "999"}, str(sorted(R)))
check("section MyM : Alice 100 € × 1,1 = 110 $", R["101"]["net_usd"] == 110.0, str(R["101"]))
check("les deux sections font le total d'Alice", 40.0 + 110.0 == 150.0)
boss.post("/paieequipe/pay/settings", data={"base": "amount"})
check("réglage « brut » : Alice repasse à 160 $",
      rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())["101"]["net_usd"] == 160.0)
boss.post("/paieequipe/pay/settings", data={"base": "after_fees"})

# Période libre : cours du jour, bornes à la minute
j = boss.get("/paieequipe/state?start=2026-12-09T00:00&end=2026-12-15T23:59").get_json()
R = rows(j)
check("période libre : seules les ventes de la plage (Alice 40 $, Bob 160 $ net)",
      R["101"]["net_usd"] == 40.0 and R["102"]["net_usd"] == 160.0 and "999" not in R, str({k: v["net_usd"] for k, v in R.items()}))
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
check("manager : voit qui est sur OnlyFans (Bobby) et qui est sur MyM (Eudes)",
      {m["pseudo"]: m["plats"] for m in j["directory"]} == {"Alice": ["mym", "of"], "Bobby": ["of"], "Eudes": ["mym"]},
      str([(m["pseudo"], m.get("plats")) for m in j["directory"]]))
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
check("payée : le montant versé reste 18 $", R["101"]["pay"] == 18.0 and R["101"]["paid"], str(R["101"]))
check("payée : l'écart avec le nouveau % est signalé (+12 $)", R["101"].get("ecart") == 12.0, str(R["101"]))
R = rows(boss.get("/paieequipe/state?period=2026-12-P1&plat=of").get_json())
check("section OnlyFans : pas de « payé » par moitié, mais on voit que la paie est faite",
      R["101"]["paid"] is False and R["101"]["paid_tout"] is True and R["101"]["pay"] == 8.0, str(R["101"]))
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

# Diagnostic d'un compte : lecture seule, réservée à la paye
def _api_get(path, params=None):
    if path == "team/messages/stats":
        return {"ok": True, "data": {"data": [
            {"user_id": None, "total_messages": 40, "ppv_messages": 30, "ppv_sold": 3, "distinct_fans": 30},
            {"user_id": 102, "total_messages": 9, "ppv_messages": 1, "ppv_sold": 0, "distinct_fans": 4}]}}
    if path == "team/messages":
        return {"ok": True, "data": {"data": [
            {"message_id": "a", "fan_id": i, "sender_user_id": None, "content": "Coucou  toi",
             "sent_at": "2026-12-03T10:00:0%d+01:00" % i} for i in range(5)] + [
            {"message_id": "b", "fan_id": 9, "sender_user_id": 102, "content": "rien que pour toi",
             "sent_at": "2026-12-04T22:10:00+01:00"}], "pagination": {"has_more": False}}}
    return {"ok": False, "error": "404"}


mypuls.api_get = _api_get
r = manu.get("/paieequipe/diag?creator=2&period=2026-12-P1")
check("diagnostic : refusé à un manager", r.status_code == 403, str(r.status_code))
j = boss.get("/paieequipe/diag?creator=2&period=2026-12-P1").get_json()
c0 = (j.get("comptes") or [{}])[0]
check("diagnostic : le compte, sa plateforme et ses membres affectés",
      c0.get("compte", {}).get("pseudo") == "Kim" and c0.get("affectes") == ["Alice", "Bobby"], str(c0)[:200])
check("diagnostic : messages par membre, « personne » compris",
      [x["membre"] for x in c0.get("messages_par_membre") or []] == ["(personne)", "Bobby"], str(c0.get("messages_par_membre")))
mv = c0.get("medias_vendus") or {}
check("diagnostic : 5 médias vendus sans expéditeur, 1 par Bobby",
      mv.get("par_expediteur") == {"(personne)": 5, "Bobby": 1}, str(mv.get("par_expediteur")))
check("diagnostic : l'envoi de masse se voit (même texte, même minute)",
      mv.get("textes_les_plus_repetes", [{}])[0] == {"n": 5, "debut": "Coucou toi"}
      and mv.get("minutes_a_5_envois_ou_plus") == 1 and mv.get("messages_dans_ces_minutes") == 5, str(mv))
check("diagnostic : une route en panne est dite, pas tue", "erreur" in (c0.get("ventes_par_membre") or {}), str(c0.get("ventes_par_membre")))

# Chatteurs Infloww : Lia (créatrice 4) est chattée dans Infloww, MyPuls ne lui attribue rien
import infloww            # noqa: E402
import revenus_segments   # noqa: E402

revenus_segments.COMPTES_OF = {4: ("Lia", "liasxcret"), 2: ("Kim", "kimof"), 50: ("Jessye", "jess")}
CREATORS.append({"id": 4, "pseudo": "Lia", "platform": "onlyfans", "currency": "USD", "active": True})
VENTES.extend([dict(_v(None, None, 100, 80, "USD", "2026-12-10T12:00:00+01:00", 4), creator="Lia", message_id="x1"),
               dict(_v(None, None, 50, 40, "USD", "2026-12-11T12:00:00+01:00", 4), creator="Lia")])


def _ms(j, h):
    return int(dt.datetime(2026, 12, j, h, tzinfo=dt.timezone.utc).timestamp() * 1000)


def _l(t, brut, net, employe, statut="done", attribue=None, devise="USD"):
    return {"t": t, "statut": statut, "brut": brut, "net": net, "devise": devise,
            "attribue": brut if attribue is None else attribue, "employe": employe}


LIGNES = [_l(_ms(10, 11), 10000, 8000, "e1"),                 # Myra : 100 $ brut, 80 $ net
          _l(_ms(11, 11), 5000, 4000, ""),                    # sans chatteur
          _l(_ms(11, 12), 9900, 7920, "e1", statut="undo"),   # remboursée
          _l(_ms(20, 11), 7000, 5600, "e2"),                  # hors période
          _l(_ms(12, 11), 3000, 2400, "e1", devise="EUR")]    # autre devise
a = pe.agreger_infloww(LIGNES, dt.datetime(2026, 12, 9), dt.datetime(2026, 12, 15, 23, 59, 59))
check("Infloww : 1 vente à Myra (100 $ brut, 80 $ net), 1 sans chatteur (50 $)",
      a["par"] == {"e1": {"n": 1, "usd": 100.0, "usd_af": 80.0}} and a["sans_n"] == 1 and a["sans_usd"] == 50.0, str(a))
check("Infloww : remboursée et autre devise comptées à part, hors période ignorée",
      a["exclues"] == 1 and a["autres"] == 1 and a["n"] == 2, str(a))
a2 = pe.agreger_infloww([_l(_ms(10, 11), 10000, 8000, "e1", attribue=5000)],
                        dt.datetime(2026, 12, 9), dt.datetime(2026, 12, 15))
check("Infloww : vente créditée à moitié -> 50 $ brut, 40 $ net", a2["par"]["e1"] == {"n": 1, "usd": 50.0, "usd_af": 40.0}, str(a2))
check("Infloww : heure de Paris (11 h UTC = 12 h) coupée à la minute",
      pe.agreger_infloww(LIGNES[:1], dt.datetime(2026, 12, 10, 12, 1), dt.datetime(2026, 12, 15))["n"] == 0
      and pe.agreger_infloww(LIGNES[:1], dt.datetime(2026, 12, 10, 12, 0), dt.datetime(2026, 12, 15))["n"] == 1)

_table = revenus_segments.COMPTES_OF
revenus_segments.COMPTES_OF = {3992: ("Lia", "liasxcret"), 3107: ("Jessye", "jess")}
check("Infloww : Lia y porte un autre pseudo que dans la table du site, Jessye le sien",
      pe.comptes_infloww() == {"3992": {"nom": "Lia", "pseudo": "aileney"}, "3107": {"nom": "Jessye", "pseudo": "jess"}},
      str(pe.comptes_infloww()))
revenus_segments.COMPTES_OF = _table
LUS = []
infloww.configure = lambda: True
infloww.creatrices = lambda: [{"id": "900", "userName": "LiasXcret"}, {"id": "901", "userName": "kimof"}]
infloww.ventes_attribuees = lambda cid, d0, d1: (LUS.append(cid) or {"lignes": list(LIGNES), "tronque": []})
infloww.employes = lambda: {"liste": [{"id": "e1", "nom": "Myra", "statut": "Activated"}]}
pe._CACHE.clear()
URL_L = "/paieequipe/state?start=2026-12-09T00:00&end=2026-12-15T23:59"
j = boss.get(URL_L + "&plat=of").get_json()
R = rows(j)
cp = {c["nom"]: c for c in j["releve"]["infloww"]["comptes"]}
check("Infloww : Myra apparaît dans la section OnlyFans, sans rien saisir",
      "ifw:e1" in R and R["ifw:e1"]["pseudo"] == "Myra" and R["ifw:e1"]["source"] == "infloww"
      and R["ifw:e1"]["comptes"] == ["Lia"] and R["ifw:e1"]["plats"] == ["of"], str(R.get("ifw:e1")))
check("Infloww : Myra payée sur le net (80 $)", R["ifw:e1"]["net_usd"] == 80.0 and R["ifw:e1"]["n"] == 1, str(R["ifw:e1"]))
check("Infloww : Lia lue (2 ventes, 150 $, 1 sans chatteur), et recoupée avec MyPuls (2 ventes, 150 $)",
      cp["Lia"]["etat"] == "lu" and cp["Lia"]["n"] == 2 and cp["Lia"]["usd"] == 150.0 and cp["Lia"]["sans_n"] == 1
      and cp["Lia"]["mypuls_n"] == 2 and cp["Lia"]["mypuls_usd"] == 150.0 and cp["Lia"]["chatteurs"] == 1, str(cp["Lia"]))
check("JAMAIS DEUX SOURCES : Kim, que MyPuls attribue, n'est pas lue dans Infloww",
      cp["Kim"]["etat"] == "mypuls" and LUS == ["900"], "%s %s" % (cp["Kim"], LUS))
check("Infloww : un compte que MyPuls ne voit pas n'est pas lu", cp["Jessye"]["etat"] == "hors_mypuls", str(cp["Jessye"]))
check("Infloww : les ventes de Lia ne sont plus comptées « à personne » chez MyPuls",
      j["releve"]["non_attribue"]["of"]["n"] == 0 and j["releve"]["detail"]["of"]["creatrices"]["4"].get("infloww") is True,
      str(j["releve"]["non_attribue"]))
check("Infloww : Alice et Bob (MyPuls) restent là, inchangés",
      R["101"]["net_usd"] == 40.0 and R["102"]["net_usd"] == 160.0, str({k: v["net_usd"] for k, v in R.items()}))
check("Infloww : absente de la section MyM", "ifw:e1" not in rows(boss.get(URL_L + "&plat=mym").get_json()))
r = boss.post("/paieequipe/pay/pct", data={"uid": "ifw:e1", "pct": "10"})
check("Infloww : % réglé pour Myra -> 80 $ × 10 % = 8 $",
      r.get_json().get("ok") and rows(boss.get(URL_L).get_json())["ifw:e1"]["pay"] == 8.0, r.data[:120])
r = boss.post("/paieequipe/team/member_add", data={"team": tid, "uid": "ifw:e1"})
check("Infloww : Myra se range dans une équipe", r.get_json().get("ok") and pe._load()["members"]["ifw:e1"].get("pseudo") == "Myra", r.data[:120])
r = boss.post("/paieequipe/team/member_add", data={"team": tid, "uid": "ifw:inconnu"})
check("Infloww : employé inconnu refusé", not r.get_json().get("ok"))
# Comptes OnlyFans que MyPuls ne voit pas du tout : lus dans Infloww seul
LUS.clear()
infloww.creatrices = lambda: [{"id": "900", "userName": "liasxcret"}, {"id": "901", "userName": "kimof"},
                              {"id": "902", "userName": "jess"}, {"id": "903", "userName": "lunaw", "nickName": "Luna"},
                              {"id": "904", "userName": "jess", "name": "Jess bis"}]
pe._CACHE.clear()
j = boss.get(URL_L + "&plat=of").get_json()
R = rows(j)
cp = {c["nom"]: c for c in j["releve"]["infloww"]["comptes"]}
check("Infloww seul : Jessye (table du site) et Luna (inconnue du site) sont lues, Kim toujours pas",
      cp["Jessye"]["etat"] == "lu" and cp["Jessye"]["seul"] is True and cp["Luna"]["etat"] == "lu"
      and cp["Luna"]["seul"] is True and cp["Lia"].get("seul") is False and cp["Kim"]["etat"] == "mypuls"
      and sorted(LUS) == ["900", "902", "903", "904"], "%s %s" % (sorted(LUS), sorted(cp)))
check("Infloww seul : un second compte du même pseudo a sa propre fiche",
      cp.get("Jess bis (2e compte Infloww)", {}).get("etat") == "lu", str(sorted(cp)))
check("Infloww seul : Myra cumule ses quatre comptes (4 ventes, 320 $ net)",
      R["ifw:e1"]["n"] == 4 and R["ifw:e1"]["net_usd"] == 320.0
      and R["ifw:e1"]["comptes"] == ["Jess bis (2e compte Infloww)", "Jessye", "Lia", "Luna"], str(R["ifw:e1"]))
check("Infloww seul : ses ventes comptent dans l'onglet OnlyFans, celles de Lia une seule fois",
      j["releve"]["n_plat"]["of"] == 4 + 3 * 2, str(j["releve"]["n_plat"]))
check("Infloww seul : types de vente rendus", cp["Luna"]["types"] == {"?": {"n": 2, "usd": 150.0, "sans_n": 1}}, str(cp["Luna"].get("types")))
check("Infloww seul : rien dans la section MyM", "ifw:e1" not in rows(boss.get(URL_L + "&plat=mym").get_json()))

infloww.creatrices = lambda: [{"id": "901", "userName": "kimof"}]
pe._CACHE.clear()
j = boss.get(URL_L + "&plat=of").get_json()
cp = {c["nom"]: c for c in j["releve"]["infloww"]["comptes"]}
check("clé Infloww qui ne voit pas Lia : dit, et ses ventes restent « à personne »",
      cp["Lia"]["etat"] == "illisible" and j["releve"]["infloww"]["ok"] is False
      and j["releve"]["non_attribue"]["of"]["n"] == 2 and not j["releve"]["infloww"]["passager"], str(cp["Lia"]))
check("… et Myra, déjà réglée, reste listée avec 0 $", rows(j)["ifw:e1"]["net_usd"] == 0 and rows(j)["ifw:e1"]["pseudo"] == "Myra", str(rows(j).get("ifw:e1")))


def _boum():
    raise RuntimeError("503")


infloww.creatrices = _boum
pe._CACHE.clear()
j = boss.get(URL_L).get_json()
cp = {c["nom"]: c for c in j["releve"]["infloww"]["comptes"]}
check("Infloww en panne : erreur nommée, relevé marqué passager (jamais figé), MyPuls intact",
      cp["Lia"]["etat"] == "erreur" and j["releve"]["infloww"]["passager"] is True
      and rows(j)["102"]["net_usd"] == 160.0, str(j["releve"]["infloww"])[:200])

# Une quinzaine close n'est pas définitive : MyPuls corrige des rattachements après coup
infloww.creatrices = lambda: [{"id": "901", "userName": "kimof"}]
pe._CACHE.clear()
boss.get("/paieequipe/state?period=2026-12-P1")
avant = rows(boss.get("/paieequipe/state?period=2026-12-P1").get_json())
for v in VENTES:
    if v.get("attributed_user_id") == 101 and v.get("currency") == "EUR":
        v["attributed_user_id"], v["attributed_user"] = 102, "bob@x.fr"     # un manager corrige
        break
else:
    check("jeu d'essai : une vente en euros d'Alice à déplacer", False)
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
check("relue il y a moins de dix minutes : encore l'ancienne répartition",
      rows(j)["101"]["n"] == avant["101"]["n"] and not j["releve"].get("revision"))
pe._RELU.clear()
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
rv = j["releve"].get("revision") or {}
# Alice et Bob sont déjà payés sur cette quinzaine : leur montant versé reste,
# et c'est l'« écart » qui dit que le calcul d'aujourd'hui n'est plus le même.
check("dix minutes plus tard : la correction de MyPuls est prise (écart − pour Alice, + pour Bob)",
      rows(j)["101"]["pay"] == avant["101"]["pay"]
      and (rows(j)["101"].get("ecart") or 0) < (avant["101"].get("ecart") or 0)
      and (rows(j)["102"].get("ecart") or 0) > (avant["102"].get("ecart") or 0),
      "%s %s" % (rows(j)["101"].get("ecart"), rows(j)["102"].get("ecart")))
check("… et la page DIT qui a bougé", sorted(m["uid"] for m in rv.get("membres") or []) == ["101", "102"], str(rv)[:200])
pe._RELU.clear()
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
check("relecture sans changement : l'avertissement reste", (j["releve"].get("revision") or {}).get("membres") == rv.get("membres"))
_now = pe._maintenant
pe._maintenant = lambda: _now() + dt.timedelta(days=60)
pe._RELU.clear()
n_appels = len(APPELS)
j = boss.get("/paieequipe/state?period=2026-12-P1").get_json()
check("après 45 jours : relevé définitif, plus aucun appel", len(APPELS) == n_appels and j["releve"].get("definitif") is True)
pe._maintenant = _now

# Les équipes, pour cocher une équipe dans la page Revenus
_m = boss.post("/paieequipe/team/member_add", data={"team": tid, "uid": "101"}).get_json()
r = boss.get("/paieequipe/equipes.json").get_json()
eq = {e["nom"]: e for e in r.get("equipes") or []}
check("jeu d'essai : Alice rangée dans une équipe", _m.get("ok"), "%s %s" % (_m, pe._load()["members"].get("101")))
check("équipes : rendues avec les e-mails de leurs membres, sans les chatteurs Infloww",
      r.get("ok") and eq and all(e["emails"] and all("@" in m for m in e["emails"]) for e in eq.values()), str(r)[:200])
check("équipes : refusées à qui ne gère pas la paye", manu.get("/paieequipe/equipes.json").status_code == 403)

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
