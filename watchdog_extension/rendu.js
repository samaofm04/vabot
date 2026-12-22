// YouL4b Assistant — le panneau du chatteur, partage par la bulle posee sur MyPuls et par la fenetre de l'icone.
// Tout le texte passe par textContent : rien de ce que le serveur envoie n'est interprete comme du HTML.
(function () {
  // La DA YouLab : fonds presque noirs, cartes un cran plus claires, un seul accent bleu, et les
  // couleurs de SENS (vert / orange / rouge) reservees au temps d'attente.
  const STYLE = `
:host, .ya { all: initial; }
.ya { --fond:#0f0f0f; --rail:#0a0a0a; --carte:#1a1a1a; --carte2:#1f1f1f; --trait:#2a2a2a; --filet:#242424; --trait2:#3a3a3a;
  --texte:#eee; --texte2:#aaa; --doux:#888; --bleu:#3b82f6; --bleu-clair:#60a5fa; --vert:#4ade80; --orange:#fbbf24; --rouge:#f87171;
  display:block; box-sizing:border-box; width:340px; max-width:100%; color:var(--texte); background:var(--fond);
  font:13px/1.45 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; letter-spacing:-.01em; -webkit-font-smoothing:antialiased; }
.ya *, .ya *::before, .ya *::after { box-sizing:border-box; }
/* Une seule echelle d'espacement (4, 8, 12, 16 px) et une marge de 16 px partout : tout tombe sur les memes lignes. */
.ya-tete { display:flex; align-items:center; gap:12px; min-height:56px; padding:12px 16px; background:var(--rail); border-bottom:1px solid var(--carte); }
.ya-logo { width:32px; height:32px; border-radius:8px; flex:none; display:grid; place-items:center;
  background:linear-gradient(135deg,rgba(59,130,246,.15),rgba(168,85,247,.10)); box-shadow:0 0 0 1px rgba(59,130,246,.2) inset; }
.ya-logo i { width:10px; height:10px; border-radius:50%; background:var(--doux); }
.ya-logo.vert i { background:var(--vert); box-shadow:0 0 0 3px rgba(74,222,128,.16); }
.ya-logo.orange i { background:var(--orange); box-shadow:0 0 0 3px rgba(251,191,36,.16); }
.ya-logo.rouge i { background:var(--rouge); box-shadow:0 0 0 3px rgba(248,113,113,.2); animation:ya-pouls 1.4s ease-in-out infinite; }
@keyframes ya-pouls { 50% { box-shadow:0 0 0 7px rgba(248,113,113,0); } }
.ya-titre { flex:1; min-width:0; }
.ya-titre b { display:block; font-weight:650; font-size:14px; line-height:1.3; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-titre span { color:var(--doux); font-size:12px; }
.ya-corps { padding:16px; display:flex; flex-direction:column; gap:16px; }
.ya-bloc { display:flex; flex-direction:column; gap:8px; }
.ya-puce { font-size:11px; font-weight:650; padding:3px 9px; border-radius:999px; white-space:nowrap;
  background:rgba(136,136,136,.14); color:var(--texte2); }
.ya-puce.bon { background:rgba(74,222,128,.12); color:var(--vert); }
.ya-puce.moyen { background:rgba(251,191,36,.12); color:var(--orange); }
.ya-puce.mauvais { background:rgba(248,113,113,.14); color:var(--rouge); }
/* Le rapport : un cadre replie en haut a droite, qui se deplie d'un clic. */
.ya-rapport-bouton { all:unset; box-sizing:border-box; cursor:pointer; display:flex; align-items:center; gap:6px; flex:none;
  height:32px; padding:0 8px 0 4px; border-radius:999px; border:1px solid var(--trait); }
.ya-rapport-bouton:hover { border-color:var(--trait2); }
.ya-rapport-bouton:focus-visible, .ya-bouton:focus-visible, .ya-ecarter:focus-visible, .ya-lien:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-rapport-bouton svg { width:12px; height:12px; color:var(--doux); transition:transform .18s ease; }
.ya-rapport-bouton[aria-expanded="true"] svg { transform:rotate(180deg); }
.ya-rapport { display:flex; flex-direction:column; gap:8px; padding:16px; border-radius:12px; background:var(--carte); border:1px solid var(--trait); }
.ya-rapport[hidden] { display:none; }
.ya-rapport h4 { all:unset; display:block; color:var(--doux); font-size:10px; font-weight:700; letter-spacing:1.5px; text-transform:uppercase; }
.ya-rapport h4:not(:first-child) { margin-top:8px; }
.ya-ligne { display:flex; justify-content:space-between; gap:12px; color:var(--texte2); font-size:12.5px; }
.ya-ligne b { color:var(--texte); font-weight:600; font-variant-numeric:tabular-nums; text-align:right; }
.ya-bouton { all:unset; box-sizing:border-box; display:block; width:100%; height:40px; line-height:40px; text-align:center; cursor:pointer;
  padding:0 12px; border-radius:8px; font-weight:600; font-size:13px; color:#fff; background:var(--bleu); }
.ya-bouton:hover { background:#2563eb; }
.ya-bouton.discret { height:36px; line-height:34px; background:transparent; color:var(--texte2); border:1px solid var(--trait); font-weight:500; }
.ya-bouton.discret:hover { color:var(--texte); border-color:var(--trait2); background:transparent; }
.ya-bouton[disabled] { opacity:.55; cursor:default; }
.ya-texte { color:var(--texte2); margin:0; }
.ya-avis { margin:0; padding:10px 12px; border-radius:8px; background:rgba(251,191,36,.08); color:#fcd980; border:1px solid rgba(251,191,36,.26); }
.ya-avis.rouge { background:rgba(248,113,113,.08); color:#fca5a5; border-color:rgba(248,113,113,.3); }
/* Le champ est plus sombre que ce qui le porte : il se lit comme un creux. */
.ya-champ { all:unset; box-sizing:border-box; width:100%; height:44px; padding:0 12px; border-radius:6px; background:var(--fond);
  border:1px solid #333; color:var(--texte); font:600 16px/1.2 ui-monospace,Consolas,monospace; letter-spacing:.14em;
  text-transform:uppercase; text-align:center; }
.ya-champ:focus { border-color:var(--bleu); box-shadow:0 0 0 3px rgba(59,130,246,.15); }
.ya-champ::placeholder { color:#666; letter-spacing:.08em; }
/* Trois chiffres dans une seule boite, separes par un filet. */
.ya-chiffres { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:1px; background:var(--trait); border:1px solid var(--trait);
  border-radius:10px; overflow:hidden; }
.ya-chiffre { background:var(--carte2); padding:10px; min-width:0; }
.ya-chiffre b { display:block; font-weight:700; font-size:20px; line-height:1.2; color:var(--bleu); font-variant-numeric:tabular-nums; }
.ya-chiffre span { display:block; color:var(--doux); font-size:10px; text-transform:uppercase; letter-spacing:.4px; white-space:nowrap; }
.ya-chiffre.alerte b { color:var(--rouge); }
.ya-chiffre.calme b { color:var(--doux); }
.ya-rubrique { display:flex; align-items:center; justify-content:space-between; gap:8px; color:var(--doux); font-size:10px;
  text-transform:uppercase; letter-spacing:1.5px; font-weight:700; }
.ya-rubrique em { font-style:normal; display:inline-block; min-width:20px; text-align:center; margin-left:8px; padding:1px 6px;
  border-radius:999px; background:var(--carte2); color:var(--texte2); letter-spacing:0; }
.ya-rubrique em.vif { background:rgba(248,113,113,.16); color:var(--rouge); }
.ya-rubrique small { font-size:11px; letter-spacing:0; text-transform:none; font-weight:400; }
/* Les attentes : une seule carte, des lignes separees par un filet. */
.ya-liste { max-height:252px; overflow:auto; border:1px solid var(--trait); border-radius:10px; background:var(--carte);
  scrollbar-width:thin; scrollbar-color:#333 transparent; }
.ya-alerte { padding:10px 12px; border-radius:8px; background:rgba(251,191,36,.08); border:1px solid rgba(251,191,36,.26); color:#fde6a8; }
.ya-alerte.passee { padding:0; background:transparent; border:0; color:var(--texte2); font-size:12.5px; }
.ya-alerte small { display:block; margin-top:2px; color:var(--doux); font-size:11px; }
.ya-attente { position:relative; display:grid; grid-template-columns:minmax(0,1fr) auto 24px; align-items:center; column-gap:8px;
  padding:10px 8px 10px 12px; }
.ya-attente + .ya-attente { border-top:1px solid var(--filet); }
.ya-attente .qui { min-width:0; }
.ya-attente .qui b { display:block; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-attente .qui span { display:block; color:var(--doux); font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-attente time { font:650 14px/1 ui-monospace,Consolas,monospace; font-variant-numeric:tabular-nums; color:var(--vert); }
.ya-attente i { position:absolute; left:0; bottom:0; height:2px; width:0; background:var(--vert); transition:width 1s linear; }
.ya-attente.proche time { color:var(--orange); } .ya-attente.proche i { background:var(--orange); }
.ya-attente.depasse time { color:var(--rouge); } .ya-attente.depasse i { background:var(--rouge); }
.ya-attente.depasse { background:rgba(248,113,113,.05); }
.ya-ecarter { all:unset; box-sizing:border-box; cursor:pointer; width:24px; height:24px; border-radius:6px; display:grid;
  place-items:center; color:#666; font:15px/1 system-ui,sans-serif; }
.ya-ecarter:hover { color:var(--texte); background:var(--carte2); }
/* « Je la prends » : sur un sub non pris seulement. */
.ya-attente.libre { grid-template-columns:minmax(0,1fr) auto auto 24px; }
/* Un fan que personne n'a pris et qui vient d'ecrire : en rouge, en haut de la liste. */
.ya-attente.nouveau { background:rgba(248,113,113,.09); box-shadow:inset 3px 0 0 var(--rouge); }
.ya-attente.nouveau .qui b { color:#fca5a5; }
.ya-attente.nouveau .qui span::before { content:"nouveau"; margin-right:6px; padding:1px 5px; border-radius:4px; background:var(--rouge);
  color:#1a1a1a; font-size:9.5px; font-weight:700; letter-spacing:.3px; text-transform:uppercase; vertical-align:1px; }
.ya-prendre { all:unset; box-sizing:border-box; cursor:pointer; padding:5px 8px; border-radius:6px; white-space:nowrap;
  border:1px solid rgba(59,130,246,.45); color:#93c5fd; font:600 11px/1 Inter,system-ui,sans-serif; }
.ya-prendre:hover { background:rgba(59,130,246,.16); color:#fff; }
.ya-prendre:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-prendre:disabled { opacity:.5; cursor:default; }
/* Une ligne se clique : elle ouvre la conversation dans MyPuls. */
.ya-attente.ouvrable { cursor:pointer; }
.ya-attente.ouvrable:hover { background:var(--carte2); }
.ya-attente.ouvrable:focus-visible { outline:2px solid var(--bleu); outline-offset:-2px; }
.ya-attente.ailleurs .qui span { color:var(--bleu-clair); }
/* Ce que l'assistant lit de MyPuls : le modele que le chatteur a sous les yeux. */
.ya-ici { margin:-6px 0 -8px; color:var(--doux); font-size:11.5px; }
.ya-ici b { color:var(--texte2); font-weight:600; }
.ya-calme { color:var(--doux); padding:10px 12px; border:1px solid var(--trait); border-radius:10px; font-size:12.5px; }
.ya-calme b { color:var(--vert); font-weight:600; margin-right:8px; }
/* Les attentes de plus de 24 heures : rangees a part, repliees, sans couleur d'alerte. */
.ya-pli { all:unset; box-sizing:border-box; cursor:pointer; display:flex; align-items:center; justify-content:space-between; gap:8px;
  width:100%; color:var(--doux); font-size:10px; text-transform:uppercase; letter-spacing:1.5px; font-weight:700; }
.ya-pli:hover { color:var(--texte2); }
.ya-pli:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-pli em { font-style:normal; display:inline-block; min-width:20px; text-align:center; margin-left:8px; padding:1px 6px;
  border-radius:999px; background:var(--carte2); color:var(--texte2); letter-spacing:0; }
.ya-pli em.vif { background:rgba(251,191,36,.14); color:var(--orange); }
.ya-pli svg { width:12px; height:12px; transition:transform .18s ease; }
.ya-pli[aria-expanded="true"] svg { transform:rotate(180deg); }
.ya-liste[hidden] { display:none; }
.ya-ancienne { display:grid; grid-template-columns:minmax(0,1fr) auto 24px; align-items:center; column-gap:8px; padding:10px 8px 10px 12px; }
.ya-ancienne + .ya-ancienne { border-top:1px solid var(--filet); }
.ya-ancienne .qui { min-width:0; }
.ya-ancienne .qui b { display:block; font-weight:600; color:var(--texte2); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-ancienne .qui span { display:block; color:var(--doux); font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ya-ancienne .depuis { color:var(--doux); font-size:12px; font-variant-numeric:tabular-nums; white-space:nowrap; }
.ya-legende { display:flex; gap:12px; color:var(--doux); font-size:11px; }
.ya-legende span { display:flex; align-items:center; gap:6px; }
.ya-legende span::before { content:""; width:6px; height:6px; border-radius:50%; background:var(--vert); }
.ya-legende span.o::before { background:var(--orange); } .ya-legende span.r::before { background:var(--rouge); }
.ya-pied { display:flex; gap:8px; align-items:center; justify-content:space-between; color:var(--doux); font-size:11.5px; }
.ya-lien { all:unset; cursor:pointer; color:var(--bleu-clair); font-size:11.5px; }
/* Le volume des alertes : un bouton pour couper, un curseur, la valeur. */
.ya-volume { display:grid; grid-template-columns:auto minmax(0,1fr) 40px; align-items:center; gap:4px 10px; padding:8px 12px;
  border:1px solid var(--trait); border-radius:10px; background:var(--carte); color:var(--texte2); font-size:12px; }
.ya-volume button { all:unset; box-sizing:border-box; cursor:pointer; width:28px; height:28px; border-radius:6px; display:grid;
  place-items:center; color:var(--texte2); }
.ya-volume button:hover { background:var(--carte2); color:var(--texte); }
.ya-volume button svg { width:16px; height:16px; }
.ya-volume.muet button { color:var(--rouge); }
.ya-volume button svg .croix, .ya-volume.muet button svg .ondes { display:none; }
.ya-volume.muet button svg .croix { display:inline; }
.ya-volume input { all:revert; margin:0; width:100%; min-width:0; height:20px; color-scheme:dark; accent-color:var(--bleu); cursor:pointer; }
.ya-volume button:focus-visible, .ya-volume input:focus-visible { outline:2px solid var(--bleu); outline-offset:2px; }
.ya-volume output { all:unset; text-align:right; color:var(--texte); font-weight:600; font-variant-numeric:tabular-nums; }
.ya-volume small { grid-column:1 / -1; color:var(--doux); font-size:11px; }
.ya-lien:hover { text-decoration:underline; text-underline-offset:2px; }
.ya-lien.gris { color:var(--doux); text-decoration:underline; text-underline-offset:2px; }
.ya-lien.gris:hover { color:var(--texte); }
@media (prefers-reduced-motion:reduce) { .ya-logo.rouge i { animation:none; } .ya-attente i, .ya-rapport-bouton svg, .ya-pli svg { transition:none; } }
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
    code_refuse: 'Code refusé : il est faux, il a été remplacé, ou l’accès a été retiré.',
    trop_d_essais: 'Trop d’essais. Réessaie dans un quart d’heure.',
    hors_ligne: 'Connexion au serveur impossible. Vérifie ta connexion puis réessaie.',
  };

  // Les deux familles ne se melangent jamais : ce qu'il tient, et ce que personne n'a pris.
  // Une troisieme, « old », range a part ce qui attend depuis plus de 24 heures : visible, mais sans alerte.
  const famille = (attente) => attente.group || (attente.mine ? 'mine' : 'free');

  const arrete = (vue) => Boolean(vue && vue.collect && vue.collect.stale);

  // Couleur d'ensemble : ce que la bulle et l'icone du panneau montrent d'un coup d'oeil.
  function niveau(etat) {
    const vue = etat.vue;
    if (!etat.appaire || etat.role !== 'chatter' || !vue || !vue.known) return 'gris';
    if (!vue.shift) return vue.working_without_shift || vue.expected_now ? 'orange' : 'gris';
    // Releve arrete cote serveur : plus rien n'est a jour, on ne montre ni vert ni rouge.
    if (arrete(vue)) return 'gris';
    // Un sub non pris n'est pas un retard a lui : il ne rougit pas la bulle.
    if (vue.alerts.some((a) => a.active && a.kind !== 'free')) return 'rouge';
    const seuil = vue.threshold;
    if (vue.waits.some((w) => famille(w) === 'mine' && attendu(w, etat) >= seuil * 0.7)) return 'orange';
    return 'vert';
  }

  // Le serveur donne une attente en secondes a l'instant de sa reponse : on la fait courir localement.
  function attendu(attente, etat) {
    return attente.waited + (Date.now() - (etat.recu || Date.now())) / 1000;
  }

  function signature(etat, memoire) {
    const vue = etat.vue;
    const chiffres = (s) => s && [s.answers, Math.round((s.average || 0) / 60), s.exceeded, s.exceeded_free, s.dismissed, s.verdict, s.alerts,
      s.score, s.pauses, Math.round((s.pause_total || 0) / 60)];
    return JSON.stringify([etat.appaire, etat.role, etat.nom, etat.erreur, etat.notifs || null, memoire.refus || null, memoire.note || null, Boolean(memoire.rapport),
      Boolean(memoire.anciennes), Boolean(memoire.libres), arrete(vue), vue && [
      vue.known, vue.shift && vue.shift.started_at, vue.working_without_shift, vue.expected_now, vue.planned, vue.rest_today,
      vue.dismissed, vue.watching || null, vue.assigned_total || 0, vue.waits.map((w) => [w.id, famille(w), w.alert, w.alone, w.seen, w.taken_at, w.assigned, w.here, w.direct || false, w.fan, w.unchecked || false]),
      vue.alerts.map((a) => [a.id, a.active, a.text]),
      chiffres(vue.stats), chiffres(vue.shift_stats),
    ]]);
  }

  // Un fan non pris est « nouveau » pendant ses dix premières minutes : c'est lui qu'il faut voir d'abord.
  const NOUVEAU = 600;
  function ligneAttente(attente, etat, actions) {
    // « assignée » : MyPuls la lui assigne (lu dans la page). « vue » : elle a ete ouverte cote MyPuls.
    // « ↗ » : elle est sur un autre modele que celui qu'il a sous les yeux. Absents quand on ne le sait pas.
    const precision = famille(attente) === 'mine'
      ? (attente.assigned ? ' · assignée' : attente.taken_at ? ' · prise à ' + heure(attente.taken_at) : '')
        + (attente.direct ? ' · vient d’écrire' : attente.seen === true ? ' · vue' : attente.seen === false ? ' · pas ouverte' : '')
      // « direct » : vu passer dans la page a l'instant ; le releve de MyPuls ne l'a pas encore confirme.
      // « non vérifiée » : aucune extension n'a lu récemment les assignations de ce modèle ; à regarder dans MyPuls.
      : attente.direct ? ' · vient d’écrire' : attente.unchecked ? ' · assignation non vérifiée'
        : attente.alone ? ' · tu es seul dessus' : ' · personne ne l’a pris';
    const libre = famille(attente) === 'free';
    // Sur MyPuls, la ligne se clique : elle ouvre la conversation. Dans la fenetre de l'icone, non.
    const ouvrable = typeof actions.ouvrir === 'function';
    const ailleurs = attente.here === false;
    const attributs = { classe: 'ya-attente' + (libre ? ' libre' : '') + (ouvrable ? ' ouvrable' : '') + (ailleurs ? ' ailleurs' : '')
      + (libre && attendu(attente, etat) < NOUVEAU ? ' nouveau' : ''),
      'data-attente': String(attente.waited) };
    if (ouvrable) Object.assign(attributs, { role: 'button', tabindex: '0',
      title: ailleurs ? 'Sur ' + attente.model + ', un autre modèle que celui affiché : clique pour y aller' : 'Ouvrir la conversation dans MyPuls',
      surclick: (e) => { if (!e.target.closest('button')) actions.ouvrir(attente); },
      surkeydown: (e) => { if (e.key === 'Enter' && e.target === e.currentTarget) actions.ouvrir(attente); } });
    return h('div', attributs,
      h('div', { classe: 'qui' }, h('b', { texte: attente.fan }), h('span', { texte: (ailleurs ? '↗ ' : '') + attente.model + precision })),
      // Il la prend : elle s'ouvre dans MyPuls, ou il se l'assigne lui-meme ; en attendant elle est notee a lui ici.
      libre ? h('button', { classe: 'ya-prendre', type: 'button',
        title: 'Elle s’ouvre dans MyPuls : assigne-la-toi là-bas. Les autres ne la voient plus à prendre',
        'aria-label': 'Prendre ' + attente.fan, texte: 'Je la prends',
        surclick: (e) => {
          if (ouvrable) actions.ouvrir(attente);
          if (!attente.direct) { e.currentTarget.disabled = true; actions.prendre(attente.id); }
        } }) : null,
      h('time', { texte: chrono(attendu(attente, etat)) }),
      // Une ligne vue en direct ne s'ecarte pas encore : dans une minute, c'est la conversation relevee qui la remplace.
      attente.direct ? null : h('button', { classe: 'ya-ecarter', type: 'button', title: 'Je n’ai pas à répondre : retirer de ma liste',
        'aria-label': 'Retirer ' + attente.fan + ' de ma liste', texte: '×',
        surclick: (e) => { e.currentTarget.disabled = true; actions.ecarter(attente.id); } }),
      h('i'));
  }

  function duree(secondes) {
    const heures = Math.floor(Math.max(0, secondes) / 3600);
    return heures < 48 ? heures + ' h' : Math.floor(heures / 24) + ' j ' + (heures % 24) + ' h';
  }

  function ligneAncienne(attente, actions) {
    return h('div', { classe: 'ya-ancienne' },
      h('div', { classe: 'qui' }, h('b', { texte: attente.fan }), h('span', { texte: attente.model })),
      h('span', { classe: 'depuis', texte: 'depuis ' + duree(attente.waited) }),
      h('button', { classe: 'ya-ecarter', type: 'button', title: 'Retirer de ma liste',
        'aria-label': 'Retirer ' + attente.fan + ' de ma liste', texte: '×',
        surclick: (e) => { e.currentTarget.disabled = true; actions.ecarter(attente.id); } }));
  }

  function rubrique(corps, titre, attentes, vide, etat, actions, droite) {
    const hors = attentes.filter((a) => a.over || a.alert).length;
    const bloc = h('div', { classe: 'ya-bloc' }, h('div', { classe: 'ya-rubrique' },
      h('span', null, titre, h('em', { classe: hors ? 'vif' : null, texte: String(attentes.length) })),
      droite ? h('small', { texte: droite }) : null));
    corps.append(bloc);
    if (!attentes.length) { bloc.append(h('div', { classe: 'ya-calme' }, h('b', { texte: '✓' }), vide)); return; }
    const liste = h('div', { classe: 'ya-liste' });
    for (const attente of attentes) liste.append(ligneAttente(attente, etat, actions));
    bloc.append(liste);
  }

  function rapport(vue) {
    // Court : les memes trois chiffres, sur trente minutes puis sur le shift.
    const stats = vue.stats || {}, shift = vue.shift_stats || {};
    // La note : la part de ses réponses arrivées à temps. Les pauses : les moments où il n'a rien écrit.
    const a_part = [typeof shift.score === 'number' ? 'note ' + shift.score + ' % à temps' : null,
      shift.pauses ? shift.pauses + ' pause(s) d’écriture · ' + minutes(shift.pause_total) : null,
      shift.exceeded_free ? 'dont ' + shift.exceeded_free + ' sub(s) non pris' : null,
      shift.dismissed ? shift.dismissed + ' écartée(s)' : null].filter(Boolean).join(' · ');
    return h('div', { classe: 'ya-rapport' },
      h('h4', { texte: 'Tes 30 dernières minutes' }),
      h('div', { classe: 'ya-chiffres' },
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: String(stats.answers || 0) }), h('span', { texte: 'réponses' })),
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: minutes(stats.average) }), h('span', { texte: 'moyenne' })),
        h('div', { classe: 'ya-chiffre ' + (stats.exceeded ? 'alerte' : 'calme') }, h('b', { texte: String(stats.exceeded || 0) }), h('span', { texte: 'hors limite' }))),
      h('h4', { texte: 'Ton shift · depuis ' + heure(vue.shift.started_at) }),
      h('div', { classe: 'ya-chiffres' },
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: String(shift.answers || 0) }), h('span', { texte: 'réponses' })),
        h('div', { classe: 'ya-chiffre' }, h('b', { texte: minutes(shift.average) }), h('span', { texte: 'moyenne' })),
        h('div', { classe: 'ya-chiffre ' + (shift.exceeded ? 'alerte' : 'calme') }, h('b', { texte: String(shift.exceeded || 0) }), h('span', { texte: 'hors limite' }))),
      a_part ? h('div', { classe: 'ya-ligne' }, h('span', { texte: a_part })) : null);
  }

  function hautParleur() {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('aria-hidden', 'true');
    for (const [classe, d, plein] of [['', 'M2 6h2.5L8 3v10L4.5 10H2z', true],
      ['ondes', 'M10.3 5.8a3 3 0 0 1 0 4.4M12.2 4a5.6 5.6 0 0 1 0 8', false], ['croix', 'M10.5 6l4 4M14.5 6l-4 4', false]]) {
      const trait = document.createElementNS(NS, 'path');
      trait.setAttribute('d', d); trait.setAttribute('class', classe);
      trait.setAttribute('fill', plein ? 'currentColor' : 'none');
      if (!plein) { trait.setAttribute('stroke', 'currentColor'); trait.setAttribute('stroke-width', '1.4'); trait.setAttribute('stroke-linecap', 'round'); }
      svg.append(trait);
    }
    return svg;
  }

  // Le volume des alertes : 0 coupe tous les sons, les notifications restent. Le bouton coupe, puis rend le volume
  // d'avant. Le bloc se met a jour sur place (poserVolume) : le panneau n'est pas reconstruit sous le doigt.
  function blocVolume(etat, actions, memoire) {
    const curseur = h('input', { type: 'range', min: '0', max: '100', step: '5', 'aria-label': 'Volume du son des alertes',
      surinput: () => { memoire.volumeTire = true; montrerVolume(bloc, Number(curseur.value)); },
      surchange: () => choisir(Number(curseur.value)) });
    const choisir = (valeur) => {
      memoire.volumeTire = false;
      if (valeur > 0) memoire.volumeAvant = valeur;
      memoire.volumeVoulu = { valeur, quand: Date.now() };
      montrerVolume(bloc, valeur);
      actions.volume(valeur);
    };
    const bouton = h('button', { type: 'button', surclick: () => choisir(Number(curseur.value) > 0 ? 0 : memoire.volumeAvant || 100) }, hautParleur());
    const bloc = h('div', { classe: 'ya-volume' }, bouton, curseur, h('output'), h('small'));
    for (const type of ['keydown', 'keyup', 'keypress']) curseur.addEventListener(type, (e) => e.stopPropagation());
    const volume = typeof etat.volume === 'number' ? etat.volume : 100;
    if (volume > 0) memoire.volumeAvant = volume;
    montrerVolume(bloc, volume);
    return bloc;
  }
  function montrerVolume(bloc, valeur) {
    const curseur = bloc.querySelector('input'), bouton = bloc.querySelector('button');
    if (Number(curseur.value) !== valeur) curseur.value = String(valeur);
    curseur.setAttribute('aria-valuetext', valeur ? valeur + ' %' : 'son coupé');
    bloc.classList.toggle('muet', !valeur);
    bloc.querySelector('output').textContent = valeur ? valeur + ' %' : 'Muet';
    bloc.querySelector('small').textContent = valeur ? 'Volume du son des alertes' : 'Son coupé : les notifications s’affichent toujours.';
    bouton.title = valeur ? 'Couper le son' : 'Remettre le son';
    bouton.setAttribute('aria-label', bouton.title);
  }
  // L'etat dit un autre volume (regle dans l'autre fenetre) : on le montre, sauf pendant qu'il tire le curseur ou
  // tant qu'une reponse partie avant son geste peut encore arriver.
  function poserVolume(racine, etat, memoire) {
    const bloc = racine.querySelector('.ya-volume');
    if (!bloc || memoire.volumeTire || typeof etat.volume !== 'number') return;
    const voulu = memoire.volumeVoulu;
    if (voulu && etat.volume !== voulu.valeur && Date.now() - voulu.quand < 3000) return;
    memoire.volumeVoulu = null;
    if (etat.volume > 0) memoire.volumeAvant = etat.volume;
    montrerVolume(bloc, etat.volume);
  }

  // actions : { appairer(code) -> Promise<{ok, motif}>, shift(action), ecarter(id), prendre(id), remettre(), deconnecter(), tableau(),
  //             ouvrir(attente) : seulement sur MyPuls, ouvre la conversation dans la page }
  function rendre(racine, etat, actions, memoire) {
    memoire = memoire || {};
    const marque = signature(etat, memoire);
    if (racine.dataset.marque === marque) { poserVolume(racine, etat, memoire); tic(racine, etat); return; }
    // Il est en train de regler le volume : le panneau attend qu'il lache pour se redessiner.
    if (memoire.volumeTire && racine.querySelector('.ya-volume')) { tic(racine, etat); return; }
    racine.dataset.marque = marque;
    racine.replaceChildren();
    const vue = etat.vue;
    const couleur = niveau(etat);
    const tete = h('div', { classe: 'ya-tete' },
      h('div', { classe: 'ya-logo ' + couleur }, h('i')),
      h('div', { classe: 'ya-titre' }, h('b', { texte: etat.nom || 'YouL4b Assistant' }),
        h('span', { texte: !etat.appaire ? 'Non connecté' : etat.role === 'manager' ? 'Manager'
          : vue && vue.shift ? 'En shift depuis ' + heure(vue.shift.started_at)
            : vue && vue.rest_today ? 'Jour de repos' : vue && vue.planned ? 'Hors shift · créneau ' + vue.planned : 'Hors shift' })));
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
      corps.append(h('p', { classe: 'ya-texte', texte: 'Saisis le code que ton manager t’a remis. Garde-le : il sert aussi à te reconnecter.' }),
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
        typeof actions.volume === 'function' ? blocVolume(etat, actions, memoire) : '',
        h('div', { classe: 'ya-pied' }, h('span', { texte: vue.models.length ? vue.models.length + ' modèle(s) : ' + vue.models.slice(0, 3).join(', ') + (vue.models.length > 3 ? '…' : '') : 'Aucun modèle suivi' }),
          h('button', { classe: 'ya-lien gris', texte: 'Déconnecter', surclick: () => actions.deconnecter() })));
      return;
    }

    if (arrete(vue)) {
      corps.append(h('p', { classe: 'ya-avis rouge', texte: (vue.collect.at
        ? 'Le relevé des conversations est arrêté depuis ' + heure(vue.collect.at) + '.'
        : 'Le relevé des conversations ne tourne pas.')
        + ' Ce que tu vois n’est plus à jour et aucune alerte ne partira : préviens ton manager.' }));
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

    // Une ouverture qui n'a pas pu se faire (fan d'un autre modele, absent de la liste affichee).
    if (memoire.note) corps.append(h('p', { classe: 'ya-avis', texte: memoire.note }));
    if (etat.notifs === 'denied') {
      corps.append(h('p', { classe: 'ya-avis rouge', texte: 'Les notifications de Chrome sont bloquées sur cet ordinateur : hors de cette page, rien ne te préviendra. Autorise-les dans les réglages de Chrome.' }));
    }
    // Ce que l'assistant lit dans MyPuls : le modele affiche, et combien de conversations lui sont assignees
    // (qu'elles attendent une reponse ou non : il s'en assigne une, le chiffre bouge).
    const lu = [];
    if (vue.watching && vue.watching.length) lu.push('Dans MyPuls, tu es sur ', h('b', { texte: vue.watching.join(', ') }));
    if (typeof vue.assigned_total === 'number' && (vue.assigned_total || lu.length)) {
      lu.push(lu.length ? ' · ' : '', h('b', { texte: String(vue.assigned_total) }),
        vue.assigned_total > 1 ? ' conversations te sont assignées' : ' conversation t’est assignée');
    }
    if (lu.length) corps.append(h.apply(null, ['p', { classe: 'ya-ici' }].concat(lu)));

    const miennes = vue.waits.filter((w) => famille(w) === 'mine');
    // Le plus récent en haut : les nouveaux se voient sans faire défiler, les plus anciens descendent.
    const libres = vue.waits.filter((w) => famille(w) === 'free').sort((a, b) => a.waited - b.waited);
    rubrique(corps, 'Tes conversations', miennes, libres.length
      ? 'Tu es à jour. ' + (libres.length === 1 ? '1 fan attend' : libres.length + ' fans attendent') + ' sans personne : va en prendre, juste en dessous.'
      : 'Aucune de tes conversations n’attend.', etat, actions, 'limite ' + minutes(vue.threshold));
    // Les subs non pris : replies. Ce qui compte d'abord, ce sont ses conversations ; il deplie s'il veut en prendre.
    {
      const contenu = h('div');
      if (libres.length) {
        const liste = h('div', { classe: 'ya-liste' });
        for (const attente of libres) liste.append(ligneAttente(attente, etat, actions));
        contenu.append(liste);
      } else contenu.append(h('div', { classe: 'ya-calme' }, h('b', { texte: '✓' }), 'Aucun sub sans chatteur sur tes modèles.'));
      contenu.hidden = !memoire.libres;
      const hors = libres.filter((a) => a.over || a.alert).length;
      const pli = h('button', { classe: 'ya-pli', type: 'button', 'aria-expanded': String(Boolean(memoire.libres)),
        surclick: () => {
          memoire.libres = !memoire.libres;
          contenu.hidden = !memoire.libres;
          pli.setAttribute('aria-expanded', String(memoire.libres));
          racine.dataset.marque = signature(etat, memoire);
        } }, h('span', null, 'Subs non pris', h('em', { classe: hors ? 'vif' : null, texte: String(libres.length) })), chevron());
      corps.append(h('div', { classe: 'ya-bloc' }, pli, contenu));
    }

    // Plus de 24 heures sans reponse : rangees ici, repliees. Elles ne sonnent plus et ne colorent plus la bulle.
    const anciennes = vue.waits.filter((w) => famille(w) === 'old');
    if (anciennes.length) {
      const liste = h('div', { classe: 'ya-liste' });
      for (const attente of anciennes) liste.append(ligneAncienne(attente, actions));
      liste.hidden = !memoire.anciennes;
      const pli = h('button', { classe: 'ya-pli', type: 'button', 'aria-expanded': String(Boolean(memoire.anciennes)),
        surclick: () => {
          memoire.anciennes = !memoire.anciennes;
          liste.hidden = !memoire.anciennes;
          pli.setAttribute('aria-expanded', String(memoire.anciennes));
          racine.dataset.marque = signature(etat, memoire);
        } }, h('span', null, 'Anciennes · plus de ' + duree(vue.old_after || 86400), h('em', { texte: String(anciennes.length) })), chevron());
      corps.append(h('div', { classe: 'ya-bloc' }, pli, liste));
    }

    const sous = h('div', { classe: 'ya-bloc' }, h('div', { classe: 'ya-legende' }, h('span', { texte: 'à temps' }),
      h('span', { classe: 'o', texte: 'bientôt la limite' }), h('span', { classe: 'r', texte: 'hors limite' })));
    corps.append(sous);
    if (vue.dismissed) {
      sous.append(h('div', { classe: 'ya-pied' }, h('span', { texte: vue.dismissed + ' conversation(s) écartée(s) de ta liste' }),
        h('button', { classe: 'ya-lien', texte: 'Remettre', surclick: (e) => { e.currentTarget.disabled = true; actions.remettre(); } })));
    }
    if (typeof actions.essai === 'function') {
      sous.append(h('div', { classe: 'ya-pied' }, h('span', { texte: 'Une alerte doit apparaître hors de cette page' }),
        h('button', { classe: 'ya-lien', texte: 'Tester', title: 'Envoie une notification de test', surclick: () => actions.essai() })));
    }
    if (typeof actions.volume === 'function') sous.append(blocVolume(etat, actions, memoire));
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
      if (ligne.classList.contains('nouveau') && secondes >= NOUVEAU) ligne.classList.remove('nouveau');
    });
    const logo = racine.querySelector('.ya-logo');
    if (logo) logo.className = 'ya-logo ' + niveau(etat);
  }

  globalThis.AssistantYoul4b = { STYLE, h, rendre, tic, niveau, attendu, chrono, minutes, heure, famille, arrete };
})();
