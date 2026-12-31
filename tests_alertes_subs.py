# -*- coding: utf-8 -*-
"""L'annonce des nouveaux subs de TRUST INSTAGRAM (alertes_subs).

    python tests_alertes_subs.py

Rien ne sort : MyPuls, Discord et les fichiers d'etat sont remplaces."""
import json
import tempfile
import time
from pathlib import Path

import alertes_subs as als
import fans_subs
import liens_va
import mypuls
import podium_discord as pod
import stats_va
import subs_prives
import tickets_discord as tk
import verif_discord

TMP = Path(tempfile.mkdtemp())
als.ETAT_FICHIER = TMP / "alertes_subs.json"
als.CONFIG_FICHIER = TMP / "alertes_subs_config.json"
als.PAUSE_ENVOI_S = 0
fans_subs.ETAT_FICHIER = TMP / "fans_subs.json"
subs_prives.passage = lambda *a, **kw: {}      # a ses propres tests (tests_subs_prives)
OK = KO = 0


def verifier(nom, cond, detail=""):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ok    " if cond else "  ECHEC ") + nom + ("" if cond else f"  -> {detail}"))


G = als.GID
LIENS, TICKETS, MP, SALONS, POSTES = {}, {}, {}, {}, []
PANNE = {"mypuls": False, "salons": 200, "post": 200}
VIEUX = time.time() - 30 * 86400


def va(uid, c, pseudo, salon=True, quand=VIEUX, **fiche):
    LIENS[f"{G}:{uid}"] = {"numero": int(uid), "pseudo": pseudo, "quand": quand, "actif": None,
                           "tracking": f"https://onlyfans.com/liasxcret/c{c}", **fiche}
    if salon:
        TICKETS[f"{G}:{uid}"] = {"salon": f"9{uid}"}
        SALONS[f"9{uid}"] = {"id": f"9{uid}", "name": f"va-{uid}", "permission_overwrites": [
            {"id": G, "type": 0, "allow": "0", "deny": "1024"}, {"id": uid, "type": 1, "allow": "125952", "deny": "0"}]}


def compteur(c, total, nom, periode=None, page="liasxcret"):
    MP[f"{page}/c{c}"] = {"subs_total": total, "subs": total if periode is None else periode, "nom": nom}


def faux_mypuls(du, au, forcer=False):
    return (None, "HTTP 500") if PANNE["mypuls"] else ({k: dict(v) for k, v in MP.items()}, "")


def faux_api(methode, chemin, **kw):
    if methode == "GET":
        return PANNE["salons"], [dict(c) for c in SALONS.values()]
    # au moment de l'envoi, le compteur doit DEJA etre sur le disque
    POSTES.append((chemin, kw["json"], json.loads(als.ETAT_FICHIER.read_text())["vus"]))
    return PANNE["post"], {"id": "1"}


liens_va._etat = lambda: {"liens": LIENS}
tk._etat = lambda: {"tickets": TICKETS}
pod._lire_mypuls = faux_mypuls
FANS, LUS = [], []


def fan(n, pseudo, c, il_y_a=3600):
    quand = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - il_y_a))
    FANS.append({"fan_id": n, "pseudo": pseudo, "tracking_code": c, "subscribed_at": quand})


def faux_api_get(chemin, params=None):
    LUS.append((chemin, params))
    return {"ok": False, "error": "HTTP 503"} if PANNE.get("fans") else {
        "ok": True, "data": {"data": [dict(x) for x in FANS], "pagination": {"has_more": False}}}


mypuls.api_get = faux_api_get
verif_discord.api = faux_api

va("101", 1, "alpha")
va("102", 2, "beta")
va("103", 3, "gamma", salon=False)
compteur(1, 40, "Instagram VA 101 @alpha", 12)
compteur(2, 7, "Instagram VA 102 @beta", 0)
compteur(3, 5, "Instagram VA 103 @gamma")

print("— premier passage et mode essai")
verifier("sans reglage : mode essai", als.mode() == "essai")
PANNE["fans"] = True
verifier("abonnes jamais lus : inconnu, pas une liste vide", fans_subs.lire() is None and not fans_subs.ETAT_FICHIER.exists())
PANNE["fans"] = False
als.ouvrir("en_ligne")
b = als.tour()
verifier("premier passage : tout enregistre, rien envoye", b["ok"] and b["premier"] and not POSTES and b["annonces"] == 0, b)
verifier("rien de neuf : rien d'envoye", not als.tour()["annonces"] and not POSTES)
als.ouvrir("essai")
compteur(1, 41, "Instagram VA 101 @alpha", 13)
b = als.tour()
verifier("essai : compte, note au journal, rien envoye",
         b["subs"] == 1 and not POSTES and als._etat()["journal"][-1]["mode"] == "essai", b)
