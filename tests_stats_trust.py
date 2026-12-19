"""La page de tous les VA TRUST (stats_trust) : /trust/liens.

Propriétaire, 07/11/2026 : « un lien exprès pour le Trust. Pour Trust Twitter,
Trust Instagram et même Trust Thread », trié « par nombre de subs, ascendant,
descendant, nombre de clics ascendant, descendant, la meilleure LTV, la pire
LTV, le coût par sub » ; pour lui et les managers seulement.

Ce que ce fichier prouve, sans réseau et sans rien écrire dans le vrai data/.
Les chiffres d'un VA (stats_va.chiffres, testés par tests_stats_va.py) sont
simulés ; tout le reste est le vrai code.
  1. La clé : créée une fois, stable, fichier 0600 ; fausse, vide ou courte :
     rien. Une clé par serveur (08/11) : distinctes, n'ouvrent que leur
     serveur, ne changent pas la clé de la page.
  2. Qui est sur la page : les fiches des trois serveurs TRUST, pas les autres
     serveurs, pas les VA partis ; une fiche illisible garde sa ligne.
  3. Les lignes : coût / sub = Gagné ÷ subs, marge = LTV − coût ; les tris
     demandés, l'illisible toujours en bas ; le total pondéré.
  4. La lecture en fond : la page répond tout de suite, se recharge seule
     pendant la lecture, plus quand elle est finie.
  5. La page : onglets par serveur, raccourcis de tri, clé gardée dans chaque
     lien, tout échappé.
  6. La route : sans compte ni clé, renvoi à l'accueil ; clé fausse 403 ; bonne
     clé : la page, sans le lien des managers ; admin connecté : la page et le
     lien ; en-têtes no-store, noindex, no-referrer.
  7. Rien d'écrit dans le vrai data/.

Lancer depuis la racine du dépôt : python tests_stats_trust.py
"""
from __future__ import annotations

import datetime as dt
import io
import os
import pathlib
import re
import stat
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


def adr_ok(page, court, reseau):
    """L'adresse courte, puis le logo USDC, le logo du BON réseau et son nom, dans cet ordre."""
    return re.search(rf'<b>{re.escape(court)}</b><span class="adrr"><span class="lgs">'
                     rf'<img src="/static/usdc/usdc\.png\?v=[0-9a-f]{{8}}" alt="USDC"[^>]*>'
                     rf'<img src="/static/usdc/{reseau.lower()}\.png\?v=[0-9a-f]{{8}}" alt=""[^>]*>'
                     rf'</span>{reseau}</span>', page) is not None


VRAI = BOT / "data" / "stats_trust_cle.json"
AVANT = VRAI.stat().st_mtime if VRAI.exists() else None

import stats_trust as st        # noqa: E402
import stats_va as sv           # noqa: E402
import liens_va                 # noqa: E402
import podium_discord as pod    # noqa: E402
import tickets_discord          # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="stats_trust_"))
st.CLE_FICHIER = TMP / "stats_trust_cle.json"
# 19/12/2026 : les lectures finies sont gardées sur disque ; ici, jamais dans le vrai data/
st.LOTS_FICHIER = TMP / "stats_trust_lots.json"
# 17/11/2026 : la colonne « Adresse USDC » lit data/suivi_va.json ; ici, une
# copie vide, pour ne ni lire ni écrire les adresses des vrais VA
import suivi_va                 # noqa: E402
import qr_code                  # noqa: E402
suivi_va.ETAT_FICHIER = TMP / "suivi_va.json"
VRAI_ADR = BOT / "data" / "suivi_va.json"
AVANT_ADR = VRAI_ADR.stat().st_mtime if VRAI_ADR.exists() else None
SOL = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
ETH = "0x52908400098527886E0F7030069857D2E4169EE7"
JOUR = dt.date(2026, 11, 7)
pod._aujourdhui = lambda: JOUR
TW, IG, TH = sv.TWITTER_ID, sv.AGENCY_IG_ID, sv.THREADS_ID
AUTRE = "1535758943324999711"   # Youl4b (Spam) : pas sur la page

FICHES = {
    f"{TW}:1": {"numero": 12, "pseudo": "alpha"},
    f"{TW}:2": {"numero": 13, "pseudo": "<b>beta</b>"},
    f"{TW}:3": {"numero": 14, "pseudo": "parti_tw"},
    f"{IG}:4": {"numero": 108, "pseudo": "gamma"},
    f"{IG}:5": {"numero": 109, "pseudo": "sans_fiche"},
    f"{TH}:6": {"numero": 141, "pseudo": "delta"},
    f"{TH}:7": {"numero": 142, "pseudo": "panne"},
    f"{AUTRE}:8": {"numero": 1, "pseudo": "spam_va"},
}
liens_va._etat = lambda: {"liens": FICHES}
tickets_discord.partis = lambda g: {"3": 1.0} if g == TW else {}

#  subs, gagné, LTV ($ / sub), clics US, clics globaux, Infloww, CVR
CH = {
    "1": dict(subs=100, gagne=70.0, par_sub=3.0, revenu=300.0, us=900, glob=2000, infloww=950, cvr=10.5),
    "2": dict(subs=10, gagne=7.0, par_sub=1.0, revenu=10.0, us=100, glob=300, infloww=120, cvr=8.0),
    "4": dict(subs=50, gagne=35.0, par_sub=None, revenu=None, us=400, glob=600, infloww=None, cvr=None),
    "6": dict(subs=20, gagne=60.0, par_sub=2.5, revenu=50.0, us=3000, glob=5000, infloww=2900, cvr=0.7),
}
APPELS = []


def _chiffres(g, u, du="", au=""):
    APPELS.append((g, u, du, au))
    if u == "5":
        raise LookupError("pas de fiche")
    if u == "7":
        raise RuntimeError("GetMySocial 429")
    d = dict(CH[u])
    d.update(numero=FICHES[f"{g}:{u}"]["numero"], pseudo=FICHES[f"{g}:{u}"]["pseudo"], gid=g, du=du, au=au)
    return d


sv.chiffres = _chiffres

print("1. La clé")
k = st.cle()
check("créée : longue, la même au second appel", len(k) >= 20 and st.cle() == k)
check("fichier 0600", stat.S_IMODE(st.CLE_FICHIER.stat().st_mode) == 0o600, oct(st.CLE_FICHIER.stat().st_mode))
check("bonne clé : oui ; fausse, coupée, vide : non",
      st.cle_ok(k) and not st.cle_ok("x" * 32) and not st.cle_ok(k[:-1]) and not st.cle_ok("") and not st.cle_ok(None))
check("le lien des managers porte la clé, sur trust-ofm.com",
      st.lien() == f"https://trust-ofm.com/trust/liens?k={k}", st.lien())
# 08/11, propriétaire : « un lien exprès pour que Twitter, un pour que
# Instagram et un pour que Threads »
k_tw, k_ig, k_th = st.cle("tw"), st.cle("ig"), st.cle("th")
check("une clé par serveur : longues, toutes différentes",
      all(len(x) >= 20 for x in (k_tw, k_ig, k_th)) and len({k, k_tw, k_ig, k_th}) == 4)
check("créer les clés des serveurs ne change pas celle déjà donnée", st.cle() == k)
check("chaque clé de serveur stable au second appel",
      (st.cle("tw"), st.cle("ig"), st.cle("th")) == (k_tw, k_ig, k_th))
check("portée : page → tous, chaque serveur → le sien, fausse ou coupée → rien",
      st.portee(k) == "tous" and st.portee(k_tw) == "tw" and st.portee(k_ig) == "ig"
      and st.portee(k_th) == "th" and st.portee(k_tw[:-1]) is None and st.portee("x" * 32) is None
      and st.portee("") is None and st.portee(None) is None)
check("cle_ok accepte aussi les clés des serveurs", st.cle_ok(k_ig) and not st.cle_ok(k_ig + "x"))
try:
    st.cle("spam")
    _leve = False
except ValueError:
    _leve = True
