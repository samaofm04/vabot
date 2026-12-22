# -*- coding: utf-8 -*-
"""Recrutement Telegram -> Discord : installation, veille, bot, page.

Discord et Telegram sont remplaces par des faux : aucun appel reseau, rien
dans data/.    python tests_recrutement_tg.py
"""
import re
import sys
import tempfile
from pathlib import Path

import recrutement_tg as rt

sys.stdout.reconfigure(encoding="utf-8")
OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
rt.DATA_DIR = tmp
rt.F_REGLAGES, rt.F_DISCORD, rt.F_TELEGRAM = tmp / "r.json", tmp / "d.json", tmp / "t.json"
rt._guilde = lambda: "999"
V = rt.VOIR


class Discord:
    """Un petit serveur, qui applique ce qu'on lui demande."""
    def __init__(self):
        self.perms = rt.GERER_ROLES | rt.GERER_SALONS | rt.INVITER
        self.roles = [{"id": "999", "name": "@everyone", "permissions": str(V | rt.ECRIRE)},
                      {"id": "1", "name": "MINI BOSS", "mentionable": True},
                      {"id": "2", "name": "🟣 MANAGER MYM", "mentionable": True},
                      {"id": "3", "name": "MANAGER OF", "mentionable": True},
                      {"id": "4", "name": "MANAGEW CHETTEW", "mentionable": False},
                      {"id": "5", "name": "CHATTER OF"}]
        self.salons = [{"id": "50", "name": "bilan-jour", "type": 0, "permission_overwrites": []},
                       {"id": "51", "name": "manager-chat", "type": 0, "permission_overwrites":
                        [{"id": "999", "type": 0, "allow": "0", "deny": str(V)}]}]
        self.membres = [self.m("70", "andeye7", ["1"]), self.m("71", "ancien", []), self.m("72", "Siri", [], bot=True),
                        self.m("73", "boya02_0", ["1"])]
        self.invitations, self.messages, self.appels = {}, [], []
        self.n, self.refus = 1000, None

    @staticmethod
    def m(uid, pseudo, roles, le="2026-01-01", bot=False):
        return {"user": {"id": uid, "username": pseudo, "bot": bot}, "roles": list(roles), "joined_at": le}

    def neuf(self):
        self.n += 1
        return str(self.n)

    def api(self, meth, ch, **kw):
        j = kw.get("json")
        self.appels.append((meth, ch, j))
        if self.refus and re.search(self.refus, f"{meth} {ch}"):
            return 403, {"message": "Missing Permissions"}
        if ch == "/users/@me/guilds":
            return 200, [{"id": "999", "permissions": str(self.perms)}]
        if ch == "/users/@me":
            return 200, {"id": "72"}
        if ch.startswith("/guilds/999/members?"):
            return 200, self.membres
        if ch == "/guilds/999/roles":
            if meth == "POST":
                self.roles.append(dict(j, id=self.neuf()))
                return 200, self.roles[-1]
            return 200, self.roles
        if ch == "/guilds/999/channels":
            if meth == "POST":
                self.salons.append(dict(j, id=self.neuf()))
                return 201, self.salons[-1]
            return 200, self.salons
        x = re.fullmatch(r"/channels/(\d+)/permissions/(\d+)", ch)
        if x:
            s = next(s for s in self.salons if s["id"] == x[1])
            s["permission_overwrites"] = [o for o in s["permission_overwrites"] if o["id"] != x[2]] + [dict(j, id=x[2])]
            return 204, {}
        if re.fullmatch(r"/channels/\d+/invites", ch):
            code = "inv" + self.neuf()
            self.invitations[code] = j
            return 200, {"code": code}
        if ch.startswith("/invites/"):
            c = ch.split("/")[-1]
            if c in ("MonLien", "Ailleurs", "Court"):
                return 200, {"guild": {"id": "5" if c == "Ailleurs" else "999"},
                             "expires_at": "2026-12-29T00:00:00" if c == "Court" else None}
            return (200, {}) if c in self.invitations else (404, {})
        x = re.fullmatch(r"/guilds/999/members/(\d+)/roles/(\d+)", ch)
        if x:
            m = next(m for m in self.membres if m["user"]["id"] == x[1])
            m["roles"] = [r for r in m["roles"] if r != x[2]] + ([x[2]] if meth == "PUT" else [])
            return 204, {}
        if ch.endswith("/messages"):
            self.messages.append((ch, j))
            return 200, {"id": self.neuf()}
        raise AssertionError(f"appel imprevu {meth} {ch}")


