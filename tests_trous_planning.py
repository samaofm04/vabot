# -*- coding: utf-8 -*-
"""Les trous du planning sur 7 jours. Discord est faux, et tout tourne dans une
copie du code : le vrai data/ n'est ni lu ni ecrit, rien n'est envoye.
    python tests_trous_planning.py
"""
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
BOT = Path(tempfile.mkdtemp(prefix="trous_"))
for f in ICI.iterdir():
    if f.is_file() and f.suffix in (".py", ".js", ".css", ".html", ".json") and not f.name.startswith("tests_"):
        shutil.copy2(f, BOT / f.name)
shutil.copytree(ICI / "cogs", BOT / "cogs")
(BOT / "data").mkdir()
os.chdir(BOT)
sys.path[:] = [str(BOT)] + [p for p in sys.path if p and Path(p).resolve() != ICI]
for cle in list(os.environ):
    if any(x in cle.upper() for x in ("TOKEN", "KEY", "VA_MACHINE_PROD")):
        os.environ.pop(cle)

import absences_chatteurs as ac
import chatting
import planning_discord as pl
import pointage_discord as pt
import safe_json
import trous_planning as tp

OK = KO = 0


def check(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom + ("" if cond else f"  → {detail}"))


check("le code testé est la copie", Path(tp.__file__).resolve().parent == BOT.resolve())
Z = pt._zone()
LUN, S1, S2 = datetime(2026, 12, 28, 9, 5, tzinfo=Z), "2026-12-28", "2027-01-04"
UID = {"yelian": "11", "lamar": "12", "mazid": "13", "ivane": "14"}


def ligne(nom, creneau, off="", ok=True, semaines=None, discord=None):
    return {"id": f"{nom}{creneau}", "pseudo": nom, "creneau": creneau, "off": off, "modele": "", "statut": "Nouveau",
            "discord_username": nom.lower() if discord is None else discord, "roles_etat": "ok" if ok else "perdu",
            "presence_by_week": {s: {**chatting._empty_presence(), **p} for s, p in (semaines or {}).items()}}


def planning(of, mym=None):
    chatting._save({"edts": [
        {"id": "b", "name": "Planning OnlyFans", "rows": of},
        {"id": "a", "name": "Planning MYM", "rows": mym if mym is not None else [ligne(f"{n}{c[:2]}", c) for c in chatting.CRENEAUX for n in "ABC"]},
        {"id": "c", "name": "Planning Managers", "kind": "manager", "rows": [ligne("Boya", "9h-18h")]}]})


def absence(*xs):
    safe_json.write(ac.FICHIER_ETAT, {"demandes": {str(i): {"uid": u, "nom": n, "type": t, "statut": st, "jour": j, "marche": "OF",
                                                            "shift": s, "motif": "SECRET", "ts": i} for i, (u, n, t, st, j, s) in enumerate(xs)}})


BASE = lambda: [ligne("Yelian", "02h-08h"), ligne("Lamar", "14h-20h"), ligne("Mazid", "14h-20h"),
                ligne("Ivane", "08h-14h"), ligne("Ivane", "08h-14h"), ligne("Zed", "08h-14h"), ligne("Parti", "02h-08h", ok=False),
                ligne("Omar", "20h-02h", "Mardi"), ligne("Paul", "20h-02h")]
uid = lambda p: UID.get(p)
vue = lambda t=LUN: tp.calculer(uid, t)
case = lambda v, j, cr, m="OF": next(c for c in v["marches"][m] if c["jour"] == j and c["creneau"] == cr)

print("LE CALCUL")
planning(BASE())
v = vue()
check("7 jours, 4 shifts, deux marchés, sans les managers", set(v["marches"]) == {"OF", "MYM"} and all(len(c) == 28 for c in v["marches"].values()))
check("les jours partent d'aujourd'hui et passent à l'année suivante", v["jours"][0] == S1 and v["jours"][-1] == "2027-01-03")
check("sans le rôle du shift : pas compté", case(v, "2026-12-29", "02h-08h")["noms"] == ["Yelian"])
check("une personne : orange ; deux : rien", case(v, "2026-12-29", "02h-08h")["etat"] == "une" and case(v, "2026-12-29", "14h-20h")["etat"] == "ok")
check("deux lignes pour une personne : une seule personne", case(v, "2026-12-29", "08h-14h")["n"] == 2)
check("le jour de repos est retiré, ce jour-là seulement", case(v, "2026-12-29", "20h-02h")["noms"] == ["Paul"] and case(v, "2026-12-30", "20h-02h")["n"] == 2)
check("un shift fini est gris, celui en cours compte", case(v, S1, "02h-08h")["etat"] == "passe" and case(v, S1, "08h-14h")["etat"] == "ok")
check("les mêmes gens que l'image du planning", all(
    set(case(v, j, x["creneau"])["noms"]) >= {x["nom"]} for i, j in enumerate(v["jours"])
    for x in pl.lignes(chatting.list_edts()[0], S1) if x["jours"][i] not in (["OFF"], ["Absent"])))
