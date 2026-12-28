# -*- coding: utf-8 -*-
"""Absences et retards annonces par les chatteurs. Discord est faux, rien dans data/.
    python tests_absences_chatteurs.py
"""
import json as js
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import absences_chatteurs as ab
import connexions_shifts as cs
import demandes_custom as dc
import fiches_chatteurs as fc
import pointage_discord as pt
import rapport_managers as rp
import safe_json
import suivi_shifts as sv
import verif_discord as vd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
ab.FICHIER_ETAT, dc.FICHIER_ETAT, pt.FICHIER_ETAT = tmp / "abs.json", tmp / "cst.json", tmp / "ptg.json"
pt.DOSSIER_JOURNAL, sv.ETAT, cs.ETAT = tmp / "pointage", tmp / "suivi.json", tmp / "cnx.json"
charger, poser = rp.charger, rp.poser_auto
rp.charger = lambda j, m, s, racine=None: charger(j, m, s, racine=tmp / "rapports")
rp.poser_auto = lambda j, m, s, v, racine=None: poser(j, m, s, v, racine=tmp / "rapports")
safe_json.write(str(dc.FICHIER_ETAT), {"salons": {"categorie": "OUT"}})
safe_json.write(str(pt.FICHIER_ETAT), {"salons": {"categorie": "PTG", "suivi_OF": "S1", "suivi_MYM": "S2"}})
ROLES = {"1": "BOSS", "3": "MANAGEW CHETTEW", "4": "MANAGER OF", "5": "MANAGER MYM", "11": "CHATTER OF", "12": "CHETTER MYM", "20": "20h-02h", "99": "VISITEUR"}
APPELS, MP = [], [200]


def api(m, c, **kw):
    APPELS.append((m, c, kw))
    if c == "/users/@me/channels":
        return 200, {"id": "MP"}
    if c == "/channels/MP/messages":
        return MP[0], {}
    return 200, {"id": str(500 + len(APPELS))}


REPONSES = []
pt._api, pt.guilde, pt.roles = api, lambda: "42", lambda force=False: ROLES
fc._telecharger = lambda p: b"image"
fc._apres = lambda charge, faire, rate: REPONSES.append(faire()["content"])
vd._EN_FOND = lambda f: f()

ab.installer()
crees = [k["json"] for m, c, k in APPELS if c.endswith("/channels")]
verifier("les demandes d'abord, puis le bouton", [(j["name"], j["parent_id"]) for j in crees] == [(ab.SALON_DEMANDES, "PTG"), (ab.SALON_BOUTON, "OUT")])
vus = [{o["id"] for o in j["permission_overwrites"] if o["type"] == 0 and o["id"] != "42"} for j in crees]
verifier("preuves : managers et boss seulement, jamais les chatteurs", vus[0] == {"1", "3", "4", "5"})
verifier("bouton : les chatteurs le voient", {"11", "12"} <= vus[1])
verifier("cache a tous les autres, personne n'ecrit", all(j["permission_overwrites"][0] == {"id": "42", "type": 0, "allow": "0", "deny": str(pt.VIEW)}
         and all(o["deny"] == str(pt.SEND) for o in j["permission_overwrites"][2:]) for j in crees))
n = len(APPELS); ab.installer()
verifier("deuxieme passage : rien", len(APPELS) == n)

T = pt._maintenant()
NUIT = datetime(2026, 12, 28, 23, 0, tzinfo=pt._zone())
opts = ab.shifts_possibles(["OF"], ["20-2"], NUIT)
verifier("ses shifts seulement, celui en cours d'abord", opts[0] == {"label": "Lundi 28/12 · 20h-02h", "value": "OF|2026-12-28|20-2"} and all(o["value"].endswith("20-2") for o in opts))
verifier("apres minuit : le shift de la veille y est encore", ab.shifts_possibles(["OF"], ["20-2"], NUIT + timedelta(hours=2))[0]["value"] == "OF|2026-12-28|20-2")
verifier("deux equipes, sans horaire : 25 lignes au plus, valeurs uniques", len({o["value"] for o in ab.shifts_possibles(["OF", "MYM"], [], NUIT)}) == 25)