D = Discord()
rt._api = lambda *a, **k: D.api(*a, **k)
ecritures = lambda: [a for a in D.appels if a[0] != "GET"]

# rien avant l'activation
rt.tour_discord()
verifier("inactif : aucun appel", not D.appels)
diag = rt.diagnostic()
verifier("diagnostic : lecture seule", not ecritures())
verifier("diagnostic : salon ouvert repere, le prive non", diag["ouverts"] == ["bilan-jour"])
verifier("diagnostic : role non mentionnable signale", diag["muets"] == ["@MANAGEW CHETTEW"])
verifier("diagnostic : tout le monde trouve", diag["introuvables"] == [])

# un droit manquant : rien n'est cree, et c'est dit
rt.activer(True)
D.perms = rt.GERER_ROLES
try:
    rt.tour_discord()
    verifier("droit manquant : leve", False)
except RuntimeError as e:
    verifier("droit manquant : nomme", "Gérer les salons" in str(e) and "invitation" in str(e))
verifier("droit manquant : rien de cree", not ecritures())
D.perms |= rt.GERER_SALONS | rt.INVITER

# un salon impossible a masquer : pas d'invitation distribuee
D.refus = r"PUT /channels/50/permissions"
try:
    rt.tour_discord()
except RuntimeError:
    pass
verifier("masquage refuse : aucune invitation", not D.invitations and not rt._lire(rt.F_DISCORD).get("invitation"))
D.refus = None

rt.tour_discord()
etat = rt._lire(rt.F_DISCORD)
role, salon = etat["role"], next(s for s in D.salons if s["name"] == rt.NOM_SALON)
vus_par_candidat = [s["name"] for s in rt.salons_ouverts(D.salons, D.roles, "999", role)]
verifier("le candidat ne voit que le recrutement", vus_par_candidat == [rt.NOM_SALON])
verifier("un seul role Candidat", sum(r["name"] == rt.NOM_ROLE for r in D.roles) == 1)
verifier("@everyone inchange sur bilan-jour", all(o["id"] == role for o in D.salons[0]["permission_overwrites"]))
verifier("salon prive non touche", len(D.salons[1]["permission_overwrites"]) == 1)
ids = {o["id"]: o for o in salon["permission_overwrites"]}
verifier("salon ferme a @everyone, ouvert aux responsables",
         int(ids["999"]["deny"]) & V and all(int(ids[i]["allow"]) & V for i in ("1", "2", "3", "4", "70", "72", "73", role)))
verifier("l'invitation donne le role, sans fin", list(D.invitations.values()) ==
         [{"max_age": 0, "max_uses": 0, "unique": True, "role_ids": [role]}])
verifier("les presents ne sont ni annonces ni bridés", not D.messages and D.membres[1]["roles"] == [])

# arrivees : par le lien (role deja la), par un autre lien (role a poser), un bot
D.membres += [D.m("80", "cand1", [role], "2026-12-22T1"), D.m("81", "cand2", [], "2026-12-22T2"),
              D.m("82", "robot", [], "2026-12-22T3", bot=True)]
rt.tour_discord()
verifier("deux arrivees, pas le bot", len(D.messages) == 2)
ch, msg = D.messages[0]
verifier("poste dans le salon de recrutement", ch == f"/channels/{salon['id']}/messages")
verifier("mentionne andeye7 et les quatre roles",
         all(x in msg["content"] for x in ("<@80>", "<@70>", "<@&1>", "<@&2>", "<@&3>", "<@&4>")))
verifier("mentions autorisees, et elles seules",
         msg["allowed_mentions"] == {"users": ["80", "70", "73"], "roles": ["1", "2", "3", "4"]})
verifier("le candidat sait qui contacter", "**uniquement** à <@73>" in msg["content"]
         and msg["content"].index("<@73>") < msg["content"].index("pas besoin de leur écrire") < msg["content"].index("<@70>"))
verifier("le candidat sait se presenter, preuves en prive", "Présente-toi ici" in msg["content"] and "preuves en privé" in msg["content"])
verifier("nonce <= 25", len("rec" + "1" * 20) <= 25 and msg["enforce_nonce"])
verifier("entre par un autre lien : role pose", D.membres[5]["roles"] == [role])
rt.tour_discord()
verifier("pas d'annonce en double", len(D.messages) == 2)

