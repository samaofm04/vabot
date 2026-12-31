# -*- coding: utf-8 -*-
"""Le rapport du shift depuis Discord. Discord est faux, rien dans data/.
    python tests_rapport_shift_discord.py
"""
import base64
import json
import re
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import pointage_discord as pt
import pointage_managers as pm
import rapport_managers as rp
import rapport_shift_discord as rs
import rapport_shift_essai as es
import safe_json
import suivi_shifts as sv

OK, KO = 0, []


def check(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


tmp = Path(tempfile.mkdtemp())
FIN = es.preparer(tmp)
CLE, UN, DEUX, TROIS, QUATRE = es.CLE, "Exemple Un", "Exemple Deux", "Exemple Trois", "Exemple Quatre"
APPELS = []
CODE = [200]
SALONS = []
lire = pt._api


def api(m, c, **k):
    APPELS.append((m, c, k.get("json")))
    if m == "GET" and "/members" in c:
        return lire(m, c)
    if m == "GET" and c.endswith("/channels"):
        return 200, SALONS
    if c.endswith("/messages") and CODE[0] != 200:
        return CODE[0], None
    return 200, {"id": f"m{len(APPELS)}"}


pt._api = api


def ecrits():
    return [a for a in APPELS if a[0] != "GET"]


def cid(action, nom="", plus=""):
    return ":".join([rs.PREFIXE + action, CLE] + ([rs._kc(nom)] if nom else []) + ([plus] if plus else []))


def ligne(nom, racine="essai"):
    d = rp.charger(*rs._cles(CLE), racine=rs._racine() if racine == "essai" else None)["chatteurs"]
    return d.get(nom) or {}


def tout(x):
    return json.dumps(x, ensure_ascii=False)


TROIS_LIGNES = {"erreur": "Trop vite", "ameliorer": "Poser une question", "ajouter": "Un vocal"}

# ─── l'interrupteur ───
check("sans fichier : essai", rs.reglages() == {"reel": False, "capture_obligatoire": False, "chatteur_recoit": False})
for mauvais in ({"mode": "REEL"}, {"mode": True}, ["reel"], {"mode": "essai"}):
    safe_json.write(str(tmp / "rapport_shift_reglages.json"), mauvais)
    check(f"{mauvais} : essai", rs.reglages()["reel"] is False)
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"mode": "reel"})
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"mode": "reel"})     # laisse un .prev « reel »
(tmp / "rapport_shift_reglages.json").write_text("{cassé")
check("fichier illisible : essai, meme si le .prev disait reel", rs.reglages()["reel"] is False)
(tmp / "rapport_shift_reglages.json").unlink()
check("fichier efface : essai, meme si le .prev disait reel", rs.reglages()["reel"] is False)

# ─── fin du shift ───
check("avant la fin : rien", rs.un_tour(FIN - timedelta(minutes=1)) == {} and not rs.journal())
check("trop tard : rien", rs.un_tour(FIN + timedelta(hours=rs.RATTRAPAGE_H)) == {})
check("a la fin : posé", rs.un_tour(FIN + timedelta(minutes=2)) == {CLE: "posé"})
check("une seule fois", rs.un_tour(FIN + timedelta(minutes=7)) == {} and len(rs.journal()) == 1)
m = rs.journal()[0]["corps"]
check("un bouton par chatteur", [b["label"] for b in m["components"][0]["components"]] == [UN, DEUX, TROIS, QUATRE])
check("l'absent est marque, et hors du compte", m["components"][0]["components"][2]["emoji"]["name"] == "❌" and "0/3" in m["embeds"][0]["description"])
check("identifiants de 100 caracteres au plus", all(len(x) <= 100 for x in re.findall(r'"custom_id": "([^"]+)"', tout(m))))

# ─── les droits ───
charge = {"type": 3, "data": {"custom_id": cid("n", UN)}, "member": {"roles": ["12"], "permissions": "0", "user": {"id": "1"}}}
check("un chatteur ne note pas", "Réservé" in rs.traiter(charge)["data"]["content"])
check("pas a nous : None", rs.traiter({"type": 3, "data": {"custom_id": "abs:x"}}) is None)

