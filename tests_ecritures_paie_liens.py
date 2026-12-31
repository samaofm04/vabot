# -*- coding: utf-8 -*-
"""tests_ecritures_paie_liens.py — paie des chatteurs et liens des VA : deux
écritures ne se croisent plus, et une écriture ratée se voit.

Lancer :  python tests_ecritures_paie_liens.py

AUCUN RÉSEAU (toute connexion lève), AUCUNE ÉCRITURE DANS data/ : le programme
se place dans un dossier temporaire avant d'importer quoi que ce soit.

Ce que ce fichier garde (audit du 31/12/2026) :
  - deux réglages de paie en même temps : aucun n'efface l'autre ;
  - un lien créé pendant que la synchro range les liens chez GetMySocial reste
    dans le registre ;
  - disque plein : « payé » n'est pas affiché, un lien créé mais pas noté est dit ;
  - une facture MyPuls illisible est comptée et montrée sur la Facture.
"""
import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading

ICI = pathlib.Path(__file__).resolve().parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ecritures_paie_liens_"))
(TMP / "data").mkdir()
os.chdir(TMP)
sys.path.insert(0, str(ICI))


def _pas_de_reseau(*_a, **_k):
    raise OSError("réseau interdit dans ce test")


socket.socket.connect = _pas_de_reseau
socket.create_connection = _pas_de_reseau

import facture_web as F            # noqa: E402
import liens_va as lv              # noqa: E402
import mypuls                      # noqa: E402
import safe_json                   # noqa: E402
import tickets_discord as tk       # noqa: E402

mypuls.DATA_DIR = TMP / "data"
mypuls.CHATTERS_FILE = TMP / "data" / "mypuls_chatters.json"
mypuls.CRYPTO_DIR = TMP / "data" / "mypuls_crypto"
lv.ETAT_FICHIER = TMP / "data" / "liens_va.json"
lv.CONFIG_FICHIER = TMP / "data" / "liens_va_config.json"

OKS, FAILS = [], []


def check(nom, cond, detail=""):
    (OKS if cond else FAILS).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + (f"  [{str(detail)[:300]}]" if detail != "" and not cond else ""))


_VRAIE = safe_json.write_text


class DisquePlein:
    """safe_json.write_text rend False pour ce fichier, comme sur un disque plein."""

    def __init__(self, fichier):
        self.nom = pathlib.Path(fichier).name

    def __enter__(self):
        safe_json.write_text = lambda p, *a, **k: (
            False if pathlib.Path(p).name == self.nom else _VRAIE(p, *a, **k))

    def __exit__(self, *_a):
        safe_json.write_text = _VRAIE


def ensemble(*taches):
    depart = threading.Barrier(len(taches))

    def lance(t):
        depart.wait()
        t()
    fils = [threading.Thread(target=lance, args=(t,)) for t in taches]
    [f.start() for f in fils]
    [f.join() for f in fils]


def leve(f, *a, **k):
    try:
        f(*a, **k)
        return ""
    except OSError as e:
        return str(e) or "OSError"


def fiches():
    return json.loads(mypuls.CHATTERS_FILE.read_text(encoding="utf-8"))


# ══ 1. la paie : deux réglages en même temps ══════════════════════════════
print("--- paie : deux ecritures en meme temps ---")
N = 80
mypuls.set_commission_pct("depart", 14)
ensemble(lambda: [mypuls.set_chatter_paid(f"a{i}", "2026-12-01_2026-12-15", True) for i in range(N)],
         lambda: [mypuls.set_commission_pct(f"b{i}", 20) for i in range(N)],
         lambda: [mypuls.set_crypto_address(f"c{i}", "USDC", "Solana", f"adr{i}") for i in range(N)],
         lambda: [mypuls.set_discord(f"d{i}", f"pseudo{i}") for i in range(N)],
         lambda: [mypuls.set_crypto_file(f"e{i}", f"e{i}.png") for i in range(N)])
d = fiches()
for lettre, quoi, cle in (("a", "coches « payé »", "paid_periods"), ("b", "commissions", "commission_pct"),
                          ("c", "adresses", "crypto_address"), ("d", "Discord", "discord"),
                          ("e", "captures", "crypto_file")):
    n = sum(1 for i in range(N) if (d.get(f"{lettre}{i}") or {}).get(cle))
    check(f"{quoi} : {N} sur {N} gardées", n == N, n)

