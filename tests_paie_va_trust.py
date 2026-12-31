"""La feuille de paiement des VA TRUST (paie_va_trust) : /trust/liens/paie.

Sans réseau, rien dans le vrai data/, aucun message envoyé.
  1. Qui : en essai le propriétaire seul, en réel un compte admin ; ni clé, ni rôle restreint, ni trust-ofm.com.
  2. Le compte : reste, payé, liste à copier, sans adresse et illisibles comptés à part.
  3. Cocher : montant figé, refus si le montant a bougé, pas de réécriture, trace en décochant.
  4. Les pannes : registre illisible, écriture ratée, lecture d'avant la fin de la quinzaine.
  5. Le mode : essai par défaut, registres séparés.

Lancer depuis la racine du dépôt : python tests_paie_va_trust.py
"""
from __future__ import annotations

import datetime as dt
import html as _h
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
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
    print(("OK   " if cond else "FAIL ") + label + ("" if cond else f"  [{str(detail)[:400]}]"))


def photo():
    """Tout le vrai data/, premier niveau : create_app y pose d'habitude ses fichiers de départ."""
    return {p.name: p.stat().st_mtime for p in (BOT / "data").glob("*")}


AVANT = photo()

import liens_va                 # noqa: E402
import paie_va_trust as pv      # noqa: E402
import podium_discord as pod    # noqa: E402
import safe_json                # noqa: E402
import stats_trust as st        # noqa: E402
import stats_va as sv           # noqa: E402
import suivi_va                 # noqa: E402
import tickets_discord as tk    # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="paie_va_trust_"))
# web_upload lit et écrit Path("data"), relatif : lancé d'ici, il aurait touché le vrai dossier
(TMP / "data").mkdir()
os.chdir(TMP)
suivi_va.ETAT_FICHIER = TMP / "suivi_va.json"
st.CLE_FICHIER, st.LOTS_FICHIER = TMP / "cle.json", TMP / "lots.json"
sv.CLES_FICHIER = TMP / "cles.json"
pv.MODE_FICHIER, pv.REGISTRE, pv.REGISTRE_ESSAI = TMP / "mode.json", TMP / "reel.json", TMP / "essai.json"
JOUR = dt.date(2026, 12, 20)
pod._aujourdhui = lambda: JOUR
DEMANDES = []
st.demander = lambda du, au: DEMANDES.append((du, au))      # aucune vraie lecture
st._charger_lots = lambda: None

TW, IG, TH = sv.TWITTER_ID, sv.AGENCY_IG_ID, sv.THREADS_ID
SOL, SOL2 = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU", "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
ETH = "0x52908400098527886E0F7030069857D2E4169EE7"
Q = ("2026-12-01", "2026-12-15")
QS = "|".join(Q)
DEPART = dt.datetime(2026, 12, 10).timestamp()
liens_va._etat = lambda: {"liens": {f"{TW}:7": {"numero": 7}, f"{TW}:8": {"numero": 8}}}
tk.partis = lambda g: {"7": DEPART, "8": dt.datetime(2026, 10, 1).timestamp()} if g == TW else {}

import subs_va                  # noqa: E402
SANS = set()
subs_va.trackings_du_va = lambda g, u: [] if f"{g}:{u}" in SANS else [("of", "https://onlyfans.com/x/c1")]
A, B, C, D, Z = f"{TW}:1", f"{IG}:2", f"{TH}:3", f"{TW}:4", f"{IG}:5"


def gens(*ks):
    noms = {TW: ("tw", "Twitter"), IG: ("ig", "Instagram"), TH: ("th", "Threads")}
    return [{"gid": k.split(":")[0], "uid": k.split(":")[1], "code": noms[k.split(":")[0]][0],
             "plateforme": noms[k.split(":")[0]][1], "numero": int(k.split(":")[1]),
             "pseudo": "=al\tpha" if k == A else "<b>x"} for k in ks]


FIN = dt.datetime(2026, 12, 19, 12, tzinfo=dt.timezone.utc).timestamp()