def clic(type_, cid, roles=("11", "20"), uid="7", ident="900", **data):
    return ab.traiter({"type": type_, "id": ident, "data": {"custom_id": cid, **data},
                       "member": {"nick": "Yelian", "user": {"id": uid}, "roles": list(roles), "permissions": "0"}})


f = clic(3, "abs:nouveau")
lib = [c["component"]["custom_id"] for c in f["data"]["components"]]
verifier("un formulaire de 5 cases, preuve comprise", f["type"] == 9 and lib == ["type", "shift", "arrivee", "motif", "preuve"]
         and all(len(c["label"]) <= 45 for c in f["data"]["components"]) and len(f["data"]["title"]) <= 45)
verifier("sans role : refuse", clic(3, "abs:nouveau", ("99",))["type"] == 4)
verifier("un autre module : None", clic(3, "cst:nouveau") is None)

JOUR, SH = ab.shifts_possibles(["OF"], ["20-2"])[0]["value"].split("|")[1:]


def envoi(type_="retard", ident="900", motif="Panne de courant @everyone", preuve=("1",), taille=10, uid="7", shift=None, arrivee="21h15"):
    APPELS.clear(); REPONSES.clear()
    v = {"type": [type_], "shift": [shift or f"OF|{JOUR}|{SH}"], "arrivee": arrivee, "motif": motif, "preuve": list(preuve)}
    return clic(5, "abs:envoi", ident=ident, uid=uid, components=[{"type": 18, "component": {"custom_id": k, ("values" if isinstance(x, list) else "value"): x}} for k, x in v.items()],
                resolved={"attachments": {"1": {"url": "u", "filename": "p.png", "size": taille, "content_type": "image/png"}}})


safe_json.write(str(sv.ETAT), {"shifts": {f"{JOUR}|OF|{SH}": {"attendus": [{"nom": "Yelian", "did": "7"}, {"nom": "Lamar", "did": "8"}], "cree": 0}}})
r = envoi()
post = next(k for m, c, k in APPELS if m == "POST" and k.get("files"))
msg = js.loads(post["data"]["payload_json"])
verifier("la preuve part avec la demande, sans mention", post["files"]["files[0]"][1] == b"image" and "@" not in msg["embeds"][0]["description"] and msg["allowed_mentions"] == {"parse": []})
verifier("deux boutons", [b["custom_id"] for b in msg["components"][0]["components"]] == ["abs:ok:900", "abs:non:900"])
verifier("le chatteur lit que c'est envoye", r["type"] == 5 and REPONSES[0].startswith("✅"))
verifier("la preuve n'est pas gardee sur le site", "p.png" not in ab.FICHIER_ETAT.read_text())
envoi(ident="901", preuve=()); verifier("sans preuve : rien n'est envoye", "preuve" in REPONSES[0] and "901" not in ab.etat()["demandes"])
envoi(ident="902", taille=fc.DOC_OCTETS + 1); verifier("trop lourd : dit", "trop lourd" in REPONSES[0] and "902" not in ab.etat()["demandes"])
verifier("une equipe qui n'est pas la sienne : refuse", envoi(ident="903", shift=f"MYM|{JOUR}|{SH}")["type"] == 4)

# ─── decider ───
verifier("un chatteur ne valide pas", "managers" in clic(3, "abs:ok:900")["data"]["content"] and ab.etat()["demandes"]["900"]["statut"] == "attente")
verifier("un manager ne decide pas pour lui-meme", "propre" in clic(3, "abs:ok:900", ("4",))["data"]["content"])
APPELS.clear(); r = clic(3, "abs:ok:900", ("4",), "50")
mps = lambda: [k["json"]["content"] for m, c, k in APPELS if c == "/channels/MP/messages"]      # noqa: E731
verifier("valide par un manager, avec un MP", r["type"] == 7 and "Validé" in r["data"]["embeds"][0]["title"] and "validé" in mps()[0])
APPELS.clear(); clic(3, "abs:ok:900", ("5",), "51"); verifier("deuxieme clic : pas de deuxieme MP", not mps())
bts = lambda r: [b["custom_id"] for b in r["data"]["components"][0]["components"]]      # noqa: E731
champ = lambda r: {x["name"]: x["value"] for x in r["data"]["embeds"][0]["fields"]}      # noqa: E731
verifier("decide : plus qu'un bouton, et qui a decide", bts(r) == ["abs:modif:900"] and champ(r)["Décidé par"] == "<@50>")
r = clic(3, "abs:non:900", ("4",), "50")
verifier("un vieux bouton Refuser : le message se remet a jour, rien ne change", r["type"] == 7 and bts(r) == ["abs:modif:900"] and ab.etat()["demandes"]["900"]["statut"] == "ok")


