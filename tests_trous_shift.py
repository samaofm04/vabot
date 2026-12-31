# -*- coding: utf-8 -*-
"""Model sans chatteur sur un shift. Discord et MyPuls sont faux, tout est ecrit
dans un dossier temporaire ; la lecture du planning est la VRAIE (_rm_chatteurs,
prise dans web_upload.py).
    python tests_trous_shift.py
"""
import ast
import json
import tempfile
import textwrap
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import absences_chatteurs as ab
import chatting
import pointage_discord as pt
import rapport_managers as rp
import suivi_shifts as sv
import trous_shift as ts

TMP = Path(tempfile.mkdtemp())
ts.REGLAGES, ts.ETAT = TMP / "trous_shift.json", TMP / "trous_shift_etat.json"
ab.FICHIER_ETAT = TMP / "absences.json"
sv.ETAT = TMP / "suivi.json"
rp.RACINE = TMP / "rapports"
chatting.PLANNING_FILE = TMP / "planning.json"
pt.etat = lambda: {"salons": {"suivi_OF": "111", "suivi_MYM": "222"}, "messages": {}}
pt._id_role = lambda nom: {"MANAGER OF": "91", "MANAGER MYM": "92"}.get(nom)
PARTIS, REPONSE = [], [200]


def api(m, c, json=None):
    PARTIS.append((m, c, json))
    return REPONSE[0], {"id": "1"}


def interdit(*a, **k):
    raise AssertionError("appel réseau pendant les tests")


pt._api = interdit
OK, KO = 0, []


def check(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)
        print("ECHEC", nom)


def P(j, h, m=0):
    return datetime(2026, 12, j, h, m, tzinfo=ZoneInfo("Europe/Paris"))


def neuf(**reglages):
    for f in TMP.iterdir():
        if f.is_file():
            f.unlink()
    import shutil
    shutil.rmtree(rp.RACINE, ignore_errors=True)
    PARTIS.clear()
    REPONSE[0] = 200
    if reglages:
        ts.REGLAGES.write_text(json.dumps(reglages))


journal = lambda: ts.etat()["journal"]
fans = lambda cid, now: [1] * 12
PLEIN = {("OF", s): [{"nom": "Yelian", "modele": "", "did": "1"}] for s in rp.SHIFTS}
PLEIN.update({("MYM", s): [{"nom": "Tsiry", "modele": "Emma+Lola+Alicia", "did": "2"}] for s in rp.SHIFTS})


def lire_de(**change):
    plan = {**PLEIN, **{tuple(k.split("_")): v for k, v in change.items()}}
    return lambda m, j, s: plan[(m, s)]


# ─── rien a dire, puis la veille ─────────────────────────────────────────────
neuf()
b = ts.un_tour(lire_de(), P(29, 19), api, fans)
check("planning plein : rien", b["avant"] == 0 and not journal() and not b["erreurs"])

sans_alicia = {"MYM_8-14": [{"nom": "Tsiry", "modele": "Emma, Lola", "did": "2"},
                            {"nom": "Ronel", "modele": "Alicia", "did": "3", "repos": True}]}
b = ts.un_tour(lire_de(**sans_alicia), P(29, 17, 55), api, fans)
check("avant 18h, demain n'est pas regarde", b["avant"] == 0)
b = ts.un_tour(lire_de(**sans_alicia), P(29, 18, 5), api, fans)
check("a 18h : le trou de demain, une seule model", b["avant"] == 1 and len(journal()) == 1)
t = journal()[-1]
check("texte de la veille", "Demain mercredi 30/12" in t["texte"] and "08h-14h · **Alicia** : Ronel en repos" in t["texte"] and "1 shift sans" in t["texte"])
check("destinataire : le role du marche", t["destinataire"] == "rôle MANAGER MYM")
check("essai par defaut, rien ne part", t["mode"] == "essai" and t["envoye"] is False and not PARTIS)
ts.un_tour(lire_de(**sans_alicia), P(29, 18, 10), api, fans)
check("pas redit", len(journal()) == 1)
b = ts.un_tour(lire_de(**{**sans_alicia, "OF_20-2": []}), P(29, 22), api, fans)
check("un trou apparu plus tard est dit seul, shift entier vide = 3 models OF", b["avant"] == 3 and "Alicia" not in journal()[-1]["texte"])
check("le shift deja commence n'est pas annonce comme a venir", "Aujourd’hui" not in "".join(x["texte"] for x in journal() if x["genre"] == "avant"))

# ─── absences : validee = trou, a valider ou retard = non ────────────────────
neuf()


