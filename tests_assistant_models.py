# -*- coding: utf-8 -*-
"""Verifications d'assistant_models, sans reseau, sans Telegram, sans vraies donnees.

python tests_assistant_models.py
"""
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

from flask import Flask
from PIL import Image

import assistant_models as am

ECHECS = []
T = Path(tempfile.mkdtemp())
am.DATA, am.FICHIER, am.VUES = T, T / "assistant_models.json", T / "tenues_vues"
am.VUES.mkdir()


def ok(cond, texte):
    print(("  ok  " if cond else "  ECHEC  ") + texte)
    if not cond:
        ECHECS.append(texte)


def poser(nom, d):
    (T / nom).write_text(json.dumps(d), encoding="utf-8")


recus = {"a": {"feed": 0, "push": 5, "historias": 3, "lifestyle": 0}, "b": {k: 30 for k in am.CATEGORIES}}
sys.modules["telegram_content_goals"] = types.SimpleNamespace(
    targets=lambda root, m, sem: {"reels": 0, **{k: 21 for k in am.CATEGORIES}} if m != "c" else 1 / 0)
sys.modules["telegram_drive_counts"] = types.SimpleNamespace(
    combined=lambda root, m, c, sem, photo, telegram_active: {"total": recus[m][c]})
poser("telegram_content_tracking.json", {"a": {}, "b": {"display_name": "Bea Test"}, "c": {}, "test": {}})
poser("telegram_general_recaps.json", {"a:2026-12-14 au 2026-12-20": {"text": "📊 <b>ANNA · Resumen semanal</b>"}})
poser("telegram_platform_drive.json", {"models": {"a": {"queues": {"instructions": [
    {"name": "Serie 2", "status": "now", "url": "https://drive.google.com/drive/folders/xyz"}]}}}})
poser("telegram_script_progress.json", {"models": {"a": {"xyz": {"filled": 3, "total": 11, "complete": False}, "o": {"complete": True}}}})
MAINT = dt.datetime.now().timestamp()
poser("tenues_registre.json", {"a": {"sources": {
    "p1": {"quand": [MAINT - 100, 1], "nom": "a.jpg"}, "p2": {"quand": [MAINT - 50, 1], "nom": "b.heic"},
    "v": {"quand": [MAINT, 1], "nom": "c.mp4"}, "vieux": {"quand": [MAINT - 90 * 86400, 1], "nom": "d.jpg"}}}})
Image.new("RGB", (360, 480)).save(am.VUES / "p1-v.jpg")
for n in ("p2", "v", "vieux"):
    Image.new("RGB", (480, 270)).save(am.VUES / f"{n}-v.jpg")

demandes = []


def claude(cle, systeme, messages, schema, modele=am.MODELE, attente=50):
    demandes.append((systeme, messages))
    if schema is am.SCHEMA_PHOTO:
        return {"maquillage": "marqué"}
    if schema is am.SCHEMA_REPONSE:
        return {"es": "Gracias", "fr": "Merci", "prevenir": True, "raison": "elle est malade"}
    return {"messages": [{"cle": k, "es": f"hola {k} {len(demandes)}", "fr": f"salut {k}"} for k in am.TYPES
                         if f"- {k} (" in messages[0]["content"]]}


am._claude = claude
proprio = [True]
app = Flask(__name__)
am.register(app, {"is_auth": lambda: True, "is_proprio": lambda: proprio[0], "cle": lambda: "x"})
W = app.test_client()


def api(quoi, code=200, **j):
    r = W.post("/assistant-models/api/" + quoi, json=j)
    ok(r.status_code == code, f"{quoi} repond {code}" + ("" if r.status_code == code else f" (recu {r.status_code} {r.get_json()})"))
    return r.get_json()