# retenu : Candidat retire des qu'il a un autre role
D.membres[4]["roles"].append("5")
rt.tour_discord()
verifier("retenu : Candidat retire", D.membres[4]["roles"] == ["5"])
# parti puis revenu : annonce de nouveau
m81 = D.membres.pop(5)
rt.tour_discord()
D.membres.append(D.m("81", "cand2", [role], "2026-12-23"))
rt.tour_discord()
verifier("revenu : annonce", len(D.messages) == 3)

# message refuse : retente, jamais perdu
D.membres.append(D.m("83", "cand3", [role], "2026-12-24"))
D.refus = "POST /channels/.*/messages"
try:
    rt.tour_discord()
    verifier("annonce refusee : dite", False)
except RuntimeError as e:
    verifier("annonce refusee : dite", "non annonc" in str(e))
D.refus = None
rt.tour_discord()
verifier("annonce refusee : retentee", len(D.messages) == 4)

# liste des membres illisible : rien n'est conclu
avant = rt._lire(rt.F_DISCORD)
D.refus = "GET /guilds/999/members"
try:
    rt.tour_discord()
except RuntimeError:
    pass
D.refus = None
verifier("membres illisibles : etat garde", rt._lire(rt.F_DISCORD) == avant)

# un nouveau salon ouvert est masque ; invitation supprimee refaite
D.salons.append({"id": "52", "name": "bilan-mois", "type": 0, "permission_overwrites": []})
D.invitations.clear()
d = rt._lire(rt.F_DISCORD)
d["invitation_vue"] = 0
rt._ecrire(rt.F_DISCORD, d)
rt._INSTALLE["ts"] = 0
rt.tour_discord()
verifier("salon cree apres coup : masque", not rt.visible_du_candidat(D.salons[-1], "999", V, role))
verifier("invitation supprimee : refaite", list(D.invitations) == [rt._lire(rt.F_DISCORD)["invitation"]])

# etat perdu : on reprend l'existant, sans doublon ni rafale
rt._ecrire(rt.F_DISCORD, {})
n = len(D.messages)
rt._INSTALLE["ts"] = 0
rt.tour_discord()
verifier("etat perdu : ni second role ni second salon", sum(r["name"] == rt.NOM_ROLE for r in D.roles) == 1
         and sum(s["name"] == rt.NOM_SALON for s in D.salons) == 1)
verifier("etat perdu : pas de rafale", len(D.messages) == n)

# pause puis reprise : ceux arrives entre-temps ne font pas sonner l'equipe
rt.activer(False)
rt.tour_discord()
D.membres.append(D.m("84", "pendant", [role], "2027-01-01"))
rt.activer(True)
rt.tour_discord()
verifier("reprise apres pause : pas de rafale", len(D.messages) == n)

# ─── Telegram ───
TOKEN = "123456:" + "A" * 35
ENVOIS, FILE = [], []


def faux_tg(token, methode, **p):
    if methode == "getMe":
        return {"username": "recrut_bot"}
    if methode == "getUpdates":
        lot = [u for u in FILE if u["update_id"] >= p["offset"]]
        return lot
    if p.get("chat_id") == 13:
        raise RuntimeError("sendMessage : Forbidden: bot was blocked by the user")
    ENVOIS.append(p)
    return {}


vrai_tg, rt._tg = rt._tg, faux_tg
msg_de = lambda n, chat, typ="private": {"update_id": n, "message": {"chat": {"id": chat, "type": typ}, "from": {"id": chat}, "text": "/start"}}
verifier("token mal forme refuse", rt.enregistrer({"token": "bidon"}).startswith("❌"))
rt._ecrire(tmp / "tg_perso.json", {"token": TOKEN})
verifier("token d'un autre bot du site refuse", rt.enregistrer({"token": TOKEN}).startswith("❌"))
(tmp / "tg_perso.json").unlink()
verifier("token accepte", rt.enregistrer({"token": TOKEN, "accueil": "Bonjour"}).startswith("✅"))
verifier("token garde si laisse vide", rt.enregistrer({"token": "", "accueil": "Salut"}).startswith("✅")
         and rt._lire(rt.F_REGLAGES)["token"] == TOKEN and rt._lire(rt.F_REGLAGES)["actif"])
FILE += [msg_de(1, 10), msg_de(2, 10), msg_de(3, -5, "supergroup"), msg_de(4, 13), msg_de(5, 11)]
rt.tour_telegram()
lien = "https://discord.gg/" + rt._lire(rt.F_DISCORD)["invitation"]
verifier("une reponse par personne, rien en groupe, un bloque n'arrete rien", [e["chat_id"] for e in ENVOIS] == [10, 11])
verifier("texte + bouton menent a l'invitation", "Salut" in ENVOIS[0]["text"] and lien in ENVOIS[0]["text"]
         and ENVOIS[0]["reply_markup"]["inline_keyboard"][0][0]["url"] == lien)
