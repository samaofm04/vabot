# -*- coding: utf-8 -*-
"""La planche des acces MyPuls, sur le site (/acces-mypuls).

Remplace la planche du Mac (youl4b.com/acces-chatteurs/, servie par un
tunnel depuis un dossier temporaire) : la-bas un clic etait NOTE, puis
une session Claude ouverte faisait la coupure. Ici le clic agit tout de
suite, par acces_mypuls.py — le meme chemin que la coupure automatique
des membres connectes a deux endroits (multi_appareils.py).

Une ligne par membre de l'equipe MyPuls, une case par compte : chat,
coupe (dans l'equipe sans chat, droits gardes) ou rien. Et en direct, ses
appareils : combien, ou, et si c'est la meme connexion.

La page est reconstruite par son script toutes les 15 s depuis /etat :
le rendu serveur n'est qu'une coquille, il n'y a donc pas deux rendus a
garder d'accord. Tout texte venu de MyPuls (noms, villes) passe par
textContent, jamais par innerHTML.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List

import acces_mypuls as acces
import multi_appareils as ma


def etat() -> Dict[str, Any]:
    """Tout ce que la page affiche, en une lecture."""
    out: Dict[str, Any] = {"genere": time.time(), "erreurs": []}
    try:
        cpts = acces.comptes()
    except Exception as ex:
        cpts = {}
        out["erreurs"].append(str(ex))
    try:
        eq = acces.equipe()
    except Exception as ex:
        eq = {}
        out["erreurs"].append(str(ex))
    lu = ma.lire_direct()
    direct = {int(m.get("userId") or 0): m for m in (lu.get("membres") or [])} if lu.get("ok") else {}
    out["direct"] = {"ok": bool(lu.get("ok")), "erreur": lu.get("erreur", "")}
    e_ma = ma.charger()
    out["auto"] = bool(e_ma.get("couper", False))
    coupes = {}
    for cid, c in e_ma["coupes"].items():
        if c.get("etat") == "coupe":
            coupes[int(c["user_id"])] = {"id": cid, "le": c.get("le"), "faits": c.get("faits") or []}

    out["comptes"] = [
        {"id": cid, "nom": c["nom"], "plateforme": c["plateforme"],
         "intouchable": acces.COMPTES_INTOUCHABLES.get(cid)}
        for cid, c in sorted(cpts.items(), key=lambda kv: (kv[1]["plateforme"] != "MYM", kv[1]["nom"].lower()))]

    membres: List[Dict[str, Any]] = []
    for uid, info in eq.items():
        d = direct.get(uid)
        pres = info.get("presence") or {}
        garde = acces.sauvegarde(uid)
        membres.append({
            "id": uid, "nom": info["name"], "admin": info["admin"], "api": info["api"],
            "en_ligne": bool(d) or bool(pres.get("online_now")),
            "vu": pres.get("last_seen_at"),
            # « coupe » seulement si l'on garde ses droits d'avant ; un acces
            # sans chat que personne n'a coupe (des stats) est « autre ».
            "comptes": {str(cid): ("coupe" if cid in garde else "autre") if acces.etat_compte(p) == "coupe"
                        else acces.etat_compte(p) for cid, p in info["accounts"].items()},
            "verrous": {str(c["id"]): acces.touchable(info, c["id"]) for c in out["comptes"]
                        if acces.touchable(info, c["id"])},
            "garde": sorted(garde),
            "appareils": ma.appareils_lisibles(d) if d else [],
            "verdict": ma.juger(d) if d else None,
            "coupe_auto": coupes.get(uid),
        })
    # Membres MyPuls vus en direct mais absents de la liste de l'equipe :
    # comptes, pas ecartes (« ne jamais ecarter en silence »).
    inconnus = [m.get("name") for uid, m in direct.items() if uid not in eq and m.get("role") == "team"]
    if inconnus:
        out["erreurs"].append("connectés mais absents de la liste de l'équipe : " + ", ".join(map(str, inconnus)))
    membres.sort(key=lambda m: (m["api"], m["admin"], not m["en_ligne"], m["nom"].lower()))
    out["membres"] = membres
    return out


def page_html() -> str:
    return _PAGE.replace("/*JS*/", _JS)


_PAGE = r"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Accès MyPuls</title>
<style>
:root{--f:#0d0f12;--c:#16191e;--c2:#1d2128;--b:#2a2f38;--t:#e8eaed;--m:#8b93a1;--v:#3ecf8e;--r:#f0565c;--o:#f5a524;--bl:#4c9aff}
*{box-sizing:border-box}body{margin:0;background:var(--f);color:var(--t);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.tete{padding:22px 24px 6px;display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;justify-content:space-between}
h1{margin:0;font-size:22px}.sous{color:var(--m);margin-top:4px}
.auto{display:flex;align-items:center;gap:10px;background:var(--c);border:1px solid var(--b);border-radius:12px;padding:10px 14px}
.inter{width:42px;height:24px;border-radius:12px;border:0;background:var(--b);position:relative;cursor:pointer;flex:none}
.inter::after{content:"";position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff;transition:.15s}
.inter[aria-checked=true]{background:var(--v)}.inter[aria-checked=true]::after{left:21px}
.barre{display:flex;flex-wrap:wrap;gap:8px;padding:10px 24px;align-items:center}
.f{background:var(--c);border:1px solid var(--b);color:var(--t);border-radius:999px;padding:6px 12px;cursor:pointer}
.f.on{background:var(--t);color:var(--f)}.f b{opacity:.6;margin-left:4px}
#q{background:var(--c);border:1px solid var(--b);color:var(--t);border-radius:999px;padding:7px 14px;min-width:220px}
.alerte{margin:6px 24px;padding:10px 14px;border-radius:10px;background:#3a1d1f;border:1px solid #6b2b30;color:#ffb4b7}
.alerte.o{background:#3a2e14;border-color:#6b5420;color:#ffd58a}
.cadre{overflow:auto;padding:0 24px 40px}
table{border-collapse:separate;border-spacing:0;min-width:100%}
th,td{border-bottom:1px solid var(--b);padding:8px 6px;vertical-align:middle}
thead th{position:sticky;top:0;background:var(--f);z-index:2;font-weight:600;font-size:12px;color:var(--m);text-align:center;white-space:nowrap}
thead th small{display:block;font-weight:400;opacity:.7}
.mem{position:sticky;left:0;background:var(--f);z-index:1;text-align:left;min-width:260px;max-width:340px}
thead .mem{z-index:3}
.nom{font-weight:600;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.pt{width:8px;height:8px;border-radius:50%;background:#4b5260;flex:none}.pt.on{background:var(--v);box-shadow:0 0 0 3px #3ecf8e33}
.tag{font-size:11px;padding:1px 7px;border-radius:999px;background:var(--c2);color:var(--m);font-weight:500}
.tag.r{background:#4a1e21;color:#ff9da1}.tag.o{background:#45360f;color:#ffcf70}.tag.v{background:#14382a;color:#7ee2b4}
.app{font-size:12px;color:var(--m);margin-top:3px}.app span{color:var(--t)}
.case{width:34px;height:30px;border-radius:8px;border:1px solid var(--b);background:var(--c);color:var(--m);cursor:pointer;font-size:13px}
.case.chat{background:#123a2a;border-color:#1f6b4a;color:#7ee2b4}
.case.coupe{background:#3a1d1f;border-color:#6b2b30;color:#ff9da1}
.case.autre{color:#c9a7ff;border-color:#4b3a6b}
.case:disabled{cursor:not-allowed;opacity:.45}.case.att{opacity:.4;cursor:progress}
.btn{border:1px solid var(--b);background:var(--c);color:var(--t);border-radius:8px;padding:5px 10px;cursor:pointer;font-size:12px;white-space:nowrap}
.btn.v{background:#123a2a;border-color:#1f6b4a;color:#7ee2b4}.btn.r{background:#3a1d1f;border-color:#6b2b30;color:#ff9da1}
.btn:disabled{opacity:.45;cursor:not-allowed}
tr.admin td,tr.admin th{opacity:.55}
.toast{white-space:pre-line;position:fixed;right:18px;bottom:18px;background:var(--c);border:1px solid var(--b);border-radius:12px;padding:12px 16px;max-width:420px;display:none;z-index:9}
.toast.r{border-color:#6b2b30}
.legende{color:var(--m);font-size:12px;padding:0 24px 8px}
</style></head><body>
<div class="tete"><div><h1>Accès MyPuls</h1>
<div class="sous">Couper ou remettre le chat, et voir qui est connecté d'où. Se met à jour toutes les 15 s.</div></div>
<div class="auto"><button class="inter" id="auto" role="switch" aria-checked="false" aria-label="Anti double appareil"></button>
<div><b>Anti double appareil <span id="autoetat"></span></b><div class="sous" style="margin:0;font-size:12px">allumé : connecté à 2 endroits → chat retiré tout seul. Éteint : à la main.</div></div></div></div>
<div id="alertes"></div>
<div class="barre" id="filtres"></div>
<div class="legende"><span class="case chat" style="display:inline-block;width:auto;height:auto;padding:0 6px">●</span> chat ·
<span class="case coupe" style="display:inline-block;width:auto;height:auto;padding:0 6px">✕</span> coupé (droits gardés, remis tels quels) ·
<span class="case autre" style="display:inline-block;width:auto;height:auto;padding:0 6px">◦</span> accès sans chat · <span class="case" style="display:inline-block;width:auto;height:auto;padding:0 6px">–</span> pas sur ce compte · 🔒 jamais touché</div>
<div class="cadre"><table><thead id="th"></thead><tbody id="tb"></tbody></table></div>
<div class="toast" id="toast"></div>
<script>/*JS*/</script></body></html>"""

