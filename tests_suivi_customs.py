# -*- coding: utf-8 -*-
"""Suivi des customs. Discord est faux, rien dans data/.
    python tests_suivi_customs.py
"""
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import demandes_custom as dc
import pointage_discord as pt
import safe_json
import suivi_customs as sc
import verif_discord as vd

OK, KO = 0, []


def check(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


D = Path(tempfile.mkdtemp())
dc.FICHIER_ETAT, sc.ETAT, sc.REGLAGES, sc.JOURNAL = (D / f"{n}.json" for n in ("dc", "etat", "reglages", "essai"))
safe_json.write(str(dc.FICHIER_ETAT), {"salons": {"categorie": "1", "outils": "2", "cat_customs": "3", "customs": "10"}, "messages": {"bouton": "5"}})
ROLES = {"1": "BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF"}
APPELS, REFUS, HISTORIQUE, SUIV = [], {}, [], [500]


def api(m, c, json=None):
    APPELS.append((m, c, json))
    for (rm, bout), code in REFUS.items():
        if rm == m and bout in c:
            return code, None
    if m == "GET":
        return 200, HISTORIQUE if "messages?limit" in c else {"id": "777"}
    SUIV[0] += 1
    return 200, {"id": str(SUIV[0])}


FOND = []
pt._api, pt.guilde, pt.roles, vd._EN_FOND = api, lambda: "42", lambda force=False: ROLES, FOND.append


def vider():
    while FOND:
        FOND.pop(0)()


def ecrits():
    return [a for a in APPELS if a[0] != "GET"]


def demander(modele="Emma MYM", fan="Chris @chris_93", paye="200", par="9"):
    ch = {"fan": fan, "prix": "400", "paye": paye, "duree": "10 minutes", "details": "Détail"}
    r = dc.traiter({"type": 5, "message": {"flags": 64}, "member": {"user": {"id": par}, "roles": ["5"], "permissions": "0"},
                    "data": {"custom_id": f"cst:envoi:{modele}", "components": [{"component": {"custom_id": k, "value": v}} for k, v in ch.items()]}})
    mid = str(SUIV[0])
    vider()
    return r, mid


def clic(mid, action, par="8", roles=("5",), **msg):
    r = dc.traiter({"type": 3, "message": {"id": mid, "flags": 0, **msg}, "data": {"custom_id": f"cst:suivi:{action}"},
                    "member": {"user": {"id": par}, "roles": list(roles), "permissions": "0"}})
    return r


def boutons(corps):
    return [b["custom_id"].split(":")[-1] for b in corps["components"][0]["components"]]


# ── essai : le defaut ──
check("sans fichier : essai, 3 jours", sc.mode() == "essai" and sc.jours() == 3)
# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        safe_json.write(sc.REGLAGES, {"mode": "reel"})
    sc.REGLAGES.unlink() if contenu is None else sc.REGLAGES.write_text(contenu, encoding="utf-8")
    lus = [sc.mode() for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2)
safe_json.write(sc.REGLAGES, {"mode": "reel"})
check("fichier sain qui dit reel : reel", sc.mode() == "reel")
for f in sc.REGLAGES.parent.glob(sc.REGLAGES.name + "*"):
    f.unlink()
safe_json.write(str(sc.REGLAGES), {"mode": "autre", "jours": "x"})
check("reglage illisible : essai, 3 jours", sc.mode() == "essai" and sc.jours() == 3)
r, a = demander()
check("essai : la demande part comme avant, seule", len(ecrits()) == 1 and "components" not in APPELS[0][2]
      and APPELS[0][2]["embeds"] == [{"description": "Demandé par <@9>", "color": dc.ROSE}] and "✅" in r["data"]["content"])
c = sc.etat()["customs"][a]
check("elle est retenue", c["modele"] == "Emma MYM" and c["fan"] == "Chris @chris_93" and c["paye"] and sc.ou_en_est(c) == "demande" and c["histo"][0]["par"] == "9")
clic(a, "recu"); vider()
sc.un_tour(datetime.now(pt._zone()).replace(hour=15) + timedelta(days=9))
j = safe_json.load(str(sc.JOURNAL), default=[])
check("essai : tout le reste au journal, rien sur Discord", len(ecrits()) == 1 and {"« Reçu » à 9", "tableau", "mettre à jour la demande", "rappel MYM"} <= {x["quoi"] for x in j})
n = len(j); sc.un_tour(datetime.now(pt._zone()).replace(hour=15) + timedelta(days=9))
check("essai : un passage pour rien n'ajoute rien", len(safe_json.load(str(sc.JOURNAL), default=[])) == n)

# ── reel ──
sc.safe_json.write(str(sc.ETAT), {})
safe_json.write(str(sc.REGLAGES), {"mode": "reel", "jours": 3})
APPELS.clear()
r, a = demander()
corps = next(x[2] for x in APPELS if x[1] == "/channels/10/messages")
check("reel : trois etapes et annuler", boutons(corps) == ["envoye", "recu", "livre", "annule"])
check("le texte pour la model ne bouge pas", corps["content"].startswith("Modèle : Emma MYM\nFan : Chris @chris_93\nPrix : 400 €") and "Demandé par <@9>" in corps["embeds"][0]["description"])
s = next(x[2] for x in APPELS if x[1] == "/guilds/42/channels")
check("le salon du tableau, vu des responsables seulement", s["name"] == sc.SALON and s["parent_id"] == "3" and s["permission_overwrites"][0]["deny"] == str(pt.VIEW)
      and {o["id"] for o in s["permission_overwrites"][2:]} == {"1", "3", "4", "5"})
check("un chatteur ne peut pas cliquer", "managers" in clic(a, "envoye", roles=("11",))["data"]["content"] and sc.ou_en_est(sc.etat()["customs"][a]) == "demande")
APPELS.clear()
r = clic(a, "envoye")
check("clic : le message se modifie sur place, sans toucher au texte", r["type"] == 7 and "content" not in r["data"] and "Envoyé à la model" in r["data"]["embeds"][0]["title"]
      and "<@8>" in r["data"]["embeds"][0]["description"] and boutons(r["data"]) == ["recu", "livre", "retour", "annule"])
check("la reponse n'attend pas Discord", not APPELS and len(FOND) == 1)
vider()
check("le tableau suit, sans deuxieme message", [x[0] for x in ecrits()] == ["PATCH"])
APPELS.clear(); clic(a, "recu"); vider()
dm = next((x[2]["content"] for x in ecrits() if x[2] and "content" in x[2]), "")
check("Reçu : celui qui a demandé est prevenu", ecrits()[0][2] == {"recipient_id": "9"} and "Emma MYM" in dm and f"/42/10/{a}" in dm)
check("aucun montant hors de la demande", not any("400" in repr(x[2]) or "€" in repr(x[2]) for x in ecrits()))
APPELS.clear(); clic(a, "recu", par="7"); vider()
check("deuxieme clic pareil : rien ne double", not ecrits() and len(sc.etat()["customs"][a]["histo"]) == 3)
clic(a, "envoye"); check("une etape passee ne revient pas par un vieux bouton", sc.ou_en_est(sc.etat()["customs"][a]) == "recu")
APPELS.clear(); r = clic(a, "livre"); vider()
check("livre : plus que le retour", boutons(r["data"]) == ["retour"] and "Rien en attente" in ecrits()[-1][2]["embeds"][0]["description"] and "1 livré ce" in ecrits()[-1][2]["embeds"][0]["footer"]["text"])
APPELS.clear(); clic(a, "retour"); vider()
check("retour : reçu, sans prevenir une deuxieme fois", sc.ou_en_est(sc.etat()["customs"][a]) == "recu" and not any("users/@me/channels" in x[1] for x in APPELS))
clic(a, "annule"); check("annule", sc.ou_en_est(sc.etat()["customs"][a]) == "annule"); vider()
check("bouton inconnu", "inconnu" in clic(a, "zzz")["data"]["content"] and "inconnu" in clic(a, "demande")["data"]["content"])
_, b = demander(par="8"); APPELS.clear(); clic(b, "recu"); vider()
check("il a demande et reçu lui-meme : pas de message", not any("users/@me" in x[1] for x in APPELS))
_, b2 = demander(); REFUS[("POST", "/users/@me/channels")] = 403; clic(b2, "recu"); vider(); REFUS.clear()
check("prives fermes : ecrit sur la demande", "message privé" in ecrits()[-2][2]["embeds"][0]["description"] or "message privé" in ecrits()[-1][2]["embeds"][0]["description"])

# ── clic sur une demande inconnue, reprise des anciennes ──
vieux = {"id": "77", "content": dc.texte("Lola OF", {"fan": "Zed @zed", "prix": "50", "paye": "0", "duree": "2", "details": "x"}), "author": {"bot": True},
         "timestamp": "2026-12-26T10:00:00.000000+00:00", "embeds": [{"description": "Demandé par <@6>"}]}
r = clic("77", "envoye", **{k: v for k, v in vieux.items() if k != "id"}); vider()
check("clic sur une demande inconnue : relue dans son message", r["type"] == 7 and sc.etat()["customs"]["77"]["histo"][0]["par"] == "6" and not sc.etat()["customs"]["77"]["paye"])
check("message qui n'est pas une demande", "introuvable" in clic("78", "envoye", content="bonjour")["data"]["content"])
safe_json.write(str(sc.ETAT), {})
HISTORIQUE[:] = [vieux, {**vieux, "id": "79", "author": {"bot": False}}, {"id": "80", "content": "autre", "author": {"bot": True}}]
sc._RELIRE["a_faire"] = True
midi = datetime.now(pt._zone()).replace(hour=15)
APPELS.clear(); sc.un_tour(midi)
check("les anciennes sont reprises, avec leurs boutons", list(sc.etat()["customs"]) == ["77"] and any(x[0] == "PATCH" and x[1].endswith("/10/messages/77") for x in APPELS))
check("sans rappel immediat", not any("⏳" in str((x[2] or {}).get("content")) for x in APPELS))
n = len(ecrits()); sc.un_tour(midi)
check("deuxieme passage : rien", len(ecrits()) == n)

# ── rappels ──
APPELS.clear(); check("2 jours : pas encore", sc.rappeler(midi + timedelta(days=2)) == [])
check("la nuit : pas de rappel", sc.rappeler(midi.replace(hour=3) + timedelta(days=5)) == [])
sc.rappeler(midi + timedelta(days=4))
m = next(x[2] for x in APPELS if x[0] == "POST")
check("3 jours : le role du bon marche, et lui seul", m["content"].startswith("<@&4>") and m["allowed_mentions"] == {"roles": ["4"], "parse": []} and "Lola OF" in m["content"])
check("pas deux fois le meme jour", sc.rappeler(midi + timedelta(days=4, hours=2)) == [])
APPELS.clear(); sc.rappeler(midi + timedelta(days=8))
check("3 jours plus tard : un nouveau remplace l'ancien", [x[0] for x in ecrits()] == ["POST", "DELETE"])
REFUS[("GET", "/messages/77")] = 404; APPELS.clear()
check("demande effacee de Discord : close, pas rappelee", sc.rappeler(midi + timedelta(days=12)) == [] and sc.ou_en_est(sc.etat()["customs"]["77"]) == "annule" and not ecrits())
REFUS.clear()

# ── pannes ──
_, e = demander(); APPELS.clear()
REFUS[("PATCH", "/messages/")] = 404; clic(e, "envoye"); vider(); REFUS.clear()
check("tableau efface a la main : repose", [x[0] for x in ecrits()] == ["PATCH", "POST"])
vrai, sc._changer = sc._changer, lambda f: 1 / 0
r, p = demander(); sc._changer = vrai
check("enregistrement rate : la demande est passee, a relire", "✅" in r["data"]["content"] and sc._RELIRE["a_faire"])
vrai, sc.message = sc.message, lambda c: 1 / 0
r, p = demander(); sc.message = vrai
check("boutons impossibles : la demande part quand meme, sans etre crue equipee", "✅" in r["data"]["content"] and not (sc.etat()["customs"][p].get("reel") or {}).get("boutons"))
check("paye : chiffre dans une phrase oui, « rien » non", sc._paye("200 en tips") and not sc._paye("rien") and not sc._paye("0"))

# ── le tableau ──
d = {"customs": {str(i): {"modele": "Emma MYM", "fan": "@everyone **x** " + "y" * 60, "paye": True, "bouge": 0,
                          "histo": [{"etat": "demande", "ts": time.time() - i * 86400, "par": "9"}]} for i in range(60)}}
t = sc.composer(d, time.time())["embeds"][0]
check("60 customs : dans la limite, le reste compte", len(t["description"]) < 4096 and "autre(s)" in t["description"] and t["title"].endswith("60"))
check("le plus vieux en haut, nom de fan sans mise en forme", "59 jours" in t["description"][:300] and "**x**" not in t["description"])

# ── relecture du 31/12 ──
def fiche(j, **k):
    ts = (midi - timedelta(days=j)).timestamp()
    return {"modele": "Emma MYM", "fan": "F", "paye": True, "bouge": ts, "histo": [{"etat": "demande", "ts": ts, "par": "9"}], **k}


safe_json.write(str(sc.ETAT), {"customs": {"901": fiche(2), "902": fiche(1)}})
REFUS[("PATCH", "/messages/901")] = 403; sc.un_tour(midi); REFUS.clear()
check("boutons refuses sur une demande : les autres les ont", (sc.etat()["customs"]["902"].get("reel") or {}).get("boutons") and not sc.etat()["customs"]["901"].get("reel"))
safe_json.write(str(sc.ETAT), {"salon": "20", "customs": {"901": fiche(3), "902": fiche(2)}})
sc.rappeler(midi); APPELS.clear(); sc.rappeler(midi + timedelta(days=1, minutes=1))
m = next(x[2]["content"] for x in APPELS if x[0] == "POST")
check("le rappel du lendemain garde celle de la veille, qu'il efface", "/901)" in m and "/902)" in m)
check("et rien le jour d'apres", sc.rappeler(midi + timedelta(days=2, minutes=2)) == [])
safe_json.write(str(sc.ETAT), {"customs": {"901": fiche(1)}}); APPELS.clear()
vrai, safe_json.write = safe_json.write, lambda p, *a, **k: False
sc.un_tour(midi); sc.un_tour(midi)
try:
    clic("901", "recu"); rate = False
except RuntimeError:
    rate = True                                         # la route repond « Erreur, réessaie »
safe_json.write = vrai
check("fichier non inscriptible : ni salon ni tableau en boucle, et le clic ne ment pas", not ecrits() and rate)
for abime in ({"customs": None}, {"customs": [], "tableau": None, "rappels": []}, {"customs": {"x": None, "y": {"histo": []}, "901": fiche(1)}}, []):
    safe_json.write(str(sc.ETAT), abime); sc._RELIRE["a_faire"] = False
    try:
        d = sc.etat(); sc.composer(d, time.time()); sc._en_cours(d)
        bon = set(d["customs"]) <= {"901"} and sc._RELIRE["a_faire"] == ("x" in ((abime or {}).get("customs") or {}))
    except Exception:                                   # noqa: BLE001
        bon = False
    check(f"fichier abime : {str(abime)[:40]}", bon)
sc.ETAT.write_text('{"customs": {"9', encoding="utf-8")
check("fichier coupe : la copie d'avant est reprise", isinstance(sc.etat()["customs"], dict))
ete = datetime(2026, 7, 1, 7, 59, tzinfo=pt._zone().__class__("UTC"))
safe_json.write(str(sc.ETAT), {"salon": "20", "customs": {"901": {**fiche(0), "bouge": ete.timestamp() - 9 * 86400}}})
check("heure de Paris : 9h59 non, 10h oui", sc.rappeler(ete) == [] and sc.rappeler(ete + timedelta(minutes=1)) == ["901"])

print(f"{OK} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
