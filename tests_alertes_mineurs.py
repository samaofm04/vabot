# -*- coding: utf-8 -*-
"""Alerte « mineur » d'Emma. OnlyChat, MyPuls et Discord sont faux, l'etat est
ecrit dans un dossier temporaire.
    python tests_alertes_mineurs.py
"""
import json
import sys
import tempfile
from pathlib import Path

import alertes_mineurs as am

am.FICHIER_ETAT = Path(tempfile.mkdtemp()) / "alertes_mineurs.json"
OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


# ─── les mots ────────────────────────────────────────────────────────────────
for t, q in (("j’ai 16 ans", ""), ("jai 15 ans", ""), ("j'ai 17 mdr", ""), ("j'ai 16 et toi", ""), ("16", "t'as quel âge ?"),
             ("16 et toi ?", "Tu as quel âge bb ?"), ("quinze ans", ""), ("jsuis mineur", ""), ("je suis au lycée", ""),
             ("jsuis en 3ème", ""), ("je suis en seconde", ""), ("non", "t'es majeur ?"), ("j'ai pas encore 18 ans", ""),
             ("bientôt 18", ""), ("i'm 16", ""), ("je suis lycéen", ""), ("J'ai 14ans et demi", ""), ("16 piges", ""),
             # de vrais fans du groupe « Mineur », que la premiere version ratait
             ("Non 17", "tu avais dis que tu avais 19"), ("16", "moi je m'appelle Emma j'ai 21 ans et toi?❤️"),
             ("Dans deux mois 18", ""), ("Il faut que j’ai 18 ans", ""),
             ("marié depuis 15 ans… non je rigole j'ai 15 ans", "")):
    verifier(f"alerte : {t!r} ({q})", am.indice(t, q))
for t, q in (("j'ai 18 ans", ""), ("j'ai 45 ans", ""), ("il y a 15 ans", ""), ("marié depuis 12 ans", ""), ("15 ans de mariage", ""),
             ("ma fille a 15 ans", ""), ("mes enfants ont 8 ans et 12 ans", ""), ("j'ai 15 €", ""), ("j'ai 12 photos de toi", ""),
             ("j'ai 16,50 sur mon compte", ""), ("16", "combien tu veux ?"), ("25", "t'as quel âge ?"), ("non", "tu veux voir ?"),
             ("il est 16h", ""), ("j'ai bac+3", ""), ("je suis prof au lycée", ""), ("quand j'avais 15 ans", ""),
             ("oui", "t'es majeur ?"), ("j'ai 17 cm", ""), ("j'ai 150 balles", ""), ("", ""), (None, "")):
    verifier(f"rien : {t!r} ({q})", not am.indice(t, q))
verifier("l'extrait est court", len(am.indice("bla " * 200 + "j'ai 16 ans " + "bla " * 200)) < 130)
verifier("... et montre le bon bout", "16 ans" in am.indice("🔥 bla " * 60 + "j'ai 16 ans " + "bla " * 200))
c = am.dans_la_conversation([{"role": "creator", "content": "ok"}, {"role": "fan", "content": "17"}, {"role": "creator", "content": "et toi ?"},
                             {"role": "creator", "content": "quel âge ?"}, {"role": "fan", "content": "salut"}])
verifier("la question juste avant compte", c and c["extrait"] == "17")
verifier("l'age que dit la model ne compte pas", am.dans_la_conversation([{"role": "creator", "content": "j'ai 16 ans"}]) is None)

# ─── les passages ────────────────────────────────────────────────────────────
NOW = 1798768800.0
FANS, CONV, ENVOIS, LECTURES = {}, {}, [], []
ETAT = {"discord": True, "groupe": {"mia99": "77"}, "panne": set()}


def fan(i, nom, t, ia=True, exclu=False, parle=True):
    iso = f"2027-01-01T{t}:00.000Z"
    FANS[i] = {"id": i, "username": nom, "aiEnabled": ia, "excludedByLists": [{"name": "IA OFF"}] if exclu else [],
               "lastInteractionAt": iso, "lastFanMessageAt": iso if parle else None}


