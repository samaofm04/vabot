# -*- coding: utf-8 -*-
"""Verifications de relances_semaine, sans reseau ni vraies donnees.

python tests_relances_semaine.py
"""
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask

import relances_semaine as sem
import relances_site as rs

ECHECS = []
T = Path(tempfile.mkdtemp())
rs.FICHIER, sem.FICHIER = T / "r.json", T / "s.json"


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


ecrits, vu = [], {}


def mcp(outil, args):
    ecrits.append(outil)
    auj = datetime.now(sem.PARIS)
    h = lambda n: (auj - timedelta(minutes=n)).isoformat()
    return vu.get("mp") or {
        "campaigns": [{"sent_at": h(2), "content": "Hello tes la ?", "recipients": {"delivered": 10}, "sent_by": "x", "price": 0},
                      {"sent_at": "n'importe", "content": "date cassee"}],
        "native_mass_dms": [{"sent_at": h(2), "text": "Hello tes la ?", "sent": 10, "viewed": 1},
                            {"sent_at": h(1500), "text": "Ma pote &amp; moi https://onlyfans.com/x", "sent": 5, "viewed": 0},
                            {"sent_at": h(1600), "text": "tu fais quoi de beau toi \ufffd", "sent": 5, "viewed": 0}]}


app = Flask(__name__)
PROPRIO = [True]
rs.register(app, {"is_auth": lambda: True, "is_admin": lambda: True, "cle": lambda: "x", "comptes_mym": lambda: [], "session_mypuls": (lambda: None, lambda s: None), "mypuls": mcp,
                  "is_proprio": lambda: PROPRIO[0]})
c = app.test_client()


def api(quoi, corps=None, m="julia-of"):
    return c.post(f"/push-planning/api/{m}/{quoi}", json=corps or {}).get_json()


rep = []
rs._appeler = lambda cle, s, m: (vu.update(s=s, m=m), rep.pop(0))[1]

# --- page et MyPuls
rq = c.get("/push-planning")
t = rq.get_data(as_text=True)
ok(not re.search(r"\{\{|/\*CFG", t) and '"julia-mym"' in t, "gabarit rempli")
ok(len(sem.MODELES) == 9 and {m["nom"] for m in sem.MODELES.values()} == {"Alicia", "Emma", "Lola", "Amelia", "Julia", "Sarah"}
   and 3992 not in {m["id"] for m in sem.MODELES.values()}, "les six models, sans Lia")
ok(rq.headers["X-Frame-Options"] == "SAMEORIGIN", "la page s'ouvre dans le site, et nulle part ailleurs")
js = T / "p.js"
js.write_text(re.search(r"<script>(.*)</script>", t, re.S).group(1), encoding="utf-8")
if shutil.which("node"):
    ok(subprocess.run(["node", "--check", str(js)], capture_output=True).returncode == 0, "script valide")
PROPRIO[0] = False
ok(c.get("/push-planning").status_code == 302 and c.get("/relances").status_code == 403
   and c.post("/push-planning/api/julia-of/annuler", json={}).status_code == 403
   and c.post("/relances/api/ajouter", json={}).status_code == 403 and c.get("/posts-feed").status_code == 200,
   "un autre admin n'a ni Push Planning ni Relances")
PROPRIO[0] = True
ok(api("nombre", {"n": 3})["nombre"] == 3 and sem.nombre("julia-of") == 3 and sem.nombre("julia-mym") == 5
   and "illisible" in api("nombre", {"n": 99})["erreur"], "messages par jour : gardes, un reglage par compte")
ok([str(x) for x in sem.bornes("2026-12")] == ["2026-11-30", "2027-01-03"], "le calendrier va du lundi au dimanche")
j = api("mypuls")
ok([e["texte"] for e in j["envois"]] == ["Hello tes la ?", "Ma pote & moi https://onlyfans.com/x", "tu fais quoi de beau toi"],
   "envois : doublon regroupe, entites et caractere casse nettoyes")
