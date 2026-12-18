# -*- coding: utf-8 -*-
"""tests_panneau_elite.py — le panneau « Tracking Sub – YouLab ELITE »
(/infloww/liens?c=elite).

Propriétaire, 17/12/2026 : « créer un deuxième panneau de tracking,
indépendant de celui de YouLab Instagram, réservé à l'équipe ELITE »,
« rémunération fixe de 1 $ par sub », « réduction de 35 % sur les subs
comptabilisés pour la rémunération, indiquée aux VA », « un lien de suivi
privé que je pourrai transmettre uniquement à cette équipe », « tous les
stats, il faut que ça vienne [d'OpenScale] ».

Ce qui est vérifié (infloww_liens, profil « elite ») :
  - les personnes sont les pages du dossier OpenScale « Emy LE RETOUR /
    YouLab Elite », rangées par personne (deux pages du même VA = une ligne),
    liens directs absents, et SEULEMENT celles de la liste du propriétaire ;
    les autres pages du dossier sont dites au propriétaire, pas aux VA ;
  - les clics viennent du relevé OpenScale (US et tous pays), bornés à la
    période, sans aucun appel GetMySocial ;
  - la page en ligne ne montre que les chiffres relevés : ni « Subs comptés »,
    ni « Gagné », ni règle de paie, ni « 35 % » (propriétaire, 17/12 au soir) ;
  - le mécanisme PAIE_REDUITE, éteint sur ce panneau, reste vérifié : « Subs
    comptés » = subs − 35 %, exact ; « Gagné » = subs comptés × 1 $ ; rien
    avant sa date ni « depuis toujours » ; quand il sert, sa règle est écrite ;
  - sans période, la page s'ouvre sur la quinzaine en cours ; « depuis
    toujours » se demande par v=tout et les liens de la page le gardent ;
  - une clé à elle : la clé de JESSY LE RETOUR n'ouvre pas ce panneau, la
    sienne n'ouvre pas JESSY LE RETOUR ;
  - le fichier des pages absent : la page le dit, aucune ligne inventée ;
  - la page JESSY LE RETOUR (?c=emy) garde ses adresses et ses colonnes.

Faux fichiers, fausses lectures Infloww : aucun appel réseau. Lancement :
python tests_panneau_elite.py
"""
from __future__ import annotations

import datetime as dt
import html
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
try:                                   # console Windows en cp1252
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

# GetMySocial bouché : le panneau ne doit JAMAIS l'appeler ; tout appel est compté
APPELS_GMS = []


def _gms_interdit(nom):
    def f(*a, **k):
        APPELS_GMS.append(nom)
        return {"ok": False, "error": "appel interdit dans ce test"}
    return f


_GMS = types.ModuleType("gms")
_GMS.pause_restante = lambda: APPELS_GMS.append("pause_restante") or 0
_GMS.etat_quota = lambda: {}
for _n in ("list_links_team", "list_links_group", "list_team_groups", "link_stats", "get_link"):
    setattr(_GMS, _n, _gms_interdit(_n))
_GMS_AVANT = sys.modules.get("gms")
sys.modules["gms"] = _GMS

import clics_openscale as co           # noqa: E402
import infloww_liens as il             # noqa: E402

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label + (f"  [{str(detail)[:600]}]" if detail and not cond else ""))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="panneau_elite_"))
E = "https://onlyfans.com/emy.brw/c"
DOSSIER = "Emy LE RETOUR / YouLab Elite"


def page_os(titre, code, statut="active", dossier=DOSSIER):
    return {"titre": titre, "dossier": dossier, "dest": E + str(code), "statut": statut, "cree": 1797020051}


