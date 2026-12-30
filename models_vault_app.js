/* models_vault_app.js — Vault › Models : ajouter, modifier, masquer une model.
 *
 * Propriétaire, 30/12/2026 : « je veux plus que ce soit toi qui le fasses…
 * je vais pouvoir faire ça personnellement ». Tout est dessiné ici depuis
 * /vault/models/etat (models_vault.py), et redessiné après chaque
 * enregistrement : un seul rendu, rien qui puisse diverger du serveur.
 * Fichier servi tel quel (pas une chaîne Python) : node --check le lit
 * directement.
 */
(function () {
  var root = document.getElementById('mvt-root');
  if (!root || root.getAttribute('data-arme')) { return; }
  root.setAttribute('data-arme', '1');
  var D = null, ouverte = '', msg = null;

  function h(t) {
    return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function drapeau(m) { return m === 'us' ? '🇺🇸' : '🇫🇷'; }
  function pfNom(p) { return p === 'mym' ? 'MYM' : 'OnlyFans'; }

  function charger() {
    return fetch('/vault/models/etat', { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j.ok) { throw new Error(j.erreur || 'Erreur'); }
        D = j;
        dessiner();
      });
  }

  function choix(pf, m) {
    var actuel = '';
    (m ? m.comptes : []).forEach(function (c) { if (c.plateforme === pf && c.mypuls) { actuel = String(c.mypuls); } });
    var o = ['<option value="">— pas de compte ' + pfNom(pf) + ' —</option>'], vu = false;
    D.comptes.forEach(function (c) {
      if (c.plateforme !== pf) { return; }
      var sel = String(c.id) === actuel;
      vu = vu || sel;
      var pris = c.pris && (!m || c.pris !== m.nom);
      o.push('<option value="' + c.id + '"' + (sel ? ' selected' : '') + (pris ? ' disabled' : '') + '>' +
             h(c.nom) + ' · ' + c.id + (pris ? ' (déjà ' + h(c.pris) + ')' : '') + '</option>');
    });
    if (actuel && !vu) {
      // MyPuls ne répond pas, ou le compte n'y est plus : on garde l'id
      o.push('<option value="' + h(actuel) + '" selected>id ' + h(actuel) + ' (pas dans la liste MyPuls)</option>');
    }
    return '<select class="ch" name="' + pf + '">' + o.join('') + '</select>';
  }

  function formulaire(m) {
    var mk = m ? m.marche : '';
    return '<form class="mvt-f" data-cle="' + h(m ? m.cle : '') + '">' +
      '<div class="mvt-g">' +
      '<label>Nom affiché<input class="ch" name="nom" maxlength="40" required value="' + h(m ? m.nom : '') + '" placeholder="Luna"></label>' +
      // un groupe, pas un <label> : deux <label> l'un dans l'autre décalaient
      // la colonne, et le clic sur « Marché » ne savait quel bouton cocher
      '<div class="mvt-ch">Marché<span class="mvt-mk">' +
        '<label class="mvt-r"><input type="radio" name="marche" value="fr"' + (mk === 'fr' ? ' checked' : '') + '> 🇫🇷 FR</label>' +
        '<label class="mvt-r"><input type="radio" name="marche" value="us"' + (mk === 'us' ? ' checked' : '') + '> 🇺🇸 US</label>' +
      '</span></div>' +
      '<label>Compte OnlyFans (MyPuls)' + choix('onlyfans', m) + '</label>' +
      '<label>Compte MYM (MyPuls)' + choix('mym', m) + '</label>' +
      '<label>Photo <small>(facultative)</small><input class="ch" type="file" name="photo" accept="image/jpeg,image/png,image/webp"></label>' +
      '<label>Nom des livraisons Telegram <small>(si différent : Lexie = paloma)</small>' +
        '<input class="ch" name="livraisons" maxlength="40" value="' + h(m && m.livraisons !== m.cle ? m.livraisons : '') + '" placeholder="' + h(m ? m.cle : 'même que le nom') + '"></label>' +
      '</div>' +
      '<p class="mvt-n">🇺🇸 : jamais branché sur OnlyChat, tout vient de MyPuls. Le marché est celui de la Bibliothèque (même réglage). ' +
      'Le tri automatique des photos n’est pas allumé : c’est une décision à part.</p>' +
      '<div class="mvt-a"><button class="bt p" type="submit">' + (m ? 'Enregistrer' : '➕ Ajouter la model') + '</button>' +
      (m ? '<button class="bt" type="button" data-fermer="1">Annuler</button>' : '') + '</div>' +
      '</form>';
  }

  function ligne(m) {
    var tete = m.photo ? '<img src="' + h(m.photo) + '" alt="">' : '<span class="ini">' + h(m.nom.charAt(0)) + '</span>';
    var cs = m.comptes.length ? m.comptes.map(function (c) {
      return '<span class="mvt-c">' + pfNom(c.plateforme) + (c.mypuls ? ' · ' + c.mypuls : '') + '</span>';
    }).join('') : '<span class="mvt-c mvt-vide">Tenues seulement</span>';
    return '<div class="mvt-l' + (m.masquee ? ' mvt-cachee' : '') + '">' +
      '<div class="mvt-h">' + tete + '<b>' + h(m.nom) + '</b><span>' + drapeau(m.marche) + '</span>' + cs +
      (m.masquee ? '<span class="mvt-c mvt-vide">masquée</span>' : '') + '<span class="sp"></span>' +
      '<button class="bt" type="button" data-modifier="' + h(m.cle) + '">Modifier</button>' +
      '<button class="bt" type="button" data-masquer="' + h(m.cle) + '" data-v="' + (m.masquee ? '0' : '1') + '">' +
        (m.masquee ? 'Afficher' : 'Masquer') + '</button></div>' +
      (ouverte === m.cle ? formulaire(m) : '') + '</div>';
  }

  function dessiner() {
    var fr = D.models.filter(function (m) { return m.marche === 'fr'; });
    var us = D.models.filter(function (m) { return m.marche === 'us'; });
    root.innerHTML =
      '<h2 class="mvt-t">Models du Vault</h2>' +
      '<p class="mvt-n">Une model enregistrée ici apparaît d’elle-même dans <b>Tenues</b> et <b>Scripts</b>, sous son drapeau. ' +
      'Masquer la retire des deux sans rien effacer.</p>' +
      (msg ? '<div class="mvt-m ' + (msg.ok ? 'bon' : 'mal') + '">' + h(msg.t) + '</div>' : '') +
      (D.erreur ? '<div class="mvt-m mal">' + h(D.erreur) + '</div>' : '') +
      '<div class="mvt-bloc"><h3>➕ Ajouter une model</h3>' + (ouverte === '' ? formulaire(null) : '<button class="bt" type="button" data-modifier="">Nouveau formulaire</button>') + '</div>' +
      '<div class="mvt-bloc"><h3>🇫🇷 Marché français</h3>' + (fr.map(ligne).join('') || '<p class="mvt-n">Aucune.</p>') + '</div>' +
      '<div class="mvt-bloc"><h3>🇺🇸 Marché US</h3>' + (us.map(ligne).join('') || '<p class="mvt-n">Aucune.</p>') + '</div>';
  }

  function envoyer(url, corps) {
    root.classList.add('occ');
    return fetch(url, { method: 'POST', body: corps, credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        root.classList.remove('occ');
        if (!j.ok) { msg = { ok: false, t: j.erreur || 'Erreur' }; dessiner(); return null; }
        D = j;
        return j;
      }, function (e) { root.classList.remove('occ'); msg = { ok: false, t: e.message }; dessiner(); return null; });
  }

  root.addEventListener('submit', function (ev) {
    var f = ev.target.closest('.mvt-f');
    if (!f) { return; }
    ev.preventDefault();
    var fd = new FormData(f);
    fd.append('cle', f.getAttribute('data-cle') || '');
    var nouvelle = !f.getAttribute('data-cle');
    envoyer('/vault/models/enregistrer', fd).then(function (j) {
      if (!j) { return; }
      var m = D.models.filter(function (x) { return x.cle === j.model; })[0];
      msg = { ok: true, t: '✓ ' + (m ? m.nom : '') + (nouvelle ? ' ajoutée' : ' enregistrée') + ' : visible dans Tenues et Scripts (recharge la page si l’onglet était déjà ouvert).' };
      ouverte = '';
      dessiner();
    });
  });

  root.addEventListener('click', function (ev) {
    var b = ev.target.closest('button');
    if (!b) { return; }
    if (b.hasAttribute('data-modifier')) {
      ouverte = b.getAttribute('data-modifier');
      msg = null;
      dessiner();
    } else if (b.hasAttribute('data-fermer')) {
      ouverte = '';
      dessiner();
    } else if (b.hasAttribute('data-masquer')) {
      var fd = new FormData();
      fd.append('cle', b.getAttribute('data-masquer'));
      fd.append('masquee', b.getAttribute('data-v'));
      envoyer('/vault/models/masquer', fd).then(function (j) {
        if (!j) { return; }
        msg = { ok: true, t: b.getAttribute('data-v') === '1' ? '✓ Masquée de Tenues et Scripts.' : '✓ De nouveau visible.' };
        dessiner();
      });
    }
  });

  charger().catch(function (e) { root.innerHTML = '<div class="mvt-m mal">' + h(e.message) + '</div>'; });
})();