n1 = len(ecrits)
ok([e["sfs"] for e in j["envois"]] == [False, True, False], "les SFS sont reperes")
ok(all(map(sem.est_sfs, ("Ma copine Marie vient de se lancer", "SON ABO EST GRATUIT ICI", "Zoé, 18 ans " + "x" * 230 + "…")))
   and not any(map(sem.est_sfs, ("tu viens voir ta copine ce soir ? 😈", "T'es là mon chaton…"))), "SFS dont MyPuls a coupe le lien, sans cacher une relance")
ok("!e.sfs&&" in t, "les SFS ne sont pas dans le calendrier")
api("mypuls")
ok(len(ecrits) == n1 > 0, "MyPuls : lu une fois, garde 5 minutes, jamais ecrit")
vu["mp"] = {"erreur": "HTTP 500"}
ok("MyPuls ne répond pas" in api("mypuls", m="julia-mym")["erreur"], "panne MyPuls dite clairement")

# --- generer
d0 = datetime.now(sem.PARIS).date() + timedelta(days=1)
D = [(d0 + timedelta(days=i)).isoformat() for i in range(7)]
L = [{"jour": d, "k": k, "h": h} for d in D for k, h in (("matin", 500), ("soir", 1200), ("nuit", 1515))]
ok("recharge" in api("generer", {"lignes": [{"jour": "2020-01-01", "k": "soir", "h": 1200}]})["erreur"], "une page de la veille est refusee")
rep.append(("", "Claude est saturé"))
ok(api("generer", {"lignes": L})["erreur"] == "Claude est saturé" and sem.semaine("julia-of") is None, "un echec ne cree rien")
uns = ["tu fais quoi là ? 😘", "ce soir je suis pas sage 😈", "tu dors ?"]
R = [f"{uns[i % 3]} v{i} " + chr(97 + i) * 12 for i in range(21)]
R[1] = "bien dormi toi ? 😘"
R[4] = "tu fais quoi de beau toi"
R[7] = "viens sur snap"
R[10] = R[9]
rep.append(("\n".join(f"{i}|{t}" for i, t in enumerate(R, 1)), ""))
s = api("generer", {"lignes": L})["semaine"]
ok(len(s["lignes"]) == 21 and sem.jour_lisible(D[0]) in vu["m"] and "plusieurs jours" in vu["m"], "21 lignes, les jours sont dans la demande")
ok("tu fais quoi de beau toi" in vu["m"] and "Ma pote" not in vu["m"], "les vrais envois sont a eviter, pas les SFS")
rep.append(("3|trop insistant\n99|rien", ""))
s = api("analyser")["semaine"]
A = {i: x["avis"] for i, x in enumerate(s["lignes"]) if x["avis"]}
ok(set(A) == {1, 2, 4, 7, 10}, f"analyse : les bons messages en rouge ({A})")
ok(A[1] == "parle du matin" and A[2] == "trop insistant" and A[4].startswith("déjà envoyé") and A[7] == "pas écrit"
   and A[10].startswith("presque pareil"), "analyse : la raison est juste")
i2 = s["lignes"][2]["id"]
api("bon", {"id": i2})
rep.append(("", "panne."))
j = api("analyser")
ok(not j["semaine"]["lignes"][2]["avis"] and j["semaine"]["lignes"][1]["avis"] and "panne" in j["note"],
   "« C'est bon » tient, et Claude en panne laisse les controles simples")

C = [{"id": i, "jour": D[i], "h": 1200, "k": k, "t": t} for i, (k, t) in enumerate(
    [("soir", "un truc pour le réveiller ?"), ("nuit", "encore réveillé toi ? 😈"), ("soir", "alors, bien réveillé ?"), ("nuit", "bien dormi ?")])]
