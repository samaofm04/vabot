// YouL4b Assistant — service d'arriere-plan.
//
// Il demande au serveur de l'agence ce qui attend ce chatteur, tient le compteur de l'icone
// et pousse une notification a chaque NOUVELLE alerte. Pour un manager, il surveille l'equipe de
// sa section de la meme facon. Il ne touche jamais a MyPuls : ni page, ni cookie, ni requete ; il transmet
// au serveur de l'agence ce que le capteur a lu dans la page (modele affiche, assignations : des numeros).
// Le jeton d'acces reste dans le stockage de l'extension.
const SERVEUR = globalThis.SERVEUR_ASSISTANT || 'https://youl4b.com';
const MOI = '/watchdog/assistant/moi';
const EQUIPE = '/watchdog/assistant/equipe?heures=1';

const local = chrome.storage.local;
// La vue porte des noms de fans : elle vit en memoire de session, jamais sur le disque.
const session = chrome.storage.session || chrome.storage.local;

async function appel(chemin, options = {}) {
  const entetes = { Accept: 'application/json' };
  if (options.jeton) entetes.Authorization = 'Bearer ' + options.jeton;
  if (options.corps) entetes['Content-Type'] = 'application/json';
  try {
    const reponse = await fetch(SERVEUR + chemin, {
      method: options.corps ? 'POST' : 'GET', headers: entetes, cache: 'no-store', credentials: 'omit',
      body: options.corps ? JSON.stringify(options.corps) : undefined,
    });
    let donnees = null;
    try { donnees = await reponse.json(); } catch (e) { /* page d'erreur : pas du JSON */ }
    return { code: reponse.status, donnees };
  } catch (e) {
    return { code: 0, donnees: null };
  }
}

// Chrome a-t-il le droit d'afficher des notifications sur cet ordinateur ? (« granted », « denied », ou null.)
function droitDeNotifier() {
  return new Promise((resoudre) => {
    try { chrome.notifications.getPermissionLevel((niveau) => resoudre(niveau || null)); } catch (e) { resoudre(null); }
  });
}

// Le volume choisi par le chatteur, de 0 (aucun son, les notifications restent) a 100. A defaut, l'ancienne case
// « son a 100 % » (1.17.0) : decochee, elle valait 50.
function volumeDe(garde) {
  const v = garde.son_volume;
  if (typeof v === 'number' && v >= 0 && v <= 100) return Math.round(v);
  return garde.son_fort === false ? 50 : 100;
}

async function etat() {
  const garde = await local.get(['jeton', 'role', 'nom', 'section', 'son_volume', 'son_fort']);
  const vif = await session.get(['vue', 'recu', 'erreur', 'pile']);
  return {
    appaire: Boolean(garde.jeton), role: garde.role || null, nom: garde.nom || null, section: garde.section || null,
    volume: volumeDe(garde),                     // le curseur du panneau : 0 (muet) a 100
    vue: vif.vue || null, recu: vif.recu || 0, erreur: vif.erreur || null, notifs: await droitDeNotifier(),
    pile: (vif.pile || []).filter((x) => x.page),         // les notifications posees dans la page MyPuls
  };
}

function pastille(vue, role) {
  let texte = '', couleur = '#5b6475';
  if (role === 'chatter' && vue && vue.known) {
    if (!vue.shift) { texte = vue.working_without_shift || vue.expected_now ? '!' : ''; couleur = '#d98a1f'; }
    else if (vue.collect && vue.collect.stale) { texte = '!'; couleur = '#5b6475'; }
    else {
      // Ses conversations et son rythme : un sub non pris ne rougit pas l'icone.
      const alertes = vue.alerts.filter((a) => a.active && a.kind !== 'free').length;
      const miennes = vue.waits.filter((w) => (w.group || (w.mine ? 'mine' : 'free')) === 'mine').length;
      if (alertes) { texte = String(alertes); couleur = '#e5484d'; }
      else if (miennes) { texte = String(miennes); couleur = '#3d7bfd'; }
      else { texte = '✓'; couleur = '#2f9e62'; }
    }
  }
  chrome.action.setBadgeText({ text: texte });
  chrome.action.setBadgeBackgroundColor({ color: couleur });
}