check("serveur inconnu : refusé, rien créé", _leve and "spam" not in str(st.CLE_FICHIER.read_text()))
check("fichier toujours 0600", stat.S_IMODE(st.CLE_FICHIER.stat().st_mode) == 0o600)
lm = st.liens_managers()
check("liens des managers : la page entière puis Twitter, Instagram, Threads, sur trust-ofm.com",
      [lib for lib, _u in lm] == ["Tous", "TRUST TWITTER seul", "TRUST INSTAGRAM seul", "TRUST THREADS seul"]
      and [u for _l, u in lm] == [f"https://trust-ofm.com/trust/liens?k={x}" for x in (k, k_tw, k_ig, k_th)], lm)
_vrai_fichier = st.CLE_FICHIER
st.CLE_FICHIER = TMP / "ancien_format.json"
import safe_json as _sj  # noqa: E402
_sj.write(st.CLE_FICHIER, {"cle": "A" * 32, "cree": 1})
_k_ancien = st.cle("th")
check("fichier de l'ancien format : la clé de la page est gardée, celle de Threads ajoutée",
      st.cle() == "A" * 32 and st.portee("A" * 32) == "tous" and st.portee(_k_ancien) == "th")
st.CLE_FICHIER = _vrai_fichier

print("2. Qui est sur la page")
gens, rem = st.personnes()
uids = sorted(p["uid"] for p in gens)
check("les trois serveurs TRUST, sans Youl4b (Spam) ni le VA parti", uids == ["1", "2", "4", "5", "6", "7"], uids)
check("rien à signaler quand tout se lit", rem == [], rem)

print("3. La lecture d'une période")
lot = st._calculer("2026-11-01", "2026-11-07")
check("chaque VA lu une fois, sur la période demandée",
      sorted(a[1] for a in APPELS) == ["1", "2", "4", "5", "6", "7"]
      and all(a[2:] == ("2026-11-01", "2026-11-07") for a in APPELS), APPELS)
check("deux illisibles : remontés avec leur raison, pas écartés",
      lot["pannes"] == {f"{IG}:5": "pas de fiche", f"{TH}:7": "RuntimeError : GetMySocial 429"}, lot["pannes"])
L = {x["uid"] if "uid" in x else None: x for x in []}
lignes = [st._ligne(p, lot["lignes"].get(f"{p['gid']}:{p['uid']}")) for p in lot["gens"]]
par_nom = {x["nom"]: x for x in lignes}
a = par_nom["Twitter VA 12"]
check("coût / sub = Gagné ÷ subs ; marge = LTV − coût", abs(a["cout"] - 0.70) < 1e-9 and abs(a["marge"] - 2.30) < 1e-9, a)
t = par_nom["Threads VA 141"]
check("Threads payé aux clics : coût / sub 3 $, marge négative", abs(t["cout"] - 3.0) < 1e-9 and t["marge"] < 0, t)
check("LTV illisible : pas de marge, le coût reste", par_nom["Instagram VA 108"]["marge"] is None
      and abs(par_nom["Instagram VA 108"]["cout"] - 0.70) < 1e-9)
check("VA illisible : sa ligne, vide", par_nom["Threads VA 142"]["lu"] is False and par_nom["Threads VA 142"]["subs"] is None)


def ordre(tri, sens, s="tous"):
    xs = [x for x in lignes if s == "tous" or x["code"] == s]
    return [x["numero"] for x in st.trier(xs, tri, sens)]


check("plus de subs : 12, 108, 141, 13 puis les illisibles", ordre("subs", "desc")[:4] == [12, 108, 141, 13]
      and set(ordre("subs", "desc")[4:]) == {109, 142}, ordre("subs", "desc"))
check("moins de subs : 13 d'abord, les illisibles TOUJOURS en bas",
      ordre("subs", "asc")[:4] == [13, 141, 108, 12] and set(ordre("subs", "asc")[4:]) == {109, 142},
      ordre("subs", "asc"))
check("plus de clics (globaux) : Threads 141 en tête", ordre("glob", "desc")[0] == 141)
check("meilleure LTV : 12 (3 $) ; pire LTV : 13 (1 $)", ordre("ltv", "desc")[0] == 12 and ordre("ltv", "asc")[0] == 13)
check("coût / sub le plus bas puis le plus haut", ordre("cout", "asc")[0] in (12, 13, 108) and ordre("cout", "desc")[0] == 141)
check("plus rentables : 12 (marge 2,30 $) ; moins rentables : 141",
      ordre("marge", "desc")[0] == 12 and ordre("marge", "asc")[0] == 141)
check("onglet Twitter : ses deux VA seulement", sorted(ordre("subs", "desc", "tw")) == [12, 13])
check("gain / perte = revenu net − Gagné : +230 $, +3 $, −10 $ ; revenu illisible : « — »",
      par_nom["Twitter VA 12"]["gain"] == 230.0 and par_nom["Twitter VA 13"]["gain"] == 3.0
      and par_nom["Threads VA 141"]["gain"] == -10.0 and par_nom["Instagram VA 108"]["gain"] is None)
check("plus gros gains : 12, 13, 141 puis les illisibles", ordre("gain", "desc")[:3] == [12, 13, 141]
      and set(ordre("gain", "desc")[3:]) == {108, 109, 142}, ordre("gain", "desc"))
check("plus grosses pertes : 141 d'abord, les illisibles toujours en bas", ordre("gain", "asc")[:3] == [141, 13, 12])
zp = st._ligne({"gid": TW, "code": "tw", "plateforme": "Twitter", "numero": 30, "pseudo": "emy"},
               {"subs": 65, "gagne": 45.5, "par_sub": 0.31, "revenu": None, "revenu_partiel": True})
check("ancien tracking Emy (revenu partiel) : LTV, marge et gain « — », pas une perte inventée",
      zp["ltv"] is None and zp["marge"] is None and zp["gain"] is None and abs(zp["cout"] - 0.7) < 1e-9, zp)
tg = st.totaux(lignes)
check("total gain / perte : 230 + 3 − 10 = 223 $, sur 3 VA", tg["gain"] == 223.0 and tg["n_gain"] == 3, tg)
tot = st.totaux([x for x in lignes if x["code"] == "tw"])
check("total Twitter : sommes, LTV pondérée par les subs ((3×100 + 1×10) / 110)",
      tot["subs"] == 110 and tot["glob"] == 2300 and abs(tot["gagne"] - 77) < 1e-9
      and abs(tot["ltv"] - 310 / 110) < 1e-9 and abs(tot["cout"] - 0.7) < 1e-9, tot)

print("4. La page")
h = st.page_html(lot, None, cle_=k, s="tous", du="2026-11-01", au="2026-11-07", tri="subs", sens="desc", jour=JOUR)
check("un pseudo ne peut rien casser (échappé)", "<b>beta</b>" not in h and "&lt;b&gt;beta&lt;/b&gt;" in h)
check("les tris demandés, en raccourcis",
      all(x in h for x in ("Plus de subs", "Moins de subs", "Plus de clics", "Moins de clics", "Meilleure LTV",
                           "Pire LTV", "Coût / sub le plus bas", "Plus rentables", "Plus gros gains",
                           "Plus grosses pertes")))
check("colonne Gain / perte : en-tête, perte en rouge avec son signe, gain en vert",
      ">Gain / perte</a></th>" in h and re.search(r'<td class="neg" title="[^"]*">−10,00', h)
      and '<td class="pos">230,00' in h)
check("Total : le gain / perte partiel est dit", "gain / perte : 3 VA" in h)
check("Threads : astérisque et explication au survol sur son gain / perte",
      re.search(r'<td class="neg" title="revenu des visiteurs envoyés sans tracking non compté">−10,00[^<]*\*</td>', h))
check("… et pas d'astérisque sur Twitter", re.search(r'<td class="pos">230,00[^<*]*</td>', h))
# 08/11, propriétaire : « remove ça » (le pied) et « le truc qui dit 12 VA ancien »
check("pied : plus de sources, de légende ni d'heure de lecture",
      "Sources :" not in h and "perte affichés sont des maximums" not in h and "LTV : revenu net" not in h
      and "Lu le " not in h and "réservée à la direction" not in h and "payé aux subs" not in h)
check("Threads : astérisque aussi sur coût / sub et marge",
      re.search(r'<td title="subs des visiteurs envoyés sans tracking non comptés">3,00[^<]*\*</td>', h)
      and re.search(r'<td class="neg" title="subs des visiteurs envoyés sans tracking non comptés">−0,50[^<]*\*</td>', h),
      h[h.find("Threads VA 141"):h.find("Threads VA 141") + 900])
