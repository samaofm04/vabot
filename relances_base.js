let exs=CFG.exemples,att=CFG.attente||[];
const $=s=>document.querySelector(s),FEED=CFG.genre==='feed',NOM=CFG.nom,CLE='yl-'+CFG.genre;
const IC={matin:['#1f3a33','#4fd1a1','<path d="M12 2v8M4.9 10.9l1.4 1.4M2 18h2M20 18h2M19.1 10.9l-1.4 1.4M22 22H2M8 6l4-4 4 4M16 18a4 4 0 0 0-8 0"/>'],midi:['#40361c','#ffc53d','<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4"/>'],aprem:['#1d2f4d','#5294ff','<path d="M10 2v2M14 2v2M6 2v2M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1"/>'],soir:['#46282a','#ff8078','<path d="M12 10V2M4.9 10.9l1.4 1.4M2 18h2M20 18h2M19.1 10.9l-1.4 1.4M22 22H2M16 6l-4 4-4-4M16 18a4 4 0 0 0-8 0"/>'],nuit:['#38274a','#c58bff','<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>']};
// [cle, titre, debut, fin, pour la phrase]
const M=CFG.moments;
const ORDRE='soir matin aprem midi nuit aprem soir matin nuit midi aprem soir'.split(' ');
const RE='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 0 0-14.5-3.5L3 10M3 5v5h5M4 13a8 8 0 0 0 14.5 3.5L21 14M21 19v-5h-5"/></svg>';
const hm=t=>String((t/60|0)%24).padStart(2,'0')+':'+String(t%60).padStart(2,'0');
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const dire=(t,err)=>{const p=$('#etat');p.textContent=t||'';p.classList.toggle('err',!!err)};
const poster=async(quoi,corps,signal,route)=>{let r;try{r=await fetch((route||CFG.route)+'/api/'+quoi,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(corps),signal})}catch(e){if(signal?.aborted)throw e;throw new Error('Le site ne répond pas. Vérifie ta connexion et réessaie.')}
 let j;try{j=await r.json()}catch(e){throw new Error(r.status===502||r.status===503?'Le site redémarre. Réessaie dans une minute.':'Le site a mal répondu ('+r.status+'). Recharge la page.')}
 if(j.erreur||j.error)throw new Error(j.erreur||j.error);if(j.exemples)exs=j.exemples;if(j.attente)att=j.attente;return j};
// des heures irregulieres, etalees dans le moment ; « pris » = celles qu'on garde
const heure=(k,pris)=>{const[,,a,b]=M.find(m=>m[0]===k);let h,i=0;do{h=Math.round(a+(b-a)*Math.random());if(h%5===0)h++}while(i++<60&&pris.some(p=>Math.abs(p-h)<Math.min(35,(b-a)/6)));return h};
const copier=(t,b,champ)=>{const a='Copier'+(b.id==='tout'?' toute la journée':'');Promise.resolve().then(()=>navigator.clipboard.writeText(t)).then(()=>{b.textContent='Copié';setTimeout(()=>b.textContent=a,1400)},()=>{if(champ){champ.focus();champ.select()}dire('La copie est bloquée ici : sélectionne le texte et copie-le.',1)})};
// ---- exemples
$('#col').placeholder=FEED?'Colle ici tes textes de posts, un par ligne':'Colle ici d’autres messages, ils s’ajoutent à la liste';
const TITRE={...Object.fromEntries(M.map(m=>[m[0],m[1]])),sans:'Toute la journée'},CLES=Object.keys(TITRE);
$('#pour').replaceChildren(...['sans',...M.map(m=>m[0])].map(k=>{const x=el('option','',k==='sans'?'Toute la journée':TITRE[k]);x.value=k==='sans'?'':k;return x}));
const mom=e=>TITRE[e.moment]?e.moment:'sans';
const dire2=(t,err,undo)=>{const p=$('#etat2');p.textContent=t;p.classList.toggle('err',!!err);if(undo){const b=el('button','lien','Annuler');b.onclick=undo;p.append(' ',b)}};
const rendreEx=()=>{$('#nex').textContent=exs.length+' '+NOM+(exs.length>1?'s':'');const box=$('#exs'),y=box.scrollTop;
 box.replaceChildren(...CLES.flatMap(k=>{const g=exs.filter(e=>mom(e)===k).sort((a,b)=>b.cree-a.cree);return g.length?[el('h4','',TITRE[k]),...g.map(e=>{const d=el('div','e'),x=el('button','','×');x.title='Retirer';x.setAttribute('aria-label','Retirer cet exemple');x.onclick=()=>oter(e,x);d.append(el('span','',e.texte),x);return d})]:[]}));
 if(!exs.length)box.append(el('p','','Aucun exemple. Colle-en quelques-uns au-dessus.'));box.scrollTop=y};
const oter=async(e,x)=>{x.disabled=true;try{const j=await poster('retirer',{id:e.id});rendreEx();dire2('Exemple retiré.',0,async()=>{try{await poster('remettre',{exemple:j.retire||e});rendreEx();dire2('Exemple remis.')}catch(q){dire2(q.message,1)}})}catch(q){x.disabled=false;dire2(q.message,1)}};
const HEURE=/^(\d{1,2})\s?[:hH]\s?(\d{2})$/,BRUIT=/^(vu|lu|envoyé|distribué|seen|sent|delivered|nouveaux? messages?|message supprimé|aujourd['’]hui|hier|avant[- ]hier|(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|lun|mar|mer|jeu|ven|sam|dim)\.?(\s+\d.*)?|\d{1,2}[\/.]\d{1,2}([\/.]\d{2,4})?|\d{1,2}\s+(janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc)\S*(\s+\d{4})?|\d+([.,]\d+)?\s?(€|\$|euros?)|[€$]\s?\d+([.,]\d+)?)$/i,SFS=/@[a-z0-9_.]{2,}|https?:\/\/|www\.|\bsfs\b/i;
const lireCol=brut=>{const L=brut.replace(/\r/g,'').split('\n').map(l=>l.trim()).filter(Boolean),avec=L.some(l=>HEURE.test(l)),out=[];let b=[],ign=0;
 const poser=h=>{if(b.length){const x=b.join('\n');SFS.test(x)?ign++:out.push({texte:x.slice(0,500),h})}b=[]};
 for(const l of L){const m=HEURE.exec(l);if(m&&+m[1]<24&&+m[2]<60)poser(+m[1]);else if(BRUIT.test(l)){ign++;if(avec&&b.length)poser(null)}else{b.push(l);if(!avec)poser(null)}}poser(null);return{out,ign}};
const momH=h=>h==null?null:h<6||h>=22?'nuit':h<11?'matin':h<14?'midi':h<18?'aprem':'soir';
$('#ajout').onclick=async()=>{const v=$('#col').value.trim();if(!v){$('#col').focus();return}const{out,ign}=lireCol(v);$('#ajout').disabled=true;
 try{const j=await poster('ajouter',{textes:out.map(x=>({texte:x.texte,moment:momH(x.h)||$('#pour').value}))});$('#col').value='';rendreEx();dire2(`${j.ajoutes} ajouté${j.ajoutes>1?'s':''}`+(j.deja?`, ${j.deja} déjà dans la liste`:'')+(ign?`, ${ign} ligne${ign>1?'s':''} laissée${ign>1?'s':''} de côté (date, prix, « Vu » ou promo)`:'')+'.')}
 catch(e){dire2(e.message,1)}$('#ajout').disabled=false};