PAGES = {
    "lovejessye": page_os("VA 1 - ( Tsiry )", 3),
    "bambiemy": page_os("VA 1 - ( Tsiry ) · Emy", 3),            # 2e page du même VA
    "loveejessye": page_os("VA 2 - (Mihkim)", 4),
    "prstjessye": page_os("VA 3 - ( Printsy )", 7),
    "emyaadd": page_os("VA 4 - ( Tiger )", 8),
    "emylovy": page_os("VA 5 - ( Jerry )", 9),                    # hors liste
    "emyloe": page_os("VA 6 - ( Robot )", 10),
    "emylovee": page_os("VA 7 - ( Toxi )", 12),
    "emysdi": page_os("VA 8 - ( Rina )", 13),                     # = Jyanih (propriétaire, 17/12)
    "emylouc": page_os("VA 9 - ( Tithy )", 14),
    "emymiumiu": page_os("VA 10 - ( Joker )", 31),
    "emybrw": page_os("Lien Laboule", 29),                        # hors liste
    "bsytjessye": page_os("LaBoule ( Phone )", 59, statut="paused"),
    # un autre dossier : jamais sur ce panneau
    "crtejessye": page_os("VA 1 - ( Carter )", 1, dossier="Emy LE RETOUR / Local Madagascar"),
}
CLICS = {"quand": 1797500000, "depuis": "2026-12-11", "liens": {
    # jour : [tous pays, {pays: n}]
    "lovejessye": {"2026-12-15": [50, {"US": 20, "FR": 30}], "2026-12-16": [40, {"US": 30, "DE": 10}],
                   "2026-12-17": [10, {"US": 4, "FR": 6}]},
    "bambiemy": {"2026-12-16": [7, {"US": 5, "GB": 2}]},
    "loveejessye": {"2026-12-17": [100, {"US": 60, "CA": 40}]},
    "emylovy": {"2026-12-17": [999, {"US": 999}]},                # Jerry : hors liste, jamais compté
    "crtejessye": {"2026-12-17": [888, {"US": 888}]},
}}
co.FICHIER = TMP / "clics_openscale.json"
co.FICHIER_PAGES = TMP / "pages_openscale.json"
co.FICHIER.write_text(json.dumps(CLICS), encoding="utf-8")
co.FICHIER_PAGES.write_text(json.dumps({"quand": 1797500000, "pages": PAGES}), encoding="utf-8")

el = il.profil("elite")
em = il.profil("emy")
for m, nom in ((el, "elite"), (em, "emy")):
    m.CLE_FICHIER = TMP / f"cle_{nom}"
    m.CLE_PAIE_FICHIER = TMP / "cle_paie"
AUJ = "2026-12-17"
el._aujourdhui = lambda: AUJ
em._aujourdhui = lambda: AUJ

# Infloww : subs de la période par code ; clics et net du lien de suivi
SUBS = {"3": 100, "4": 7, "7": 0, "8": 40, "10": 3, "12": 1, "14": 20, "31": 61, "9": 500, "13": 500, "1": 77}
LECTURES = []


def fausse_periode(du, au):
    LECTURES.append((du, au))
    return {"erreur": "", "lu_a": 1797500000.0, "tronque": [], "illisibles": 0, "doublons": 0,
            "devise": "USD", "champs_manquants": 0,
            "liens": [{"id": f"mypuls:{c}", "nom": f"lien c{c}", "code": c, "clics": n * 10, "abonnes": n,
                       "net": n * 150, "termine": False} for c, n in SUBS.items()]}


def faux_toujours(creatrice=""):
    return {"erreur": "", "lu_a": 1797500000.0, "tronque": [], "doublons": 0, "depuis": "",
            "liens": [{"id": f"inf:{c}", "nom": f"lien c{c}", "code": c, "clics": n * 100, "abonnes": n * 9,
                       "net": n * 1000, "termine": False} for c, n in SUBS.items()]}


el._periode_infloww_principale = fausse_periode
el._infloww = faux_toujours


def texte(h):
    h = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", "", h)
    h = re.sub(r"</t[dh]>", " | ", h)
    h = re.sub(r"<(br|/tr|/p|/div|/h\d)[^>]*>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def rangee(h, nom):
    """Les cellules de la rangée d'une personne, texte seul, séparées par « | »."""
    for tr in re.findall(r"(?s)<tr id=[^>]*>.*?</tr>", h):
        if f"<b>{nom}</b>" in tr:
            cells = re.findall(r"(?s)<td[^>]*>(.*?)</td>", tr)
            return " | ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in cells)
    return ""


def lignes_de(t):
    return {x["cle"]: x for x in t["lignes"]}


# ─── 0. la page telle qu'elle est en ligne : les chiffres, pas de paie ────
check("0a. réglage en ligne : pas de paie réduite, pas de colonne Gagné",
      el.PAIE_REDUITE is None and el.COLONNE_GAGNE is False)
_h0 = el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle=el.cle_page(), paie=False)
_t0 = texte(_h0)
check("0b. page des VA : ni « 35 », ni « Subs comptés », ni « Gagné », ni « Rémunération », ni « retirés »",
      not re.search(r"35|Subs comptés|Gagné|Rémunération|retirés|par sub compté", _t0),
      re.findall(r"35|Subs comptés|Gagné|Rémunération|retirés", _t0))
