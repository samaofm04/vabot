# -*- coding: utf-8 -*-
"""tests_liens_you_fr_preess.py — la colonne Clics des « liens de suivi » You FR
compte les pages preess.me.

17/12/2026, propriétaire, devant /infloww/liens?c=fr-lia : la colonne Clics ne
montrait que des « — » (« fixe ça […] pour voir les clics sur preess »). Les VA
postent des pages preess.me depuis le 11/12 ; la page ne lisait que
GetMySocial.

Ce que ce fichier prouve, sans réseau et sans toucher au vrai data/ :
  1. Lia (aucun lien GetMySocial) : les clics de la page preess du VA.
  2. Model FR : GetMySocial + preess s'additionnent ; un lien JB qui EST une
     page preess est compté.
  3. Une page preess au même nom que le lien GetMySocial d'un AUTRE VA ne lui
     est pas donnée (« lolaglow », relevé du 17/12).
  4. Fichier des clics absent : « — » et un avertissement, jamais un faux 0.
  5. GetMySocial muet : les clics preess restent montrés, et la ligne le dit.
  6. Relevé preess vieux : la page le dit.

Lancement : python tests_liens_you_fr_preess.py
"""
from __future__ import annotations

import io
import json
import os
import pathlib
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

import clics_openscale as co            # noqa: E402
import liens_pole_us as lpu             # noqa: E402
import liens_preess as lp               # noqa: E402
import liens_you_fr as lyf              # noqa: E402

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label + (f" — {detail}" if detail and not cond else ""))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="liens_you_fr_preess_"))
AUJ = lyf._aujourdhui().isoformat()


def ecrire(nom, d):
    (TMP / nom).write_text(json.dumps(d), encoding="utf-8")   # dossier temporaire du test


ecrire("liens_jb_fr.json", {"liens": {
    "111:amelia": {"pseudo": "va_un", "model": "amelia", "link_id": "lnk_a",
                   "public_url": "https://getmysocial.com/ameliaone",
                   "trackings": {"of": "https://onlyfans.com/amelia/c1"}},
    "222:amelia": {"pseudo": "va_deux", "model": "amelia", "link_id": "",
                   "public_url": "https://preess.me/ameliatwo",
                   "trackings": {"of": "https://onlyfans.com/amelia/c2"}},
    "444:amelia": {"pseudo": "va_quatre", "model": "amelia", "link_id": "lnk_d",
                   "public_url": "https://getmysocial.com/ameliathree",
                   "trackings": {"of": "https://onlyfans.com/amelia/c4"}}}})
ecrire("liens_va_fr.json", {"liens": {}})
ecrire("liens_pole_fr.json", {"liens": {
    "111:amelia": ["https://preess.me/ameliaone", "https://preess.me/ameliaonebis"],
    # la page preess « ameliathree » est celle de 111, pas de 444
    "111:lola": ["https://preess.me/ameliathree"]}})
ecrire("liens_openscale.json", {"liens": {f"{lpu.GUILD}:333": ["https://preess.me/liaone"]}})
CLICS = {"quand": int(time.time()), "depuis": "2026-12-11", "liens": {
    "ameliaone": {AUJ: [10, {"FR": 6, "BE": 4}]},
    "ameliaonebis": {AUJ: [2, {"FR": 2}]},
    "ameliatwo": {AUJ: [5, {"FR": 1, "CH": 4}]},
    "ameliathree": {AUJ: [50, {"FR": 50}]},
    "liaone": {AUJ: [7, {"US": 6, "FR": 1}], "2026-12-11": [99, {"US": 99}]}}}
ecrire("clics_openscale.json", CLICS)

lyf.JB_FICHIER = TMP / "liens_jb_fr.json"
lyf.FR_FICHIER = TMP / "liens_va_fr.json"
lyf.MANUELS_FICHIER = TMP / "liens_you_fr_manuels.json"
lpu._data = lambda: TMP
lp._data = lambda: TMP
co.FICHIER = TMP / "clics_openscale.json"

ROLES = {"amelia": {"111": "va_un", "222": "va_deux", "444": "va_quatre"}, "lia": {"333": "va_lia"}}
lyf.roles = lambda guild, model: dict(ROLES.get(model) or {})
ITEMS = [{"creator_id": 3992, "name": "Lia_US_1_va_lia", "platform": "of",
          "url": "https://onlyfans.com/liasxcret/c900", "visits_period": 20, "subscribers_period": 2}]
