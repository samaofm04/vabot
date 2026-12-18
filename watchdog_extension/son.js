// YouL4b Assistant — la page cachee qui joue les sons du chatteur.
// Le service d'arriere-plan ne peut pas faire de bruit : il ouvre cette page (elle n'est jamais affichee) et lui
// dit quelle famille d'alerte sonner, et a quel niveau. Elle lit le fichier choisi dans sons_chatteur.js, rien d'autre.
(() => {
  'use strict';
  let audio = null, sortie = null;
  const tampons = new Map();
  function contexte() {
    if (!audio) {
      audio = new (globalThis.AudioContext || globalThis.webkitAudioContext)();
      sortie = audio.createDynamicsCompressor();          // un limiteur : un volume fort ne sature pas
      sortie.threshold.value = -6; sortie.ratio.value = 12;
      sortie.connect(audio.destination);
    }
    return audio;
  }
  function tampon(fichier) {
    if (!tampons.has(fichier)) {
      tampons.set(fichier, fetch(chrome.runtime.getURL(fichier))
        .then((reponse) => { if (!reponse.ok) throw new Error('son introuvable'); return reponse.arrayBuffer(); })
        .then((octets) => contexte().decodeAudioData(octets))
        .catch((erreur) => { tampons.delete(fichier); throw erreur; }));
    }
    return tampons.get(fichier);
  }
  async function jouer(famille, niveau) {
    const tous = globalThis.SONS_CHATTEUR || {};
    let reglage = ['limite', 'rythme', 'relais'].includes(famille) ? tous[famille] : null;
    // Deux sons par famille (« leger », « pousse ») ; a defaut de l'un, l'autre.
    if (reglage && (reglage.leger || reglage.pousse)) reglage = reglage[niveau === 'pousse' ? 'pousse' : 'leger'] || reglage.leger || reglage.pousse;
    // « son » designe un son de la banque ; « fichier » le nomme directement.
    const fichier = reglage && (typeof reglage.fichier === 'string' ? reglage.fichier : (tous.banque || {})[reglage.son]);
    if (typeof fichier !== 'string') return false;
    const ctx = contexte();
    if (ctx.state !== 'running') await ctx.resume();
    const son = await tampon(fichier);
    const volume = Math.min(4, Math.max(0.1, Number(reglage.volume) || 1));
    const fois = Math.min(5, Math.max(1, Math.round(Number(reglage.fois) || 1)));
    let quand = ctx.currentTime + 0.05;
    for (let i = 0; i < fois; i++) {
      const source = ctx.createBufferSource(), gain = ctx.createGain();
      source.buffer = son; gain.gain.value = volume;
      source.connect(gain); gain.connect(sortie); source.start(quand);
      quand += son.duration + 0.15;
    }
    return true;
  }
  chrome.runtime.onMessage.addListener((message, _expediteur, repondre) => {
    if (!message || message.t !== 'jouer_son') return undefined;      // tout autre message n'est pas pour cette page
    jouer(String(message.famille || ''), String(message.niveau || '')).then((ok) => repondre({ ok }), () => repondre({ ok: false }));
    return true;
  });
})();