def poser_lot(gagnes, fin=FIN, **plus):
    st._LOTS.clear()
    st._LOTS[Q] = {"encours": None, "fait": {
        "debut": fin, "fin": fin, "gens": gens(A, B, C, D, Z), "pannes": {}, "remarques": [],
        "lignes": {k: {"subs": 10, "gagne": v, "pseudo": ""} for k, v in gagnes.items()}, **plus}}


GAGNES = {A: 12.5, B: 30.0, C: 7.25, D: None, Z: 0.0}
poser_lot(GAGNES)
suivi_va.poser_adresse(TW, "1", SOL, "solana", par="1", strict=True)
suivi_va.poser_adresse(TH, "3", ETH, "ethereum", par="3", strict=True)

import web_upload as wu         # noqa: E402
app = wu.create_app()
app.config["TESTING"] = True
URL = "/trust/liens/paie"
wu._load_web_users = lambda: {"chat1": {"role": "chatter"}, "admin": {"role": "owner"}, "boss": {"role": "admin"},
                               "samaali": {"role": "owner"}}


def client(role=None, nom="admin"):
    c = app.test_client()
    if role:
        with c.session_transaction() as s:
            s["auth"], s["username"], s["role"] = True, nom, role
            if role == "owner":
                s["legacy_owner"] = True
    return c


ADR = {A: SOL, C: ETH}


def corps(va, paye=1, s="tous", q=QS):
    if isinstance(va, list):         # l'adresse vue : la bonne, sauf dite
        va = [x if len(x) == 3 else x + [ADR.get(x[0], "")] for x in va]
    return {"q": q, "s": s, "paye": str(paye), "va": va if isinstance(va, str) else json.dumps(va)}


def lire(f):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


print("1. Qui")
owner, anonyme = client("owner", "samaali"), client()
cle = st.cle()
r = anonyme.get(f"{URL}?k={cle}")
check("clé de manager : n'ouvre pas la page", r.status_code in (301, 302), r.status_code)
r = anonyme.post(f"{URL}?k={cle}", data=corps([[A, 1250]]))
check("clé de manager : ne coche rien", r.status_code == 403, r.status_code)
chat = client("chatter", "chat1")
check("rôle restreint : 403 en lecture et en écriture",
      chat.get(URL).status_code == 403 and chat.post(URL, data=corps([[A, 1250]])).status_code == 403)
check("autre site : 403", owner.post(URL, data=corps([[A, 1250]]), headers={"Sec-Fetch-Site": "cross-site"})
      .status_code == 403)
check("trust-ofm.com ne la sert pas", owner.get(URL, headers={"Host": "trust-ofm.com"}).status_code == 404
      and owner.post(URL, data=corps([[A, 1250]]), headers={"Host": "trust-ofm.com"}).status_code == 404)
check("après ces refus : rien d'écrit", not pv.REGISTRE.exists() and not pv.REGISTRE_ESSAI.exists())
st._LOTS[tuple(sv.periode({}))] = {"encours": None, "fait": None}
check("/trust/liens : le lien vers la paie pour le propriétaire, jamais avec une clé",
      URL in owner.get("/trust/liens").get_data(as_text=True)
      and URL not in owner.get(f"/trust/liens?k={cle}").get_data(as_text=True)
      and URL not in anonyme.get(f"/trust/liens?k={cle}").get_data(as_text=True))
check("la page d'un VA n'en parle pas", "trust/liens" not in sv.page_html(
    {"gid": TW, "subs": 1, "gagne": 1.0, "du": Q[0], "au": Q[1]}, "", JOUR))

# Les écrans en essai (31/12/2026 : ces trois-là répondaient à tous les admins)
import abonnes_muets as am      # noqa: E402
import rappel_adresse as ra     # noqa: E402
am.FICHIER, ra.CONFIG, ra.JOURNAL = TMP / "muets.json", TMP / "rappel.json", TMP / "rappel_journal.json"
ra.releve = lambda jour: ([], [], True)
boss = client("admin", "boss")
VA_MUET = {"subs": 49, "gagne": 49.0, "pseudo": "", "muets": {"total": 49, "relus": 49, "parlent": 2}}
st._LOTS[tuple(sv.periode({}))] = {"encours": None, "fait": {
    "debut": time.time(), "fin": time.time(), "gens": gens(A), "lignes": {A: VA_MUET}, "pannes": {}, "remarques": []}}


