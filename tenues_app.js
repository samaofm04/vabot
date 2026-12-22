/* tenues_app.js — écran Tenues : cocher des photos, les voir en grand à gauche
   et à droite, les télécharger ou les envoyer, dans l'ordre affiché, dans un dossier MyPuls. Servi par /tenues/app.js, accès complets seulement.
   Les photos et les onglets sont rendus par le serveur ; ici, seulement la
   barre du bas et le suivi. */
(function () {
  'use strict';
  var root = document.querySelector('.tns-m');
  if (!root || !window.TNS) { return; }
  var T = window.TNS.t, model = '', dossiers = null, etat = null, timer = null, occupe = false, avance = '', erreur = '', arrive = false;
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
  function envoi() { return (window.TNS.envoi || []).indexOf(model) >= 0; }
  function actif(e) { return e && e.etat !== 'fini'; }
  function partie(id) { return !!(etat && garde.dossier && (etat.envoyes[garde.dossier] || []).indexOf(id) >= 0); }

  /* les cases de l'onglet ouvert, dans l'ordre affiché */
  function cases(dans) {
    return [].filter.call((dans || root).querySelectorAll('.sel-cb'), function (c) { return c.closest('.tns-v').offsetParent !== null; });
  }
  function choix() {
    return cases().filter(function (c) { return c.checked; }).map(function (c) { return c.getAttribute('data-id'); });
  }
  function vider() { root.querySelectorAll('.sel-cb:checked').forEach(function (c) { c.checked = false; }); }
  function marquer() {
    root.querySelectorAll('.sel-cb').forEach(function (c) {
      var la = c.getAttribute('data-model') === model && partie(c.getAttribute('data-id')), v = c.closest('.tns-v');
      v.classList.toggle('la', la);
      v.title = la ? T.deja : '';
    });
  }
  function change(m) {
    erreur = '';
    if (m !== model) { ouvrir(m); }
    dessiner();
  }
  /* tout, ou plus rien si tout l'était déjà : comme dans la Bibliothèque */
  function tout(dans) {
    var l = cases(dans), plein = l.every(function (c) { return c.checked; });
    l.forEach(function (c) { c.checked = !plein; });
    if (l.length) { change(l[0].getAttribute('data-model')); }
  }
  root.addEventListener('change', function (ev) {
    if (ev.target.classList.contains('sel-cb')) { change(ev.target.getAttribute('data-model')); }
    // autre onglet ou autre model : rien ne reste coché hors de sa vue
    else if (ev.target.type === 'radio') { vider(); erreur = ''; dessiner(); }
  });
  root.addEventListener('click', function (ev) {
    var t = ev.target.closest('.tns-t');
    if (t) { tout(t.closest('section')); return; }
    var a = ev.target.closest('.tns-v a');
    // Ctrl, Cmd, Maj + clic : le navigateur ouvre la photo à part, comme partout
    if (a && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey) { ev.preventDefault(); agrandir(a); }
  });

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
      el('div', { 'class': 'lb-header' }, [compte, el('label', { 'class': 'lb-sel-wrap sel-circle-wrap', title: T.cocher }, [rond, el('span', { 'class': 'sel-circle' })]), croix]),
      prec, el('div', { 'class': 'lb-stage' }, el('div', { 'class': 'lb-content-wrap' }, img)), suiv]);

    function caseDe() { return l[i].parentNode.querySelector('.sel-cb'); }
    function montrer() {
      var a = l[i], ici = i, grande = new Image();
      compte.textContent = (i + 1) + ' / ' + l.length;
      rond.checked = caseDe().checked;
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
      if (arrive && !actif(d.envoi)) { window.TNS.vu = d.envoi && d.envoi.id; }
      arrive = false;
      var avant = JSON.stringify(etat), finit = actif(etat && etat.envoi) && !actif(d.envoi);
      etat = { envoi: d.envoi, envoyes: d.envoyes };
      if (JSON.stringify(etat) !== avant) { dessiner(); }
      // les dossiers disent combien de photos ils ont : ce nombre vient de changer
      if (finit) { lister(); }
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
    api('envoyer', { model: model, photos: choix(), dossier: garde.dossier === '+' ? '' : garde.dossier,
      nouveau: garde.dossier === '+' ? garde.nom : '' }).then(function (d) {
      if (garde.dossier === '+') { dossiers.unshift({ id: d.dossier.id, nom: d.dossier.nom, n: 0 }); }
      garde = { dossier: d.dossier.id, nom: '' };
      vider(); occupe = false; etat = null;
      return suivre();
    }).catch(function (e) { occupe = false; erreur = e.message; dessiner(); });
  }

  /* le serveur va d'abord chercher chaque photo sur le Drive (HEAD), 4 à la
     fois, puis tout descend d'un coup ; une photo illisible arrête et se dit */
  function telecharger() {
    if (occupe) { return; }
    var m = model, l = cases().filter(function (c) { return c.checked; }).map(function (c) {
      return { id: c.getAttribute('data-id'), nom: c.getAttribute('aria-label') }; });
    var file = l.slice(), fait = 0, rate = [];
    function dire() { avance = fait + ' / ' + l.length; dessiner(); }
    function suivante() {
      var p = file.shift();
      if (!p) { return Promise.resolve(); }
      return fetch('/tenues/photo/' + m + '/' + p.id, { method: 'HEAD', credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) { rate.push(p.nom); } }, function () { rate.push(p.nom); })
        .then(function () { fait += 1; dire(); return suivante(); });
    }
    occupe = true; erreur = ''; dire();
    Promise.all([suivante(), suivante(), suivante(), suivante()]).then(function () {
      occupe = false; avance = '';
      if (rate.length) { erreur = T.illisible + rate.join(', '); dessiner(); return; }
      dessiner();
      var f;
      if (l.length === 1) {
        f = el('a', { href: '/tenues/photo/' + m + '/' + l[0].id, download: '' });
        document.body.appendChild(f); f.click();
      } else {
        f = el('form', { method: 'post', action: '/tenues/telecharger', style: 'display:none' },
          [el('input', { name: 'model', value: m })].concat(l.map(function (p) { return el('input', { name: 'photo', value: p.id }); })));
        document.body.appendChild(f); f.submit();
      }
      f.remove();
    });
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
  function choisir(n) {
    var h = [el('b', {}, n + ' ' + (n > 1 ? T.photos : T.photo)), bouton(T.tout, function () { tout(); }),
      bouton(avance || T.telecharger, telecharger, !envoi())];
    if (envoi()) { h = h.concat(envoyable()); }
    return h.concat(bouton(T.annuler, function () { vider(); erreur = ''; dessiner(); }));
  }
  function envoyable() {
    var s = el('select', { 'aria-label': T.dossier }, [el('option', { value: '' }, dossiers ? T.dossier : T.charge)]
      .concat(dossiers ? [el('option', { value: '+' }, T.nouveau)] : [], (dossiers || []).map(function (d) {
        return el('option', { value: d.id }, d.nom + ' (' + d.n + ')');
      })));
    s.value = garde.dossier;
    s.addEventListener('change', function () { garde.dossier = s.value; erreur = ''; dessiner(); });
    var h = [s];
    if (garde.dossier === '+') {
      var i = el('input', { type: 'text', maxlength: 60, placeholder: T.nom, 'aria-label': T.nom });
      i.value = garde.nom;
      i.addEventListener('input', function () { garde.nom = i.value; });
      i.addEventListener('keydown', function (e) { if (e.key === 'Enter') { envoyer(); } });
      h.push(i);
      setTimeout(function () { if (!garde.nom) { i.focus(); } }, 0);
    }
    h.push(bouton(occupe && !avance ? T.charge : T.envoyer, envoyer, true));
    return h;
  }
  function dessiner() {
    marquer();
    var vieille = root.querySelector('.tns-b'), e = etat && etat.envoi, h = null, n = choix().length;
    if (vieille) { vieille.remove(); }
    // un envoi fini laisse la place dès qu'on recoche
    if (actif(e) || (e && !n && window.TNS.vu !== e.id)) { h = suivi(e); }
    else if (n) { h = choisir(n); }
    if (!h && !erreur) { return; }
    if (erreur) { h = (h || []).concat(el('span', { 'class': 'mal' }, erreur)); }
    root.appendChild(el('div', { 'class': 'tns-b' }, h));
  }
  /* un envoi en cours se retrouve en revenant sur la page */
  var pris = root.querySelector('.sel-cb');
  if (pris && (window.TNS.envoi || []).length) {
    model = window.TNS.envoi[0];
    api('etat?model=' + encodeURIComponent(model)).then(function (d) {
      if (!actif(d.envoi)) { model = ''; return; }
      ouvrir(model);
    }, function () { model = ''; });
  }
})();
