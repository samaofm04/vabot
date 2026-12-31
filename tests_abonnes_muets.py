"""La pastille « à vérifier » des abonnés muets (abonnes_muets), sur la page
de la direction (stats_trust).

  1. Les réglages : essai par défaut, sans fichier comme avec un fichier
     abîmé ; ouvrir('reel') garde le seuil.
  2. Le jugement : 0 sur 3 n'est pas 4 sur 49 ; hors liens de Lia = non mesuré.
  3. Les nombres : de conversion_va, liens de Lia seulement, par stats_va.
  4. La page : pastille, compte, filtre gardé dans chaque lien.
  5. Qui voit : le propriétaire seul en essai ; les admins et les managers
     seulement en « reel » ; le VA jamais.
  6. Rien d'écrit dans le vrai data/.

Lancer depuis la racine du dépôt : python tests_abonnes_muets.py
"""
from __future__ import annotations

import datetime as dt
import io
import os
import pathlib
import re
import sys
import tempfile
import time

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


import abonnes_muets as am      # noqa: E402
import conversion_va as cv      # noqa: E402
import podium_discord as pod    # noqa: E402
import safe_json                # noqa: E402
import stats_trust as st        # noqa: E402
import stats_va as sv           # noqa: E402
import suivi_va                 # noqa: E402

VRAIS = [am.FICHIER, cv.FICHIER, st.LOTS_FICHIER, st.CLE_FICHIER, suivi_va.ETAT_FICHIER]


def dates():
    return [f.stat().st_mtime if f.exists() else None for f in VRAIS]


AVANT = dates()
TMP = pathlib.Path(tempfile.mkdtemp(prefix="abonnes_muets_"))
am.FICHIER = TMP / "abonnes_muets.json"
cv.FICHIER = TMP / "conversion_va.json"
cv._ETAT = None
st.LOTS_FICHIER = TMP / "lots.json"
st.CLE_FICHIER = TMP / "cle.json"
suivi_va.ETAT_FICHIER = TMP / "suivi_va.json"
JOUR = dt.date(2026, 12, 31)
pod._aujourdhui = lambda: JOUR
DU, AU = "2026-12-16", "2026-12-31"

print("1. Les réglages")
DEFAUT = {"mode": "essai", "seuil": 10.0, "minimum": 20}
check("sans fichier : essai, 10 %, 20 abonnés", am.reglages() == DEFAUT, am.reglages())
am.FICHIER.write_text("{abime")
check("fichier abîmé : pareil", am.reglages() == DEFAUT, am.reglages())
safe_json.write(am.FICHIER, {"mode": "REEL!", "seuil": "8", "minimum": -4})
check("valeurs absurdes : pareil", am.reglages() == DEFAUT, am.reglages())
safe_json.write(am.FICHIER, {"seuil": 12, "minimum": 30})
am.ouvrir("reel")
check("ouvrir('reel') garde le seuil réglé", am.reglages() == {"mode": "reel", "seuil": 12.0, "minimum": 30}, am.reglages())
try:
    am.ouvrir("autre")
    refuse = False
except ValueError:
    refuse = True
check("un mode inconnu est refusé", refuse and am.reglages()["mode"] == "reel")
safe_json.write(am.FICHIER, {"mode": "reel"})      # laisse une copie .prev en « reel »
am.FICHIER.unlink()
R = am.reglages()
check("fichier effacé : retour à l'essai, même s'il reste une copie", R == DEFAUT, R)

# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        safe_json.write(am.FICHIER, {"mode": "reel"})
    am.FICHIER.unlink() if contenu is None else am.FICHIER.write_text(contenu, encoding="utf-8")
    lus = [am.reglages()["mode"] for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
safe_json.write(am.FICHIER, {"mode": "reel"})
check("fichier sain qui dit reel : reel", am.reglages()["mode"] == "reel")
for f in am.FICHIER.parent.glob(am.FICHIER.name + "*"):
    f.unlink()
for _ in range(2):
    safe_json.write(am.FICHIER, {"mode": "reel", "seuil": 12})
am.FICHIER.write_text("{abime", encoding="utf-8")
check("fichier abime : le seuil regle est repris de la copie, pas le mode",
      am.reglages() == {**DEFAUT, "seuil": 12.0}, am.reglages())
for f in TMP.glob("abonnes_muets.json*"):
    f.unlink()

print("2. Le jugement")


def n(total, relus, parlent):
    return {"total": total, "relus": relus, "parlent": parlent}


for nom, v, attendu in (
        ("2 qui parlent sur 49 : à vérifier", n(49, 49, 2), "verifier"),
        ("0 sur 3 : trop peu pour juger", n(3, 3, 0), "peu"),
        ("0 sur 19 : trop peu", n(19, 19, 0), "peu"),
        ("0 sur 20 : à vérifier", n(20, 20, 0), "verifier"),
        ("10 % pile : pas à vérifier", n(20, 20, 2), "ok"),
        ("21 % : bon", n(100, 100, 21), "ok"),
        ("40 relus sur 134 : lecture en cours", n(134, 40, 0), "en_cours"),
        ("aucun abonné sur la période", n(0, 0, 0), "aucun"),
        ("hors liens de Lia : non mesuré, jamais bon", None, "non_mesure")):
    check(nom, am.etat(v, R) == attendu, am.etat(v, R))
check("le seuil réglé compte", am.etat(n(100, 100, 21), {**R, "seuil": 30.0}) == "verifier")

print("3. Les nombres")
fans = cv._fans(3992)
for i in range(30):                          # c130 : 30 abonnés, 1 qui parle
    fans[str(i)] = ["130", "2026-12-20", 1 if i == 0 else 0, 1]
fans["99"] = ["130", "2026-12-02", 1, 1]     # avant la période
LIA = "https://onlyfans.com/liasxcret/c130"
check("ses liens de Lia, sur la période seulement", sv._muets([LIA], DU, AU) == n(30, 30, 1), sv._muets([LIA], DU, AU))
check("lien d'une autre model ou aucun lien : None",
      sv._muets(["https://onlyfans.com/autre/c130"], DU, AU) is None and sv._muets([], DU, AU) is None)
check("le même pourcentage que la colonne", abs(sv._conversion([LIA], DU, AU) - 100 / 30) < 1e-9)
_d, cv.detail = cv.detail, lambda *a, **k: 1 / 0
check("une panne ne casse pas la lecture du VA", sv._muets([LIA], DU, AU) is None)
cv.detail = _d

for nom, contenu in (("absent", None), ("abîmé", "{abime"), ("d'une autre forme", "[1, 2]")):
    cv.FICHIER, cv._ETAT = TMP / "autre.json", None
    if contenu is not None:
        cv.FICHIER.write_text(contenu)
    check(f"relevé {nom} : zéro abonné, sans lever", sv._muets([LIA], DU, AU) == n(0, 0, 0), sv._muets([LIA], DU, AU))

print("4. La page")
TW, IG, TH = sv.TWITTER_ID, sv.AGENCY_IG_ID, sv.THREADS_ID


def va(num, pseudo, subs, muets, conv):
    return dict(numero=num, pseudo=pseudo, subs=subs, gagne=float(subs), par_sub=1.0, revenu=1.0, us=1, glob=1,
                infloww=1, cvr=1.0, conversion=conv, muets=muets)


LIGNES = {f"{TW}:1": va(1, "muet_tw", 49, n(49, 49, 2), 4.08), f"{TW}:2": va(2, "bon_tw", 100, n(100, 100, 21), 21.0),
          f"{IG}:3": va(3, "petit_ig", 3, n(3, 3, 0), 0.0), f"{IG}:4": va(4, "muet_ig", 27, n(27, 27, 1), 3.7),
          f"{TH}:5": va(5, "ailleurs_th", 12, None, None), f"{TH}:6": va(6, "attente_th", 90, n(90, 10, 0), None)}
CODES = {TW: ("tw", "Twitter"), IG: ("ig", "Instagram"), TH: ("th", "Threads")}
GENS = [{"gid": k.split(":")[0], "uid": k.split(":")[1], "code": CODES[k.split(":")[0]][0],
         "plateforme": CODES[k.split(":")[0]][1], "numero": v["numero"], "pseudo": v["pseudo"]}
        for k, v in LIGNES.items()]
LOT = {"debut": 0, "fin": time.time(), "gens": GENS, "lignes": LIGNES, "pannes": {}, "remarques": []}


def rendre(lot=LOT, encours=None, **k):
    o = dict(cle_="", s="tous", du=DU, au=AU, tri="subs", sens="desc", jour=JOUR, adresses={}, modifier=True, proprietaire=True)
    return st.page_html(lot, encours, **{**o, **k})


def rangee(h, pseudo):
    return next((r for r in re.findall(r"<tr.*?</tr>", h, re.S) if "@" + pseudo in r), "")


h = rendre()
check("la pastille, avec le nombre de muets",
      '<span class="nv o2">à vérifier</span></span><span class="det">47 muets sur 49' in rangee(h, "muet_tw"), rangee(h, "muet_tw"))
check("les trois nombres au survol", 'title="2 qui parlent sur 49 relus, 49 abonnés"' in rangee(h, "muet_tw"))
check("0 sur 3 : « trop peu pour juger », pas de pastille",
      "trop peu pour juger" in rangee(h, "petit_ig") and "à vérifier" not in rangee(h, "petit_ig"))
check("hors liens de Lia : « non mesuré »", "non mesuré" in rangee(h, "ailleurs_th"))
check("pas assez relus : « lecture en cours »", "lecture en cours" in rangee(h, "attente_th"))
check("un bon VA : rien de plus que son taux",
      "à vérifier" not in rangee(h, "bon_tw") and 'class="det">non' not in rangee(h, "bon_tw"))
check("le compte en haut : 2 VA, 73 muets, et celui qui attend",
      "2 VA à vérifier · 73 abonnés muets · 1 VA en cours de lecture" in h, re.findall(r"[^>]*à vérifier[^<]*", h)[:2])
check("autant de cases que de colonnes sur chaque ligne",
      {len(re.findall(r"<t[dh][ >]", r)) for r in re.findall(r"<tr.*?</tr>", h, re.S)} == {14},
      [len(re.findall(r"<t[dh][ >]", r)) for r in re.findall(r"<tr.*?</tr>", h, re.S)])
hf = rendre(muets=True)
check("le filtre : les deux VA à vérifier, personne d'autre",
      rangee(hf, "muet_tw") and rangee(hf, "muet_ig") and not any(
          rangee(hf, p) for p in ("bon_tw", "petit_ig", "ailleurs_th", "attente_th")))
check("le plus d'abonnés d'abord", hf.find("@muet_tw") < hf.find("@muet_ig"))
liens = re.findall(r'href="(/trust/liens\?[^"]*)"', hf)
sans = [x for x in liens if "muets=1" not in x]
check("filtré : tris, périodes et onglets gardent le filtre, un seul lien l'enlève",
      len(sans) == 1 and len(liens) > 20 and 'name="muets" value="1"' in hf, sans)
check("sans filtre : un seul lien le met",
      len([x for x in re.findall(r'href="(/trust/liens\?[^"]*)"', h) if "muets=1" in x]) == 1)
check("par serveur : le compte suit l'onglet", "1 VA à vérifier · 26 abonnés muets" in rendre(s="ig"))
ancien = dict(LOT, lignes={k: {a: b for a, b in v.items() if a != "muets"} for k, v in LIGNES.items()})
ha = rendre(ancien)
check("lecture d'avant ce module : « pas encore mesurés », jamais « aucun »",
      "pas encore mesurés" in ha and "Aucun VA à vérifier" not in ha and "4,08" in rangee(ha, "muet_tw")
      and "non mesuré" not in rangee(ha, "muet_tw"))
partiel = dict(LOT, fin=None, lignes={f"{TW}:2": LIGNES[f"{TW}:2"]})
hp = rendre(None, partiel)
check("première lecture pas finie : pas de faux « Aucun »",
      "Abonnés muets : lecture en cours" in hp and "Aucun VA à vérifier" not in hp)
check("un VA pas encore lu : « — », pas « non mesuré »", "non mesuré" not in rangee(hp, "muet_tw"))
check("lecture finie, rien sous le seuil : « Aucun VA à vérifier »",
      "Aucun VA à vérifier" in rendre(dict(LOT, gens=GENS[1:2])))
# une lecture arrêtée en route (source muette) est quand même « finie » : 1 VA lu
# sur 6 donnait « Aucun VA à vérifier » tout court, un faux feu vert avant la paie
coupe = dict(LOT, incomplet=True, lignes={f"{TW}:2": LIGNES[f"{TW}:2"]})
hc = rendre(coupe)
check("lecture interrompue : le compte dit combien de VA n'ont pas été lus",
      "Aucun VA à vérifier · 5 VA non lus" in hc, re.findall(r"[^>]*VA à vérifier[^<]*", hc))
check("un VA hors liens de Lia est compté, pas tu", "1 VA non mesuré<" in h, re.findall(r"[^>]*à vérifier[^<]*", h)[:2])
check("première lecture en cours : les VA à venir ne sont pas dits « non lus »", "non lus" not in hp)
# relevé absent, abîmé ou en retard : zéro abonné connu, mais 49 subs à payer
vide = dict(LOT, lignes={**LIGNES, f"{TW}:1": va(1, "muet_tw", 49, n(0, 0, 0), None)}, gens=GENS[:2])
hz = rendre(vide)
check("des subs mais aucun abonné dans le relevé : « non mesuré », et compté",
      "non mesuré" in rangee(hz, "muet_tw") and "Aucun VA à vérifier · 1 VA non mesuré<" in hz,
      re.findall(r"[^>]*à vérifier[^<]*", hz))
zero = rendre(dict(vide, lignes={**LIGNES, f"{TW}:1": va(1, "muet_tw", 0, n(0, 0, 0), None)}))
check("aucun sub du tout : rien à mesurer, pas compté", "non mesuré" not in zero)
check("page vide : ne lève pas", "VA TRUST" in rendre(None) and "VA TRUST" in rendre(None, muets=True))

print("5. Qui voit")


def rien(x):
    return not any(m in x for m in ("vérifier", "muets", "trop peu pour juger", "non mesuré", "qui parlent"))


ho = rendre(proprietaire=False)
check("essai, un autre admin : rien non plus", not re.search(r"muets sur|VA à vérifier|toi seul", ho) and rangee(ho, "muet_tw"))
hm = rendre(modifier=False, proprietaire=False, cle_="k" * 32, muets=True)
check("essai, manager avec sa clé : rien", rien(hm.replace(sv._STYLE + st._STYLE_EN_PLUS, "")
                                                .replace("muet_", "").replace(".muets", "")), re.findall(r".{30}muets.{20}", hm)[:4])
check("… et ?muets=1 ne lui cache aucun VA", all(rangee(hm, x["pseudo"]) for x in GENS))
check("essai : le propriétaire lit qu'il est seul à le voir", "Essai : toi seul le vois" in h)
am.ouvrir("reel")
hr = rendre(modifier=False, proprietaire=False, cle_="k" * 32)
check("réel : le manager voit la pastille, sans la mention « Essai »",
      "47 muets sur 49" in hr and "Essai" not in hr)
check("réel : un autre admin la voit aussi", "47 muets sur 49" in rendre(proprietaire=False))
hv = rendre(modifier=False, proprietaire=False, cle_="k" * 32, s="tw", verrou="tw")
check("réel, clé d'un seul serveur : seulement ses VA dans le compte", "1 VA à vérifier · 47 abonnés muets" in hv)
hva = sv.page_html(dict(LIGNES[f"{TW}:1"], du=DU, au=AU, gid=TW, communs=[], paiement={}), "t", JOUR)
check("la page du VA : son taux, jamais la pastille ni les nombres, même en réel",
      "4,08" in hva and rien(hva), re.findall(r".{20}(?:vérifier|muets).{20}", hva))
am.ouvrir("essai")
from flask import Flask, request   # noqa: E402
st._LOTS[(DU, AU)] = {"fait": LOT, "encours": None}
app = Flask("essai")
app.add_url_rule("/p", "p", lambda: st.page(request.args, modifier=request.args.get("dir") == "1",
                                              proprietaire=request.args.get("dir") == "1")[1])
c = app.test_client()
q = f"/p?du={DU}&au={AU}"
f1, f2 = c.get(q + "&dir=1&muets=1").get_data(as_text=True), c.get(q + "&muets=1").get_data(as_text=True)
check("l'adresse ?muets=1 filtre pour le propriétaire, pas pour un manager en essai",
      rangee(f1, "muet_tw") and not rangee(f1, "bon_tw") and rangee(f2, "bon_tw"))

print("6. Isolation")
check("rien écrit dans le vrai data/", dates() == AVANT)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
if KO:
    print("ECHECS :")
    for x in KO:
        print("  - " + x)
print("=" * 70)
sys.exit(1 if KO else 0)