mypuls.set_chatter_paid("a0", "2026-12-01_2026-12-15", False)
check("décocher « payé » marche toujours", not mypuls.is_chatter_paid("a0", "2026-12-01_2026-12-15")
      and mypuls.is_chatter_paid("a1", "2026-12-01_2026-12-15"))
check("retirer une capture marche toujours",
      mypuls.delete_crypto_file("e1") is True and mypuls.delete_crypto_file("e1") is False)

ecrits = []
safe_json.write_text = lambda p, *a, **k: (ecrits.append(str(p)), _VRAIE(p, *a, **k))[1]
mypuls.set_discord("d0", "pseudo0")
sans = len(ecrits)
mypuls.set_discord("d0", "pseudo0", avatar="https://x/a.png", nom="Zoé")
mypuls.set_discord("d0", "autre")
safe_json.write_text = _VRAIE
check("même Discord ressaisi : rien n'est réécrit", sans == 0, sans)
check("une photo ou un autre Discord : écrit", len(ecrits) == 2 and fiches()["d0"]["discord"] == "autre"
      and "discord_avatar" not in fiches()["d0"], (len(ecrits), fiches()["d0"]))

# ══ 2. la paie : disque plein ═════════════════════════════════════════════
print("--- paie : ecriture ratee ---")
P = "2026-12-16_2026-12-31"
with DisquePlein(mypuls.CHATTERS_FILE):
    for quoi, f, a in (("« payé »", mypuls.set_chatter_paid, ("a1", P, True)),
                       ("commission", mypuls.set_commission_pct, ("a1", 30)),
                       ("adresse", mypuls.set_crypto_address, ("a1", "USDC", "Solana", "x")),
                       ("Discord", mypuls.set_discord, ("a1", "nouveau"))):
        check(f"{quoi} non écrit : une erreur, pas un faux « ok »", leve(f, *a) != "")

# ══ 3. la synchro des liens ═══════════════════════════════════════════════
print("--- liens : un lien cree pendant la synchro ---")
G = "777"
lv.SERVEURS.add(G)
lv.espace = lambda gid="": {"equipe": "tm_x", "plateforme": "Twitter", "tracking": True}
lv.reprendre_pays = lambda gid: {}
lv.reprendre_bases = lambda gid: {}
lv.groupes = lambda equipe, essais=3: {"yazid": "g1", "moan": "g2"}
lv.groupe_manager = lambda equipe, nom: "g?"
lv.poser_pays = lambda *a, **k: {"ok": True}
lv.manque = lambda gid="": ""
lv.numero_de = lambda pseudo: 7
lv._creer_ou_reprendre = lambda nom, creator_id=None: {"ok": True, "url": "https://onlyfans.com/lia/c9", "code": "c9"}
lv.creer_gms = lambda nom, url, gid="": {"ok": True, "id": "L9", "url": "https://getmysocial.com/neuf",
                                         "shortcode": "neuf"}
tk.managers = lambda gid: []
tk._etat = lambda: {"tickets": {f"{G}:1": {"salon": "s1"}, f"{G}:2": {"salon": "s2"}, f"{G}:3": {"salon": "s3"}}}
tk._api = lambda m, chemin, **k: (200, [
    {"id": "c1", "type": 4, "name": "🔵┤ Manager YAZID ├🔵"}, {"id": "c2", "type": 4, "name": "🔵┤ Manager MOAN ├🔵"},
    {"id": "s1", "type": 0, "parent_id": "c2"}, {"id": "s2", "type": 0, "parent_id": "c1"},
    {"id": "s3", "type": 0, "parent_id": "c2"}])


def registre(liens=None):
    if liens is not None:
        _VRAIE(lv.ETAT_FICHIER, json.dumps({"liens": liens}))
    return json.loads(lv.ETAT_FICHIER.read_text(encoding="utf-8"))["liens"]


def lien(n, groupe):
    return {"pseudo": f"va{n}", "shortcode": f"sc{n}", "link_id": f"L{n}", "groupe": groupe, "manager": groupe,
            "public_url": f"https://getmysocial.com/sc{n}"}


BASE = {f"{G}:1": lien(1, "YAZID"), f"{G}:2": lien(2, "YAZID"), f"{G}:3": lien(3, "YAZID")}
registre(BASE)
fait = []


