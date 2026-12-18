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

async function etat() {
  const garde = await local.get(['jeton', 'role', 'nom', 'section']);
  const vif = await session.get(['vue', 'recu', 'erreur']);
  return {
    appaire: Boolean(garde.jeton), role: garde.role || null, nom: garde.nom || null, section: garde.section || null,
    vue: vif.vue || null, recu: vif.recu || 0, erreur: vif.erreur || null,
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

// Trois notifications distinctes : la conversation qu'il tient (une par conversation) ; le sub que personne
// n'a pris, signale DES que le fan ecrit (« nouveau », une seule, qui se remplace elle-meme) ; et les subs
// passes hors limite (UNE seule, qui dit combien ; le serveur n'en leve pas plus d'une par demi-heure).
const DEMI_HEURE = 1800000;
function heureDe(epoque) { return new Date(epoque * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }); }
function phraseArret(collecte) {
  return (collecte.at ? 'Le relevé des conversations est arrêté depuis ' + heureDe(collecte.at) + '.' : 'Le relevé des conversations ne tourne pas.');
}
const TITRES = { wait: 'Ta conversation attend', free: 'Subs non pris', trend: 'Temps de réponse', idle: 'Tu ne réponds plus' };
const TITRES_MANAGER = { wait: 'Conversation hors limite', trend: 'Temps de réponse', idle: 'Chatteur inactif' };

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
    if (!premier && !muet) chrome.notifications.create('equipe-' + cle, { type: 'basic', iconUrl: 'icones/128.png', title: titre, message, priority: 2 });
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
    if (!premier && !muet) chrome.notifications.create('equipe-subs', { type: 'basic', iconUrl: 'icones/128.png',
      title: 'Subs non pris', message: hors.length + ' sub(s) non pris hors limite (' + modeles + '). La liste est dans le tableau.', priority: 1 });
  }
  const changements = { equipe_vues: Array.from(vues).slice(-400), subs_manager: subs };
  // Le releve ne tourne plus : le manager doit le savoir, son tableau n'est plus a jour.
  if (vue.collect && vue.collect.stale && Date.now() - (garde.arret_dit || 0) > DEMI_HEURE) {
    changements.arret_dit = Date.now();
    if (!muet) chrome.notifications.create('equipe-arret', { type: 'basic', iconUrl: 'icones/128.png', title: 'Relevé arrêté',
      message: phraseArret(vue.collect) + ' Le tableau n’est plus à jour : à relancer sur la page Watchdog du site.', priority: 2 });
  }
  await local.set(changements);
  const total = (vue.totals.active_alerts || 0) + (vue.totals.free_over || 0);
  chrome.action.setBadgeText({ text: total ? String(total) : '' });
  chrome.action.setBadgeBackgroundColor({ color: '#ef4444' });
}