ok(sem.controles(C, []) == {2: "parle du matin", 3: "parle du matin"}, "« réveiller », et « encore réveillé » la nuit : pas d'alerte")
# --- deux photos par jour sur OnlyFans, en plus des messages
def mcp_ph(outil, args):
    if outil == "list_media_collections":
        return {"collections": [{"id": 1, "name": "3/SCRIPT DOUCHE"}, {"id": 260, "name": "PUSH"}]}
    return {"media": [{"id": 10, "type": "photo", "thumb_url": "u10"}, {"id": 11, "type": "video", "thumb_url": "u11"}], "next_cursor": None,
            "col": args["collection_id"]}


ok(sem.photos("lola-of", mcp_ph)["photos"] == [["10", "u10"]], "les photos du dossier PUSH, sans video ni script")
ok(sem.photos_voulues("lola-of") == ["soir", "nuit"] and sem.photos_voulues("lola-mym") == [], "deux par jour sur OF, rien sur MYM")
api("regler_photos", {"photos": ["nuit"]}, "lola-of")
ok(sem.photos_voulues("lola-of") == ["nuit"] and "erreur" in api("regler_photos", {"photos": ["x"]}, "lola-of")
   and "erreur" in api("regler_photos", {"photos": ["nuit"]}, "lola-mym"), "reglable, et refuse ailleurs")
ok(sem.photos("lola-mym", mcp_ph)["dossier"] == "push", "MYM : les memes photos du dossier PUSH")
ok(sem.photos("sarah-mym", lambda o, a: {"collections": [{"id": 5, "name": "FEED"}, {"id": 6, "name": "Script 1"}]} if o == "list_media_collections"
              else mcp_ph(o, a)) == {"photos": [["10", "u10"]], "dossier": "feed"}, "MYM sans dossier PUSH : le feed")
vus_m = []
app0 = rs._appeler


def deux(cle, s, m):
    vus_m.append(m)
    return "\n".join(f"{i}|{'elle te plaît ' if 'part avec une photo' in m else 'tu fais quoi '}{i} {chr(97 + i) * 9}" for i in range(1, 22)), ""


rs._appeler = deux
LP = [{"jour": d, "k": k, "h": h, **p} for d in D for k, h, p in (("soir", 1251, {"ph": "10"}), ("nuit", 1521, {"ph": "10"}), ("matin", 500, {}))]
z = api("generer", {"lignes": LP}, "lola-of")["semaine"]["lignes"]
ok(len(z) == 21 and len(vus_m) == 2 and all(("ph" in x) == x["t"].startswith("elle te plaît") for x in z)
   and [x["h"] for x in z[:3]] == [500, 1251, 1521], "14 photos avec leur texte, rangees a leur heure")
api("photo", {"id": z[1]["id"], "ph": "12"}, "lola-of")
z2 = sem.semaine("lola-of")["lignes"]
ok(z2[1]["ph"] == "12" and z2[2]["ph"] == "10" and "erreur" in api("photo", {"id": "zz", "ph": "12"}, "lola-of")
   and "erreur" in api("photo", {"id": z[0]["id"], "ph": "<b>"}, "lola-of"), "changer une photo, elle seule")
api("photo", {"id": z[0]["id"], "ph": "12"}, "lola-of")
z3 = sem.semaine("lola-of")["lignes"]
ok(z3[0]["ph"] == "12" and z3[0]["t"] == z[0]["t"] and not z3[0]["avis"], "ajouter une photo a un message, sans toucher au texte")
api("photo", {"id": z[0]["id"], "ph": ""}, "lola-of")
api("photo", {"id": z[1]["id"], "ph": ""}, "lola-of")
z3 = sem.semaine("lola-of")["lignes"]
ok("ph" not in z3[0] and not z3[0]["avis"] and "ph" not in z3[1] and z3[1]["avis"] == sem.SANS_PHOTO
   and sem.controles(z3, [])[z3[1]["id"]] == sem.SANS_PHOTO, "retirer la photo : un texte qui en parlait passe en rouge")
