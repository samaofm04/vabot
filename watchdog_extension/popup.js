// YouL4b Assistant — la fenetre de l'icone : le meme panneau que la bulle, plus l'entree du manager.
(function () {
  const A = globalThis.AssistantYoul4b;
  const style = document.createElement('style');
  style.textContent = A.STYLE.replace(':host, .ya { all: initial; }', '');
  document.head.append(style);
  const panneau = document.getElementById('panneau');
  const memoire = {};
  let etat = { appaire: false, role: null, nom: null, vue: null, recu: 0, erreur: null };

  const demander = (message) => new Promise((resoudre) => chrome.runtime.sendMessage(message, (r) => resoudre(chrome.runtime.lastError ? null : r)));
  const poser = (reponse) => { if (reponse) { etat = reponse; A.rendre(panneau, etat, actions, memoire); } return reponse; };
  const actions = {
    appairer: async (code) => poser(await demander({ t: 'appairer', code })),
    shift: async (action) => poser(await demander({ t: 'shift', action })),
    ecarter: async (attente) => poser(await demander({ t: 'ecarter', attente })),
    prendre: async (attente) => poser(await demander({ t: 'prendre', attente })),
    remettre: async () => poser(await demander({ t: 'ecarter', remettre: true })),
    essai: () => { demander({ t: 'essai_notif' }); },
    volume: async (volume) => poser(await demander({ t: 'volume_son', volume })),
    deconnecter: async () => poser(await demander({ t: 'deconnecter' })),
    tableau: () => { chrome.tabs.create({ url: chrome.runtime.getURL('tableau.html') }); window.close(); },
  };

  A.rendre(panneau, etat, actions, memoire);
  const actualiser = async () => poser(await demander({ t: 'etat', frais: true }));
  actualiser();
  setInterval(actualiser, 8000);
  setInterval(() => A.tic(panneau, etat), 1000);
})();