als.ouvrir("en_ligne")
verifier("passage en ligne : les subs de l'essai ne partent pas", not als.tour()["annonces"] and not POSTES)

q0 = pod.saison_en_cours()[0].isoformat()
print("— les annonces")
compteur(1, 42, "Instagram VA 101 @alpha", 14)
als.tour()
verifier("un sub : un message, dans SON salon", len(POSTES) == 1 and POSTES[0][0] == "/channels/9101/messages", POSTES)
texte = POSTES[0][1]["content"]
verifier("le texte", texte == "💸 <@101> Tu viens de faire un sub ! **+1 $**\n👥 **14 subs** sur cette paie\n"
         "💰 Solde : **14 $**", texte)
page = stats_va.paie_au_sub(G, "101", q0, pod._aujourdhui().isoformat())
verifier("subs et solde : ceux de sa page et des comptes", f"**{page['subs']} subs**" in texte
         and f"Solde : **{als.montant(page['gagne'])}**" in texte, page)
verifier("seul le VA est mentionne", POSTES[0][1]["allowed_mentions"] == {"parse": [], "users": ["101"]})
verifier("compteur ecrit AVANT l'envoi (un redemarrage ne double pas)", POSTES[0][2]["liasxcret/c1"] == 42)
als.tour()
verifier("relu : pas deux fois le meme sub", len(POSTES) == 1)
compteur(1, 45, "Instagram VA 101 @alpha", 17)
als.tour()
verifier("trois d'un coup : trois messages d'un dollar",
         [p[1]["content"].split("\n")[0] for p in POSTES[1:]] == ["💸 <@101> Tu viens de faire un sub ! **+1 $**"] * 3, POSTES[1:])
verifier("le total et le solde montent de message en message", [p[1]["content"].split("\n")[1:] for p in POSTES[1:]] == [
    [f"👥 **{n} subs** sur cette paie", f"💰 Solde : **{n} $**"] for n in (15, 16, 17)], POSTES[1:])
verifier("chacun compte avant de partir", [p[2]["liasxcret/c1"] for p in POSTES[1:]] == [43, 44, 45])
compteur(1, 51, "Instagram VA 101 @alpha", 23)
als.tour()
verifier("six d'un coup : un seul message", len(POSTES) == 5
         and POSTES[-1][1]["content"] == "💸 <@101> Tu viens de faire 6 subs ! **+6 $**\n👥 **23 subs** sur cette paie\n💰 Solde : **23 $**",
         POSTES[-1])
verifier("chiffres illisibles : lignes omises, pas de zero", als.composer("1", 1, 1.1)["content"]
         == als.composer("1", 1, 1.1, 0, 0.0)["content"] == "💸 <@1> Tu viens de faire un sub ! **+1,10 $**")
verifier("solde seul illisible : le total reste", als.composer("1", 1, 1.0, 1)["content"].endswith("**1 sub** sur cette paie"))

print("— le prix vient de la grille")
compteur(1, 1246, "Instagram VA 101 @alpha", 1201)
als.tour()
attendu = als.montant(1195 * stats_va.prix_du_sub(1201, G, q0))
verifier("au palier de sa quinzaine", f"**+{attendu}**" in POSTES[-1][1]["content"], POSTES[-1][1]["content"])
compteur(1, 1247, "Instagram VA 101 @alpha", 1202)
verifier("la page change de palier : le solde la suit", als._paie("101") == (1202, round(1202 * stats_va.prix_du_sub(1202, G, q0), 2)))
compteur(1, 1246, "Instagram VA 101 @alpha", 1201)
LIBRE = "2027-01-01"                # une quinzaine a la grille normale, sans prix unique
seuil = next(n for n in range(2, 5000) if stats_va.prix_du_sub(n, G, LIBRE) != stats_va.prix_du_sub(n - 1, G, LIBRE))
p0, p1 = stats_va.prix_du_sub(seuil - 1, G, LIBRE), stats_va.prix_du_sub(seuil, G, LIBRE)
gagne = round((seuil + 1) * p1, 2)
verifier("palier franchi entre deux messages : chaque solde est celui de la page a ce moment",
         [als.etape(seuil + 1, gagne, i, LIBRE) for i in (2, 1, 0)]
         == [(seuil - 1, round((seuil - 1) * p0, 2)), (seuil, round(seuil * p1, 2)), (seuil + 1, gagne)])