check("l'empreinte des images ne change pas (pas de clé en plus)", "discord" not in pl.lignes(chatting.list_edts()[0], S1)[0])

planning([ligne("Yelian", "02h-08h", semaines={S1: {"mer": "Absent", "jeu": "Present+Absent", "ven": "Retard"}}),
          ligne("Lamar", "14h-20h", semaines={S2: {"lun": "Absent"}}), ligne("", "20h-02h", discord="")])
v = vue()
check("« Absent » dans la case : retiré ; demi-journée ou retard : là", [case(v, f"2026-12-{d}", "02h-08h")["n"] for d in (30, 31)] == [0, 1] and case(v, "2027-01-01", "02h-08h")["n"] == 1)
check("une ligne vide n'est personne", case(v, S1, "20h-02h")["etat"] == "zero")
check("la semaine d'après se lit dans SA semaine", case(vue(datetime(2026, 12, 31, 9, 5, tzinfo=Z)), S2, "14h-20h")["n"] == 0)

planning(BASE())
absence(("11", "Yelian 02-08", "absent", "ok", "2026-12-30", "2-8"), ("12", "Lamar", "absent", "attente", "2026-12-30", "14-20"),
        ("13", "Mazid", "retard", "ok", "2026-12-30", "14-20"), ("99", "Inconnu <b>", "absent", "ok", "2026-12-31", "2-8"))
v = vue()
c = case(v, "2026-12-30", "02h-08h")
check("absence validée : retirée", (c["n"], c["prevus"], c["absents"]) == (0, 1, ["Yelian"]))
check("absence pas encore validée, ou simple retard : toujours là", case(v, "2026-12-30", "14h-20h")["n"] == 2)
check("absence qu'on ne sait pas rattacher : montrée", [x["nom"] for x in v["perdues"]] == ["Inconnu <b>"])
check("Discord illisible : l'absence est montrée, pas oubliée", len(tp.calculer(lambda p: None, LUN)["perdues"]) == 2)
muet = tp.calculer(lambda p: None, LUN)
check("et la grille dit pourquoi", muet["muet"] and not v["muet"] and "Discord illisible" in tp.grille(muet))
planning([ligne("Yelian", "02h-08h", semaines={S1: {"mer": "Absent+Absent"}})])
absence(("99", "Inconnu", "absent", "ok", "2026-12-30", "20-2"))
check("un shift aux pseudos inconnus n'est pas Discord muet", vue()["perdues"] and not vue()["muet"])
absence()
check("« Absent+Absent » est un absent", case(vue(), "2026-12-30", "02h-08h")["n"] == 0)
planning(BASE())
lectures, vrai = [], ac.etat
ac.etat = lambda: lectures.append(1) or vrai()
absence(*[("11", "Y", "absent", "ok", f"2026-10-{j:02d}", "2-8") for j in range(1, 29)])
vue()
check("les vieilles demandes ne sont pas relues une par une", len(lectures) == 1, len(lectures))
ac.etat = vrai

planning([], None)
check("un planning vide n'est pas 28 trous", vue()["vides"] == ["OF"] and set(vue()["marches"]) == {"MYM"})