hp = st.page_html({"gens": [{"gid": TW, "uid": "30", "code": "tw", "plateforme": "Twitter", "numero": 30, "pseudo": "emy"}],
                   "lignes": {f"{TW}:30": {"subs": 65, "gagne": 45.5, "par_sub": 0.31, "revenu": None,
                                            "revenu_partiel": True}}, "pannes": {}, "fin": 1.0},
                  None, cle_=k, s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR)
check("revenu partiel : plus de note « N VA avec un ancien tracking Emy » au pied",
      "ancien tracking Emy" not in hp and "Seren" not in hp)
check("la clé gardée dans les liens (onglets, tris, périodes, formulaire)",
      h.count(f"k={k}") >= 15 and f'name="k" value="{k}"' in h)
check("onglets Tous 6, Twitter 2, Instagram 2, Threads 2",
      "Tous <span>6</span>" in h and "Twitter <span>2</span>" in h and "Threads <span>2</span>" in h)
check("lecture finie : pas de rechargement", 'http-equiv="refresh"' not in h)
check("les non lus nommés au pied de la page", "Instagram VA 109 (pas de fiche)" in h and "Threads VA 142" in h)
check("clé : le lien des managers n'est pas recopié sur la page", "Lien à donner" not in h)
check("aucune source d'autre serveur", "spam_va" not in h)
ha = st.page_html(lot, None, cle_="", s="tw", du="2026-11-01", au="2026-11-07", tri="ltv", sens="asc", jour=JOUR,
                  lien_mgr=st.lien())
check("admin : le lien des managers en haut", "Lien à donner aux managers" in ha and st.lien() in ha)
check("onglet Twitter : pas de Threads ni d'Instagram dans le tableau", "delta" not in ha and "gamma" not in ha)
check("pire LTV : 13 (beta) avant 12 (alpha)", ha.index("beta") < ha.index("alpha"))
he = st.page_html(None, {"gens": lot["gens"], "lignes": {}, "pannes": {}, "debut": 0}, cle_=k, s="tous",
                  du="", au="", tri="subs", sens="desc", jour=JOUR)
check("lecture en cours : bandeau 0 / 6 et rechargement seul",
      "Lecture en cours : 0 / 6" in he and 'http-equiv="refresh"' in he)
hv = st.page_html(lot, None, cle_=k_tw, s="th", du="", au="", tri="subs", sens="desc", jour=JOUR, verrou="tw")
check("lien Twitter : ses VA seulement, même si ?s=th est demandé",
      "alpha" in hv and "beta" in hv and "delta" not in hv and "gamma" not in hv and "spam_va" not in hv)
check("lien Twitter : un seul onglet, ni Tous ni les autres serveurs",
      "Twitter <span>2</span>" in hv and "Tous <span>" not in hv and "Instagram <span>" not in hv
      and "Threads <span>" not in hv)
check("lien Twitter : titre et marque TRUST TWITTER",
      "<h1>📊 VA TRUST TWITTER · clics et subs</h1>" in hv and '<div class="marque">TRUST · Twitter</div>' in hv
      and "<title>VA TRUST TWITTER · clics et subs</title>" in hv)
check("lien Twitter : ni les non-lus ni les notes Threads des autres serveurs",
      "Threads VA 142" not in hv and "Instagram VA 109" not in hv and "perte affichés sont des maximums" not in hv)
check("lien Twitter : la clé Twitter gardée dans les liens", hv.count(f"k={k_tw}") >= 10 and f"k={k}&" not in hv)
hth = st.page_html(lot, None, cle_=k_th, s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR, verrou="th")
check("lien Threads : ses VA et ses non-lus",
      "delta" in hth and "alpha" not in hth and "Threads VA 142" in hth)
hve = st.page_html(None, {"gens": lot["gens"], "lignes": {f"{TW}:1": {}}, "pannes": {}, "debut": 0}, cle_=k_ig,
                   s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR, verrou="ig")
check("lien Instagram, lecture en cours : le bandeau ne compte que ses VA (0 / 2)",
      "Lecture en cours : 0 / 2" in hve, re.findall(r"Lecture en cours : [^.]*", hve))
check("pages Twitter et Instagram : le mot Threads n'y paraît nulle part",
      "Threads" not in hv and "Threads" not in hve, [m.start() for m in re.finditer("Threads", hv)][:5])
check("page Threads : rien des autres serveurs", "Twitter" not in hth and "Instagram" not in hth)
# lecture arrêtée (source muette) : le nombre du texte compte les trois serveurs
_arret = ("Lecture arrêtée après 3 VA de plus de 60 s chacun (MyPuls, Infloww ou GetMySocial ne répond "
          "plus) : 6 VA pas lus")
_lot_arr = dict(lot, remarques=[_arret], incomplet=True,
                pannes={f"{IG}:4": "pas lu : une source ne répond plus", f"{TH}:6": "pas lu : une source ne répond plus"})
hva = st.page_html(_lot_arr, None, cle_=k_tw, s="tw", du="", au="", tri="subs", sens="desc", jour=JOUR,
                   verrou="tw", essai_apres=__import__("time").time() + 300, echec=_arret)
check("lien Twitter, lecture arrêtée : ni le total des trois serveurs ni leurs non-lus",
      "6 VA pas lus" not in hva and "Lecture interrompue" in hva and "Instagram VA" not in hva
      and "Threads VA" not in hva, re.findall(r'class="encours">[^<]*', hva))
hta = st.page_html(_lot_arr, None, cle_=k_th, s="th", du="", au="", tri="subs", sens="desc", jour=JOUR,
                   verrou="th", essai_apres=__import__("time").time() + 300, echec=_arret)
check("lien Threads, lecture arrêtée : ses non-lus nommés au pied",
      "Non lus : Threads VA 141" in hta and "6 VA pas lus" not in hta)
hpa = st.page_html(_lot_arr, None, cle_=k, s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR,
                   essai_apres=__import__("time").time() + 300, echec=_arret)
check("page entière, lecture arrêtée : le texte d'origine (inchangé)", hpa.count("6 VA pas lus") == 2)
_vrai_jour = pod._aujourdhui
pod._aujourdhui = lambda: (_ for _ in ()).throw(RuntimeError("panne"))
_c, herr = st.page({}, cle_=k_ig, verrou="ig")
_c2, herr2 = st.page({}, cle_=k_ig, verrou="zz")
pod._aujourdhui = _vrai_jour
check("page d'erreur d'un lien Instagram : marque TRUST · Instagram ; verrou inconnu : ne lève pas",
      '<div class="marque">TRUST · Instagram</div>' in herr and "Lecture impossible" in herr2
      and '<div class="marque">TRUST · Twitter · Instagram · Threads</div>' in herr2)
_vrai_lien = st.lien
st.lien = lambda code="": (_ for _ in ()).throw(OSError("lecture seule")) if code == "ig" else _vrai_lien(code)
_lm = st.liens_managers()
st.lien = _vrai_lien
check("une clé non écrite n'emporte pas les autres liens",
      len(_lm) == 4 and _lm[0][1] == st.lien() and "non écrite" in _lm[2][1] and _lm[3][1] == st.lien("th"), _lm)
ha2 = st.page_html(lot, None, cle_="", s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR,
                   lien_mgr=st.liens_managers())
check("admin : les quatre liens à donner, chacun nommé",
      "Liens à donner aux managers" in ha2 and all(u in ha2 for _l, u in st.liens_managers())
      and "TRUST INSTAGRAM seul" in ha2)

print("5. La lecture en fond")
st._LOTS.clear()
APPELS.clear()
code, h1 = st.page({"du": "2026-10-16", "au": "2026-10-31"}, cle_=k)
check("la page répond tout de suite (200)", code == 200)
if st._FIL:
    st._FIL.join(10)
code, h2 = st.page({"du": "2026-10-16", "au": "2026-10-31"}, cle_=k)
check("puis complète, sans rechargement, chaque VA lu une fois",
      code == 200 and "alpha" in h2 and 'http-equiv="refresh"' not in h2 and len(APPELS) == 6, len(APPELS))