_JS = r"""
(function(){
var E=null, F='tous', Q='', ATT={};
function el(t,c,txt){var e=document.createElement(t);if(c)e.className=c;if(txt!=null)e.textContent=txt;return e;}
function toast(m,r){var t=document.getElementById('toast');t.textContent=m;t.className='toast'+(r?' r':'');t.style.display='block';clearTimeout(toast.h);toast.h=setTimeout(function(){t.style.display='none';},6000);}
function nomCompte(id){for(var i=0;i<E.comptes.length;i++)if(String(E.comptes[i].id)===String(id))return E.comptes[i].nom+' '+E.comptes[i].plateforme;return String(id);}
function depuis(iso){if(!iso)return 'jamais vu';var d=(Date.now()-new Date(iso).getTime())/60000;if(d<60)return 'vu il y a '+Math.max(1,Math.round(d))+' min';if(d<1440)return 'vu il y a '+Math.round(d/60)+' h';return 'vu il y a '+Math.round(d/1440)+' j';}
function envoyer(url,corps,cle){
  ATT[cle]=1;dessiner();
  return fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify(corps)})
  .then(function(r){return r.json().catch(function(){return {erreur:'HTTP '+r.status};});})
  .then(function(j){
    delete ATT[cle];
    if(j.erreur){toast(j.erreur,1);}
    else if(j.auto!==undefined){toast('Anti double appareil '+(j.auto?'allumé : 2 endroits = chat retiré tout seul.':'éteint : plus rien n\u2019est coupé tout seul.'));}
    else{
      var msg=[];
      if(j.faits&&j.faits.length)msg.push((corps.on?'Remis sur ':'Coupé sur ')+j.faits.map(nomCompte).join(', '));
      (j.echecs||[]).forEach(function(x){msg.push('Refusé sur '+nomCompte(x.creator_id)+' : '+x.erreur);});
      (j.ignores||[]).forEach(function(x){msg.push(nomCompte(x.creator_id)+' : '+x.raison);});
      if(!msg.length)msg.push('Rien à changer.');
      toast(msg.join('\n'),(j.echecs||[]).length>0);
    }
    return charger();
  }).catch(function(e){delete ATT[cle];toast('Envoi impossible : '+e,1);dessiner();});
}
function acces(m,ids,on){
  if(on){
    var neufs=ids.filter(function(id){return (m.comptes[String(id)]||'aucun')==='aucun'&&m.garde.indexOf(Number(id))<0;});
    if(neufs.length&&!confirm('Donner le chat à '+m.nom+' sur '+neufs.map(nomCompte).join(', ')+' ?\nMyPuls lui enverra un e-mail d\u2019accès.'))return;
  }
  envoyer('/acces-mypuls/acces',{user_id:m.id,creator_ids:ids,on:on},m.id+':'+ids.join(','));
}
function filtres(){
  var b=document.getElementById('filtres');b.textContent='';
  var gens=E.membres.filter(function(m){return !m.api;});
  var cnt={tous:gens.length,ligne:0,deux:0,coupes:0};
  gens.forEach(function(m){if(m.en_ligne)cnt.ligne++;if(m.appareils.length>1&&m.verdict!=='meme_endroit')cnt.deux++;if(m.coupe_auto||Object.keys(m.comptes).some(function(k){return m.comptes[k]==='coupe';}))cnt.coupes++;});
  [['tous','Tous'],['ligne','En ligne'],['deux','2 endroits'],['coupes','Coupés']].forEach(function(x){
    var f=el('button','f'+(F===x[0]?' on':''),x[1]);f.appendChild(el('b',null,String(cnt[x[0]])));
    f.onclick=function(){F=x[0];dessiner();};b.appendChild(f);});
  var q=el('input');q.id='q';q.placeholder='Chercher un membre…';q.value=Q;q.oninput=function(){Q=q.value;dessiner();var n=document.getElementById('q');n.focus();n.setSelectionRange(Q.length,Q.length);};b.appendChild(q);
}
function alertes(){
  var a=document.getElementById('alertes');a.textContent='';
  if(!E.direct.ok)a.appendChild(el('div','alerte','Appareils illisibles : '+E.direct.erreur+'. L\u2019anti double appareil ne voit rien tant que ça dure.'));
  (E.erreurs||[]).forEach(function(x){a.appendChild(el('div','alerte o',x));});
}
function ligneMembre(m){
  var tr=el('tr',m.admin?'admin':'');
  var th=el('th','mem');var n=el('div','nom');
  n.appendChild(el('span','pt'+(m.en_ligne?' on':'')));n.appendChild(el('span',null,m.nom));
  if(m.admin)n.appendChild(el('span','tag','admin'));
  if(m.coupe_auto)n.appendChild(el('span','tag r','coupé auto · 2 endroits'));
  else if(m.appareils.length>1)n.appendChild(el('span','tag '+(m.verdict==='meme_endroit'?'v':'o'),m.appareils.length+' appareils · '+(m.verdict==='meme_endroit'?'même connexion':m.verdict==='ip_manquante'?'IP inconnue':'2 endroits')));
  th.appendChild(n);
  if(m.appareils.length){m.appareils.forEach(function(a){var d=el('div','app');d.appendChild(el('span',null,(a.type==='mobile'?'📱 ':'💻 ')+a.appareil));d.appendChild(document.createTextNode(' · '+a.lieu+(a.operateur?' · '+a.operateur:'')+' · '+a.ip+(a.comptes.length?' · sur '+a.comptes.join(', '):'')));th.appendChild(d);});}
  else th.appendChild(el('div','app',m.en_ligne?'en ligne':depuis(m.vu)));
  if(m.coupe_auto){var rb=el('button','btn v','✅ Réactiver');rb.style.marginTop='6px';rb.disabled=!!ATT[m.id+':'+m.coupe_auto.faits.join(',')];rb.onclick=function(){acces(m,m.coupe_auto.faits,true);};th.appendChild(rb);}
  tr.appendChild(th);
  E.comptes.forEach(function(c){
    var td=el('td');td.style.textAlign='center';
    var st=m.comptes[String(c.id)]||'aucun',v=m.verrous[String(c.id)];
    var b=el('button','case '+st,v?'🔒':st==='chat'?'●':st==='coupe'?'✕':st==='autre'?'◦':'–');
    var cle=m.id+':'+c.id;if(ATT[cle])b.className+=' att';
    b.title=c.nom+' '+c.plateforme+' — '+(v?v:st==='chat'?'clic : couper le chat':st==='coupe'?'clic : remettre ses droits d\u2019avant':st==='autre'?'accès sans chat (stats…) — clic : ajouter le chat':'clic : donner le chat');
    if(v||m.api||ATT[cle])b.disabled=true;
    b.onclick=function(){acces(m,[c.id],st!=='chat');};
    td.appendChild(b);tr.appendChild(td);
  });
  var td=el('td');td.style.textAlign='right';
  if(!m.admin&&!m.api){
    var chat=E.comptes.filter(function(c){return m.comptes[String(c.id)]==='chat'&&!m.verrous[String(c.id)];}).map(function(c){return c.id;});
    if(chat.length){var bc=el('button','btn r','Tout couper');bc.onclick=function(){if(confirm('Couper le chat de '+m.nom+' sur '+chat.length+' compte(s) ?'))acces(m,chat,false);};td.appendChild(bc);}
    else if(m.garde.length){var br=el('button','btn v','Tout remettre');br.onclick=function(){acces(m,m.garde,true);};td.appendChild(br);}
  }
  tr.appendChild(td);
  return tr;
}
function dessiner(){
  if(!E)return;
  var au=document.getElementById('auto');au.setAttribute('aria-checked',E.auto?'true':'false');document.getElementById('autoetat').textContent=E.auto?'· allumé':'· éteint';
  alertes();filtres();
  var th=document.getElementById('th');th.textContent='';var tr=el('tr');tr.appendChild(el('th','mem','Membre'));
  E.comptes.forEach(function(c){var h=el('th',null,c.nom.length>12?c.nom.slice(0,11)+'…':c.nom);h.title=c.nom+' '+c.plateforme+(c.intouchable?' — jamais touché':'');h.appendChild(el('small',null,c.plateforme+(c.intouchable?' 🔒':'')));tr.appendChild(h);});
  tr.appendChild(el('th'));th.appendChild(tr);
  var tb=document.getElementById('tb');tb.textContent='';
  var q=Q.trim().toLowerCase();
  E.membres.forEach(function(m){
    if(m.api)return;
    if(q&&m.nom.toLowerCase().indexOf(q)<0)return;
    if(F==='ligne'&&!m.en_ligne)return;
    if(F==='deux'&&!(m.appareils.length>1&&m.verdict!=='meme_endroit'))return;
    if(F==='coupes'&&!(m.coupe_auto||Object.keys(m.comptes).some(function(k){return m.comptes[k]==='coupe';})))return;
    tb.appendChild(ligneMembre(m));
  });
  if(!tb.children.length){var r=el('tr'),d=el('td',null,'Personne.');d.colSpan=E.comptes.length+2;d.style.color='var(--m)';r.appendChild(d);tb.appendChild(r);}
}
function charger(){
  return fetch('/acces-mypuls/etat',{credentials:'same-origin',cache:'no-store'}).then(function(r){
    if(r.status===401||r.status===403){toast('Session expirée : reconnecte-toi au site.',1);return null;}
    return r.json();}).then(function(j){if(j){E=j;dessiner();}}).catch(function(e){toast('Lecture impossible : '+e,1);});
}
document.getElementById('auto').onclick=function(){
  if(!E)return;var on=!E.auto;
  if(!confirm(on?'Allumer l\u2019anti double appareil ? Tout chatteur connecté à 2 endroits perdra le chat tout seul.':'Éteindre l\u2019anti double appareil ? Plus personne ne sera coupé tout seul.'))return;
  envoyer('/acces-mypuls/auto',{on:on},'auto');
};
charger();setInterval(function(){if(!document.hidden&&!Object.keys(ATT).length)charger();},15000);
})();
"""