def pourquoi(cid, texte, roles=("4",), uid="50", **choix):
    APPELS.clear()
    return clic(5, cid, roles, uid, components=[{"type": 18, "component": {"custom_id": k, "values": [v]}} for k, v in choix.items()]
                + [{"type": 18, "component": {"custom_id": "pourquoi", "value": texte}}])


verifier("refus arrive trop tard : dit, rien ne change", "Déjà décidé" in pourquoi("abs:refus:900", "x")["data"]["content"] and ab.etat()["demandes"]["900"]["statut"] == "ok" and not mps())
verifier("modifier : les BOSS seulement", "BOSS" in clic(3, "abs:modif:900", ("4",), "50")["data"]["content"] and "BOSS" in pourquoi("abs:change:900", "Non", decision="non")["data"]["content"] and ab.etat()["demandes"]["900"]["statut"] == "ok")
r = clic(3, "abs:modif:900", ("1",), "1")
verifier("modifier ouvre un formulaire, la decision actuelle cochee", r["type"] == 9 and r["data"]["custom_id"] == "abs:change:900"
         and [o["value"] for o in r["data"]["components"][0]["component"]["options"] if o["default"]] == ["ok"] and all(len(c["label"]) <= 45 for c in r["data"]["components"]))
change = lambda texte, d: pourquoi("abs:change:900", texte, ("1",), "1", decision=d)      # noqa: E731
verifier("refus sans raison : rien", change("  ", "non")["type"] == 4 and ab.etat()["demandes"]["900"]["statut"] == "ok")
r = change("Prévenu trop tard", "non")
verifier("change en refus : la raison, qui avait decide, qui a modifie", champ(r).items() >= {"Pourquoi": "Prévenu trop tard", "Décidé par": "<@50>", "Modifié par": "<@1>"}.items()
         and "a changé" in mps()[0] and "refusé" in mps()[0] and "Prévenu trop tard" in mps()[0] and bts(r) == ["abs:modif:900"])
change("Prévenu trop tard", "non"); verifier("rien change : pas de MP", not mps())
MP[0] = 403; r = change("Prévenu trop tard", "ok")
verifier("MP fermes : ecrit sur la demande", any("fermés" in k["json"]["embeds"][0]["footer"]["text"] for m, c, k in APPELS if m == "PATCH" and "embeds" in k.get("json", {}) and "/messages/" in c and c.startswith(f"/channels/{ab.etat()['salons']['demandes']}/")))
verifier("revalide : l'ancienne raison s'efface", "Pourquoi" not in champ(r) and ab.etat()["demandes"]["900"]["refus"] == "")
MP[0] = 200
envoi(ident="904"); r = clic(3, "abs:non:904", ("4",), "50")
verifier("premier refus d'un manager : pourquoi, puis envoye", r["data"]["custom_id"] == "abs:refus:904" and pourquoi("abs:refus:904", " ")["type"] == 4
         and champ(pourquoi("abs:refus:904", "Trop tard"))["Pourquoi"] == "Trop tard" and "refusé" in mps()[0] and "changé" not in mps()[0])

# ─── l'heure d'arrivee ───
verifier("les heures ecrites comme ils les ecrivent", [ab.heure(t) for t in ("21h15", "21:15", "vers 21h", "9 h 05", "21", "0h30")] == ["21h15", "21h15", "21h00", "09h05", "21h00", "00h30"])
verifier("pas une heure", not any(ab.heure(t) for t in ("25h", "21h75", "30 min", "bientôt", "99", "2115")))
r = envoi(ident="905", arrivee="25h"); verifier("25h : refuse, rien n'est envoye", "25h" in r["data"]["content"] and "905" not in ab.etat()["demandes"])
envoi("absent", ident="906", arrivee="jamais"); verifier("absence : l'heure n'est pas demandee", ab.etat()["demandes"]["906"]["arrivee"] == "")
with ab._VERROU:
    d = ab.etat(); [d["demandes"].pop(k) for k in ("904", "906")]; ab._ecrire(d)