st.page({"du": "2026-10-16", "au": "2026-10-31"}, cle_=k)
check("relue dans les 10 min : aucun nouvel appel", len(APPELS) == 6, len(APPELS))
_max = st.PERIODES_JOUR_MAX
st.PERIODES_JOUR_MAX = 0
st._LECTURES.clear()
cq, hq = st.page({"du": "2026-09-01", "au": "2026-09-02"}, cle_=k)
cr, _hr = st.page({}, cle_=k)
st.PERIODES_JOUR_MAX = _max
if st._FIL:
    st._FIL.join(10)
check("quota de périodes à la main : 429, les raccourcis marchent encore", cq == 429 and cr == 200, (cq, cr))


print("5b. Relecture du 07/11 : file, quota, coût, sources muettes")
import threading, time as _time   # noqa: E402,E401
BLOQUE = threading.Event()
_vrai_chiffres = sv.chiffres


def _chiffres_bloque(g, u, du="", au=""):
    if du == "2026-08-01":
        BLOQUE.wait(20)
    return _vrai_chiffres(g, u, du, au)


sv.chiffres = _chiffres_bloque
st._LOTS.clear(); st._FILE.clear(); st._LECTURES.clear(); st._VUS.clear(); APPELS.clear()
BLOQUE.clear()
st.page({"du": "2026-08-01", "au": "2026-08-02"}, cle_=k)           # occupe le fil
codes = [st.page({"du": "2026-08-03", "au": "2026-08-04"}, cle_=k) for _i in range(35)]
check("une période en file rechargée 35 fois : toujours 200, comptée UNE fois",
      all(c_ == 200 for c_, _h in codes) and st._LECTURES.get(JOUR.isoformat()) == 2,
      (sorted({c_ for c_, _h in codes}), st._LECTURES))
check("… et sa page dit « Lecture en attente » et se recharge",
      "Lecture en attente" in codes[-1][1] and 'http-equiv="refresh"' in codes[-1][1])
# une période lue il y a une heure, remise en file derrière la lecture bloquée
st._LOTS[("2026-07-01", "2026-07-02")] = {"fait": dict(lot, fin=_time.time() - 3600), "encours": None}
cs, hs = st.page({"du": "2026-07-01", "au": "2026-07-02"}, cle_=k)
check("lecture périmée remise en file : bandeau « Mise à jour en attente » et rechargement",
      "Mise à jour en attente" in hs and 'http-equiv="refresh"' in hs and ("2026-07-01", "2026-07-02") in st._FILE)
# plus personne ne regarde 08/03 -> 08/04 : sortie de la file sans être lue
st._VUS[("2026-08-03", "2026-08-04")] = _time.time() - 3600
st._VUS[("2026-07-01", "2026-07-02")] = _time.time() - 3600
BLOQUE.set()
if st._FIL:
    st._FIL.join(20)
check("une période que plus personne ne regarde n'est pas lue",
      not any(a[2] in ("2026-08-03", "2026-07-01") for a in APPELS) and not st._FILE,
      sorted({a[2] for a in APPELS}))
check("la lecture qui occupait le fil, elle, va au bout",
      (st._LOTS.get(("2026-08-01", "2026-08-02")) or {}).get("fait") is not None)
sv.chiffres = _vrai_chiffres

# deux requêtes pendant personnes() : la période n'est lue qu'une fois
_vraies_personnes = st.personnes


def _personnes_lentes():
    _time.sleep(0.3)
    return _vraies_personnes()


st.personnes = _personnes_lentes
st._LOTS.clear(); st._FILE.clear(); st._VUS.clear(); APPELS.clear()
st.page({}, cle_=k)
_time.sleep(0.1)
st.page({}, cle_=k)
if st._FIL:
    st._FIL.join(20)
st.personnes = _vraies_personnes
check("une 2e requête pendant la lecture ne la relance pas (6 VA lus, pas 12)", len(APPELS) == 6, len(APPELS))

# Threads payé aux clics sans un sub
X = [st._ligne({"gid": TH, "code": "th", "plateforme": "Threads", "numero": 150, "pseudo": "zero"},
               {"subs": 0, "gagne": 130.0, "par_sub": None, "us": 2000, "glob": 2600}),
     st._ligne({"gid": TH, "code": "th", "plateforme": "Threads", "numero": 151, "pseudo": "vingt"},
               {"subs": 20, "gagne": 60.0, "par_sub": 10.0, "us": 1500, "glob": 1800}),
     st._ligne({"gid": TH, "code": "th", "plateforme": "Threads", "numero": 152, "pseudo": "muet"}, None)]
o_cd = [x["numero"] for x in st.trier(X, "cout", "desc")]
o_ma = [x["numero"] for x in st.trier(X, "marge", "asc")]
o_ca = [x["numero"] for x in st.trier(X, "cout", "asc")]
check("payé sans sub : EN TÊTE de « coût le plus haut » et de « moins rentables »",
      o_cd == [150, 151, 152] and o_ma == [150, 151, 152], (o_cd, o_ma))
check("payé sans sub : jamais mêlé aux illisibles (coût le plus bas : avant-dernier)", o_ca == [151, 150, 152], o_ca)
tx = st.totaux(X)
check("total : la paie du VA à 0 sub compte (190 $ / 20 subs = 9,50 $), marge sur les mêmes VA",
      abs(tx["cout"] - 9.5) < 1e-9 and abs(tx["marge"] - (200 - 190) / 20) < 1e-9, tx)
hx = st.page_html({"gens": [{"gid": TH, "uid": "9", "code": "th", "plateforme": "Threads", "numero": 150,
                             "pseudo": "zero"}],
                   "lignes": {f"{TH}:9": {"subs": 0, "gagne": 130.0, "par_sub": None, "us": 2000, "glob": 2600}},
                   "pannes": {}, "fin": 1.0}, None, cle_=k, s="tous", du="", au="", tri="cout", sens="desc",
                  jour=JOUR)
check("payé sans sub : écrit « payé, 0 sub », pas « — » (sa ligne et le Total)", hx.count("payé, 0 sub</td>") == 4)
check("Total : « payé, 0 sub » seulement quand le groupe n'a aucun sub",
      st.totaux([X[0]])["paye_sans_sub"] and not tx["paye_sans_sub"])
# LTV, coût, marge du Total sur le même groupe : un VA MYM (LTV —) n'y entre pas, et c'est dit
Y = [st._ligne({"gid": TW, "code": "tw", "plateforme": "Twitter", "numero": 20, "pseudo": "mym"},
               {"subs": 100, "gagne": 120.0, "par_sub": None}),
     st._ligne({"gid": TW, "code": "tw", "plateforme": "Twitter", "numero": 21, "pseudo": "of"},
               {"subs": 10, "gagne": 7.0, "par_sub": 1.0})]
ty = st.totaux(Y)
check("Total : marge = LTV − coût, sur les mêmes VA", abs(ty["ltv"] - 1.0) < 1e-9 and abs(ty["cout"] - 0.7) < 1e-9
      and abs(ty["marge"] - 0.3) < 1e-9 and ty["n_groupe"] == 1 and ty["subs"] == 110 and ty["gagne"] == 127, ty)
hy = st.page_html({"gens": [{"gid": TW, "uid": str(n), "code": "tw", "plateforme": "Twitter", "numero": n,
                             "pseudo": "p"} for n in (20, 21)],
                   "lignes": {f"{TW}:20": {"subs": 100, "gagne": 120.0, "par_sub": None},
                              f"{TW}:21": {"subs": 10, "gagne": 7.0, "par_sub": 1.0}},
                   "pannes": {}, "fin": 1.0}, None, cle_=k, s="tous", du="", au="", tri="subs", sens="desc", jour=JOUR)
check("Total : le groupe réduit est dit (« LTV, coût, marge : 1 VA »)", "LTV, coût, marge : 1 VA" in hy)

# trois VA lents d'affilée : la lecture s'arrête et le dit
_lent = st.LENT_S
st.LENT_S = 0.01


def _chiffres_lents(g, u, du="", au=""):
    _time.sleep(0.03)
    return _vrai_chiffres(g, u, du, au)


sv.chiffres = _chiffres_lents
lot_l = st._calculer("2026-06-01", "2026-06-02")
sv.chiffres = _vrai_chiffres
st.LENT_S = _lent
check("3 VA lents d'affilée (sans lecture d'avant) : arrêt, les 3 autres « pas lus », remarque au pied",
      len(lot_l["lignes"]) + len([v for v in lot_l["pannes"].values() if v != "pas de fiche"]) == 6
      and sum(1 for v in lot_l["pannes"].values() if v.startswith("pas lu")) == 3
      and any("Lecture arrêtée" in r for r in lot_l["remarques"]), (lot_l["pannes"], lot_l["remarques"]))


