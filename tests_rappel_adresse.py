"""Rappel d'adresse de paiement avant la clôture (rappel_adresse).

Sans réseau, dans un dossier temporaire : le vrai data/ n'est ni lu ni écrit.
  1. Quand : J-3 au dernier jour, 11 h et 18 h, la liste la veille au soir.
  2. Qui : seulement ceux qui ont un gain et pas d'adresse ; un chiffre ou un
     fichier illisible ne relance personne.
  3. Essai : tout au journal, rien ne part. Réel : une fois par personne.
  4. Aucun montant, aucun e-mail, page réservée aux admins.

    python tests_rappel_adresse.py
    python tests_rappel_adresse.py apercu page.html    # la page, avec des gens inventés
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
import tempfile
import time
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="rappel_adresse_"))

import mes_revenus                                           # noqa: E402
import mypuls                                                # noqa: E402
import rappel_adresse as ra                                  # noqa: E402
import revenus_chatteurs                                     # noqa: E402
import revenus_names                                         # noqa: E402
import safe_json                                             # noqa: E402
import stats_trust                                           # noqa: E402
import suivi_va                                              # noqa: E402
import tickets_discord                                       # noqa: E402

OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{str(detail)[:300]}]"))


ra.CONFIG, ra.JOURNAL = TMP / "rappel_adresse.json", TMP / "journal.json"
stats_trust.LOTS_FICHIER = TMP / "lots.json"
suivi_va.ETAT_FICHIER = TMP / "suivi.json"
TICKETS = {}
tickets_discord._etat = lambda: {"tickets": TICKETS}
mes_revenus.acces = lambda: {"proprietaire": "900000000000000009"}

# un faux web_upload : le vrai ouvre data/ dès l'import
MEMBRES = [{"id": "500000000000000001", "username": "awa"}, {"id": "500000000000000002", "username": "bob"}]
faux_w = types.ModuleType("web_upload")
faux_w._membres_chatting_par_rest = lambda: MEMBRES
faux_w._chatting_par_rest = lambda: {"bot": {"nom": "x"}, "gid": "1"}
sys.modules["web_upload"] = faux_w


def vider():
    """Le journal et sa copie .prev, que safe_json remettrait."""
    for f in TMP.glob("journal.json*"):
        f.unlink()


TW, IG = stats_trust.sv.TWITTER_ID, stats_trust.sv.AGENCY_IG_ID
J = lambda j, h: dt.datetime(2026, 12, j, h, 5)              # noqa: E731


def poser_va(age_s=60, cle="2026-12-16|2026-12-28", **plus):
    gens = [{"gid": TW, "uid": str(u), "plateforme": "Twitter", "numero": n} for u, n in
            ((1, 11), (2, 12), (3, 13), (4, 14), (5, 15))] + [{"gid": IG, "uid": "6", "plateforme": "Instagram", "numero": 16}]
    gagne = {f"{TW}:1": 41.5, f"{TW}:2": 77.25, f"{TW}:3": 0.0, f"{TW}:4": None, f"{TW}:5": 9.0, f"{IG}:6": 12.0}
    safe_json.write(stats_trust.LOTS_FICHIER, {"lots": {cle: dict(
        {"fin": time.time() - age_s, "gens": gens, "lignes": {k: {"gagne": v} for k, v in gagne.items()}}, **plus)}})


SOL = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
safe_json.write(suivi_va.ETAT_FICHIER, {"adresses": {f"{TW}:2": {"adresse": SOL}}})
TICKETS.update({f"{TW}:1": {"salon": "101"}, f"{TW}:2": {"salon": "102"}, f"{TW}:3": {"salon": "103"},
                f"{TW}:4": {"salon": "104"}, f"{TW}:5": {"salon": "105", "parti": {"quand": 1}}})

FICHES = {"awa@mail.test": {"discord": "awa", "discord_nom": "Awa"},
          "bob@mail.test": {"discord": "bob", "discord_nom": "Bob"},
          "bob2@mail.test": {"discord": "bob", "crypto_address": SOL},
          "seul@mail.test": {"original_name": "seul@mail.test"},
          "loin@mail.test": {"discord": "loin", "discord_nom": "Loin"},
          "zero@mail.test": {"discord": "awa2", "discord_nom": "Zero"}}
VENTES = {"ok": True, "chatters": [{"name": n, "ca_total": v} for n, v in
          (("awa@mail.test", 333.0), ("bob@mail.test", 50), ("seul@mail.test", 20), ("loin@mail.test", 20),
           ("zero@mail.test", 0))] + [{"name": "Indéterminé (Créatrice)", "non_attribue": True, "ca_total": 999}]}
revenus_chatteurs.stats_equipe = lambda *a, **k: VENTES
mypuls._load_chatters = lambda: FICHES
mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.1}
mypuls.load_config = lambda: {}
revenus_names.chatter_display_names = lambda c: {}
poser_va()

if sys.argv[1:2] == ["apercu"]:
    quand = J(30, 18)
    poser_va(cle="2026-12-16|2026-12-30")
    ra.passage(quand)
    pathlib.Path(sys.argv[2]).write_text(ra.page_html(quand, *ra.releve(quand.date())[:2]), encoding="utf-8")
    print("page écrite :", sys.argv[2])
    sys.exit(0)

# ── 1. quand ──
check("J-4 : rien", ra.passage_du(J(27, 12)) == "")
check("J-3 à 10 h : pas encore", ra.passage_du(J(28, 10)) == "")
check("J-3 à 11 h", ra.passage_du(J(28, 11)) == "2026-12-28 11")
check("J-3 à 20 h : passage de 18 h", ra.passage_du(J(28, 20)) == "2026-12-28 18")
check("22 h : silence", ra.passage_du(J(28, 22)) == "")
check("première quinzaine : dès le 12", ra.passage_du(J(12, 11)) and not ra.passage_du(J(11, 11)))
check("février : dès le 25", ra.passage_du(dt.datetime(2027, 2, 25, 11)) and not ra.passage_du(dt.datetime(2027, 2, 24, 11)))
check("liste : la veille au soir, pas le matin", ra.heure_de_la_liste(J(30, 18)) and not ra.heure_de_la_liste(J(30, 11))
      and not ra.heure_de_la_liste(J(29, 18)))

# ── 2. qui ──
g, r, lu = ra.releve_vas(dt.date(2026, 12, 28))
check("VA : un gain et pas d'adresse, seulement", [p["nom"] for p in g] == ["VA 11", "VA 16"] and lu, g)
check("VA sans ticket : gardé, avec sa raison", g[1]["souci"] == "pas de ticket")
check("gain illisible et parti : comptés", any("1 VA au gain illisible" in x for x in r) and any("1 VA partis" in x for x in r), r)
poser_va(age_s=40 * 3600)
check("lecture trop vieille : personne", ra.releve_vas(dt.date(2026, 12, 28))[0::2] == ([], False))
poser_va(cle="2026-12-16|2026-12-22")
check("lecture arrêtée au milieu de la quinzaine : personne", ra.releve_vas(dt.date(2026, 12, 28))[0::2] == ([], False))
poser_va(cle="2026-12-01|2026-12-15")
check("lecture d'une autre quinzaine : personne", ra.releve_vas(dt.date(2026, 12, 28))[0::2] == ([], False))
poser_va()
bon = suivi_va.ETAT_FICHIER
suivi_va.ETAT_FICHIER = TMP / "abime.json"
suivi_va.ETAT_FICHIER.write_text("{coupé")
check("adresses illisibles : personne relancé", ra.releve_vas(dt.date(2026, 12, 28))[0::2] == ([], False))
suivi_va.ETAT_FICHIER = bon
_t = dict(TICKETS)
TICKETS.clear()
g, r, lu = ra.releve_vas(dt.date(2026, 12, 28))
check("tickets illisibles : personne, et c'est dit", (g, lu) == ([], False) and "VA : tickets illisibles" in r, r)
TICKETS.update(_t)
safe_json.write(stats_trust.LOTS_FICHIER, {"lots": {"2026-12-16|2026-12-28": {
    "fin": time.time(), "gens": [], "lignes": {}, "remarques": ["fiches des VA illisibles : ValueError"]}}})
g, r, lu = ra.releve_vas(dt.date(2026, 12, 28))
check("lecture de zéro VA : pas « lue », et la raison", (g, lu) == ([], False) and "fiches des VA illisibles" in r[0], r)
(TMP / "lots.json.prev").unlink()      # stats_trust n'en garde pas (backup=False)
stats_trust.LOTS_FICHIER.write_text("{coupé")
check("lecture abîmée : personne", ra.releve_vas(dt.date(2026, 12, 28))[0::2] == ([], False))
poser_va()

g, r, lu = ra.releve_chatteurs(dt.date(2026, 12, 28))
par = {p["nom"]: p for p in g}
check("chatteurs : ceux qui ont une paie et pas d'adresse", set(par) == {"Awa", "Loin", "sans nom"}, list(par))
check("deux comptes, une adresse : pas relancé", "Bob" not in par)
check("sans Discord, ou introuvable : dit", par["sans nom"]["souci"] == "aucun Discord relié" and par["Loin"]["souci"] == "introuvable sur Discord")
check("aucun e-mail ne sort", "mail.test" not in json.dumps(g, ensure_ascii=False))
_f = mypuls._load_chatters
mypuls._load_chatters = lambda: {}
check("fiches illisibles : personne relancé", ra.releve_chatteurs(dt.date(2026, 12, 28))[0::2] == ([], False))
mypuls._load_chatters = _f

# ── 3. essai puis réel ──
poser_va(cle="2026-12-16|2026-12-30")
partis = []


def partir(p, corps):
    partis.append((p, corps))
    return ""


check("sans fichier : essai", ra.mode() == "essai")
safe_json.write(ra.CONFIG, {"mode": "reel"})
safe_json.write(ra.CONFIG, {"mode": "reel"})
ra.CONFIG.unlink()
check("fichier effacé après un passage en réel : essai", ra.mode() == "essai")
ra.CONFIG.write_text("{abîmé")
check("fichier abîmé : essai", ra.mode() == "essai")
b = ra.passage(J(28, 11), partir=partir)
check("essai : 2 rappels prêts, rien ne part", b["prets"] == 2 and not partis, b)
check("même passage : pas refait", not ra.passage(J(28, 12), partir=partir)["fait"])
check("passage suivant : personne deux fois", ra.passage(J(28, 18), partir=partir)["prets"] == 0)
b = ra.passage(J(30, 18), partir=partir)
j = safe_json.load(ra.JOURNAL)
liste = j["essai"]["2026-12-16"]["liste"]["texte"]
check("la veille au soir : la liste, sans l'envoyer", b["liste"] and not partis and "VA 11" in liste and "Awa" in liste, liste)
check("la liste compte tout le monde", "Sans adresse de paiement : 5" in liste, liste)
rappels = j["essai"]["2026-12-16"]["rappels"]
check("journal : destinataire et texte", all(x["dest"] and x["texte"] for x in rappels.values()) and len(rappels) == 2)

safe_json.write(ra.CONFIG, {"mode": "reel"})
b = ra.passage(J(29, 11), partir=partir)
check("réel : l'essai ne compte pas comme envoyé", b["partis"] == 2 and len(partis) == 2, b)
va = next(c for p, c in partis if p["genre"] == "va")
check("VA : mentionné seul, bouton 💳 du ticket", va["allowed_mentions"] == {"users": ["1"]}
      and va["components"][0]["components"][0]["custom_id"] == "usdc:set:1")
ra.passage(J(29, 18), partir=partir)
check("réel : une fois par personne", len(partis) == 2)
b = ra.passage(J(30, 18), partir=partir)
check("réel : la liste part au propriétaire seul", b["liste"] and partis[-1][0]["uid"] == "900000000000000009" and len(partis) == 3)

vider()
b = ra.passage(J(29, 11), partir=lambda p, c: "messages privés fermés")
check("envoi refusé : raté, avec la raison", b["rates"] == 2 and "messages privés fermés" in ra.JOURNAL.read_text())
b = ra.passage(J(29, 18), partir=partir)
check("envoi refusé : réessayé au passage suivant", b["partis"] == 2)

_w = safe_json.write
n = len(partis)
vider()
safe_json.write = lambda *a, **k: False
ra.passage(J(29, 11), partir=partir)
safe_json.write = _w
check("journal impossible à écrire : rien ne part", len(partis) == n)
vider()
ra.JOURNAL.write_text("{coupé")
check("journal illisible : rien ne part", not ra.passage(J(29, 11), partir=partir)["fait"] and len(partis) == n)
vider()

appels = []
pas_lu = lambda jour: (appels.append(1) or [], ["VA : pas de lecture récente de la quinzaine"], False)  # noqa: E731
b1, b2, b3 = (ra.passage(J(30, 18), lire=pas_lu, partir=partir) for _ in range(3))
ra.passage(J(30, 18), lire=pas_lu, partir=partir)
check("source muette : trois essais, puis la liste avec sa remarque", len(appels) == 3 and not b2["liste"] and b3["liste"]
      and "pas de lecture récente" in partis[-1][1]["content"])
vider()

# coupé pendant l'envoi : jamais renvoyé, mais la liste le montre
un = {"cle": "va:1:1", "genre": "va", "groupe": "TRUST TWITTER", "nom": "VA 11", "uid": "1", "salon": "101", "souci": ""}
safe_json.write(ra.JOURNAL, {"reel": {"2026-12-16": {"rappels": {"va:1:1": {"etat": "en cours", "essais": 1}}}}})
n = len(partis)
ra.passage(J(30, 18), lire=lambda jour: ([dict(un)], [], True), partir=partir)
check("envoi coupé : pas de doublon, et la liste le dit", len(partis) == n + 1
      and "VA 11 (envoi à vérifier)" in partis[-1][1]["content"], partis[-1])
vider()

# le vrai envoi, Discord simulé
import verif_discord                                         # noqa: E402
vus = []
verif_discord._http = lambda bot, m, ch, **k: (vus.append(ch), (200, {"id": "77"}))[1]
tickets_discord._api = lambda m, ch, **k: (vus.append(ch), (200, {}))[1]
check("envoi réel : ticket du VA, MP du chatteur",
      ra.envoyer({"genre": "va", "salon": "101", "uid": "1"}, va) == ""
      and ra.envoyer({"genre": "chatteur", "uid": "5"}, {"content": "x"}) == ""
      and vus == ["/channels/101/messages", "/users/@me/channels", "/channels/77/messages"], vus)

# ── 4. ce qui se lit ──
ra.CONFIG.unlink()
ra.passage(J(30, 18))
from flask import Flask                                      # noqa: E402
app, admin, proprio = Flask("essai"), [False], [False]
ra.installer(app, lambda: admin[0], lambda: proprio[0])
ra.maintenant_paris = lambda: J(30, 19)
c = app.test_client()
check("page : 403 sans compte admin", c.get(ra.CHEMIN).status_code == 403)
admin[0] = True
check("page en essai : 403 pour un admin qui n'est pas le propriétaire", c.get(ra.CHEMIN).status_code == 403)
safe_json.write(ra.CONFIG, {"mode": "reel"})
check("page en réel : ouverte à tous les admins", c.get(ra.CHEMIN).status_code == 200)
ra.CONFIG.unlink()
proprio[0] = True
avant = ra.JOURNAL.read_bytes()
rep = c.get(ra.CHEMIN)
page = rep.get_data(as_text=True)
check("page : ESSAI, noms et états", rep.status_code == 200 and "ESSAI, rien ne part" in page and "VA 11" in page
      and "préparé le" in page and "pas de ticket" in page, page)
check("page : l'ouvrir n'écrit rien", ra.JOURNAL.read_bytes() == avant)
check("page : pas de POST", c.post(ra.CHEMIN).status_code == 405)
tout = page + ra.JOURNAL.read_text() + json.dumps([x[1] for x in partis], ensure_ascii=False)
check("aucun montant nulle part", not re.search(r"[$€]|41[.,]5|77[.,]25|333", tout))
check("aucun e-mail nulle part", "mail.test" not in tout)
gros = [{"cle": str(i), "genre": "va", "groupe": f"TRUST {i % 4}", "nom": f"VA {i}", "souci": "pas de ticket"} for i in range(400)]
t = ra.texte_liste(gros, ["remarque " + "x" * 90 + str(i) for i in range(7)], dt.date(2026, 12, 31))
check("liste longue : les remarques ne sont pas coupées", "x4" in t and "2 autres remarques" in t and "TRUST 3" in t
      and t.count("… et") == 4, t)
check("liste longue : sous 2000 caractères, le reste compté", len(t) < 2000 and "autres" in t and ": 400" in t, len(t))

print(f"\n{len(OK)} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