def ranger_lent(equipe, lid, nom):
    """GetMySocial répond ; pendant ce temps un VA crée son lien, un autre perd le sien."""
    if not fait:
        fait.append(1)

        def clic():
            fait.append(lv._creer_pour_avec_gms(G, "9", "nouveau", manager=""))
            with lv.__dict__.get("_REGISTRE_VERROU", threading.Lock()):
                e = lv._etat()
                e["liens"].pop(f"{G}:3")
                lv._ecrire(e)
        t = threading.Thread(target=clic)
        t.start()
        t.join(20)
        check("la création ne reste pas bloquée derrière la synchro", not t.is_alive())
    return nom


lv.ranger = ranger_lent
bilan = lv.synchroniser(G)
r = registre()
check("le lien créé pendant la synchro est toujours au registre",
      (r.get(f"{G}:9") or {}).get("link_id") == "L9", list(r))
check("le lien déplacé suit bien son manager", r[f"{G}:1"]["groupe"] == "MOAN" and r[f"{G}:1"]["manager"] == "MOAN"
      and r[f"{G}:2"]["groupe"] == "YAZID" and "va1 → MOAN" in bilan["deplaces"], (r[f"{G}:1"], bilan))
check("un lien supprimé pendant la synchro ne revient pas", f"{G}:3" not in r, list(r))
lv.ranger = lambda equipe, lid, nom: nom
avant = lv.ETAT_FICHIER.read_bytes()
check("une seconde synchro ne déplace plus rien", lv.synchroniser(G)["deplaces"] == []
      and lv.ETAT_FICHIER.read_bytes() == avant)

registre(BASE)
ensemble(*[(lambda k: lambda: [lv._creer_pour_avec_gms(G, f"{k}{i}", f"va{k}{i}") for i in range(20)])(k)
           for k in "abcd"])
check("80 liens créés par quatre fils : 80 au registre", len(registre()) == 83, len(registre()))

# ══ 4. les liens : disque plein ═══════════════════════════════════════════
print("--- liens : ecriture ratee ---")
registre(BASE)


def creation(f):
    try:
        return f()
    except Exception as e:                                   # noqa: BLE001
        return {"leve": repr(e)}


with DisquePlein(lv.ETAT_FICHIER):
    a = creation(lambda: lv._creer_pour_avec_gms(G, "50", "x"))
    lv.sans_gms = lambda gid: True
    lv.adresse_neuve = lambda nom, gid: "douxmot"
    b = creation(lambda: lv.creer_pour(G, "51", "x"))
    check("lien GetMySocial créé mais pas noté : dit au manager, avec l'adresse",
          a.get("ok") is False and "getmysocial.com/neuf" in str(a.get("erreur")), a)
    check("… l'erreur dit de ne pas recliquer, et nomme le tracking",
          "reclique pas" in str(a.get("erreur")) and a.get("tracking", "").endswith("/c9"), a)
    check("lien OpenScale créé mais pas noté : dit aussi",
          b.get("ok") is False and "douxmot" in str(b.get("erreur")), b)
    lv.sans_gms = lambda gid: False
    gms = type(sys)("gms")
    gms.enable_link = gms.disable_link = lambda lid: {"ok": True}
    vrai_gms, sys.modules["gms"] = sys.modules.get("gms"), gms
    c = creation(lambda: lv.basculer(G, "1", False))
    check("lien coupé mais pas noté : pas de faux « ok »", c.get("ok") is False and c.get("erreur"), c)
c = lv.basculer(G, "1", False)
check("disque revenu : couper un lien marche comme avant",
      c.get("ok") is True and registre()[f"{G}:1"]["actif"] is False, c)
if vrai_gms is not None:
    sys.modules["gms"] = vrai_gms
else:
    del sys.modules["gms"]
ok = lv._creer_pour_avec_gms(G, "50", "x")
check("disque revenu : créer un lien marche comme avant", ok.get("ok") is True and f"{G}:50" in registre(), ok)

# ══ 5. les factures MyPuls ════════════════════════════════════════════════
print("--- factures MyPuls ---")
TETE = "<tr>" + "".join(f"<th>{h}</th>" for h in ("Date", "Compte Créateur", "N° facture", "Montant", "Statut")) + "</tr>"


def ligne(*c):
    return "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"