# arrêt « source muette » quand une lecture complète existe : elle reste, un essai suit
P_M = ("2026-05-01", "2026-05-02")
complet = dict(lot, fin=_time.time() - 700)
st._LOTS[P_M] = {"fait": complet, "encours": None}
st.LENT_S = 0.01
sv.chiffres = _chiffres_lents
st._calculer(*P_M)
sv.chiffres = _vrai_chiffres
st.LENT_S = _lent
e_m = st._LOTS[P_M]
check("source muette : la lecture complète d'avant reste affichée, un essai est daté",
      e_m["fait"] is complet and e_m.get("essai_apres", 0) > _time.time() and "Lecture arrêtée" in e_m.get("echec", ""),
      {k_: v_ for k_, v_ in e_m.items() if k_ != "fait"})
APPELS.clear(); st._FILE.clear()
cm, hm = st.page({"du": P_M[0], "au": P_M[1]}, cle_=k)
check("… pas de relance avant l'heure de l'essai ; bandeau et rechargement à cette heure-là",
      not st._FILE and not APPELS and "Nouvel essai à" in hm and "dernière lecture complète" in hm
      and re.search(r'http-equiv="refresh" content="(29\d|300)"', hm), (st._FILE, hm[:400]))
e_m["essai_apres"] = _time.time() - 1
st.page({"du": P_M[0], "au": P_M[1]}, cle_=k)
if st._FIL:
    st._FIL.join(20)
check("… l'heure passée, la période est relue et l'essai effacé",
      (st._LOTS[P_M]["fait"] is not complet) and "essai_apres" not in st._LOTS[P_M] and len(APPELS) == 6, len(APPELS))

# une lecture commencée va au bout même si plus personne ne regarde
P_C = ("2026-04-01", "2026-04-02")
st._VUS[P_C] = _time.time() - 3600
APPELS.clear()
st._calculer(*P_C)
check("une lecture commencée va au bout, même onglet fermé", len(APPELS) == 6
      and (st._LOTS[P_C]["fait"] or {}).get("lignes"), len(APPELS))

# quota : une période sortie de la file sans être lue ne se recompte pas au retour
st._LECTURES.clear(); st._COMPTEES.clear(); st._LOTS.clear(); st._FILE.clear(); st._VUS.clear()
st._compter_periode("2026-03-01", "2026-03-02", JOUR)
st._compter_periode("2026-03-01", "2026-03-02", JOUR)
check("quota : une période comptée une fois par jour, même revenue après sa sortie de file",
      st._LECTURES.get(JOUR.isoformat()) == 1, st._LECTURES)

# la liste d'un espace GetMySocial : une fois par lot, toujours relue hors lot
import gms                       # noqa: E402
_vraie_liste = gms.list_links_team
LISTES = []


def _fausse_liste(equipe, force_refresh=False):
    LISTES.append((equipe, force_refresh))
    return {"ok": True, "links": [{"id": "lnk_1"}]} if equipe != "tm_vide" else {"ok": True, "links": []}


gms.list_links_team = _fausse_liste
try:
    pod._liste_equipe("tm_a"); pod._liste_equipe("tm_a")
    hors = len(LISTES)
    LISTES.clear()
    with pod.listes_du_lot():
        for _i in range(5):
            pod._liste_equipe("tm_a"); pod._liste_equipe("tm_b"); pod._liste_equipe("tm_vide")
    dans = list(LISTES)
    LISTES.clear()
    pod._liste_equipe("tm_a")
    apres = len(LISTES)
finally:
    gms.list_links_team = _vraie_liste
check("hors lot : chaque appel relit l'espace (force_refresh), comme avant", hors == 2 and apres == 1, (hors, apres))
check("dans un lot : une lecture par espace ; une réponse vide n'est pas gardée",
      dans.count(("tm_a", True)) == 1 and dans.count(("tm_b", True)) == 1 and dans.count(("tm_vide", True)) == 5,
      dans)


print("6. La route")
import web_upload as wu         # noqa: E402
app = wu.create_app()
app.config["TESTING"] = True
c = app.test_client()
r = c.get("/trust/liens")
check("sans compte ni clé : renvoi à l'accueil", r.status_code in (301, 302) and r.headers.get("Location", "").endswith("/"),
      r.status_code)
r = c.get("/trust/liens?k=" + "z" * 32)
check("clé fausse : 403", r.status_code == 403, r.status_code)
r = c.get(f"/trust/liens?k={k}")
corps = r.get_data(as_text=True)
check("bonne clé : la page, sans le lien des managers", r.status_code == 200 and "VA TRUST" in corps
      and "Lien à donner" not in corps, r.status_code)
check("en-têtes : no-store, noindex, no-referrer",
      "no-store" in r.headers.get("Cache-Control", "") and "noindex" in r.headers.get("X-Robots-Tag", "")
      and r.headers.get("Referrer-Policy") == "no-referrer", dict(r.headers))
# 08/11 : le lien des managers est sur trust-ofm.com ; sans la garde de
# domaines qui laisse passer /trust/liens, il ouvrait la page neutre.
r = c.get(f"/trust/liens?k={k}", headers={"Host": "trust-ofm.com"})
check("trust-ofm.com, bonne clé : la page", r.status_code == 200 and "VA TRUST" in r.get_data(as_text=True),
      r.status_code)
r = c.get("/trust/liens?k=" + "z" * 32, headers={"Host": "trust-ofm.com"})
check("trust-ofm.com, clé fausse : 403", r.status_code == 403, r.status_code)
r = c.get(f"/trust/liens?k={k_tw}&s=th", headers={"Host": "trust-ofm.com"})
b = r.get_data(as_text=True)
check("clé Twitter avec ?s=th : la page Twitter seule",
      r.status_code == 200 and "VA TRUST TWITTER" in b and "Threads <span>" not in b
      and "Tous <span>" not in b and "Lien à donner" not in b and "Liens à donner" not in b, r.status_code)
r = c.get(f"/trust/liens?k={k_ig}", headers={"Host": "trust-ofm.com"})
check("clé Instagram : la page Instagram seule",
      r.status_code == 200 and "VA TRUST INSTAGRAM" in r.get_data(as_text=True), r.status_code)
r = c.get("/trust/liens", headers={"Host": "trust-ofm.com"})
r2 = c.get("/", headers={"Host": "trust-ofm.com"})
check("trust-ofm.com, sans clé : renvoi vers la page neutre, rien du dashboard",
      r.status_code in (301, 302) and r2.status_code == 404 and "Page introuvable" in r2.get_data(as_text=True),
      (r.status_code, r2.status_code))
with c.session_transaction() as s:
    s["auth"] = True
    s["username"] = "admin"
    s["role"] = "owner"
    s["legacy_owner"] = True
r = c.get("/trust/liens?s=th")
ca = r.get_data(as_text=True)
check("admin connecté, sans clé : la page et les liens des managers",
      r.status_code == 200 and "Liens à donner aux managers" in ca and k in ca and k_tw in ca
      and k_ig in ca and k_th in ca, r.status_code)
if st._FIL:
    st._FIL.join(10)

print("6 bis. La colonne « Adresse USDC » (17/11/2026)")
_kw = dict(cle_=k, s="tous", du="2026-11-01", au="2026-11-07", tri="subs", sens="desc", jour=JOUR)
_uids = [(p["gid"], p["uid"]) for p in lot["gens"]]
_adr = {f"{_uids[0][0]}:{_uids[0][1]}": {"adresse": SOL, "reseau": "solana"},
        f"{_uids[1][0]}:{_uids[1][1]}": {"adresse": ETH, "reseau": "ethereum"}}
hq = st.page_html(lot, None, adresses=_adr, **_kw)
_cases = re.findall(r'<td class="adr">.*?</td>', hq, flags=re.S)
check("dernière colonne, triable comme les autres",
      re.findall(r"<th[^>]*>(?:<a[^>]*>)?([^<]*)", hq)[-1] == "Adresse USDC"
      and re.search(r'tri=adr&amp;sens=asc">Adresse USDC</a></th></tr>', hq), re.findall(r"<th[^>]*>(?:<a[^>]*>)?([^<]*)", hq))