check("0c. les vrais chiffres y sont : Tsiry 100 subs, 39 clics US, 57 clics globaux",
      re.search(r"\|\s*39\s*\|\s*57\s*\|", rangee(_h0, "Tsiry")) and re.search(r"\|\s*100\s*$", rangee(_h0, "Tsiry")),
      rangee(_h0, "Tsiry"))
_hp0 = texte(el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle="", paie=True, lien_perso=True))
check("0c bis. 18/12 : ni CVR ni $ / sub, Subs est la dernière colonne",
      not re.search(r"CVR|/\s*sub|\$", _t0), re.findall(r"CVR|/\s*sub|\$", _t0)[:4])
check("0d. vue du propriétaire : rien non plus sur 35 %", not re.search(r"35|Subs comptés|retirés", _hp0),
      re.findall(r"35|Subs comptés|retirés", _hp0))
check("0e. trier par subs_comptes ou gagne : refusé, la colonne n'existe pas",
      el._tri_valide("subs_comptes", "desc")[0] != "subs_comptes" and el._tri_valide("gagne", "desc")[0] != "gagne")

# la suite vérifie le mécanisme PAIE_REDUITE lui-même, rallumé pour ce fichier
el.PAIE_REDUITE = {"prix": 1.0, "reduction_pct": 35, "depuis": "2026-12-16"}
el.COLONNE_GAGNE = True

# ─── 1. les personnes : le dossier OpenScale, la liste du propriétaire ────
g = el.liens_gms()
ids = sorted(l["id"] for l in g["liens"])
check("1a. seules les pages des personnes de la liste (10 pages, 9 personnes)",
      ids == sorted("os:" + s for s in ("lovejessye", "bambiemy", "loveejessye", "prstjessye", "emyaadd",
                                        "emyloe", "emylovee", "emysdi", "emylouc", "emymiumiu")), ids)
check("1b. les pages hors liste sont comptées et nommées (Jerry, Laboule), pas avalées ; Rina n'en est plus",
      any("Jerry" in x for x in g["hors_liste"]) and not any("Rina" in x for x in g["hors_liste"])
      and any("Laboule" in x for x in g["hors_liste"]) and len(g["hors_liste"]) == 3, g["hors_liste"])
check("1c. personne de la liste sans page : aucune ici", g["sans_page"] == [], g["sans_page"])
check("1d. une page d'un autre dossier n'entre pas", "os:crtejessye" not in ids)

t = el.tableau_periode("2026-12-16", "2026-12-17")
L = lignes_de(t)
check("1e. neuf lignes, une par personne", sorted(L) == ["Joker", "Mihkim", "Printsy", "Rina", "Robot", "Tiger",
                                                        "Tithy", "Toxi", "Tsiry"], sorted(L))
check("1f. les deux pages de Tsiry font UNE ligne, son lien de suivi compté une fois",
      L["Tsiry"]["nb_gms"] == 2 and L["Tsiry"]["subs"] == 100, (L["Tsiry"]["nb_gms"], L["Tsiry"]["subs"]))
check("1g. noms du propriétaire : Mr Robot, Leo Printsyyy",
      L["Robot"]["nom"] == "Mr Robot" and L["Printsy"]["nom"] == "Leo Printsyyy" and L["Tsiry"]["nom"] == "Tsiry"
      and L["Rina"]["nom"] == "Jyanih" and [r["code"] for r in L["Rina"]["infloww"]] == ["13"],
      (L["Robot"]["nom"], L["Printsy"]["nom"]))
check("1h. chacun a SON lien de suivi (c3 Tsiry, c31 Joker), aucun introuvable",
      [r["code"] for r in L["Tsiry"]["infloww"]] == ["3"] and [r["code"] for r in L["Joker"]["infloww"]] == ["31"]
      and t["introuvables"] == 0, t["introuvables"])

# ─── 2. les clics : OpenScale, sur la période ─────────────────────────────
check("2a. Tsiry 16→17/12 : US 30+4+5 = 39, tous pays 40+10+7 = 57 (le 15/12 hors période)",
      (L["Tsiry"]["us"], L["Tsiry"]["glob"]) == (39, 57), (L["Tsiry"]["us"], L["Tsiry"]["glob"]))
