# -*- coding: utf-8 -*-
"""tests_visage_machine.py — la machine des visages (Studio IA) : un inconnu
ne peut ni l'écraser, ni boucher la liste des demandes. Tout se passe dans un
dossier temporaire, rien n'est lu ni écrit dans le vrai data/.

    python tests_visage_machine.py
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import flask

import studio_ia as sia

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print("  [ok]" if cond else "  [ECHEC]", nom)


sia.DOSSIER = Path(tempfile.mkdtemp()) / "studio_ia"
QUI = {"auth": False, "admin": False}
app = flask.Flask(__name__)
sia.register(app, {"is_auth": lambda: QUI["auth"], "is_admin": lambda: QUI["admin"]})
c = app.test_client()
VRAI, INTRUS, NEUF = "a" * 48, "b" * 48, "c" * 48


def en_tant_que(auth, admin=False):
    QUI.update(auth=auth, admin=admin)


def demander(nom, jeton):
    en_tant_que(False)
    r = c.post("/studio-ia/visage/machine", json={"nom": nom, "jeton": jeton})
    return r.status_code, r.get_json()["etat"]


def travail(nom, jeton):
    en_tant_que(False)
    return c.get("/studio-ia/visage/travail?nom=" + nom, headers={"X-Visage-Jeton": jeton}).status_code


def agir(nom, action):
    en_tant_que(True, True)
    r = c.post(f"/studio-ia/visage/machine/{nom}/{action}")
    en_tant_que(False)
    return r


def etat():
    return sia.etat_visage("fr", True)


def vieillir(nom, secondes):
    d = sia._machines_connues()
    d[nom]["vu_le"] = int(time.time()) - secondes
    sia._ecrire_machines(d)


def vider():
    sia._ecrire_machines({})


# --- le cas normal ---
check("première demande : en attente, aucun accès", demander("mac", VRAI) == (200, "attente") and travail("mac", VRAI) == 401)
check("l'admin la voit et l'accepte, elle travaille",
      etat()["demandes"] == ["mac"] and agir("mac", "accepter").get_json()["ok"] and travail("mac", VRAI) == 200)
check("elle se représente avec son jeton : toujours acceptée", demander("mac", VRAI) == (200, "acceptee"))

# --- l'attaque : même nom, autre jeton, sans compte ---
avant = sia._fichier_machines().read_bytes()
check("machine acceptée, autre jeton : refusé", demander("mac", INTRUS) == (400, "refusee"))
check("sa fiche n'a pas bougé d'un octet", sia._fichier_machines().read_bytes() == avant)
check("la vraie machine travaille toujours, l'intrus non", travail("mac", VRAI) == 200 and travail("mac", INTRUS) == 401)
check("aucune fausse demande à accepter", etat()["demandes"] == [] and etat()["acceptees"] == ["mac"])
check("un sosie du nom (caractère invisible) ou un nom avec « / » n'entre pas dans la liste",
      all(demander(n, INTRUS) == (400, "refusee") for n in ("mac\u200b", "m\u200bac", "mac\nx", "a/b")) and etat()["demandes"] == [])
check("un nom avec accent, apostrophe, espace ou emoji passe toujours, et se refuse",
      all(demander(n, NEUF) == (200, "attente") and agir(n, "refuser").status_code == 200 for n in ("Mac d'Été", "mac 😀")))
vieillir("mac", 90 * 86400)
check("même éteinte depuis trois mois, elle ne se remplace pas",
      demander("mac", INTRUS) == (400, "refusee") and travail("mac", VRAI) == 200)

# --- seul l'admin la retire ---
en_tant_que(False)
check("sans compte, retirer ou accepter est refusé",
      c.post("/studio-ia/visage/machine/mac/refuser").status_code == 401)
en_tant_que(True, False)
check("un compte qui n'est pas admin non plus", c.post("/studio-ia/visage/machine/mac/refuser").status_code == 403)
check("réinstallation : l'admin retire, le nouveau jeton se présente, il l'accepte",
      agir("mac", "refuser").get_json()["ok"] and travail("mac", VRAI) == 401
      and demander("mac", NEUF) == (200, "attente") and agir("mac", "accepter").get_json()["ok"]
      and travail("mac", NEUF) == 200 and travail("mac", VRAI) == 401)

# --- une demande en attente ne change pas de mains sous le clic ---
vider()
demander("mac", VRAI)
check("demande en attente encore vivante, autre jeton : refusé", demander("mac", INTRUS) == (400, "refusee"))
agir("mac", "accepter")
check("le clic accepte bien le premier jeton", travail("mac", VRAI) == 200 and travail("mac", INTRUS) == 401)
vider()
demander("mac", INTRUS)
vieillir("mac", 120)
check("demande muette depuis deux minutes : la vraie machine prend sa place",
      demander("mac", VRAI) == (200, "attente") and sia._machines_connues()["mac"]["jeton"] == VRAI)

# --- la liste ne se bouche plus ---
vider()
demander("mac", VRAI)
agir("mac", "accepter")
for i in range(30):
    demander(f"faux-{i}", f"{i:048d}")
check("30 fausses demandes : jamais plus de 10 gardées, la machine acceptée reste",
      len(etat()["demandes"]) == 10 and travail("mac", VRAI) == 200)
check("une vraie nouvelle machine passe quand même", demander("mac-2", NEUF) == (200, "attente") and "mac-2" in etat()["demandes"])
check("et l'admin peut l'accepter", agir("mac-2", "accepter").get_json()["ok"] and travail("mac-2", NEUF) == 200)
vider()
demander("mac", VRAI)
vieillir("mac", 9)          # vue il y a 9 s : elle se représente toutes les 10 s
for i in range(15):
    demander(f"faux-{i}", f"{i:048d}")
check("15 fausses demandes ne chassent pas la vraie demande : son nom reste pris",
      demander("mac", INTRUS) == (400, "refusee") and agir("mac", "accepter").get_json()["ok"]
      and travail("mac", VRAI) == 200 and travail("mac", INTRUS) == 401)
demander("faux-20", INTRUS)     # la place laissée par « mac », acceptée
vieillir("faux-0", 120)
demander("mac-4", NEUF)
check("liste pleine : la muette sort en premier, même ancienne",
      "faux-0" not in etat()["demandes"] and "mac-4" in etat()["demandes"] and len(etat()["demandes"]) == 10)
for n in etat()["demandes"]:
    vieillir(n, 2 * 86400)
demander("mac-3", INTRUS)
check("les demandes muettes depuis plus d'un jour s'effacent", etat()["demandes"] == ["mac-3"])
vider()
for i in range(12):
    d = sia._machines_connues()
    d[f"nous-{i}"] = {"jeton": f"{i:048d}", "etat": "acceptee", "vu_le": 1}
    sia._ecrire_machines(d)
check("les machines acceptées ne prennent pas les places d'attente",
      demander("mac", VRAI) == (200, "attente") and len(etat()["acceptees"]) == 12)

# --- l'écran : l'admin doit pouvoir retirer une machine acceptée ---
js = (sia.BOT_DIR / "studio_ia_app.js").read_text(encoding="utf-8")
corps = js[js.index("  function rendreMachine() {"):js.index("  // ----------------------------------------------------------------- clé --")]
banc = """
function El(t){this.tag=t;this.enfants=[];this.style={};this.ev={};}
El.prototype.appendChild=function(e){this.enfants.push(e);};
El.prototype.addEventListener=function(n,f){this.ev[n]=f;};
Object.defineProperty(El.prototype,'textContent',{set:function(t){this.t=t;this.enfants=[];},get:function(){return this.t;}});
var document={createElement:function(t){return new El(t);},createTextNode:function(t){return {tag:'#',t:t,enfants:[]};}};
var box=new El('div'),appels=[],T=__T__,S;
function $(){return box;} function maintenant(){return 1000;} function ilYA(){return '';} function toast(){}
function fmt(s,o){return s.replace(/\\{(\\w+)\\}/g,function(_,k){return o[k];});}
function post(u){appels.push(u);return Promise.resolve({ok:true});}
__CORPS__
function boutons(e){return (e.tag==='button'?[e]:[]).concat.apply(e.tag==='button'?[e]:[],e.enfants.map(boutons));}
function textes(e){return (e.t||'')+e.enfants.map(textes).join('|');}
function voir(admin,v){S={type:'visage',admin:admin,visage:v};box.enfants=[];rendreMachine();
  var b=boutons(box);appels=[];b.forEach(function(x){if(x.ev.click&&x.t!==T.visage_copier){x.ev.click();}});
  return {boutons:b.map(function(x){return x.t;}),appels:appels,texte:textes(box)};}
