/* Revenus chatteurs EN ANGLAIS. Proprietaire, 21/12/2026 : « le site est en
 * anglais, pas de francais ».
 *
 * POURQUOI ICI et pas dans i18n_en.py : _traduire_html (web_upload.py) ne
 * traduit que des noeuds texte ENTIERS rendus par le serveur. Cette page est
 * refaite par revenus_ui.js, revenus_chart.js et revenus_managers.js apres
 * chaque filtre, et presque chaque libelle porte un nombre ou un nom : le
 * francais revenait au premier clic. Ce script traduit ce que la page affiche,
 * quel que soit celui qui l'a ecrit, et retraduit a chaque changement.
 *
 * Regles : seulement si la langue est l'anglais (cookie va_lang, anglais par
 * defaut, comme le serveur) ; un texte inconnu reste tel quel (jamais vide) ;
 * les noms (chatteurs, models) ne sont jamais touches : un libelle n'est
 * traduit que s'il est connu EN ENTIER, ou par un motif ancre.
 */
(function () {
  var lang = 'en';
  try { lang = (document.cookie.match(/(?:^|;\s*)va_lang=(fr|en)/) || [])[1] || 'en'; } catch (e) {}
  if (lang !== 'en') return;

  var EXACT = {
    // titre de l'onglet (pose par showTab dans #page-title / #page-subtitle)
    '💬 Revenus chatteurs': '💬 Chatter earnings', 'Revenus chatteurs': 'Chatter earnings',
    'Revenus OnlyFans par chatteur et identité': 'OnlyFans revenue by chatter and identity',
    // en-tete, filtres
    'MyPuls — Ventes chatteurs': 'MyPuls — Chatter sales',
    'Registre des ventes (Excel)': 'Sales ledger (Excel)',
    'Toutes': 'All', 'Tous': 'All', 'Tout': 'All',
    'Quinzaine actuelle': 'Current fortnight', 'Quinzaine précédente': 'Previous fortnight',
    'Aujourd’hui': 'Today', "Aujourd'hui": 'Today', 'Hier': 'Yesterday', 'Mois': 'Month',
    '7 j': '7 d', '30 j': '30 d', 'Filtrer': 'Filter', 'SHIFT :': 'SHIFT:',
    'Reset cookies': 'Reset cookies', '↻ MAJ taux': '↻ Refresh rate',
    // bloc du haut
    'Ventes des chatteurs': 'Chatter sales', 'Médias push': 'Push media', 'Média push': 'Push media',
    'Media on demand': 'Media on demand', 'Pourboires': 'Tips', 'Posts': 'Posts',
    'Panier moyen PPV': 'Average PPV price', 'PPV débloqués': 'PPV unlocked',
    // graphique
    'Revenus par modèle': 'Revenue by model', 'Revenus par jour': 'Revenue per day',
    'Revenus heure par heure': 'Revenue hour by hour', 'Revenus par jour · heure de Paris': 'Revenue per day · Paris time',
    'Aucun modèle sélectionné. Clique sur un modèle pour afficher ses revenus.': 'No model selected. Click a model to show its revenue.',
    'Aucune vente sur ce créneau pour les modèles sélectionnés.': 'No sales in this time slot for the selected models.',
    'Le graphique n’a pas pu se charger. Les montants par modèle restent disponibles ci-dessus.': 'The chart could not load. Amounts per model are still shown above.',
    'Modèles affichés': 'Models shown',
    // onglets, paie
    '💰 Total à payer aux chatteurs sur cette période': '💰 Total to pay chatters for this period',
    '💰 Total à payer aux managers sur cette période': '💰 Total to pay managers for this period',
    '💰 Total à payer aux mini-boss sur cette période': '💰 Total to pay mini-bosses for this period',
    'Paie calculée sur le net depuis le 01/11/2026 : OnlyFans −20 %, MYM tel quel. Avant cette date : OnlyFans brut.':
      'Pay is computed on net since 11/01/2026: OnlyFans −20 %, MYM as is. Before that date: OnlyFans gross.',
    'Filtre actif : ce total est calculé sur le journal des transactions seul, sans le contrôle qui le recoupe avec la table de performance. Chiffre d analyse — ne paie pas dessus.':
      'Filter on: this total comes from the transaction log only, without the check against the performance table. Analysis figure — do not pay on it.',
    'Chiffre d’analyse (calcul d’un manager, d’une équipe) — ne paie pas les chatteurs dessus. « Tout cocher » revient au total entier.':
      'Analysis figure (a manager’s or a team’s calculation) — do not pay chatters on it. “Check all” goes back to the full total.',
    // liste
    'Trier': 'Sort', 'TRIER': 'SORT', 'Compter': 'Count', 'COMPTER': 'COUNT', 'Nom': 'Name',
    'Tout cocher': 'Check all', 'Tout décocher': 'Uncheck all', 'tout décocher': 'uncheck all',
    'Équipe': 'Team', 'ÉQUIPE': 'TEAM',
    'Chatteur': 'Chatter', 'Models': 'Models', 'Modèle': 'Model', 'Créateur': 'Creator',
    'Ventes': 'Sales', 'Ventes PPV': 'PPV sales', 'Tips': 'Tips', 'Messages': 'Messages',
    'Messages envoyés': 'Messages sent', 'PPV envoyés': 'PPV sent', 'Golden ratio': 'Golden ratio',
    'Taux de déblocage': 'Unlock rate', 'Commission': 'Commission', 'À payer': 'To pay', 'À payer ($)': 'To pay ($)',
    'Payé': 'Paid', 'Adresse': 'Address', 'Total': 'Total', 'Montant': 'Amount', 'Type': 'Type',
    'Date': 'Date', 'Date / heure de Paris': 'Date / Paris time', 'Présence': 'Presence',
    'CA Total': 'Total revenue', 'Conv.': 'Conv.', 'Crypto': 'Crypto', 'Numéro': 'Number',
    'Opérateur': 'Operator', 'Blockchain': 'Blockchain', 'Réseau': 'Network',
    'à renseigner': 'to fill in', 'capture': 'screenshot', '+ adresse': '+ address', '+ numéro': '+ number',
    'en ligne': 'online', 'nouveau': 'new', 'sans adresse': 'no address', 'sans numéro': 'no number',
    'Média privé': 'Private media', 'Ventes non attribuées': 'Unassigned sales',
    'aucun chatteur associé · non payé': 'no chatter assigned · not paid',
    'Ventes de la période sélectionnée': 'Sales for the selected period',
    'Aucune vente pour ces filtres.': 'No sales for these filters.',
    'Aucune vente disponible dans le journal pour ce filtre.': 'No sales in the log for this filter.',
    'Date non indiquée': 'No date', 'Modèle non indiqué': 'No model', 'Model et vente': 'Model and sale',
    // detail d'un chatteur, adresse
    'Capture enregistrée': 'Screenshot saved', 'Moyen de paiement': 'Payment method',
    "Choisis d'abord un moyen de paiement": 'Choose a payment method first',
    '📷 Changer le screenshot': '📷 Change screenshot', '⌫ Supprimer le screenshot': '⌫ Delete screenshot',
    'Pas configuré': 'Not set up', 'Pas de screenshot': 'No screenshot',
    'Colle une image ici (⌘V / Ctrl+V) ou dépose-la': 'Paste an image here (⌘V / Ctrl+V) or drop it',
    '📷 Upload un screenshot': '📷 Upload a screenshot',
    'Aucun Discord relié : la ligne garde ses initiales.': 'No Discord linked: the row keeps its initials.',
    'Adresse copiée ✓': 'Address copied ✓', 'Copié ✓': 'Copied ✓', 'Copie refusée': 'Copy refused',
    'Copie refusée : sélectionne l’adresse': 'Copy refused: select the address',
    'Copier le numéro': 'Copy number', 'Enregistrement refusé': 'Save refused', 'Refusé': 'Refused',
    'Identifiant enregistré : vérification chez Discord en cours.': 'ID saved: checking with Discord.',
    'Inviter le bot lecteur sur ce serveur': 'Invite the reader bot to this server',
    'Messages et PPV envoyés : tous comptes confondus.': 'Messages and PPV sent: all accounts combined.',
    'Sous un shift, les messages et PPV envoyés ne sont pas affichés : MyPuls ne les découpe pas par heure.':
      'Within a shift, messages and PPV sent are not shown: MyPuls does not split them by hour.',
    'Posts : total partiel, une créatrice n’a pas pu être lue.': 'Posts: partial total, one creator could not be read.',
    'Le journal disponible ne recoupe pas le CA total. Le CA et le calcul de paie restent ceux du tableau de performance. Le détail affiche les ventes effectivement reçues.':
      'The available log does not match total revenue. Revenue and pay stay those of the performance table. The detail shows the sales actually received.',
    'adresse du complément absente': 'complement address missing', 'réponse vide': 'empty response',
    // managers, mini-boss
    'Calculé sur le NET : ce que la créatrice reçoit (frais OnlyFans retirés, MYM tel quel). Les boutons Net / Brut du haut ne changent pas la paie.':
      'Computed on NET: what the creator receives (OnlyFans fees removed, MYM as is). The Net / Gross buttons at the top do not change pay.',
    'Un pourcentage sur tout le CA NET d’un périmètre, tous shifts confondus (frais OnlyFans retirés, MYM tel quel). Les boutons Net / Brut ne changent pas la paie.':
      'A percentage of all NET revenue in a scope, all shifts combined (OnlyFans fees removed, MYM as is). The Net / Gross buttons do not change pay.',
    '+ Ajouter un manager': '+ Add a manager', '+ Ajouter un mini-boss': '+ Add a mini-boss',
    'CA surveillé (net)': 'Revenue overseen (net)', 'CA du périmètre (net)': 'Scope revenue (net)',
    'CA de l’équipe (net)': 'Team revenue (net)', 'Périmètre': 'Scope', 'Adresse de paiement': 'Payment address',
    'Aucun manager pour l’instant. Ajoute-en un, donne-lui un pourcentage et coche les shifts qu’il surveille.':
      'No manager yet. Add one, give them a percentage and check the shifts they oversee.',
    'Aucun mini-boss pour l’instant. Ajoute-en un, donne-lui un pourcentage et choisis son périmètre.':
      'No mini-boss yet. Add one, give them a percentage and choose their scope.',
    'Aucune vente rattachée à un chatteur sur cette période.': 'No sale linked to a chatter in this period.',
    'Chercher un chatteur': 'Search a chatter', 'Discord (pour sa photo)': 'Discord (for the photo)',
    'Discord à relier': 'Discord to link', 'Introuvable sur le serveur de chatting': 'Not found on the chatting server',
    'Heure de début': 'Start time', 'Heure de fin': 'End time',
    'Par model et horaire': 'By model and hours', 'Par équipe de chatteurs': 'By chatter team',
    'Retirer de la liste': 'Remove from list', 'Cocher ou décocher toute la colonne': 'Check or uncheck the whole column',
    'Cocher ou décocher toute la ligne': 'Check or uncheck the whole row',
    'Des heures cochées se recoupent : elles sont comptées une seule fois.': 'Some checked hours overlap: they are counted once.',
    'Il touche son pourcentage sur toutes les ventes des models de son périmètre, sur 24 h.':
      'They earn their percentage on all sales of the models in their scope, over 24 h.',
    'Clique une case pour la cocher. Une case = les ventes d’une model pendant ces heures, sur la période affichée. Un clic sur un shift ou sur une model coche toute la colonne ou toute la ligne.':
      'Click a box to check it. One box = a model’s sales during those hours, over the period shown. Clicking a shift or a model checks the whole column or row.',
    'Coche ses chatteurs. Il touche son pourcentage sur toutes leurs ventes de la période affichée, à toute heure et sur toutes les models. Son carré d’horaires est gardé mais ne compte plus.':
      'Check their chatters. They earn their percentage on all those chatters’ sales in the period shown, at any hour and on every model. Their hours grid is kept but no longer counts.',
    'Ajouter une colonne à tes heures : 8h → 12h, 22h → 4h…': 'Add a column with your own hours: 8h → 12h, 22h → 4h…',
    'Montant affiché le jour où « Payé » a été coché': 'Amount shown on the day “Paid” was checked',
    '✕ Pourcentage illisible (entre 0 et 100)': '✕ Unreadable percentage (between 0 and 100)',
    'aucun chatteur choisi': 'no chatter chosen', 'aucune vente sur la période': 'no sales in the period',
    'personne dans l’équipe': 'nobody in the team', 'personne pour l’instant': 'nobody yet',
    'rien de coché': 'nothing checked', 'un manager': 'a manager', 'un mini-boss': 'a mini-boss',
    // cookies MyPuls
    'Cookie PHPSESSID (obligatoire)': 'PHPSESSID cookie (required)',
    'Cookie REMEMBERME (optionnel, garde la session plus longtemps)': 'REMEMBERME cookie (optional, keeps the session longer)',
    'Enregistrer les cookies': 'Save cookies', 'Ranger maintenant': 'Tidy up now',
    // infobulles
    'Tout en dollars. Un clic : tout en euros.': 'All in dollars. One click: all in euros.',
    'Tout en euros. Un clic : tout en dollars.': 'All in euros. One click: all in dollars.',
    'Basculer entre revenus nets et bruts': 'Switch between net and gross revenue',
    'Toutes les ventes de la periode : heure, chatteur, creatrice, fan, montant': 'All sales of the period: time, chatter, creator, fan, amount',
    'Envoyer ces ventes dans un Google Sheet, qui restera a jour': 'Send these sales to a Google Sheet that stays up to date',
    'Plateforme des revenus': 'Revenue platform', 'Période des revenus': 'Revenue period',
    'Ventes réalisées pendant ces créneaux (paie manager) : plusieurs à la fois': 'Sales made during these time slots (manager pay): several at once',
    'Net : ce que la créatrice reçoit, frais de la plateforme retirés.': 'Net: what the creator receives, platform fees removed.',
    'Brut : ce que le fan a payé. OnlyFans : lu chez MyPuls. MYM : calculé (MyPuls ne donne que le net).':
      'Gross: what the fan paid. OnlyFans: read from MyPuls. MYM: computed (MyPuls only gives net).',
    "Revenu des posts des créatrices sur la période : le même chiffre que le Dashboard. Ce ne sont pas des ventes de chatteurs : il n'entre ni dans le total ni dans la paie.":
      'Revenue from creators’ posts in the period: the same figure as the Dashboard. These are not chatter sales: not in the total nor in pay.',
    "Ventes de ce type dans le journal MyPuls. A ce jour MyPuls ne les envoie pas a son API : la case reste vide tant qu'il n'en arrive pas.":
      'Sales of this type in the MyPuls log. MyPuls does not send them to its API yet: the box stays empty until some arrive.',
    'PPV débloqués ÷ PPV envoyés': 'PPV unlocked ÷ PPV sent', 'PPV envoyés ÷ messages envoyés': 'PPV sent ÷ messages sent',
    'PPV débloqués par un chatteur ÷ PPV envoyés.': 'PPV unlocked by a chatter ÷ PPV sent.',
    'Ventes que MyPuls n a rattachees a aucun chatteur': 'Sales MyPuls did not link to any chatter',
    'Tri des chatteurs': 'Chatter sorting', 'Chatteurs comptés dans les totaux': 'Chatters counted in the totals',
    'Ne compter que les chatteurs de cette équipe': 'Count only this team’s chatters',
    'Coché : ses ventes comptent dans « Ventes des chatteurs » et la ligne Total': 'Checked: their sales count in “Chatter sales” and the Total row',
    'Marquer paye pour cette periode': 'Mark paid for this period',
    'pseudo ou identifiant Discord': 'Discord username or ID',
    'Colle l’identifiant Discord du chatteur (clic droit sur son profil › Copier l’identifiant).':
      'Paste the chatter’s Discord ID (right-click their profile › Copy ID).',
    'Messages (PPV) ÷ PPV débloqués. MyM : net · OnlyFans : brut': 'Messages (PPV) ÷ PPV unlocked. MyM: net · OnlyFans: gross',
    'MyM : net · OnlyFans : brut': 'MyM: net · OnlyFans: gross'
  };

  // Libelles qui portent un nombre, une date ou un nom : motifs ANCRES.
  var MOTIFS = [
    [/^(\d+) modèles? affichés?$/, '$1 models shown'],
    [/^Chatteurs \((\d+)\)$/, 'Chatters ($1)'],
    [/^Top chatteurs \((\d+)\)$/, 'Top chatters ($1)'],
    [/^(\d+) chatteurs?$/, function (m, n) { return n + (n === '1' ? ' chatter' : ' chatters'); }],
    [/^(\d+) à renseigner$/, '$1 to fill in'],
    [/^vu le (\d\d\/\d\d) (\d\d:\d\d)(.*)$/, function (m, j, h, reste) { return 'seen ' + mmjj(j) + ' ' + h + reste; }],
    [/^en ligne( · .*)$/, 'online$1'],
    [/^0 avant$/, '0 before'],
    [/^sur ([\d  ]+) PPV$/, 'of $1 PPV'],
    [/^ sur ([\d  ]+) PPV$/, ' of $1 PPV'],
    [/^Unlock ratio · ([\d  ]+) sur ([\d  ]+) PPV$/, 'Unlock ratio · $1 of $2 PPV'],
    [/^Afficher les ventes suivantes \((\d+) \/ (\d+)\)$/, 'Show more sales ($1 / $2)'],
    [/^Transactions \((\d+)\)$/, 'Transactions ($1)'],
    [/^dont (.+) non attribué — non payé$/, 'incl. $1 unassigned — not paid'],
    [/^● Cookies auto-renouvelés il y a (.+)$/, '● Cookies auto-renewed $1 ago'],
    [/^Taux EUR→USD : (.+?) \(BCE (.+?)\)$/, 'EUR→USD rate: $1 (ECB $2)'],
    [/^(\d+) \/ (\d+) payés?(?: · (\d+) adresses? à renseigner)?$/, function (m, a, b, c) {
      return a + ' / ' + b + ' paid' + (c ? ' · ' + c + (c === '1' ? ' address' : ' addresses') + ' to fill in' : ''); }],
    [/^(\d+) ventes? dans le journal ·$/, '$1 sales in the log ·'],
    [/^(\S*\d[\d.,\s]*\S*) brut$/, '$1 gross'],
    [/^Afficher les (\d+) ventes suivantes \((\d+) \/ (\d+)\)$/, 'Show the next $1 sales ($2 / $3)'],
    [/^Payé pour cette période : (.+)$/, 'Paid for this period: $1'],
    [/^Relié à (.+?)( · photo à jour\.)?$/, function (m, qui, photo) { return 'Linked to ' + qui + (photo ? ' · photo up to date.' : ''); }],
    [/^Compter les ventes de (.+)$/, 'Count sales of $1'],
    [/^Détail de (.+)$/, 'Details of $1'],
    [/^Détail des revenus de (.+)$/, 'Revenue details of $1'],
    [/^Agrandir la capture crypto de (.+)$/, 'Enlarge crypto screenshot of $1'],
    [/^Capture crypto de (.+)$/, 'Crypto screenshot of $1'],
    [/^Agrandir le QR code de l’adresse de (.+)$/, 'Enlarge address QR code of $1'],
    [/^QR code de l’adresse de (.+)$/, 'Address QR code of $1'],
    [/^Renseigner l’adresse de paiement de (.+)$/, 'Fill in payment address of $1'],
    [/^Pseudo ou identifiant Discord de (.+)$/, 'Discord username or ID of $1'],
    [/^Modifier la crypto de (.+)$/, 'Edit crypto of $1'],
    [/^Relier le Discord de (.+)$/, 'Link Discord of $1'],
    [/^Corriger le Discord de (.+)$/, 'Fix Discord of $1'],
    [/^Copier le numéro de mobile money de (.+)$/, 'Copy mobile money number of $1'],
    [/^Ventes par modèle de (.+)$/, 'Sales by model of $1'],
    [/^Ventes · (.+)$/, 'Sales · $1'],
    [/^Par modèle · (.+)$/, 'By model · $1'],
    [/^L’équipe de (.+)$/, 'Team of $1'],
    [/^Le périmètre de (.+)$/, 'Scope of $1'],
    [/^Aussi surveillé par (.+)$/, 'Also overseen by $1'],
    [/^Retirer la colonne (.+)$/, 'Remove column $1'],
    [/^Revenus par jour · heure de Paris\. Total affiché : (.+)$/, 'Revenue per day · Paris time. Total shown: $1'],
    [/^Revenus heure par heure · heure de Paris\. Total affiché : (.+)$/, 'Revenue hour by hour · Paris time. Total shown: $1'],
    [/^Réponse illisible \(HTTP (\d+)\)$/, 'Unreadable response (HTTP $1)'],
    [/^Posts : réponse illisible \(HTTP (\d+)\)$/, 'Posts: unreadable response (HTTP $1)'],
    [/^Comparaison et messages indisponibles : (.+)$/, 'Comparison and messages unavailable: $1'],
    [/^(\d+) PPV débloqués par un chatteur ÷ (\d+) PPV envoyés$/, '$1 PPV unlocked by a chatter ÷ $2 PPV sent']
  ];

  // Phrases longues faites de morceaux (notes sous le bloc) : remplacees
  // morceau par morceau, les noms et chiffres entre deux restent.
  var MORCEAUX = [
    ['Lues chez Infloww (MyPuls ne les voit pas) : ', 'Read from Infloww (MyPuls does not see them): '],
    [/ — (\d+) ventes?\. /, function (m, n) { return ' — ' + n + (n === '1' ? ' sale. ' : ' sales. '); }],
    ['Messages et PPV envoyés : Infloww ne les donne que par model, pas par chatteur — ils comptent dans le Total et l’Unlock ratio.',
     'Messages and PPV sent: Infloww only gives them per model, not per chatter — they count in the Total and the Unlock ratio.'],
    ['Messages et PPV envoyés : Infloww ne les donne pas.', 'Messages and PPV sent: Infloww does not give them.'],
    [/ Hors conversation, non comptés ici : (\d+) ventes?, ([^(]+) \(posts, pourboires de profil\)\./,
     ' Outside conversations, not counted here: $1 sale(s), $2 (posts, profile tips).'],
    [/ (\d+) remboursées? exclues?\./, ' $1 refunded, excluded.'],
    [/ (\d+) vente\(s\) dans une autre devise, non comptée\(s\)\./, ' $1 sale(s) in another currency, not counted.'],
    [/ Infloww ne garde qu’un an : lu depuis le ([\d/]+)\./, ' Infloww only keeps one year: read since $1.'],
    [/Le petit % compare au ([\d/]+) → ([\d/]+)\./, 'The small % compares with $1 → $2.'],
    ['Golden ratio = PPV envoyés ÷ messages envoyés.', 'Golden ratio = PPV sent ÷ messages sent.'],
    ['Taux de déblocage = PPV débloqués ÷ PPV envoyés.', 'Unlock rate = PPV unlocked ÷ PPV sent.'],
    ['Infloww est encore en lecture pour cette période : ses models (Emy, Khloé, Jessye…) ne sont pas encore dans ces chiffres. Recharge la page dans une minute.',
     'Infloww is still loading this period: its models (Emy, Khloé, Jessye…) are not in these figures yet. Reload the page in a minute.'],
    ['Infloww n’a pas tout rendu, des models manquent à ces chiffres : ', 'Infloww did not return everything, some models are missing from these figures: '],
    [/↻ Auto-refresh actif : le bot ping MyPuls toutes les (\d+)h pour prolonger ton cookie REMEMBERME automatiquement — tant que tu changes pas ton mot de passe MyPuls, ça reste connecté pour toujours\./,
     '↻ Auto-refresh on: the bot pings MyPuls every $1h to extend your REMEMBERME cookie automatically — as long as you don’t change your MyPuls password, it stays connected.'],
    [': le bot ping MyPuls toutes les ', ': the bot pings MyPuls every '],
    ['h pour prolonger ton cookie REMEMBERME automatiquement — tant que tu changes pas ton mot de passe MyPuls, ça reste connecté pour toujours.',
     'h to extend your REMEMBERME cookie automatically — as long as you don’t change your MyPuls password, it stays connected.'],
    [' autres PPV débloqués laissés hors du taux : sans chatteur (messages de masse, automatismes) ou sur une model aux envois inconnus.',
     ' other unlocked PPV left out of the rate: no chatter (mass messages, automations) or a model with unknown sends.'],
    ['Auto-refresh actif', 'Auto-refresh on']
  ];

  function mmjj(jj) { var p = jj.split('/'); return p[1] + '/' + p[0]; }

  function traduire(s) {
    var t = s.trim();
    if (!t || t.length < 2) return null;
    if (Object.prototype.hasOwnProperty.call(EXACT, t)) return s.replace(t, EXACT[t]);
    for (var i = 0; i < MOTIFS.length; i++) {
      if (MOTIFS[i][0].test(t)) return s.replace(t, t.replace(MOTIFS[i][0], MOTIFS[i][1]));
    }
    var u = t;
    for (var j = 0; j < MORCEAUX.length; j++) u = remplacer(u, MORCEAUX[j]);
    return u !== t ? s.replace(t, u) : null;
  }
  function remplacer(texte, paire) {
    return typeof paire[0] === 'string' ? texte.split(paire[0]).join(paire[1]) : texte.replace(paire[0], paire[1]);
  }

  var ATTRS = ['title', 'placeholder', 'aria-label'];
  function noeud(n) {
    if (n.nodeType === 3) {
      var p = n.parentNode;
      if (!p || p.nodeName === 'SCRIPT' || p.nodeName === 'STYLE' || p.nodeName === 'TEXTAREA') return;
      var v = traduire(n.nodeValue);
      if (v !== null && v !== n.nodeValue) n.nodeValue = v;
      return;
    }
    if (n.nodeType !== 1 || n.nodeName === 'SCRIPT' || n.nodeName === 'STYLE') return;
    ATTRS.forEach(function (a) {
      var x = n.getAttribute(a);
      if (x) { var y = traduire(x); if (y !== null && y !== x) n.setAttribute(a, y); }
    });
    if (n.nodeName === 'INPUT' && (n.type === 'button' || n.type === 'submit') && n.value) {
      var z = traduire(n.value); if (z !== null && z !== n.value) n.value = z;
    }
    for (var c = n.firstChild; c; c = c.nextSibling) noeud(c);
  }
  // Ce qui est de la page : le formulaire des revenus, et les fenetres qu'il
  // ouvre (QR en grand, capture, detail), posees a part dans le body.
  function dePage(n) {
    var e = n.nodeType === 1 ? n : n.parentNode;
    return !!(e && e.closest && (e.closest('#form-revenus') || e.closest('[class*="mp-"]')
                                 || e.closest('#page-title') || e.closest('#page-subtitle')));
  }

  window.mpTraduireEn = traduire;            // pour les tests
  var racine = document.getElementById('form-revenus');
  if (racine) noeud(racine);
  ['page-title', 'page-subtitle'].forEach(function (id) { var e = document.getElementById(id); if (e) noeud(e); });
  if (!window.MutationObserver) return;
  if (window.__mpEnObs) window.__mpEnObs.disconnect();   // la section a pu etre remplacee
  window.__mpEnObs = new MutationObserver(function (lot) {
    lot.forEach(function (m) {
      if (m.type === 'characterData') { if (dePage(m.target)) noeud(m.target); return; }
      if (m.type === 'attributes') { if (dePage(m.target)) noeud(m.target); return; }
      m.addedNodes.forEach(function (a) { if (dePage(a)) noeud(a); });
    });
  });
  window.__mpEnObs.observe(document.body, {childList: true, subtree: true, characterData: true,
                             attributes: true, attributeFilter: ATTRS});
})();
