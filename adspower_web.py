"""Fenêtres AdsPower sur youl4b.com/adspower (admins seulement).

AdsPower et ses navigateurs tournent sur le Mac du propriétaire. Le site ne les
voit qu'à travers un relais (~/Documents/ADSPOWER-chatnow/relais.mjs, Mac
127.0.0.1:3611) joint par un tunnel SSH inverse (VPS 127.0.0.1:43011). Le relais
garde la clé AdsPower : elle ne passe jamais par ce serveur.

Ce module ne fait que relayer, après contrôle admin, en ajoutant le secret
partagé `X-Ads-Gate` (data/adspower_relais.secret) — sans lui, n'importe quel
processus du VPS aurait pu piloter les navigateurs par le tunnel.

L'image arrive par « attente longue » (/image?apres=<n> rend la prochaine image
ou 204 au bout de 2 s) plutôt que par un flux MJPEG : Cloudflare et nginx
gardent parfois un flux en mémoire tampon, une suite de petites réponses jamais.
"""
import os
from pathlib import Path

RELAIS = os.environ.get("ADSPOWER_RELAIS", "http://127.0.0.1:43011")
SECRET = Path("data") / "adspower_relais.secret"

# Ce que la page a le droit de demander au relais, et le délai de chacun.
# /lancer attend qu'AdsPower ait ouvert le navigateur (jusqu'à ~1 min au premier lancement).
_OPS_GET = {"profils": 30, "onglets": 10, "image": 6, "miniature": 12}
# /creer crée le profil puis le lance : deux attentes AdsPower à la suite.
# /rotation demande une nouvelle IP à HexaProxy (proxy commun à tous les profils).
_OPS_POST = {"supprimer": 60, "rotation": 70, "creer": 150, "lancer": 90, "fermer": 30, "entree": 10, "aller": 15, "retour": 10,
             "avant": 10, "recharger": 10, "nouvel-onglet": 15, "fermer-onglet": 10}


