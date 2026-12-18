// YouL4b Assistant — le capteur. Il tourne DANS la page MyPuls et y lit quatre choses, rien d'autre :
//   1. le modele affiche ;
//   2. a qui chaque conversation est assignee, dans la liste que la page recoit elle-meme de MyPuls ;
//   3. les changements d'assignation que MyPuls pousse en direct a la page ;
//   4. le passage d'un message en direct : QUEL fan, dans QUEL sens (le fan ecrit / on lui repond), a QUELLE
//      heure. C'est ce qui rend le suivi immediat ; l'API de MyPuls, elle, a une a deux minutes de retard.
// Il ne retient que des numeros (modele, fan, membre assigne, heure). Il ne garde le texte d'aucun message,
// aucun nom, aucun cookie ; il n'envoie aucune requete a MyPuls et ne clique nulle part.
//
// Chaque accroche rend la main a la fonction d'origine quoi qu'il arrive : si le capteur se trompe ou si
// MyPuls change, la page ne s'en apercoit pas, et l'assistant retombe sur « le dernier a avoir ecrit ».
(function () {
  'use strict';
  if (window.top !== window || location.origin !== 'https://mypuls.app' || window.__capteurYoul4b) return;
  try { Object.defineProperty(window, '__capteurYoul4b', { value: true }); } catch (e) { return; }

  const CANAL = 'youl4b-capteur';
  const LIMITE = 4 * 1024 * 1024;
  const poster = window.postMessage.bind(window);
  const lire = JSON.parse.bind(JSON);
  const sur = (f) => { try { return f(); } catch (e) { return undefined; } };

  // Un numero MyPuls : entier positif, exact en JavaScript. Tout le reste est ignore.
  function numero(valeur) {
    if (typeof valeur === 'number' && Number.isSafeInteger(valeur)) valeur = String(valeur);
    return typeof valeur === 'string' && /^[1-9][0-9]{0,14}$/.test(valeur) ? Number(valeur) : null;
  }

  let moi = null;                    // le numero MyPuls du compte connecte ici, quand la page le montre
  const connu = new Map();           // modele -> Map(fan -> [fan, assigne ou 0, a moi 0/1])
  let dernierModele = null;
  let ditA = 0;

  const modele = () => numero(sur(() => window.CHAT_CURRENT_CREATOR_ID));

  // Le compte connecte ici. La page le porte elle-meme (« currentUserId », et l'adresse de ses notifications) :
  // c'est ce qui permet de dire « a moi » quand MyPuls annonce une assignation en direct.
  function quiSuisJe() {
    if (moi !== null) return moi;
    let n = numero(sur(() => (typeof currentUserId !== 'undefined' ? currentUserId : undefined)));
    if (n === null) {
      const adresse = sur(() => window.MERCURE_CONFIG.notifEndpoint);
      const trouve = typeof adresse === 'string' ? /^[/]user[/]([1-9][0-9]{0,14})[/]notifications$/.exec(adresse) : null;
      n = trouve ? Number(trouve[1]) : null;
    }
    if (n !== null) moi = n;
    return moi;
  }

  // Le bilan de ce qui passe sur le flux, en nombres : il part avec tout ce que le capteur dit, puis repart de zero.
  // C'est ce qui permet de savoir, de loin, si la lecture des messages marche et sinon pourquoi.
  let bilan = {}, nbBilan = 0, bilanDit = 0;
  function compter(cle) {
    if (!(cle in bilan)) { if (nbBilan >= 60) return; nbBilan++; }
    bilan[cle] = (bilan[cle] || 0) + 1;
  }
  function dire(instantanes, evenements, messages) {
    const diag = bilan;
    bilan = {}; nbBilan = 0; bilanDit = Date.now();
    sur(() => poster({ canal: CANAL, modele: modele(), instantanes, evenements, messages: messages || [], diag }, location.origin));
  }

  // Une ligne d'assignation, ou null si la page ne dit rien de net.
  //   champ absent        -> rien (ne prouve aucune desassignation)
  //   champ a null        -> personne n'est assigne
  //   champ {id: numero}  -> ce membre ; « a moi » si MyPuls le dit (claimedByMe) ou si c'est le numero d'ici
  function ligne(fan, objet, champ, aMoi) {
    fan = numero(fan);
    if (fan === null || !objet || typeof objet !== 'object' || !Object.prototype.hasOwnProperty.call(objet, champ)) return null;
    const valeur = objet[champ];
    if (valeur === null) return aMoi === true ? null : [fan, 0, 0];
    const assigne = valeur && typeof valeur === 'object' && !Array.isArray(valeur) ? numero(valeur.id) : null;
    if (assigne === null) return null;
    if (aMoi === true) moi = assigne;
    return [fan, assigne, aMoi === true || (aMoi === null && assigne === quiSuisJe()) ? 1 : 0];
  }

  function retenir(m, lignes) {
    let carte = connu.get(m);
    if (!carte) { carte = new Map(); connu.set(m, carte); }
    for (const l of lignes) carte.set(l[0], l);
  }

  // La liste des conversations que la page vient de recevoir pour le modele affiche.
  function liste(brut, m) {
    if (!Array.isArray(brut) || m === null || m !== modele()) return;
    const lignes = [];
    for (let i = 0; i < brut.length && lignes.length < 12000; i++) {
      const item = brut[i];
      const l = item && typeof item === 'object'
        ? ligne(item.id, item, 'assignUser', typeof item.claimedByMe === 'boolean' ? item.claimedByMe : null) : null;
      if (l) lignes.push(l);
    }
    if (!lignes.length) return;
    retenir(m, lignes);
    dire([{ modele: m, lignes }], []);
  }

  function changement(m, l) {
    if (m === null || !l) return;
    retenir(m, [l]);
    dire([], [[m, l[0], l[1], l[2]]]);
  }

  // Ce que la page recoit : la liste des fans (GET .../chat/init, et la recherche) et la reponse a
  // « s'assigner » quand le chatteur clique lui-meme le bouton de MyPuls. On LIT la reponse ; on n'envoie
  // jamais cette demande.
  // Le chat d'un modele MYM vit sous /chat ; celui d'un compte OnlyFans, Telegram ou Uncove sous
  // /c/<cle du compte>/<plateforme>/chat (constate sur le vrai MyPuls le 18/12). Les deux se lisent.
  const RACINE = '^(?:[/]c[/][A-Za-z0-9_-]{1,64}(?:[/][A-Za-z0-9_-]{1,24})?)?[/]chat';
  const LISTE = new RegExp(RACINE + '[/](?:init|fans[/]search)$');
  const PRISE = new RegExp(RACINE + '[/]fan[/]([1-9][0-9]{0,14})[/]assign$');
  function route(brut, methode) {
    if (typeof brut !== 'string' && !(brut instanceof URL)) return null;
    const url = new URL(String(brut), location.href);
    if (url.origin !== location.origin) return null;
    const verbe = String(methode || 'GET').toUpperCase();
    if (verbe === 'GET' && LISTE.test(url.pathname)) return { genre: 'liste' };
    const prise = verbe === 'POST' ? PRISE.exec(url.pathname) : null;
    return prise ? { genre: 'prise', fan: Number(prise[1]) } : null;
  }

  function recu(chemin, m, corps) {
    if (chemin.genre === 'liste') { liste(corps, m); return; }
    if (corps && typeof corps === 'object' && typeof corps.claimedByMe === 'boolean' && m !== null && m === modele()) {
      changement(m, ligne(chemin.fan, corps, 'assignUser', corps.claimedByMe));
    }
  }

  function remplacer(cible, nom, piege) {
    const natif = cible[nom];
    if (typeof natif !== 'function') return false;
    cible[nom] = new Proxy(natif, piege);
    return true;
  }

  const suivis = new WeakMap();
  sur(() => remplacer(XMLHttpRequest.prototype, 'open', {
    apply(natif, soi, args) {
      const rendu = Reflect.apply(natif, soi, args);
      sur(() => { const chemin = route(args[1], args[0]); if (chemin) suivis.set(soi, chemin); else suivis.delete(soi); });
      return rendu;
    },
  }));
  sur(() => remplacer(XMLHttpRequest.prototype, 'send', {
    apply(natif, soi, args) {
      sur(() => {
        const chemin = suivis.get(soi);
        if (!chemin) return;
        const m = modele();
        soi.addEventListener('load', () => sur(() => {
          if (soi.status < 200 || soi.status >= 300) return;
          if (soi.responseType === 'json') recu(chemin, m, soi.response);
          else if ((soi.responseType === '' || soi.responseType === 'text') && soi.responseText.length <= LIMITE) recu(chemin, m, lire(soi.responseText));
        }), { once: true });
      });
      return Reflect.apply(natif, soi, args);
    },
  }));
  sur(() => remplacer(window, 'fetch', {
    apply(natif, soi, args) {
      const promesse = Reflect.apply(natif, soi, args);
      sur(() => {
        const requete = typeof Request === 'function' && args[0] instanceof Request ? args[0] : null;
        // On ne declenche aucun accesseur des options de la page : seule une valeur posee est lue.
        const pose = args[1] === null || args[1] === undefined ? undefined : Object.getOwnPropertyDescriptor(Object(args[1]), 'method');
        const verbe = pose && 'value' in pose ? pose.value : requete ? requete.method : 'GET';
        const chemin = route(requete ? requete.url : args[0], verbe);
        if (!chemin) return;
        const m = modele();
        promesse.then((reponse) => sur(() => {
          if (!reponse || !reponse.ok) return;
          reponse.clone().text().then((texte) => sur(() => { if (texte.length <= LIMITE) recu(chemin, m, lire(texte)); }), () => {});
        }), () => {});
      });
      return promesse;
    },
  }));

  // Le flux en direct de MyPuls. On ne regarde que les messages qui parlent d'assignation.
  // Rend le modele que ce flux sert (son sujet est « /chatv2/<modele> »), ou null si ce n'est pas un flux MyPuls.
  function fluxMyPuls(adresse) {
    if (typeof adresse !== 'string') return null;
    const url = new URL(adresse, location.href);
    if ((url.origin !== location.origin && url.origin !== 'https://live.mypuls.app') || url.pathname !== '/.well-known/mercure') return null;
    const sujets = url.searchParams.getAll('topic');
    const trouve = sujets.length === 1 ? /^[/]chatv2[/]([1-9][0-9]{0,14})$/.exec(sujets[0]) : null;
    return { modele: trouve ? Number(trouve[1]) : null };
  }
  // Un message qui passe : [modele, fan, sens (1 = il part du compte du modele, 0 = le fan ecrit), heure].
  // Son texte n'est ni lu ni garde. Pour le serveur, seul compte le moment ou une attente commence et celui ou
  // elle recoit une reponse : le meme fan, dans le meme sens, n'est redit qu'apres une minute.
  const dits = new Map();            // « modele:fan » -> [sens, quand on l'a dit]
  // La FORME d'un message, pour le bilan : le type de quatre champs, jamais leur valeur.
  function genreDe(v) {
    if (v === null) return 'nul';
    if (Array.isArray(v)) return 'liste';
    if (typeof v === 'string') return /^[0-9]+$/.test(v) ? 'chiffres' : /^[0-9]+[.][0-9]+$/.test(v) ? 'decimal' : 'texte';
    if (typeof v === 'number') return Number.isInteger(v) ? (v > 100000000000 ? 'ms' : 'entier') : 'decimal';
    return typeof v;
  }
  function parole(m, brut) {
    compter('vus');
    if (!brut || typeof brut !== 'object') { compter('rejet_forme'); return null; }
    compter('forme_fan-' + genreDe(brut.fan) + '_sens-' + genreDe(brut.isMine) + '_heure-' + genreDe(brut.date) + '_genre-' + genreDe(brut.senderKind));
    if (m === null) { compter('rejet_modele'); return null; }
    if (brut.aiFan) { compter('rejet_ia'); return null; }
    const sens = brut.isMine === true || brut.isMine === 1 ? 1 : brut.isMine === false || brut.isMine === 0 ? 0 : null;
    if (sens === null) { compter('rejet_sens'); return null; }
    const fan = numero(brut.fan);
    if (fan === null) { compter('rejet_fan'); return null; }
    // L'heure : des secondes ou des millisecondes, en nombre ou en chiffres, avec ou sans decimales.
    let quand = typeof brut.date === 'string' && /^[0-9]{10,13}([.][0-9]+)?$/.test(brut.date) ? Number(brut.date) : brut.date;
    if (typeof quand !== 'number' || !Number.isFinite(quand)) { compter('rejet_heure'); return null; }
    if (quand > 100000000000) quand = quand / 1000;          // en millisecondes
    quand = Math.floor(quand);
    const maintenant = Date.now();
    if (Math.abs(maintenant / 1000 - quand) > 900) { compter('rejet_ancien'); return null; }   // pas de l'instant : l'API s'en charge
    const cle = m + ':' + fan, avant = dits.get(cle);
    if (avant && avant[0] === sens && maintenant - avant[1] < 60000) { compter('redits'); return null; }
    if (dits.size > 5000) dits.clear();
    dits.set(cle, [sens, maintenant]);
    compter('retenus');
    return [m, fan, sens, quand];
  }
  // Le flux d'une source, retenu une fois pour toutes : la question se pose a chaque evenement.
  const fluxConnus = new WeakMap();
  function fluxDe(source) {
    if (!source || typeof source !== 'object') return null;
    let flux = fluxConnus.get(source);
    if (flux === undefined) { flux = fluxMyPuls(source.url); if (flux) fluxConnus.set(source, flux); }
    return flux || null;
  }
  const TYPE = /"type"[ ]*:[ ]*"([A-Za-z0-9_]{1,40})"/;
  function message(evenement, source) {
    const donnee = evenement && evenement.data;
    if (typeof donnee !== 'string' || donnee.length > LIMITE) return;
    const flux = fluxDe(source);
    if (!flux) return;
    // Quel genre d'evenement passe (son nom seulement) : si « new_message » n'y est jamais, MyPuls l'appelle autrement.
    const genre = TYPE.exec(donnee.length > 2000 ? donnee.slice(0, 2000) : donnee);
    compter('type_' + (genre ? genre[1] : 'inconnu'));
    const assignation = donnee.indexOf('assign_chat') !== -1;
    if (!assignation && donnee.indexOf('new_message') === -1 && donnee.indexOf('BATCH_MESSAGES') === -1) return;
    const charge = lire(donnee);
    if (!charge || typeof charge !== 'object') return;
    if (charge.type === 'assign_chat') {
      // Le modele : celui du sujet du flux, que le message peut confirmer. S'ils se contredisent, on ne retient rien.
      const dit = numero(charge.creator_id);
      const m = flux.modele === null ? dit : (dit === null || dit === flux.modele ? flux.modele : null);
      changement(m, ligne(charge.fan_id, charge, 'assigned_to', null));
      return;
    }
    // Un message, ou plusieurs d'un coup : seul le sujet du flux dit de quel modele il s'agit.
    const lot = charge.type === 'new_message' ? [charge]
      : charge.type === 'BATCH_MESSAGES' && Array.isArray(charge.messages) ? charge.messages.slice(0, 500) : null;
    if (!lot) return;
    const paroles = [];
    for (const brut of lot) { const p = parole(flux.modele, brut); if (p) paroles.push(p); }
    if (paroles.length) dire([], [], paroles);
  }
  let pose = null;
  function accrocherFlux() {
    const proto = window.EventSourcePolyfill && window.EventSourcePolyfill.prototype;
    if (!proto || typeof proto.dispatchEvent !== 'function') return;
    if (pose && pose.proto === proto && proto.dispatchEvent === pose.piege) return;
    const piege = new Proxy(proto.dispatchEvent, {
      apply(natif, soi, args) {
        sur(() => { if (args[0] && args[0].type === 'message') message(args[0], soi); });
        return Reflect.apply(natif, soi, args);
      },
    });
    proto.dispatchEvent = piege;
    pose = { proto, piege };
  }
  sur(() => remplacer(window, 'EventSource', {
    construct(Natif, args, cible) {
      const source = Reflect.construct(Natif, args, cible);
      sur(() => source.addEventListener('message', (evenement) => sur(() => message(evenement, source))));
      return source;
    },
  }));

  // Le modele affiche : dit quand il change, et redit de loin en loin tant que l'onglet est regarde.
  setInterval(() => sur(() => {
    accrocherFlux();
    const m = modele(), maintenant = Date.now();
    if (m !== null && !(m === dernierModele && (document.hidden || maintenant - ditA < 45000))) {
      dernierModele = m; ditA = maintenant;
      dire([], []);
    } else if (nbBilan && maintenant - bilanDit > 20000) dire([], []);      // le bilan seul, au plus trois fois par minute
  }), 1500);

  // L'assistant demande tout ce qui est connu (il se charge apres la page, ou vient d'etre connecte).
  window.addEventListener('message', (e) => sur(() => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.canal !== 'youl4b-assistant' || e.data.demande !== 'tout') return;
    const tout = [];
    connu.forEach((carte, m) => tout.push({ modele: m, lignes: Array.from(carte.values()) }));
    ditA = Date.now();
    dire(tout, []);
  }));
})();