def pages(i):
    l = sorted(FANS.values(), key=lambda f: f["lastInteractionAt"], reverse=True)
    return [dict(f) for f in l[i * 100:(i + 1) * 100]]


def conv(i):
    LECTURES.append(i)
    if i in ETAT["panne"]:
        raise RuntimeError("HTTP 500")
    return CONV.get(i) or [{"role": "fan", "content": "salut", "sentAt": "2027-01-01T02:00:00.000Z"}]


def groupe():
    if ETAT["groupe"] is None:
        raise RuntimeError("429")
    return ETAT["groupe"]


def fiches():
    return {"fichejeune": ["88", 15], "mia99": ["77", 16]}


def tour(minutes, n=25):
    ENVOIS.clear(), LECTURES.clear()

    def envoie(corps):
        if ETAT["discord"]:
            ENVOIS.append(corps)
        return ETAT["discord"]
    return am.passage(envoie, NOW + minutes * 60, "42", pages, conv, groupe, fiches, lambda: n)


def titres():
    return [e["embeds"][0]["title"] for e in ENVOIS]


verifier("la photo", am.figer(["GrosClient", "grosclient", " Autre ", ""]) == 2)
try:
    am.figer(["nouveau"])
    verifier("la photo ne se refait pas", False)
except RuntimeError:
    verifier("la photo ne se refait pas", am.etat()["acheteurs"] == ["autre", "grosclient"])

fan("a", "leo", "02:10"), fan("b", "Mia99", "02:11"), fan("c", "GrosClient", "02:12"), fan("d", "nouvelacheteur", "02:13")
fan("i", "FicheJeune", "01:10"), fan("e", "Autre", "02:14", ia=False), fan("f", "vieux", "01:00")
CONV["a"] = [{"role": "fan", "content": "ça va", "sentAt": "2027-01-01T02:10:00.000Z"}, {"role": "fan", "content": "j'ai 15 ans", "sentAt": "2026-12-20T10:00:00.000Z"}]
CONV["f"] = [{"role": "fan", "content": "j'ai 15 ans"}]
tour(0)
verifier("quatre alertes : ce qu'il dit, le groupe, la fiche, l'acheteur d'avant", len(ENVOIS) == 4 and sum("FicheJeune" in t for t in titres()) == 1 and sum("leo" in t for t in titres()) == 1
         and sum("Mia99" in t for t in titres()) == 1 and sum("GrosClient" in t for t in titres()) == 1)
verifier("un nouvel acheteur, un fan coupe, un fan muet depuis l'IA : rien", not any(x in t for t in titres() for x in ("nouvelacheteur", "Autre", "vieux")))
verifier("lien direct", any("follows/fan/a)" in e["embeds"][0]["description"] for e in ENVOIS)
         and any("mypuls.app/c/HC1Up5EGd2hn/chat#77" in e["embeds"][0]["description"] for e in ENVOIS))
e = am.composer({"id": "x", "username": "jean_du__38", "aiEnabled": True}, "groupe")["embeds"][0]
verifier("le pseudo exact, tirets bas compris", "`jean_du__38`" in e["description"] and "jean\\_du\\_\\_38" in e["title"])
verifier("lui seul est notifie", all(e["allowed_mentions"] == {"parse": [], "users": ["42"]} for e in ENVOIS))
tour(1)
verifier("une seule fois, et rien n'est relu", ENVOIS == [] and LECTURES == [])
fan("a", "leo", "02:30"), fan("c", "GrosClient", "02:30")
tour(2)
verifier("il reecrit : toujours une seule fois", ENVOIS == [] and "a" not in LECTURES)

CONV["d"] = [{"role": "fan", "content": "jsuis au lycée", "sentAt": "2027-01-01T02:31:00.000Z"}]
fan("d", "nouvelacheteur", "02:31")
ETAT["discord"] = False
tour(3)
ETAT["discord"] = True
tour(4)
verifier("Discord refuse : l'alerte repart au passage suivant", len(ENVOIS) == 1 and "nouvelacheteur" in titres()[0])

