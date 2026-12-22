// YouL4b Assistant — la bulle posee sur MyPuls pendant que le chatteur travaille.
// Elle DESSINE par-dessus la page, dans un arbre ferme. Elle relaie ce que le capteur (capteur.js) lit de la page :
// le modele affiche, les assignations et le passage des messages (quel fan, quel sens, quelle heure), jamais
// leur texte. Elle ne touche a MyPuls que sur un clic du chatteur
// dans le panneau, et seulement pour OUVRIR une conversation, comme s'il l'avait cliquee dans la liste des fans.
(function () {
  if (window.top !== window || window.__assistantYoul4b) return;
  window.__assistantYoul4b = true;
  const A = globalThis.AssistantYoul4b;

  const hote = document.createElement('div');
  hote.setAttribute('aria-label', 'YouL4b Assistant');
  hote.style.cssText = 'all:initial;position:fixed;z-index:2147483600;right:0;top:38vh;';
  // Ou le chatteur a pose son assistant : distance au bord droit et au haut de la fenetre, en pixels.
  const place = { droite: 0, haut: Math.round(window.innerHeight * 0.38) };
  const ombre = hote.attachShadow({ mode: 'closed' });
  const style = document.createElement('style');
  style.textContent = A.STYLE + `
.bulle { all:unset; box-sizing:border-box; cursor:grab; display:flex; align-items:center; gap:8px; padding:8px 12px 8px 10px;
  border-radius:12px; background:#0f0f0f; border:1px solid #2a2a2a; color:#eee;
  font:650 13px/1 Inter,"Segoe UI",system-ui,sans-serif; font-variant-numeric:tabular-nums; box-shadow:0 6px 22px rgba(0,0,0,.45);
  user-select:none; touch-action:none; }
/* Collee au bord droit, elle en epouse l'arete ; ailleurs, c'est une pastille libre. */
.bulle.collee { border-radius:12px 0 0 12px; border-right:0; }
.bulle.prise, .cadre.prise .ya-tete { cursor:grabbing; }
.bulle:focus-visible { outline:2px solid #3b82f6; outline-offset:2px; }
.bulle .point { width:9px; height:9px; border-radius:50%; background:#888; flex:none; }
.bulle.vert .point { background:#4ade80; } .bulle.orange .point { background:#fbbf24; }
.bulle.rouge { border-color:rgba(248,113,113,.7); } .bulle.rouge .point { background:#f87171; animation:ya-pouls 1.4s ease-in-out infinite; }
.bulle .plus { color:#9a9a9a; font-size:11px; }
.bulle .nb { background:#ef4444; color:#fff; border-radius:999px; padding:2px 6px; font-size:11px; }
.cadre { position:absolute; right:10px; top:0; border-radius:14px; overflow:hidden; border:1px solid #2a2a2a;
  box-shadow:0 18px 50px rgba(0,0,0,.6); }
.cadre[hidden] { display:none; }
.cadre .ya-tete { padding-right:40px; cursor:grab; user-select:none; touch-action:none; }
/* Le panneau ne depasse jamais la fenetre : c'est son contenu qui defile. */
.cadre .ya-corps { max-height:calc(100vh - 92px); overflow-y:auto; overscroll-behavior:contain;
  scrollbar-width:thin; scrollbar-color:#333 transparent; }
.fermer { all:unset; position:absolute; top:13px; right:10px; z-index:2; cursor:pointer; color:#888; width:22px; height:22px;
  display:grid; place-items:center; border-radius:6px; font:16px/1 system-ui,sans-serif; }
.fermer:hover { color:#eee; background:#1f1f1f; }
.fermer:focus-visible { outline:2px solid #3b82f6; outline-offset:2px; }
`;
  const bulle = document.createElement('button');
  bulle.className = 'bulle';
  const cadre = document.createElement('div');
  cadre.className = 'cadre';
  cadre.hidden = true;
  const fermer = document.createElement('button');
  fermer.className = 'fermer'; fermer.textContent = '×'; fermer.setAttribute('aria-label', 'Réduire');
  const panneau = document.createElement('div');
  cadre.append(fermer, panneau);
  ombre.append(style, bulle, cadre);

  // --- Les notifications, posees dans la page : trois petites bandes au plus, en bas a droite. ---
  // Le service decide ce qui y est ; ici on dessine, on deplie, on ferme. Voir « la pile » dans fond.js.
  const hotePile = document.createElement('div');
  hotePile.setAttribute('aria-label', 'Notifications de l’assistant');
  hotePile.style.cssText = 'all:initial;position:fixed;z-index:2147483601;right:16px;bottom:96px;display:none;';
  const ombrePile = hotePile.attachShadow({ mode: 'closed' });
  const stylePile = document.createElement('style');
  stylePile.textContent = `
.pile { box-sizing:border-box; width:320px; max-width:calc(100vw - 32px); display:flex; flex-direction:column; gap:6px; color:#eee;
  font:13px/1.4 Inter,-apple-system,"Segoe UI",system-ui,sans-serif; }
.pile * { box-sizing:border-box; }
.tete { display:flex; justify-content:flex-end; }
button { all:unset; box-sizing:border-box; cursor:pointer; }
button:focus-visible { outline:2px solid #3b82f6; outline-offset:2px; }
.tout { height:28px; line-height:26px; padding:0 12px; border-radius:999px; background:#0f0f0f; border:1px solid #2a2a2a; color:#ddd;
  font-size:12px; font-weight:600; box-shadow:0 4px 14px rgba(0,0,0,.4); }
.tout:hover { border-color:#3a3a3a; background:#1f1f1f; color:#fff; }
.bande { position:relative; border-radius:10px; background:#161616; border:1px solid #2a2a2a; border-left:3px solid #3b82f6;
  box-shadow:0 6px 20px rgba(0,0,0,.45); animation:entre .18s ease-out; }
.bande.urgent { border-left-color:#f87171; }
.ligne { display:block; width:100%; padding:8px 36px 8px 12px; }
.ligne b, .ligne span { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.ligne b { font-weight:650; }
.ligne span { color:#aaa; font-size:12px; }
.bande.ouverte .ligne b, .bande.ouverte .ligne span { white-space:normal; overflow-wrap:anywhere; }
.suite { display:none; align-items:center; justify-content:space-between; gap:8px; padding:0 12px 10px; color:#888; font-size:11.5px; }
.bande.ouverte .suite { display:flex; }
.ouvrir { padding:5px 12px; border-radius:6px; background:#3b82f6; color:#fff; font-size:12px; font-weight:600; }
.ouvrir:hover { background:#2563eb; }
.croix { position:absolute; top:7px; right:7px; width:24px; height:24px; border-radius:6px; display:grid; place-items:center;
  color:#888; font:16px/1 system-ui,sans-serif; }
.croix:hover { color:#eee; background:#262626; }
@keyframes entre { from { opacity:0; transform:translateY(8px); } }
@media (prefers-reduced-motion:reduce) { .bande { animation:none; } }
`;
  const zonePile = document.createElement('div');
  zonePile.className = 'pile'; zonePile.setAttribute('role', 'status');
  ombrePile.append(stylePile, zonePile);
  const DUREE_BANDE = 20000;
  let pile = [], marquePile = '', dessus = false;
  const depliees = new Set(), fins = new Map();       // cle d'une bande -> quand elle s'efface seule
  const cleBande = (n) => n.nom + '@' + n.quand;
  function recevoirPile(liste) {
    pile = Array.isArray(liste) ? liste.slice(-3) : [];
    const cles = new Set(pile.map(cleBande));
    for (const cle of Array.from(fins.keys())) if (!cles.has(cle)) { fins.delete(cle); depliees.delete(cle); }
    for (const n of pile) if (!n.urgent && !fins.has(cleBande(n))) fins.set(cleBande(n), Math.max(n.quand + DUREE_BANDE, Date.now() + 8000));
    dessinerPile();
  }
  function fermerBande(n) {
    recevoirPile(pile.filter((x) => x !== n));         // tout de suite, sans attendre le service
    demander({ t: 'pile_fermer', nom: n.nom });
  }
  function dessinerPile() {
    if (mort) pile = [];
    const marque = JSON.stringify(pile.map((n) => [cleBande(n), depliees.has(cleBande(n))]));
    if (marque !== marquePile) {
      marquePile = marque;
      const h = A.h;
      zonePile.replaceChildren();
      if (pile.length > 1) zonePile.append(h('div', { classe: 'tete' }, h('button', { classe: 'tout', type: 'button',
        texte: 'Tout fermer (' + pile.length + ')', surclick: () => { recevoirPile([]); demander({ t: 'pile_vider' }); } })));
      // La plus recente en haut.
      for (const n of pile.slice().reverse()) {
        const cle = cleBande(n), ouverte = depliees.has(cle);
        const ouvrable = /^(alerte-|relais-|subs$|nouveau$|relance$|pause$)/.test(n.nom);
        const bande = h('div', { classe: 'bande' + (n.urgent ? ' urgent' : '') + (ouverte ? ' ouverte' : '') },
          h('button', { classe: 'ligne', type: 'button', 'aria-expanded': String(ouverte), title: ouverte ? 'Replier' : 'Déplier',
            surclick: () => { if (!depliees.delete(cle)) depliees.add(cle); dessinerPile(); } }, h('b', { texte: n.titre }), h('span', { texte: n.texte })),
          h('button', { classe: 'croix', type: 'button', 'aria-label': 'Fermer', title: 'Fermer', texte: '×', surclick: () => fermerBande(n) }),
          h('div', { classe: 'suite' }, h('span', { texte: A.heure(n.quand / 1000) }), ouvrable ? h('button', { classe: 'ouvrir', type: 'button', texte: 'Ouvrir',
            surclick: () => { recevoirPile(pile.filter((x) => x !== n)); demander({ t: 'pile_ouvrir', nom: n.nom }); } }) : null));
        if (connues.has(cle)) bande.style.animation = 'none';
        connues.add(cle);
        zonePile.append(bande);
      }
      if (connues.size > 100) connues.clear();
    }
    hotePile.style.display = pile.length ? '' : 'none';
    if (pile.length) placerPile();
  }
  const connues = new Set();                           // deja montrees : elles ne rejouent pas leur entree
  // En bas a droite, au-dessus de la zone ou il ecrit ses messages (96 px), sauf si le panneau ou la bulle y est deja : alors juste a sa gauche.
  function placerPile() {
    const autre = (cadre.hidden ? bulle : cadre).getBoundingClientRect();
    const haut = window.innerHeight - 96 - hotePile.offsetHeight, gauche = window.innerWidth - 16 - hotePile.offsetWidth;
    const gene = autre.width && autre.bottom > haut - 8 && autre.right > gauche - 8 && autre.left - 12 - hotePile.offsetWidth >= 8;
    hotePile.style.right = (gene ? window.innerWidth - autre.left + 12 : 16) + 'px';
  }
  // Celles qui ne pressent pas s'effacent seules, sauf sous la souris, depliees, ou page cachee.
  function vieillirPile() {
    if (!pile.length || mort || document.hidden) return;
    for (const n of pile.slice()) {
      const cle = cleBande(n), fin = fins.get(cle);
      if (fin === undefined) continue;
      if (dessus || depliees.has(cle)) fins.set(cle, Math.max(fin, Date.now() + 5000));
      else if (Date.now() >= fin) fermerBande(n);
    }
    placerPile();
  }
  hotePile.addEventListener('mouseenter', () => { dessus = true; });
  hotePile.addEventListener('mouseleave', () => { dessus = false; });

  let etat = { appaire: false, role: null, nom: null, vue: null, recu: 0, erreur: null };
  const memoire = {};
  let mort = false;

  function demander(message) {
    return new Promise((resoudre) => {
      try {
        chrome.runtime.sendMessage(message, (reponse) => {
          if (chrome.runtime.lastError) { resoudre(null); return; }
          resoudre(reponse);
        });
      } catch (e) {
        // L'extension a ete rechargee ou mise a jour : cette bulle ne peut plus lui parler. Elle ne disparait
        // pas (le chatteur la croirait cassee) : elle dit de recharger la page, et un clic le fait.
        mort = true; cadre.hidden = true; bulle.style.visibility = ''; dessiner(); resoudre(null);
      }
    });
  }

  // --- Le capteur : il poste ce qu'il lit dans la page ; on le passe au service, par petits lots. ---
  const lot = { modele: null, instantanes: [], evenements: [], messages: [], diag: {} };
  let depart = null, toutDemande = false;
  const chatteur = () => etat.appaire && etat.role === 'chatter';
  function vider() {
    depart = null;
    const envoi = { t: 'capteur', modele: lot.modele, instantanes: lot.instantanes, evenements: lot.evenements, messages: lot.messages, diag: lot.diag,
      frappe: Math.floor(frappe / 1000) };
    frappeDite = Date.now();
    lot.instantanes = []; lot.evenements = []; lot.messages = []; lot.diag = {};
    if (mort || !chatteur()) return;
    demander(envoi).then((r) => { if (r) { etat = r; dessiner(); } });
  }
  window.addEventListener('message', (e) => {
    if (mort || e.source !== window || e.origin !== location.origin) return;
    const d = e.data;
    if (!d || d.canal !== 'youl4b-capteur' || !Array.isArray(d.instantanes) || !Array.isArray(d.evenements)) return;
    lot.modele = typeof d.modele === 'number' ? d.modele : null;
    if (lot.modele !== null) { modeleIci = lot.modele; retenirChemin(); }
    for (const instantane of d.instantanes.slice(0, 6)) lot.instantanes.push(instantane);
    for (const evenement of d.evenements.slice(0, 400)) lot.evenements.push(evenement);
    if (Array.isArray(d.messages)) for (const message of d.messages) lot.messages.push(message);
    // Le bilan du capteur (des nombres) : on additionne ce qui arrive entre deux envois.
    if (d.diag && typeof d.diag === 'object') {
      for (const cle of Object.keys(d.diag).slice(0, 60)) lot.diag[cle] = (lot.diag[cle] || 0) + (Number(d.diag[cle]) || 0);
    }
    // Une rafale (un envoi groupe du modele a tous ses fans) : on garde ce que les fans ecrivent, c'est ce qui presse.
    if (lot.messages.length > 300) lot.messages = lot.messages.filter((m) => m[2] === 0).slice(-300);
    // Une assignation part vite ; des messages seuls sont regroupes un peu plus longtemps, pour ne pas charger le serveur.
    if (!depart) depart = setTimeout(vider, d.instantanes.length || d.evenements.length ? 400 : 1200);
  });
  // --- « Il ecrit » : l'HEURE de sa derniere frappe dans un champ de MyPuls. Jamais la touche, jamais le texte.
  // Elle part avec ce que le capteur dit deja, au plus toutes les trente secondes tant qu'il ecrit ; la premiere
  // frappe apres un silence part dans la seconde, pour que l'alerte « tu n'ecris plus » se retire vite.
  let frappe = 0, frappeDite = 0, minuteurFrappe = null;
  function aTape(e) {
    if (mort) return;
    const cible = e.target;
    if (!cible || cible === hote || cible === hotePile || !(cible.isContentEditable || cible.tagName === 'TEXTAREA' || cible.tagName === 'INPUT')) return;
    frappe = Date.now();
    if (minuteurFrappe || depart || !chatteur()) return;
    minuteurFrappe = setTimeout(() => { minuteurFrappe = null; if (!depart) vider(); }, Math.max(1000, 30000 - (Date.now() - frappeDite)));
  }
  document.addEventListener('keydown', aTape, true);
  document.addEventListener('input', aTape, true);
  // Le capteur tourne des le debut de la page, l'assistant arrive apres : on lui redemande ce qu'il sait deja.
  function toutDemander() {
    if (!chatteur()) { toutDemande = false; return; }
    if (toutDemande) return;
    toutDemande = true;
    window.postMessage({ canal: 'youl4b-assistant', demande: 'tout' }, location.origin);
  }

  // --- Ouvrir une conversation dans MyPuls, sur un clic du chatteur dans le panneau. ---
  let minuteurNote = null;
  function noter(texte) {
    memoire.note = texte || null;
    clearTimeout(minuteurNote);
    if (texte) minuteurNote = setTimeout(() => { memoire.note = null; dessiner(); }, 10000);
    dessiner();
  }
  // Le modele que CETTE page affiche (dit par le capteur), et l'adresse du chat de chaque modele deja vu :
  // un compte OnlyFans, Telegram ou Uncove a la sienne (/c/<cle>/...). Les modeles MYM partagent /chat.
  let modeleIci = null, chemins = {}, aConfirmer = null;
  try { chrome.storage.local.get('chemins', (g) => { if (g && g.chemins && typeof g.chemins === 'object') chemins = g.chemins; }); } catch (e) { /* orpheline */ }
  function retenirChemin() {
    const chemin = location.pathname;
    if (modeleIci === null || !/^[/]c[/][^/]+[/]/.test(chemin) || chemins[modeleIci] === chemin) return;
    chemins[modeleIci] = chemin;
    try { chrome.storage.local.set({ chemins }); } catch (e) { /* orpheline */ }
  }
  // L'adresse du chat d'un modele : seulement si on l'a vue, et qu'aucun autre modele ne la partage.
  function cheminDe(modele) {
    const chemin = chemins[modele];
    if (!chemin || chemin === location.pathname) return null;
    return Object.keys(chemins).some((m) => m !== String(modele) && chemins[m] === chemin) ? null : chemin;
  }
  function ouvrirFan(attente) {
    if (!attente || mort) return;
    const numero = Number(attente.fan_id);
    if (!Number.isSafeInteger(numero) || numero <= 0) { noter('Je n’ai pas le numéro de ' + attente.fan + ' : cherche-le dans MyPuls.'); return; }
    const ailleurs = modeleIci !== null ? attente.creator_id !== modeleIci : attente.here === false;
    if (ailleurs) {
      // Un autre modele que celui affiche : on n'y va que si le chatteur le confirme d'un second clic, et
      // seulement quand on connait l'adresse de ce modele. Le meme numero de fan peut exister des deux cotes.
      const chemin = cheminDe(attente.creator_id);
      if (!chemin) { aConfirmer = null; noter(attente.fan + ' est sur ' + attente.model + ' : passe sur ce modèle dans MyPuls, puis reclique.'); return; }
      if (aConfirmer !== attente.id) { aConfirmer = attente.id; noter(attente.fan + ' est sur ' + attente.model + '. Reclique pour passer sur ' + attente.model + ' et ouvrir sa conversation.'); return; }
      location.assign(chemin + '#' + numero);
      return;
    }
    aConfirmer = null;
    noter(null);
    const ligne = document.querySelector('#fansList li[data-fan-id="' + numero + '"]');
    if (ligne) ligne.scrollIntoView({ block: 'center' });
    // MyPuls ouvre une conversation quand l'adresse nomme le fan (« #numero ») : c'est ce que fait un clic dans
    // sa liste, et cela marche aussi pour un fan qui n'est pas dans la partie de la liste deja affichee.
    if (location.hash !== '#' + numero) location.hash = '#' + numero;
    else if (ligne) ligne.click();
  }

  // Un fan qui vient d'ecrire pour la premiere fois : le serveur n'a pas encore son nom, la liste de MyPuls si.
  // On le lit ici pour l'afficher ; il ne quitte pas la page.
  function nommer() {
    const vue = etat.vue;
    if (!vue || !Array.isArray(vue.waits)) return;
    for (const attente of vue.waits) {
      if (!attente.unnamed || attente.creator_id !== modeleIci) continue;
      const ligne = document.querySelector('#fansList li[data-fan-id="' + Number(attente.fan_id) + '"]');
      const nom = ligne && ligne.getAttribute('data-fan-username');
      if (nom) { attente.fan = nom.slice(0, 60); attente.unnamed = false; }
    }
  }

  const actions = {
    essai: () => { demander({ t: 'essai_notif' }); },
    volume: async (volume) => { const r = await demander({ t: 'volume_son', volume }); if (r) { etat = r; dessiner(); } },
    appairer: async (code) => { const r = await demander({ t: 'appairer', code }); if (r) { etat = r; dessiner(); toutDemander(); } return r; },
    ouvrir: (attente) => ouvrirFan(attente),
    shift: async (action) => { const r = await demander({ t: 'shift', action }); if (r) { etat = r; dessiner(); } },
    ecarter: async (attente) => { const r = await demander({ t: 'ecarter', attente }); if (r) { etat = r; dessiner(); } },
    prendre: async (attente) => { const r = await demander({ t: 'prendre', attente }); if (r) { etat = r; dessiner(); } },
    remettre: async () => { const r = await demander({ t: 'ecarter', remettre: true }); if (r) { etat = r; dessiner(); } },
    deconnecter: async () => { const r = await demander({ t: 'deconnecter' }); if (r) { etat = r; dessiner(); } },
    tableau: () => {},
  };

  function dessiner() {
    if (mort) {
      dessinerPile();
      bulle.className = 'bulle orange' + (place.droite <= 0 ? ' collee' : '');
      bulle.replaceChildren();
      const point = document.createElement('span'); point.className = 'point';
      const texte = document.createElement('span'); texte.textContent = 'Recharger la page';
      bulle.append(point, texte);
      bulle.title = 'L’assistant a été mis à jour : clique pour recharger la page MyPuls.';
      return;
    }
    // Un manager n'a pas de bulle : son outil est le tableau, ouvert depuis l'icone.
    hote.style.display = etat.role === 'manager' ? 'none' : '';
    try { nommer(); } catch (e) { /* la liste de MyPuls a change : on garde « Nouveau fan » */ }
    const vue = etat.vue;
    const couleur = A.niveau(etat);
    bulle.className = 'bulle ' + couleur + (place.droite <= 0 ? ' collee' : '');
    bulle.replaceChildren();
    const point = document.createElement('span'); point.className = 'point';
    const texte = document.createElement('span');
    bulle.append(point, texte);
    if (!etat.appaire) texte.textContent = 'Assistant';
    else if (!vue || !vue.known) texte.textContent = '…';
    else if (!vue.shift) texte.textContent = vue.working_without_shift || vue.expected_now ? 'Activer' : 'Hors shift';
    else if (A.arrete(vue)) texte.textContent = 'Relevé arrêté';
    else {
      // Le chrono de la bulle est celui de SES conversations. Les subs non pris s'y lisent en petit (« +3 »),
      // les attentes de plus de 24 heures pas du tout.
      const miennes = vue.waits.filter((w) => A.famille(w) === 'mine');
      const libres = vue.waits.filter((w) => A.famille(w) === 'free').length;
      texte.textContent = miennes.length ? A.chrono(Math.max.apply(null, miennes.map((w) => A.attendu(w, etat)))) : '✓';
      if (libres) { const plus = document.createElement('span'); plus.className = 'plus'; plus.textContent = '+' + libres; plus.title = libres + ' sub(s) non pris'; bulle.append(plus); }
      const alertes = vue.alerts.filter((a) => a.active && a.kind !== 'free').length;
      if (alertes) { const nb = document.createElement('span'); nb.className = 'nb'; nb.textContent = String(alertes); bulle.append(nb); }
    }
    bulle.setAttribute('aria-expanded', String(!cadre.hidden));
    if (!cadre.hidden) A.rendre(panneau, etat, actions, memoire);
  }

  function ouvrir(oui) {
    cadre.hidden = !oui;
    bulle.style.visibility = oui ? 'hidden' : '';
    if (oui) {
      delete panneau.dataset.marque;
      A.rendre(panneau, etat, actions, memoire);
      cadrer();
    }
    dessiner();
  }
  fermer.addEventListener('click', () => ouvrir(false));

  // L'assistant se pose ou le chatteur le veut : on le tire par la bulle, ou par l'en-tete du panneau ouvert.
  function poser() {
    place.droite = Math.max(0, Math.min(window.innerWidth - 60, place.droite));
    place.haut = Math.max(8, Math.min(window.innerHeight - 48, place.haut));
    hote.style.right = place.droite + 'px';
    hote.style.top = place.haut + 'px';
    bulle.classList.toggle('collee', place.droite <= 0);
    if (!cadre.hidden) cadrer();
  }
  // Le panneau ouvert ne sort jamais de la fenetre, ou que soit pose l'assistant.
  function cadrer() {
    const bas = place.haut + cadre.offsetHeight - window.innerHeight + 12;
    cadre.style.top = bas > 0 ? -Math.min(bas, place.haut - 8) + 'px' : '0';
    const gauche = window.innerWidth - place.droite - 10 - cadre.offsetWidth;
    cadre.style.right = (gauche < 8 ? 10 + gauche - 8 : 10) + 'px';
  }
  function garder() {
    try { chrome.storage.local.set({ bulle_place: { droite: place.droite, haut: place.haut } }); } catch (e) { /* orpheline */ }
  }
  function tirable(poignee, accepte, clic) {
    let depart = null;
    poignee.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || !accepte(e)) return;
      depart = { x: e.clientX, y: e.clientY, droite: place.droite, haut: place.haut, bouge: false };
      poignee.setPointerCapture(e.pointerId);
    });
    poignee.addEventListener('pointermove', (e) => {
      if (!depart) return;
      if (Math.abs(e.clientX - depart.x) + Math.abs(e.clientY - depart.y) > 5) { depart.bouge = true; poignee.classList.add('prise'); }
      if (!depart.bouge) return;
      place.droite = depart.droite - (e.clientX - depart.x);
      place.haut = depart.haut + (e.clientY - depart.y);
      poser();
    });
    const lacher = () => {
      if (!depart) return;
      const bouge = depart.bouge; depart = null;
      poignee.classList.remove('prise');
      if (bouge) garder(); else if (clic) clic();
    };
    poignee.addEventListener('pointerup', lacher);
    poignee.addEventListener('pointercancel', lacher);
  }
  tirable(bulle, () => true, () => { if (mort) location.reload(); else ouvrir(true); });
  // Par l'en-tete seulement, et jamais depuis un de ses boutons : le reste du panneau se clique et se fait defiler.
  tirable(cadre, (e) => { const cible = e.target; return Boolean(cible.closest && cible.closest('.ya-tete') && !cible.closest('button')); }, null);
  bulle.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (mort) location.reload(); else ouvrir(true); } });
  window.addEventListener('resize', poser);

  async function actualiser() {
    if (mort || document.hidden) return;
    const reponse = await demander({ t: 'etat', frais: true });
    if (reponse) { etat = reponse; recevoirPile(reponse.pile); dessiner(); toutDemander(); }
  }

  try {
    // « bulle_haut » : la position d'avant la 1.4.0, quand la bulle ne quittait pas le bord droit.
    chrome.storage.local.get(['bulle_place', 'bulle_haut'], (garde) => {
      if (garde && garde.bulle_place && typeof garde.bulle_place.haut === 'number') {
        place.droite = Number(garde.bulle_place.droite) || 0; place.haut = garde.bulle_place.haut;
      } else if (garde && typeof garde.bulle_haut === 'number') place.haut = garde.bulle_haut;
      poser();
    });
  } catch (e) { /* stockage indisponible : position par defaut */ }
  // Un clic sur une notification : le service amene cet onglet devant et dit quoi montrer.
  try {
    chrome.runtime.onMessage.addListener((message, _expediteur, repondre) => {
      if (mort || !message) return;
      // « L'a-t-il devant lui ? » : page visible ET fenetre active. Sinon la notification passe par Windows.
      if (message.t === 'devant') { repondre({ devant: !document.hidden && document.hasFocus() }); return; }
      if (message.t === 'pile') { recevoirPile(message.pile); repondre({ ok: true }); return; }
      if (message.t !== 'montrer') return;
      if (message.libres) memoire.libres = true;
      ouvrir(true);
      const attente = message.attente && etat.vue && etat.vue.waits ? etat.vue.waits.find((w) => w.id === message.attente) : null;
      if (attente) ouvrirFan(attente);
    });
  } catch (e) { /* orpheline */ }
  (document.body || document.documentElement).append(hote, hotePile);
  dessiner();
  actualiser();
  setInterval(actualiser, 8000);
  setInterval(() => {
    // Si MyPuls refait sa page, la bulle y est reposee.
    if (!hote.isConnected || !hotePile.isConnected) (document.body || document.documentElement).append(hote, hotePile);
    vieillirPile();
    if (!mort && !document.hidden) { if (cadre.hidden) dessiner(); else A.tic(panneau, etat); }
  }, 1000);
  document.addEventListener('visibilitychange', actualiser);
})();
