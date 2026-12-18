// YouL4b Assistant — le tableau du manager.
// Trois vues : « En direct » (qui chatte, les alertes des chatteurs, les subs non pris, le rapport),
// « Acces » (ajouter un chatteur, retirer un acces) et « Planning » (les jours de repos).
// Tout le texte passe par textContent.
(function () {
  const SERVEUR = globalThis.SERVEUR_ASSISTANT || 'https://youl4b.com';
  const $ = (id) => document.getElementById(id);
  const SECTIONS = { mym: 'MYM', onlyfans: 'OnlyFans' };
  const VERDICTS = { bon: 'Bon rythme', moyen: 'À surveiller', mauvais: 'Trop lent', neutre: '—' };
  const ETATS = { shift: 'En shift', sans_assistant: 'Sans assistant', absent: 'Absent', repos: 'En repos', pause: 'En pause' };
  const INITIALES = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  const GENRES = { wait: 'Conversation', free: 'Sub non pris', trend: 'Tendance', quiet: 'N’écrit plus', idle: 'Inactivité' };
  const COURTS = { wait: 'Conv.', free: 'Non pris', trend: 'Tendance', quiet: 'Pause', idle: 'Inactivité' };
  const CLASSES = { wait: 'vif', free: 'bleu', trend: 'n2', quiet: 'n2', idle: 'n2' };
  const FINS = { chatter: '', lost: ' · extension fermée', revoked: ' · accès retiré' };
  const TITRES = { direct: 'En direct', acces: 'Accès', planning: 'Planning' };
  let jeton = null, membres = [], vueCourante = 'direct', derniere = null, aSupprimer = null;
  // La note : la part des réponses arrivées à temps, sur la période.
  const note = (s) => (s && typeof s.score === 'number' ? s.score + ' %' : '—');
  const ouverts = new Set(), details = new Map();

  function h(balise, attributs) {
    const element = document.createElement(balise);
    for (const [nom, valeur] of Object.entries(attributs || {})) {
      if (valeur === null || valeur === undefined || valeur === false) continue;
      if (nom === 'classe') element.className = valeur; else if (nom === 'texte') element.textContent = valeur;
      else if (nom.startsWith('sur')) element.addEventListener(nom.slice(3), valeur);
      else element.setAttribute(nom, valeur);
    }
    for (let i = 2; i < arguments.length; i++) if (arguments[i] !== null && arguments[i] !== undefined && arguments[i] !== false) element.append(arguments[i]);
    return element;
  }
  function chevron() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'chevron'); svg.setAttribute('viewBox', '0 0 12 12'); svg.setAttribute('aria-hidden', 'true');
    const trait = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    trait.setAttribute('d', 'M2.5 4.5 6 8l3.5-3.5');
    svg.append(trait);
    return svg;
  }
  const minutes = (s) => { if (s === null || s === undefined) return '—'; const m = Math.floor(Math.max(0, s) / 60); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0'); };
  const heure = (e) => new Date(e * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  const jour = (e) => new Date(e * 1000).toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' }) + ' ' + heure(e);
  const depuis = (s) => (s < 60 ? 'à l’instant' : 'il y a ' + minutes(s));
  const periode = () => Number($('periode').value);
  const libelle = (heures) => (heures === 1 ? 'la dernière heure' : 'les ' + heures + ' dernières heures');
  // Les alertes recues, en clair : seules celles qui existent sont montrees.
  const alertes = (compte) => {
    const puces = ['wait', 'free', 'trend', 'quiet', 'idle'].filter((g) => compte[g]).map((g) => h('span', { classe: 'compte ' + CLASSES[g], title: GENRES[g], texte: COURTS[g] + ' ' + compte[g] }));
    return puces.length ? puces : [h('span', { classe: 'doux', texte: '—' })];
  };
  const compteur = (element, nombre, neutre) => { element.hidden = !nombre; element.textContent = String(nombre); element.classList.toggle('neutre', Boolean(neutre)); };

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
  const bon = (reponse) => reponse.code === 200 && reponse.donnees && reponse.donnees.ok;

  function avis(texte) { $('avis').textContent = texte || ''; $('avis').hidden = !texte; }

  function tableau(element, entetes, lignes, vide) {
    element.replaceChildren();
    if (!lignes.length) { element.append(h('tbody', null, h('tr', null, h('td', { classe: 'vide', texte: vide })))); return; }
    element.append(h('thead', null, h('tr', null, ...entetes.map((e) => h('th', { classe: e[1] || null, texte: e[0] })))),
      h('tbody', null, ...lignes));
  }

  // --- le rapport : une ligne par chatteur ; un clic ouvre le detail -----------------------------
  function detailRapport(d) {
    const s = d.stats;
    const boite = h('div', { classe: 'detail' },
      h('p', { classe: 'resume', texte: s.answers + ' réponse(s) · moyenne ' + minutes(s.average) + ' · médiane ' + minutes(s.median)
        + ' · plus longue ' + minutes(s.longest) + (s.dismissed ? ' · ' + s.dismissed + ' écartée(s)' : '') }),
      h('p', { classe: 'resume' }, h('span', { classe: 'puce ' + (VERDICTS[s.verdict] && s.verdict !== 'neutre' ? s.verdict : 'bleu'),
        texte: (s.verdict === 'neutre' ? 'Pas de réponse comptée' : VERDICTS[s.verdict]) + ' · note ' + note(s) }),
        ' ' + (s.counted || 0) + ' réponse(s) comptée(s), ' + s.exceeded + ' lente(s)'
        + (s.pauses ? ' · ' + s.pauses + ' pause(s) d’écriture, ' + minutes(s.pause_total) + ' au total' : ' · aucune pause d’écriture')));
    boite.append(h('h4', { texte: 'N’a pas répondu à temps (' + d.late.length + ')' }));
    if (!d.late.length) boite.append(h('p', { classe: 'vide', texte: 'Aucune réponse hors limite sur la période.' }));
    for (const l of d.late) {
      const quoi = l.state === 'open' ? 'attend depuis ' + minutes(l.waited)
        : l.state === 'answered' ? (l.by_other ? 'un collègue a répondu après ' : 'a répondu après ') + minutes(l.waited) : 'sortie de la liste sans réponse';
      boite.append(h('div', { classe: 'retard' + (l.state === 'open' ? ' ouvert' : '') },
        h('div', { classe: 'qui' }, h('b', { texte: l.fan }), h('span', { texte: l.model + (l.group === 'free' ? ' · sub non pris, il était seul dessus' : ' · sa conversation'
          + (l.seen === true ? ', vue sans réponse' : l.seen === false ? ', pas ouverte' : '')) })),
        h('div', { classe: 'combien' }, h('b', { texte: quoi }), h('span', { texte: 'le fan a écrit à ' + heure(l.since) }))));
    }
    if (d.alerts.length) {
      boite.append(h('h4', { texte: 'Alertes sur son rythme' }));
      for (const a of d.alerts) boite.append(h('div', { classe: 'retard' },
        h('div', { classe: 'qui' }, h('span', { texte: a.text })), h('div', { classe: 'combien' }, h('span', { texte: heure(a.at) + (a.active ? ' · en cours' : '') }))));
    }
    // Les moments où il a arrêté d'écrire (ni frappe dans MyPuls, ni message envoyé).
    const pauses = d.pauses || [];
    boite.append(h('h4', { texte: 'A arrêté d’écrire (' + pauses.length + ')' }));
    if (!pauses.length) boite.append(h('p', { classe: 'vide', texte: 'Aucune pause de plus de ' + minutes(d.quiet_after || 120) + ' sur la période.' }));
    for (const p of pauses) boite.append(h('div', { classe: 'retard' + (p.long ? ' ouvert' : '') },
      h('div', { classe: 'qui' }, h('b', { texte: 'de ' + heure(p.started_at) + (p.open ? ' · toujours en cours' : ' à ' + heure(p.ended_at)) }),
        h('span', { texte: p.long ? 'longue pause : plus de ' + minutes(d.long_pause || 300) : 'courte pause' })),
      h('div', { classe: 'combien' }, h('b', { texte: minutes(p.duration) }), h('span', { texte: 'sans écrire' }))));
    if (d.dismissed.length) {
      boite.append(h('h4', { texte: 'Conversations écartées de sa liste' }));
      for (const e of d.dismissed) boite.append(h('div', { classe: 'retard' },
        h('div', { classe: 'qui' }, h('b', { texte: e.fan }), h('span', { texte: e.model })),
        h('div', { classe: 'combien' }, h('span', { texte: 'écartée à ' + heure(e.at) + ' · après ' + minutes(e.waited) }))));
    }
    // Le rapport lu, le manager le supprime : rien n'est gardé inutilement.
    boite.append(h('div', { classe: 'fin-rapport' },
      h('span', { classe: 'doux', texte: d.erased_at ? 'Rapport remis à zéro le ' + jour(d.erased_at) + '.' : 'Rapport lu ? Tu peux le supprimer.' }),
      h('button', { classe: 'bouton danger', type: 'button', texte: 'Supprimer ce rapport', surclick: () => {
        aSupprimer = d.user_id; $('nom-efface').textContent = d.label; $('boite-effacer-membre').showModal();
      } })));
    return boite;
  }

  async function chargerDetail(identifiant) {
    const reponse = await appel('/watchdog/assistant/rapport?membre=' + identifiant + '&heures=' + periode());
    if (bon(reponse)) details.set(identifiant, reponse.donnees.detail); else details.set(identifiant, null);
    if (derniere) rapport(derniere);
  }

  function rapport(vue) {
    const r = vue.report || { answers: 0, exceeded: 0, alerts: {}, shifts: 0 };
    $('rapport-periode').textContent = r.answers + ' réponses sur ' + libelle(vue.hours);
    $('rapport-resume').replaceChildren(
      h('span', { classe: 'compte' + (r.exceeded ? ' vif' : ''), texte: r.exceeded + ' hors limite' }),
      (r.alerts.free || 0) ? h('span', { classe: 'compte bleu', texte: r.alerts.free + ' non pris' }) : null);
    const lignes = vue.people.filter((p) => p.period.answers || p.period.exceeded || p.period.dismissed || p.period.pauses || Object.values(p.alerts).some(Boolean))
      .sort((a, b) => b.period.exceeded - a.period.exceeded || (b.period.average || 0) - (a.period.average || 0));
    const corps = [];
    for (const p of lignes) {
      const ouvert = ouverts.has(p.user_id);
      corps.push(h('button', { classe: 'ligne-rapport', type: 'button', 'aria-expanded': String(ouvert), surclick: () => {
        if (ouverts.has(p.user_id)) ouverts.delete(p.user_id); else { ouverts.add(p.user_id); chargerDetail(p.user_id); }
        rapport(derniere);
      } },
      chevron(),
      h('span', { classe: 'qui' }, h('b', { texte: p.label }),
        h('span', { texte: p.period.answers + ' réponse(s)' + (p.period.dismissed ? ' · ' + p.period.dismissed + ' écartée(s)' : '') })),
      p.period.pauses ? h('span', { classe: 'compte' + (p.period.pauses_long ? ' n2' : ''), title: 'Pauses d’écriture : ' + minutes(p.period.pause_total) + ' au total',
        texte: p.period.pauses + ' pause(s)' }) : null,
      p.period.exceeded ? h('span', { classe: 'compte vif', texte: p.period.exceeded + ' hors limite' }) : null,
      p.period.verdict && p.period.verdict !== 'neutre' ? h('span', { classe: 'puce ' + p.period.verdict, title: 'Part des réponses arrivées à temps',
        texte: note(p.period) }) : null,
      h('span', { classe: 'temps' }, h('b', { texte: minutes(p.period.average) }), h('span', { texte: 'temps moyen' }))));
      if (ouvert) {
        const d = details.get(p.user_id);
        corps.push(d ? detailRapport(d) : h('div', { classe: 'detail' }, h('p', { classe: 'vide', texte: d === null ? 'Détail indisponible pour le moment.' : 'Chargement…' })));
      }
    }
    $('lignes-rapport').replaceChildren(...(corps.length ? corps : [h('p', { classe: 'vide', texte: 'Aucune réponse relevée sur la période.' })]));
    $('shifts').replaceChildren(...(vue.shifts.length ? vue.shifts.map((s) => h('div', { classe: 'ligne-rapport fixe' },
      h('span', { classe: 'qui' }, h('b', { texte: s.label }),
        h('span', { texte: jour(s.started_at) + ' → ' + heure(s.ended_at) + ' · ' + minutes(s.ended_at - s.started_at) + (FINS[s.basis] || '') })),
      s.summary.exceeded ? h('span', { classe: 'compte vif', texte: s.summary.exceeded + ' hors limite' }) : null,
      h('span', { classe: 'temps' }, h('b', { texte: minutes(s.summary.average === undefined ? s.summary.median : s.summary.average) }),
        h('span', { texte: s.summary.answers + ' réponse(s)' })))) : [h('p', { classe: 'vide', texte: 'Aucun shift terminé pour le moment.' })]));
  }

  function dessiner(nom, vue) {
    derniere = vue;
    const section = vue.platforms ? vue.platforms.map((p) => SECTIONS[p] || p).join(' + ') : 'Toute l’agence';
    $('moi').textContent = nom; $('section').textContent = 'Section ' + section;
    $('maj').textContent = 'Mis à jour à ' + heure(vue.now);
    if (vueCourante === 'direct') $('sous-titre').textContent = 'Limite de réponse : ' + minutes(vue.threshold);
    const t = vue.totals;
    compteur($('nb-direct'), t.active_alerts + (t.free_over || 0));
    $('tuiles').replaceChildren(...[
      [t.on_shift, 'en shift', t.on_shift ? 'vert' : 'vide', t.without_assistant ? t.without_assistant + ' sans assistant' : 'tous avec l’assistant'],
      [t.absent || 0, 'absents', t.absent ? 'rouge' : 'vide', 'attendus sur leur créneau'],
      [t.active_alerts, 'alertes', t.active_alerts ? 'rouge' : 'vide', 'en cours chez les chatteurs'],
      [t.free || 0, 'subs non pris', t.free_over ? 'rouge' : t.free ? '' : 'vide', (t.free_over || 0) + ' hors limite'],
      [t.open, 'en attente', t.open ? '' : 'vide', t.old ? '+ ' + t.old + ' de plus de 24 h, à part' : 'conversations, tous modèles'],
      [t.over, 'hors limite', t.over ? 'rouge' : 'vide', 'au-delà de ' + minutes(vue.threshold)],
    ].map((x) => h('div', { classe: 'tuile c-2 m-4 s-6 ' + x[2] }, h('b', { texte: String(x[0]) }), h('span', { texte: x[1] }), h('small', { texte: x[3] }))));

    $('autres').textContent = vue.others ? vue.others + ' autre(s) sans activité' : '';
    tableau($('chatteurs'),
      [['Chatteur'], ['État'], ['Réponses', 'num'], ['Moyenne', 'num'], ['Hors limite', 'num'], ['Alertes reçues'], ['30 min']],
      vue.people.map((p) => h('tr', null,
        h('td', { classe: 'nom' }, h('b', { texte: p.label }),
          h('span', { texte: p.working_on.length ? p.working_on.join(', ') + ' · ' + depuis(vue.now - p.last_sent_at) : 'aucun message récent' })),
        h('td', null, h('span', { classe: 'puce ' + p.state, texte: ETATS[p.state] + (p.shift_started_at ? ' · ' + heure(p.shift_started_at) : '') }),
          p.planned ? h('div', { classe: 'doux', texte: 'créneau ' + p.planned }) : null,
          !p.paired ? h('div', { classe: 'doux', texte: 'extension non installée' }) : null),
        h('td', { classe: 'num', texte: String(p.stats.answers) }),
        h('td', { classe: 'num', texte: minutes(p.stats.average) }),
        h('td', { classe: 'num', texte: String(p.stats.exceeded) }),
        h('td', { classe: 'souple' }, ...alertes(p.alerts)),
        h('td', null, p.verdict === 'neutre' ? h('span', { classe: 'doux', texte: '—' }) : h('span', { classe: 'puce ' + p.verdict, title: 'Réponses à temps sur 30 minutes', texte: VERDICTS[p.verdict] + ' · ' + note(p.stats) })))),
      'Personne ne chatte sur la période.');

    rapport(vue);
    for (const identifiant of ouverts) chargerDetailSilencieux(identifiant);

    compteur($('nb-alertes'), vue.feed.filter((f) => f.active).length);
    $('fil').replaceChildren(...(vue.feed.length ? vue.feed.map((f) => h('div', { classe: 'rangee n' + f.level + (f.active ? ' actif' : '') },
      h('i', { classe: 'point' }),
      h('div', { classe: 'qui' }, h('b', { texte: f.label }), h('span', { texte: f.text })),
      h('div', { classe: 'quand' }, h('b', { texte: heure(f.at) }), h('span', { texte: GENRES[f.kind] + (f.active ? ' · en cours' : ' · réglée') })))) : [h('p', { classe: 'vide', texte: 'Aucune alerte sur la période.' })]));

    const libres = vue.free || [];
    compteur($('nb-libres'), t.free || 0, !t.free_over);
    $('libres').replaceChildren(...(libres.length ? libres.map((f) => h('div', { classe: 'rangee libre actif' + (f.over ? ' n1' : '') },
      h('i', { classe: 'point' }),
      h('div', { classe: 'qui' }, h('b', { texte: f.fan + ' · ' + f.model }),
        h('span', { texte: (f.assigned ? (f.left_by ? 'assignée à ' + f.left_by + ', qui n’est pas en shift · ' : 'assignée dans MyPuls à un compte non reconnu · ')
          : f.left_by ? 'tenu par ' + f.left_by + ', qui n’y travaille plus · ' : 'jamais pris · ')
          + (f.at_work.length ? 'au travail : ' + f.at_work.join(', ') : 'personne au travail sur ce modèle')
          + (f.seen === true ? ' · vue' : f.seen === false ? ' · pas ouverte' : '') })),
      h('div', { classe: 'quand' }, h('b', { texte: minutes(f.waited) }), h('span', { texte: f.over ? 'hors limite' : 'en attente' })))) : [h('p', { classe: 'vide', texte: 'Aucun sub sans chatteur en ce moment.' })]));

    // Plus de 24 heures : rangees a part, sous les subs non pris. Elles restent consultables.
    const anciennes = vue.old || [];
    $('anciennes').hidden = !anciennes.length;
    $('nb-anciennes').textContent = String(t.old || anciennes.length);
    $('liste-anciennes').replaceChildren(...anciennes.map((f) => h('div', { classe: 'rangee ancienne' },
      h('i', { classe: 'point' }),
      h('div', { classe: 'qui' }, h('b', { texte: f.fan + ' · ' + f.model }),
        h('span', { texte: f.left_by ? 'dernier à lui avoir écrit : ' + f.left_by : 'jamais pris' })),
      h('div', { classe: 'quand' }, h('b', { texte: minutes(f.waited) }), h('span', { texte: 'sans réponse' })))));

    $('modeles').replaceChildren(...(vue.models.length ? vue.models.map((m) => h('div', { classe: 'modele' },
      h('header', null, h('b', { texte: m.model }), h('small', { texte: SECTIONS[m.platform] || '' })),
      h('div', null, h('span', { classe: 'compte' + (m.over ? ' vif' : ''), texte: m.open + ' en attente' }),
        m.free ? h('span', { classe: 'compte bleu', texte: m.free + ' non pris' }) : null),
      h('small', { texte: m.oldest !== null ? 'plus ancienne : ' + minutes(m.oldest) : 'tout est répondu' }))) : [h('p', { classe: 'vide', texte: 'Aucun modèle suivi.' })]));
  }

  // Les details deja ouverts suivent le rafraichissement, sans clignoter.
  async function chargerDetailSilencieux(identifiant) {
    const reponse = await appel('/watchdog/assistant/rapport?membre=' + identifiant + '&heures=' + periode());
    if (bon(reponse) && ouverts.has(identifiant)) { details.set(identifiant, reponse.donnees.detail); if (derniere) rapport(derniere); }
  }

  async function actualiser() {
    if (!jeton) return;
    const reponse = await appel('/watchdog/assistant/equipe?heures=' + periode());
    if (reponse.code === 401) { avis('Cet accès n’est pas un accès manager, ou il a été retiré. Reconnecte l’extension avec ton code manager.'); montrer(null); return; }
    if (!bon(reponse)) { avis('Le serveur ne répond pas pour le moment. Nouvel essai dans quelques secondes.'); return; }
    const collecte = reponse.donnees.vue.collect;
    avis(collecte && collecte.stale ? (collecte.at ? 'Le relevé des conversations est arrêté depuis ' + heure(collecte.at) + '.' : 'Le relevé des conversations ne tourne pas.')
      + ' Ce tableau n’est plus à jour et aucune alerte ne part. Le propriétaire le relance sur la page Watchdog du site.' : '');
    dessiner(reponse.donnees.nom, reponse.donnees.vue);
    if (!document.querySelector('.vue:not([hidden])')) montrer(vueCourante);
  }

  // --- acces : ajouter un chatteur, retirer un acces ---------------------------------------------
  function lister() {
    const filtre = $('filtre').value.trim().toLowerCase();
    const choix = membres.filter((m) => !filtre || m.label.toLowerCase().includes(filtre)).sort((a, b) => a.paired - b.paired || a.label.localeCompare(b.label));
    $('membres').replaceChildren(...(choix.length ? choix.map((m) => h('div', { classe: 'rang' },
      h('div', { classe: 'qui' }, h('b', { texte: m.label }), h('span', { texte: m.models.slice(0, 4).join(', ') })),
      m.paired ? h('span', { classe: 'puce shift', texte: 'Déjà équipé' }) : null,
      h('button', { classe: 'bouton petit' + (m.paired ? '' : ' fort'), type: 'button', texte: m.paired ? 'Nouveau code' : 'Créer un code',
        surclick: async (e) => {
          e.currentTarget.disabled = true;
          const reponse = await appel('/watchdog/assistant/inviter', { membre: m.user_id });
          $('code-cadre').hidden = false;
          $('code-pour').textContent = bon(reponse) ? 'Code pour ' + m.label + ' · valable 48 h, une seule fois' : 'Le code n’a pas pu être créé. Réessaie dans un instant.';
          $('code').textContent = bon(reponse) ? reponse.donnees.code : '—';
          $('copier').hidden = !bon(reponse); $('copier').textContent = 'Copier le code';
          chargerAcces();
        } }))) : [h('p', { classe: 'vide', texte: membres.length ? 'Aucun chatteur ne porte ce nom.' : 'Aucun chatteur dans ta section.' })]));
  }

  function poserAcces(lignes, maintenant) {
    compteur($('nb-acces'), lignes.filter((a) => a.kind === 'token').length, true);
    compteur($('nb-acces2'), lignes.length, true);
    $('acces').replaceChildren(...(lignes.length ? lignes.map((a) => {
      const etat = a.kind === 'code' ? ['bleu', 'Code en attente'] : a.on_shift ? ['shift', 'En shift'] : ['', 'Connecté'];
      const precision = a.kind === 'code' ? 'expire dans ' + minutes(a.expires_at - maintenant)
        : a.last_seen_at ? 'extension vue ' + depuis(maintenant - a.last_seen_at) : 'extension jamais vue';
      const retirer = h('button', { classe: 'bouton petit', type: 'button', texte: a.kind === 'code' ? 'Annuler' : 'Retirer' });
      // Deux clics : le premier arme le bouton quelques secondes, le second retire.
      retirer.addEventListener('click', async () => {
        if (!retirer.dataset.arme) {
          retirer.dataset.arme = '1'; retirer.classList.add('danger'); retirer.textContent = 'Confirmer';
          setTimeout(() => { delete retirer.dataset.arme; retirer.classList.remove('danger'); retirer.textContent = a.kind === 'code' ? 'Annuler' : 'Retirer'; }, 4000);
          return;
        }
        retirer.disabled = true;
        const reponse = await appel('/watchdog/assistant/retirer', { acces: a.id });
        if (bon(reponse)) { poserAcces(reponse.donnees.acces, Date.now() / 1000); chargerMembres(); actualiser(); }
        else avis('Cet accès n’a pas pu être retiré. Réessaie dans un instant.');
      });
      return h('div', { classe: 'rang' },
        h('div', { classe: 'qui' }, h('b', { texte: a.label }), h('span', { texte: precision })),
        h('span', { classe: 'puce ' + etat[0], texte: etat[1] }), retirer);
    }) : [h('p', { classe: 'vide', texte: 'Aucun accès pour le moment. Ajoute un chatteur dans la colonne de gauche.' })]));
  }
  async function chargerAcces() {
    const reponse = await appel('/watchdog/assistant/acces');
    if (bon(reponse)) poserAcces(reponse.donnees.acces, Date.now() / 1000);
  }
  async function chargerMembres() {
    const reponse = await appel('/watchdog/assistant/membres');
    membres = bon(reponse) ? reponse.donnees.membres : [];
    lister();
  }
  $('filtre').addEventListener('input', lister);
  $('copier').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('code').textContent); $('copier').textContent = 'Copié'; } catch (e) { $('copier').textContent = 'Sélectionne le code pour le copier'; }
  });

  // --- planning : le manager regle les jours de repos de ses chatteurs ---------------------------
  function planifier(reponse) {
    $('avis-planning').hidden = bon(reponse);
    if (!bon(reponse)) { $('avis-planning').textContent = 'Le planning n’a pas pu être lu ou modifié. Réessaie dans un instant.'; return; }
    const jours = reponse.donnees.jours, lignes = reponse.donnees.planning;
    const regler = async (corps) => { planifier(await appel('/watchdog/assistant/repos', corps)); actualiser(); };
    $('lignes-planning').replaceChildren(...(lignes.length ? lignes.map((l) => {
      const semaine = h('div', { classe: 'jours' }, ...jours.map((nom, i) => {
        const actif = l.weekly.includes(i);
        return h('button', { classe: 'jour' + (actif ? ' actif' : ''), type: 'button', title: (actif ? 'En repos le ' : 'Travaille le ') + nom,
          'aria-pressed': String(actif), 'aria-label': 'Repos le ' + nom, texte: INITIALES[i],
          surclick: () => regler({ membre: l.user_id, jours: actif ? l.weekly.filter((j) => j !== i) : l.weekly.concat(i) }) });
      }));
      const ceJour = h('button', { classe: 'jour long' + (l.rest_today ? ' actif' : ''), type: 'button', 'aria-pressed': String(l.rest_today),
        texte: (l.rest_today ? 'En repos ce ' : 'Repos ce ') + l.day, surclick: () => regler({ membre: l.user_id, aujourd_hui: !l.rest_today }) });
      return h('div', { classe: 'ligne-planning' },
        h('div', { classe: 'nom' }, h('b', { texte: l.label }),
          h('span', { texte: (l.slot || 'créneau à préciser') + (l.weekly.length ? ' · repos : ' + l.weekly.map((j) => jours[j]).join(', ') : '') })),
        semaine, ceJour);
    }) : [h('p', { classe: 'vide', texte: 'Aucun chatteur de ta section n’est au planning. Le propriétaire l’importe depuis la page Watchdog du site.' })]));
  }

  // --- navigation --------------------------------------------------------------------------------
  function montrer(vue) {
    document.querySelectorAll('.vue').forEach((element) => { element.hidden = element.id !== 'vue-' + vue; });
    document.querySelectorAll('.entree[data-vue]').forEach((entree) => {
      if (entree.dataset.vue === vue) entree.setAttribute('aria-current', 'page'); else entree.removeAttribute('aria-current');
    });
    if (!vue) return;
    vueCourante = vue;
    $('titre').textContent = TITRES[vue];
    $('sous-titre').textContent = vue === 'direct' ? (derniere ? 'Limite de réponse : ' + minutes(derniere.threshold) : '')
      : vue === 'acces' ? 'Qui a l’assistant, et qui peut l’avoir' : 'Créneaux et jours de repos de ta section';
    document.querySelector('.periode').hidden = vue !== 'direct';
    if (vue === 'acces') { chargerMembres(); chargerAcces(); }
    if (vue === 'planning') appel('/watchdog/assistant/creneaux').then(planifier);
    try { history.replaceState(null, '', '#' + vue); } catch (e) { /* page sans historique */ }
  }
  document.querySelectorAll('.entree[data-vue]').forEach((entree) => entree.addEventListener('click', () => { if (jeton) montrer(entree.dataset.vue); }));
  $('ajouter').addEventListener('click', () => { if (!jeton) return; $('code-cadre').hidden = true; montrer('acces'); $('filtre').focus(); });

  $('effacer').addEventListener('click', () => { if (jeton) $('boite-effacer').showModal(); });
  $('confirmer').addEventListener('click', async () => {
    $('confirmer').disabled = true;
    const reponse = await appel('/watchdog/assistant/effacer', { confirmer: true });
    $('confirmer').disabled = false; $('boite-effacer').close();
    avis(bon(reponse) ? 'Données effacées : ' + reponse.donnees.discussions + ' discussion(s) close(s) supprimée(s). Le compteur repart de maintenant.'
      : 'Effacement impossible pour le moment : rien n’a été supprimé.');
    details.clear();
    actualiser();
  });
  $('confirmer-membre').addEventListener('click', async () => {
    if (aSupprimer === null) return;
    $('confirmer-membre').disabled = true;
    const membre = aSupprimer;
    const reponse = await appel('/watchdog/assistant/effacer', { confirmer: true, membre });
    $('confirmer-membre').disabled = false; $('boite-effacer-membre').close(); aSupprimer = null;
    avis(bon(reponse) ? 'Rapport supprimé : ' + reponse.donnees.discussions + ' discussion(s) close(s), ' + reponse.donnees.shifts + ' bilan(s) de shift et '
      + reponse.donnees.pauses + ' pause(s) effacés. Son compteur repart de maintenant.' : 'Suppression impossible pour le moment : rien n’a été effacé.');
    details.delete(membre); ouverts.delete(membre);
    actualiser();
  });
  document.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
  $('periode').addEventListener('change', () => { details.clear(); actualiser(); });
  // Le rapport reste comme le manager l'a laisse : plie ou deplie.
  $('rapport').addEventListener('toggle', () => chrome.storage.local.set({ rapport_ouvert: $('rapport').open }));
  $('notifs').addEventListener('change', () => chrome.storage.local.set({ alertes_manager: $('notifs').checked }));

  chrome.storage.local.get(['jeton', 'role', 'rapport_ouvert', 'alertes_manager'], (garde) => {
    $('rapport').open = Boolean(garde.rapport_ouvert);
    $('notifs').checked = garde.alertes_manager !== false;
    const voulue = location.hash.slice(1);
    if (TITRES[voulue]) vueCourante = voulue;
    if (!garde.jeton) { $('moi').textContent = 'Non connecté'; avis('Extension non connectée : clique sur l’icône de l’assistant et saisis ton code manager.'); return; }
    jeton = garde.jeton;
    actualiser();
    setInterval(() => { if (!document.hidden) actualiser(); }, 15000);
  });
})();
