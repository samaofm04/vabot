// YouL4b Assistant — le panneau du chatteur, partage par la bulle posee sur MyPuls et par la fenetre de l'icone.
// Tout le texte passe par textContent : rien de ce que le serveur envoie n'est interprete comme du HTML.
(function () {
  const STYLE = `
:host, .ya { all: initial; }
.ya { --fond:#12151c; --carte:#1a1f2a; --trait:#283040; --texte:#e9ecf2; --doux:#8f99ab; --vert:#35c27a;
  --orange:#f0a23b; --rouge:#f0555a; --bleu:#6b95ff;
  display:block; box-sizing:border-box; width:340px; max-width:100%; color:var(--texte); background:var(--fond);
  font:13px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; -webkit-font-smoothing:antialiased; }
.ya *, .ya *::before, .ya *::after { box-sizing:border-box; }
.ya-tete { display:flex; align-items:center; gap:10px; padding:12px 14px; border-bottom:1px solid var(--trait); }
.ya-logo { width:26px; height:26px; border-radius:8px; flex:none; display:grid; place-items:center;
  background:linear-gradient(135deg,#2a3350,#1b2133); border:1px solid #37415c; }
.ya-logo i { width:10px; height:10px; border-radius:50%; background:var(--doux); box-shadow:0 0 0 3px rgba(143,153,171,.18); }
.ya-logo.vert i { background:var(--vert); box-shadow:0 0 0 3px rgba(53,194,122,.2); }
.ya-logo.orange i { background:var(--orange); box-shadow:0 0 0 3px rgba(240,162,59,.2); }
.ya-logo.rouge i { background:var(--rouge); box-shadow:0 0 0 3px rgba(240,85,90,.25); animation:ya-pouls 1.4s ease-in-out infinite; }
@keyframes ya-pouls { 50% { box-shadow:0 0 0 7px rgba(240,85,90,0); } }
.ya-titre { flex:1; min-width:0; }
.ya-titre b { display:block; font-weight:650; font-size:13.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-titre span { color:var(--doux); font-size:11.5px; }
.ya-corps { padding:12px 14px 14px; display:flex; flex-direction:column; gap:12px; }
.ya-puce { font-size:11px; font-weight:650; padding:3px 9px; border-radius:999px; white-space:nowrap;
  background:rgba(143,153,171,.14); color:var(--doux); }
.ya-puce.bon { background:rgba(53,194,122,.15); color:var(--vert); }
.ya-puce.moyen { background:rgba(240,162,59,.15); color:var(--orange); }
.ya-puce.mauvais { background:rgba(240,85,90,.16); color:var(--rouge); }
.ya-bouton { all:unset; box-sizing:border-box; display:block; width:100%; text-align:center; cursor:pointer;
  padding:10px 12px; border-radius:10px; font:600 13px/1.2 system-ui,sans-serif; color:#0c1512; background:var(--vert); }
.ya-bouton:hover { filter:brightness(1.08); }
.ya-bouton:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-bouton.discret { background:transparent; color:var(--doux); border:1px solid var(--trait); font-weight:500; padding:8px 12px; }
.ya-bouton.discret:hover { color:var(--texte); border-color:#3a4458; filter:none; }
.ya-bouton[disabled] { opacity:.55; cursor:default; }
.ya-texte { color:var(--doux); margin:0; }
.ya-texte strong { color:var(--texte); font-weight:600; }
.ya-avis { margin:0; padding:9px 11px; border-radius:10px; background:rgba(240,162,59,.12); color:#f6c583; border:1px solid rgba(240,162,59,.28); }
.ya-avis.rouge { background:rgba(240,85,90,.12); color:#f7a3a6; border-color:rgba(240,85,90,.3); }
.ya-champ { all:unset; box-sizing:border-box; width:100%; padding:10px 12px; border-radius:10px; background:var(--carte);
  border:1px solid var(--trait); color:var(--texte); font:600 16px/1.2 ui-monospace,Consolas,monospace; letter-spacing:.14em;
  text-transform:uppercase; text-align:center; }
.ya-champ:focus { border-color:var(--bleu); }
.ya-champ::placeholder { color:#5f6a7d; letter-spacing:.08em; }
.ya-chiffres { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
.ya-chiffre { background:var(--carte); border:1px solid var(--trait); border-radius:10px; padding:8px 10px; }
.ya-chiffre b { display:block; font:650 17px/1.15 system-ui,sans-serif; font-variant-numeric:tabular-nums; }
.ya-chiffre span { color:var(--doux); font-size:11px; }
.ya-chiffre.alerte b { color:var(--rouge); }
.ya-rubrique { display:flex; align-items:center; justify-content:space-between; color:var(--doux); font-size:11px;
  text-transform:uppercase; letter-spacing:.07em; font-weight:650; margin-bottom:-4px; }
.ya-liste { display:flex; flex-direction:column; gap:6px; max-height:230px; overflow:auto; scrollbar-width:thin; }
.ya-alerte { padding:9px 11px; border-radius:10px; background:rgba(240,85,90,.1); border:1px solid rgba(240,85,90,.3);
  border-left-width:3px; color:#fbd0d2; }
.ya-alerte.n2 { background:rgba(240,162,59,.1); border-color:rgba(240,162,59,.32); color:#f8d9ab; }
.ya-alerte.passee { background:transparent; border-color:var(--trait); color:var(--doux); }
.ya-alerte small { display:block; margin-top:3px; color:var(--doux); font-size:11px; }
.ya-attente { position:relative; overflow:hidden; display:flex; align-items:center; gap:10px; padding:8px 11px;
  border-radius:10px; background:var(--carte); border:1px solid var(--trait); }
.ya-attente .qui { flex:1; min-width:0; }
.ya-attente .qui b { display:block; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-attente .qui span { color:var(--doux); font-size:11.5px; }
.ya-attente time { font:650 14px/1 ui-monospace,Consolas,monospace; font-variant-numeric:tabular-nums; color:var(--vert); }
.ya-attente i { position:absolute; left:0; bottom:0; height:2px; width:0; background:var(--vert); transition:width 1s linear; }
.ya-attente.proche time { color:var(--orange); } .ya-attente.proche i { background:var(--orange); }
.ya-attente.depasse time { color:var(--rouge); } .ya-attente.depasse i { background:var(--rouge); }
.ya-attente.depasse { border-color:rgba(240,85,90,.4); }
.ya-calme { text-align:center; color:var(--doux); padding:14px 8px; border:1px dashed var(--trait); border-radius:10px; }
.ya-calme b { display:block; color:var(--vert); font-size:14px; margin-bottom:2px; }
.ya-pied { display:flex; gap:8px; align-items:center; justify-content:space-between; color:var(--doux); font-size:11px; }
.ya-lien { all:unset; cursor:pointer; color:var(--doux); font-size:11px; text-decoration:underline; text-underline-offset:2px; }
.ya-lien:hover { color:var(--texte); }
@media (prefers-reduced-motion:reduce) { .ya-logo.rouge i { animation:none; } .ya-attente i { transition:none; } }
`;

  function h(balise, attributs) {
    const element = document.createElement(balise);
    for (const [nom, valeur] of Object.entries(attributs || {})) {
      if (valeur === null || valeur === undefined || valeur === false) continue;
      if (nom === 'classe') element.className = valeur;
      else if (nom === 'texte') element.textContent = valeur;
      else if (nom.startsWith('sur')) element.addEventListener(nom.slice(3), valeur);
      else element.setAttribute(nom, valeur === true ? '' : valeur);
    }
    for (let i = 2; i < arguments.length; i++) {
      const enfant = arguments[i];
      if (enfant === null || enfant === undefined || enfant === false) continue;
      element.append(enfant);
    }
    return element;
  }

  function minutes(secondes) {
    if (secondes === null || secondes === undefined) return '—';
    const m = Math.floor(Math.max(0, secondes) / 60);
    return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0');
  }

  function chrono(secondes) {
    const s = Math.max(0, Math.floor(secondes));
    const m = Math.floor(s / 60);
    return (m < 60 ? m : Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0')) + ':' + String(s % 60).padStart(2, '0');
  }

  function heure(epoque) {
    return new Date(epoque * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  }

  const VERDICTS = { bon: 'Bon rythme', moyen: 'À surveiller', mauvais: 'Trop lent', neutre: 'En attente de données' };
  const ERREURS = {
    hors_ligne: 'Connexion au serveur impossible pour le moment. Tes temps continuent d’être suivis.',
    serveur: 'Le serveur de l’agence ne répond pas correctement. Nouvel essai dans quelques secondes.',
    acces_retire: 'Ton accès a été retiré. Demande un nouveau code à ton manager.',
  };
  const REFUS = {
    code_refuse: 'Code refusé : il est faux, déjà utilisé ou expiré.',
    trop_d_essais: 'Trop d’essais. Réessaie dans un quart d’heure.',
    hors_ligne: 'Connexion au serveur impossible. Vérifie ta connexion puis réessaie.',
  };

  // Couleur d'ensemble : ce que la bulle et l'icone du panneau montrent d'un coup d'oeil.
  function niveau(etat) {
    const vue = etat.vue;
    if (!etat.appaire || etat.role !== 'chatter' || !vue || !vue.known) return 'gris';
    if (!vue.shift) return vue.working_without_shift || vue.expected_now ? 'orange' : 'gris';
    if (vue.alerts.some((a) => a.active)) return 'rouge';
    const seuil = vue.threshold;
    if (vue.waits.some((w) => attendu(w, etat) >= seuil * 0.7)) return 'orange';
    return 'vert';
  }

  // Le serveur donne une attente en secondes a l'instant de sa reponse : on la fait courir localement.
  function attendu(attente, etat) {
    return attente.waited + (Date.now() - (etat.recu || Date.now())) / 1000;
  }

  function signature(etat, extra) {
    const vue = etat.vue;
    return JSON.stringify([etat.appaire, etat.role, etat.nom, etat.erreur, extra || null, vue && [
      vue.known, vue.shift && vue.shift.started_at, vue.working_without_shift, vue.expected_now, vue.planned, vue.rest_today,
      vue.waits.map((w) => [w.id, w.mine, w.alert]), vue.alerts.map((a) => [a.id, a.active, a.text]),
      vue.stats && [vue.stats.answers, Math.round((vue.stats.median || 0) / 60), vue.stats.exceeded, vue.stats.verdict],
    ]]);
  }

  // actions : { appairer(code) -> Promise<{ok, motif}>, shift(action), deconnecter(), tableau() }
  function rendre(racine, etat, actions, memoire) {
    memoire = memoire || {};
    const marque = signature(etat, memoire.refus);
    if (racine.dataset.marque === marque) { tic(racine, etat); return; }
    racine.dataset.marque = marque;
    racine.replaceChildren();
    const vue = etat.vue;
    const couleur = niveau(etat);
    const tete = h('div', { classe: 'ya-tete' },
      h('div', { classe: 'ya-logo ' + couleur }, h('i')),
      h('div', { classe: 'ya-titre' }, h('b', { texte: etat.nom || 'YouL4b Assistant' }),
        h('span', { texte: !etat.appaire ? 'Non connecté' : etat.role === 'manager' ? 'Manager'
          : vue && vue.shift ? 'En shift depuis ' + heure(vue.shift.started_at)
            : vue && vue.rest_today ? 'Jour de repos' : vue && vue.planned ? 'En pause · créneau ' + vue.planned : 'En pause' })));
    const corps = h('div', { classe: 'ya-corps' });
    racine.append(h('div', { classe: 'ya' }, tete, corps));

    if (etat.erreur && ERREURS[etat.erreur]) corps.append(h('p', { classe: 'ya-avis', texte: ERREURS[etat.erreur] }));

    if (!etat.appaire) {
      const champ = h('input', { classe: 'ya-champ', placeholder: 'XXXX-XXXX', maxlength: '11', autocomplete: 'off',
        spellcheck: 'false', 'aria-label': 'Code d’accès' });
      const bouton = h('button', { classe: 'ya-bouton', texte: 'Connecter l’assistant' });
      const valider = async () => {
        if (champ.value.trim().length < 8) { champ.focus(); return; }
        bouton.disabled = true; bouton.textContent = 'Connexion…';
        const retour = await actions.appairer(champ.value.trim());
        if (!retour || !retour.ok) {
          memoire.refus = (retour && retour.motif) || 'hors_ligne';
          bouton.disabled = false; bouton.textContent = 'Connecter l’assistant';
          avis.textContent = REFUS[memoire.refus]; avis.hidden = false;
        } else { memoire.refus = null; }
      };
      const avis = h('p', { classe: 'ya-avis rouge', texte: REFUS[memoire.refus] || '' });
      avis.hidden = !memoire.refus;
      champ.addEventListener('keydown', (e) => { if (e.key === 'Enter') valider(); e.stopPropagation(); });
      champ.addEventListener('keyup', (e) => e.stopPropagation());
      champ.addEventListener('keypress', (e) => e.stopPropagation());
      bouton.addEventListener('click', valider);
      corps.append(h('p', { classe: 'ya-texte', texte: 'Saisis le code que ton manager t’a remis. Il ne sert qu’une fois.' }),
        champ, avis, bouton);
      return;
    }

    if (etat.role === 'manager') {
      corps.append(h('p', { classe: 'ya-texte', texte: 'Ton tableau montre en direct qui chatte, qui a reçu quelle alerte et le bilan de chaque shift.' }),
        h('button', { classe: 'ya-bouton', texte: 'Ouvrir le tableau', surclick: () => actions.tableau() }),
        h('div', { classe: 'ya-pied' }, h('span'), h('button', { classe: 'ya-lien', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    if (!vue) { corps.append(h('p', { classe: 'ya-texte', texte: 'Chargement…' })); return; }
    if (!vue.known) {
      corps.append(h('p', { classe: 'ya-avis', texte: 'Ton compte n’apparaît plus dans l’équipe MyPuls de l’agence. Préviens ton manager.' }),
        h('div', { classe: 'ya-pied' }, h('span'), h('button', { classe: 'ya-lien', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    if (!vue.shift) {
      if (vue.working_without_shift) corps.append(h('p', { classe: 'ya-avis', texte: 'Tu chattes en ce moment, mais ton assistant est en pause.' }));
      else if (vue.expected_now) corps.append(h('p', { classe: 'ya-avis', texte: 'Ton créneau (' + vue.planned + ') a commencé.' }));
      corps.append(
        h('p', { classe: 'ya-texte' }, 'Active l’assistant quand tu commences à chatter : il te montre qui attend, depuis combien de temps, et te prévient avant que ça dérape.'),
        h('button', { classe: 'ya-bouton', texte: 'Commencer mon shift', surclick: (e) => { e.currentTarget.disabled = true; actions.shift('debut'); } }),
        h('div', { classe: 'ya-pied' }, h('span', { texte: vue.models.length ? vue.models.length + ' modèle(s) : ' + vue.models.slice(0, 3).join(', ') + (vue.models.length > 3 ? '…' : '') : 'Aucun modèle suivi' }),
          h('button', { classe: 'ya-lien', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    const stats = vue.stats || { answers: 0, median: null, exceeded: 0, verdict: 'neutre' };
    tete.append(h('span', { classe: 'ya-puce ' + stats.verdict, texte: VERDICTS[stats.verdict] }));
    corps.append(h('div', { classe: 'ya-rubrique' }, h('span', { texte: 'Tes 30 dernières minutes' })));
    corps.append(h('div', { classe: 'ya-chiffres' },
      h('div', { classe: 'ya-chiffre' }, h('b', { texte: String(stats.answers) }), h('span', { texte: 'réponses' })),
      h('div', { classe: 'ya-chiffre' }, h('b', { texte: minutes(stats.median) }), h('span', { texte: 'médiane' })),
      h('div', { classe: 'ya-chiffre' + (stats.exceeded ? ' alerte' : '') }, h('b', { texte: String(stats.exceeded) }), h('span', { texte: 'hors limite' }))));

    const actives = vue.alerts.filter((a) => a.active);
    const passees = vue.alerts.filter((a) => !a.active).slice(0, 3);
    if (actives.length || passees.length) {
      const liste = h('div', { classe: 'ya-liste' });
      for (const alerte of actives) liste.append(h('div', { classe: 'ya-alerte n' + alerte.level, texte: alerte.text }));
      for (const alerte of passees) {
        liste.append(h('div', { classe: 'ya-alerte passee' }, alerte.text, h('small', { texte: 'Réglée · signalée à ' + heure(alerte.at) })));
      }
      corps.append(h('div', { classe: 'ya-rubrique' }, h('span', { texte: actives.length ? 'Alertes (' + actives.length + ')' : 'Alertes réglées' })), liste);
    }

    corps.append(h('div', { classe: 'ya-rubrique' }, h('span', { texte: 'En attente (' + vue.waits.length + ')' }),
      h('span', { texte: 'limite ' + minutes(vue.threshold) })));
    if (!vue.waits.length) {
      corps.append(h('div', { classe: 'ya-calme' }, h('b', { texte: 'Tout est répondu' }), 'Aucune conversation n’attend sur tes modèles.'));
    } else {
      const liste = h('div', { classe: 'ya-liste' });
      for (const attente of vue.waits) {
        liste.append(h('div', { classe: 'ya-attente', 'data-attente': String(attente.waited) },
          h('div', { classe: 'qui' }, h('b', { texte: attente.fan }),
            h('span', { texte: attente.model + (attente.mine ? ' · à toi' : attente.alert === 'shared' ? ' · personne ne l’a prise' : '') })),
          h('time', { texte: chrono(attendu(attente, etat)) }), h('i')));
      }
      corps.append(liste);
    }
    corps.append(h('div', { classe: 'ya-pied' },
      h('button', { classe: 'ya-bouton discret', texte: 'Terminer mon shift', surclick: (e) => { e.currentTarget.disabled = true; actions.shift('fin'); } })));
    tic(racine, etat);
  }

  // Fait courir les chronos sans reconstruire le panneau.
  function tic(racine, etat) {
    const vue = etat.vue;
    if (!vue || !vue.shift) return;
    const ecoule = (Date.now() - (etat.recu || Date.now())) / 1000;
    racine.querySelectorAll('.ya-attente').forEach((ligne) => {
      const secondes = Number(ligne.dataset.attente) + ecoule;
      ligne.querySelector('time').textContent = chrono(secondes);
      ligne.querySelector('i').style.width = Math.min(100, (secondes / vue.threshold) * 100) + '%';
      ligne.classList.toggle('proche', secondes >= vue.threshold * 0.7 && secondes < vue.threshold);
      ligne.classList.toggle('depasse', secondes >= vue.threshold);
    });
    const logo = racine.querySelector('.ya-logo');
    if (logo) logo.className = 'ya-logo ' + niveau(etat);
  }

  globalThis.AssistantYoul4b = { STYLE, h, rendre, tic, niveau, attendu, chrono, minutes, heure };
})();