verifier("paie que la grille n'explique pas : solde seulement au dernier", [als.etape(12, 99.0, i, LIBRE) for i in (1, 0)]
         == [(11, None), (12, 99.0)])
verifier("subs de la quinzaine d'avant : ni total ni solde", als.etape(1, 1.0, 2, LIBRE) == (None, None)
         and als.etape(None, None, 0, LIBRE) == (None, None))
verifier("montants a la francaise", [als.montant(x) for x in (1.0, 1.1, 3.3000000000000003, 2)] == ["1 $", "1,10 $", "3,30 $", "2 $"])

print("— ce qui ne declenche rien")
n = len(POSTES)
compteur(1, 1240, "Instagram VA 101 @alpha")
als.tour()
compteur(1, 1246, "Instagram VA 101 @alpha")
als.tour()
verifier("compteur qui baisse puis remonte", len(POSTES) == n)
compteur(2, 9, "Instagram VA 102 @beta")
PANNE["mypuls"] = True
verifier("MyPuls en panne", not als.tour()["ok"] and len(POSTES) == n)
PANNE["mypuls"], PANNE["salons"] = False, 503
verifier("Discord en panne", not als.tour()["ok"] and len(POSTES) == n)
PANNE["salons"] = 200
als.tour()
verifier("la panne passee, les subs sont annonces", len(POSTES) == n + 2 and "<@102>" in POSTES[-1][1]["content"])
garde = MP.pop("liasxcret/c2")
als.tour()
MP["liasxcret/c2"] = garde
als.tour()
verifier("tracking absent d'une lecture puis revenu", len(POSTES) == n + 2)
MP["liasxcret/c2"]["subs_total"] = None
als.tour()
MP["liasxcret/c2"] = garde
als.tour()
verifier("compteur illisible n'est pas zero", len(POSTES) == n + 2)

print("— envoi refuse")
PANNE["post"] = 429
compteur(2, 10, "Instagram VA 102 @beta")
als.tour()
PANNE["post"] = 200
k = len(POSTES)
als.tour()
verifier("limite Discord : repris au passage suivant", len(POSTES) == k + 1)
PANNE["post"], k = 429, len(POSTES)
compteur(2, 12, "Instagram VA 102 @beta")
als.tour()
verifier("bloque au premier des deux : l'autre n'est pas tente", len(POSTES) == k + 1)
PANNE["post"] = 200
als.tour()
verifier("... et les deux partent ensuite", len(POSTES) == k + 3 and als._etat()["vus"]["liasxcret/c2"] == 12)
PANNE["post"] = 0
compteur(2, 13, "Instagram VA 102 @beta")
b = als.tour()
PANNE["post"] = 200
k = len(POSTES)
als.tour()
verifier("reponse douteuse : compte perdu, jamais renvoye", b["perdus"] == 1 and len(POSTES) == k, b)

print("— les VA non relies sont dits")
r = als._etat()["non_relies"]
verifier("sans salon : signale", r == [{"va": 103, "pseudo": "gamma", "pourquoi": "pas de salon privé"}], r)
compteur(3, 8, "Instagram VA 103 @gamma")
b = als.tour()
verifier("ses subs sont comptes comme non annonces", b["perdus"] == 3 and b["non_relies"] == 1, b)
va("103", 3, "gamma")
k = len(POSTES)
als.tour()
verifier("salon ouvert ensuite : pas d'avalanche d'anciens subs", len(POSTES) == k)
del SALONS["9103"]
va("104", 4, "delta")
SALONS["9104"]["permission_overwrites"][1]["id"] = "999"
va("105", 5, "epsilon")
va("106", 6, "zeta")
compteur(6, 50, "VA_MARKETING")
va("107", 7, "eta")
va("108", 7, "theta")
compteur(7, 3, "eta theta")
compteur(4, 2, "delta")
TICKETS[f"{G}:109"] = {"salon": "9109"}
als.tour()
pq = {x["va"]: x["pourquoi"] for x in als._etat()["non_relies"]}
verifier("chaque raison est dite", pq == {
    103: "salon privé supprimé", 104: "le VA n'a pas accès à son salon", 105: "tracking inconnu de MyPuls",
    106: "tracking au nom de quelqu'un d'autre", 107: "tracking partagé entre plusieurs VA",
    108: "tracking partagé entre plusieurs VA"}, pq)
