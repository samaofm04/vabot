# -*- coding: utf-8 -*-
"""tests_panneaux_local_apex.py — les panneaux « Tracking Sub – Local
Madagascar » (/infloww/liens?c=local) et « Tracking Sub – APEX Recrutement »
(?c=apex).

Propriétaire, 18/12/2026 : « comme sur YouLab […] tu mets pas Gagné, même pas
le dollar par sub. Juste clic US, clic global, clic Infloww et sub », « pour
Local avec Roucham et les autres ».

Faux fichiers, fausses lectures Infloww : aucun appel réseau. Lancement :
python tests_panneaux_local_apex.py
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


TMP = pathlib.Path(tempfile.mkdtemp(prefix="panneaux_local_apex_"))
E = "https://onlyfans.com/emy.brw/c"
LM, MR, AP, EL = ("Emy LE RETOUR / Local Madagascar", "Emy LE RETOUR / Manageur Roucham",
                  "Emy LE RETOUR / APEX Recrutement", "Emy LE RETOUR / YouLab Elite")


def page_os(titre, code, dossier, statut="active"):
    return {"titre": titre, "dossier": dossier, "dest": E + str(code), "statut": statut, "cree": 1797020051}


PAGES = {
    "crtejessye": page_os("VA 1 - ( Carter )", 1, LM),
    "emyplum": page_os("VA 1 - ( Carter ) · Emy", 1, LM),          # 2e page du même VA
    "ztrkjessy": page_os("VA 1 - ( Safidy )", 2, LM),
    "rmxvjessy": page_os("VA 2 - ( Abdoul )", 5, MR),
    "knstjessye": page_os("VA 3 - ( Roucham )", 6, MR),
    "bloomemy": page_os("VA 1 - ( Eloo48 )", 20, AP),
    "emycutie": page_os("VA 2 - ( Nary )", 21, AP),
    "apexisi": page_os("isiriny", 32, AP),                         # titres sans « VA n - ( … ) »
    "apexisiemy": page_os("isiriny · Emy", 32, AP),
    "lovejessye": page_os("VA 1 - ( Tsiry )", 3, EL),
}
CLICS = {"quand": 1797500000, "depuis": "2026-12-11", "liens": {
    "crtejessye": {"2026-12-16": [40, {"US": 30, "MG": 10}]},
    "emyplum": {"2026-12-17": [7, {"US": 5, "GB": 2}]},
    "rmxvjessy": {"2026-12-17": [100, {"US": 60, "CA": 40}]},
    "bloomemy": {"2026-12-17": [12, {"US": 9, "FR": 3}]},
    "lovejessye": {"2026-12-17": [999, {"US": 999}]},
}}
co.FICHIER = TMP / "clics_openscale.json"
co.FICHIER_PAGES = TMP / "pages_openscale.json"
co.FICHIER.write_text(json.dumps(CLICS), encoding="utf-8")
co.FICHIER_PAGES.write_text(json.dumps({"quand": 1797500000, "pages": PAGES}), encoding="utf-8")

lo, ap, el, em = il.profil("local"), il.profil("apex"), il.profil("elite"), il.profil("emy")
for m, nom in ((lo, "local"), (ap, "apex"), (el, "elite"), (em, "emy")):
    m.CLE_FICHIER = TMP / f"cle_{nom}"
    m.CLE_PAIE_FICHIER = TMP / "cle_paie"
    m._aujourdhui = lambda: "2026-12-17"
SUBS = {"32": 5, "1": 10, "2": 4, "5": 7, "6": 0, "20": 3, "21": 2, "3": 500}


def fausse_periode(du, au):
    return {"erreur": "", "lu_a": 1797500000.0, "tronque": [], "illisibles": 0, "doublons": 0,
            "devise": "USD", "champs_manquants": 0,
            "liens": [{"id": f"mypuls:{c}", "nom": f"lien c{c}", "code": c, "clics": n * 10, "abonnes": n,
                       "net": n * 150, "termine": False} for c, n in SUBS.items()]}


def faux_toujours(creatrice=""):
    return {"erreur": "", "lu_a": 1797500000.0, "tronque": [], "doublons": 0, "depuis": "",
            "liens": [{"id": f"inf:{c}", "nom": f"lien c{c}", "code": c, "clics": n * 100, "abonnes": n * 9,
                       "net": n * 1000, "termine": False} for c, n in SUBS.items()]}


for m in (lo, ap, el):
    m._periode_infloww_principale = fausse_periode
    m._infloww = faux_toujours


def texte(h):
    h = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", "", h)
    h = re.sub(r"</t[dh]>", " | ", h)
    h = re.sub(r"<(br|/tr|/p|/div|/h\d)[^>]*>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def entetes(h):
    return [html.unescape(re.sub(r"<[^>]+>| [▾▴]", "", x)).replace("\u00a0", " ").strip()
            for x in re.findall(r"(?s)<th[^>]*>(.*?)</th>", h.split("</thead>")[0])]


PER = {"du": "2026-12-16", "au": "2026-12-17"}
# ─── 1. panneau Local : trois dossiers, toutes leurs personnes ────────────
t = lo.tableau_periode("2026-12-16", "2026-12-17")
L = {x["cle"]: x for x in t["lignes"]}
check("1a. Local : Local Madagascar + Manageur Roucham, ni APEX ni ELITE",
      sorted(L) == ["Abdoul", "Carter", "Roucham", "Safidy"], sorted(L))
check("1b. les deux pages de Carter font une ligne : 35 US, 47 tous pays, 10 subs",
      (L["Carter"]["us"], L["Carter"]["glob"], L["Carter"]["subs"], L["Carter"]["nb_gms"]) == (35, 47, 10, 2),
      (L["Carter"]["us"], L["Carter"]["glob"], L["Carter"]["subs"]))
check("1c. Abdoul (dossier du manageur) : 60 US, 100, 7 subs",
      (L["Abdoul"]["us"], L["Abdoul"]["glob"], L["Abdoul"]["subs"]) == (60, 100, 7))
check("1d. total : 95 US, 147 tous pays, 21 subs -- Tsiry (999) jamais compté",
      (t["totaux"]["us"], t["totaux"]["glob"], t["totaux"]["subs"]) == (95, 147, 21),
      (t["totaux"]["us"], t["totaux"]["glob"], t["totaux"]["subs"]))
h = lo.page(PER, cle=lo.cle_page(), paie=False)
tx = texte(h)
check("1e. colonnes : Personne, Clics US, Clics globaux, Clics Infloww, Subs -- rien d'autre",
      entetes(h) == ["Personne", "Clics US", "Clics globaux", "Clics Infloww", "Subs"], entetes(h))
check("1f. ni Gagné, ni $ / sub, ni CVR, ni paie nulle part sur la page des VA",
      not re.search(r"Gagné|/\s*sub|CVR|Rémunération|Paiement|\$", tx), re.findall(r"Gagné|/\s*sub|CVR|\$", tx)[:5])
hp = lo.page(PER, cle="", paie=True, lien_perso=True)
check("1g. vue du propriétaire : mêmes colonnes, et le lien privé de l'équipe",
      entetes(hp) == entetes(h) and f"k={lo.cle_page()}&amp;c=local" in hp
      and not re.search(r"Gagné|CVR|Paiement|Gain", texte(hp)), entetes(hp))
check("1h. titre, aucun JavaScript", "<h1>Tracking Sub – Local Madagascar</h1>" in h and "<script" not in h.lower())
check("1i. trier par CVR ou $ / sub : refusé, la colonne n'existe pas",
      lo._tri_valide("cvr", "desc")[0] != "cvr" and lo._tri_valide("par_sub", "desc")[0] != "par_sub"
      and lo._tri_valide("subs", "desc") == ("subs", "desc"))
check("1j. chaque ligne a autant de cellules que d'en-têtes",
      all(len(re.findall(r"<td", tr)) == 5 for tr in re.findall(r"(?s)<tr id=[^>]*>.*?</tr>", h))
      and len(re.findall(r"<td", h.split("<tfoot>")[1].split("</tfoot>")[0])) == 5)

# ─── 2. panneau APEX ──────────────────────────────────────────────────────
ta = ap.tableau_periode("2026-12-16", "2026-12-17")
A = {x["cle"]: x for x in ta["lignes"]}
check("2a. APEX : son dossier seul ; « isiriny » et « isiriny · Emy » font UNE ligne",
      sorted(A, key=str.lower) == ["Eloo48", "isiriny", "Nary"] and A["isiriny"]["nb_gms"] == 2
      and A["isiriny"]["subs"] == 5 and ta["totaux"]["subs"] == 10, (sorted(A), ta["totaux"]["subs"]))
check("2b. Eloo48 : 9 US, 12, 3 subs", (A["Eloo48"]["us"], A["Eloo48"]["glob"], A["Eloo48"]["subs"]) == (9, 12, 3))
ha = ap.page(PER, cle=ap.cle_page(), paie=False)
check("2c. mêmes quatre colonnes de chiffres, son titre",
      entetes(ha) == ["Personne", "Clics US", "Clics globaux", "Clics Infloww", "Subs"]
      and "<h1>Tracking Sub – APEX Recrutement</h1>" in ha, entetes(ha))

# ─── 3. les clés : un panneau par équipe ──────────────────────────────────
cl, ca, ce = lo.cle_page(), ap.cle_page(), el.cle_page()
check("3a. trois clés différentes", len({cl, ca, ce, em.cle_page()}) == 4)
check("3b. la clé Local n'ouvre ni APEX, ni ELITE, ni JESSY LE RETOUR",
      ap.acces_cle(cl) == "" and el.acces_cle(cl) == "" and em.acces_cle(cl) == "" and lo.acces_cle(cl) == "page")
check("3c. la clé APEX n'ouvre que APEX", lo.acces_cle(ca) == "" and el.acces_cle(ca) == "" and ap.acces_cle(ca) == "page")
check("3d. les liens : sa clé et son profil", lo.url_page().endswith(f"?k={cl}&c=local")
      and ap.url_page().endswith(f"?k={ca}&c=apex"))

# ─── 4. rien d'inventé, et les autres pages ne bougent pas ────────────────
check("4a. aucun appel GetMySocial", APPELS_GMS == [], APPELS_GMS)
he = el.page(PER, cle=ce, paie=False)
check("4b. panneau ELITE : les mêmes colonnes (« les 3 »)",
      entetes(he) == ["Personne", "Clics US", "Clics globaux", "Clics Infloww", "Subs"], entetes(he))
check("4b bis. JESSY LE RETOUR garde CVR et $ / sub", not em.CHIFFRES_SEULS and not il.CHIFFRES_SEULS
      and em._tri_valide("cvr", "desc") == ("cvr", "desc"))
check("4c. pages(dossier) : un chemin seul marche comme avant", sorted(co.pages(EL)) == ["lovejessye"]
      and sorted(co.pages((LM, MR))) == ["crtejessye", "emyplum", "knstjessye", "rmxvjessy", "ztrkjessy"])
co.FICHIER_PAGES.rename(TMP / "pages.absent")
check("4d. liste des pages absente : dit, aucune ligne",
      "Lecture impossible" in texte(lo.page(PER, cle=cl, paie=False)))

if _GMS_AVANT is not None:
    sys.modules["gms"] = _GMS_AVANT
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(OKS)} OK / {len(FAILS)} ECHEC(S)")
sys.exit(1 if FAILS else 0)
