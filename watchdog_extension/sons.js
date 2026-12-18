// YouL4b Assistant — les sons du tableau du manager, dans l'extension ET sur le site.
// Une banque de sons (enregistres, libres de droits, et de synthese), trois niveaux d'alerte que le manager
// compose lui-meme (un son ou une suite de sons, volume, tempo, repetitions), le choix du niveau par genre
// d'alerte, et ses propres sons, gardes dans SON navigateur : rien de tout cela ne part au serveur.
// Pour le manager seulement : le chatteur garde les notifications de son systeme.
(() => {
  'use strict';
  const EXT = Boolean(globalThis.chrome && chrome.storage && chrome.storage.local);
  const CLE = 'reglages_sons';
  const lire = () => new Promise((suite) => {
    if (EXT) { chrome.storage.local.get([CLE], (garde) => suite(garde && garde[CLE])); return; }
    try { suite(JSON.parse(localStorage.getItem('wd_' + CLE))); } catch (e) { suite(null); }
  });
  const ecrire = (valeur) => {
    if (EXT) { chrome.storage.local.set({ [CLE]: valeur }); return; }
    try { localStorage.setItem('wd_' + CLE, JSON.stringify(valeur)); } catch (e) { /* stockage refuse : reglages de la seance */ }
  };

  // --- la banque ---------------------------------------------------------------------------------
  // Enregistres : SFX Brain Kit (CC0) et Notifications d'akx (CC0 au choix) — voir sons/LICENCES.md.
  // Synthese : une voix = [forme d'onde, volume, depart, points [instant, frequence]].
  const enregistre = (groupe, id, nom, extension) => ({ id, nom, groupe, fichier: id + '.' + (extension || 'wav'), tempo: 100 });
  const BANQUE = [
    enregistre('Alarmes', 'time-alarm', 'Réveil d’alarme'),
    enregistre('Alarmes', 'digital-breach', 'Brèche numérique'),
    enregistre('Alarmes', 'phone-ring-classic', 'Téléphone classique'),
    enregistre('Alarmes', 'phone-ring-modern', 'Téléphone moderne'),
    enregistre('Alarmes', 'alarmed', 'Alarmed', 'ogg'),
    enregistre('Alarmes', 'beeper', 'Beeper', 'ogg'),
    enregistre('Alarmes', 'belligerent', 'Belligerent (long)', 'ogg'),
    enregistre('Alarmes', 'notification-error-clear', 'Erreur nette'),
    enregistre('Alertes', 'notification-alert-clear', 'Alerte nette'),
    enregistre('Alertes', 'notification-alert-soft', 'Alerte douce'),
    enregistre('Alertes', 'notification-attention-clear', 'Attention'),
    enregistre('Alertes', 'sonar', 'Sonar', 'ogg'),
    enregistre('Alertes', 'newsflash-bright', 'Flash info', 'ogg'),
    enregistre('Alertes', 'riser-1s-strong', 'Montée d’une seconde'),
    enregistre('Alertes', 'digital-denied', 'Refus numérique'),
    enregistre('Sons doux', 'tone-ding-mid', 'Ding'),
    enregistre('Sons doux', 'tone-ding-high', 'Ding aigu'),
    enregistre('Sons doux', 'tone-ding-low', 'Ding grave'),
    enregistre('Sons doux', 'notification-success-ding-ding', 'Ding ding'),
    enregistre('Sons doux', 'notification-message-in-soft', 'Message reçu'),
    enregistre('Sons doux', 'props-shop-bell', 'Clochette de boutique'),
    enregistre('Sons doux', 'props-doorbell', 'Sonnette'),
    enregistre('Sons doux', 'polite', 'Polite', 'ogg'),
    enregistre('Sons doux', 'glass', 'Verre', 'ogg'),
    enregistre('Sons doux', 'koto', 'Koto', 'ogg'),
    { id: 'sirene', nom: 'Sirène qui monte et descend', groupe: 'Synthèse', tempo: 95, duree: 2.3,
      voix: [['sawtooth', 0.4, 0, [[0, 600], [0.35, 1150], [0.7, 600], [1.05, 1150], [1.4, 600], [1.75, 1150], [2.1, 600]]]] },
    { id: 'sirene-deux-tons', nom: 'Sirène deux tons', groupe: 'Synthèse', tempo: 95, duree: 2,
      voix: [0, 1, 2, 3, 4, 5].map((i) => ['square', 0.3, i * 0.32, [[0, i % 2 ? 770 : 960], [0.3, i % 2 ? 770 : 960]]]) },
    { id: 'bips-acceleres', nom: 'Bips qui s’accélèrent', groupe: 'Synthèse', tempo: 75, duree: 1.4,
      voix: [0, 0.36, 0.63, 0.83, 0.97].map((t) => ['square', 0.25, t, [[0, 880], [0.07, 880]]]).concat([['square', 0.25, 1.07, [[0, 1175], [0.18, 1175]]]]) },
    { id: 'bips-montants', nom: 'Bips qui montent', groupe: 'Synthèse', tempo: 75, duree: 1.4,
      voix: [[0, 660], [0.36, 740], [0.63, 830], [0.83, 930], [0.97, 1050]].map((x) => ['triangle', 0.4, x[0], [[0, x[1]], [0.09, x[1]]]])
        .concat([['triangle', 0.4, 1.07, [[0, 1320], [0.22, 1320]]]]) },
    { id: 'deux-notes', nom: 'Deux notes qui montent', groupe: 'Synthèse', tempo: 55, duree: 1.1,
      voix: [['sine', 0.35, 0, [[0, 523], [0.32, 523]]], ['sine', 0.35, 0.6, [[0, 659], [0.42, 659]]]] },
    { id: 'notes-descendantes', nom: 'Deux notes qui descendent', groupe: 'Synthèse', tempo: 55, duree: 1.4,
      voix: [['triangle', 0.3, 0, [[0, 784], [0.5, 784]]], ['triangle', 0.3, 0.75, [[0, 587], [0.6, 587]]]] },
  ];
  const GROUPES = ['Alarmes', 'Alertes', 'Sons doux', 'Synthèse'];
  // Du plus grave au plus leger : c'est aussi l'ordre de priorite quand plusieurs alertes arrivent ensemble.
  const NIVEAUX = [
    { id: 'fort', nom: 'Niveau 3 · grosse alerte', aide: 'Ce qui ne peut pas attendre.' },
    { id: 'moyen', nom: 'Niveau 2 · petite alerte', aide: 'À regarder bientôt.' },
    { id: 'doux', nom: 'Niveau 1 · message mineur', aide: 'Pour information.' },
  ];
  const ALERTES = [
    { id: 'wait', nom: 'Conversation hors limite', aide: 'un chatteur a laissé passer la limite sur une conversation qu’il tient' },
    { id: 'idle', nom: 'Chatteur inactif', aide: 'plus aucun message alors que des conversations attendent' },
    { id: 'trend', nom: 'Rythme', aide: 'plusieurs dépassements en peu de temps' },
    { id: 'free', nom: 'Subs non pris', aide: 'des fans que personne ne tient ont dépassé la limite' },
    { id: 'relay', nom: 'Relais entre chatteurs', aide: 'un collègue a répondu, ou une assignation a changé de main' },
  ];
  const MAX_ETAPES = 4, MAX_PERSO = 12, MAX_OCTETS = 2 * 1024 * 1024, MAX_SECONDES = 20;
  const defaut = () => ({
    actif: true, general: 100,
    niveaux: {
      fort: { etapes: ['sirene'], volume: 150, tempo: 95, reps: 1 },
      moyen: { etapes: ['bips-acceleres'], volume: 150, tempo: 75, reps: 1 },
      doux: { etapes: ['deux-notes'], volume: 150, tempo: 55, reps: 1 },
    },
    alertes: { wait: 'fort', idle: 'fort', trend: 'moyen', free: 'moyen', relay: 'doux' },
  });
  const borne = (valeur, bas, haut, sinon) => (typeof valeur === 'number' && isFinite(valeur) ? Math.min(haut, Math.max(bas, Math.round(valeur))) : sinon);
  function normaliser(brut) {
    const base = defaut(), lu = brut && typeof brut === 'object' ? brut : {};
    base.actif = lu.actif !== false;
    base.general = borne(lu.general, 0, 200, 100);
    for (const { id } of NIVEAUX) {
      const n = lu.niveaux && lu.niveaux[id];
      if (!n || typeof n !== 'object') continue;
      const etapes = (Array.isArray(n.etapes) ? n.etapes : []).filter((e) => typeof e === 'string' && e.length < 80).slice(0, MAX_ETAPES);
      if (etapes.length) base.niveaux[id].etapes = etapes;
      base.niveaux[id].volume = borne(n.volume, 20, 400, base.niveaux[id].volume);
      base.niveaux[id].tempo = borne(n.tempo, 40, 150, base.niveaux[id].tempo);
      base.niveaux[id].reps = borne(n.reps, 1, 5, 1);
    }
    for (const { id } of ALERTES) {
      const choix = lu.alertes && lu.alertes[id];
      if (choix === 'aucun' || NIVEAUX.some((n) => n.id === choix)) base.alertes[id] = choix;
    }
    return base;
  }
  let reglages = defaut(), persos = [];
  const ecouteurs = new Set();
  const prevenir = () => { for (const suite of ecouteurs) suite(reglages); };
  const garder = () => { ecrire(reglages); prevenir(); };
  const trouver = (id) => BANQUE.find((p) => p.id === id) || persos.find((p) => p.id === id) || null;

  // --- les sons que le manager ajoute : dans la base du navigateur, jamais sur le serveur ---------
  const ouvrir = () => new Promise((oui, non) => {
    let demande;
    try { demande = indexedDB.open('wd_sons', 1); } catch (e) { non(e); return; }
    demande.onupgradeneeded = () => demande.result.createObjectStore('perso', { keyPath: 'id' });
    demande.onsuccess = () => oui(demande.result);
    demande.onerror = () => non(demande.error);
  });
  const dansLaBase = async (mode, action) => {
    const base = await ouvrir();
    return new Promise((oui, non) => {
      const echange = base.transaction('perso', mode), demande = action(echange.objectStore('perso'));
      echange.oncomplete = () => { base.close(); oui(demande && demande.result); };
      echange.onerror = echange.onabort = () => { base.close(); non(echange.error); };
    });
  };
  async function chargerPersos() {
    try {
      const lignes = await dansLaBase('readonly', (magasin) => magasin.getAll());
      persos = (lignes || []).map((l) => ({ id: l.id, nom: l.nom, duree: l.duree, groupe: 'Mes sons', tempo: 100, perso: true }));
    } catch (e) { persos = []; }
  }
  async function ajouterPerso(fichier) {
    if (persos.length >= MAX_PERSO) throw new Error('Douze sons au plus : supprimes-en un avant d’en ajouter.');
    if (!fichier || !fichier.size) throw new Error('Ce fichier est vide.');
    if (fichier.size > MAX_OCTETS) throw new Error('Ce fichier dépasse 2 Mo : choisis un son plus court.');
    const audio = contexte();
    if (!audio) throw new Error('Ce navigateur ne sait pas jouer de son ici.');
    const octets = await fichier.arrayBuffer();
    let lu;
    try { lu = await audio.decodeAudioData(octets.slice(0)); } catch (e) { throw new Error('Ce fichier n’est pas un son que ce navigateur sait lire (essaie un MP3 ou un WAV).'); }
    if (lu.duration > MAX_SECONDES) throw new Error('Ce son dure plus de 20 secondes.');
    const nom = String(fichier.name || '').replace(/\.[A-Za-z0-9]{1,5}$/, '').replace(/[\u0000-\u001f<>]/g, ' ').trim().slice(0, 40) || 'Mon son';
    const ligne = { id: 'perso-' + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36), nom, duree: lu.duration, octets };
    try { await dansLaBase('readwrite', (magasin) => magasin.put(ligne)); } catch (e) { throw new Error('Ce navigateur a refusé de garder le son (stockage plein ou navigation privée).'); }
    await chargerPersos();
    return ligne.id;
  }
  async function supprimerPerso(id) {
    try { await dansLaBase('readwrite', (magasin) => magasin.delete(id)); } catch (e) { /* deja parti */ }
    tampons.delete(id);
    await chargerPersos();
    const neuf = defaut();
    for (const n of NIVEAUX) {                       // un niveau ne reste jamais sans son
      const garde = reglages.niveaux[n.id].etapes.filter((e) => e !== id);
      if (garde.length) reglages.niveaux[n.id].etapes = garde; else reglages.niveaux[n.id] = neuf.niveaux[n.id];   // son d'origine, a son tempo
    }
    garder();
  }

  // --- le moteur ---------------------------------------------------------------------------------
  let audio = null, sortie = null, finDuSon = 0, tour = 0;
  const tampons = new Map(), enCours = new Set();
  function contexte() {
    if (audio) return audio;
    try {
      audio = new (globalThis.AudioContext || globalThis.webkitAudioContext)();
      sortie = audio.createDynamicsCompressor();     // un limiteur : monter le volume ne fait pas saturer
      sortie.threshold.value = -6; sortie.ratio.value = 12;
      sortie.connect(audio.destination);
      audio.onstatechange = prevenir;
    } catch (e) { audio = null; }
    return audio;
  }
  const suivre = (source) => { enCours.add(source); source.onended = () => enCours.delete(source); };
  function couper() {
    for (const source of enCours) { try { source.stop(); } catch (e) { /* deja finie */ } }
    enCours.clear();
  }
  function voix(forme, volume, debut, points) {
    const oscillateur = audio.createOscillator(), gain = audio.createGain(), fin = debut + points[points.length - 1][0];
    oscillateur.type = forme;
    oscillateur.frequency.setValueAtTime(points[0][1], debut);
    for (const [quand, frequence] of points.slice(1)) oscillateur.frequency.linearRampToValueAtTime(frequence, debut + quand);
    gain.gain.setValueAtTime(0.0001, debut);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, volume), debut + 0.03);
    gain.gain.setValueAtTime(Math.max(0.0002, volume), Math.max(debut + 0.03, fin - 0.05));
    gain.gain.exponentialRampToValueAtTime(0.0001, fin);
    oscillateur.connect(gain); gain.connect(sortie);
    oscillateur.start(debut); oscillateur.stop(fin + 0.02);
    suivre(oscillateur);
  }
  function tampon(piste) {
    if (!tampons.has(piste.id)) {
      const octets = piste.fichier
        ? fetch('sons/' + piste.fichier).then((reponse) => { if (!reponse.ok) throw new Error('son introuvable'); return reponse.arrayBuffer(); })
        : dansLaBase('readonly', (magasin) => magasin.get(piste.id)).then((ligne) => { if (!ligne) throw new Error('son supprime'); return ligne.octets.slice(0); });
      tampons.set(piste.id, octets.then((o) => audio.decodeAudioData(o)).catch((erreur) => { tampons.delete(piste.id); throw erreur; }));
    }
    return tampons.get(piste.id);
  }
  // Joue un niveau (ou un reglage a l'essai) : ses sons a la suite, repetes. Rend la duree en secondes, 0 si rien.
  async function jouer(niveau, reglage) {
    if (!contexte()) return 0;
    const n = reglage || reglages.niveaux[niveau], moi = ++tour, demande = Date.now();
    if (!n) return 0;
    // Tant que personne n'a clique dans la page, le navigateur retient le son : on n'attend pas, et on ne
    // programme rien (tout partirait d'un coup au premier clic).
    try { if (audio.state !== 'running') await Promise.race([audio.resume(), new Promise((suite) => setTimeout(suite, 400))]); } catch (e) { return 0; }
    if (audio.state !== 'running') { prevenir(); return 0; }
    const pistes = n.etapes.map(trouver).filter(Boolean);
    const prets = await Promise.all(pistes.map((p) => (p.voix ? null : tampon(p).catch(() => undefined))));
    if (moi !== tour || Date.now() - demande > 4000) return 0;     // un autre son a ete demande, ou celui-ci arrive trop tard
    couper();
    const volume = (n.volume / 100) * (reglages.general / 100), vitesse = n.tempo / 100;
    if (volume <= 0) return 0;
    const debut = audio.currentTime + 0.05;
    let quand = debut;
    for (let fois = 0; fois < n.reps; fois++) {
      pistes.forEach((piste, rang) => {
        if (piste.voix) {
          for (const [forme, fort, depart, points] of piste.voix) voix(forme, Math.min(1, fort * volume), quand + depart / vitesse, points.map((p) => [p[0] / vitesse, p[1]]));
          quand += piste.duree / vitesse + 0.18;
        } else if (prets[rang]) {
          const source = audio.createBufferSource(), gain = audio.createGain();
          source.buffer = prets[rang]; source.playbackRate.value = vitesse; gain.gain.value = volume;
          source.connect(gain); gain.connect(sortie); source.start(quand); suivre(source);
          quand += prets[rang].duration / vitesse + 0.12;
        }
      });
    }
    finDuSon = Date.now() + (quand - debut) * 1000;
    return quand - debut;
  }
  // Des alertes viennent d'arriver : un seul son, celui du niveau le plus grave. Rien si le son est coupe,
  // si ces alertes sont reglees sur « Aucun son », ou si un son est encore en train de jouer.
  function alerte(genres) {
    if (!reglages.actif || !genres || !genres.length || Date.now() < finDuSon + 1500) return null;
    const ordre = NIVEAUX.map((n) => n.id);
    const voulus = genres.map((g) => reglages.alertes[g] || 'doux').filter((n) => ordre.includes(n)).sort((a, b) => ordre.indexOf(a) - ordre.indexOf(b));
    if (!voulus.length) return null;
    finDuSon = Date.now() + 1000;                  // reserve, le temps que le son se charge
    jouer(voulus[0]);
    return voulus[0];
  }
  // Un navigateur ne laisse une page faire du bruit qu'apres un premier geste : on prepare le son au premier clic.
  const debloquer = () => { const a = contexte(); if (a && a.state !== 'running') a.resume().then(prevenir).catch(() => {}); };
  document.addEventListener('pointerdown', debloquer);
  document.addEventListener('keydown', debloquer);

  // --- la page « Sons » --------------------------------------------------------------------------
  function h(balise, proprietes, ...enfants) {
    const element = document.createElement(balise);
    for (const [cle, valeur] of Object.entries(proprietes || {})) {
      if (valeur === null || valeur === undefined || valeur === false) continue;
      if (cle === 'classe') element.className = valeur;
      else if (cle === 'texte') element.textContent = valeur;
      else if (cle.startsWith('sur')) element.addEventListener(cle.slice(3), valeur);
      else if (cle in element && typeof valeur !== 'string') element[cle] = valeur;
      else element.setAttribute(cle, valeur === true ? '' : valeur);
    }
    for (const enfant of enfants.flat()) if (enfant) element.append(enfant);
    return element;
  }
  const secondes = (d) => (d < 10 ? d.toFixed(1).replace('.', ',') : String(Math.round(d))) + ' s';
  function choixDeSon(valeur, surChoix) {
    const liste = h('select', { 'aria-label': 'Son', surchange: (e) => surChoix(e.target.value) });
    for (const groupe of GROUPES.concat(persos.length ? ['Mes sons'] : [])) {
      const bloc = h('optgroup', { label: groupe });
      for (const piste of (groupe === 'Mes sons' ? persos : BANQUE.filter((p) => p.groupe === groupe))) bloc.append(h('option', { value: piste.id, texte: piste.nom }));
      liste.append(bloc);
    }
    if (!trouver(valeur)) liste.append(h('option', { value: valeur, texte: 'Son supprimé' }));
    liste.value = valeur;
    return liste;
  }
  function curseur(titre, valeur, bas, haut, pas, unite, surValeur, surFin) {
    const lu = h('b', { texte: valeur + unite });
    return h('label', { classe: 'reglage' }, h('span', { texte: titre }),
      h('input', { type: 'range', min: String(bas), max: String(haut), step: String(pas), value: String(valeur), 'aria-label': titre,
        surinput: (e) => { const v = Math.round(Number(e.target.value)); lu.textContent = v + unite; surValeur(v); },
        surchange: () => { if (surFin) surFin(); } }), lu);
  }
  let racine = null, avis = '';
  function carteNiveau(niveau) {
    const n = reglages.niveaux[niveau.id];
    const concernees = ALERTES.filter((a) => reglages.alertes[a.id] === niveau.id).map((a) => a.nom.toLowerCase());
    const etapes = n.etapes.map((id, rang) => h('div', { classe: 'etape' },
      h('em', { texte: String(rang + 1) }),
      choixDeSon(id, (choisi) => {
        n.etapes[rang] = choisi;
        if (rang === 0) n.tempo = (trouver(choisi) || {}).tempo || 100;       // un son enregistre repart a sa vitesse d'origine
        garder(); dessiner(); jouer(niveau.id);
      }),
      n.etapes.length > 1 ? h('button', { classe: 'bouton petit', type: 'button', title: 'Retirer ce son de la suite', 'aria-label': 'Retirer ce son', texte: '×',
        surclick: () => { n.etapes.splice(rang, 1); garder(); dessiner(); } }) : null));
    return h('section', { classe: 'carte c-4 m-12 carte-son' },
      h('header', { classe: 'carte-tete' }, h('h2', { texte: niveau.nom }),
        h('button', { classe: 'bouton petit fort', type: 'button', texte: 'Écouter', surclick: () => jouer(niveau.id) })),
      h('div', { classe: 'carte-corps' },
        h('p', { classe: 'aide', texte: niveau.aide + ' ' + (concernees.length ? 'Joué pour : ' + concernees.join(', ') + '.' : 'Aucune alerte ne joue ce niveau.') }),
        h('div', { classe: 'etapes' }, etapes),
        n.etapes.length < MAX_ETAPES ? h('button', { classe: 'bouton petit', type: 'button', texte: '+ Ajouter un son à la suite',
          surclick: () => { n.etapes.push(n.etapes[n.etapes.length - 1]); garder(); dessiner(); } }) : h('p', { classe: 'aide', texte: 'Quatre sons au plus par suite.' }),
        curseur('Volume', n.volume, 20, 400, 10, ' %', (v) => { n.volume = v; garder(); }, () => jouer(niveau.id)),
        curseur('Tempo', n.tempo, 40, 150, 5, ' %', (v) => { n.tempo = v; garder(); }, () => jouer(niveau.id)),
        curseur('Répétitions', n.reps, 1, 5, 1, ' ×', (v) => { n.reps = v; garder(); }, () => jouer(niveau.id)),
        h('button', { classe: 'bouton petit discret', type: 'button', texte: 'Remettre le son d’origine',
          surclick: () => { reglages.niveaux[niveau.id] = defaut().niveaux[niveau.id]; garder(); dessiner(); jouer(niveau.id); } })));
  }
  function dessiner(dans) {
    if (dans) racine = dans;
    if (!racine) return;
    const general = h('section', { classe: 'carte c-12' },
      h('header', { classe: 'carte-tete' }, h('h2', { texte: 'Réglage général' }), h('span', { classe: 'doux', texte: 'gardé dans ce navigateur' })),
      h('div', { classe: 'carte-corps general-sons' },
        h('label', { classe: 'interrupteur' }, h('input', { type: 'checkbox', checked: reglages.actif,
          surchange: (e) => { reglages.actif = e.target.checked; garder(); } }), h('i'), h('span', { texte: 'Son des alertes' })),
        curseur('Volume général', reglages.general, 0, 200, 5, ' %', (v) => { reglages.general = v; garder(); }, () => jouer('doux')),
        h('button', { classe: 'bouton', type: 'button', texte: 'Écouter les trois niveaux',
          surclick: async () => { for (const n of NIVEAUX) { const duree = await jouer(n.id); await new Promise((suite) => setTimeout(suite, (duree + 0.4) * 1000)); } } })));
    const parAlerte = h('section', { classe: 'carte c-6 m-12' },
      h('header', { classe: 'carte-tete' }, h('h2', { texte: 'Quelle alerte fait quel son' })),
      ALERTES.map((a) => {
        const choix = h('select', { 'aria-label': 'Son pour ' + a.nom, surchange: (e) => { reglages.alertes[a.id] = e.target.value; garder(); dessiner(); if (e.target.value !== 'aucun') jouer(e.target.value); } },
          NIVEAUX.map((n) => h('option', { value: n.id, texte: n.nom })), h('option', { value: 'aucun', texte: 'Aucun son' }));
        choix.value = reglages.alertes[a.id];
        return h('div', { classe: 'rang' }, h('div', { classe: 'qui' }, h('b', { texte: a.nom }), h('span', { texte: a.aide, title: a.aide })), choix);
      }));
    const entree = h('input', { type: 'file', accept: 'audio/*,.mp3,.wav,.ogg,.m4a', classe: 'fichier-cache', 'aria-label': 'Choisir un son sur mon ordinateur',
      surchange: async (e) => {
        const fichier = e.target.files && e.target.files[0];
        if (!fichier) return;
        try { await ajouterPerso(fichier); avis = '« ' + persos[persos.length - 1].nom + ' » est ajouté : choisis-le dans un niveau, sous « Mes sons ».'; }
        catch (erreur) { avis = erreur.message; }
        dessiner();
      } });
    const mesSons = h('section', { classe: 'carte c-6 m-12' },
      h('header', { classe: 'carte-tete' }, h('h2', { texte: 'Mes sons' }), h('span', { classe: 'doux', texte: persos.length + ' / ' + MAX_PERSO })),
      h('div', { classe: 'carte-corps' },
        h('p', { classe: 'aide', texte: 'Ajoute tes propres sons (MP3, WAV, OGG ; 2 Mo et 20 secondes au plus). Ils restent dans ce navigateur : rien n’est envoyé au serveur, et un autre poste ne les aura pas.' }),
        h('label', { classe: 'bouton fort' }, 'Ajouter un son depuis mon ordinateur', entree),
        avis ? h('p', { classe: 'avis', role: 'status', texte: avis }) : null),
      persos.length ? persos.map((p) => h('div', { classe: 'rang' },
        h('div', { classe: 'qui' }, h('b', { texte: p.nom }), h('span', { texte: secondes(p.duree) })),
        h('button', { classe: 'bouton petit', type: 'button', texte: 'Écouter', surclick: () => jouer(null, { etapes: [p.id], volume: 150, tempo: 100, reps: 1 }) }),
        h('button', { classe: 'bouton petit', type: 'button', texte: 'Supprimer', surclick: async () => { await supprimerPerso(p.id); avis = ''; dessiner(); } })))
        : h('p', { classe: 'vide', texte: 'Aucun son ajouté pour l’instant.' }));
    racine.replaceChildren(general, ...NIVEAUX.map(carteNiveau), parAlerte, mesSons);
  }

  const pret = Promise.all([lire().then((lu) => { reglages = normaliser(lu); }), chargerPersos()]).then(() => { for (const suite of ecouteurs) suite(reglages); });
  globalThis.SonsAlertes = {
    pret, alerte, jouer, dessiner, ajouterPerso, supprimerPerso,
    etat: () => reglages,
    actif: () => reglages.actif,
    // Le navigateur retient-il encore le son (aucun clic dans la page depuis son chargement) ?
    bloque: () => { const a = contexte(); return Boolean(a) && a.state !== 'running'; },
    activer(oui) { reglages.actif = Boolean(oui); garder(); if (racine && !racine.hidden) dessiner(); },
    surChangement(suite) { ecouteurs.add(suite); },
    banque: () => BANQUE.map((p) => ({ id: p.id, nom: p.nom, groupe: p.groupe, fichier: p.fichier || null })),
  };
})();