print("LE MESSAGE DU MATIN")
envois = []
tour = lambda t, rep="": tp.un_tour(uid, lambda x: envois.append(x) or rep, t)
planning(BASE())
absence()
absence(("11", "Yelian", "absent", "ok", "2026-12-30", "2-8"))
check("Discord muet à 9 h : on attend, sans rien écrire", tp.un_tour(lambda p: None, None, LUN).startswith("Discord muet") and not tp.ETAT.exists())
absence()
check("avant 9 h : rien", tour(datetime(2026, 12, 28, 8, 50, tzinfo=Z)) == "pas l’heure" and not tp.ETAT.exists())
check("un shift toujours à une personne ne sonne pas", tour(LUN) == "aucun trou" and tp.etat()["journal"] == [])
check("une seule fois par jour", tour(datetime(2026, 12, 28, 15, 0, tzinfo=Z)) == "pas l’heure")
absence(("11", "Yelian", "absent", "ok", "2026-12-30", "2-8"), ("12", "Lamar", "absent", "ok", "2027-01-02", "14-20"))
M = lambda d, mois=12, an=2026: datetime(an, mois, d, 9, 2, tzinfo=Z)
check("en essai : préparé, pas envoyé", tour(M(29)) == "préparé (essai)" and envois == [])
j = tp.etat()["journal"][-1]
print("    " + j["texte"].replace("\n", "\n    "))
check("le journal dit pour qui et en quel mode", j["mode"] == "essai" and "propriétaire" in j["pour"])
check("shift vide : annoncé avec l'absent", "OnlyFans 02h-08h, mer 30/12 (Yelian absent)" in j["texte"])
check("tombe à une personne : annoncé, avec qui reste", "OnlyFans 14h-20h, sam 02/01 : reste Mazid (Lamar absent)" in j["texte"])
check("ni motif, ni lien, ni montant", "SECRET" not in j["texte"] and "http" not in j["texte"] and "$" not in j["texte"])
tour(M(30))
check("redit seulement ce qui est encore vide", len(tp.etat()["journal"]) == 1 or "Mazid" not in tp.etat()["journal"][-1]["texte"])
absence()
planning([r for r in BASE() if r["pseudo"] != "Mazid"])
e = tp.etat()
safe_json.write(tp.ETAT, {**e, "dits": {}})     # samedi 14h-20h etait deja annonce : il ne serait pas redit
tour(M(31))
check("un départ : une ligne pour tous les jours", "14h-20h, tous les jours : reste Lamar" in tp.etat()["journal"][-1]["texte"], tp.etat()["journal"][-1]["texte"])
n = len(tp.etat()["journal"])
check("et il n'est dit qu'une fois", tour(M(1, 1, 2027)) == "aucun trou" and len(tp.etat()["journal"]) == n)