def demande(**k):
    x = {"jour": "2026-12-30", "marche": "MYM", "shift": "14-20", "uid": "2", "ts": 1, "type": "absent", "statut": "ok", "motif": "x", **k}
    ab.FICHIER_ETAT.write_text(json.dumps({"demandes": {"a": x}}))


demande(statut="attente")
check("absence pas encore validee : pas un trou", ts.un_tour(lire_de(), P(30, 9), api, fans)["avant"] == 0)
demande(type="retard")
check("retard valide : pas un trou", ts.un_tour(lire_de(), P(30, 9), api, fans)["avant"] == 0)
demande()
b = ts.un_tour(lire_de(), P(30, 9), api, fans)
check("absence validee le matin pour l'apres-midi : dit le jour meme", b["avant"] == 3 and "Aujourd’hui mercredi 30/12" in journal()[-1]["texte"]
      and "Tsiry absence validée" in journal()[-1]["texte"])

# ─── un planning vide n'est pas un trou ──────────────────────────────────────
neuf()
b = ts.un_tour(lambda m, j, s: [] if m == "MYM" else PLEIN[(m, s)], P(29, 19), api, fans)
check("planning vide toute la journee : erreur dite, aucune alerte", not journal() and any("MYM" in e for e in b["erreurs"]))


def casse(m, j, s):
    raise OSError("illisible")


check("lecture qui leve : aucune alerte", ts.un_tour(casse, P(29, 19), api, fans)["erreurs"] and not journal())

# ─── pendant le shift : planning ─────────────────────────────────────────────
neuf(veille=False)
b = ts.un_tour(lire_de(**sans_alicia), P(30, 8, 1), api, fans)
check("personne au planning : dit des le debut, avec les fans", b["pendant"] == 1 and "12 fans attendent" in journal()[-1]["texte"]
      and "08h-14h, en ce moment" in journal()[-1]["texte"])
ts.un_tour(lire_de(**sans_alicia), P(30, 9), api, fans)
check("une seule fois", len(journal()) == 1)
neuf(veille=False)
b = ts.un_tour(lire_de(**sans_alicia), P(30, 8, 1), api, lambda c, n: 1 / 0)
check("MyPuls illisible : l'alerte part quand meme, sans nombre", b["pendant"] == 1 and "fans" not in journal()[-1]["texte"])
neuf(veille=False)
check("derniere demi-heure : trop tard", ts.un_tour(lire_de(**sans_alicia), P(30, 13, 40), api, fans)["pendant"] == 0)
neuf(pendant=False)
check("« pendant » coupe a part", ts.un_tour(lire_de(**{"MYM_8-14": []}), P(30, 9), api, fans)["pendant"] == 0)
neuf(veille=False)
vus = []
ts.un_tour(lambda m, j, s: vus.append((m, j)) or ([] if (m, s) == ("MYM", "20-2") else PLEIN[(m, s)]), P(31, 0, 30), api, fans)
check("a minuit et demi, c'est le 20h-2h de la veille", ("MYM", "2026-12-30") in vus and "20h-02h" in journal()[-1]["texte"])

# ─── pendant le shift : prevus mais pas la ───────────────────────────────────
deux = lire_de(**{"MYM_8-14": [{"nom": "Tsiry", "modele": "Emma", "did": "2"}, {"nom": "Moyle", "modele": "Emma", "did": "3"},
                               {"nom": "Ivane", "modele": "Lola+Alicia", "did": "4"}]})


def pointe(quand, **etats):
    rp.poser_auto("2026-12-30", "MYM", "8-14", {n: {"etat": e, "motif": "m", "final": f} for n, (e, f) in etats.items()}, maintenant=quand)