api("photo", {"id": z[1]["id"], "ph": "12"}, "lola-of")
ok(not sem.semaine("lola-of")["lignes"][1]["avis"], "remettre la photo enleve le rouge")
ok("avec une photo" in sem._numerotes(z2), "l'analyse sait quels messages ont une photo")
rs._appeler = app0
sem.ATTENTE_S, rs0, rep0 = 0.1, rs._appeler, "\n".join(f"{i}|{t} b" for i, t in enumerate(R, 1))
rs._appeler = lambda *a: (time.sleep(.5), (rep0, ""))[1]
j1, j2 = api("generer", {"lignes": L}), api("generer", {"lignes": L})
ok(j1 == j2 == {"en_cours": True}, "ecriture longue : la page attend, un deuxieme clic n'en lance pas une autre")
n = 0
while api("suite").get("en_cours") and n < 30:
    n += 1
ok(1 <= n < 30 and len(api("suite")["semaine"]["lignes"]) == 21, "puis elle recoit la semaine")
sem.ATTENTE_S, rs._appeler = 25, rs0
ok("redémarré" in api("suite", m="julia-mym")["erreur"], "site redemarre pendant l'ecriture : dit clairement")
s = api("annuler")["semaine"]

# --- changer
i7 = s["lignes"][7]["id"]
rep.append(("1|coucou le remplaçant", ""))
s = api("refaire", {"id": i7})["semaine"]
ok(s["lignes"][7]["t"] == "coucou le remplaçant" and s["lignes"][6]["t"] == R[6], "refaire : ce message seulement")
ok(api("annuler")["semaine"]["lignes"][7]["t"] == "", "annuler revient en arriere")
ok("Rien à annuler" in api("annuler")["erreur"], "un seul retour en arriere")
rep.append((f"2|21:30|autre idée 😏\n3|-|-\n+|{D[1]}|00:40|tu dors pas ?\n5|20:00|{R[4]}", ""))
j = api("demander", {"texte": "le premier soir je suis pas fan"})
S = {x["t"]: x for x in j["semaine"]["lignes"]}
ok(S["autre idée 😏"]["h"] == 1290 and S["autre idée 😏"]["k"] == "soir" and i2 not in {x["id"] for x in j["semaine"]["lignes"]}, "demande : texte, heure, retrait")
ok(S["tu dors pas ?"]["h"] == 1480 and S["tu dors pas ?"]["k"] == "nuit", "demande : ajout apres minuit range dans la nuit")
ok(len(j["touches"]) == 3 and "pas fan" in vu["m"], "un message identique n'est pas compte comme change")
rep.append(("?|Lequel, 08:20 ou 20:00 ?", ""))
ok(api("demander", {"texte": "change-le"})["erreur"].startswith("Lequel"), "demande floue : la question remonte")
rep.append(("1|08:20|viens sur telegram", ""))
ok("pas permis" in api("demander", {"texte": "x"})["erreur"], "un texte interdit ne passe pas")
i0 = j["semaine"]["lignes"][0]["id"]
ok(api("texte", {"id": i0, "t": " à moi "})["semaine"]["lignes"][0]["t"] == "à moi", "correction a la main gardee")
ok(sem.semaine("julia-mym") is None, "les deux comptes sont separes")
n0 = len(ecrits)
futur = (datetime.now(sem.PARIS) + timedelta(days=70)).strftime("%Y-%m")
ok(api("mypuls", {"mois": futur})["envois"] == [] and len(ecrits) == n0, "un mois a venir : rien a demander a MyPuls")
TOUS = [{"sent_at": f"2026-10-{1 + i % 28:02d}T10:{i // 28:02d}:00+02:00", "text": f"m{i}", "sent": 1} for i in range(84)]


def natif(o, a):                       # comme MyPuls : 50 au plus, « offset » ignore
    return {"native_mass_dms": [x for x in TOUS if a["from"] <= x["sent_at"][:10] <= a["to"]][:50]}


rr = sem.envoyes("julia-of", natif, "2026-10")
ok(len(rr["envois"]) == 84 and rr["complet"], "plus de 50 envois dans le mois : aucun ne manque")
TOUS = [{**TOUS[0], "sent_at": f"2026-09-01T10:{i:02d}:00+02:00", "text": f"n{i}"} for i in range(60)]
ok(not sem.envoyes("julia-of", natif, "2026-09")["complet"], "plus de 50 dans une semaine : la coupure est dite")
ok(set(ecrits) == {"list_mass_messages"}, "aucune ecriture dans MyPuls, du debut a la fin")