check("chaque VA a sa case : le QR de SON adresse, ou « à renseigner » (aucun écarté)",
      len(_cases) == len(lot["gens"]) and sum(1 for x in _cases if "<svg" in x) == 2
      and sum(1 for x in _cases if "à renseigner" in x) == len(lot["gens"]) - 2, [x[:60] for x in _cases])
check("le QR est celui de l'adresse entière, avec l'adresse courte et le réseau",
      any(qr_code.svg(SOL) in x and adr_ok(x, "7xKX…gAsU", "Solana") and f'data-a="{SOL}"' in x for x in _cases)
      and any(qr_code.svg(ETH) in x and adr_ok(x, "0x52…9EE7", "Ethereum") for x in _cases))
check("Total : le nombre de VA qui ne peuvent pas encore être payés",
      f'<span class="manque">{len(lot["gens"]) - 2} à renseigner</span></td></tr>' in hq.split('<tr class="total">')[1])
htr = st.page_html(lot, None, adresses=_adr, **dict(_kw, tri="adr", sens="asc"))
_ordre = ["svg" if "<svg" in x else "manque" for x in re.findall(r'<td class="adr">.*?</td>', htr, flags=re.S)]
check("tri « Adresse USDC » croissant : les « à renseigner » d'abord",
      _ordre == ["manque"] * (len(lot["gens"]) - 2) + ["svg"] * 2, _ordre)
htw = st.page_html(lot, None, adresses=_adr, **dict(_kw, cle_=k_tw, s="tw"), verrou="tw")
check("lien d'un seul serveur : seules les adresses de ses VA",
      len(re.findall(r'<td class="adr">', htw)) == sum(1 for g, _u in _uids if g == TW)
      and all(a["adresse"] not in htw for kk, a in _adr.items() if not kk.startswith(TW + ":")))
hno = st.page_html(lot, None, adresses=None, **_kw)
check("adresses illisibles : « — » partout, dit au pied, jamais « à renseigner »",
      hno.count('<td class="adr">—</td>') == len(lot["gens"]) and "à renseigner" not in hno
      and "Adresses USDC illisibles" in hno.split("</table></div>", 1)[1])
check("tout lisible : rien de plus au pied", "Adresses USDC" not in hq.split("</table></div>", 1)[1])
check("un seul script, celui du QR en grand ; lecture seule (un formulaire, en GET)",
      hq.lower().count("<script") == 1 and sv.SCRIPT_ADRESSE in hq and hq.count("<form") == 1
      and 'method="get"' in hq)
check("sans `adresses` : lues dans le fichier (ici vide : tout « à renseigner »)",
      st.page_html(lot, None, **_kw).count("à renseigner</span></td>") == len(lot["gens"]) + 1)
suivi_va.poser_adresse(_uids[0][0], _uids[0][1], SOL)
check("... et une adresse donnée dans Discord y paraît au prochain affichage",
      qr_code.svg(SOL) in st.page_html(lot, None, **_kw))
check("une ligne sans adresse lisible trie en bas, quel que soit le sens",
      [x["adr"] for x in st.trier([st._ligne(lot["gens"][0], None, {}), st._ligne(lot["gens"][1], None, None),
                                   st._ligne(lot["gens"][2], None, {"adresse": SOL})], "adr", "desc")] == [1, 0, None])

print("5c. Lectures gardées sur disque (19/12/2026 : « ça prend trop de temps pour charger ça »)")
import json as _json   # noqa: E402
_chiffres_fin = sv.chiffres
sv.chiffres = _chiffres


def _redemarrage():
    """Le bot redémarre : plus rien en mémoire, le disque est relu au premier besoin."""
    st._LOTS.clear(); st._FILE.clear(); st._VUS.clear(); st._LECTURES.clear(); st._COMPTEES.clear()
    st._LOTS_RELUS = False
    APPELS.clear()


def _disque():
    return _json.loads(st.LOTS_FICHIER.read_text(encoding="utf-8"))


_redemarrage()
if st.LOTS_FICHIER.exists():
    st.LOTS_FICHIER.unlink()
P_D = ("2026-10-01", "2026-10-15")          # une période choisie à la main
K_D = "|".join(P_D)
st._calculer(*P_D)
check("une lecture finie est écrite sur disque, fichier 0600",
      st.LOTS_FICHIER.exists() and stat.S_IMODE(st.LOTS_FICHIER.stat().st_mode) == 0o600
      and len(_disque()["lots"][K_D]["lignes"]) == 4, st.LOTS_FICHIER)
_redemarrage()
ck, hk = st.page({"du": P_D[0], "au": P_D[1]}, cle_=k)
check("redémarrage, lecture de moins de 10 min : montrée tout de suite, rien relu, rien compté au quota",
      ck == 200 and "alpha" in hk and hk.count('<tr class="vide"') == 2 and 'http-equiv="refresh"' not in hk
      and not APPELS and not st._LECTURES, (len(APPELS), st._LECTURES))
# la même, lue il y a deux heures : montrée tout de suite, relue derrière
_d = _disque()
_d["lots"][K_D]["fin"] = _time.time() - 7200
st.LOTS_FICHIER.write_text(_json.dumps(_d), encoding="utf-8")
BLOQUE_D = threading.Event()


def _chiffres_bloque_d(g, u, du="", au=""):
    if du in (P_D[0], "2026-11-01"):
        BLOQUE_D.wait(20)
    return _chiffres(g, u, du, au)


sv.chiffres = _chiffres_bloque_d
_redemarrage()
ck, hk = st.page({"du": P_D[0], "au": P_D[1]}, cle_=k)
check("redémarrage, lecture de deux heures : ses chiffres tout de suite, le bandeau la date, la page se recharge",
      "alpha" in hk and hk.count('<tr class="vide"') == 2 and 'http-equiv="refresh"' in hk
      and re.search(r"La page montre la lecture de \d\d:\d\d et se met à jour seule", hk)
      and "lecture précédente" not in hk, re.findall(r'class="encours">[^<]*', hk))
BLOQUE_D.set()
if st._FIL:
    st._FIL.join(20)
ck, hk = st.page({"du": P_D[0], "au": P_D[1]}, cle_=k)
check("… puis la relecture la remplace, sur la page comme sur le disque",
      'http-equiv="refresh"' not in hk and "encours" not in hk.split("</style>", 1)[1] and len(APPELS) == 6
      and _time.time() - _disque()["lots"][K_D]["fin"] < 60, len(APPELS))
# ce qui ne doit pas revenir du disque
st._LOTS[("2026-09-01", "2026-09-15")] = {"fait": dict(lot, fin=_time.time(), incomplet=True), "encours": None}
st._garder_lots()
check("une lecture arrêtée (source muette) n'est pas gardée sur disque",
      "2026-09-01|2026-09-15" not in _disque()["lots"] and K_D in _disque()["lots"])
_d = _disque()
_d["lots"]["2026-08-01|2026-08-15"] = dict(_d["lots"][K_D], fin=_time.time() - 8 * 86400)
_d["lots"]["sans barre"] = dict(_d["lots"][K_D])
_d["lots"]["2026-07-01|2026-07-15"] = "pas un lot"
st.LOTS_FICHIER.write_text(_json.dumps(_d), encoding="utf-8")
_redemarrage()
st._charger_lots()
check("du disque : la lecture de 8 jours et les entrées illisibles sont écartées, la bonne reprise",
      sorted(st._LOTS) == [P_D], sorted(st._LOTS))
st.LOTS_FICHIER.write_text("{ pas du json", encoding="utf-8")
_redemarrage()
BLOQUE_D.set()
ck, hk = st.page({"du": P_D[0], "au": P_D[1]}, cle_=k)
if st._FIL:
    st._FIL.join(20)
check("fichier abîmé : la page lit comme avant, et le réécrit entier",
      ck == 200 and len(APPELS) == 6 and K_D in _disque()["lots"], (ck, len(APPELS)))

