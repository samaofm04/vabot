"""Page à part d'UN profil AdsPower : youl4b.com/oc/<lien> (29/12/2026).

Demande du propriétaire : un collègue vérifie OnlyChat (Maddy) dans le profil 106
« MYM fan » (proxy US), et rien d'autre — « j'ai pas envie qu'il ait accès
directement à tous les profils ». Il n'a pas de compte sur le site : son lien
personnel fait foi (comme l'assistant vocal), et un admin le coupe sur /oc-acces.

L'image et les entrées ne passent pas par Flask : la page ouvre une WebSocket sur
/oc-flux, que nginx envoie droit au relais du Mac (tunnel 43011). L'attente longue
de /adspower payait un aller-retour de tunnel par image. Le relais n'accepte que le
jeton signé donné ici (`portee:<profil>:<fin>`, HMAC du secret du relais), qui ne
nomme QUE le profil 106 ; il refuse tout autre profil et toute adresse hors
OnlyChat, quoi que la page envoie. Le jeton dure 20 minutes et la page le renouvelle :
un lien coupé ferme donc la page en 20 minutes au plus.
"""
import hashlib
import hmac
import html
import json
import secrets
import time
from pathlib import Path

import safe_json

PROFIL = "k1kjulg1"          # AdsPower n°106 « MYM fan », groupe MYM, proxy US
TITRE = "OnlyChat · Maddy"
ACCES = Path("data") / "oc_acces.json"
SECRET = Path("data") / "adspower_relais.secret"
DUREE = 1200


def charger():
    try:
        d = json.loads(ACCES.read_text(encoding="utf-8"))
        if isinstance(d.get("acces"), dict):
            return d
    except (OSError, ValueError, AttributeError):
        pass
    return {"acces": {}}


def creer_acces(nom):
    nom = " ".join(str(nom or "").split())[:40]
    if not nom:
        return None
    d = charger()
    jeton = secrets.token_urlsafe(18)
    d["acces"][jeton] = {"nom": nom, "actif": True, "cree": int(time.time()), "vu": 0}
    safe_json.write(ACCES, d)
    return jeton


def modifier_acces(jeton, actif):
    d = charger()
    a = d["acces"].get(str(jeton or ""))
    if not a:
        return False
    a["actif"] = bool(actif)
    safe_json.write(ACCES, d)
    return True


def acces(jeton):
    a = charger()["acces"].get(str(jeton or ""))
    return a if a and a.get("actif") else None


def noter_visite(jeton):
    """Dernière visite, pour /oc-acces. Une écriture toutes les 5 minutes au plus."""
    d = charger()
    a = d["acces"].get(jeton)
    if a and time.time() - (a.get("vu") or 0) > 300:
        a["vu"] = int(time.time())
        safe_json.write(ACCES, d)


def jeton_flux():
    """Jeton du relais pour ce seul profil, ou None si le secret manque."""
    try:
        gate = SECRET.read_text().strip()
    except OSError:
        return None
    fin = int(time.time()) + DUREE
    sig = hmac.new(gate.encode(), f"portee:{PROFIL}:{fin}".encode(), hashlib.sha256).hexdigest()
    return f"{PROFIL}.{fin}.{sig}"


def _entetes(r):
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


def page_admin(base):
    d = charger()
    lignes = []
    for jeton, a in sorted(d["acces"].items(), key=lambda kv: (not kv[1].get("actif"), kv[1].get("nom", "").lower())):
        vu = time.strftime("%d/%m %H:%M", time.localtime(a["vu"])) if a.get("vu") else "jamais"
        url = f"{base}/oc/{jeton}"
        lignes.append(
            f"<tr class='{'' if a.get('actif') else 'off'}'><td>{html.escape(a.get('nom', ''))}</td>"
            f"<td><input readonly value='{html.escape(url)}' onclick='this.select()'></td><td>{vu}</td>"
            f"<td><form method='post'><input type='hidden' name='jeton' value='{html.escape(jeton)}'>"
            f"<button name='action' value='{'couper' if a.get('actif') else 'rouvrir'}'>"
            f"{'Couper' if a.get('actif') else 'Rouvrir'}</button></form></td></tr>")
    return ADMIN.replace("@@LIGNES@@", "".join(lignes) or "<tr><td colspan=4>Aucun lien.</td></tr>")


def page(jeton):
    cfg = json.dumps({"base": f"/oc/{jeton}"}).replace("<", "\\u003c")
    return PAGE.replace("@@CFG@@", cfg).replace("@@TITRE@@", html.escape(TITRE))