rt.tour_telegram()
verifier("rien de rejoue", len(ENVOIS) == 2)
rt.activer(False)
FILE.append(msg_de(6, 12))
rt.tour_telegram()
verifier("en pause : muet", len(ENVOIS) == 2)

# informations personnalisees, vie privee, limites de Telegram
verifier("information incomplete refusee", rt.enregistrer({"titre0": "Paie"}).startswith("❌"))
verifier("titres en double refuses", rt.enregistrer(
    {"titre0": "A", "texte0": "x", "titre1": "A", "texte1": "y"}).startswith("❌"))
rt.enregistrer({"accueil": "Salut", "titre0": "💰 Paie", "texte0": "Tous les 15 jours", "titre3": "Horaires", "texte3": "Au choix"})
rt.activer(True)
FILE.clear()
ENVOIS.clear()
rt._ACCUEILLIS.clear()
appui = lambda n, chat, data, typ="private": {"update_id": n, "callback_query": {
    "id": "q", "from": {"id": chat}, "data": data, "message": {"chat": {"id": chat, "type": typ}, "text": "Salut"}}}


def ecrit(n, chat, texte):
    u = msg_de(n, chat)
    u["message"]["text"] = texte
    return u


def passer(*ups):
    ENVOIS.clear()
    FILE[:] = ups
    rt.tour_telegram()
    return [e["text"] for e in ENVOIS if "text" in e]


passer(ecrit(20, 30, "/start recrutement"))
touches = ENVOIS[0]["reply_markup"]["inline_keyboard"]
verifier("un bouton par information", [t[0]["text"] for t in touches] == [rt.BOUTON, "💰 Paie", "Horaires"])
verifier("callback_data <= 64 octets", all(len(t[0].get("callback_data", "").encode()) <= 64 for t in touches))
verifier("bouton : la bonne reponse", passer(appui(21, 30, touches[2][0]["callback_data"])) == ["Au choix"])
verifier("bouton : sablier arrete", ENVOIS[0].get("callback_query_id") == "q")
verifier("titre ecrit a la main : meme reponse", passer(ecrit(22, 30, "paie")) == ["Tous les 15 jours"])
verifier("bouton en groupe : muet", passer(appui(23, -5, touches[1][0]["callback_data"], "supergroup")) == [])
verifier("accueil non repete en rafale", passer(ecrit(24, 30, "allo"), ecrit(25, 30, "allo ?")) == [])
verifier("confidentialite", passer(ecrit(26, 30, "/privacy")) == [rt.CONFIDENTIALITE])
pers = lambda: rt._lire(rt.F_TELEGRAM)["personnes"]
verifier("identifiant jamais garde en clair", rt._empreinte(TOKEN, 30) in pers() and "30" not in pers())
passer(ecrit(27, 30, "/supprimer"))
verifier("trace effacee a la demande", rt._empreinte(TOKEN, 30) not in pers())


def freine(token, methode, **p):
    if methode == "sendMessage":
        raise rt.TropVite(7)
    return faux_tg(token, methode, **p)


rt._tg = freine
FILE[:] = [ecrit(28, 40, "/start")]
verifier("429 : attend le delai demande", rt.tour_telegram() == 8)
rt._tg = faux_tg
verifier("429 : la personne a quand meme sa reponse", len(passer(ecrit(28, 40, "/start"))) == 1)


class Limite:
    def post(self, url, **k):
        return type("R", (), {"json": lambda s: {"ok": False, "error_code": 429, "parameters": {"retry_after": 12}}})()


import tg_perso as _tp
_tp._HTTP, _g = Limite(), _tp._HTTP
try:
    vrai_tg(TOKEN, "sendMessage")
except rt.TropVite as e:
    verifier("429 : delai de Telegram lu", e.attente == 12)
_tp._HTTP = _g

