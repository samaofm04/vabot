// YouL4b Assistant — la page cachee qui joue les sons du chatteur.
// Le service d'arriere-plan ne peut pas faire de bruit : il ouvre cette page (elle n'est jamais affichee) et lui
// dit quelle famille d'alerte sonner, et a quel niveau. Elle lit le fichier choisi dans sons_chatteur.js, rien d'autre.
(() => {
  'use strict';
  let audio = null, sortie = null;
  const tampons = new Map();
  // Jamais deux sons a la fois (demande du proprietaire, 18/12) : pendant qu'un son joue, une alerte moins
  // importante ou egale ne sonne pas par-dessus (le son en cours vaut pour elle) ; une alerte plus importante
  // coupe le son en cours et prend sa place. L'ordre : la famille d'abord, puis le niveau.
  const RANG = { note: -2, relais: 0, rythme: 2, limite: 4 };
  let enCours = null;                             // { rang, fin, pistes } tant qu'un son joue
  function couper() {
    const maintenant = audio.currentTime;
    for (const piste of enCours && maintenant < enCours.fin ? enCours.pistes : []) {
      try {                                       // un fondu tres court : pas de claquement
        piste.gain.gain.setTargetAtTime(0, maintenant, 0.02);
        piste.source.stop(maintenant + 0.12);
      } catch (e) { /* deja finie */ }
    }
    enCours = null;
  }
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
  // Deux notes douces : une notification posee dans MyPuls qui n'est ni limite, ni rythme, ni relais. Elle remplace
  // le son que Windows aurait fait ; jamais par-dessus un autre son.
  async function note(part) {
    const ctx = contexte();
    if (enCours && ctx.currentTime < enCours.fin) return true;
    if (ctx.state !== 'running') await ctx.resume();
    const debut = ctx.currentTime + 0.05, fort = 0.3 * (part > 0 && part <= 1 ? part : 1), pistes = [];
    for (const [depart, frequence] of [[0, 523], [0.16, 659]]) {
      const source = ctx.createOscillator(), gain = ctx.createGain(), quand = debut + depart;
      source.frequency.value = frequence;
      gain.gain.setValueAtTime(0, quand);
      gain.gain.linearRampToValueAtTime(fort, quand + 0.02);
      gain.gain.linearRampToValueAtTime(0, quand + 0.3);
      source.connect(gain); gain.connect(sortie); source.start(quand); source.stop(quand + 0.32);
      pistes.push({ source, gain });
    }
    enCours = { rang: RANG.note, fin: debut + 0.48, pistes };
    return true;
  }
  async function jouer(famille, niveau, part, force) {
    if (famille === 'note') return note(part);
    const tous = globalThis.SONS_CHATTEUR || {};
    let reglage = ['limite', 'rythme', 'relais'].includes(famille) ? tous[famille] : null;
    // Deux sons par famille (« leger », « pousse ») ; a defaut de l'un, l'autre.
    if (reglage && (reglage.leger || reglage.pousse)) reglage = reglage[niveau === 'pousse' ? 'pousse' : 'leger'] || reglage.leger || reglage.pousse;
    // « son » designe un son de la banque ; « fichier » le nomme directement.
    const fichier = reglage && (typeof reglage.fichier === 'string' ? reglage.fichier : (tous.banque || {})[reglage.son]);
    if (typeof fichier !== 'string') return false;
    const ctx = contexte();
    const rang = RANG[famille] + (niveau === 'pousse' ? 1 : 0);
    // « force » : l'essai du volume, qui doit s'entendre tout de suite, meme par-dessus un son en cours.
    const couvert = () => Boolean(!force && enCours && ctx.currentTime < enCours.fin && rang <= enCours.rang);
    if (couvert()) return true;                   // le son qui joue vaut pour cette alerte
    if (ctx.state !== 'running') await ctx.resume();
    const son = await tampon(fichier);
    if (couvert()) return true;                   // un son plus important est parti pendant le chargement
    couper();
    // « part » : le volume choisi par le chatteur (0,01 a 1), applique au reglage du proprietaire. A zero, le
    // service n'appelle pas cette page.
    const volume = Math.min(4, Math.max(0.1, Number(reglage.volume) || 1)) * (part > 0 && part <= 1 ? part : 1);
    const fois = Math.min(5, Math.max(1, Math.round(Number(reglage.fois) || 1)));
    let quand = ctx.currentTime + 0.05;
    const pistes = [];
    for (let i = 0; i < fois; i++) {
      const source = ctx.createBufferSource(), gain = ctx.createGain();
      source.buffer = son; gain.gain.value = volume;
      source.connect(gain); gain.connect(sortie); source.start(quand);
      pistes.push({ source, gain });
      quand += son.duration + 0.15;
    }
    enCours = { rang, fin: quand - 0.15, pistes };
    return true;
  }
  chrome.runtime.onMessage.addListener((message, _expediteur, repondre) => {
    if (!message || message.t !== 'jouer_son') return undefined;      // tout autre message n'est pas pour cette page
    jouer(String(message.famille || ''), String(message.niveau || ''), Number(message.volume), message.force === true).then((ok) => repondre({ ok }), () => repondre({ ok: false }));
    return true;
  });
})();