# --- valider, puis programmer dans MyPuls
def refuse(f):
    try:
        f()
    except ValueError:
        return True
    return False


J1, J2 = [(d0 + timedelta(days=i)).isoformat() for i in (0, 1)]
hier = (d0 - timedelta(days=2)).isoformat()
LI = [dict(id=f"l{n}", jour=j, k="soir", h=h, t=t, avis=a, **p) for n, (j, h, t, a, p) in enumerate([
    (J1, 1226, "tu fais quoi ce soir", "", {}), (J1, 566, "deja debout ?", "", {}), (J1, 1520, "tu dors pas", "", {}),
    (J2, 900, "bizarre", "trop long", {}), (J2, 960, "ma photo", "", {"ph": "12"}), (hier, 900, "vieux", "", {}), (J2, 1000, "coucou toi", "", {})])]
sem._modifier("lola-mym", lambda s: {"genere": 1, "lignes": LI, "avant": {"lignes": []}})
T0 = sem.titres(LI)
an, mo, jo = J2.split("-")
ok(T0["l2"].startswith(f"Relance {int(jo)} {sem.MOIS[int(mo) - 1]} · 1h20 · 1 sur ") and T0["l1"].endswith("· 9h26 · 1 sur 2"), "titre : vrai jour, heure, rang")
ok(sem.moment(LI[2]).isoformat().startswith(J2 + "T01:20") and sem.moment({"jour": "2026-12-24", "h": 60}).utcoffset() == timedelta(hours=1), "25h20 = 1h20 le lendemain, heure de Paris")
ok(refuse(lambda: sem.prendre("lola-mym", "l0")), "un message pas valide ne part pas, meme demande a la main")
def accorder():
    sem.accorder("lola-mym", {x["id"]: sem._vue(x) for x in sem.semaine("lola-mym")["lignes"]})
    return sem.semaine("lola-mym")


s = accorder()
ok({x["id"] for x in s["lignes"] if x.get("ok")} == {"l0", "l1", "l2", "l4", "l6"}, "valider laisse de cote : a revoir, heure passee ; une photo peut partir")
j = sem.a_programmer("lola-mym", [{"id": 4382, "name": "Pas de masse mineur"}, {"id": 2760, "name": "Non Masse DM"}, {"id": 5502, "name": "SPENDER"}, {"id": 9, "name": "Nono massage"}])
ok([m["id"] for m in j["messages"]] == ["l1", "l0", "l2", "l4", "l6"] and j["groupes"]["exclure"] == [4382, 2760], "dans l'ordre des heures ; « pas de masse » exclus d'office")
ok(j["cotes"] == {"à revoir": 1, "heure passée": 1}, "ce qui est laisse de cote est compte")
ok(sem.regler_groupes("lola-mym", {"limiter": [], "exclure": [5502]})["ok"] and sem.a_programmer("lola-mym", [{"id": 4382, "name": "Pas de masse"}])["groupes"]["exclure"] == [5502],
   "son choix de groupes est retenu, et prime")