verifier("ticket sans lien compte", als._etat()["sans_lien"] == 1)
compteur(6, 50, "Instagram VA 106 @zeta")
k = len(POSTES)
als.tour()
verifier("tracking renomme a son nom : ses anciens subs ne partent pas", len(POSTES) == k)
compteur(6, 51, "Instagram VA 106 @zeta")
als.tour()
verifier("… mais le suivant oui", len(POSTES) == k + 1)
TICKETS[f"{G}:101"]["parti"] = {"quand": 1}
compteur(1, 1300, "Instagram VA 101 @alpha")
b = als.tour()
verifier("VA parti : rien, et pas une anomalie", len(POSTES) == k + 1 and 101 not in {x["va"] for x in als._etat()["non_relies"]})

print("— un nouveau VA")
va("120", 20, "nouveau", quand=time.time() + 5)
als.tour()
compteur(20, 1, "Instagram VA 120 @nouveau")
k = len(POSTES)
als.tour()
verifier("lien cree apres le demarrage : son tout premier sub est annonce",
         len(POSTES) == k + 1 and "<@120> Tu viens de faire un sub" in POSTES[-1][1]["content"])
va("121", 21, "ancien")
compteur(21, 80, "Instagram VA 121 @ancien")
als.tour()
verifier("vieux lien vu pour la premiere fois : ses 80 subs ne partent pas", len(POSTES) == k + 1)
LIENS[f"{G}:120"]["anciens_trackings"] = ["https://onlyfans.com/emy.brw/c9"]
compteur(9, 30, "Instagram VA 120 @nouveau", page="emy.brw")
als.tour()
verifier("ancien tracking d'un VA : son passe non plus", len(POSTES) == k + 1)

print("— le fan")
d = als._etat()
d.pop("rangs", None)
als._ecrire(d)
als.tour()
verifier("repere des fans ecrit des le premier passage, meme sans sub", "rangs" in json.loads(als.ETAT_FICHIER.read_text()))
d = als._etat()
d["rangs"]["liasxcret/c20"] = [1, time.time()]     # son premier sub, annonce plus haut sans nom
als._ecrire(d)
LUS.clear()
k = len(POSTES)
n20 = MP["liasxcret/c20"]["subs_total"]


def sub(plus, *fs):
    global n20
    n20 += plus
    compteur(20, n20, "Instagram VA 120 @nouveau")
    for f in fs:
        fan(*f)
    als.tour()
    return [p[1]["content"] for p in POSTES[-plus:]] if plus else []


# deux subs deja annonces sans nom : n20 en a compte 1, sans fan
t = sub(1, (1, "tard_venu", "c20", 9000), (2, "bob_x", "c20"))
verifier("montre par defaut, celui de ce rang", "👤 Fan : **@bob\\_x**\n👥" in t[0], t)
als.montrer_fans(False)
verifier("eteindre le fan ne coupe pas l'envoi", not als.fans_montres() and als.mode() == "en_ligne")
als.ouvrir("en_ligne")
verifier("regler l'envoi garde ce choix", not als.fans_montres())
t = sub(1, (30, "cache", "c20"))
verifier("eteint : pas de ligne fan", "Fan" not in t[0], t)
als.montrer_fans()
t = sub(1, (3, "carl_99", "c20"), (4, "autre", "c21"), (5, "sans_code", None))
verifier("le fan de CE lien, pseudo echappe", "👤 Fan : **@carl\\_99**\n" in t[0], t)
t = sub(1)
verifier("fan pas encore connu : pas de ligne, aucun nom devine", "Fan" not in t[0], t)
t = sub(1, (6, "du_precedent", "c20"), (7, "@everyone", "c20"))
verifier("arrive trop tard : pas colle au sub suivant", "du\\_precedent" not in t[0] and "👤 Fan : **@everyone**" in t[0], t)
verifier("le fan d'un autre VA n'est jamais montre", not any("autre" in p[1]["content"] for p in POSTES))
verifier("personne d'autre que le VA n'est notifie", POSTES[-1][1]["allowed_mentions"] == {"parse": [], "users": ["120"]})
PANNE["post"] = 429
sub(1, (8, "retente", "c20"))
PANNE["post"] = 200
als.tour()
verifier("limite Discord : le fan n'est pas perdu", "@retente" in POSTES[-1][1]["content"], POSTES[-1])
PANNE["fans"] = True
t = sub(1)
PANNE["fans"] = False
verifier("abonnes illisibles : annonce quand meme, sans fan", "Fan" not in t[0], t)
fan(9, "vieux_client", "c20", 5 * 86400)
als.tour()
verifier("un ancien abonne qui achete n'est pas un nouveau sub", "vieux_client" not in fans_subs.ETAT_FICHIER.read_text())
verifier("une seule lecture des abonnes par tour", len(LUS) > 1 and all(p["page"] == 1 and p["updated_since"] for _c, p in LUS))
als.montrer_fans(False)
k = len(POSTES)