def register(app, h):
    from flask import Response, jsonify, redirect, request
    import requests

    def _ok():
        return h["is_auth"]() and h["is_admin"]()

    @app.route("/adspower")
    def adspower_page():
        if not _ok():
            return redirect("/")
        return Response(PAGE, mimetype="text/html")

    @app.route("/adspower/api/<op>", methods=["GET", "POST"])
    def adspower_api(op):
        if not _ok():
            return jsonify({"ok": False, "erreur": "réservé aux admins"}), 403
        delais = _OPS_POST if request.method == "POST" else _OPS_GET
        if op not in delais:
            return jsonify({"ok": False, "erreur": "opération inconnue"}), 404
        try:
            gate = SECRET.read_text().strip()
        except OSError:
            # Sans secret, le relais refuserait tout : autant le dire tout de suite.
            return jsonify({"ok": False, "erreur": "secret du relais absent sur le serveur (data/adspower_relais.secret)"}), 503
        try:
            r = requests.request(
                request.method, f"{RELAIS}/{op}",
                params=request.args if request.method == "GET" else None,
                json=(request.get_json(silent=True) or {}) if request.method == "POST" else None,
                headers={"X-Ads-Gate": gate}, timeout=delais[op],
            )
        except requests.RequestException:
            return jsonify({"ok": False, "erreur": "Le Mac ne répond pas : tunnel coupé, relais arrêté ou Mac en veille"}), 502
        out = Response(r.content, status=r.status_code,
                       mimetype=r.headers.get("Content-Type", "application/json"))
        for k in ("X-Seq", "X-Taille"):
            if k in r.headers:
                out.headers[k] = r.headers[k]
        out.headers["Cache-Control"] = "no-store"
        out.headers["X-Accel-Buffering"] = "no"
        return out


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fenêtres AdsPower</title>
<style>
:root{--bg:#0d0f14;--pan:#151923;--pan2:#1c2130;--bd:#262c3d;--tx:#e8ebf3;--mut:#8a93a8;--ok:#22c55e;--off:#64748b;--acc:#8b5cf6;--err:#fca5a5}
*{box-sizing:border-box}html,body{height:100%}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.4 -apple-system,Segoe UI,Roboto,sans-serif}
.top{display:flex;align-items:center;gap:10px;padding:8px 14px;border-bottom:1px solid var(--bd);background:var(--pan);height:46px}
.top b{font-size:15px}.top a{color:var(--mut);text-decoration:none;font-size:13px}
.pill{font-size:12px;padding:2px 8px;border-radius:99px;background:#1f2937;color:var(--mut)}
.pill.ok{background:#14532d;color:#86efac}.pill.ko{background:#450a0a;color:var(--err)}
.wrap{display:grid;grid-template-columns:270px 1fr;height:calc(100% - 46px)}
.side{border-right:1px solid var(--bd);background:var(--pan);padding:10px;overflow:auto}
.side h4{margin:10px 4px 6px;color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.08em}
.p{display:flex;gap:10px;align-items:center;padding:7px;border-radius:10px;cursor:pointer;margin-bottom:4px;border:1px solid transparent}
.p:hover{background:var(--pan2)}.p.on{background:var(--pan2);border-color:var(--acc)}
.th{width:64px;height:40px;border-radius:6px;background:#0a0c10;flex:none;border:1px solid var(--bd);object-fit:cover}
.p .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.p .s{font-size:12px;color:var(--mut)}
.p .info{min-width:0;flex:1}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle;background:var(--off)}
.dot.ok{background:var(--ok)}
.btn{border:1px solid var(--bd);background:var(--pan2);color:var(--tx);border-radius:8px;padding:5px 10px;font:inherit;cursor:pointer;white-space:nowrap}
.btn:hover{border-color:var(--acc)}.btn:disabled{opacity:.5;cursor:wait}.btn.rd{color:var(--err)}
.main{display:flex;flex-direction:column;min-width:0;min-height:0}
.tabs{display:flex;gap:4px;padding:6px 10px 0;background:var(--pan);overflow-x:auto}
.tab{display:flex;gap:6px;align-items:center;padding:5px 10px;border-radius:8px 8px 0 0;background:var(--pan2);color:var(--mut);font-size:12px;max-width:220px;cursor:pointer;flex:none}
.tab span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tab.on{background:#f1f2f6;color:#111}.tab i{font-style:normal;opacity:.6}.tab i:hover{opacity:1}
.bar{display:flex;gap:6px;align-items:center;padding:7px 10px;border-bottom:1px solid var(--bd);background:var(--pan)}
.url{flex:1;min-width:0;background:#0a0c10;border:1px solid var(--bd);border-radius:8px;padding:6px 10px;color:var(--tx);font:inherit}
.screen{flex:1;display:flex;align-items:center;justify-content:center;padding:10px;min-height:0;position:relative;outline:none}
.screen img{max-width:100%;max-height:100%;border-radius:6px;box-shadow:0 0 0 1px var(--bd);cursor:default;user-select:none;-webkit-user-drag:none}
.screen:focus img{box-shadow:0 0 0 2px var(--acc)}
.vide{color:var(--mut);text-align:center;max-width:420px}
.live{position:absolute;top:16px;right:20px;background:#000b;padding:3px 8px;border-radius:6px;font-size:12px}
.foot{display:flex;gap:16px;padding:5px 12px;color:var(--mut);font-size:12px;border-top:1px solid var(--bd);background:var(--pan);flex-wrap:wrap}
.err{color:var(--err)}
dialog{background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:12px;width:min(520px,92vw)}
dialog textarea{width:100%;height:140px;background:#0a0c10;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:8px;font:inherit}
@media(max-width:760px){.wrap{grid-template-columns:1fr;grid-template-rows:auto 1fr}.side{max-height:170px}.top a{display:none}}
</style></head><body>
<div class="top"><b>🖥️ Fenêtres AdsPower</b><span id="etat" class="pill">…</span><span style="flex:1"></span>
<a href="/">← Dashboard</a><button class="btn" id="b-ip" title="Nouvelle IP pour tous les profils (proxy commun)">🔄 Changer d'IP</button> <button class="btn" id="maj" title="Recharger la liste">⟳</button></div>
<div class="wrap">
 <aside class="side"><button class="btn" id="b-creer" style="width:100%;margin:2px 0 6px;background:var(--acc);border-color:var(--acc)">➕ Nouveau compte ChatNow</button><div id="liste"></div></aside>
 <section class="main">
  <div class="tabs" id="tabs"></div>
  <div class="bar">
   <button class="btn" id="b-ret" title="Précédent">←</button><button class="btn" id="b-av" title="Suivant">→</button><button class="btn" id="b-rec" title="Recharger">⟳</button>
   <input class="url" id="url" placeholder="Adresse" autocomplete="off">
   <button class="btn" id="b-col" title="Coller un texte dans le champ sélectionné">⌨️ Coller</button>
   <button class="btn rd" id="b-fer">■ Fermer le profil</button>
  </div>
  <div class="screen" id="screen" tabindex="0"><div class="vide" id="vide">Choisissez un profil à gauche.</div><img id="img" alt="" hidden><span class="live" id="live" hidden></span></div>
  <div class="foot"><span>Cliquez sur l'image puis tapez : clavier, clic et molette vont au profil.</span><span id="msg"></span></div>
 </section>
</div>
<dialog id="dlg"><form method="dialog"><p style="margin-top:0">Texte à coller dans le champ sélectionné du profil :</p>
<textarea id="dlg-t"></textarea><p style="text-align:right;margin-bottom:0"><button class="btn" value="">Annuler</button> <button class="btn" value="ok" style="background:var(--acc)">Coller</button></p></form></dialog>
<script>
(function(){
var $=function(i){return document.getElementById(i)};
var S={profils:[],id:null,tid:null,onglets:[],seq:0,gen:0,url:null,file:Promise.resolve()};
function msg(t,err){var m=$('msg');m.textContent=t||'';m.className=err?'err':'';}
function etat(t,c){var e=$('etat');e.textContent=t;e.className='pill '+(c||'');}
function api(op,body,q){
  var u='/adspower/api/'+op+(q?'?'+new URLSearchParams(q):'');
  var o=body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{};
  o.credentials='same-origin';
  return fetch(u,o).then(function(r){return r.json().catch(function(){return {ok:false,erreur:'réponse illisible ('+r.status+')'}})})
   .then(function(j){if(!j.ok)throw new Error(j.erreur||'erreur');return j;});
}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}

/* ---- liste des profils ---- */
function charger(){
  return api('profils').then(function(j){S.profils=j.profils;etat('● Mac relié','ok');rendreListe();})
   .catch(function(e){etat('Mac injoignable','ko');$('liste').innerHTML='<p class="err" style="padding:8px">'+esc(e.message)+'</p>';});
}
function rendreListe(){
  var g={};S.profils.forEach(function(p){(g[p.groupe||'Sans groupe']=g[p.groupe||'Sans groupe']||[]).push(p)});
  var h='',ts=Date.now();
  Object.keys(g).sort(function(a,b){return a==='Sans groupe'?1:b==='Sans groupe'?-1:a.localeCompare(b)}).forEach(function(k){
    h+='<h4>'+esc(k)+'</h4>';
    g[k].forEach(function(p){
      var th=p.ouvert?'<img class="th" src="/adspower/api/miniature?id='+p.id+'&t='+Math.floor(ts/15000)+'" onerror="this.style.visibility=\'hidden\'">':'<div class="th"></div>';
      h+='<div class="p'+(p.id===S.id?' on':'')+'" data-id="'+p.id+'">'+th+'<div class="info"><div class="n">'+esc(p.nom||p.id)+'</div><div class="s"><span class="dot'+(p.ouvert?' ok':'')+'"></span>'+(p.ouvert?'Ouvert':'Fermé')+' · '+esc(p.id)+'</div></div>'
        +(p.ouvert?'':'<button class="btn" data-lancer="'+p.id+'" title="Lancer">▶</button>')
        +'<button class="btn rd" data-suppr="'+p.id+'" title="Supprimer ce profil">🗑</button></div>';
    });
  });
  h=h||'<p class="vide" style="padding:8px">Aucun profil.</p>';
  if(h!==S.listeH){S.listeH=h;$('liste').innerHTML=h;}
}
$('liste').addEventListener('click',function(e){
  var l=e.target.closest('[data-lancer]');
  if(l){e.stopPropagation();lancer(l.getAttribute('data-lancer'),l);return;}
  var d=e.target.closest('[data-suppr]');
  if(d){e.stopPropagation();supprimer(d.getAttribute('data-suppr'),d);return;}
  var p=e.target.closest('.p');if(p)choisir(p.getAttribute('data-id'));
});
function lancer(id,b){
  b.disabled=true;b.textContent='…';msg('Lancement du profil… (jusqu’à une minute)');
  api('lancer',{id:id}).then(function(){msg('Profil lancé.');return charger();}).then(function(){choisir(id);})
   .catch(function(e){msg(e.message,true);b.disabled=false;b.textContent='▶';});
}
// Supprime le profil AdsPower (fermé d'abord) : ses cookies partent avec, le compte ChatNow reste dans le CRM.
function supprimer(id,b){
  var p=S.profils.filter(function(x){return x.id===id})[0];
  if(!confirm('Supprimer le profil « '+((p&&p.nom)||id)+' » d’AdsPower ? La fenêtre est fermée et le profil retiré.'))return;
  b.disabled=true;b.textContent='…';
  api('supprimer',{id:id}).then(function(){msg('Profil supprimé.');if(S.id===id){S.id=null;S.gen++;montrer(null,'Choisissez un profil à gauche.');$('tabs').innerHTML='';S.tabsH='';}return charger();})
   .catch(function(e){msg(e.message,true);b.disabled=false;b.textContent='🗑';});
}
function profil(){return S.profils.filter(function(p){return p.id===S.id})[0];}

/* ---- profil choisi, onglets ---- */
function choisir(id){
  S.id=id;S.tid=null;S.gen++;rendreListe();S.tabsH='';$('tabs').innerHTML='';$('url').value='';
  var p=profil();
  if(!p||!p.ouvert){montrer(null,'Profil fermé. Appuyez sur ▶ pour le lancer.');return;}
  montrer(null,'Connexion…');
  onglets().then(function(){
    var t=S.onglets.filter(function(o){return o.url.indexOf('start.adspower')<0})[0]||S.onglets[0];
    if(t)ouvrirOnglet(t.tid);else montrer(null,'Aucun onglet ouvert.');
  }).catch(function(e){montrer(null,e.message);});
}
function onglets(){
  var id=S.id;
  return api('onglets',null,{id:id}).then(function(j){if(id!==S.id)return;S.onglets=j.onglets;rendreOnglets();});
}
function rendreOnglets(){
  var h='';S.onglets.forEach(function(o){
    h+='<div class="tab'+(o.tid===S.tid?' on':'')+'" data-tid="'+o.tid+'" title="'+esc(o.url)+'"><span>'+esc(o.titre||o.url)+'</span><i data-x="'+o.tid+'" title="Fermer l’onglet">×</i></div>';
  });
  h+='<div class="tab" data-nouv="1" title="Nouvel onglet">＋</div>';
  // Redessiner à chaque relevé (5 s) faisait perdre le clic tombé pendant le remplacement.
  if(h!==S.tabsH){S.tabsH=h;$('tabs').innerHTML=h;}
  var o=S.onglets.filter(function(x){return x.tid===S.tid})[0];
  if(o&&document.activeElement!==$('url'))$('url').value=o.url;
}
$('tabs').addEventListener('click',function(e){
  if(!S.id)return;
  var x=e.target.closest('[data-x]');
  if(x){api('fermer-onglet',{id:S.id,tid:x.getAttribute('data-x')}).then(function(){
      if(x.getAttribute('data-x')===S.tid)choisir(S.id);else onglets();}).catch(function(er){msg(er.message,true)});return;}
  if(e.target.closest('[data-nouv]')){api('nouvel-onglet',{id:S.id,url:'about:blank'}).then(function(j){return onglets().then(function(){ouvrirOnglet(j.tid);$('url').value='';$('url').focus();});}).catch(function(er){msg(er.message,true)});return;}
  var t=e.target.closest('[data-tid]');if(t)ouvrirOnglet(t.getAttribute('data-tid'));
});
function ouvrirOnglet(tid){S.tid=tid;S.seq=0;S.gen++;rendreOnglets();boucle(S.gen);}

/* ---- image en direct : attente longue, une requête à la fois ---- */
function montrer(src,texte){
  var img=$('img');
  if(src){img.hidden=false;$('vide').hidden=true;var old=S.url;img.src=src;S.url=src;if(old)setTimeout(function(){URL.revokeObjectURL(old)},500);}
  else{img.hidden=true;$('live').hidden=true;$('vide').hidden=false;$('vide').textContent=texte||'';}
}
function boucle(gen){
  if(gen!==S.gen)return;
  var t0=Date.now();
  fetch('/adspower/api/image?'+new URLSearchParams({id:S.id,tid:S.tid,apres:S.seq}),{credentials:'same-origin'}).then(function(r){
    if(gen!==S.gen)return;
    if(r.status===204)return;
    if(!r.ok)return r.json().then(function(j){throw new Error(j.erreur||('image '+r.status))});
    S.seq=+r.headers.get('X-Seq')||S.seq+1;
    return r.blob().then(function(b){if(gen!==S.gen)return;montrer(URL.createObjectURL(b));
      var l=$('live');l.hidden=false;l.textContent='● direct';});
  }).then(function(){
    if(gen===S.gen)setTimeout(function(){boucle(gen)},Math.max(0,90-(Date.now()-t0)));
  }).catch(function(e){
    if(gen!==S.gen)return;
    montrer(null,e.message);
    if(/fermé/.test(e.message)){charger();return;}
    setTimeout(function(){boucle(gen)},2500);
  });
}

/* ---- entrées : dans l'ordre, une à la fois ---- */
function envoyer(o){
  if(!S.id||!S.tid)return;
  o.id=S.id;o.tid=S.tid;
  S.file=S.file.then(function(){return api('entree',o)}).catch(function(e){msg(e.message,true)});
}
function pos(e){var r=$('img').getBoundingClientRect();
  return {x:Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y:Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))};}
function mods(e){return (e.altKey?1:0)|(e.ctrlKey?2:0)|(e.metaKey?4:0)|(e.shiftKey?8:0);}
var img=$('img'),appuye=false,dernierMove=0,clics=0,dernierClic=0;
img.addEventListener('mousedown',function(e){e.preventDefault();$('screen').focus();appuye=true;
  var n=Date.now();clics=(n-dernierClic<400)?clics+1:1;dernierClic=n;
  var p=pos(e);envoyer({type:'down',x:p.x,y:p.y,bouton:e.button,clics:clics,mods:mods(e)});});
window.addEventListener('mouseup',function(e){if(!appuye)return;appuye=false;var p=pos(e);envoyer({type:'up',x:p.x,y:p.y,bouton:e.button,clics:clics,mods:mods(e)});});
img.addEventListener('mousemove',function(e){var n=Date.now();if(n-dernierMove<(appuye?50:150))return;dernierMove=n;
  var p=pos(e);envoyer({type:'move',x:p.x,y:p.y,appuye:appuye?1:0});});
img.addEventListener('contextmenu',function(e){e.preventDefault();});
var molette=0,mt=null;
img.addEventListener('wheel',function(e){e.preventDefault();molette+=e.deltaY;var p=pos(e);
  if(!mt)mt=setTimeout(function(){envoyer({type:'molette',x:p.x,y:p.y,dy:molette});molette=0;mt=null;},80);},{passive:false});
$('screen').addEventListener('keydown',function(e){
  if(!S.tid)return;
  // Cmd/Ctrl+V : on laisse passer, l'événement « paste » envoie le texte.
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='v')return;
  e.preventDefault();
  if(['Shift','Control','Alt','Meta','CapsLock'].indexOf(e.key)>=0)return;
  envoyer({type:'touche',key:e.key,code:e.code,mods:mods(e)});
});
$('screen').addEventListener('paste',function(e){var t=(e.clipboardData||window.clipboardData).getData('text');
  if(t){e.preventDefault();envoyer({type:'texte',texte:t});}});

/* ---- barre ---- */
function act(op,extra){if(!S.tid)return;var o={id:S.id,tid:S.tid};for(var k in extra)o[k]=extra[k];
  api(op,o).then(function(){setTimeout(onglets,1200)}).catch(function(e){msg(e.message,true)});}
$('b-ret').onclick=function(){act('retour')};$('b-av').onclick=function(){act('avant')};$('b-rec').onclick=function(){act('recharger')};
$('url').addEventListener('keydown',function(e){if(e.key==='Enter'&&$('url').value.trim()){act('aller',{url:$('url').value.trim()});$('screen').focus();}});
$('b-col').onclick=function(){if(!S.tid)return;$('dlg-t').value='';$('dlg').showModal();};
$('dlg').addEventListener('close',function(){if($('dlg').returnValue==='ok'&&$('dlg-t').value)envoyer({type:'texte',texte:$('dlg-t').value});$('screen').focus();});
$('b-fer').onclick=function(){var p=profil();if(!p||!p.ouvert)return;
  if(!confirm('Fermer le navigateur du profil « '+(p.nom||p.id)+' » ?'))return;
  S.gen++;api('fermer',{id:S.id}).then(function(){msg('Profil fermé.');return charger();}).then(function(){choisir(S.id);}).catch(function(e){msg(e.message,true)});};
$('maj').onclick=charger;
// Le proxy est commun : tous les profils ouverts et le lecteur du CRM changent d'IP en même temps.
$('b-ip').onclick=function(){
  if(!confirm('Changer l’IP du proxy ? Tous les profils ouverts passent sur la nouvelle IP.'))return;
  var b=$('b-ip');b.disabled=true;b.textContent='🔄 …';
  api('rotation',{}).then(function(){msg('Nouvelle IP demandée à HexaProxy.');},function(e){msg(e.message,true);})
   .then(function(){b.disabled=false;b.textContent='🔄 Changer d’IP';});
};
// Même profil que `ads.py "<nom>"` (groupe ChatNow, proxy du CRM, Chrome Windows) : il s'ouvre sur chatnow.fr,
// prêt pour « 📧 Mail auto ». Le nom proposé suit le plus grand « ChatNow N » existant.
$('b-creer').onclick=function(){
  var n=1;S.profils.forEach(function(p){var m=/^ChatNow (\d+)$/.exec(p.nom||'');if(m&&+m[1]>=n)n=+m[1]+1;});
  var nom=prompt('Nom du nouveau profil :','ChatNow '+n);if(!nom||!nom.trim())return;
  var b=$('b-creer');b.disabled=true;b.textContent='Création… (jusqu’à une minute)';msg('');
  api('creer',{nom:nom.trim()}).then(function(j){msg('Profil « '+nom.trim()+' » créé : cliquez sur 📧 Mail auto.'+(j.rotation?' Rotation d’IP auto ('+j.crees+' comptes) : '+j.rotation+'.':''),/ratée/.test(j.rotation||''));return charger().then(function(){choisir(j.id);});})
   .catch(function(e){msg(e.message,true);})
   .then(function(){b.disabled=false;b.textContent='➕ Nouveau compte ChatNow';});
};
// Onglets ouverts depuis la page (liens target=_blank) et titres : rafraîchis toutes les 5 s.
setInterval(function(){if(S.id&&S.tid&&!document.hidden)onglets().catch(function(){});},5000);
setInterval(function(){if(!document.hidden)charger();},20000);
charger();
})();
</script>
</body></html>
"""