# ─── la raison dans le rapport des managers ───
X = {"type": "retard", "statut": "ok", "motif": "Panne"}
t = lambda vu, m="vu à 21h", fin=True, x=X: ab.traduire(vu, m, fin, x)["etat"]      # noqa: E731
verifier("retard valide : justifie", t("retard") == "retard_j")
verifier("prevenu d'un retard mais jamais venu : pas justifie", t("absent") == "absent")
A = {**X, "type": "absent"}
verifier("absence validee : justifiee, meme sans compte MyPuls relie", t("absent", x=A) == "absent_j" and t("", "non vérifiable : pas relié", False, A) == "absent_j")
verifier("absence validee, venu quand meme en retard ou a l'heure", t("retard", x=A) == "retard_j" and t("present", x=A) == "present")
verifier("en attente ou refuse : rien ne change", t("retard", x={**X, "statut": "attente"}) == "retard" and t("retard", x={**X, "statut": "non"}) == "retard")
deux = ab.traduire("retard_j", ab.traduire("retard", "vu à 21h", True, X)["motif"], True, X)
verifier("se rejoue sans empiler, et se defait", deux["motif"] == "vu à 21h" + ab.SEP + "Panne" and ab.traduire(deux["etat"], deux["motif"], True, None) == {"etat": "retard", "motif": "vu à 21h", "final": True})
poser(JOUR, "OF", SH, {"Yelian": {"etat": "retard", "motif": "1er message à 21h10", "final": True}, "Lamar": {"etat": "retard", "motif": "x", "final": True}}, racine=tmp / "rapports")
ab.appliquer(JOUR, "OF", SH)
c = rp.charger(JOUR, "OF", SH)["chatteurs"]
verifier("le rapport deja ecrit devient justifie, lui seul", c["Yelian"]["etat_auto"] == "retard_j" and "Panne de courant" in c["Yelian"]["auto_motif"] and c["Lamar"]["etat_auto"] == "retard")
change("Non", "non")
verifier("validation retiree : redevient non justifie", rp.charger(JOUR, "OF", SH)["chatteurs"]["Yelian"]["etat_auto"] == "retard")

# ─── la raison dans le suivi ───
J = "2026-12-28"
F = {"attendus": [{"nom": "Yelian", "did": "7"}, {"nom": "Lamar", "did": "8"}], "cree": 0}
D = lambda **k: {"7": {"type": "absent", "statut": "ok", "motif": "Hôpital", **k}}      # noqa: E731
def suivi(dem, h, evts=(), jour=28):
    return sv.composer("OF", J, "20-2", F, list(evts), {}, datetime(2026, 12, jour, h, 0, tzinfo=pt._zone()), dem)["embeds"][0]


e = suivi(D(), 22)
verifier("absence validee : la raison, et plus compte absent", "📝 **Yelian**" in e["description"] and "Hôpital" in e["description"] and "1 absent(s) · 1 justifié(s)" in e["footer"]["text"])
verifier("en attente : absent, mais il a prevenu", "a prévenu (absence), à valider" in suivi(D(statut="attente"), 22)["description"])
verifier("refuse : la raison du refus", "Trop tard" in suivi(D(statut="non", refus="Trop tard"), 22)["description"] and "2 absent(s)" in suivi(D(statut="non", refus="Trop tard"), 22)["footer"]["text"])
deb = datetime(2026, 12, 28, 21, 10, tzinfo=pt._zone()).timestamp()
ev = [{"ts": deb, "uid": "7", "nom": "Yelian", "action": "arrivee"}]
verifier("arrive en retard : la raison a cote", "de retard**" in suivi(D(type="retard"), 22, ev)["description"] and "**retard validé** : Hôpital" in suivi(D(type="retard"), 22, ev)["description"])
verifier("retard annonce, shift fini, jamais venu : absent", "🔴 **Yelian**" in suivi(D(type="retard"), 3, jour=29)["description"])
verifier("sans demande : comme avant", "📝" not in suivi({}, 22)["description"] and "justifié" not in suivi({}, 22)["footer"]["text"])

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