def ecran(c, url="/trust/liens"):
    r = c.get(url)
    return r.status_code, r.get_data(as_text=True)


def pastille(h):
    return "47 muets sur 49" in h or "VA à vérifier" in h or 'class="tris muets"' in h


code, h = ecran(boss)
check("essai, autre admin : /trust/liens s'ouvre, sans lien de paie ni pastille",
      code == 200 and "/trust/liens/adresse" in h and URL not in h and not pastille(h), code)
h = ecran(boss, "/trust/liens?muets=1")[1]
check("essai, autre admin : ?muets=1 ne montre rien et ne cache personne", not pastille(h) and f"va={TW}" in h)
r1, r2 = boss.get(URL), boss.post(URL, data=corps([[A, 1250]]))
check("essai, autre admin : la feuille de paie est refusée, en lecture et en écriture",
      r1.status_code == 403 and r2.status_code == 403 and "$" not in r1.get_data(as_text=True)
      and not pv.REGISTRE_ESSAI.exists(), (r1.status_code, r2.status_code))
check("essai, autre admin : /rappel-adresses refusée", ecran(boss, ra.CHEMIN)[0] == 403)
code, h = ecran(owner)
check("essai, propriétaire : le lien, la pastille et la mention « toi seul »",
      code == 200 and URL in h and "47 muets sur 49" in h and "1 VA à vérifier" in h and "Essai : toi seul le vois" in h)
check("essai, propriétaire : les deux pages s'ouvrent", ecran(owner, URL)[0] == 200 and ecran(owner, ra.CHEMIN)[0] == 200)
hk = ecran(anonyme, f"/trust/liens?k={cle}")[1]
check("essai, clé de manager : ni lien ni pastille", URL not in hk and not pastille(hk))
if os.environ.get("RENDUS"):         # pour regarder les pages produites
    dossier = pathlib.Path(os.environ["RENDUS"])
    for nom, c in (("admin", boss), ("proprietaire", owner)):
        for page_, u in (("liens", "/trust/liens"), ("paie", URL), ("rappel", ra.CHEMIN)):
            (dossier / f"{page_}_{nom}.html").write_text(ecran(c, u)[1], encoding="utf-8")
for f in (pv.MODE_FICHIER, am.FICHIER, ra.CONFIG):
    safe_json.write(f, {"mode": "reel"})
code, h = ecran(boss)
hk = ecran(anonyme, f"/trust/liens?k={cle}")[1]
check("réel : un admin a le lien, la pastille et les deux pages", code == 200 and URL in h and "47 muets sur 49" in h
      and "Essai" not in h and ecran(boss, URL)[0] == 200 and ecran(boss, ra.CHEMIN)[0] == 200)
check("réel : le manager avec sa clé a la pastille, jamais la paie", "47 muets sur 49" in hk and URL not in hk)
check("réel : un rôle restreint et un anonyme restent dehors", chat.get(URL).status_code == 403
      and chat.get(ra.CHEMIN).status_code == 403 and anonyme.get(ra.CHEMIN).status_code == 403
      and anonyme.get(URL).status_code in (301, 302))
for f in (pv.MODE_FICHIER, am.FICHIER, ra.CONFIG):
    f.unlink()

print("2. Le compte")
r = owner.get(URL)
h = r.get_data(as_text=True)
liste = _h.unescape(re.search(r'<textarea id="liste"[^>]*>(.*?)</textarea>', h, re.S).group(1))
check("en-têtes : no-store, noindex", "no-store" in r.headers["Cache-Control"] and "noindex" in r.headers["X-Robots-Tag"])
check("dernière quinzaine finie par défaut, jamais celle en cours", "Du 01/12 au 15/12" in h and "16/12" not in h)
check("le reste : 3 VA, 49,75 $", re.search(r"<b>49,75.\$</b>reste à payer · 3 VA", h), h[h.find('class="compte"'):][:300])
check("la liste : nom, adresse, réseau, montant ; seulement ceux qui ont une adresse",
      liste == f"Twitter VA 1 =al pha\t{SOL}\tSolana\t12,50\nThreads VA 3 <b>x\t{ETH}\tEthereum\t7,25", repr(liste))
