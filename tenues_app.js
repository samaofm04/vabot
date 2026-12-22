/* tenues_app.js — écran Tenues : cocher des photos dans l'ordre et les envoyer
   dans un dossier MyPuls. Servi par /tenues/app.js, accès complets seulement.
   Les photos et les onglets sont rendus par le serveur ; ici, seulement les
   numéros, la barre du bas et le suivi. */
(function () {
  'use strict';
  var root = document.querySelector('.tns-m');
  if (!root || !window.TNS) { return; }
  var T = window.TNS.t, choix = [], model = '', dossiers = null, etat = null, timer = null, occupe = false, erreur = '', arrive = false;
  var garde = { dossier: '', nom: '' };

  function el(tag, attrs, enfants) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'clic') { n.addEventListener('click', attrs[k]); }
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
      .then(function (r) { return r.json(); }, function () { throw new Error(T.reseau); })
      .then(function (d) { if (!d.ok) { throw new Error(d.erreur || T.reseau); } return d; });
  }
  function actif(e) { return e && e.etat !== 'fini'; }
  function partie(id) { return !!(etat && garde.dossier && (etat.envoyes[garde.dossier] || []).indexOf(id) >= 0); }

  /* une même photo est à deux endroits (son dossier et « Personnalisé ») :
     les deux portent le même numéro */
  function marquer() {
    root.querySelectorAll('.tns-c').forEach(function (b) {
      var id = b.getAttribute('data-id'), n = b.getAttribute('data-model') === model ? choix.indexOf(id) : -1;
      var la = b.getAttribute('data-model') === model && partie(id);
      b.textContent = n >= 0 ? n + 1 : la ? '✓' : '';
      b.classList.toggle('on', n >= 0);
      b.classList.toggle('la', n < 0 && la);
      b.title = la ? T.deja : '';
      b.setAttribute('aria-pressed', n >= 0 ? 'true' : 'false');
    });
  }
  function basculer(m, ids) {
    if (m !== model) { choix = []; ouvrir(m); }
    var tous = ids.every(function (i) { return choix.indexOf(i) >= 0; });
    ids.forEach(function (i) {
      var k = choix.indexOf(i);
      if (tous) { choix.splice(k, 1); } else if (k < 0 && !(ids.length > 1 && partie(i))) { choix.push(i); }
    });
    erreur = '';
    dessiner();
  }
  root.addEventListener('click', function (ev) {
    var b = ev.target.closest('.tns-c'), t = ev.target.closest('.tns-t');
    if (b) { ev.preventDefault(); basculer(b.getAttribute('data-model'), [b.getAttribute('data-id')]); }
    if (t) {
      basculer(t.getAttribute('data-model'), [].map.call(t.closest('section').querySelectorAll('.tns-c'),
        function (x) { return x.getAttribute('data-id'); }));
    }
  });

  function ouvrir(m) {
    model = m; dossiers = null; etat = null; arrive = true; garde = { dossier: '', nom: '' };
    api('dossiers?model=' + encodeURIComponent(m)).then(function (d) {
      if (m === model) { dossiers = d.dossiers; dessiner(); }
    }, function (e) { if (m === model) { erreur = e.message; dessiner(); } });
    suivre();
  }
  function suivre() {
    clearTimeout(timer);
    var m = model;
    return api('etat?model=' + encodeURIComponent(m)).then(function (d) {
      if (m !== model || !document.body.contains(root)) { return; }
      // l'envoi fini d'une autre fois ne se remontre pas
      if (arrive && !actif(d.envoi)) { window.TNS.vu = d.envoi && d.envoi.id; }
      arrive = false;
      var avant = JSON.stringify(etat);
      etat = { envoi: d.envoi, envoyes: d.envoyes };
      if (JSON.stringify(etat) !== avant) { dessiner(); }
      if (d.envoi && d.envoi.etat === 'en_cours') { timer = setTimeout(suivre, 1500); }
    }, function (e) {
      // une lecture ratée n'arrête pas l'envoi : on relit plus tard
      if (actif(etat && etat.envoi)) { timer = setTimeout(suivre, 5000); } else { erreur = e.message; dessiner(); }
    });
  }
  function agir(action) {
    api('agir', { model: model, envoi: etat.envoi.id, action: action }).then(suivre, function (e) { erreur = e.message; dessiner(); });
  }
  function envoyer() {
    if (occupe) { return; }
    if (!garde.dossier) { erreur = T.choisis; dessiner(); return; }
    occupe = true; erreur = ''; dessiner();
    api('envoyer', { model: model, photos: choix, dossier: garde.dossier === '+' ? '' : garde.dossier,
      nouveau: garde.dossier === '+' ? garde.nom : '' }).then(function (d) {
      if (garde.dossier === '+') { dossiers.unshift({ id: d.dossier.id, nom: d.dossier.nom, n: 0 }); }
      garde = { dossier: d.dossier.id, nom: '' };
      choix = []; occupe = false; etat = null;
      return suivre();
    }).catch(function (e) { occupe = false; erreur = e.message; dessiner(); });
  }

  function bouton(txt, clic, fort) { return el('button', { type: 'button', 'class': fort ? 'fort' : null, clic: clic, disabled: occupe ? '' : null }, txt); }
  function suivi(e) {
    var compte = {};
    e.photos.forEach(function (p) { compte[p.etat] = (compte[p.etat] || 0) + 1; });
    var faites = compte.fait || 0, total = e.photos.length - (compte.deja || 0) - (compte.laisse || 0);
    var courante = e.photos.filter(function (p) { return p.etat === 'envoi'; })[0];
    var bilan = [faites + ' / ' + total];
    if (compte.deja) { bilan.push(compte.deja + ' ' + T.dejala); }
    if (compte.laisse) { bilan.push(compte.laisse + ' ' + T.laissees); }
    var h = [el('b', {}, e.dossier.nom), el('span', {}, bilan.join(' · '))];
    if (e.etat === 'arrete') { h.push(el('span', { 'class': 'mal' }, e.raison), bouton(T.reprendre, function () { agir('reprendre'); }, true), bouton(T.sauter, function () { agir('sauter'); })); }
    else if (courante) { h.push(el('span', { 'class': 'gris' }, courante.nom)); }
    if (actif(e)) { h.push(bouton(T.arreter, function () { agir('arreter'); })); }
    else { h.push(el('span', { 'class': 'bon' }, T.fini), bouton(T.fermer, function () { etat.envoi = null; dessiner(); })); }
    return [el('i', { 'class': 'jauge' }, el('i', { style: 'width:' + (total ? 100 * faites / total : 100) + '%' }))].concat(h);
  }
  function choisir() {
    var s = el('select', { 'aria-label': T.dossier }, [el('option', { value: '' }, dossiers ? T.dossier : T.charge)]
      .concat(dossiers ? [el('option', { value: '+' }, T.nouveau)] : [], (dossiers || []).map(function (d) {
        return el('option', { value: d.id }, d.nom + ' (' + d.n + ')');
      })));
    s.value = garde.dossier;
    s.addEventListener('change', function () { garde.dossier = s.value; erreur = ''; dessiner(); });
    var h = [el('b', {}, choix.length + ' ' + (choix.length > 1 ? T.photos : T.photo)), s];
    if (garde.dossier === '+') {
      var i = el('input', { type: 'text', maxlength: 60, placeholder: T.nom, 'aria-label': T.nom });
      i.value = garde.nom;
      i.addEventListener('input', function () { garde.nom = i.value; });
      i.addEventListener('keydown', function (e) { if (e.key === 'Enter') { envoyer(); } });
      h.push(i);
      setTimeout(function () { if (!garde.nom) { i.focus(); } }, 0);
    }
    h.push(bouton(occupe ? T.charge : T.envoyer, envoyer, true), bouton(T.annuler, function () { choix = []; erreur = ''; dessiner(); }));
    return h;
  }
  function dessiner() {
    marquer();
    var vieille = root.querySelector('.tns-b'), e = etat && etat.envoi, h = null;
    if (vieille) { vieille.remove(); }
    // un envoi fini laisse la place dès qu'on recoche
    if (actif(e) || (e && !choix.length && window.TNS.vu !== e.id)) { h = suivi(e); }
    else if (choix.length) { h = choisir(); }
    if (!h && !erreur) { return; }
    if (erreur) { h = (h || []).concat(el('span', { 'class': 'mal' }, erreur)); }
    root.appendChild(el('div', { 'class': 'tns-b' }, h));
  }
  /* un envoi en cours se retrouve en revenant sur la page */
  var pris = root.querySelector('.tns-c');
  if (pris) {
    model = pris.getAttribute('data-model');
    api('etat?model=' + encodeURIComponent(model)).then(function (d) {
      if (!actif(d.envoi)) { model = ''; return; }
      ouvrir(model);
    }, function () { model = ''; });
  }
})();