// Trois notifications distinctes, toutes urgentes : la conversation qu'il tient et qui a passe la limite (une par
// conversation ; elle RESTE a l'ecran, se rappelle toutes les cinq minutes et se retire quand il a repondu) ; le
// fan que personne n'a pris, signale DES qu'il ecrit (« nouveau », une seule, qui se remplace elle-meme) ; et
// les fans non pris passes hors limite (UNE seule, qui dit combien ; le serveur n'en leve qu'une par demi-heure).
const DEMI_HEURE = 1800000;
const RAPPEL = 300000;
// « Tu es a jour : va prendre d'autres fans » : toutes les deux minutes, tant qu'aucune de SES conversations
// n'attend et que des fans attendent sans personne (demande du proprietaire, 18/12).
const RELANCE = 120000;
// Un fan se reconnait a son numero, pas a la ligne qui le montre : vu en direct dans la page puis releve par
// l'API une minute apres, c'est le meme fan, annonce une seule fois.
const cleDe = (w) => (w.fan_id && w.creator_id ? w.creator_id + ':' + w.fan_id : String(w.id));
function heureDe(epoque) { return new Date(epoque * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }); }
function phraseArret(collecte) {
  return (collecte.at ? 'Le relevé des conversations est arrêté depuis ' + heureDe(collecte.at) + '.' : 'Le relevé des conversations ne tourne pas.');
}
const TITRES = { wait: 'Ta conversation attend', free: 'Fans sans réponse', trend: 'Temps de réponse', quiet: 'Tu n’écris plus', idle: 'Tu ne réponds plus' };
const TITRES_MANAGER = { wait: 'Conversation hors limite', trend: 'Temps de réponse', quiet: 'N’écrit plus', idle: 'Chatteur inactif' };

// --- les sons du chatteur : un par famille d'alerte --------------------------------------------
// Limite depassee ou « tu ne reponds plus », rythme qui baisse, relais d'un collegue : trois familles, pour
// reconnaitre l'alerte a l'oreille, et DEUX sons par famille (les fichiers se choisissent dans sons_chatteur.js) :
//   limite   leger : sa conversation vient de passer la limite, ou il n'ecrit plus ;
//            pousse : le rappel cinq minutes apres, ou il ne repond plus du tout ;
//   rythme   leger : la premiere alerte de rythme du shift ; pousse : les suivantes ;
//   relais   leger : un collegue a repondu a son fan avant la limite ;
//            pousse : apres la limite, ou son assignation a ete reprise.
// Un service d'arriere-plan
// ne peut pas faire de bruit : il ouvre une page cachee de l'extension (son.html) qui joue le fichier. Ces
// notifications-la sont alors muettes cote ordinateur, pour ne pas sonner deux fois. Si le son n'a pas pu partir
// (vieux navigateur, fichier illisible), les suivantes reprennent le son de l'ordinateur : jamais d'alerte muette.
const FAMILLE_SON = { wait: 'limite', idle: 'limite', quiet: 'limite', trend: 'rythme' };
const POUSSE = 'pousse', LEGER = 'leger';
const ORDRE_SON = ['limite', 'rythme', 'relais', 'note'];      // « note » : deux notes douces, pour le reste
const sonPossible = () => Boolean(chrome.offscreen && chrome.offscreen.createDocument);
let fileDeSons = Promise.resolve();
function sonner(famille, niveau, force) {
  if (!famille || !sonPossible()) return Promise.resolve(false);
  fileDeSons = fileDeSons.then(async () => {
    let joue = false;
    // Le seul reglage du chatteur : son volume. A zero, rien ne sonne ; ce n'est pas une panne.
    const volume = volumeDe(await local.get(['son_volume', 'son_fort']));
    if (!volume) return false;
    const demande = { t: 'jouer_son', famille, niveau: niveau === POUSSE ? POUSSE : LEGER, volume: volume / 100, force: Boolean(force) };
    for (let essai = 0; essai < 2 && !joue; essai++) {
      try {
        const ouverte = chrome.offscreen.hasDocument ? await chrome.offscreen.hasDocument() : false;
        if (!ouverte) {
          await chrome.offscreen.createDocument({ url: 'son.html', reasons: ['AUDIO_PLAYBACK'],
            justification: 'Jouer le son d’une alerte de l’assistant.' });
        }
      } catch (e) { /* deja ouverte */ }
      try {
        const rendu = await chrome.runtime.sendMessage(demande);
        joue = Boolean(rendu && rendu.ok);
      } catch (e) { /* la page s'est refermee entre-temps : on la rouvre */ }
    }
    await local.set({ son_en_panne: !joue });
    return joue;
  }).catch(() => false);
  return fileDeSons;
}

