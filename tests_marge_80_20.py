"""Marge 80/20 sur TRUST TWITTER et TRUST INSTAGRAM (02/12/2026).

Propriétaire : « pour TRUST Twitter et TRUST Instagram », « 20 % […] par
rapport au clic USA ». Sans réseau, ce fichier prouve :
  1. par défaut, lia_seule() vaut 80/20 sur Twitter et Instagram, None sur
     Threads et hors des TRUST ; espace() pose la même chose ;
  2. la clé « marge_sans_tracking » force : false éteint partout, true
     rallume les trois TRUST ;
  3. un lien noté posé en 70/30 (note d'avant, sans « parts ») est repris par
     reprendre_base_seule ; un lien noté aux parts du moment ne l'est pas ;
  4. pages_va : une page notée sous l'ancien état est refaite (l'état porte
     les parts).

Lancer depuis la racine du dépôt : python tests_marge_80_20.py
"""
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile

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


import liens_va as lv     # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp())
lv.CONFIG_FICHIER = TMP / "liens_va_config.json"
lv.ETAT_FICHIER = TMP / "liens_va.json"
CONFIG = {"gabarit": "lnk_gabarit", "equipe": lv.EQUIPE_VA, "mypuls_actif": True,
          "creator_id": 3992, "modele": "Lia"}
TW, TH, AG = lv.TWITTER_ID, lv.THREADS_ID, lv.AGENCY_IG_ID
VA_IG = "1505418484052394004"
P80 = {"controle": 80, "base_modele": 20}


def config(**kw):
    lv.CONFIG_FICHIER.write_text(json.dumps(dict(CONFIG, **kw)))


print("1. défauts")
config()
check("Twitter : 80/20", lv.lia_seule(TW) == P80, lv.lia_seule(TW))
check("Instagram : 80/20", lv.lia_seule(AG) == P80, lv.lia_seule(AG))
check("Threads : pas de marge", lv.lia_seule(TH) is None, lv.lia_seule(TH))
check("Va IG (pas un TRUST) : pas de marge", lv.lia_seule(VA_IG) is None)
check("gid vide = Twitter : 80/20", lv.lia_seule("") == P80)
check("espace(Instagram) : base_seule 80/20, pas de Seren",
      lv.espace(AG).get("base_seule") == P80 and lv.espace(AG).get("variante") is None, lv.espace(AG))
check("espace(Threads) : ni base ni Seren",
      lv.espace(TH).get("base_seule") is None and lv.espace(TH).get("variante") is None, lv.espace(TH))

print("2. la clé de la config force")
config(marge_sans_tracking=False)
check("false : plus de marge nulle part", all(lv.lia_seule(g) is None for g in (TW, TH, AG)))
config(marge_sans_tracking=True)
check("true : les trois TRUST", all(lv.lia_seule(g) == P80 for g in (TW, TH, AG)))
config()

print("3. reprendre_base_seule reprend les liens posés en 70/30")
PAGE = "https://onlyfans.com/liasxcret"
TRK = PAGE + "/c12"
etat = {"liens": {
    f"{TW}:1": {"link_id": "lnk_a", "tracking": TRK, "shortcode": "a",
                "base_seule": {"ok": True, "pour": PAGE, "quand": 1}},
    f"{TW}:2": {"link_id": "lnk_b", "tracking": TRK, "shortcode": "b",
                "base_seule": {"ok": True, "pour": PAGE, "parts": P80, "quand": 2}},
}}
lv.ETAT_FICHIER.write_text(json.dumps(etat))
vus = []
import gms                # noqa: E402
gms.get_session_cookie = lambda: "ck"
gms.cookie_expiration = lambda ck: None
lv.poser_base_seule = lambda gid, uid: vus.append(uid) or {"ok": True, "pose": True}
lv.lien_de = lambda gid, uid: {}
lv.PAUSE_BASES_S = 0
b = lv.reprendre_base_seule(TW)
check("le lien noté sans « parts » (70/30) est repris", "1" in vus, (vus, b))
check("le lien noté en 80/20 n'est pas relu", "2" not in vus, (vus, b))

print("4. pages_va : l'état des bases porte les parts")
src = (BOT / "pages_va.py").read_text(encoding="utf-8")
check("état « lien » avec lv.lia_seule(gid)", '+ ([hab] if hab else []) + [lv.lia_seule(gid)])' in src)
check("état « page » avec lv.lia_seule(gid)",
      'lv.base_de(pg.get("tracking")),\n                                lv.lia_seule(gid)]' in src)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
if KO:
    print("ECHECS :")
    for k in KO:
        print("  - " + k)
sys.exit(1 if KO else 0)
