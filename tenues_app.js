/* tenues_app.js — écran Tenues : cocher des photos, les voir en grand à gauche
   et à droite, les envoyer, dans l'ordre affiché, dans un dossier MyPuls. Les ronds et l'envoi : accès complets seulement.
   Les photos et les onglets sont rendus par le serveur ; ici, seulement la
   barre du bas et le suivi. */
(function () {
  'use strict';
  var root = document.querySelector('.tns-m');
  if (!root || !window.TNS) { return; }
  var T = window.TNS.t, model = '', dossiers = null, etat = null, timer = null, occupe = false, bloque = '', erreur = '', arrive = false, stop = '';
  var garde = { dossier: '', nom: '' };
  // les gestes du glisser en file (demander, suivant) : avant tout dessin
  var file = [], aRelire = false, relit = false, sauve = '', sauveT = null;

  function el(tag, attrs, enfants) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'clic') { if (attrs[k]) { n.addEventListener('click', attrs[k]); } }
      else if (attrs[k] !== null && attrs[k] !== false) { n.setAttribute(k, attrs[k]); }
    });
    [].concat(enfants || []).forEach(function (x) {
      if (x || x === 0) { n.appendChild(typeof x === 'object' ? x : document.createTextNode(String(x))); }
    });
    return n;
  }
  function api(chemin, corps) {
    return fetch('/tenues/mypuls/' + chemin, corps ? { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) } : { credentials: 'same-origin' })
      // pendant un redémarrage, une page HTML répond à la place du site
      .then(function (r) { return r.json(); }).catch(function () { var x = new Error(T.reseau); x.coupe = true; throw x; })
      .then(function (d) { if (!d.ok) { bloque = d.bloque || ''; throw new Error(d.bloque ? '' : d.erreur || T.reseau); } bloque = ''; return d; });
  }
  function envoi() { return (window.TNS.envoi || []).indexOf(model) >= 0; }
  function actif(e) { return e && e.etat !== 'fini'; }
  function partie(id) { return !!(etat && garde.dossier && (etat.envoyes[garde.dossier] || []).indexOf(id) >= 0); }
  /* les dossiers où la photo est déjà partie, quel que soit le dossier choisi :
     sans ça, après un rechargement (aucun dossier choisi), rien n'était marqué et
     il croyait ne jamais les avoir envoyées (31/12/2026) */
  // ce qui est parti, model par model : une photo envoyée reste grise, quelle que
  // soit la model ouverte (« ça ne reste pas grisé » après l'envoi de Rose 3)
  var tous = {}, nomsDe = {};
  function retenir(m, d) { if (d && d.envoyes) { tous[m] = d.envoyes; nomsDe[m] = d.noms || {}; } }
  function ou(id, m) {
    var env = tous[m] || (m === model && etat && etat.envoyes) || null;
    if (!env) { return []; }
    return Object.keys(env).filter(function (k) { return (env[k] || []).indexOf(id) >= 0; }).map(function (k) {
      var d = m === model ? (dossiers || []).filter(function (x) { return String(x.id) === String(k); })[0] : null;
      return d ? d.nom : (nomsDe[m] || {})[k] || T.autredos;
    });
  }

  /* les cases de l'onglet ouvert, dans l'ordre affiché */
  function cases(dans) {
    return [].filter.call((dans || root).querySelectorAll('.sel-cb'), function (c) { return c.closest('.tns-v').offsetParent !== null; });
  }
  function choix() {
    return cases().filter(function (c) { return c.checked; }).map(function (c) { return c.getAttribute('data-id'); });
  }
  function vider() { root.querySelectorAll('.sel-cb:checked').forEach(function (c) { c.checked = false; }); }

  /* Les personnes sur chaque photo (personnes_photos.py), lues sur le
     serveur : un nombre, null = pas encore analysée, un texte = non analysée
     et pourquoi. Propriétaire, 30/12/2026 : personne dans le vault sans son
     consentement. « ☑ Tout » laisse les photos à 2 personnes ou plus, et
     celles pas encore analysées ; il peut les cocher lui-même. */
  var PP = {}, ALERTE = 2, ppTimer = null, laisse = { deux: 0, attente: 0 };
  function pp(v) { var x = PP[v.getAttribute('data-id')]; return x === undefined ? null : x; }
  function risque(v) { var x = pp(v); return typeof x === 'number' && x >= ALERTE; }
  function dit(s, n) { return s.replace('{n}', n); }
  function badge(v) {
    var x = PP[v.getAttribute('data-id')], vieux = v.querySelector('.tns-pp'), deux = typeof x === 'number' && x >= ALERTE, b = null;
    if (vieux) { vieux.remove(); }
    v.classList.toggle('deux', deux);
    if (deux) { b = el('span', { 'class': 'tns-pp deux', title: '⚠️ ' + x + ' ' + T.pp + ' : ' + T.ppc }, [el('b', {}, '⚠️ ' + x + ' ' + T.pp), el('small', {}, T.ppc)]); }
    else if (x === null) { b = el('span', { 'class': 'tns-pp' }, el('small', {}, T.ppattente)); }
    else if (typeof x === 'string') { b = el('span', { 'class': 'tns-pp', title: x }, el('small', {}, T.ppnon)); }
    if (b) { v.appendChild(b); }
  }
  function modelOuverte() {
    var r = root.querySelector('input[name="tns-model"]:checked');
    return r ? r.id.slice('tns-m-'.length) : '';
  }
  /* Contrôle local, distinct du tri de livraison. On garde le profil à
     l'ouverture, même pendant le rafraîchissement d'un autre onglet. */
  var triBtn = root.querySelector('.tns-trier');
  if (triBtn) {
    triBtn.addEventListener('click',function(){ouvrirTri(null);});
    root.addEventListener('click',function(ev){
      var b = ev.target.closest('.tns-lot');
      if (!b) {return;}
      var section = b.closest('section');
      if (!section || !section.dataset.tenue || !b.dataset.titre) {return;}
      var cats = Array.from(new Set(Array.from(section.querySelectorAll('.tns-v[data-cat]'),function(v){return v.dataset.cat;})));
      if (cats.length) {ouvrirTri({tenue:section.dataset.tenue,titre:b.dataset.titre,cats:cats});}
    });
  }
  // Réordonner les nœuds déjà affichés, y compris les cases cochées et
  // les alertes. Pas de rechargement, pas d'envoi ni de geste Drive.
  function montrerOrdre(m, ordre) {
    var radio = document.getElementById('tns-' + m + '-0');
    if (!radio || !ordre || !root.isConnected || bouge || relit || file.length || tire) { return false; }
    var rangs = new Map(), conteneur = radio.closest('.tns');
    Object.keys(ordre).forEach(function(c) {
      ordre[c].forEach(function(id, k) { rangs.set(id, k); });
    });
    conteneur.querySelectorAll('.tns-p').forEach(function(grille) {
      var groupes = new Map(), photos = Array.from(grille.children);
      photos.forEach(function(v) {
        if (!rangs.has(v.dataset.id)) { return; }
        var a = groupes.get(v.dataset.cat) || [];
        a.push(v); groupes.set(v.dataset.cat, a);
      });
      groupes.forEach(function(a) {
        a.sort(function(x,y) { return rangs.get(y.dataset.id) - rangs.get(x.dataset.id); });
      });
      var suite = photos.map(function(v) {
        return rangs.has(v.dataset.id) ? groupes.get(v.dataset.cat).pop() : v;
      });
      if (suite.some(function(v, i){return v !== photos[i];})) {
        grille.replaceChildren.apply(grille, suite);
      }
    });
    return true;
  }
  function ouvrirTri(cible) {
    var m = modelOuverte(), en = T.langue === 'en';
    if (!m || root.querySelector('.tri-ui')) { return; }
    var nom = root.querySelector('input[name="tns-model"]:checked + label').textContent.trim();
    function confirmer(texte){
      if (!root.isConnected) {return;}
      var precedent = root.querySelector('.tri-recu');
      if (precedent) {precedent.remove();}
      var recu = el('output',{'class':'tri-recu',role:'status'},[
        el('span',{},nom + ' · ' + texte),
        el('button',{type:'button','aria-label':T.fermer,clic:function(){recu.remove();}},'×')]);
      root.insertBefore(recu,root.querySelector(':scope > div'));
    }
    function portee(c) {
      if (!c) {return tr('Toutes les tenues','All outfits');}
      return (c.titre || c.tenue) + (c.cats ? ' · ' + c.cats.join(' + ') : '');
    }
    var scope = el('b',{'class':'tri-scope'},portee(cible));
    var ui = el('dialog', { 'class': 'tri-ui', 'aria-labelledby': 'tri-title' });
    var poll, init = false, changees = 0, busy = false, disponible = false, affichage = '';
    var incertain = false, tourne = false, jourParis = '', preset = 'all', restauration = false, envoi = false, echecs = 0;
    function tr(fr, english) { return en ? english : fr; }
    function btn(t, f, cls) { return el('button', { type:'button', clic:f, 'class':cls || '' }, t); }
    function ligne(nodes) { return el('div', { 'class':'tri-flex' }, nodes); }
    function note(texte) { return el('small', {}, texte); }
    function quand(sec) {
      return new Date(sec*1000).toLocaleString(en ? 'en-GB' : 'fr-FR', {
        timeZone:'Europe/Paris', weekday:'short', day:'numeric', month:'short', hour:'2-digit', minute:'2-digit' });
    }
    function appeler(data) {
      var opts = {credentials:'same-origin', cache:'no-store'};
      if (data) {
        opts.method = 'POST'; opts.headers = {'Content-Type':'application/json','X-Tenues-Tri':'1'};
        opts.body = JSON.stringify(Object.assign({model:m}, data));
      }
      return fetch('/tenues/tri' + (data ? '' : '?model=' + encodeURIComponent(m) + '&ordre=1'), opts)
        .then(function(r) { return r.json(); }).then(function(d) {
          if (!d.ok) { var err = new Error(d.erreur); err.refus = true; throw err; }
          return d;
        });
    }
    var fermerTri = btn('×', function() { ui.close(); });
    fermerTri.setAttribute('aria-label', T.fermer);
    var etatTri = el('small', {role:'status'}, T.charge);
    var rapport = el('div', {});
    var debut = el('input',{type:'date',required:''}), fin = el('input',{type:'date',required:''});
    var raccourcis = el('div',{'class':'tri-choix'});
    function selection(cle) {
      preset = cle;
      raccourcis.querySelectorAll('button').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.plage===cle));});
      if (cle === 'all') { debut.value = ''; fin.value = ''; }
      else if (cle !== 'custom' && jourParis) {
        var date = new Date(jourParis + 'T12:00:00Z');
        date.setUTCDate(date.getUTCDate() - (cle === 'week' ? (date.getUTCDay()+6)%7 : 27));
        debut.value = date.toISOString().slice(0,10); fin.value = jourParis;
      }
    }
    [['week',tr('Cette semaine','This week')],['four',tr('4 dernières semaines','Last 4 weeks')],['all',tr('Tout','All')]].forEach(function(x){
      var b = btn(x[1],function(){ selection(x[0]); etatTri.textContent = ''; });
      b.dataset.plage = x[0]; raccourcis.appendChild(b);
    });
    [debut,fin].forEach(function(c) { c.oninput = function(){selection(debut.value || fin.value ? 'custom' : 'all');}; });
    var dates = el('div',{'class':'tri-dates'},[
      el('label',{},[tr('Du','From'),debut]),el('label',{},[tr('Au','To'),fin])]);
    var conserver = el('input',{type:'checkbox',autocomplete:'off'});
    var conserverAuto = el('input',{type:'checkbox',autocomplete:'off'});
    var garderTexte = tr('Conserver mon ordre manuel','Keep my manual order');
    var lancer = btn(tr('Lancer','Start'), function(){
      var o = {action:'analyser',conserver:conserver.checked,cible:cible};
      if (preset !== 'all') {
        if (!debut.reportValidity() || !fin.reportValidity()) { return; }
        if (debut.value>fin.value) { etatTri.textContent=tr('La date de fin précède le début.','End date is before the start date.'); return; }
        o.debut=debut.value; o.fin=fin.value;
      }
      envoi = true; barres(0); requete(o);
    }, 'tri-go');
    var retour = btn(tr('↶ Annuler le dernier tri de ','↶ Undo last sort for ') + nom,function(){requete({action:'annuler'});}, 'tri-retour');
    retour.hidden = true;
    var carres = el('div',{'class':'tri-carres',role:'progressbar','aria-label':tr('Avancement du tri','Sort progress'),'aria-valuemin':'0','aria-valuemax':'100'});
    for (var k=0;k<5;k++) {carres.appendChild(el('i',{'aria-hidden':'true'}));}
    var taux = el('b',{}), niveau = el('div',{'class':'tri-niveau',hidden:''},[carres,taux]);
    function barres(n){
      niveau.hidden=false;
      carres.setAttribute('aria-valuenow',String(n));
      Array.from(carres.children).forEach(function(c,i){
        c.classList.toggle('plein',n>=(i+1)*20);
        c.classList.toggle('pulse',n<100 && i===Math.floor(n/20));
      });
      taux.textContent=n+' %';
    }
    var actifTri = el('input', {type:'checkbox'});
    var jours = tr('Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche','Monday Tuesday Wednesday Thursday Friday Saturday Sunday');
    var jour = el('select', {'aria-label':tr('Jour','Day')}, jours.split(' ').map(function(j,n) {return el('option',{value:n},j);}));
    var heure = el('input', {type:'time', required:'', 'aria-label':tr('Heure de Paris','Paris time')});
    var sauver = btn(tr('Enregistrer','Save'), function(){
      if (actifTri.checked && !heure.reportValidity()) { return; }
      requete({action:'planning', planning:{actif:actifTri.checked, conserver:conserverAuto.checked, jour:Number(jour.value), heure:heure.value || '08:00'}});
    }, 'tri-save');
    var prochaine = note('');
    function controles() {
      var verrou = !disponible || busy || tourne;
      retour.disabled = busy || tourne;
      actifTri.disabled = sauver.disabled = lancer.disabled = debut.disabled = fin.disabled = conserver.disabled = verrou;
      raccourcis.querySelectorAll('button').forEach(function(b){b.disabled=verrou;});
      jour.disabled = heure.disabled = conserverAuto.disabled = actifTri.disabled || !actifTri.checked;
    }
    actifTri.addEventListener('change', controles);
    lancer.disabled = true; controles();
    ui.appendChild(el('header', {}, [el('span', {id:'tri-title'}, tr('Trier · ','Sort · ') + nom), fermerTri]));
    ui.appendChild(el('article', {}, [
      scope,
      note(tr('Tri par ressemblance dans chaque tenue. Les dates de réception sont incluses.',
              'Similar photos are grouped within each outfit. Both delivery dates are included.')),
      raccourcis, dates, el('label',{},[conserver,garderTexte]), lancer, niveau, etatTri, retour]));
    var reglages = el('details',{'class':'tri-extra'},[
      el('summary',{},tr('Planning hebdomadaire · toutes les tenues','Weekly schedule · all outfits')),
      el('article', {}, [
        ligne([el('label', {}, [actifTri, tr('Tri hebdomadaire','Weekly sort')]), note(tr('Heure de Paris','Paris time'))]),
        el('label',{},[conserverAuto,tr('Conserver mon ordre lors du tri hebdomadaire','Keep my manual order for weekly sorting')]),
        ligne([jour, heure, sauver]), prochaine])]);
    var details = el('details',{'class':'tri-extra'},[el('summary',{},tr('Détails et suggestions','Details and suggestions')),rapport]);
    ui.appendChild(reglages);ui.appendChild(details);
    root.appendChild(ui);
    ui.addEventListener('close', function() {
      if (!tourne && !envoi && !restauration) {clearTimeout(poll);}
      ui.remove();
      if (changees && root.isConnected) { relire(tr('Classement actualisé','Sorting updated')); }
    });
    ui.showModal();

    function image(id, titre, detail) {
      var url = '/tenues/photo/' + encodeURIComponent(m) + '/' + encodeURIComponent(id) + '?vignette=1';
      return el('div', {}, [el('img', {src:url,alt:titre,loading:'lazy'}), el('b',{},titre),note(detail)]);
    }
    function lignePhoto(x) {
      var info = note(tr('Exemples concordants','Matching examples') + ' · ' + x.accord + '/' + x.sur);
      var garder = btn(tr('Masquer','Hide'), function() { ligneTri.remove(); });
      var bouger = btn(tr('Déplacer vers ','Move to ') + x.vers, function(){
        if (!window.confirm(tr('Déplacer cette photo de ','Move this photo from ') + x.de + tr(' vers ',' to ') + x.vers + ' ?')) { return; }
        bouger.disabled = garder.disabled = true;
        info.textContent = T.charge;
        fetch('/tenues/deplacer', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({model:m,tri:true,photos:[x.id],vers:x.vers})})
          .then(function(r) { return r.json(); }).then(function(d){
            if (!d.ok || (d.fait && !d.fait.ok)) { throw new Error(); }
            if (!d.fait) { info.textContent = T.enfile; return; }
            if (!d.fait['renommées']) { throw new Error(); }
            changees++;
            if (!ui.isConnected) { if (root.isConnected) { relire(tr('Classement actualisé','Sorting updated')); } return; }
            ligneTri.replaceChildren(note(x.nom + ' → ' + x.vers + ' ✓'));
          }).catch(function(){ info.textContent = tr('Déplacement non confirmé. Actualise avant de réessayer.', 'Move unconfirmed. Refresh before retrying.'); });
      });
      var ligneTri = el('article', {}, [
        el('div', {'class':'tri-pair'}, [image(x.id,x.de,x.nom),image(x.exemple,x.vers,tr('Exemple','Reference'))]),
        info, ligne([garder,bouger])]);
      return ligneTri;
    }
    function bilan(d) {
      var cle = String(d.derniere) + String(d.perime) + String(d.annule);
      if (affichage === cle) { return; }
      affichage = cle; rapport.replaceChildren();
      var a = d.resultat;
      details.hidden = !a;
      if (!a) { return; }
      var intro = el('article', {}, [
        ligne([el('b',{},a.photos + ' photos'), note(quand(d.derniere))]),
        note(a.analysees + '/' + a.distinctes + tr(' images distinctes analysées',' unique images analyzed'))]);
      rapport.appendChild(intro);
      if (a.visuel) {
        intro.appendChild(note(portee(a.cible)));
        if (a.plage) {intro.appendChild(note(a.plage[0].split('-').reverse().join('/')+' – '+a.plage[1].split('-').reverse().join('/')));}
        intro.appendChild(note(a.visuel.manuelles + tr(' photos en ordre manuel · ',' photos in manual order · ') +
          a.visuel.sans_repere + tr(' sans repères visuels',' missing visual features')));
      }
      if (d.perime) {
        intro.appendChild(note(tr('Le classement a changé. Relance le tri pour actualiser les suggestions.',
                                    'Sorting changed. Run again for updated suggestions.'))); return;
      }
      function liste(nomListe, noms) {
        if (noms.length) { intro.appendChild(el('details',{}, [
          el('summary',{},nomListe + ' · ' + noms.length), note(noms.join(' · '))])); }
      }
      liste(tr('Sans miniature','Missing thumbnail'),a.manquantes);
      liste(tr('Dans Autre','Unsorted'),a.a_trier);
      liste(tr('Noms ou copies à vérifier','Check names or copies'),a.anomalies);
      liste(tr('Photos identiques dans des tenues différentes','Same photo in different outfits'),a.conflits.map(function(l){return l.join(' / ');}));
      intro.appendChild(el('b',{},tr('Suggestions à vérifier','Suggestions to review') + ' · ' + a.propositions.length));
      a.propositions.forEach(function(x) { rapport.appendChild(lignePhoto(x)); });
    }
    function ditFin(a){
      return tr('Tri terminé · ','Sorted · ')+(a.cible ? portee(a.cible)+' · ' : '') +
        a.photos+' photos · '+a.visuel.modifies+tr(' groupes modifiés',' groups changed');
    }
    function requete(data) {
      if (!root.isConnected || (!ui.isConnected && !tourne && !envoi && !restauration) || busy) { return; }
      clearTimeout(poll); busy = true;
      if (data) { controles(); etatTri.textContent = T.charge; }
      appeler(data).then(function(d){
        if (!root.isConnected) {return;}
        busy = false; disponible = d.disponible; echecs = 0;
        if (!init) {jourParis=d.jour_paris; selection('all');}
        if (!init || (data && data.action === 'planning')) {
          actifTri.checked = d.planning.actif; conserverAuto.checked = !!d.planning.conserver; jour.value = d.planning.jour; heure.value = d.planning.heure; init = true;
        }
        prochaine.textContent = d.prochaine ? tr('Prochain tri · ','Next sort · ') + quand(d.prochaine) :
          tr('Tri hebdomadaire désactivé pour ce profil.','Weekly sort off for this profile.');
        var suivait = tourne || envoi;
        tourne = d.statut === 'analyse' || d.statut === 'file';
        retour.hidden = !d.annulable || tourne;
        controles();
        scope.textContent = portee(tourne ? d.cible : cible);
        if (incertain && !tourne) {
          incertain=false; niveau.hidden=true;
          etatTri.textContent=tr('Lancement non confirmé. Vérifie le dernier tri avant de relancer.','Start unconfirmed. Check the last result before retrying.');
          bilan(d);return;
        }
        if (tourne && disponible) {
          incertain=false;
          conserver.checked = !!d.conserver;
          if(d.plage) {selection('custom'); debut.value=d.plage[0];fin.value=d.plage[1];}
          else {selection('all');}
          barres(d.progression || 0);
          etatTri.textContent = d.statut === 'file' ? tr('En attente…','Queued…') :
            d.progression < 55 ? tr('Analyse des photos…','Analyzing photos…') :
            d.progression < 63 ? tr('Comparaison des scènes…','Comparing scenes…') :
            tr('Rangement par tenue…','Sorting within outfits…');
          rapport.replaceChildren(); details.hidden=true; affichage = '';
          poll = setTimeout(function(){ requete(); }, 1150);
          return;
        }
        envoi = false;
        if (data && data.action === 'annuler') {
          restauration = true; retour.disabled = lancer.disabled = true;
          poll = setTimeout(function(){requete();},0);return;
        }
        bilan(d);
        if (d.statut === 'erreur' || (!disponible && !restauration)) {
          niveau.hidden = true;
          etatTri.textContent = !disponible ? tr('Tri local indisponible.','Local sorting unavailable.') :
            tr('Tri interrompu. L’ordre précédent est conservé.','Sort interrupted. Previous order kept.');
          if(suivait){confirmer(etatTri.textContent);}
          return;
        }
        if (data && data.action === 'planning') {etatTri.textContent=tr('Horaire enregistré.','Schedule saved.');return;}
        if (!data && d.ordre && (!d.perime || restauration) && !montrerOrdre(m,d.ordre) && (suivait || restauration)) {
          etatTri.textContent=tr('Tri enregistré. Actualise après le déplacement en cours.','Saved. Refresh when your move is complete.');
          restauration=false;return;
        }
        if (restauration || d.annule) {
          niveau.hidden=true;restauration=false;
          etatTri.textContent=tr('Ordre précédent rétabli.','Previous order restored.');
          confirmer(etatTri.textContent);
        } else if (d.perime) {
          niveau.hidden=true;etatTri.textContent=tr('La galerie a changé. Relance le tri.','Gallery changed. Run again.');
        } else if (suivait && d.resultat && d.resultat.visuel) {
          barres(100);
          var a=d.resultat;
          etatTri.textContent=ditFin(a);
          confirmer(ditFin(a));
        } else if (d.resultat && d.resultat.visuel) {
          etatTri.textContent=ditFin(d.resultat)+' · '+quand(d.derniere);
        } else {etatTri.textContent='';}
        if (suivait && ui.open && !reglages.open && !details.open && !d.perime && !data) {
          poll=setTimeout(function(){if (ui.open && !busy && !reglages.open && !details.open) {ui.close();}},1150);
        }
      }).catch(function(e) {
        busy=false;
        if ((tourne || envoi || restauration) && !e.refus && echecs++ < 30) {
          etatTri.textContent=tr('Reconnexion… La demande reste sur le serveur.','Reconnecting… Checking server status.');
          if (!tourne && envoi) {envoi=false; tourne=true; init=false; incertain=true;}
          poll=setTimeout(function(){requete();},2500);return;
        }
        tourne=false;envoi=false;restauration=false;niveau.hidden=true;
        var msg={vide:tr('Aucune photo reçue sur cette période.','No photos received in this period.'),
          dates:tr('Vérifie les deux dates.','Check both dates.'),
          aucun:tr('Aucun tri à annuler.','No sort to undo.'),
          occupe:tr('Un autre tri est en cours pour ce profil.','Another sort is running for this profile.'),
          indisponible:tr('Tri indisponible.','Sort unavailable.')};
        etatTri.textContent=msg[e.message] || T.reseau;controles();
      });
    }
    requete();
  }

  function lirePP() {
    clearTimeout(ppTimer);
    if (!document.body.contains(root)) { return; }   // onglet relu après un déplacement
    var m = modelOuverte();
    if (!m) { return; }
    fetch('/tenues/personnes?model=' + encodeURIComponent(m), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok || m !== modelOuverte()) { return; }
        ALERTE = d.alerte || 2;
        // la barre n'est refaite que si ce qu'elle dit change : refaite à
        // chaque lecture, elle volerait le curseur du nom de dossier
        var attente = false, avant = notes().map(function (x) { return x.textContent; }).join('|');
        Object.keys(d.p).forEach(function (i) { PP[i] = d.p[i]; if (d.p[i] === null) { attente = true; } });
        root.querySelectorAll('.tns-v[data-id]').forEach(function (v) { if (v.getAttribute('data-id') in d.p) { badge(v); } });
        if (notes().map(function (x) { return x.textContent; }).join('|') !== avant) { dessiner(); } else { marquer(); }
        if (attente) { ppTimer = setTimeout(lirePP, 4000); }
      }, function () { ppTimer = setTimeout(lirePP, 15000); });
  }
  function marquer() {
    root.querySelectorAll('.sel-cb').forEach(function (c) {
      var m = c.getAttribute('data-model'), v = c.closest('.tns-v'), o = ou(c.getAttribute('data-id'), m), t = v.querySelector('.tns-dj');
      var ici = m === model && partie(c.getAttribute('data-id'));
      v.classList.toggle('la', ici || o.length > 0);
      v.title = ici ? T.deja : o.length ? T.dejaen + ' ' + o.join(', ') : '';
      if (o.length && !t) { t = el('span', { 'class': 'tns-dj' }); v.appendChild(t); }
      if (t && !o.length) { t.remove(); }
      if (t && o.length) { t.textContent = '✓ ' + o.join(' · '); }
    });
    root.querySelectorAll('.tns-t').forEach(function (b) {
      var cat = b.getAttribute('data-cat'), l = cases(b.closest('section')).filter(function (c) { return !cat || c.closest('.tns-v').getAttribute('data-cat') === cat; });
      l = l.filter(function (c) { var v = c.closest('.tns-v'); return !risque(v) && pp(v) !== null; });
      b.setAttribute('aria-pressed', String(l.length > 0 && l.every(function (c) { return c.checked; })));
    });
  }
  function change(m) {
    erreur = '';
    if (m !== model) { ouvrir(m); }
    dessiner();
  }
  /* tout, ou plus rien si tout l'était déjà : comme dans la Bibliothèque */
  function tout(dans, cat) {
    var l = cases(dans).filter(function (c) { return !cat || c.closest('.tns-v').getAttribute('data-cat') === cat; });
    var bons = l.filter(function (c) { var v = c.closest('.tns-v'); return !risque(v) && pp(v) !== null; }), plein = bons.length > 0 && bons.every(function (c) { return c.checked; });
    laisse = { deux: 0, attente: 0 };
    if (plein) { l.forEach(function (c) { c.checked = false; }); }
    else {
      bons.forEach(function (c) { c.checked = true; });
      l.forEach(function (c) {
        var v = c.closest('.tns-v');
        if (!c.checked) { if (risque(v)) { laisse.deux++; } else if (pp(v) === null) { laisse.attente++; } }
      });
    }
    if (l.length) { change(l[0].getAttribute('data-model')); }
  }
  root.addEventListener('change', function (ev) {
    laisse = { deux: 0, attente: 0 };
    if (ev.target.classList.contains('sel-cb')) { change(ev.target.getAttribute('data-model')); }
    // autre onglet ou autre model : rien ne reste coché hors de sa vue
    else if (ev.target.type === 'radio') { vider(); erreur = ''; dessiner(); if (ev.target.name === 'tns-model') { lirePP(); } }
  });
  /* le drapeau du haut du site (marketSet : localStorage vault_market, le même
     choix que le cookie lu par le serveur) : seules les models de ce marché.
     Celle qui était ouverte et n'en est pas laisse la place à la première qui a
     des photos, comme au chargement. */
  function filtrerMarche() {
    var voulu = '';
    try { voulu = localStorage.getItem('vault_market') || ''; } catch (e) {}
    var labels = [].filter.call(root.children, function (n) { return n.tagName === 'LABEL' && n.hasAttribute('data-marche'); });
    var blocs = [].filter.call(root.children, function (n) { return n.tagName === 'DIV'; });
    var vus = labels.filter(function (l) { return !voulu || l.getAttribute('data-marche') === voulu; });
    if (!vus.length) { vus = labels; }
    labels.forEach(function (l) { l.style.display = vus.indexOf(l) >= 0 ? '' : 'none'; });
    var ouvert = root.querySelector('input[name="tns-model"]:checked');
    if (ouvert && vus.some(function (l) { return l.getAttribute('for') === ouvert.id; })) { return; }
    var pleine = vus.filter(function (l) { var b = blocs[labels.indexOf(l)]; return b && b.querySelector('[data-id]'); })[0] || vus[0];
    var r = pleine && document.getElementById(pleine.getAttribute('for'));
    if (r) { r.checked = true; r.dispatchEvent(new Event('change', { bubbles: true })); }
  }
  filtrerMarche();
  window.__tnsMarche = filtrerMarche;
  if (!window.__tnsMarcheEcoute) {
    window.__tnsMarcheEcoute = 1;
    // marketSet() a déjà écrit le choix quand le clic arrive au document
    document.addEventListener('click', function (ev) {
      if (ev.target.closest && ev.target.closest('#market-floating [data-mkopt]') && window.__tnsMarche) { window.__tnsMarche(); }
    });
  }
  /* Désactiver une photo pour l'envoi (propriétaire, 30/12/2026) : elle reste
     à sa place, grise et marquée, et ne part pas vers MyPuls. Tout de suite à
     l'écran, partout où elle est montrée ; un refus du serveur la remet. */
  function poserOff(id, off) {
    root.querySelectorAll('.tns-v[data-id="' + id.replace(/"/g, '') + '"]').forEach(function (v) {
      v.classList.toggle('off', off);
      var b = v.querySelector('.tns-o'), m = v.querySelector('.tns-om'), a = v.querySelector('a');
      if (b) { b.setAttribute('aria-pressed', String(off)); b.title = off ? T.offr : T.offd; b.setAttribute('aria-label', b.title); }
      if (off && !m && a) { a.insertBefore(el('span', { 'class': 'tns-om' }, T.off), a.lastChild); }
      if (!off && m) { m.remove(); }
    });
  }
  function desactiver(ids, off, m) {
    if (!ids.length) { return; }
    var avant = {};
    ids.forEach(function (i) { var v = root.querySelector('.tns-v[data-id="' + i.replace(/"/g, '') + '"]'); avant[i] = !!(v && v.classList.contains('off')); poserOff(i, off); });
    erreur = ''; dessiner();
    fetch('/tenues/desactiver', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: m, photos: ids, off: off }) })
      .then(function (r) { return r.json(); }).catch(function () { return { ok: false, erreur: T.reseau }; })
      .then(function (d) {
        if (d.ok) { return; }
        ids.forEach(function (i) { poserOff(i, avant[i]); });
        erreur = d.erreur || T.reseau; dessiner();
      });
  }
  function eteintes(l) { return l.filter(function (c) { return c.closest('.tns-v').classList.contains('off'); }); }
  root.addEventListener('click', function (ev) {
    var o = ev.target.closest('.tns-o');
    if (o) {
      var v = o.closest('.tns-v'), c = v.querySelector('.sel-cb');
      desactiver([v.getAttribute('data-id')], !v.classList.contains('off'), c ? c.getAttribute('data-model') : model);
      return;
    }
    var t = ev.target.closest('.tns-t');
    if (t) { tout(t.closest('section'), t.getAttribute('data-cat')); return; }
    var a = ev.target.closest('.tns-v a');
    // Ctrl, Cmd, Maj + clic : le navigateur ouvre la photo à part, comme partout
    if (a && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey) { ev.preventDefault(); agrandir(a); }
  });

  /* Le filtre par période, un par onglet. Semaines du mois : 1-7, 8-14, 15-21,
     22 à la fin, pour ne perdre aucune photo. Une photo sans date garde son
     propre bouton : elle n'est jamais cachée sans que ça se voie. */
  function filtre(onglet) {
    var l = [].slice.call(onglet.querySelectorAll('.tns-v')), actif = '', boite = el('div', { 'class': 'tns-f', role: 'group', 'aria-label': T.periode });
    if (!l.length) { return; }
    function cles(v) {
      var j = v.getAttribute('data-j');
      if (!j) { return ['sans']; }
      var m = j.slice(0, 7), a = j.slice(0, 4);
      return [m, a + '-Q' + Math.ceil(+j.slice(5, 7) / 3), m + '-S' + Math.min(4, Math.ceil(+j.slice(8, 10) / 7))];
    }
    var compte = {}, mois = [], ans = [];
    l.forEach(function (v) { cles(v).forEach(function (k) { compte[k] = (compte[k] || 0) + 1; }); });
    Object.keys(compte).sort().forEach(function (k) {
      if (/^\d{4}-\d\d$/.test(k)) { mois.push(k); if (ans.indexOf(k.slice(0, 4)) < 0) { ans.push(k.slice(0, 4)); } }
    });
    function an(a) { return ans.length > 1 ? ' ' + a : ''; }
    function nomMois(k) {
      var n = new Date(+k.slice(0, 4), +k.slice(5) - 1, 1).toLocaleDateString(T.langue, { month: 'long' });
      return n.charAt(0).toUpperCase() + n.slice(1) + an(k.slice(0, 4));
    }
    function pastille(cle, nom) {
      var n = cle ? compte[cle] || 0 : l.length;
      return el('button', { type: 'button', 'aria-pressed': String(actif === cle || (/-\d\d$/.test(cle) && actif.indexOf(cle + '-S') === 0)), disabled: n ? null : '',
        clic: function () { poser(actif === cle ? '' : cle); } }, [nom, el('span', {}, n)]);
    }
    function poser(cle) {
      actif = cle;
      vider();
      l.forEach(function (v) { v.hidden = !!cle && cles(v).indexOf(cle) < 0; });
      onglet.querySelectorAll('section').forEach(function (s) {
        var n = s.querySelectorAll('.tns-v:not([hidden])').length;
        s.hidden = !n;
        s.querySelector('h3 span').textContent = n;
      });
      montrer();
      erreur = '';
      dessiner();
    }
    function montrer() {
      var h = [pastille('', T.dates)].concat(mois.map(function (k) { return pastille(k, nomMois(k)); }), el('i'));
      ans.forEach(function (a) { [1, 2, 3, 4].forEach(function (q) { h.push(pastille(a + '-Q' + q, 'Q' + q + an(a))); }); });
      if (compte.sans) { h.push(el('i'), pastille('sans', T.sansdate)); }
      var m = /^\d{4}-\d\d/.test(actif) ? actif.slice(0, 7) : '';
      if (m) { h.push(el('hr')); [1, 2, 3, 4].forEach(function (s) { h.push(pastille(m + '-S' + s, T.semaine + s)); }); }
      boite.replaceChildren.apply(boite, h);
    }
    montrer();
    onglet.insertBefore(boite, onglet.firstChild);
  }
  root.querySelectorAll('.tns .tns > div').forEach(filtre);

  /* La vue en grand : l'habillage de la visionneuse des Stories (.lb-*), sans
     caption ni suppression. La sienne lit les cartes de la Bibliothèque et
     lance leurs actions : ici on garde le style, pas le moteur. Accrochée au
     <body> : dans l'onglet, son animation d'ouverture déplacerait la vue. */
  function icone(points) {
    var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', 24); s.setAttribute('height', 24);
    s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor'); s.setAttribute('stroke-width', '2.5');
    p.setAttribute('d', points); s.appendChild(p);
    return s;
  }
  function agrandir(lien) {
    var l = [].filter.call(root.querySelectorAll('.tns-v a'), function (a) { return a.offsetParent !== null; });
    var i = l.indexOf(lien), x = null;
    var compte = el('div', { 'class': 'lb-counter' }), img = el('img', { alt: '' });
    var rond = el('input', { type: 'checkbox', 'class': 'sel-cb', autocomplete: 'off', 'aria-label': T.cocher });
    var prec = el('button', { type: 'button', 'class': 'lb-nav lb-prev', title: T.prec, 'aria-label': T.prec, clic: function () { aller(-1); } }, icone('M15 18l-6-6 6-6'));
    var suiv = el('button', { type: 'button', 'class': 'lb-nav lb-next', title: T.suiv, 'aria-label': T.suiv, clic: function () { aller(1); } }, icone('M9 18l6-6-6-6'));
    var croix = el('button', { type: 'button', 'class': 'lb-close-btn', title: T.fermer, 'aria-label': T.fermer, clic: fermer }, icone('M18 6L6 18M6 6l12 12'));
    var vue = el('div', { 'class': 'tns-g', role: 'dialog', 'aria-modal': 'true' }, [
      el('div', { 'class': 'lb-header' }, [compte, caseDe() && el('label', { 'class': 'lb-sel-wrap sel-circle-wrap', title: T.cocher }, [rond, el('span', { 'class': 'sel-circle' })]), croix]),
      prec, el('div', { 'class': 'lb-stage' }, el('div', { 'class': 'lb-content-wrap' }, img)), suiv]);

    function caseDe() { return l[i].parentNode.querySelector('.sel-cb'); }
    function montrer() {
      var a = l[i], ici = i, grande = new Image();
      compte.textContent = (i + 1) + ' / ' + l.length + (risque(a.parentNode) ? ' · ⚠️ ' + pp(a.parentNode) + ' ' + T.pp + ' : ' + T.ppc : '');
      if (caseDe()) { rond.checked = caseDe().checked; }
      prec.disabled = i === 0; suiv.disabled = i === l.length - 1;
      // la vignette, déjà là, tient la place pendant que le Drive rend la photo
      img.alt = a.querySelector('img').alt;
      img.src = a.querySelector('img').src;
      grande.onload = function () {
        if (ici !== i) { return; }
        img.src = grande.src;
        if (l[i + 1]) { new Image().src = l[i + 1].href; }
      };
      grande.onerror = function () { if (ici === i) { compte.textContent += ' · ' + T.floue; } };
      grande.src = a.href;
    }
    function aller(pas) { if (l[i + pas]) { i += pas; montrer(); } }
    function fermer() {
      document.removeEventListener('keydown', touche);
      vue.remove();
      l[i].focus({ preventScroll: true });
      l[i].scrollIntoView({ block: 'nearest' });
    }
    function touche(e) {
      if (e.key === 'Escape') { fermer(); }
      else if (e.key === 'ArrowLeft') { aller(-1); e.preventDefault(); }
      else if (e.key === 'ArrowRight') { aller(1); e.preventDefault(); }
    }
    img.addEventListener('load', function () { img.style.setProperty('--r', img.naturalWidth / img.naturalHeight); });
    rond.addEventListener('change', function () {
      var c = caseDe();
      c.checked = rond.checked;
      change(c.getAttribute('data-model'));
    });
    vue.addEventListener('click', function (e) { if (!e.target.closest('img,button,label')) { fermer(); } });
    vue.addEventListener('touchstart', function (e) { x = e.touches.length === 1 ? [e.touches[0].clientX, e.touches[0].clientY] : null; }, { passive: true });
    vue.addEventListener('touchend', function (e) {
      if (!x) { return; }
      var dx = e.changedTouches[0].clientX - x[0], dy = e.changedTouches[0].clientY - x[1];
      x = null;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)) { aller(dx < 0 ? 1 : -1); }
    });
    document.addEventListener('keydown', touche);
    document.body.appendChild(vue);
    montrer();
    croix.focus();
  }

  function ouvrir(m) {
    model = m; dossiers = null; etat = null; arrive = true; garde = { dossier: '', nom: '' };
    vers = '';
    clearTimeout(timer);
    if (envoi()) { lister(); suivre(); }
  }
  function lister() {
    var m = model;
    api('dossiers?model=' + encodeURIComponent(m)).then(function (d) {
      if (m === model) { dossiers = d.dossiers; dessiner(); }
    }, function (e) { if (m === model) { erreur = e.message; dessiner(); } });
  }
  function suivre() {
    clearTimeout(timer);
    var m = model;
    return api('etat?model=' + encodeURIComponent(m)).then(function (d) {
      if (m !== model || !document.body.contains(root)) { return; }
      // l'envoi fini d'une autre fois ne se remontre pas
      // 31/12/2026 : le dernier envoi, même fini, reste affiché au retour sur la page :
      // il ne savait plus, après un rechargement, si l'envoi avait eu lieu
      arrive = false;
      var avant = JSON.stringify(etat);
      etat = { envoi: d.envoi, envoyes: d.envoyes, file: d.file || [] };
      retenir(m, d);
      if (JSON.stringify(etat) !== avant) { dessiner(); }
      if (d.envoi && (d.envoi.etat === 'en_cours' || d.envoi.etat === 'file')) { timer = setTimeout(suivre, 1500); }
    }, function (e) {
      // une lecture ratée n'arrête pas l'envoi : on relit plus tard
      if (actif(etat && etat.envoi)) { timer = setTimeout(suivre, 5000); } else { erreur = e.message; dessiner(); }
    });
  }
  function agir(action) {
    erreur = '';
    api('agir', { model: model, envoi: etat.envoi.id, action: action }).then(suivre, function (e) { erreur = e.message; dessiner(); });
  }
  /* un seul clic suffit : si le site redémarre à ce moment-là, l'arrêt est
     redemandé jusqu'à ce qu'il réponde */
  function arreter(m, id, essais) {
    if (!essais) { stop = id; erreur = ''; dessiner(); }
    api('agir', { model: m, envoi: id, action: 'arreter' }).then(function () { if (m === model) { suivre(); } }, function (e) {
      if (e.coupe && (essais || 0) < 45) { setTimeout(function () { arreter(m, id, (essais || 0) + 1); }, 2000); return; }
      stop = '';
      if (m === model) { erreur = e.message; dessiner(); }
    });
  }
  function envoyer() {
    if (occupe) { return; }
    if (!garde.dossier) { erreur = T.choisis; dessiner(); return; }
    occupe = true; erreur = ''; dessiner();
    api('envoyer', { model: model, photos: choix(), dossier: garde.dossier === '+' ? '' : garde.dossier,
      nouveau: garde.dossier === '+' ? garde.nom : '' }).then(function (d) {
      if (garde.dossier === '+') { dossiers.unshift({ id: d.dossier.id, nom: d.dossier.nom }); }
      garde = { dossier: d.dossier.id, nom: '' };
      vider(); occupe = false; etat = null;
      return suivre();
    }).catch(function (e) { occupe = false; erreur = e.message; dessiner(); });
  }

  function bouton(txt, clic, fort) { return el('button', { type: 'button', 'class': fort ? 'fort' : null, clic: clic, disabled: occupe ? '' : null }, txt); }
  /* La fenêtre d'envoi : une ligne par photo. Elle se met à jour sur place :
     refaite à chaque lecture, elle perdrait son défilement et ses ronds. */
  var fen = null, reduite = false;
  function rond() {
    var NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg');
    s.setAttribute('viewBox', '0 0 26 26'); s.setAttribute('aria-hidden', 'true');
    ['fond', 'plein'].forEach(function (c) {
      var x = document.createElementNS(NS, 'circle');
      x.setAttribute('class', c); x.setAttribute('cx', 13); x.setAttribute('cy', 13); x.setAttribute('r', 10); x.setAttribute('pathLength', 100);
      s.appendChild(x);
    });
    return s;
  }
  function fermer() { if (fen) { fen.boite.remove(); fen = null; } }
  function fenetre(e) {
    if (!fen || fen.id !== e.id || !fen.boite.isConnected) {
      fermer();
      fen = { id: e.id, lignes: {}, vue: '', titre: el('b'), bilan: el('span', { role: 'status' }), plein: el('i'),
        boutons: el('div', { 'class': 'bt' }), mal: el('p', { 'class': 'mal' }), liste: el('div', { 'class': 'li' }), file: el('div', { 'class': 'fi' }) };
      e.photos.forEach(function (p) {
        var v = el('img', { src: '/tenues/photo/' + e.model + '/' + encodeURIComponent(p.id) + '?vignette=1', alt: '', loading: 'lazy' });
        v.addEventListener('error', function () { v.style.visibility = 'hidden'; });
        var l = { dit: el('small'), rond: rond() };
        l.boite = el('div', {}, [v, el('p', {}, [p.nom.replace(/\.\w+$/, ''), l.dit]), l.rond]);
        fen.lignes[p.id] = l; fen.liste.appendChild(l.boite);
      });
      fen.fleche = el('button', { type: 'button', 'class': 'pli', clic: function () { reduite = !reduite; plier(); } });
      fen.boite = el('div', { 'class': 'tns-e' }, [el('div', { 'class': 'tt' }, [el('div', {}, [fen.titre, fen.bilan]), fen.fleche]),
        el('i', { 'class': 'jauge' }, fen.plein), fen.mal, fen.boutons, fen.file, fen.liste]);
      root.appendChild(fen.boite);
      plier();
    }
    var n = {}, fini = !actif(e), arretee = stop === e.id;
    e.photos.forEach(function (p) { n[p.etat] = (n[p.etat] || 0) + 1; });
    var faites = n.fait || 0, deja = n.deja || 0, total = e.photos.length - deja - (n.laisse || 0), rien = deja === e.photos.length;
    fen.titre.textContent = rien ? T.rien : e.etat === 'file' ? T.qfile + ' · ' + e.dossier.nom : !fini ? T.vers + e.dossier.nom : arretee ? T.arretee : T.fini;
    var bilan = rien ? [deja + ' ' + (deja > 1 ? T.photos : T.photo) + ' ' + T.dejala + ' ' + e.dossier.nom]
      : [fini ? faites + ' ' + (faites > 1 ? T.envoyees : T.envoyee) + ' ' + T.dans + ' ' + e.dossier.nom
        // la photo EN COURS : « 2 sur 5 » pendant que la deuxième part
        : Math.min(total, faites + 1) + ' ' + T.sur + ' ' + total];
    if (!fini && arretee) { bilan = [T.arret]; }
    if (deja && !rien) { bilan.push(deja + ' ' + T.dejala2); }
    if (n.laisse) { bilan.push(n.laisse + ' ' + T.laissees); }
    if (e.desactivees) { bilan.push(e.desactivees + ' ' + T.offenv); }
    fen.bilan.textContent = bilan.join(' · ');
    var part = 0;
    e.photos.forEach(function (p) {
      var l = fen.lignes[p.id], pct = p.pct || 0;
      if (!l) { return; }
      if (p.etat === 'envoi') { part = pct / 100; }
      l.boite.className = p.etat + (p.etat === 'envoi' && pct >= 100 ? ' range' : '');
      l.dit.textContent = p.etat === 'fait' ? T.envoyee : p.etat === 'deja' ? T.deja : p.etat === 'laisse' || p.etat === 'rate' ? T.pasenvoyee
        : p.etat === 'attente' ? T.attente : pct >= 100 ? T.verif : pct + ' %';
      l.rond.lastChild.style.strokeDashoffset = p.etat === 'envoi' ? 100 - Math.max(4, pct >= 100 ? 30 : pct) : 100;
      if ((p.etat === 'envoi' || p.etat === 'rate') && fen.vue !== p.id) {   // garder la photo en route visible
        fen.vue = p.id;
        fen.liste.scrollTop = l.boite.offsetTop - fen.liste.offsetTop - 60;
      }
    });
    fen.plein.style.width = (total && !fini ? 100 * (faites + part * 0.9) / total : 100) + '%';
    fen.mal.textContent = erreur || (e.etat === 'arrete' ? e.raison : '');
    fen.boutons.replaceChildren.apply(fen.boutons, fini
      ? [bouton(T.fermer, function () { etat.envoi = null; erreur = ''; dessiner(); })]
      : (e.etat === 'arrete' ? [bouton(T.reprendre, function () { agir('reprendre'); }, true), bouton(T.sauter, function () { agir('sauter'); })] : [])
        .concat(arretee ? [] : [bouton(e.etat === 'file' ? T.qretirer : T.arreter, function () { arreter(model, e.id); })]));
    // les envois suivants, chacun dans son dossier, partent après celui-ci (31/12/2026)
    var q = (etat && etat.file) || [];
    fen.file.replaceChildren.apply(fen.file, q.length ? [el('b', {}, T.qapres)].concat(q.map(function (x) {
      return el('div', {}, [el('span', {}, x.dossier + ' · ' + x.photos + ' ' + (x.photos > 1 ? T.photos : T.photo)),
        (function (b) { b.title = T.qretirer; b.setAttribute('aria-label', T.qretirer); return b; })(bouton('×', function () { arreter(model, x.id); }))]);
    })) : []);
  }
  function plier() {
    fen.boite.classList.toggle('plie', reduite);
    fen.fleche.textContent = reduite ? '▾' : '▴';
    fen.fleche.setAttribute('aria-expanded', String(!reduite));
    fen.fleche.setAttribute('aria-label', reduite ? T.agrandir : T.reduire);
  }
  function choisir(n) {
    var h = [el('b', {}, n + ' ' + (n > 1 ? T.photos : T.photo)), bouton(T.tout, function () { tout(); })];
    if (envoi()) { h = h.concat(envoyable()); }
    h = h.concat(deplacable());
    // les cochées : toutes désactivées → les réactiver ; sinon les désactiver
    var cc = cases().filter(function (x) { return x.checked; }), toutes = cc.length > 0 && eteintes(cc).length === cc.length;
    h.push(bouton(toutes ? T.react : T.desact, function () {
      desactiver(cc.map(function (x) { return x.getAttribute('data-id'); }), !toutes, cc.length ? cc[0].getAttribute('data-model') : model);
    }));
    return h.concat(bouton(T.annuler, function () { vider(); erreur = ''; dessiner(); }));
  }

  /* Déplacer les photos cochées vers une autre tenue (propriétaire, 30/12/2026 :
     « je peux déplacer les photos »). Le tri renomme les copies du Drive, rien
     n'est jeté ; puis l'onglet est relu tel que le serveur le rend. */
  var vers = '', bouge = false;
  function deplacable() {
    var l = (window.TNS.cibles || {})[model];
    if (!l || !l.length) { return []; }
    var s = el('select', { 'aria-label': T.versq }, [el('option', { value: '' }, T.versq)]
      .concat(l.map(function (t) { return el('option', { value: t }, t); }), el('option', { value: '+' }, T.nouvelle)));
    s.value = vers;
    s.addEventListener('change', function () { vers = s.value; erreur = ''; });
    return [s, bouton(bouge ? T.charge : T.deplacer, deplacer)];
  }
  /* sans argument : le menu et les cochées ; le glisser donne les siennes */
  function deplacer(cible, ids, m) {
    var menu = typeof cible !== 'string';
    if (menu) { cible = vers; ids = choix(); m = model; }
    if (!cible) { erreur = T.choisist; dessiner(); return; }
    // le menu ne bouge rien à l'écran (la tenue peut être dans un autre onglet) : relu à la fin
    if (menu) { aRelire = true; vider(); vers = ''; }
    demander('/tenues/deplacer', { model: m, photos: ids, vers: cible });
  }
  /* l'ordre qu'il a choisi dans une tenue : l'écran, les envois et les noms du Drive le suivent */
  function ordonner(ids, m, section) {
    demander('/tenues/ordre', { model: m, photos: ids }, section);
  }
  /* Propriétaire, 30/12/2026 : « il faut que ça soit beaucoup plus rapide,
     quasiment instantanément […] pendant ce temps-là, ça se sauvegarde et ça
     ne me laisse pas quitter tant que ça n'a pas bien sauvegardé ».
     Le geste se fait tout de suite à l'écran ; la sauvegarde suit derrière,
     une demande à la fois, dans l'ordre, et chacune est suivie jusqu'au bout
     (/tenues/fait) même quand le tri range une livraison. Un ordre pas encore
     parti pour la même tenue est remplacé par le nouveau, qui contient tout.
     Rien n'est relu après un succès : seuls les noms et les compteurs changent.
     Un échec le dit et remontre l'écran tel qu'il est enregistré. */
  function demander(chemin, corps, section) {
    if (section) { file = file.filter(function (x) { return x.section !== section; }); }
    file.push({ chemin: chemin, corps: corps, section: section });
    erreur = ''; sauve = ''; clearTimeout(sauveT);
    if (!bouge) { suivant(); } else { dessiner(); }
  }
  var gardees = 0;
  function suivant() {
    var x = file.shift();
    if (!x) {
      var dit = T.sauve + (gardees ? ' · ' + T.gardees.replace('{n}', gardees) : '');
      gardees = 0;
      if (aRelire) { aRelire = false; relire(dit); return; }
      sauve = dit; dessiner();
      sauveT = setTimeout(function () { sauve = ''; dessiner(); }, 5000);
      return;
    }
    bouge = true; dessiner();
    poster(x).then(function (f) {
      Object.keys(f.noms || {}).forEach(function (i) { renommer(i, f.noms[i]); });
      gardees += f['renommée par lui, laissée'] || 0;
      bouge = false; suivant();
    }, function (e) {
      bouge = false; file = []; aRelire = false; gardees = 0;
      window.__tnsErreur = T.perdu + (e && e.message && e.message !== T.perdu ? ' (' + e.message + ')' : '');
      relire('');
    });
  }
  function poster(x) {
    return fetch(x.chemin, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(x.corps) })
      .then(function (r) { return r.json(); }).catch(function () { return { ok: false, erreur: T.reseau }; })
      .then(function (d) {
        if (!d.ok) { throw new Error(d.erreur || T.reseau); }
        return d.fait ? verifie(d.fait) : attendre(d.demande, 0);
      });
  }
  function verifie(f) { if (!f.ok) { throw new Error(f.erreur || T.perdu); } return f; }
  function attendre(dem, n) {
    return new Promise(function (ok) { setTimeout(ok, 1500); })
      .then(function () { return fetch('/tenues/fait?demande=' + encodeURIComponent(dem), { credentials: 'same-origin', cache: 'no-store' }); })
      .then(function (r) { return r.json(); })
      // un trou du réseau : la demande est au serveur, on redemande
      .catch(function () { return { ok: true, fait: null, connue: true }; })
      .then(function (d) {
        if (d.fait) { return verifie(d.fait); }
        if (!d.ok || d.connue === false || n > 600) { throw new Error(T.perdu); }
        return attendre(dem, n + 1);
      });
  }
  /* le nom qu'une photo porte maintenant, partout où elle est montrée */
  function renommer(id, nom) {
    var court = nom.replace(/\.[^.]+$/, '');
    root.querySelectorAll('.tns-v[data-id="' + id.replace(/"/g, '') + '"]').forEach(function (v) {
      var a = v.querySelector('a'), img = v.querySelector('img'), c = v.querySelector('.sel-cb');
      if (a && a.lastChild && a.lastChild.nodeType === 3) { a.lastChild.nodeValue = court; }
      if (img) { img.alt = court; }
      if (c) { c.setAttribute('aria-label', court); }
    });
  }
  /* le nombre de photos de chaque tenue, après un geste ; une tenue vidée se cache */
  function compter() {
    root.querySelectorAll('section[data-tenue]').forEach(function (s) {
      var n = s.querySelectorAll('.tns-v').length, b = s.querySelector('h3 > span');
      if (b) { b.textContent = n; }
      if (!n) { s.hidden = true; }
    });
  }
  /* L'onglet du geste a bougé ; la même photo est aussi montrée dans un autre
     onglet (« Personnalisé », ou son dossier) : elle y bouge pareil. Si la
     tenue n'y est pas encore, l'écran sera relu à la fin. */
  function onglet(v) { var s = v.closest('section'); return s && s.parentNode; }
  function miroirDeplace(vues, sec) {
    var ici = onglet(sec), t = sec.getAttribute('data-tenue');
    vues.forEach(function (v) {
      root.querySelectorAll('.tns-v[data-id="' + v.getAttribute('data-id') + '"]').forEach(function (w) {
        if (w === v || onglet(w) === ici) { return; }
        var cible = [].filter.call(onglet(w).querySelectorAll('section[data-tenue]'), function (s) { return s.getAttribute('data-tenue') === t; })[0];
        if (cible && cible.querySelector('.tns-p')) {
          cible.querySelector('.tns-p').appendChild(w); cible.hidden = false;
          var c = w.querySelector('.sel-cb'); if (c) { c.checked = false; }
        } else { aRelire = true; }
      });
    });
  }
  function miroirOrdre(ordre, sec) {
    var ici = onglet(sec), rang = {};
    ordre.forEach(function (i, k) { rang[i] = k; });
    root.querySelectorAll('section[data-tenue]').forEach(function (s) {
      if (s === sec || s.parentNode === ici) { return; }
      var l = [].filter.call(s.querySelectorAll('.tns-v[data-id]'), function (v) { return v.getAttribute('data-id') in rang; });
      if (l.length < 2) { return; }
      var bornes = l.map(function (v) { var b = document.createComment(''); v.parentNode.insertBefore(b, v); return b; });
      l.slice().sort(function (a, b) { return rang[a.getAttribute('data-id')] - rang[b.getAttribute('data-id')]; })
        .forEach(function (v, k) { bornes[k].parentNode.insertBefore(v, bornes[k]); });
      bornes.forEach(function (b) { b.remove(); });
    });
  }
  // la page ne se ferme pas, ne se recharge pas, tant que tout n'est pas sauvegardé
  window.__tnsOccupe = function () { return bouge || file.length > 0; };
  if (!window.__tnsQuitter) {
    window.__tnsQuitter = 1;
    window.addEventListener('beforeunload', function (e) {
      if (window.__tnsOccupe && window.__tnsOccupe()) { e.preventDefault(); e.returnValue = ''; return ''; }
    });
  }
  /* Glisser une photo sur une autre tenue (propriétaire, 30/12/2026 : « je
     vais aussi pouvoir aller déplacer, genre si c'est à côté ») : la même
     demande que le menu. Une photo cochée emmène toutes les cochées ; une
     photo pas cochée part seule. Lâchée dans sa propre tenue, rien ne bouge. */
  var tire = null;
  function lacheOu(ev) {
    var s = ev.target.closest && ev.target.closest('section[data-tenue]');
    if (!s || !tire || !root.contains(s)) { return null; }
    var t = s.getAttribute('data-tenue'), l = (window.TNS.cibles || {})[tire.model] || [];
    if (l.indexOf(t) < 0 || tire.de.every(function (x) { return x === t; })) { return null; }
    return s;
  }
  /* lâchée sur une photo de SA tenue : elle se met avant ou après celle-ci */
  function placeOu(ev) {
    var v = ev.target.closest && ev.target.closest('.tns-v');
    if (!v || !tire || !tire.section || v.closest('section') !== tire.section || tire.vues.indexOf(v) >= 0) { return null; }
    var r = v.getBoundingClientRect();
    return { v: v, apres: ev.clientX > r.left + r.width / 2 };
  }
  function eteindre() {
    root.querySelectorAll('section.cible').forEach(function (s) { s.classList.remove('cible'); });
    root.querySelectorAll('.tns-v.avant,.tns-v.apres').forEach(function (v) { v.classList.remove('avant', 'apres'); });
  }
  root.addEventListener('dragstart', function (ev) {
    var v = ev.target.closest && ev.target.closest('.tns-v[draggable=true]');
    if (!v || relit) { return; }
    var c = v.querySelector('.sel-cb'), m = c ? c.getAttribute('data-model') : '';
    var l = c && c.checked ? cases().filter(function (x) { return x.checked && x.getAttribute('data-model') === m; }).map(function (x) { return x.closest('.tns-v'); }) : [v];
    var sec = v.closest('section');
    tire = { model: m, vues: l, ids: l.map(function (x) { return x.getAttribute('data-id'); }),
      de: l.map(function (x) { var s = x.closest('section'); return s ? s.getAttribute('data-tenue') : ''; }),
      section: l.every(function (x) { return x.closest('section') === sec; }) ? sec : null };
    l.forEach(function (x) { x.classList.add('part'); });
    ev.dataTransfer.effectAllowed = 'move';
    try { ev.dataTransfer.setData('text/plain', tire.ids.join(',')); } catch (e) {}
  });
  root.addEventListener('dragover', function (ev) {
    var p = placeOu(ev);
    if (p) {
      ev.preventDefault();
      ev.dataTransfer.dropEffect = 'move';
      if (!p.v.classList.contains(p.apres ? 'apres' : 'avant')) { eteindre(); p.v.classList.add(p.apres ? 'apres' : 'avant'); }
      return;
    }
    if (tire && tire.section && ev.target.closest && ev.target.closest('section') === tire.section) { eteindre(); return; }
    var s = lacheOu(ev);
    if (!s) { return; }
    ev.preventDefault();
    ev.dataTransfer.dropEffect = 'move';
    if (!s.classList.contains('cible')) {
      eteindre();
      var h = s.querySelector('h3');
      if (h) { h.setAttribute('data-lache', '→ ' + T.lache); }
      s.classList.add('cible');
    }
  });
  root.addEventListener('dragleave', function (ev) {
    var s = ev.target.closest && ev.target.closest('section.cible');
    if (s && !(ev.relatedTarget && s.contains(ev.relatedTarget))) { s.classList.remove('cible'); }
  });
  root.addEventListener('drop', function (ev) {
    var p = placeOu(ev);
    if (p) {
      ev.preventDefault();
      var t = tire, grille = p.v.parentNode;
      eteindre();
      // tout de suite à l'écran, puis le serveur enregistre et renumérote
      t.vues.forEach(function (x) { grille.insertBefore(x, p.apres ? p.v.nextSibling : p.v); if (p.apres) { p = { v: x, apres: true }; } });
      var ordre = [].map.call(t.section.querySelectorAll('.tns-v[data-id]'), function (x) { return x.getAttribute('data-id'); });
      miroirOrdre(ordre, t.section);
      if (t.model !== model && !bouge) { ouvrir(t.model); }
      ordonner(ordre, t.model, t.section);
      return;
    }
    var s = lacheOu(ev);
    if (!s) { return; }
    ev.preventDefault();
    var t = tire, grille = s.querySelector('.tns-p');
    eteindre();
    // tout de suite dans la tenue visée, pour enchaîner le geste suivant
    if (grille) {
      t.vues.forEach(function (x) {
        grille.appendChild(x);
        var c = x.querySelector('.sel-cb');
        if (c) { c.checked = false; }
      });
    }
    miroirDeplace(t.vues, s);
    s.hidden = false;
    compter();
    if (t.model !== model && !bouge) { ouvrir(t.model); }
    deplacer(s.getAttribute('data-tenue'), t.ids, t.model);
  });
  root.addEventListener('dragend', function () {
    eteindre();
    if (tire) { tire.vues.forEach(function (x) { x.classList.remove('part'); }); }
    tire = null;
  });
  /* l'onglet relu, à la même model, au même dossier, au même endroit */
  function relire(message) {
    relit = true;
    var radios = [].filter.call(root.querySelectorAll('input[type=radio]:checked'), function (r) { return r.id; }).map(function (r) { return r.id; });
    var y = window.scrollY, avant = root.previousElementSibling, parent = root.parentNode;
    fetch('/?lazy=tenues', { headers: { 'X-Tab-Ajax': '1' }, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) { throw new Error(); } return r.text(); })
      .then(function (html) {
        var bac = document.createElement('div');
        bac.innerHTML = html;
        if (!bac.querySelector('.tns-m')) { throw new Error(); }
        var suite = [];
        for (var n = root.nextElementSibling; n && n.tagName === 'SCRIPT'; n = n.nextElementSibling) { suite.push(n); }
        var noeuds = [].slice.call(bac.childNodes);
        noeuds.forEach(function (x) { parent.insertBefore(x, avant && avant.tagName === 'STYLE' ? avant : root); });
        [avant && avant.tagName === 'STYLE' ? avant : null, root].concat(suite).forEach(function (x) { if (x) { x.remove(); } });
        clearTimeout(timer); clearTimeout(ppTimer);
        radios.forEach(function (i) { var r = document.getElementById(i); if (r) { r.checked = true; } });
        window.__tnsMessage = message;
        noeuds.forEach(function (x) {
          if (!x.querySelectorAll) { return; }
          (x.tagName === 'SCRIPT' ? [x] : [].slice.call(x.querySelectorAll('script'))).forEach(function (old) {
            var s = document.createElement('script');
            for (var k = 0; k < old.attributes.length; k++) { s.setAttribute(old.attributes[k].name, old.attributes[k].value); }
            s.textContent = old.textContent;
            old.parentNode.replaceChild(s, old);
          });
        });
        window.scrollTo(0, y);
      })
      .catch(function () { location.reload(); });
  }
  function envoyable() {
    if (bloque) {
      var non = bouton(T.envoyer, null, true);
      non.disabled = true;
      return [non, el('span', {}, T[bloque])].concat(bloque === 'code' ? el('a', { href: '/?tab=smypuls' }, T.regler) : []);
    }
    var s = el('select', { 'aria-label': T.dossier }, [el('option', { value: '' }, dossiers ? T.dossier : T.charge)]
      .concat(dossiers ? [el('option', { value: '+' }, T.nouveau)] : [], (dossiers || []).map(function (d) {
        return el('option', { value: d.id }, d.nom);
      })));
    s.value = garde.dossier;
    s.addEventListener('change', function () {
      var m = model, dos = garde.dossier = s.value;
      erreur = ''; dessiner();
      // ce qu'il a retiré du dossier dans MyPuls redevient envoyable
      if (dos && dos !== '+') {
        api('etat?model=' + encodeURIComponent(m) + '&dossier=' + encodeURIComponent(dos)).then(function (d) {
          if (m === model && etat) { etat.envoyes = d.envoyes; marquer(); }
        }, function () {});
      }
    });
    var h = [s];
    if (garde.dossier === '+') {
      var i = el('input', { type: 'text', maxlength: 60, placeholder: T.nom, 'aria-label': T.nom });
      i.value = garde.nom;
      i.addEventListener('input', function () { garde.nom = i.value; });
      i.addEventListener('keydown', function (e) { if (e.key === 'Enter') { envoyer(); } });
      h.push(i);
      setTimeout(function () { if (!garde.nom) { i.focus(); } }, 0);
    }
    // pendant un envoi, le bouton dit ce qu'il fait : le suivant attend son tour
    h.push(bouton(occupe ? T.charge : actif(etat && etat.envoi) ? T.qmettre : T.envoyer, envoyer, true));
    return h;
  }
  /* ce que la barre dit des personnes : sur les cochées, et sur ce que
     « ☑ Tout » a laissé */
  function notes() {
    var c = cases().filter(function (x) { return x.checked; }).map(function (x) { return x.closest('.tns-v'); }), out = [];
    var deux = c.filter(risque).length, non = c.filter(function (v) { return typeof pp(v) === 'string'; }).length, att = c.filter(function (v) { return pp(v) === null; }).length;
    var off = c.filter(function (v) { return v.classList.contains('off'); }).length;
    if (off) { out.push(el('span', { 'class': 'gris' }, '⊘ ' + dit(T.offcoche, off))); }
    if (deux) { out.push(el('span', { 'class': 'mal' }, '⚠️ ' + dit(T.ppcoche, deux))); }
    if (att) { out.push(el('span', { 'class': 'gris' }, dit(T.ppattc, att))); }
    if (non) { out.push(el('span', { 'class': 'gris' }, dit(T.ppnonc, non))); }
    if (laisse.deux) { out.push(el('span', { 'class': 'gris' }, dit(T.pplaisse, laisse.deux))); }
    if (laisse.attente) { out.push(el('span', { 'class': 'gris' }, dit(T.ppattl, laisse.attente))); }
    return out;
  }
  function dessiner() {
    marquer();
    var vieille = root.querySelector('.tns-b'), e = etat && etat.envoi, h = null, n = choix().length;
    if (vieille) { vieille.remove(); }
    // en haut à droite, l'envoi ; un envoi fini laisse la place dès qu'on recoche
    // pendant un envoi, la barre du bas reste là : le suivant se met en file
    if (actif(e) || (e && !n && window.TNS.vu !== e.id)) { fenetre(e); if (!n) { return; } } else { fermer(); }
    if (n) { h = choisir(n); }
    var note = notes();
    // ce qui s'enregistre encore : il voit que son geste est pris
    if (bouge || file.length) { note.unshift(el('span', { 'class': 'gris' }, T.enreg + (file.length ? ' · ' + T.ensuite.replace('{n}', file.length) : ''))); }
    else if (sauve) { note.unshift(el('span', { 'class': 'bon' }, sauve)); }
    if (!h && !erreur && !note.length) { return; }
    h = (h || []).concat(note);
    if (erreur) { h = (h || []).concat(el('span', { 'class': 'mal' }, erreur)); }
    root.appendChild(el('div', { 'class': 'tns-b' }, h));
  }
  lirePP();
  if (window.__tnsErreur) {           // un ordre refusé : l'écran est revenu tel quel
    root.appendChild(el('div', { 'class': 'tns-b' }, el('span', { 'class': 'mal' }, window.__tnsErreur)));
    window.__tnsErreur = '';
  } else if (window.__tnsMessage) {          // ce qu'un déplacement vient de faire
    root.appendChild(el('div', { 'class': 'tns-b' }, el('span', { 'class': 'bon' }, window.__tnsMessage)));
    window.__tnsMessage = '';
  }
  /* un envoi en cours se retrouve en revenant sur la page */
  // Toutes les models de la page, pas seulement la première de la liste : l'envoi
  // en cours de Lexie ne se remontrait pas, faute d'être la première (31/12/2026).
  // Un envoi en cours passe d'abord ; sinon le plus récent, même fini.
  var ici = [].map.call(root.querySelectorAll('.sel-cb'), function (c) { return c.getAttribute('data-model'); })
    .filter(function (m, i, l) { return l.indexOf(m) === i && (window.TNS.envoi || []).indexOf(m) >= 0; });
  if (ici.length) {
    Promise.all(ici.map(function (m) {
      return api('etat?model=' + encodeURIComponent(m)).then(function (d) { retenir(m, d); return { m: m, e: d.envoi }; }, function () { return null; });
    })).then(function (l) {
      marquer();                                // toutes les models : ce qui est parti reste gris
      if (model) { return; }                    // il a déjà coché une photo entre-temps
      l = l.filter(function (x) { return x && x.e; });
      var x = l.filter(function (y) { return actif(y.e); })[0] ||
        l.sort(function (a, b) { return (b.e.quand || 0) - (a.e.quand || 0); })[0];
      if (x) { ouvrir(x.m); }
    });
  }
})();