// --- la pile : trois notifications au plus, et « Tout fermer » ----------------------------------
// Demande du proprietaire (22/12) : ne plus avoir a fermer les notifications une par une. Quand MyPuls est devant
// lui, elles se posent dans la page, en trois petites bandes qui se deplient (widget.js) ; sinon elles passent par
// Windows, avec un bouton « Tout fermer ». Dans les deux cas, trois au plus : la plus ancienne s'en va. Une
// conversation hors limite ne part qu'apres les autres : c'est elle qui presse.
// Chaque entree : { nom, titre, texte, urgent, quand, page } ; « page » : posee dans MyPuls, sinon chez Windows.
const PILE_MAX = 3;
const DUREE_BANDE = 20000;                      // une bande qui ne presse pas s'efface seule (widget.js)
let filePile = Promise.resolve();
function surLaPile(geste) {                      // un geste a la fois : deux alertes ne s'ecrasent pas
  const suite = filePile.then(geste);
  filePile = suite.catch(() => {});
  return suite;
}
const effacer = (nom) => new Promise((fait) => { try { chrome.notifications.clear(nom, () => fait()); } catch (e) { fait(); } });
const lirePile = async () => (await session.get('pile')).pile || [];

// Parle aux onglets MyPuls recents ; un onglet ferme ou fige ne retient personne.
async function auxOnglets(message) {
  const { onglets } = await session.get('onglets');
  const recents = Object.keys(onglets || {}).sort((a, b) => onglets[b].vu - onglets[a].vu).slice(0, 6);
  return Promise.all(recents.map((cle) => Promise.race([
    Promise.resolve().then(() => chrome.tabs.sendMessage(Number(cle), message)).catch(() => null),
    new Promise((fin) => setTimeout(() => fin(null), 700)),
  ])));
}
async function ecrirePile(pile) {
  await session.set({ pile });
  await auxOnglets({ t: 'pile', pile: pile.filter((x) => x.page) });
}

// Montre une notification. pageOk : elle peut se poser dans MyPuls s'il l'a devant lui. Rend true si c'est le cas.
function afficher(nom, options, pageOk) {
  return surLaPile(async () => {
    const maintenant = Date.now();
    const pile = (await lirePile()).filter((x) => x.nom !== nom && !(x.page && !x.urgent && maintenant - x.quand > DUREE_BANDE * 3));
    const page = Boolean(pageOk) && (await auxOnglets({ t: 'devant' })).some((r) => r && r.devant === true);
    while (pile.length >= PILE_MAX) {
      const rang = Math.max(0, pile.findIndex((x) => !x.urgent));
      const partie = pile.splice(rang, 1)[0];
      if (!partie.page) await effacer(partie.nom);
    }
    pile.push({ nom, titre: options.title, texte: options.message, urgent: Boolean(options.requireInteraction), quand: maintenant, page });
    if (page) await effacer(nom);
    else chrome.notifications.create(nom, Object.assign({ buttons: [{ title: 'Tout fermer' }] }, options));
    await ecrirePile(pile);
    return page;
  }).catch(() => { chrome.notifications.create(nom, options); return false; });     // jamais d'alerte perdue
}
function retirer(nom) {
  return surLaPile(async () => {
    await effacer(nom);
    const pile = await lirePile();
    if (pile.some((x) => x.nom === nom)) await ecrirePile(pile.filter((x) => x.nom !== nom));
  }).catch(() => {});
}
function toutFermer() {
  return surLaPile(async () => {
    const noms = await new Promise((fait) => { try { chrome.notifications.getAll((n) => fait(Object.keys(n || {}))); } catch (e) { fait([]); } });
    const pile = await lirePile();
    await Promise.all(Array.from(new Set(noms.concat(pile.map((x) => x.nom)))).map(effacer));
    await ecrirePile([]);
  }).catch(() => {});
}