# la période d'hier, en attendant (JOUR = 07/11 : « Cette quinzaine » = 01/11 → 07/11)
_redemarrage()
st._LOTS_RELUS = True
st._LOTS[("2026-11-01", "2026-11-06")] = {"fait": dict(lot, fin=_time.time() - 20 * 3600), "encours": None}
BLOQUE_D.clear()
cv, hv = st.page({}, cle_=k)
check("première ouverture du jour : les chiffres d'hier tout de suite, la période montrée est dite",
      cv == 200 and "alpha" in hv and hv.count('<tr class="vide"') == 2 and 'http-equiv="refresh"' in hv
      and "En attendant, la page montre les chiffres du 01/11 au 06/11 et se met à jour seule" in hv
      and "Cette quinzaine (du 01/11 au 07/11)" in hv, re.findall(r'class="encours">[^<]*', hv))
BLOQUE_D.set()
if st._FIL:
    st._FIL.join(20)
cv, hv = st.page({}, cle_=k)
check("… puis la vraie période, sans bandeau ni rechargement",
      "En attendant" not in hv and 'http-equiv="refresh"' not in hv and "alpha" in hv)
sv.chiffres = _chiffres
_lv = dict(lot, fin=_time.time())
st._LOTS[("2026-10-08", "2026-11-06")] = {"fait": _lv, "encours": None}
st._LOTS[("2026-11-06", "2026-11-06")] = {"fait": _lv, "encours": None}
check("fenêtre glissante (30 derniers jours) : celle d'hier, décalée d'un jour",
      (st.lecture_voisine("2026-10-09", "2026-11-07", JOUR) or ())[:2] == ("2026-10-08", "2026-11-06"))
check("jamais pour « depuis toujours », un seul jour, ou une période qui ne finit pas aujourd'hui",
      st.lecture_voisine("", "", JOUR) is None and st.lecture_voisine("2026-11-07", "2026-11-07", JOUR) is None
      and st.lecture_voisine("2026-10-09", "2026-11-06", JOUR) is None)
st._LOTS[("2026-10-08", "2026-11-06")]["fait"] = dict(_lv, incomplet=True)
check("une lecture d'hier arrêtée en route n'est pas montrée",
      st.lecture_voisine("2026-10-09", "2026-11-07", JOUR) is None)

# les listes MyPuls du lot (podium_discord.mypuls_du_lot)
_LUES = []


def _faux_mypuls(du, au, forcer=False):
    _LUES.append((du, au))
    if du == "panne":
        return None, "MyPuls muet"
    if du != "infloww-muet":
        pod._RETIREES_LUES[(du, au)] = (_time.time(), {})      # _retirees a gardé la sienne
    return {"lia/c1": {"subs": 1}}, ""


_vrai_sans_lot, pod._lire_mypuls_sans_lot = pod._lire_mypuls_sans_lot, _faux_mypuls
_garde = {}
with pod.mypuls_du_lot(_garde, 600):
    _r = [pod._lire_mypuls("2026-11-01", "2026-11-07") for _i in range(5)]
    check("dans un lot : la même liste MyPuls n'est lue qu'une fois",
          len(_LUES) == 1 and all(x == ({"lia/c1": {"subs": 1}}, "") for x in _r), _LUES)
    pod._lire_mypuls("2026-11-01", "2026-11-07", forcer=True)
    check("… sauf lecture forcée", len(_LUES) == 2)
    _LUES.clear()
    [pod._lire_mypuls("panne", "x") for _i in range(2)]
    [pod._lire_mypuls("infloww-muet", "x") for _i in range(2)]
    check("une panne, ou une liste rendue pendant qu'Infloww est muet, n'est jamais gardée", len(_LUES) == 4, _LUES)
_LUES.clear()
with pod.mypuls_du_lot(_garde, 600):
    pod._lire_mypuls("2026-11-01", "2026-11-07")
check("la garde tient d'un lot à l'autre", not _LUES, _LUES)
with pod.mypuls_du_lot(_garde, 0):
    pod._lire_mypuls("2026-11-01", "2026-11-07")
check("… mais pas au-delà de sa durée", len(_LUES) == 1, _LUES)
_LUES.clear()
[pod._lire_mypuls("2026-11-01", "2026-11-07") for _i in range(3)]
check("hors d'un lot : rien ne change, chaque appel va à la lecture habituelle", len(_LUES) == 3, _LUES)


def _chiffres_mypuls(g, u, du="", au=""):
    pod._lire_mypuls("2026-11-07", "2026-11-07")
    return _chiffres(g, u, du, au)


sv.chiffres = _chiffres_mypuls
_LUES.clear(); st._MP_GARDE.clear()
st._calculer("2026-06-10", "2026-06-11")
check("la lecture de la page passe par cette garde : une liste pour six VA", len(_LUES) == 1, _LUES)
pod._lire_mypuls_sans_lot = _vrai_sans_lot
for _k in [x for x in pod._RETIREES_LUES if x[0] in ("2026-11-01", "2026-11-07")]:
    pod._RETIREES_LUES.pop(_k, None)
sv.chiffres = _chiffres_fin

print("5d. Très, très court (19/12/2026) : subs d'abord, clics à plusieurs, lecture d'avance")
_chiffres_fin_d = sv.chiffres
PASSES, ENSEMBLE = [], {"n": 0, "max": 0}
_v_ens = threading.Lock()
BLOQUE_C = threading.Event()
BLOQUE_C.set()


def _chiffres_2p(g, u, du="", au="", sans_clics=False):
    """Le bouchon à deux passes : la première rend tout sauf les clics."""
    PASSES.append((u, bool(sans_clics)))
    if sans_clics:
        if u in ("5", "7"):
            raise LookupError("pas de fiche")
        d = dict(CH[u], us=None, glob=None, sans_clics=True)
        d.update(numero=FICHES[f"{g}:{u}"]["numero"], pseudo=FICHES[f"{g}:{u}"]["pseudo"], gid=g, du=du, au=au)
        return d
    with _v_ens:
        ENSEMBLE["n"] += 1
        ENSEMBLE["max"] = max(ENSEMBLE["max"], ENSEMBLE["n"])
    try:
        BLOQUE_C.wait(20)
        _time.sleep(0.15)
        return _chiffres(g, u, du, au)
    finally:
        with _v_ens:
            ENSEMBLE["n"] -= 1


def _a_zero():
    st._LOTS.clear(); st._FILE.clear(); st._VUS.clear(); st._LECTURES.clear(); st._COMPTEES.clear()
    st._PRELUES.clear(); st._SEUL_JUSQUA = 0.0
    APPELS.clear(); PASSES.clear(); ENSEMBLE.update(n=0, max=0)


sv.chiffres = _chiffres_2p
_a_zero()
P_2 = ("2026-05-01", "2026-05-15")
BLOQUE_C.clear()
st.page({"du": P_2[0], "au": P_2[1]}, cle_=k)
for _i in range(100):                       # la première passe finit, les clics attendent
    if sum(1 for _u, sc in PASSES if not sc) >= 1:
        break
    _time.sleep(0.05)
c2, h2p = st.page({"du": P_2[0], "au": P_2[1]}, cle_=k)
_l_alpha = re.search(r'<tr><td class="rang">\d+</td><td class="nom">@alpha.*?</tr>', h2p, flags=re.S)
check("période jamais lue : les subs de tous d'abord, triés, les clics en « — »",
      _l_alpha and '<td class="subs">100</td>' in _l_alpha.group(0) and "<td>—</td><td>—</td>" in _l_alpha.group(0)
      and h2p.index("@alpha") < h2p.index("@gamma") < h2p.index("@delta"), (_l_alpha.group(0) if _l_alpha else h2p[-600:]))
check("… le bandeau le dit, compte les VA lus EN ENTIER (0 / 6) et la page se recharge",
      "Subs et montants affichés, clics en cours : 0 / 6 VA. La page se complète seule." in h2p
      and 'http-equiv="refresh"' in h2p, re.findall(r'class="encours">[^<]*', h2p))
check("… la première passe a lu chaque VA une fois, sans les clics, avant toute lecture complète",
      sorted(u for u, sc in PASSES if sc) == ["1", "2", "4", "5", "6", "7"]
      and [sc for _u, sc in PASSES[:6]] == [True] * 6, PASSES)
BLOQUE_C.set()
if st._FIL:
    st._FIL.join(20)