check("sans adresse : compté à part, avec son montant et son nom",
      re.search(r"1 sans adresse, pas dans la liste : 30,00.\$ \(Instagram VA 2\)", h))
check("montant illisible : dit, et pas de case", "1 montant(s) illisible(s) : Twitter VA 4" in h
      and f'data-k="{D}"' not in h and f'id="va-{D}"' in h)
check("à 0 : pas de ligne", f'id="va-{Z}"' not in h)
check("un VA parti pendant la quinzaine est compté, pas celui d'octobre", "1 VA parti(s) depuis" in h)
check("les primes : dit qu'elles n'y sont pas", "primes du podium non comprises" in h)
check("un pseudo ne casse pas la page", "<b>x" not in h and "&lt;b&gt;x" in h)
check("un seul serveur : son compte à lui", re.search(r"<b>12,50.\$</b>reste à payer · 1 VA",
                                                       owner.get(URL + "?s=tw").get_data(as_text=True)))
node = shutil.which("node")
scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
if node:
    for i, js in enumerate(scripts):
        f = TMP / f"s{i}.js"
        f.write_text(js, encoding="utf-8")
        p = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        check(f"script {i + 1} : node --check", p.returncode == 0, p.stderr)
check("deux scripts sur la page", len(scripts) == 2, len(scripts))

print("3. Cocher")
r = owner.post(URL, data=corps([[A, 1250]], s="tw"))
j = r.get_json()
e = lire(pv.REGISTRE_ESSAI)["quinzaines"][QS][A]
check("coché : montant, adresse, compte et date gardés", r.status_code == 200 and j["ok"] and e["cents"] == 1250
      and e["adresse"] == SOL and e["par"] == "samaali" and abs(e["le"] - time.time()) < 60, (j, e))
check("la réponse porte la ligne et le compte du serveur affiché", "checked" in j["lignes"][A]
      and re.search(r"<b>0,00.\$</b>reste à payer · 0 VA", j["haut"]) and "1 VA marqués payés" in j["dit"], j["haut"][:300])
h = owner.get(URL).get_data(as_text=True)
check("il sort du reste et de la liste", f'id="va-{A}"' not in h and SOL not in h
      and re.search(r"<b>37,25.\$</b>reste", h))
check("il est dans « Payés »", f'id="va-{A}"' in owner.get(URL + "?vue=payes").get_data(as_text=True))
j = owner.post(URL, data=corps([[B, 2900]])).get_json()
check("montant changé depuis l'affichage : refusé et dit", j["refus"] == ["Instagram VA 2 : le montant a changé, 30,00 $ maintenant"]
      and B not in lire(pv.REGISTRE_ESSAI)["quinzaines"][QS], j["refus"])
poser_lot(dict(GAGNES, **{A: 14.0}))
owner.post(URL, data=corps([[A, 1400]]))
e2 = lire(pv.REGISTRE_ESSAI)["quinzaines"][QS][A]
h = owner.get(URL + "?vue=payes").get_data(as_text=True)
check("déjà payé : jamais réécrit, l'écart est dit", e2 == e and "1 payé(s) avec un autre montant" in h
      and re.search(r"maintenant 14,00", h), e2)
j = owner.post(URL, data=corps([[C, 725], [D, 0], [f"{TW}:999", 5]])).get_json()
check("plusieurs à la fois : le bon passe, les autres sont dits", j["dit"].startswith("1 VA") and len(j["refus"]) == 2, j)
j = owner.post(URL, data=corps([[A, 0]], paye=0)).get_json()
d = lire(pv.REGISTRE_ESSAI)
check("décocher : remis à payer, le versement reste au journal", j["ok"] and A not in d["quinzaines"][QS]
      and d["journal"][-1]["quoi"] == "decoche" and d["journal"][-1]["avant"] == e, d["journal"][-1:])
