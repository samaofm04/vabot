/* scripts_cle.js — le verrou de l'écran Scripts : l'empreinte (Touch ID) du
   propriétaire avant tout. Le serveur (scripts_cle.py) décide ; ici, on ne
   fait que demander le doigt et charger scripts_app.js quand il dit oui.
   Cacher l'écran ne protège de rien : les routes /scripts/* refusent d'elles-
   mêmes tant que le serveur n'a pas vu une signature valide. */
(function () {
  'use strict';
  var box = document.getElementById('sco-cle'), root = document.getElementById('sco-root');
  if (!box || !root || box.dataset.pret) { return; }
  box.dataset.pret = '1';
  var EN = box.dataset.langue === 'en', E = {};
  try { E = JSON.parse(box.dataset.etat || '{}'); } catch (e) { E = {}; }

  var T = EN ? {
    ferme: 'Scripts is locked', fermeTexte: 'Only the owner opens it, with his fingerprint.',
    ouvrir: 'Open with Touch ID', ouvrirTexte: 'Put your finger on Touch ID to open Scripts.',
    creer: 'Register my fingerprint', creerTitre: 'Lock Scripts with your fingerprint',
    creerTexte: 'Once, on this Mac. After that, Scripts only opens with your finger.',
    icloud: 'This passkey is copied to your iCloud Keychain (or your Google account if Chrome keeps it): your iPhone or iPad on that account will be able to open Scripts too. Keep that account safe.',
    pasTouch: 'This browser has no Touch ID here. Open the site in Safari or Chrome on your Mac.',
    pasWebauthn: 'This browser cannot use a fingerprint.',
    barreOn: 'Opened with your fingerprint', barreOff: 'Fingerprint lock removed',
    retirer: 'Remove the lock', remettre: 'Put the lock back',
    retirerQ: 'Remove the fingerprint lock? Scripts will open with the password only, like before.',
    annule: 'Cancelled.', expire: 'The lock closed after a while. Put your finger back to continue: nothing is lost.',
    attente: 'One moment…', horsLigne: 'The site is not answering.'
  } : {
    ferme: 'Scripts est fermé', fermeTexte: 'Seul le propriétaire l’ouvre, avec son empreinte.',
    ouvrir: 'Ouvrir avec Touch ID', ouvrirTexte: 'Pose ton doigt sur Touch ID pour ouvrir Scripts.',
    creer: 'Enregistrer mon empreinte', creerTitre: 'Fermer Scripts avec ton empreinte',
    creerTexte: 'Une seule fois, sur ce Mac. Ensuite, Scripts ne s’ouvre qu’avec ton doigt.',
    icloud: 'Cette passkey est copiée dans ton trousseau iCloud (ou ton compte Google si Chrome la garde) : ton iPhone ou ton iPad sur ce compte pourront aussi ouvrir Scripts. Protège bien ce compte.',
    pasTouch: 'Ce navigateur n’a pas Touch ID ici. Ouvre le site dans Safari ou Chrome sur ton Mac.',
    pasWebauthn: 'Ce navigateur ne sait pas utiliser une empreinte.',
    barreOn: 'Ouvert avec ton empreinte', barreOff: 'Verrou de l’empreinte retiré',
    retirer: 'Retirer le verrou', remettre: 'Remettre le verrou',
    retirerQ: 'Retirer le verrou de l’empreinte ? Scripts s’ouvrira avec le mot de passe seul, comme avant.',
    annule: 'Annulé.', expire: 'Le verrou s’est refermé après un moment. Repose ton doigt pour continuer : rien n’est perdu.',
    attente: 'Un instant…', horsLigne: 'Le site ne répond pas.'
  };

  function h(s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function b64e(buf) {
    var b = new Uint8Array(buf), s = '';
    for (var i = 0; i < b.length; i++) { s += String.fromCharCode(b[i]); }
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function b64d(s) {
    s = String(s).replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) { s += '='; }
    var t = atob(s), b = new Uint8Array(t.length);
    for (var i = 0; i < t.length; i++) { b[i] = t.charCodeAt(i); }
    return b.buffer;
  }
  function api(chemin, corps) {
    return fetch('/scripts/cle/' + chemin, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(corps || {}) })
      .then(function (r) { return r.json(); }, function () { throw new Error(T.horsLigne); })
      .catch(function (e) { throw e instanceof SyntaxError ? new Error(T.horsLigne) : e; })
      .then(function (d) { if (d.etat) { E = d.etat; } if (!d.ok) { throw new Error(d.erreur || T.horsLigne); } return d; });
  }
  /* ce que navigator.credentials attend : des octets, pas du base64 */
  function options(o) {
    var p = o.publicKey;
    p.challenge = b64d(p.challenge);
    if (p.user) { p.user.id = b64d(p.user.id); }
    (p.allowCredentials || p.excludeCredentials || []).forEach(function (c) { c.id = b64d(c.id); });
    return o;
  }
  function pret() { return !!(window.PublicKeyCredential && navigator.credentials); }
  function mauvais(e) {
    // le doigt retiré, la fenêtre fermée : rien de grave, on le dit court
    return e && (e.name === 'NotAllowedError' || e.name === 'AbortError') ? T.annule : (e && e.message) || T.horsLigne;
  }

  function enregistrer() {
    return api('defi', { quoi: 'creer' }).then(function (o) { return navigator.credentials.create(options(o)); }).then(function (c) {
      return api('enregistrer', { id: b64e(c.rawId), clientDataJSON: b64e(c.response.clientDataJSON), attestationObject: b64e(c.response.attestationObject), appareil: navigator.platform || '' });
    });
  }
  function ouvrir(expres) {
    return api('defi', { quoi: 'ouvrir' }).then(function (o) { return E.ouvert && !expres ? null : navigator.credentials.get(options(o)); }).then(function (c) {
      return c && api('ouvrir', { id: b64e(c.rawId), clientDataJSON: b64e(c.response.clientDataJSON), authenticatorData: b64e(c.response.authenticatorData), signature: b64e(c.response.signature) });
    });
  }

  /* --- la carte au milieu, à la place de l'écran */
  function carte(titre, texte, bouton, note, faire, mal) {
    root.innerHTML = '<div class="sco-verrou"><div class="sco-verrou-ic" aria-hidden="true">' + EMPREINTE + '</div><h2>' + h(titre) + '</h2>' +
      (texte ? '<p>' + h(texte) + '</p>' : '') + (bouton ? '<button class="bt p" data-cle-go>' + h(bouton) + '</button>' : '') +
      (note ? '<p class="note">' + h(note) + '</p>' : '') + '<p class="mot' + (mal ? ' mal' : '') + '" role="status">' + h(mal || '') + '</p></div>';
    var b = root.querySelector('[data-cle-go]');
    if (b && faire) { b.onclick = function () { lancer(b, faire); }; }
    return b;
  }
  function lancer(b, faire) {
    var m = root.querySelector('.sco-verrou .mot');
    b.disabled = true; m.textContent = T.attente; m.className = 'mot';
    return faire().then(function () { m.textContent = ''; ouvrirApp(); }, function (e) { b.disabled = false; m.textContent = mauvais(e); m.className = 'mot mal'; });
  }
  var EMPREINTE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 10a2 2 0 0 0-2 2c0 1.02-.1 2.51-.26 4"/><path d="M14 13.12c0 2.38 0 6.38-1 8.88"/><path d="M17.29 21.02c.12-.6.43-2.3.5-3.02"/><path d="M2 12a10 10 0 0 1 18-6"/><path d="M2 16h.01"/><path d="M21.8 16c.2-2 .131-5.354 0-6"/><path d="M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .34-2"/><path d="M8.65 22c.21-.66.45-1.32.57-2"/><path d="M9 6.8a6 6 0 0 1 9 5.2v2"/></svg>';

  /* --- la barre au-dessus de l'écran, pour le propriétaire seul */
  function barre() {
    if (!E.proprio || (E.actif && !E.ouvert)) { box.innerHTML = ''; box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = '<div class="sco-cle-barre' + (E.actif ? '' : ' off') + '"><span>' + (E.actif ? '🔒 ' + h(T.barreOn) : '🔓 ' + h(T.barreOff)) + '</span><span class="sp"></span>' +
      '<button class="lien" data-cle-bascule>' + h(E.actif ? T.retirer : T.remettre) + '</button></div>';
    box.querySelector('[data-cle-bascule]').onclick = function () {
      if (E.actif && !window.confirm(T.retirerQ)) { return; }
      var remettre = !E.actif;
      (remettre ? Promise.resolve() : ouvrir(true)).then(function () { return api('interrupteur', { actif: remettre }); }).then(function () {
        // remis : l'écran déjà ouvert doit disparaître, l'empreinte revient
        if (remettre) { window.location.reload(); } else { barre(); }
      }).catch(function (e) { window.alert(mauvais(e)); });
    };
  }

  var appChargee = false;
  function ouvrirApp() {
    barre();
    if (appChargee) { return; }
    appChargee = true;
    root.innerHTML = '<div class="sco-attente"></div>';
    var s = document.createElement('script');
    s.src = box.dataset.app; s.defer = true;
    document.body.appendChild(s);
  }

  /* l'écran est ouvert et le jeton expire (7 jours) : scripts_app.js
     appelle ceci sur une réponse « verrou », puis rejoue sa demande. Une seule
     fenêtre à la fois, même si dix demandes tombent ensemble. */
  var enCours = null;
  window.__scoDeverrouiller = function () {
    if (enCours) { return enCours; }
    enCours = new Promise(function (oui, non) {
      var f = document.createElement('dialog');
      f.className = 'sco-f';
      f.innerHTML = '<div class="sco-verrou"><div class="sco-verrou-ic" aria-hidden="true">' + EMPREINTE + '</div><h2>' + h(T.ouvrir) + '</h2><p>' + h(T.expire) + '</p>' +
        '<button class="bt p" data-cle-go>' + h(T.ouvrir) + '</button><p class="mot" role="status"></p></div>';
      root.appendChild(f);
      var b = f.querySelector('[data-cle-go]'), m = f.querySelector('.mot'), fini = false;
      b.onclick = function () {
        b.disabled = true; m.textContent = T.attente; m.className = 'mot';
        ouvrir().then(function () { fini = true; f.close(); oui(); }, function (e) { b.disabled = false; m.textContent = mauvais(e); m.className = 'mot mal'; });
      };
      f.addEventListener('close', function () { f.remove(); enCours = null; if (!fini) { non(new Error(T.annule)); } });
      f.showModal();
    });
    return enCours;
  };

  /* --- au chargement */
  if (!E.actif || E.ouvert) { ouvrirApp(); return; }
  barre();
  if (!E.proprio) { carte(T.ferme, T.fermeTexte); return; }
  if (!pret()) { carte(T.ferme, T.pasWebauthn); return; }
  if (!E.cles) {
    var b = carte(T.creerTitre, T.creerTexte, T.creer, T.icloud, enregistrer);
    if (window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable) {
      window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().then(function (oui) {
        if (!oui && b) { b.disabled = true; root.querySelector('.sco-verrou .mot').textContent = T.pasTouch; root.querySelector('.sco-verrou .mot').className = 'mot mal'; }
      }, function () {});
    }
    return;
  }
  var go = carte(T.ouvrir, T.ouvrirTexte, T.ouvrir, '', function () { return ouvrir(); });
  // Chrome ouvre Touch ID sans clic ; Safari veut un geste : il refuse, le
  // bouton reste là, sans message d'erreur pour un refus qu'il n'a pas fait.
  // Bouton éteint pendant l'essai : deux fenêtres Touch ID à la fois, le
  // navigateur annule les deux.
  go.disabled = true;
  ouvrir().then(function () { ouvrirApp(); }, function () { go.disabled = false; });
})();