// Le manager : une notification par NOUVELLE alerte d'un chatteur et par nouveau sub non pris passe hors limite.
// Au premier releve, ce qui est deja la est note sans bruit : pas de rafale a l'ouverture du navigateur.
async function surveiller(jeton) {
  const reponse = await appel(EQUIPE, { jeton });
  if (reponse.code !== 200 || !reponse.donnees || !reponse.donnees.ok) return;
  const vue = reponse.donnees.vue;
  const garde = await local.get(['equipe_vues', 'alertes_manager', 'subs_manager', 'arret_dit']);
  const premier = !Array.isArray(garde.equipe_vues), muet = garde.alertes_manager === false;
  const vues = new Set(garde.equipe_vues || []);
  const dire = (cle, titre, message) => {
    if (vues.has(cle)) return;
    vues.add(cle);
    if (!premier && !muet) afficher('equipe-' + cle, { type: 'basic', iconUrl: 'icones/128.png', title: titre, message, priority: 2 });
  };
  for (const alerte of vue.feed || []) {
    if (alerte.active) dire('a' + alerte.id, (TITRES_MANAGER[alerte.kind] || 'Alerte') + ' · ' + alerte.label, alerte.text);
  }
  // Les subs non pris hors limite : une seule notification quand il recommence a y en avoir, au plus une par
  // demi-heure. La liste complete est dans le tableau.
  const hors = (vue.free || []).filter((sub) => sub.over);
  const avant = garde.subs_manager || { nombre: 0, quand: 0 };
  const subs = { nombre: hors.length, quand: avant.quand };
  if (hors.length && !avant.nombre && Date.now() - avant.quand > DEMI_HEURE) {
    subs.quand = Date.now();
    const modeles = Array.from(new Set(hors.map((sub) => sub.model))).slice(0, 4).join(', ');
    if (!premier && !muet) afficher('equipe-subs', { type: 'basic', iconUrl: 'icones/128.png',
      title: 'Subs non pris', message: hors.length + ' sub(s) non pris hors limite (' + modeles + '). La liste est dans le tableau.', priority: 1 });
  }
  const changements = { equipe_vues: Array.from(vues).slice(-400), subs_manager: subs };
  // Le releve ne tourne plus : le manager doit le savoir, son tableau n'est plus a jour.
  if (vue.collect && vue.collect.stale && Date.now() - (garde.arret_dit || 0) > DEMI_HEURE) {
    changements.arret_dit = Date.now();
    if (!muet) afficher('equipe-arret', { type: 'basic', iconUrl: 'icones/128.png', title: 'Relevé arrêté',
      message: phraseArret(vue.collect) + ' Le tableau n’est plus à jour : à relancer sur la page Watchdog du site.', priority: 2 });
  }
  await local.set(changements);
  const total = (vue.totals.active_alerts || 0) + (vue.totals.free_over || 0);
  chrome.action.setBadgeText({ text: total ? String(total) : '' });
  chrome.action.setBadgeBackgroundColor({ color: '#ef4444' });
}