for lib, donnees in (("quinzaine en cours", corps([[A, 1400]], q="2026-12-16|2026-12-31")),
                     ("quinzaine inventée", corps([[A, 1400]], q="2026-12-02|2026-12-09")),
                     ("JSON abîmé", corps("{")), ("un nombre", corps("5")), ("infini", corps('[["x", Infinity, ""]]')), ("liste vide", corps("[]")),
                     ("sans « paye »", {"q": QS, "va": "[]"})):
    r = owner.post(URL, data=donnees)
    check(f"{lib} : refusé", r.status_code == 409 and not r.get_json()["ok"], r.status_code)
st._LOTS[Q]["fait"]["gens"] = gens(A)
h = owner.get(URL + "?vue=payes").get_data(as_text=True)
check("un VA payé puis parti reste dans « Payés »", f'id="va-{C}"' in h and "Threads VA 3" in h)
poser_lot(GAGNES)

suivi_va.poser_adresse(TH, "3", SOL2, "solana", par="3", strict=True)
owner.post(URL, data=corps([[C, 0]], paye=0))
j = owner.post(URL, data=corps([[C, 725, ETH]])).get_json()
check("adresse changée depuis l'affichage : refusé et dit, la nouvelle est rendue",
      len(j["refus"]) == 1 and "l'adresse a changé" in j["refus"][0] and SOL2 in j["lignes"][C]
      and C not in lire(pv.REGISTRE_ESSAI)["quinzaines"][QS], j["refus"])
ADR[C] = SOL2
check("... et passe avec la nouvelle", owner.post(URL, data=corps([[C, 725]])).get_json()["dit"].startswith("1 VA"))
SANS.update({D, C})
poser_lot(dict(GAGNES, **{C: None}))
owner.post(URL, data=corps([[C, 0]], paye=0))
h = owner.get(URL).get_data(as_text=True)
check("sans tracking : compté à part, ni ligne ni « illisible » ; Threads (payé aux clics) reste illisible",
      "1 VA sans tracking" in h and f'id="va-{D}"' not in h and "1 montant(s) illisible(s) : Threads VA 3" in h)
SANS.clear()
poser_lot(GAGNES)
h = owner.get(URL + "?vue=tous").get_data(as_text=True)
lot_va = json.loads(_h.unescape(re.search(r'data-geste="payes" data-va="([^"]*)"', h).group(1)))
check("« Marquer ces N VA payés » envoie ce que la route attend", lot_va
      and owner.post(URL, data=corps(json.dumps(lot_va))).get_json()["refus"] == [], lot_va)
owner.post(URL, data=corps(json.dumps(lot_va), paye=0))

print("4. Les pannes")
poser_lot({}, gens=[], remarques=["fiches des VA illisibles : OSError"])
h = owner.get(URL).get_data(as_text=True)
check("aucun VA lu : dit, avec la raison", "Aucun VA lu" in h and "fiches des VA illisibles" in h)
poser_lot(GAGNES)
bon = pv.REGISTRE_ESSAI.read_text(encoding="utf-8")
for abime in ('{"quinzaines": {"%s": []}}' % QS, '{"quinzaines": {"%s": {"x": 1}}}' % QS, "[]"):
    pv.REGISTRE_ESSAI.write_text(abime, encoding="utf-8")
    check(f"registre d'une autre forme ({abime[:12]}…{abime[-9:]}) : illisible, pas vide",
          "Registre des paiements illisible" in owner.get(URL).get_data(as_text=True))
pv.REGISTRE_ESSAI.write_text(bon, encoding="utf-8")
minuit = dt.datetime(2026, 12, 15, 23, tzinfo=dt.timezone.utc).timestamp()     # 0 h le 16 à Paris
for lib, debut, vu in (("à cheval sur minuit", minuit - 300, False), ("5 min après, liste MyPuls d'avant", minuit + 300, False),
                       ("11 min après minuit", minuit + 660, True)):
    poser_lot(GAGNES, fin=minuit + 1800, debut=debut)
    check(f"lecture {lib} : {'bonne' if vu else 'pas utilisée'}", (pv.lecture(*Q)[0] is not None) == vu)
