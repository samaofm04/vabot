// YouL4b Assistant — le capteur. Il tourne DANS la page MyPuls et y lit trois choses, rien d'autre :
//   1. le modele affiche ;
//   2. a qui chaque conversation est assignee, dans la liste que la page recoit elle-meme de MyPuls ;
//   3. les changements d'assignation que MyPuls pousse en direct a la page.
// Il ne retient que des numeros (modele, fan, membre assigne). Il ne lit aucun message, aucun nom, aucun
// cookie ; il n'envoie aucune requete a MyPuls et ne clique nulle part. L'API de MyPuls ne donne pas
// l'assignation : c'est la seule facon de savoir quelles conversations sont celles du chatteur.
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

  function dire(instantanes, evenements) {
    sur(() => poster({ canal: CANAL, modele: modele(), instantanes, evenements }, location.origin));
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
    return [fan, assigne, aMoi === true || (aMoi === null && assigne === moi) ? 1 : 0];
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

  // Ce que la page recoit : la liste (GET /chat/init) et la reponse a « s'assigner » quand le chatteur clique
  // lui-meme le bouton de MyPuls. On LIT la reponse ; on n'envoie jamais cette demande.
  function route(brut, methode) {
    if (typeof brut !== 'string' && !(brut instanceof URL)) return null;
    const url = new URL(String(brut), location.href);
    if (url.origin !== location.origin) return null;
    const verbe = String(methode || 'GET').toUpperCase();
    if (verbe === 'GET' && url.pathname === '/chat/init') return { genre: 'liste' };
    const prise = verbe === 'POST' ? /^[/]chat[/]fan[/]([1-9][0-9]{0,14})[/]assign$/.exec(url.pathname) : null;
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
  function fluxMyPuls(adresse) {
    if (typeof adresse !== 'string') return false;
    const url = new URL(adresse, location.href);
    return (url.origin === location.origin || url.origin === 'https://live.mypuls.app') && url.pathname === '/.well-known/mercure';
  }
  function message(evenement, source) {
    const donnee = evenement && evenement.data;
    if (typeof donnee !== 'string' || donnee.length > LIMITE || donnee.indexOf('assign_chat') === -1) return;
    if (!fluxMyPuls(source && source.url)) return;
    const charge = lire(donnee);
    if (charge && charge.type === 'assign_chat') changement(numero(charge.creator_id), ligne(charge.fan_id, charge, 'assigned_to', null));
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
    if (m === null || (m === dernierModele && (document.hidden || maintenant - ditA < 45000))) return;
    dernierModele = m; ditA = maintenant;
    dire([], []);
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