ok(refuse(lambda: sem.regler_groupes("lola-mym", {"limiter": [1], "exclure": [1]})) and refuse(lambda: sem.regler_groupes("lola-mym", {"limiter": ["1"], "exclure": []})), "groupes illisibles refuses")
s = api("texte", {"id": "l6", "t": "autre"}, "lola-mym")["semaine"]
ok(not next(x for x in s["lignes"] if x["id"] == "l6").get("ok"), "un message change apres coup n'est plus valide")
p = sem.prendre("lola-mym", "l0")
ok(p["texte"] == "tu fais quoi ce soir" and p["ts"] == int(sem.moment(LI[0]).timestamp()) and p["titre"] == T0["l0"] and not p["mid"], "un message pris : texte, titre, heure")
ok(refuse(lambda: sem.prendre("lola-mym", "l0")), "le meme message ne peut pas etre pris deux fois")
ok(sem.a_programmer("lola-mym")["incertains"] == 1, "sans reponse, il est « a verifier », jamais repris seul")
sem.resultat("lola-mym", "l0", "rate", 77)
ok(sem.prendre("lola-mym", "l0")["mid"] == 77, "refuse par MyPuls : on reprend le message deja cree")
sem.resultat("lola-mym", "l0", "fait", 77)
sem.resultat("lola-mym", "l0", "rate")
j = sem.a_programmer("lola-mym")
ok(j["programmes"] == 1 and "l0" not in {m["id"] for m in j["messages"]}, "programme : compte, et plus propose")
ok("déjà programmé" in api("texte", {"id": "l0", "t": "zzz"}, "lola-mym")["erreur"] and "erreur" in api("photo", {"id": "l0", "ph": "5"}, "lola-mym")
   and "erreur" in api("annuler", m="lola-mym"), "un message programme ne change plus ici")
rep.append(("1|matin 😏\n2|soir 😏", ""))
r = api("generer", {"lignes": [{"jour": J1, "k": "matin", "h": 500}, {"jour": J2, "k": "soir", "h": 1200}]}, "lola-mym")["semaine"]["lignes"]
ok({x["id"] for x in r if x["jour"] == J1} == {"l0", "l1", "l2"} and [x["h"] for x in r if x["jour"] == J2] == [1200] and not [x for x in r if x["jour"] == hier],
   "nouvelle semaine : le jour deja programme reste entier, les autres sont refaits")
ok("déjà programmé" in api("generer", {"lignes": [{"jour": J1, "k": "matin", "h": 500}]}, "lola-mym")["erreur"], "un jour programme ne se regenere pas, et c'est dit") if not rep.append(("1|x", "")) else None
rep.clear()
J3 = (d0 + timedelta(days=20)).isoformat()
accorder()
rep.append(("1|plus tard 😏", ""))
r = api("generer", {"lignes": [{"jour": J3, "k": "soir", "h": 1200}]}, "lola-mym")["semaine"]["lignes"]
ok([x["jour"] for x in r if x["jour"] > J1] == [J2, J3] and next(x for x in r if x["jour"] == J2).get("ok"), "un seul jour, plus loin : les autres restent, valides compris")
ok("soir 😏" in vu["m"], "les messages des autres jours sont a eviter")
ok("lignes" in api("annuler", m="lola-mym")["semaine"] and J3 not in {x["jour"] for x in sem.semaine("lola-mym")["lignes"]}, "et ca s'annule")
G14 = [{"jour": (d0 + timedelta(days=i)).isoformat(), "k": "soir", "h": 1081 + 25 * n} for i in range(14) for n in range(8)]
rep += [("\n".join(f"{i}|{l} {i * 7919 % 997}" for i in range(1, 57)), "") for l in ("lot un", "lot deux")]
r = api("generer", {"lignes": G14}, "alicia-mym")["semaine"]["lignes"]
ok(len(r) == 112 and all(x["t"] for x in r) and "lot un 940" in vu["m"] and not rep, "14 jours : deux lots, le second evite le premier")
ok("erreur" in api("generer", {"lignes": [{"jour": (d0 + timedelta(days=i)).isoformat(), "k": "soir", "h": 1200} for i in range(15)]}, "alicia-mym"), "pas plus de 14 jours")
s = api("liberer", {"id": "l0"}, "lola-mym")["semaine"]
ok(not {"mp", "ok", "mid"} & set(next(x for x in s["lignes"] if x["id"] == "l0")), "« il n'y est plus » : de nouveau a valider")
ok(refuse(lambda: sem.accorder("lola-of", {"a": "b"})), "OnlyFans : pas de programmation")
ok(set(ecrits) == {"list_mass_messages"}, "le serveur n'a toujours rien ecrit dans MyPuls")

print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
