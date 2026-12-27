# -*- coding: utf-8 -*-
"""Posting tracking (suivi_posting.py) : periodes, membres du serveur, subs et
clics, ordre des models, page. Aucun reseau, aucun fichier de data/."""
import datetime as dt
import json
import re
import tempfile
import time
from pathlib import Path

import suivi_posting as sp

OK = KO = 0


def t(nom, vrai):
    global OK, KO
    if vrai:
        OK += 1
    else:
        KO += 1
        print("ECHEC", nom)


TMP = Path(tempfile.mkdtemp())
sp.REGLAGES_FILE, sp.SUBS_FILE = TMP / "reglages.json", TMP / "subs.json"
D = dt.date
AUJ = D(2026, 12, 27)

# --- les periodes
t("cette quinzaine s'arrete aujourd'hui", sp.bornes("quinzaine", AUJ) == (D(2026, 12, 16), AUJ))
t("quinzaine precedente", sp.bornes("precedente", AUJ) == (D(2026, 12, 1), D(2026, 12, 15)))
t("precedente a cheval sur le mois", sp.bornes("precedente", D(2027, 1, 3)) == (D(2026, 12, 16), D(2026, 12, 31)))
t("hier", sp.bornes("hier", AUJ) == (D(2026, 12, 26),) * 2)
t("7 jours, aujourd'hui compris", sp.bornes("7j", AUJ) == (D(2026, 12, 21), AUJ))
t("depuis toujours : posting sur 30 jours", len(sp.jours_posting("toujours", AUJ)) == 30)

maint = dt.datetime(2026, 12, 27, 15, tzinfo=sp._PARIS).timestamp()
per = sp.periodes_subs(maint, "precedente")
t("la periode affichee est relevee d'abord", per[0] == (D(2026, 12, 15),) * 2 and per[14] == (D(2026, 12, 1),) * 2)
t("chaque jour une seule fois, plus le cumul", len(per) == len(set(per)) and (None, None) in per)
t("toutes les periodes sont couvertes", all((j, j) in per for p in sp.PERIODES for j in sp.jours_posting(p, AUJ)))

# --- subs et clics
hier = (D(2026, 12, 20),) * 2
sp.SUBS_FILE.write_text(json.dumps({sp._cle_p(*hier): {"t": maint, "u": {"a": 3}}}))
lus, relire = sp.subs_lus([hier], maint)
t("un releve d'avant les clics est relu, ses subs restent", relire == [hier] and lus[hier] == {"u": {"a": 3}, "v": None})
t("clics pas encore releves : pas un zero", sp.compter(["a"], lus, [hier], "v")["n"] is None)
t("lien inconnu de MyPuls : trouves = 0", sp.compter(["zz"], lus, [hier])["trouves"] == 0)
r = sp.compter(["a"], {hier: {"u": {"a": 3}, "v": {}}, (AUJ, AUJ): None}, [hier, (AUJ, AUJ)])
t("releve en cours : total partiel, et dit", (r["n"], r["lus"], r["sur"]) == (3, 1, 2))

appels = []


def lire(a, b):
    appels.append((a, b))
    return [{"url": "https://mym.fans/x/", "abonnes_periode": 2, "visites_periode": 9, "abonnes": 50, "visites": 400},
            {"url": "https://autre", "abonnes_periode": 7, "visites_periode": 7}]


sp.relever_subs([hier, (None, None)], lire, {"https://mym.fans/x"}, pause=0)
for _ in range(100):
    if not sp._SUBS_TACHE["active"]:
        break
    time.sleep(0.02)
lus, _ = sp.subs_lus([hier, (None, None)], time.time())
t("depuis toujours se demande sans dates", ("", "") in appels)
t("un jour : subs et visites de la periode", lus[hier] == {"u": {"https://mym.fans/x": 2}, "v": {"https://mym.fans/x": 9}})
t("depuis toujours : les totaux", lus[(None, None)] == {"u": {"https://mym.fans/x": 50}, "v": {"https://mym.fans/x": 400}})


# --- qui est sur le serveur
def f(va, discord, model="emma", n=3):
    return {"va": va, "discord": discord, "identite": model, "vide": not n, "comptes": [1] * n}


def m(i, pseudo, *roles, nom=""):
    return {"id": str(i), "pseudo": pseudo, "roles": set(roles), "nom": nom, "photo": f"p{i}"}


MB = [m(1, "york_emerick12", "emma", "lola"), m(2, "broseur0368_11791", "emma"), m(3, "priscaa_777", "emma", nom="Prisca"),
      m(4, "eniassy_83352", "lia"), m(5, "ozen2.8", "emma", nom="Enzo"), m(6, "ecksy0229_98069", "emma", nom="Ecksy")]
r = sp.rattacher([f("York Emérick", "york_emerick12"), f("broseur0368", "broseur0368"), f("Priscah", "priscah0908_23400", n=36),
                  f("priscaa_777", "priscaa_777", n=0), f("eniassy_83352", "eniassy_83352", n=0), f("Parti", "parti_12", n=2),
                  f("ozen2.8", "ozen2.8", n=0), f("Enzo X2", "ozen2.8", n=0), f("ecksy0229_98069", "ecksy0229_98069")], MB)