async function notifier(vue) {
  const garde = await local.get(['notifiees', 'rappel_shift', 'arret_dit', 'subs_dits', 'rappels', 'relance', 'pause_dite',
    'relais_dits', 'son_en_panne', 'rythme_dit', 'son_volume', 'son_fort']);
  // Volume a zero : TOUTES ses notifications s'affichent sans bruit, y compris celles qui sonnent d'ordinaire avec
  // le son de l'ordinateur.
  const muet = !volumeDe(garde);
  // Posee dans la page, une notification qui sonnait avec le son de l'ordinateur prend notre petite note a la place.
  // Si nos sons sont en panne, elle reste chez Windows, qui sonne.
  const montrerAlerte = async (nom, options) => {
    const page = await afficher(nom, muet ? Object.assign({}, options, { silent: true }) : options, muet || nosSons);
    if (page && !muet && !options.silent) noter('note', LEGER);
  };
  // Nos sons remplacent celui de l'ordinateur, sauf si le dernier n'a pas pu partir.
  const nosSons = sonPossible() && !garde.son_en_panne;
  const aSonner = new Map();                    // famille -> niveau ; le plus pousse l'emporte
  const noter = (famille, niveau) => { if (aSonner.get(famille) !== POUSSE) aSonner.set(famille, niveau); };
  // Les alertes de rythme deja dites pendant CE shift : la premiere sonne leger, les suivantes pousse.
  const debutShift = vue.shift ? vue.shift.started_at : 0;
  const rythme = garde.rythme_dit && garde.rythme_dit.shift === debutShift ? garde.rythme_dit : { shift: debutShift, nombre: 0 };
  const vues = new Set(garde.notifiees || []);
  const rappels = garde.rappels || {};          // alerte de conversation -> quand elle a sonne pour la derniere fois
  const arrete = Boolean(vue.shift && vue.collect && vue.collect.stale);
  let horsLimiteDit = false, annonceHorsLimite = false;
  const enCours = new Set();
  for (const alerte of vue.alerts) {
    if (!alerte.active) continue;
    // SA conversation hors limite : la seule qui insiste, tant qu'il n'a pas repondu.
    const sienne = alerte.kind === 'wait';
    if (sienne) enCours.add(String(alerte.id));
    const neuve = !vues.has(alerte.id);
    const aRedire = sienne && !neuve && Date.now() - (rappels[alerte.id] || 0) >= RAPPEL;
    if (!neuve && !aRedire) continue;
    vues.add(alerte.id);
    if (arrete) continue;                 // releve arrete : ces alertes datent, on ne les sonne pas
    // Les fans non pris hors limite : une seule notification, qui se remplace elle-meme.
    const libre = alerte.kind === 'free';
    if (libre) horsLimiteDit = true;
    if (libre) annonceHorsLimite = true;
    // « Tu n'ecris plus » : une seule notification, qui se remplace et se retire quand il reprend.
    const nom = libre ? 'subs' : alerte.kind === 'quiet' ? 'pause' : 'alerte-' + alerte.id;
    if (aRedire) await retirer(nom);   // pour qu'elle ressorte
    const famille = FAMILLE_SON[alerte.kind] || null;
    await montrerAlerte(nom, Object.assign({
      type: 'basic', iconUrl: 'icones/128.png', title: aRedire ? 'Toujours sans réponse' : TITRES[alerte.kind] || 'Assistant',
      message: alerte.text, priority: 2, requireInteraction: sienne,
    }, famille && nosSons ? { silent: true } : {}));
    if (famille === 'rythme') { noter(famille, rythme.nombre ? POUSSE : LEGER); rythme.nombre += 1; }
    else if (famille) noter(famille, aRedire || alerte.kind === 'idle' ? POUSSE : LEGER);
    if (sienne) rappels[alerte.id] = Date.now();
  }
  // Il a repondu (ou la conversation n'est plus a lui) : la notification restee a l'ecran s'en va.
  for (const id of Object.keys(rappels)) {
    if (enCours.has(id)) continue;
    delete rappels[id];
    await retirer('alerte-' + id);
  }
  const changements = { notifiees: Array.from(vues).slice(-300), rappels, rythme_dit: rythme };
  // Un collegue a repondu a sa place, ou a repris son assignation : dit une fois par relais, avec son propre son.
  // Un relais vieux de plus de dix minutes (navigateur rouvert) est note sans bruit.
  {
    const dits = new Set(garde.relais_dits || []);
    for (const relais of vue.relays || []) {
      if (dits.has(relais.id)) continue;
      dits.add(relais.id);
      if (arrete || vue.now - relais.at > 600) continue;
      await montrerAlerte('relais-' + relais.id, Object.assign({
        type: 'basic', iconUrl: 'icones/128.png',
        title: relais.kind === 'handoff' ? 'Assignation reprise' : 'Un collègue a répondu à ta place',
        message: relais.text, priority: 1,
      }, nosSons ? { silent: true } : {}));
      noter('relais', relais.kind === 'handoff' || relais.case === 'late' ? POUSSE : LEGER);
    }
    changements.relais_dits = Array.from(dits).slice(-200);
  }
  if (annonceHorsLimite) changements.annonce = true;
  // Il a repris : la notification « Tu n'ecris plus » s'en va.
  const enPause = vue.alerts.some((a) => a.active && a.kind === 'quiet');
  if (!enPause && garde.pause_dite) await retirer('pause');
  changements.pause_dite = enPause;
  // Un sub que personne n'a pris : dit des qu'il apparait, une fois par conversation. Plusieurs d'un coup (debut
  // de shift, retour de pause) : une seule notification qui dit combien. Hors shift, on oublie tout.
  if (!vue.shift) changements.subs_dits = [];
  else if (!arrete) {
    const dits = new Set(garde.subs_dits || []);
    const nouveaux = vue.waits.filter((w) => (w.group || (w.mine ? 'mine' : 'free')) === 'free' && !dits.has(cleDe(w)));
    for (const w of nouveaux) dits.add(cleDe(w));
    changements.subs_dits = Array.from(dits).slice(-300);
    // La notification « hors limite » de ce meme releve les annonce deja : pas deux sonneries pour la meme chose.
    if (nouveaux.length && !horsLimiteDit) {
      const seul = nouveaux.length === 1 ? nouveaux[0] : null;
      const modeles = Array.from(new Set(nouveaux.map((w) => w.model))).slice(0, 4).join(', ');
      await session.set({ nouveau: seul ? cleDe(seul) : null });
      changements.annonce = true;           // la relance « va prendre d'autres fans » repart de zero
      await montrerAlerte('nouveau', {
        type: 'basic', iconUrl: 'icones/128.png',
        title: seul ? 'Nouveau fan à prendre' : nouveaux.length + ' fans à prendre',
        message: seul
          ? seul.fan + ' écrit sur ' + seul.model + ' : personne ne l’a pris. Clique pour ouvrir la conversation.'
          : 'Sur ' + modeles + ' : personne ne les a pris. Clique pour voir la liste.',
        priority: 2,
      });
    }
  }
  // Il a traite toutes ses conversations et des fans attendent sans personne (moins de 24 heures : au-dela ils
  // sont ranges a part) : on le lui redit toutes les deux minutes. Le compte part du moment ou il est a jour, et
  // repart a chaque fan qui vient d'etre annonce : jamais deux sonneries coup sur coup pour la meme chose.
  {
    const famille = (w) => w.group || (w.mine ? 'mine' : 'free');
    const aPrendre = vue.shift && !arrete ? vue.waits.filter((w) => famille(w) === 'free') : [];
    const aJour = aPrendre.length > 0 && !vue.waits.some((w) => famille(w) === 'mine');
    const depuis = garde.relance || 0;
    if (!aJour) {
      if (depuis) { changements.relance = 0; await retirer('relance'); }
    } else if (!depuis || changements.annonce) changements.relance = Date.now();
    else if (Date.now() - depuis >= RELANCE - 10000) {          // le releve passe toutes les trente secondes
      changements.relance = Date.now();
      const modeles = Array.from(new Set(aPrendre.map((w) => w.model))).slice(0, 4).join(', ');
      await retirer('relance');      // pour qu'elle ressorte
      await montrerAlerte('relance', {
        type: 'basic', iconUrl: 'icones/128.png', title: 'Tu es à jour : va prendre d’autres fans',
        message: (aPrendre.length === 1 ? '1 fan attend' : aPrendre.length + ' fans attendent') + ' sans personne sur ' + modeles
          + '. Clique pour ' + (aPrendre.length === 1 ? 'ouvrir la conversation.' : 'voir la liste.'),
        priority: 2,
      });
    }
    delete changements.annonce;
  }
  if (arrete && Date.now() - (garde.arret_dit || 0) > DEMI_HEURE) {
    changements.arret_dit = Date.now();
    await montrerAlerte('arret', { type: 'basic', iconUrl: 'icones/128.png', title: 'Relevé arrêté',
      message: phraseArret(vue.collect) + ' Ton panneau n’est plus à jour : préviens ton manager.', priority: 2 });
  }
  // Il chatte sans avoir active l'assistant, ou son creneau a commence : on le lui rappelle, au plus toutes les dix minutes.
  if ((vue.working_without_shift || vue.expected_now) && Date.now() - (garde.rappel_shift || 0) > 600000) {
    changements.rappel_shift = Date.now();
    await montrerAlerte('shift', {
      type: 'basic', iconUrl: 'icones/128.png',
      title: vue.working_without_shift ? 'Active ton assistant' : 'Ton créneau a commencé',
      message: vue.working_without_shift
        ? 'Tu chattes en ce moment : clique sur « Commencer mon shift » pour suivre tes temps de réponse.'
        : 'Tu es attendu sur ' + vue.planned + ' : clique sur « Commencer mon shift » quand tu commences à chatter.',
      priority: 1,
    });
  }
  await local.set(changements);
  // Un seul son par releve : celui de l'alerte la plus grave.
  const famille = ORDRE_SON.find((nom) => aSonner.has(nom));
  if (famille) await sonner(famille, aSonner.get(famille));
}

