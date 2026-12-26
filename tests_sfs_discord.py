# -*- coding: utf-8 -*-
"""La categorie SFS de YouLab AGENCY : fiches, plannings, mise a jour sur place.

    python tests_sfs_discord.py

Aucun appel a Discord : l'API est simulee et l'etat vit dans un dossier temporaire.
"""
import io
import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

import pointage_discord as pt
import sfs_discord as sd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


sd.ETAT = Path(tempfile.mkdtemp()) / "sfs.json"
APPELS, PERDUS, REFUS = [], set(), {"on": False}


def api(methode, chemin, **kw):
    corps = kw.get("json") or json.loads((kw.get("data") or {}).get("payload_json") or "null")
    APPELS.append((methode, chemin, corps, (kw.get("files") or {}).get("files[0]")))
    if chemin == "/users/@me":
        return 200, {"id": "555"}
    if REFUS["on"] and "/messages" in chemin:
        return 500, {}
    if methode == "PATCH" and chemin.rsplit("/", 1)[1] in PERDUS:
        return 404, {}
    return (204 if methode == "DELETE" else 200), {"id": chemin.rsplit("/", 1)[1] if methode == "PATCH" else str(1000 + len(APPELS))}


pt._api, pt.guilde = api, lambda: "999"
pt._id_role = lambda n: {"CHATTER OF": "11", "MANAGER OF": "21", "BOSS": "1"}.get(n)
SAM = datetime(2026, 12, 26, 18, 0, tzinfo=pt._zone())
LU = {"comptes": [{"cle": "OF|lola", "nom": "Lola ღ", "plat": "OF"}, {"cle": "MYM|emmabrn", "nom": "Emmabrn", "plat": "MYM"}],
      "sfs": {"OF|lola": [{"d": "2026-12-27", "t": "18:00", "qui": "@mya", "etat": "prevu", "photo": "/nulle/part.jpg"}]},
      "ok": {"OF": True, "MYM": True}}
FICHES = {"mym": "SFS DISPO MYM\n\nMODELE 1 :", "of-us": ""}


def tour(quand=SAM):
    APPELS.clear()
    return sd.un_tour(lambda a, b: LU, lambda: dict(FICHES), maintenant=quand)


b = tour()
crees = [j for m, c, j, _ in APPELS if m == "POST" and c.endswith("/channels")]
verifier("une categorie, deux salons dedans", [j["name"] for j in crees] == [sd.CATEGORIE, sd.SALON_FICHE, sd.SALON_PLANNING]
         and all(j["parent_id"] == sd.etat()["salons"]["categorie"] for j in crees[1:]))
droits = {o["id"]: o for o in crees[2]["permission_overwrites"]}
verifier("cache a tous, lu par l'equipe, personne n'y ecrit", int(droits["999"]["deny"]) & pt.VIEW
         and all(int(droits[i]["allow"]) & pt.VIEW and int(droits[i]["deny"]) & pt.SEND for i in ("11", "21", "1")))
imgs = [(c, j, f) for m, c, j, f in APPELS if f]
verifier("une image par compte", len(imgs) == 2 and all(Image.open(io.BytesIO(f[1])).width == sd.LARGEUR for _, _, f in imgs))
verifier("l'image est dans l'encadre", imgs[0][1]["embeds"][0]["image"]["url"] == "attachment://planning.png")
verifier("compte sans SFS : dit", "Aucun SFS" in imgs[1][1]["embeds"][0]["description"] and "1 SFS à venir" in imgs[0][1]["embeds"][0]["description"])
textes = [j["content"] for _, c, j, _ in APPELS if j and j.get("content")]
verifier("fiche du site telle quelle, page vide sautee", textes == [FICHES["mym"]])
verifier("aucune mention qui sonne", all(j["allowed_mentions"] == {"parse": []} for m, c, j, _ in APPELS if c.endswith("/messages")))

tour()
verifier("rien n'a change : aucun message", not [a for a in APPELS if "/messages" in a[1]])
LU["sfs"]["OF|lola"][0]["t"] = "19:00"
b = tour()
verifier("un SFS deplace : seul ce planning, modifie sur place", [a[0] for a in APPELS if "/messages" in a[1]] == ["PATCH"] and b["OF|lola"] == "posé")
verifier("l'ancienne image est remplacee", next(a[2] for a in APPELS if a[0] == "PATCH")["attachments"] == [{"id": 0, "filename": "planning.png"}])
FICHES["mym"] += "\n-> Abonnes : 10"
tour()
verifier("fiche changee : modifiee", [a[0] for a in APPELS if "/messages" in a[1]] == ["PATCH"])

LU["ok"]["OF"], garde = False, LU["sfs"].pop("OF|lola")
b = tour()
verifier("releve vide : le planning reste", not [a for a in APPELS if "/messages" in a[1]])
LU["ok"]["OF"], LU["sfs"]["OF|lola"] = True, garde
coupe = LU["comptes"].pop(1)
b = tour()
verifier("compte coupe sur le site : retire du salon", b.get("MYM|emmabrn") == "retiré" and "MYM|emmabrn" not in sd.etat()["plannings"])
tout, LU["comptes"] = LU["comptes"], []
tour()
verifier("aucun compte lu : rien n'est retire", "OF|lola" in sd.etat()["plannings"])
LU["comptes"] = tout + [coupe]
REFUS["on"] = True
b = tour()
verifier("Discord refuse : rien n'est note comme pose", b["MYM|emmabrn"] == "erreur" and "MYM|emmabrn" not in sd.etat()["plannings"])
REFUS["on"] = False
verifier("puis repris au passage suivant", tour()["MYM|emmabrn"] == "posé")
PERDUS.add(sd.etat()["plannings"]["OF|lola"]["id"])
b = tour(SAM + timedelta(days=1))
verifier("lendemain, message supprime a la main : repose", b["OF|lola"] == "posé" and any(a[0] == "POST" and a[3] for a in APPELS))
gros = [{"d": "2026-12-27", "t": f"{h:02d}:00", "qui": "@" + "x" * 60, "etat": "retire", "photo": ""} for h in range(8)]
verifier("huit SFS le meme jour : tous dessines", Image.open(io.BytesIO(sd.dessiner("A", "OF", gros, SAM.date()))).height > 8 * sd.CARTE)
print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