noms = {x["va"]: x for x in r["fiches"]}
t("pseudo exact", "York Emérick" in noms)
t("meme pseudo sans le numero de Discord", noms.get("broseur0368", {}).get("membre") == "broseur0368_11791")
t("prenom presque pareil, seul candidat", noms.get("Priscah", {}).get("membre") == "priscaa_777")
t("ses liens se cherchent sous ses deux pseudos", noms["Priscah"]["pseudos"] == ["priscah0908_23400", "priscaa_777"])
t("sa fiche vide en double ne reste pas", "priscaa_777" not in noms and "Prisca" not in noms)
t("sans le role de la model : cache", "eniassy_83352" not in noms and r["cachees"] == 1)
t("cache avec des comptes : nomme", [x["va"] for x in r["hors"]] == ["Parti"])
t("une personne sans compte, une seule ligne", sum(1 for x in r["fiches"] if x["membre"] == "ozen2.8") == 1)
t("un pseudo brut prend le nom de la liste", "Ecksy" in noms)
t("deux candidats : personne n'est devine", not sp.rattacher(
    [f("Priscah", "priscah09")], [m(1, "priscaa_1", "emma"), m(2, "priscai_2", "emma")])["fiches"])
t("serveur illisible : rien n'est cache", len(sp.rattacher([f("X", "x")], None)["fiches"]) == 1)

# --- le role suffit, meme sans compte ni fiche
SITE = {"emma": {"accounts": [{"username": "e1", "va": "York"}], "vas": [{"name": "York", "discord_username": "york_emerick12"},
                                                                       {"name": "Enzo X2", "discord_username": "ozen2.8"}]}, "lola": []}
avant = json.dumps(SITE)
A = sp.avec_les_roles(SITE, MB)
d = sp.fiches(A, {}, lambda i: True, maint)
V = {(x["identite"], x["va"]): x for x in sp.rattacher(d["fiches"], MB)["fiches"]}
t("role sans fiche : montre a 0 compte", V.get(("emma", "Ecksy"), {}).get("vide") is True and ("lola", "york_emerick12") in V)
t("fiche vide deja la : une seule ligne, a son vrai nom", ("emma", "Enzo") in V and ("emma", "Enzo X2") not in V)
t("celui qui a des comptes n'est pas double", [k for k in V if "york" in k[1].lower() and k[0] == "emma"] == [("emma", "York")])
t("les fiches du site ne sont pas modifiees", json.dumps(SITE) == avant)

# --- l'ordre des models
t("ordre enregistre", sp.regler_ordre(["Lola", "emma", "lola"]) == ["lola", "emma"] and sp.ordre_models() == ["lola", "emma"])
t("une model absente ce jour-la garde sa place", sp.regler_ordre(["emma", "alicia"]) == ["emma", "alicia", "lola"])
sp.regler_posts_min(2)
t("le minimum de posts n'efface pas l'ordre", sp.ordre_models() == ["emma", "alicia", "lola"])
for faux in (None, [], "emma", ["x" * 50], [""]):
    try:
        sp.regler_ordre(faux)
        t(f"ordre refuse : {faux!r}", False)
    except ValueError:
        t(f"ordre refuse : {faux!r}", True)
sp.regler_posts_min(1)

# --- la page
j = {k: 1 for k in ("2026-12-24", "2026-12-25", "2026-12-26")}
ACC = {"emma": {"accounts": [{"username": "e1", "va": "York <b>", "created_at": 1}], "vas": [{"name": "York <b>", "discord_username": "york_emerick12"}]},
       "lola": {"accounts": [], "vas": [{"name": "Parti", "discord_username": "parti"}]},
       "lia": {"accounts": [{"username": "l1", "va": "Us"}], "vas": []}}
STATS = {"e1": {"reel_days": j, "last_reel_at": maint - 86400, "last_post_at": maint - 86400, "scraped_at": maint - 36000}}
LIENS = {("york_emerick12", "emma"): ["https://mym.fans/x"]}
for lg in ("fr", "en"):
    for p in sp.PERIODES:
        lus, _ = sp.subs_lus(sp.periodes_subs(maint, p), maint)
        h = sp.page_html(ACC, STATS, lambda i: i != "lia", langue=lg, maintenant=maint, peut_regler=True,
                         liens=LIENS, subs=lus, periode=p, membres=MB)
        t(f"page {lg} {p} : les models dans l'ordre choisi", re.findall(r"<tbody data-m='(\w+)'", h) == ["emma", "lola"])
        t(f"page {lg} {p} : nom echappe", "York &lt;b&gt;" in h and "York <b>" not in h)
        t(f"page {lg} {p} : aucun montant", "€" not in h and "$" not in h.split("<script>")[0])
        t(f"page {lg} {p} : Posts / jour retire", "Posts / jour<" not in h and "Posts / day<" not in h)
h = sp.page_html(ACC, STATS, lambda i: i != "lia", maintenant=maint, periode="hier", membres=MB)
t("hier : 1 compte poste, presence 1/1", "<span class='ok'>1</span><span class='sur'>/1 j" in h)
t("sans droit : pas de deplacement ni de reglage", "data-fixe=1" in h and "<form" not in h)
t("periode inconnue : la quinzaine", "aria-current=page>Cette quinzaine" in sp.page_html(ACC, STATS, lambda i: True, maintenant=maint, periode="zz"))
t("memes textes dans les deux langues", set(sp._TEXTES["fr"]) == set(sp._TEXTES["en"]))

print(f"{OK} reussites, {KO} echecs")
raise SystemExit(1 if KO else 0)