# L'interrupteur : la copie de secours dit « en_ligne », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "en_ligne"'), ("vide", ""), ("liste", '["en_ligne"]'),
                     ("mode d'un autre type", '{"mode": ["en_ligne"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        safe_json.write(tp.CONFIG, {"mode": "en_ligne"})
    tp.CONFIG.unlink() if contenu is None else tp.CONFIG.write_text(contenu, encoding="utf-8")
    lus = [tp.mode() for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
for mot in ("reel", "en_ligne"):
    safe_json.write(tp.CONFIG, {"mode": mot})
    check(f"fichier sain qui dit {mot} : en ligne", tp.mode() == "en_ligne")
for f in tp.CONFIG.parent.glob(tp.CONFIG.name + "*"):
    f.unlink()
safe_json.write(tp.CONFIG, {"mode": "nimporte"})
check("interrupteur illisible : essai", tp.mode() == "essai")
safe_json.write(tp.CONFIG, {"mode": "en_ligne"})
planning([r for r in BASE() if r["pseudo"] not in ("Mazid", "Yelian")])
avant = tp.etat()
check("en ligne, refus de Discord : l'état revient, on réessaie", tour(M(2, 1, 2027), "fermé") == "refusé" and tp.etat() == avant)
check("mais pas toutes les 5 minutes", tour(M(2, 1, 2027)).startswith("refusé, on") and len(envois) == 1)
DIX, ONZE = (datetime(2027, 1, 2, h, 5, tzinfo=Z) for h in (10, 11))
check("un envoi qui plante compte comme un refus", tp.un_tour(uid, lambda x: 1 / 0, DIX) == "refusé" and tp.etat() == avant)
check("en ligne : envoyé une fois", tour(ONZE) == "envoyé" and len(envois) == 2 and tour(ONZE) == "pas l’heure")
ecrire, safe_json.write = safe_json.write, lambda *a, **k: False
check("état pas écrit : rien ne part", tour(M(3, 1, 2027)) == "état non écrit, rien envoyé" and len(envois) == 2)
safe_json.write = ecrire
long = tp._tenir("**titre**\n" + "\n".join(f"• ligne {i} " + "x" * 80 for i in range(60)))
check("un message trop long dit combien il en manque", len(long) < 2000 and f"… et {60 - long.count('• ligne')} de plus" in long)
garde = tp.etat()
safe_json.write(tp.ETAT, {"jour": None, "habitude": [], "dits": {"x": 1}, "journal": "?"})
check("état abîmé : on repart sans planter", tour(M(3, 1, 2027)) in ("aucun trou", "envoyé"))
safe_json.write(tp.ETAT, garde)
chatting._save({"edts": []})
check("planning illisible : rien, et on réessaie", tour(M(3, 1, 2027)) == "planning vide, rien fait" and tp.etat()["jour"] == "2027-01-02")

print("LE SITE")
absence(("99", "Inconnu <b>", "absent", "ok", datetime.now(Z).date().isoformat(), "20-2"))
planning(BASE() + [ligne("L'ami <i>", "08h-14h")])
import web_upload as w

w._load_web_users = lambda: {n: {"role": r, "password": "x"} for n, r in (("samaali", "owner"), ("admin", "admin"), ("chat", "chatter"))}
w._load_role_definitions = lambda: {}
w._chatting_par_rest = lambda *a, **k: None
w._membres_chatting_par_rest = lambda *a, **k: [{"id": i, "username": p, "affiche": p, "pseudos": [p], "roles": [], "joined_at": "", "avatar_url": ""} for p, i in UID.items()]
w._lancer_rangement_planning_en_fond = lambda *a, **k: None
app = w.create_app()


def client(nom, role):
    c = app.test_client()
    with c.session_transaction() as se:
        se["auth"], se["username"], se["role"] = True, nom, role
    c.set_cookie("va_lang", "fr")
    return c


lui, adm, chat = client("samaali", "owner"), client("admin", "admin"), client("chat", "chatter")
page = lambda c: c.get("/?lazy=chatplanning", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
h = page(lui)
check("la grille est en haut de son planning", "id='chat-trous'" in h and h.index("id='chat-trous'") < h.index("chat-cre-cell") and h.count("class='chat-trou'") == 56, len(h))
check("personne d'autre ne la voit", "id='chat-trous'" not in page(adm) and "id='chat-trous'" not in page(chat) and "chat-cre-cell" in page(chat))
check("les noms sont échappés", "Inconnu &lt;b&gt;" in h and "L&#x27;ami &lt;i&gt;" in h and "Inconnu <b>" not in h)
f = lui.get("/chatting/trous")
check("la route rend la grille seule", f.status_code == 200 and "Trous sur 7 jours" in f.get_data(as_text=True) and "<script" not in f.get_data(as_text=True))
check("la route est fermée aux autres", [x.get("/chatting/trous").status_code for x in (adm, chat, app.test_client())] == [403] * 3)
edt = chatting.list_edts()[0]
demain = tp.calculer(uid)["jours"][1]
sem = chatting.week_start_for(datetime.fromisoformat(demain).date()).isoformat()
jr = chatting.DAYS[datetime.fromisoformat(demain).weekday()]
r = lui.post("/chatting/update_cell", data={"edt_id": edt["id"], "row_id": "Yelian02h-08h", "field": jr, "value": "Absent", "week_start": sem})
g = lui.get("/chatting/trous").get_data(as_text=True)
check("une case passée à Absent : la grille le montre tout de suite", r.get_json()["ok"] and "data-etat='zero'" in g and "<b>1</b> <span>shift sans personne" in g, g[:600])
check("chaque écriture du planning rafraîchit la grille", h.count("chatTrous();") == 4)
appels = []
w._membres_chatting_par_rest = lambda *a, **k: appels.append(1)
absence(("11", "Yelian", "absent", "ok", demain, "8-14"))
check("Discord muet : un seul appel, pas un par ligne", lui.get("/chatting/trous").status_code == 200 and len(appels) == 1, len(appels))
lui.set_cookie("va_lang", "en")
check("en anglais aussi", "Gaps over 7 days" in page(lui) and "Gaps over 7 days" in lui.get("/chatting/trous").get_data(as_text=True))
(BOT / "page.html").write_text(h, encoding="utf-8")

import re
import subprocess
if shutil.which("node"):
    mauvais = []
    for i, js in enumerate(re.findall(r"<script[^>]*>(.*?)</script>", h, flags=re.S)):
        (BOT / f"s{i}.js").write_text(js, encoding="utf-8")
        mauvais += [i] if subprocess.run(["node", "--check", f"s{i}.js"], capture_output=True).returncode else []
    check("le JavaScript du planning passe node --check", not mauvais, mauvais)
else:
    print("  (node absent : JavaScript non vérifié)")
if "--garder" in sys.argv:
    print("page rendue :", BOT / "page.html")
else:
    os.chdir(ICI)
    shutil.rmtree(BOT, ignore_errors=True)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)            # des fils du site restent en vie
