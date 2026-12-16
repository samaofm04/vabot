/* ============================================================================
   Paie équipes — paie par quinzaine, par équipe (consomme /paieequipe/state)
   Fichier séparé (pas une chaîne Python) : aucune apostrophe à échapper.
   Toutes les actions passent par data-act + délégation : pas d'onclick inline.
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
    '#pe-root .pe-in,#pe-root select.pe-in{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 10px;font-size:13px}',
    '#pe-root .pe-chip{background:#1d1d28;border:1px solid #33333f;border-radius:999px;padding:5px 12px;cursor:pointer;font-size:12.5px;font-weight:600;color:#c8c8d8}',
    '#pe-root .pe-chip.on{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    '#pe-root .pe-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:14px}',
    '#pe-root .pe-kpi{background:#12121a;border:1px solid #2a2a35;border-radius:14px;padding:14px}',
    '#pe-root .pe-kpi b{display:block;font-size:22px;margin-top:4px}',
    '#pe-root table{width:100%;border-collapse:collapse}',
    '#pe-root th{text-align:left;font-size:11.5px;color:#8f8fa8;font-weight:600;padding:8px 6px;border-bottom:1px solid #2a2a35;white-space:nowrap}',
    '#pe-root td{padding:8px 6px;border-bottom:1px solid #1f1f2a;vertical-align:middle}',
    '#pe-root td.num,#pe-root th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}',
    '#pe-root .pe-pay{font-weight:700;color:#4ade80}',
    '#pe-root .pe-calc{background:#0d0d16;border-radius:9px;padding:8px 12px;font-family:ui-monospace,Consolas,monospace;font-size:12px;color:#c8c8d8;line-height:1.7}',
    '#pe-root .pe-warn{background:rgba(250,204,21,.1);border:1px solid rgba(250,204,21,.35);color:#facc15;border-radius:10px;padding:8px 12px;margin:0 0 10px;font-size:12.5px}',
    '#pe-root .pe-err{background:rgba(248,113,113,.1);border:1px solid rgba(248,113,113,.35);color:#f87171;border-radius:10px;padding:8px 12px;margin:0 0 10px;font-size:12.5px}',
    '#pe-root .pe-tag{display:inline-block;border-radius:6px;padding:1px 7px;font-size:11px;font-weight:700;background:#1d1d28;color:#8f8fa8}',
    '#pe-root .pe-tag.ok{background:rgba(74,222,128,.14);color:#4ade80}',
    '#pe-root .pe-tag.no{background:rgba(248,113,113,.14);color:#f87171}',
    '#pe-modal{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:9999;display:flex;align-items:center;justify-content:center}',
    '#pe-modal .pe-box{background:#12121a;border:1px solid #2a2a35;border-radius:16px;padding:20px;width:min(560px,94vw);max-height:90vh;overflow:auto;color:#e8e8f0}',
    '#pe-modal .pe-in{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 10px;font-size:13px}',
    '#pe-modal .pe-btn{background:#1d1d28;border:1px solid #33333f;color:#e8e8f0;border-radius:9px;padding:7px 12px;cursor:pointer;font-size:13px;font-weight:600}',
    '#pe-modal .pe-btn.pri{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    '#pe-modal .pe-muted{color:#8f8fa8;font-size:12px}',
    /* thème clair : même structure, teintes claires */
    'body.light #pe-root{color:#1c1c1e}',
    'body.light #pe-root .pe-card,body.light #pe-root .pe-kpi,body.light #pe-modal .pe-box{background:#fff;border-color:rgba(60,60,67,.14);color:#1c1c1e}',
    'body.light #pe-root .pe-btn,body.light #pe-root .pe-in,body.light #pe-root .pe-chip,body.light #pe-modal .pe-btn,body.light #pe-modal .pe-in{background:#f2f2f7;border-color:rgba(60,60,67,.18);color:#1c1c1e}',
    'body.light #pe-root .pe-btn.pri,body.light #pe-root .pe-chip.on,body.light #pe-modal .pe-btn.pri{background:#3b82f6;border-color:#3b82f6;color:#fff}',
    'body.light #pe-root .pe-muted,body.light #pe-root th,body.light #pe-modal .pe-muted{color:#5c5c66}',
    'body.light #pe-root th{border-color:rgba(60,60,67,.14)}',
    'body.light #pe-root td{border-color:rgba(60,60,67,.08)}',
    'body.light #pe-root .pe-calc{background:#f2f2f7;color:#1c1c1e}',
    'body.light #pe-root .pe-pay{color:#15803d}',
    'body.light #pe-root .pe-warn{color:#a16207}',
    'body.light #pe-root .pe-tag{background:#f2f2f7;color:#5c5c66}',
    'body.light #pe-root .pe-tag.ok{color:#15803d}',
    'body.light #pe-root .pe-tag.no{color:#b91c1c}'
  ].join('\n');

  var S = { data: null, period: null, team: 'all', open: {}, names: [], namesInfo: null };

  function root() { return document.getElementById('pe-root'); }
  function esc(x) {
    return String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function usd(v) {
    return '$' + (Math.round((v || 0) * 100) / 100).toLocaleString('fr-FR', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  }
  function eur(v) {
    return (Math.round((v || 0) * 100) / 100).toLocaleString('fr-FR', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' €';
  }
  var MOIS = ['', 'janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet',
              'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  function frDT(iso) {
    if (!iso) return '';
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
    if (!m) return iso;
    return parseInt(m[3], 10) + ' ' + MOIS[parseInt(m[2], 10)] + ' ' + m[1] + ' à ' + m[4] + ':' + m[5];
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

  function load(refresh) {
    var q = [];
    if (S.period) q.push('period=' + encodeURIComponent(S.period));
    if (refresh) q.push('refresh=1');
    if (!S.data) root().innerHTML = '<div class="pe-muted" style="padding:30px 0">Chargement…</div>';
    return fetch('/paieequipe/state' + (q.length ? '?' + q.join('&') : ''), {credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) { root().innerHTML = '<div class="pe-err">Erreur : ' + esc(d.error) + '</div>'; return; }
        S.data = d; S.period = d.period;
        render();
      })
      .catch(function (e) { root().innerHTML = '<div class="pe-err">Erreur réseau : ' + esc(e) + '</div>'; });
  }

  function loadNames() {
    fetch('/paieequipe/chatters', {credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (d) { if (d.ok) { S.names = d.names || []; S.namesInfo = d; fillDatalist(); } })
      .catch(function () {});
  }
  function fillDatalist() {
    var dl = document.getElementById('pe-names');
    if (!dl) return;
    dl.innerHTML = S.names.map(function (n) { return '<option value="' + esc(n) + '">'; }).join('');
    var info = document.getElementById('pe-names-info');
    if (info && S.namesInfo) {
      var src = S.namesInfo.sources || {};
      info.textContent = S.names.length + ' membre(s) MyPuls détecté(s) : ' + (src.ventes || 0) +
        ' par leurs ventes des 3 dernières quinzaines, ' + (src.revenus || 0) + ' déjà connus de la page Revenus.' +
        ((S.namesInfo.errors || []).length ? ' Attention : ' + S.namesInfo.errors.join(' ; ') : '') +
        ' Tape le début d’un nom dans « Nom du membre » pour les voir.';
    }
  }

  /* ───────────────────────────── rendu ───────────────────────────── */

  function periodOptions() {
    return S.data.periods.map(function (p) {
      var tag = p.current ? ' — en cours' : (p.future ? ' — à venir' : ' — close');
      if (p.shifted) tag += ' (clôture décalée)';
      return '<option value="' + esc(p.key) + '"' + (p.key === S.period ? ' selected' : '') + '>' +
        esc(p.label) + tag + '</option>';
    }).join('');
  }
  function curPeriod() {
    var k = S.period;
    return S.data.periods.filter(function (p) { return p.key === k; })[0] || {};
  }

  function pctControl(team, m) {
    var max = S.data.pct_list_max || 20, p = parseFloat(m.pct || 0), inList = false, o = '';
    for (var i = 1; i <= max; i++) {
      if (p === i) inList = true;
      o += '<option value="' + i + '"' + (p === i ? ' selected' : '') + '>' + i + ' %</option>';
    }
    var custom = !inList;
    return '<div class="pe-row" style="gap:6px;flex-wrap:nowrap">' +
      '<select class="pe-in" data-act="pct-sel" data-team="' + esc(team.id) + '" data-name="' + esc(m.name) + '" style="padding:5px 8px">' +
      o + '<option value="custom"' + (custom ? ' selected' : '') + '>Autre…</option></select>' +
      '<input class="pe-in" type="number" step="0.01" min="0" max="' + (S.data.pct_max || 100) + '" ' +
      'data-act="pct-in" data-team="' + esc(team.id) + '" data-name="' + esc(m.name) + '" value="' + esc(p) + '" ' +
      'style="width:78px;padding:5px 8px;' + (custom ? '' : 'display:none') + '" title="Pourcentage libre">' +
      '</div>';
  }

  function render() {
    var d = S.data, h = '';
    h += '<div class="pe-row" style="justify-content:space-between;margin-bottom:14px">' +
      '<div><p class="pe-h">Paie des équipes</p><div class="pe-muted">' +
      (d.full ? 'Net produit par membre → conversion en dollars → % → montant à verser.'
              : 'Ajoute ici les membres de ton équipe, avec leur nom exact dans MyPuls.') +
      '</div></div><div class="pe-row">';
    if (d.full) {
      h += '<select class="pe-in" data-act="period">' + periodOptions() + '</select>' +
        '<button class="pe-btn" data-act="refresh" title="Relire les ventes MyPuls">↻ Recalculer</button>' +
        '<button class="pe-btn" data-act="settings">Réglages</button>';
    }
    h += '<button class="pe-btn pri" data-act="team-new">+ Nouvelle équipe</button></div></div>';
    h += '<datalist id="pe-names"></datalist><div id="pe-names-info" class="pe-muted" style="margin:-6px 0 12px"></div>';

    if (d.full) h += renderPay();
    else h += d.teams.length ? d.teams.map(renderTeamLight).join('')
      : '<div class="pe-card pe-muted">Aucune équipe pour l’instant. Crée la tienne avec « + Nouvelle équipe ».</div>';

    root().innerHTML = h;
    fillDatalist();
  }

  function renderPay() {
    var d = S.data, h = '', p = curPeriod(), rel = d.releve || {};
    // État de la quinzaine
    var etat;
    if (p.future) etat = 'Commence le ' + esc(frDT(p.start));
    else if (!p.closed) etat = 'En cours — clôture le <b>' + esc(frDT(p.end)) + '</b>. Les montants bougent jusque-là.';
    else if (rel.frozen) etat = 'Close le ' + esc(frDT(p.end)) + ' — paye figée (relevé du ' + esc(frDT(rel.fetched_at)) + ').';
    else etat = 'Close le ' + esc(frDT(p.end)) + ' — relevé pas encore figé.';
    var rate = rel.rate || {};
    h += '<div class="pe-card"><div class="pe-row" style="justify-content:space-between">' +
      '<div>' + etat + '<div class="pe-muted" style="margin-top:3px">Du ' + esc(frDT(p.start)) + ' au ' + esc(frDT(p.end)) +
      ' · base : ' + esc((d.settings.bases || {})[d.settings.base] || d.settings.base) + '</div></div>' +
      '<div class="pe-row"><span class="pe-muted">1 € = $' + esc(rate.rate ? String(rate.rate).replace('.', ',') : '—') +
      ' (' + esc(rate.source || '') + (rate.date ? ' du ' + esc(rate.date) : '') + ')</span>' +
      (rel.frozen ? '<button class="pe-btn sm" data-act="rate">Changer le taux</button>' : '') +
      (!p.future ? '<button class="pe-btn sm" data-act="shift">Décaler la clôture</button>' : '') +
      '</div></div></div>';

    if (d.error_releve) h += '<div class="pe-err">MyPuls indisponible : ' + esc(d.error_releve) + '. Aucun montant n’est affiché plutôt qu’un faux zéro.</div>';
    if (rel.stale) h += '<div class="pe-warn">Relevé périmé : MyPuls n’a pas répondu (' + esc(rel.stale_error || '') + '). Chiffres du dernier relevé réussi.</div>';
    if (rel.tronque) h += '<div class="pe-warn">Relevé incomplet (trop de pages de ventes) : les totaux sont sous-évalués. La paye n’a pas été figée.</div>';
    if (rel.illisibles && rel.illisibles.n) h += '<div class="pe-warn">' + rel.illisibles.n + ' vente(s) avec une date illisible (' + eur(rel.illisibles.eur) + ' + ' + usd(rel.illisibles.usd) + ') : non payées, à rattacher à la main.</div>';
    if (rel.non_attribue && rel.non_attribue.n) h += '<div class="pe-warn" style="opacity:.85">' + rel.non_attribue.n + ' vente(s) attribuées à personne dans MyPuls (« Indéterminé ») : ' + eur(rel.non_attribue.eur) + ' + ' + usd(rel.non_attribue.usd) + '. Elles ne sont payées à personne.</div>';

    var pay = d.pay;
    if (!pay) return h + renderTeamsNoPay();

    var t = pay.totals;
    h += '<div class="pe-kpis">' +
      '<div class="pe-kpi"><span class="pe-muted">Net produit (équipes)</span><b>' + usd(t.net_usd) + '</b></div>' +
      '<div class="pe-kpi"><span class="pe-muted">Total à verser</span><b class="pe-pay">' + usd(t.pay) + '</b></div>' +
      '<div class="pe-kpi"><span class="pe-muted">Déjà payé</span><b>' + usd(t.paid) + '</b></div>' +
      '<div class="pe-kpi"><span class="pe-muted">Reste à payer</span><b>' + usd(Math.round((t.pay - t.paid) * 100) / 100) + '</b></div>' +
      '</div>';

    // Choix de l'équipe
    h += '<div class="pe-row" style="margin-bottom:12px"><span class="pe-chip' + (S.team === 'all' ? ' on' : '') + '" data-act="team-filter" data-team="all">Toutes</span>';
    pay.teams.forEach(function (tm) {
      h += '<span class="pe-chip' + (S.team === tm.id ? ' on' : '') + '" data-act="team-filter" data-team="' + esc(tm.id) + '">' + esc(tm.name) + '</span>';
    });
    h += '</div>';

    var teamsById = {};
    d.teams.forEach(function (x) { teamsById[x.id] = x; });
    pay.teams.forEach(function (tm) {
      if (S.team !== 'all' && S.team !== tm.id) return;
      h += renderTeamPay(tm, teamsById[tm.id] || {members: []}, p);
    });
    if (!pay.teams.length) h += '<div class="pe-card pe-muted">Aucune équipe. Crée-en une, ou laisse chaque manager créer la sienne.</div>';

    if (pay.unassigned && pay.unassigned.length) {
      h += '<div class="pe-card"><div style="font-weight:700;margin-bottom:4px">Ont vendu sans être dans une équipe (' + pay.unassigned.length + ')</div>' +
        '<div class="pe-muted" style="margin-bottom:10px">Personne ne doit être oublié : ajoute-les à leur équipe.</div><table><tr><th>Nom MyPuls</th><th class="num">Ventes</th><th class="num">Net en $</th><th>Ajouter à</th></tr>';
      pay.unassigned.forEach(function (u) {
        h += '<tr><td>' + esc(u.name) + '</td><td class="num">' + u.n + '</td><td class="num">' + usd(u.net_usd) + '</td><td>' +
          (d.teams.length ? '<select class="pe-in" data-act="assign" data-name="' + esc(u.name) + '" style="padding:4px 8px"><option value="">—</option>' +
            d.teams.map(function (x) { return '<option value="' + esc(x.id) + '">' + esc(x.name) + '</option>'; }).join('') + '</select>' : '') +
          '</td></tr>';
      });
      h += '</table></div>';
    }
    return h;
  }

  function teamHead(team, extra) {
    return '<div class="pe-row" style="justify-content:space-between;margin-bottom:10px">' +
      '<div><span style="font-weight:700;font-size:15px">' + esc(team.name) + '</span> ' +
      '<span class="pe-muted">· manager : ' + esc(team.manager || '—') + '</span>' + (extra || '') + '</div>' +
      '<div class="pe-row">' +
      '<input class="pe-in" list="pe-names" placeholder="Nom du membre dans MyPuls" data-team="' + esc(team.id) + '" data-role="add-name" style="width:220px">' +
      '<button class="pe-btn sm" data-act="member-add" data-team="' + esc(team.id) + '">+ Ajouter</button>' +
      '<button class="pe-btn sm" data-act="team-edit" data-team="' + esc(team.id) + '">Renommer</button>' +
      '<button class="pe-btn sm dng" data-act="team-del" data-team="' + esc(team.id) + '">Supprimer</button>' +
      '</div></div>';
  }

  function renderTeamPay(tm, team, p) {
    var canPay = p.closed && !(S.data.releve || {}).stale;
    var h = '<div class="pe-card">' + teamHead({id: tm.id, name: tm.name, manager: tm.manager},
      ' <span class="pe-muted">· net ' + usd(tm.totals.net_usd) + ' · à verser <b class="pe-pay">' + usd(tm.totals.pay) + '</b></span>');
    if (!tm.rows.length) return h + '<div class="pe-muted">Aucun membre.</div></div>';
    h += '<table><tr><th>Membre</th><th class="num">Ventes</th><th class="num">Net €</th><th class="num">Net $</th>' +
      '<th class="num">Total en $</th><th>%</th><th class="num">À verser</th><th>Payé</th><th></th></tr>';
    var pcts = {};
    (team.members || []).forEach(function (m) { pcts[m.name.toLowerCase()] = m; });
    tm.rows.forEach(function (r) {
      var key = tm.id + '|' + r.name, m = pcts[r.name.toLowerCase()] || {name: r.name, pct: r.pct};
      h += '<tr><td><a href="#" data-act="toggle-calc" data-key="' + esc(key) + '" style="color:inherit;text-decoration:none">' +
        (S.open[key] ? '▾ ' : '▸ ') + esc(r.name) + '</a>' +
        (r.found ? '' : ' <span class="pe-tag no" title="Aucune vente à ce nom dans MyPuls sur la période : vérifier l’orthographe">introuvable</span>') + '</td>' +
        '<td class="num">' + r.n + '</td><td class="num">' + eur(r.eur) + '</td><td class="num">' + usd(r.usd) + '</td>' +
        '<td class="num">' + usd(r.net_usd) + '</td><td>' + (r.paid ? esc(r.pct) + ' %' : pctControl({id: tm.id}, m)) + '</td>' +
        '<td class="num pe-pay">' + usd(r.pay) + (r.ecart ? '<div class="pe-muted" title="Écart entre ce qui a été payé et le calcul actuel">écart ' + usd(r.ecart) + '</div>' : '') + '</td>' +
        '<td>' + (r.paid ? '<span class="pe-tag ok" title="' + esc('par ' + (r.paid_by || '?') + ' le ' + frDT(r.paid_at)) + '">payé</span> <a href="#" class="pe-muted" data-act="unpay" data-team="' + esc(tm.id) + '" data-name="' + esc(r.name) + '">annuler</a>'
          : (canPay ? '<button class="pe-btn sm" data-act="pay" data-team="' + esc(tm.id) + '" data-name="' + esc(r.name) + '">Marquer payé</button>' : '<span class="pe-muted">—</span>')) + '</td>' +
        '<td><a href="#" class="pe-muted" data-act="member-del" data-team="' + esc(tm.id) + '" data-name="' + esc(r.name) + '" title="Retirer de l’équipe">✕</a></td></tr>';
      if (S.open[key]) {
        h += '<tr><td colspan="9"><div class="pe-calc">' + r.calc.map(esc).join('<br>') + '</div></td></tr>';
      }
    });
    h += '</table>';
    if (canPay && tm.rows.some(function (r) { return !r.paid; })) {
      h += '<div style="margin-top:10px;text-align:right"><button class="pe-btn pri sm" data-act="pay-team" data-team="' + esc(tm.id) + '">Marquer toute l’équipe payée</button></div>';
    }
    return h + '</div>';
  }

  function renderTeamsNoPay() {
    return S.data.teams.map(function (t) {
      return '<div class="pe-card">' + teamHead(t) + membersList(t) + '</div>';
    }).join('');
  }

  function membersList(t) {
    if (!t.members.length) return '<div class="pe-muted">Aucun membre.</div>';
    return '<div class="pe-row">' + t.members.map(function (m) {
      return '<span class="pe-chip">' + esc(m.name) +
        ' <a href="#" data-act="member-del" data-team="' + esc(t.id) + '" data-name="' + esc(m.name) + '" style="color:inherit;opacity:.6;text-decoration:none;margin-left:4px">✕</a></span>';
    }).join('') + '</div>';
  }

  function renderTeamLight(t) {
    return '<div class="pe-card">' + teamHead(t) + membersList(t) + '</div>';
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
      '<button class="pe-btn" data-close="0" data-rm-cut="1">✕</button></div>';
  }

  function openSettings() {
    var st = S.data.settings, bases = st.bases || {};
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Réglages de la paye</div>' +
      '<div class="pe-muted" style="margin-bottom:14px">Les quinzaines se ferment à ces dates et heures, chaque mois (heure de Paris). La minute indiquée est incluse.</div>' +
      '<div id="pe-cuts">' + st.cutoffs.map(cutRow).join('') + '</div>' +
      '<button class="pe-btn" id="pe-add-cut" style="margin-bottom:16px">+ Ajouter une clôture</button>' +
      '<div style="font-weight:600;margin-bottom:6px">Le net de chaque membre se calcule sur</div>' +
      '<select class="pe-in" id="pe-base" style="width:100%;margin-bottom:16px">' +
      Object.keys(bases).map(function (k) { return '<option value="' + esc(k) + '"' + (k === st.base ? ' selected' : '') + '>' + esc(bases[k]) + '</option>'; }).join('') +
      '</select><div class="pe-row" style="justify-content:flex-end"><button class="pe-btn" data-close="1">Annuler</button>' +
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
      post('/paieequipe/pay/settings', {cutoffs: JSON.stringify(cuts), base: m.querySelector('#pe-base').value})
        .then(function (d) { if (d.ok) { closeModal(); toast('Réglages enregistrés'); S.period = null; load(); } });
    });
  }

  function openShift() {
    var p = curPeriod();
    var v = (p.end || '').slice(0, 16);
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Décaler la clôture de cette quinzaine</div>' +
      '<div class="pe-muted" style="margin-bottom:12px">' + esc(p.label) + '. La quinzaine suivante commencera juste après. Seule cette quinzaine est touchée.</div>' +
      '<input class="pe-in" type="datetime-local" id="pe-shift-v" value="' + esc(v) + '" style="width:100%;margin-bottom:14px">' +
      '<div class="pe-row" style="justify-content:flex-end">' +
      (p.shifted ? '<button class="pe-btn" id="pe-shift-reset">Revenir à la clôture réglée</button>' : '') +
      '<button class="pe-btn" data-close="1">Annuler</button><button class="pe-btn pri" id="pe-shift-ok">Enregistrer</button></div>');
    function go(val) {
      post('/paieequipe/pay/period_end', {period: S.period, end: val})
        .then(function (d) { if (d.ok) { closeModal(); toast('Clôture mise à jour'); load(); } });
    }
    m.querySelector('#pe-shift-ok').addEventListener('click', function () { go(m.querySelector('#pe-shift-v').value); });
    var rs = m.querySelector('#pe-shift-reset');
    if (rs) rs.addEventListener('click', function () { go(''); });
  }

  function openRate() {
    var r = ((S.data.releve || {}).rate || {});
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:4px">Taux EUR → USD de cette quinzaine</div>' +
      '<div class="pe-muted" style="margin-bottom:12px">Par défaut : taux BCE du jour de clôture. Laisse vide pour y revenir.</div>' +
      '<input class="pe-in" id="pe-rate-v" placeholder="ex. 1,0842" value="' + esc(S.data.releve.rate_manual ? r.rate : '') + '" style="width:100%;margin-bottom:14px">' +
      '<div class="pe-row" style="justify-content:flex-end"><button class="pe-btn" data-close="1">Annuler</button><button class="pe-btn pri" id="pe-rate-ok">Enregistrer</button></div>');
    m.querySelector('#pe-rate-ok').addEventListener('click', function () {
      post('/paieequipe/pay/rate', {period: S.period, rate: m.querySelector('#pe-rate-v').value})
        .then(function (d) { if (d.ok) { closeModal(); load(); } });
    });
  }

  function openTeam(team) {
    var full = S.data.full;
    var m = modal('<div style="font-weight:700;font-size:16px;margin-bottom:12px">' + (team ? 'Renommer l’équipe' : 'Nouvelle équipe') + '</div>' +
      '<input class="pe-in" id="pe-team-name" placeholder="Nom de l’équipe" value="' + esc(team ? team.name : '') + '" style="width:100%;margin-bottom:10px">' +
      (full ? '<input class="pe-in" id="pe-team-mgr" placeholder="Identifiant du manager (compte du site)" value="' + esc(team ? (team.manager || '') : '') + '" style="width:100%;margin-bottom:4px">' +
        '<div class="pe-muted" style="margin-bottom:14px">Le manager voit et modifie cette équipe (sans les montants) s’il a l’onglet « Paie équipes ».</div>' : '') +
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

  /* ───────────────────────────── actions ───────────────────────────── */

  function teamById(id) { return S.data.teams.filter(function (t) { return t.id === id; })[0]; }

  function savePct(team, name, val) {
    post('/paieequipe/pay/pct', {team: team, name: name, pct: val})
      .then(function (d) { if (d.ok) { toast(name + ' → ' + d.pct + ' %'); load(); } });
  }

  function onClick(e) {
    var el = e.target.closest('[data-act]');
    if (!el || !root().contains(el)) return;
    var act = el.getAttribute('data-act'), team = el.getAttribute('data-team'), name = el.getAttribute('data-name');
    if (el.tagName === 'SELECT' || el.tagName === 'INPUT') return;
    e.preventDefault();
    if (act === 'refresh') { toast('Relecture des ventes MyPuls…'); load(true); }
    else if (act === 'settings') openSettings();
    else if (act === 'shift') openShift();
    else if (act === 'rate') openRate();
    else if (act === 'team-new') openTeam(null);
    else if (act === 'team-edit') openTeam(teamById(team));
    else if (act === 'team-filter') { S.team = team; render(); }
    else if (act === 'toggle-calc') { var k = el.getAttribute('data-key'); S.open[k] = !S.open[k]; render(); }
    else if (act === 'team-del') {
      var t = teamById(team);
      if (t && confirm('Supprimer l’équipe « ' + t.name + ' » ? Ses membres ne seront plus payés via cette page.')) {
        post('/paieequipe/team/delete', {id: team}).then(function (d) { if (d.ok) load(); });
      }
    }
    else if (act === 'member-add') {
      var inp = root().querySelector('input[data-role="add-name"][data-team="' + team + '"]');
      var v = inp ? inp.value.trim() : '';
      if (!v) { toast('Écris le nom du membre', 'error'); return; }
      post('/paieequipe/team/member_add', {team: team, name: v}).then(function (d) { if (d.ok) { toast(v + ' ajouté'); load(); } });
    }
    else if (act === 'member-del') {
      if (confirm('Retirer ' + name + ' de l’équipe ?')) {
        post('/paieequipe/team/member_remove', {team: team, name: name}).then(function (d) { if (d.ok) load(); });
      }
    }
    else if (act === 'pay' || act === 'unpay') {
      post('/paieequipe/pay/paid', {period: S.period, team: team, name: name, paid: act === 'pay' ? '1' : '0'})
        .then(function (d) { if (d.ok) load(); });
    }
    else if (act === 'pay-team') {
      if (confirm('Marquer tous les membres de cette équipe comme payés pour cette quinzaine ?')) {
        post('/paieequipe/pay/paid', {period: S.period, team: team, paid: '1'}).then(function (d) { if (d.ok) load(); });
      }
    }
  }

  function onChange(e) {
    var el = e.target, act = el.getAttribute && el.getAttribute('data-act');
    if (!act || !root().contains(el)) return;
    var team = el.getAttribute('data-team'), name = el.getAttribute('data-name');
    if (act === 'period') { S.period = el.value; load(); }
    else if (act === 'pct-sel') {
      var inp = el.parentNode.querySelector('input[data-act="pct-in"]');
      if (el.value === 'custom') { inp.style.display = ''; inp.focus(); inp.select(); }
      else { inp.style.display = 'none'; savePct(team, name, el.value); }
    }
    else if (act === 'pct-in') {
      if (el.value === '') return;
      savePct(team, name, el.value);
    }
    else if (act === 'assign') {
      if (!el.value) return;
      post('/paieequipe/team/member_add', {team: el.value, name: name}).then(function (d) { if (d.ok) { toast(name + ' ajouté'); load(); } });
    }
  }

  function onKey(e) {
    if (e.key !== 'Enter') return;
    var el = e.target;
    if (el.getAttribute && el.getAttribute('data-role') === 'add-name') {
      e.preventDefault();
      var btn = root().querySelector('[data-act="member-add"][data-team="' + el.getAttribute('data-team') + '"]');
      if (btn) btn.click();
    }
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
    r.addEventListener('keydown', onKey);
    load();
    loadNames();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