print("— l'etat")
ecrire = als.safe_json.write
als.safe_json.write = lambda *a, **kw: False
compteur(20, n20 + 1, "Instagram VA 120 @nouveau")
try:
    als.tour()
    leve = False
except RuntimeError:
    leve = True
als.safe_json.write = ecrire
verifier("etat non ecrit : aucun envoi", leve and len(POSTES) == k)
print("— l'interrupteur")
# La copie de secours (.prev) dit « en_ligne », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.


def config(contenu, copie):
    for _ in range(2):
        als.safe_json.write(als.CONFIG_FICHIER, copie)
    als.CONFIG_FICHIER.unlink() if contenu is None else als.CONFIG_FICHIER.write_text(contenu, encoding="utf-8")


CASSES = (("efface", None), ("abime", '{"mode": "en_ligne"'), ("vide", ""), ("liste", '["en_ligne"]'),
          ("mode d'un autre type", '{"mode": ["en_ligne"]}'), ("mot inconnu", '{"mode": "Reel"}'))
for cas, contenu in CASSES:
    config(contenu, {"mode": "en_ligne"})
    lus = [als.mode() for _ in range(2)]
    verifier(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
    # le choix du fan est lu a chaque tour, dans le MEME fichier : il ne doit rien rallumer
    config(contenu, {"mode": "en_ligne"})
    als.fans_montres()
    verifier(f"... et lire le choix du fan ne reecrit rien ({cas})", als.mode() == "essai" and (
        not als.CONFIG_FICHIER.exists() if contenu is None else als.CONFIG_FICHIER.read_text(encoding="utf-8") == contenu))
    config(contenu, {"mode": "en_ligne"})
    als.montrer_fans(False)
    verifier(f"... et changer ce choix non plus ({cas})", als.mode() == "essai" and not als.fans_montres())
config(None, {"mode": "en_ligne", "fans": False})
verifier("efface : le choix du fan, lui, est repris de la copie", not als.fans_montres() and als.mode() == "essai")
k, j = len(POSTES), len(als._etat()["journal"])
b = als.tour()                      # le sub que l'essai precedent n'a pas pu ecrire
verifier("efface : un tour entier avec un nouveau sub n'envoie rien", b["ok"] and b["subs"] == 1 and len(POSTES) == k
         and als._etat()["journal"][-1]["mode"] == "essai" and not als.CONFIG_FICHIER.exists(), (b, len(POSTES) - k))
for mot, attendu in (("en_ligne", "en_ligne"), ("reel", "en_ligne"), ("essai", "essai")):
    config(json.dumps({"mode": mot}), {"mode": "essai" if attendu == "en_ligne" else "en_ligne"})
    verifier(f"fichier sain qui dit {mot} : {attendu}", als.mode() == attendu, als.mode())
config('{"mode": "reel", "fans": false}', {"mode": "essai"})
k = len(POSTES)
compteur(20, n20 + 2, "Instagram VA 120 @nouveau")
als.tour()
verifier("avec le mot reel, le sub suivant part", len(POSTES) == k + 1, len(POSTES) - k)

verifier("aucun revenu dans les messages", all("revenu" not in p[1]["content"] and "net" not in p[1]["content"] for p in POSTES))

print(f"\n{OK} OK / {KO} ECHEC(S)")
raise SystemExit(1 if KO else 0)