async function recevoir(reponse) {
  if (reponse.code === 401 && reponse.donnees && reponse.donnees.erreur === 'acces_refuse') {
    // Acces retire par l'agence : on oublie le jeton, l'extension redemande un code. Un autre refus (redemarrage,
    // garde du site) est une panne : il ne doit jamais faire perdre l'acces.
    await local.remove(['jeton', 'role', 'nom', 'section']);
    await session.set({ vue: null, recu: Date.now(), erreur: 'acces_retire' });
    pastille(null, null);
    return;
  }
  if (reponse.code !== 200 || !reponse.donnees || !reponse.donnees.ok) {
    await session.set({ erreur: reponse.code === 0 ? 'hors_ligne' : 'serveur' });
    return;
  }
  const donnees = reponse.donnees;
  await local.set({ role: donnees.role, nom: donnees.nom, section: donnees.section || null });
  if (donnees.role !== 'chatter') {
    await session.set({ vue: null, recu: Date.now(), erreur: null });
    return;
  }
  await session.set({ vue: donnees.vue, recu: Date.now(), erreur: null });
  pastille(donnees.vue, 'chatter');
  if (donnees.vue.known) await notifier(donnees.vue);
}

async function rafraichir() {
  const { jeton, role } = await local.get(['jeton', 'role']);
  if (!jeton) { pastille(null, null); return; }
  if (role === 'manager') {
    // Un manager n'a pas de vue de chatteur : on verifie son acces de loin en loin, et on surveille son equipe.
    const { recu } = await session.get('recu');
    if (Date.now() - (recu || 0) > 300000) await recevoir(await appel(MOI, { jeton }));
    const { equipe_recu } = await session.get('equipe_recu');
    if (Date.now() - (equipe_recu || 0) < 25000 || !(await local.get('jeton')).jeton) return;
    await session.set({ equipe_recu: Date.now() });
    await surveiller(jeton);
    return;
  }
  await recevoir(await appel(MOI, { jeton }));
}

