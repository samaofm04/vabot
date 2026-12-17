// YouL4b Assistant — le tableau du manager : qui chatte, qui a recu quelle alerte, les shifts termines.
// Tout le texte passe par textContent.
(function () {
  const SERVEUR = globalThis.SERVEUR_ASSISTANT || 'https://youl4b.com';
  const $ = (id) => document.getElementById(id);
  const SECTIONS = { mym: 'MYM', onlyfans: 'OnlyFans' };
  const VERDICTS = { bon: 'Bon rythme', moyen: 'À surveiller', mauvais: 'Trop lent', neutre: '—' };
  const ETATS = { shift: 'En shift', sans_assistant: 'Sans assistant', absent: 'Absent', repos: 'En repos', pause: 'En pause' };
  const INITIALES = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  const GENRES = { wait: 'Attente', trend: 'Tendance', idle: 'Inactivité' };
  const FINS = { chatter: '', lost: ' · extension fermée' };
  // Les alertes recues, en clair : seules celles qui existent sont montrees.
  const alertes = (compte) => {
    const puces = ['wait', 'trend', 'idle'].filter((g) => compte[g]).map((g, i) => h('span', { classe: 'compte vif' + (g === 'wait' ? '' : ' n2'), texte: GENRES[g] + ' ' + compte[g] }));
    return puces.length ? puces : [h('span', { classe: 'doux', texte: '—' })];
  };
  const depuis = (s) => (s < 60 ? 'à l’instant' : 'il y a ' + minutes(s));
  let jeton = null, membres = [];

  function h(balise, attributs) {
    const element = document.createElement(balise);
    for (const [nom, valeur] of Object.entries(attributs || {})) {
      if (valeur === null || valeur === undefined || valeur === false) continue;
      if (nom === 'classe') element.className = valeur; else if (nom === 'texte') element.textContent = valeur;
      else element.setAttribute(nom, valeur);
    }
    for (let i = 2; i < arguments.length; i++) if (arguments[i] !== null && arguments[i] !== undefined && arguments[i] !== false) element.append(arguments[i]);
    return element;
  }
  const minutes = (s) => { if (s === null || s === undefined) return '—'; const m = Math.floor(Math.max(0, s) / 60); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0'); };
  const heure = (e) => new Date(e * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  const jour = (e) => new Date(e * 1000).toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' }) + ' ' + heure(e);

  async function appel(chemin, corps) {
    const entetes = { Accept: 'application/json', Authorization: 'Bearer ' + jeton };
    if (corps) entetes['Content-Type'] = 'application/json';
    try {
      const reponse = await fetch(SERVEUR + chemin, { method: corps ? 'POST' : 'GET', headers: entetes, cache: 'no-store',
        credentials: 'omit', body: corps ? JSON.stringify(corps) : undefined });
      let donnees = null;
      try { donnees = await reponse.json(); } catch (e) { /* pas du JSON */ }
      return { code: reponse.status, donnees };
    } catch (e) { return { code: 0, donnees: null }; }
  }

  function avis(texte) { $('avis').textContent = texte || ''; $('avis').hidden = !texte; }

  function tableau(element, entetes, lignes, vide) {
    element.replaceChildren();
    if (!lignes.length) { element.append(h('tbody', null, h('tr', null, h('td', { classe: 'vide', texte: vide })))); return; }
    element.append(h('thead', null, h('tr', null, ...entetes.map((e) => h('th', { classe: e[1] || null, texte: e[0] })))),
      h('tbody', null, ...lignes));
  }

  function dessiner(nom, vue) {
    const section = vue.platforms ? vue.platforms.map((p) => SECTIONS[p] || p).join(' + ') : 'Toute l’agence';
    $('qui').textContent = nom + ' · section ' + section + ' · limite ' + minutes(vue.threshold);
    $('maj').textContent = 'Mis à jour à ' + heure(vue.now);
    const t = vue.totals;
    $('tuiles').replaceChildren(...[
      [t.on_shift, 'chatteurs en shift', t.on_shift ? 'vert' : ''],
      [t.without_assistant, 'chattent sans assistant', t.without_assistant ? 'orange' : ''],
      [t.absent || 0, 'attendus et absents', t.absent ? 'rouge' : ''],
      [t.active_alerts, 'alertes en cours', t.active_alerts ? 'rouge' : ''],
      [t.open, 'conversations en attente', ''],
      [t.over, 'au-delà de ' + minutes(vue.threshold), t.over ? 'rouge' : ''],
    ].map((x) => h('div', { classe: 'tuile ' + x[2] }, h('b', { texte: String(x[0]) }), h('span', { texte: x[1] }))));

    $('autres').textContent = vue.others ? vue.others + ' autre(s) membre(s) sans activité sur la période' : '';
    tableau($('chatteurs'),
      [['Chatteur'], ['État'], ['Dernier message'], ['Réponses', 'num'], ['Médiane', 'num'], ['Hors limite', 'num'], ['Alertes reçues'], ['30 min']],
      vue.people.map((p) => h('tr', null,
        h('td', { classe: 'nom' }, h('b', { texte: p.label }), h('span', { texte: p.working_on.length ? p.working_on.join(', ') : 'aucun message récent' })),
        h('td', null, h('span', { classe: 'puce ' + p.state, texte: ETATS[p.state] + (p.shift_started_at ? ' · ' + heure(p.shift_started_at) : '') }),
          p.planned ? h('div', { classe: 'doux', texte: 'créneau ' + p.planned }) : null,
          !p.paired ? h('div', { classe: 'doux', texte: 'extension non installée' }) : null),
        h('td', { texte: p.last_sent_at ? depuis(vue.now - p.last_sent_at) : '—' }),
        h('td', { classe: 'num', texte: String(p.stats.answers) }),
        h('td', { classe: 'num', texte: minutes(p.stats.median) }),
        h('td', { classe: 'num', texte: String(p.stats.exceeded) }),
        h('td', { classe: 'souple' }, ...alertes(p.alerts)),
        h('td', null, h('span', { classe: 'puce ' + p.verdict, texte: VERDICTS[p.verdict] })))),
      'Personne ne chatte sur la période.');

    tableau($('shifts'),
      [['Chatteur'], ['Shift'], ['Durée', 'num'], ['Réponses', 'num'], ['Médiane', 'num'], ['Hors limite', 'num'], ['Alertes reçues'], ['Bilan']],
      vue.shifts.map((s) => h('tr', null,
        h('td', { classe: 'nom' }, h('b', { texte: s.label })),
        h('td', { texte: jour(s.started_at) + ' → ' + heure(s.ended_at) + (FINS[s.basis] || '') }),
        h('td', { classe: 'num', texte: minutes(s.ended_at - s.started_at) }),
        h('td', { classe: 'num', texte: String(s.summary.answers) }), h('td', { classe: 'num', texte: minutes(s.summary.median) }),
        h('td', { classe: 'num', texte: String(s.summary.exceeded) }),
        h('td', { classe: 'souple' }, ...alertes(s.summary.alerts)),
        h('td', null, h('span', { classe: 'puce ' + s.summary.verdict, texte: VERDICTS[s.summary.verdict] })))),
      'Aucun shift terminé pour le moment.');

    $('fil').replaceChildren(...(vue.feed.length ? vue.feed.map((f) => h('div', { classe: 'evenement n' + f.level + (f.active ? ' actif' : '') },
      h('header', null, h('b', { texte: f.label }), h('span', { texte: GENRES[f.kind] + ' · ' + heure(f.at) + (f.active ? ' · en cours' : ' · réglée') })),
      h('p', { texte: f.text }))) : [h('p', { classe: 'vide', texte: 'Aucune alerte sur la période.' })]));

    $('modeles').replaceChildren(...(vue.models.length ? vue.models.map((m) => h('div', { classe: 'modele' },
      h('div', null, h('b', { texte: m.model }), h('small', { texte: ' ' + (SECTIONS[m.platform] || '') })),
      h('div', null, h('span', { classe: 'compte' + (m.over ? ' vif' : ''), texte: m.open + ' en attente' }),
        m.oldest !== null ? h('small', { texte: 'plus ancienne ' + minutes(m.oldest) }) : null))) : [h('p', { classe: 'vide', texte: 'Aucun modèle suivi.' })]));
    $('contenu').hidden = false;
  }

  async function actualiser() {
    if (!jeton) return;
    const reponse = await appel('/watchdog/assistant/equipe?heures=' + $('periode').value);
    if (reponse.code === 401) { avis('Cet accès n’est pas un accès manager, ou il a été retiré. Reconnecte l’extension avec ton code manager.'); $('contenu').hidden = true; return; }
    if (reponse.code !== 200 || !reponse.donnees || !reponse.donnees.ok) { avis('Le serveur ne répond pas pour le moment. Nouvel essai dans quelques secondes.'); return; }
    avis('');
    dessiner(reponse.donnees.nom, reponse.donnees.vue);
  }

  function lister() {
    const filtre = $('filtre').value.trim().toLowerCase();
    $('membres').replaceChildren(...membres.filter((m) => !filtre || m.label.toLowerCase().includes(filtre)).map((m) =>
      h('option', { value: String(m.user_id), texte: m.label + (m.paired ? ' · déjà équipé' : '') + ' — ' + m.models.slice(0, 3).join(', ') })));
  }

  $('inviter').addEventListener('click', async () => {
    $('code').hidden = true; $('filtre').value = '';
    const reponse = await appel('/watchdog/assistant/membres');
    membres = reponse.code === 200 && reponse.donnees ? reponse.donnees.membres : [];
    lister(); $('boite-inviter').showModal();
  });
  $('filtre').addEventListener('input', lister);
  $('creer').addEventListener('click', async () => {
    const choix = $('membres').value;
    if (!choix) { $('membres').focus(); return; }
    $('creer').disabled = true;
    const reponse = await appel('/watchdog/assistant/inviter', { membre: Number(choix) });
    $('creer').disabled = false;
    $('code').hidden = false;
    $('code').textContent = reponse.code === 200 && reponse.donnees && reponse.donnees.ok ? reponse.donnees.code : 'Code non créé';
  });
  // --- Planning : le manager regle les jours de repos de ses chatteurs.
  function planifier(reponse) {
    const bon = reponse.code === 200 && reponse.donnees && reponse.donnees.ok;
    $('avis-planning').hidden = bon;
    if (!bon) { $('avis-planning').textContent = 'Le planning n’a pas pu être lu ou modifié. Réessaie dans un instant.'; return; }
    const jours = reponse.donnees.jours, lignes = reponse.donnees.planning;
    const regler = async (corps) => { planifier(await appel('/watchdog/assistant/repos', corps)); actualiser(); };
    $('lignes-planning').replaceChildren(...(lignes.length ? lignes.map((l) => {
      const semaine = h('div', { classe: 'jours' }, ...jours.map((nom, i) => {
        const actif = l.weekly.includes(i);
        const bouton = h('button', { classe: 'jour' + (actif ? ' actif' : ''), type: 'button', title: (actif ? 'En repos le ' : 'Travaille le ') + nom,
          'aria-pressed': String(actif), 'aria-label': 'Repos le ' + nom, texte: INITIALES[i] });
        bouton.addEventListener('click', () => regler({ membre: l.user_id, jours: actif ? l.weekly.filter((j) => j !== i) : l.weekly.concat(i) }));
        return bouton;
      }));
      const ceJour = h('button', { classe: 'jour long' + (l.rest_today ? ' actif' : ''), type: 'button', 'aria-pressed': String(l.rest_today),
        texte: (l.rest_today ? 'En repos ce ' : 'Repos ce ') + l.day });
      ceJour.addEventListener('click', () => regler({ membre: l.user_id, aujourd_hui: !l.rest_today }));
      return h('div', { classe: 'ligne-planning' },
        h('div', { classe: 'nom' }, h('b', { texte: l.label }),
          h('span', { texte: (l.slot || 'créneau à préciser') + (l.weekly.length ? ' · repos : ' + l.weekly.map((j) => jours[j]).join(', ') : '') })),
        semaine, ceJour);
    }) : [h('p', { classe: 'vide', texte: 'Aucun chatteur de ta section n’est au planning. Le propriétaire l’importe depuis la page Watchdog du site.' })]));
  }
  $('planning').addEventListener('click', async () => {
    $('lignes-planning').replaceChildren(); $('avis-planning').hidden = true;
    $('boite-planning').showModal();
    planifier(await appel('/watchdog/assistant/creneaux'));
  });
  $('effacer').addEventListener('click', () => $('boite-effacer').showModal());
  $('confirmer').addEventListener('click', async () => {
    $('confirmer').disabled = true;
    const reponse = await appel('/watchdog/assistant/effacer', { confirmer: true });
    $('confirmer').disabled = false; $('boite-effacer').close();
    avis(reponse.code === 200 && reponse.donnees && reponse.donnees.ok
      ? 'Données effacées : ' + reponse.donnees.discussions + ' discussion(s) close(s) supprimée(s). Le compteur repart de maintenant.'
      : 'Effacement impossible pour le moment : rien n’a été supprimé.');
    actualiser();
  });
  document.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
  $('periode').addEventListener('change', actualiser);

  chrome.storage.local.get(['jeton', 'role'], (garde) => {
    if (!garde.jeton) { avis('Extension non connectée : clique sur l’icône de l’assistant et saisis ton code manager.'); return; }
    jeton = garde.jeton;
    actualiser();
    setInterval(() => { if (!document.hidden) actualiser(); }, 15000);
  });
})();