neuf(veille=False)
pointe(P(30, 8, 40), Tsiry=("retard", False), Moyle=("retard", False), Ivane=("present", True))
check("avant 30 min : on laisse arriver", ts.un_tour(deux, P(30, 8, 20), api, fans)["pendant"] == 0)
b = ts.un_tour(deux, P(30, 8, 42), api, fans)
check("personne n'a ecrit : Emma seulement", b["pendant"] == 1 and "Tsiry n’a rien écrit depuis 08h" in journal()[-1]["texte"] and "Lola" not in journal()[-1]["texte"])
neuf(veille=False)
pointe(P(30, 8, 40), Tsiry=("retard", False), Moyle=("retard", True), Ivane=("present", True))
check("un seul arrive en retard suffit", ts.un_tour(deux, P(30, 8, 42), api, fans)["pendant"] == 0)
neuf(veille=False)
pointe(P(30, 8, 40), Tsiry=("absent", True), Ivane=("present", True))
b = ts.un_tour(deux, P(30, 11, 5), api, fans)
# Emma, plus les trois models OF, dont le rapport est vide ici
check("non verifiable : pas d'alerte, mais compte", b["pendant"] == 0 and b["non_verifiables"] == 4)
neuf(veille=False)
pointe(P(30, 8, 40), Tsiry=("retard", False), Moyle=("retard", False), Ivane=("present", True))
check("releve MyPuls arrete depuis 1 h : pas d'alerte", ts.un_tour(deux, P(30, 9, 45), api, fans)["pendant"] == 0)
neuf(veille=False)
pointe(P(30, 11, 5), Tsiry=("absent", True), Moyle=("absent", True), Ivane=("present", True))
check("absents a mi-shift", ts.un_tour(deux, P(30, 11, 6), api, fans)["pendant"] == 1 and "Moyle absent" in journal()[-1]["texte"])
maj = P(30, 9).isoformat()
check("choix du manager devant", ts.presence({"etat": "present", "etat_auto": "absent"}, P(30, 9)) == "la"
      and ts.presence({"etat": "absent_j", "etat_auto": "present"}, P(30, 9)) == "absent"
      and ts.presence({"etat": "repos"}, P(30, 9)) == "absent")
check("donne absent puis arrive : la", ts.presence({"etat_auto": "absent", "auto_final": True, "dernier_msg": "12h10"}, P(30, 12)) == "la")
check("rapport vide : inconnu", ts.presence(None, P(30, 9)) == "?")

# ─── essai / reel ────────────────────────────────────────────────────────────
neuf()
# L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
# Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                     ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
    for _ in range(2):
        ts.safe_json.write(ts.REGLAGES, {"mode": "reel"})
    ts.REGLAGES.unlink() if contenu is None else ts.REGLAGES.write_text(contenu, encoding="utf-8")
    lus = [ts.reglages()["mode"] for _ in range(2)]
    check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2)
ts.safe_json.write(ts.REGLAGES, {"mode": "reel"})
check("fichier sain qui dit reel : reel", ts.reglages()["mode"] == "reel")
for f in ts.REGLAGES.parent.glob(ts.REGLAGES.name + "*"):
    f.unlink()
neuf(mode="Reel")
check("mode mal ecrit = essai", ts.reglages()["mode"] == "essai")
ts.REGLAGES.write_text("{casse")
check("reglage illisible = essai", ts.reglages()["mode"] == "essai")
neuf()
ts.un_tour(lire_de(**sans_alicia), P(29, 19), api, fans)
ts.REGLAGES.write_text(json.dumps({"mode": "reel"}))
REPONSE[0] = 500
b = ts.un_tour(lire_de(**sans_alicia), P(29, 19, 5), api, fans)
check("Discord refuse : pas note comme dit", b["avant"] == 0 and len(journal()) == 1 and len(PARTIS) == 1)
REPONSE[0] = 200
b = ts.un_tour(lire_de(**sans_alicia), P(29, 19, 10), api, fans)
check("reel : redit ce que l'essai n'avait envoye a personne", b["avant"] == 1 and journal()[-1]["envoye"] is True)
m, c, corps = PARTIS[-1]
check("reel : salon des managers, un seul role notifie", c == "/channels/222/messages" and corps["allowed_mentions"] == {"parse": [], "roles": ["92"]}
      and corps["content"].startswith("<@&92>"))
n = len(PARTIS)
vraie, ts.safe_json.write = ts.safe_json.write, lambda *a, **k: False
ts.un_tour(lire_de(**{**sans_alicia, "OF_20-2": []}), P(29, 21), api, fans)
ts.safe_json.write = vraie
check("disque plein : rien n'est envoye", len(PARTIS) == n)
check("aucun montant dans les textes", not any(s in x["texte"] for x in journal() for s in "€$"))

