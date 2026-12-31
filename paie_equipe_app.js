/* ============================================================================
   Paie équipes — consomme /paieequipe/state
   Les membres viennent de MyPuls (pseudo + e-mail), leurs ventes aussi : rien
   à recopier. On choisit une quinzaine ou une période libre, on règle le %,
   le montant sort. Les équipes ne sont qu'un rangement.
   Fichier séparé (pas une chaîne Python). Actions par data-act + délégation.
   ========================================================================== */
(function () {
  'use strict';

  var CSS = [
    '#pe-root{color:#e8e8f0;font-size:13.5px}',
    '#pe-root .pe-card{background:#12121a;border:1px solid #2a2a35;border-radius:14px;padding:16px;margin:0 0 14px}',
    '#pe-root .pe-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}',
    '#pe-root .pe-muted{color:#8f8fa8;font-size:12px}',
    '#pe-root .pe-h{font-size:18px;font-weight:700;margin:0}',
    '#pe-root .pe-btn{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 12px;cursor:pointer;font-size:13px;font-weight:600}',
    '#pe-root .pe-btn:hover{border-color:#3b82f6}',
    '#pe-root .pe-btn.pri{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    '#pe-root .pe-btn.dng{color:#f87171}',
    '#pe-root .pe-btn.sm{padding:4px 9px;font-size:12px}',
    '#pe-root .pe-in{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 10px;font-size:13px}',
    '#pe-root .pe-chip{background:#1d1d28;border:1px solid #33333f;border-radius:999px;padding:5px 12px;cursor:pointer;font-size:12.5px;font-weight:600;color:#c8c8d8;display:inline-block}',
    '#pe-root .pe-chip.on{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    '#pe-root .pe-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:14px}',
    '#pe-root .pe-kpi{background:#12121a;border:1px solid #2a2a35;border-radius:14px;padding:14px}',
    '#pe-root .pe-kpi b{display:block;font-size:22px;margin-top:4px}',
    '#pe-root .pe-scroll{overflow-x:auto}',
    '#pe-root table{width:100%;border-collapse:collapse}',
    '#pe-root th{text-align:left;font-size:11.5px;color:#8f8fa8;font-weight:600;padding:8px 6px;border-bottom:1px solid #2a2a35;white-space:nowrap}',
    '#pe-root td{padding:8px 6px;border-bottom:1px solid #1f1f2a;vertical-align:middle}',
    '#pe-root td.num,#pe-root th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}',
    '#pe-root tr.pe-zero td{opacity:.55}',
    '#pe-root .pe-pay{font-weight:700;color:#4ade80}',
    '#pe-root .pe-name{font-weight:600}',
    '#pe-root .pe-calc{background:#0d0d16;border-radius:9px;padding:8px 12px;font-family:ui-monospace,Consolas,monospace;font-size:12px;color:#c8c8d8;line-height:1.7}',
    '#pe-root .pe-warn{background:rgba(250,204,21,.1);border:1px solid rgba(250,204,21,.35);color:#facc15;border-radius:10px;padding:8px 12px;margin:0 0 10px;font-size:12.5px}',
    '#pe-root .pe-err{background:rgba(248,113,113,.1);border:1px solid rgba(248,113,113,.35);color:#f87171;border-radius:10px;padding:8px 12px;margin:0 0 10px;font-size:12.5px}',
    '#pe-root .pe-tag{display:inline-block;border-radius:6px;padding:1px 7px;font-size:11px;font-weight:700;background:#1d1d28;color:#8f8fa8}',
    '#pe-root .pe-tag.ok{background:rgba(74,222,128,.14);color:#4ade80}',
    '#pe-root .pe-tag.of{background:rgba(56,189,248,.16);color:#38bdf8}',
    '#pe-root .pe-tag.mym{background:rgba(244,114,182,.16);color:#f472b6}',
    '#pe-root .pe-tag.ifw{background:rgba(167,139,250,.18);color:#a78bfa}',
    '#pe-root .pe-tabs{display:flex;gap:8px;margin:0 0 14px;flex-wrap:wrap}',
    '#pe-root .pe-tab{background:#12121a;border:1px solid #2a2a35;border-radius:12px;padding:10px 18px;cursor:pointer;font-weight:700;font-size:14px;color:#c8c8d8}',
    '#pe-root .pe-tab small{display:block;font-weight:500;font-size:11.5px;color:#8f8fa8;margin-top:2px}',
    '#pe-root .pe-tab.on{border-color:#3b82f6;box-shadow:0 0 0 1px #3b82f6 inset;color:#fff}',
    '#pe-root .pe-pick{max-height:260px;overflow:auto;margin-top:8px;border:1px solid #2a2a35;border-radius:10px}',
    '#pe-root .pe-pick div{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:7px 10px;border-bottom:1px solid #1f1f2a}',
    '#pe-modal{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:9999;display:flex;align-items:center;justify-content:center}',
    '#pe-modal .pe-box{background:#12121a;border:1px solid #2a2a35;border-radius:16px;padding:20px;width:min(600px,94vw);max-height:90vh;overflow:auto;color:#e8e8f0;font-size:13.5px}',
    '#pe-modal .pe-in{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 10px;font-size:13px}',
    '#pe-modal .pe-btn{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 12px;cursor:pointer;font-size:13px;font-weight:600}',
    '#pe-modal .pe-btn.pri{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    '#pe-modal .pe-btn.dng{color:#f87171}',
    '#pe-modal .pe-muted{color:#8f8fa8;font-size:12px}',
    '#pe-modal .pe-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}',
    /* thème clair */
    'body.light #pe-root{color:#1c1c1e}',
    'body.light #pe-root .pe-card,body.light #pe-root .pe-kpi,body.light #pe-modal .pe-box{background:#fff;border-color:rgba(60,60,67,.14);color:#1c1c1e}',
    'body.light #pe-root .pe-btn,body.light #pe-root .pe-in,body.light #pe-root .pe-chip,body.light #pe-modal .pe-btn,body.light #pe-modal .pe-in{background:#f2f2f7;border-color:rgba(60,60,67,.18);color:#1c1c1e}',
    'body.light #pe-root .pe-btn.pri,body.light #pe-root .pe-chip.on,body.light #pe-modal .pe-btn.pri{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    'body.light #pe-root .pe-btn.dng,body.light #pe-modal .pe-btn.dng{color:#b91c1c}',
    'body.light #pe-root .pe-muted,body.light #pe-root th,body.light #pe-modal .pe-muted{color:#5c5c66}',
    'body.light #pe-root th,body.light #pe-root .pe-pick{border-color:rgba(60,60,67,.14)}',
    'body.light #pe-root td,body.light #pe-root .pe-pick div{border-color:rgba(60,60,67,.08)}',
    'body.light #pe-root .pe-calc{background:#f2f2f7;color:#1c1c1e}',
    'body.light #pe-root .pe-pay{color:#15803d}',
    'body.light #pe-root .pe-warn{color:#a16207}',
    'body.light #pe-root .pe-err{color:#b91c1c}',
    'body.light #pe-root .pe-tag{background:#f2f2f7;color:#5c5c66}',
    'body.light #pe-root .pe-tag.ok{color:#15803d}',
    'body.light #pe-root .pe-tag.of{color:#0369a1}',
    'body.light #pe-root .pe-tag.mym{color:#be185d}',
    'body.light #pe-root .pe-tag.ifw{color:#6d28d9}',
    'body.light #pe-root .pe-tab{background:#fff;border-color:rgba(60,60,67,.14);color:#1c1c1e}',
    'body.light #pe-root .pe-tab small{color:#5c5c66}',
    'body.light #pe-root .pe-tab.on{border-color:#3b82f6;color:#1c1c1e}'
  ].join('\n');

  var S = { data: null, period: null, custom: null, libre: false,
            q: '', team: 'all', sellers: false, open: {}, pick: {},
            plat: 'all', mplat: 'all', na: false };

  function root() { return document.getElementById('pe-root'); }
  function esc(x) {
    return String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function r2(v) { return Math.round((v || 0) * 100) / 100; }
  function usd(v) {
    return '$' + r2(v).toLocaleString('fr-FR', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  }
  function eur(v) {
    return r2(v).toLocaleString('fr-FR', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' €';
  }
  var MOIS = ['', 'janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet',
              'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  function frDT(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || '');
    if (!m) return iso || '';
    return parseInt(m[3], 10) + ' ' + MOIS[parseInt(m[2], 10)] + ' ' + m[1] + ' à ' + m[4] + ':' + m[5];
  }
  function norm(s) {
    return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  }
  function toast(msg, type) {
    if (typeof showToast === 'function') showToast(msg, type || 'success');
    else if (type === 'error') alert(msg);
  }

  function post(url, data) {
    var body = new URLSearchParams();
    Object.keys(data || {}).forEach(function (k) {
      if (data[k] !== undefined && data[k] !== null) body.append(k, data[k]);
    });
    return fetch(url, {method: 'POST', body: body, credentials: 'same-origin',
                       headers: {'X-Requested-With': 'fetch'}})
      .then(function (r) {
        return r.json().catch(function () { return {ok: false, error: 'Réponse ' + r.status}; });
      })
      .then(function (d) {
        if (!d.ok) toast(d.error || 'Erreur', 'error');
        return d;
      });
  }

  function platTags(list) {
    return (list || []).map(function (k) {
      return ' <span class="pe-tag ' + k + '">' + (k === 'of' ? 'OF' : 'MyM') + '</span>';
    }).join('');
  }

  /* Paramètres de la période en cours : quinzaine OU plage libre. */
  function periodArgs() {
    if (S.custom) return {start: S.custom.start, end: S.custom.end};
    return S.period ? {period: S.period} : {};
  }

  function load(refresh) {
    var a = periodArgs(), q = [];
    Object.keys(a).forEach(function (k) { q.push(k + '=' + encodeURIComponent(a[k])); });
    if (refresh) q.push('refresh=1');
    if (S.plat !== 'all') q.push('plat=' + S.plat);
    if (!S.data) root().innerHTML = '<div class="pe-muted" style="padding:30px 0">Lecture des membres et des ventes dans MyPuls…</div>';
    return fetch('/paieequipe/state' + (q.length ? '?' + q.join('&') : ''), {credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) {
          if (S.data) { toast(d.error || 'Erreur', 'error'); return; }
          root().innerHTML = '<div class="pe-err">Erreur : ' + esc(d.error) + '</div>'; return;
        }
        S.data = d;
        if (!d.custom) { S.period = d.period; }
        render();
      })
      .catch(function (e) {
        if (S.data) toast('Erreur réseau : ' + e, 'error');
        else root().innerHTML = '<div class="pe-err">Erreur réseau : ' + esc(e) + '</div>';
      });
  }

  /* ───────────────────────────── rendu ───────────────────────────── */

  function teamName(id) {
    var t = (S.data.teams || []).filter(function (x) { return x.id === id; })[0];
    return t ? t.name : '';
  }

  function render() {
    var d = S.data, h = '';
    h += '<div class="pe-row" style="justify-content:space-between;margin-bottom:14px">' +
      '<div><p class="pe-h">Paie des équipes</p><div class="pe-muted">' +
      (d.full ? 'Membres et ventes lus dans MyPuls → conversion en dollars → % → montant à verser.'
              : 'Range dans ton équipe les membres MyPuls : cherche-les par pseudo ou e-mail.') +
      '</div></div><div class="pe-row">';
    if (d.full) {
      h += '<button class="pe-btn" data-act="refresh" title="Relire les membres et les ventes dans MyPuls">↻ Recalculer</button>' +
        '<button class="pe-btn" data-act="teams">Équipes</button>' +
        '<button class="pe-btn" data-act="settings">Réglages</button>';
    } else {
      h += '<button class="pe-btn pri" data-act="team-new">+ Nouvelle équipe</button>';
    }
    h += '</div></div>';

    var an = d.annuaire || {};
    if (!an.ok) {
      h += '<div class="pe-' + (an.stale ? 'warn' : 'err') + '">La liste des membres MyPuls (/users) ne répond pas : ' +
        esc(an.error || '') + '. ' + (an.stale ? 'Les pseudos affichés datent du dernier relevé réussi.'
          : 'Les membres sont affichés par leur e-mail, d’après leurs ventes.') + '</div>';
    }
    h += d.full ? renderFull() : renderManager();
    root().innerHTML = h;
    if (d.full) renderBody();
  }

  /* ----- vue paye (accès complet) ----- */

  function renderFull() {
    var d = S.data, rel = d.releve || {}, h = '';
    var isLibre = S.libre || d.custom;
    var np = rel.n_plat || {}, tt = (d.pay || {}).totals || {};
    function tab(k, nom, sous) {
      return '<div class="pe-tab' + (d.plat === k ? ' on' : '') + '" data-act="plat" data-plat="' + k + '">' + nom +
        '<small>' + sous + '</small></div>';
    }
    h += '<div class="pe-tabs">' +
      tab('all', 'Tout', (rel.n_ventes || 0) + ' vente(s) attribuées ou non') +
      tab('of', 'OnlyFans', (np.of || 0) + ' vente(s)' + (d.pay ? ' · ' + usd(tt.of_usd) + ' attribués à des membres' : '')) +
      tab('mym', 'MyM', (np.mym || 0) + ' vente(s)' + (d.pay ? ' · ' + usd(tt.mym_usd) + ' attribués à des membres' : '')) + '</div>';
    if (!d.plats_ok) h += '<div class="pe-warn">MyPuls n’a pas rendu la liste des créatrices : la plateforme de chaque vente est déduite de sa devise (dollars = OnlyFans, euros = MyM), et la section d’une plateforme ne montre que ceux qui y ont vendu.</div>';
    else if (rel.plat_devinee) h += '<div class="pe-warn" style="opacity:.85">' + rel.plat_devinee + ' vente(s) d’une créatrice absente de la liste MyPuls : classée(s) d’après leur devise.</div>';
    var opts = d.periods.map(function (p) {
      var tag = p.current ? ' — en cours' : (p.future ? ' — à venir' : ' — close');
      if (p.shifted) tag += ' (clôture décalée)';
      return '<option value="' + esc(p.key) + '"' + (!isLibre && p.key === d.period ? ' selected' : '') + '>' + esc(p.label) + tag + '</option>';
    }).join('');
    h += '<div class="pe-card"><div class="pe-row">' +
      '<span class="pe-muted">Période</span>' +
      '<select class="pe-in" data-act="period">' + opts +
      '<option value="__libre"' + (isLibre ? ' selected' : '') + '>Période libre (date et heure au choix)…</option></select>';
    if (isLibre) {
      var st = (S.custom ? S.custom.start : d.start.slice(0, 16)), en = (S.custom ? S.custom.end : d.now.slice(0, 16));
      h += '<span class="pe-muted">du</span><input class="pe-in" type="datetime-local" id="pe-c-start" value="' + esc(st) + '">' +
        '<span class="pe-muted">au</span><input class="pe-in" type="datetime-local" id="pe-c-end" value="' + esc(en) + '">' +
        '<button class="pe-btn pri" data-act="custom-go">Calculer</button>';
    } else if (rel && !rel.future) {
      h += '<button class="pe-btn sm" data-act="shift">Décaler la clôture</button>';
    }
    h += '</div>';

    var etat;
    if (rel.future) etat = 'Cette période n’a pas encore commencé.';
    else if (d.custom) etat = 'Période libre.';
    else if (!rel.closed) etat = 'Quinzaine en cours — les montants bougent jusqu’à la clôture.';
    else if (rel.frozen) etat = rel.definitif ? 'Quinzaine close depuis plus de 45 jours — relevé définitif.' : 'Quinzaine close — relue dans MyPuls toutes les 10 minutes, car MyPuls corrige encore des rattachements après la clôture.';
    else etat = 'Quinzaine close — relevé pas encore figé.';
    var rate = rel.rate || {};
    h += '<div class="pe-row" style="margin-top:12px;justify-content:space-between">' +
      '<div><b>Du ' + esc(frDT(d.start)) + ' au ' + esc(frDT(d.end)) + '</b>' +
      '<div class="pe-muted" style="margin-top:3px">' + etat +
      (rel.fetched_at ? ' Ventes lues le ' + esc(frDT(rel.fetched_at)) + ' (' + (rel.n_ventes || 0) + ' ventes).' : '') + '</div></div>' +
      '<div class="pe-row" style="gap:6px"><span class="pe-muted">1 € =</span>' +
      '<input class="pe-in" id="pe-rate" value="' + esc(rate.rate ? String(rate.rate).replace('.', ',') : '') + '" style="width:86px" title="Taux EUR → USD appliqué">' +
      '<span class="pe-muted">$</span><button class="pe-btn sm" data-act="rate-save">Appliquer</button>' +
      (rate.manual ? '<button class="pe-btn sm" data-act="rate-reset">Revenir au cours</button>' : '') +
      '<span class="pe-muted">' + esc(rate.source || '') + (rate.date ? ' — ' + esc(rate.date) : '') + '</span></div></div></div>';

    if (d.plat !== 'mym') h += renderInfloww();
    var rv = rel.revision;
    if (rv && rv.membres && rv.membres.length) {
      var noms = {};
      (d.pay && d.pay.rows || []).forEach(function (r) { noms[r.uid] = r.pseudo || r.email; });
      h += '<div class="pe-warn"><b>Le chatteur de certaines ventes a changé après la clôture</b> (entre le ' + esc(frDT(rv.avant)) + ' et le ' + esc(frDT(rv.vu)) + '). Les montants ci-dessous sont les nouveaux. Membres concernés : ' +
        rv.membres.map(function (m) {
          return esc(noms[m.uid] || m.pseudo || m.uid) + ' (' + m.n[0] + ' → ' + m.n[1] + ' vente(s))';
        }).join(', ') + '.</div>';
    }
    if (d.error_releve) h += '<div class="pe-err">MyPuls ne répond pas pour les ventes : ' + esc(d.error_releve) + '. Aucun montant n’est affiché plutôt qu’un faux zéro.</div>';
    if (rel.stale) h += '<div class="pe-warn">Relevé périmé : MyPuls n’a pas répondu (' + esc(rel.stale_error || '') + '). Chiffres du dernier relevé réussi.</div>';
    if (rel.tronque) h += '<div class="pe-warn">Relevé incomplet (trop de pages de ventes) : les totaux sont sous-évalués.</div>';
    if (rel.illisibles && rel.illisibles.n) h += '<div class="pe-warn">' + rel.illisibles.n + ' vente(s) avec une date illisible (' + eur(rel.illisibles.eur) + ' + ' + usd(rel.illisibles.usd) + ') : non payées.</div>';
    var na = rel.non_attribue || {};
    if (d.plat !== 'all') na = na[d.plat] || {};
    if (na.n) {
      h += '<div class="pe-warn" style="opacity:.9">' + na.n + ' vente(s) ' + (d.plat !== 'all' ? d.plats[d.plat] + ' ' : '') + 'que MyPuls n’attribue à aucun membre : ' + eur(na.eur) + ' + ' + usd(na.usd) + ' (brut). Elles ne sont payées à personne. ' +
        '<a href="#" data-act="na-toggle" style="color:inherit;font-weight:700">' + (S.na ? 'Masquer le détail ▴' : 'Voir le détail ▾') + '</a></div>';
      if (S.na) h += renderNA();
    }
    if (d.legacy && d.legacy.length) h += '<div class="pe-warn">Nom(s) saisis à la main avant la mise à jour et introuvables dans MyPuls : ' + esc(d.legacy.map(function (x) { return x.name; }).join(', ')) + '. Retrouve-les dans la liste ci-dessous et range-les dans leur équipe.</div>';

    if (!d.pay) return h;

    // Filtres : recherche + équipes
    h += '<div class="pe-card" style="padding:12px 16px"><div class="pe-row">' +
      '<input class="pe-in" id="pe-q" placeholder="Chercher un membre (pseudo ou e-mail)" value="' + esc(S.q) + '" style="flex:1;min-width:240px">' +
      '<label class="pe-row pe-muted" style="gap:6px;cursor:pointer"><input type="checkbox" data-act="sellers"' + (S.sellers ? ' checked' : '') + '> Seulement ceux qui ont vendu</label>' +
      '</div><div class="pe-row" style="margin-top:10px">' +
      '<span class="pe-chip' + (S.team === 'all' ? ' on' : '') + '" data-act="team-filter" data-team="all">Tous</span>';
    d.teams.forEach(function (t) {
      h += '<span class="pe-chip' + (S.team === t.id ? ' on' : '') + '" data-act="team-filter" data-team="' + esc(t.id) + '">' + esc(t.name) + '</span>';
    });
    h += '<span class="pe-chip' + (S.team === 'none' ? ' on' : '') + '" data-act="team-filter" data-team="none">Sans équipe</span>' +
      '</div></div><div id="pe-body"></div>';
    return h;
  }

  /* Comptes OnlyFans chattés dans Infloww : d'où viennent leurs chatteurs,
     et le recoupement avec ce que MyPuls voit du même compte. */
  function renderInfloww() {
    var ifw = (S.data.releve || {}).infloww;
    if (!ifw || !ifw.comptes) return '';
    var h = '';
    if (ifw.error && !ifw.comptes.some(function (c) { return c.etat === 'erreur'; }))
      h += '<div class="pe-err">Infloww n’a pas pu être lu (' + esc(ifw.error) + ') : les chatteurs payés sur Infloww ne sont pas comptés pour l’instant — « Recalculer » relit.</div>';
    ifw.comptes.forEach(function (c) {
      var nom = '<b>' + esc(c.nom) + '</b> (@' + esc(c.pseudo) + ')';
      if (c.etat === 'lu') {
        var ecart = Math.abs((c.usd || 0) - (c.mypuls_usd || 0)) >= 1;
        var ty = Object.keys(c.types || {}).sort(function (a, b) { return c.types[b].usd - c.types[a].usd; })
          .map(function (t) { return c.types[t].n + ' « ' + esc(t) + ' » (' + usd(c.types[t].usd) + ')'; }).join(', ');
        h += '<div class="pe-card" style="padding:10px 16px"><span class="pe-tag ifw">Infloww</span> ' + nom +
          ' — chatteurs lus dans Infloww : ' + c.n + ' vente(s), ' + usd(c.usd) + ' brut, ' + c.chatteurs + ' chatteur(s).' +
          (c.sans_n ? ' Dont ' + c.sans_n + ' vente(s) (' + usd(c.sans_usd) + ') sans chatteur dans Infloww : payées à personne.' : '') +
          '<div class="pe-muted" style="margin-top:4px">' +
          (c.seul ? 'Compte absent de MyPuls : ces ventes ne viennent que d’Infloww, sans seconde source pour les recouper.'
            : 'MyPuls voit sur ce compte ' + c.mypuls_n + ' vente(s), ' + usd(c.mypuls_usd) + ' brut' +
              (ecart ? ' — les deux sources ne donnent pas le même total : à regarder avant de payer.' : ' : les deux sources concordent.')) +
          (ty ? ' Par type : ' + ty + '.' : '') +
          (c.exclues ? ' ' + c.exclues + ' vente(s) remboursée(s), exclue(s).' : '') +
          (c.tronque ? ' Lecture Infloww incomplète.' : '') + '</div></div>';
      } else if (c.etat === 'illisible') {
        h += '<div class="pe-err"><b>' + esc(c.nom) + '</b> : la clé Infloww du site ne voit pas ce compte (@' + esc(c.pseudo) + '). Ses chatteurs ne sont pas comptés, et ses ' + c.mypuls_n + ' vente(s) restent sans membre.</div>';
      } else if (c.etat === 'erreur') {
        h += '<div class="pe-err"><b>' + esc(c.nom) + '</b> : Infloww n’a pas pu être lu (' + esc(c.erreur || '') + '). Ses chatteurs ne sont pas comptés pour l’instant — « Recalculer » relit.</div>';
      }
    });
    return h;
  }

  /* Détail des ventes sans membre : où (créatrice) et sur quoi (type). */
  function typeLabel(k) {
    var p = String(k).split('|');
    // MyPuls donne deja un libelle (« média privé », « pourboires ») : on le garde.
    if (p[1]) return p[1];
    return p[0] === 'ppv' ? 'média payant' : (p[0] === 'tip' ? 'pourboire' : p[0]);
  }
  /* Les méthodes d'attribution de MyPuls, en clair quand le sens est sûr ;
     sinon le mot de MyPuls tel quel, plutôt qu'une traduction inventée. */
  var METHODES = {'ppv_sender_notif': 'celui qui a envoyé le média payant',
                  'previous_message_sender': 'l’auteur du message précédent',
                  'forced (forcée à la main)': 'attribution forcée à la main', 'forced': 'attribution forcée'};
  function argent(e, u) {
    var out = [];
    if (e) out.push(eur(e));
    if (u) out.push(usd(u));
    return out.length ? out.join(' + ') : '—';
  }
  function pctOf(a, b) { return b ? Math.round(a * 100 / b) + ' %' : '—'; }

  function renderNA() {
    var d = S.data, det = (d.releve || {}).detail;
    if (!det) return '<div class="pe-card pe-muted">Détail indisponible pour ce relevé : clique sur « Recalculer ».</div>';
    var h = '';
    (d.plat === 'all' ? ['of', 'mym'] : [d.plat]).forEach(function (k) {
      var dp = det[k] || {}, crs = [], tn = 0, tna = 0;
      Object.keys(dp.creatrices || {}).forEach(function (id) {
        var c = dp.creatrices[id];
        if (c.infloww) { tn += c.n; return; }   // ses chatteurs sont lus dans Infloww
        tn += c.n; tna += c.na_n;
        crs.push({id: id, c: c});
      });
      if (!tna) return;
      crs.sort(function (a, b) { return (b.c.na_usd + b.c.na_eur) - (a.c.na_usd + a.c.na_eur); });
      h += '<div class="pe-card"><div style="font-weight:700;font-size:15px;margin-bottom:4px">' + esc(d.plats[k]) +
        ' — ' + tna + ' vente(s) sur ' + tn + ' sans membre (' + pctOf(tna, tn) + ')</div>' +
        '<div class="pe-muted" style="margin-bottom:10px">Montants bruts, tels que MyPuls les affiche. Triées par montant sans membre.</div>' +
        '<div class="pe-scroll"><table><tr><th>Créatrice</th><th class="num">Ventes</th><th class="num">Sans membre</th><th class="num">Part</th>' +
        '<th class="num">Montant sans membre</th><th class="num">Montant total</th><th>De quoi il s’agit</th><th class="num">Venues d’un message</th></tr>';
      crs.forEach(function (x) {
        var c = x.c;
        if (!c.na_n) return;
        var quoi = Object.keys(c.na_types || {}).map(function (t) { return c.na_types[t].n + ' ' + typeLabel(t); }).join(', ');
        h += '<tr><td class="pe-name">' + esc(c.name || ('créatrice ' + x.id)) + '</td><td class="num">' + c.n + '</td>' +
          '<td class="num">' + c.na_n + '</td><td class="num">' + pctOf(c.na_n, c.n) + '</td>' +
          '<td class="num" style="font-weight:700">' + argent(c.na_eur, c.na_usd) + '</td><td class="num">' + argent(c.eur, c.usd) + '</td>' +
          '<td class="pe-muted">' + esc(quoi) + '</td><td class="num">' + c.na_msg + ' sur ' + c.na_n + '</td></tr>';
      });
      var sansTrou = crs.filter(function (x) { return !x.c.na_n; }).length;
      h += '</table></div>' + (sansTrou ? '<div class="pe-muted" style="margin-top:8px">' + sansTrou + ' autre(s) créatrice(s) ' + esc(d.plats[k]) + ' : toutes leurs ventes ont un membre.</div>' : '');
      h += '<div class="pe-scroll" style="margin-top:14px"><table><tr><th>Type de vente</th><th class="num">Ventes</th><th class="num">Sans membre</th><th class="num">Part</th><th class="num">Montant sans membre</th></tr>';
      Object.keys(dp.types || {}).sort(function (a, b) { return dp.types[b].na_n - dp.types[a].na_n; }).forEach(function (t) {
        var b = dp.types[t];
        h += '<tr><td>' + esc(typeLabel(t)) + '</td><td class="num">' + b.n + '</td><td class="num">' + b.na_n + '</td><td class="num">' + pctOf(b.na_n, b.n) + '</td><td class="num">' + argent(b.na_eur, b.na_usd) + '</td></tr>';
      });
      h += '</table></div>';
      var ms = Object.keys(dp.methodes || {});
      if (ms.length) h += '<div class="pe-muted" style="margin-top:10px">Les ventes qui ont un membre lui sont rattachées par : ' +
        ms.sort(function (a, b) { return dp.methodes[b] - dp.methodes[a]; }).map(function (m) { return esc(METHODES[m] || ('« ' + m + ' »')) + ' (' + dp.methodes[m] + ')'; }).join(', ') + '.</div>';
      h += '</div>';
    });
    if (!h) return '';
    return h + '<div class="pe-muted" style="margin:-4px 0 14px">MyPuls ne liste ici que les médias payants et les pourboires, pas les abonnements. D’après sa documentation, un message « sans personne derrière » est un envoi de masse ou automatique, un chatteur IA, ou un message écrit hors MyPuls (directement dans l’application de la plateforme) : c’est l’origine la plus probable d’une vente sans membre, à vérifier créatrice par créatrice.</div>';
  }

  function visibleRows() {
    var q = norm(S.q.trim());
    return S.data.pay.rows.filter(function (r) {
      if (S.sellers && !r.n) return false;
      if (S.team === 'none' && r.team) return false;
      if (S.team !== 'all' && S.team !== 'none' && r.team !== S.team) return false;
      if (q) {
        var hay = norm(r.pseudo + ' ' + r.email + ' ' + (r.pseudos || []).join(' ') + ' ' + (r.comptes || []).join(' ') + (r.source === 'infloww' ? ' infloww' : ''));
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function pctControl(r) {
    var max = S.data.pct_list_max || 20, p = parseFloat(r.pct || 0), inList = false, o = '';
    for (var i = 1; i <= max; i++) {
      if (p === i) inList = true;
      o += '<option value="' + i + '"' + (p === i ? ' selected' : '') + '>' + i + ' %</option>';
    }
    // % jamais choisi et defaut a 0 : on invite a choisir, plutot qu'un « Autre… 0 » trompeur
    var vide = !inList && p === 0 && r.pct_defaut;
    var custom = !inList && !vide;
    if (vide) o = '<option value="" selected disabled>choisir le %</option>' + o;
    return '<div class="pe-row" style="gap:6px;flex-wrap:nowrap">' +
      '<select class="pe-in" data-act="pct-sel" data-uid="' + esc(r.uid) + '" style="padding:5px 8px"' +
      (r.pct_defaut ? ' title="% pas encore réglé pour ce membre : valeur par défaut"' : '') + '>' +
      o + '<option value="custom"' + (custom ? ' selected' : '') + '>Autre…</option></select>' +
      '<input class="pe-in" type="number" step="0.01" min="0" max="' + (S.data.pct_max || 100) + '" ' +
      'data-act="pct-in" data-uid="' + esc(r.uid) + '" value="' + esc(p) + '" ' +
      'style="width:74px;padding:5px 8px;' + (custom ? '' : 'display:none') + '" title="Pourcentage libre">' +
      (r.pct_defaut && !vide ? '<span class="pe-muted" title="Valeur par défaut, pas encore choisie pour ce membre">défaut</span>' : '') +
      '</div>';
  }

  function teamSelect(r) {
    var o = '<option value="">—</option>';
    S.data.teams.forEach(function (t) {
      o += '<option value="' + esc(t.id) + '"' + (r.team === t.id ? ' selected' : '') + '>' + esc(t.name) + '</option>';
    });
    return '<select class="pe-in" data-act="team-set" data-uid="' + esc(r.uid) + '" style="padding:5px 8px;max-width:150px">' + o + '</select>';
  }

  function renderBody() {
    var body = document.getElementById('pe-body');
    if (!body) return;
    var d = S.data, rows = visibleRows(), rel = d.releve || {};
    var sec = d.plat !== 'all';
    var canPay = !d.custom && rel.closed && !rel.stale && !sec;
    var net = 0, pay = 0, paid = 0, sellers = 0;
    rows.forEach(function (r) { net += r.net_usd; pay += r.pay; if (r.paid) paid += r.pay; if (r.n) sellers++; });
    var h = '<div class="pe-kpis">' +
      '<div class="pe-kpi"><span class="pe-muted">Membres affichés</span><b>' + rows.length + '</b><span class="pe-muted">' + sellers + ' ont vendu · ' + d.pay.totals.n_membres + ' au total</span></div>' +
      '<div class="pe-kpi"><span class="pe-muted">Ventes ' + (sec ? d.plats[d.plat] + ' ' : '') + '(en dollars' + (d.pay.base === 'after_fees' ? ', net' : ', brut') + ')</span><b>' + usd(net) + '</b>' +
      (sec ? '' : '<span class="pe-muted">OnlyFans ' + usd(rows.reduce(function (a, r) { return a + r.of_usd; }, 0)) + ' · MyM ' + usd(rows.reduce(function (a, r) { return a + r.mym_usd; }, 0)) + '</span>') + '</div>' +
      '<div class="pe-kpi"><span class="pe-muted">Total à verser</span><b class="pe-pay">' + usd(pay) + '</b></div>' +
      '<div class="pe-kpi"><span class="pe-muted">Déjà payé / reste</span><b>' + usd(paid) + '</b><span class="pe-muted">reste ' + usd(r2(pay - paid)) + '</span></div>' +
      '</div>';

    h += '<div class="pe-card"><div class="pe-row" style="justify-content:space-between;margin-bottom:8px">' +
      '<div class="pe-row"><span class="pe-muted">Mettre</span>' +
      '<input class="pe-in" id="pe-bulk" type="number" step="0.01" min="0" max="100" placeholder="%" style="width:70px;padding:5px 8px">' +
      '<span class="pe-muted">% aux ' + rows.length + ' membre(s) affichés</span>' +
      '<button class="pe-btn sm" data-act="bulk-pct">Appliquer</button></div>' +
      (canPay && rows.some(function (r) { return !r.paid && r.pay > 0; })
        ? '<button class="pe-btn pri sm" data-act="pay-all">Marquer payés les membres affichés</button>' : '') +
      '</div>';
    if (!rows.length) {
      body.innerHTML = h + '<div class="pe-muted">Aucun membre ne correspond.</div></div>';
      return;
    }
    h += '<div class="pe-scroll"><table><tr><th>Membre</th><th>Équipe</th><th class="num">Ventes</th><th class="num">En €</th><th class="num">En $</th>' +
      '<th class="num">Total en $</th><th>%</th><th class="num">À verser</th><th>Payé</th></tr>';
    rows.forEach(function (r) {
      var nom = r.pseudo || r.email || ('membre ' + r.uid);
      h += '<tr' + (r.n ? '' : ' class="pe-zero"') + '><td><a href="#" data-act="toggle-calc" data-uid="' + esc(r.uid) + '" style="color:inherit;text-decoration:none">' +
        (S.open[r.uid] ? '▾ ' : '▸ ') + '<span class="pe-name">' + esc(nom) + '</span></a>' + platTags(r.plats) +
        (r.source === 'infloww' ? ' <span class="pe-tag ifw">Infloww</span><div class="pe-muted" style="margin-left:14px">chatteur Infloww' + ((r.comptes || []).length ? ' · ' + esc(r.comptes.join(', ')) : '') + '</div>' : '') +
        (r.pseudo && r.email ? '<div class="pe-muted" style="margin-left:14px">' + esc(r.email) + '</div>' : '') +
        (r.connu ? '' : '<div class="pe-muted" style="margin-left:14px">n’est plus dans la liste MyPuls</div>') + '</td>' +
        '<td>' + teamSelect(r) + '</td>' +
        '<td class="num">' + r.n + '</td><td class="num">' + eur(r.eur) + '</td><td class="num">' + usd(r.usd) + '</td>' +
        '<td class="num">' + usd(r.net_usd) + '</td><td>' + (r.paid ? esc(String(r.pct).replace('.', ',')) + ' %' : pctControl(r)) + '</td>' +
        '<td class="num pe-pay">' + usd(r.pay) + (r.ecart ? '<div class="pe-muted" title="Écart entre ce qui a été payé et le calcul actuel">écart ' + usd(r.ecart) + '</div>' : '') + '</td>' +
        '<td>' + (r.paid ? '<span class="pe-tag ok" title="' + esc('par ' + (r.paid_by || '?') + ' le ' + frDT(r.paid_at)) + '">payé</span> <a href="#" class="pe-muted" data-act="unpay" data-uid="' + esc(r.uid) + '">annuler</a>'
          : (canPay && r.pay > 0 ? '<button class="pe-btn sm" data-act="pay" data-uid="' + esc(r.uid) + '">Marquer payé</button>'
            : (sec && r.paid_tout ? '<span class="pe-tag ok" title="Sa paie de la quinzaine est marquée payée dans « Tout »">payé</span>' : '<span class="pe-muted">—</span>'))) + '</td></tr>';
      if (S.open[r.uid]) h += '<tr><td colspan="9"><div class="pe-calc">' + (r.calc || []).map(esc).join('<br>') + '</div></td></tr>';
    });
    h += '</table></div>';
    if (sec) h += '<div class="pe-muted" style="margin-top:10px">Section ' + d.plats[d.plat] + ' : seulement les membres qui y travaillent ou y ont vendu, avec leurs seules ventes ' + d.plats[d.plat] + '. « Marquer payé » se fait dans « Tout » : une paie se marque une fois, sur le total.</div>';
    else if (d.custom) h += '<div class="pe-muted" style="margin-top:10px">« Marquer payé » se fait sur une quinzaine close, pas sur une période libre.</div>';
    body.innerHTML = h + '</div>';
  }

  /* ----- vue manager (rôle restreint) ----- */

  function renderManager() {
    var d = S.data, h = '';
    if (!d.teams.length) return '<div class="pe-card pe-muted">Aucune équipe pour l’instant. Crée la tienne avec « + Nouvelle équipe ».</div>';
    if (d.plats_ok) {
      h += '<div class="pe-row" style="margin-bottom:12px"><span class="pe-muted">Membres à proposer</span>' +
        [['all', 'Tous'], ['of', 'OnlyFans'], ['mym', 'MyM']].map(function (x) {
          return '<span class="pe-chip' + (S.mplat === x[0] ? ' on' : '') + '" data-act="mplat" data-plat="' + x[0] + '">' + x[1] + '</span>';
        }).join('') + '</div>';
    }
    d.teams.forEach(function (t) {
      var membres = d.directory.filter(function (m) { return m.team === t.id; });
      h += '<div class="pe-card"><div class="pe-row" style="justify-content:space-between;margin-bottom:10px">' +
        '<span style="font-weight:700;font-size:15px">' + esc(t.name) + ' <span class="pe-muted">· ' + membres.length + ' membre(s)</span></span>' +
        '<div class="pe-row"><button class="pe-btn sm" data-act="team-edit" data-team="' + esc(t.id) + '">Renommer</button>' +
        '<button class="pe-btn sm dng" data-act="team-del" data-team="' + esc(t.id) + '">Supprimer</button></div></div>' +
        '<div class="pe-row" style="margin-bottom:12px">' + (membres.length ? membres.map(function (m) {
          return '<span class="pe-chip" title="' + esc(m.email) + '">' + esc(m.pseudo || m.email) + platTags(m.plats) +
            ' <a href="#" data-act="member-del" data-uid="' + esc(m.uid) + '" style="color:inherit;opacity:.6;text-decoration:none;margin-left:4px">✕</a></span>';
        }).join('') : '<span class="pe-muted">Aucun membre.</span>') + '</div>' +
        '<input class="pe-in" data-role="pick" data-team="' + esc(t.id) + '" placeholder="Chercher un membre MyPuls (pseudo ou e-mail)" value="' + esc(S.pick[t.id] || '') + '" style="width:100%">' +
        '<div class="pe-pick" id="pe-pick-' + esc(t.id) + '">' + pickList(t.id) + '</div></div>';
    });
    return h;
  }

  function pickList(tid) {
    var q = norm((S.pick[tid] || '').trim());
    var list = S.data.directory.filter(function (m) {
      if (m.team === tid) return false;
      if (S.mplat !== 'all' && (m.plats || []).indexOf(S.mplat) === -1) return false;
      if (!q) return true;
      return norm(m.pseudo + ' ' + m.email + ' ' + (m.pseudos || []).join(' ')).indexOf(q) !== -1;
    });
    if (!list.length) return '<div><span class="pe-muted">Aucun membre MyPuls ne correspond.</span></div>';
    return list.slice(0, 60).map(function (m) {
      return '<div><span><span class="pe-name">' + esc(m.pseudo || m.email) + '</span>' + platTags(m.plats) +
        (m.pseudo ? ' <span class="pe-muted">' + esc(m.email) + '</span>' : '') + '</span>' +
        (m.team ? '<span class="pe-muted">déjà dans une équipe</span>'
          : '<button class="pe-btn sm" data-act="member-add" data-team="' + esc(tid) + '" data-uid="' + esc(m.uid) + '">+ Ajouter</button>') + '</div>';
    }).join('') + (list.length > 60 ? '<div><span class="pe-muted">… ' + (list.length - 60) + ' autres : précise la recherche.</span></div>' : '');
  }

  /* ───────────────────────────── modales ───────────────────────────── */

  function modal(html) {
    closeModal();
    var m = document.createElement('div');
    m.id = 'pe-modal';
    m.innerHTML = '<div class="pe-box">' + html + '</div>';
    m.addEventListener('click', function (e) {
      if (e.target === m || e.target.getAttribute('data-close') === '1') closeModal();
    });
    document.body.appendChild(m);
    return m;
  }
  function closeModal() { var m = document.getElementById('pe-modal'); if (m) m.remove(); }

  function cutRow(c) {
    var o = '<option value="last"' + (c.day === 'last' ? ' selected' : '') + '>dernier jour du mois</option>';
    for (var i = 1; i <= 28; i++) o += '<option value="' + i + '"' + (c.day === i ? ' selected' : '') + '>le ' + i + '</option>';
    return '<div class="pe-row pe-cut" style="margin-bottom:8px"><select class="pe-in pe-cut-day">' + o + '</select>' +
      '<span class="pe-muted">à</span><input class="pe-in pe-cut-time" type="time" value="' + esc(c.time) + '">' +
      '<button class="pe-btn" data-rm-cut="1">✕</button></div>';
  }

  function openSettings() {
    var st = S.data.settings, bases = st.bases || {};
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Réglages de la paye</div>' +
      '<div class="pe-muted" style="margin-bottom:14px">Les quinzaines se ferment à ces dates et heures, chaque mois (heure de Paris). La minute indiquée est incluse.</div>' +
      '<div id="pe-cuts">' + st.cutoffs.map(cutRow).join('') + '</div>' +
      '<button class="pe-btn" id="pe-add-cut" style="margin-bottom:16px">+ Ajouter une clôture</button>' +
      '<div style="font-weight:600;margin-bottom:6px">Le montant d’une vente est</div>' +
      '<select class="pe-in" id="pe-base" style="width:100%;margin-bottom:16px">' +
      Object.keys(bases).map(function (k) { return '<option value="' + esc(k) + '"' + (k === st.base ? ' selected' : '') + '>' + esc(bases[k]) + '</option>'; }).join('') +
      '</select><div style="font-weight:600;margin-bottom:6px">% par défaut d’un membre pas encore réglé</div>' +
      '<input class="pe-in" id="pe-defpct" type="number" step="0.01" min="0" max="100" value="' + esc(st.default_pct) + '" style="width:100px;margin-bottom:16px">' +
      '<div class="pe-row" style="justify-content:flex-end"><button class="pe-btn" data-close="1">Annuler</button>' +
      '<button class="pe-btn pri" id="pe-save-set">Enregistrer</button></div>');
    m.querySelector('#pe-add-cut').addEventListener('click', function () {
      m.querySelector('#pe-cuts').insertAdjacentHTML('beforeend', cutRow({day: 15, time: '23:59'}));
    });
    m.querySelector('#pe-cuts').addEventListener('click', function (e) {
      if (e.target.getAttribute('data-rm-cut')) e.target.closest('.pe-cut').remove();
    });
    m.querySelector('#pe-save-set').addEventListener('click', function () {
      var cuts = [];
      m.querySelectorAll('.pe-cut').forEach(function (r) {
        var dv = r.querySelector('.pe-cut-day').value;
        cuts.push({day: dv === 'last' ? 'last' : parseInt(dv, 10), time: r.querySelector('.pe-cut-time').value || '23:59'});
      });
      if (!cuts.length) { toast('Au moins une clôture', 'error'); return; }
      post('/paieequipe/pay/settings', {cutoffs: JSON.stringify(cuts), base: m.querySelector('#pe-base').value,
                                        default_pct: m.querySelector('#pe-defpct').value || '0'})
        .then(function (d) { if (d.ok) { closeModal(); toast('Réglages enregistrés'); if (!S.custom) S.period = null; load(); } });
    });
  }

  function openShift() {
    var d = S.data, p = d.periods.filter(function (x) { return x.key === d.period; })[0] || {};
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Décaler la clôture de cette quinzaine</div>' +
      '<div class="pe-muted" style="margin-bottom:12px">' + esc(d.label) + '. La quinzaine suivante commencera juste après. Seule cette quinzaine est touchée.</div>' +
      '<input class="pe-in" type="datetime-local" id="pe-shift-v" value="' + esc((d.end || '').slice(0, 16)) + '" style="width:100%;margin-bottom:14px">' +
      '<div class="pe-row" style="justify-content:flex-end">' +
      (p.shifted ? '<button class="pe-btn" id="pe-shift-reset">Revenir à la clôture réglée</button>' : '') +
      '<button class="pe-btn" data-close="1">Annuler</button><button class="pe-btn pri" id="pe-shift-ok">Enregistrer</button></div>');
    function go(val) {
      post('/paieequipe/pay/period_end', {period: d.period, end: val})
        .then(function (x) { if (x.ok) { closeModal(); toast('Clôture mise à jour'); load(); } });
    }
    m.querySelector('#pe-shift-ok').addEventListener('click', function () { go(m.querySelector('#pe-shift-v').value); });
    var rs = m.querySelector('#pe-shift-reset');
    if (rs) rs.addEventListener('click', function () { go(''); });
  }

  function openTeam(team) {
    var full = S.data.full;
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:12px">' + (team ? 'Modifier l’équipe' : 'Nouvelle équipe') + '</div>' +
      '<input class="pe-in" id="pe-team-name" placeholder="Nom de l’équipe" value="' + esc(team ? team.name : '') + '" style="width:100%;margin-bottom:10px">' +
      (full ? '<input class="pe-in" id="pe-team-mgr" placeholder="Manager (facultatif : son identifiant sur ce site)" value="' + esc(team ? (team.manager || '') : '') + '" style="width:100%;margin-bottom:14px">' : '') +
      '<div class="pe-row" style="justify-content:flex-end"><button class="pe-btn" data-close="1">Annuler</button><button class="pe-btn pri" id="pe-team-ok">Enregistrer</button></div>');
    m.querySelector('#pe-team-ok').addEventListener('click', function () {
      var data = {name: m.querySelector('#pe-team-name').value};
      if (team) data.id = team.id;
      var mg = m.querySelector('#pe-team-mgr');
      if (mg) data.manager = mg.value;
      post('/paieequipe/team/save', data).then(function (d) { if (d.ok) { closeModal(); load(); } });
    });
    m.querySelector('#pe-team-name').focus();
  }

  function openTeams() {
    var d = S.data;
    var counts = {};
    ((d.pay || {}).rows || []).forEach(function (r) { if (r.team) counts[r.team] = (counts[r.team] || 0) + 1; });
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Équipes</div>' +
      '<div class="pe-muted" style="margin-bottom:14px">Une équipe sert à regrouper des membres. Pour y mettre quelqu’un, choisis l’équipe dans la colonne « Équipe » de sa ligne.</div>' +
      (d.teams.length ? d.teams.map(function (t) {
        return '<div class="pe-row" style="justify-content:space-between;padding:8px 0;border-bottom:1px solid rgba(128,128,140,.2)">' +
          '<span><b>' + esc(t.name) + '</b> <span class="pe-muted">· ' + (counts[t.id] || 0) + ' membre(s)' + (t.manager ? ' · manager : ' + esc(t.manager) : '') + '</span></span>' +
          '<span class="pe-row"><button class="pe-btn" data-m-edit="' + esc(t.id) + '">Modifier</button>' +
          '<button class="pe-btn dng" data-m-del="' + esc(t.id) + '">Supprimer</button></span></div>';
      }).join('') : '<div class="pe-muted">Aucune équipe pour l’instant.</div>') +
      '<div class="pe-row" style="justify-content:flex-end;margin-top:16px"><button class="pe-btn" data-close="1">Fermer</button>' +
      '<button class="pe-btn pri" id="pe-m-new">+ Nouvelle équipe</button></div>');
    m.querySelector('#pe-m-new').addEventListener('click', function () { openTeam(null); });
    m.addEventListener('click', function (e) {
      var ed = e.target.getAttribute('data-m-edit'), del = e.target.getAttribute('data-m-del');
      if (ed) openTeam(d.teams.filter(function (t) { return t.id === ed; })[0]);
      if (del) deleteTeam(del);
    });
  }

  function deleteTeam(id) {
    if (!confirm('Supprimer l’équipe « ' + teamName(id) + ' » ? Ses membres restent dans la liste, sans équipe.')) return;
    post('/paieequipe/team/delete', {id: id}).then(function (d) {
      if (d.ok) { closeModal(); if (S.team === id) S.team = 'all'; load(); }
    });
  }

  /* ───────────────────────────── actions ───────────────────────────── */

  function savePct(uids, val) {
    post('/paieequipe/pay/pct', {uids: uids.join(','), pct: val})
      .then(function (d) { if (d.ok) { toast(d.n > 1 ? d.n + ' membres → ' + d.pct + ' %' : '% enregistré : ' + d.pct + ' %'); load(); } });
  }
  function setPaid(uids, paid) {
    post('/paieequipe/pay/paid', {period: S.data.period, uids: uids.join(','), paid: paid ? '1' : '0'})
      .then(function (d) { if (d.ok) load(); });
  }
  function saveRate(val) {
    var a = periodArgs(); a.rate = val;
    if (!a.period && !a.start) a.period = S.data.period;
    post('/paieequipe/pay/rate', a).then(function (d) { if (d.ok) { toast(val ? 'Taux appliqué' : 'Retour au cours'); load(); } });
  }

  function onClick(e) {
    var el = e.target.closest('[data-act]');
    if (!el || !root().contains(el)) return;
    if (el.tagName === 'SELECT' || el.tagName === 'INPUT') return;
    var act = el.getAttribute('data-act'), team = el.getAttribute('data-team'), uid = el.getAttribute('data-uid');
    e.preventDefault();
    if (act === 'refresh') { toast('Relecture des membres et des ventes MyPuls…'); load(true); }
    else if (act === 'settings') openSettings();
    else if (act === 'teams') openTeams();
    else if (act === 'shift') openShift();
    else if (act === 'team-new') openTeam(null);
    else if (act === 'team-edit') openTeam(S.data.teams.filter(function (t) { return t.id === team; })[0]);
    else if (act === 'team-del') deleteTeam(team);
    else if (act === 'team-filter') { S.team = team; render(); }
    else if (act === 'plat') { S.plat = el.getAttribute('data-plat'); load(); }
    else if (act === 'na-toggle') { S.na = !S.na; render(); }
    else if (act === 'mplat') { S.mplat = el.getAttribute('data-plat'); render(); }
    else if (act === 'toggle-calc') { S.open[uid] = !S.open[uid]; renderBody(); }
    else if (act === 'custom-go') {
      var a = document.getElementById('pe-c-start').value, b = document.getElementById('pe-c-end').value;
      if (!a || !b) { toast('Choisis un début et une fin (date et heure)', 'error'); return; }
      S.custom = {start: a, end: b}; S.libre = true;
      load();
    }
    else if (act === 'rate-save') {
      var v = document.getElementById('pe-rate').value.trim();
      if (!v) { toast('Écris un taux, par exemple 1,0842', 'error'); return; }
      saveRate(v);
    }
    else if (act === 'rate-reset') saveRate('');
    else if (act === 'bulk-pct') {
      var bv = document.getElementById('pe-bulk').value, rows = visibleRows().filter(function (r) { return !r.paid; });
      if (bv === '') { toast('Écris le % à appliquer', 'error'); return; }
      if (!rows.length) return;
      if (rows.length > 1 && !confirm('Mettre ' + bv + ' % à ' + rows.length + ' membres ?')) return;
      savePct(rows.map(function (r) { return r.uid; }), bv);
    }
    else if (act === 'pay') setPaid([uid], true);
    else if (act === 'unpay') setPaid([uid], false);
    else if (act === 'pay-all') {
      var rs = visibleRows().filter(function (r) { return !r.paid && r.pay > 0; });
      if (rs.length && confirm('Marquer ' + rs.length + ' membre(s) comme payés pour cette quinzaine ?')) {
        setPaid(rs.map(function (r) { return r.uid; }), true);
      }
    }
    else if (act === 'member-add') {
      post('/paieequipe/team/member_add', {team: team, uid: uid}).then(function (d) { if (d.ok) load(); });
    }
    else if (act === 'member-del') {
      post('/paieequipe/team/member_remove', {uid: uid}).then(function (d) { if (d.ok) load(); });
    }
  }

  function onChange(e) {
    var el = e.target, act = el.getAttribute && el.getAttribute('data-act');
    if (!act || !root().contains(el)) return;
    var uid = el.getAttribute('data-uid');
    if (act === 'period') {
      if (el.value === '__libre') { S.libre = true; render(); }
      else { S.libre = false; S.custom = null; S.period = el.value; load(); }
    }
    else if (act === 'sellers') { S.sellers = el.checked; renderBody(); }
    else if (act === 'pct-sel') {
      var inp = el.parentNode.querySelector('input[data-act="pct-in"]');
      if (el.value === 'custom') { inp.style.display = ''; inp.focus(); inp.select(); }
      else { inp.style.display = 'none'; savePct([uid], el.value); }
    }
    else if (act === 'pct-in') { if (el.value !== '') savePct([uid], el.value); }
    else if (act === 'team-set') {
      if (el.value) post('/paieequipe/team/member_add', {team: el.value, uid: uid}).then(function (d) { if (d.ok) load(); });
      else post('/paieequipe/team/member_remove', {uid: uid}).then(function (d) { if (d.ok) load(); });
    }
  }

  function onInput(e) {
    var el = e.target;
    if (el.id === 'pe-q') { S.q = el.value; renderBody(); }
    else if (el.getAttribute && el.getAttribute('data-role') === 'pick') {
      var tid = el.getAttribute('data-team');
      S.pick[tid] = el.value;
      var box = document.getElementById('pe-pick-' + tid);
      if (box) box.innerHTML = pickList(tid);
    }
  }

  function onKey(e) {
    if (e.key !== 'Enter') return;
    var id = e.target.id;
    if (id === 'pe-rate') { e.preventDefault(); root().querySelector('[data-act="rate-save"]').click(); }
    else if (id === 'pe-bulk') { e.preventDefault(); root().querySelector('[data-act="bulk-pct"]').click(); }
    else if (id === 'pe-c-start' || id === 'pe-c-end') { e.preventDefault(); root().querySelector('[data-act="custom-go"]').click(); }
  }

  function init() {
    var r = root();
    if (!r || r.getAttribute('data-pe-init')) return;
    r.setAttribute('data-pe-init', '1');
    if (!document.getElementById('pe-css')) {
      var st = document.createElement('style');
      st.id = 'pe-css';
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    r.addEventListener('click', onClick);
    r.addEventListener('change', onChange);
    r.addEventListener('input', onInput);
    r.addEventListener('keydown', onKey);
    // Lue a l'ouverture de l'onglet, pas a chaque page du site (voir
    // quandOngletOuvert dans web_upload.py). Hors de cette page : tout de suite.
    var lire = function () { load(); };
    if (typeof window.quandOngletOuvert === 'function') window.quandOngletOuvert('paieequipe', 'etat', lire);
    else lire();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
