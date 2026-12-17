// YouL4b Assistant — service d'arriere-plan.
//
// Il demande au serveur de l'agence ce qui attend ce chatteur, tient le compteur de l'icone
// et pousse une notification a chaque NOUVELLE alerte. Il ne touche jamais a MyPuls : ni page,
// ni cookie, ni requete. Le jeton d'acces reste dans le stockage de l'extension.
const SERVEUR = globalThis.SERVEUR_ASSISTANT || 'https://youl4b.com';
const MOI = '/watchdog/assistant/moi';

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
    else {
      const alertes = vue.alerts.filter((a) => a.active).length;
      if (alertes) { texte = String(alertes); couleur = '#e5484d'; }
      else if (vue.waits.length) { texte = String(vue.waits.length); couleur = '#3d7bfd'; }
      else { texte = '✓'; couleur = '#2f9e62'; }
    }
  }
  chrome.action.setBadgeText({ text: texte });
  chrome.action.setBadgeBackgroundColor({ color: couleur });
}

const TITRES = { wait: 'Conversation en attente', trend: 'Temps de réponse', idle: 'Tu ne réponds plus' };

async function notifier(vue) {
  const garde = await local.get(['notifiees', 'rappel_shift']);
  const vues = new Set(garde.notifiees || []);
  for (const alerte of vue.alerts) {
    if (!alerte.active || vues.has(alerte.id)) continue;
    vues.add(alerte.id);
    chrome.notifications.create('alerte-' + alerte.id, {
      type: 'basic', iconUrl: 'icones/128.png', title: TITRES[alerte.kind] || 'Assistant',
      message: alerte.text, priority: 2,
    });
  }
  const changements = { notifiees: Array.from(vues).slice(-300) };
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
    pastille(null, donnees.role);
    return;
  }
  await session.set({ vue: donnees.vue, recu: Date.now(), erreur: null });
  pastille(donnees.vue, 'chatter');
  if (donnees.vue.known) await notifier(donnees.vue);
}

async function rafraichir() {
  const { jeton } = await local.get('jeton');
  if (!jeton) { pastille(null, null); return; }
  await recevoir(await appel(MOI, { jeton }));
}

// Rythme : plus serre quand quelque chose attend, plus lache en pause.
function perime(courant) {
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
      await local.set({ jeton: reponse.donnees.jeton, role: reponse.donnees.role, nom: reponse.donnees.nom, notifiees: [] });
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
  if (message.t === 'deconnecter') {
    await local.remove(['jeton', 'role', 'nom', 'section', 'notifiees']);
    await session.set({ vue: null, recu: 0, erreur: null });
    pastille(null, null);
    return etat();
  }
  return etat();
}

chrome.runtime.onMessage.addListener((message, expediteur, repondre) => {
  traiter(message || {}).then(repondre, () => repondre(null));
  return true;            // la reponse arrive apres un appel au serveur
});

function armer() { chrome.alarms.create('tic', { periodInMinutes: 0.5 }); }
chrome.runtime.onInstalled.addListener(armer);
chrome.runtime.onStartup.addListener(armer);
chrome.alarms.onAlarm.addListener(async (alarme) => {
  if (alarme.name === 'tic' && perime(await etat())) await rafraichir();
});
chrome.notifications.onClicked.addListener((identifiant) => chrome.notifications.clear(identifiant));
