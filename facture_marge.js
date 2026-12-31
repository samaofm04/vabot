/* Facture : cadre « Par model » (calcul dans facture_marge.py, ESSAI).
   Dessiné dans #fx-marge à chaque rendu de facture_app.js. Les couleurs en
   ligne sont celles de la page : le thème clair les repeint déjà. */
(function () {
  'use strict';

  var ouvert = false;      // « Non réparti » déplié : gardé d'un rendu à l'autre

  function esc(x) {
    return String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function sous(v) { return (v < 0 ? '−$' : '$') + Math.abs(Math.round(v)).toLocaleString('en-US'); }
  function cout(v) { return v ? '−' + sous(v) : '<span style="color:#55556a">0</span>'; }
  function teinte(v) { return v < 0 ? '#f87171' : '#4ade80'; }
  function pct(v) { return v == null ? '' : v + ' %'; }
  function td(html, plus) {
    return '<td style="padding:8px 10px;text-align:right;white-space:nowrap;' + (plus || '') + '">' + html + '</td>';
  }
  function pastille(txt, couleur) {
    return ' <span style="font-size:10.5px;font-weight:700;color:' + couleur + ';margin-left:6px">' + esc(txt) + '</span>';
  }
  function nomComplet(c) { return c.nom + (c.plateforme ? ' · ' + c.plateforme : ''); }

  function rang(c) {
    return '<tr style="border-top:1px solid #22222e">' +
      '<td style="padding:8px 10px;min-width:170px"><b>' + esc(c.nom) + '</b>' +
      '<span style="color:#77778a;font-size:11px"> ' + esc(c.plateforme) + '</span>' +
      (c.sans_paie ? pastille('sans paie model', '#9a9aa8') : '') +
      c.alertes.map(function (a) { return '<div style="font-size:11px;font-weight:700;color:#f87171;margin-top:2px">⚠ ' + esc(a) + '</div>'; }).join('') +
      '</td>' + td(sous(c.revenu)) + td(cout(c.model)) + td(cout(c.chatting)) + td(cout(c.autres)) +
      td('<b style="color:' + teinte(c.marge) + '">' + sous(c.marge) + '</b>') +
      td(pct(c.pct), 'color:#9a9aa8') + '</tr>';
  }

  function pied(nom, valeur, gras) {
    return '<tr style="border-top:1px solid #22222e"><td colspan="5" style="padding:8px 10px;color:#c0c0d5">' + nom + '</td>' +
      td((gras ? '<b style="color:' + teinte(valeur) + '">' : '<span>') + sous(valeur) + (gras ? '</b>' : '</span>')) + '<td></td></tr>';
  }

  /* Une dépense et la liste des comptes où la rattacher. */
  function choix(m, x, valeur) {
    var droite;
    if (x.fige) {
      droite = '<span style="color:#77778a;font-size:11.5px">base en % à refaire plus bas</span>';
    } else {
      droite = '<select class="fx-marge-choix" data-cle="' + esc(x.cle) + '" aria-label="Compte pour ' + esc(x.nom) + '" ' +
        'style="width:auto;max-width:210px;margin:0;padding:5px 8px;background:#15151d;border:1px solid #2a2a35;color:#fff;border-radius:8px;font-size:12px">' +
        /* absent : une ligne de titre non choisissable, sinon « Non réparti »
           serait déjà sélectionné et on ne pourrait plus détacher la dépense */
        (x.absent ? '<option value="" disabled selected>Compte absent ce mois</option>' : '') +
        '<option value="">Non réparti</option>' +
        m.cibles.map(function (c) {
          return '<option value="' + esc(c.cle) + '"' + (c.cle === valeur ? ' selected' : '') + '>' + esc(nomComplet(c)) + '</option>';
        }).join('') + '</select>';
    }
    return '<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;font-size:12.5px;padding:4px 0">' +
      /* 180px : sur téléphone la liste passe dessous au lieu d'écraser le nom */
      '<span style="flex:1 1 180px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#c0c0d5">' +
      (x.crm ? 'CRM · ' : '') + esc(x.nom) + '</span>' +
      '<b style="flex-shrink:0">' + sous(x.usd) + '</b>' + droite + '</div>';
  }

  function html(m, marche) {
    if (m.erreur) return '<div class="fx-panel" style="background:#12121a;border:1px solid #23232e;border-radius:14px;padding:14px 18px;margin-bottom:16px;color:#f87171;font-size:12.5px">Par model : ' + esc(m.erreur) + '</div>';
    if (!m.comptes.length) return '';
    var th = function (t, g) { return '<th style="padding:6px 10px;text-align:' + (g ? 'left' : 'right') + ';font-size:11px;font-weight:700;color:#77778a;white-space:nowrap">' + t + '</th>'; };
    var proposes = m.reste.filter(function (x) { return x.propose; });
    var utiles = m.reste.filter(function (x) { return x.usd || x.propose; });
    return '<div class="fx-panel" style="background:#12121a;border:1px solid #23232e;border-radius:14px;padding:16px 18px;margin-bottom:16px">' +
      '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">' +
      '<span style="font-size:13px;font-weight:800">Par model</span>' +
      '<span style="font-size:11.5px;color:#77778a">marge avant marketing</span>' +
      /* le cadre compte tout le mois : sous un filtre, le bénéfice du haut
         n'est plus le même que celui du bas du tableau, il faut le dire */
      (marche && marche !== 'all' ? '<span style="font-size:11.5px;color:#77778a">tous marchés</span>' : '') +
      (m.mode === 'essai' ? '<span style="font-size:10.5px;font-weight:800;color:#fbbf24">ESSAI</span>' : '') +
      '<span style="flex:1"></span>' +
      (proposes.length ? '<button id="fx-marge-tous" class="fx-btn2" style="padding:7px 13px">Rattacher ' + proposes.length + ' frais CRM</button>' : '') +
      '</div>' +
      '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums">' +
      '<thead><tr>' + th('Compte', 1) + th('Revenu') + th('Model') + th('Chatting') + th('CRM, outils') + th('Marge') + th('%') + '</tr></thead><tbody>' +
      m.comptes.map(rang).join('') +
      '<tr style="border-top:2px solid #2a2a35;font-weight:700"><td style="padding:8px 10px">Total</td>' + td(sous(m.total.revenu)) +
      td(cout(m.total.model)) + td(cout(m.total.chatting)) + td(cout(m.total.autres)) +
      td('<b style="color:' + teinte(m.total.marge) + '">' + sous(m.total.marge) + '</b>') + td(pct(m.total.pct), 'color:#9a9aa8') + '</tr>' +
      pied('Marketing', -m.marketing) + pied('Non réparti', -m.non_reparti) + pied('<b>Bénéfice du mois</b>', m.net, 1) +
      '</tbody></table></div>' +
      (m.ecart ? '<div style="font-size:12px;color:#f87171;margin-top:8px">⚠ Écart de ' + m.ecart.toFixed(2) + ' $ avec le bénéfice de la Facture.</div>' : '') +
      (m.vides.length ? '<div style="font-size:11.5px;color:#77778a;margin-top:8px">À 0 $ : ' + esc(m.vides.join(', ')) + '</div>' : '') +
      (utiles.length || m.rattaches.length ?
        '<details id="fx-marge-reste"' + (ouvert ? ' open' : '') + ' style="margin-top:10px"><summary style="cursor:pointer;font-size:12.5px;font-weight:700;color:#c0c0d5">Rattacher une dépense à un compte</summary>' +
        '<div style="padding-top:6px">' +
        utiles.map(function (x) { return choix(m, x, ''); }).join('') +
        m.rattaches.map(function (x) { return choix(m, x, x.cible); }).join('') + '</div></details>' : '') +
      '</div>';
  }

  function dire(msg, type) { if (typeof showToast === 'function') showToast(msg, type); }

  function envoyer(choisis, recharger) {
    var fd = new FormData();
    fd.set('choix', JSON.stringify(choisis));
    fetch('/facture/marge/rattacher', {method: 'POST', body: fd})
      .then(function (r) { return r.json(); })
      .then(function (j) { if (!j.ok) dire(j.error || 'Erreur', 'error'); recharger(); })
      .catch(function () { dire('Erreur réseau', 'error'); recharger(); });
  }

  window.FxMarge = function () {
    var a = window.FxMargeAttente, zone = document.getElementById('fx-marge');
    if (!a || !zone) return;
    var m = a[0].marge;
    if (!m) { zone.innerHTML = ''; return; }      // pas pour ce compte
    zone.innerHTML = html(m, a[2]);
    var d = document.getElementById('fx-marge-reste');
    if (d) d.addEventListener('toggle', function () { ouvert = d.open; });
    var tous = document.getElementById('fx-marge-tous');
    if (tous) tous.addEventListener('click', function () {
      var c = {};
      m.reste.forEach(function (x) { if (x.propose) c[x.cle] = x.propose; });
      tous.disabled = true;
      envoyer(c, a[1]);
    });
    Array.prototype.forEach.call(zone.querySelectorAll('.fx-marge-choix'), function (s) {
      s.addEventListener('change', function () {
        var c = {}; c[s.dataset.cle] = s.value;
        envoyer(c, a[1]);
      });
    });
  };
  window.FxMarge();
})();