check("2b. Mihkim : US 60, tous pays 100", (L["Mihkim"]["us"], L["Mihkim"]["glob"]) == (60, 100))
check("2c. une page sans clic vaut 0, connu (pas « — »)", (L["Joker"]["us"], L["Joker"]["glob"]) == (0, 0)
      and L["Joker"]["us_etat"] == "ok")
check("2d. total : 99 US, 157 tous pays -- Jerry (999) et Carter (888) jamais comptés",
      (t["totaux"]["us"], t["totaux"]["glob"]) == (99, 157), (t["totaux"]["us"], t["totaux"]["glob"]))
t15 = el.tableau_periode("2026-12-15", "2026-12-15")
check("2e. un seul jour : le 15/12, Tsiry 20 US / 50", (lignes_de(t15)["Tsiry"]["us"], lignes_de(t15)["Tsiry"]["glob"])
      == (20, 50))
check("2f. aucun appel GetMySocial pour ce panneau", APPELS_GMS == [], APPELS_GMS)

# ─── 3. la paie : 1 $ par sub compté, 35 % retirés ────────────────────────
check("3a. 100 subs → 65 comptés → 65 $", (L["Tsiry"]["subs_comptes"], L["Tsiry"]["gagne"]) == (65.0, 65.0),
      (L["Tsiry"]["subs_comptes"], L["Tsiry"]["gagne"]))
check("3b. 7 subs → 4,55 comptés → 4,55 $ (exact, pas arrondi à l'entier)",
      (L["Mihkim"]["subs_comptes"], L["Mihkim"]["gagne"]) == (4.55, 4.55),
      (L["Mihkim"]["subs_comptes"], L["Mihkim"]["gagne"]))
check("3c. 0 sub → 0 compté → 0 $", (L["Printsy"]["subs_comptes"], L["Printsy"]["gagne"]) == (0.0, 0.0))
tot_subs = 100 + 7 + 0 + 40 + 3 + 1 + 20 + 61 + 500
check("3d. total : 732 subs → 475,8 comptés → 475,80 $",
      t["totaux"]["subs"] == tot_subs and t["totaux"]["subs_comptes"] == 475.8 and t["totaux"]["gagne"] == 475.8,
      (t["totaux"].get("subs"), t["totaux"].get("subs_comptes"), t["totaux"].get("gagne")))
check("3e. subs_comptes : fraction exacte", il.subs_comptes(7, {"reduction_pct": 35}) * 100 == 455
      and il.subs_comptes(None, {"reduction_pct": 35}) is None)
tn = el.tableau_periode("2026-12-01", "2026-12-15")
check("3f. une période d'avant le 16/12 : ni subs comptés ni montant (« — »), les subs restent",
      all(x["gagne"] is None and x["subs_comptes"] is None for x in tn["lignes"])
      and tn["totaux"]["gagne"] is None and lignes_de(tn)["Tsiry"]["subs"] == 100)
tt = el.tableau()
check("3g. depuis toujours : pas de montant", all(x["gagne"] is None for x in tt["lignes"])
      and tt["totaux"]["gagne"] is None and lignes_de(tt)["Tsiry"]["subs"] == 900)
check("3h. depuis toujours : clics OpenScale de tous les jours publiés (Tsiry 59 US / 107)",
      (lignes_de(tt)["Tsiry"]["us"], lignes_de(tt)["Tsiry"]["glob"]) == (59, 107),
      (lignes_de(tt)["Tsiry"]["us"], lignes_de(tt)["Tsiry"]["glob"]))

# ─── 4. la page rendue ────────────────────────────────────────────────────
cle_elite = el.cle_page()
h_va = el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle=cle_elite, paie=False)
tx = texte(h_va)
check("4a. titre « Tracking Sub – YouLab ELITE », aucun JavaScript",
      "<h1>Tracking Sub – YouLab ELITE</h1>" in h_va and "<title>Tracking Sub – YouLab ELITE</title>" in h_va
      and "<script" not in h_va.lower())
check("4b. en-tête : colonne « Subs comptés (−35 %) » et « Gagné »",
      "Subs comptés (−35 %)" in tx and "Gagné" in tx, tx[:400])
check("4c. la règle est écrite pour les VA : 1 $ par sub compté, 35 % retirés",
      "1,00 $ par sub compté" in tx and "35 % des subs sont retirés du compte" in tx)