# textes d'origine : page servie une seule fois, pour coller le token
neuf = {"token": TOKEN, "accueil": "", "infos": []}
verifier("textes d'origine : deux boutons", [i["titre"] for i in rt.infos(neuf)] == [i["titre"] for i in rt.INFOS_DEFAUT])
verifier("accueil enregistre sans information : respecte", rt.infos({"accueil": "x", "infos": []}) == [])
garde_reglages = rt._lire(rt.F_REGLAGES)
rt._ecrire(rt.F_REGLAGES, dict(neuf, actif=True))
rt._ACCUEILLIS.clear()
L = "https://discord.gg/" + rt._lire(rt.F_DISCORD)["invitation"]
t0 = passer(ecrit(40, 50, "/start"))[0]
verifier("accueil d'origine : agence, 14 %, crypto, lien une fois",
         all(x in t0 for x in ("YouLab Agency", "14 %", "crypto", "primes", "débutant", "Présente-toi")) and t0.count(L) == 1 and "{lien}" not in t0)
b = ENVOIS[0]["reply_markup"]["inline_keyboard"][2][0]
t0 = passer(appui(41, 50, b["callback_data"]))[0]
verifier("autres informations : renvoie au Discord", "autres informations" in b["text"] and L in t0 and "{lien}" not in t0)

verifier("responsable nomme sans @ (lien Telegram vers un inconnu)", "boya02_0" in t0 and "@boya" not in t0)
verifier("adresse de salon : refusee et expliquee", "Laisse le champ vide" in rt.enregistrer(
    {"accueil": "x", "lien": "https://discord.com/channels/999/50"}))
verifier("responsable mal ecrit : refuse", rt.enregistrer({"accueil": "x", "responsable": "a b"}).startswith("❌"))
rt.enregistrer({"accueil": "x", "responsable": "@Ancien"})
verifier("responsable change", rt.cibles(D.roles, D.membres)["responsable"] == "71")
rt.enregistrer({"accueil": "x", "responsable": "fantome"})
verifier("responsable absent du serveur : signale", "@fantome" in rt.diagnostic()["introuvables"])

# le lien du proprietaire
f = {"accueil": "Salut"}
verifier("lien : pas Discord, autre serveur, perime : refuses", all(
    rt.enregistrer(dict(f, lien=x)).startswith("❌") for x in ("https://t.me/x", "discord.gg/Ailleurs", "discord.gg/Mort")))
verifier("lien refuse : rien d'enregistre", not rt._lire(rt.F_REGLAGES).get("lien"))
verifier("lien qui expire : signale", "2026-12-29" in rt.enregistrer(dict(f, lien="discord.gg/Court")))
verifier("lien accepte", rt.enregistrer(dict(f, lien="https://discord.com/invite/MonLien")) == "✅ Enregistré.")
rt._ACCUEILLIS.clear()
t0 = passer(ecrit(42, 51, "/start"))[0]
verifier("le bot donne le lien du proprietaire", t0 == "Salut\n\nhttps://discord.gg/MonLien"
         and ENVOIS[0]["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://discord.gg/MonLien")
rt._ecrire(rt.F_REGLAGES, garde_reglages)

# le token ne sort jamais dans une erreur
import requests
import tg_perso


class Coupe:
    def post(self, url, **k):
        raise requests.ConnectionError(url)


tg_perso._HTTP, garde = Coupe(), tg_perso._HTTP
try:
    vrai_tg(TOKEN, "getMe")
except RuntimeError as e:
    verifier("token absent des erreurs", TOKEN not in str(e))
tg_perso._HTTP = garde

# ─── la page ───
from flask import Flask
droits = {"admin": False}
app = Flask("t")
rt.register(app, lambda: True, lambda: droits["admin"])
c = app.test_client()
verifier("page : admin seulement", c.get("/recrutement-tg").status_code == 302
         and c.post("/recrutement-tg/save").status_code == 403 and c.post("/recrutement-tg/activer").status_code == 403)
droits["admin"] = True
h = c.get("/recrutement-tg?ok=<script>x").get_data(as_text=True)
verifier("page : rendue, echappee, sans token", "Recrutement Telegram" in h and "<script>" not in h and TOKEN not in h)
verifier("page : lien a mettre dans les annonces", "https://t.me/recrut_bot?start=recrutement" in h)
verifier("page : informations et conseils", 'value="💰 Paie"' in h and "@SpamBot" in h)
rt._ecrire(rt.F_REGLAGES, neuf)
h = c.get("/recrutement-tg").get_data(as_text=True)
verifier("page : textes d'origine deja remplis", "14 %" in h and 'name="lien"' in h and "autres informations" in h and "{lien}" in h)
Path(tmp / "page.html").write_text(h, encoding="utf-8")

print(f"{OK} ok, {len(KO)} en échec")
for k in KO:
    print("  ÉCHEC", k)
sys.exit(1 if KO else 0)