# ─── la grille ───
r = es.cliquer(cid("n", UN), False)
check("depuis le salon : en prive", r["type"] == 4 and r["data"]["flags"] == rs.EPHEMERE | rs.V2)
check("presence et dernier message", "✅ Présent" in tout(r) and "19h52" in tout(r))


def compter(x):
    if isinstance(x, list):
        return sum(compter(y) for y in x)
    return (1 if "type" in x else 0) + compter(x.get("components") or []) if isinstance(x, dict) else 0


rp.enregistrer_statut(*rs._cles(CLE), UN, "retard_j", "partiel", "Bus en panne", "@site", commentaire="Bien fini", panne=True, racine=rs._racine())
r = es.cliquer(cid("v", UN, "comportement4"), True)
check("une note remplace la grille", r["type"] == 7)
c = ligne(UN)
check("la presence du site n'est pas effacee", (c.get("etat"), c.get("partage"), c.get("pourquoi"), c.get("commentaire"), c.get("panne")) == ("retard_j", "partiel", "Bus en panne", "Bien fini", True))
check("la note et l'auteur", c.get("comportement") == 4 and c["statut_auteur"] == "@manager")
for k in ("chatting3", "reponse2", "consignes5"):
    r = es.cliquer(cid("v", UN, k), True)
c = ligne(UN)
check("les notes s'ajoutent", [c.get(k) for k, _ in rp.NOTES] == [4, 3, 2, 5])
check("note hors bornes refusee", "inconnu" in tout(es.cliquer(cid("v", UN, "chatting6"), True)) and ligne(UN)["chatting"] == 3)
check("critere inconnu refuse", "inconnu" in tout(es.cliquer(cid("v", UN, "etat1"), True)))
check("notes seules : pas encore fini", rs.manque(c, False) == ["lignes"])

# ─── les trois lignes ───
f = es.cliquer(cid("l", UN), True)
check("la fenetre : 3 lignes et la capture, 5 cases au plus", f["type"] == 9 and len(f["data"]["components"]) == 4)
check("capture facultative", f["data"]["components"][3]["component"]["required"] is False)
r = es.cliquer(cid("e", UN), True, {**TROIS_LIGNES, "ajouter": "  "})
check("une ligne vide : dit, rien ecrit", "Il manque" in tout(r) and not rs._lignes(ligne(UN))["erreur"])
r = es.cliquer(cid("e", UN), True, TROIS_LIGNES)
check("ecrites", rs._lignes(ligne(UN))["erreur"] == "Trop vite" and "Trop vite" in tout(r))
check("40 composants au plus (Discord)", compter(r["data"]["components"]) <= 40)
check("Suivant saute l'absent", "Suivant : " + DEUX in tout(r) and TROIS not in tout(es.cliquer(cid("n", DEUX), True)))
check("fini", rs.manque(ligne(UN), False) == [] and rs.manque(ligne(UN), True) == ["capture"])
check("compte a jour", "1/3" in rs.message(CLE)["embeds"][0]["description"])
mp = [j for j in rs.journal() if j["quoi"] == "au chatteur"]
check("message prive prepare, une fois", len(mp) == 1 and mp[0]["a"] == UN and "Poser une question" in mp[0]["corps"]["content"])
es.cliquer(cid("e", UN), True, TROIS_LIGNES)
check("renvoye tel quel : pas de doublon", len([j for j in rs.journal() if j["quoi"] == "au chatteur"]) == 1)
es.cliquer(cid("e", UN), True, {**TROIS_LIGNES, "erreur": "Trop tard"})
check("corrige : dit", "(corrigé)" in rs.journal()[-1]["corps"]["content"])
check("la fenetre rouvre remplie", es.cliquer(cid("l", UN), True)["data"]["components"][0]["component"]["value"] == "Trop tard")

# ─── la capture ───
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 40).decode()
r = es.cliquer(cid("e", DEUX), True, TROIS_LIGNES, base64.b64encode(b"pas une image").decode())
check("pas une image : dit, les lignes restent", "pas une image" in tout(r) and rs._lignes(ligne(DEUX))["erreur"] == "Trop vite")
r = es.cliquer(cid("e", DEUX), True, TROIS_LIGNES, PNG)
check("capture : la fiche du site est complete", rp.fiche_complete(rs._lignes(ligne(DEUX))) and "Capture jointe" in tout(r))
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"capture_obligatoire": True})
check("obligatoire : exigee si absente, pas redemandee", es.cliquer(cid("l", QUATRE), True)["data"]["components"][3]["component"]["required"] is True
      and es.cliquer(cid("l", DEUX), True)["data"]["components"][3]["component"]["required"] is False)
