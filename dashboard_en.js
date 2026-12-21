/* Le dashboard EN ANGLAIS, cote page. Proprietaire, 21/12/2026 : « le site
 * est en anglais, pas de francais ».
 *
 * POURQUOI ICI et pas seulement dans i18n_en.py : _traduire_html (web_upload.py)
 * ne traduit que le HTML rendu par le serveur. Tout ce que le JS ecrit ensuite
 * restait en francais : le titre et le sous-titre de chaque onglet (poses par
 * showTab depuis l'attribut onclick, que le serveur ne touche pas), les listes
 * chargees apres coup, les messages des boutons. Ce script traduit ce que la
 * page AFFICHE, quel que soit celui qui l'a ecrit, et retraduit a chaque
 * changement.
 *
 * UNE SEULE TABLE : les paires sont celles de i18n_en.py (injectees par le
 * serveur dans window.__I18N_EN), plus les motifs ci-dessous pour les textes
 * qui portent un nombre. Deux tables auraient donne deux traductions.
 *
 * Regles : seulement si la langue est l'anglais (cookie va_lang, anglais par
 * defaut, comme le serveur) ; un texte inconnu reste tel quel ; un texte n'est
 * traduit que s'il est connu EN ENTIER ou par un motif ancre, jamais un mot au
 * milieu d'une phrase (les noms des models et des VA ne bougent pas) ; jamais
 * dans un champ de saisie. Revenus chatteurs (revenus_en.js) et le stock
 * Telegram ont leur propre traduction : on n'y entre pas.
 */