// Rythme : plus serre quand quelque chose attend, plus lache en pause.
function perime(courant) {
  if (courant.role === 'manager') return true;      // le service ne tourne que toutes les trente secondes
  const age = Date.now() - courant.recu;
  const vue = courant.vue;
  if (!vue || !vue.shift) return age > 55000;
  const presse = vue.alerts.some((a) => a.active) || vue.waits.some((w) => w.waited > 240);
  return age > (presse ? 14000 : 24000);
}

async function traiter(message) {
  if (message.t === 'etat') {
    if (message.frais && perime(await etat())) await rafraichir();
    return etat();
  }
  if (message.t === 'appairer') {
    const reponse = await appel('/watchdog/assistant/appairer', { corps: { code: String(message.code || '') } });
    if (reponse.code === 200 && reponse.donnees && reponse.donnees.ok) {
      await local.set({ jeton: reponse.donnees.jeton, role: reponse.donnees.role, nom: reponse.donnees.nom, notifiees: [], subs_dits: [], relais_dits: [] });
      await local.remove('equipe_vues');
      await rafraichir();
      return Object.assign(await etat(), { ok: true });
    }
    const motif = reponse.code === 403 ? 'code_refuse' : reponse.code === 429 ? 'trop_d_essais' : 'hors_ligne';
    return Object.assign(await etat(), { ok: false, motif });
  }
  if (message.t === 'shift') {
    const { jeton } = await local.get('jeton');
    if (jeton) await recevoir(await appel('/watchdog/assistant/shift', { jeton, corps: { action: message.action } }));
    return etat();
  }
  if (message.t === 'capteur') {
    // Ce que le capteur a lu dans la page MyPuls. Si cela change quelque chose, la vue est relue aussitot.
    const { jeton, role } = await local.get(['jeton', 'role']);
    if (!jeton || role !== 'chatter') return etat();
    const corps = { modele: typeof message.modele === 'number' ? message.modele : null,
      instantanes: Array.isArray(message.instantanes) ? message.instantanes : [],
      evenements: Array.isArray(message.evenements) ? message.evenements : [],
      messages: Array.isArray(message.messages) ? message.messages.slice(0, 300) : [],
      diag: message.diag && typeof message.diag === 'object' && !Array.isArray(message.diag) ? message.diag : {},
      // L'heure de sa derniere frappe dans MyPuls (0 : pas encore). Toujours envoyee : le serveur sait ainsi
      // que cette extension sait le dire.
      frappe: typeof message.frappe === 'number' && message.frappe > 0 ? message.frappe : 0 };
    const reponse = await appel('/watchdog/assistant/observer', { jeton, corps });
    if (reponse.code === 200 && reponse.donnees && reponse.donnees.change) await rafraichir();
    return etat();
  }
  if (message.t === 'essai_notif') {
    // Le chatteur verifie que son ordinateur laisse passer les alertes (Windows peut les couper sans le dire).
    // Elle sonne comme une vraie alerte « limite depassee » (le son leger) : il verifie aussi qu'il l'entend.
    const garde = await local.get(['son_en_panne', 'son_volume', 'son_fort']);
    const avecSon = !volumeDe(garde) || (sonPossible() && !garde.son_en_panne);     // muet : la notification seule
    // Toujours chez Windows : c'est lui qu'on verifie.
    await retirer('essai');
    await afficher('essai', Object.assign({
      type: 'basic', iconUrl: 'icones/128.png', title: 'Notification de test',
      message: 'Si tu lis ceci, les alertes de l’assistant s’affichent bien sur cet ordinateur.', priority: 2 },
      avecSon ? { silent: true } : {}), false);
    await sonner('limite', LEGER);
    return etat();
  }
  if (message.t === 'volume_son') {
    // Le curseur du panneau, de 0 a 100. Il entend aussitot ce que ca donne ; a zero, rien.
    const voulu = Number(message.volume);
    if (!Number.isFinite(voulu)) return etat();
    await local.set({ son_volume: Math.round(Math.min(100, Math.max(0, voulu))) });
    await sonner('limite', LEGER, true);
    return etat();
  }
  if (message.t === 'prendre') {
    // « Je la prends » : la meme porte que « ecarter », le serveur lit ce qu'on lui demande.
    const { jeton } = await local.get('jeton');
    if (jeton) await recevoir(await appel('/watchdog/assistant/ecarter', { jeton, corps: { prendre: String(message.attente || '') } }));
    return etat();
  }
  if (message.t === 'ecarter') {
    const { jeton } = await local.get('jeton');
    const corps = message.remettre ? { remettre: true } : { attente: String(message.attente || '') };
    if (jeton) await recevoir(await appel('/watchdog/assistant/ecarter', { jeton, corps }));
    return etat();
  }
  if (message.t === 'pile_fermer') {             // une bande fermee, ou effacee d'elle-meme
    await retirer(String(message.nom || ''));
    return etat();
  }
  if (message.t === 'pile_vider') {
    await toutFermer();
    return etat();
  }
  if (message.t === 'pile_ouvrir') {             // « Ouvrir » sur une bande : comme un clic sur une notification
    const nom = String(message.nom || '');
    await retirer(nom);
    await montrer(nom);
    return etat();
  }
  if (message.t === 'deconnecter') {
    await toutFermer();
    await local.remove(['jeton', 'role', 'nom', 'section', 'notifiees', 'equipe_vues', 'subs_dits', 'rappels', 'relais_dits', 'rythme_dit']);
    await session.set({ vue: null, recu: 0, erreur: null });
    pastille(null, null);
    return etat();
  }
  return etat();
}