(tmp / "rapport_shift_reglages.json").unlink()

# ─── le rappel ───
check("pas avant 30 min", rs.un_tour(FIN + timedelta(minutes=31)) == {})
check("30 min apres : un rappel", rs.un_tour(FIN + timedelta(minutes=32)) == {CLE: "rappel"})
t = rs.journal()[-1]["corps"]
check("le manager du shift, ceux qui restent, pas l'absent", "<@900>" in t["content"] and "**2** chatteurs" in t["content"] and TROIS not in t["content"])
check("ne mentionne que lui", t["allowed_mentions"] == {"users": ["900"]})
check("un seul rappel", rs.un_tour(FIN + timedelta(minutes=40)) == {})
check("Noter ouvre le premier qui reste", DEUX in tout(es.cliquer(cid("s"), False)))

for nom in (DEUX, QUATRE):
    for k, _ in rp.NOTES:
        es.cliquer(cid("v", nom, k + "4"), True)
r = es.cliquer(cid("e", QUATRE), True, TROIS_LIGNES)
check("tout note", "Tout le shift est noté" in tout(r) and "3/3" in tout(rs.message(CLE)) and "tout est noté" in rs.message_rappel(CLE, ["900"])["content"])
check("en essai : aucun envoi a Discord", ecrits() == [])
check("en essai : le vrai rapport n'a pas bouge", not ligne(UN, "vrai").get("comportement") and ligne(UN, "vrai")["etat_auto"] == "present")

# ─── qui rappeler ───
GENS = [{"user": {"id": "1"}, "roles": ["5"]}, {"user": {"id": "2"}, "roles": ["5", "14"]}, {"user": {"id": "3"}, "roles": ["12", "14"]}]
lire = lambda m, c: (200, GENS)                         # noqa: E731
check("le role du shift passe devant", rs.destinataires("MYM", "14-20") == ["2"])
check("personne sur ce shift : ceux sans horaire", rs.destinataires("MYM", "2-8") == ["1"])
safe_json.write(str(pm.ETAT), {"presences": {"1": {"statut": "en_poste"}, "2": {"statut": "parti"}, "3": {"statut": "en_poste"}}})
check("celui qui a pointe d'abord, manager seulement", rs.destinataires("MYM", "14-20") == ["1"])
check("personne", rs.destinataires("OF", "14-20") == [])

# ─── en reel ───
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"mode": "reel"})
safe_json.write(str(pt.FICHIER_ETAT), {"salons": {"categorie": "77"}})
es.ROLES.update({"2": "MANAGEW CHETTEW", "4": "MANAGER OF"})
APPELS.clear()
check("poste pour de vrai, malgre l'essai", rs.un_tour(FIN) == {CLE: "posé"})
crees = [a for a in ecrits() if a[1].endswith("/channels")]
check("un salon, ferme a tous, sans ecriture", len(crees) == 1 and crees[0][2]["permission_overwrites"][0] == {"id": "42", "type": 0, "allow": "0", "deny": str(pt.VIEW)}
      and len(crees[0][2]["permission_overwrites"]) == 6)
es.cliquer(cid("v", UN, "chatting1"), True)
check("ecrit dans le vrai rapport", ligne(UN, "vrai").get("chatting") == 1)
APPELS.clear()
es.cliquer(cid("e", UN), True, TROIS_LIGNES)
check("rien au chatteur sans son oui", not any("/users/@me" in a[1] for a in ecrits()))
for k, _ in rp.NOTES:
    es.cliquer(cid("v", UN, k + "4"), True)
check("le message du salon se met a jour une fois, pas a chaque note", len([a for a in ecrits() if a[0] == "PATCH"]) == 1)
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"mode": "reel", "chatteur_recoit": True})
CODE[0] = 403
es.cliquer(cid("e", QUATRE), True, TROIS_LIGNES)
check("messages prives fermes : dit dans le salon", QUATRE in rs.message(CLE)["embeds"][0]["footer"]["text"])
check("rappel refuse : reessaye", rs.un_tour(FIN + timedelta(minutes=35)) == {CLE: "refusé"})
CODE[0] = 200
check("puis passe", rs.un_tour(FIN + timedelta(minutes=40)) == {CLE: "rappel"})