def register(app, h):
    from flask import Response, jsonify, redirect, request

    def _admin():
        return h["is_auth"]() and h["is_admin"]()

    @app.route("/oc-acces", methods=["GET", "POST"])
    def oc_acces_page():
        if not _admin():
            return redirect("/")
        if request.method == "POST":
            if (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
                return _entetes(Response("Envoi refusé.", status=403, mimetype="text/plain"))
            act = request.form.get("action")
            if act == "creer":
                creer_acces(request.form.get("nom"))
            elif act in ("couper", "rouvrir"):
                modifier_acces(request.form.get("jeton"), act == "rouvrir")
            return redirect("/oc-acces")
        return _entetes(Response(page_admin(h["site_public"](request.url_root)), mimetype="text/html"))

    @app.route("/oc/<jeton>")
    def oc_page(jeton):
        if not acces(jeton):
            return _entetes(Response("Ce lien n'est pas (ou plus) actif.", status=404, mimetype="text/plain"))
        noter_visite(jeton)
        return _entetes(Response(page(jeton), mimetype="text/html"))

    @app.route("/oc/<jeton>/jeton")
    def oc_jeton(jeton):
        if not acces(jeton):
            return _entetes(jsonify({"ok": False, "erreur": "lien coupé"})), 404
        j = jeton_flux()
        if not j:
            return _entetes(jsonify({"ok": False, "erreur": "secret du relais absent sur le serveur"})), 503
        noter_visite(jeton)
        return _entetes(jsonify({"ok": True, "j": j}))


ADMIN = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Accès OnlyChat Maddy · YouLab</title><style>
body{margin:0;background:#0f0f0f;color:#eee;font:14px/1.45 Inter,-apple-system,sans-serif;padding:24px}
h1{font-size:18px;margin:0 0 4px}p{color:#aaa;margin:0 0 18px}table{border-collapse:collapse;width:100%;max-width:900px}
td{padding:8px;border-bottom:1px solid #2a2a2a}tr.off td{color:#666}input{background:#1a1a1a;color:#eee;border:1px solid #3a3a3a;border-radius:6px;padding:6px 8px;width:100%}
button{background:#3b82f6;color:#fff;border:0;border-radius:6px;padding:7px 12px;cursor:pointer}form.n{display:flex;gap:8px;max-width:420px;margin:18px 0}
</style></head><body><h1>Accès OnlyChat · Maddy</h1>
<p>Un lien par personne. Il n'ouvre que le profil AdsPower 106 « MYM fan », sur OnlyChat, et rien d'autre du site. Couper un lien ferme sa page en 20 minutes au plus.</p>
<table>@@LIGNES@@</table>
<form class="n" method="post"><input name="nom" placeholder="Nom de la personne" maxlength="40" required><button name="action" value="creer">Créer un lien</button></form>
</body></html>"""


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>@@TITRE@@ · YouLab</title>
<style>
:root{color-scheme:dark;--bg:#0f0f0f;--rail:#0a0a0a;--pan:#1a1a1a;--bd:#2a2a2a;--tx:#eee;--tx2:#aaa;--acc:#3b82f6;--ok:#4ade80;--err:#f87171}
*{box-sizing:border-box}[hidden]{display:none!important}html,body{height:100%;margin:0;overflow:hidden}
body{background:var(--bg);color:var(--tx);font:13px/1.4 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;display:flex;flex-direction:column}
.top{display:flex;align-items:center;gap:8px;padding:0 10px;height:42px;flex:none;border-bottom:1px solid var(--bd);background:var(--rail)}
.logo{width:22px;height:22px;border-radius:6px;display:grid;place-items:center;background:linear-gradient(135deg,rgba(59,130,246,.25),rgba(168,85,247,.18))}
.logo i{width:7px;height:7px;border-radius:50%;background:var(--acc)}
b.t{font-weight:600;margin-right:6px;white-space:nowrap}
.bt{background:var(--pan);border:1px solid var(--bd);color:var(--tx);border-radius:7px;height:28px;min-width:30px;padding:0 9px;cursor:pointer;font:inherit}
.bt:hover{border-color:#3a3a3a}.ongs{display:flex;gap:4px;overflow:auto;flex:1;min-width:0}
.ong{max-width:200px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--tx2)}.ong.ici{color:var(--tx);border-color:var(--acc)}
.etat{margin-left:auto;color:var(--tx2);white-space:nowrap;font-variant-numeric:tabular-nums}.etat i{display:inline-block;width:7px;height:7px;border-radius:50%;background:#555;margin-right:6px}
.etat.ok i{background:var(--ok)}.etat.ko i{background:var(--err)}
.scene{flex:1;min-height:0;position:relative;display:grid;place-items:center;background:#000}
canvas{display:block;outline:none;cursor:default;touch-action:none;background:#111}
.voile{position:absolute;inset:0;display:grid;place-items:center;background:rgba(0,0,0,.72);text-align:center}
.voile div{max-width:360px;color:var(--tx2)}.voile b{display:block;color:var(--tx);font-size:15px;margin-bottom:8px}
.voile .bt{margin-top:14px;background:var(--acc);border-color:var(--acc);height:34px;padding:0 16px}
</style></head><body>
<div class="top"><span class="logo"><i></i></span><b class="t">@@TITRE@@</b>
<button class="bt" id="retour" title="Page précédente">←</button><button class="bt" id="avant" title="Page suivante">→</button>
<button class="bt" id="recharger" title="Recharger">⟳</button><button class="bt" id="accueil" title="Revenir sur OnlyChat">⌂</button>
<div class="ongs" id="ongs"></div><span class="etat" id="etat"><i></i>Connexion…</span></div>
<div class="scene" id="scene"><canvas id="ecran" tabindex="0"></canvas>
<div class="voile" id="voile"><div><b id="vt">Connexion…</b><span id="vm"></span><br><button class="bt" id="vb" hidden>Ouvrir OnlyChat</button></div></div></div>
<script>
(function(){
var CFG=@@CFG@@;
var ecran=document.getElementById('ecran'),ctx=ecran.getContext('2d'),scene=document.getElementById('scene');
var etatEl=document.getElementById('etat'),voile=document.getElementById('voile'),vt=document.getElementById('vt'),vm=document.getElementById('vm'),vb=document.getElementById('vb');
var ws=null,fini=false,essais=0,img={w:16,h:9},images=0,fps=0,rtt=0,decode=false,enAttente=null,dernier=Date.now();
function montrer(t,m,bouton){vt.textContent=t;vm.textContent=m||'';vb.hidden=!bouton;voile.hidden=false;}
function cacher(){voile.hidden=true;}
function statut(ok,txt){etatEl.className='etat '+(ok?'ok':'ko');etatEl.lastChild.textContent=txt;}
function envoyer(o){if(ws&&ws.readyState===1)ws.send(JSON.stringify(o));}
// Taille affichée : l'image entière, centrée, sans déformer.
function caler(){var W=scene.clientWidth,H=scene.clientHeight,r=Math.min(W/img.w,H/img.h);ecran.style.width=Math.floor(img.w*r)+'px';ecran.style.height=Math.floor(img.h*r)+'px';}
window.addEventListener('resize',caler);
function dessiner(blob){
  if(decode){enAttente=blob;return;}
  decode=true;
  createImageBitmap(blob).then(function(b){
    if(ecran.width!==b.width||ecran.height!==b.height){ecran.width=b.width;ecran.height=b.height;img={w:b.width,h:b.height};caler();}
    ctx.drawImage(b,0,0);b.close();images++;cacher();
  }).catch(function(){}).then(function(){decode=false;if(enAttente){var n=enAttente;enAttente=null;dessiner(n);}});
}
function jeton(){return fetch(CFG.base+'/jeton',{cache:'no-store'}).then(function(r){return r.json().then(function(d){d.code=r.status;return d;});});}
function connecter(){
  if(fini)return;
  jeton().then(function(d){
    if(d.code===404){fini=true;montrer('Lien coupé','Ce lien n’est plus actif. Demandez-en un nouveau.');statut(false,'coupé');return;}
    if(!d.ok)throw new Error(d.erreur||'serveur');
    ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/oc-flux?j='+encodeURIComponent(d.j));
    ws.binaryType='blob';
    ws.onopen=function(){essais=0;statut(true,'en ligne');};
    ws.onmessage=function(e){
      if(typeof e.data!=='string'){ws.send('{"t":"a"}');dessiner(e.data);return;}
      var m;try{m=JSON.parse(e.data);}catch(x){return;}
      if(m.t==='pong'){rtt=Date.now()-m.ts;}
      else if(m.t==='onglets')onglets(m);
      else if(m.t==='fin'){ws.close();}
      else if(m.t==='etat'){
        if(m.etat==='ferme')montrer('Le navigateur est fermé','Il s’ouvre sur le Mac, sans fenêtre, en 20 à 40 secondes.',true);
        else if(m.etat==='lancement')montrer('Ouverture d’OnlyChat…','20 à 40 secondes.');
        else if(m.etat==='erreur')montrer('Problème sur le Mac',m.msg||'',true);
      }
    };
    ws.onclose=function(){ws=null;if(fini)return;statut(false,'reconnexion…');essais++;setTimeout(connecter,Math.min(8000,500*essais));};
  }).catch(function(){statut(false,'Mac injoignable');montrer('Le Mac ne répond pas','Nouvel essai dans quelques secondes.');essais++;setTimeout(connecter,Math.min(8000,1000*essais));});
}
vb.onclick=function(){envoyer({t:'lancer'});montrer('Ouverture d’OnlyChat…','20 à 40 secondes.');};
['retour','avant','recharger','accueil'].forEach(function(k){document.getElementById(k).onclick=function(){envoyer({t:k});ecran.focus();};});
var ongsEl=document.getElementById('ongs');
function onglets(m){
  ongsEl.innerHTML='';
  if(m.l.length<2)return;
  m.l.forEach(function(o){var b=document.createElement('button');b.className='bt ong'+(o.tid===m.actif?' ici':'');b.textContent=o.titre||o.hote;b.title=o.hote;
    b.onclick=function(){envoyer({t:'onglet',tid:o.tid});ecran.focus();};ongsEl.appendChild(b);});
}
// Renouvelle le jeton du relais (20 min) ; un lien coupé ne le reçoit plus.
setInterval(function(){jeton().then(function(d){if(d.ok)envoyer({t:'jeton',j:d.j});else if(d.code===404){fini=true;if(ws)ws.close();montrer('Lien coupé','Ce lien n’est plus actif.');}}).catch(function(){});},600000);
setInterval(function(){envoyer({t:'ping',ts:Date.now()});fps=images;images=0;if(ws&&ws.readyState===1)statut(true,fps+' img/s · '+rtt+' ms');},1000);

// --- Entrées : souris, molette, clavier, coller ---
function pos(e){var r=ecran.getBoundingClientRect();return{x:Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y:Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))};}
function mods(e){return (e.altKey?1:0)|(e.ctrlKey?2:0)|(e.metaKey?4:0)|(e.shiftKey?8:0);}
function entree(o){envoyer({t:'e',e:o});}
var bouge=null,molette={dx:0,dy:0,x:.5,y:.5},prevu=false,tactile=null;
function tic(){prevu=false;if(bouge){entree(bouge);bouge=null;}if(molette.dx||molette.dy){entree({type:'molette',x:molette.x,y:molette.y,dx:molette.dx,dy:molette.dy});molette.dx=molette.dy=0;}}
function prevoir(){if(!prevu){prevu=true;requestAnimationFrame(tic);}}
ecran.addEventListener('pointerdown',function(e){
  e.preventDefault();ecran.focus();var p=pos(e);
  if(e.pointerType==='touch'){tactile={x:e.clientX,y:e.clientY,p:p,bouge:false};return;}
  ecran.setPointerCapture(e.pointerId);
  if(bouge){entree(bouge);bouge=null;}
  entree({type:'down',x:p.x,y:p.y,bouton:e.button,clics:e.detail||1,mods:mods(e)});
});
ecran.addEventListener('pointermove',function(e){
  var p=pos(e);
  if(e.pointerType==='touch'){
    if(!tactile)return;var dx=e.clientX-tactile.x,dy=e.clientY-tactile.y;
    if(Math.abs(dx)+Math.abs(dy)>6)tactile.bouge=true;
    if(tactile.bouge){molette.x=p.x;molette.y=p.y;molette.dx-=dx*1.5;molette.dy-=dy*1.5;tactile.x=e.clientX;tactile.y=e.clientY;prevoir();}
    return;
  }
  bouge={type:'move',x:p.x,y:p.y,appuye:e.buttons&1?1:0,mods:mods(e)};prevoir();
});
ecran.addEventListener('pointerup',function(e){
  var p=pos(e);
  if(e.pointerType==='touch'){if(tactile&&!tactile.bouge){entree({type:'down',x:p.x,y:p.y,bouton:0,clics:1});entree({type:'up',x:p.x,y:p.y,bouton:0,clics:1});}tactile=null;return;}
  if(bouge){entree(bouge);bouge=null;}
  entree({type:'up',x:p.x,y:p.y,bouton:e.button,clics:e.detail||1,mods:mods(e)});
});
ecran.addEventListener('contextmenu',function(e){e.preventDefault();});
ecran.addEventListener('wheel',function(e){
  e.preventDefault();var p=pos(e),k=e.deltaMode===1?40:e.deltaMode===2?800:1;
  molette.x=p.x;molette.y=p.y;molette.dx+=e.deltaX*k;molette.dy+=e.deltaY*k;prevoir();
},{passive:false});
var CMD={a:'selectAll',z:'undo',x:'cut',c:'copy'};
ecran.addEventListener('keydown',function(e){
  if(e.isComposing||e.key==='Dead'||e.key==='Unidentified')return;
  var cmdk=e.metaKey||e.ctrlKey,k=e.key.length===1?e.key.toLowerCase():'';
  if(cmdk&&k==='v')return;               // laissé au navigateur : l'évènement « coller » envoie le texte
  e.preventDefault();
  var o={type:'touche',key:e.key,code:e.code,mods:mods(e)};
  if(cmdk&&CMD[k])o.cmd=[k==='z'&&e.shiftKey?'redo':CMD[k]];
  entree(o);
});
document.addEventListener('paste',function(e){var t=(e.clipboardData||window.clipboardData).getData('text');if(t){e.preventDefault();entree({type:'texte',texte:t});}});
ecran.focus();
connecter();
})();
</script></body></html>"""
