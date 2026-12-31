# -*- coding: utf-8 -*-
"""tests_brief_direction.py — le brief du matin.

Lancer :  python tests_brief_direction.py

Autonome : data/ TEMPORAIRE, faux MyPuls, faux envoi qui enregistre. AUCUN
reseau, aucune vraie donnee lue ni ecrite."""
import json
import os
import pathlib
import sys
import tempfile
import time
import types
from datetime import date, datetime, timedelta

os.environ["VABOT_BANC_ESSAI"] = "1"
ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="brief_test_"))

import absences_chatteurs as ab
import brief_direction as bd
import pages_va
import pointage_discord
import rapport_managers as rp
import recrutement_confirme as rc
import revenus_chatteurs
import stats_trust
import suivi_va

bd.FICHIER, bd.REGLAGES = TMP / "brief.json", TMP / "reglages.json"
ab.FICHIER_ETAT = TMP / "absences.json"
pages_va.FICHIER = TMP / "pages.json"
rc.FICHIER = TMP / "recrues.json"
rp.RACINE = TMP / "rapports"
stats_trust.LOTS_FICHIER = TMP / "lots.json"
suivi_va.ETAT_FICHIER = TMP / "suivi_va.json"
pointage_discord.guilde = lambda: "777"

OKS, FAILS = [], []


def check(nom, cond, detail=""):
    (OKS if cond else FAILS).append(nom)
    print(("  OK   " if cond else "  ECHEC ") + nom + ("" if cond else f"  -> {detail}"))


def poser(chemin, d):
    pathlib.Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(chemin).write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")


HIER = date(2026, 12, 30)
MATIN = datetime(2026, 12, 31, 9, 5, tzinfo=bd.PARIS)


def leve(f):
    try:
        f()
        return ""
    except Exception as e:                              # noqa: BLE001
        return bd.raison(e)


# ---- le net, par les vraies fonctions de calcul, faux MyPuls ----------------
print("Net")
import mypuls
mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.1}
revenus_chatteurs.comptes = lambda: {"Emma": 1, "Lola": 2, "Zoe": 3}
VENTES = {
    "2026-12-30": [("Emma", 1000, "EUR"), ("Lola", 500, "USD")],
    "2026-12-23": [("Emma", 500, "EUR"), ("Lola", 500, "USD"), ("Zoe", 100, "USD")]}
ETAT = {}


def fausses_stats(debut, fin, use_cache=True, attente=20):
    if ETAT.get(debut) == "panne":
        return {"ok": False, "error": "https://secret?token=abc"}
    return {"ok": True, "infloww": ETAT.get(debut) or {},
            "transactions": [{"creator": n, "amount": m, "currency": d, "date": f"{debut} 15:00", "chatter": "X"}
                             for n, m, d in VENTES[debut]]}


revenus_chatteurs.stats_equipe = fausses_stats
net = bd.lire_net(HIER)
t = "\n".join(bd._bloc_net({"ok": net}, HIER))
check("euros convertis, 20 % de frais retirés aux dollars", "Net du chat : 1 500 $" in t, t)
check("écart avec le même jour de la semaine d'avant", "(+46 %) face au mercredi d'avant" in t, t)
check("écart par model", "• Emma : 1 100 $ (+100 %)" in t and "• Lola : 400 $ (0 %)" in t, t)
check("une model tombée à 0 se voit", "• Zoe : 0 $ (-100 %)" in t, t)
ETAT["2026-12-30"] = {"en_cours": True}
t = "\n".join(bd._bloc_net({"ok": bd.lire_net(HIER)}, HIER))
check("Infloww absent : dit, et aucun pourcentage", "sans Infloww" in t and "%" not in t, t)
ETAT["2026-12-30"] = {"ecartees": 2}
t = "\n".join(bd._bloc_net({"ok": bd.lire_net(HIER)}, HIER))
check("ventes Infloww d'une autre devise : dites", "2 ventes Infloww dans une autre devise" in t, t)
ETAT.clear()
ETAT["2026-12-23"] = "panne"
t = "\n".join(bd._bloc_net({"ok": bd.lire_net(HIER)}, HIER))
check("semaine d'avant illisible : le net d'hier reste, sans pourcentage",
      "1 500 $" in t and "%" not in t and "pas de comparaison" in t, t)
ETAT.clear()
ETAT["2026-12-30"] = "panne"
m = bd.mesurer(HIER, {"net": bd.lire_net})
t = "\n".join(bd._bloc_net(m["net"], HIER))
check("MyPuls en panne : « — » et la raison, jamais 0 $", "—" in t and "0 $" not in t, t)
check("l'adresse d'une panne n'est pas recopiée", "token" not in t, t)
ETAT.clear()