class Session:
    corps = ""

    def get(self, *_a, **_k):
        return type("R", (), {"status_code": 200, "text": self.corps})()


BONNES = ligne("05/12/2026 10:00", "Lola", "F1", "49,00 €", "Payée") + ligne("06/12/2026 10:00", "Emma", "F2", "29,00 €", "Payée")
mypuls._make_session = lambda *a, **k: Session()
mypuls._detect_login_redirect = lambda t: False
mypuls._save_rotated_cookies = lambda s: None


def factures(lignes):
    Session.corps = f"<table><thead>{TETE}</thead><tbody>{lignes}</tbody></table>"
    return mypuls.fetch_invoices(use_cache=False)


f1 = factures(BONNES + ligne("07/12/2026 10:00", "Amelia · 39,00 €") + ligne("", ""))
check("une facture illisible est comptée (une ligne vide, non)", f1.get("ecartees") == 1, f1)
check("… les autres sont lues comme avant", [i["amount"] for i in f1["invoices"]] == [49.0, 29.0], f1)
F.FACTURE_FILE = TMP / "data" / "facture.json"
F._MYPULS_CACHE_FILE = TMP / "data" / "facture_mypuls_cache.json"
F._MYPULS_MONTH_CACHE = {"__test__": 1}
F._live_eur_usd = lambda: 1.1
F._cur_month = lambda: "2026-12"
f3 = factures(BONNES + ligne("7 déc. 2026", "Amelia", "F3", "39,00 €", "Payée")
              + ligne("08/12/2026 10:00", "Julia", "F4", "Payée", "39,00 €")
              + ligne("09/12/2026 10:00", "Lia", "F5", "0,00 €", "Payée"))
check("date ou montant illisible : compté aussi (un vrai 0,00 €, non)", f3.get("ecartees") == 2, f3)
factures(BONNES + ligne("07/12/2026 10:00", "Amelia · 39,00 €"))
check("la Facture reçoit le compte", F.compute_state("2026-12").get("crm_ecartees") == 1)
f2 = factures(BONNES)
check("tout est lisible : zéro, et la Facture ne dit rien",
      f2.get("ecartees") == 0 and F.compute_state("2026-12").get("crm_ecartees") == 0, f2)
js = (ICI / "facture_app.js").read_text(encoding="utf-8")
i = js.find("if (d.crm_ecartees) {")
j = js.find("var monthOpts", i)
if i < 0:
    check("la page Facture affiche un bandeau", False)
else:
    prog = "function v(d){var orphBar='';" + js[i:j] + "return orphBar;}console.log(v({crm_ecartees:2})+'|'+v({crm_ecartees:0}))"
    s = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    avec, _, sans = s.stdout.strip().rpartition("|")
    check("la page Facture affiche un bandeau, et rien quand tout est lu",
          "2 facture(s) MyPuls illisible(s)" in avec and sans == "", s.stdout + s.stderr)
s = subprocess.run(["node", "--check", str(ICI / "facture_app.js")], capture_output=True, text=True)
check("facture_app.js passe node --check", s.returncode == 0, s.stderr)

# ══ 6. les pages, disque plein ════════════════════════════════════════════
print("--- les pages ---")
import dashboard_cache             # noqa: E402
# son dossier part du dépôt, pas du dossier courant : il écrirait dans data/
dashboard_cache._STORE = dashboard_cache.SnapshotStore(TMP / "data" / "dashboard_snapshots", "banc-ecritures")
import web_upload as w             # noqa: E402
app = w.create_app()
app.config["TESTING"] = False      # une exception doit rendre ce que voit la personne
app.config["PROPAGATE_EXCEPTIONS"] = False
w._load_web_users = lambda: {"admin": {"role": "owner", "password": "x"}}
c = app.test_client()
with c.session_transaction() as s:
    s["auth"], s["username"], s["role"] = True, "admin", "owner"
mypuls.set_commission_pct("Bob", 20)
mypuls.set_discord("Bob", "bobdiscord")
VOIR = hashlib.sha256(b"bob").hexdigest()[:12]
H = {"Origin": "http://localhost"}
SOL = "7EcDhSYGxXyscszYEp35KHN8vvw3svAuLKTzXwCFLtV"
PAYE = {"name": "Bob", "period_id": P, "paid": "1"}
ADR = {"name": "Bob", "crypto_type": "USDC", "crypto_network": "Solana", "crypto_address": SOL, "ajax": "1"}
MES = {"voir": VOIR, "crypto_type": "USDC", "crypto_network": "Solana", "crypto_address": SOL}
MES_URL = "/mes-revenus/paiement"


