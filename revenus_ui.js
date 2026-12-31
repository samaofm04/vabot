/* UI only: keep existing totals, payment handlers and stored crypto files.

   La liste des chatteurs est dessinee ICI, a partir du tableau que le serveur
   rend (ses cases de commission, de paie et de crypto sont DEPLACEES, jamais
   refaites : leurs formulaires et leurs routes restent ceux d'origine).
   Look des pages TRUST : rang, photo Discord, nom, puis les chiffres a droite
   avec un petit % de hausse ou de baisse par rapport a la periode d'avant. */
(function () {
  'use strict';
  var host = document.getElementById('mp-tab-chatters');
  if (!host) return;
  var table = host.querySelector('table.mypuls-table');
  if (!table || table.dataset.revenueUi) return;
  var section = host.closest('.mypuls-section');
  if (section) section.classList.add('mp-revenue-section');
  var payoutSummary = host.firstElementChild;
  if (payoutSummary && payoutSummary !== table) payoutSummary.classList.add('mp-revenue-payout');
  table.dataset.revenueUi = '1';
  table.classList.add('mp-revenue-table', 'mp-trust');
  var entries = [], openEntry = null;
  // Returning to "Tous" must restore the server's performance figures,
  // including chatters outside the visible top 30 and per-chatter rounding.
  // Commission edits submit the existing form and reload this baseline.
  var initialStats = Array.from((section || host).querySelectorAll('[data-mp-stat]')).map(function (node) {
    return {node:node, children:Array.from(node.childNodes).map(function (child) { return child.cloneNode(true); })};
  });
  var avatarMap = window.__mpCreatorAvatars || {};
  function chatterLabel(name) {
    var raw = String(name || ''), saved = (window.__mpChatterNames || {})[raw.trim().toLowerCase()];
    return saved && saved.indexOf('@') < 0 ? saved : raw.indexOf('@') >= 0 ? raw.split('@')[0] : raw;
  }
  var normalize = function (value) { return String(value || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase(); };
  var cle = function (value) { return String(value || '').trim().toLowerCase(); };
  var avatars = {};
  Object.keys(avatarMap).forEach(function (name) { avatars[normalize(name)] = avatarMap[name]; });
  var segments = {}, segmentButtons = [], transactionLimit = 50;
  Object.keys(window.__mpCreatorSegments || {}).forEach(function (name) {
    segments[normalize(name)] = window.__mpCreatorSegments[name];
  });
  var groups = [['all','Toutes',''], ['mym','MYM','M'], ['of_us','OF US','OF'], ['of_fr','OF FR','OF']];
  var segment = new URLSearchParams(location.search).get('mp_group') || 'mym';
  if (!groups.some(function (g) { return g[0] === segment; })) segment = 'mym';
  window.mpRevenueInSegment = function (name) { return segment === 'all' || segments[normalize(name)] === segment; };
  var groupBar = el('div', 'mp-revenue-segments');
  groupBar.setAttribute('role', 'group'); groupBar.setAttribute('aria-label', 'Plateforme des revenus');
  groups.forEach(function (g) {
    var button = el('button', 'mp-revenue-segment'); button.type = 'button'; button.dataset.segment = g[0];
    if (g[2]) { var icon = el('span', 'mp-revenue-platform-icon ' + (g[0] === 'mym' ? 'mp-platform-mym' : 'mp-platform-of'), g[2]); icon.setAttribute('aria-hidden','true'); button.appendChild(icon); }
    button.appendChild(el('span', '', g[1]));
    button.onclick = function () { segment = g[0]; transactionLimit = 50; applySegment(true); };
    groupBar.appendChild(button); segmentButtons.push(button);
  });
  var period = section && section.querySelector('.mypuls-period');
  if (period) period.before(groupBar);

  function applySegment(updateUrl) {
    var names = new Set(Object.keys(avatarMap).concat((window.__mpTransactions || []).map(function (t) { return t.c; })));
    window.__mpExcluded = new Set(Array.from(names).filter(function (name) { return !window.mpRevenueInSegment(name); }));
    segmentButtons.forEach(function (button) { button.setAttribute('aria-pressed', String(button.dataset.segment === segment)); });
    groupBar.dataset.activeSegment = segment;
    if (period) {
      period.querySelectorAll('a.mypuls-period-btn').forEach(function (a) { var u = new URL(a.href); u.searchParams.set('mp_group', segment); a.href = u.href; });
      var form = period.querySelector('form');
      if (form) { var input = form.querySelector('input[name=mp_group]'); if (!input) { input = document.createElement('input'); input.type = 'hidden'; input.name = 'mp_group'; form.appendChild(input); } input.value = segment; }
    }
    if (updateUrl && new URLSearchParams(location.search).get('tab') === 'revenus') {
      var url = new URL(location.href); url.searchParams.set('mp_group', segment); history.replaceState(null, '', url.href);
    }
    if (typeof window.mpUpdateVisualState === 'function') window.mpUpdateVisualState();
    if (typeof window.mpRecompute === 'function') window.mpRecompute();
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function avatar(name) {
    var box = el('span', 'mp-revenue-avatar');
    box.setAttribute('aria-label', name || 'Modèle');
    box.setAttribute('role', 'img');
    var initials = String(name || '?').slice(0, 2).toUpperCase();
    box.textContent = initials;
    var src = avatars[normalize(name)];
    if (src) {
      var img = document.createElement('img');
      img.src = src; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
      img.onerror = function () { box.textContent = initials; };
      box.replaceChildren(img);
    }
    return box;
  }

  /* ---------- Net / Brut et $ / € : le reglage du tableau de bord ----------
     MyPuls rend le MYM en euros NETS et l'OnlyFans en dollars BRUTS. Avant,
     la page les affichait tels quels : un chatteur OnlyFans paraissait 25 %
     devant un chatteur MYM a vente egale. Ici chaque vente est ramenee a la
     base choisie (les memes frais que le tableau de bord), puis a la devise.
     LA PAIE N'EST PAS TOUCHEE : « A payer » garde son propre calcul. */
  var FRAIS = window.__mpFrais || {of:0.20, mym:0.26};
  function lire(nom) { try { return localStorage.getItem(nom); } catch (_e) { return null; } }
  /* LA PAGE S'OUVRE EN NET (demande du 16/12/2026). « Brut » etait garde pour
     toujours dans le navigateur, avec le reglage du tableau de bord : un clic
     oublie, et des semaines plus tard phanuel affichait 1 315,63 $ la ou MyPuls
     dit 907,08 EUR net — pris pour une erreur de compte. Ici « Brut » est un
     coup d'oeil : il tient le temps de l'onglet (changer de periode recharge
     la page, il doit survivre a ca), jamais d'une visite a l'autre. Le
     reglage du tableau de bord (vabot_dash_mode) n'est ni lu ni change. */
  var CLE_BRUT = 'mpRevenusBrut';
  function enBrut() { try { return sessionStorage.getItem(CLE_BRUT) === '1'; } catch (_e) { return false; } }
  /* UNE SEULE DEVISE A LA FOIS (demande du 21/12/2026). Le 16/12 la page
     s'etait mise « comme MyPuls » : MYM en euros, OnlyFans en dollars, et
     des sommes ecrites « 16 916,81 € + 48 176,23 $ ». Le proprietaire ne
     s'y retrouvait pas : « soit euro soit dollar, je veux pas les deux ».
     Deux affichages, au clic : USD (par defaut) puis EUR. Un ancien choix
     « € + $ » garde dans le navigateur retombe en dollars.
     Le choix est propre a cette page (mpRevenusDevise) : celui du tableau de
     bord (vabot_dash_cur) n'est ni lu ni change. Les tris, les petits % et
     le graphique restent calcules en dollars : il faut une seule echelle. */
  var CLE_DEVISE = 'mpRevenusDevise';
  function devise() { return lire(CLE_DEVISE) === 'EUR' ? 'EUR' : 'USD'; }
  function enEuros() { return devise() === 'EUR'; }
  // MyPuls arrondit le net de CHAQUE vente OnlyFans au centime. Retirer 20 %
  // sur le total donnait 10 489,77 $ la ou il affiche 10 489,75 $.
  function centimes(x) { return Math.round((x + Number.EPSILON) * 100) / 100; }
  function taux() { return window.__mpEurToUsd || 1; }
  // Un montant dans la devise de la vente -> dollars, dans la base choisie.
  function base(montant, usd) {
    var a = Number(montant || 0);
    if (usd) return enBrut() ? a : centimes(a * (1 - FRAIS.of));
    return enBrut() ? a * taux() / (1 - FRAIS.mym) : a * taux();
  }
  function affiche(dollars) { return enEuros() ? dollars / taux() : dollars; }
  function ecrire(valeur, decimales) {
    var d = decimales === undefined ? 2 : decimales;
    return enEuros()
      ? valeur.toLocaleString('fr-FR', {minimumFractionDigits:d, maximumFractionDigits:d}) + ' €'
      : '$' + valeur.toLocaleString('en-US', {minimumFractionDigits:d, maximumFractionDigits:d});
  }
  function argent(dollars, decimales) { return ecrire(affiche(dollars), decimales); }
  // Un champ d'une somme de sommer() (v, p, t, pu, od), dans l'affichage choisi.
  function argentDe(somme, champ) { return argent(somme[champ]); }
  // Une vente seule.
  function argentVente(t) { return argent(base(t.a, !!t.u)); }
  // Pour le graphique « Revenus par modèle » (revenus_chart.js) : memes regles.
  window.mpRevenueBase = function (montant, usd) { return affiche(base(montant, usd)); };
  window.mpRevenueFormat = function (valeur) { return ecrire(Number(valeur || 0)); };
  function peindreBoutons() {
    document.querySelectorAll('.mp-fx-cur').forEach(function (b) {
      b.textContent = enEuros() ? '€ EUR' : '$ USD';
      b.title = enEuros() ? 'Tout en euros. Un clic : tout en dollars.' : 'Tout en dollars. Un clic : tout en euros.';
    });
    document.querySelectorAll('.mp-fx-mode').forEach(function (b) {
      b.textContent = enBrut() ? 'Brut' : 'Net'; b.dataset.brut = enBrut() ? '1' : '0';
    });
    var explication = enBrut()
      ? 'Brut : ce que le fan a payé. OnlyFans : lu chez MyPuls. MYM : calculé (MyPuls ne donne que le net).'
      : 'Net : ce que la créatrice reçoit, frais de la plateforme retirés.';
    (section || host).querySelectorAll('.mypuls-stat[title], .mp-apercu-base').forEach(function (s) { s.title = explication; });
  }
  window.mpFxToggle = function (quoi) {
    try {
      if (quoi === 'cur') {
        if (enEuros()) localStorage.removeItem(CLE_DEVISE);
        else localStorage.setItem(CLE_DEVISE, 'EUR');
      }
      else if (enBrut()) sessionStorage.removeItem(CLE_BRUT);
      else sessionStorage.setItem(CLE_BRUT, '1');
    } catch (_e) {}
    // Le tableau de bord vit dans la meme page : il suit tout de suite.
    if (typeof window.fxApplyCur === 'function') { try { window.fxApplyCur(); } catch (_e2) {} }
    window.mpApplyMode();
  };
  window.mpApplyMode = function () {
    peindreBoutons();
    if (typeof window.mpRecompute === 'function') window.mpRecompute();
  };
  // Un clic sur les boutons du tableau de bord : on repeint, sans rien y lire.
  document.addEventListener('click', function (event) {
    if (event.target && event.target.closest && event.target.closest('#fx-cur-toggle,#fx-mode-toggle')) setTimeout(window.mpApplyMode, 0);
  });

  /* ---------- Chatteurs coches / decoches ----------
     Demande du proprietaire (16/12/2026) : la paie d'un manager se calcule
     sur les ventes faites a son horaire, mais parfois sur celles de SON
     equipe. Comme on coche et decoche deja les creatrices, on coche et
     decoche les chatteurs : « Ventes des chatteurs », la ligne Total, les
     transactions et le graphique ne comptent que les chatteurs coches.
     La ligne d'un chatteur decoche reste la, grisee, avec SES chiffres :
     on voit ce qu'on ecarte, et on la recoche d'un clic.
     Garde dans sessionStorage : changer de periode recharge la page, et
     recocher une equipe a chaque quinzaine serait penible. Un bandeau le
     DIT tant qu'un chatteur est decoche — un total reduit sans explication
     ferait sous-payer quelqu'un. */
  // RETIRE le 21/12/2026, a la demande du proprietaire : les cases et les
  // boutons d'equipe (filtre TEAM) cachaient des chatteurs —
  // Itokiana Mickael restait introuvable, 70 chatteurs sur 73 decoches.
  // L'ensemble reste VIDE : tout le monde compte, toujours. Les anciennes
  // cases gardees dans le navigateur sont effacees, sinon elles
  // continueraient de reduire les totaux sans aucun bouton pour les rendre.
  var off = new Set();
  try { sessionStorage.removeItem('mpChattersOff'); } catch (_e) {}
  window.__mpChatterOff = off;
  function garderOff() { try { sessionStorage.setItem('mpChattersOff', JSON.stringify(Array.from(off))); } catch (_e) {} }
  // Tous les chatteurs de la periode : ceux des lignes ET ceux du journal.
  function tousLesChatteurs() {
    var noms = new Set(entries.map(function (e) { return e.name; }));
    (window.__mpTransactions || []).forEach(function (t) { if (t.h) noms.add(t.h); });
    return noms;
  }
  function cocher(liste) {             // liste : les noms a compter ; null = tout le monde
    off.clear();
    if (liste) { var garde = new Set(liste); tousLesChatteurs().forEach(function (n) { if (!garde.has(n)) off.add(n); }); }
    garderOff();
    if (typeof window.mpRecompute === 'function') window.mpRecompute();
  }
  // Pendant un recalcul sous cases decochees, window.__mpTransactions est
  // la liste reduite (voir mpRecompute plus bas) : la liste entiere est ici.
  var ventesToutes = null;

  /* ---------- Les ventes, filtrees comme le reste de la page ---------- */
  // sh : [debut, fin] pour un shift, ou [[debut, fin], ...] pour plusieurs
  // (les managers en tiennent deux).
  function dansLeShift(heure, sh) {
    if (typeof sh[0] !== 'number') return sh.some(function (un) { return dansLeShift(heure, un); });
    return heure >= 0 && (sh[0] <= sh[1] ? heure >= sh[0] && heure < sh[1] : heure >= sh[0] || heure < sh[1]);
  }
  function transactions(name) {
    var excluded = window.__mpExcluded || new Set(), sh = window.__mpShift;
    return (ventesToutes || window.__mpTransactions || []).filter(function (t) {
      if ((name !== null && t.h !== name) || excluded.has(t.c)) return false;
      if (name === null && off.has(t.h)) return false;       // un total ne compte que les chatteurs coches
      if (!sh) return true;
      return dansLeShift(typeof t.t === 'number' ? t.t : -1, sh);
    });
  }
  function dateLabel(value) {
    var s = String(value || '');
    if (!s) return 'Date non indiquée';
    if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s)) {
      if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(s)) {
        var date = new Date(s);
        if (!isNaN(date.getTime())) return new Intl.DateTimeFormat('fr-FR', {timeZone:'Europe/Paris', day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit', hourCycle:'h23'}).format(date);
      } else {
        return s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(0, 4) + ' ' + s.slice(11, 16);
      }
    }
    return s;
  }
  function timestamp(t) {
    var s = dateLabel(t.d), m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?/);
    if (m) return Date.UTC(+m[3], +m[2] - 1, +m[1], +(m[4] || 0), +(m[5] || 0));
    return /^\d{4}-\d{2}-\d{2}/.test(s) ? (Date.parse(s) || 0) : 0;
  }
  function currency(t) { return /USD|\$/.test(String(t.currency || '')) || t.u ? 'USD' : 'EUR'; }
  function money(value, code) { return new Intl.NumberFormat('fr-FR', {style:'currency', currency:code || 'EUR'}).format(value); }
  function nameCell(name, subtitle) {
    var cell = el('td'), person = el('div', 'mp-revenue-sale-person'), label = el('span');
    person.appendChild(avatar(name));
    label.appendChild(el('span', 'mp-revenue-sale-label', name || 'Modèle non indiqué'));
    if (subtitle) label.appendChild(el('span', 'mp-revenue-sale-type', subtitle));
    person.appendChild(label); cell.appendChild(person); return cell;
  }

  /* ---------- Les chiffres d'une ligne ---------- */
  // v ventes, p ventes PPV, t tips (dollars, base choisie) ; np PPV debloques.
  function sommer(txs) {
    // pu / od : media push et media a la demande (cases du bloc du haut).
    var s = {v:0, p:0, t:0, np:0, pu:0, od:0, n:txs.length};
    txs.forEach(function (x) {
      var b = base(x.a, !!x.u); s.v += b;
      if (x.k === 'p') { s.p += b; s.np++; } else if (x.k === 't') { s.t += b; }
      else if (x.k === 'u') { s.pu += b; } else if (x.k === 'd') { s.od += b; }
    });
    return s;
  }
  // Le complement (periode d'avant, messages, presence) arrive apres la page.
  var complement = null, complementErreur = '';
  // Les posts (case « Posts » du bloc du haut) : lus a part, apres la page.
  // {segment: [net, brut]} en dollars, le meme chiffre que le Dashboard.
  var posts = null, postsLus = false, postsErreur = '', postsPartiel = false;
  // Les rangs des shifts choisis dans la periode d'avant : [] sans filtre,
  // null si l'un d'eux y est inconnu (pas de comparaison).
  function shiftsChoisis() {
    var sh = window.__mpShift;
    if (!sh || !complement || !complement.creneaux) return [];
    var rangs = [];
    (typeof sh[0] === 'number' ? [sh] : sh).forEach(function (un) {
      for (var i = 0; i < complement.creneaux.length; i++) if (complement.creneaux[i][0] === un[0] && complement.creneaux[i][1] === un[1]) { rangs.push(i); return; }
      rangs.push(-2);
    });
    return rangs.indexOf(-2) >= 0 ? null : rangs;
  }
  // Ventes de la periode d'avant, sous les MEMES filtres. name null = tout le monde.
  function sommerAvant(name) {
    if (!complement || !complement.ventes_avant) return null;
    var excluded = window.__mpExcluded || new Set(), rangs = shiftsChoisis(), qui = name === null ? null : cle(name);
    if (rangs === null) return null;
    var s = {v:0, p:0, t:0, np:0, connu:false};
    var offCles = new Set(Array.from(off).map(cle));
    complement.ventes_avant.forEach(function (l) {
      if (qui !== null && l[0] !== qui) return;
      if (qui === null && offCles.has(l[0])) return;
      s.connu = true;
      if (excluded.has(l[1]) || (window.__mpShift && rangs.indexOf(l[2]) < 0)) return;
      s.v += base(l[4], !!l[3]); s.p += base(l[5], !!l[3]); s.t += base(l[6], !!l[3]); s.np += l[7];
    });
    return s;
  }
  // Messages et PPV envoyes. MyPuls ne les decoupe pas par heure : sous un
  // shift, on ne les affiche pas plutot que de montrer ceux de la journee.
  function sommerMessages(lignes, name) {
    if (!lignes || window.__mpShift) return null;
    var excluded = window.__mpExcluded || new Set(), qui = name === null ? null : cle(name), s = {m:0, e:0, connu:false};
    lignes.forEach(function (l) {
      if (qui !== null && l[0] !== qui) return;
      s.connu = true;
      if (l[1] !== '*' && excluded.has(l[1])) return;
      s.m += l[2]; s.e += l[3];
    });
    return s;
  }
  // Les models lues chez Infloww : messages et PPV envoyes PAR MODEL (Infloww
  // refuse le detail par chatteur). Ils n'entrent que dans la ligne Total et
  // l'« Unlock ratio » : sans eux, les PPV debloques d'Emy, Khloe… etaient
  // divises par les seuls PPV envoyes chez MyPuls.
  function sommerModels(lignes) {
    if (!lignes || window.__mpShift) return null;
    var excluded = window.__mpExcluded || new Set(), s = {m:0, e:0, connu:false};
    lignes.forEach(function (l) {
      if (excluded.has(l[0])) return;
      s.connu = true; s.m += l[1]; s.e += l[2];
    });
    return s.connu ? s : null;
  }
  // Les models dont on connait les PPV ENVOYES (messages MyPuls de son compte,
  // ou Infloww). null = toutes (messages MyPuls « tous comptes »). Le taux de
  // deblocage ne compte QUE leurs PPV debloques : sinon une model vendue sans
  // messages connus (Lia, 21/12/2026) faisait monter le taux a 109 %.
  function modelsAvecEnvois() {
    if (!complement || !complement.messages) return new Set();
    var noms = new Set();
    complement.messages.forEach(function (l) { noms.add(l[1]); });
    if (noms.has('*')) return null;
    (complement.messages_models || []).forEach(function (l) { noms.add(l[0]); });
    return noms;
  }
  /* LES PPV DEBLOQUES PAR UN CHATTEUR (21/12/2026). « 95,1 % — 369 sur
     388 PPV » : « litteralement impossible ». Les PPV envoyes sont ceux des
     conversations (134 en six jours pour Emy, pas des messages de masse),
     mais les debloques comptaient TOUT achat de PPV, y compris ceux des
     messages de masse et des automatismes, que personne n'a signes :
     LexieW 70 debloques pour 72 envoyes, dont 42 sans chatteur. Le taux ne
     compte donc que les PPV debloques par un chatteur (meme regle que la
     ligne « non attribue »). Lia : MyPuls ne rattache aucune de ses ventes a
     un chatteur, ses debloques par chatteur viennent d'Infloww
     (debloques_models), qui sait qui a vendu.
     Rend {np, sans} — sans : les debloques laisses hors du taux — ou null
     (envois « tous comptes » : on ne sait pas a qui les rapporter). */
  function sansChatteur(t) { return !!((window.__mpCryptoData || {})[t.h] || {}).non_attribue; }
  function debloquesConnus() {
    var connus = modelsAvecEnvois();
    if (connus === null) return null;
    var excluded = window.__mpExcluded || new Set(), parInfloww = {};
    ((complement && complement.debloques_models) || []).forEach(function (l) { parInfloww[l[0]] = l[1]; });
    var r = {np:0, sans:0};
    transactions(null).forEach(function (t) {
      if (t.k !== 'p') return;
      if (!connus.has(t.c) || sansChatteur(t) || parInfloww.hasOwnProperty(t.c)) r.sans++;
      else r.np++;
    });
    // Lu chez Infloww par model : sans detail par chatteur, il ne suit pas
    // les chatteurs decoches.
    Object.keys(parInfloww).forEach(function (nom) {
      if (!excluded.has(nom) && connus.has(nom)) { r.np += parInfloww[nom]; r.sans -= parInfloww[nom]; }
    });
    if (r.sans < 0) r.sans = 0;
    return r;
  }
  function modelsInfloww() {
    var noms = new Set();
    [complement && complement.messages_models, complement && complement.messages_models_avant].forEach(function (l) {
      (l || []).forEach(function (x) { noms.add(x[0]); });
    });
    return noms;
  }
  // Le petit % : hausse ou baisse par rapport a la periode d'avant.
  function evolution(maintenant, avant, nouveau) {
    var span = el('span', 'mp-ev');
    if (!complement) { span.textContent = complementErreur ? '—' : '…'; span.classList.add('mp-ev-plat'); return span; }
    if (avant === null || avant === undefined) { span.textContent = '—'; span.classList.add('mp-ev-plat'); return span; }
    if (nouveau) { span.textContent = 'nouveau'; span.classList.add('mp-ev-neuf'); return span; }
    if (!avant) {
      span.textContent = maintenant ? '0 avant' : '—';
      span.classList.add(maintenant ? 'mp-ev-neuf' : 'mp-ev-plat'); return span;
    }
    var e = 100 * (maintenant - avant) / avant;
    if (Math.abs(e) < 0.5) { span.textContent = '0 %'; span.classList.add('mp-ev-plat'); return span; }
    span.textContent = (e > 0 ? '+' : '−') + Math.abs(e).toFixed(0) + ' %';
    span.classList.add(e > 0 ? 'mp-ev-haut' : 'mp-ev-bas');
    return span;
  }
  function poser(cell, texte, maintenant, avant, nouveau) {
    cell.textContent = texte;
    if (arguments.length > 2) cell.appendChild(evolution(maintenant, avant, nouveau));
  }
  function nombre(n) { return Number(n || 0).toLocaleString('fr-FR'); }
  function pourcent(haut, bas, decimales) { return bas ? (100 * haut / bas).toFixed(decimales) + ' %' : '—'; }

  function updateAvatars(entry, txs) {
    var names = Array.from(new Set(txs.map(function (t) { return t.c; }).filter(Boolean)));
    entry.models.replaceChildren();
    names.slice(0, 4).forEach(function (name) { entry.models.appendChild(avatar(name)); });
    if (names.length > 4) entry.models.appendChild(el('span', 'mp-revenue-more', '+' + (names.length - 4)));
    if (!names.length) entry.models.appendChild(el('span', 'mp-revenue-more', '—'));
  }
  function closeEntry(entry) {
    entry.detail.hidden = true;
    entry.row.classList.remove('mp-row-open');
    entry.button.setAttribute('aria-expanded', 'false');
    if (entry.edit) entry.edit.style.display = 'none';
    if (openEntry === entry) openEntry = null;
  }
  function ouvrir(entry) {
    if (openEntry === entry) return;
    if (openEntry) closeEntry(openEntry);
    openEntry = entry; entry.detail.hidden = false; entry.row.classList.add('mp-row-open');
    entry.button.setAttribute('aria-expanded', 'true'); renderDetail(entry);
  }
  function renderDetail(entry) {
    var txs = transactions(entry.name).slice().sort(function (a, b) { return timestamp(b) - timestamp(a); });
    var names = Array.from(new Set(txs.map(function (t) { return t.c || ''; })));
    entry.salesTab.textContent = 'Ventes · ' + txs.length;
    entry.modelsTab.textContent = 'Par modèle · ' + names.length;
    entry.salesTab.setAttribute('aria-selected', String(entry.mode === 'sales'));
    entry.modelsTab.setAttribute('aria-selected', String(entry.mode === 'models'));
    entry.panel.setAttribute('aria-labelledby', entry.mode === 'sales' ? entry.salesTab.id : entry.modelsTab.id);
    entry.panel.replaceChildren();
    if (!txs.length) { entry.panel.appendChild(el('p', 'mp-revenue-note', 'Aucune vente disponible dans le journal pour ce filtre.')); return; }
    var ledger = el('table', 'mp-revenue-ledger' + (entry.mode === 'models' ? ' mp-revenue-by-model' : ''));
    ledger.setAttribute('aria-label', entry.mode === 'sales' ? 'Chaque vente de ' + entry.label : 'Ventes par modèle de ' + entry.label);
    var head = ledger.createTHead().insertRow(), body = ledger.createTBody();
    (entry.mode === 'sales' ? ['Model et vente', 'Date / heure de Paris', 'Fan', 'Montant'] : ['Model', 'Ventes', 'Total']).forEach(function (label) { head.appendChild(el('th', '', label)); });
    if (entry.mode === 'sales') {
      txs.slice(0, entry.limit).forEach(function (t) {
        var row = body.insertRow(); row.appendChild(nameCell(t.c, t.y));
        row.appendChild(el('td', '', dateLabel(t.d)));
        row.appendChild(el('td', '', t.f || '—'));
        row.appendChild(el('td', 'mp-revenue-money', argentVente(t)));
      });
    } else {
      names.forEach(function (name) {
        var sales = txs.filter(function (t) { return (t.c || '') === name; }), row = body.insertRow();
        row.appendChild(nameCell(name)); row.appendChild(el('td', '', sales.length));
        row.appendChild(el('td', 'mp-revenue-money', argentDe(sommer(sales), 'v')));
      });
    }
    entry.panel.appendChild(ledger);
    if (entry.mode === 'sales' && txs.length > entry.limit) {
      var more = el('button', 'mp-revenue-load-more', 'Afficher les ' + Math.min(50, txs.length - entry.limit) + ' ventes suivantes (' + entry.limit + ' / ' + txs.length + ')');
      more.type = 'button'; more.onclick = function () { entry.limit += 50; renderDetail(entry); };
      entry.panel.appendChild(more);
    }
    var footer = el('p', 'mp-revenue-note', txs.length + ' ventes dans le journal · ');
    footer.appendChild(el('span', 'mp-revenue-money', argentDe(sommer(txs), 'v') + (enBrut() ? ' brut' : ' net'))); entry.panel.appendChild(footer);
    var observed = txs.reduce(function (sum, t) { return sum + Number(t.a || 0); }, 0);
    var reference = (window.__mpPerfCa || {})[entry.name];
    if (!(window.__mpExcluded && window.__mpExcluded.size) && !window.__mpShift && typeof reference === 'number' && Math.abs(reference - observed) > Math.max(1, reference * .05)) {
      entry.panel.appendChild(el('p', 'mp-revenue-note', 'Le journal disponible ne recoupe pas le CA total. Le CA et le calcul de paie restent ceux du tableau de performance. Le détail affiche les ventes effectivement reçues.'));
    }
  }

  /* ---------- La photo : le Discord relie au chatteur ---------- */
  var discord = window.__mpChatterExtra || {};
  function initiales(label) {
    var mots = String(label || '?').replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/);
    var i = mots.length > 1 ? mots[0][0] + mots[1][0] : String(mots[0] || '?').slice(0, 2);
    return i.toUpperCase();
  }
  function teinte(label) {
    var h = 0, s = String(label || '');
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360;
    return h;
  }
  function peindrePhoto(entry) {
    var d = discord[entry.name] || {}, box = entry.photo, h = teinte(entry.label);
    box.replaceChildren(); box.className = 'mp-t-photo';
    box.style.setProperty('--mp-teinte', h);
    if (d.avatar) {
      var img = document.createElement('img');
      img.src = d.avatar; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
      // Une photo qui ne charge pas retombe sur les initiales, jamais sur un trou.
      img.onerror = function () { box.replaceChildren(); box.classList.add('mp-t-initiales'); box.textContent = initiales(entry.label); box.appendChild(entry.point); };
      box.appendChild(img);
    } else {
      box.classList.add('mp-t-initiales'); box.textContent = initiales(entry.label);
    }
    box.appendChild(entry.point);
    if (entry.discordEtat) {
      entry.discordEtat.className = 'mp-t-discord-etat';
      if (!d.discord) entry.discordEtat.textContent = 'Aucun Discord relié : la ligne garde ses initiales.';
      else if (d.trouve) { entry.discordEtat.textContent = 'Relié à ' + (d.affiche || d.discord) + ' · photo à jour.'; entry.discordEtat.classList.add('mp-t-ok'); }
      else if (!d.verifiable) entry.discordEtat.textContent = d.par_id ? 'Identifiant enregistré : vérification chez Discord en cours.' : '@' + d.discord + ' enregistré. Bot Discord hors ligne : photo non vérifiable pour l’instant.';
      else if (d.par_id) { entry.discordEtat.textContent = 'Aucun compte Discord ne porte l’identifiant ' + d.discord + '. Vérifie les chiffres (clic droit sur son profil › Copier l’identifiant).'; entry.discordEtat.classList.add('mp-t-alerte'); }
      else {
        var ou = d.serveurs && d.serveurs.length ? ' Serveurs fouillés : ' + d.serveurs.join(', ') + '.' : '';
        entry.discordEtat.textContent = 'Aucun membre des serveurs que les bots voient ne porte « ' + d.discord + ' ».' + ou + ' Colle plutôt son identifiant Discord (clic droit sur son profil › Copier l’identifiant) : il marche sans serveur commun.';
        entry.discordEtat.classList.add('mp-t-alerte');
      }
    }
    if (entry.discordInput && document.activeElement !== entry.discordInput) entry.discordInput.value = d.discord || '';
    peindreSousLigne(entry);
  }
  function peindreSousLigne(entry) {
    peindreRond(entry);
    var ligne = entry.sous; ligne.replaceChildren();
    var p = complement && complement.presence ? complement.presence[cle(entry.name)] : null;
    entry.point.hidden = !(p && p[0]);
    if (p && p[0]) ligne.appendChild(el('span', 'mp-t-enligne', 'en ligne'));
    else if (p && p[1]) ligne.appendChild(el('span', '', 'vu le ' + dateLabel(p[1]).replace(/\/\d{4}/, '')));
    var d = discord[entry.name] || {};
    // Pas de Discord : on propose de le relier. Un pseudo enregistre que le
    // bot ne trouve pas se VOIT aussi : sans ca la ligne restait en initiales
    // sans rien dire, et on croyait la photo en panne.
    if (!d.discord || (!d.trouve && d.verifiable)) {
      if (ligne.childNodes.length) ligne.appendChild(document.createTextNode(' · '));
      var plus = el('button', 'mp-t-plus' + (d.discord ? ' mp-t-plus-alerte' : ''), d.discord ? 'Discord introuvable' : '+ Discord'); plus.type = 'button';
      plus.setAttribute('aria-label', (d.discord ? 'Corriger le Discord de ' : 'Relier le Discord de ') + entry.label);
      plus.onclick = function () { ouvrir(entry); if (entry.discordInput) entry.discordInput.focus(); };
      ligne.appendChild(plus);
    }
  }
  // La liste des membres a choisir : lue une seule fois, au premier champ
  // ouvert. Refusee ou vide (bot hors ligne), la saisie reste libre.
  var membresDemandes = false;
  function chargerMembres() {
    if (membresDemandes) return;
    membresDemandes = true;
    fetch('/mypuls/chatters/membres_discord.json', {credentials:'same-origin'})
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        var liste = document.getElementById('mp-discord-membres');
        // `options` est du HTML deja echappe par le serveur (html_escape).
        if (liste && j && j.ok && j.options) liste.innerHTML = j.options;
        if (!j || !j.ok) return;
        // D'ou vient la liste, ou pourquoi elle est vide : dit sous le champ.
        entries.forEach(function (entry) {
          var aide = entry.discordAide;
          if (!aide) return;
          aide.replaceChildren();
          if (j.serveur) { aide.textContent = 'La liste propose les ' + j.nb + ' membres de « ' + j.serveur + ' ». Tu peux aussi coller un identifiant Discord.'; return; }
          aide.appendChild(document.createTextNode('Aucun bot n\u2019est sur ton serveur de chatting : la liste est vide. '));
          if (j.invitation) {
            // Un bot sans programme, invite sans aucune permission : il ne peut
            // rien faire sur le serveur, seulement y etre — assez pour lire ses membres.
            var lien = el('a', 'mp-t-inviter', 'Inviter le bot lecteur sur ce serveur');
            lien.href = j.invitation; lien.target = '_blank'; lien.rel = 'noopener';
            aide.appendChild(lien);
            aide.appendChild(document.createTextNode(' (aucune permission, il ne fait que lire la liste des membres), ou colle l\u2019identifiant Discord du chatteur.'));
          } else {
            aide.appendChild(document.createTextNode('Colle l\u2019identifiant Discord du chatteur (clic droit sur son profil › Copier l\u2019identifiant).'));
          }
        });
      })
      .catch(function () {});
  }
  function relierDiscord(entry) {
    var data = new FormData(); data.set('name', entry.name); data.set('discord', entry.discordInput.value || '');
    entry.discordBouton.disabled = true;
    fetch('/mypuls/chatter/set_discord', {method:'POST', body:data, credentials:'same-origin'})
      .then(function (r) { return r.json().catch(function () { return {ok:false, error:'Réponse illisible (HTTP ' + r.status + ')'}; }); })
      .then(function (j) {
        if (!j.ok) { entry.discordEtat.textContent = '✕ ' + (j.error || 'Enregistrement refusé'); entry.discordEtat.className = 'mp-t-discord-etat mp-t-alerte'; return; }
        if (j.discord) discord[entry.name] = j; else delete discord[entry.name];
        entry.discordInput.value = j.discord || '';     // tel qu'il est garde : sans arobase, en minuscules
        peindrePhoto(entry);
      })
      .catch(function (e) { entry.discordEtat.textContent = '✕ ' + e; entry.discordEtat.className = 'mp-t-discord-etat mp-t-alerte'; })
      .then(function () { entry.discordBouton.disabled = false; });
  }

  /* ---------- La commission : enregistree sans quitter la periode ----------
     Le formulaire d'origine s'envoyait seul au moindre changement et la page
     revenait sur la periode PAR DEFAUT, filtre perdu : on changeait le % d'un
     chatteur de la quinzaine, et on se retrouvait devant les 30 derniers
     jours, avec un « A payer » qui n'etait plus celui qu'on regardait.
     La route reste la meme ; seul le retour change : meme periode, meme filtre. */
  function memeEcran() {
    var bornes = String(window.__mpPeriodId || '').split('_'), u = new URL('/', location.href);
    u.searchParams.set('tab', 'revenus');
    if (bornes.length === 2) { u.searchParams.set('mp_start', bornes[0]); u.searchParams.set('mp_end', bornes[1]); }
    u.searchParams.set('mp_group', segment);
    var raccourci = new URLSearchParams(location.search).get('mp_period');
    if (raccourci) u.searchParams.set('mp_period', raccourci);
    return u.href;
  }
  function brancherCommission(cell) {
    var form = cell.querySelector('form[action*="set_pct"]'), champ = form && form.querySelector('input[name=pct]');
    if (!form || !champ) return;
    form.removeAttribute('onchange'); form.onchange = null;
    var enCours = false;
    function enregistrer() {
      if (enCours) return;
      enCours = true; cell.classList.add('mp-t-envoi');
      fetch(form.action, {method:'POST', body:new FormData(form), credentials:'same-origin'})
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); location.href = memeEcran(); })
        // Si l'envoi discret echoue, on retombe sur l'envoi d'origine : la
        // valeur est enregistree quand meme, au prix du retour par defaut.
        .catch(function () { enCours = false; cell.classList.remove('mp-t-envoi'); form.submit(); });
    }
    champ.addEventListener('change', enregistrer);
    form.addEventListener('submit', function (event) { event.preventDefault(); enregistrer(); });
  }

  /* ---------- L'adresse de paiement, en fin de ligne ----------
     Comme chez les VA (stats_va.cellule_adresse) : le QR de l'adresse, qu'un
     clic ouvre en grand au centre pour le scanner. Le dessin vient du serveur
     (window.__mpAdresseQr, range par ADRESSE) : un seul generateur de QR,
     qr_code.py, pas un second dans le navigateur. Une adresse sans dessin
     reste ecrite ; une capture sans adresse est montree telle quelle (on ne
     fabrique pas un QR a partir d'une image). */
  function reseauDe(c) { return String(c.network || '').split('(')[0].trim(); }
  /* Mobile money (MVola, MTN MoMo, Moov…) : proprietaire, 17/12/2026 — des
     chatteurs de Madagascar et du Benin ne prennent pas de crypto. Memes
     champs (type, reseau = operateur, adresse = numero) ; le code du type et
     son libelle viennent du serveur, une seule table (mypuls.py). */
  function estMomo(c) { return !!c.type && String(c.type).toUpperCase() === window.__mpMobileMoney; }
  function libelleType(type) { return (window.__mpPaiementLibelles || {})[String(type).toUpperCase()] || type; }
  function logosDe(c) {
    var logos = window.__mpAdresseLogos || {};
    if (String(c.type || '').toUpperCase() !== 'USDC' || !logos.usdc) return null;
    var box = el('span', 'mp-t-lgs');
    [logos.usdc, logos[reseauDe(c).toLowerCase()]].forEach(function (src) {
      if (!src) return;
      var img = el('img'); img.src = src; img.alt = ''; img.width = 15; img.height = 15; img.loading = 'lazy';
      box.appendChild(img);
    });
    return box;
  }
  // La pastille du mobile money porte l'OPERATEUR (MVola, MTN MoMo…) : c'est
  // lui qu'on choisit dans l'application d'envoi. « Mobile money » + l'operateur
  // cote a cote debordaient de la colonne (164 px pour 136) sur la paye voisine.
  function pastilleMomo(c, classe) {
    var operateur = reseauDe(c), pastille = el('span', classe, (operateur && operateur !== 'Autre') ? operateur : libelleType(c.type));
    pastille.title = libelleType(c.type) + (operateur ? ' · ' + operateur : '');
    return pastille;
  }
  function ligneReseau(c) {
    var ligne = el('span', 'mp-t-adrr'), logos = logosDe(c), reseau = reseauDe(c);
    if (estMomo(c)) { ligne.appendChild(pastilleMomo(c, 'mp-t-crypto mp-t-crypto-momo')); return ligne; }
    if (logos) ligne.appendChild(logos);
    else if (c.type) ligne.appendChild(el('span', 'mp-t-crypto mp-t-crypto-' + String(c.type).toLowerCase(), libelleType(c.type)));
    if (reseau) ligne.appendChild(el('span', 'mp-t-reseau', reseau));
    return ligne;
  }
  function copierTexte(texte, fin) {
    function secours() {
      var ok = false, zone = el('textarea');
      zone.value = texte; zone.setAttribute('readonly', ''); zone.style.position = 'fixed'; zone.style.opacity = '0';
      document.body.appendChild(zone); zone.select();
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      zone.remove(); fin(ok);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(texte).then(function () { fin(true); }, secours);
    else secours();
  }
  function fermerQr() { var zoom = document.getElementById('mp-qr-zoom'); if (zoom) zoom.remove(); }
  function ouvrirQr(entry, c, dessin) {
    fermerQr();
    var zoom = el('div'); zoom.id = 'mp-qr-zoom';
    zoom.setAttribute('role', 'dialog'); zoom.setAttribute('aria-label', 'QR code de l’adresse de ' + entry.label);
    var carte = el('div', 'mp-qr-carte'), grand = el('div', 'mp-qr-grand');
    // Le dessin est fabrique par le serveur (qr_code.svg : deux traces, aucun
    // texte venu d'ailleurs) ; tout le reste est pose en texte.
    grand.innerHTML = dessin;
    var titre = el('div', 'mp-qr-titre'), logos = logosDe(c);
    if (logos) titre.appendChild(logos);
    titre.appendChild(document.createTextNode([c.type, reseauDe(c)].filter(Boolean).join(' · ')));
    var adresse = el('button', 'mp-qr-adr', c.address), etat = el('div', 'mp-qr-etat');
    adresse.type = 'button'; adresse.title = 'Copier l’adresse';
    adresse.onclick = function () {
      copierTexte(c.address, function (ok) { etat.textContent = ok ? 'Adresse copiée ✓' : 'Copie refusée : sélectionne l’adresse'; });
    };
    carte.appendChild(grand); carte.appendChild(titre);
    // Le nom sous le QR : on scanne au telephone, la ligne n'est plus sous les
    // yeux, et rien d'autre ne dit a QUI part le virement.
    carte.appendChild(el('div', 'mp-qr-qui', entry.label));
    carte.appendChild(adresse); carte.appendChild(etat); zoom.appendChild(carte);
    zoom.onclick = function (event) { if (!event.target.closest('.mp-qr-adr')) fermerQr(); };
    document.body.appendChild(zoom);
  }
  document.addEventListener('keydown', function (event) { if (event.key === 'Escape') fermerQr(); });
  function validationDe(adr) { return adr ? (window.__mpAdressesValidees || {})[String(adr).trim()] || null : null; }
  function dateCourte(d) { var m = String(d || '').match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? m[3] + '/' + m[2] : ''; }
  function peindreRond(entry) {
    if (!entry.rond) return;
    var c = (window.__mpCryptoData || {})[entry.name] || {}, adr = String(c.address || '').trim(), v = validationDe(adr);
    entry.rond.className = 'mp-t-rond' + (v ? ' mp-t-rond-ok' : adr ? ' mp-t-rond-attente' : '');
    var t = v ? 'Adresse confirmée' : adr ? 'Adresse pas encore confirmée' : 'Pas d’adresse';
    entry.rond.title = t; entry.rond.setAttribute('aria-label', t);
  }
  function peindreValidation(entry) {
    peindreRond(entry);
    if (!entry.valideCase) return;
    var c = (window.__mpCryptoData || {})[entry.name] || {}, adr = String(c.address || '').trim(), v = validationDe(adr);
    entry.valideCase.disabled = !adr;
    entry.valideCase.checked = !!v;
    entry.valideEtat.className = 'mp-t-valide-etat' + (v ? ' mp-t-valide-ok' : '');
    entry.valideEtat.textContent = !adr ? 'pas encore d’adresse écrite'
      : (v ? 'confirmée le ' + dateCourte(v.date) + (v.par === 'chatteur' ? ' par le chatteur' + (v.qui ? ' (@' + v.qui + ')' : '')
              : v.par === 'direction' ? ' par la direction' + (v.qui ? ' (@' + v.qui + ')' : '') : ' par toi')
           : 'pas encore confirmée');
    peindreReceveur(entry, adr);
  }
  /* « Reçoit lui-même » par défaut ; « Reçoit par X » quand la même adresse
     est sur la fiche d'un manager, ou partagée avec d'autres chatteurs
     (window.__mpAdresseQui, revenus_ui.qui_recoit). */
  function peindreReceveur(entry, adr) {
    if (!entry.receveur) return;
    var q = adr ? (window.__mpAdresseQui || {})[adr] : null, moi = String(entry.label || '').trim().toLowerCase();
    var autres = q ? (q.personnes || []).filter(function (n) { return String(n).trim().toLowerCase() !== moi; }) : [];
    entry.receveur.replaceChildren();
    if (entry.choixProprio) entry.choixProprio.remove();
    if (!adr) { entry.receveur.className = 'mp-t-recoit'; return; }
    // Le choix fait à la main passe avant tout le reste.
    var choisi = ((window.__mpAdresseProprio || {})[adr] || {}).nom || '';
    var sel = el('select', 'mp-t-proprio'); sel.setAttribute('aria-label', 'À qui est l’adresse de ' + entry.label);
    var vus = {};
    function option(valeur, texte) { var k = valeur.toLowerCase(); if (vus[k]) return; vus[k] = 1; var o = el('option', '', texte); o.value = valeur; if (valeur && valeur.toLowerCase() === choisi.toLowerCase()) o.selected = true; sel.appendChild(o); }
    option('', 'À qui est l’adresse ? (automatique)');
    option(String(entry.label || ''), 'Lui-même (' + entry.label + ')');
    autres.forEach(function (n) { option(String(n), n); });
    (window.__mpManagersNoms || []).forEach(function (n) { option(String(n), n + ' (manager)'); });
    if (choisi && !vus[choisi.toLowerCase()]) option(choisi, choisi);
    sel.onchange = function () { poserProprio(entry, adr, sel.value); };
    entry.choixProprio = sel; entry.receveur.parentNode && entry.receveur.parentNode.appendChild(sel);
    if (choisi) {
      if (choisi.trim().toLowerCase() === moi) { entry.receveur.className = 'mp-t-recoit'; entry.receveur.appendChild(el('span', 'mp-t-recoit-lib', 'Reçoit lui-même')); return; }
      entry.receveur.className = 'mp-t-recoit mp-t-recoit-autre';
      entry.receveur.appendChild(el('span', 'mp-t-recoit-lib', 'Reçoit par'));
      entry.receveur.appendChild(el('b', 'mp-t-recoit-qui', choisi));
      return;
    }
    if (q && q.manager && String(q.manager).trim().toLowerCase() !== moi) {
      entry.receveur.className = 'mp-t-recoit mp-t-recoit-autre';
      entry.receveur.appendChild(el('span', 'mp-t-recoit-lib', 'Reçoit par'));
      entry.receveur.appendChild(el('b', 'mp-t-recoit-qui', q.manager + ' (manager)'));
      if (autres.length) entry.receveur.appendChild(el('span', 'mp-t-recoit-avec', 'même adresse que ' + autres.join(', ')));
    } else if (autres.length) {
      entry.receveur.className = 'mp-t-recoit mp-t-recoit-autre';
      entry.receveur.appendChild(el('span', 'mp-t-recoit-lib', 'Reçoit par quelqu’un'));
      entry.receveur.appendChild(el('b', 'mp-t-recoit-qui', 'même adresse que ' + autres.join(', ')));
    } else {
      entry.receveur.className = 'mp-t-recoit';
      entry.receveur.appendChild(el('span', 'mp-t-recoit-lib', 'Reçoit lui-même'));
    }
  }
  function poserProprio(entry, adr, nom) {
    var donnees = new FormData(); donnees.set('name', entry.name); donnees.set('address', adr); donnees.set('proprio', nom);
    fetch('/mypuls/chatter/proprietaire_adresse', {method: 'POST', body: donnees, credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var carte = (window.__mpAdresseProprio = window.__mpAdresseProprio || {});
        if (j && j.ok) { if (j.proprio) carte[adr] = j.proprio; else delete carte[adr]; if (typeof window.showToast === 'function') window.showToast('✓ Enregistré', 'success'); }
        else if (typeof window.showToast === 'function') window.showToast('✕ ' + ((j && j.error) || 'Refusé'), 'error');
        // toutes les lignes qui portent cette adresse suivent
        entries.forEach(function (e) { if (e.receveur) peindreValidation(e); });
      })
      .catch(function (e) { if (typeof window.showToast === 'function') window.showToast('✕ ' + e, 'error'); });
  }
  function confirmerAdresse(entry, oui) {
    var c = (window.__mpCryptoData || {})[entry.name] || {}, adr = String(c.address || '').trim();
    if (!adr) { peindreValidation(entry); return; }
    var donnees = new FormData(); donnees.set('name', entry.name); donnees.set('address', adr); donnees.set('valide', oui ? '1' : '0');
    entry.valideCase.disabled = true;
    fetch('/mypuls/chatter/valider_adresse', {method: 'POST', body: donnees, credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var carte = (window.__mpAdressesValidees = window.__mpAdressesValidees || {});
        if (j && j.ok) { if (j.validation) carte[adr] = j.validation; else delete carte[adr]; }
        else if (typeof window.showToast === 'function') window.showToast('✕ ' + ((j && j.error) || 'Refusé'), 'error');
        peindreAdresse(entry);
      })
      .catch(function (e) { if (typeof window.showToast === 'function') window.showToast('✕ ' + e, 'error'); peindreAdresse(entry); });
  }
  function peindreAdresse(entry) {
    peindreValidation(entry);
    var c = (window.__mpCryptoData || {})[entry.name] || {}, cell = entry.adresse;
    cell.replaceChildren();
    function modifier() {
      ouvrir(entry);
      // OUVRIR, jamais basculer : un clic sur « à renseigner » ne doit pas
      // refermer un formulaire deja ouvert.
      var r = entry.edit;
      if (typeof window.mpToggleEdit === 'function' && (!r || r.style.display === 'none' || !r.style.display)) window.mpToggleEdit(entry.name);
    }
    entry.sansAdresse = !(c.type || c.address || c.has_screenshot);
    if (entry.sansAdresse) {
      var manque = el('button', 'mp-t-adresse'); manque.type = 'button';
      manque.setAttribute('aria-label', 'Renseigner l’adresse de paiement de ' + entry.label);
      manque.appendChild(el('span', 'mp-t-manque', 'à renseigner'));
      manque.onclick = modifier; cell.appendChild(manque);
      return;
    }
    // Un numero de telephone n'a pas de QR : il se recopie dans l'application
    // d'envoi. Il est donc ecrit EN ENTIER, et un clic le copie.
    var momo = estMomo(c);
    var adr = String(c.address || ''), dessin = (adr && !momo) ? (window.__mpAdresseQr || {})[adr] : '';
    var bloc = el('div', 'mp-t-adrb'), texte = el('span', 'mp-t-adrt');
    if (dessin) {
      var qr = el('button', 'mp-t-qr'); qr.type = 'button'; qr.title = adr;
      qr.setAttribute('aria-label', 'Agrandir le QR code de l’adresse de ' + entry.label);
      qr.innerHTML = dessin;
      qr.onclick = function () { ouvrirQr(entry, c, dessin); };
      bloc.appendChild(qr);
    } else if (c.has_screenshot) {
      // Pas d'adresse ecrite : la capture envoyee par le chatteur, a la place
      // du QR. Un clic l'agrandit, comme dans le detail de la ligne.
      var vignette = entry.detail && entry.detail.querySelector('.mp-crypto-thumb img');
      var source = entry.captureSrc || (vignette ? vignette.src : '/mypuls/chatter/crypto/' + encodeURIComponent(entry.name));
      var capture = el('button', 'mp-t-qr mp-t-capture'); capture.type = 'button';
      capture.setAttribute('aria-label', 'Agrandir la capture crypto de ' + entry.label);
      var image = el('img'); image.src = source; image.alt = ''; image.loading = 'lazy'; image.decoding = 'async';
      capture.appendChild(image);
      capture.onclick = function () { if (typeof window.mpEnlargeImg === 'function') window.mpEnlargeImg(image.src); };
      bloc.appendChild(capture);
    }
    if (momo && adr) {
      var numero = el('button', 'mp-t-adr mp-t-numero', adr); numero.type = 'button';
      numero.title = 'Copier le numéro';
      numero.setAttribute('aria-label', 'Copier le numéro de mobile money de ' + entry.label);
      numero.onclick = function () {
        copierTexte(adr, function (ok) {
          numero.textContent = ok ? 'Copié ✓' : 'Copie refusée';
          setTimeout(function () { numero.textContent = adr; }, 1400);
        });
      };
      texte.appendChild(numero);
    } else {
      texte.appendChild(el('span', 'mp-t-adr', adr ? (adr.length <= 11 ? adr : adr.slice(0, 4) + '…' + adr.slice(-4)) : (c.has_screenshot ? 'capture' : (momo ? 'sans numéro' : 'sans adresse'))));
      if (adr) texte.lastChild.title = adr;
    }
    if (c.type || c.network) texte.appendChild(ligneReseau(c));
    var conf = validationDe(adr);
    if (conf) {
      var marque = el('span', 'mp-t-confirme', '✓ confirmée');
      marque.title = 'Confirmée le ' + dateCourte(conf.date) + (conf.par === 'chatteur' ? ' par le chatteur' : ' par toi');
      texte.appendChild(marque);
    }
    var bouton = el('button', 'mp-t-modif', adr ? 'Modifier' : (momo ? '+ numéro' : '+ adresse')); bouton.type = 'button';
    bouton.setAttribute('aria-label', (adr ? 'Modifier' : 'Renseigner') + ' l’adresse de paiement de ' + entry.label);
    bouton.onclick = modifier; texte.appendChild(bouton);
    bloc.appendChild(texte); cell.appendChild(bloc);
  }

  /* ---------- Construction : une ligne par chatteur ---------- */
  var ENTETES = [['', ''], ['Chatteur', 'g'], ['Models', 'g'], ['Ventes', ''], ['Ventes PPV', ''], ['Tips', ''],
    ['Messages envoyés', ''], ['PPV envoyés', ''], ['Golden ratio', ''], ['PPV débloqués', ''], ['Taux de déblocage', ''],
    ['Commission', ''], ['À payer', ''], ['Payé', 'c'], ['Adresse', '']];
  var header = table.tHead && table.tHead.rows[0];
  if (header) {
    header.replaceChildren();
    ENTETES.forEach(function (h) { var th = el('th', h[1] ? 'mp-t-' + h[1] : '', h[0]); header.appendChild(th); });
    header.cells[8].title = 'PPV envoyés ÷ messages envoyés';
    header.cells[10].title = 'PPV débloqués ÷ PPV envoyés';
  }
  var corps = table.tBodies[0];
  Array.from(table.querySelectorAll('.mp-chatter-row')).forEach(function (row, index) {
    var cells = Array.from(row.cells), name = row.dataset.chatter || '';
    if (cells.length < 4) return;
    var orphan = row.classList.contains('mp-row-orphelin');
    // Le formulaire de CE chatteur, retrouve par son nom : la ligne qui suit
    // n'est pas toujours la sienne (21/12/2026 : « a renseigner » ouvrait ou
    // fermait le formulaire d'un autre, et semblait ne rien faire).
    var edit = Array.prototype.find.call(table.querySelectorAll('.mp-edit-row'), function (r) { return r.getAttribute('data-chatter') === name; }) || null;
    var entry = {row:row, name:name, label:chatterLabel(name), edit:edit, mode:'sales', limit:50, orphan:orphan, ordre:index};
    entry.initialDisplay = row.style.display;
    entry.rang = el('td', 'mp-t-rang');
    // Colonne « Chatteur » : photo, nom (ouvre le detail), ligne grise dessous.
    var button = el('button', 'mp-revenue-toggle'); button.type = 'button';
    button.setAttribute('aria-expanded', 'false'); button.setAttribute('aria-label', 'Détail de ' + entry.label);
    button.appendChild(el('span', 'mp-revenue-name', orphan ? 'Ventes non attribuées' : entry.label));
    // Rond à côté du nom (propriétaire, 21/12/2026 : « un rond vert pour que
    // je capte qui est validé ») : vert = adresse confirmée, gris = adresse
    // écrite mais pas confirmée, cercle vide = pas d'adresse.
    if (!orphan) { entry.rond = el('i', 'mp-t-rond'); button.appendChild(entry.rond); }
    var chevron = el('span', 'mp-revenue-chevron'); chevron.setAttribute('aria-hidden', 'true');
    button.appendChild(chevron);
    entry.button = button;
    entry.photo = el('span', 'mp-t-photo'); entry.point = el('i', 'mp-t-point'); entry.point.hidden = true;
    entry.sous = el('span', 'mp-t-det');
    var qui = el('div', 'mp-t-qui'), bloc = el('div');
    bloc.appendChild(button); bloc.appendChild(entry.sous);
    entry.compte = el('input', 'mp-t-compte'); entry.compte.type = 'checkbox';
    entry.compte.title = 'Coché : ses ventes comptent dans « Ventes des chatteurs » et la ligne Total';
    entry.compte.setAttribute('aria-label', 'Compter les ventes de ' + (orphan ? 'la ligne non attribuée' : entry.label));
    entry.compte.onchange = function () {
      if (entry.compte.checked) off.delete(name); else off.add(name);
      garderOff();
      if (typeof window.mpRecompute === 'function') window.mpRecompute();
    };
    if (!orphan) qui.appendChild(entry.photo);
    qui.appendChild(bloc);
    cells[0].replaceChildren(qui); cells[0].className = 'mp-t-nom';
    var modelCell = el('td', 'mp-t-models'); entry.models = el('div', 'mp-revenue-models'); modelCell.appendChild(entry.models);
    // Les trois montants gardent leur classe : mpRecompute les reconnait.
    entry.cV = cells[1]; entry.cP = cells[2]; entry.cT = cells[3];
    [entry.cV, entry.cP, entry.cT].forEach(function (c) { c.removeAttribute('style'); });
    entry.cV.classList.add('mp-t-ventes');
    entry.cMsg = el('td'); entry.cEnv = el('td'); entry.cGold = el('td'); entry.cDeb = el('td'); entry.cTaux = el('td');
    entry.adresse = el('td', 'mp-t-fin');
    var crypto = el('div', 'mp-revenue-crypto'); crypto.appendChild(el('span', 'mp-revenue-crypto-label', 'Crypto'));
    var tdCom, tdPay, tdPaye;
    if (!orphan && cells.length >= 10) {
      tdCom = cells[5]; tdPay = cells[6]; tdPaye = cells[9];
      tdCom.classList.add('mp-t-com'); tdPay.classList.add('mp-t-payer'); tdPaye.classList.add('mp-t-c');
      brancherCommission(tdCom);
      tdPay.removeAttribute('style'); tdPaye.removeAttribute('style');
      var content = el('div'); while (cells[7].firstChild) content.appendChild(cells[7].firstChild); crypto.appendChild(content);
      var editButton = content.querySelector('button[onclick*="mpToggleEdit"]');
      if (editButton) { editButton.textContent = 'Modifier'; editButton.setAttribute('aria-label', 'Modifier la crypto de ' + entry.label); }
      var photo = content.querySelector('.mp-crypto-thumb img');
      if (photo) {
        photo.alt = 'Capture crypto de ' + entry.label;
        var photoButton = el('button', 'mp-revenue-photo-button');
        photoButton.type = 'button'; photoButton.setAttribute('aria-label', 'Agrandir la capture crypto de ' + entry.label);
        photo.removeAttribute('onclick');
        photoButton.onclick = function () { window.mpEnlargeImg(photo.src); };
        photo.parentNode.insertBefore(photoButton, photo); photoButton.appendChild(photo);
      }
    } else {
      // « Indetermine (Creatrice) » : des ventes, personne a payer.
      tdCom = el('td', '', '—'); tdPay = el('td', '', '—'); tdPaye = el('td', 'mp-t-c', '—');
      entry.sous.textContent = 'aucun chatteur associé · non payé';
      crypto.hidden = true; entry.adresse.textContent = '—';
    }
    entry.initialAmounts = [tdPay].filter(function (n) { return n.classList.contains('mp-cell-pay'); }).map(function (node) {
      return {node:node, text:node.textContent, color:node.style.color};
    });
    row.replaceChildren(entry.rang, cells[0], modelCell, entry.cV, entry.cP, entry.cT, entry.cMsg, entry.cEnv,
      entry.cGold, entry.cDeb, entry.cTaux, tdCom, tdPay, tdPaye, entry.adresse);
    var detail = el('tr', 'mp-revenue-details-row'); detail.hidden = true; detail.id = 'mp-revenue-detail-' + index;
    button.setAttribute('aria-controls', detail.id); entry.detail = detail;
    var detailCell = detail.insertCell(); detailCell.colSpan = ENTETES.length;
    if (!orphan) {
      // Le Discord du chatteur : on le choisit, sa photo s'affiche.
      var blocDiscord = el('form', 'mp-t-discord');
      blocDiscord.appendChild(el('span', 'mp-revenue-crypto-label', 'Discord'));
      entry.discordInput = el('input'); entry.discordInput.type = 'text'; entry.discordInput.maxLength = 40;
      entry.discordInput.placeholder = 'pseudo ou identifiant Discord'; entry.discordInput.setAttribute('list', 'mp-discord-membres');
      entry.discordInput.setAttribute('aria-label', 'Pseudo ou identifiant Discord de ' + entry.label); entry.discordInput.autocomplete = 'off';
      entry.discordInput.addEventListener('focus', chargerMembres);
      entry.discordBouton = el('button', 'mp-t-relier', 'Relier'); entry.discordBouton.type = 'submit';
      entry.discordEtat = el('span', 'mp-t-discord-etat');
      entry.discordAide = el('span', 'mp-t-discord-aide');
      blocDiscord.appendChild(entry.discordInput); blocDiscord.appendChild(entry.discordBouton); blocDiscord.appendChild(entry.discordEtat);
      blocDiscord.appendChild(entry.discordAide);
      blocDiscord.onsubmit = function (event) { event.preventDefault(); relierDiscord(entry); };
      detailCell.appendChild(blocDiscord);
    }
    detailCell.appendChild(crypto);
    if (!orphan) {
      // « Adresse confirmée » (proprietaire, 21/12/2026) : le chatteur a dit
      // que c'est bien son adresse. Cochee par lui sur /mes-revenus, ou ici
      // quand son accord est venu d'ailleurs. Elle vaut pour CETTE adresse :
      // une autre adresse revient a decochee.
      var blocValide = el('label', 'mp-t-valide');
      blocValide.appendChild(el('span', 'mp-revenue-crypto-label', 'Adresse confirmée'));
      entry.valideCase = el('input'); entry.valideCase.type = 'checkbox';
      entry.valideCase.setAttribute('aria-label', 'Adresse de paiement de ' + entry.label + ' confirmée');
      entry.valideEtat = el('span', 'mp-t-valide-etat');
      blocValide.appendChild(entry.valideCase); blocValide.appendChild(entry.valideEtat);
      entry.valideCase.onchange = function () { confirmerAdresse(entry, entry.valideCase.checked); };
      // « Reçoit lui-même / par quelqu'un », juste à droite de la case : hors
      // du <label>, pour qu'un clic dessus ne coche rien.
      var rangValide = el('div', 'mp-t-valide-rang');
      entry.receveur = el('div', 'mp-t-recoit');
      rangValide.appendChild(blocValide); rangValide.appendChild(entry.receveur);
      detailCell.appendChild(rangValide);
    }
    var detailHead = el('div', 'mp-revenue-detail-head'), tabs = el('div', 'mp-revenue-detail-tabs');
    tabs.setAttribute('role', 'tablist'); tabs.setAttribute('aria-label', 'Détail des revenus de ' + entry.label);
    ['sales', 'models'].forEach(function (mode) {
      var tab = el('button', 'mp-revenue-detail-tab'); tab.type = 'button'; tab.setAttribute('role', 'tab');
      tab.id = 'mp-revenue-' + mode + '-' + index; tab.setAttribute('aria-controls', 'mp-revenue-panel-' + index);
      tab.onclick = function () { entry.mode = mode; renderDetail(entry); tab.focus(); };
      tab.onkeydown = function (event) { if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') { event.preventDefault(); (mode === 'sales' ? entry.modelsTab : entry.salesTab).click(); } };
      tabs.appendChild(tab); if (mode === 'sales') entry.salesTab = tab; else entry.modelsTab = tab;
    });
    detailHead.appendChild(tabs); detailHead.appendChild(el('span', 'mp-revenue-note', 'Ventes de la période sélectionnée'));
    detailCell.appendChild(detailHead); entry.panel = el('div'); entry.panel.id = 'mp-revenue-panel-' + index; entry.panel.setAttribute('role', 'tabpanel'); detailCell.appendChild(entry.panel);
    // Le formulaire « Modifier » (ligne d'edition du serveur) reste JUSTE sous
    // le chatteur, le detail vient apres. Il etait sous le detail : ouvert,
    // il tombait sous toute la liste des ventes, hors de l'ecran, et
    // « Modifier » semblait ne rien faire (21/12/2026).
    (edit || row).after(detail);
    function basculer() { if (openEntry === entry) closeEntry(entry); else ouvrir(entry); }
    button.onclick = basculer;
    // TOUTE la ligne ouvre et referme, pas seulement le nom : sans fleche ni
    // zone evidente, le detail s'ouvrait par « + Discord » ou par l'adresse
    // et on ne trouvait plus comment le refermer (18/11/2026).
    row.addEventListener('click', function (event) {
      if (event.target.closest('input,button,a,label,select,textarea,form')) return;
      basculer();
    });
    if (!orphan) { peindrePhoto(entry); peindreAdresse(entry); }
    entries.push(entry);
  });

  // La ligne « Total », en tete : la somme de ce qui est affiche.
  var total = null;
  if (corps && entries.length) {
    total = {row:el('tr', 'mp-t-total')};
    ['rang', 'nom', 'models', 'cV', 'cP', 'cT', 'cMsg', 'cEnv', 'cGold', 'cDeb', 'cTaux', 'com', 'pay', 'paye', 'adresse'].forEach(function (k) {
      total[k] = el('td'); total.row.appendChild(total[k]);
    });
    total.nom.className = 'mp-t-nom'; total.cV.className = 'mp-t-ventes'; total.pay.className = 'mp-t-payer';
    total.paye.className = 'mp-t-c'; total.adresse.className = 'mp-t-fin';
    corps.insertBefore(total.row, corps.firstChild);
  }

  /* ---------- Le tri ---------- */
  var TRIS = [['v', 'Ventes'], ['p', 'Ventes PPV'], ['t', 'Tips'], ['m', 'Messages'], ['g', 'Golden ratio'],
    ['d', 'Taux de déblocage'], ['pay', 'À payer'], ['nom', 'Nom']];
  var tri = 'v', barreTri = el('nav', 'mp-t-tris');
  barreTri.setAttribute('aria-label', 'Tri des chatteurs');
  barreTri.appendChild(el('span', 'mp-t-lib', 'Trier'));
  TRIS.forEach(function (t) {
    var b = el('button', '', t[1]); b.type = 'button'; b.dataset.tri = t[0];
    b.onclick = function () { tri = t[0]; ranger(); };
    barreTri.appendChild(b);
  });
  table.before(barreTri);
  var barreCompte = el('nav', 'mp-t-tris mp-t-compter');
  barreCompte.setAttribute('aria-label', 'Chatteurs comptés dans les totaux');
  barreCompte.appendChild(el('span', 'mp-t-lib', 'Compter'));
  [['Tout cocher', null], ['Tout décocher', []]].forEach(function (b) {
    var bouton = el('button', '', b[0]); bouton.type = 'button';
    bouton.onclick = function () { equipeChoisie = ''; cocher(b[1]); };
    barreCompte.appendChild(bouton);
  });
  var bandeauOff = el('p', 'mp-t-decoches'); bandeauOff.hidden = true; table.before(bandeauOff);
  // Les equipes de la page « Paie équipes » : un clic coche l'equipe et
  // elle seule. La route ne repond qu'a qui gere la paye ; refusee ou vide,
  // aucun bouton n'est pose et tout se coche a la main.
  var equipeChoisie = '';
  function peindreCompte() {
    barreCompte.querySelectorAll('button[data-equipe]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.equipe === equipeChoisie && off.size > 0)); });
    var presents = tousLesChatteurs(), n = 0;
    off.forEach(function (nom) { if (presents.has(nom)) n++; });
    entries.forEach(function (entry) {
      var coche = !off.has(entry.name);
      entry.compte.checked = coche; entry.row.classList.toggle('mp-t-off', !coche);
    });
    bandeauOff.hidden = !n;
    if (n) bandeauOff.textContent = n + ' chatteur' + (n > 1 ? 's décochés' : ' décoché') + ' sur ' + presents.size
      + ' : « Ventes des chatteurs », la ligne Total, le total à payer et les transactions ne comptent que les chatteurs cochés. '
      + 'Chiffre d’analyse (calcul d’un manager, d’une équipe) — ne paie pas les chatteurs dessus. « Tout cocher » revient au total entier.';
  }
  // Les equipes offertes en bouton : d'abord celles des MANAGERS de cette page
  // (onglet Managers, base « equipe » — revenus_managers.js les publie et
  // previent a chaque enregistrement), puis celles de la page Paie equipes.
  var equipesPar = {managers:[], paie:[]}, zoneEquipes = el('span', 'mp-t-equipes');
  barreCompte.appendChild(zoneEquipes);
  function poserEquipes() {
    zoneEquipes.replaceChildren();
    var toutes = equipesPar.managers.concat(equipesPar.paie);
    if (!toutes.some(function (eq) { return eq.id === equipeChoisie; })) equipeChoisie = '';
    if (toutes.length) zoneEquipes.appendChild(el('span', 'mp-t-lib mp-t-lib-suite', 'Équipe'));
    toutes.forEach(function (eq) {
      var mails = new Set((eq.emails || []).map(cle));
      var bouton = el('button', '', eq.nom + ' (' + mails.size + ')'); bouton.type = 'button'; bouton.dataset.equipe = eq.id;
      bouton.title = 'Ne compter que les chatteurs de cette équipe';
      bouton.onclick = function () {
        var membres = []; tousLesChatteurs().forEach(function (n) { if (mails.has(cle(n))) membres.push(n); });
        equipeChoisie = eq.id; cocher(membres);
      };
      zoneEquipes.appendChild(bouton);
    });
    peindreCompte();
  }
  function lireEquipesManagers() {
    equipesPar.managers = (window.__mpEquipesManagers || []).map(function (eq) {
      return {id:'mgr:' + eq.id, nom:eq.nom, emails:eq.emails || []};
    });
    poserEquipes();
  }
  document.addEventListener('mp-equipes-managers', lireEquipesManagers);
  lireEquipesManagers();
  var avis = el('p', 'mp-t-avis'); avis.hidden = true; table.after(avis);
  function valeurDeTri(entry) {
    var c = entry.chiffres || {};
    if (tri === 'nom') return entry.label.toLowerCase();
    if (tri === 'pay') return parseFloat(String((entry.row.querySelector('.mp-cell-pay') || {}).textContent || '').replace(/[^0-9.-]/g, '')) || 0;
    return Number(c[tri] || 0);
  }
  function ranger() {
    if (!corps) return;
    barreTri.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.tri === tri)); });
    var ordre = entries.slice().sort(function (a, b) {
      if (a.orphan !== b.orphan) return a.orphan ? 1 : -1;      // les ventes sans chatteur, toujours en bas
      var x = valeurDeTri(a), y = valeurDeTri(b);
      if (tri === 'nom') return x < y ? -1 : x > y ? 1 : 0;
      return (y - x) || (a.ordre - b.ordre);
    });
    // On ne deplace les lignes QUE si l'ordre change : re-poser une ligne
    // retire le curseur du champ qu'on est en train de remplir (commission,
    // Discord), et ce remplissage tombe pile quand le complement arrive.
    var enPlace = Array.from(corps.querySelectorAll('.mp-chatter-row'));
    var bouge = enPlace.length !== ordre.length || ordre.some(function (entry, i) { return enPlace[i] !== entry.row; });
    var rang = 0;
    ordre.forEach(function (entry) {
      if (bouge) {
        corps.appendChild(entry.row);
        if (entry.edit) corps.appendChild(entry.edit);
        corps.appendChild(entry.detail);
      }
      entry.rang.textContent = entry.orphan || entry.row.style.display === 'none' ? '' : String(++rang);
    });
  }

  /* ---------- Remplissage : apres chaque filtre, chaque bascule ---------- */
  function refresh() {
    var messagesOk = complement && complement.messages, sousShift = !!window.__mpShift;
    var tous = sommer(transactions(null)), tousAvant = sommerAvant(null), visibles = 0, payes = 0, sansAdresse = 0;
    var totMsg = {m:0, e:0}, totMsgAvant = {m:0, e:0}, aDesMessages = false;
    entries.forEach(function (entry) {
      var txs = transactions(entry.name), s = sommer(txs), avant = sommerAvant(entry.name);
      var msg = entry.orphan ? null : sommerMessages(complement && complement.messages, entry.name);
      var msgAvant = entry.orphan ? null : sommerMessages(complement && complement.messages_avant, entry.name);
      // « nouveau » : aucune trace de lui sur la periode d'avant, ni vente ni message.
      var nouveau = !!complement && !entry.orphan && avant !== null && !avant.connu && !(msgAvant && msgAvant.connu);
      updateAvatars(entry, txs);
      poser(entry.cV, argentDe(s, 'v'), s.v, avant && avant.v, nouveau);
      poser(entry.cP, argentDe(s, 'p'), s.p, avant && avant.p, nouveau);
      poser(entry.cT, argentDe(s, 't'), s.t, avant && avant.t, nouveau);
      entry.chiffres = {v:s.v, p:s.p, t:s.t, m:0, g:0, d:0};
      if (entry.orphan) {
        [entry.cMsg, entry.cEnv, entry.cGold, entry.cDeb, entry.cTaux].forEach(function (c) { c.textContent = '—'; });
      } else {
        // Un chatteur qui ne vend QUE sur des models Infloww : ses messages ne
        // sont pas connus (Infloww ne les donne pas par chatteur). Un tiret,
        // pas « 0 », qui dirait « il n'a rien envoye ».
        var infl = modelsInfloww();
        if (msg && !msg.connu && txs.length && infl.size && txs.every(function (t) { return infl.has(t.c); })) msg = null;
        if (msg) {
          poser(entry.cMsg, nombre(msg.m), msg.m, msgAvant && msgAvant.m, nouveau);
          poser(entry.cEnv, nombre(msg.e), msg.e, msgAvant && msgAvant.e, nouveau);
          entry.cGold.textContent = pourcent(msg.e, msg.m, 2);
          entry.cTaux.textContent = pourcent(s.np, msg.e, 1);
          entry.chiffres.m = msg.m; entry.chiffres.g = msg.m ? msg.e / msg.m : 0; entry.chiffres.d = msg.e ? s.np / msg.e : 0;
          if (entry.row.style.display !== 'none' && !off.has(entry.name)) {
            aDesMessages = true; totMsg.m += msg.m; totMsg.e += msg.e;
            if (msgAvant) { totMsgAvant.m += msgAvant.m; totMsgAvant.e += msgAvant.e; }
          }
        } else {
          var vide = !complement && !complementErreur ? '…' : '—';
          [entry.cMsg, entry.cEnv, entry.cGold, entry.cTaux].forEach(function (c) { c.textContent = vide; });
        }
        poser(entry.cDeb, nombre(s.np), s.np, avant && avant.np, nouveau);
        if (entry.row.style.display !== 'none' && !off.has(entry.name)) {
          visibles++;
          if ((entry.row.querySelector('.mp-paid-cb') || {}).checked) payes++;
          if (entry.sansAdresse) sansAdresse++;
        }
      }
      if (entry.row.style.display === 'none') closeEntry(entry);
      else if (openEntry === entry) renderDetail(entry);
    });
    var mod = sommerModels(complement && complement.messages_models);
    if (mod) {
      var modAvant = sommerModels(complement && complement.messages_models_avant);
      aDesMessages = true; totMsg.m += mod.m; totMsg.e += mod.e;
      if (modAvant) { totMsgAvant.m += modAvant.m; totMsgAvant.e += modAvant.e; }
    }
    var npConnus = debloquesConnus(), npTaux = npConnus === null ? tous.np : npConnus.np;
    if (total) {
      total.nom.replaceChildren(el('b', '', 'Total'), el('span', 'mp-t-det', visibles + ' chatteur' + (visibles > 1 ? 's' : '')));
      poser(total.cV, argentDe(tous, 'v'), tous.v, tousAvant && tousAvant.v, false);
      poser(total.cP, argentDe(tous, 'p'), tous.p, tousAvant && tousAvant.p, false);
      poser(total.cT, argentDe(tous, 't'), tous.t, tousAvant && tousAvant.t, false);
      if (aDesMessages) {
        poser(total.cMsg, nombre(totMsg.m), totMsg.m, totMsgAvant.m, false);
        poser(total.cEnv, nombre(totMsg.e), totMsg.e, totMsgAvant.e, false);
        total.cGold.textContent = pourcent(totMsg.e, totMsg.m, 2);
        total.cTaux.textContent = pourcent(npTaux, totMsg.e, 1);
        // la colonne « PPV débloqués » garde TOUS les achats : le taux le dit
        total.cTaux.title = npConnus ? nombre(npTaux) + ' PPV débloqués par un chatteur ÷ ' + nombre(totMsg.e) + ' PPV envoyés' : '';
      } else {
        [total.cMsg, total.cEnv, total.cGold, total.cTaux].forEach(function (c) { c.textContent = !complement && !complementErreur ? '…' : '—'; });
      }
      poser(total.cDeb, nombre(tous.np), tous.np, tousAvant && tousAvant.np, false);
      var aPayer = (section || host).querySelector('[data-mp-stat="total_pay_usd"]');
      total.pay.textContent = aPayer ? aPayer.textContent : '—';
      total.paye.textContent = payes + ' / ' + visibles;
      total.adresse.replaceChildren(sansAdresse ? el('span', 'mp-t-manque', sansAdresse + ' à renseigner') : document.createTextNode(''));
    }
    // Le bloc du haut (facon Dashboard) suit la meme base et la meme devise
    // que la liste : memes sommes, au centime, que la ligne Total.
    var haut = function (cle) { return (section || host).querySelector('[data-mp-stat="' + cle + '"]'); };
    [['ca_total', tous.v, 'v'], ['ca_ppv', tous.p, 'p'], ['ca_tips', tous.t, 't']].forEach(function (b) {
      var gros = haut(b[0]);
      if (gros) gros.textContent = argentDe(tous, b[2]);
      var petit = (section || host).querySelector('[data-mp-stat-eur="' + b[0] + '"]');
      if (petit) petit.textContent = '≈ ' + (enEuros() ? '$' + Math.round(b[1]).toLocaleString('en-US') : Math.round(b[1] / taux()).toLocaleString('fr-FR') + ' €');
    });
    // PPV debloques, et « Unlock ratio » en bas a droite : le MEME calcul que
    // « Taux de déblocage » sur la ligne Total. Deux calculs auraient fini
    // par afficher deux taux differents sur le meme ecran.
    // Media push et media a la demande : un tiret tant que MyPuls n'en
    // envoie pas (zero dirait « il n'y en a pas eu »).
    [['ca_push', tous.pu, 'pu'], ['ca_demande', tous.od, 'od']].forEach(function (b) {
      var c = haut(b[0]); if (c) c.textContent = b[1] > 0.005 ? argentDe(tous, b[2]) : '—';
    });
    // « Panier moyen PPV » (a la place de Media on demand, 21/12/2026) : le
    // prix moyen d'un PPV debloque, dans la base et la devise choisies. Meme
    // calcul que le rendu du serveur, sinon il changerait au premier filtre.
    var hPanier = haut('panier_ppv');
    if (hPanier) hPanier.textContent = tous.np ? argent(tous.p / tous.np) : '—';
    var enAttente = !complement && !complementErreur ? '…' : '—';
    var hDeb = haut('nb_ppv'), hEnv = haut('ppv_envoyes'), hTaux = haut('unlock_ratio');
    if (hDeb) hDeb.textContent = nombre(aDesMessages ? npTaux : tous.np);
    if (hEnv) hEnv.textContent = aDesMessages && totMsg.e ? ' sur ' + nombre(totMsg.e) + ' PPV' : ' PPV débloqués';
    if (hTaux) hTaux.textContent = aDesMessages ? pourcent(npTaux, totMsg.e, 1) : enAttente;
    if (hTaux) hTaux.title = aDesMessages && npConnus && npConnus.sans
      ? 'PPV débloqués par un chatteur ÷ PPV envoyés. ' + nombre(npConnus.sans)
        + ' autres PPV débloqués laissés hors du taux : sans chatteur (messages de masse, automatismes) ou sur une model aux envois inconnus.'
      : aDesMessages ? 'PPV débloqués par un chatteur ÷ PPV envoyés.' : '';
    // « Posts » : le revenu des posts du segment affiche, dans la base et la
    // devise choisies. Sous un shift, un tiret : ce revenu n'est pas decoupe
    // par heure, l'afficher entier a cote de ventes filtrees tromperait.
    var hPosts = haut('ca_posts');
    if (hPosts) {
      var lignePosts = posts && posts[segment];
      hPosts.textContent = sousShift ? '—'
        : lignePosts ? (postsPartiel ? '≥ ' : '') + ecrire(affiche(enBrut() ? lignePosts[1] : lignePosts[0]))
        : postsLus ? '—' : '…';
    }
    // Ce qui manque est DIT, jamais tu.
    var notes = [];
    if (complementErreur) notes.push('Comparaison et messages indisponibles : ' + complementErreur);
    if (complement && complement.erreurs && complement.erreurs.length) notes.push(complement.erreurs.join(' · '));
    if (postsErreur) notes.push(postsErreur);
    if (postsPartiel) notes.push('Posts : total partiel, une créatrice n’a pas pu être lue.');
    if (messagesOk && sousShift) notes.push('Sous un shift, les messages et PPV envoyés ne sont pas affichés : MyPuls ne les découpe pas par heure.');
    if (complement && complement.notes && complement.notes.length) notes.push(complement.notes.join(' · '));
    else if (messagesOk && !sousShift && complement.messages_par_compte === false) notes.push('Messages et PPV envoyés : tous comptes confondus.');
    if (complement && complement.avant && !complementErreur) notes.unshift('Le petit % compare au ' + dateLabel(complement.avant[0] + 'T00:00').slice(0, 10) + ' → ' + dateLabel(complement.avant[1] + 'T00:00').slice(0, 10) + '. Golden ratio = PPV envoyés ÷ messages envoyés. Taux de déblocage = PPV débloqués ÷ PPV envoyés.');
    avis.textContent = notes.join(' — '); avis.hidden = !notes.length;
    peindreCompte();
    ranger();
    refreshTransactions();
  }
  function refreshTransactions() {
    var target = document.querySelector('#mp-tab-tx table tbody');
    if (!target) return;
    var txs = transactions(null).slice().sort(function (a,b) { return timestamp(b) - timestamp(a); });
    var orphan = section.querySelector('[data-mp-stat="non_attribue"]');
    if (orphan) {
      // Meme base et meme devise que le reste : avant, des euros MYM et des
      // dollars OnlyFans s'additionnaient ici sous un « € ».
      var orphelines = txs.filter(function (t) { return ((window.__mpCryptoData || {})[t.h] || {}).non_attribue; });
      var sommeOrph = sommer(orphelines), amount = sommeOrph.v;
      orphan.textContent = 'dont ' + argentDe(sommeOrph, 'v') + ' non attribué — non payé';
      orphan.hidden = amount <= 0;
    }
    target.replaceChildren();
    txs.slice(0, transactionLimit).forEach(function (t) {
      var row = target.insertRow();
      [dateLabel(t.d), t.c || '—', chatterLabel(t.h) || '—', t.f || '—', argent(base(t.a, currency(t) === 'USD')), t.y || '—'].forEach(function (value) { row.appendChild(el('td','',value)); });
    });
    if (!txs.length) { var empty = target.insertRow().insertCell(); empty.colSpan = 6; empty.textContent = 'Aucune vente pour ces filtres.'; }
    var more = document.getElementById('mp-revenue-tx-more');
    if (!more) { more = el('button','mp-revenue-load-more'); more.id = 'mp-revenue-tx-more'; more.type = 'button'; target.closest('table').after(more); more.onclick = function () { transactionLimit += 50; refreshTransactions(); }; }
    more.hidden = txs.length <= transactionLimit;
    more.textContent = 'Afficher les ventes suivantes (' + Math.min(transactionLimit, txs.length) + ' / ' + txs.length + ')';
    var txTab = section.querySelector('.mypuls-tab[onclick*="tx"]');
    if (txTab) txTab.textContent = 'Transactions (' + txs.length + ')';
    var chatterTab = section.querySelector('.mypuls-tab[onclick*="chatters"]');
    var count = section.querySelector('[data-mp-stat="active_chatters"]');
    if (chatterTab && count) chatterTab.textContent = 'Chatteurs (' + count.textContent.split('/')[0] + ')';
  }
  var originalRecompute = window.mpRecompute;
  if (typeof originalRecompute === 'function') window.mpRecompute = function () {
    // Le recalcul d'origine et le graphique lisent window.__mpTransactions :
    // on leur donne, le temps du calcul, la liste sans les chatteurs
    // decoches. Remise en place quoi qu'il arrive : une liste reduite qui
    // resterait ferait disparaitre des ventes pour de bon.
    var maitre = window.__mpTransactions, result;
    try {
      if (off.size) {
        ventesToutes = maitre || [];
        window.__mpTransactions = ventesToutes.filter(function (t) { return !off.has(t.h); });
      }
      result = originalRecompute.apply(this, arguments);
      if (!(window.__mpExcluded && window.__mpExcluded.size) && !window.__mpShift && !off.size) {
        initialStats.forEach(function (saved) { saved.node.replaceChildren.apply(saved.node, saved.children.map(function (child) { return child.cloneNode(true); })); });
        entries.forEach(function (entry) {
          entry.row.style.display = entry.initialDisplay;
          entry.initialAmounts.forEach(function (saved) { if (saved.node) { saved.node.textContent = saved.text; saved.node.style.color = saved.color; } });
        });
      }
      // Une ligne decochee n'a plus de vente aux yeux du recalcul d'origine,
      // qui la cache : on la remontre (grisee) tant qu'elle a des ventes
      // sous les filtres en cours. Son « A payer » n'a pas ete recalcule :
      // un tiret plutot qu'un montant d'avant le filtre.
      entries.forEach(function (entry) {
        if (!off.has(entry.name)) return;
        entry.row.style.display = transactions(entry.name).length ? '' : 'none';
        var paie = entry.row.querySelector('.mp-cell-pay');
        if (paie) { paie.textContent = '—'; paie.style.color = ''; }
      });
      refresh();
      if (typeof window.mpRefreshRevenueChart === 'function') window.mpRefreshRevenueChart();
    } finally {
      window.__mpTransactions = maitre; ventesToutes = null;
    }
    return result;
  };
  var originalToggleEdit = window.mpToggleEdit;
  if (typeof originalToggleEdit === 'function') window.mpToggleEdit = function () {
    var result = originalToggleEdit.apply(this, arguments);
    entries.forEach(function (entry) {
      if (entry.edit && entry.edit.style.display === 'table-row') {
        entry.edit.style.display = 'block';
        // On amene le formulaire a l'ecran et on se place dans l'adresse.
        if (entry.edit.scrollIntoView) entry.edit.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        var champ = entry.edit.querySelector('input[name="crypto_address"], input[type="text"]');
        if (champ) setTimeout(function () { try { champ.focus({preventScroll: true}); } catch (e) {} }, 350);
      }
    });
    return result;
  };
  // Existing image upload and editing keep their original routes and data.
  var originalUpload = window.mpUploadCryptoShot;
  if (typeof originalUpload === 'function') window.mpUploadCryptoShot = async function (input, rowIdx) {
    await originalUpload.apply(this, arguments);
    var source = document.querySelector('#mp-shot-' + rowIdx + ' img');
    var entry = entries.find(function (item) { return item.edit && item.edit.id === 'mp-edit-row-' + rowIdx; });
    if (!source || !entry) return;
    var thumb = entry.detail.querySelector('.mp-crypto-thumb img');
    if (thumb) thumb.src = source.src;
    // La case de la ligne suit : sans ca, elle restait « à renseigner » jusqu'au
    // rechargement alors que la capture venait d'etre enregistree.
    var fiche = (window.__mpCryptoData || {})[entry.name];
    var lu = window.__mpDernierEnvoiQr || {};
    window.__mpDernierEnvoiQr = null;
    if (fiche && lu.address) {
      // Adresse lue sur le QR de la capture (qr_lecture.py) : la case montre
      // tout de suite le QR propre dessine a partir du texte.
      fiche.address = lu.address;
      if (lu.qr) (window.__mpAdresseQr = window.__mpAdresseQr || {})[lu.address] = lu.qr;
    }
    if (fiche) { fiche.has_screenshot = true; entry.captureSrc = source.src; peindreAdresse(entry); }
  };
  /* Enregistrer l'adresse SANS recharger la page (proprietaire, 21/12/2026 :
     5 a 6 secondes a chaque Enregistrer) : le formulaire part en ajax=1, la
     case de la ligne est redessinee sur place avec l'adresse nettoyee par le
     serveur et son QR. */
  (section || host).addEventListener('submit', function (event) {
    var form = event.target;
    if (!form || !form.getAttribute || form.getAttribute('action') !== '/mypuls/chatter/set_crypto') return;
    event.preventDefault();
    var entry = entries.find(function (item) { return item.edit && item.edit.contains(form); });
    var bouton = form.querySelector('.mp-save-btn');
    function finir() { if (bouton) { bouton.classList.remove('loading'); bouton.disabled = false; } }
    function signaler(texte, genre) { if (typeof window.showToast === 'function') window.showToast(texte, genre); else alert(texte); }
    var donnees = new FormData(form); donnees.set('ajax', '1');
    fetch('/mypuls/chatter/set_crypto', {method: 'POST', body: donnees, credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        finir();
        if (!j || !j.ok) { signaler('✕ ' + ((j && j.error) || 'Enregistrement refusé'), 'error'); return; }
        var champ = form.querySelector('input[name="crypto_address"]');
        if (champ) champ.value = j.address || '';
        var reseau = form.querySelector('select[name="crypto_network"]');
        if (reseau) reseau.setAttribute('data-saved', j.network || '');
        if (entry) {
          var fiche = (window.__mpCryptoData = window.__mpCryptoData || {})[entry.name] || (window.__mpCryptoData[entry.name] = {});
          fiche.type = j.type || ''; fiche.network = j.network || ''; fiche.address = j.address || '';
          if (j.qr && j.address) (window.__mpAdresseQr = window.__mpAdresseQr || {})[j.address] = j.qr;
          peindreAdresse(entry);
        }
        signaler('✓ Adresse enregistrée', 'success');
      })
      .catch(function (e) { finir(); signaler('✕ ' + e, 'error'); });
  }, true);
  // Cocher « Payé » met a jour le compte de la ligne Total.
  table.addEventListener('change', function (event) {
    if (event.target && event.target.classList && event.target.classList.contains('mp-paid-cb')) setTimeout(refresh, 0);
  });
  // Photos des models de la legende (rendues par le serveur) : si l'une ne
  // vient pas (cookie MyPuls mort), on remet la pastille de couleur a sa place.
  function photoManquante(img) {
    var pastille = el('span', 'mp-revenue-pastille');
    pastille.style.background = img.dataset.couleur || '#888';
    if (img.getAttribute('data-mp-avatar')) { img.style.display = 'none'; return; }   // en-tete : on la retire
    img.replaceWith(pastille);
  }
  (section || host).querySelectorAll('img[data-couleur]').forEach(function (img) {
    if (img.complete && !img.naturalWidth && img.currentSrc) photoManquante(img);
    else img.addEventListener('error', function () { photoManquante(img); });
  });
  peindreBoutons();
  applySegment(false);

  // Les deux lectures partent a l'ouverture de l'onglet Revenus, pas a chaque
  // page du site (voir quandOngletOuvert dans web_upload.py) : elles tiennent
  // un fil du serveur jusqu'a une minute.
  var adresseComplement = window.__mpComplementUrl, adressePosts = window.__mpPostsUrl;
  function aLOuverture(cle, fn) {
    if (typeof window.quandOngletOuvert === 'function') window.quandOngletOuvert('revenus', cle, fn);
    else fn();
  }
  // Le complement : lu apres la page. S'il echoue, les ventes et la paie
  // restent exactes ; seules les colonnes de comparaison affichent « — ».
  if (window.__mpComplementUrl) {
    aLOuverture('complement', function () { fetch(adresseComplement, {credentials:'same-origin'})
      .then(function (r) { return r.json().catch(function () { return {ok:false, erreurs:['Réponse illisible (HTTP ' + r.status + ')']}; }); })
      .then(function (j) {
        if (j && j.ok) complement = j; else complementErreur = ((j && j.erreurs) || ['réponse vide']).join(' · ');
        // Les photos Discord reverifiees pendant le complement : on repeint.
        if (j && j.discord) Object.keys(j.discord).forEach(function (nom) {
          discord[nom] = j.discord[nom];
          var e = entries.find(function (x) { return x.name === nom; });
          if (e && !e.orphan) peindrePhoto(e);
        });
      })
      .catch(function (e) { complementErreur = String(e); })
      .then(function () { entries.forEach(function (entry) { if (!entry.orphan) peindreSousLigne(entry); }); refresh(); }); });
  } else {
    complementErreur = 'adresse du complément absente';
  }
  if (window.__mpPostsUrl) {
    aLOuverture('posts', function () { fetch(adressePosts, {credentials:'same-origin'})
      .then(function (r) { return r.json().catch(function () { return {ok:false, erreurs:['Posts : réponse illisible (HTTP ' + r.status + ')']}; }); })
      .then(function (j) {
        posts = (j && j.posts) || null; postsPartiel = !!(j && j.partiel);
        postsErreur = ((j && j.erreurs) || []).join(' · ');
      })
      .catch(function (e) { postsErreur = 'Posts : ' + String(e); })
      .then(function () { postsLus = true; refresh(); }); });
  } else {
    postsLus = true;
  }
})();