# ---- absents et retards ------------------------------------------------------
print("Présence")
check("aucun rapport : une erreur, pas 0 absent", "aucun rapport" in leve(lambda: bd.lire_presence(HIER)))


def rapport(marche, shift, **ch):
    poser(rp.chemin_json(HIER.isoformat(), marche, shift), {"maj": "x", "chatteurs": ch})


rapport("MYM", "20-2", Ana={"etat_auto": "absent"}, Bob={"etat_auto": "retard", "auto_motif": "1er message MyPuls à 21h59 (119 min de retard)"},
        Cyr={"etat_auto": "absent", "etat": "present"}, Dan={"etat_auto": "absent_j"}, Eva={"auto_motif": "non vérifiable"})
rapport("OF", "8-14", Fay={"etat_auto": "present"}, Gil={"etat": "retard"})
t = "\n".join(bd._bloc_presence({"ok": bd.lire_presence(HIER)}))
check("absent nommé avec son shift", "Absents : 1\nAna (MYM 20h-2h)" in t, t)
check("le choix du manager passe devant", "Cyr" not in t, t)
check("retards, le pire d'abord, minutes si connues", "Retards : 2\nBob 119 min (MYM 20h-2h), Gil (OF 8h-14h)" in t, t)
check("justifiés, non vérifiables et shifts sans relevé comptés",
      "1 justifié, 1 non vérifiable, 6 shifts sans relevé" in t, t)
poser(rp.chemin_json(HIER.isoformat(), "OF", "2-8"), "{cassé")
check("rapport cassé : dit", "illisible" in leve(lambda: bd.lire_presence(HIER)))
rapport("OF", "2-8")

# ---- VA sans adresse -----------------------------------------------------------
print("Adresses")
GENS = [{"gid": "1", "uid": str(i), "plateforme": "Instagram" if i < 3 else "Twitter", "code": "x"} for i in range(5)]


def lots(au="2026-12-31", fin=None, **plus):
    poser(stats_trust.LOTS_FICHIER, {"lots": {f"2026-12-16|{au}": {
        "fin": time.time() if fin is None else fin, "gens": GENS,
        "lignes": {"1:0": {"gagne": 5.0}, "1:1": {"gagne": 3.0}, "1:2": {"gagne": 0.0}, "1:3": {"gagne": 9.0}}, **plus}}})


poser(suivi_va.ETAT_FICHIER, {"adresses": {"1:1": {"adresse": "So1" + "a" * 40, "reseau": "solana"}}})
check("pas de lecture : une erreur", "pas encore lue" in leve(lambda: bd.lire_adresses(HIER)))
lots()
a = bd.lire_adresses(HIER)
check("seulement ceux qui ont gagné quelque chose, sans adresse", a["sans"] == 2, a)
check("par serveur, et les pas lus comptés", a["par"] == {"Instagram": 1, "Twitter": 1} and a["pas_lus"] == 1, a)
lots(fin=time.time() - 3 * 86400)
check("lecture vieille de 3 jours : refusée", "trop vieille" in leve(lambda: bd.lire_adresses(HIER)))
lots(incomplet=True)
check("lecture incomplète : refusée", "pas encore lue" in leve(lambda: bd.lire_adresses(HIER)))
lots(au="2026-12-20")
check("période finie avant hier : refusée", "pas encore lue" in leve(lambda: bd.lire_adresses(HIER)))
lots()
poser(suivi_va.ETAT_FICHIER, "{cassé")
check("adresses illisibles : une erreur, pas « tout le monde sans adresse »",
      "illisible" in leve(lambda: bd.lire_adresses(HIER)))
poser(suivi_va.ETAT_FICHIER, {"adresses": {}})

# ---- ce qui attend une decision ------------------------------------------------
print("Décisions")


def decisions():
    return "\n".join(bd._bloc_decisions(bd.mesurer(HIER, {k: bd.SOURCES[k] for k in ("pages", "absences", "recrues")}), MATIN))


check("rien n'attend : pas de bloc du tout", decisions() == "", decisions())
IG = rc.TRUST["agency"][0]
vieux = (MATIN - timedelta(days=26)).timestamp()
poser(pages_va.FICHIER, {"demandes": {
    "a": {"gid": IG, "uid": "5", "etat": "attente", "quand": vieux, "staff_salon": "11", "staff_message": "12", "salon": "13", "message": "14"},
    "b": {"gid": IG, "uid": "6", "etat": "refusee", "quand": vieux}}})
poser(rc.FICHIER, {"salon": "21", "recrues": {
    "9": {"statut": "a_confirmer", "arrivee": "2026-12-08T09:59:18+01:00", "message": "22"}, "8": {"statut": "attente"}}})