def flash():
    with c.session_transaction() as s:
        return s.get("flash_error"), str(s.get("flash_msg") or "")


# un manager change le Discord pendant que la page attend la réponse de Discord
ANCIEN, NEUF = "111111111111111111", "222222222222222222"
vraie_lecture, w._discord_par_identifiant = w._discord_par_identifiant, lambda uid, reseau=False: (
    reseau and mypuls.set_discord("Bob", NEUF), {"avatar_url": "https://x/vieux.png", "display_name": "Vieux"})[1]
mypuls.set_discord("Bob", ANCIEN)
ch = w._rafraichir_discord_des_chatteurs(["Bob"])
check("Discord changé pendant la vérification de la photo : le nouveau reste",
      fiches()["bob"].get("discord") == NEUF and "discord_avatar" not in fiches()["bob"] and not ch, (fiches()["bob"], ch))
w._discord_par_identifiant = lambda uid, reseau=False: {"avatar_url": "https://x/neuf.png", "display_name": "Neuf"}
w._rafraichir_discord_des_chatteurs(["Bob"])
check("… et sans changement, la photo est bien retenue", fiches()["bob"].get("discord_avatar") == "https://x/neuf.png",
      fiches()["bob"])
w._discord_par_identifiant = vraie_lecture

with DisquePlein(mypuls.CHATTERS_FILE):
    r = c.post("/mypuls/chatter/toggle_paid", data=PAYE, headers=H)
    j = r.get_json(silent=True) or {}
    check("« payé » non écrit : la page reçoit une erreur lisible (elle décoche)",
          j.get("ok") is False and "non écrit" in str(j.get("error")), (r.status_code, j))
    j = c.post("/mypuls/chatter/set_crypto", data=ADR, headers=H).get_json(silent=True) or {}
    check("adresse non écrite : dite", j.get("ok") is False and "non écrit" in str(j.get("error")), j)
    j = c.post("/mypuls/chatter/set_discord", data={"name": "Bob", "discord": "zed"}, headers=H).get_json(silent=True) or {}
    check("Discord non écrit : dit", j.get("ok") is False and "non écrit" in str(j.get("error")), j)
    r = c.post("/mypuls/chatter/set_pct", data={"name": "Bob", "pct": "50"}, headers=H)
    check("commission non écrite : dite", r.status_code == 302 and flash()[0] is True and "non écrit" in flash()[1],
          (r.status_code, flash()))
    r = c.post(MES_URL, data=MES, headers=H)
    check("Mes revenus, adresse non écrite : le chatteur le lit",
          "pas pu être enregistrée" in r.get_data(as_text=True), (r.status_code, MES_URL))
check("… et rien n'a changé sur le disque", fiches()["bob"].get("commission_pct") == 20.0
      and not fiches()["bob"].get("paid_periods") and not fiches()["bob"].get("crypto_address"), fiches()["bob"])

j = c.post("/mypuls/chatter/toggle_paid", data=PAYE, headers=H).get_json(silent=True) or {}
check("disque revenu : « payé » marche comme avant", j.get("ok") is True and mypuls.is_chatter_paid("Bob", P), j)
j = c.post("/mypuls/chatter/set_crypto", data=ADR, headers=H).get_json(silent=True) or {}
check("… l'adresse aussi", j.get("ok") is True and fiches()["bob"].get("crypto_address") == SOL, j)
r = c.post("/mypuls/chatter/set_pct", data={"name": "Bob", "pct": "25"}, headers=H)
check("… la commission aussi", flash()[0] is False and fiches()["bob"]["commission_pct"] == 25.0, flash())
r = c.post(MES_URL, data=MES, headers=H)
check("… Mes revenus aussi", "enregistrée ✓" in r.get_data(as_text=True), r.status_code)

print(f"\n{len(OKS)} OK / {len(FAILS)} ECHEC(S)")
for f in FAILS:
    print("  -", f)
sys.stdout.flush()
os._exit(1 if FAILS else 0)        # le site a lancé des fils de fond : on ne les attend pas