async function notifier(vue) {
  const garde = await local.get(['notifiees', 'rappel_shift', 'arret_dit', 'subs_dits']);
  const vues = new Set(garde.notifiees || []);
  const arrete = Boolean(vue.shift && vue.collect && vue.collect.stale);
  let horsLimiteDit = false;
  for (const alerte of vue.alerts) {
    if (!alerte.active || vues.has(alerte.id)) continue;
    vues.add(alerte.id);
    if (arrete) continue;                 // releve arrete : ces alertes datent, on ne les sonne pas
    // Les subs non pris : une seule notification, qui se remplace elle-meme et ne presse pas.
    const libre = alerte.kind === 'free';
    if (libre) horsLimiteDit = true;
    chrome.notifications.create(libre ? 'subs' : 'alerte-' + alerte.id, {
      type: 'basic', iconUrl: 'icones/128.png', title: TITRES[alerte.kind] || 'Assistant',
      message: alerte.text, priority: libre ? 0 : 2,
    });
  }
  const changements = { notifiees: Array.from(vues).slice(-300) };
  // Un sub que personne n'a pris : dit des qu'il apparait, une fois par conversation. Plusieurs d'un coup (debut
  // de shift, retour de pause) : une seule notification qui dit combien. Hors shift, on oublie tout.
  if (!vue.shift) changements.subs_dits = [];
  else if (!arrete) {
    const dits = new Set(garde.subs_dits || []);
    const nouveaux = vue.waits.filter((w) => (w.group || (w.mine ? 'mine' : 'free')) === 'free' && !dits.has(w.id));
    for (const w of nouveaux) dits.add(w.id);
    changements.subs_dits = Array.from(dits).slice(-300);
    // La notification « hors limite » de ce meme releve les annonce deja : pas deux sonneries pour la meme chose.
    if (nouveaux.length && !horsLimiteDit) {
      const seul = nouveaux.length === 1 ? nouveaux[0] : null;
      const modeles = Array.from(new Set(nouveaux.map((w) => w.model))).slice(0, 4).join(', ');
      await session.set({ nouveau: seul ? seul.id : null });
      chrome.notifications.create('nouveau', {
        type: 'basic', iconUrl: 'icones/128.png',
        title: seul ? 'Nouveau fan à prendre' : nouveaux.length + ' fans à prendre',
        message: seul
          ? seul.fan + ' écrit sur ' + seul.model + ' : personne ne l’a pris. Clique pour ouvrir la conversation.'
          : 'Sur ' + modeles + ' : personne ne les a pris. Clique pour voir la liste.',
        priority: 1,
      });
    }
  }
  if (arrete && Date.now() - (garde.arret_dit || 0) > DEMI_HEURE) {
    changements.arret_dit = Date.now();
    chrome.notifications.create('arret', { type: 'basic', iconUrl: 'icones/128.png', title: 'Relevé arrêté',
      message: phraseArret(vue.collect) + ' Ton panneau n’est plus à jour : préviens ton manager.', priority: 2 });
  }
  // Il chatte sans avoir active l'assistant, ou son creneau a commence : on le lui rappelle, au plus toutes les dix minutes.
  if ((vue.working_without_shift || vue.expected_now) && Date.now() - (garde.rappel_shift || 0) > 600000) {
    changements.rappel_shift = Date.now();
    chrome.notifications.create('shift', {
      type: 'basic', iconUrl: 'icones/128.png',
      title: vue.working_without_shift ? 'Active ton assistant' : 'Ton créneau a commencé',
      message: vue.working_without_shift
        ? 'Tu chattes en ce moment : clique sur « Commencer mon shift » pour suivre tes temps de réponse.'
        : 'Tu es attendu sur ' + vue.planned + ' : clique sur « Commencer mon shift » quand tu commences à chatter.',
      priority: 1,
    });
  }
  await local.set(changements);
}

async function recevoir(reponse) {
  if (reponse.code === 401) {
    // Acces retire par l'agence : on oublie le jeton, l'extension redemande un code.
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
      await local.set({ jeton: reponse.donnees.jeton, role: reponse.donnees.role, nom: reponse.donnees.nom, notifiees: [], subs_dits: [] });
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
      evenements: Array.isArray(message.evenements) ? message.evenements : [] };
    const reponse = await appel('/watchdog/assistant/observer', { jeton, corps });
    if (reponse.code === 200 && reponse.donnees && reponse.donnees.change) await rafraichir();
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
  if (message.t === 'deconnecter') {
    await local.remove(['jeton', 'role', 'nom', 'section', 'notifiees', 'equipe_vues', 'subs_dits']);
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
  if (identifiant === 'subs' || identifiant === 'nouveau') {
    const libres = vue.waits.filter((w) => (w.group || (w.mine ? 'mine' : 'free')) === 'free');
    demande.libres = true;
    if (libres.length === 1) demande.attente = libres[0].id;
    if (identifiant === 'nouveau') {
      // Le fan annonce, s'il est encore a prendre ; sinon la liste, sans rien imposer.
      const { nouveau } = await session.get('nouveau');
      if (nouveau && libres.some((w) => w.id === nouveau)) demande.attente = nouveau;
    }
  } else if (identifiant.indexOf('alerte-') === 0) {
    const alerte = vue.alerts.find((a) => String(a.id) === identifiant.slice(7));
    if (alerte && alerte.ref) demande.attente = alerte.ref;
  } else return;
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
  chrome.notifications.clear(identifiant);
  montrer(String(identifiant)).catch(() => {});
});