d = api("lire")["models"]
ok(list(d) == ["a", "b", "c"] and [x["prenom"] for x in d.values()] == ["Anna", "Bea", "C"], "les prenoms du recap, sans la model d'essai")
ok(d["a"]["cat"]["push"] == [5, 21] and d["c"]["illisible"] and d["c"]["cat"]["push"][0] is None, "un compte illisible se dit, il ne vaut pas zero")
ok(d["a"]["script"] == {"nom": "Serie 2", "faites": 3, "total": 11, "finis": 1}, "le script en cours")
ok(d["a"]["photos"] == 2 and d["a"]["analyse"] is None, "ni video ni vieille photo")
f = am.faits(d["c"])
ok("n'en cite aucun" in f and "Photos : pas analysées" in f, "rien d'invente quand le site ne sait pas")
ok("Il manque encore : Feed, Push, Historias, Día a día" in am.faits(d["a"]) and "atteint" in am.faits(d["b"]), "ce qui manque")

m = api("generer", m="a")["messages"]
ok(set(m) == set(am.TYPES), "un message par jour de la semaine")
ok("contenu2" not in api("generer", m="b")["messages"], "objectif atteint : pas de deuxieme rappel")
avant = m["reels"]["es"]
m2 = api("generer", m="a", cles=["reels"], consigne="plus court")["messages"]
ok(m2["reels"]["es"] != avant and m2["script"] == m["script"], "une autre version ne touche pas aux autres")
ok("plus court" in demandes[-1][1][0]["content"] and avant in demandes[-1][1][0]["content"], "la consigne et l'ancien texte sont donnes")
ok(api("bon", m="a", cle="reels")["bon"] is True and len(am.charger()["bons"]) == 1, "« c'est bon » devient un exemple")
api("generer", m="b")
ok(m2["reels"]["es"] in demandes[-1][1][0]["content"], "l'exemple sert aux autres models")
ok(api("bon", m="a", cle="reels")["bon"] is False and not am.charger()["bons"], "et se retire")
api("bon", 400, m="b", cle="contenu2")
api("remarque", m="a", texte="  trop de   filtres ")
ok("trop de filtres" in am.faits(am.etats()["a"]), "la remarque arrive dans les faits")
ok(api("regler", cle="script", on=False)["eteints"] == ["script"] and "script" not in api("generer", m="a")["messages"], "un rappel eteint n'est pas ecrit")
api("regler", 400, cle="autre", on=True)

p = api("photos", m="a")
ok(p["analyse"] == {"vues": 2, "maquillage": 2, "couchees": 1, "courtes": 1} and p["ratees"] == 0, "maquillage et format des photos")
n = len(demandes)
api("photos", m="a")
ok(len(demandes) == n, "une photo deja regardee ne l'est pas deux fois")
api("photos", 400, m="b")

r = api("parler", m="a", fil=[{"moi": 1, "t": "x"}, {"t": "je suis malade"}])
ok(r["prevenir"] and demandes[-1][1] == [{"role": "user", "content": "je suis malade"}], "elle parle en premier, le patron est prevenu")
api("parler", 400, m="a", fil=[])
api("generer", 404, m="inconnue")
g = json.loads(am.FICHIER.read_text(encoding="utf-8"))
g["models"]["a"]["semaine"] = "vieille"
am._ecrire(g)
ok(am.etats()["a"]["messages"] == {}, "les messages d'une autre semaine ne reviennent pas")

page = W.get("/assistant-models")
ok('"lola": [["MYM", 1116], ["OF", 3673]]' in page.get_data(as_text=True), "la photo MYM et la photo OF de chacune")
ok(page.status_code == 200 and "/*CFG*/" not in page.get_data(as_text=True), "la page")
if shutil.which("node"):
    js = page.get_data(as_text=True).split("<script>")[1].split("</script>")[0]
    (T / "p.js").write_text(js, encoding="utf-8")
    ok(subprocess.run(["node", "--check", str(T / "p.js")], capture_output=True).returncode == 0, "le script de la page est valide")
proprio[0] = False
ok(W.get("/assistant-models").status_code == 302, "la page est au proprietaire seul")
api("lire", 403)
source = Path(am.__file__).read_text(encoding="utf-8")
ok(not any(x in source for x in ("sendMessage", "api.telegram", "tg_router", "import requests")), "aucun moyen d'ecrire sur Telegram")

shutil.rmtree(T, ignore_errors=True)
print(f"\n{len(ECHECS)} echec(s)")
raise SystemExit(bool(ECHECS))