for n, u in (("a", "c1"), ("b", "c2"), ("c", "c4")):
    ITEMS.append({"creator_id": 1, "name": n, "platform": "of", "url": f"https://onlyfans.com/amelia/{u}",
                  "visits_period": 3, "subscribers_period": 1})
lyf._mypuls = lambda du, au: {"par_url": {lyf._norm_url(i["url"]): i for i in ITEMS},
                              "items": list(ITEMS), "tronque": ""}
GMS = {"lnk_a": (4, 3), "lnk_d": (0, 0)}
lyf._gms = lambda ids, du, au: {"clics": {i: GMS.get(i) for i in ids},
                                "rates": sum(1 for i in ids if GMS.get(i) is None)}


def tableau(model):
    # chaque essai relit tout : le cache des relevés garderait l'essai d'avant
    lyf._CACHE.clear()
    lyf._ECHECS.clear()
    t = lyf.tableau(model, AUJ, AUJ, guild=object())
    return t, {x["pseudo"]: x for x in t["lignes"]}


# 1. Lia : pas de lien GetMySocial, les clics de sa page preess (du jour seul)
t, L = tableau("lia")
x = L.get("va_lia") or {}
check("Lia : les clics de la page preess du VA", x.get("clics") == 7 and x.get("fr") == 1, str(x))
check("Lia : CVR sur les clics de sa page, plus sur le bouton",
      x.get("cvr") == 2 / 7 and x.get("cvr_bouton") is False, str(x))
h = lyf.page_html(t)
check("Lia : la page preess est nommée à sa ligne", 'href="https://preess.me/liaone"' in h)

# 2. model FR : GetMySocial + preess ; lien JB qui est une page preess
t, L = tableau("amelia")
check("FR : GetMySocial et preess s'additionnent",
      L["va_un"]["clics"] == 4 + 10 + 2 and L["va_un"]["fr"] == 3 + 6 + 2, str(L["va_un"]))
check("FR : un lien JB qui est une page preess est compté",
      L["va_deux"]["clics"] == 5 and L["va_deux"]["fr"] == 1, str(L["va_deux"]))
h = lyf.page_html(t)
check("FR : la page preess du registre n'est pas dite deux fois", h.count('href="https://preess.me/ameliatwo"') == 1)

# 3. même nom, autre VA : rien de donné
check("une page preess au nom du lien GetMySocial d'un autre VA ne lui est pas donnée",
      L["va_quatre"]["clics"] == 0 and not L["va_quatre"]["preess"], str(L["va_quatre"]))

# 5. GetMySocial muet : preess montré, et dit
GMS["lnk_a"] = None
t, L = tableau("amelia")
check("GetMySocial muet : les clics preess restent montrés",
      L["va_un"]["clics"] == 12 and L["va_un"]["gms_rate"] is True, str(L["va_un"]))
check("GetMySocial muet : la ligne le dit", "preess seul, GetMySocial non relu" in lyf.page_html(t))
GMS["lnk_d"] = None
t, L = tableau("amelia")
check("GetMySocial muet, sans page preess : « — », jamais un faux 0", L["va_quatre"]["clics"] is None)
GMS.update({"lnk_a": (4, 3), "lnk_d": (0, 0)})

# 6. relevé vieux : dit
ecrire("clics_openscale.json", dict(CLICS, quand=int(time.time()) - 3 * 3600))
t, L = tableau("lia")
check("relevé preess vieux : la page le dit", any(a.startswith("Clics preess : dernier relevé") for a in t["avert"]),
      str(t["avert"]))

# 4. fichier absent : « — » et un avertissement
(TMP / "clics_openscale.json").unlink()
t, L = tableau("lia")
check("fichier des clics absent : « — »", L["va_lia"]["clics"] is None, str(L["va_lia"]))
check("fichier des clics absent : avertissement", any(a.startswith("Clics preess non lus") for a in t["avert"]))
t, L = tableau("amelia")
check("fichier absent : un VA sans page preess garde ses clics GetMySocial", L["va_quatre"]["clics"] == 0)
check("fichier absent : pas ses seuls clics GetMySocial pour le tout", L["va_un"]["clics"] is None)

print(f"\n{len(OKS)} OK, {len(FAILS)} FAIL")
sys.exit(1 if FAILS else 0)