// Les onglets MyPuls ou tourne l'assistant : pour y amener le chatteur quand il clique une notification.
async function noterOnglet(onglet) {
  const { onglets } = await session.get('onglets');
  const connus = onglets || {};
  const avant = connus[onglet.id];
  if (avant && Date.now() - avant.vu < 20000) return;
  connus[onglet.id] = { fenetre: onglet.windowId, vu: Date.now() };
  for (const cle of Object.keys(connus)) if (Date.now() - connus[cle].vu > 600000) delete connus[cle];
  await session.set({ onglets: connus });
}

// Clic sur une notification : l'onglet MyPuls passe devant, le panneau s'ouvre, et la conversation de
// l'alerte s'ouvre dans MyPuls (les subs non pris : leur liste, ou le sub s'il n'y en a qu'un).
async function montrer(identifiant) {
  const { vue } = await session.get('vue');
  if (!vue || !vue.shift) return;
  const demande = { t: 'montrer', attente: null, libres: false };
  if (identifiant === 'subs' || identifiant === 'nouveau' || identifiant === 'relance') {
    const libres = vue.waits.filter((w) => (w.group || (w.mine ? 'mine' : 'free')) === 'free');
    demande.libres = true;
    if (libres.length === 1) demande.attente = libres[0].id;
    if (identifiant === 'nouveau') {
      // Le fan annonce, s'il est encore a prendre ; sinon la liste, sans rien imposer.
      const { nouveau } = await session.get('nouveau');
      const annonce = nouveau ? libres.find((w) => cleDe(w) === nouveau) : null;
      if (annonce) demande.attente = annonce.id;
    }
  } else if (identifiant.indexOf('alerte-') === 0) {
    const alerte = vue.alerts.find((a) => String(a.id) === identifiant.slice(7));
    if (alerte && alerte.ref) demande.attente = alerte.ref;
  } else if (identifiant !== 'pause' && identifiant.indexOf('relais-') !== 0) return;
  const { onglets } = await session.get('onglets');
  const recents = Object.keys(onglets || {}).sort((a, b) => onglets[b].vu - onglets[a].vu);
  for (const cle of recents) {
    try {
      await chrome.tabs.update(Number(cle), { active: true });
      await chrome.windows.update(onglets[cle].fenetre, { focused: true });
      await chrome.tabs.sendMessage(Number(cle), demande);
      return;
    } catch (e) { /* onglet ferme depuis : on essaie le suivant */ }
  }
}

chrome.runtime.onMessage.addListener((message, expediteur, repondre) => {
  if (expediteur && expediteur.tab && typeof expediteur.tab.id === 'number') noterOnglet(expediteur.tab).catch(() => {});
  traiter(message || {}).then(repondre, () => repondre(null));
  return true;            // la reponse arrive apres un appel au serveur
});

function armer() { chrome.alarms.create('tic', { periodInMinutes: 0.5 }); }
chrome.runtime.onInstalled.addListener(armer);
chrome.runtime.onStartup.addListener(armer);
chrome.alarms.onAlarm.addListener(async (alarme) => {
  if (alarme.name === 'tic' && perime(await etat())) await rafraichir();
});
chrome.notifications.onClicked.addListener((identifiant) => {
  retirer(String(identifiant));
  montrer(String(identifiant)).catch(() => {});
});
// « Tout fermer » sur une notification de Windows.
chrome.notifications.onButtonClicked.addListener(() => { toutFermer(); });
// Fermee a la main : elle quitte la pile. (Effacee par nous ou rangee par Windows : la pile le sait deja, ou la
// remplacera.)
chrome.notifications.onClosed.addListener((identifiant, parLui) => { if (parLui) retirer(String(identifiant)); });