(function () {
  var lang = 'en';
  try { lang = (document.cookie.match(/(?:^|;\s*)va_lang=(fr|en)/) || [])[1] || 'en'; } catch (e) {}
  if (lang !== 'en') return;

  var EXACT = window.__I18N_EN || {};
  var HAS = Object.prototype.hasOwnProperty;

  // Textes qui portent un nombre, un nom ou une date : MOTIFS_JS de
  // i18n_en.py, ancres. Un motif illisible est ignore, il ne casse pas les
  // autres.
  var MOTIFS = [], sources = [];
  (window.__I18N_EN_MOTIFS || []).forEach(function (m) {
    try { MOTIFS.push([new RegExp(m[0]), m[1]]); sources.push('(?:' + m[0] + ')'); } catch (e) {}
  });
  // Plus de 500 motifs : les essayer un par un sur chaque noeud de texte
  // d'une page de milliers de vignettes coutait cher. Une seule expression
  // qui les reunit dit d'abord SI l'un d'eux colle ; on ne cherche lequel
  // qu'ensuite. Sans elle (expression refusee), la boucle seule.
  var GARDE = null;
  try { GARDE = new RegExp(sources.join('|')); } catch (e) {}

  // Remplacement par fonction : un « $ » dans la traduction (« To pay ($) »,
  // un montant) ne doit pas etre lu comme une reference de groupe.
  function poser(s, t, par) { return s.replace(t, function () { return par; }); }

  function traduire(s) {
    var t = s.trim();
    if (!t || t.length < 2) return null;
    if (HAS.call(EXACT, t)) return poser(s, t, EXACT[t]);
    // Espaces multiples (HTML indente) : « Tous  les reels » -> la cle connue
    var u = t.replace(/\s+/g, ' ');
    if (u !== t && HAS.call(EXACT, u)) return EXACT[u];
    var v = motif(u);
    if (v === null) v = morceaux(u, 0);
    if (v === null) v = dansLeTexte(u);
    return v === null ? null : poser(s, t, v);
  }

  // Les listes d'alertes SFS : « — @julierdt (31/12 programmé, 21/01) · @x
  // (…) ». Le nombre de dates varie : aucun motif ancre ne les couvre. Le
  // mot est remplace a l'interieur, mais SEULEMENT dans un texte qui n'est
  // fait que de ces listes (pseudos et dates) — jamais dans une phrase.
  var DANS = [
    [/^(— )?@\S+ \([\d/, a-zé]*\)( · @\S+ \([\d/, a-zé]*\))*$/, [[/ programmé/g, ' scheduled']]]
  ];
  function dansLeTexte(u) {
    for (var i = 0; i < DANS.length; i++) {
      if (!DANS[i][0].test(u)) continue;
      var x = u;
      DANS[i][1].forEach(function (r) { x = x.replace(r[0], r[1]); });
      return x !== u ? x : null;
    }
    return null;
  }

  function motif(u) {
    if (HAS.call(EXACT, u)) return EXACT[u];
    if (u.length > 1500 || (GARDE && !GARDE.test(u))) return null;
    for (var i = 0; i < MOTIFS.length; i++) {
      if (MOTIFS[i][0].test(u)) return u.replace(MOTIFS[i][0], MOTIFS[i][1]);
    }
    return null;
  }

  // Les diagnostics (analyse des bangers, infobulles des vignettes) sont des
  // morceaux recolles : « · 12 412 vues · indéterminé · identité inconnue »,
  // « brute introuvable (...); 2 vidéo(s) du vault illisibles ». Aucun texte
  // entier n'y est connu ; chaque morceau, si. Un morceau inconnu (un nom, un
  // fichier) reste tel quel.
  var SEPARATEURS = ['; ', ' · '];
  function morceaux(u, niveau) {
    if (niveau >= SEPARATEURS.length || u.length > 4000) return null;
    var sep = SEPARATEURS[niveau];
    if (u.indexOf(sep) === -1) return morceaux(u, niveau + 1);
    var bouts = u.split(sep), change = false;
    for (var i = 0; i < bouts.length; i++) {
      var b = bouts[i].trim();
      if (!b) continue;
      var x = motif(b);
      if (x === null) x = morceaux(b, niveau + 1);
      if (x !== null && x !== b) { bouts[i] = bouts[i].replace(b, function () { return x; }); change = true; }
    }
    return change ? bouts.join(sep) : null;
  }

  function horsChamp(e) {
    // On ne traduit jamais ce que l'utilisateur ecrit, ni les pages qui ont
    // deja leur propre traduction.
    return !!(e.closest && e.closest('#form-revenus, #form-telegramvault, [contenteditable=""], [contenteditable="true"], [data-no-en]'));
  }

  // Un meme mot, deux sens : « Brut » est la video brute (« Raw ») partout,
  // sauf sur la bascule Net / Brut du Dashboard, ou c'est le montant brut.
  // fxApplyCur reecrit ce bouton a chaque clic ; il est refait par un patch
  // du serveur, d'ou la correction ici, par l'identifiant.
  var PAR_ID = {'fx-mode-toggle': {'Brut': 'Gross'}, 'fx-mode-lbl': {'brut': 'gross'}};

  var ATTRS = ['title', 'placeholder', 'aria-label'];
  function noeud(n) {
    if (n.nodeType === 3) {
      var p = n.parentNode;
      if (!p || p.nodeName === 'SCRIPT' || p.nodeName === 'STYLE' || p.nodeName === 'TEXTAREA') return;
      var propre = p.id && PAR_ID[p.id], brut = n.nodeValue.trim();
      if (propre && HAS.call(propre, brut)) { n.nodeValue = propre[brut]; return; }
      var v = traduire(n.nodeValue);
      if (v !== null && v !== n.nodeValue && !horsChamp(p)) n.nodeValue = v;
      return;
    }
    if (n.nodeType !== 1) return;
    var nom = n.nodeName;
    if (nom === 'SCRIPT' || nom === 'STYLE' || nom === 'TEXTAREA' || nom === 'IFRAME' || nom === 'svg') return;
    if (n.id === 'form-revenus' || n.id === 'form-telegramvault' || n.isContentEditable) return;
    for (var a = 0; a < ATTRS.length; a++) {
      var x = n.getAttribute(ATTRS[a]);
      if (x) { var y = traduire(x); if (y !== null && y !== x) n.setAttribute(ATTRS[a], y); }
    }
    if (nom === 'INPUT' && (n.type === 'button' || n.type === 'submit') && n.value) {
      var z = traduire(n.value); if (z !== null && z !== n.value) n.value = z;
    }
    for (var c = n.firstChild; c; c = c.nextSibling) noeud(c);
  }

  window.dashTraduireEn = traduire;          // pour les tests
  noeud(document.body);
  if (!window.MutationObserver) return;
  new MutationObserver(function (lot) {
    for (var i = 0; i < lot.length; i++) {
      var m = lot[i];
      if (m.type === 'characterData' || m.type === 'attributes') {
        var e = m.target.nodeType === 1 ? m.target : m.target.parentNode;
        if (e && !horsChamp(e)) noeud(m.target);
        continue;
      }
      for (var j = 0; j < m.addedNodes.length; j++) {
        var a = m.addedNodes[j];
        var pe = a.nodeType === 1 ? a : a.parentNode;
        if (pe && !horsChamp(pe)) noeud(a);
      }
    }
  }).observe(document.body, {childList: true, subtree: true, characterData: true,
                             attributes: true, attributeFilter: ATTRS});
})();