ligne_tsiry = rangee(h_va, "Tsiry")
check("4d. ligne de Tsiry : 39 | 57 | … | 100 | 65 | … | 65,00 $",
      re.search(r"\|\s*39\s*\|\s*57\s*\|", ligne_tsiry) and re.search(r"\|\s*100\s*\|\s*65\s*\|", ligne_tsiry)
      and "65,00 $" in ligne_tsiry, ligne_tsiry)
ligne_m = rangee(h_va, "Mihkim")
check("4e. ligne de Mihkim : 7 subs, 4,55 comptés, 4,55 $", re.search(r"\|\s*7\s*\|\s*4,55\s*\|", ligne_m)
      and "4,55 $" in ligne_m, ligne_m)
check("4f. vue des VA : ni Jerry, ni Laboule, ni « hors de la liste » ; Jyanih y est, sous ce nom (pas « Rina »)",
      not re.search(r"Jerry|Laboule|hors de la liste", tx) and "<b>Jyanih</b>" in h_va and "<b>Rina</b>" not in h_va,
      re.findall(r"Jerry|Rina|Laboule|Jyanih", tx))
check("4g. sous-titre : OpenScale « YouLab Elite », 9 personnes, heure du relevé des clics",
      "OpenScale « YouLab Elite »" in tx and "9 personnes" in tx and "clics relevés à" in tx
      and "GetMySocial" not in tx, tx[:500])
check("4h. rangés par numéro de VA : Tsiry, Mihkim, Leo Printsyyy, Tiger, Mr Robot, Toxi, Jyanih, Tithy, Joker",
      [m_ for m_ in re.findall(r"<td class=\"nom\"><b>([^<]+)</b>", h_va)]
      == ["Tsiry", "Mihkim", "Leo Printsyyy", "Tiger", "Mr Robot", "Toxi", "Jyanih", "Tithy", "Joker"],
      re.findall(r"<td class=\"nom\"><b>([^<]+)</b>", h_va))
check("4i. la clé et le profil suivent dans chaque lien de la page",
      all(("k=" + cle_elite in a and "c=elite" in a) for a in re.findall(r'href="(\?[^"]*)"', h_va)),
      [a for a in re.findall(r'href="(\?[^"]*)"', h_va) if "c=elite" not in a][:3])

check("4i bis. pas de « % des US » sur ce panneau (clics OpenScale partiels), il reste sur JESSY LE RETOUR",
      "des US" not in tx and el._part_us(100, 4) == "" and "500\u00a0% des US" in em._part_us(100, 4),
      em._part_us(100, 4))
h_pr = el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle="", paie=True, lien_perso=True)
tp = texte(h_pr)
check("4j. vue du propriétaire : Jerry, Laboule dits « hors de la liste » ; plus personne « pas encore relié »",
      "hors de la liste" in tp and "Jerry" in tp and "Laboule" in tp
      and "pas encore reliés à une page" not in tp and "Jyanih" in tp)
check("4k. vue du propriétaire : le lien privé de l'équipe, avec SA clé, sans date",
      f"/infloww/liens?k={cle_elite}&amp;c=elite" in h_pr and "Lien privé de l'équipe" in tp
      and "Paiement" not in tp and "Gain" not in tp)

# ─── 5. la vue par défaut : la quinzaine en cours ─────────────────────────
LECTURES.clear()
h0 = el.page({}, cle=cle_elite, paie=False)
check("5a. sans période : la quinzaine en cours (16/12 → aujourd'hui), montants affichés",
      LECTURES and LECTURES[-1] == ("2026-12-16", AUJ) and "65,00 $" in texte(h0), LECTURES[-3:])
check("5b. « Cette quinzaine » est allumé", re.search(r'class="on"[^>]*>Cette quinzaine<', h0) is not None)
m_t = re.search(r'<a href="([^"]*)"[^>]*>Depuis toujours</a>', h0)
check("5c. « Depuis toujours » porte v=tout", bool(m_t) and "v=tout" in m_t.group(1), m_t and m_t.group(1))
LECTURES.clear()
h_t = el.page({"v": "tout"}, cle=cle_elite, paie=False)
check("5d. v=tout : la vue depuis toujours (aucune lecture de période), montants « — », et c'est dit",
      LECTURES == [] and "Le montant se lit sur une période" in texte(h_t), LECTURES)
check("5e. depuis toujours : trier garde v=tout",
      all("v=tout" in a for a in re.findall(r'<th[^>]*><a href="([^"]*)"', h_t)),
      re.findall(r'<th[^>]*><a href="([^"]*)"', h_t)[:2])