# ─── donnees de travers ───
APPELS.clear()
rp.enregistrer_statut(*rs._cles(CLE), QUATRE, "", "", "", "@site", notes={"chatting": 2})
rs.un_tour(FIN + timedelta(minutes=45))
check("rempli sur le site : le salon suit, sans second rappel", all(a[0] == "PATCH" for a in ecrits()))
check("remplacant ajoute sur le site : compte", (rp.enregistrer_fiche(*rs._cles(CLE), "Remplaçant", 0, "", "", "", "@site"), "1 ajouté sur le site" in tout(rs.message(CLE)))[1])
(tmp / "rapport_shift_reglages.json").unlink()

AUTRE = CLE.replace("MYM", "OF")
safe_json.write(str(sv.ETAT), {"shifts": {"n'importe quoi": {}, AUTRE: {"attendus": [
    {"nom": "Zoé d'Été", "did": ""}, {"nom": "zoé d'été", "did": "8"}, {"nom": "Indéterminé (Créatrice)", "did": ""}, {"nom": "Léo", "did": ""}]}}})
fait = rs.un_tour(FIN)
check("une cle abimee ou un faux nom ne bloque pas le shift", fait.get(AUTRE) == "posé")
ids = re.findall(r'"custom_id": "([^"]+)"', tout(rs.message(AUTRE)))
check("deux fois le meme nom : un seul bouton, son Discord garde", len(ids) == len(set(ids)) == 2 and rs.bilan(AUTRE)[0]["did"] == "8")


def c_autre(action, nom, plus=""):
    return cid(action, nom, plus).replace(CLE, AUTRE)


n = len(rs.journal())
r = es.cliquer(c_autre("e", "Léo"), True, TROIS_LIGNES)
check("sans Discord : ecrit, rien de prepare, pas dit « fermés »", "Trop vite" in tout(r) and len(rs.journal()) == n and "fermés" not in tout(rs.message(AUTRE)))
safe_json.write(str(sv.ETAT), {"shifts": {CLE.replace("14-20", "8-14"): {"attendus": []}}})
check("planning vide : rien, pas d'erreur", rs.un_tour(FIN - timedelta(hours=6)) == {})
sv.ETAT.unlink()
for prev in tmp.glob("suivi.json.prev*"):
    prev.unlink()
check("suivi absent : rien, pas d'erreur", rs.un_tour(FIN + timedelta(hours=9)) == {})
d = rs.etat()
d["shifts"] = ["abime"]
rs._ecrire(d)
check("etat abime : un clic le dit, sans casser", "plus ouvert" in tout(es.cliquer(cid("n", UN), False)))
# l'heure de Paris, quelle que soit l'horloge du serveur ; 20h-2h finit le lendemain
from datetime import datetime, timezone                 # noqa: E402
NUIT = "2026-12-30|OF|20-2"
safe_json.write(str(sv.ETAT), {"shifts": {NUIT: {"attendus": [{"nom": "Léo", "did": "9"}]}}})
check("20h-2h : pas avant 2h a Paris", rs.un_tour(datetime(2026, 12, 31, 0, 59, tzinfo=timezone.utc)) == {})
check("20h-2h : a 2h a Paris", rs.un_tour(datetime(2026, 12, 31, 1, 0, tzinfo=timezone.utc)) == {NUIT: "posé"})

# le salon deja la : repris, pas double ; ouvert a tous : refuse
safe_json.write(str(tmp / "rapport_shift_reglages.json"), {"mode": "reel"})
for droits, attendu in (([], None), ([{"id": "42", "deny": str(pt.VIEW)}], "555")):
    SALONS[:] = [{"id": "555", "name": rs.SALON, "permission_overwrites": droits}]
    rs._ecrire({"shifts": {}})
    APPELS.clear()
    rs.un_tour(FIN + timedelta(days=3))
    check(f"salon existant {bool(droits)}", rs.etat().get("salon") == attendu and ecrits() == [])

# ─── la page d'essai ───
check("page : pas de separateur casse", "</script>" in es.PAGE and "\\\\d" not in es.PAGE)

print(f"{OK} OK / {len(KO)} ECHEC(S)")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
