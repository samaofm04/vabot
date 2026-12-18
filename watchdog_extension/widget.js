// YouL4b Assistant — la bulle posee sur MyPuls pendant que le chatteur travaille.
// Elle DESSINE par-dessus la page, dans un arbre ferme. Elle relaie ce que le capteur (capteur.js) lit de la page :
// le modele affiche et les assignations, jamais un message. Elle ne touche a MyPuls que sur un clic du chatteur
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
        // L'extension a ete rechargee ou retiree : cette bulle est orpheline, elle s'efface.
        mort = true; hote.remove(); resoudre(null);
      }
    });
  }

  // --- Le capteur : il poste ce qu'il lit dans la page ; on le passe au service, par petits lots. ---
  const lot = { modele: null, instantanes: [], evenements: [] };
  let depart = null, toutDemande = false;
  const chatteur = () => etat.appaire && etat.role === 'chatter';
  function vider() {
    depart = null;
    const envoi = { t: 'capteur', modele: lot.modele, instantanes: lot.instantanes, evenements: lot.evenements };
    lot.instantanes = []; lot.evenements = [];
    if (mort || !chatteur()) return;
    demander(envoi).then((r) => { if (r) { etat = r; dessiner(); } });
  }
  window.addEventListener('message', (e) => {
    if (mort || e.source !== window || e.origin !== location.origin) return;
    const d = e.data;
    if (!d || d.canal !== 'youl4b-capteur' || !Array.isArray(d.instantanes) || !Array.isArray(d.evenements)) return;
    lot.modele = typeof d.modele === 'number' ? d.modele : null;
    for (const instantane of d.instantanes.slice(0, 6)) lot.instantanes.push(instantane);
    for (const evenement of d.evenements.slice(0, 400)) lot.evenements.push(evenement);
    if (!depart) depart = setTimeout(vider, 400);
  });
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
  function ouvrirFan(attente) {
    if (!attente) return;
    // Sur un autre modele que celui affiche : on ne clique rien, le meme fan peut exister des deux cotes.
    if (attente.here === false) { noter(attente.fan + ' est sur ' + attente.model + ' : passe sur ce modèle dans MyPuls, puis reclique.'); return; }
    const numero = Number(attente.fan_id);
    const ligne = Number.isSafeInteger(numero) && numero > 0 ? document.querySelector('#fansList li[data-fan-id="' + numero + '"]') : null;
    if (!ligne) { noter(attente.fan + ' n’est pas dans la liste affichée par MyPuls : cherche-le sur ' + attente.model + '.'); return; }
    noter(null);
    ligne.scrollIntoView({ block: 'center' });
    ligne.click();
    setTimeout(() => {
      if (!mort && ligne.isConnected && !ligne.classList.contains('active')) noter('Je n’ai pas pu ouvrir ' + attente.fan + ' : clique-le dans la liste de MyPuls.');
    }, 1200);
  }

  const actions = {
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
    // Un manager n'a pas de bulle : son outil est le tableau, ouvert depuis l'icone.
    hote.style.display = etat.role === 'manager' ? 'none' : '';
    const vue = etat.vue;
    const couleur = A.niveau(etat);
    bulle.className = 'bulle ' + couleur + (place.droite <= 0 ? ' collee' : '');
    bulle.replaceChildren();
    const point = document.createElement('span'); point.className = 'point';
    const texte = document.createElement('span');
    bulle.append(point, texte);
    if (!etat.appaire) texte.textContent = 'Assistant';
    else if (!vue || !vue.known) texte.textContent = '…';
    else if (!vue.shift) texte.textContent = vue.working_without_shift || vue.expected_now ? 'Activer' : 'Pause';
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
  tirable(bulle, () => true, () => ouvrir(true));
  // Par l'en-tete seulement, et jamais depuis un de ses boutons : le reste du panneau se clique et se fait defiler.
  tirable(cadre, (e) => { const cible = e.target; return Boolean(cible.closest && cible.closest('.ya-tete') && !cible.closest('button')); }, null);
  bulle.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ouvrir(true); } });
  window.addEventListener('resize', poser);

  async function actualiser() {
    if (mort || document.hidden) return;
    const reponse = await demander({ t: 'etat', frais: true });
    if (reponse) { etat = reponse; dessiner(); toutDemander(); }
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
    chrome.runtime.onMessage.addListener((message) => {
      if (mort || !message || message.t !== 'montrer') return;
      if (message.libres) memoire.libres = true;
      ouvrir(true);
      const attente = message.attente && etat.vue && etat.vue.waits ? etat.vue.waits.find((w) => w.id === message.attente) : null;
      if (attente) ouvrirFan(attente);
    });
  } catch (e) { /* orpheline */ }
  (document.body || document.documentElement).append(hote);
  dessiner();
  actualiser();
  setInterval(actualiser, 8000);
  setInterval(() => { if (!mort && !document.hidden) { if (cadre.hidden) dessiner(); else A.tic(panneau, etat); } }, 1000);
  document.addEventListener('visibilitychange', actualiser);
})();
