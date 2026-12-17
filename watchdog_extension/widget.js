// YouL4b Assistant — la bulle posee sur MyPuls pendant que le chatteur travaille.
// Elle DESSINE par-dessus la page, dans un arbre ferme : elle ne lit rien de la page et n'y clique jamais.
(function () {
  if (window.top !== window || window.__assistantYoul4b) return;
  window.__assistantYoul4b = true;
  const A = globalThis.AssistantYoul4b;

  const hote = document.createElement('div');
  hote.setAttribute('aria-label', 'YouL4b Assistant');
  hote.style.cssText = 'all:initial;position:fixed;z-index:2147483600;right:0;top:38vh;';
  const ombre = hote.attachShadow({ mode: 'closed' });
  const style = document.createElement('style');
  style.textContent = A.STYLE + `
.bulle { all:unset; box-sizing:border-box; cursor:grab; display:flex; align-items:center; gap:8px; padding:8px 12px 8px 10px;
  border-radius:12px 0 0 12px; background:#0f0f0f; border:1px solid #2a2a2a; border-right:0; color:#eee;
  font:650 13px/1 Inter,"Segoe UI",system-ui,sans-serif; font-variant-numeric:tabular-nums; box-shadow:0 6px 22px rgba(0,0,0,.45);
  user-select:none; touch-action:none; }
.bulle:focus-visible { outline:2px solid #3b82f6; outline-offset:2px; }
.bulle .point { width:9px; height:9px; border-radius:50%; background:#888; flex:none; }
.bulle.vert .point { background:#4ade80; } .bulle.orange .point { background:#fbbf24; }
.bulle.rouge { border-color:rgba(248,113,113,.7); } .bulle.rouge .point { background:#f87171; animation:ya-pouls 1.4s ease-in-out infinite; }
.bulle .nb { background:#ef4444; color:#fff; border-radius:999px; padding:2px 6px; font-size:11px; }
.cadre { position:absolute; right:10px; top:0; border-radius:14px; overflow:hidden; border:1px solid #2a2a2a;
  box-shadow:0 18px 50px rgba(0,0,0,.6); }
.cadre[hidden] { display:none; }
.cadre .ya-tete { padding-right:40px; }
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

  const actions = {
    appairer: async (code) => { const r = await demander({ t: 'appairer', code }); if (r) { etat = r; dessiner(); } return r; },
    shift: async (action) => { const r = await demander({ t: 'shift', action }); if (r) { etat = r; dessiner(); } },
    ecarter: async (attente) => { const r = await demander({ t: 'ecarter', attente }); if (r) { etat = r; dessiner(); } },
    remettre: async () => { const r = await demander({ t: 'ecarter', remettre: true }); if (r) { etat = r; dessiner(); } },
    deconnecter: async () => { const r = await demander({ t: 'deconnecter' }); if (r) { etat = r; dessiner(); } },
    tableau: () => {},
  };

  function dessiner() {
    // Un manager n'a pas de bulle : son outil est le tableau, ouvert depuis l'icone.
    hote.style.display = etat.role === 'manager' ? 'none' : '';
    const vue = etat.vue;
    const couleur = A.niveau(etat);
    bulle.className = 'bulle ' + couleur;
    bulle.replaceChildren();
    const point = document.createElement('span'); point.className = 'point';
    const texte = document.createElement('span');
    bulle.append(point, texte);
    if (!etat.appaire) texte.textContent = 'Assistant';
    else if (!vue || !vue.known) texte.textContent = '…';
    else if (!vue.shift) texte.textContent = vue.working_without_shift || vue.expected_now ? 'Activer' : 'Pause';
    else if (!vue.waits.length) texte.textContent = '✓';
    else {
      texte.textContent = A.chrono(Math.max.apply(null, vue.waits.map((w) => A.attendu(w, etat))));
      const alertes = vue.alerts.filter((a) => a.active).length;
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
      // Le panneau ne doit pas sortir de l'ecran, ou que soit la bulle.
      const depasse = hote.getBoundingClientRect().top + cadre.offsetHeight - window.innerHeight + 12;
      cadre.style.top = depasse > 0 ? -depasse + 'px' : '0';
    }
    dessiner();
  }
  fermer.addEventListener('click', () => ouvrir(false));

  // La bulle se deplace le long du bord droit ; un simple clic ouvre le panneau.
  let depart = null;
  bulle.addEventListener('pointerdown', (e) => { depart = { y: e.clientY, haut: hote.getBoundingClientRect().top, bouge: false }; bulle.setPointerCapture(e.pointerId); });
  bulle.addEventListener('pointermove', (e) => {
    if (!depart) return;
    if (Math.abs(e.clientY - depart.y) > 4) depart.bouge = true;
    if (depart.bouge) hote.style.top = Math.max(8, Math.min(window.innerHeight - 48, depart.haut + e.clientY - depart.y)) + 'px';
  });
  bulle.addEventListener('pointerup', () => {
    if (!depart) return;
    const bouge = depart.bouge; depart = null;
    if (bouge) { try { chrome.storage.local.set({ bulle_haut: hote.getBoundingClientRect().top }); } catch (e) { /* orpheline */ } }
    else ouvrir(true);
  });
  bulle.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ouvrir(true); } });

  async function actualiser() {
    if (mort || document.hidden) return;
    const reponse = await demander({ t: 'etat', frais: true });
    if (reponse) { etat = reponse; dessiner(); }
  }

  try {
    chrome.storage.local.get('bulle_haut', (garde) => {
      if (garde && typeof garde.bulle_haut === 'number') hote.style.top = Math.max(8, Math.min(window.innerHeight - 48, garde.bulle_haut)) + 'px';
    });
  } catch (e) { /* stockage indisponible : position par defaut */ }
  (document.body || document.documentElement).append(hote);
  dessiner();
  actualiser();
  setInterval(actualiser, 8000);
  setInterval(() => { if (!mort && !document.hidden) { if (cadre.hidden) dessiner(); else A.tic(panneau, etat); } }, 1000);
  document.addEventListener('visibilitychange', actualiser);
})();
