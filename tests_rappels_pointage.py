# -*- coding: utf-8 -*-
"""Les rappels de pointage (rappels_pointage).

    python tests_rappels_pointage.py

Aucun appel a Discord : l'API est simulee et tout vit dans un dossier temporaire.
"""
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import absences_chatteurs as ab
import connexions_shifts as cs
import pointage_discord as pt
import rappels_pointage as rp
import safe_json
import suivi_shifts as sv

OK, KO = 0, []


def check(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


Z, J = pt._zone(), "2026-12-28"
H = datetime(2026, 12, 28, 14, 0, tzinfo=Z)
APPELS, REPONSES = [], {}


def api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    code = REPONSES.get(chemin, 200)
    return code, {"id": "dm" + str((kw.get("json") or {}).get("recipient_id") or "")}


pt._api = api
pt.roles = lambda force=False: {"900": "MANAGER OF", "901": "MANAGER MYM"}


def neuf(attendus, vus=(), relies=None, lu=True, demandes=(), marche="OF", shift="14-20", jour=J, reel=False):
    """Un dossier vierge, avec un planning."""
    tmp = Path(tempfile.mkdtemp())
    sv.ETAT, cs.ETAT, ab.FICHIER_ETAT = tmp / "suivi.json", tmp / "cnx.json", tmp / "abs.json"
    pt.FICHIER_ETAT, pt.DOSSIER_JOURNAL = tmp / "etat.json", tmp / "pointage"
    APPELS.clear()
    REPONSES.clear()
    debut = pt.bornes(jour, shift)[0].timestamp()
    cle = f"{jour}|{marche}|{shift}"
    safe_json.write(str(pt.FICHIER_ETAT), {"salons": {"pointage": "50", "suivi_OF": "1", "suivi_MYM": "2"}})
    safe_json.write(str(sv.ETAT), {"shifts": {cle: {"attendus": attendus}}})
    safe_json.write(str(cs.ETAT), {"shifts": {cle: {
        "lu_a": debut + 900 if lu else debut - 7200, "vus": {f"u{d}": {"de": debut + 60} for d in vus},
        "equipe": [{"did": a["did"], "uid": f"u{a['did']}" if relies is None or a["did"] in relies else ""} for a in attendus]}}})
    safe_json.write(str(ab.FICHIER_ETAT), {"demandes": {str(i): dict(x, jour=jour, marche=marche, shift=shift, ts=i)
                                                       for i, x in enumerate(demandes)}})
    if reel:
        safe_json.write(str(tmp / "rappels_pointage_mode.json"), {"mode": "reel"})
    return tmp


def c(nom, did, **plus):
    return {"nom": nom, "did": did, **plus}


def tour(minutes):
    return rp.un_tour(H + timedelta(minutes=minutes))


def clic(action, uid, minutes, marche="OF", roles=("14h-20h",)):
    r = pt.pointer(marche, action, uid, "N" + uid, list(roles), maintenant=H + timedelta(minutes=minutes))
    assert r["ok"], r


def qui(rs):
    return [(r["etape"], r.get("uid")) for r in rs]


# ─── l'arrivee ───────────────────────────────────────────────────────────────
tmp = neuf([c("Ana", "1"), c("Bob", "2"), c("Repos", "3", repos=True), c("Sans", ""), c("Valide", "4"),
            c("Attente", "5"), c("Refuse", "6")],
           demandes=[{"uid": "4", "type": "absent", "statut": "ok"}, {"uid": "5", "type": "retard", "statut": "attente"},
                     {"uid": "6", "type": "absent", "statut": "non"}])
clic("arrivee", "1", -5)
check("sans fichier : mode essai", rp.mode() == "essai")
check("4 min : trop tot", tour(4) == [])
r = tour(5)
check("5 min : seulement qui manque (ni pointe, ni repos, ni sans Discord, ni prevenu)", qui(r) == [("arrivee", "2"), ("arrivee", "6")])
check("le texte dit le shift et le salon", "OF **14h-20h**" in r[0]["texte"] and "<#50>" in r[0]["texte"] and "**Arrivée**" in r[0]["texte"])
check("une seule fois", tour(6) == [] and tour(12) == [])
check("essai : aucun appel a Discord", APPELS == [])
check("essai : ecrit au journal", len(rp.journal(J)) == 2 and all(x["resultat"] == "pas envoyé (essai)" for x in rp.journal(J).values()))
check("lisible", "2 rappel(s) d'arrivée" in rp.lisible(J) and "message privé à Bob" in rp.lisible(J))

neuf([c("Ana", "1")])
check("site relance en plein shift : plus de message prive, les managers jusqu'a 1 h", qui(tour(31)) == [("manager", None)] and tour(200) == [])
neuf([c("Ana", "1")])
clic("arrivee", "1", 0, marche="MYM")
check("pointe sur l'autre marche : rien", tour(5) == [])
neuf([c("Ana", "1")])
clic("arrivee", "1", 0, roles=("20h-02h",))        # aucun shift a lui : range dans 14-20
check("pointe sans le role du shift : rien", tour(5) == [])
neuf([c("Ana", "1")])
clic("arrivee", "1", 0)
clic("depart", "1", 3)
check("pointe puis reparti : rien", tour(5) == [])

neuf([c("Ana", "1")])
d = sv.etat()
d["shifts"][f"{J}|MYM|14-20"] = {"attendus": [c("Ana", "1")]}
safe_json.write(str(sv.ETAT), d)
check("attendue sur OF et MYM : un seul message", qui(tour(5)) == [("arrivee", "1")])

neuf([c("Ana", "1")], demandes=[{"uid": "1", "type": "absent", "statut": "ok"}])
d = sv.etat()
d["shifts"][f"{J}|MYM|14-20"] = {"attendus": [c("Ana", "1")]}
safe_json.write(str(sv.ETAT), d)
check("absence annoncee sur OF : rien non plus sur MYM", tour(5) == [] and tour(15) == [])

tmp = neuf([c("Ana", "1")])
clic("arrivee", "1", 0)
(tmp / "pointage" / f"{J}.json").write_text("{casse")
check("journal du pointage abime : aucun rappel, au lieu d'accuser tout le monde", tour(5) == [] and "illisible" in rp._DIT["OF 14-20"])
tmp = neuf([c("Ana", "1")], demandes=[{"uid": "1", "type": "absent", "statut": "ok"}])
(tmp / "abs.json").write_text("{casse")
check("absences abimees : aucun rappel", tour(5) == [])
check("heure de Paris, meme si le serveur est en UTC",
      bool(neuf([c("Ana", "1")])) and [r["heure"] for r in rp.un_tour((H + timedelta(minutes=5)).astimezone(timezone.utc))] == ["14h05"])

# ─── les managers ────────────────────────────────────────────────────────────
neuf([c("Ana", "1"), c("Bob", "2"), c("Vue", "3"), c("Tard", "4"), c("Inconnu", "5")], vus=["3"], relies=["1", "2", "3", "4"])
check("5 min : quatre qui manquent plus celle vue", len(tour(5)) == 5)
clic("arrivee", "4", 10)
check("14 min : pas encore les managers", tour(14) == [])
r = tour(15)
check("15 min : un seul message", qui(r) == [("manager", None)] and r[0]["nb"] == 3)
t = r[0]["texte"]
check("ni celle vue sur MyPuls, ni celui qui a pointe", "**Ana**" in t and "**Bob**" in t and "Vue" not in t and "Tard" not in t)
check("pas relie a MyPuls : dit", "**Inconnu** · <@5> · pas relié à MyPuls, à vérifier" in t and t.count("pas relié") == 1)
check("une seule fois aux managers", tour(16) == [])
neuf([c("Vue", "3")], vus=["3"])
tour(5)
check("tous vus sur MyPuls : rien aux managers", tour(15) == [])
neuf([c("Ana", "1")], lu=False)
tour(5)
check("MyPuls pas lu : on ne dit pas « pas vu »", "MyPuls n’est pas lu" in tour(15)[0]["texte"])
neuf([c("N" * 60 + str(i), str(10**18 + i)) for i in range(60)])
tour(5)
t = tour(15)[0]["texte"]
check("beaucoup de monde : tient dans un message et le dit", len(t) < 1950 and "autre(s)" in t)

# ─── le depart ───────────────────────────────────────────────────────────────
neuf([c("Ana", "1"), c("Bob", "2")])
clic("arrivee", "1", 0)
clic("arrivee", "2", 0)
clic("arrivee", "77", 1)
clic("depart", "2", 358)
check("14 min apres la fin : rien", tour(374) == [])
r = tour(375)
check("15 min apres : depart oublie, meme hors planning", sorted(qui(r)) == [("depart", "1"), ("depart", "77")])
check("le texte", "est fini" in r[0]["texte"] and "**Départ**" in r[0]["texte"])
check("une seule fois", tour(376) == [])
neuf([c("Ana", "1")])
clic("arrivee", "1", 0)
clic("arrivee", "1", 365, roles=("14h-20h", "20h-02h"))
check("deja repointee sur le shift suivant : pas de « clique sur Départ »", tour(375) == [])

neuf([c("Ana", "1")])
clic("arrivee", "1", 0)
d = sv.etat()
d["shifts"][f"{J}|OF|20-2"] = {"attendus": [c("Ana", "1")]}
safe_json.write(str(sv.ETAT), d)
r = tour(365)
check("elle enchaine : Départ puis Arrivée, en un message", qui(r) == [("arrivee", "1")] and r[0]["texte"].index("**Départ**") < r[0]["texte"].index("**Arrivée**"))
check("elle enchaine : pas de second message pour le depart", ("depart", "1") not in qui(tour(375)))

neuf([c("Nuit", "1")], shift="20-2")
clic("arrivee", "1", 360, roles=("20h-02h",))
r = tour(12 * 60 + 15)
check("20h-2h : le depart se rappelle a 2h15, range au jour du shift", qui(r) == [("depart", "1")] and len(rp.journal(J)) == 1)

# ─── le mode reel, sur une API simulee ───────────────────────────────────────
tmp = neuf([c("Ana", "1")], reel=True)
check("mode reel lu", rp.mode() == "reel")
r = tour(5)
check("reel : message prive", [a[1] for a in APPELS] == ["/users/@me/channels", "/channels/dm1/messages"] and r[0]["resultat"] == "envoyé")
APPELS.clear()
tour(15)
check("reel : le role des managers sonne, lui seul", APPELS[0][1] == "/channels/1/messages" and APPELS[0][2]["content"].startswith("<@&900> ")
      and APPELS[0][2]["allowed_mentions"] == {"parse": [], "roles": ["900"]})
f = tmp / "rappels_pointage_mode.json"
safe_json.write(str(f), {"mode": "reel"})
f.unlink()
check("interrupteur retire : essai, meme avec une copie .prev", f.with_suffix(".json.prev").exists() and rp.mode() == "essai")
f.write_text("{casse")
check("interrupteur illisible : essai", rp.mode() == "essai")

neuf([c("Ana", "1")], reel=True)
REPONSES["/channels/dm1/messages"] = 403
check("messages prives fermes", tour(5)[0]["resultat"] == "messages privés fermés" and tour(6) == [])
check("les managers le savent", "messages privés fermés, pas prévenu" in tour(15)[0]["texte"])
neuf([c("Ana", "1")], reel=True)
REPONSES["/users/@me/channels"] = 500
check("panne de Discord : trois essais, pas plus", [len(tour(m)) for m in (5, 6, 7, 8)] == [1, 1, 1, 0])
neuf([c("Ana", "1")], reel=True)
REPONSES["/channels/dm1/messages"] = 0
tour(5), tour(6)
n = [a[2] for a in APPELS if a[1] == "/channels/dm1/messages"]
check("reponse perdue : le second essai porte le meme nonce, Discord ne double pas",
      len(n) == 2 and n[0]["nonce"] == n[1]["nonce"] and len(n[0]["nonce"]) <= 25 and n[0]["enforce_nonce"] is True)
neuf([c("Ana", "1")], reel=True)
vrai, rp._ecrire = rp._ecrire, lambda *a: False
check("journal impossible a ecrire : rien ne part", tour(5) == [] and APPELS == [])
rp._ecrire = vrai
neuf([c("Ana", "1")])
tour(5)
safe_json.write(str(sv.ETAT.parent / "rappels_pointage_mode.json"), {"mode": "reel"})
check("passe d'essai a reel : le vrai message part", tour(6)[0]["resultat"] == "envoyé")

# ─── le branchement dans suivi_shifts ────────────────────────────────────────
neuf([])
sv._equipes.clear()
sv.un_tour(lambda m, j, s: [{"nom": "Ana", "did": "1"}] if (m, s) == ("OF", "14-20") else [], maintenant=H + timedelta(minutes=5))
check("un tour du suivi prepare le rappel", [r["uid"] for r in rp.journal(J).values()] == ["1"])
check("et ne poste que les tableaux", all("a commencé" not in str(a) for a in APPELS))
vrai, rp.un_tour = rp.un_tour, lambda *a: 1 / 0
check("rappels en panne : le suivi continue", "erreur" not in sv.un_tour(lambda *a: [], maintenant=H + timedelta(minutes=6)).values())
rp.un_tour = vrai

t = rp.demo()
check("demo", "3 rappel(s) d'arrivée, 1 message(s) aux managers, 1 rappel(s) de départ" in t)

print(f"{OK} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