poser(ab.FICHIER_ETAT, {"salons": {"demandes": "31"}, "demandes": {
    "x": {"statut": "attente", "type": "absent", "nom": "Hugo", "ts": MATIN.timestamp(), "message": "32"},
    "y": {"statut": "ok", "type": "retard", "nom": "Ines", "ts": 1}}})
t = decisions()
check("trois demandes, les tranchées n'y sont pas", "Attend une décision : 3" in t and "Ines" not in t, t)
check("la plus vieille d'abord, avec son âge", t.split("\n")[1] == "• Page demandée par un VA, TRUST INSTAGRAM, depuis 26 jours", t)
check("le lien mène à la copie du staff", f"https://discord.com/channels/{IG}/11/12" in t, t)
check("recrue et absence avec leur lien", f"channels/{rc.GID}/21/22" in t and "channels/777/31/32" in t
      and "Absence annoncée par Hugo, depuis aujourd'hui" in t, t)
poser(rc.FICHIER, "{cassé")
t = decisions()
check("un fichier cassé se dit, le reste reste", "— recrues : recrues.json illisible" in t and "décision : 2" in t, t)
t = "\n".join(bd._bloc_decisions({"pages": {"ok": []}, "absences": {"ok": []}, "recrues": {"erreur": "x"}}, MATIN))
check("rien de lu et une source en panne : « — », pas 0", "décision : —" in t and "recrues : x" in t, t)
poser(rc.FICHIER, {})

# ---- le message entier, l'essai, l'envoi ---------------------------------------
print("Tour")
ENVOIS = []


def envoi(etat="envoye", err=""):
    def f(texte):
        ENVOIS.append(texte)
        return etat, err
    return f


def tour(quand=MATIN, f=None):
    return bd.tour(quand, envoyer=f or envoi())


def dernier():
    return json.loads(bd.FICHIER.read_text(encoding="utf-8"))["journal"][0]


check("avant 9 h : rien", tour(MATIN.replace(hour=8)) == "hors heures" and not bd.FICHIER.exists())
check("sans fichier de réglage : essai", bd.mode() == "essai" and tour() == "essai")
x = dernier()
check("le brief est au journal, avec son destinataire", x["jour"] == "2026-12-30" and "Mercredi 30 décembre" in x["texte"]
      and x["destinataire"] == "Telegram privé du propriétaire", x)
check("les cinq blocs, un seul message", all(s in x["texte"] for s in ("Net du chat", "Absents", "Retards", "sans adresse", "décision")), x["texte"])
print("\n" + x["texte"] + "\n")
check("en essai rien ne part", not ENVOIS)
poser(bd.REGLAGES, {"mode": "reel"})
check("allumé dans la journée : le brief d'essai ne part pas après coup", tour(MATIN.replace(hour=11)) == "deja fait" and not ENVOIS)
J2 = MATIN + timedelta(days=1)
check("le lendemain, réel : il part une fois", tour(J2) == "envoye" and len(ENVOIS) == 1, ENVOIS)
check("jamais deux fois", tour(J2.replace(hour=10)) == "deja fait" and len(ENVOIS) == 1)
ENVOIS.clear()
J3 = J2 + timedelta(days=1)
suite = [tour(J3, envoi("refuse", "non")) for _ in range(4)]
check("refusé : réessayé 3 fois au plus, même texte", suite == ["refuse"] * 3 + ["deja fait"] and len(set(ENVOIS)) == 1, suite)
ENVOIS.clear()
J4 = J3 + timedelta(days=1)
check("coupé en route : pas renvoyé", [tour(J4, envoi("incertain", "Timeout")), tour(J4)] == ["incertain", "deja fait"] and len(ENVOIS) == 1)


def mort(_t):
    raise KeyboardInterrupt


ENVOIS.clear()
J5 = J4 + timedelta(days=1)
try:
    tour(J5, mort)
except KeyboardInterrupt:
    pass
check("arrêt pendant l'envoi : noté avant, pas de second message", dernier()["etat"] == "incertain" and tour(J5) == "deja fait" and not ENVOIS)
for contenu in ("{cassé", {"mode": "Réel"}, [], {"mode": True}):
    poser(bd.REGLAGES, contenu)
    check(f"réglage {contenu!r} : essai", bd.mode() == "essai")
# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        bd.safe_json.write(bd.REGLAGES, {"mode": "reel"})
    bd.REGLAGES.unlink() if contenu is None else bd.REGLAGES.write_text(contenu, encoding="utf-8")
    lus = [bd.mode() for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
bd.safe_json.write(bd.REGLAGES, {"mode": "reel"})
check("fichier sain qui dit reel : reel", bd.mode() == "reel")
for f in bd.REGLAGES.parent.glob(bd.REGLAGES.name + "*"):
    f.unlink()
garde = bd.FICHIER.read_text(encoding="utf-8")
poser(bd.FICHIER, "{cassé")
for p in TMP.glob("brief.json.prev*"):
    p.unlink()
check("journal cassé : on se tait", tour(J5 + timedelta(days=1)) == "illisible" and not ENVOIS)
poser(bd.FICHIER, garde)
v = bd.composer(HIER, {}, MATIN)
check("aucune source : des « — », aucun zéro", v.count("—") >= 4 and "0 $" not in v and ": 0" not in v, v)

long = {"pages": {"ok": [{"quoi": "x" * 1000, "ts": 0, "lien": ""}] * 6}}
v = bd.composer(HIER, long, MATIN)
check("message trop long : coupé à la ligne, et dit", len(v) <= 4000 and v.endswith("fin coupée"), len(v))
v = bd.composer(HIER, {"net": {"ok": None}, "pages": {"ok": []}}, MATIN)
check("une valeur mal formée n'emporte pas les autres blocs", "Net du chat : — (TypeError)" in v and "Absents" in v, v)
dedans = []
JX = J5 + timedelta(days=9)
r = bd.tour(JX, sources={"net": lambda j: dedans.append(bd.tour(JX, envoyer=envoi()))}, envoyer=envoi())
check("deux passages en même temps : le second s'arrête", dedans == ["deja en cours"], dedans)
poser(bd.FICHIER, garde)

# ---- le vrai canal : son prive, jamais le groupe --------------------------------
print("Canal")
faux = types.ModuleType("tg_perso")
vus = []
faux.load_cfg = lambda: {"token": "T:SECRET", "proprio_chat_id": 42}
faux._api = lambda token, methode, **k: vus.append((methode, k["chat_id"]))
sys.modules["tg_perso"] = faux
poser(bd.REGLAGES, {"mode": "reel"})
check("sans chat_id noté à la main : refusé", bd.envoyer_prive("x")[0] == "refuse" and not vus, vus)
poser(bd.REGLAGES, {"mode": "reel", "chat_id": 41})
check("un autre compte s'est relié au bot : refusé", bd.envoyer_prive("x")[0] == "refuse" and not vus, vus)
poser(bd.REGLAGES, {"mode": "reel", "chat_id": "42"})
check("son Telegram privé, par sendMessage", bd.envoyer_prive("x") == ("envoye", "") and vus == [("sendMessage", 42)], vus)
faux.load_cfg = lambda: {"token": "T:SECRET"}
check("pas relié : refusé, et dit", bd.envoyer_prive("x")[0] == "refuse" and len(vus) == 1)
faux.load_cfg = lambda: {"token": "T:SECRET", "proprio_chat_id": 42}


def coupe(*a, **k):
    raise OSError("https://api.telegram.org/botT:SECRET/sendMessage")


faux._api = coupe
r = bd.envoyer_prive("x")
check("coupure : incertain, et le jeton ne sort pas", r == ("incertain", "OSError"), r)

# ---- la page ---------------------------------------------------------------------
print("Page")
poser(bd.REGLAGES, {})
import flask
app = flask.Flask("t")
droits = {"auth": True, "proprio": True}
bd.register(app, {"is_auth": lambda: droits["auth"], "is_proprio": lambda: droits["proprio"]})
c = app.test_client()
j = json.loads(garde)
j["journal"][0]["texte"] += "\n<script>x</script>"
poser(bd.FICHIER, j)
r = c.get("/brief-matin")
h = r.get_data(as_text=True)
check("la page montre les briefs, liens cliquables", r.status_code == 200 and h.count("<article>") == len(j["journal"])
      and f"<a href='https://discord.com/channels/{IG}/11/12'" in h, h[:300])
check("tout est échappé", "<script>" not in h and "&lt;script&gt;" in h)
check("la pastille dit Essai", "<span>Essai</span>" in h)
for casse in ({"journal": "x"}, {"journal": [None, 3]}, {}):
    poser(bd.FICHIER, casse)
    check(f"journal {casse} : la page s'ouvre", c.get("/brief-matin").status_code == 200)
droits["proprio"] = False
r = c.get("/brief-matin")
check("un autre admin : renvoyé à l'accueil, aucun montant", r.status_code == 302 and b"$" not in r.data)
check("aucune écriture par la page", c.post("/brief-matin").status_code == 405)

# ---- le branchement ----------------------------------------------------------------
src = (ICI / "cogs" / "alertes.py").read_text(encoding="utf-8")
check("la boucle des alertes l'appelle, hors de la boucle Discord", "asyncio.to_thread(brief_direction.tour)" in src)
import ast
w = (ICI / "web_upload.py").read_text(encoding="utf-8")
ast.parse(w)
check("le site enregistre la page", w.count("brief_direction.register(app") == 1)

print(f"\nRESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
