"""Fenêtres AdsPower sur youl4b.com/adspower et youl4b.com/gologin (admins seulement).

/gologin montre le groupe AdsPower « GoLogin » (copies des profils GoLogin, 24/12) et
/adspower tout le reste : même page, même relais, seuls la liste et le bouton Proxy changent
(proxy commun côté ChatNow, un proxy par model côté GoLogin).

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
# Le CRM des convs ChatNow lit avec le MEME proxy, mais garde sa propre copie : sans
# cet envoi, changer le proxy des profils laissait la lecture des convs sur l'ancien.
CRM = os.environ.get("CONVS_CHATNOW", "http://127.0.0.1:8795")

# Ce que la page a le droit de demander au relais, et le délai de chacun.
# /lancer attend qu'AdsPower ait ouvert le navigateur (jusqu'à ~1 min au premier lancement).
_OPS_GET = {"proxy": 30, "profils": 30, "onglets": 10, "image": 6, "miniature": 12}
# /creer crée le profil puis le lance : deux attentes AdsPower à la suite.
# /rotation demande une nouvelle IP à HexaProxy (proxy commun à tous les profils).
# /proxy teste le nouveau (20 s au plus) puis le pose profil par profil.
_OPS_POST = {"proxy": 95, "proxy-profil": 75, "supprimer": 60, "rotation": 70, "creer": 150, "lancer": 90, "fermer": 30, "entree": 10, "aller": 15, "retour": 10,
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

    @app.route("/gologin")
    def gologin_page():
        if not _ok():
            return redirect("/")
        return Response(PAGE_GOLOGIN, mimetype="text/html")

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
        if op == "proxy" and request.method == "POST" and r.ok:
            # Pose chez AdsPower : on le donne aussi au CRM, et on dit si ca rate.
            rep = r.json()
            try:
                c = requests.post(f"{CRM}/admin/proxy", timeout=10, headers={"X-CRM": "1"},
                                  json={"proxy": (request.get_json(silent=True) or {}).get("proxy", "")})
                rep["crm"] = bool(c.ok)
            except requests.RequestException:
                rep["crm"] = False
            return jsonify(rep)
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
<title>Fenêtres AdsPower · YouLab</title>
<style>
/* La DA YouLab : memes valeurs que watchdog_da.py (fonds presque noirs, un seul accent, le bleu ;
   vert et rouge disent un etat, jamais un decor). */
:root{color-scheme:dark;--bg:#0f0f0f;--rail:#0a0a0a;--pan:#1a1a1a;--pan2:#1f1f1f;--creux:#0f0f0f;--bd:#2a2a2a;--bd2:#3a3a3a;--tx:#eee;--tx2:#aaa;--mut:#888;--ok:#4ade80;--off:#555;--acc:#3b82f6;--acc2:#2563eb;--clair:#60a5fa;--err:#f87171;--sel:linear-gradient(135deg,rgba(59,130,246,.15),rgba(168,85,247,.10))}
*{box-sizing:border-box}[hidden]{display:none!important}html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--tx);letter-spacing:-.01em;font:14px/1.45 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.top{display:flex;align-items:center;gap:12px;padding:0 16px;border-bottom:1px solid var(--bd);background:var(--rail);height:56px}
.logo{width:32px;height:32px;border-radius:8px;display:grid;place-items:center;flex:none;background:var(--sel);box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}
.logo i{width:10px;height:10px;border-radius:50%;background:var(--acc)}
.top b{font-size:16px;font-weight:700;letter-spacing:-.3px;white-space:nowrap}.top a{color:var(--tx2);text-decoration:none;font-size:13px;font-weight:600}.top a:hover{color:var(--tx)}
.pill{font-size:12px;font-weight:650;padding:3px 10px;border-radius:99px;background:rgba(136,136,136,.14);color:var(--tx2);white-space:nowrap}
.pill.ok{background:rgba(74,222,128,.12);color:var(--ok)}.pill.ko{background:rgba(248,113,113,.14);color:var(--err)}
.wrap{display:grid;grid-template-columns:280px minmax(0,1fr);height:calc(100% - 56px)}
.side{border-right:1px solid var(--pan);background:var(--rail);padding:14px 12px;overflow:auto;scrollbar-width:thin;scrollbar-color:#333 transparent}
.pages{display:flex;gap:4px;background:var(--creux);border-radius:8px;padding:3px}.top .pages a{display:block;padding:5px 12px;border-radius:6px;color:var(--tx2);text-decoration:none;font-weight:700}.top .pages a.ici{background:#2f6fed;color:#fff}
@media(min-width:761px){.gl .wrap{grid-template-columns:330px minmax(0,1fr)}}
.gl #b-ip,.gl #b-creer,.gl .rot{display:none}.s .al{color:var(--err)}
.side h4{margin:16px 8px 6px;color:var(--mut);font-size:12px;font-weight:700}
.p{display:flex;gap:10px;align-items:center;padding:8px;border-radius:8px;cursor:pointer;margin-bottom:2px}
.p:hover{background:#141414}.p.on{background:var(--sel);box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}.p.on .n{color:var(--clair)}
.th{width:64px;height:40px;border-radius:6px;background:var(--pan);flex:none;border:1px solid var(--bd);object-fit:cover}
.p .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.p .s{font-size:12px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.p .info{min-width:0;flex:1}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle;background:var(--off)}
.dot.ok{background:var(--ok)}
.btn{border:1px solid var(--bd2);background:var(--pan2);color:var(--tx);border-radius:8px;min-height:34px;padding:0 12px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;transition:background .15s,border-color .15s}
.btn:hover{border-color:#555}.btn:disabled{opacity:.5;cursor:wait}.btn.rd{color:var(--err)}.btn.rd:hover{border-color:var(--err)}
.btn.fort{background:var(--acc);border-color:var(--acc);color:#fff}.btn.fort:hover{background:var(--acc2);border-color:var(--acc2)}
.p .btn{padding:0 9px}
.main{display:flex;flex-direction:column;min-width:0;min-height:0}
.tabs{display:flex;gap:4px;padding:8px 12px 0;background:var(--rail);overflow-x:auto;scrollbar-width:none}
.tab{display:flex;gap:6px;align-items:center;padding:7px 12px;border-radius:8px 8px 0 0;color:var(--tx2);font-size:12.5px;font-weight:600;max-width:220px;cursor:pointer;flex:none}
.tab:hover{background:#141414}.tab span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tab.on{background:var(--pan);color:var(--tx);box-shadow:0 2px 0 var(--acc) inset}.tab i{font-style:normal;opacity:.6}.tab i:hover{opacity:1}
.bar{display:flex;gap:8px;align-items:center;padding:9px 12px;border-bottom:1px solid var(--bd);background:var(--pan)}
.url{flex:1;min-width:0;min-height:34px;background:var(--creux);border:1px solid #333;border-radius:6px;padding:0 12px;color:var(--tx);font:inherit}
.url:focus,dialog textarea:focus{outline:none;border-color:var(--acc);box-shadow:0 0 0 3px rgba(59,130,246,.15)}
.screen{flex:1;display:flex;align-items:center;justify-content:center;padding:14px;min-height:0;position:relative;outline:none}
.screen img{max-width:100%;max-height:100%;border-radius:8px;box-shadow:0 0 0 1px var(--bd);cursor:default;user-select:none;-webkit-user-drag:none}
.screen:focus img{box-shadow:0 0 0 2px var(--acc)}
.vide{color:var(--mut);text-align:center;max-width:420px}
.live{position:absolute;top:22px;right:26px;background:#000b;color:var(--ok);font-weight:650;padding:3px 10px;border-radius:99px;font-size:12px}
.foot{display:flex;gap:16px;padding:8px 14px;color:var(--mut);font-size:12.5px;border-top:1px solid var(--bd);background:var(--rail);flex-wrap:wrap}
.err{color:var(--err)}
dialog{background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:12px;padding:20px;width:min(520px,92vw)}dialog::backdrop{background:#000a}
dialog h3{margin:0 0 6px;font-size:18px;letter-spacing:-.3px}dialog label{display:block;margin:14px 0 6px;font-weight:600;font-size:13px}dialog label span{color:var(--mut);font-weight:400}dialog input.url{width:100%;min-height:40px}
.px-e{margin:0;color:var(--tx2)}#px-m{margin-top:12px;min-height:20px}.px-e.err{color:var(--err)}.px-e.bon{color:var(--ok)}.px-b{margin:14px 0 0;text-align:right}
dialog textarea{width:100%;height:140px;background:var(--creux);color:var(--tx);border:1px solid #333;border-radius:6px;padding:10px 12px;font:inherit}
@media(max-width:760px){.wrap{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}.side{max-height:190px;border-right:0;border-bottom:1px solid var(--bd)}.top{gap:8px;padding:0 10px}.top a,.top .logo{display:none}.top b{font-size:14px;overflow:hidden;text-overflow:ellipsis}.top .btn{padding:0 8px;font-size:12px}#etat{display:none}.bar{flex-wrap:wrap}.url{order:9;flex-basis:100%}}
</style></head><body class="">
<div class="top"><span class="logo"><i></i></span><nav class="pages"><a href="/adspower" class="ici">ChatNow</a><a href="/gologin">GoLogin</a></nav><span id="etat" class="pill">…</span><span style="flex:1"></span>
<a href="/">← Dashboard</a><button class="btn" id="b-px" title="Voir ou remplacer le proxy des profils">🌐 Proxy</button> <button class="btn" id="b-ip" title="Nouvelle IP pour tous les profils (proxy commun)">🔄 Changer d'IP</button> <button class="btn" id="maj" title="Recharger la liste">⟳</button></div>
<div class="wrap">
 <aside class="side"><button class="btn fort" id="b-creer" style="width:100%">➕ Nouveau compte ChatNow</button><div id="liste"></div></aside>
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
<textarea id="dlg-t"></textarea><p style="text-align:right;margin-bottom:0"><button class="btn" value="">Annuler</button> <button class="btn fort" value="ok">Coller</button></p></form></dialog>
<dialog id="dpx"><h3>Proxy HexaProxy</h3><p id="px-etat" class="px-e">…</p>
<form id="px-f"><label for="px-t">Nouveau proxy</label><input class="url" id="px-t" placeholder="hôte:port:utilisateur:mot de passe" autocomplete="off" spellcheck="false">
<div class="rot"><label for="px-r">Lien de changement d'IP <span>(facultatif, vide = on garde l'actuel)</span></label><input class="url" id="px-r" placeholder="https://…" autocomplete="off" spellcheck="false">
</div><p id="px-m" class="px-e" role="status"></p>
<p class="px-b"><button class="btn" type="button" id="px-x">Fermer</button> <button class="btn fort" id="px-ok">Tester et appliquer</button></p></form></dialog>
<script>
(function(){
var $=function(i){return document.getElementById(i)};
var GL=document.body.className==='gl';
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
  return api('profils').then(function(j){S.profils=j.profils.filter(function(p){return (p.groupe==='GoLogin')===GL});etat('● Mac relié','ok');rendreListe();})
   .catch(function(e){etat('Mac injoignable','ko');$('liste').innerHTML='<p class="err" style="padding:8px">'+esc(e.message)+'</p>';});
}
function rendreListe(){
  var g={};S.profils.forEach(function(p){(g[p.groupe||'Sans groupe']=g[p.groupe||'Sans groupe']||[]).push(p)});
  var h='',ts=Date.now();
  Object.keys(g).sort(function(a,b){return a==='Sans groupe'?1:b==='Sans groupe'?-1:a.localeCompare(b)}).forEach(function(k){
    h+='<h4>'+esc(k)+'</h4>';
    g[k].forEach(function(p){
      var th=p.ouvert?'<img class="th" src="/adspower/api/miniature?id='+p.id+'&t='+Math.floor(ts/15000)+'" onerror="this.style.visibility=\'hidden\'">':'<div class="th"></div>';
      h+='<div class="p'+(p.id===S.id?' on':'')+'" data-id="'+p.id+'">'+th+'<div class="info"><div class="n">'+esc(p.nom||p.id)+'</div><div class="s"><span class="dot'+(p.ouvert?' ok':'')+'"></span>'+(GL&&p.proxy&&p.proxy.etat!=='ok'?(p.ouvert?'Ouvert · ':'')+'<span class="al">'+(p.proxy.etat==='mdp'?'mot de passe manquant':'sans proxy')+'</span>':(p.ouvert?'Ouvert':'Fermé')+' · '+esc(p.id))+'</div></div>'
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
  var q=S.profils.filter(function(x){return x.id===id})[0];
  // Sans proxy, le site visité verrait l'adresse du Mac : on prévient avant, pas après.
  if(GL&&q&&q.proxy&&q.proxy.etat==='aucun'&&!confirm('« '+q.nom+' » n’a pas de proxy : il sortira avec l’adresse du Mac. Ouvrir quand même ?'))return;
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
// Proxy : ce que les profils utilisent, et son remplacement (profils + lecteur des convs, d'un coup).
function pxDire(i,t,c){var e=$(i);e.textContent=t;e.className='px-e '+(c||'');}
function pxEtat(){
  pxDire('px-etat','Test du proxy actuel…');
  api('proxy').then(function(j){
    var p=j.proxy;if(!p||!p.present){pxDire('px-etat','Aucun proxy enregistré.','err');return;}
    var n=p.hote+':'+p.port;
    if(j.ip)pxDire('px-etat','Actuel : '+n+' · marche, IP '+j.ip,'bon');else pxDire('px-etat','Actuel : '+n+' · '+(j.panne||'ne répond pas'),'err');
  }).catch(function(e){pxDire('px-etat',e.message,'err');});
}
function pxProfil(){
  var p=profil();if(!p)return;var x=p.proxy||{};
  $('dpx').querySelector('h3').textContent='Proxy de '+p.nom;
  pxDire('px-etat',x.etat==='ok'?'Actuel : '+x.hote+':'+x.port:x.etat==='mdp'?'Actuel : '+x.hote+':'+x.port+' · mot de passe manquant':'Aucun proxy.',x.etat==='ok'?'':'err');
}
$('b-px').onclick=function(){
  if(GL){if(!profil()){msg('Choisissez d’abord un profil à gauche.',true);return;}pxDire('px-m','');$('dpx').showModal();$('px-t').focus();pxProfil();return;}
  pxDire('px-m','');$('dpx').showModal();$('px-t').focus();pxEtat();};
$('px-x').onclick=function(){$('dpx').close();};
$('px-f').addEventListener('submit',function(e){
  e.preventDefault();var t=$('px-t').value.trim(),b=$('px-ok');
  if(!t){pxDire('px-m','Collez le proxy d’abord.','err');return;}
  b.disabled=true;b.textContent='Test puis pose… (jusqu’à une minute)';pxDire('px-m','');
  if(GL){
    api('proxy-profil',{id:S.id,proxy:t}).then(function(j){
      $('px-t').value='';
      pxDire('px-m','Proxy testé (IP '+j.ip+') et posé sur : '+j.poses.join(', ')+'.'+(j.rates.length?' Raté : '+j.rates.join(', ')+'.':'')+(j.ouverts?' Fermez puis relancez ceux qui sont ouverts.':''),j.rates.length?'err':'bon');
      return charger().then(pxProfil);
    }).catch(function(e){pxDire('px-m','Rien n’est confirmé : '+e.message,'err');})
     .then(function(){b.disabled=false;b.textContent='Tester et appliquer';});
    return;
  }
  api('proxy',{proxy:t,rotation:$('px-r').value.trim()}).then(function(j){
    $('px-t').value='';$('px-r').value='';
    var rates=(j.rates||[]),m='Proxy changé : IP '+j.ip+', '+j.profils+' profils.';
    if(j.ouverts)m+=' Fermez puis relancez les '+j.ouverts+' profils ouverts.';
    if(rates.length)m+=' Pas posé sur : '+rates.join(', ')+'.';
    if(!j.crm)m+=' Le lecteur des convs ChatNow garde l’ancien : à changer dans son bouton Proxy.';
    pxDire('px-m',m,rates.length||!j.crm?'err':'bon');pxEtat();
  }).catch(function(e){pxDire('px-m','Rien n’est confirmé : '+e.message,'err');})
   .then(function(){b.disabled=false;b.textContent='Tester et appliquer';});
});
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

PAGE_GOLOGIN = (PAGE.replace('<body class="">', '<body class="gl">')
                .replace("<title>Fenêtres AdsPower", "<title>Fenêtres GoLogin")
                .replace('<a href="/adspower" class="ici">ChatNow</a><a href="/gologin">',
                         '<a href="/adspower">ChatNow</a><a href="/gologin" class="ici">'))
