// YouL4b Assistant — le panneau du chatteur, partage par la bulle posee sur MyPuls et par la fenetre de l'icone.
// Tout le texte passe par textContent : rien de ce que le serveur envoie n'est interprete comme du HTML.
(function () {
  // La DA YouLab : fonds presque noirs, cartes un cran plus claires, un seul accent bleu, et les
  // couleurs de SENS (vert / orange / rouge) reservees au temps d'attente.
  const STYLE = `
:host, .ya { all: initial; }
.ya { --fond:#0f0f0f; --carte:#1a1a1a; --carte2:#1f1f1f; --trait:#2a2a2a; --trait2:#3a3a3a; --texte:#eee; --texte2:#aaa;
  --doux:#888; --bleu:#3b82f6; --bleu-clair:#60a5fa; --vert:#4ade80; --orange:#fbbf24; --rouge:#f87171;
  display:block; box-sizing:border-box; width:340px; max-width:100%; color:var(--texte); background:var(--fond);
  font:13px/1.45 Inter,-apple-system,"Segoe UI",Roboto,system-ui,sans-serif; letter-spacing:-.01em; -webkit-font-smoothing:antialiased; }
.ya *, .ya *::before, .ya *::after { box-sizing:border-box; }
.ya-tete { display:flex; align-items:center; gap:10px; padding:12px 14px; background:#0a0a0a; border-bottom:1px solid var(--trait); }
.ya-logo { width:28px; height:28px; border-radius:8px; flex:none; display:grid; place-items:center;
  background:linear-gradient(135deg,rgba(59,130,246,.22),rgba(168,85,247,.16)); box-shadow:0 0 0 1px rgba(59,130,246,.25) inset; }
.ya-logo i { width:9px; height:9px; border-radius:50%; background:var(--doux); }
.ya-logo.vert i { background:var(--vert); box-shadow:0 0 0 3px rgba(74,222,128,.16); }
.ya-logo.orange i { background:var(--orange); box-shadow:0 0 0 3px rgba(251,191,36,.16); }
.ya-logo.rouge i { background:var(--rouge); box-shadow:0 0 0 3px rgba(248,113,113,.2); animation:ya-pouls 1.4s ease-in-out infinite; }
@keyframes ya-pouls { 50% { box-shadow:0 0 0 7px rgba(248,113,113,0); } }
.ya-titre { flex:1; min-width:0; }
.ya-titre b { display:block; font-weight:650; font-size:13.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-titre span { color:var(--doux); font-size:11.5px; }
.ya-corps { padding:12px 14px 14px; display:flex; flex-direction:column; gap:12px; }
.ya-puce { font-size:11px; font-weight:650; padding:3px 9px; border-radius:999px; white-space:nowrap;
  background:rgba(136,136,136,.14); color:var(--texte2); }
.ya-puce.bon { background:rgba(74,222,128,.13); color:var(--vert); }
.ya-puce.moyen { background:rgba(251,191,36,.13); color:var(--orange); }
.ya-puce.mauvais { background:rgba(248,113,113,.14); color:var(--rouge); }
/* Le rapport : un cadre replie en haut a droite, qui se deplie d'un clic. */
.ya-rapport-bouton { all:unset; box-sizing:border-box; cursor:pointer; display:flex; align-items:center; gap:6px; flex:none;
  padding:4px 6px 4px 4px; border-radius:999px; border:1px solid var(--trait); }
.ya-rapport-bouton:hover { border-color:var(--trait2); }
.ya-rapport-bouton:focus-visible, .ya-bouton:focus-visible, .ya-ecarter:focus-visible, .ya-lien:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-rapport-bouton svg { width:12px; height:12px; color:var(--doux); transition:transform .18s ease; }
.ya-rapport-bouton[aria-expanded="true"] svg { transform:rotate(180deg); }
.ya-rapport { display:flex; flex-direction:column; gap:10px; padding:12px; border-radius:12px; background:var(--carte);
  border:1px solid var(--trait); box-shadow:0 1px 0 rgba(255,255,255,.03) inset; }
.ya-rapport[hidden] { display:none; }
.ya-rapport h4 { all:unset; display:block; color:var(--doux); font-size:10px; font-weight:700; letter-spacing:1.2px; text-transform:uppercase; }
.ya-ligne { display:flex; justify-content:space-between; gap:10px; color:var(--texte2); font-size:12px; }
.ya-ligne b { color:var(--texte); font-weight:600; font-variant-numeric:tabular-nums; }
.ya-bouton { all:unset; box-sizing:border-box; display:block; width:100%; text-align:center; cursor:pointer;
  padding:10px 12px; border-radius:8px; font:600 13px/1.2 inherit; color:#fff; background:var(--bleu); }
.ya-bouton:hover { background:#2563eb; }
.ya-bouton.discret { background:transparent; color:var(--texte2); border:1px solid var(--trait); font-weight:500; padding:8px 12px; }
.ya-bouton.discret:hover { color:var(--texte); border-color:var(--trait2); background:transparent; }
.ya-bouton[disabled] { opacity:.55; cursor:default; }
.ya-texte { color:var(--texte2); margin:0; }
.ya-avis { margin:0; padding:9px 11px; border-radius:8px; background:rgba(251,191,36,.1); color:#fcd980; border:1px solid rgba(251,191,36,.26); }
.ya-avis.rouge { background:rgba(248,113,113,.1); color:#fca5a5; border-color:rgba(248,113,113,.3); }
.ya-champ { all:unset; box-sizing:border-box; width:100%; padding:10px 12px; border-radius:8px; background:var(--carte);
  border:1px solid var(--trait); color:var(--texte); font:600 16px/1.2 ui-monospace,Consolas,monospace; letter-spacing:.14em;
  text-transform:uppercase; text-align:center; }
.ya-champ:focus { border-color:var(--bleu); box-shadow:0 0 0 3px rgba(59,130,246,.2); }
.ya-champ::placeholder { color:#666; letter-spacing:.08em; }
.ya-chiffres { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
.ya-chiffre { background:var(--carte2); border:1px solid var(--trait); border-radius:10px; padding:8px 10px; }
.ya-chiffre b { display:block; font:700 17px/1.15 inherit; color:var(--bleu); font-variant-numeric:tabular-nums; }
.ya-chiffre span { color:var(--doux); font-size:10.5px; text-transform:uppercase; letter-spacing:.4px; }
.ya-chiffre.alerte b { color:var(--rouge); }
.ya-chiffre.calme b { color:var(--texte); }
.ya-rubrique { display:flex; align-items:center; justify-content:space-between; gap:8px; color:var(--doux); font-size:10px;
  text-transform:uppercase; letter-spacing:1.2px; font-weight:700; margin-bottom:-4px; }
.ya-rubrique em { font-style:normal; display:inline-block; min-width:18px; text-align:center; margin-left:6px; padding:1px 6px;
  border-radius:999px; background:var(--carte2); color:var(--texte2); letter-spacing:0; }
.ya-rubrique em.vif { background:rgba(248,113,113,.16); color:var(--rouge); }
.ya-rubrique small { font-size:10px; letter-spacing:.3px; text-transform:none; font-weight:500; }
.ya-liste { display:flex; flex-direction:column; gap:6px; max-height:176px; overflow:auto; scrollbar-width:thin; scrollbar-color:#333 transparent; }
.ya-alerte { padding:9px 11px; border-radius:8px; background:rgba(251,191,36,.08); border:1px solid rgba(251,191,36,.28);
  border-left-width:3px; color:#fde6a8; }
.ya-alerte.passee { background:transparent; border-color:var(--trait); color:var(--doux); }
.ya-alerte small { display:block; margin-top:3px; color:var(--doux); font-size:11px; }
.ya-attente { position:relative; overflow:hidden; display:flex; align-items:center; gap:8px; padding:8px 6px 8px 11px;
  border-radius:8px; background:var(--carte); border:1px solid var(--trait); flex:none; }
.ya-attente .qui { flex:1; min-width:0; }
.ya-attente .qui b { display:block; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-attente .qui span { display:block; color:var(--doux); font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-attente time { font:650 14px/1 ui-monospace,Consolas,monospace; font-variant-numeric:tabular-nums; color:var(--vert); }
.ya-attente i { position:absolute; left:0; bottom:0; height:2px; width:0; background:var(--vert); transition:width 1s linear; }
.ya-attente.proche time { color:var(--orange); } .ya-attente.proche i { background:var(--orange); }
.ya-attente.depasse time { color:var(--rouge); } .ya-attente.depasse i { background:var(--rouge); }
.ya-attente.depasse { border-color:rgba(248,113,113,.4); background:rgba(248,113,113,.05); }
.ya-ecarter { all:unset; box-sizing:border-box; cursor:pointer; flex:none; width:24px; height:24px; border-radius:6px; display:grid;
  place-items:center; color:#666; font:15px/1 system-ui,sans-serif; }
.ya-ecarter:hover { color:var(--texte); background:var(--carte2); }
.ya-calme { color:var(--doux); padding:9px 11px; border:1px dashed var(--trait); border-radius:8px; font-size:12px; }
.ya-calme b { color:var(--vert); font-weight:600; margin-right:6px; }
.ya-legende { display:flex; gap:12px; color:var(--doux); font-size:10.5px; }
.ya-legende span { display:flex; align-items:center; gap:5px; }
.ya-legende span::before { content:""; width:7px; height:7px; border-radius:50%; background:var(--vert); }
.ya-legende span.o::before { background:var(--orange); } .ya-legende span.r::before { background:var(--rouge); }
.ya-pied { display:flex; gap:8px; align-items:center; justify-content:space-between; color:var(--doux); font-size:11px; }
.ya-lien { all:unset; cursor:pointer; color:var(--bleu-clair); font-size:11px; }
.ya-lien:hover { text-decoration:underline; text-underline-offset:2px; }
.ya-lien.gris { color:var(--doux); text-decoration:underline; text-underline-offset:2px; }
.ya-lien.gris:hover { color:var(--texte); }
@media (prefers-reduced-motion:reduce) { .ya-logo.rouge i { animation:none; } .ya-attente i, .ya-rapport-bouton svg { transition:none; } }
`;

  function h(balise, attributs) {
    const element = document.createElement(balise);
    for (const [nom, valeur] of Object.entries(attributs || {})) {
      if (valeur === null || valeur === undefined || valeur === false) continue;
      if (nom === 'classe') element.className = valeur;
      else if (nom === 'texte') element.textContent = valeur;
      else if (nom.startsWith('sur')) element.addEventListener(nom.slice(3), valeur);
      else element.setAttribute(nom, valeur === true ? '' : valeur);
    }
    for (let i = 2; i < arguments.length; i++) {
      const enfant = arguments[i];
      if (enfant === null || enfant === undefined || enfant === false) continue;
      element.append(enfant);
    }
    return element;
  }

  function chevron() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 12 12'); svg.setAttribute('aria-hidden', 'true');
    const trait = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    trait.setAttribute('d', 'M2.5 4.5 6 8l3.5-3.5'); trait.setAttribute('fill', 'none'); trait.setAttribute('stroke', 'currentColor');
    trait.setAttribute('stroke-width', '1.6'); trait.setAttribute('stroke-linecap', 'round'); trait.setAttribute('stroke-linejoin', 'round');
    svg.append(trait);
    return svg;
  }

  function minutes(secondes) {
    if (secondes === null || secondes === undefined) return '—';
    const m = Math.floor(Math.max(0, secondes) / 60);
    return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0');
  }

  function chrono(secondes) {
    const s = Math.max(0, Math.floor(secondes));
    const m = Math.floor(s / 60);
    return (m < 60 ? m : Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0')) + ':' + String(s % 60).padStart(2, '0');
  }

  function heure(epoque) {
    return new Date(epoque * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  }

  const VERDICTS = { bon: 'Bon rythme', moyen: 'À surveiller', mauvais: 'Trop lent', neutre: 'Rapport' };
  const ERREURS = {
    hors_ligne: 'Connexion au serveur impossible pour le moment. Tes temps continuent d’être suivis.',
    serveur: 'Le serveur de l’agence ne répond pas correctement. Nouvel essai dans quelques secondes.',
    acces_retire: 'Ton accès a été retiré. Demande un nouveau code à ton manager.',
  };
  const REFUS = {
    code_refuse: 'Code refusé : il est faux, déjà utilisé ou expiré.',
    trop_d_essais: 'Trop d’essais. Réessaie dans un quart d’heure.',
    hors_ligne: 'Connexion au serveur impossible. Vérifie ta connexion puis réessaie.',
  };

  // Les deux familles ne se melangent jamais : ce qu'il tient, et ce que personne n'a pris.
  const famille = (attente) => attente.group || (attente.mine ? 'mine' : 'free');

  // Couleur d'ensemble : ce que la bulle et l'icone du panneau montrent d'un coup d'oeil.
  function niveau(etat) {
    const vue = etat.vue;
    if (!etat.appaire || etat.role !== 'chatter' || !vue || !vue.known) return 'gris';
    if (!vue.shift) return vue.working_without_shift || vue.expected_now ? 'orange' : 'gris';
    if (vue.alerts.some((a) => a.active)) return 'rouge';
    const seuil = vue.threshold;
    if (vue.waits.some((w) => attendu(w, etat) >= seuil * 0.7)) return 'orange';
    return 'vert';
  }

  // Le serveur donne une attente en secondes a l'instant de sa reponse : on la fait courir localement.
  function attendu(attente, etat) {
    return attente.waited + (Date.now() - (etat.recu || Date.now())) / 1000;
  }

  function signature(etat, memoire) {
    const vue = etat.vue;
    const chiffres = (s) => s && [s.answers, Math.round((s.average || 0) / 60), s.exceeded, s.exceeded_free, s.dismissed, s.verdict, s.alerts];
    return JSON.stringify([etat.appaire, etat.role, etat.nom, etat.erreur, memoire.refus || null, Boolean(memoire.rapport), vue && [
      vue.known, vue.shift && vue.shift.started_at, vue.working_without_shift, vue.expected_now, vue.planned, vue.rest_today,
      vue.dismissed, vue.waits.map((w) => [w.id, famille(w), w.alert, w.alone]), vue.alerts.map((a) => [a.id, a.active, a.text]),
      chiffres(vue.stats), chiffres(vue.shift_stats),
    ]]);
  }

  function ligneAttente(attente, etat, actions) {
    const precision = famille(attente) === 'mine' ? '' : attente.alone ? ' · tu es seul dessus' : ' · personne ne l’a pris';
    return h('div', { classe: 'ya-attente', 'data-attente': String(attente.waited) },
      h('div', { classe: 'qui' }, h('b', { texte: attente.fan }), h('span', { texte: attente.model + precision })),
      h('time', { texte: chrono(attendu(attente, etat)) }),
      h('button', { classe: 'ya-ecarter', type: 'button', title: 'Je n’ai pas à répondre : retirer de ma liste',
        'aria-label': 'Retirer ' + attente.fan + ' de ma liste', texte: '×',
        surclick: (e) => { e.currentTarget.disabled = true; actions.ecarter(attente.id); } }),
      h('i'));
  }

  function rubrique(corps, titre, attentes, vide, etat, actions, droite) {
    const hors = attentes.filter((a) => a.over || a.alert).length;
    corps.append(h('div', { classe: 'ya-rubrique' },
      h('span', null, titre, h('em', { classe: hors ? 'vif' : null, texte: String(attentes.length) })),
      droite ? h('small', { texte: droite }) : null));
    if (!attentes.length) { corps.append(h('div', { classe: 'ya-calme' }, h('b', { texte: '✓' }), vide)); return; }
    const liste = h('div', { classe: 'ya-liste' });
    for (const attente of attentes) liste.append(ligneAttente(attente, etat, actions));
    corps.append(liste);
  }

  function rapport(vue) {
    const stats = vue.stats || {}, shift = vue.shift_stats || {}, recues = shift.alerts || {};
    const passees = vue.alerts.filter((a) => !a.active).slice(0, 3);
    const cadre = h('div', { classe: 'ya-rapport' },
      h('h4', { texte: 'Tes 30 dernières minutes' }),
      h('div', { classe: 'ya-chiffres' },
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: String(stats.answers || 0) }), h('span', { texte: 'réponses' })),
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: minutes(stats.average) }), h('span', { texte: 'moyenne' })),
        h('div', { classe: 'ya-chiffre ' + (stats.exceeded ? 'alerte' : 'calme') }, h('b', { texte: String(stats.exceeded || 0) }), h('span', { texte: 'hors limite' }))),
      h('h4', { texte: 'Depuis le début du shift · ' + heure(vue.shift.started_at) }),
      h('div', { classe: 'ya-ligne' }, h('span', { texte: 'Réponses' }), h('b', { texte: String(shift.answers || 0) })),
      h('div', { classe: 'ya-ligne' }, h('span', { texte: 'Temps de réponse moyen' }), h('b', { texte: minutes(shift.average) })),
      h('div', { classe: 'ya-ligne' }, h('span', { texte: 'Hors limite' }),
        h('b', { texte: String(shift.exceeded || 0) + (shift.exceeded_free ? ' · dont ' + shift.exceeded_free + ' sub(s) non pris' : '') })),
      h('div', { classe: 'ya-ligne' }, h('span', { texte: 'Alertes reçues' }),
        h('b', { texte: (recues.wait || 0) + ' conv. · ' + (recues.free || 0) + ' non pris · ' + ((recues.trend || 0) + (recues.idle || 0)) + ' rythme' })),
      shift.dismissed ? h('div', { classe: 'ya-ligne' }, h('span', { texte: 'Conversations écartées' }), h('b', { texte: String(shift.dismissed) })) : null);
    if (passees.length) {
      cadre.append(h('h4', { texte: 'Dernières alertes réglées' }));
      for (const alerte of passees) cadre.append(h('div', { classe: 'ya-alerte passee' }, alerte.text, h('small', { texte: 'Signalée à ' + heure(alerte.at) })));
    }
    return cadre;
  }

  // actions : { appairer(code) -> Promise<{ok, motif}>, shift(action), ecarter(id), remettre(), deconnecter(), tableau() }
  function rendre(racine, etat, actions, memoire) {
    memoire = memoire || {};
    const marque = signature(etat, memoire);
    if (racine.dataset.marque === marque) { tic(racine, etat); return; }
    racine.dataset.marque = marque;
    racine.replaceChildren();
    const vue = etat.vue;
    const couleur = niveau(etat);
    const tete = h('div', { classe: 'ya-tete' },
      h('div', { classe: 'ya-logo ' + couleur }, h('i')),
      h('div', { classe: 'ya-titre' }, h('b', { texte: etat.nom || 'YouL4b Assistant' }),
        h('span', { texte: !etat.appaire ? 'Non connecté' : etat.role === 'manager' ? 'Manager'
          : vue && vue.shift ? 'En shift depuis ' + heure(vue.shift.started_at)
            : vue && vue.rest_today ? 'Jour de repos' : vue && vue.planned ? 'En pause · créneau ' + vue.planned : 'En pause' })));
    const corps = h('div', { classe: 'ya-corps' });
    racine.append(h('div', { classe: 'ya' }, tete, corps));

    if (etat.erreur && ERREURS[etat.erreur]) corps.append(h('p', { classe: 'ya-avis', texte: ERREURS[etat.erreur] }));

    if (!etat.appaire) {
      const champ = h('input', { classe: 'ya-champ', placeholder: 'XXXX-XXXX', maxlength: '11', autocomplete: 'off',
        spellcheck: 'false', 'aria-label': 'Code d’accès' });
      const bouton = h('button', { classe: 'ya-bouton', texte: 'Connecter l’assistant' });
      const valider = async () => {
        if (champ.value.trim().length < 8) { champ.focus(); return; }
        bouton.disabled = true; bouton.textContent = 'Connexion…';
        const retour = await actions.appairer(champ.value.trim());
        if (!retour || !retour.ok) {
          memoire.refus = (retour && retour.motif) || 'hors_ligne';
          bouton.disabled = false; bouton.textContent = 'Connecter l’assistant';
          avis.textContent = REFUS[memoire.refus]; avis.hidden = false;
        } else { memoire.refus = null; }
      };
      const avis = h('p', { classe: 'ya-avis rouge', texte: REFUS[memoire.refus] || '' });
      avis.hidden = !memoire.refus;
      champ.addEventListener('keydown', (e) => { if (e.key === 'Enter') valider(); e.stopPropagation(); });
      champ.addEventListener('keyup', (e) => e.stopPropagation());
      champ.addEventListener('keypress', (e) => e.stopPropagation());
      bouton.addEventListener('click', valider);
      corps.append(h('p', { classe: 'ya-texte', texte: 'Saisis le code que ton manager t’a remis. Il ne sert qu’une fois.' }),
        champ, avis, bouton);
      return;
    }

    if (etat.role === 'manager') {
      corps.append(h('p', { classe: 'ya-texte', texte: 'Ton tableau montre en direct qui chatte, les alertes de chacun, les subs non pris et le rapport.' }),
        h('button', { classe: 'ya-bouton', texte: 'Ouvrir le tableau', surclick: () => actions.tableau() }),
        h('div', { classe: 'ya-pied' }, h('span'), h('button', { classe: 'ya-lien gris', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    if (!vue) { corps.append(h('p', { classe: 'ya-texte', texte: 'Chargement…' })); return; }
    if (!vue.known) {
      corps.append(h('p', { classe: 'ya-avis', texte: 'Ton compte n’apparaît plus dans l’équipe MyPuls de l’agence. Préviens ton manager.' }),
        h('div', { classe: 'ya-pied' }, h('span'), h('button', { classe: 'ya-lien gris', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    if (!vue.shift) {
      if (vue.working_without_shift) corps.append(h('p', { classe: 'ya-avis', texte: 'Tu chattes en ce moment, mais ton assistant est en pause.' }));
      else if (vue.expected_now) corps.append(h('p', { classe: 'ya-avis', texte: 'Ton créneau (' + vue.planned + ') a commencé.' }));
      corps.append(
        h('p', { classe: 'ya-texte' }, 'Active l’assistant quand tu commences à chatter : il te montre qui attend, depuis combien de temps, et te prévient avant que ça dérape.'),
        h('button', { classe: 'ya-bouton', texte: 'Commencer mon shift', surclick: (e) => { e.currentTarget.disabled = true; actions.shift('debut'); } }),
        h('div', { classe: 'ya-pied' }, h('span', { texte: vue.models.length ? vue.models.length + ' modèle(s) : ' + vue.models.slice(0, 3).join(', ') + (vue.models.length > 3 ? '…' : '') : 'Aucun modèle suivi' }),
          h('button', { classe: 'ya-lien gris', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    // Le rapport : replie en haut a droite, il se deplie d'un clic.
    const stats = vue.stats || { verdict: 'neutre' };
    const cadre = rapport(vue);
    cadre.hidden = !memoire.rapport;
    const bascule = h('button', { classe: 'ya-rapport-bouton', type: 'button', 'aria-expanded': String(Boolean(memoire.rapport)),
      title: 'Mon rapport', surclick: () => {
        memoire.rapport = !memoire.rapport;
        cadre.hidden = !memoire.rapport;
        bascule.setAttribute('aria-expanded', String(memoire.rapport));
        racine.dataset.marque = signature(etat, memoire);
      } }, h('span', { classe: 'ya-puce ' + stats.verdict, texte: VERDICTS[stats.verdict] || 'Rapport' }), chevron());
    tete.append(bascule);
    corps.append(cadre);

    // Les alertes sur son rythme (tendance, inactivite). Celles d'une conversation se lisent dans les listes.
    for (const alerte of vue.alerts.filter((a) => a.active && a.kind !== 'wait' && a.kind !== 'free')) {
      corps.append(h('div', { classe: 'ya-alerte', texte: alerte.text }));
    }

    const miennes = vue.waits.filter((w) => famille(w) === 'mine');
    const libres = vue.waits.filter((w) => famille(w) === 'free');
    rubrique(corps, 'Tes conversations', miennes, 'Aucune de tes conversations n’attend.', etat, actions, 'limite ' + minutes(vue.threshold));
    rubrique(corps, 'Subs non pris', libres, 'Aucun sub sans chatteur sur tes modèles.', etat, actions);

    corps.append(h('div', { classe: 'ya-legende' }, h('span', { texte: 'à temps' }), h('span', { classe: 'o', texte: 'bientôt la limite' }),
      h('span', { classe: 'r', texte: 'hors limite' })));
    if (vue.dismissed) {
      corps.append(h('div', { classe: 'ya-pied' }, h('span', { texte: vue.dismissed + ' conversation(s) écartée(s) de ta liste' }),
        h('button', { classe: 'ya-lien', texte: 'Remettre', surclick: (e) => { e.currentTarget.disabled = true; actions.remettre(); } })));
    }
    corps.append(h('button', { classe: 'ya-bouton discret', texte: 'Terminer mon shift', surclick: (e) => { e.currentTarget.disabled = true; actions.shift('fin'); } }));
    tic(racine, etat);
  }

  // Fait courir les chronos sans reconstruire le panneau.
  function tic(racine, etat) {
    const vue = etat.vue;
    if (!vue || !vue.shift) return;
    const ecoule = (Date.now() - (etat.recu || Date.now())) / 1000;
    racine.querySelectorAll('.ya-attente').forEach((ligne) => {
      const secondes = Number(ligne.dataset.attente) + ecoule;
      ligne.querySelector('time').textContent = chrono(secondes);
      ligne.querySelector('i').style.width = Math.min(100, (secondes / vue.threshold) * 100) + '%';
      ligne.classList.toggle('proche', secondes >= vue.threshold * 0.7 && secondes < vue.threshold);
      ligne.classList.toggle('depasse', secondes >= vue.threshold);
    });
    const logo = racine.querySelector('.ya-logo');
    if (logo) logo.className = 'ya-logo ' + niveau(etat);
  }

  globalThis.AssistantYoul4b = { STYLE, h, rendre, tic, niveau, attendu, chrono, minutes, heure, famille };
})();
