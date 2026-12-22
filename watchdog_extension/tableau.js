// YouL4b Assistant — le tableau du manager.
// Trois vues : « En direct » (qui chatte, les alertes des chatteurs, les subs non pris, le rapport),
// « Acces » (ajouter un chatteur, retirer un acces) et « Planning » (les jours de repos).
// Tout le texte passe par textContent.
(function () {
  // La meme page sert a deux endroits : dans l'extension, et sur le site (/watchdog-manager/) pour un manager qui
  // se connecte avec son code. Dans les deux cas le jeton part dans l'en-tete, jamais dans un cookie ni une adresse.
  const WEB = !(globalThis.chrome && chrome.storage && chrome.storage.local);
  const SERVEUR = WEB ? location.origin : (globalThis.SERVEUR_ASSISTANT || 'https://youl4b.com');
  // Ce que la page garde d'une visite a l'autre : chrome.storage dans l'extension, le navigateur sur le site.
  const depot = WEB ? {
    lire(cles, suite) {
      const garde = {};
      for (const cle of cles) { try { const valeur = localStorage.getItem('wd_' + cle); if (valeur !== null) garde[cle] = JSON.parse(valeur); } catch (e) { /* illisible : absent */ } }
      suite(garde);
    },
    ecrire(valeurs) {
      for (const [cle, valeur] of Object.entries(valeurs)) {
        try { if (valeur === null) localStorage.removeItem('wd_' + cle); else localStorage.setItem('wd_' + cle, JSON.stringify(valeur)); } catch (e) { /* stockage refuse */ }
      }
    },
  } : { lire: (cles, suite) => chrome.storage.local.get(cles, suite), ecrire: (valeurs) => chrome.storage.local.set(valeurs) };
  const TITRE_PAGE = document.title;
  const $ = (id) => document.getElementById(id);
  const SECTIONS = { mym: 'MYM', onlyfans: 'OnlyFans' };
  const VERDICTS = { bon: 'Bon rythme', moyen: 'À surveiller', mauvais: 'Trop lent', neutre: '—' };
  const ETATS = { shift: 'En shift', sans_assistant: 'Sans assistant', absent: 'Absent', repos: 'En repos', pause: 'Hors shift' };
  const INITIALES = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  const GENRES = { wait: 'Conversation', free: 'Sub non pris', trend: 'Tendance', quiet: 'N’écrit plus', idle: 'Inactivité' };
  const COURTS = { wait: 'Conv.', free: 'Non pris', trend: 'Tendance', quiet: 'Pause', idle: 'Inactivité' };
  const CLASSES = { wait: 'vif', free: 'bleu', trend: 'n2', quiet: 'n2', idle: 'n2' };
  const FINS = { chatter: '', lost: ' · extension fermée', revoked: ' · accès retiré' };
  const TITRES = { direct: 'En direct', equipes: 'Équipes', acces: 'Accès', planning: 'Planning', sons: 'Sons' };
  let jeton = null, membres = [], vueCourante = 'direct', derniere = null, aSupprimer = null;
  // La note : la part des réponses arrivées à temps, sur la période.
  const note = (s) => (s && typeof s.score === 'number' ? s.score + ' %' : '—');
  const ouverts = new Set(), details = new Map();
  // Les equipes du manager ; celle qu'il suit dans « En direct » (null : tout le monde) ; celle qu'il regle.
  let equipes = [], equipeChoisie = null, equipeOuverte = null, signatureEquipes = '';
  // Ce que le serveur a rendu (avant le tri par equipe), son nom, le chatteur vers lequel une annonce vient d'amener.
  let brute = null, moi = '', vise = null, texteRapport = '', premierDessin = true, signatureAnnonces = '';
  // Les annonces : les alertes a lire, tant qu'il ne les a pas fermees ; celles qu'il a fermees.
  const cartes = new Map(), fermees = new Set();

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
    const abandon = new AbortController(), delai = setTimeout(() => abandon.abort(), 30000);
    try {
      const reponse = await fetch(SERVEUR + chemin, { method: corps ? 'POST' : 'GET', headers: entetes, cache: 'no-store',
        credentials: 'omit', body: corps ? JSON.stringify(corps) : undefined, signal: abandon.signal });
      let donnees = null;
      try { donnees = await reponse.json(); } catch (e) { /* pas du JSON */ }
      return { code: reponse.status, donnees };
    } catch (e) { return { code: 0, donnees: null }; } finally { clearTimeout(delai); }
  }
  const bon = (reponse) => reponse.code === 200 && reponse.donnees && reponse.donnees.ok;
  // « Retire » n'est cru que si c'est l'assistant qui le dit : un autre refus (redemarrage, garde du site) ne doit
  // jamais faire oublier l'acces a ce navigateur.
  const retire = (reponse) => reponse.code === 401 && Boolean(reponse.donnees && reponse.donnees.erreur === 'acces_refuse');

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
        // Les pauses d'écriture ne se disent que si l'agence les fait suivre (réglage du serveur, éteint par défaut).
        + (!d.quiet_after ? '' : s.pauses ? ' · ' + s.pauses + ' pause(s) d’écriture, ' + minutes(s.pause_total) + ' au total' : ' · aucune pause d’écriture')));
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
    const pauses = d.quiet_after ? d.pauses || [] : [];
    if (d.quiet_after) boite.append(h('h4', { texte: 'A arrêté d’écrire (' + pauses.length + ')' }));
    if (d.quiet_after && !pauses.length) boite.append(h('p', { classe: 'vide', texte: 'Aucune pause de plus de ' + minutes(d.quiet_after || 120) + ' sur la période.' }));
    for (const p of pauses) boite.append(h('div', { classe: 'retard' + (p.long ? ' ouvert' : '') },
      h('div', { classe: 'qui' }, h('b', { texte: 'de ' + heure(p.started_at) + (p.open ? ' · toujours en cours' : ' à ' + heure(p.ended_at)) }),
        h('span', { texte: p.long ? 'longue pause : plus de ' + minutes(d.long_pause || 300) : 'courte pause' })),
      h('div', { classe: 'combien' }, h('b', { texte: minutes(p.duration) }), h('span', { texte: 'sans écrire' }))));
    // Ses relais : ce qu'il a répondu à la place d'un collègue, ce qu'un collègue a répondu à sa place.
    if ((d.relays || []).length) {
      boite.append(h('h4', { texte: 'Relais (' + d.relays.length + ')' }));
      for (const r of d.relays) boite.append(h('div', { classe: 'retard' + (r.case === 'late' ? ' ouvert' : '') },
        h('div', { classe: 'qui' }, h('b', { texte: r.text }), h('span', { texte: r.word })),
        h('div', { classe: 'combien' }, h('b', { texte: heure(r.at) }))));
    }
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

  // --- le rapport d'un chatteur, en phrases : ecrit par le serveur, montre et copie tel quel ---------
  async function ouvrirRapport(identifiant, nom) {
    texteRapport = '';
    $('titre-rapport').textContent = 'Rapport de ' + nom;
    $('corps-rapport').replaceChildren(h('p', { classe: 'vide', texte: 'Préparation du rapport…' }));
    $('copier-rapport').disabled = true; $('copier-rapport').textContent = 'Copier le rapport';
    if (!$('boite-rapport').open) $('boite-rapport').showModal();
    const reponse = await appel('/watchdog/assistant/rapport?membre=' + identifiant + '&heures=' + periode());
    const resume = bon(reponse) && reponse.donnees.detail && reponse.donnees.detail.summary;
    if (!resume) { $('corps-rapport').replaceChildren(h('p', { classe: 'vide', texte: 'Rapport indisponible pour le moment. Réessaie dans un instant.' })); return; }
    details.set(identifiant, reponse.donnees.detail);
    $('titre-rapport').textContent = resume.title;
    $('corps-rapport').replaceChildren(...resume.sections.flatMap((partie) => [h('h4', { texte: partie.title }),
      ...partie.lines.map((ligne) => h('p', { classe: /^[—…]/.test(ligne) ? 'sous' : null, texte: ligne }))]));
    texteRapport = resume.text;
    $('copier-rapport').disabled = false;
  }
  $('copier-rapport').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(texteRapport); $('copier-rapport').textContent = 'Copié'; }
    catch (e) { $('copier-rapport').textContent = 'Sélectionne le texte pour le copier'; }
  });

  const ligneRelais = (r) => h('div', { classe: 'rangee relais ' + r.case },
    h('i', { classe: 'point' }),
    h('div', { classe: 'qui' }, h('b', { texte: r.word.charAt(0).toUpperCase() + r.word.slice(1) }), h('span', { texte: r.text })),
    h('div', { classe: 'quand' }, h('b', { texte: heure(r.at) })));

  async function chargerDetail(identifiant) {
    const reponse = await appel('/watchdog/assistant/rapport?membre=' + identifiant + '&heures=' + periode());
    if (bon(reponse)) details.set(identifiant, reponse.donnees.detail); else details.set(identifiant, null);
    if (derniere) rapport(derniere);
  }

  function rapport(vue) {
    const r = vue.report || { answers: 0, exceeded: 0, alerts: {}, shifts: 0 };
    $('rapport-periode').textContent = r.answers + ' réponses sur ' + libelle(vue.hours);
    // replaceChildren ecrirait « null » en toutes lettres : on ne lui passe que ce qui existe.
    $('rapport-resume').replaceChildren(...[
      h('span', { classe: 'compte' + (r.exceeded ? ' vif' : ''), texte: r.exceeded + ' hors limite' }),
      (r.alerts.free || 0) ? h('span', { classe: 'compte bleu', texte: r.alerts.free + ' non pris' }) : null].filter(Boolean));
    const lignes = vue.people.filter((p) => p.period.answers || p.period.exceeded || p.period.dismissed || p.period.pauses || Object.values(p.alerts).some(Boolean) || Object.values(p.relays || {}).some(Boolean))
      .sort((a, b) => b.period.exceeded - a.period.exceeded || (b.period.average || 0) - (a.period.average || 0));
    const corps = [];
    for (const p of lignes) {
      const ouvert = ouverts.has(p.user_id);
      corps.push(h('div', { classe: 'rangee-rapport' + (vise === p.user_id ? ' vise' : ''), 'data-membre': String(p.user_id) },
        h('button', { classe: 'ligne-rapport', type: 'button', 'aria-expanded': String(ouvert), surclick: () => {
        if (ouverts.has(p.user_id)) ouverts.delete(p.user_id); else { ouverts.add(p.user_id); chargerDetail(p.user_id); }
        rapport(derniere);
      } },
      chevron(),
      h('span', { classe: 'qui' }, h('b', { texte: p.label }),
        h('span', { texte: p.period.answers + ' réponse(s)' + (p.period.dismissed ? ' · ' + p.period.dismissed + ' écartée(s)' : '') })),
      p.period.pauses ? h('span', { classe: 'compte' + (p.period.pauses_long ? ' n2' : ''), title: 'Pauses d’écriture : ' + minutes(p.period.pause_total) + ' au total',
        texte: p.period.pauses + ' pause(s)' }) : null,
      p.relays && (p.relays.given || p.relays.received) ? h('span', { classe: 'compte bleu',
        title: 'Relais : ' + p.relays.given + ' donné(s) à des collègues, ' + p.relays.received + ' reçu(s) sur ses fans',
        texte: (p.relays.given + p.relays.received) + ' relais' }) : null,
      p.period.exceeded ? h('span', { classe: 'compte vif', texte: p.period.exceeded + ' hors limite' }) : null,
      p.period.verdict && p.period.verdict !== 'neutre' ? h('span', { classe: 'puce ' + p.period.verdict, title: 'Part des réponses arrivées à temps',
        texte: note(p.period) }) : null,
      h('span', { classe: 'temps' }, h('b', { texte: minutes(p.period.average) }), h('span', { texte: 'temps moyen' }))),
        // Le resume de toutes ses observations, dans une fenetre : ce que le manager relit pour son rapport de fin de shift.
        h('button', { classe: 'bouton petit', type: 'button', title: 'Le résumé de ses observations, à relire ou à copier', texte: 'Rapport',
          surclick: () => ouvrirRapport(p.user_id, p.label) })));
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

  // L'equipe choisie : le tableau, le rapport, les alertes et les annonces ne montrent plus qu'elle. Les subs non pris
  // et les modeles restent ceux de la section : ils ne sont a personne.
  function filtrer(vue) {
    const equipe = equipes.find((e) => e.id === equipeChoisie);
    if (!equipe) return vue;
    const dedans = new Set(equipe.members.map((m) => m.user_id));
    const people = vue.people.filter((p) => dedans.has(p.user_id));
    const vus = new Set(people.map((p) => p.user_id));
    const somme = (lire) => people.reduce((total, p) => total + (lire(p) || 0), 0);
    return Object.assign({}, vue, {
      people, others: 0, equipe: equipe.name, sans_activite: equipe.members.filter((m) => !vus.has(m.user_id)),
      feed: vue.feed.filter((f) => dedans.has(f.user_id)), shifts: vue.shifts.filter((s) => dedans.has(s.user_id)),
      relays: (vue.relays || []).filter((r) => dedans.has(r.owner_id) || dedans.has(r.helper_id)),
      report: Object.assign({}, vue.report, { answers: somme((p) => p.period.answers), exceeded: somme((p) => p.period.exceeded),
        alerts: Object.assign({}, vue.report && vue.report.alerts, { free: somme((p) => p.alerts.free) }) }),
      totals: Object.assign({}, vue.totals, { on_shift: people.filter((p) => p.state === 'shift').length,
        without_assistant: people.filter((p) => p.state === 'sans_assistant').length,
        absent: people.filter((p) => p.state === 'absent').length, active_alerts: somme((p) => p.active_alerts) }) });
  }
  const sousTitreDirect = () => (derniere ? 'Limite de réponse : ' + minutes(derniere.threshold) + (derniere.equipe ? ' · équipe ' + derniere.equipe : '') : '');

  function dessiner(nom, recue) {
    brute = recue; moi = nom;
    const vue = filtrer(recue);
    derniere = vue;
    const section = vue.platforms ? vue.platforms.map((p) => SECTIONS[p] || p).join(' + ') : 'Toute l’agence';
    $('moi').textContent = nom; $('section').textContent = 'Section ' + section;
    $('maj').textContent = 'Mis à jour à ' + heure(vue.now);
    if (vueCourante === 'direct') $('sous-titre').textContent = sousTitreDirect();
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

    $('autres').textContent = vue.sans_activite
      ? (vue.sans_activite.length ? 'sans activité : ' + vue.sans_activite.map((m) => m.label).join(', ') : 'toute l’équipe est active')
      : vue.others ? vue.others + ' autre(s) sans activité' : '';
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
      vue.equipe ? 'Personne de cette équipe ne chatte sur la période.' : 'Personne ne chatte sur la période.');

    rapport(vue);
    for (const identifiant of ouverts) chargerDetailSilencieux(identifiant);

    compteur($('nb-alertes'), vue.feed.filter((f) => f.active).length);
    $('fil').replaceChildren(...(vue.feed.length ? vue.feed.map((f) => h('div', { classe: 'rangee n' + f.level + (f.active ? ' actif' : '') },
      h('i', { classe: 'point' }),
      h('div', { classe: 'qui' }, h('b', { texte: f.label }), h('span', { texte: f.text })),
      h('div', { classe: 'quand' }, h('b', { texte: heure(f.at) }), h('span', { texte: GENRES[f.kind] + (f.active ? ' · en cours' : ' · réglée') })))) : [h('p', { classe: 'vide', texte: 'Aucune alerte sur la période.' })]));

    // Les relais : un collègue a répondu à un fan assigné à un autre, ou une assignation a changé de main.
    // La phrase vient du serveur ; le mot de droite dit comment la lire.
    const relais = vue.relays || [];
    compteur($('nb-relais'), relais.length, true);
    $('relais').replaceChildren(...(relais.length ? relais.map(ligneRelais)
      : [h('p', { classe: 'vide', texte: 'Aucun relais relevé sur la période : chacun a répondu à ses propres fans.' })]));

    const libres = vue.free || [];
    compteur($('nb-libres'), t.free || 0, !t.free_over);
    $('libres').replaceChildren(...(libres.length ? libres.map((f) => h('div', { classe: 'rangee libre actif' + (f.over ? ' n1' : '') },
      h('i', { classe: 'point' }),
      h('div', { classe: 'qui' }, h('b', { texte: f.fan + ' · ' + f.model }),
        h('span', { texte: (f.before ? 'attendait ' + f.left_by + ' avant son shift · ' : f.assigned ? (f.left_by ? 'assignée à ' + f.left_by + ', qui n’est pas en shift · ' : 'assignée dans MyPuls à un compte non reconnu · ')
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
    annoncer(vue);
  }

  // --- les sons du manager : le moteur, la banque et la page de réglage vivent dans sons.js ---------
  // Sirène, bips, notes douces ou les sons qu'il a choisis : pour le manager seulement, le chatteur garde les
  // notifications de son système.
  const Sons = globalThis.SonsAlertes;
  const relaisVus = new Set();
  $('sons').addEventListener('change', () => { Sons.activer($('sons').checked); if ($('sons').checked) Sons.jouer('doux'); });
  Sons.surChangement((reglages) => { $('sons').checked = reglages.actif; $('son-bloque').hidden = !(reglages.actif && Sons.bloque()); });

  // --- les annonces : une pile sur le cote, que le manager ferme lui-meme ---------------------------
  // Une alerte en cours fait une carte. Elle reste, meme reglee, jusqu'a ce qu'il la ferme ; fermee, elle ne revient pas.
  function annoncer(vue) {
    const vivantes = new Map(vue.feed.map((f) => [f.id, f]));
    const nouvelles = [];
    for (const f of vue.feed) if (f.active && !fermees.has(f.id) && !cartes.has(f.id)) { cartes.set(f.id, f); nouvelles.push(f); }
    for (const [identifiant, carte] of cartes) {
      if (identifiant === 'libres') continue;
      const f = vivantes.get(identifiant);
      if (f) cartes.set(identifiant, f); else if (carte.active) cartes.set(identifiant, Object.assign({}, carte, { active: false }));
    }
    // Les subs non pris hors limite : une seule carte, qui dit combien. Fermee, elle revient quand il y en a de nouveau.
    const hors = vue.totals.free_over || 0;
    if (!hors) { fermees.delete('libres'); cartes.delete('libres'); }
    else if (!fermees.has('libres')) {
      const deja = cartes.get('libres');
      const carte = { id: 'libres', at: deja ? deja.at : vue.now, kind: 'free', level: 1, active: true, label: 'Subs non pris',
        text: hors + ' sub(s) non pris hors limite : personne ne les tient.' };
      if (!deja) nouvelles.push(carte);
      cartes.set('libres', carte);
    }
    if (nouvelles.length) plier(false);                  // une nouvelle alerte rouvre la pile repliee
    dessinerAnnonces();
    // Sur le site, l'onglet peut etre derriere : une notification du navigateur, s'il l'a permis.
    if (!premierDessin && WEB && $('notifs').checked && document.hidden && globalThis.Notification && Notification.permission === 'granted') {
      for (const f of nouvelles.slice(0, 3)) {
        try {
          const notification = new Notification(f.label + ' · ' + (GENRES[f.kind] || 'Alerte'), { body: f.text, tag: 'wd-' + f.id });
          notification.onclick = () => { window.focus(); notification.close(); };
        } catch (e) { /* notifications refusees par le navigateur */ }
      }
    }
    // Le son : un seul par relevé, celui de la plus grave des nouveautés. Un nouveau relais entre chatteurs
    // fait le son doux. Rien au premier affichage ni au changement d'équipe : ce n'est pas nouveau.
    const venus = (vue.relays || []).filter((r) => !relaisVus.has(r.id));
    for (const r of venus) relaisVus.add(r.id);
    if (!premierDessin) {
      Sons.alerte(nouvelles.map((f) => f.kind).concat(venus.length ? ['relay'] : []));
    }
    premierDessin = false;
  }
  function plier(oui) {
    $('annonces').classList.toggle('pliee', oui);
    $('plier-annonces').setAttribute('aria-expanded', String(!oui));
  }
  $('plier-annonces').addEventListener('click', () => plier(!$('annonces').classList.contains('pliee')));
  function dessinerAnnonces() {
    const liste = Array.from(cartes.values()).sort((a, b) => b.at - a.at);
    $('annonces').hidden = !liste.length;
    document.body.classList.toggle('avec-annonces', liste.length > 0);
    document.title = (liste.length ? '(' + liste.length + ') ' : '') + TITRE_PAGE;
    compteur($('nb-annonces'), liste.length);
    $('reste-annonces').hidden = liste.length <= 6;
    $('reste-annonces').textContent = liste.length > 6 ? '+ ' + (liste.length - 6) + ' autre(s), sous celles-ci' : '';
    const signature = JSON.stringify(liste.map((f) => [f.id, f.active, f.text]));
    if (signature === signatureAnnonces) return;          // rien n'a bouge : on ne redessine pas sous son curseur
    signatureAnnonces = signature;
    $('pile-annonces').replaceChildren(...liste.slice(0, 6).map((f) => h('div', { classe: 'annonce n' + f.level + (f.active ? '' : ' reglee') },
      h('header', null, h('b', { texte: f.label }),
        h('button', { classe: 'fermer', type: 'button', 'aria-label': 'Fermer cette alerte', title: 'Fermer', texte: '×', surclick: () => fermer(f.id) }),
        h('span', { texte: (GENRES[f.kind] || 'Alerte') + ' · ' + heure(f.at) + (f.active ? '' : ' · réglée') })),
      h('p', { texte: f.text }),
      f.id === 'libres'
        ? h('div', { classe: 'actions' }, h('button', { classe: 'bouton petit fort', type: 'button', texte: 'Voir la liste',
          surclick: () => { montrer('direct'); $('libres').scrollIntoView({ block: 'center', behavior: 'smooth' }); } }))
        : h('div', { classe: 'actions' },
          h('button', { classe: 'bouton petit fort', type: 'button', texte: 'Voir le chatteur', surclick: () => voir(f.user_id) }),
          h('button', { classe: 'bouton petit', type: 'button', texte: 'Rapport', surclick: () => ouvrirRapport(f.user_id, f.label) })))));
  }
  function fermer(identifiant) {
    cartes.delete(identifiant); fermees.add(identifiant);
    depot.ecrire({ annonces_fermees: Array.from(fermees).filter((x) => typeof x === 'number').slice(-400) });
    dessinerAnnonces();
  }
  $('fermer-annonces').addEventListener('click', () => { for (const identifiant of Array.from(cartes.keys())) { cartes.delete(identifiant); fermees.add(identifiant); }
    depot.ecrire({ annonces_fermees: Array.from(fermees).filter((x) => typeof x === 'number').slice(-400) }); dessinerAnnonces(); });
  // Depuis une annonce : droit sur la ligne du chatteur, son detail ouvert.
  function voir(identifiant) {
    montrer('direct');
    $('rapport').open = true;
    vise = identifiant;
    setTimeout(() => { if (vise === identifiant) { vise = null; if (derniere) rapport(derniere); } }, 2600);
    if (!ouverts.has(identifiant)) { ouverts.add(identifiant); chargerDetail(identifiant); }
    if (derniere) rapport(derniere);
    const ligne = document.querySelector('.rangee-rapport[data-membre="' + identifiant + '"]');
    if (ligne) ligne.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }

  // --- les equipes : en creer, en supprimer, y ranger ses chatteurs -----------------------------------
  function poserEquipes() {
    if (equipeChoisie !== null && !equipes.some((e) => e.id === equipeChoisie)) equipeChoisie = null;
    if (equipeOuverte !== null && !equipes.some((e) => e.id === equipeOuverte)) equipeOuverte = null;
    document.querySelector('.choix-equipe').hidden = vueCourante !== 'direct' || !equipes.length;
    compteur($('nb-equipes'), equipes.length, true);
    const signature = JSON.stringify(equipes.map((e) => [e.id, e.name, e.members.map((m) => m.user_id)]));
    if (signature !== signatureEquipes) {            // la liste deroulante n'est refaite que si une equipe a change
      signatureEquipes = signature;
      $('equipe').replaceChildren(h('option', { value: '', texte: 'Tous les chatteurs' }),
        ...equipes.map((e) => h('option', { value: String(e.id), texte: e.name + ' (' + e.members.length + ')' })));
      if (vueCourante === 'equipes') dessinerEquipes();
    }
    $('equipe').value = equipeChoisie === null ? '' : String(equipeChoisie);
  }
  async function reglerEquipe(corps) {
    const reponse = await appel('/watchdog/assistant/equipes', corps);
    if (!bon(reponse)) { avis('Cette équipe n’a pas pu être modifiée. Réessaie dans un instant.'); return false; }
    equipes = reponse.donnees.equipes;
    poserEquipes(); dessinerEquipes();
    if (brute) dessiner(moi, brute);
    return reponse.donnees.fait;
  }
  function dessinerEquipes() {
    $('liste-equipes').replaceChildren(...(equipes.length ? equipes.map((e) => {
      const supprimer = h('button', { classe: 'bouton petit', type: 'button', texte: 'Supprimer' });
      // Deux clics : le premier arme le bouton quelques secondes, le second supprime.
      supprimer.addEventListener('click', async () => {
        if (!supprimer.dataset.arme) {
          supprimer.dataset.arme = '1'; supprimer.classList.add('danger'); supprimer.textContent = 'Confirmer';
          setTimeout(() => { delete supprimer.dataset.arme; supprimer.classList.remove('danger'); supprimer.textContent = 'Supprimer'; }, 4000);
          return;
        }
        supprimer.disabled = true;
        await reglerEquipe({ action: 'supprimer', equipe: e.id });
      });
      return h('div', { classe: 'rang' + (e.id === equipeOuverte ? ' choisi' : '') },
        h('div', { classe: 'qui' }, h('b', { texte: e.name }),
          h('span', { texte: e.members.length + ' membre(s)' + (e.by ? ' · créée par ' + e.by : '') })),
        h('button', { classe: 'bouton petit' + (e.id === equipeOuverte ? ' fort' : ''), type: 'button', texte: 'Membres',
          surclick: () => { equipeOuverte = e.id; dessinerEquipes(); } }),
        supprimer);
    }) : [h('p', { classe: 'vide', texte: 'Aucune équipe pour le moment. Donne-lui un nom ci-dessus, puis ranges-y tes chatteurs.' })]));
    const ouverte = equipes.find((e) => e.id === equipeOuverte);
    $('titre-membres').textContent = ouverte ? 'Membres de ' + ouverte.name : 'Membres';
    const dedans = new Set(ouverte ? ouverte.members.map((m) => m.user_id) : []);
    $('membres-equipe').replaceChildren(...(!ouverte
      ? [h('p', { classe: 'vide', texte: equipes.length ? 'Clique sur « Membres » d’une équipe pour y ranger tes chatteurs.' : 'Crée d’abord une équipe.' })]
      : membres.length ? membres.slice().sort((a, b) => dedans.has(b.user_id) - dedans.has(a.user_id) || a.label.localeCompare(b.label)).map((m) => {
        const present = dedans.has(m.user_id);
        return h('div', { classe: 'rang' },
          h('div', { classe: 'qui' }, h('b', { texte: m.label }), h('span', { texte: m.models.slice(0, 4).join(', ') })),
          present ? h('span', { classe: 'puce shift', texte: 'Dans l’équipe' }) : null,
          h('button', { classe: 'bouton petit' + (present ? '' : ' fort'), type: 'button', texte: present ? 'Retirer' : 'Ajouter',
            surclick: (e) => { e.currentTarget.disabled = true; reglerEquipe({ action: 'membre', equipe: ouverte.id, membre: m.user_id, present: !present }); } }));
      }) : [h('p', { classe: 'vide', texte: 'Aucun chatteur dans ta section.' })]));
  }
  async function creerEquipe() {
    const nom = $('nom-equipe').value.trim();
    if (!nom || !jeton) return;
    $('creer-equipe').disabled = true;
    const avant = new Set(equipes.map((e) => e.id));
    const fait = await reglerEquipe({ action: 'creer', nom });
    $('creer-equipe').disabled = false;
    if (!fait) { avis('Cette équipe n’a pas pu être créée (trente équipes au plus).'); return; }
    $('nom-equipe').value = '';
    const nouvelle = equipes.find((e) => !avant.has(e.id));
    if (nouvelle) { equipeOuverte = nouvelle.id; dessinerEquipes(); }
  }
  $('creer-equipe').addEventListener('click', creerEquipe);
  $('nom-equipe').addEventListener('keydown', (e) => { if (e.key === 'Enter') creerEquipe(); });
  $('equipe').addEventListener('change', () => {
    equipeChoisie = Number($('equipe').value) || null;
    depot.ecrire({ equipe_choisie: equipeChoisie });
    cartes.clear(); signatureAnnonces = ''; premierDessin = true;     // une autre équipe : ses alertes ne sont pas « nouvelles »
    if (brute) dessiner(moi, brute);
  });

  // Les details deja ouverts suivent le rafraichissement, sans clignoter.
  async function chargerDetailSilencieux(identifiant) {
    const reponse = await appel('/watchdog/assistant/rapport?membre=' + identifiant + '&heures=' + periode());
    if (bon(reponse) && ouverts.has(identifiant)) { details.set(identifiant, reponse.donnees.detail); if (derniere) rapport(derniere); }
  }

  let releveEnCours = false, releveVoulu = false;
  async function actualiser() {
    if (!jeton) return;
    if (releveEnCours) { releveVoulu = true; return; }      // celui qui tourne sera suivi d'un autre, pas double
    releveEnCours = true;
    try { await relever(); } finally {
      releveEnCours = false;
      if (releveVoulu) { releveVoulu = false; actualiser(); }
    }
  }
  async function relever() {
    const reponse = await appel('/watchdog/assistant/equipe?heures=' + periode());
    if (retire(reponse)) {
      if (WEB) { depot.ecrire({ jeton: null }); demanderCode('Cet accès a été retiré, ou ce n’est pas un accès manager. Saisis un nouveau code.'); return; }
      avis('Cet accès n’est pas un accès manager, ou il a été retiré. Reconnecte l’extension avec ton code manager.'); montrer(null); return;
    }
    if (!bon(reponse)) { avis('Le serveur ne répond pas pour le moment. Nouvel essai dans quelques secondes.'); return; }
    const collecte = reponse.donnees.vue.collect;
    avis(collecte && collecte.stale ? (collecte.at ? 'Le relevé des conversations est arrêté depuis ' + heure(collecte.at) + '.' : 'Le relevé des conversations ne tourne pas.')
      + ' Ce tableau n’est plus à jour et aucune alerte ne part. Le propriétaire le relance sur la page Watchdog du site.' : '');
    equipes = reponse.donnees.equipes || [];
    poserEquipes();
    dessiner(reponse.donnees.nom, reponse.donnees.vue);
    if (!document.querySelector('.vue:not([hidden])') || !$('vue-connexion').hidden) montrer(vueCourante);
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
          $('code-pour').textContent = bon(reponse) ? 'Code pour ' + m.label + ' · valable jusqu’à ce que tu retires son accès' : 'Le code n’a pas pu être créé. Réessaie dans un instant.';
          $('code').textContent = bon(reponse) ? reponse.donnees.code : '—';
          $('copier').hidden = !bon(reponse); $('copier').textContent = 'Copier le code';
          chargerAcces();
        } }))) : [h('p', { classe: 'vide', texte: !membresLus ? 'La liste des chatteurs n’a pas pu être lue. Nouvel essai dans quelques secondes…' : membres.length ? 'Aucun chatteur ne porte ce nom.' : 'Aucun chatteur dans ta section.' })]));
  }

  // Un code permanent sans appareil : ou bien il n'a jamais servi, ou bien la personne s'est deconnectee.
  const etatAcces = (a) => (a.kind !== 'code' ? null : a.used ? ['', 'Déconnecté'] : ['bleu', 'Code en attente']);
  const precisionAcces = (a, maintenant, quoi) => (a.kind === 'code'
    ? (a.expires_at ? 'ancien code, expire dans ' + minutes(a.expires_at - maintenant) : a.used ? 'peut revenir avec son code' : 'code remis le ' + jour(a.created_at) + ', pas encore utilisé')
    : (a.last_seen_at ? quoi + ' ' + depuis(maintenant - a.last_seen_at) : quoi.replace(/ vue?$/, '') + ' jamais vu') + (a.devices > 1 ? ' · ' + a.devices + ' appareils' : ''));
  function poserManagers(lignes, maintenant) {
    $('managers').replaceChildren(...(lignes.length ? lignes.map((a) => {
      const etat = etatAcces(a) || ['shift', a.me ? 'C’est toi' : 'Connecté'];
      return h('div', { classe: 'rang' },
        h('div', { classe: 'qui' }, h('b', { texte: a.label }), h('span', { texte: (a.platforms ? a.platforms.map((p) => SECTIONS[p] || p).join(' + ') : 'toute l’agence')
          + ' · ' + precisionAcces(a, maintenant, 'tableau vu') })),
        h('span', { classe: 'puce ' + etat[0], texte: etat[1] }));
    }) : [h('p', { classe: 'vide', texte: 'Aucun accès manager dans ta section.' })]));
  }
  function poserAcces(lignes, maintenant) {
    compteur($('nb-acces'), lignes.filter((a) => a.kind === 'token').length, true);
    compteur($('nb-acces2'), lignes.length, true);
    $('acces').replaceChildren(...(lignes.length ? lignes.map((a) => {
      const etat = etatAcces(a) || (a.on_shift ? ['shift', 'En shift'] : ['', 'Connecté']);
      const precision = precisionAcces(a, maintenant, 'extension vue') + (a.out ? ' · n’est plus rattaché à un modèle suivi' : '');
      const retirer = h('button', { classe: 'bouton petit', type: 'button', texte: 'Retirer' });
      // Deux clics : le premier arme le bouton quelques secondes, le second retire.
      retirer.addEventListener('click', async () => {
        if (!retirer.dataset.arme) {
          retirer.dataset.arme = '1'; retirer.classList.add('danger'); retirer.textContent = 'Confirmer';
          setTimeout(() => { delete retirer.dataset.arme; retirer.classList.remove('danger'); retirer.textContent = 'Retirer'; }, 4000);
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
  // Une lecture qui echoue se DIT, et se refait seule tant que l'ecran est ouvert : jusqu'au 22/12 la liste restait
  // vide sans un mot, et les acces donnes semblaient perdus.
  let essaiAcces = null;
  async function chargerAcces() {
    clearTimeout(essaiAcces);
    const reponse = await appel('/watchdog/assistant/acces');
    if (bon(reponse)) {
      poserAcces(reponse.donnees.acces, Date.now() / 1000);
      poserManagers(reponse.donnees.managers || [], Date.now() / 1000);
      if (!membresLus) chargerMembres();
      return;
    }
    if (!jeton || retire(reponse)) return;                    // le releve s'occupe d'un acces retire
    const panne = () => h('p', { classe: 'vide', texte: 'Les accès n’ont pas pu être lus (' + (reponse.code ? 'réponse ' + reponse.code : 'serveur injoignable') + '). Ils existent toujours : nouvel essai dans quelques secondes…' });
    $('acces').replaceChildren(panne()); $('managers').replaceChildren(panne());
    essaiAcces = setTimeout(() => { if (jeton && !$('vue-acces').hidden) chargerAcces(); }, 5000);
  }
  let membresLus = true;
  async function chargerMembres() {
    const reponse = await appel('/watchdog/assistant/membres');
    membresLus = bon(reponse);
    if (membresLus) membres = reponse.donnees.membres;        // en panne : on garde la derniere liste lue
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
    $('sous-titre').textContent = vue === 'direct' ? sousTitreDirect()
      : vue === 'equipes' ? 'Range tes chatteurs par équipe, puis suis ton équipe dans « En direct »'
      : vue === 'acces' ? 'Qui a l’assistant, et qui peut l’avoir'
      : vue === 'sons' ? 'Choisis le son de chaque alerte, compose une suite, règle le volume'
      : 'Créneaux et jours de repos de ta section';
    document.querySelector('.periode').hidden = vue !== 'direct';
    document.querySelector('.choix-equipe').hidden = vue !== 'direct' || !equipes.length;
    if (vue === 'equipes') { dessinerEquipes(); chargerMembres().then(dessinerEquipes); }
    if (vue === 'acces') { chargerMembres(); chargerAcces(); }
    if (vue === 'planning') appel('/watchdog/assistant/creneaux').then(planifier);
    if (vue === 'sons') Sons.pret.then(() => Sons.dessiner($('vue-sons')));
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
    avis(bon(reponse) ? 'Rapport supprimé : ' + reponse.donnees.discussions + ' discussion(s) close(s), ' + reponse.donnees.shifts + ' bilan(s) de shift'
      + (reponse.donnees.pauses ? ' et ' + reponse.donnees.pauses + ' pause(s)' : '') + ' effacés. Son compteur repart de maintenant.' : 'Suppression impossible pour le moment : rien n’a été effacé.');
    details.delete(membre); ouverts.delete(membre);
    actualiser();
  });
  document.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
  $('periode').addEventListener('change', () => { details.clear(); actualiser(); });
  // Le rapport reste comme le manager l'a laisse : plie ou deplie.
  $('rapport').addEventListener('toggle', () => depot.ecrire({ rapport_ouvert: $('rapport').open }));
  $('notifs').addEventListener('change', async () => {
    // Sur le site, c'est le navigateur qui affiche : il faut sa permission, demandee sur ce clic.
    if (WEB && $('notifs').checked) {
      let permis = 'denied';
      try { permis = globalThis.Notification ? await Notification.requestPermission() : 'denied'; } catch (e) { /* refuse */ }
      if (permis !== 'granted') {
        $('notifs').checked = false;
        avis('Ton navigateur bloque les notifications de cette page. Les alertes restent visibles ici, en bas à droite.');
      }
    }
    depot.ecrire({ alertes_manager: $('notifs').checked });
  });

  // --- la connexion, sur le site seulement : le code manager, puis ce navigateur reste connecte ------
  function demanderCode(message) {
    jeton = null; brute = null; derniere = null;
    document.querySelectorAll('.vue').forEach((element) => { element.hidden = element.id !== 'vue-connexion'; });
    document.querySelectorAll('.entree[data-vue]').forEach((entree) => entree.removeAttribute('aria-current'));
    $('titre').textContent = 'Tableau des managers'; $('sous-titre').textContent = 'YouL4b Watchdog';
    document.querySelector('.outils').hidden = true; $('sortir').hidden = true;
    $('moi').textContent = 'Non connecté'; $('section').textContent = '';
    $('avis-connexion').textContent = message || ''; $('avis-connexion').hidden = !message;
    avis(''); cartes.clear(); signatureAnnonces = ''; dessinerAnnonces();
    compteur($('nb-direct'), 0); compteur($('nb-equipes'), 0); compteur($('nb-acces'), 0);
    $('code-manager').focus();
  }
  async function entrer() {
    const code = $('code-manager').value.trim();
    if (!code) return;
    $('entrer').disabled = true;
    const reponse = await appel('/watchdog/assistant/appairer', { code, role: 'manager' });
    $('entrer').disabled = false;
    if (!bon(reponse) || !reponse.donnees.jeton) {
      const message = reponse.code === 429 ? 'Trop d’essais. Attends un quart d’heure avant de réessayer.'
        : reponse.code === 403 ? 'Code refusé : il est faux, il a été remplacé, ou l’accès a été retiré. Un code de chatteur se saisit dans l’extension, pas ici.'
        : 'Le serveur ne répond pas pour le moment. Réessaie dans un instant.';
      $('avis-connexion').textContent = message; $('avis-connexion').hidden = false;
      return;
    }
    jeton = reponse.donnees.jeton;
    depot.ecrire({ jeton, role: 'manager' });
    $('code-manager').value = ''; $('avis-connexion').hidden = true;
    document.querySelector('.outils').hidden = false; $('sortir').hidden = false;
    premierDessin = true;
    actualiser();
  }
  $('entrer').addEventListener('click', entrer);
  $('code-manager').addEventListener('keydown', (e) => { if (e.key === 'Enter') entrer(); });
  $('sortir').addEventListener('click', async () => {
    if (!WEB || !jeton) return;
    await appel('/watchdog/assistant/sortir', {});       // le jeton est coupe sur le serveur, pas seulement oublie ici
    depot.ecrire({ jeton: null });
    demanderCode('Tu es déconnecté. Ton code manager reste valable : saisis-le pour revenir.');
  });

  depot.lire(['jeton', 'role', 'rapport_ouvert', 'alertes_manager', 'equipe_choisie', 'annonces_fermees'], (garde) => {
    $('rapport').open = Boolean(garde.rapport_ouvert);
    $('notifs').checked = WEB ? garde.alertes_manager === true && Boolean(globalThis.Notification) && Notification.permission === 'granted'
      : garde.alertes_manager !== false;
    equipeChoisie = typeof garde.equipe_choisie === 'number' ? garde.equipe_choisie : null;
    for (const identifiant of Array.isArray(garde.annonces_fermees) ? garde.annonces_fermees : []) fermees.add(identifiant);
    const voulue = location.hash.slice(1);
    if (TITRES[voulue]) vueCourante = voulue;
    // Sur le site, la page continue de relever en arriere-plan : c'est ce qui fait sonner le navigateur.
    // Le battement vient d'une minuterie hors de la page (tic.js) : un onglet en arriere-plan garde ainsi son rythme.
    const battre = () => { if (jeton && (WEB || !document.hidden)) actualiser(); };
    let secours = null;
    const sansBattement = () => { if (!secours) secours = setInterval(battre, 15000); };      // minuterie ordinaire, a defaut
    try { const battement = new Worker('tic.js'); battement.onmessage = battre; battement.onerror = sansBattement; } catch (e) { sansBattement(); }
    if (!garde.jeton) {
      if (WEB) { demanderCode(''); return; }
      $('moi').textContent = 'Non connecté'; avis('Extension non connectée : clique sur l’icône de l’assistant et saisis ton code manager.'); return;
    }
    jeton = garde.jeton;
    $('sortir').hidden = !WEB;
    actualiser();
  });
})();