fan("g", "casse", "02:40")
CONV["g"] = [{"role": "fan", "content": "mineur", "sentAt": "2027-01-01T02:40:00.000Z"}]
ETAT["panne"] = {"g"}
tour(5)
ETAT["panne"] = set()
tour(6)
verifier("lecture ratee : relue, pas oubliee", len(ENVOIS) == 1 and "casse" in titres()[0])
ETAT["panne"] = {"h"}
fan("h", "toujourscasse", "02:45")
for k in range(7, 7 + am.ESSAIS_MAX):
    b = tour(k)
verifier("une conversation cassee ne bloque pas les autres", b["restent"] == 0 and am.etat()["jusqua"] == "2027-01-01T02:45:00.000Z")
ETAT["panne"] = set()

for k in range(60):
    fan(f"z{k}", f"fan{k}", f"03:{k:02d}")
CONV["z59"] = [{"role": "fan", "content": "j'ai 14 ans"}]
lus = set()
for k in range(20, 23):
    tour(k)
    lus |= set(LECTURES)
verifier("trop de fans d'un coup : lus en plusieurs passages, aucun saute", len(lus) == 60 and len(ENVOIS) == 1)

fan("m", "dejacoupe", "04:05", ia=False)
ETAT["groupe"] = {"dejacoupe": "5", "listeoff": "6"}
CONV["m"] = [{"role": "fan", "content": "j'ai 15 ans"}]
fan("n", "listeoff", "04:06", exclu=True)
tour(40)
verifier("du groupe « Mineur » et deja coupe (main ou liste) : rien", ENVOIS == [] and "m" not in LECTURES)
FANS["m"]["aiEnabled"] = True
ETAT["groupe"] = None
tour(61 + 20)
verifier("rallume sans avoir ecrit : vu a la relecture complete, groupe illisible ou pas", titres() == [am.TITRES["groupe"].format(p="dejacoupe")])
fan("o", "coupequiparle", "04:30", ia=False)
CONV["o"] = [{"role": "fan", "content": "j'ai 15 ans"}]
tour(82)
verifier("IA deja coupee : l'alerte sort, sans notification", len(ENVOIS) == 1 and ENVOIS[0]["allowed_mentions"] == {"parse": []} and "déjà coupée" in ENVOIS[0]["embeds"][0]["description"])

# ─── la panne, la coupure, l'essai ───────────────────────────────────────────
MSG = []
ok = lambda c: MSG.append(c) or True                    # noqa: E731
am._panne(ok, NOW + 82 * 60 + 600)
verifier("dix minutes : rien", MSG == [])
am._panne(ok, NOW + 82 * 60 + 1900), am._panne(ok, NOW + 82 * 60 + 2000)
verifier("trente minutes muette : dit une fois", len(MSG) == 1 and "aucune alerte" in MSG[0]["content"])
tour(130)
am._panne(ok, NOW + 130 * 60)
verifier("et quand ca repart aussi", len(MSG) == 2)
d = am.etat()
am.safe_json.write(str(am.FICHIER_ETAT), {**d, "coupe": True})
am._garder(d)
verifier("la coupure posee pendant un passage tient", am.etat()["coupe"] is True)
am.FICHIER_ETAT.unlink()
e = am.etat()
verifier("fichier efface : l'alerte continue, avec sa photo et ce qui est deja dit", not e.get("coupe") and e["acheteurs"] == ["autre", "grosclient"] and "a:dit" in e["alertes"])
am._envoyer = lambda s: ok
MSG.clear()
verifier("le message d'essai est marque essai et ne notifie personne", am.essai("1") and "ESSAI" in MSG[0]["embeds"][0]["title"]
         and MSG[0]["content"] == "" and MSG[0]["allowed_mentions"] == {"parse": []} and "http" not in json.dumps(MSG))

print(f"{OK} OK, {len(KO)} échec(s)")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
