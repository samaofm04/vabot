/* models_vault_app.js — le panneau « + » d'Outfits et de Scripts.
 *
 * Propriétaire, 30/12/2026 : « ça me propose les créatrices que je peux encore
 * rajouter au niveau de mon MyPuls », « après ça me dit associer ça à quel
 * drive […] quand j'associe au drive, c'est bon », « faut que je puisse faire
 * ce que je veux sur le truc ».
 *
 * 1. une créatrice de MyPuls pas encore ajoutée ; 2. son dossier Drive ;
 * 3. nom et drapeau. En dessous, celles déjà ajoutées : changer de Drive,
 * allumer / éteindre le tri automatique, retirer.
 * Tout vient de /vault/models/etat (models_vault.py). Fichier servi tel quel
 * (pas une chaîne Python) : node --check le lit directement.
 */
(function () {
  if (window.mvtOuvrir) { return; }
  var D = null, fond = null, boite = null, choix = {}, msg = null, change = false;

  function h(t) {
    return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function drapeau(m) { return m === 'us' ? '🇺🇸' : '🇫🇷'; }
  function pfNom(p) { return p === 'mym' ? 'MYM' : 'OnlyFans'; }
  function marcheDuSite() { try { return localStorage.getItem('vault_market') || ''; } catch (e) { return ''; } }

  function charger(force) {
    return fetch('/vault/models/etat' + (force ? '?force=1' : ''), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j.ok) { throw new Error(j.erreur || 'Erreur'); }
        D = j;
        if (!document.getElementById('mvt-css')) {
          var s = document.createElement('style');
          s.id = 'mvt-css';
          s.textContent = j.css;
          document.head.appendChild(s);
        }
        dessiner();
      });
  }

  function etapes(n) {
    return '<div class="mvt-etapes">' + ['1 · Créatrice MyPuls', '2 · Dossier Drive', '3 · Nom et drapeau'].map(function (t, i) {
      return '<span class="' + (i === n ? 'on' : '') + '">' + t + '</span>';
    }).join('') + '</div>';
  }

  function vueCreatrice() {
    var l = D.proposees;
    return etapes(0) +
      '<p class="mvt-n">Les créatrices de ton MyPuls pas encore ajoutées. Une créatrice ajoutée disparaît de cette liste.</p>' +
      (l.length ? '<div class="mvt-choix">' + l.map(function (c) {
        return '<button type="button" data-creatrice="' + c.id + '"><b>' + h(c.nom) + '</b><small>' + pfNom(c.plateforme) + ' · ' + c.id + '</small></button>';
      }).join('') + '</div>' : '<p class="mvt-n"><b>Aucune :</b> toutes les créatrices de ton MyPuls sont déjà ajoutées.</p>');
  }

  function vueDrive() {
    var c = choix.creatrice, l = D.drive.dossiers;
    return etapes(1) +
      '<p class="mvt-n"><b>' + h(c.nom) + '</b> (' + pfNom(c.plateforme) + ') : à quel dossier Drive l’associer ? ' +
      'Les sous-dossiers de « ' + h(D.drive.parent || '?') + ' ». Un dossier déjà pris ajoute ce compte à sa créatrice (ex. Lola MYM + Lola OnlyFans).</p>' +
      (l.length ? '<div class="mvt-choix">' + l.map(function (x) {
        return '<button type="button" data-dossier="' + h(x.id) + '"><b>' + h(x.nom) + '</b><small>' + (x.de ? 'déjà : ' + h(x.de) : 'libre') + '</small></button>';
      }).join('') + '</div>' : '<p class="mvt-n">Aucun dossier lu sur le Drive.</p>') +
      '<div class="mvt-a" style="margin-top:12px"><button class="bt" type="button" data-retour="0">← Autre créatrice</button>' +
      '<button class="bt" type="button" data-relire="1">Relire le Drive</button></div>';
  }

  function vueNom() {
    var c = choix.creatrice, x = choix.dossier, avec = D.models.filter(function (m) { return m.livraisons === x.cle; })[0];
    var mk = avec ? avec.marche : marcheDuSite();
    return etapes(2) +
      '<form class="mvt-f">' +
      '<p class="mvt-n"><b>' + h(c.nom) + '</b> (' + pfNom(c.plateforme) + ' · ' + c.id + ') ↔ Drive « ' + h(x.nom) + ' »' +
      (avec ? ' : ce compte rejoint <b>' + h(avec.nom) + '</b>.' : '.') + '</p>' +
      '<div class="mvt-g">' +
      (avec ? '' : '<label>Nom affiché<input class="ch" name="nom" maxlength="40" required value="' + h(c.prenom || x.nom.replace(/\s*content\s*$/i, '')) + '"></label>') +
      '<div class="mvt-ch">Drapeau<span class="mvt-mk">' +
        '<label class="mvt-r"><input type="radio" name="marche" value="fr"' + (mk === 'fr' ? ' checked' : '') + '> 🇫🇷 FR</label>' +
        '<label class="mvt-r"><input type="radio" name="marche" value="us"' + (mk === 'us' ? ' checked' : '') + '> 🇺🇸 US</label>' +
      '</span></div>' +
      (avec ? '' : '<label>Photo <small>(facultative)</small><input class="ch" type="file" name="photo" accept="image/jpeg,image/png,image/webp"></label>') +
      '</div>' +
      '<p class="mvt-n">🇺🇸 : jamais branché sur OnlyChat, tout vient de MyPuls. Le tri automatique de ses photos reste éteint : tu l’allumes en dessous, si tu veux.</p>' +
      '<div class="mvt-a"><button class="bt p" type="submit">Ajouter</button><button class="bt" type="button" data-retour="1">← Autre dossier</button></div>' +
      '</form>';
  }

  function ligne(m) {
    var tete = m.photo ? '<img src="' + h(m.photo) + '" alt="">' : '<span class="ini">' + h(m.nom.charAt(0)) + '</span>';
    var cs = m.comptes.length ? m.comptes.map(function (c) {
      return '<span class="mvt-c' + (c.absent ? ' abs' : '') + '">' + pfNom(c.plateforme) + (c.mypuls ? ' · ' + c.mypuls : '') +
        (c.absent ? ' · plus sur MyPuls' : '') + '</span>';
    }).join('') : '<span class="mvt-c">sans compte : Outfits seulement</span>';
    var actuel = (D.drive.dossiers.filter(function (x) { return x.cle === m.livraisons; })[0] || {}).id || '';
    var opts = (actuel ? '' : '<option value="" selected>' + (m.drive ? h(m.drive.nom) + ' (introuvable)' : 'Drive : ' + h(m.livraisons)) + '</option>') +
      D.drive.dossiers.map(function (x) {
        return '<option value="' + h(x.id) + '"' + (x.id === actuel ? ' selected' : '') + (x.de && x.de !== m.nom ? ' disabled' : '') + '>' + h(x.nom) + '</option>';
      }).join('');
    return '<div class="mvt-l">' + tete + '<b>' + h(m.nom) + '</b><span>' + drapeau(m.marche) + '</span>' + cs + '<span class="sp"></span>' +
      '<select class="ch" data-drive="' + h(m.cle) + '" title="Son dossier Drive">' + opts + '</select>' +
      '<label class="mvt-tri" title="' + (D.tri_installe ? 'Le tri automatique de ses photos par l’IA' : 'Le tri automatique n’est pas installé sur cette machine') + '">' +
        '<input type="checkbox" data-tri="' + h(m.cle) + '"' + (m.tri ? ' checked' : '') + (D.tri_installe ? '' : ' disabled') + '> tri IA</label>' +
      '<button class="bt r" type="button" data-retirer="' + h(m.cle) + '" data-nom="' + h(m.nom) + '">Retirer</button></div>';
  }

  function dessiner() {
    if (!boite) { return; }
    var etape = choix.dossier ? vueNom() : choix.creatrice ? vueDrive() : vueCreatrice();
    var fr = D.models.filter(function (m) { return m.marche === 'fr'; }), us = D.models.filter(function (m) { return m.marche === 'us'; });
    boite.innerHTML =
      '<div class="mvt-tete"><h2>Ajouter une créatrice</h2><span class="sp"></span><button class="bt" type="button" data-fermer="1">Fermer</button></div>' +
      '<p class="mvt-n">Outfits et Scripts. Une créatrice ajoutée y apparaît sous son drapeau, et ses envois partent vers son compte MyPuls.</p>' +
      (msg ? '<div class="mvt-m ' + (msg.ok ? 'bon' : 'mal') + '">' + h(msg.t) + '</div>' : '') +
      (D.erreur ? '<div class="mvt-m mal">' + h(D.erreur) + '</div>' : '') +
      etape +
      '<h3>🇺🇸 Ajoutées · marché US</h3>' + (us.map(ligne).join('') || '<p class="mvt-n">Aucune pour l’instant.</p>') +
      '<h3>🇫🇷 Ajoutées · marché français</h3>' + (fr.map(ligne).join('') || '<p class="mvt-n">Aucune.</p>');
  }

  function poster(url, corps) {
    boite.classList.add('occ');
    return fetch(url, { method: 'POST', body: corps, credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        boite.classList.remove('occ');
        if (!j.ok) { msg = { ok: false, t: j.erreur || 'Erreur' }; return charger().then(function () { return null; }); }
        change = true;
        return j;
      }, function (e) { boite.classList.remove('occ'); msg = { ok: false, t: e.message }; dessiner(); return null; });
  }
  function apres(t) { return function (j) { if (j) { msg = { ok: true, t: t(j) }; return charger(); } }; }

  function fermer() {
    if (fond) { fond.remove(); }
    fond = boite = null;
    // la page relit la table : Outfits est rendu par le serveur, Scripts relit son état
    if (change) { location.reload(); }
  }

  function brancher() {
    fond.addEventListener('click', function (ev) {
      if (ev.target === fond) { fermer(); return; }
      var b = ev.target.closest('button');
      if (!b) { return; }
      if (b.hasAttribute('data-fermer')) { fermer(); }
      else if (b.hasAttribute('data-creatrice')) {
        choix = { creatrice: D.proposees.filter(function (c) { return String(c.id) === b.getAttribute('data-creatrice'); })[0] };
        msg = null; dessiner();
      } else if (b.hasAttribute('data-dossier')) {
        choix.dossier = D.drive.dossiers.filter(function (x) { return x.id === b.getAttribute('data-dossier'); })[0];
        msg = null; dessiner();
      } else if (b.hasAttribute('data-retour')) {
        if (b.getAttribute('data-retour') === '1') { delete choix.dossier; } else { choix = {}; }
        dessiner();
      } else if (b.hasAttribute('data-relire')) {
        charger(true);
      } else if (b.hasAttribute('data-retirer')) {
        if (!window.confirm('Retirer ' + b.getAttribute('data-nom') + ' d’Outfits et de Scripts ? Rien n’est effacé : la rajouter par « + » la ramène avec ses scripts.')) { return; }
        var fd = new FormData();
        fd.append('cle', b.getAttribute('data-retirer'));
        poster('/vault/models/retirer', fd).then(apres(function () { return '✓ ' + b.getAttribute('data-nom') + ' retirée.'; }));
      }
    });
    fond.addEventListener('change', function (ev) {
      var t = ev.target, fd = new FormData();
      if (t.hasAttribute('data-drive') && t.value) {
        fd.append('cle', t.getAttribute('data-drive'));
        fd.append('drive', t.value);
        poster('/vault/models/drive', fd).then(apres(function () { return '✓ Dossier Drive changé.'; }));
      } else if (t.hasAttribute('data-tri')) {
        fd.append('cle', t.getAttribute('data-tri'));
        fd.append('allume', t.checked ? '1' : '0');
        poster('/vault/models/tri', fd).then(apres(function (j) { return j.tri ? '✓ Tri automatique allumé.' : '✓ Tri automatique éteint.'; }));
      }
    });
    fond.addEventListener('submit', function (ev) {
      var f = ev.target.closest('.mvt-f');
      if (!f) { return; }
      ev.preventDefault();
      var fd = new FormData(f);
      fd.append('mypuls', choix.creatrice.id);
      fd.append('drive', choix.dossier.id);
      poster('/vault/models/ajouter', fd).then(apres(function (j) {
        choix = {};
        return '✓ ' + j.nom + ' ajoutée : elle est dans Outfits et Scripts (la page se recharge en fermant).';
      }));
    });
  }

  window.mvtOuvrir = function () {
    if (fond) { return; }
    fond = document.createElement('div');
    fond.className = 'mvt-fond';
    // le CSS arrive avec l'état : d'ici là, le fond tient seul
    fond.style.cssText = 'position:fixed;inset:0;z-index:9000;background:rgba(0,0,0,.6);display:flex;justify-content:center;align-items:flex-start;padding:40px 14px;overflow:auto';
    boite = document.createElement('div');
    boite.className = 'mvt';
    boite.innerHTML = '<div style="padding:20px;color:#888">Un instant…</div>';
    fond.appendChild(boite);
    document.body.appendChild(fond);
    choix = {}; msg = null; change = false;
    brancher();
    charger().catch(function (e) { boite.innerHTML = '<div class="mvt-m mal">' + h(e.message) + '</div><button class="bt" type="button" data-fermer="1">Fermer</button>'; });
  };
})();