# ─── 6. les clés : un panneau à part ──────────────────────────────────────
cle_emy = em.cle_page()
check("6a. deux clés différentes", cle_emy != cle_elite and len(cle_elite) >= 20)
check("6b. la clé de JESSY LE RETOUR n'ouvre pas le panneau ELITE", el.acces_cle(cle_emy) == "")
check("6c. la clé ELITE n'ouvre pas JESSY LE RETOUR ni la page Jessye", em.acces_cle(cle_elite) == ""
      and il.acces_cle(cle_elite) == "")
check("6d. la clé ELITE ouvre le panneau, vue des VA", el.acces_cle(cle_elite) == "page" and el.CLE_VA_OUVERTE)
check("6e. la clé du propriétaire l'ouvre aussi", el.acces_cle(el.cle_paie()) == "paie")
check("6f. le lien de l'équipe : sa clé et c=elite", el.url_page() == f"https://youl4b.com/infloww/liens?k={cle_elite}&c=elite")

# ─── 7. rien d'inventé quand un fichier manque ────────────────────────────
co.FICHIER_PAGES.rename(TMP / "pages.absent")
h_x = el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle=cle_elite, paie=False)
check("7a. liste des pages absente : « Lecture impossible », dit, aucune ligne",
      "Lecture impossible" in texte(h_x) and "pages OpenScale" in texte(h_x) and "Tsiry" not in texte(h_x),
      texte(h_x)[:300])
(TMP / "pages.absent").rename(co.FICHIER_PAGES)
co.FICHIER.rename(TMP / "clics.absent")
tx_c = el.tableau_periode("2026-12-16", "2026-12-17")
check("7b. relevé des clics absent : clics « — » (jamais 0), subs et montants restent",
      lignes_de(tx_c)["Tsiry"]["us"] is None and lignes_de(tx_c)["Tsiry"]["us_etat"] == "absent"
      and lignes_de(tx_c)["Tsiry"]["gagne"] == 65.0 and tx_c["totaux"]["us"] is None)
(TMP / "clics.absent").rename(co.FICHIER)
SUBS_AVANT = dict(SUBS)
del SUBS["31"]                                              # le lien de suivi de Joker disparaît
t_trou = el.tableau_periode("2026-12-16", "2026-12-17")
check("7c. lien de suivi introuvable (Joker) : ligne à trou, « — », total « — »",
      lignes_de(t_trou)["Joker"]["a_trou"] and lignes_de(t_trou)["Joker"]["gagne"] is None
      and t_trou["totaux"]["gagne"] is None and lignes_de(t_trou)["Tsiry"]["gagne"] == 65.0)
SUBS.update(SUBS_AVANT)
PAGES["emymiumiu"]["statut"] = "paused"                    # la page de Joker mise en pause
co.FICHIER_PAGES.write_text(json.dumps({"quand": 1797500000, "pages": PAGES}), encoding="utf-8")
tx_p = texte(el.page({"du": "2026-12-16", "au": "2026-12-17"}, cle=cle_elite, paie=False))
check("7d. une page en pause : dite « désactivé sur OpenScale », jamais « GetMySocial »",
      "désactivé(s) sur OpenScale" in tx_p and "GetMySocial" not in tx_p,
      [l for l in tx_p.split("\n") if "sactiv" in l][:2])
PAGES["emymiumiu"]["statut"] = "active"
co.FICHIER_PAGES.write_text(json.dumps({"quand": 1797500000, "pages": PAGES}), encoding="utf-8")

# ─── 8. les autres pages ne bougent pas ───────────────────────────────────
check("8a. JESSY LE RETOUR : GetMySocial, pas de v=tout, pas de subs comptés",
      em.SOURCE_LIENS == "" and em.PAIE_REDUITE is None and not em.VUE_DEFAUT_QUINZAINE
      and em._requete_page("equipe", "asc", "K") == "?k=K&c=emy" and il._requete_page("nom", "asc", "K") == "?k=K")
check("8b. page Jessye : tri subs_comptes refusé (pas de colonne)", il._tri_valide("subs_comptes", "desc")
      == (il.TRI_DEFAUT, "asc") and el._tri_valide("subs_comptes", "desc") == ("subs_comptes", "desc"))
check("8c. profil inconnu : None", il.profil("elitee") is None)

if _GMS_AVANT is not None:
    sys.modules["gms"] = _GMS_AVANT
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(OKS)} OK / {len(FAILS)} ECHEC(S)")
sys.exit(1 if FAILS else 0)