c2, h2f = st.page({"du": P_2[0], "au": P_2[1]}, cle_=k)
_lot2 = st._LOTS[P_2]["fait"]
check("puis chaque VA lu en entier, une fois : clics là, plus aucune ligne « sans_clics », les 2 pannes dites",
      sorted(u for u, sc in PASSES if not sc) == ["1", "2", "4", "5", "6", "7"]
      and not any(v.get("sans_clics") for v in _lot2["lignes"].values()) and len(_lot2["lignes"]) == 4
      and sorted(_lot2["pannes"]) == [f"{IG}:5", f"{TH}:7"] and "encours" not in h2f.split("</style>", 1)[1]
      and 'http-equiv="refresh"' not in h2f, (PASSES, sorted(_lot2["pannes"])))
check("… le premier VA de chaque serveur seul, les autres à plusieurs à la fois (jamais plus de 3)",
      [u for u, sc in PASSES if not sc][:3] == ["1", "4", "6"] and 2 <= ENSEMBLE["max"] <= st.CLICS_A_LA_FOIS,
      ([u for u, sc in PASSES if not sc], ENSEMBLE))
PASSES.clear()
st._LOTS[P_2]["fait"]["fin"] = _time.time() - 3600
st._calculer(*P_2)
check("une lecture précédente à montrer : pas de première passe, la relecture va droit aux clics",
      not any(sc for _u, sc in PASSES) and len(PASSES) == 6, PASSES)
_a_zero()
st._LOTS[("2026-11-01", "2026-11-06")] = {"fait": dict(lot, fin=_time.time() - 3600), "encours": None}
st._calculer("2026-11-01", "2026-11-07")
check("… pareil quand la page montre la période d'hier en attendant",
      not any(sc for _u, sc in PASSES) and len(PASSES) == 6, PASSES)

# GetMySocial refuse des appels pendant la lecture à plusieurs
_a_zero()
_refus_vrai = st._refus_gms
_trous = {"2": 1}


def _chiffres_refuse(g, u, du="", au="", sans_clics=False):
    d = _chiffres_2p(g, u, du, au, sans_clics)
    if not sans_clics and _trous.get(u):
        _trous[u] -= 1
        d = dict(d, us=None, glob=None)     # son appel est tombé : pas de clics
    return d


sv.chiffres = _chiffres_refuse
st._refus_gms = lambda depuis: 2
lot_r = st._calculer("2026-04-01", "2026-04-15")
check("un refus de GetMySocial : le VA resté sans clics est relu, seul, et les retrouve",
      [u for u, sc in PASSES if not sc].count("2") == 2 and lot_r["lignes"][f"{TW}:2"]["us"] == 100
      and sorted(u for u, sc in PASSES if not sc) == ["1", "2", "2", "4", "5", "6", "7"], PASSES)
check("… et les lots suivants repassent à un VA à la fois pendant une heure",
      3500 < st._SEUL_JUSQUA - _time.time() <= st.SEUL_S)
ENSEMBLE.update(n=0, max=0)
st._refus_gms = lambda depuis: 0
st._calculer("2026-04-16", "2026-04-30")
check("un VA à la fois : jamais deux lectures ensemble", ENSEMBLE["max"] == 1, ENSEMBLE)
st._SEUL_JUSQUA = 0.0
_fils_avant, st.CLICS_A_LA_FOIS = st.CLICS_A_LA_FOIS, 1
ENSEMBLE.update(n=0, max=0)
st._calculer("2026-03-01", "2026-03-15")
st.CLICS_A_LA_FOIS = _fils_avant
check("CLICS_A_LA_FOIS = 1 : retour à un seul fil", ENSEMBLE["max"] == 1, ENSEMBLE)
st._refus_gms = _refus_vrai
check("le compte des refus lit le journal d'appels de GetMySocial (429 seulement, depuis l'heure dite)",
      st._refus_gms(_time.time() + 60) == 0 and isinstance(st._refus_gms(0), int))

# les mémoires partagées par les fils d'un lot
_LUES2 = []


def _faux_mypuls_lent(du, au, forcer=False):
    _LUES2.append((du, au))
    _time.sleep(0.2)
    pod._RETIREES_LUES[(du, au)] = (_time.time(), {})
    return {"lia/c1": {"subs": 1}}, ""


_vrai_sans_lot2, pod._lire_mypuls_sans_lot = pod._lire_mypuls_sans_lot, _faux_mypuls_lent
_garde2, _verrou2, _rendus = {}, threading.Lock(), []


def _fil_mp():
    with pod.mypuls_du_lot(_garde2, 600, _verrou2):
        _rendus.append(pod._lire_mypuls("2026-01-01", "2026-01-15"))


_fils_mp = [threading.Thread(target=_fil_mp) for _i in range(3)]
[x.start() for x in _fils_mp]
[x.join(10) for x in _fils_mp]
check("trois fils, la même liste MyPuls absente : un seul la demande, les trois la reçoivent",
      len(_LUES2) == 1 and len(_rendus) == 3 and all(r == ({"lia/c1": {"subs": 1}}, "") for r in _rendus), _LUES2)
pod._lire_mypuls_sans_lot = _vrai_sans_lot2
pod._RETIREES_LUES.pop(("2026-01-01", "2026-01-15"), None)
_memo_l, _vu_l = {"x": 1}, []


def _fil_listes():
    with pod.listes_du_lot(_memo_l):
        _vu_l.append(pod._LISTES_DU_FIL.memo is _memo_l)
    _vu_l.append(getattr(pod._LISTES_DU_FIL, "memo", None) is None)


_tl = threading.Thread(target=_fil_listes); _tl.start(); _tl.join(10)
with pod.listes_du_lot():
    _seul = pod._LISTES_DU_FIL.memo
check("listes GetMySocial : le mémo donné est partagé par le fil, rendu à la sortie ; sans mémo, comme avant",
      _vu_l == [True, True] and _seul == {} and _seul is not _memo_l, _vu_l)

# la lecture d'avance
sv.chiffres = _chiffres_2p
_a_zero()
P_Q = ("2026-11-01", "2026-11-07")           # « Cette quinzaine » le 07/11
_lancees = st.prelire()
if st._FIL:
    st._FIL.join(20)
check("lecture d'avance : « Depuis toujours » et « Cette quinzaine » lues sans que personne n'ouvre la page",
      sorted(_lancees) == sorted([("", ""), P_Q]) and all((st._LOTS.get(x) or {}).get("fait") for x in (("", ""), P_Q))
      and not st._LECTURES, (_lancees, sorted(st._LOTS)))
PASSES.clear()
check("… encore fraîches : rien de relancé", st.prelire() == [] and not PASSES and not st._FILE)
st._LOTS[P_Q]["fait"]["fin"] = _time.time() - st.PRELECTURE_S - 5
_lancees = st.prelire()
if st._FIL:
    st._FIL.join(20)
check("… plus vieille que PRELECTURE_S : relue, et seulement elle",
      _lancees == [P_Q] and sorted({u for u, _sc in PASSES}) == ["1", "2", "4", "5", "6", "7"]
      and _time.time() - st._LOTS[P_Q]["fait"]["fin"] < 60, _lancees)
# une période d'avance n'est jamais sortie de la file faute de spectateur
st._VUS[P_Q] = _time.time() - 3600
check("… et elle ne sort pas de la file quand personne ne la regarde (une période à la main, si)",
      st._abandonnee(*P_Q) is False and st._abandonnee("", "") is False
      and (st._VUS.__setitem__(P_2, _time.time() - 3600) or st._abandonnee(*P_2)) is True)
_pre, st.PRELECTURE_S = st.PRELECTURE_S, 0
st._LOTS.clear()
check("PRELECTURE_S = 0 : coupée", st.prelire() == [] and not st._FILE and not st._LOTS)
st.PRELECTURE_S = _pre
import web_upload as _wu   # noqa: E402
check("le site arme la lecture d'avance, sur la machine propriétaire seulement (ici : non)",
      callable(getattr(_wu, "_start_stats_trust_daemon", None)) and os.environ.get("VA_MACHINE_PROD") != "1"
      and _wu._start_stats_trust_daemon() is False)
_a_zero()
sv.chiffres = _chiffres_fin_d

print("7. Isolation")
check("rien écrit dans le vrai data/", (VRAI.stat().st_mtime if VRAI.exists() else None) == AVANT
      and (VRAI_ADR.stat().st_mtime if VRAI_ADR.exists() else None) == AVANT_ADR)

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
if KO:
    print("ECHECS :")
    for x in KO:
        print("  - " + x)
print("=" * 70)
sys.exit(1 if KO else 0)