console.log(JSON.stringify([
  voir(true,{machines:[],demandes:[],acceptees:['mac é'],commande:'x'}),
  voir(true,{machines:[],demandes:['neuf'],acceptees:[],commande:'x'}),
  voir(false,{machines:[]}),
  voir(true,{machines:[{nom:'mac',vu_le:990}],demandes:[],acceptees:['mac']})]));
"""
for lg in ("fr", "en"):
    t = sia.T[lg]
    src = banc.replace("__T__", json.dumps(t)).replace("__CORPS__", corps)
    r = subprocess.run(["node", "-e", src], capture_output=True, text=True)
    a, b, v, m = json.loads(r.stdout) if r.returncode == 0 else [{"boutons": [], "appels": [], "texte": r.stderr}] * 4
    check(f"écran {lg} : la machine acceptée a son bouton Retirer, qui appelle la bonne adresse",
          t.get("visage_retirer") in a["boutons"] and "mac é" in a["texte"]
          and a["appels"] == ["/studio-ia/visage/machine/mac%20%C3%A9/refuser"])
    check(f"écran {lg} : une demande garde Accepter et Refuser",
          b["boutons"][:2] == [t["visage_accepter"], t["visage_refuser"]] and len(b["appels"]) == 2)
    check(f"écran {lg} : rien pour un compte non admin, rien quand la machine est en ligne",
          v["texte"] and v["boutons"] == [] and m["texte"] and m["boutons"] == [])
check("studio_ia_app.js : node --check",
      subprocess.run(["node", "--check", str(sia.BOT_DIR / "studio_ia_app.js")], capture_output=True).returncode == 0)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