# ─── relecture : reglages et donnees abimes, rien d'ecarte sans le dire ──────
neuf(heure_veille="18h", attente_min=None, pendant="false", salons=["111"], veille=True)
x = ts.reglages()
check("reglage mal ecrit : valeur d'origine", (x["heure_veille"], x["attente_min"], x["pendant"], x["salons"]) == (18, 30, True, {}))
check("et le passage tourne", ts.un_tour(lire_de(**sans_alicia), P(29, 19), api, fans)["avant"] == 1)
neuf()
ts.ETAT.write_text('{"dits": null, "journal": "x"}')
check("etat abime : repart de zero", ts.un_tour(lire_de(**sans_alicia), P(29, 19), api, fans)["avant"] == 1 and len(journal()) == 1)
neuf(pendant=False)
b = ts.un_tour(lire_de(**{"MYM_8-14": [{"nom": "Tsiry", "modele": "Les 3...", "did": "2"}]}), P(29, 19), api, fans)
check("model inconnue : dite, et gardee", any("Les 3..." in t for t in b["a_savoir"]) and ts.etat()["dernier"]["a_savoir"] == b["a_savoir"])
b = ts.un_tour(lire_de(), P(29, 19, 5), api, fans)
check("corrigee : plus rien a dire, le journal reste", not ts.etat()["dernier"]["a_savoir"] and len(journal()) == 1)
neuf()
demande()
b = ts.un_tour(lire_de(**{"MYM_14-20": [{"nom": "Tsiry", "modele": "", "did": ""}]}), P(30, 9), api, fans)
check("absence validee, ligne sans Discord : dite", b["avant"] == 0 and sum("absence validée" in t for t in b["a_savoir"]) == 1)
neuf()
foule = [{"nom": f"Chatteur numero {i} au nom long", "modele": "", "did": str(i), "repos": True} for i in range(12)]
lourd = {f"{m}_{s}": foule for m in ("OF", "MYM") for s in rp.SHIFTS}
ts.un_tour(lire_de(**lourd), P(29, 19), api, fans)
check("tout le monde en repos : rien n'est coupe par Discord", all(len(x["texte"]) < 1800 for x in journal()) and "et 10 autres" in journal()[-1]["texte"])
# l'heure de Paris, meme quand le serveur donne l'heure UTC
neuf(pendant=False)
utc = datetime(2026, 12, 29, 17, 5, tzinfo=ZoneInfo("UTC"))
check("17h05 UTC = 18h05 a Paris : la veille part", ts.un_tour(lire_de(**sans_alicia), utc, api, fans)["avant"] == 1)

# ─── la vraie lecture du planning (_rm_chatteurs) ────────────────────────────
src = (Path(__file__).parent / "web_upload.py").read_text(encoding="utf-8")
i = src.index("    def _rm_chatteurs(")
bloc = src[i:src.index("\n        return sortie\n", i) + len("\n        return sortie\n")]
ast.parse(textwrap.dedent(bloc))
env = {"_lancer_rangement_planning_en_fond": lambda: None, "_discord_du_chatteur": lambda d: {}, "_chatteur_par_rest": lambda d: {}}
exec(textwrap.dedent(bloc), env)                        # noqa: S102 — notre propre code
neuf()
lig = lambda nom, cr, mod, **k: {**chatting.nouvelle_ligne(cr), "pseudo": nom, "modele": mod, "roles_etat": "ok", **k}
chatting.PLANNING_FILE.write_text(json.dumps({"edts": [
    {"id": "a", "name": "CHATTEURS MYM", "rows": [lig("Toutes", cr, "") for cr in chatting.CRENEAUX if cr != "14h-20h"]
     + [lig("Emmaline", "14h-20h", "Emma+Lola"), lig("Ali", "14h-20h", "Alicia", off="Mercredi"), lig("Parti", "14h-20h", "Alicia", roles_etat="perdu")]},
    {"id": "b", "name": "CHATTEURS ONLYFANS", "rows": [lig("Yelian", cr, "") for cr in chatting.CRENEAUX]}]}))
vraie_lecture = lambda m, j, s: [{**c, "did": ""} for c in env["_rm_chatteurs"](j, m, s, True)]
b = ts.un_tour(vraie_lecture, P(29, 19), api, fans)
check("vrai planning : Alicia seule, son chatteur est en repos le mercredi", b["avant"] == 1 and "14h-20h · **Alicia** : Ali en repos" in journal()[-1]["texte"] and not b["erreurs"])

# ─── le branchement ──────────────────────────────────────────────────────────
appels = []
ts.un_tour = lambda lire: appels.append(lire) or 1 / 0
ts._DERNIER["ts"] = 0
ts.tour_du_site(vraie_lecture)
ts.tour_du_site(vraie_lecture)
check("une panne ne remonte pas, et un passage par 5 min", len(appels) == 1)
s = (Path(__file__).parent / "suivi_shifts.py").read_text(encoding="utf-8")
check("branche dans suivi_shifts", "trous_shift.tour_du_site(lire_equipe)" in s)

print(f"\n{OK} OK / {len(KO)} ECHEC(S)")
raise SystemExit(1 if KO else 0)