poser_lot(GAGNES)
avant = pv.REGISTRE_ESSAI.read_text(encoding="utf-8")
ecrire = safe_json.write
safe_json.write = lambda *a, **k: False
j = owner.post(URL, data=corps([[A, 1250]])).get_json()
safe_json.write = ecrire
check("écriture ratée : dit, pas de faux « payé »", not j["ok"] and "pas pu être écrit" in j["erreur"], j)
charger = safe_json.load
safe_json.load = lambda f, *a, **k: None if f == pv.REGISTRE_ESSAI else charger(f, *a, **k)
h = owner.get(URL).get_data(as_text=True)
j = owner.post(URL, data=corps([[A, 1250]])).get_json()
safe_json.load = charger
check("registre illisible : aucun VA montré « à payer », rien d'écrit par-dessus",
      "Registre des paiements illisible" in h and 'id="va-' not in h and not j["ok"]
      and pv.REGISTRE_ESSAI.read_text(encoding="utf-8") == avant)
DEMANDES.clear()
poser_lot(GAGNES, fin=dt.datetime(2026, 12, 15, 12, tzinfo=dt.timezone.utc).timestamp())
h = owner.get(URL).get_data(as_text=True)
check("lecture faite avant la fin de la quinzaine : pas montrée, relue, la page se recharge",
      'id="va-' not in h and DEMANDES == [Q] and 'http-equiv="refresh"' in h, DEMANDES)
check("... et on ne coche rien dessus", not owner.post(URL, data=corps([[A, 1250]])).get_json()["ok"])
poser_lot(GAGNES)
adr = sv.paiements
sv.paiements = lambda: None
h = owner.get(URL).get_data(as_text=True)
sv.paiements = adr
check("adresses illisibles : dit, liste vide, personne « sans adresse »",
      "Adresses USDC illisibles" in h and "Copier la liste (0)" in h and "sans adresse, pas" not in h)
tous = [pv.quinzaines(dt.date(2027, 1, 3))[i] for i in range(3)]
check("les quinzaines passent l'année", tous == [("2026-12-16", "2026-12-31"), Q, ("2026-11-16", "2026-11-30")], tous)

print("5. Le mode")
check("sans fichier : essai, et la page le dit", pv.mode() == "essai" and 'class="essai"' in owner.get(URL).get_data(as_text=True))
# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        safe_json.write(pv.MODE_FICHIER, {"mode": "reel"})
    pv.MODE_FICHIER.unlink() if contenu is None else pv.MODE_FICHIER.write_text(contenu, encoding="utf-8")
    lus = [pv.mode() for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
safe_json.write(pv.MODE_FICHIER, {"mode": "reel"})
check("fichier sain qui dit reel : reel", pv.mode() == "reel")
for f in pv.MODE_FICHIER.parent.glob(pv.MODE_FICHIER.name + "*"):
    f.unlink()
pv.MODE_FICHIER.write_text("{abime", encoding="utf-8")
check("fichier abîmé : essai", pv.mode() == "essai")
safe_json.write(pv.MODE_FICHIER, {"mode": "reel"})
h = owner.get(URL).get_data(as_text=True)
check("réel : le registre commence vide, l'essai n'y est pas", re.search(r"<b>49,75.\$</b>reste à payer · 3 VA", h)
      and 'class="essai"' not in h)
client("admin", "boss").post(URL, data=corps([[A, 1250], [C, 725]]))
check("réel : écrit dans le vrai registre, l'essai ne bouge pas", set(lire(pv.REGISTRE)["quinzaines"][QS]) == {A, C}
      and lire(pv.REGISTRE)["quinzaines"][QS][A]["par"] == "boss"
      and pv.REGISTRE_ESSAI.read_text(encoding="utf-8") == avant)

if os.environ.get("RENDU"):
    pathlib.Path(os.environ["RENDU"]).write_text(owner.get(URL + "?vue=tous").get_data(as_text=True), encoding="utf-8")
check("rien écrit dans le vrai data/", photo() == AVANT)
os.chdir(BOT)
shutil.rmtree(TMP, ignore_errors=True)
print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  - " + k)
sys.exit(1 if KO else 0)
